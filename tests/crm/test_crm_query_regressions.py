from aoi.paths import PROJECT_ROOT
import importlib.util
from datetime import datetime,timezone,timedelta
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch
import tests.crm.test_crm as fixtures
from aoi.crm.periods import requested_months,monthly_growth
from aoi.crm.order_cache import read,_MEMO
import tests.crm.test_crm_case_analytics as case_fixtures

class IntentTests(unittest.TestCase):
    setUp=fixtures.CRMTests.setUp
    def test_exact_three_year_growth_question_is_aggregation(self):
        self.service.query(fixtures.ADMIN,{'question':'2024年2025年2026三年订单每个月的增长情况分析','domain':'contracts'})
        self.assertEqual(len(self.calls),1);tool,args=self.calls[0]
        self.assertEqual(tool,'analyze_orders');self.assertEqual((args['start_year'],args['end_year'],args['month']),(2024,2026,None))
    def test_exact_customer_problem_question_uses_cases_and_all_selected_months(self):
        self.service.query(fixtures.ADMIN,{'question':'9 10 11三个月哪个客户的问题最多','domain':'contracts'})
        tool,args=self.calls[0]
        self.assertEqual(tool,'analyze_service_cases');self.assertEqual(args['months'],['2026-09','2026-10','2026-11']);self.assertEqual(args['case_type'],'售后')
    def test_last_month_frequent_problem_is_not_title_or_all_types(self):
        self.service.query(fixtures.ADMIN,{'question':'上个月售后频率最高的问题是什么','domain':'contracts'})
        tool,args=self.calls[0]
        self.assertEqual(tool,'analyze_service_cases');self.assertEqual(args['analysis_kind'],'problems');self.assertEqual(args['case_type'],'售后');self.assertEqual(args['month'],'2026-11')
    def test_month_parser(self):
        now=datetime(2026,12,3,tzinfo=timezone(timedelta(hours=8)))
        for text,expected in [('9 10 11三个月',['2026-09','2026-10','2026-11']),('9、10、11月',['2026-09','2026-10','2026-11']),('2026年9到11月',['2026-09','2026-10','2026-11']),('上个月',['2026-11']),('2024年2025年2026三年每个月',[f'{y}-{m:02d}' for y in (2024,2025,2026) for m in range(1,13)])]:
            self.assertEqual(requested_months(text,now=now),expected,text)
    def test_adjacent_months_inherit_the_nearest_explicit_year(self):
        now=datetime(2026,12,4,tzinfo=timezone(timedelta(hours=8)))
        for text,expected in [
            ('总结2026年10月11月的活动记录',['2026-10','2026-11']),
            ('2025年10月和11月',['2025-10','2025-11']),
            ('2026-10、11月',['2026-10','2026-11']),
            ('2025年12月2026年1月2月',['2025-12','2026-01','2026-02']),
            ('10月、11月',['2026-10','2026-11'])]:
            self.assertEqual(requested_months(text,now=now),expected,text)
        self.assertEqual(requested_months('2026年10月11月',{'month':'2026-09'},now=now),['2026-09'])

class CachePolicyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);_MEMO.clear()
        self.env=patch.dict(os.environ,{'AOI_CRM_CACHE_RUN':'q1','AOI_CRM_CACHE_TTL_SECONDS':'300','AOI_CRM_CACHE_FORCE_FULL':'0','AOI_CRM_CACHE_REFRESH':'0'});self.env.start();self.addCleanup(self.env.stop)
    def read(self,fetch):return read(self.tmp.name,'test-token',('id','createdAt'),None,fetch,[],100)
    def test_similar_or_different_question_uses_same_warm_data_without_sync_api(self):
        self.read(Mock(side_effect=[[{'id':'9','createdAt':1793462400000}],[]]))
        _MEMO.clear();os.environ['AOI_CRM_CACHE_RUN']='q2'
        fetch=Mock(side_effect=AssertionError('must use warm cache'))
        rows,info=self.read(fetch)
        fetch.assert_not_called();self.assertTrue(info['命中缓存']);self.assertEqual(info['同步方式'],'cache');self.assertEqual(len(rows),1)
    def test_manual_refresh_and_expiry_sync_and_report_reason(self):
        self.read(Mock(side_effect=[[{'id':'9','createdAt':1793462400000}],[]]))
        _MEMO.clear();os.environ['AOI_CRM_CACHE_RUN']='q2';os.environ['AOI_CRM_CACHE_REFRESH']='1'
        fetch=Mock(side_effect=[[{'id':'10','createdAt':1793462400000}],[]]);rows,info=self.read(fetch)
        self.assertFalse(info['命中缓存']);self.assertEqual(rows[0]['id'],'10');self.assertIn('回退全量',info['原因'])
        _MEMO.clear();os.environ['AOI_CRM_CACHE_RUN']='q3';os.environ['AOI_CRM_CACHE_REFRESH']='0'
        with patch('aoi.crm.order_cache.time.time',return_value=__import__('time').time()+301):
            fetch=Mock(side_effect=[[]]);rows,info=self.read(fetch)
        fetch.assert_called();self.assertFalse(info['命中缓存'])
    def test_sync_latest_uses_delta_when_modified_field_is_known(self):
        fields=('id','createdAt','updatedAt')
        read(self.tmp.name,'test-token',fields,'updatedAt',Mock(side_effect=[[{'id':'9','createdAt':1793462400000,'updatedAt':1793462400000}],[]]),[],100)
        _MEMO.clear();os.environ['AOI_CRM_CACHE_RUN']='q2';os.environ['AOI_CRM_CACHE_REFRESH']='1'
        fetch=Mock(return_value=[])
        _,info=read(self.tmp.name,'test-token',fields,'updatedAt',fetch,[],100)
        self.assertEqual(info['同步方式'],'incremental');self.assertEqual(info['原因'],'手动同步最新')
        self.assertTrue(any('updatedAt >=' in term for term in fetch.call_args.args[2]))
    def test_projection_change_is_not_false_cache_hit(self):
        self.read(Mock(side_effect=[[]]));_MEMO.clear();os.environ['AOI_CRM_CACHE_RUN']='q2'
        fetch=Mock(return_value=[])
        _,info=read(self.tmp.name,'test-token',('id','createdAt','amount'),None,fetch,[],100)
        self.assertFalse(info['命中缓存']);self.assertEqual(info['原因'],'字段结构变化')

