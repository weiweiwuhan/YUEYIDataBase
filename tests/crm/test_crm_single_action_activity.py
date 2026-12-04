from aoi.paths import PROJECT_ROOT
import importlib.util
import json
import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock,patch
from types import SimpleNamespace
from datetime import datetime,timezone,timedelta
import tests.crm.test_crm as fixtures
import tests.crm.test_crm_case_analytics as case_fixtures

class Routing(unittest.TestCase):
    setUp=fixtures.CRMTests.setUp
    def test_exact_software_question_has_year_scope_and_complete_category_step(self):
        self.service.query(fixtures.ADMIN,{'question':'2026年来 有哪些重复的售后问题 其中软件问题全部列下来','domain':'contracts'})
        self.assertEqual(len(self.calls),2)
        for name,args in self.calls:
            self.assertEqual(name,'analyze_service_cases');self.assertEqual(args['months'],[f'2026-{n:02d}' for n in range(1,13)])
        self.assertNotIn('problem_categories',self.calls[0][1])
        self.assertEqual(self.calls[1][1]['problem_categories'],['软件问题']);self.assertTrue(self.calls[1][1]['list_all'])
    def test_activity_request_does_not_go_to_order_or_service_case(self):
        self.service.query(fixtures.ADMIN,{'question':'总结2026年9 10 11三个月各项目的活动记录','domain':'contracts'})
        self.assertEqual(self.calls[0][0],'analyze_activity_records');self.assertEqual(self.calls[0][1]['months'],['2026-09','2026-10','2026-11'])
    def test_plain_year_cases_expand_year_not_all_history(self):
        self.service.query(fixtures.ADMIN,{'question':'今年以来软件问题有哪些','domain':'service'})
        self.assertEqual(len(self.calls[0][1]['months']),12)
    def test_activity_domain_selects_activity_tool_for_short_question(self):
        self.service.query(fixtures.ADMIN,{'question':'总结2026年11月','domain':'activities'})
        self.assertEqual(self.calls[0][0],'analyze_activity_records')
        self.assertEqual(self.calls[0][1]['months'],['2026-11'])
    def test_quoted_activity_project_is_preserved_as_a_filter(self):
        self.service.query(fixtures.ADMIN,{'question':'总结2026年11月售前项目“测试项目甲”的活动记录'})
        self.assertEqual(self.calls[0][1]['project_name'],'测试项目甲')
    def test_unresolved_named_customer_never_queries_all_activity(self):
        result=self.service.query(fixtures.ADMIN,{'question':'测试公司2026年11月的活动记录'})
        self.assertEqual(result['mode'],'clarify');self.assertEqual(self.calls,[])
    def test_activity_ai_sample_scope_is_always_visible(self):
        self.service.caller=Mock(return_value={'来源对象':'activityrecord','匹配活动数':50,'完整扫描':True,'活动记录':[{'内容':'合成原文','活动ID':str(n)} for n in range(50)]})
        self.service.generate=Mock(return_value='测试摘要')
        with patch.dict('os.environ',{'AOI_RAG_API_KEY':'test-only'}):
            result=self.service.query(fixtures.ADMIN,{'question':'总结2026年11月活动记录'})
        self.assertEqual(result['mode'],'ai');self.assertIn('按月份选取的30条近期活动样例',result['scope'])
    def test_exact_adjacent_months_activity_question_queries_both_months(self):
        self.service.query(fixtures.ADMIN,{'question':'总结2026年10月11月的活动记录 有什么值得关注的地方'})
        self.assertEqual(self.calls[0][0],'analyze_activity_records')
        self.assertEqual(self.calls[0][1]['months'],['2026-10','2026-11'])
    def test_activity_plan_does_not_leak_default_aftersales_type(self):
        result=self.service.query(fixtures.ADMIN,{'question':'总结2026年10月11月活动记录','case_type':'售后'})
        self.assertEqual(result['plan']['case_type'],'')
        self.assertNotIn('case_type',self.calls[0][1])
    def test_wrong_activity_scope_is_retried_automatically_without_another_crm_scan(self):
        self.service.caller=Mock(return_value={'来源对象':'activityrecord','匹配活动数':1,'完整扫描':True,'客户名称完整':True,
            '活动记录':[{'活动ID':'901','创建时间':'2026-10-01','内容':'合成记录','关联对象':[{'关联类型':'客户','关联ID':'101','关联名称':'测试客户甲'}]}]})
        self.service.generate=Mock(side_effect=['售后类型口径：仅售后活动。','客户101有推进信号（活动ID 901）。'])
        with patch.dict('os.environ',{'AOI_RAG_API_KEY':'test-only'}):
            result=self.service.query(fixtures.ADMIN,{'question':'总结2026年10月11月活动记录'})
        self.assertEqual(self.service.generate.call_count,2);self.service.caller.assert_called_once()
        self.assertEqual(result['mode'],'ai');self.assertIn('测试客户甲（ID：101）',result['answer'])
        self.assertNotIn('售后类型口径',result['answer'])
    def test_repeated_wrong_ai_scope_keeps_program_verified_report(self):
        self.service.caller=Mock(return_value={'来源对象':'activityrecord','匹配活动数':0,'完整扫描':True,'活动记录':[]})
        self.service.generate=Mock(return_value='售后类型口径：匹配售后活动。')
        with patch.dict('os.environ',{'AOI_RAG_API_KEY':'test-only'}):
            result=self.service.query(fixtures.ADMIN,{'question':'总结2026年10月11月活动记录'})
        self.assertEqual(self.service.generate.call_count,2);self.assertEqual(result['mode'],'retrieval')
        self.assertIn('全部类型',result['answer']);self.assertNotIn('售后类型口径',result['answer'])

