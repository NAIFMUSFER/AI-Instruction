#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path
import ast
import sys
import asyncio
import json
import unittest
import uuid
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import acs_auth_gateway as G


PENDING = {'ok': True, 'pending_confirmation': True, 'user': {'id': 'pending'}, 'session': None}
SESSION = {'access_token': 'a', 'refresh_token': 'r', 'user': {'id': 'u'}}


class AuthGatewayTests(unittest.TestCase):
    def test_google_start_uses_the_configured_project_and_callback(self):
        env = {'ACS_AUTH_SUPABASE_URL': 'https://fixture.supabase.co',
               'ACS_AUTH_SITE_URL': 'https://acs.example.test'}
        with patch.dict(G.os.environ, env), patch.object(G, '_request', return_value=(200, {'external': {'google': True}})) as request:
            status, result = G._google_start({'code_challenge': 'a' * 43,
                'provider': 'other', 'redirect_to': 'https://untrusted.invalid/', 'code_verifier': 'ignored'})
        self.assertEqual(status, 200)
        request.assert_called_once_with('GET', '/auth/v1/settings')
        url = G.urllib.parse.urlsplit(result['url'])
        self.assertEqual((url.scheme, url.netloc, url.path), ('https', 'fixture.supabase.co', '/auth/v1/authorize'))
        self.assertEqual(G.urllib.parse.parse_qs(url.query), {
            'provider': ['google'], 'redirect_to': ['https://acs.example.test/'],
            'code_challenge': ['a' * 43], 'code_challenge_method': ['s256'],
            'scopes': ['openid email profile'], 'prompt': ['select_account']})
        self.assertNotIn('code_verifier', result['url'])

    def test_domain_migration_starts_google_only_on_an_official_callback_origin(self):
        site = 'https://acscube.com'
        alias = 'https://sprightly-selkie-d906c3.netlify.app'
        body = {'code_challenge': 'a' * 43, 'google_entry': 'untrusted'}
        with patch.dict(G.os.environ, {'ACS_AUTH_SUPABASE_URL': 'https://fixture.supabase.co',
                                       'ACS_GOOGLE_USE_NETLIFY': '1'}), \
                patch.object(G, 'OFFICIAL_ORIGINS', (site, alias)), \
                patch.object(G, '_request', return_value=(200, {'external': {'google': True}})) as request:
            self.assertEqual(G._google_start(body, origin=site), (200, {'google_entry': 'netlify'}))
            request.assert_not_called()
            self.assertEqual(G._google_start(body, origin=alias)[1]['redirect_to'], alias)
            with patch.object(G, 'OFFICIAL_ORIGINS', (site,)):
                self.assertEqual(G._google_start(body, origin=site)[1]['redirect_to'], site + '/')
            with patch.dict(G.os.environ, {'ACS_GOOGLE_USE_NETLIFY': '0'}):
                self.assertEqual(G._google_start(body, origin=site)[1]['redirect_to'], site + '/')

    def test_google_start_handles_unavailable_provider_without_redirecting(self):
        with patch.dict(G.os.environ, {'ACS_AUTH_SUPABASE_URL': 'https://fixture.supabase.co'}):
            for settings in [{}, {'external': {'google': False}}]:
                with patch.object(G, '_request', return_value=(200, settings)):
                    status, result = G._google_start({'code_challenge': 'a' * 43})
                self.assertEqual(status, 503)
                self.assertEqual(result['error']['code'], 'GOOGLE_NOT_CONFIGURED')
                self.assertNotIn('url', result)
            with patch.object(G, '_request', return_value=(503, {'error': 'AUTH_UPSTREAM_UNAVAILABLE'})):
                self.assertEqual(G._google_start({'code_challenge': 'a' * 43})[1]['error']['code'], 'AUTH_UPSTREAM_UNAVAILABLE')

    def test_google_exchange_forwards_only_code_and_proof_and_returns_supabase_session(self):
        code = '11111111-1111-4111-8111-111111111111'
        session = {'access_token': 'supabase-access', 'refresh_token': 'supabase-refresh',
                   'expires_in': 3600, 'user': {'id': 'existing-user'},
                   'provider_token': 'google-access', 'provider_refresh_token': 'google-refresh'}
        with patch.object(G, '_request', return_value=(200, session)) as request:
            status, result = G._google_exchange({'auth_code': code, 'code_verifier': 'b' * 64,
                'user_id': 'other', 'project_id': 'other', 'provider': 'other'})
        self.assertEqual(status, 200)
        self.assertEqual(result['user']['id'], 'existing-user')
        self.assertNotIn('provider_token', result)
        self.assertNotIn('provider_refresh_token', result)
        request.assert_called_once_with('POST', '/auth/v1/token?grant_type=pkce',
            payload={'auth_code': code, 'code_verifier': 'b' * 64})

    def test_google_invalid_or_expired_proof_cannot_return_a_session(self):
        code = '11111111-1111-4111-8111-111111111111'
        with patch.object(G, '_request') as request:
            for bad in ['', 'a' * 42, '+' * 43, None]:
                with self.assertRaises(ValueError):
                    G._google_start({'code_challenge': bad})
            for body in [{'auth_code': code, 'code_verifier': 'short'},
                         {'auth_code': 'invalid-code', 'code_verifier': 'b' * 64}]:
                with self.assertRaises(ValueError):
                    G._google_exchange(body)
            request.assert_not_called()
        with patch.object(G, '_request', return_value=(400, {'code': 'flow_state_expired', 'message': 'private'})):
            status, result = G._google_exchange({'auth_code': code, 'code_verifier': 'b' * 64})
            self.assertEqual(status, 400)
            self.assertNotIn('private', str(result))
        with patch.object(G, '_request', return_value=(200, {'access_token': 'partial'})):
            self.assertEqual(G._google_exchange({'auth_code': code, 'code_verifier': 'b' * 64})[0], 502)

    def test_signup_normalizes_raw_and_obfuscated_rest_users_without_a_session(self):
        # GoTrue REST returns the User itself while confirmation is pending,
        # including its indistinguishable repeated-signup response.
        for identities in [[{'id': 'email-identity', 'provider': 'email'}], []]:
            user = {'id': '11111111-1111-4111-8111-111111111111',
                    'aud': 'authenticated', 'email': 'fixture@example.test',
                    'identities': identities}
            with self.subTest(identities=identities), patch.object(G, '_request', return_value=(200, user)):
                status, result = G._signup({'email': 'fixture@example.test', 'password': 'fixture-password'})
            self.assertEqual(status, 200)
            self.assertEqual(result, PENDING)
            self.assertNotIn('access_token', result)
            self.assertNotIn('refresh_token', result)

    def test_repeated_signup_never_reveals_account_or_identity(self):
        for code in ('email_exists', 'user_already_exists', 'user_repeated_signup'):
            with self.subTest(code=code), patch.object(G, '_request', return_value=(422, {'error_code': code})):
                self.assertEqual(G._signup({'email': 'a@example.test', 'password': 'fixture-password'}), (200, PENDING))

    def test_partial_tokens_or_malformed_success_do_not_authenticate_or_issue_receipts(self):
        body = {'email': 'a@example.test', 'password': 'fixture-password', 'refresh_token': 'old'}
        for method in (G._signup, G._signin, G._refresh):
            for upstream in (None, [], {}, {'id': 'u', 'access_token': 'incomplete'},
                             {'id': 'u', 'refresh_token': 'incomplete'}, {'id': 'u', 'error': 'private'},
                             {**SESSION, 'error_code': 'private'}, {**SESSION, 'user': {'id': ' '}}):
                with self.subTest(method=method, upstream=upstream), patch.object(G, '_request', return_value=(200, upstream)):
                    status, result = method(body)
                    self.assertEqual((status, result['error']['code']), (502, 'AUTH_UPSTREAM_INVALID_RESPONSE'))
                    self.assertNotIn('incomplete', str(result))
                    self.assertNotIn('private', str(result))
            with patch.object(G, '_request', return_value=(200, {**SESSION, 'provider_token': 'private'})):
                self.assertEqual(method(body), (200, SESSION))
        with patch.object(G, '_request', return_value=(200, {'id': 'u'})):
            self.assertEqual(G._signin(body)[0], 502)

    def test_raw_signup_receipt_crosses_http_gateway_without_project_creation(self):
        user = {'id': '11111111-1111-4111-8111-111111111111', 'email': 'fixture@example.test'}
        messages = []
        async def receive():
            return {'type': 'http.request', 'body': json.dumps({'email': 'fixture@example.test',
                    'password': 'fixture-password'}).encode()}
        async def send(message):
            messages.append(message)
        with patch.object(G, '_request', return_value=(200, user)) as request:
            handled = asyncio.run(G.maybe_handle({'type': 'http', 'method': 'POST',
                'path': '/v1/auth/signup', 'headers': []}, receive, send))
        self.assertTrue(handled)
        self.assertEqual(messages[0]['status'], 200)
        self.assertEqual(json.loads(messages[1]['body']), PENDING)
        self.assertEqual(request.call_count, 1)
        self.assertTrue(request.call_args.args[1].startswith('/auth/v1/signup?'))

    def test_callbacks_return_to_the_official_address_the_page_was_opened_on(self):
        # The owner's domain and the Netlify address serve one site; a sign-in
        # begun on either returns there. Any other Origin gets the configured one.
        own, other = 'https://own.example.test', 'https://acs.example.test'
        env = {'ACS_AUTH_SUPABASE_URL': 'https://fixture.supabase.co', 'ACS_AUTH_SITE_URL': other + '/'}
        saved = G.OFFICIAL_ORIGINS
        try:
            G.set_official_origins([other, own + '/', '*', 'http://plain.example.test',
                                    'https://path.example.test/x', ' https://own.example.test '])
            self.assertEqual(G.OFFICIAL_ORIGINS, (other, own))
            with patch.dict(G.os.environ, env), patch.object(G, '_request', return_value=(200, {'external': {'google': True}})):
                for origin, expected in [(own, own + '/'), (other, other + '/'), (None, other + '/'),
                                         ('https://untrusted.invalid', other + '/')]:
                    status, result = G._google_start({'code_challenge': 'a' * 43}, origin=origin)
                    self.assertEqual(status, 200)
                    self.assertEqual(result['redirect_to'], expected)
                    query = G.urllib.parse.parse_qs(G.urllib.parse.urlsplit(result['url']).query)
                    self.assertEqual(query['redirect_to'], [expected])
            def scope(*origins):
                return {'type': 'http', 'method': 'POST', 'path': '/v1/auth/recover',
                        'headers': [(b'origin', o.encode()) for o in origins]}
            self.assertEqual(G._request_origin(scope(own)), own)
            self.assertEqual(G._request_origin(scope(own + '/')), own)
            self.assertIsNone(G._request_origin(scope('https://naifmusfer.com')), 'an explicit allow-list replaces defaults')
            self.assertIsNone(G._request_origin(scope('https://untrusted.invalid')))
            self.assertIsNone(G._request_origin(scope(own, other)), 'two Origin headers choose nothing')
            self.assertIsNone(G._request_origin(scope()))
            async def receive():
                return {'type': 'http.request', 'body': json.dumps({'email': 'a@example.test'}).encode()}
            async def send(message):
                pass
            for origins, expected in [((own,), own + '/'), (('https://untrusted.invalid',), other + '/'), ((), other + '/')]:
                with patch.dict(G.os.environ, env), patch.object(G, '_request', return_value=(200, {})) as request:
                    self.assertTrue(asyncio.run(G.maybe_handle(scope(*origins), receive, send)))
                query = G.urllib.parse.parse_qs(G.urllib.parse.urlsplit(request.call_args.args[1]).query)
                self.assertEqual(query, {'redirect_to': [expected]})
        finally:
            G.OFFICIAL_ORIGINS = saved

    def test_the_api_names_every_allowed_origin_as_official_for_sign_in(self):
        src = (Path(__file__).resolve().parents[2] / 'acs_understand_api.py').read_text(encoding='utf-8')
        self.assertIn('AUTH_GATEWAY.set_official_origins(_origins)', src)
        self.assertLess(src.index('_origins = _cors_origins()'), src.index('AUTH_GATEWAY.set_official_origins(_origins)'))

    def test_default_email_callback_is_the_exact_production_root(self):
        # The owner's domain is the site's primary address.
        with patch.dict(G.os.environ, {'ACS_AUTH_SITE_URL': ''}):
            query = G.urllib.parse.parse_qs(G._email_redirect()[1:])
        self.assertEqual(query, {'redirect_to': ['https://acscube.com/']})

    def test_official_aliases_keep_same_origin_callbacks_and_the_existing_primary(self):
        # The server's default allow-list, evaluated from acs_understand_api's own
        # assignments (this suite runs without FastAPI).
        root = Path(__file__).resolve().parents[2]
        src = (root / 'acs_understand_api.py').read_text(encoding='utf-8')
        wanted = {'_DEFAULT_ORIGIN', '_DEFAULT_ORIGINS'}
        body = [node for node in ast.parse(src).body if isinstance(node, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id in wanted for t in node.targets)]
        defaults = {}
        exec(compile(ast.Module(body=body, type_ignores=[]), 'acs_understand_api.py', 'exec'), {'__builtins__': {}}, defaults)
        primary, www, netlify = 'https://acscube.com', 'https://www.acscube.com', 'https://sprightly-selkie-d906c3.netlify.app'
        official = [primary, www, netlify, 'https://naifmusfer.com', 'https://www.naifmusfer.com']
        self.assertEqual(defaults['_DEFAULT_ORIGIN'], primary)
        self.assertEqual(defaults['_DEFAULT_ORIGINS'].split(','), official)
        render = ' '.join((root / 'render.yaml').read_text(encoding='utf-8').split())
        self.assertIn('key: ACS_ALLOWED_ORIGINS value: "' + ','.join(official) + '"', render)
        self.assertIn('ACS_ALLOWED_ORIGINS=' + ','.join(official), (root / '.env.example').read_text(encoding='utf-8').splitlines())
        saved = G.OFFICIAL_ORIGINS
        try:
            G.set_official_origins(defaults['_DEFAULT_ORIGINS'].split(','))
            env = {'ACS_AUTH_SUPABASE_URL': 'https://fixture.supabase.co', 'ACS_AUTH_SITE_URL': ''}
            with patch.dict(G.os.environ, env), patch.object(G, '_request', return_value=(200, {'external': {'google': True}})):
                others = [None, 'https://main--sprightly-selkie-d906c3.netlify.app', 'http://acscube.com',
                          'https://preview.acscube.com', 'https://acscube.com.invalid', 'https://acscube.com:8443']
                for origin in official + others:
                    expected = (origin if origin in official else primary) + '/'
                    if origin in (netlify, www):
                        expected = origin
                    status, result = G._google_start({'code_challenge': 'a' * 43}, origin=origin)
                    self.assertEqual((status, result['redirect_to']), (200, expected), origin)
                    query = G.urllib.parse.parse_qs(G.urllib.parse.urlsplit(result['url']).query)
                    self.assertEqual(query['redirect_to'], [expected])
                    self.assertEqual(G.urllib.parse.parse_qs(G._email_redirect(origin)[1:]), {'redirect_to': [expected]})
                with patch.dict(G.os.environ, {'ACS_AUTH_SITE_URL': primary + '/custom'}):
                    self.assertEqual(G._auth_site_url(netlify), netlify + '/custom')
        finally:
            G.OFFICIAL_ORIGINS = saved

    def test_recovery_and_confirmation_are_fixed_origin_and_email_only(self):
        for confirmation, path in [(False, '/auth/v1/recover?'), (True, '/auth/v1/resend?')]:
            with patch.object(G, '_request', return_value=(200, {})) as request:
                status, result = G._email_action({'email': ' a@example.test ', 'redirect_to': 'https://untrusted.invalid/', 'password': 'unused'}, confirmation=confirmation)
                self.assertEqual(status, 200)
                self.assertTrue(result['ok'])
                self.assertTrue(request.call_args.args[1].startswith(path))
                self.assertNotIn('untrusted', request.call_args.args[1])
                self.assertEqual(request.call_args.kwargs['payload'], {'email': 'a@example.test', **({'type': 'signup'} if confirmation else {})})

    def test_email_action_receipt_does_not_disclose_accounts_or_per_address_cooldowns(self):
        body = {'email': 'a@example.test'}
        with patch.object(G, '_request', return_value=(200, {})):
            receipt = G._email_action(body)
        self.assertEqual((receipt[0], receipt[1]['ok']), (200, True))
        for confirmation in (False, True):
            for reply in ((200, {'message_id': 'private'}), (204, {}), (404, {'error_code': 'user_not_found'}),
                          (422, {'code': 'email_already_confirmed'}), (403, {'error': 'user_banned'}),
                          (429, {'error_code': 'over_email_send_rate_limit'})):
                with self.subTest(reply=reply, confirmation=confirmation), patch.object(G, '_request', return_value=reply):
                    self.assertEqual(G._email_action(body, confirmation=confirmation), receipt)

    def test_delivery_throttle_is_observable_without_identifying_the_recipient(self):
        body = {'email': 'private@example.test'}
        with patch.object(G, '_request', return_value=(429, {'error_code': 'over_email_send_rate_limit',
                                                              'msg': 'private error details'})), \
                patch('acs_logging.LOG.error') as log:
            status, result = G._email_action(body)
        self.assertEqual(status, 200)
        self.assertIn("حدّ الإرسال", result["message"])
        log.assert_called_once_with("ACS_ALERT auth_email_unavailable", status=429, error_code="email_limit")
        self.assertNotIn('private', str(result))

    def test_email_service_errors_are_actionable_and_never_claim_success(self):
        body = {'email': 'a@example.test', 'password': 'fixture-password'}
        for method in (G._signup, G._email_action, lambda data: G._email_action(data, confirmation=True)):
            for status, upstream, code in (
                (422, {'error_code': 'email_address_not_authorized'}, 'email_address_not_authorized'),
                (429, {'error_code': 'over_request_rate_limit'}, 'over_request_rate_limit'),
                (500, {'error_code': 'unexpected_failure', 'msg': 'private SMTP host'}, 'AUTH_EMAIL_UNAVAILABLE'),
                (500, {'code': 500, 'error': 'private SMTP error'}, 'AUTH_EMAIL_UNAVAILABLE'),
                (503, {'error': 'AUTH_UPSTREAM_UNAVAILABLE'}, 'AUTH_UPSTREAM_UNAVAILABLE'),
            ):
                with self.subTest(method=method, code=code), patch.object(G, '_request', return_value=(status, upstream)):
                    response_status, result = method(body)
                    self.assertEqual((response_status, result['ok'], result['error']['code']), (status, False, code))
                    self.assertNotIn('private', str(result))
        with patch.object(G, '_request', return_value=(429, {'error_code': 'over_email_send_rate_limit'})):
            self.assertEqual(G._signup(body)[0], 429)

    def test_email_and_password_changes_reject_upstream_error_envelopes_on_success(self):
        for reply in ((200, []), (200, None), (200, {'ok': False}), (200, {'message': 'private'}),
                      (200, {'error': {'code': 'private'}, 'id': 'u'}), (200, {'code': 500, 'id': 'u'}), (302, {})):
            with self.subTest(reply=reply), patch.object(G, '_request', return_value=reply):
                for confirmation in (True, False):
                    status, result = G._email_action({'email': 'a@example.test'}, confirmation=confirmation)
                    self.assertEqual((status, result['error']['code']), (502, 'AUTH_UPSTREAM_INVALID_RESPONSE'))
                    self.assertNotIn('private', str(result))
                self.assertEqual(G._update_password('verified-session', {'password': 'new-fixture-password'})[0], 502)

    def test_password_update_cannot_select_another_user(self):
        with patch.object(G, '_request', return_value=(200, {'id': 'verified-user'})) as request:
            status, result = G._update_password('verified-session', {'password': 'new-fixture-password', 'user_id': 'other', 'email': 'other@example.test'})
            self.assertEqual((status, result), (200, {'ok': True}))
            self.assertEqual(request.call_args.args, ('PUT', '/auth/v1/user'))
            self.assertEqual(request.call_args.kwargs, {'token': 'verified-session', 'payload': {'password': 'new-fixture-password'}})
        with patch.object(G, '_request') as request:
            self.assertEqual(G._update_password('', {'password': 'new-fixture-password'})[0], 401)
            request.assert_not_called()

    def test_sign_out_ends_this_device_session_only(self):
        # Launch test 2026-12-02: the QA account is shared, and Supabase's default
        # logout scope (global) revoked every device's refresh token, so a sign-out
        # on a phone ended the desktop's session mid-job. Product decision: a
        # sign-out ends this device's session only.
        with patch.object(G, '_request', return_value=(204, {})) as request:
            self.assertEqual(G._signout('verified-session'), (200, {'ok': True}))
        request.assert_called_once_with('POST', '/auth/v1/logout?scope=local', token='verified-session')
        with patch.object(G, '_request', return_value=(401, {'error': 'session_not_found'})):
            status, result = G._signout('ended-session')
        self.assertEqual((status, result['ok']), (401, False))
        self.assertRegex(result['error']['message'], '[\u0600-\u06FF]')
        with patch.object(G, '_request') as request:
            self.assertEqual(G._signout('')[0], 401)
            request.assert_not_called()

    def test_selected_project_denial_never_creates_a_replacement(self):
        with patch.object(G, '_request', side_effect=[(200, {'id': 'u'}), (200, [])]) as request:
            result = G._bootstrap_project('session', {'project_id': '11111111-1111-4111-8111-111111111111', 'name': 'do not create'})
            self.assertEqual(result[0], 404)
            self.assertEqual(request.call_count, 2)

    def test_additional_project_uses_verified_owner(self):
        with patch.object(G, '_request', side_effect=[(200, {'id': 'verified'}), (201, [{'id': 'p'}])]) as request:
            self.assertEqual(G._projects('session', {'action': 'create', 'name': 'Second', 'owner_id': 'other'})[0], 200)
            self.assertEqual(request.call_args.kwargs['payload'], {'owner_id': 'verified', 'name': 'Second'})

    def test_two_project_limit_is_a_conflict_only_on_project_insert(self):
        uid, pid = str(uuid.uuid4()), str(uuid.uuid4())
        user = (200, {'id': uid})
        denied = (400, {'code': 'P0001', 'message': 'ACS_PROJECT_TEST_LIMIT', 'details': 'private SQL detail'})
        for action, before, call, body in (
            ('create', [user], G._projects, {'action': 'create', 'name': 'Third'}),
            ('bootstrap', [user, (200, [])], G._bootstrap_project, {}),
            ('replacement', [user, (200, []), (200, [])], G._projects, {'action': 'delete', 'project_id': pid}),
        ):
            with self.subTest(action=action), patch.object(G, '_delete_project_rows', return_value=None), \
                    patch.object(G, '_request', side_effect=before + [denied]) as request:
                status, data = call('session', body)
                self.assertEqual(request.call_args.args, ('POST', '/rest/v1/acs_projects'))
                self.assertEqual((status, data['ok'], data['error']['code']), (409, False, 'PROJECT_TEST_LIMIT'))
                self.assertIn('المشروعين', data['error']['message'])
                self.assertIn('لتعديله', data['error']['message'])
                self.assertNotIn('private', str(data))
        with patch.object(G, '_request', side_effect=[user, denied]):
            self.assertEqual(G._bootstrap_project('session', {}), G._safe_project_error(400))
        for message in ('ACS_PROJECT_TEST_LIMIT_OTHER', 'ACS_PROJECT_DAILY_LIMIT', 'permission denied'):
            failure = (400, {'code': 'P0001', 'message': message})
            with self.subTest(message=message), patch.object(G, '_request', side_effect=[user, failure]):
                status, data = G._projects('session', {'action': 'create', 'name': 'Another'})
                if message == 'ACS_PROJECT_DAILY_LIMIT':
                    self.assertEqual((status, data['error']['code']), (429, 'PROJECT_DAILY_LIMIT'))
                else:
                    self.assertEqual((status, data), G._safe_auth_error(*failure))

    def test_last_project_deletion_still_creates_an_empty_owned_replacement(self):
        uid, pid, replacement = (str(uuid.uuid4()) for _ in range(3))
        replies = [(200, {'id': uid}), (200, []), (200, []), (201, [{'id': replacement, 'owner_id': uid}])]
        with patch.object(G, '_delete_project_rows', return_value=None) as delete, \
                patch.object(G, '_request', side_effect=replies) as request:
            status, data = G._projects('session', {'action': 'delete', 'project_id': pid})
            delete.assert_called_once_with('session', pid)
            self.assertEqual(request.call_args.kwargs['payload'], {'owner_id': uid, 'name': G.DEFAULT_PROJECT_NAME})
            self.assertEqual((status, data['projects'][0]['id'], data['projects'][0]['state']), (200, replacement, 'EMPTY'))

    def test_project_list_gives_each_project_its_state_and_last_change(self):
        # Launch test 2026-12-06 (L3-16): the list was 47 bare names, six of them the same
        # («QA عمارة الزاوية»), with no date or state. Each row now says when the project last
        # changed and whether its latest version is approved, a draft, or there is none yet,
        # from the project row itself (head = the latest version, baseline = the approved one).
        rows = [
            {'id': 'a', 'name': 'قياس-العدة-فيلا-3', 'created_at': '2026-12-06T08:20:00Z', 'updated_at': '2026-12-06T09:30:00Z',
             'head_revision_id': 'plan_1', 'baseline_revision_id': 'plan_1'},
            {'id': 'b', 'name': 'إطلاق2-شقق-د', 'created_at': '2026-12-05T08:00:00Z', 'updated_at': '2026-12-05T09:00:00Z',
             'head_revision_id': 'plan_2', 'baseline_revision_id': None},
            {'id': 'c', 'name': 'إطلاق3-شقق', 'created_at': '2026-12-06T09:00:00Z', 'updated_at': '2026-12-06T09:00:00Z',
             'head_revision_id': None, 'baseline_revision_id': None},
            {'id': 'd', 'name': 'فيلا', 'created_at': '2026-12-01T08:00:00Z', 'updated_at': '2026-12-04T08:00:00Z',
             'head_revision_id': 'plan_4', 'baseline_revision_id': 'plan_3'},
        ]
        with patch.object(G, '_request', side_effect=[(200, {'id': 'u'}), (200, rows)]) as request:
            status, result = G._projects('session', {'action': 'list'})
        self.assertEqual(status, 200)
        path = request.call_args_list[1].args[1]
        self.assertTrue(path.startswith('/rest/v1/acs_projects?select='), path)
        selected = path.split('select=')[1].split('&')[0].split(',')
        self.assertEqual(selected, ['id', 'name', 'owner_id', 'created_at', 'updated_at', 'head_revision_id', 'baseline_revision_id'])
        self.assertIn('order=created_at.desc', path)
        self.assertEqual([(p['id'], p['state']) for p in result['projects']],
                         [('a', 'APPROVED'), ('b', 'DRAFT'), ('c', 'EMPTY'), ('d', 'DRAFT')])
        self.assertEqual(result['projects'][0]['updated_at'], '2026-12-06T09:30:00Z')
        for project in result['projects']:
            self.assertEqual(set(project), {'id', 'name', 'created_at', 'updated_at', 'state'},
                             'revision ids stay on the server')
        # The list after a delete is the same list.
        with patch.object(G, '_delete_project_rows', return_value=None), \
                patch.object(G, '_request', side_effect=[(200, {'id': 'u'}), (200, rows[:1])]) as request:
            status, result = G._projects('session', {'action': 'delete', 'project_id': '11111111-1111-4111-8111-111111111111'})
        self.assertEqual((status, result['projects'][0]['state']), (200, 'APPROVED'))
        self.assertEqual(request.call_args_list[1].args[1], path)

    def test_membership_index_lists_owned_and_editable_projects_in_one_caller_read(self):
        me, other, mine, edit = (str(uuid.uuid4()) for _ in range(4))
        members = [
            {'user_id': me, 'role': 'editor', 'project': {'id': edit, 'owner_id': other, 'name': 'مشترك',
                                                         'head_revision_id': 'rev_a', 'baseline_revision_id': 'rev_a'}},
            {'user_id': me, 'role': 'owner', 'project': {'id': mine, 'owner_id': me, 'name': 'مشروعي',
                                                        'head_revision_id': 'rev_b', 'baseline_revision_id': None}},
        ]
        with patch.object(G, '_request', side_effect=[(200, {'id': me}), (200, members)]) as request:
            status, result = G._projects('session', {'action': 'list', 'user_id': other})
        self.assertEqual(status, 200)
        self.assertEqual(request.call_count, 2)
        path = request.call_args.args[1]
        self.assertEqual(request.call_args.kwargs['token'], 'session')
        self.assertTrue(path.startswith('/rest/v1/acs_project_members?select=user_id,role,project:acs_projects!inner('))
        self.assertIn('&user_id=eq.' + me + '&role=in.(owner,editor)', path)
        self.assertIn('&order=project(created_at).desc&limit=200', path)
        self.assertNotIn(other, path)
        self.assertEqual([(r['id'], r.get('shared'), r['state']) for r in result['projects']],
                         [(edit, True, 'APPROVED'), (mine, None, 'DRAFT')])
        self.assertNotIn(other, str(result))
        self.assertNotIn(me, str(result))

    def test_invalid_memberships_and_transient_errors_do_not_expand_to_a_full_scan_or_create(self):
        me, other, pid = (str(uuid.uuid4()) for _ in range(3))
        valid = {'user_id': me, 'role': 'owner', 'project': {'id': pid, 'owner_id': me}}
        for bad in (None, {}, {'project': None}, dict(valid, user_id=other), dict(valid, role='viewer'),
                    dict(valid, project={'id': pid, 'owner_id': other})):
            with self.subTest(bad=bad), patch.object(G, '_delete_project_rows', return_value=None), \
                    patch.object(G, '_request', side_effect=[(200, {'id': me}), (200, [bad])]) as request:
                status, result = G._projects('session', {'action': 'delete', 'project_id': pid})
                self.assertEqual((status, result['error']['code']), (502, 'AUTH_UPSTREAM_INVALID_RESPONSE'))
                self.assertEqual(request.call_count, 2)
        for failure in (401, 403, 429, 503):
            with self.subTest(failure=failure), patch.object(
                    G, '_request', side_effect=[(200, {'id': me}), (failure, {})]) as request:
                self.assertGreaterEqual(G._projects('session', {'action': 'list'})[0], 400)
                self.assertEqual(request.call_count, 2)

    def test_legacy_schema_still_filters_view_only_shares_and_marks_editors(self):
        # Owner's phone 2026-12-08: his list showed «رحلة مخطط المالك 30-11», a project the QA
        # account owns and shared with him to view only. It opened on nothing (the workspace
        # is for its owner and editors) and its delete answered «يحذف المشروعَ مالكُه فقط».
        ME, OTHER = '7da932e6-6f52-42f6-b114-fdebf0dc58a1', '94a3265c-88e7-46a2-976a-fb4995f220ed'
        MINE, VIEW, EDIT = ('11111111-1111-4111-8111-111111111111', '22222222-2222-4222-8222-222222222222',
                            '33333333-3333-4333-8333-333333333333')
        rows = [{'id': MINE, 'name': 'k', 'owner_id': ME, 'head_revision_id': None},
                {'id': VIEW, 'name': 'رحلة مخطط المالك 30-11', 'owner_id': OTHER, 'head_revision_id': None},
                {'id': EDIT, 'name': 'مشترك', 'owner_id': OTHER, 'head_revision_id': None}]
        calls = []
        def fake(method, path, **kwargs):
            calls.append(path)
            if path == '/auth/v1/user':
                return 200, {'id': ME}
            if 'acs_projects!inner' in path:
                return 400, {'code': 'PGRST200'}
            if path.startswith('/rest/v1/acs_projects?'):
                return 200, rows
            if path.startswith('/rest/v1/acs_project_members?'):
                return 200, [{'project_id': VIEW, 'role': 'viewer'}, {'project_id': EDIT, 'role': 'editor'}]
            raise AssertionError(path)
        with patch.object(G, '_request', side_effect=fake):
            status, result = G._projects('session', {'action': 'list'})
        self.assertEqual(status, 200)
        self.assertEqual([(p['id'], p.get('shared')) for p in result['projects']], [(MINE, None), (EDIT, True)])
        self.assertTrue(all('owner_id' not in p for p in result['projects']), 'owner ids stay on the server')
        members = [c for c in calls if c.startswith('/rest/v1/acs_project_members?select=project_id,role')]
        self.assertEqual(len(members), 1)
        self.assertIn('user_id=eq.' + ME, members[0])
        self.assertIn('project_id=in.(' + VIEW + ',' + EDIT + ')', members[0])
        # Legacy lists of the account's own projects need no extra role lookup.
        calls.clear()
        with patch.object(G, '_request', side_effect=lambda m, p, **k: (200, {'id': ME}) if p == '/auth/v1/user'
                          else (400, {'code': 'PGRST118'}) if 'acs_projects!inner' in p
                          else (200, rows[:1])):
            self.assertEqual([p['id'] for p in G._projects('session', {'action': 'list'})[1]['projects']], [MINE])
        # A membership that cannot be read keeps the project, marked shared: the database decides.
        with patch.object(G, '_request', side_effect=lambda m, p, **k: (200, {'id': ME}) if p == '/auth/v1/user'
                          else (400, {'code': 'PGRST200'}) if 'acs_projects!inner' in p
                          else (503, {}) if p.startswith('/rest/v1/acs_project_members?') else (200, rows)):
            self.assertEqual(len(G._projects('session', {'action': 'list'})[1]['projects']), 3)

    def test_a_project_shared_to_view_is_never_opened_on_sign_in(self):
        ME, OTHER = '7da932e6-6f52-42f6-b114-fdebf0dc58a1', '94a3265c-88e7-46a2-976a-fb4995f220ed'
        VIEW = '22222222-2222-4222-8222-222222222222'
        # Remembered on this device: refused like a missing project, so the page forgets it.
        def remembered(role):
            def fake(method, path, **kwargs):
                if path == '/auth/v1/user':
                    return 200, {'id': ME}
                if path.startswith('/rest/v1/acs_projects?'):
                    return 200, [{'id': VIEW, 'name': 'shared', 'owner_id': OTHER}]
                if path.startswith('/rest/v1/acs_project_members?'):
                    return 200, [{'project_id': VIEW, 'role': role}]
                raise AssertionError(path)
            with patch.object(G, '_request', side_effect=fake):
                return G._bootstrap_project('t', {'project_id': VIEW})
        status, payload = remembered('viewer')
        self.assertEqual((status, payload['error']['code']), (404, 'PROJECT_NOT_AVAILABLE'))
        self.assertEqual(remembered('editor')[1]['project']['id'], VIEW)
        # With nothing remembered, the newest of the account's own projects opens.
        paths = []
        def fake(method, path, **kwargs):
            paths.append(path)
            if path == '/auth/v1/user':
                return 200, {'id': ME}
            if path.startswith('/rest/v1/acs_projects?'):
                return 200, [{'id': '11111111-1111-4111-8111-111111111111', 'owner_id': ME}]
            if path.startswith('/rest/v1/acs_workspace_jobs?'):
                return 200, [{'project_id': VIEW, 'created_at': '2099-01-01T00:00:00+00:00'}]
            raise AssertionError(path)
        with patch.object(G, '_request', side_effect=fake):
            G._bootstrap_project('t', {})
        self.assertTrue(all('owner_id=eq.' + ME in p for p in paths if p.startswith('/rest/v1/acs_projects?')), paths)

    def test_only_declared_auth_routes_are_intercepted(self):
        self.assertTrue(G.matches('/v1/auth/signup'))
        self.assertTrue(G.matches('/v1/auth/signin'))
        self.assertTrue(G.matches('/v1/auth/bootstrap-project'))
        self.assertFalse(G.matches('/v1/understand'))
        self.assertFalse(G.matches('/v1/projects/x/plan/commands'))

    def test_signup_forwards_bounded_identity_without_project_authority(self):
        calls = []
        def fake(method, path, **kwargs):
            calls.append((method, path, kwargs))
            return 200, {'access_token': 'a', 'refresh_token': 'r', 'user': {'id': 'u'}}
        with patch.object(G, '_request', side_effect=fake):
            status, payload = G._signup({
                'name': 'Naif', 'email': 'n@example.com', 'password': '12345678',
                'owner_id': 'attacker', 'project_id': 'attacker',
            })
        self.assertEqual(status, 200)
        self.assertEqual(payload['access_token'], 'a')
        sent = calls[0][2]['payload']
        self.assertEqual(set(sent), {'email', 'password', 'data'})
        self.assertEqual(sent['data'], {'name': 'Naif'})

    def test_bootstrap_derives_owner_from_verified_user_and_creates_first_project(self):
        calls = []
        def fake(method, path, **kwargs):
            calls.append((method, path, kwargs))
            if path == '/auth/v1/user':
                return 200, {'id': 'verified-user', 'email': 'n@example.com'}
            if method == 'GET' and path.startswith('/rest/v1/acs_projects?'):
                return 200, []
            if method == 'POST' and path == '/rest/v1/acs_projects':
                self.assertEqual(kwargs['payload'], {'owner_id': 'verified-user', 'name': 'Real Project'})
                self.assertEqual(kwargs['prefer'], 'return=representation')
                return 201, [{'id': 'project-1', 'owner_id': 'verified-user', 'name': 'Real Project'}]
            raise AssertionError((method, path, kwargs))
        with patch.object(G, '_request', side_effect=fake):
            status, payload = G._bootstrap_project('real-token', {
                'name': 'Real Project', 'owner_id': 'attacker', 'user_id': 'attacker'
            })
        self.assertEqual(status, 200)
        self.assertTrue(payload['created'])
        self.assertEqual(payload['project']['owner_id'], 'verified-user')
        self.assertTrue(all(c[2].get('token') == 'real-token' for c in calls))

    def test_a_new_account_gets_its_first_project_without_naming_it(self):
        # Audit UXF-07: a new account stopped on «سمّ مشروعك» before it saw anything.
        for body in ({}, {'name': ''}, {'name': '   '}, {'name': None}):
            created = []
            def fake(method, path, **kwargs):
                if path == '/auth/v1/user':
                    return 200, {'id': 'verified-user', 'email': 'n@example.com'}
                if method == 'GET' and path.startswith('/rest/v1/acs_projects?'):
                    return 200, []
                if method == 'POST' and path == '/rest/v1/acs_projects':
                    created.append(kwargs['payload'])
                    return 201, [{'id': 'project-1', 'owner_id': 'verified-user', 'name': kwargs['payload']['name']}]
                raise AssertionError((method, path, kwargs))
            with patch.object(G, '_request', side_effect=fake):
                status, payload = G._bootstrap_project('real-token', body)
            self.assertEqual(status, 200, body)
            self.assertEqual(created, [{'owner_id': 'verified-user', 'name': 'مشروعي الأول'}], body)
            self.assertTrue(payload['created'])

    def test_an_over_long_first_project_name_is_refused_in_arabic(self):
        def fake(method, path, **kwargs):
            if path == '/auth/v1/user':
                return 200, {'id': 'verified-user', 'email': 'n@example.com'}
            if method == 'GET' and path.startswith('/rest/v1/acs_projects?'):
                return 200, []
            self.fail('nothing is created for a name over 200 characters')
        with patch.object(G, '_request', side_effect=fake):
            status, payload = G._bootstrap_project('real-token', {'name': 'م' * 201})
        self.assertEqual(status, 400)
        self.assertEqual(payload['error']['code'], 'PROJECT_NAME_REQUIRED')
        self.assertIn('أطول من 200 حرف', payload['error']['message'])

    def test_existing_project_is_reused_not_duplicated(self):
        def fake(method, path, **kwargs):
            if path == '/auth/v1/user':
                return 200, {'id': 'verified-user', 'email': 'n@example.com'}
            if method == 'GET' and path.startswith('/rest/v1/acs_projects?'):
                return 200, [{'id': 'p1', 'name': 'Existing', 'owner_id': 'verified-user'}]
            if method == 'GET' and path.startswith('/rest/v1/acs_workspace_jobs?'):
                return 200, []      # the last-used read (launch test 2026-12-02)
            self.fail('unexpected project creation')
        with patch.object(G, '_request', side_effect=fake):
            status, payload = G._bootstrap_project('real-token', {'name': 'Ignored'})
        self.assertEqual(status, 200)
        self.assertFalse(payload['created'])
        self.assertEqual(payload['project']['id'], 'p1')

    def test_sign_in_opens_the_project_used_last_not_the_oldest(self):
        # Launch test 2026-12-02 (V-8): with no remembered project (a new device,
        # or after signing out) the account's oldest project «QA اختبار 1» opened.
        P1, P2 = '11111111-1111-4111-8111-111111111111', '22222222-2222-4222-8222-222222222222'
        def answer(job):
            calls = []
            def fake(method, path, **kwargs):
                calls.append(path)
                if path == '/auth/v1/user':
                    return 200, {'id': 'u'}
                if path.startswith('/rest/v1/acs_projects?') and '&id=eq.' + P2 in path:
                    return 200, [{'id': P2, 'name': 'running design', 'updated_at': '2026-12-02T03:01:51+00:00'}]
                if path.startswith('/rest/v1/acs_projects?'):
                    return 200, [{'id': P1, 'name': 'edited last', 'updated_at': '2026-12-02T03:57:06.157018+00:00'}]
                if path.startswith('/rest/v1/acs_workspace_jobs?'):
                    return job
                raise AssertionError(path)
            with patch.object(G, '_request', side_effect=fake):
                status, payload = G._bootstrap_project('t', {'name': 'unused'})
            self.assertEqual(status, 200)
            self.assertFalse(payload['created'])
            return payload['project']['id'], calls
        project, calls = answer((200, []))
        self.assertEqual(project, P1)
        listed = next(c for c in calls if c.startswith('/rest/v1/acs_projects?'))
        self.assertIn('order=updated_at.desc', listed, 'the project saved last, not created first')
        self.assertNotIn('created_at.asc', listed)
        # A design started later in another project: that project is the one used last.
        self.assertEqual(answer((200, [{'project_id': P2, 'created_at': '2026-12-02T04:35:46.045825+00:00'}]))[0], P2)
        # A job older than the last saved version, or in the same project, changes nothing.
        self.assertEqual(answer((200, [{'project_id': P2, 'created_at': '2026-12-02T03:00:00+00:00'}]))[0], P1)
        self.assertEqual(answer((200, [{'project_id': P1, 'created_at': '2026-12-02T05:00:00+00:00'}]))[0], P1)
        # An unreadable job list, or a bad id in it, still opens the project saved last.
        self.assertEqual(answer((503, {'error': 'AUTH_UPSTREAM_UNAVAILABLE'}))[0], P1)
        self.assertEqual(answer((200, [{'project_id': '../x', 'created_at': '2026-12-02T05:00:00+00:00'}]))[0], P1)
        # A remembered project is opened as it is, with no job read.
        with patch.object(G, '_request', side_effect=[(200, {'id': 'u'}), (200, [{'id': P1}])]) as request:
            self.assertEqual(G._bootstrap_project('t', {'project_id': P1})[1]['project']['id'], P1)
            self.assertEqual(request.call_count, 2)

    def test_duplicate_authorization_headers_are_rejected_fail_closed(self):
        scope = {'headers': [
            (b'authorization', b'Bearer first-token'),
            (b'authorization', b'Bearer second-token'),
        ]}
        self.assertEqual(G._bearer(scope), '')

    def test_single_authorization_header_remains_case_insensitive(self):
        scope = {'headers': [
            (b'x-request-id', b'example'),
            (b'Authorization', b'Bearer real-token'),
        ]}
        self.assertEqual(G._bearer(scope), 'real-token')

    def test_malformed_asgi_header_sequence_fails_closed(self):
        scope = {'headers': [(b'authorization', 'Bearer not-bytes')]}
        self.assertEqual(G._bearer(scope), '')

    def test_gateway_reads_only_publishable_auth_configuration(self):
        text = Path(G.__file__).read_text(encoding='utf-8')
        self.assertIn('ACS_AUTH_SUPABASE_PUBLISHABLE_KEY', text)
        self.assertNotIn('SUPABASE_SERVICE_ROLE_KEY', text)
        self.assertNotIn('ACS_SUPABASE_SERVICE_ROLE', text)

    def test_signin_accepts_existing_short_password_but_signup_keeps_minimum(self):
        with patch.object(G, '_request', return_value=(200, SESSION)) as request:
            self.assertEqual(G._signin({'email': 'n@example.com', 'password': 'legacy'})[0], 200)
            self.assertEqual(request.call_args.kwargs['payload']['password'], 'legacy')
        with self.assertRaises(ValueError):
            G._signup({'email': 'n@example.com', 'password': 'legacy'})

    def test_user_service_outage_is_not_reported_as_invalid_session(self):
        with patch.object(G, '_request', return_value=(503, {'error': 'AUTH_UPSTREAM_UNAVAILABLE'})):
            status, payload = G._bootstrap_project('real-token', {'name': 'First'})
        self.assertEqual(status, 503)
        self.assertEqual(payload['error']['code'], 'AUTH_UPSTREAM_UNAVAILABLE')

    def test_malformed_project_list_does_not_create_a_duplicate(self):
        with patch.object(G, '_request', side_effect=[(200, {'id': 'u'}), (200, {})]) as request:
            status, _ = G._bootstrap_project('real-token', {'name': 'First'})
        self.assertEqual(status, 502)
        self.assertEqual(request.call_count, 2)

    def test_errors_use_arabic_messages_and_do_not_reflect_sql_or_provider_details(self):
        status, payload = G._safe_auth_error(500, {'message': 'private database details'})
        self.assertEqual(status, 500)
        self.assertNotIn('private', str(payload))
        self.assertIn('مؤقتًا', payload['error']['message'])
        self.assertEqual(G._safe_auth_error(400, {'error_code': 'invalid_credentials'})[1]['error']['message'],
                         'البريد الإلكتروني أو كلمة المرور غير صحيحة.')
        for key in ('code', 'error_code', 'error'):
            self.assertNotIn('private', str(G._safe_auth_error(400, {key: 'private@example.test'})))

    def test_credential_failures_remain_indistinguishable_and_count_toward_lockout(self):
        body = {'email': 'a@example.test', 'password': 'fixture-password'}
        for reply in ((400, {'error_code': 'invalid_credentials'}), (404, {'code': 'user_not_found'}),
                      (400, {'code': 400, 'error': 'invalid_grant'})):
            with patch.object(G, '_request', return_value=reply):
                self.assertEqual(G._signin(body), G._safe_auth_error(400, {'error_code': 'invalid_credentials'}))
        with patch.object(G, '_request', return_value=(400, {'error_code': 'email_not_confirmed'})):
            self.assertEqual(G._signin(body)[1]['error']['code'], 'email_not_confirmed')

    def test_project_permission_failure_is_not_reported_as_failed_google_login(self):
        for responses in (
            [(200, {'id': 'u'}), (403, {'message': 'private SQL detail'})],
            [(200, {'id': 'u'}), (200, []), (403, {'code': '42501', 'message': 'private SQL detail'})],
        ):
            with self.subTest(responses=responses), patch.object(G, '_request', side_effect=responses):
                status, payload = G._bootstrap_project('real-token', {'name': 'First'})
            self.assertEqual(status, 403)
            self.assertEqual(payload['error']['code'], 'PROJECT_ACCESS_FAILED')
            self.assertIn('صلاحيات المشروع', payload['error']['message'])
            self.assertNotIn('private', str(payload))
        self.assertEqual(G._safe_project_error(401)[1]['error']['code'], 'AUTH_REQUIRED')
        self.assertIn('انتظر', G._safe_project_error(429)[1]['error']['message'])

    def test_unexpected_transport_failure_keeps_json_error_contract(self):
        messages = []
        async def receive():
            return {'type': 'http.request', 'body': b'{"email":"n@example.com","password":"12345678"}'}
        async def send(message):
            messages.append(message)
        with patch.object(G, '_request', side_effect=RuntimeError('private detail')):
            handled = asyncio.run(G.maybe_handle({'type': 'http', 'method': 'POST',
                'path': '/v1/auth/signin', 'headers': []}, receive, send))
        self.assertTrue(handled)
        self.assertEqual(messages[0]['status'], 502)
        self.assertNotIn(b'private detail', messages[1]['body'])