class GrowthTests(unittest.TestCase):
    def test_growth_baselines_zero_and_incomplete_month(self):
        rows=[{'月份':'2024-10','有效订单数':10,'金额':'100'}, {'月份':'2024-11','有效订单数':15,'金额':'150'}, {'月份':'2025-11','有效订单数':30,'金额':'300'}, {'月份':'2026-12','有效订单数':2,'金额':'20'}]
        monthly_growth(rows,True,datetime(2026,12,3,tzinfo=timezone.utc))
        self.assertEqual(rows[1]['金额环比'],'50.00%');self.assertEqual(rows[2]['订单数同比'],'100.00%');self.assertIsNone(rows[0]['金额环比']);self.assertIsNone(rows[3]['金额同比'])
        monthly_growth(rows,False);self.assertTrue(all(r['金额同比'] is None for r in rows));self.assertEqual(rows[2]['小计金额同比'],'100.00%')

@unittest.skipUnless(importlib.util.find_spec('mcp'),'optional MCP dependency')
class CaseSourcesTests(unittest.TestCase):
    setUp=case_fixtures.CaseAnalyticsTests.setUp
    row=case_fixtures.CaseAnalyticsTests.row
    def test_problem_source_description_and_aftersales_type_exclude_delivery(self):
        self.fields.extend([{'name':'caseDescription','label':'工单描述'},{'name':'issueType','label':'工单类型（售后）','options':[{'value':1,'label':'机械问题'}]}])
        one=self.row('9');one.update(caseDescription='<p>测试卡料现象</p>',issueType=1)
        two=self.row('8');two.update(caseDescription='测试卡料现象',issueType=1)
        self.api.query=Mock(side_effect=[[one,two],[]]);self.api.type_scope=Mock(return_value=(['entityType in (7)'],['售后（管理员确认）']))
        from aoi.crm.case_analytics import analyze
        data=analyze(self.api,month='2026-11',case_type='售后',analysis_kind='problems')
        self.assertEqual(data['问题资料']['有描述工单数'],2);self.assertEqual(data['问题资料']['相同问题原文频次'][0]['工单数'],2)
        self.assertEqual(data['问题资料']['售后分类频次'][0]['分类'],'机械问题')
        self.assertTrue(any('entityType in (7)'==v for v in self.api.query.call_args_list[0].args[2]))
    def test_three_month_customer_counts_do_not_include_december(self):
        self.api.query=Mock(side_effect=[[self.row('9'),self.row('8')],[]])
        from aoi.crm.case_analytics import analyze
        data=analyze(self.api,months=['2026-09','2026-10','2026-11'])
        self.assertEqual(data['客户售后排行'][0]['工单数'],2)
        self.assertEqual(data['月份列表'],['2026-09','2026-10','2026-11'])
        self.assertIn('2026-11',data['日期口径'])
    def test_no_description_never_turns_delivery_title_into_problem(self):
        row=self.row('9');row['name']='设备交机';self.api.query=Mock(side_effect=[[row],[]])
        from aoi.crm.case_analytics import analyze
        from aoi.crm.case_report import report
        data=analyze(self.api,month='2026-11',analysis_kind='problems')
        self.assertEqual(data['问题资料']['相同问题原文频次'],[])
        self.assertIn('没有读取到有效问题描述',report(data,'上个月售后频率最高的问题是什么'))
