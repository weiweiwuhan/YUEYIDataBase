"""Build an external recovery copy, then exercise its real website login/media."""
import contextlib
import hashlib
import http.cookiejar
import io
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
from PIL import Image
from aoi.paths import PROJECT_ROOT
from aoi.security.auth import initialize, password_hash
from aoi.storage.schema import ddl
from aoi.cli.recover_data import digest, prepare_data

PASSWORD = 'original-recovery-password'


class PrepareRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        root = Path(self.temporary.name)
        self.backup = root/'backup'
        (self.backup/'uploads').mkdir(parents=True)
        with sqlite3.connect(self.backup/'aoi.db') as c:
            c.execute('CREATE TABLE projects(id INTEGER PRIMARY KEY)')
        for suffix in ('-wal', '-shm', '-journal'):
            (self.backup/('aoi.db'+suffix)).write_bytes(b'OLD-DATABASE-SIDECAR')
        (self.backup/'private_knowledge').mkdir()
        (self.backup/'private_knowledge'/'keep.txt').write_bytes(b'KEEP-PRIVATE-COPY')
        (self.backup/'private_knowledge'/'aoi.db').write_bytes(b'KEEP-NESTED-SAME-NAME')
        image = io.BytesIO()
        Image.new('RGB', (8, 6), 'blue').save(image, format='PNG')
        self.image = image.getvalue()
        (self.backup/'uploads'/'original.png').write_bytes(self.image)
        exported = root/'exported';exported.mkdir()
        self.database = exported/'aoi.db'
        with sqlite3.connect(self.database) as c:
            c.executescript(ddl(False))
            initialize(c, lambda connection, query, args=(): connection.execute(query, args), False)
            self.password_hash = password_hash(PASSWORD)
            c.execute('INSERT INTO app_users (id,username,password_hash,role) VALUES(7,?,?,?)', ('original-admin', self.password_hash, 'admin'))
            c.execute('INSERT INTO projects(code,name) VALUES(?,?)', ('RECOVERED-PROJECT','Recovered project'))
            c.execute('INSERT INTO products(code,name) VALUES(?,?)', ('RECOVERED-PRODUCT','Recovered product'))
            c.execute('INSERT INTO assets(asset_type,file_name,relative_path,storage_mode,file_size,sha256,status) VALUES(?,?,?,?,?,?,?)',
                      ('image','original.png','original.png','file',len(self.image),hashlib.sha256(self.image).hexdigest(),'available'))
            c.execute('INSERT INTO images(asset_id,quality_label,annotation_status) VALUES(?,?,?)',(1,'NG','unlabeled'))
        self.expected = digest(self.database)
        self.output = root/'external-runtime'
        self.before = {str(p):digest(p) for p in root.rglob('*') if p.is_file()}

    def prepare(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return prepare_data(self.database, self.backup, self.output, PROJECT_ROOT, self.expected)

    def assert_originals_unchanged(self):
        for path, hashed in self.before.items():self.assertEqual(digest(Path(path)),hashed,path)

    def test_copy_preserves_accounts_and_files_excludes_only_root_old_journals(self):
        report = self.prepare()
        self.assertEqual(report['记录数量']['app_users'],1)
        self.assertEqual(report['数据库快速检查'],'ok')
        self.assertEqual(report['外键异常数'],0)
        self.assertEqual(report['上传资料核对']['缺失文件资源ID'],[])
        self.assertTrue((self.output/'recovery-ready.json').is_file())
        self.assertEqual((self.output/'private_knowledge'/'aoi.db').read_bytes(),b'KEEP-NESTED-SAME-NAME')
        for suffix in ('-wal','-shm','-journal'):
            p = self.output/('aoi.db'+suffix)
            self.assertFalse(p.is_file() and p.read_bytes()==b'OLD-DATABASE-SIDECAR')
        launcher = (self.output/'start-recovered.bat').read_bytes()
        self.assertTrue(launcher.startswith(b'@echo off\r\nsetlocal DisableDelayedExpansion\r\n'))
        self.assertNotIn(b'\\n',launcher)
        self.assertIn(('set "AOI_DATA='+str(self.output)+'"').encode(),launcher)
        with sqlite3.connect(self.output/'aoi.db') as c:
            self.assertEqual(c.execute('SELECT id,password_hash FROM app_users').fetchone(),(7,self.password_hash))
        self.assert_originals_unchanged()

    def test_existing_destination_or_bad_hash_never_overwrites(self):
        self.output.mkdir();(self.output/'sentinel').write_bytes(b'KEEP')
        with self.assertRaises(FileExistsError):self.prepare()
        self.assertEqual((self.output/'sentinel').read_bytes(),b'KEEP')
        with self.assertRaises(ValueError):
            prepare_data(self.database,self.backup,self.output.parent/'not-created',PROJECT_ROOT,'0'*64)
        self.assertFalse((self.output.parent/'not-created').exists())
        self.assert_originals_unchanged()

    def test_protected_paths_refused(self):
        for output in (self.backup/'nested',self.database.parent/'nested',PROJECT_ROOT/'data'/'recovered'):
            with self.assertRaises(ValueError):
                prepare_data(self.database,self.backup,output,PROJECT_ROOT,self.expected)
        self.assert_originals_unchanged()

    def test_missing_upload_stops_launcher_and_keeps_failed_copy(self):
        (self.backup/'uploads'/'original.png').unlink()
        with self.assertRaises(ValueError):self.prepare()
        self.assertFalse((self.output/'start-recovered.bat').exists())
        self.assertFalse((self.output/'recovery-ready.json').exists())
        report=json.loads((self.output/'recovery-verification.json').read_text())
        self.assertEqual(report['上传资料核对']['缺失文件资源ID'],[1])
        self.assertTrue((self.output/'RECOVERY_INCOMPLETE.txt').exists())
        self.assertEqual(digest(self.database),self.expected)

    def test_prepared_copy_starts_real_server_original_password_and_image_work(self):
        self.prepare()
        with socket.socket() as probe:
            probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
        env={**os.environ,'AOI_DATA':str(self.output),'DB_ENGINE':'sqlite','HOST':'127.0.0.1',
             'PYTHONDONTWRITEBYTECODE':'1','AOI_RAG_API_KEY':'','AOI_RAG_LOCAL':'0'}
        env.pop('AOI_SECURE_COOKIE',None)
        with tempfile.TemporaryFile() as log:
            process = subprocess.Popen([sys.executable,str(PROJECT_ROOT/'app.py'),'--no-browser','--port',str(port)],
                                       cwd=self.output.parent,env=env,stdout=log,stderr=log)
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
            def request(path,payload=None):
                body=json.dumps(payload).encode() if payload is not None else None
                r=urllib.request.Request(f'http://127.0.0.1:{port}'+path,data=body,
                                         headers={'X-AOI-Client':'local-v1','Content-Type':'application/json'})
                return opener.open(r,timeout=5)
            try:
                deadline=time.monotonic()+15
                while True:
                    try:
                        with request('/api/state') as response:state=json.load(response)
                        break
                    except (OSError,urllib.error.URLError):
                        if process.poll() is not None or time.monotonic()>deadline:
                            log.seek(0);self.fail(log.read().decode(errors='replace'))
                        time.sleep(.05)
                self.assertEqual(len(state['data']['projects']),1)
                with request('/api/auth/login',{'username':'original-admin','password':PASSWORD}) as response:
                    self.assertTrue(json.load(response)['ok'])
                with request('/api/state') as response:state=json.load(response)
                self.assertEqual(state['auth']['id'],7)
                self.assertEqual(state['auth']['role'],'admin')
                with request('/api/media?id=1&mode=original') as response:
                    self.assertEqual(response.read(),self.image)
                self.assert_originals_unchanged()
            finally:
                process.terminate()
                try:process.wait(timeout=5)
                except subprocess.TimeoutExpired:process.kill();process.wait()


if __name__=='__main__':unittest.main()
