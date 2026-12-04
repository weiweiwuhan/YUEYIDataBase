"""OAuth token response contracts; fake responses only, no real application data."""
from aoi.paths import PROJECT_ROOT
import importlib.util
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
from urllib.parse import quote,quote_plus

@unittest.skipUnless(importlib.util.find_spec('mcp') and importlib.util.find_spec('requests'), 'Install requirements/crm.txt')
class OAuthResponseTests(unittest.TestCase):
    def setUp(self):
        import aoi.crm.server as crm_service_mcp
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

    def test_result_wrapper_and_json_encoded_wrapper(self):
        import json
        token={'access_token':'wrapped-test-token','expires_in':3600}
        for wrapper in ({'result':token},{'result':json.dumps(token)},{'result':{'data':token}},{'data':token}):
            with self.subTest(wrapper=wrapper):
                self.assertEqual(self.exchange(wrapper),('wrapped-test-token',3600))

    def test_expiry_in_parent_wrapper_is_read_without_guessing(self):
        self.assertEqual(self.exchange({'expires_in':3600,'result':{'access_token':'wrapped-test-token'}}),('wrapped-test-token',3600))
        with self.assertRaisesRegex(RuntimeError,'expires_in'):
            self.exchange({'result':{'access_token':'wrapped-test-token'}})

    def test_nested_business_error_is_reported_and_secrets_hidden(self):
        with self.assertRaisesRegex(RuntimeError,'result.error: invalid_client') as caught:
            self.exchange({'result':{'error':'invalid_client','error_description':'test-client-secret+/=','refresh_token':'hidden-refresh'}})
        self.assertNotIn('test-client-secret',str(caught.exception));self.assertNotIn('hidden-refresh',str(caught.exception))

    def test_wrapper_error_and_ambiguous_tokens_are_rejected(self):
        token={'access_token':'wrapped-test-token','expires_in':3600}
        for payload in ({'error':'invalid_grant','result':token},{'success':False,'result':token},{'result':token,'data':token}):
            with self.subTest(payload=payload),self.assertRaises(RuntimeError):self.exchange(payload)

    def test_string_result_is_never_guessed_to_be_token(self):
        with self.assertRaises(RuntimeError) as caught:self.exchange({'result':'sensitive-raw-value'})
        self.assertNotIn('sensitive-raw-value',str(caught.exception))

    def test_shape_reveals_unknown_field_names_and_types_without_values(self):
        import json
        shape=json.loads(self.server.oauth_shape({'result':{'error_msg':'PRIVATE-CONTENT','statusCode':100,'accessToken':'PRIVATE-TOKEN'}}))
        fields=shape['fields']['result']['fields']
        self.assertEqual(fields['error_msg']['type'],'string')
        self.assertEqual(fields['statusCode']['type'],'number')
        text=json.dumps(shape)
        self.assertNotIn('PRIVATE-CONTENT',text);self.assertNotIn('PRIVATE-TOKEN',text)

    def test_shape_distinguishes_array_and_encoded_json_without_values(self):
        import json
        for result in ([{'fieldName':'PRIVATE-CONTENT'}],json.dumps({'fieldName':'PRIVATE-CONTENT'}),'PRIVATE-CONTENT',None):
            text=self.server.oauth_shape({'result':result})
            self.assertNotIn('PRIVATE-CONTENT',text)
        self.assertIn('array',self.server.oauth_shape({'result':[]}))
        self.assertIn('json',self.server.oauth_shape({'result':json.dumps({'fieldName':'PRIVATE-CONTENT'})}))

    def test_shape_is_bounded_and_masks_credential_keys(self):
        text=self.server.oauth_shape({'sensitiveClientId':{'a':'b'}},('sensitiveClientId',))
        self.assertNotIn('sensitiveClientId',text)
        data={}
        for _ in range(100):data={'result':data}
        self.assertLess(len(self.server.oauth_shape(data)),2000)

    def test_cli_version_does_not_access_credentials(self):
        import contextlib,io
        from unittest.mock import patch
        output=io.StringIO()
        with patch('sys.argv',['crm_service_mcp.py','--version']),patch.object(self.server,'credential_store') as vault,contextlib.redirect_stdout(output),self.assertRaises(SystemExit) as caught:
            self.server.main()
        self.assertEqual(caught.exception.code,0);vault.assert_not_called()
        self.assertIn(self.server.MCP_SCRIPT_VERSION,output.getvalue());self.assertIn('crm_service_mcp.py',output.getvalue())
