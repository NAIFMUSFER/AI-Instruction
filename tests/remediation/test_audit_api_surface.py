#!/usr/bin/env python3
"""What the live API shows to anyone (audit BE-12, SEC-04, SEC-05, SSC-06, BE-10).

- /health keeps what its public readers use (Render, the uptime workflow, the
  legacy page, CI's build check) and nothing else; the owner reads the rest at
  /admin/health, behind the admin sign-in.
- Production serves no interactive docs and no OpenAPI schema; the designer's
  admin routes are left out of the schema everywhere.
- Every response carries nosniff, HSTS and CORP, whichever layer answered it.
- An unexpected failure tells the page nothing about the exception.
No network, no paid call.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("ACS_ENV", "test")

from fastapi.testclient import TestClient  # noqa: E402

import acs_api_errors as E  # noqa: E402
import acs_logging as LOGGING  # noqa: E402
import acs_understand_api as API  # noqa: E402

OWNER = "00000000-0000-4000-8000-000000000001"
PUBLIC = {"ok", "service", "version", "error_contract", "api_key_configured", "key", "limits", "alerts", "build"}
PRIVATE = {"model_configured", "model", "allowed_models", "allowed_origins_count", "llm", "rate_limit",
           "uploads", "engineering_changes", "logging", "generation_jobs", "async_generation", "cpu_pool",
           "auth_upstream"}
SECURITY = {"x-content-type-options": "nosniff", "strict-transport-security": "max-age=31536000",
            "cross-origin-resource-policy": "same-site"}


async def _owner(scope):
    return OWNER


async def _nobody(scope):
    return None


class Health(unittest.TestCase):
    def setUp(self):
        self.http = TestClient(API.app, raise_server_exceptions=False)

    def test_the_public_answer_holds_what_its_readers_use_and_nothing_more(self):
        LOGGING.alert("ACS_UPSTREAM_BILLING")
        body = self.http.get("/health").json()
        self.assertEqual(set(body), PUBLIC)
        self.assertFalse(PRIVATE & set(body))
        self.assertIs(body["ok"], True)
        self.assertIsInstance(body["api_key_configured"], bool)
        self.assertEqual(body["key"], body["api_key_configured"], "the legacy page reads either name")
        self.assertEqual(body["limits"], {"gen_hour": API.RL_GEN_HOUR}, "only the limit the page states")
        self.assertIn("ACS_UPSTREAM_BILLING", [a["code"] for a in body["alerts"]], "uptime-alert.yml reads these")
        self.assertEqual(set(body["build"]), {"version", "git_sha_short", "built_at", "provenance_verified"})

    def test_the_owner_reads_the_detail_behind_the_admin_sign_in(self):
        with patch.object(API.ADMIN, "admin_actor", _nobody):
            refused = self.http.get("/admin/health")
        self.assertEqual(refused.status_code, 404)
        self.assertNotIn("llm", refused.text)
        with patch.object(API.ADMIN, "admin_actor", _owner):
            got = self.http.get("/admin/health")
            wrong_method = self.http.post("/admin/health")
        self.assertEqual(got.status_code, 200, got.text)
        self.assertEqual(got.headers.get("cache-control"), "no-store")
        detail = got.json()
        self.assertTrue(PRIVATE <= set(detail), sorted(PRIVATE - set(detail)))
        self.assertIn("max_text", detail["limits"])
        self.assertEqual(wrong_method.status_code, 404)
        self.assertNotIn("/admin/health", self.http.get("/openapi.json").json().get("paths", {}))


class TextServices(unittest.TestCase):
    """Two companies answer text, and which comes first depends on the kind of building
    (acs_openai_design.services). With one of the two keys gone the other quietly does
    everything, slower and dearer, and /health, /ready and the owner's page all said
    nothing (audit 25 Dec 2026)."""

    def setUp(self):
        LOGGING._ALERTS.clear()         # what another test was refused is not this one's

    def detail(self, **env):
        keys = {"OPENAI_API_KEY": "", "ACS_TEXT_PROVIDER": "", "ACS_ENV": "production", **env}
        with patch.dict(os.environ, keys), patch.object(API.ADMIN, "admin_actor", _owner), \
                patch.object(API.OAD.AT, "key", lambda: "k"):
            return TestClient(API.app).get("/admin/health").json()["text_services"]

    def test_the_owner_sees_a_missing_first_service(self):
        lost = self.detail()
        self.assertEqual((lost["ok"], lost["openai"]["key"], lost["openai"]["in_use"]), (False, False, False))
        both = self.detail(OPENAI_API_KEY="k")
        self.assertEqual((both["ok"], both["openai"], both["anthropic"]),
                         (True, *[{"key": True, "in_use": True, "refused": None}] * 2))

    def test_a_chosen_rollback_is_not_reported_as_a_fault(self):
        back = self.detail(OPENAI_API_KEY="k", ACS_TEXT_PROVIDER="anthropic")
        self.assertEqual((back["ok"], back["openai"]), (True, {"key": True, "in_use": False, "refused": None}))

    def test_an_empty_switch_is_no_rollback(self):
        """A blueprint creates a value left blank as an empty string."""
        with patch.dict(os.environ, {"ACS_ENV": "production", "ACS_TEXT_PROVIDER": "", "OPENAI_API_KEY": "k"}):
            self.assertTrue(API.OAD.OA.enabled())


class Docs(unittest.TestCase):
    def test_the_designer_admin_routes_are_not_in_the_schema(self):
        paths = TestClient(API.app).get("/openapi.json").json().get("paths", {})
        self.assertFalse([p for p in paths if p.startswith("/admin")], sorted(paths))

    def test_production_serves_no_docs_and_no_schema(self):
        probe = (
            "import json, acs_understand_api as A\n"
            "from fastapi.testclient import TestClient\n"
            "c = TestClient(A.app)\n"
            "print(json.dumps({'urls': [A.app.docs_url, A.app.redoc_url, A.app.openapi_url],\n"
            "  'status': [c.get(p).status_code for p in ('/docs', '/redoc', '/openapi.json')],\n"
            "  'root': c.get('/').json()}))\n")
        env = {k: v for k, v in os.environ.items() if not k.startswith("ACS_AUTH")}
        env.update(ACS_ENV="production", PYTHONPATH=str(ROOT))
        out = subprocess.run([sys.executable, "-c", probe], cwd=ROOT, env=env, capture_output=True,
                             text=True, timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr[-2000:])
        got = json.loads(out.stdout.strip().splitlines()[-1])
        self.assertEqual(got["urls"], [None, None, None])
        self.assertEqual(got["status"], [404, 404, 404])
        self.assertNotIn("docs", got["root"])

    def test_development_keeps_them(self):
        http = TestClient(API.app)
        self.assertEqual(http.get("/openapi.json").status_code, 200)
        self.assertEqual(http.get("/").json().get("docs"), "/docs")


class SecurityHeaders(unittest.TestCase):
    def setUp(self):
        self.http = TestClient(API.app, raise_server_exceptions=False)

    def assert_headers(self, response, where):
        for name, value in SECURITY.items():
            self.assertEqual(response.headers.get_list(name), [value], "%s: %s" % (where, name))

    def test_every_layer_answers_with_them_once(self):
        project = "/v1/projects/00000000-0000-4000-8000-00000000abcd"
        for method, path in (("GET", "/health"), ("GET", "/"), ("GET", "/no-such-route"),
                             ("POST", "/health"), ("POST", project + "/workspace"),
                             ("POST", project + "/plan/commands")):
            response = self.http.request(method, path, json={})
            self.assert_headers(response, "%s %s (HTTP %s)" % (method, path, response.status_code))

    def test_a_preflight_carries_them_too(self):
        response = self.http.options("/v1/understand", headers={
            "Origin": API._origins[0], "Access-Control-Request-Method": "POST"})
        self.assert_headers(response, "preflight")


class UnexpectedFailure(unittest.TestCase):
    def test_the_page_is_told_nothing_about_the_exception(self):
        import asyncio
        from starlette.requests import Request
        scope = {"type": "http", "method": "GET", "path": "/x", "headers": [], "query_string": b"",
                 "state": {}}

        async def call_next(request):
            raise ValueError("postgres://user:hunter2@db/x")
        response = asyncio.run(API.acs_envelope_middleware(Request(scope), call_next))
        body = json.loads(response.body)
        self.assertEqual(response.status_code, 500)
        self.assertEqual(body["error"]["code"], E.ACS_INTERNAL)
        self.assertEqual(body["error"]["message"], E.MESSAGE_AR[E.ACS_INTERNAL])
        self.assertNotIn("ValueError", response.body.decode("utf-8"))
        self.assertNotIn("hunter2", response.body.decode("utf-8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
