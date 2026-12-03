"""OAuth convenience contracts using an in-memory vault, never real credentials."""
import contextlib
import importlib.util
import io
import json
import unittest
from unittest.mock import patch
from types import SimpleNamespace

@unittest.skipUnless(importlib.util.find_spec('mcp') and importlib.util.find_spec('requests'), 'Install requirements-crm.txt')
class RememberClientTests(unittest.TestCase):
    def setUp(self):
        import crm_service_mcp as server
        self.server=server
        self.entries={}
        self.store=SimpleNamespace(get_password=lambda service,key:self.entries.get(key),
                                  set_password=lambda service,key,value:self.entries.__setitem__(key,value),
                                  delete_password=lambda service,key:self.entries.pop(key,None))
        self.response=SimpleNamespace(ok=True,status_code=200,json=lambda:{'access_token':'TOKEN-TEST-ONLY','expires_in':3600})

    def login(self,save=False,replace=False,no_prompt=False):
        output=io.StringIO()
        with patch.object(self.server,'credential_store',return_value=self.store),patch.object(self.server,'authorize',return_value='authorization-code-test-only') as authorize,patch.object(self.server.requests.Session,'post',return_value=self.response),patch('builtins.input',side_effect=AssertionError('Must not ask again') if no_prompt else ['CLIENT-ID-TEST-ONLY']),patch.object(self.server.getpass,'getpass',side_effect=AssertionError('Must not ask again') if no_prompt else ['SECRET-TEST-ONLY']),contextlib.redirect_stdout(output):
            self.server.login(save_client=save,replace_client=replace)
        text=output.getvalue()
        for value in ('CLIENT-ID-TEST-ONLY','SECRET-TEST-ONLY','TOKEN-TEST-ONLY'):
            self.assertNotIn(value,text)
        return text

    def test_explicit_save_then_future_login_skips_both_prompts(self):
        self.login(save=True)
        data=json.loads(self.entries[self.server.CLIENT_CREDENTIAL_ENTRY])
        self.assertEqual(data['client_id'],'CLIENT-ID-TEST-ONLY')
        self.assertEqual(data['client_secret'],'SECRET-TEST-ONLY')
        self.login(no_prompt=True)
        self.assertIn(self.server.CREDENTIAL_ENTRY,self.entries)

    def test_default_login_does_not_persist_app_secret(self):
        self.login()
        self.assertNotIn(self.server.CLIENT_CREDENTIAL_ENTRY,self.entries)
        self.assertIn(self.server.CREDENTIAL_ENTRY,self.entries)

    def test_failed_authorization_does_not_replace_existing_client(self):
        previous=json.dumps({'client_id':'old-client','client_secret':'old-test-secret'})
        self.entries[self.server.CLIENT_CREDENTIAL_ENTRY]=previous
        self.response=SimpleNamespace(ok=False,status_code=401,json=lambda:{})
        with self.assertRaisesRegex(RuntimeError,'HTTP 401'):self.login(replace=True)
        self.assertEqual(self.entries[self.server.CLIENT_CREDENTIAL_ENTRY],previous)

    def test_replace_bypasses_old_or_corrupted_saved_entry(self):
        self.entries[self.server.CLIENT_CREDENTIAL_ENTRY]='invalid-json-test'
        self.login(replace=True)
        self.assertEqual(json.loads(self.entries[self.server.CLIENT_CREDENTIAL_ENTRY])['client_id'],'CLIENT-ID-TEST-ONLY')

    def test_clear_client_preserves_token(self):
        self.entries.update({self.server.CLIENT_CREDENTIAL_ENTRY:'test-client-data',self.server.CREDENTIAL_ENTRY:'test-token-data'})
        with patch.object(self.server,'credential_store',return_value=self.store),patch('sys.argv',['crm_service_mcp.py','--clear-client']),contextlib.redirect_stdout(io.StringIO()):
            self.server.main()
        self.assertNotIn(self.server.CLIENT_CREDENTIAL_ENTRY,self.entries)
        self.assertEqual(self.entries[self.server.CREDENTIAL_ENTRY],'test-token-data')

    def test_remember_flags_require_login(self):
        for flag in ('--save-client','--replace-client'):
            with self.subTest(flag=flag),patch('sys.argv',['crm_service_mcp.py',flag]),contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
                self.server.main()

    def test_wrapped_result_saves_only_actual_token_and_expiry(self):
        self.response=SimpleNamespace(ok=True,status_code=200,json=lambda:{'result':{'access_token':'TOKEN-TEST-ONLY','expires_in':3600}})
        self.login(save=True)
        record=json.loads(self.entries[self.server.CREDENTIAL_ENTRY])
        self.assertEqual(record['token'],'TOKEN-TEST-ONLY')
        self.assertGreater(record['expires_at'],0)
        self.assertIn(self.server.CLIENT_CREDENTIAL_ENTRY,self.entries)

    def test_wrapped_oauth_error_does_not_overwrite_saved_credentials(self):
        old=json.dumps({'client_id':'old-client','client_secret':'old-test-secret'})
        self.entries.update({self.server.CLIENT_CREDENTIAL_ENTRY:old,self.server.CREDENTIAL_ENTRY:'old-valid-token-record'})
        self.response=SimpleNamespace(ok=True,status_code=200,json=lambda:{'result':{'error':'invalid_client'}})
        with self.assertRaisesRegex(RuntimeError,'invalid_client'):self.login(replace=True)
        self.assertEqual(self.entries[self.server.CLIENT_CREDENTIAL_ENTRY],old)
        self.assertEqual(self.entries[self.server.CREDENTIAL_ENTRY],'old-valid-token-record')
