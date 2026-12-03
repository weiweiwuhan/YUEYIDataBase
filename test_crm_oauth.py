"""OAuth token response contracts; fake responses only, no real application data."""
import importlib.util
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
from urllib.parse import quote,quote_plus

@unittest.skipUnless(importlib.util.find_spec('mcp') and importlib.util.find_spec('requests'), 'Install requirements-crm.txt')
class OAuthResponseTests(unittest.TestCase):
    def setUp(self):
        import crm_service_mcp
        self.server=crm_service_mcp
        self.identity=('test-client-id','test-client-secret+/=','test-authorization-code')

    def exchange(self,payload,status=200):
        response=SimpleNamespace(ok=200<=status<300,status_code=status,json=lambda:payload)
        self.session=Mock();self.session.post.return_value=response
        return self.server.exchange_token(self.session,*self.identity)

    def test_success_matches_reference_form_parameters(self):
        token,lifetime=self.exchange({'access_token':'test-token-only','expires_in':'3600','instance_uri':'https://api-p05.xiaoshouyi.com'})
        self.assertEqual((token,lifetime),('test-token-only',3600))
        kwargs=self.session.post.call_args.kwargs
        self.assertEqual(kwargs['data']['grant_type'],'authorization_code')
        self.assertEqual(kwargs['data']['client_id'],self.identity[0])
        self.assertEqual(kwargs['data']['redirect_uri'],self.server.REDIRECT_URI)
        self.assertFalse(kwargs['allow_redirects'])

    def test_http_200_business_error_is_not_success(self):
        with self.assertRaisesRegex(RuntimeError,'invalid_client') as caught:
            self.exchange({'error':'invalid_client','error_description':'Bad client credentials'})
        self.assertIn('HTTP 200',str(caught.exception));self.assertIn('replace-client',str(caught.exception))

    def test_failure_masks_known_credentials_and_url_encoded_variants(self):
        text=' '.join(value for secret in self.identity for value in (secret,quote(secret,safe=''),quote_plus(secret)))
        with self.assertRaises(RuntimeError) as caught:
            self.exchange({'error':'invalid_grant','error_description':text,'refresh_token':'test-refresh-secret'})
        result=str(caught.exception)
        for secret in (*self.identity,'test-refresh-secret'):
            self.assertNotIn(secret,result)
        self.assertIn('重新执行登录',result)

    def test_non_json_and_unknown_shapes_do_not_echo_response(self):
        for payload in (None,['sensitive-test-value'],{'unexpected-secret-field':'sensitive-test-value'}):
            with self.subTest(payload=payload),self.assertRaises(RuntimeError) as caught:self.exchange(payload)
            self.assertNotIn('sensitive-test-value',str(caught.exception))
            self.assertNotIn('unexpected-secret-field',str(caught.exception))

    def test_invalid_expiry_and_conflicting_error_are_rejected(self):
        for expiry in (None,0,-1,'nan','inf',True):
            with self.subTest(expiry=expiry),self.assertRaises(RuntimeError):self.exchange({'access_token':'test-token','expires_in':expiry})
        with self.assertRaises(RuntimeError):self.exchange({'access_token':'test-token','expires_in':3600,'error':'invalid_grant'})
