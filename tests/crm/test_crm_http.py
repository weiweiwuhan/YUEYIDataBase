"""Isolated CRM API authorization and mock-data flow, no real CRM connection."""
from aoi.paths import PROJECT_ROOT
import http.cookiejar
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
import aoi.security.auth as auth

ROOT=PROJECT_ROOT
BOOTSTRAP="\nimport aoi.web.app as app\nfrom aoi.crm.service import CRMService\napp.CRM_ENGINE=CRMService(app.DATA,caller=lambda tool,args:{'工单':[{'工单编号':'FAKE1'}],'还有下一页':False})\napp.main()\n"

class CRMHTTPTests(unittest.TestCase):
    def test_admin_only_end_to_end_and_private_headers(self):
        with tempfile.TemporaryDirectory() as tmp:
            data=Path(tmp)
            with sqlite3.connect(data/'aoi.db') as db:
                auth.initialize(db,lambda c,q,args=():c.execute(q,args),False)
                for role in ('admin','editor'):
                    db.execute('INSERT INTO app_users (username,password_hash,role) VALUES (?,?,?)',(role,auth.password_hash('temporary-crm-password'),role))
            with socket.socket() as probe:
                probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
            env={**os.environ,'AOI_DATA':str(data),'DB_ENGINE':'sqlite','HOST':'127.0.0.1','AOI_RAG_API_KEY':'','AOI_RAG_LOCAL':'0','PYTHONDONTWRITEBYTECODE':'1'}
            env.pop('AOI_SECURE_COOKIE',None)
            with tempfile.TemporaryFile() as log:
                proc=subprocess.Popen([sys.executable,'-c',BOOTSTRAP,'--no-browser','--port',str(port)],cwd=ROOT,env=env,stdout=log,stderr=log)
                try:
                    base=f'http://127.0.0.1:{port}'
                    def client():return urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
                    guest,editor,admin=client(),client(),client()
                    def request(opener,path,payload=None):
                        return opener.open(urllib.request.Request(base+path,data=json.dumps(payload).encode() if payload is not None else None,headers={'Content-Type':'application/json','X-AOI-Client':'local-v1'}),timeout=10)
                    deadline=time.monotonic()+20
                    while True:
                        try:
                            with request(guest,'/api/state'):break
                        except OSError:
                            if time.monotonic()>deadline or proc.poll() is not None:raise
                            time.sleep(.05)
                    for opener,name in ((editor,'editor'),(admin,'admin')):
                        with request(opener,'/api/auth/login',{'username':name,'password':'temporary-crm-password'}):pass
                    for opener in (guest,editor):
                        for path,payload in (('/api/crm/status',None),('/api/crm/types',None),('/api/crm/settings',None),('/api/crm/settings',{'aftersales_type_ids':['7']}),('/api/crm/query',{'question':'总结11月售后'})):
                            with self.assertRaises(urllib.error.HTTPError) as caught:request(opener,path,payload)
                            self.assertEqual(caught.exception.code,403);caught.exception.close()
                    with request(admin,'/api/crm/status') as response:
                        self.assertIn('private',response.headers['Cache-Control'])
                        self.assertEqual(response.headers['Referrer-Policy'],'no-referrer')
                    with request(admin,'/api/crm/query',{'question':'查2026年11月售后'}) as response:
                        result=json.load(response)
                    self.assertEqual(result['tool'],'analyze_service_cases')
                    self.assertEqual(result['data']['工单'][0]['工单编号'],'FAKE1')
                    with request(admin,'/api/crm/settings',{'aftersales_type_ids':['7']}) as response:
                        self.assertEqual(json.load(response)['aftersales_type_ids'],['7'])
                    with request(admin,'/api/crm/settings') as response:
                        self.assertEqual(json.load(response)['source'],'本机保存')
                    with request(guest,'/api/state') as response:
                        self.assertNotIn('FAKE1',response.read().decode())
                finally:
                    proc.terminate()
                    try:proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:proc.kill();proc.wait()
