from aoi.paths import PROJECT_ROOT
import unittest
from unittest.mock import patch
from aoi.crm.service import CRMQueryError, explain_failure, call

class CRMErrorTests(unittest.TestCase):
    def test_group_preserves_curated_error_without_raw_data(self):
        exc=ExceptionGroup('outer', [ExceptionGroup('inner',[CRMQueryError('CRM尚未授权：请登录')])])
        self.assertEqual(explain_failure(exc),'CRM尚未授权：请登录')

    def test_token_and_dependency_errors_are_sanitized(self):
        for text,word in [('CRM 尚未授权。','尚未授权'),('本机 CRM Token 已过期或无效','过期'),("No module named 'keyring'",'keyring'),('此版本使用 Windows 凭据管理器，请在 Windows 下启动。','Windows'),('CRM 网络请求失败：ConnectTimeout。','网络'),('CRM 查询失败，HTTP 403，业务码 10001。','10001')]:
            with self.subTest(text=text):
                answer=explain_failure(detail=text+' access_token=DO-NOT-LEAK')
                self.assertIn(word,answer);self.assertNotIn('DO-NOT-LEAK',answer)
        self.assertNotIn('DO-NOT-LEAK',explain_failure(RuntimeError('DO-NOT-LEAK')))

    def test_timeout_and_executable_not_found(self):
        self.assertIn('超时',explain_failure(ExceptionGroup('outer',[TimeoutError()])))
        self.assertIn('Python或脚本',explain_failure(FileNotFoundError('sensitive path')))

    def test_call_unwraps_async_taskgroup(self):
        async def fail(*args):
            raise ExceptionGroup('task group',[CRMQueryError('CRM授权已过期，请重新登录')])
        with patch('aoi.crm.service.mcp_call',fail),self.assertRaisesRegex(ValueError,'授权已过期'):
            call('list_monthly_cases',{'month':'2026-11'})

class CRMDiagnosticTests(unittest.TestCase):
    def test_diagnostic_prints_authorization_hint_without_secret(self):
        import contextlib,io,json
        from types import SimpleNamespace
        import aoi.cli.diagnose_crm as diagnose_crm
        data={'platform':'Windows','dependencies':{'mcp':True,'requests':True,'keyring':True},'failure':'CRM 尚未授权。 secret=DO-NOT-LEAK'}
        output=io.StringIO()
        with patch('aoi.cli.diagnose_crm.configuration',return_value=('script.py','python.exe','')),patch('aoi.cli.diagnose_crm.subprocess.run',return_value=SimpleNamespace(stdout=json.dumps(data))),contextlib.redirect_stdout(output):
            self.assertEqual(diagnose_crm.main([]),1)
        self.assertIn('尚未授权',output.getvalue());self.assertNotIn('DO-NOT-LEAK',output.getvalue())

    def test_diagnostic_distinguishes_credential_check_and_api_check(self):
        import contextlib,io,json
        from types import SimpleNamespace
        import aoi.cli.diagnose_crm as diagnose_crm
        data={'platform':'Windows','dependencies':{'mcp':True},'authorization':'valid','api':'not_checked'}
        output=io.StringIO()
        with patch('aoi.cli.diagnose_crm.configuration',return_value=('script.py','python.exe','')),patch('aoi.cli.diagnose_crm.subprocess.run',return_value=SimpleNamespace(stdout=json.dumps(data))) as run,contextlib.redirect_stdout(output):
            self.assertEqual(diagnose_crm.main([]),0)
            self.assertEqual(run.call_args.args[0][-2],'0')
            self.assertEqual(run.call_args.args[0][-1],str(PROJECT_ROOT))
        self.assertIn('未测试',output.getvalue())
