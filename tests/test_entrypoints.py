"""Exercise stable launch/import contracts after the package migration."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from aoi.paths import PROJECT_ROOT


class EntrypointTests(unittest.TestCase):
    def run_outside_project(self, arguments, script=None):
        with tempfile.TemporaryDirectory() as temporary:
            data = Path(temporary) / 'isolated-data'
            env = {key: value for key, value in os.environ.items()
                   if not key.startswith(('AOI_CRM_', 'AOI_DATA'))}
            env.update(AOI_DATA=str(data), DB_ENGINE='sqlite',
                       PYTHONPATH=str(PROJECT_ROOT), PYTHONDONTWRITEBYTECODE='1')
            command = [sys.executable]
            if script is not None:
                command += ['-c', script]
            command += arguments
            result = subprocess.run(command, cwd=temporary, env=env,
                                    capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)
            return result.stdout

    def test_legacy_web_import_is_canonical_and_uses_configured_data(self):
        self.run_outside_project([], '''
import os
from pathlib import Path
import app
from aoi.web import app as canonical
from aoi.paths import PROJECT_ROOT
assert app is canonical
assert app.ROOT == PROJECT_ROOT
assert app.DATA == Path(os.environ['AOI_DATA']).resolve()
assert (app.DATA / 'uploads').is_dir()
app.ENTRYPOINT_TEST = 'shared-module'
assert canonical.ENTRYPOINT_TEST == 'shared-module'
''')

    def test_management_cli_resolves_package_outside_project(self):
        output = self.run_outside_project([str(PROJECT_ROOT / 'manage.py'), '--help'])
        self.assertIn('diagnose-crm-links', output)
        output = self.run_outside_project([str(PROJECT_ROOT / 'manage.py'),
                                           'diagnose-crm-links', '--help'])
        self.assertIn('--customer-id', output)

    @unittest.skipUnless(importlib.util.find_spec('mcp'), 'Install requirements/crm.txt')
    def test_legacy_mcp_import_and_default_script_resolve_outside_project(self):
        self.run_outside_project([], '''
import crm_service_mcp
from aoi.crm import server
from aoi.crm.service import configuration
from aoi.paths import PROJECT_ROOT
assert crm_service_mcp is server
assert configuration()[0] == str(PROJECT_ROOT / 'crm_service_mcp.py')
assert 'crm_service_mcp.py' in server.installation_info()
''')


if __name__ == '__main__':
    unittest.main()