@unittest.skipUnless(importlib.util.find_spec('mcp'),'optional MCP dependency')
class SoftwareFilter(unittest.TestCase):
    setUp=case_fixtures.CaseAnalyticsTests.setUp
    row=case_fixtures.CaseAnalyticsTests.row
    def test_category_filter_preserves_all_rows_even_if_description_missing(self):
        self.fields.append({'name':'issue','label':'工单类型（售后）','options':[{'value':1,'label':'软件问题'},{'value':2,'label':'机械问题'}]})
        rows=[{**self.row('9'),'issue':1},{**self.row('8'),'issue':2},{**self.row('7'),'issue':1}]
        self.api.query=Mock(side_effect=[rows,[]])
        from aoi.crm.case_analytics import analyze
        result=analyze(self.api,months=['2026-11'],problem_categories=['软件问题'],list_all=True)
        self.assertEqual(result['匹配工单数'],2);self.assertEqual(len(result['工单']),2)
        self.assertTrue(all(r['售后分类']==['软件问题'] for r in result['工单']))
        self.assertTrue(all(r['问题描述'] is None for r in result['工单']))
    def test_unknown_category_codes_do_not_confirm_zero_software_cases(self):
        self.fields.append({'name':'issue','label':'工单类型（售后）'})
        self.api.query=Mock(side_effect=[[{**self.row('9'),'issue':999}],[]])
        from aoi.crm.case_analytics import analyze
        from aoi.crm.case_report import report
        result=analyze(self.api,months=['2026-11'],problem_categories=['软件问题'],list_all=True)
        self.assertFalse(result['分类筛选可确认'])
        self.assertIn('不能当作该分类的完整总量',report(result,'软件问题全部列下'))

