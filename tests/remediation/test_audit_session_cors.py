"""Offline coverage of deployed CORS, logout, recovery and owner checks."""
import asyncio
import base64
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient
import acs_admin as admin
import acs_auth as auth
import acs_auth_gateway as gateway
import acs_understand_api as api

OWNER = "10000000-0000-4000-8000-000000000000"


class Sessions(unittest.TestCase):
    def setUp(self):
        env = {"ACS_ENV": "production", "ACS_ADMIN_USER_IDS": OWNER, "ACS_AUTH_PROVIDER": "supabase",
               "ACS_AUTH_SUPABASE_URL": "https://fixture.invalid", "ACS_AUTH_SUPABASE_PUBLISHABLE_KEY": "fixture"}
        for stub in (patch.dict(os.environ, env, clear=True), patch.object(auth, "_CACHE", {}),
                     patch.object(auth, "_SIGNED_OUT", {})):
            stub.start()
            self.addCleanup(stub.stop)

    def test_end_only_one_device_after_success_and_reject_a_late_verification(self):
        auth._cache_subject("phone", OWNER)
        auth._cache_subject("desktop", OWNER)
        with patch.object(gateway, "_request", return_value=(503, {})):
            self.assertEqual(gateway._signout("phone")[0], 503)
        self.assertEqual(auth._cached_subject("phone"), OWNER)
        with patch.object(gateway, "_request", return_value=(204, {})):
            self.assertEqual(gateway._signout("phone")[0], 200)
        self.assertIsNone(auth._cached_subject("phone"))
        self.assertEqual(auth._cached_subject("desktop"), OWNER)
        self.assertNotIn("phone", repr(auth._SIGNED_OUT))
        with patch.object(auth, "_verify_oidc_userinfo") as upstream, self.assertRaises(auth.AuthRejected):
            asyncio.run(auth._verify("phone", "oidc"))
        upstream.assert_not_called()
        with self.assertRaises(auth.AuthRejected):
            auth._cache_subject("phone", OWNER)
        with patch("urllib.request.urlopen") as upstream:
            self.assertEqual(gateway._request("GET", "/auth/v1/user", token="phone")[0], 401)
            upstream.assert_not_called()

    def test_logout_during_provider_call_wins_even_when_caching_is_off(self):
        def verify(token):
            auth.end_local_session(token)
            return OWNER
        with patch.dict(os.environ, {"ACS_AUTH_CACHE_TTL_S": "0"}), \
                patch.object(auth, "_verify_oidc_userinfo", verify), self.assertRaises(auth.AuthRejected):
            asyncio.run(auth._verify("phone", "oidc"))

    def test_ordinary_verification_is_short_and_bounded_by_accepted_token_expiry(self):
        self.assertEqual(auth._cache_ttl_s(), 5)
        with patch.dict(os.environ, {"ACS_AUTH_CACHE_TTL_S": "9999"}):
            self.assertEqual(auth._cache_ttl_s(), 30)
        token = "stub." + base64.urlsafe_b64encode(b'{"exp":102}').decode() + ".stub"
        with patch.object(auth.time, "time", return_value=100), patch.object(auth.time, "monotonic") as clock:
            clock.return_value = 1
            auth._cache_subject(token, OWNER)
            self.assertEqual(auth._cached_subject(token), OWNER)
            clock.return_value = 3
            self.assertIsNone(auth._cached_subject(token))

    def test_password_recovery_refusal_and_success_do_not_lock_out_the_user(self):
        auth._cache_subject("old", OWNER)
        auth._cache_subject("another-device", OWNER)
        auth._cache_subject("another-user", "other")
        refusal = {"error_code": "weak_password", "weak_password": {"reasons": ["pwned"]}}
        with patch.object(gateway, "_request", side_effect=[(422, refusal), (200, {"id": OWNER})]):
            status, body = gateway._update_password("old", {"password": "fixture-one"})
            self.assertEqual(status, 422)
            self.assertIn("تسريب سابق", body["error"]["message"])
            self.assertEqual(auth._cached_subject("old"), OWNER)
            self.assertEqual(gateway._update_password("old", {"password": "fixture-two"})[0], 200)
        self.assertIsNone(auth._cached_subject("old"))
        self.assertIsNone(auth._cached_subject("another-device"))
        self.assertEqual(auth._cached_subject("another-user"), "other")
        self.assertFalse(auth.signed_out("old"))
        with patch.object(auth, "_verify_oidc_userinfo", return_value=OWNER):
            self.assertEqual(asyncio.run(auth._verify("old", "oidc")), OWNER)

    def test_owner_reverified_for_each_admin_request_and_refusal_drops_the_cache(self):
        def owner():
            return asyncio.run(admin.admin_actor({"path": "/admin/overview", "headers": [
                (b"authorization", b"Bearer phone")]}))

        auth._cache_subject("phone", OWNER)
        with patch.object(auth, "_verify_oidc_userinfo", side_effect=[OWNER, auth.AuthRejected()]) as upstream:
            self.assertEqual(owner(), OWNER)
            self.assertIsNone(owner())
            self.assertEqual(upstream.call_count, 2)
        self.assertIsNone(auth._cached_subject("phone"))

    def test_local_guard_is_bounded_and_short_lived(self):
        with patch.object(auth.time, "monotonic") as clock:
            clock.return_value = 1
            for n in range(1025):
                auth.end_local_session("fixture-" + str(n))
            self.assertEqual(len(auth._SIGNED_OUT), 1024)
            self.assertTrue(auth.signed_out("fixture-1024"))
            clock.return_value = 302
            self.assertFalse(auth.signed_out("fixture-1024"))


