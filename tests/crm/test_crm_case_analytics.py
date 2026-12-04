from aoi.paths import PROJECT_ROOT
import importlib.util
import unittest
from unittest.mock import Mock,patch
from types import SimpleNamespace
from aoi.crm.case_analytics import analyze
import tests.crm.test_crm as fixtures

@unittest.skipUnless(importlib.util.find_spec('mcp'),'optional MCP dependency')
class CaseAnalyticsTests(unittest.TestCase):
    def setUp(self):
        import aoi.crm.server as api
        self.api=SimpleNamespace(**{key:getattr(api,key) for key in ('CASE_FIELDS','TZ','option_names','enum_label','numeric_id','type_scope','month_filters','page_conditions','row_summary','case_date')})
        self.fields=[{'name':key,'label':key} for key in api.CASE_FIELDS]
        self.fields.extend([{'name':'handler','label':'实际处理人'},{'name':'finished','label':'完成时间'},{'name':'began','label':'开始处理时间'}])
        next(f for f in self.fields if f['name']=='caseStatus')['options']=[{'value':0,'label':'待处理'},{'value':1,'label':'处理中'},{'value':2,'label':'已完成'}]
        self.api.crm_get=Mock(return_value={'data':{'fields':self.fields}})
        self.api.customer_names=Mock(return_value={'123':'测试客户'})
    def row(self,key,status=0):
        return {'id':key,'caseNo':'TEST-'+key,'name':'测试维修','caseAccountId':'123','caseStatus':status,'entityType':'7','createdAt':1793462400000,'finished':1793548800000,'handler':{'id':'42','name':'测试员工'}}
    def test_pending_and_customer_rank_scan_short_pages_to_empty(self):
        self.api.query=Mock(side_effect=[[self.row('9')],[self.row('8',1)],[]])
        result=analyze(self.api,status='待处理')
        self.assertTrue(result['完整扫描']);self.assertEqual(result['扫描工单数'],2)
        self.assertEqual(result['匹配工单数'],1);self.assertEqual(result['客户售后排行'][0]['工单数'],1)
        self.assertEqual(self.api.query.call_count,3)
    def test_employee_month_uses_completion_date(self):
        self.api.query=Mock(side_effect=[[self.row('9',2)],[]])
        result=analyze(self.api,month='2026-11',time_basis='completed',employee='测试员工')
        self.assertEqual(result['员工处理统计'][0]['工单数'],1)
        self.assertTrue(any('finished >=' in q for q in self.api.query.call_args_list[0].args[2]))
        self.assertFalse(any('createdAt >=' in q for q in self.api.query.call_args_list[0].args[2]))
    def test_missing_completion_field_does_not_substitute_creation(self):
        self.fields[:]=[f for f in self.fields if f['name']!='finished'];self.api.query=Mock()
        result=analyze(self.api,month='2026-11',time_basis='completed')
        self.assertTrue(result['需要确认工单字段']);self.api.query.assert_not_called()
    def test_unknown_status_cannot_prove_empty_queue(self):
        self.api.query=Mock(side_effect=[[self.row('9',999)],[]])
        result=analyze(self.api,status='待处理')
        self.assertFalse(result['状态口径可确认']);self.assertEqual(result['匹配工单数'],0)
    def test_period_mismatch_stops(self):
        row=self.row('9',2);row['finished']=1796054400000
        self.api.query=Mock(return_value=[row])
        result=analyze(self.api,month='2026-11',time_basis='completed')
        self.assertTrue(result['日期校验失败'])

class CaseRoutes(unittest.TestCase):
    setUp=fixtures.CRMTests.setUp
    def test_pending_overrides_contract_default(self):
        self.service.query(fixtures.ADMIN,{'question':'待处理的工单有哪些','domain':'contracts'})
        tool,args=self.calls[0]
        self.assertEqual(tool,'analyze_service_cases');self.assertEqual(args['status'],'待处理');self.assertEqual(args['case_type'],'全部服务工单')
    def test_employee_uses_completed_basis(self):
        self.service.query(fixtures.ADMIN,{'question':'2026年11月员工处理了多少工单','domain':'contracts'})
        self.assertEqual(self.calls[0][1]['time_basis'],'completed');self.assertEqual(self.calls[0][1]['month'],'2026-11')
    def test_customer_aftersales_rank(self):
        self.service.query(fixtures.ADMIN,{'question':'哪些客户的售后最多','domain':'contracts'})
        self.assertEqual(self.calls[0][0],'analyze_service_cases')

    def test_missing_month_selection_resumes_original_employee_question(self):
        question='员工一个月处理了多少工单'
        result=self.service.query(fixtures.ADMIN,{'question':question})
        self.assertEqual(result['clarifications'][0]['id'],'month')
        self.service.query(fixtures.ADMIN,{'question':question,'clarification_answers':{'month':'2026-11'}})
        self.assertEqual(self.calls[-1][1]['month'],'2026-11')

    def test_service_summary_in_web_never_uses_order_domain(self):
        self.service.query(fixtures.ADMIN,{'question':'总结11月售后情况','domain':'contracts'})
        self.assertEqual(self.calls[0][0],'analyze_service_cases')
    def test_named_employee_prefix_is_preserved(self):
        self.service.query(fixtures.ADMIN,{'question':'员工张三11月处理了多少工单'})
        self.assertEqual(self.calls[0][1]['employee'],'张三')