@unittest.skipUnless(importlib.util.find_spec('mcp'),'optional MCP dependency')
class Activity(unittest.TestCase):
    def setUp(self):
        import aoi.crm.server as api
        self.api=SimpleNamespace(**{k:getattr(api,k) for k in ('TZ','numeric_id','page_conditions')})
        self.api.crm_get=Mock(return_value={'data':{'fields':[{'name':'body','label':'活动记录内容'},{'name':'createdAt','label':'创建日期'}, {'name':'origin','label':'来自'}, {'name':'author','label':'发布人'}]}})
        self.api.customer_names=Mock(return_value={})
    def row(self,key,origin):
        return {'id':key,'body':'<p>测试样品已经寄出</p>','createdAt':1793462400000,'origin':origin,'author':{'id':'42','name':'测试员工'}}
    def test_polymorphic_customer_project_and_lead_are_separated(self):
        self.api.query=Mock(side_effect=[[self.row('9',{'id':'100','name':'[客户]客户甲','entityApiKey':'account'}),self.row('8',{'id':'200','name':'[售前项目]项目甲','entityApiKey':'customEntityX__c'}),self.row('7',{'id':'300','name':'[销售线索]线索甲'})],[]])
        from aoi.crm.activity import analyze
        result=analyze(self.api,months=['2026-11'])
        self.assertTrue(result['完整扫描']);self.assertEqual(result['匹配活动数'],2);self.assertEqual(result['未解析客户或项目关联数'],1)
        self.assertEqual({g['关联类型'] for g in result['按关联对象汇总']},{'客户','售前项目'})
        self.assertTrue(all(len(r['关联对象'])==1 for r in result['活动记录']))
    def test_project_filter_does_not_pull_customer_only_history(self):
        self.api.query=Mock(side_effect=[[self.row('9',{'id':'100','name':'[客户]客户甲'}),self.row('8',{'id':'200','name':'[售前项目]项目甲'})],[]])
        from aoi.crm.activity import analyze
        result=analyze(self.api,months=['2026-11'],project_id='200')
        self.assertEqual(result['匹配活动数'],1);self.assertEqual(result['活动记录'][0]['活动ID'],'8')
    def test_name_only_reference_is_not_a_binding(self):
        from aoi.crm.activity import bindings
        self.assertEqual(bindings('[售前项目]项目甲',self.api),[])
        self.assertEqual(bindings({'name':'[售前项目]项目甲'},self.api),[])
    def test_compound_origin_uses_record_data_and_explicit_target_mapping(self):
        from aoi.crm.activity import bindings
        value={'activityRecordFrom_data':101,'activityRecordFrom':1}
        definition={'referenceTo':[{'id':1,'apiKey':'account','label':'客户'}]}
        links=bindings(value,self.api,definition)
        self.assertEqual(links[0]['关联ID'],'101');self.assertEqual(links[0]['关联类型'],'客户')
        self.assertEqual(bindings(value,self.api),[])
        self.assertEqual(bindings({'activityRecordFrom_data':None,'activityRecordFrom':1},self.api,definition),[])
    def test_observed_duplicate_origin_labels_keep_verified_direct_customer(self):
        definitions=self.api.crm_get.return_value['data']['fields']
        definitions[:]=[f for f in definitions if f['name']!='origin']
        definitions.extend([{'name':'activityRecordFrom_compound','label':'来自'},
                            {'name':'activityRecordFrom','label':'来自'},
                            {'name':'dbcRelation26','label':'客户名称'}])
        row={**self.row('9',None),'activityRecordFrom_compound':{'activityRecordFrom_data':101,'activityRecordFrom':1},'activityRecordFrom':1,'dbcRelation26':101}
        self.api.query=Mock(side_effect=[[row],[]]);self.api.customer_names=Mock(return_value={'101':'测试客户甲'})
        from aoi.crm.activity import analyze
        data=analyze(self.api,months=['2026-11'])
        self.assertEqual(data['匹配活动数'],1)
        self.assertEqual(data['活动记录'][0]['关联对象'],[{'关联类型':'客户','关联ID':'101','关联名称':'测试客户甲','名称已解析':True}])
        projection=self.api.query.call_args_list[0].args[1]
        self.assertIn('dbcRelation26',projection);self.assertIn('activityRecordFrom_compound',projection)
    def test_mixed_metadata_and_conflicting_labels_are_not_guessed(self):
        from aoi.crm.activity import bindings
        self.assertEqual(bindings('100',self.api,{'referenceTo':['account','unknownCustom']}),[])
        self.assertEqual(bindings({'id':'100','name':'[售前项目]项目甲','entityApiKey':'account'},self.api),[])
        self.assertEqual(bindings({'id':'0','name':'[客户]客户甲'},self.api),[])
        self.assertEqual(bindings('100',self.api,{'referenceTo':['account']})[0]['关联类型'],'客户')
    def test_missing_required_fields_stops_query(self):
        self.api.crm_get.return_value={'data':{'fields':[{'name':'createdAt','label':'创建日期'}]}};self.api.query=Mock()
        from aoi.crm.activity import analyze
        self.assertTrue(analyze(self.api)['需要确认活动字段']);self.api.query.assert_not_called()
    def test_date_outside_range_stops(self):
        self.api.query=Mock(return_value=[self.row('9',{'id':'100','name':'[客户]客户甲'})])
        from aoi.crm.activity import analyze
        self.assertTrue(analyze(self.api,months=['2026-09'])['日期校验失败'])
    def test_activity_cache_export_replays_relations_without_private_text(self):
        from aoi.crm.replay import export_bundle,run_bundle
        from aoi.crm.order_cache import read,_MEMO
        metadata=self.api.crm_get.return_value
        rows=[self.row('1234567001',{'id':'1234568001','name':'[客户]PRIVATE-CUSTOMER','entityApiKey':'account'}),
              self.row('1234567000',{'id':'1234568002','name':'[售前项目]PRIVATE-PROJECT'})]
        for row in rows:row['body']='PRIVATE-ACTIVITY-TEXT';row['author']={'id':'8001','name':'PRIVATE-AUTHOR'}
        with tempfile.TemporaryDirectory() as root:
            _MEMO.clear()
            read(Path(root)/'private_crm'/'cache'/'1','PRIVATE-TOKEN',tuple(rows[0]),None,Mock(side_effect=[rows,[]]),[],100,object_name='activityrecord',metadata=metadata)
            bundle=export_bundle(Path(root));encoded=json.dumps(bundle,ensure_ascii=False)
            for secret in ('PRIVATE-CUSTOMER','PRIVATE-PROJECT','PRIVATE-ACTIVITY-TEXT','PRIVATE-AUTHOR','PRIVATE-TOKEN','1234568001','1234568002','8001','1234567001','1234567000'):
                self.assertNotIn(secret,encoded)
            result=run_bundle(bundle,'总结2026年11月活动记录',page_size=1)
        data=result['result']['data']
        self.assertTrue(data['完整扫描']);self.assertEqual(data['匹配活动数'],2)
        self.assertEqual({r['关联类型'] for r in data['按关联对象汇总']},{'客户','售前项目'})
    def test_ai_summary_discloses_when_only_recent_samples_fit(self):
        from aoi.crm.activity_report import preview
        rows=[{'内容':'测试正文','活动ID':str(n),'内容已截断':False} for n in range(50)]
        view=preview({'活动记录':rows,'匹配活动数':50,'完整扫描':True})
        self.assertFalse(view['活动原文覆盖']);self.assertEqual(view['原文输入条数'],30)
    def test_customer_id_is_resolved_in_both_group_and_timeline(self):
        self.api.query=Mock(side_effect=[[self.row('9',{'id':'100','entityApiKey':'account'})],[]])
        self.api.customer_names=Mock(return_value={'100':'测试客户甲'})
        from aoi.crm.activity import analyze
        data=analyze(self.api,months=['2026-11'])
        self.assertEqual(data['按关联对象汇总'][0]['关联名称'],'测试客户甲')
        self.assertEqual(data['活动记录'][0]['关联对象'][0]['关联名称'],'测试客户甲')
        self.assertTrue(data['客户名称完整'])
        self.api.customer_names.assert_called_once_with(['100'],known={})
    def test_unavailable_customer_name_keeps_id_and_does_not_join_a_project(self):
        self.api.query=Mock(side_effect=[[self.row('9',{'id':'100','entityApiKey':'account'})],[]])
        from aoi.crm.activity import analyze
        data=analyze(self.api,months=['2026-11'])
        self.assertFalse(data['客户名称完整']);self.assertEqual(data['未解析客户名称数'],1)
        self.assertEqual(data['活动记录'][0]['关联对象'][0]['关联ID'],'100')
        self.assertEqual(data['活动记录'][0]['关联对象'][0]['关联类型'],'客户')
    def test_two_month_scan_counts_and_samples_cover_both_months(self):
        from aoi.crm.activity import analyze
        from aoi.crm.activity_report import preview
        rows=[self.row(str(200-n),{'id':'100','entityApiKey':'account'}) for n in range(40)]
        rows[-1]['createdAt']=int(datetime(2026,10,15,tzinfo=timezone(timedelta(hours=8))).timestamp()*1000)
        self.api.query=Mock(side_effect=[rows,[]])
        data=analyze(self.api,months=['2026-10','2026-11'])
        self.assertEqual([r['匹配活动数'] for r in data['按月活动统计']],[1,39])
        view=preview(data)
        self.assertEqual(view['AI原文样例月份覆盖'],['2026-10','2026-11'])
        self.assertEqual(view['原文输入条数'],30);self.assertFalse(view['活动原文覆盖'])
