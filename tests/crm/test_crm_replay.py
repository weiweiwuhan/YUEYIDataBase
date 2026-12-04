from aoi.paths import PROJECT_ROOT
import importlib.util
import json
import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock,patch
import tests.crm.test_crm as fixtures
from aoi.crm.replay import export_bundle,run_bundle
from aoi.crm.order_cache import read,_MEMO


def metadata():
    return {'data':{'fields':[{'name':'orderNo','label':'合同编号'},{'name':'createdAt','label':'创建日期'},
      {'name':'amount','label':'合同金额'},{'name':'approval','label':'审批状态','options':{'0':'审批通过'}},
      {'name':'status','label':'订单状态','options':{'1':'已生效'}},{'name':'accountId','label':'客户名称','type':'reference'},
      {'name':'currency','label':'币种','options':{'0':'人民币'}}]}}


def all_months():
    return [{'月份':f'2026-{month:02d}','币种':'CNY','有效订单数':1,'金额':'1000','状态':'已核实'} for month in range(1,13)]

class AnnualRoutes(unittest.TestCase):
    setUp=fixtures.CRMTests.setUp
    def test_same_user_question_does_not_call_planner_or_split_into_three(self):
        self.service.caller=Mock(return_value={'期间':'2026至2026','扫描订单数':12,'完整扫描':True,'业绩可确认':True,'月度业绩':all_months()})
        self.service.generate=Mock(side_effect=AssertionError('must not need planner or summarizer for full monthly table'))
        with patch.dict('os.environ',{'AOI_RAG_API_KEY':'test-only'}):
            result=self.service.query(fixtures.ADMIN,{'question':'2026年业绩总结 每个月销售额多少','domain':'contracts'})
        self.service.generate.assert_not_called();self.service.caller.assert_called_once()
        self.assertIsNone(self.service.caller.call_args.args[1]['month'])
        for month in range(1,13):self.assertIn(f'2026-{month:02d}',result['answer'])
    def test_named_customer_bad_model_plan_is_merged_to_one_full_year(self):
        self.service.caller=Mock(return_value={'扫描订单数':12,'完整扫描':True,'业绩可确认':True,'月度业绩':all_months()})
        self.service.generate=Mock(return_value=json.dumps({'intent':'execute','steps':[{'mode':'analytics','customer':'测试公司','month':f'2026-{m:02d}'} for m in (1,2,3)]}))
        with patch.dict('os.environ',{'AOI_RAG_API_KEY':'test-only'}):
            result=self.service.query(fixtures.ADMIN,{'question':'测试公司2026年每个月销售额多少','domain':'contracts'})
        self.service.caller.assert_called_once();self.assertIsNone(self.service.caller.call_args.args[1]['month'])
        self.assertIn('2026-12',result['answer']);self.service.generate.assert_called_once()
    def test_explicit_advanced_month_is_honored(self):
        self.service.query(fixtures.ADMIN,{'question':'2026年每个月销售额多少','month':'2026-02','mode':'analytics'})
        self.assertEqual(self.calls[0][1]['month'],'2026-02')

@unittest.skipUnless(importlib.util.find_spec('mcp'),'optional MCP dependency')
class ReplayTests(unittest.TestCase):
    def test_export_removes_records_and_replay_uses_small_pages_to_all_months(self):
        from datetime import datetime,timezone,timedelta
        rows=[{'id':str(123456000+m),'orderNo':'SECRET-ORDER-'+str(m),'createdAt':str(float(datetime(2026,m,1,tzinfo=timezone(timedelta(hours=8))).timestamp()*1000)),
               'amount':'87654321.98','approval':0,'status':1,'currency':0,'accountId':{'id':'777777777777','name':'PRIVATE-CUSTOMER'}} for m in range(1,13)]
        with tempfile.TemporaryDirectory() as root:
            directory=Path(root)/'private_crm'/'cache'/'1';_MEMO.clear()
            projection=tuple(rows[0])
            read(directory,'SECRET-TOKEN',projection,None,Mock(side_effect=[rows,[]]),[],100,metadata=metadata())
            bundle=export_bundle(Path(root))
            encoded=json.dumps(bundle,ensure_ascii=False)
            for private in ('SECRET-TOKEN','SECRET-ORDER','PRIVATE-CUSTOMER','777777777777','87654321.98','123456001'):self.assertNotIn(private,encoded)
            self.assertEqual(bundle['sources'][0]['rows'][0]['createdAt'],rows[0]['createdAt'])
            result=run_bundle(bundle,'2026年业绩总结 每个月销售额多少',page_size=2)
        self.assertEqual(len(result['calls']),1)
        self.assertIsNone(result['calls'][0]['arguments']['month'])
        self.assertEqual(result['result']['data']['扫描订单数'],12)
        self.assertEqual(len(result['result']['data']['月度业绩']),12)
        self.assertTrue(result['result']['data']['业绩可确认'])
        for month in range(1,13):self.assertIn(f'2026-{month:02d}',result['result']['answer'])


class LocalReportTests(unittest.TestCase):
    def test_real_path_report_omits_money_ids_and_answer(self):
        from aoi.crm.replay import check_local
        from types import SimpleNamespace
        fake=Mock();fake.type_context=SimpleNamespace()
        data={'期间':'2026至2026','完整扫描':True,'扫描订单数':12,'业绩可确认':False,'月度业绩':all_months(),'客户ID':'SECRET-ID','金额':'88776655'}
        def query(user,payload):
            fake.caller('analyze_orders',{'start_year':2026,'end_year':2026,'month':None})
            return {'mode':'retrieval','scope':'范围','data':data,'answer':'PRIVATE-CUSTOMER'}
        fake.query.side_effect=query
        with patch('aoi.crm.service.CRMService',return_value=fake):report=check_local('unused','2026年每个月销售额多少')
        encoded=json.dumps(report)
        self.assertTrue(report['全年分月链路检查'])
        for private in ('SECRET-ID','88776655','PRIVATE-CUSTOMER'):self.assertNotIn(private,encoded)
