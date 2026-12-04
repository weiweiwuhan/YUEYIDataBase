from aoi.paths import PROJECT_ROOT
import unittest
from unittest.mock import patch
from aoi.crm.order_analytics import analyze
import tests.crm.test_crm as fixtures


def record(key, amount='0.1', **extra):
    return {'合同ID':key,'审批状态':'审批通过','订单状态':'正常','合同金额':amount,
            '创建时间':'2026-11-01T08:00:00+08:00','客户ID':'123','客户':'测试客户',**extra}


class AnalyticsTests(unittest.TestCase):
    def run_data(self, pages, **env):
        with patch.dict('os.environ',{'AOI_CRM_ORDER_APPROVED_VALUES':'','AOI_CRM_ORDER_CANCELLED_VALUES':'','AOI_CRM_ORDER_ACTIVE_VALUES':'','AOI_CRM_ORDER_APPROVAL_IMPLIES_ACTIVE':'',**env}):
            with patch('aoi.crm.order_analytics.time.monotonic',return_value=0):
                page=unittest.mock.Mock(side_effect=pages)
                result=analyze(page,lambda path:{},2026,2026)
        return result,page

    def test_pagination_decimal_customer_and_missing_dimensions(self):
        result,page=self.run_data([{'合同':[record('9')],'还有下一页':True,'下一页游标':'9'},
                                   {'合同':[record('8','0.2')],'还有下一页':False}])
        self.assertTrue(result['业绩可确认'])
        self.assertEqual(result['已核实有效订单小计'][0]['金额'],'0.3')
        self.assertEqual(result['重复下单客户排行'][0]['有效订单数'],2)
        self.assertEqual(result['重复下单客户排行'][0]['客户'],'测试客户')
        self.assertEqual(result['缺失维度订单数']['机型'],2)
        self.assertIsNone(result['分组统计']['客户'][0]['机器台数'])
        self.assertEqual(page.call_args_list[1].args[4],'9')

    def test_cancelled_unknown_approval_and_currency_not_summed(self):
        result,_=self.run_data([{'合同':[record('9'),record('8',订单状态='已取消'),record('7',审批状态=0),record('6',币种='USD')],'还有下一页':False}])
        self.assertFalse(result['业绩可确认'])
        self.assertEqual(result['已核实有效订单小计'][0]['金额'],'0.1')
        self.assertEqual(result['已排除订单']['已取消或作废'],1)
        self.assertEqual(len(result['待核实订单原因']),2)

    def test_missing_cancellation_evidence_requires_admin_rule(self):
        pages=[{'合同':[record('9',审批状态='0',审批状态原值=0,订单状态=None)],'还有下一页':False}]
        result,_=self.run_data(pages,AOI_CRM_ORDER_APPROVED_VALUES='0')
        self.assertFalse(result['业绩可确认'])
        result,_=self.run_data(pages,AOI_CRM_ORDER_APPROVED_VALUES='0',AOI_CRM_ORDER_APPROVAL_IMPLIES_ACTIVE='1')
        self.assertTrue(result['业绩可确认'])

    def test_duplicate_cursor_and_out_of_range_not_complete(self):
        result,_=self.run_data([{'合同':[record('9')],'还有下一页':True,'下一页游标':'9'},
                               {'合同':[record('9')],'还有下一页':True,'下一页游标':'9'}])
        self.assertFalse(result['完整扫描']);self.assertEqual(result['扫描订单数'],1)
        result,_=self.run_data([{'日期校验失败':True}]);self.assertFalse(result['业绩可确认'])

    def test_invalid_year_month_before_fetch(self):
        for args in ((2026,2025,None),(2000,2026,None),(2026,2026,'2025-11')):
            with self.assertRaises(ValueError):analyze(None,None,args[0],args[1],args[2])


class OrderRoutes(unittest.TestCase):
    setUp=fixtures.CRMTests.setUp
    def test_order_alias(self):
        self.service.query(fixtures.ADMIN,{'question':'查询2026年1月订单'})
        self.assertEqual(self.calls[0][0],'list_contracts')
        self.assertEqual(self.calls[0][1]['month'],'2026-01')
    def test_annual_performance_and_monthly(self):
        for question,years,month in [('2024至2026每年业绩变化',(2024,2026),None),('11月业绩多少',(2026,2026),'2026-11'),('今年哪些客户复购多',(2026,2026),None)]:
            self.service.query(fixtures.ADMIN,{'question':question})
            tool,args=self.calls[-1]
            self.assertEqual(tool,'analyze_orders');self.assertEqual((args['start_year'],args['end_year']),years);self.assertEqual(args['month'],month)
    def test_no_paging_args_for_manual_analytics(self):
        self.service.query(fixtures.ADMIN,{'question':'分析','mode':'analytics','domain':'contracts'})
        self.assertEqual(self.calls[-1][0],'analyze_orders')
        self.assertNotIn('page_size',self.calls[-1][1])

    def test_explicit_customer_analytics_is_not_list_query(self):
        self.service.query(fixtures.ADMIN,{'question':'今年业绩多少','domain':'contracts','customer':'测试客户'})
        self.assertEqual(self.calls[-1][0],'analyze_orders')
        self.assertEqual(self.calls[-1][1]['customer_name'],'测试客户')

    def test_model_extracts_customer_for_statistics(self):
        with patch.dict('os.environ',{'AOI_RAG_API_KEY':'test-only-not-real'}):
            self.service.generate=lambda messages:'{"intent":"execute","steps":[{"mode":"analytics","customer":"测试客户","month":"2026-11"}]}'
            self.service.query(fixtures.ADMIN,{'question':'测试客户11月业绩多少','domain':'contracts'})
        self.assertEqual(self.calls[-1][1]['customer_name'],'测试客户')

    def test_statistics_preserve_keyword_filter(self):
        self.service.query(fixtures.ADMIN,{'question':'11月业绩多少','domain':'contracts','keyword':'SO-TEST'})
        self.assertEqual(self.calls[-1][1]['keyword'],'SO-TEST')

class CohortTests(unittest.TestCase):
    def test_intersection_is_computed_before_top_list_and_months_cover_year(self):
        rows=[]
        for year in (2024,2025,2026):
            rows.append(record(str(year),str(year),创建时间=f'{year}-01-01T08:00:00+08:00'))
        # Many high-value one-year customers must not hide the consistent customer.
        for n in range(40):rows.append(record(str(5000+n),'100000',客户ID=str(8000+n)))
        page=unittest.mock.Mock(return_value={'合同':rows,'还有下一页':False})
        with patch.dict('os.environ',{'AOI_CRM_ORDER_APPROVED_VALUES':'','AOI_CRM_ORDER_APPROVAL_IMPLIES_ACTIVE':''}):
            result=analyze(page,lambda path:{},2024,2026)
        cohort=result['跨年连续购买客户']
        self.assertEqual(cohort['满足每年购买的客户数'],1)
        self.assertEqual(cohort['按累计金额排名'][0]['累计订单数'],3)
        self.assertEqual(cohort['按累计金额排名'][0]['累计金额'],'6075')
        self.assertEqual(result['年度扫描覆盖'][0]['已扫描原始订单数'],1)
