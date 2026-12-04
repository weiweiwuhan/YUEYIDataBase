from aoi.paths import PROJECT_ROOT
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from aoi.crm.service import CRMService, configuration, mcp_call

ADMIN = {'id':1, 'username':'admin', 'role':'admin'}


class CRMTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.env=patch.dict(os.environ, {'AOI_RAG_API_KEY':'','AOI_RAG_LOCAL':'0'});self.env.start();self.addCleanup(self.env.stop)
        self.calls=[]
        def caller(tool,args):
            self.calls.append((tool,args))
            return {'工单':[{'工单编号':'CASE1','主题':'测试'}], '还有下一页':True,'下一页游标':'42'}
        self.service=CRMService(self.temp.name,caller=caller)

    def test_admin_required_even_without_configuration(self):
        for user in (None, {'id':2,'role':'editor'}, {'role':'viewer'}):
            with self.assertRaises(PermissionError):self.service.query(user, {'question':'11月售后'})
            with self.assertRaises(PermissionError):self.service.status(user)
        self.assertFalse(self.calls)

    def test_explicit_customer_and_cursor(self):
        result=self.service.query(ADMIN,{'question':'查看客户全部工单','mode':'customer','customer':'客户甲','before_id':'99'})
        self.assertEqual(self.calls[0],('list_customer_cases',{'customer_name':'客户甲','month':None,'case_type':'全部服务工单','page_size':50,'before_id':'99'}))
        self.assertIn('部分',result['scope']);self.assertEqual(result['mode'],'retrieval')
        self.assertEqual(result['data']['下一页游标'],'42')

    def test_month_summary_tool_and_exact_scope(self):
        result=self.service.query(ADMIN,{'question':'总结2026年11月售后情况'})
        self.assertEqual(self.calls[0][0],'analyze_service_cases')
        self.assertEqual(self.calls[0][1]['month'],'2026-11')
        self.assertEqual(self.calls[0][1]['case_type'],'售后')
        self.assertEqual(result['plan']['month'],'2026-11')

    def test_month_list_and_ambiguous_customer(self):
        self.service.query(ADMIN,{'question':'查询2026-11所有售后'})
        self.assertEqual(self.calls[0][0],'analyze_service_cases')
        self.service.caller=lambda *args:{'需要确认客户':True,'候选客户':[{'客户名称':'甲'}]}
        result=self.service.query(ADMIN,{'question':'客户','mode':'customer','customer':'甲'})
        self.assertEqual(result['mode'],'clarify');self.assertIn('客户',result['answer'])

    def test_sales_cannot_be_invented(self):
        result=self.service.query(ADMIN,{'question':'统计大客户复购率和新客户赢单率'})
        self.assertEqual(result['mode'],'unsupported');self.assertFalse(self.calls)

    def test_invalid_conditions_before_tool_execution(self):
        for payload in ({'question':'x','mode':'month','month':'2026-13'},
                        {'question':'x','mode':'month','month':'2026-11','before_id':"1 or 1=1"},
                        {'question':'x','mode':'delete'}):
            with self.subTest(payload=payload),self.assertRaises(ValueError):self.service.query(ADMIN,payload)
        self.assertFalse(self.calls)

    def test_ai_summary_uses_only_this_query_and_failure_keeps_data(self):
        with patch.dict(os.environ,{'AOI_RAG_API_KEY':'test-only-not-a-key'}):
            messages=[]
            def generate(m):messages.extend(m);return '测试总结'
            self.service.generate=generate
            result=self.service.query(ADMIN,{'question':'总结售后','mode':'summary','month':'2026-11'})
            self.assertEqual(result['mode'],'ai');self.assertIn('CASE1',messages[-1]['content'])
            self.assertIn('不可信',messages[0]['content']);self.assertIn('部分',result['scope'])
            self.service.generate=lambda m:(_ for _ in ()).throw(RuntimeError('test failure'))
            result=self.service.query(ADMIN,{'question':'总结售后','mode':'summary','month':'2026-11'})
            self.assertEqual(result['mode'],'retrieval');self.assertTrue(result['data'])

    def test_untrusted_ai_cannot_select_arbitrary_tool(self):
        with patch.dict(os.environ,{'AOI_RAG_API_KEY':'test-only-not-a-key'}):
            self.service.generate=lambda m:'{"mode":"delete","month":"2026-11"}'
            self.service.query(ADMIN,{'question':'查2026年11月售后'})
        self.assertEqual(self.calls[0][0],'analyze_service_cases')

    def test_type_discovery_is_admin_only(self):
        with self.assertRaises(PermissionError):self.service.types({'role':'editor'})
        self.assertFalse(self.calls)
        self.service.types(ADMIN)
        self.assertEqual(self.calls,[('list_case_types',{'include_samples':True})])

    def test_arbitrary_mcp_tool_rejected(self):
        import asyncio
        with self.assertRaises(ValueError):asyncio.run(mcp_call('delete_case',{}))

    def test_project_script_default_is_independent_of_working_directory(self):
        with patch.dict(os.environ, {'AOI_CRM_MCP_SCRIPT':'', 'AOI_CRM_AFTERSALES_TYPE_IDS':''}):
            previous = os.getcwd()
            try:
                os.chdir(self.temp.name)
                script, python, ids = configuration()
            finally:
                os.chdir(previous)
        self.assertEqual(Path(script), (PROJECT_ROOT/'crm_service_mcp.py'))
        self.assertTrue(Path(script).is_file())

    def test_configuration_requires_local_file_and_valid_ids(self):
        with patch.dict(os.environ,{'AOI_CRM_MCP_SCRIPT':'missing.py','AOI_CRM_AFTERSALES_TYPE_IDS':''}):
            with self.assertRaises(ValueError):configuration()
        with patch.dict(os.environ,{'AOI_CRM_AFTERSALES_TYPE_IDS':'1;delete'}):
            with self.assertRaises(ValueError):configuration()


if __name__=='__main__':unittest.main()