class SigninGuardTests(unittest.TestCase):
    """Audit SEC-01: one visitor could drain Supabase's shared sign-in bucket, and
    nothing slowed password guessing on one email."""

    def _route(self, guard, attempts, client='203.0.113.7', email='Owner@Example.test', reply=None):
        reply = reply or (400, {'error_code': 'invalid_credentials', 'msg': 'private detail'})
        results = []
        async def go():
            for _ in range(attempts):
                messages = []
                async def receive():
                    return {'type': 'http.request', 'body': json.dumps({'email': email, 'password': 'wrong-pass'}).encode()}
                async def send(message):
                    messages.append(message)
                await G.maybe_handle({'type': 'http', 'method': 'POST', 'path': '/v1/auth/signin',
                                      'headers': [], 'client': (client, 4000)}, receive, send)
                results.append((messages[0]['status'], json.loads(messages[1]['body'])))
        roomy = {kind: G.VisitorShare(10 ** 6, 1) for kind in G.SHARES}   # not what is measured here
        with patch.object(G, 'SIGNIN_GUARD', guard), patch.object(G, 'SHARES', roomy), \
                patch.object(G, '_request', return_value=reply) as upstream:
            asyncio.run(go())
        return results, upstream.call_count

    def test_wrong_passwords_lock_that_email_for_that_visitor_only(self):
        clock = _Clock()
        guard = G.SigninGuard(clock=clock)
        results, sent = self._route(guard, 9)
        self.assertEqual([status for status, _ in results], [400] * 8 + [429])
        self.assertEqual(sent, 8, 'the ninth guess never reaches Supabase')
        self.assertEqual(results[-1][1]['error']['code'], 'ACS_SIGNIN_LOCKED')
        self.assertIn('15 دقيقة', results[-1][1]['error']['message'])
        self.assertNotIn('private', json.dumps(results, ensure_ascii=False))
        # The same email in other letters is the same account.
        clock.now += 61
        self.assertEqual(self._route(guard, 1, email=' owner@example.TEST ')[0][0][0], 429)
        # Another visitor is not locked out by these failures, nor is another email.
        self.assertEqual(self._route(guard, 1, client='198.51.100.9')[0][0][0], 400)
        self.assertEqual(self._route(guard, 1, email='other@example.test')[0][0][0], 400)
        # Fifteen minutes later the email may be tried again.
        clock.now += 900
        self.assertEqual(self._route(guard, 1)[0][0][0], 400)

    def test_many_visitors_failing_on_one_email_lock_it_for_all(self):
        clock = _Clock()
        guard = G.SigninGuard(clock=clock)
        for index in range(4):
            self._route(guard, 8, client='192.0.2.%d' % index)
            clock.now += 61
        self.assertEqual(self._route(guard, 1, client='192.0.2.99')[0][0][1]['error']['code'], 'ACS_SIGNIN_LOCKED')

    def test_a_visitor_is_held_to_ten_attempts_a_minute(self):
        clock = _Clock()
        guard = G.SigninGuard(clock=clock)
        emails = ['user%d@example.test' % index for index in range(11)]
        statuses = [self._route(guard, 1, email=email)[0][0] for email in emails]
        self.assertEqual([status for status, _ in statuses], [400] * 10 + [429])
        self.assertEqual(statuses[-1][1]['error']['code'], 'ACS_SIGNIN_THROTTLED')
        self.assertIn('انتظر دقيقة', statuses[-1][1]['error']['message'])
        clock.now += 60
        self.assertEqual(self._route(guard, 1, email='late@example.test')[0][0][0], 400)

    def test_a_success_clears_the_visitors_failures(self):
        clock = _Clock()
        guard = G.SigninGuard(clock=clock)
        self._route(guard, 7)
        clock.now += 61
        self.assertEqual(self._route(guard, 1, reply=(200, SESSION))[0][0][0], 200)
        clock.now += 61
        results, sent = self._route(guard, 8)
        self.assertEqual(([status for status, _ in results], sent), ([400] * 8, 8))

    def test_memory_is_bounded(self):
        clock = _Clock()
        guard = G.SigninGuard(clock=clock, max_entries=5, per_minute=1000)
        for index in range(40):
            guard.outcome('v%d' % index, 'e%d' % index, 400, {'error': {'code': 'invalid_credentials'}})
            guard.admit('v%d' % index, 'e%d' % index)
        self.assertLessEqual(len(guard.failures), 5)
        self.assertLessEqual(len(guard.attempts), 5)


