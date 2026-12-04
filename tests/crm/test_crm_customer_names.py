from aoi.paths import PROJECT_ROOT
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch
from aoi.crm.customer_cache import resolve


class CustomerCache(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        env=patch.dict(os.environ,{'AOI_CRM_CUSTOMER_NAME_TTL_SECONDS':'300','AOI_CRM_CACHE_REFRESH':'0','AOI_CRM_CACHE_FORCE_FULL':'0'})
        env.start();self.addCleanup(env.stop)
    def test_rephrased_question_reuses_names_but_new_ids_are_looked_up(self):
        lookup=Mock(return_value={'101':'测试客户甲'})
        self.assertEqual(resolve(self.tmp.name,'TOKEN-A',['101'],{},lookup),{'101':'测试客户甲'})
        lookup.reset_mock();lookup.return_value={'102':'测试客户乙'}
        names=resolve(self.tmp.name,'TOKEN-A',['101','102'],{},lookup)
        self.assertEqual(names,{'101':'测试客户甲','102':'测试客户乙'})
        self.assertEqual(lookup.call_args.args[0],['102'])
        self.assertNotIn('TOKEN-A',str(list(Path(self.tmp.name).iterdir())))
    def test_authorization_and_administrator_directories_are_isolated(self):
        resolve(Path(self.tmp.name)/'one','TOKEN-A',['101'],{},Mock(return_value={'101':'测试客户甲'}))
        for directory,token in [(Path(self.tmp.name)/'one','TOKEN-B'),(Path(self.tmp.name)/'two','TOKEN-A')]:
            lookup=Mock(return_value={});self.assertEqual(resolve(directory,token,['101'],{},lookup),{});lookup.assert_called_once()
    def test_expired_names_are_not_silently_returned_after_lookup_failure(self):
        with patch('aoi.crm.customer_cache.time.time',return_value=1000):resolve(self.tmp.name,'TOKEN-A',['101'],{},Mock(return_value={'101':'旧测试名称'}))
        with patch('aoi.crm.customer_cache.time.time',return_value=1301):
            self.assertEqual(resolve(self.tmp.name,'TOKEN-A',['101'],{},Mock(return_value={})),{})
    def test_latest_refresh_bypasses_name_cache(self):
        resolve(self.tmp.name,'TOKEN-A',['101'],{},Mock(return_value={'101':'旧测试名称'}))
        with patch.dict(os.environ,{'AOI_CRM_CACHE_REFRESH':'1'}):
            self.assertEqual(resolve(self.tmp.name,'TOKEN-A',['101'],{},Mock(return_value={'101':'新测试名称'})),{'101':'新测试名称'})
    def test_unknown_names_are_not_negative_cached_or_guessed(self):
        resolve(self.tmp.name,'TOKEN-A',['101'],{},Mock(return_value={}))
        lookup=Mock(return_value={'101':'测试客户甲','999':'不属于请求的客户'})
        self.assertEqual(resolve(self.tmp.name,'TOKEN-A',['101'],{},lookup),{'101':'测试客户甲'})
        lookup.assert_called_once()


@unittest.skipUnless(importlib.util.find_spec('mcp'),'optional MCP dependency')
class NameAPI(unittest.TestCase):
    def test_shared_customer_resolver_uses_private_cache(self):
        import aoi.crm.server as api
        with tempfile.TemporaryDirectory() as root,patch.dict(os.environ,{'AOI_CRM_CACHE_DIR':root,'AOI_CRM_CACHE_TTL_SECONDS':'300','AOI_CRM_CACHE_REFRESH':'0','AOI_CRM_CACHE_FORCE_FULL':'0'}),patch.object(api,'load_token',return_value='TEST-TOKEN'),patch.object(api,'query',return_value=[{'id':'101','accountName':'测试客户甲'}]) as query:
            self.assertEqual(api.customer_names(['101']),{'101':'测试客户甲'})
            self.assertEqual(api.customer_names(['101']),{'101':'测试客户甲'})
            query.assert_called_once()
    def test_short_api_responses_continue_for_remaining_requested_ids(self):
        import aoi.crm.server as api
        with patch.object(api,'query',side_effect=[[{'id':'101','accountName':'测试客户甲'}],[{'id':'102','accountName':'测试客户乙'}]]) as query:
            result=api.lookup_customer_names(['101','102'])
        self.assertEqual(result,{'101':'测试客户甲','102':'测试客户乙'})
        self.assertEqual(query.call_count,2)
        self.assertEqual(query.call_args.args[2],['id = 102'])
