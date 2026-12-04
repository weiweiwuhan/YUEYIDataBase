"""Upgrade an isolated pre-feature database twice, preserving records and links."""
from aoi.paths import PROJECT_ROOT
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

class FeatureMigrationTests(unittest.TestCase):
    def test_v17_upgrade_adds_evidence_fields_without_changing_links(self):
        code='\nimport aoi.web.app as app\napp.initialize();c=app.connect()\napp.save(c,\'model_tests\',{\'id\':8,\'name\':\'旧测试\',\'model_name\':\'模型A\'})\napp.save(c,\'technical_experiences\',{\'id\':9,\'name\':\'旧经验\',\'content\':\'原始经验\'})\nc.execute(\'DROP TABLE knowledge_links\')\nc.execute(\'CREATE TABLE knowledge_links (id INTEGER PRIMARY KEY,source_table TEXT,source_id INTEGER,relation TEXT,target_table TEXT,target_id INTEGER,conditions TEXT,confirmation_status TEXT,evidence_test_id INTEGER REFERENCES model_tests(id),created_by TEXT,created_at TEXT,updated_by TEXT,updated_at TEXT)\')\nc.execute("INSERT INTO knowledge_links (id,source_table,source_id,relation,target_table,target_id,conditions) VALUES (17,\'technical_experiences\',9,\'测试依据\',\'model_tests\',8,\'原始条件\')")\nc.commit();c.close()\napp.initialize();app.initialize();c=app.connect()\nrow=dict(c.execute(\'SELECT * FROM knowledge_links WHERE id=17\').fetchone())\nassert row[\'conditions\']==\'原始条件\' and row[\'source_id\']==9 and row[\'target_id\']==8\nassert row[\'evidence_document_id\'] is None and row[\'evidence_locator\'] is None\nassert not c.execute(\'PRAGMA foreign_key_check\').fetchall()\nc.close()\n'
        with tempfile.TemporaryDirectory() as data:
            env=dict(os.environ,AOI_DATA=data,DB_ENGINE='sqlite',PYTHONDONTWRITEBYTECODE='1')
            result=subprocess.run([sys.executable,'-c',code],cwd=PROJECT_ROOT,env=env,capture_output=True)
            self.assertEqual(result.returncode,0,result.stderr.decode())

    def test_incremental_upgrade_preserves_legacy_data(self):
        code="\nimport aoi.web.app as app\napp.initialize()\nc=app.connect()\nproject=app.save(c,'projects',{'code':'P','name':'旧项目'})\ntest=app.save(c,'model_tests',{'name':'旧测试','model_name':'旧模型','yield_rate':99})\ndoc=app.save(c,'technical_agreements',{'project_id':project,'name':'旧协议','code':'DOC'})\naid=app.save(c,'assets',{'asset_type':'document','file_name':'old.pdf','storage_mode':'file','status':'available'})\nlink=app.save(c,'agreement_files',{'agreement_id':doc,'asset_id':aid})\nfor field in ('test_module','test_method','expected_result','actual_result'):\n    c.execute('ALTER TABLE model_tests DROP COLUMN '+field)\nc.execute('ALTER TABLE technical_agreements DROP COLUMN document_type')\nc.commit();c.close()\napp.initialize();app.initialize()\nc=app.connect()\nassert dict(c.execute('SELECT * FROM model_tests WHERE id=?',(test,)).fetchone())['test_module']=='大模型测试'\nassert c.execute('SELECT yield_rate FROM model_tests WHERE id=?',(test,)).fetchone()[0]==99\nassert c.execute('SELECT document_type FROM technical_agreements WHERE id=?',(doc,)).fetchone()[0]=='技术协议'\nassert c.execute('SELECT asset_id FROM agreement_files WHERE id=?',(link,)).fetchone()[0]==aid\nassert not c.execute('PRAGMA foreign_key_check').fetchall()\nc.close()\n"
        with tempfile.TemporaryDirectory() as data:
            env=dict(os.environ,AOI_DATA=data,DB_ENGINE='sqlite',PYTHONDONTWRITEBYTECODE='1')
            subprocess.run([sys.executable,'-c',code],cwd=PROJECT_ROOT,env=env,check=True,capture_output=True)

    def test_v16_upgrade_promotes_attachments_and_categorizes_existing_files(self):
        code='\nimport aoi.web.app as app, sqlite3\nfrom pathlib import Path\nc=app.connect();c.executescript(Path(\'tests/fixtures/schema_v1_6.sqlite.sql\').read_text())\nc.execute("INSERT INTO technical_experiences (id,name,content) VALUES (1,\'旧经验\',\'原始步骤\')")\nfor aid,name,body in [(1,\'旧规范.pdf\',b\'%PDF-preserved\'),(2,\'旧视频.mp4\',b\'video-preserved\')]:\n    rel=\'old-uuid-\'+name;(app.UPLOADS/rel).write_bytes(body)\n    c.execute("INSERT INTO assets (id,asset_type,file_name,storage_mode,relative_path,status) VALUES (?,\'document\',?,\'file\',?,\'available\')",(aid,name,rel))\n    c.execute(\'INSERT INTO technical_experience_files (experience_id,asset_id) VALUES (1,?)\',(aid,))\nc.commit();c.close()\napp.initialize();app.initialize()\nc=app.connect()\nassert c.execute(\'SELECT count(*) FROM technical_agreements\').fetchone()[0]==1\nassert c.execute(\'SELECT count(*) FROM videos\').fetchone()[0]==1\nassert c.execute(\'SELECT count(*) FROM technical_experience_files\').fetchone()[0]==2\nassert c.execute(\'SELECT project_id FROM technical_agreements\').fetchone()[0] is None\nfor aid,kind,body in [(1,\'documents\',b\'%PDF-preserved\'),(2,\'videos\',b\'video-preserved\')]:\n    a=c.execute(\'SELECT * FROM assets WHERE id=?\',(aid,)).fetchone()\n    assert a[\'relative_path\'].startswith(kind+\'/\')\n    assert Path(a[\'relative_path\']).name==a[\'file_name\']\n    assert (app.UPLOADS/a[\'relative_path\']).read_bytes()==body\nassert not c.execute(\'PRAGMA foreign_key_check\').fetchall()\nc.close()\n'
        with tempfile.TemporaryDirectory() as data:
            env=dict(os.environ,AOI_DATA=data,DB_ENGINE='sqlite',PYTHONDONTWRITEBYTECODE='1')
            result=subprocess.run([sys.executable,'-c',code],cwd=PROJECT_ROOT,env=env,capture_output=True)
            self.assertEqual(result.returncode,0,result.stderr.decode())

if __name__=='__main__':unittest.main()
