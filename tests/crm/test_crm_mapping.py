from aoi.paths import PROJECT_ROOT
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import tests.crm.test_crm as fixtures

class CRMMappingTests(unittest.TestCase):
    setUp=fixtures.CRMTests.setUp

    def test_settings_admin_validation_persistence_and_restart(self):
        for user in (None,{'role':'editor'}):
            with self.assertRaises(PermissionError):self.service.save_settings(user,{'aftersales_type_ids':['7']})
            with self.assertRaises(PermissionError):self.service.settings(user)
        for ids in ('7',['0'],['7 or 1=1'],[7],['7']*21):
            with self.subTest(ids=ids),self.assertRaises(ValueError):self.service.save_settings(fixtures.ADMIN,{'aftersales_type_ids':ids})
        result=self.service.save_settings(fixtures.ADMIN,{'aftersales_type_ids':['7','8','7']})
        self.assertEqual(result['aftersales_type_ids'],['7','8'])
        from aoi.crm.service import CRMService
        restarted=CRMService(self.temp.name,caller=lambda *args:{})
        self.assertEqual(restarted.settings(fixtures.ADMIN)['aftersales_type_ids'],['7','8'])
        with patch('aoi.crm.service.call',return_value={}) as call:
            restarted._call('summarize_monthly_cases',{'month':'2026-11'})
        self.assertEqual(call.call_args.kwargs['aftersales_ids'],['7','8'])
        self.assertFalse(list(self.service.settings_path.parent.glob('tmp*')))

    def test_invalid_saved_settings_do_not_silently_widen_query(self):
        self.service.settings_path.write_text('{invalid',encoding='utf-8')
        with self.assertRaises(ValueError):self.service._call('list_monthly_cases',{'month':'2026-11'})

    def test_local_settings_override_environment_and_reset_uses_environment(self):
        with patch.dict('os.environ',{'AOI_CRM_AFTERSALES_TYPE_IDS':'9'}):
            self.assertEqual(self.service.settings(fixtures.ADMIN)['aftersales_type_ids'],['9'])
            self.service.save_settings(fixtures.ADMIN,{'aftersales_type_ids':['7']})
            self.assertEqual(self.service.settings(fixtures.ADMIN)['aftersales_type_ids'],['7'])
            self.service.save_settings(fixtures.ADMIN,{'aftersales_type_ids':[]})
            self.assertEqual(self.service.settings(fixtures.ADMIN)['aftersales_type_ids'],['9'])

    def test_type_picker_preserves_saved_ids_missing_from_discovery(self):
        self.service.save_settings(fixtures.ADMIN,{'aftersales_type_ids':['7']})
        self.service.caller=lambda *args:{'业务类型':[{'id':'8','name':'其他类型'}]}
        data=self.service.types(fixtures.ADMIN)
        self.assertEqual({item['id'] for item in data['业务类型']},{'7','8'})
        saved=next(item for item in data['业务类型'] if item['id']=='7')
        self.assertFalse(saved['接口提供名称'])

    def test_multi_step_query_uses_one_mapping_snapshot(self):
        self.service.save_settings(fixtures.ADMIN,{'aftersales_type_ids':['7']})
        self.service.caller=self.service._call
        plan={'intent':'execute','steps':[{'mode':'summary','month':'2026-10'},{'mode':'summary','month':'2026-11'}]}
        replies=iter([json.dumps(plan),'测试总结'])
        seen=[]
        def call(tool,args,aftersales_ids=None):
            seen.append(aftersales_ids)
            if len(seen)==1:self.service.save_settings(fixtures.ADMIN,{'aftersales_type_ids':['8']})
            return {'完整扫描':True,'月度总量':0}
        with patch.dict('os.environ',{'AOI_RAG_API_KEY':'test-only-key'}),patch('aoi.crm.service.call',side_effect=call):
            self.service.generate=lambda messages:next(replies)
            self.service.query(fixtures.ADMIN,{'question':'比较10月和11月售后'})
        self.assertEqual(seen,[['7'],['7']]);self.assertEqual(self.service._saved_ids(),['8'])
        self.assertFalse(hasattr(self.service.type_context,'ids'))

    def test_unconfigured_type_is_actionable_without_ai_summary(self):
        self.service.caller=lambda *args:{'需要确认业务类型':True,'可选业务类型':['未命名类型（ID:7）']}
        with patch.dict('os.environ',{'AOI_RAG_API_KEY':'test-only-key','AOI_CRM_AFTERSALES_TYPE_IDS':''}):
            with patch.object(self.service,'generate') as generate:
                result=self.service.query(fixtures.ADMIN,{'question':'总结11月售后','mode':'summary','month':'2026-11'})
        generate.assert_not_called()
        self.assertEqual(result['mode'],'clarify');self.assertEqual(result['action'],'configure_aftersales')
        self.assertIn('只打开窗口不会保存',result['answer'])
        self.assertFalse(result['data']['售后映射状态']['已配置'])
        self.assertLess(len(result['answer']),200)

    def test_saved_mapping_is_not_reported_as_missing(self):
        self.service.save_settings(fixtures.ADMIN,{'aftersales_type_ids':['7']})
        self.service.caller=lambda *args:{'需要确认业务类型':True}
        result=self.service.query(fixtures.ADMIN,{'question':'总结11月售后','mode':'summary','month':'2026-11'})
        self.assertTrue(result['data']['售后映射状态']['已配置'])
        self.assertEqual(result['data']['售后映射状态']['类型ID'],['7'])
        self.assertIn('映射已存在',result['answer'])
        self.assertNotIn('尚未保存',result['answer'])
        self.assertFalse(hasattr(self.service.type_context,'ids'))
