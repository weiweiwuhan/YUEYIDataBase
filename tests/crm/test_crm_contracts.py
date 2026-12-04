from aoi.paths import PROJECT_ROOT
import importlib.util
import unittest
from unittest.mock import patch
import tests.crm.test_crm as fixtures

class ContractRouteTests(unittest.TestCase):
    setUp=fixtures.CRMTests.setUp
    def test_contract_question_never_routes_to_cases(self):
        self.service.query(fixtures.ADMIN,{'question':'查11月合同','domain':'contracts'})
        self.assertEqual(self.calls[0][0],'list_contracts')
        self.assertEqual(self.calls[0][1]['month'],'2026-11')
    def test_undated_contract_search_is_allowed(self):
        self.service.query(fixtures.ADMIN,{'question':'看看合同','domain':'contracts','keyword':'SO2026'})
        self.assertEqual(self.calls[0][1]['keyword'],'SO2026');self.assertIsNone(self.calls[0][1]['month'])

@unittest.skipUnless(importlib.util.find_spec('mcp'),'optional MCP dependency')
class ContractToolTests(unittest.TestCase):
    def setUp(self):
        import aoi.crm.server as module
        self.m=module
        self.meta={'data':{'fields':[{'name':'orderNo','label':'合同编号'},{'name':'orderName','label':'合同名称'},{'name':'createdAt','label':'创建时间'}]}}
    def test_order_metadata_and_november_conditions(self):
        with patch.object(self.m,'crm_get',return_value=self.meta) as get,patch.object(self.m,'query',return_value=[{'id':'9','orderNo':'SO-TEST','createdAt':1793462400000}]) as query:
            result=self.m.list_contracts('2026-11')
        get.assert_called_once_with('/rest/data/v2.0/xobjects/order/description')
        self.assertEqual(query.call_args.args[0],'order')
        self.assertTrue(any('createdAt >=' in c for c in query.call_args.args[2]))
        self.assertEqual(result['合同'][0]['合同编号'],'SO-TEST')
    def test_december_rows_are_not_displayed_as_november(self):
        with patch.object(self.m,'crm_get',return_value=self.meta),patch.object(self.m,'query',return_value=[{'id':'9','createdAt':1796054400000}]):
            result=self.m.list_contracts('2026-11')
        self.assertTrue(result['日期校验失败']);self.assertNotIn('合同',result)
    def test_unknown_fields_or_keyword_injection_do_not_query(self):
        with patch.object(self.m,'crm_get',return_value={'data':{'fields':[]}}),patch.object(self.m,'query') as query:
            self.assertTrue(self.m.list_contracts('2026-11')['需要确认合同字段']);query.assert_not_called()
        with patch.object(self.m,'crm_get',return_value=self.meta),patch.object(self.m,'query') as query:
            with self.assertRaises(ValueError):self.m.list_contracts(keyword="x' or 1=1")
            query.assert_not_called()

    def test_approval_enum_is_decoded_from_selectitem(self):
        self.meta['data']['fields'].append({'name':'approval','label':'审批状态','selectitem':[{'value':0,'label':'审批通过'}]})
        with patch.object(self.m,'crm_get',return_value=self.meta),patch.object(self.m,'query',return_value=[{'id':'9','approval':0}]):
            result=self.m.list_contracts()
        self.assertEqual(result['合同'][0]['审批状态'],'审批通过')
        self.assertEqual(result['合同'][0]['审批状态原值'],0)
