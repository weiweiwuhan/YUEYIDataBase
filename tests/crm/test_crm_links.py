from aoi.paths import PROJECT_ROOT
import importlib.util
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch
from aoi.crm.accounts import lookup,name_field,text
from aoi.cli.diagnose_crm_links import probe


def numeric(value):
    if isinstance(value,dict):value=value.get('id')
    return str(value) if type(value) in (str,int) and str(value).isdigit() else None


class CustomerSchema(unittest.TestCase):
    def api(self,rows=None,definitions=None):
        metadata={'result':{'fields':definitions or [{'name':'legalName','label':'客户名称'}]}}
        return SimpleNamespace(numeric_id=numeric,crm_get=Mock(return_value=metadata),query=Mock(return_value=rows or []),load_token=Mock(return_value='PRIVATE-TOKEN'),MCP_SCRIPT_VERSION='test')
    def test_actual_name_field_and_wrapped_value_are_used(self):
        api=self.api([{'ID':'101','LEGALNAME':{'value':'测试客户甲'}}])
        names,status=lookup(api,['101'])
        self.assertEqual(names,{'101':'测试客户甲'});self.assertEqual(status['名称字段'],'legalName')
        self.assertEqual(api.query.call_args.args[1],('id','legalName'))
    def test_scalar_standard_name_survives_duplicate_compound_labels(self):
        api=self.api([{'id':'101','accountName':'测试客户甲'}],definitions=[
            {'name':'accountName_compound','label':'客户名称','type':'compound'},
            {'name':'accountName','label':'客户名称','type':'text'},
            {'name':'alternate','label':'客户名称','type':'text'}])
        names,status=lookup(api,['101'])
        self.assertEqual(names,{'101':'测试客户甲'});self.assertEqual(status['名称字段'],'accountName')
    def test_explicit_primary_name_precedes_ambiguous_labels(self):
        metadata={'fields':[{'name':'first','label':'客户名称'},{'name':'primaryName','label':'客户名称','isNameField':True}]}
        self.assertEqual(name_field(metadata)[0],'primaryName')
    def test_unresolved_field_error_includes_safe_schema_candidates(self):
        api=self.api(definitions=[{'name':'first','label':'客户名称'},{'name':'second','label':'客户名称'}])
        _,status=lookup(api,['101'])
        self.assertEqual(status['字段问题'],'客户名称字段不唯一')
        self.assertEqual({f['字段'] for f in status['候选名称字段']},{'first','second'})
    def test_ambiguous_fields_do_not_issue_a_guessed_query(self):
        api=self.api(definitions=[{'name':'first','label':'客户名称'},{'name':'second','label':'客户名称'}])
        names,status=lookup(api,['101'])
        self.assertEqual(names,{});self.assertEqual(status['错误类别'],'字段定义待核对');api.query.assert_not_called()
    def test_forbidden_api_is_reported_without_response_text(self):
        api=self.api();api.query.side_effect=RuntimeError('CRM 查询失败，HTTP 403，业务码 123。 PRIVATE-SECRET')
        names,status=lookup(api,['101'])
        self.assertEqual(names,{});self.assertEqual(status['HTTP状态'],403)
        self.assertNotIn('PRIVATE-SECRET',json.dumps(status))
    def test_empty_value_does_not_use_field_label_as_company_name(self):
        self.assertIsNone(text({'value':None,'label':'客户名称'}))
    def test_probe_reads_only_link_fields_and_never_prints_private_values(self):
        customer_id='123456789001';activity_id='123456789002'
        api=self.api()
        customer_metadata={'data':{'fields':[{'name':'legalName','label':'客户名称'}]}}
        activity_metadata={'data':{'fields':[{'name':'origin','label':'来自'},{'name':'body','label':'活动记录内容'}]}}
        api.crm_get.side_effect=[customer_metadata,activity_metadata]
        api.query.side_effect=[[{'id':customer_id}],[{'id':customer_id,'legalName':{'value':'PRIVATE-CUSTOMER'}}],[{'id':activity_id,'origin':{'id':customer_id,'entityApiKey':'account','name':'PRIVATE-CUSTOMER'}}]]
        result=probe(api,customer_id,activity_id)
        self.assertTrue(result['客户名称可读取'])
        self.assertTrue(result['活动关联检查']['关联字段检查'][0]['关联到输入客户'])
        self.assertEqual(api.query.call_args.args[1],('id','origin'))
        encoded=json.dumps(result)
        for secret in (customer_id,activity_id,'PRIVATE-CUSTOMER','PRIVATE-TOKEN'):self.assertNotIn(secret,encoded)
    def test_missing_account_visibility_is_not_called_a_missing_crm_customer(self):
        api=self.api();result=probe(api,'101')
        self.assertTrue(result['仅ID读取']['接口成功']);self.assertFalse(result['仅ID读取']['目标客户匹配'])
        self.assertFalse(result['客户名称可读取'])
    def test_visible_activity_code_uses_only_the_actual_code_field(self):
        api=self.api()
        api.crm_get.side_effect=[{'fields':[{'name':'legalName','label':'客户名称'}]},
                                  {'fields':[{'name':'origin','label':'来自'},{'name':'code','label':'数据编码'}]}]
        api.query.side_effect=[[{'id':'101'}],[{'id':'101','legalName':'PRIVATE-NAME'}],[{'id':'901','origin':{'id':'101','entityApiKey':'account'}}]]
        result=probe(api,'101',activity_code='TEST001')
        self.assertTrue(result['活动关联检查']['关联字段检查'][0]['关联到输入客户'])
        self.assertEqual(api.query.call_args.args[2],["code = 'TEST001'"])
        self.assertNotIn('PRIVATE-NAME',json.dumps(result));self.assertNotIn('TEST001',json.dumps(result))