class VisitorShareTests(unittest.TestCase):
    """Audit 25 Dec 2026: password sign-in was held at ten a minute, while renewing a
    session, the Google return and the two e-mail routes reached the sign-in service at
    the general 120 a minute. It limits this server's one address (about 1,800 token
    requests an hour, 30 at once), so one visitor could stop everybody's sign-in."""
    BODIES = {
        '/v1/auth/signup': lambda n: {'email': 'u%d@example.test' % n, 'password': 'long-enough-1'},
        '/v1/auth/signin': lambda n: {'email': 'u%d@example.test' % n, 'password': 'long-enough-1'},
        '/v1/auth/refresh': lambda n: {'refresh_token': 'token-%d' % n},
        '/v1/auth/google/exchange': lambda n: {'auth_code': '00000000-0000-4000-8000-%012d' % n, 'code_verifier': 'a' * 43},
        '/v1/auth/google/start': lambda n: {'code_challenge': 'a' * 43},
        '/v1/auth/recover': lambda n: {'email': 'u%d@example.test' % n},
        '/v1/auth/resend-confirmation': lambda n: {'email': 'u%d@example.test' % n},
    }
    SESSION = (200, {'access_token': 'a', 'refresh_token': 'r', 'expires_in': 3600, 'user': {'id': 'u'}})
    UNKNOWN = (400, {'error_code': 'refresh_token_not_found', 'msg': 'private detail'})
    # What one visitor may put through in an hour, and of what: the service's own limits.
    HOURLY = {G.TOKENS: 1800, G.MAILS: 30}

    def setUp(self):
        self.clock, self.sent = _Clock(), []
        self.reply = self.SESSION
        shares = {kind: G.VisitorShare(share.burst, share.every, clock=self.clock) for kind, share in G.SHARES.items()}

        def upstream(method, path, **_kwargs):
            self.sent.append(path)
            return (200, {}) if path.startswith(('/auth/v1/recover', '/auth/v1/resend')) else self.reply
        for p in (patch.object(G, 'SHARES', shares), patch.object(G, '_request', side_effect=upstream),
                  patch.object(G, 'SIGNIN_GUARD', G.SigninGuard(clock=self.clock)),
                  patch.object(G, 'SIGNUPS_BY_NETWORK', G.RL.NewcomersPerNetwork(3600, clock=self.clock)),
                  patch.object(G, 'SIGNUPS_TODAY', G.RL.NewcomersPerNetwork(86400, clock=self.clock)),
                  patch.object(G.ADMISSION, 'GATE', G.ADMISSION.AdmissionGate(clock=self.clock)),
                  patch.dict('os.environ', {'ACS_AUTH_SUPABASE_URL': 'https://example.supabase.co',
                                            'ACS_AUTH_SITE_URL': 'https://example.test'})):
            p.start()
            self.addCleanup(p.stop)

    def _post(self, path, body, client='203.0.113.7'):
        messages = []

        async def receive():
            return {'type': 'http.request', 'body': json.dumps(body).encode()}

        async def send(message):
            messages.append(message)
        asyncio.run(G.maybe_handle({'type': 'http', 'method': 'POST', 'path': path, 'headers': [],
                                    'client': (client, 4000)}, receive, send))
        return messages[0]['status'], json.loads(messages[1]['body'])

    def _hour(self, path, client='203.0.113.7'):
        """One visitor pressing one route for an hour: how many reached the service."""
        before = len(self.sent)
        for n in range(720):
            for again in range(3 if n % 60 == 0 else 1):
                self._post(path, self.BODIES[path](n * 10 + again), client)
            self.clock.now += 5
        return len(self.sent) - before

    def test_every_route_says_what_it_spends(self):
        self.assertEqual(set(self.BODIES), {path for path, kind in G._ROUTES.items() if kind != G.SESSION},
                         'a new route without a session needs an answer in _ROUTES and a body here')
        self.assertLessEqual(set(G._ROUTES.values()), {G.SESSION, G.TOKENS, G.MAILS, G.SIGNUPS, G.NOTHING})
        self.assertEqual(set(G.SHARES), set(self.HOURLY))

    def test_a_route_with_a_session_asks_the_service_for_nothing_without_one(self):
        for path in (p for p, kind in G._ROUTES.items() if kind == G.SESSION):
            with self.subTest(path=path):
                self._post(path, {'password': 'long-enough-1'})
                self.assertEqual(self.sent, [])

    def test_what_a_route_spends_is_what_it_asks_the_service_for(self):
        for path, body in self.BODIES.items():
            with self.subTest(path=path):
                self.sent.clear()
                self._post(path, body(1))
                asked = self.sent[0] if self.sent else ''
                kind = (G.TOKENS if asked.startswith('/auth/v1/token') else
                        G.MAILS if asked.startswith(('/auth/v1/recover', '/auth/v1/resend')) else
                        G.SIGNUPS if asked.startswith('/auth/v1/signup') else G.NOTHING)
                self.assertEqual(G._ROUTES[path], kind)

    def test_one_visitor_cannot_use_up_what_all_members_share(self):
        for index, path in enumerate(p for p, kind in G._ROUTES.items() if kind in G.SHARES):
            with self.subTest(path=path):
                self.assertLessEqual(self._hour(path, '192.0.2.%d' % index), self.HOURLY[G._ROUTES[path]] / 3)

    def test_a_made_up_renewal_costs_more_than_a_real_one(self):
        real = self._hour('/v1/auth/refresh', '192.0.2.1')
        self.reply = self.UNKNOWN
        self.assertLessEqual(self._hour('/v1/auth/refresh', '192.0.2.2') * 3, real)

    def test_a_shared_office_renews_and_another_visitor_is_not_stopped(self):
        # Sixty members behind one address, each page renewing about once an hour.
        statuses = []
        for n in range(60):
            statuses.append(self._post('/v1/auth/refresh', {'refresh_token': 'member-%d' % n})[0])
            self.clock.now += 60
        self.assertEqual(set(statuses), {200})
        self.reply = self.UNKNOWN
        while self._post('/v1/auth/refresh', {'refresh_token': 'made-up'})[0] != 429:
            pass
        self.reply = self.SESSION
        self.assertEqual(self._post('/v1/auth/refresh', {'refresh_token': 'member'}, '198.51.100.4')[0], 200)
        status, payload = self._post('/v1/auth/refresh', {'refresh_token': 'member'})
        # The page signs a member out on 400, 401 and 403 only: this answer keeps the session.
        self.assertEqual((status, payload['error']['code']), (429, 'ACS_AUTH_SHARE_SPENT'))
        self.assertIn('أعِد المحاولة بعد', payload['error']['message'])
        self.clock.now += 120
        self.assertEqual(self._post('/v1/auth/refresh', {'refresh_token': 'member'})[0], 200)

    def test_the_table_of_visitors_stays_small(self):
        share = G.VisitorShare(2, 10, max_entries=5, clock=self.clock)
        for n in range(50):
            share.take('visitor-%d' % n)
        self.assertEqual(len(share.left), 5)

    def test_a_member_inside_is_not_told_that_signing_in_is_busy(self):
        full = G.ADMISSION.AdmissionGate(per_minute=0)
        with patch.object(G.ADMISSION, 'GATE', full):
            self.assertIn('الدخول', self._post('/v1/auth/google/start', {'code_challenge': 'a' * 43})[1]['error']['message'])
            message = self._post('/v1/auth/projects', {'action': 'list'})[1]['error']['message']
        self.assertNotIn('الدخول', message)


