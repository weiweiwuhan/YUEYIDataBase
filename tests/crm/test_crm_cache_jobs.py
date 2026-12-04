from aoi.paths import PROJECT_ROOT
import os
import tempfile
import time
import unittest
from unittest.mock import Mock, patch
import aoi.crm.order_cache as cache
from aoi.crm.jobs import CRMJobs
import tests.crm.test_crm as fixtures
ADMIN=fixtures.ADMIN

class CacheTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);cache._MEMO.clear()
        self.env=patch.dict(os.environ,{'AOI_CRM_CACHE_TTL_SECONDS':'0'});self.env.start();self.addCleanup(self.env.stop)
        self.fields=('id','createdAt','modifiedAt','amount')
    def read(self,fetch,token='fake-token'):
        return cache.read(self.tmp.name,token,self.fields,'modifiedAt',fetch,['createdAt >= 10'],50)
    def test_full_then_incremental_updates_existing_record_and_new(self):
        fetch=Mock(side_effect=[[{'id':'9','createdAt':11,'amount':10}],[]])
        self.assertEqual(self.read(fetch)[0][0]['amount'],10)
        cache._MEMO.clear()
        fetch=Mock(side_effect=[[{'id':'9','createdAt':11,'amount':20},{'id':'10','createdAt':12,'amount':30}],[]])
        rows,info=self.read(fetch)
        self.assertEqual([r['amount'] for r in rows],[30,20]);self.assertEqual(info['同步方式'],'incremental')
        self.assertIn('modifiedAt >=',fetch.call_args.args[2][0])
    def test_sync_failure_rolls_back_and_does_not_serve_stale(self):
        self.read(Mock(side_effect=[[{'id':'9','createdAt':11}],[]]))
        cache._MEMO.clear()
        with self.assertRaises(RuntimeError):self.read(Mock(side_effect=RuntimeError('network')))
        cache._MEMO.clear()
        rows,_=self.read(Mock(return_value=[]));self.assertEqual(len(rows),1)
    def test_token_isolation_and_daily_reconciliation(self):
        self.read(Mock(side_effect=[[{'id':'9','createdAt':11}],[]]))
        rows,_=self.read(Mock(return_value=[]),token='different-token');self.assertEqual(rows,[])
        cache._MEMO.clear()
        with patch('aoi.crm.order_cache.time.time',return_value=time.time()+90000):
            rows,info=self.read(Mock(return_value=[]))
        self.assertEqual(rows,[]);self.assertEqual(info['同步方式'],'full')
    def test_same_job_reuses_sync_across_process_calls(self):
        with patch.dict(os.environ,{'AOI_CRM_CACHE_RUN':'job1'}):
            self.read(Mock(return_value=[]));cache._MEMO.clear()
            fetch=Mock(side_effect=AssertionError('should use snapshot'));self.read(fetch);fetch.assert_not_called()
    def test_conditions_reject_unrecognized_and_filter_locally(self):
        self.assertTrue(cache.matches({'name':'Test SO'},["(name like '%test%')"]))
        with self.assertRaises(ValueError):cache.matches({},['unknown SQL'])

class JobTests(unittest.TestCase):
    setUp=fixtures.CRMTests.setUp
    def test_job_finishes_and_is_owner_scoped(self):
        job=self.service.jobs.start(ADMIN,{'question':'你好'})
        for _ in range(100):
            result=self.service.jobs.get(ADMIN,job['job_id'])
            if result['status']!='running':break
            time.sleep(.01)
        self.assertEqual(result['status'],'done');self.assertTrue(result['events'])
        with self.assertRaises(ValueError):self.service.jobs.get({'id':9,'role':'admin'},job['job_id'])
        with self.assertRaises(PermissionError):self.service.jobs.get({'role':'editor'},job['job_id'])
    def test_collect_reads_all_pages_without_user_cursor(self):
        self.service.caller=Mock(side_effect=[{'合同':[{'合同ID':'9'}],'还有下一页':True,'下一页游标':'9'}, {'合同':[{'合同ID':'8'}],'还有下一页':False}])
        data=self.service.collect('list_contracts',{'page_size':50})
        self.assertTrue(data['完整扫描']);self.assertEqual(len(data['合同']),2)
