"""Bundled CRM server contracts with mocked CRM responses; no live CRM access."""
import importlib.util
import unittest
from unittest.mock import patch

HAS_DEPS = bool(importlib.util.find_spec('mcp') and importlib.util.find_spec('requests'))

@unittest.skipUnless(HAS_DEPS, 'Install optional requirements-crm.txt')
class BundledServerTests(unittest.TestCase):
    def setUp(self):
        import crm_service_mcp
        self.server = crm_service_mcp

    def test_month_boundaries_use_beijing_and_exclusive_end(self):
        from datetime import datetime
        conditions = self.server.month_filters('2026-11')
        start = int(datetime(2026,11,1,tzinfo=self.server.TZ).timestamp()*1000)
        end = int(datetime(2026,12,1,tzinfo=self.server.TZ).timestamp()*1000)
        self.assertEqual(conditions,[f'createdAt >= {start}',f'createdAt < {end}'])
        with self.assertRaises(ValueError): self.server.month_filters('2026-13')

    def test_customer_name_rejects_query_injection(self):
        with patch.object(self.server,'query') as query:
            with self.assertRaises(ValueError):self.server.resolve_customer("x' or 1=1")
            query.assert_not_called()

    def test_pagination_preserves_next_cursor(self):
        rows = [{'id':str(i),'caseNo':f'C{i}'} for i in (10,9,8)]
        with patch.object(self.server,'query',return_value=rows):
            result=self.server.case_page([],None,2,{}, {})
        self.assertTrue(result['还有下一页']);self.assertEqual(result['下一页游标'],'9')
        self.assertEqual(len(result['工单']),2)
        with self.assertRaises(ValueError):self.server.page_conditions([],"1;delete")

    def test_monthly_summary_and_missing_type(self):
        with patch.object(self.server,'case_metadata',return_value=({'1':'售后服务'},{'2':'已完成'})),patch.object(self.server,'query',return_value=[{'id':'10','name':'检测异常','entityType':'1','caseStatus':'2'}]):
            result=self.server.summarize_monthly_cases('2026-11')
        self.assertTrue(result['完整扫描']);self.assertEqual(result['月度总量'],1)
        self.assertEqual(result['按状态'],{'已完成':1})
        with patch.object(self.server,'case_metadata',return_value=({'1':'售前'},{})),patch.object(self.server,'query') as query:
            result=self.server.list_monthly_cases('2026-11')
            self.assertTrue(result['需要确认业务类型']);query.assert_not_called()

    def test_import_does_not_load_windows_token(self):
        # Credentials are only accessed on an actual CRM request, never on import.
        with patch.object(self.server,'credential_store') as store,patch.object(self.server,'query',return_value=[{'id':'1','accountName':'客户甲'}]):
            self.assertEqual(self.server.resolve_customer('客户甲')[0],'1')
            store.assert_not_called()

    def test_401_is_reported_before_parsing_response_body(self):
        from types import SimpleNamespace
        response=SimpleNamespace(status_code=401)
        with patch.object(self.server,'load_token',return_value='test-only'),patch.object(self.server.requests,'get',return_value=response):
            with self.assertRaisesRegex(RuntimeError,'HTTP 401'):
                self.server.crm_get('/test')

    def test_metadata_result_wrapper_and_option_aliases(self):
        metadata={'result':{'fields':[{'apiName':'entityType','selectItems':[{'value':'7','label':'售后服务'}]},{'name':'caseStatus','options':[{'id':'3','name':'已处理'}]}]}}
        with patch.object(self.server,'crm_get',return_value=metadata),patch.object(self.server,'query') as query:
            self.assertEqual(self.server.case_metadata(),({'7':'售后服务'},{'3':'已处理'}));query.assert_not_called()

    def test_metadata_entity_type_map_and_single_option(self):
        metadata={'data':{'fields':[],'entity_types':{'7':'售后服务','8':{'label':'售前'}}}}
        with patch.object(self.server,'crm_get',return_value=metadata):
            self.assertEqual(self.server.case_metadata()[0],{'7':'售后服务','8':'售前'})
        self.assertEqual(self.server.option_names({'id':'9','name':'售后'}),{'9':'售后'})

    def test_missing_metadata_samples_explicit_reference_names_only(self):
        rows=[{'id':'1','entityType':{'id':'7','name':'售后服务'}},{'id':'2','entityType':'8'},{'id':'3','entityType':{'value':'9','label':'售前'}}]
        with patch.object(self.server,'crm_get',return_value={'data':{'fields':[]}}),patch.object(self.server,'query',return_value=rows) as query:
            types,_=self.server.case_metadata()
        self.assertEqual(types['7'],'售后服务');self.assertIn('未命名类型',types['8']);self.assertEqual(types['9'],'售前')
        query.assert_called_once_with('serviceCase',('id','entityType'),limit=50)
        conditions,labels=self.server.month_scope('2026-11','售后',types)
        self.assertIn('entityType in (7)',conditions);self.assertEqual(labels,['售后服务'])

    def test_explicit_type_id_is_validated_and_never_widens_scope(self):
        conditions,labels=self.server.month_scope('2026-11','ID:7',{})
        self.assertIn('entityType in (7)',conditions)
        for value in ('ID:0','ID:7 or 1=1','ID:-1'):
            with self.subTest(value=value),self.assertRaises(ValueError):self.server.month_scope('2026-11',value,{})
        with patch.object(self.server,'AFTERSALES_TYPE_IDS',()):
            self.assertIsNone(self.server.month_scope('2026-11','售后',{'8':'未命名类型（ID:8）'})[0])

    def test_type_discovery_reports_bounded_sample_scope(self):
        with patch.object(self.server,'case_metadata',return_value=({'7':'售后服务','8':'未命名类型（ID:8）'},{})):
            result=self.server.list_case_types()
        self.assertEqual([t['id'] for t in result['业务类型']],['7','8'])
        self.assertTrue(result['业务类型'][0]['接口提供名称']);self.assertFalse(result['业务类型'][1]['接口提供名称'])
        self.assertIn('50',result['范围说明'])