class VisitorAddressTests(unittest.TestCase):
    """Measured live 2026-12-23: 14 sign-ins in 2 s over one connection and the limit of ten
    a minute never answered. The address read was a proxy's, another one each time."""

    @staticmethod
    def _scope(visitor, proxy):
        return {'client': ('10.0.0.9', 1), 'headers': [
            (b'x-forwarded-for', ('%s, %s' % (visitor, proxy)).encode()), (b'cf-connecting-ip', visitor.encode())]}

    def test_on_render_a_visitor_is_one_visitor_behind_changing_proxies(self):
        scopes = [self._scope('198.51.100.7', '172.70.0.%d' % n) for n in range(1, 13)]
        with patch.dict('os.environ', {'RENDER': 'true'}):
            self.assertEqual({G.ADMISSION.identity(scope) for scope in scopes}, {'198.51.100.7'})
            other = self._scope('198.51.100.8', '172.70.0.1')
            self.assertEqual(G.ADMISSION.identity(other), '198.51.100.8', 'a shared proxy is not a shared visitor')

    def test_elsewhere_the_header_a_visitor_can_write_is_not_believed(self):
        with patch.dict('os.environ', {'RENDER': '', 'ACS_TRUSTED_PROXIES': '1'}):
            self.assertEqual(G.ADMISSION.identity(self._scope('198.51.100.7', '172.70.0.1')), '172.70.0.1')

    def test_an_ipv6_visitor_is_its_whole_network(self):
        with patch.dict('os.environ', {'RENDER': 'true'}):
            seen = {G.ADMISSION.identity(self._scope('2001:db8:1:2::%x' % n, '172.70.0.1')) for n in (1, 2, 0xffff)}
            self.assertEqual(seen, {'2001:db8:1:2::/64'})
            self.assertNotIn(G.ADMISSION.identity(self._scope('2001:db8:1:3::1', '172.70.0.1')), seen)

    def test_a_broken_header_falls_back_to_the_trusted_proxy(self):
        scope = {'client': ('10.0.0.9', 1), 'headers': [(b'cf-connecting-ip', b'not an address'),
                                                       (b'x-forwarded-for', b'198.51.100.7')]}
        with patch.dict('os.environ', {'RENDER': 'true', 'ACS_TRUSTED_PROXIES': '1'}):
            self.assertEqual(G.ADMISSION.identity(scope), '198.51.100.7')