class Cors(unittest.TestCase):
    def setUp(self):
        self.http = TestClient(api.app)
        self.addCleanup(self.http.close)

    def preflight(self, origin, path, method, headers):
        return self.http.options(path, headers={"Origin": origin, "Access-Control-Request-Method": method,
                                                 "Access-Control-Request-Headers": headers})

    def test_all_configured_sites_keep_signin_upload_polling_and_admin_access(self):
        cases = (("/v1/auth/signin", "POST", "content-type"),
                 ("/v1/understand/pdf", "POST", "authorization,content-type,x-request-id"),
                 ("/v1/jobs/understand", "POST", "authorization,idempotency-key,x-acs-job-id,x-acs-job-token"),
                 ("/v1/jobs/fixture", "GET", "authorization,x-acs-job-token"),
                 ("/admin/overview", "GET", "authorization"),
                 ("/admin/designer/sessions", "POST", "content-type,x-acs-admin-token"))
        for origin in api._origins:
            for path, method, headers in cases:
                with self.subTest(origin=origin, path=path):
                    response = self.preflight(origin, path, method, headers)
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.headers["access-control-allow-origin"], origin)

    def test_unknown_method_header_and_site_are_not_approved(self):
        for origin, method, headers in ((api._origins[0], "PATCH", "content-type"),
                                        (api._origins[0], "POST", "x-unsupported"),
                                        ("https://unlisted.invalid", "GET", "authorization")):
            response = self.preflight(origin, "/v1/events", method, headers)
            self.assertEqual(response.status_code, 400)

    def test_production_rejects_wildcard_without_removing_explicit_sites(self):
        with patch.dict(os.environ, {"ACS_ENV": "production", "ACS_ALLOWED_ORIGINS": "*,https://fixture.invalid/"}):
            self.assertEqual(api._cors_origins(), ["https://fixture.invalid"])
        with patch.dict(os.environ, {"ACS_ENV": "production", "ACS_ALLOWED_ORIGINS": "*"}):
            self.assertEqual(api._cors_origins(), api._DEFAULT_ORIGINS.split(","))
        with patch.dict(os.environ, {"ACS_ENV": "development", "ACS_ALLOWED_ORIGINS": "*"}):
            self.assertEqual(api._cors_origins(), ["*"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
