import hashlib
import json
from pathlib import Path
import time
from unittest.mock import patch
import unittest
import tests.http.test_assistant_http as harness
PASSWORD=harness.PASSWORD


class MaintenanceHTTPTests(unittest.TestCase):
    setUp=harness.AssistantHTTPTests.setUp
    stop_server=harness.AssistantHTTPTests.stop_server
    client=staticmethod(harness.AssistantHTTPTests.client)
    api=harness.AssistantHTTPTests.api
    rejected=harness.AssistantHTTPTests.rejected

    def test_admin_only_endpoints_status_and_retrieval_evaluation(self):
        for client in (self.guest,self.editor):
            for path in ('/api/maintenance/status','/api/maintenance/job?id=not-real'):
                self.rejected(403,client,path)
            for path,payload in [('/api/maintenance/inspect',{}),('/api/assistant/retrieval-test',{'question':'相机触发'}),('/api/assistant/evaluate',{'cases':[]})]:
                self.rejected(403,client,path,payload)
        status=self.api(self.admin,'/api/maintenance/status')
        self.assertEqual(Path(status['data_root']),self.data)
        self.assertEqual(status['engine'],'SQLite');self.assertFalse(status['data_inside_project'])
        self.assertEqual(status['counts']['projects'],1)
        self.api(self.admin,'/api/save',{'table':'technical_experiences','record':{'name':'相机触发丢帧','content':'检查相机触发信号、网卡和网线。'}})
        result=self.api(self.admin,'/api/assistant/retrieval-test',{'question':'相机触发丢帧','top_k':5})
        self.assertFalse(result['generation_used']);self.assertTrue(result['results'])
        src=result['results'][0]
        scores=self.api(self.admin,'/api/assistant/evaluate',{'top_k':5,'cases':[{'question':'相机触发丢帧','expected_sources':[{'source_type':src['source_type'],'source_id':src['source_id']}]}]})
        self.assertEqual(scores['hit_rate_at_k'],1);self.assertFalse(scores['generation_used'])
        self.assertEqual(self.api(self.admin,'/api/assistant/history')['conversations'],[])
        self.rejected(400,self.admin,'/api/assistant/evaluate',{'cases':[]})

    def test_background_inspection_reports_candidates_and_never_deletes(self):
        value=hashlib.sha256(b'same').hexdigest()
        for name in ('missing1.txt','missing2.txt'):
            self.api(self.admin,'/api/save',{'table':'assets','record':{'asset_type':'other','file_name':name,'relative_path':name,'storage_mode':'file','file_size':4,'sha256':value,'status':'available'}})
        orphan=self.data/'uploads'/'unreferenced.txt';orphan.write_text('keep')
        job=self.api(self.admin,'/api/maintenance/inspect',{'verify_hashes':True})
        deadline=time.monotonic()+10
        while job['state'] in ('queued','running') and time.monotonic()<deadline:
            time.sleep(.05);job=self.api(self.admin,'/api/maintenance/job?id='+job['id'])
        self.assertEqual(job['state'],'done',job)
        self.assertEqual(job['percent'],100)
        result=job['result'];self.assertEqual(result['issue_counts']['missing_file'],2)
        self.assertEqual(result['duplicate_group_count'],1)
        self.assertEqual(result['orphan_count'],1)
        self.assertTrue(orphan.is_file())
        self.assertEqual(len(self.api(self.admin,'/api/state')['data']['assets']),2)
        self.rejected(400,self.admin,'/api/maintenance/inspect',{'verify_hashes':'yes'})
        self.api(self.admin,'/api/auth/users',{'username':'anotheradmin','password':PASSWORD,'role':'admin'})
        other=self.client();self.api(other,'/api/auth/login',{'username':'anotheradmin','password':PASSWORD})
        self.rejected(400,other,'/api/maintenance/job?id='+job['id'])