class SignupLimitTests(unittest.TestCase):
    """FB-28 (D4-10): nothing limited new accounts, and each brings its own free design."""
    PENDING = (200, {'id': 'fixture-user', 'email': 'x@example.test'})

    def setUp(self):
        import acs_logging
        self.clock, self.alerts = _Clock(), []
        for p in (patch.object(G, 'SIGNUPS_BY_NETWORK', G.RL.NewcomersPerNetwork(3600, clock=self.clock)),
                  patch.object(G, 'SIGNUPS_TODAY', G.RL.NewcomersPerNetwork(86400, clock=self.clock)),
                  patch.object(acs_logging, 'alert', self.alerts.append)):
            p.start()
            self.addCleanup(p.stop)

    def _signup(self, email, client='203.0.113.7', reply=None):
        messages = []

        async def receive():
            return {'type': 'http.request', 'body': json.dumps({'email': email, 'password': 'a-long-password'}).encode()}

        async def send(message):
            messages.append(message)
        with patch.object(G, '_request', return_value=reply or self.PENDING) as upstream:
            asyncio.run(G.maybe_handle({'type': 'http', 'method': 'POST', 'path': '/v1/auth/signup',
                                        'headers': [], 'client': (client, 4000)}, receive, send))
        body = json.loads(messages[1]['body'])
        return messages[0]['status'], (body.get('error') or {}).get('code'), upstream.call_count, body

    def test_one_network_opens_five_accounts_an_hour(self):
        for n in range(5):
            self.assertEqual(self._signup('new%d@example.test' % n)[0], 200)
        status, code, sent, body = self._signup('new5@example.test')
        self.assertEqual((status, code, sent), (429, 'ACS_SIGNUP_THROTTLED', 0), 'nothing reaches the provider')
        self.assertIn('انتظر ساعة', body['error']['message'])
        self.assertEqual(self._signup(' NEW0@example.test')[0], 200, 'an account already counted may try again')
        self.assertEqual(self._signup('new5@example.test', client='198.51.100.9')[0], 200, 'another network is free')
        self.clock.now += 3600
        self.assertEqual(self._signup('new5@example.test')[0], 200)
        self.assertEqual(self.alerts, [])

    def test_a_refused_signup_opens_no_account_and_is_not_counted(self):
        weak = (422, {'error_code': 'weak_password', 'msg': 'private detail'})
        for n in range(8):
            self.assertNotEqual(self._signup('weak%d@example.test' % n, reply=weak)[0], 429)
        self.assertEqual(self._signup('good@example.test')[0], 200)

    def test_leaked_password_refusal_uses_a_local_message_and_never_echoes_details(self):
        weak = {'error_code': 'weak_password', 'msg': 'private detail', 'weak_password':
                {'reasons': ['length', 'pwned'], 'message': 'another private detail'}}
        status, code, sent, body = self._signup('p@example.test', reply=(422, weak))
        self.assertEqual((status, code, sent), (422, 'weak_password', 1))
        self.assertIn('تسريب سابق', body['error']['message'])
        self.assertNotIn('private', json.dumps(body))
        for detail in (None, 'pwned', {}, {'reasons': 'pwned'}, {'reasons': ['length']}):
            with self.subTest(detail=detail):
                _, body = G._safe_auth_error(422, dict(weak, weak_password=detail))
                self.assertNotIn('تسريب', body['error']['message'])
                self.assertIn('8 أحرف', body['error']['message'])
        # A successful login may include the provider's optional advisory.
        self.assertEqual(G._session_result(200, dict(SESSION, weak_password=weak['weak_password'])),
                         (200, SESSION))

    def test_additional_identity_check_is_not_reported_as_a_bad_password(self):
        status, body = G._safe_auth_error(403, {"error_code": "insufficient_aal", "msg": "private"})
        self.assertEqual(status, 403)
        self.assertIn("تحققًا إضافيًا", body["error"]["message"])
        self.assertNotIn("private", json.dumps(body))

    def test_the_day_has_a_ceiling_for_all_and_the_owner_hears_of_it(self):
        with patch.dict('os.environ', {'ACS_SIGNUPS_DAY': '3'}):
            for n in range(3):
                self.assertEqual(self._signup('day%d@example.test' % n, client='192.0.2.%d' % n)[0], 200)
            status, code, sent, body = self._signup('day3@example.test', client='192.0.2.9')
            self.assertEqual((status, code, sent), (429, 'ACS_SIGNUP_DAY_FULL', 0))
            self.assertIn('Google', body['error']['message'])
            self.assertEqual(self.alerts, ['ACS_SIGNUP_DAY_FULL'])
            self.clock.now += 86400
            self.assertEqual(self._signup('day3@example.test', client='192.0.2.9')[0], 200)
        import acs_alert_notify
        self.assertIn('ACS_SIGNUP_DAY_FULL', acs_alert_notify.NOTIFY_CODES)

    def test_memory_is_bounded_and_keeps_no_address_or_email(self):
        places = G.RL.NewcomersPerNetwork(3600, max_networks=4, clock=self.clock)
        for n in range(30):
            places.take('192.0.2.%d' % n, 'a%d@example.test' % n, 5)
        self.assertEqual(len(places._seen), 4)
        self.assertNotRegex(repr(places._seen), r'192\.0\.2|example')


