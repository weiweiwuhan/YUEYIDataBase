"""Verify archive failures restore both database paths and original files."""
from aoi.paths import PROJECT_ROOT
import os,subprocess,sys,tempfile,unittest
from pathlib import Path
class CatalogStorageTests(unittest.TestCase):
    def test_conflicting_destination_rolls_back_all_prior_moves(self):
        code="\nimport aoi.web.app as app\nfrom pathlib import Path\napp.initialize();c=app.connect()\nfor name in ('first.png','second.png'):\n    (app.UPLOADS/('legacy-'+name)).write_bytes(name.encode())\n    app.save(c,'assets',{'asset_type':'image','file_name':name,'storage_mode':'file','relative_path':'legacy-'+name,'status':'available'})\nc.commit();c.close()\nconflict=app.UPLOADS/'images'/'2'/'second.png';conflict.parent.mkdir(parents=True);conflict.write_bytes(b'preserve-existing')\ntry:app.initialize()\nexcept ValueError as e:assert '归档目标已有文件' in str(e)\nelse:raise AssertionError('Expected archive conflict')\nc=app.connect()\nfor row in c.execute('SELECT * FROM assets').fetchall():\n    assert row['relative_path']=='legacy-'+row['file_name']\n    assert (app.UPLOADS/row['relative_path']).read_bytes()==row['file_name'].encode()\nassert conflict.read_bytes()==b'preserve-existing'\nassert not (app.UPLOADS/'images'/'1'/'first.png').exists()\nc.close()\n"
        with tempfile.TemporaryDirectory() as data:
            result=subprocess.run([sys.executable,'-c',code],cwd=PROJECT_ROOT,env=dict(os.environ,AOI_DATA=data,DB_ENGINE='sqlite',PYTHONDONTWRITEBYTECODE='1'),capture_output=True)
            self.assertEqual(result.returncode,0,result.stderr.decode())
if __name__=='__main__':unittest.main()
