from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
import zipfile
from aoi.operations.backup import create_backup, verify_backup


def hashed(path):return hashlib.sha256(path.read_bytes()).hexdigest()


class RuntimeBackupTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.data=self.root/'runtime';self.data.mkdir()
        self.repo=self.root/'code';self.repo.mkdir();(self.repo/'version.json').write_text('{"version":"test"}')
        self.output=self.root/'backups'/'full.zip'
        for name in ('aoi.db','rag/qa.sqlite3','private_knowledge/vault.sqlite3'):
            p=self.data/name;p.parent.mkdir(parents=True,exist_ok=True)
            with closing(sqlite3.connect(p)) as c:
                c.execute('CREATE TABLE records(id INTEGER PRIMARY KEY,value TEXT)')
                c.execute('INSERT INTO records(value) VALUES(?)',('PRIVATE-DATA',));c.commit()
        (self.data/'uploads').mkdir();(self.data/'uploads'/'image.bmp').write_bytes(b'ORIGINAL-IMAGE')

    def run_backup(self,**kwargs):return create_backup(self.data,self.output,self.repo,server_stopped=True,**kwargs)

    def test_full_backup_verifies_all_modules_and_originals_unchanged(self):
        before={str(p):hashed(p) for p in self.data.rglob('*') if p.is_file()}
        result=self.run_backup()
        self.assertTrue(result['verified']);self.assertEqual(result['file_count'],4)
        self.assertEqual(len(result['sqlite_snapshots']),3)
        self.assertEqual(verify_backup(self.output)['file_count'],4)
        self.assertEqual(before,{str(p):hashed(p) for p in self.data.rglob('*') if p.is_file()})
        with zipfile.ZipFile(self.output) as z:
            self.assertEqual(z.read('data/uploads/image.bmp'),b'ORIGINAL-IMAGE')
            manifest=json.loads(z.read('backup-manifest.json'))
            self.assertEqual(manifest['application_version'],'test')
        with self.assertRaises(FileExistsError):self.run_backup()

    def test_wal_records_are_consolidated_without_modifying_source(self):
        connection=sqlite3.connect(self.data/'aoi.db');self.addCleanup(connection.close)
        connection.execute('PRAGMA journal_mode=WAL');connection.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        connection.execute('INSERT INTO records(value) VALUES(?)',('NEW-WAL',));connection.commit()
        before={str(p):hashed(p) for p in self.data.rglob('*') if p.is_file()}
        self.run_backup()
        with zipfile.ZipFile(self.output) as z:
            self.assertNotIn('data/aoi.db-wal',z.namelist())
            target=self.root/'snapshot.db';target.write_bytes(z.read('data/aoi.db'))
        with closing(sqlite3.connect(target)) as c:self.assertEqual(c.execute('SELECT COUNT(*) FROM records').fetchone()[0],2)
        self.assertEqual(before,{str(p):hashed(p) for p in self.data.rglob('*') if p.is_file()})

    def test_destination_and_stop_guards(self):
        with self.assertRaises(ValueError):create_backup(self.data,self.output,self.repo)
        for output in (self.data/'bad.zip',self.repo/'bad.zip'):
            with self.assertRaises(ValueError):create_backup(self.data,output,self.repo,True)
        self.assertFalse(self.output.exists())

    def test_changing_source_aborts_without_publishing(self):
        def progress(message):
            if message.startswith('创建SQLite'):(self.data/'uploads'/'image.bmp').write_bytes(b'CHANGED')
        with self.assertRaises(ValueError):self.run_backup(progress=progress)
        self.assertFalse(self.output.exists())

    def test_tamper_crc_valid_replacement_and_extra_entries_rejected(self):
        self.run_backup()
        tampered=self.root/'tampered.zip'
        with zipfile.ZipFile(self.output) as source,zipfile.ZipFile(tampered,'w') as target:
            for info in source.infolist():target.writestr(info,b'ALTERED' if info.filename=='data/uploads/image.bmp' else source.read(info))
        with self.assertRaises(ValueError):verify_backup(tampered)
        with zipfile.ZipFile(self.output,'a') as target:target.writestr('data/extra.txt','UNLISTED')
        with self.assertRaises(ValueError):verify_backup(self.output)

    def test_symlinks_are_not_followed(self):
        try:(self.data/'linked').symlink_to(self.repo,target_is_directory=True)
        except OSError:self.skipTest('No symlink support')
        with self.assertRaises(ValueError):self.run_backup()
