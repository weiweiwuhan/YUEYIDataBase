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
