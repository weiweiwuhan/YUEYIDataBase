"""Recovery must preserve the originals, include WAL, and never apply a stash."""
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import unittest
from aoi.cli.recover_data import inspect_database, inspect_stashes, discover, digest


class RecoveryTests(unittest.TestCase):
    def test_wal_records_visible_and_original_family_unchanged(self):
        with tempfile.TemporaryDirectory() as temporary:
            path=Path(temporary)/'aoi.db'
            connection=sqlite3.connect(path)
            connection.execute('PRAGMA journal_mode=WAL')
            connection.execute('CREATE TABLE projects(id INTEGER PRIMARY KEY,name TEXT)')
            connection.execute("INSERT INTO projects VALUES(1,'PRIVATE-BUSINESS')")
            connection.commit()
            connection.execute('PRAGMA wal_checkpoint(TRUNCATE)')
            connection.execute("INSERT INTO projects VALUES(2,'PRIVATE-NEW')")
            connection.commit()
            family=list(Path(temporary).glob('aoi.db*'))
            before={str(p):digest(p) for p in family}
            report=inspect_database(path)
            self.assertTrue(report['可读取'])
            self.assertTrue(report['复制期间文件稳定'])
            self.assertEqual(report['记录数量']['projects'],2)
            self.assertEqual(before,{str(p):digest(p) for p in family})
            self.assertNotIn('PRIVATE',str(report))
            connection.close()

    def test_missing_and_invalid_file_not_repaired_or_created(self):
        with tempfile.TemporaryDirectory() as temporary:
            path=Path(temporary)/'missing.db'
            self.assertFalse(inspect_database(path)['可读取'])
            self.assertFalse(path.exists())
            path.write_bytes(b'bad database')
            self.assertFalse(inspect_database(path)['可读取'])
            self.assertEqual(path.read_bytes(),b'bad database')

    def test_stash_extract_preserves_worktree_and_refs(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);repo=root/'repo';repo.mkdir()
            def git(*args):
                return subprocess.check_output(['git','-C',str(repo),*args],stderr=subprocess.PIPE)
            git('init');git('config','user.name','Recovery test');git('config','user.email','test@example.invalid')
            data=repo/'data';data.mkdir();path=data/'aoi.db'
            with sqlite3.connect(path) as c:
                c.execute('CREATE TABLE projects(id INTEGER PRIMARY KEY)')
            git('add','.');git('commit','-m','old baseline')
            with sqlite3.connect(path) as c:c.execute('INSERT INTO projects VALUES(1)')
            git('stash','push','-m','local business data')
            ref=git('rev-parse','refs/stash');before=digest(path)
            result=inspect_stashes(repo,root/'exports')
            self.assertTrue(result['业务数据库仍被Git跟踪'])
            self.assertEqual(result['stash数据库'][0]['导出检查']['记录数量']['projects'],1)
            self.assertEqual(inspect_database(path)['记录数量']['projects'],0)
            self.assertEqual(before,digest(path));self.assertEqual(ref,git('rev-parse','refs/stash'))
            with self.assertRaises(FileExistsError):inspect_stashes(repo,root/'exports')
            with self.assertRaises(ValueError):inspect_stashes(repo,repo/'exports')

    def test_scan_deduplicates_and_finds_backup_names(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);(root/'aoi.db.bak').write_bytes(b'not modified')
            (root/'database_backup.zip').write_bytes(b'not extracted')
            dbs,archives,errors=discover([root,root])
            self.assertEqual(len(dbs),1);self.assertEqual(len(archives),1);self.assertFalse(errors)


if __name__=='__main__':unittest.main()