class ActivityReferences(unittest.TestCase):
    def test_each_cited_activity_keeps_its_own_real_customer(self):
        from aoi.crm.activity_report import reference_report
        data={'活动记录':[{'活动ID':'901','关联对象':[{'关联类型':'客户','关联ID':'101','关联名称':'测试客户甲'}]},
                          {'活动ID':'902','关联对象':[{'关联类型':'客户','关联ID':'102','关联名称':'102'}]}]}
        result=reference_report('活动 901 有推进信号；活动ID 902 需要跟进。活动 999 无依据。',data)
        self.assertIn('活动 901 → 客户：测试客户甲（ID：101）',result)
        self.assertIn('活动 902 → 客户：名称未解析（ID：102）',result)
        self.assertNotIn('活动 999 →',result)


@unittest.skipUnless(importlib.util.find_spec('mcp'),'optional MCP dependency')
class ServerStatus(unittest.TestCase):
    def test_customer_name_filter_uses_the_same_selected_primary_field(self):
        import aoi.crm.server as api
        metadata={'fields':[{'name':'name_compound','label':'客户名称'}, {'name':'legalName','label':'客户名称','isNameField':True}]}
        with patch.object(api,'crm_get',return_value=metadata),patch.object(api,'query',return_value=[{'id':'101','legalName':{'value':'测试客户甲'}}]) as query:
            self.assertEqual(api.resolve_customer('测试客户甲'),('101','测试客户甲',[]))
        self.assertEqual(query.call_args.args[1],('id','legalName'))
        self.assertEqual(query.call_args.args[2],["legalName = '测试客户甲'"])
    def test_account_failure_status_is_available_to_activity_results(self):
        import aoi.crm.server as api
        metadata={'data':{'fields':[{'name':'legalName','label':'客户名称'}]}}
        with patch.dict('os.environ',{'AOI_CRM_CACHE_DIR':''}),patch.object(api,'crm_get',return_value=metadata),patch.object(api,'query',side_effect=RuntimeError('CRM 查询失败，HTTP 403，业务码 123。')):
            self.assertEqual(api.customer_names(['101']),{})
        self.assertEqual(api.customer_name_status()['HTTP状态'],403)
        self.assertEqual(api.customer_name_status()['未解析客户数'],1)
