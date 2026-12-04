from aoi.paths import PROJECT_ROOT
import unittest
from unittest.mock import Mock, patch
import tests.crm.test_crm as fixtures
from aoi.crm.order_analytics import analyze
from tests.crm.test_crm_order_analytics import record
import aoi.crm.order_cache as cache
import tempfile

class ScopeTests(unittest.TestCase):
    setUp=fixtures.CRMTests.setUp
    def test_ambiguous_metric_returns_options_without_crm_call(self):
        result=self.service.query(fixtures.ADMIN,{'question':'2024年2025年2026年每年回购客户单台订单最大的业绩比较'})
        self.assertEqual(result['mode'],'clarify');self.assertEqual(result['clarifications'][0]['id'],'metric');self.assertFalse(self.calls)
    def test_selection_retains_original_three_year_range(self):
        self.service.query(fixtures.ADMIN,{'question':'2024年 2025年 2026年 每年都回购的客户 单台订单最大的客户 业绩比较','clarification_answers':{'metric':'order_max'},'mode':'analytics'})
        self.assertEqual(self.calls[0][1]['start_year'],2024);self.assertEqual(self.calls[0][1]['end_year'],2026);self.assertIsNone(self.calls[0][1]['month'])
    def test_model_cannot_split_plain_three_year_request(self):
        with patch.dict('os.environ',{'AOI_RAG_API_KEY':'test-only'}):
            self.service.generate=Mock(return_value='summary')
            self.service.query(fixtures.ADMIN,{'question':'2024年2025年2026年每年回购客户业绩比较'})
        self.assertEqual(len(self.calls),1);self.assertEqual(self.calls[0][1]['end_year'],2026)
    def test_model_months_are_removed_from_explicit_year_range(self):
        # Company name requires model extraction; invented months must still be ignored.
        with patch.dict('os.environ',{'AOI_RAG_API_KEY':'test-only'}):
            self.service.generate=Mock(side_effect=['{"intent":"execute","steps":[{"mode":"analytics","customer":"测试公司","month":"2024-01"},{"mode":"analytics","customer":"测试公司","month":"2025-01"}]}','summary'])
            self.service.query(fixtures.ADMIN,{'question':'测试公司2024年2025年2026年业绩比较'})
        self.assertEqual(len(self.calls),1);self.assertIsNone(self.calls[0][1]['month']);self.assertEqual(self.calls[0][1]['end_year'],2026)
    def test_unrecognized_metric_is_rejected(self):
        with self.assertRaises(ValueError):self.service.query(fixtures.ADMIN,{'question':'test','clarification_answers':{'metric':'unsafe'}})

class ExhaustionTests(unittest.TestCase):
    def test_short_api_pages_are_not_end_of_data(self):
        with tempfile.TemporaryDirectory() as root:
            fetch=Mock(side_effect=[[{'id':'9','createdAt':11}],[{'id':'8','createdAt':12}],[]])
            rows,info=cache.read(root,'synthetic-token',('id','createdAt'),None,fetch,[],100)
            self.assertEqual([r['id'] for r in rows],['9','8']);self.assertEqual(fetch.call_count,3)
    def test_maximums_and_raw_customers_do_not_equal_verified_customers(self):
        rows=[record('9','100',机器数量=2,合同编号='TEST-9'),record('8','50',机器数量=1,订单状态='未生效'),record('7','500',客户ID='456',审批状态='待提交')]
        with patch.dict('os.environ',{'AOI_CRM_ORDER_APPROVED_VALUES':'','AOI_CRM_ORDER_APPROVAL_IMPLIES_ACTIVE':''}):
            result=analyze(Mock(return_value={'合同':rows,'还有下一页':False}),lambda path:{},2026,2026)
        self.assertEqual(result['年度扫描覆盖'][0]['原始下单客户数'],2)
        self.assertEqual(result['年度扫描覆盖'][0]['核实有效下单客户数'],1)
        self.assertEqual(result['最大订单分析']['单笔金额排名'][0]['订单编号'],'TEST-9')
        self.assertEqual(result['已排除订单']['未审批通过'],1)
        self.assertTrue(result['业绩可确认'])


class PreviewTests(unittest.TestCase):
    def test_annual_totals_survive_large_rankings(self):
        from aoi.crm.ai_context import analytics_preview
        data={'期间':'2024至2026','年度业绩变化':[{'年度':str(y),'金额':'100'} for y in (2024,2025,2026)],'年度扫描覆盖':[{'年度':'2026','已扫描原始订单数':900}],'跨年连续购买客户':{'按累计金额排名':[{'客户ID':str(n)} for n in range(500)]}}
        compact=analytics_preview(data)
        self.assertEqual(len(compact['年度业绩变化']),3)
        self.assertEqual(compact['年度扫描覆盖'][0]['年度'],'2026')
        self.assertEqual(len(compact['跨年连续购买客户']['按累计金额排名']),5)
        self.assertEqual(len(data['跨年连续购买客户']['按累计金额排名']),500)