FIXTURE_URL = 'https://fixture-auth-project.supabase.co'
FIXTURE_KEY = 'sb_publishable_fixture_key_value'
CONFIGURED = {'ACS_AUTH_SUPABASE_URL': FIXTURE_URL,
              'ACS_AUTH_SUPABASE_PUBLISHABLE_KEY': FIXTURE_KEY}


class _Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class _Response:
    def __init__(self, body, status=200):
        self.status, self._body = status, body

    def read(self, limit):
        return self._body[:limit]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class AuthUpstreamReadinessTests(unittest.TestCase):
    """Sign-in reachability is reported without probing from /health,
    with one bounded, cached probe, and without any secret or project URL."""

    def setUp(self):
        self.clock = _Clock()
        G._PROBE.update(fingerprint=None, at=None, checked_at=None,
                        value=None, latency_ms=None, worker=None)
        patcher = patch.object(G, '_clock', self.clock)
        patcher.start()
        self.addCleanup(patcher.stop)

    def assert_no_secret(self, view):
        text = json.dumps(view)
        for secret in (FIXTURE_URL, 'fixture-auth-project', FIXTURE_KEY, 'supabase'):
            self.assertNotIn(secret, text)

    def test_unconfigured_gateway_names_variables_and_never_probes(self):
        with patch.dict(G.os.environ, {'ACS_AUTH_SUPABASE_URL': '', 'ACS_AUTH_SUPABASE_PUBLISHABLE_KEY': ''}), \
             patch.object(G, '_probe_settings') as probe:
            view = G.upstream_status(probe=True)
        probe.assert_not_called()
        self.assertEqual((view['configured'], view['ready'], view['state']), (False, False, 'not_configured'))
        self.assertEqual(view['missing'], ['ACS_AUTH_SUPABASE_URL', 'ACS_AUTH_SUPABASE_PUBLISHABLE_KEY'])

    def test_health_view_reads_the_cache_and_never_opens_a_socket(self):
        with patch.dict(G.os.environ, CONFIGURED), patch.object(G, '_probe_settings') as probe, \
             patch.object(G.urllib.request, 'urlopen') as urlopen:
            view = G.upstream_status(probe=False)
        probe.assert_not_called()
        urlopen.assert_not_called()
        self.assertEqual((view['configured'], view['checked'], view['state'], view['ready']),
                         (True, False, 'unchecked', False))

    def test_the_production_outage_is_reported_unreachable_without_details(self):
        # Exactly the condition that makes /v1/auth/google/start answer
        # 503 AUTH_UPSTREAM_UNAVAILABLE: the project host cannot be connected.
        failure = G.urllib.error.URLError(OSError('[Errno -2] Name or service not known: ' + FIXTURE_URL))
        with patch.dict(G.os.environ, CONFIGURED), \
             patch.object(G.urllib.request, 'urlopen', side_effect=failure) as urlopen:
            view = G.upstream_status(probe=True)
        self.assertEqual(urlopen.call_count, 1)
        sent = urlopen.call_args.args[0]
        self.assertEqual(sent.full_url, FIXTURE_URL + '/auth/v1/settings')
        self.assertEqual(sent.get_method(), 'GET')
        self.assertLessEqual(urlopen.call_args.kwargs['timeout'], G._PROBE_TIMEOUT_S)
        self.assertEqual((view['ready'], view['reachable'], view['state'], view['http_status']),
                         (False, False, 'unreachable', None))
        self.assertTrue(view['checked'])
        self.assert_no_secret(view)
        self.assertNotIn('Name or service', json.dumps(view))

    def test_reachable_settings_distinguish_google_and_key_failures(self):
        cases = [
            (_Response(b'{"external":{"google":true,"email":true}}'), ('ok', True, True)),
            (_Response(b'{"external":{"google":false}}'), ('google_not_configured', False, True)),
            (_Response(b'not json'), ('error', False, True)),
            (G.urllib.error.HTTPError(FIXTURE_URL, 401, 'private', {}, None), ('rejected', False, True)),
            (G.urllib.error.HTTPError(FIXTURE_URL, 500, 'private', {}, None), ('error', False, True)),
            (TimeoutError('timed out'), ('unreachable', False, False)),
        ]
        for outcome, (state, ready, reachable) in cases:
            with self.subTest(state=state):
                G._PROBE.update(fingerprint=None, value=None, worker=None)
                kwargs = {'side_effect': outcome} if isinstance(outcome, BaseException) else {'return_value': outcome}
                with patch.dict(G.os.environ, CONFIGURED), patch.object(G.urllib.request, 'urlopen', **kwargs):
                    view = G.upstream_status(probe=True)
                self.assertEqual((view['state'], view['ready'], view['reachable']), (state, ready, reachable))
                self.assert_no_secret(view)

    def test_probes_are_cached_for_the_ttl_and_refreshed_after_it(self):
        with patch.dict(G.os.environ, CONFIGURED), \
             patch.object(G, '_probe_settings', return_value=('unreachable', None, None)) as probe:
            first = G.upstream_status(probe=True)
            self.clock.now += G._PROBE_TTL_S - 1
            for _ in range(20):
                G.upstream_status(probe=True)
            self.assertEqual(probe.call_count, 1)
            cached = G.upstream_status(probe=False)
            self.assertEqual((cached['state'], cached['age_s']), ('unreachable', G._PROBE_TTL_S - 1))
            self.clock.now += 2
            probe.return_value = ('ok', 200, True)
            recovered = G.upstream_status(probe=True)
        self.assertEqual(probe.call_count, 2)
        self.assertEqual((first['state'], recovered['state'], recovered['ready']), ('unreachable', 'ok', True))

    def test_changed_configuration_is_not_served_from_the_old_verdict(self):
        with patch.object(G, '_probe_settings', return_value=('unreachable', None, None)) as probe:
            with patch.dict(G.os.environ, CONFIGURED):
                self.assertEqual(G.upstream_status(probe=True)['state'], 'unreachable')
            with patch.dict(G.os.environ, dict(CONFIGURED, ACS_AUTH_SUPABASE_URL='https://replacement.supabase.co')):
                self.assertEqual(G.upstream_status(probe=False)['state'], 'unchecked')
                probe.return_value = ('ok', 200, True)
                self.assertEqual(G.upstream_status(probe=True)['state'], 'ok')
        self.assertEqual(probe.call_count, 2)

    def test_concurrent_callers_share_one_probe(self):
        import threading
        calls, gate = [], threading.Event()

        def slow_probe(base, key, timeout):
            calls.append(base)
            gate.wait(1.0)
            return 'ok', 200, True

        results = []
        with patch.dict(G.os.environ, CONFIGURED), patch.object(G, '_probe_settings', side_effect=slow_probe):
            threads = [threading.Thread(target=lambda: results.append(G.upstream_status(probe=True)))
                       for _ in range(8)]
            for thread in threads:
                thread.start()
            gate.set()
            for thread in threads:
                thread.join(5)
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(results), 8)
        self.assertTrue(all(r['state'] == 'ok' for r in results))

    def test_a_hung_resolver_is_bounded_and_not_stacked(self):
        import threading
        release, calls = threading.Event(), []

        def hung_probe(base, key, timeout):
            calls.append(base)
            release.wait(5)
            return 'ok', 200, True

        with patch.dict(G.os.environ, CONFIGURED), patch.object(G, '_PROBE_TIMEOUT_S', 0.05), \
             patch.object(G, '_probe_settings', side_effect=hung_probe):
            started = G.time.perf_counter()
            view = G.upstream_status(probe=True)
            elapsed = G.time.perf_counter() - started
            self.assertLess(elapsed, 1.5)
            self.assertEqual((view['state'], view['ready']), ('unreachable', False))
            self.clock.now += G._PROBE_TTL_S + 1
            again = G.upstream_status(probe=True)
            self.assertEqual(again['state'], 'unreachable')
            self.assertEqual(len(calls), 1, 'a second worker started while the first was still blocked')
            release.set()
            G._PROBE['worker'].join(2)


if __name__ == '__main__':
    unittest.main(verbosity=2)
