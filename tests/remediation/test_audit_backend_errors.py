#!/usr/bin/env python3
"""Failure answers and the legacy paid routes (audit BE-10, BE-11). No network.

- The workspace's catch-all 503 carries the full error envelope and contract.
- A ValueError inside a plan command is the request's fault: 400
  INVALID_PLAN_COMMAND, in Arabic; any other failure stays 500, in Arabic too.
- The old unscoped paid routes start work only where ACS_ENV is development or
  test (unset reads as development); any other value closes them.
"""
from __future__ import annotations

import asyncio
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("ACS_ENV", "test")

import acs_api_errors as E  # noqa: E402
import acs_async_jobs as ASYNC  # noqa: E402
import acs_logging as LOGGING  # noqa: E402
import acs_plan_http as HTTP  # noqa: E402
import acs_workspace_http as WS  # noqa: E402

PROJECT = "00000000-0000-4000-8000-00000000abcd"
ENVELOPE = {"code", "message", "request_id", "retryable", "upstream"}


def _arabic(text):
    return any("؀" <= ch <= "ۿ" for ch in text)


async def _receive():
    return {"type": "http.request", "body": json.dumps({"action": "approve"}).encode(), "more_body": False}


def _run(app, path, method="POST"):
    sent = []

    async def send(message):
        sent.append(message)
    scope = {"type": "http", "method": method, "path": path, "headers": [(b"authorization", b"Bearer t")],
             "query_string": b"", "state": {}}
    asyncio.run(app(scope, _receive, send))
    status = next(m["status"] for m in sent if m["type"] == "http.response.start")
    body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return status, json.loads(body) if body else None


class PlanCommandFailures(unittest.TestCase):
    def run_command(self, failure):
        async def authorize(scope, send):
            scope.setdefault("state", {})["authenticated_user_id"] = "00000000-0000-4000-8000-000000000001"
            return True

        def execute(*args, **kwargs):
            raise failure

        async def fallback(scope, receive, send):
            raise AssertionError("not reached")
        stream = io.StringIO()
        with patch.object(HTTP.AUTH, "authorize_asgi", authorize), \
                patch.object(HTTP.SESSION, "authenticated_supabase_plan_store", lambda scope: object()), \
                patch.object(HTTP.PERSIST, "execute_persisted_plan_command", execute), \
                patch.object(LOGGING.LOG, "_stream", stream):
            status, body = _run(HTTP.PlanCommandMiddleware(fallback), "/v1/projects/%s/plan/commands" % PROJECT)
        return status, body, [json.loads(x) for x in stream.getvalue().splitlines()]

    def test_a_value_the_engine_cannot_use_is_a_400_in_arabic(self):
        status, body, lines = self.run_command(ValueError("could not convert string to float: 'abc'"))
        self.assertEqual(status, 400)
        self.assertEqual(body["error"]["code"], "INVALID_PLAN_COMMAND")
        self.assertTrue(_arabic(body["error"]["message"]), body["error"]["message"])
        self.assertNotIn("float", json.dumps(body))
        self.assertEqual(set(body["error"]), ENVELOPE)
        self.assertEqual(body["contract"], E.ERROR_CONTRACT_VERSION)
        self.assertEqual(len(lines), 1)
        self.assertEqual((lines[0]["event"], lines[0]["error_class"]), ("plan_command_invalid", "ValueError"))
        self.assertEqual(lines[0]["request_id"], body["error"]["request_id"])

    def test_any_other_failure_stays_a_500_and_speaks_arabic(self):
        status, body, _ = self.run_command(RuntimeError("postgres://user:hunter2@db/x"))
        self.assertEqual((status, body["error"]["code"]), (500, "PLAN_COMMAND_INTERNAL"))
        self.assertTrue(_arabic(body["error"]["message"]), body["error"]["message"])
        self.assertNotIn("hunter2", json.dumps(body))


class WorkspaceCatchAll(unittest.TestCase):
    def test_the_503_carries_the_whole_envelope(self):
        async def authorize(scope, send):
            scope.setdefault("state", {})["authenticated_user_id"] = "00000000-0000-4000-8000-000000000001"
            return True

        def broken(scope):
            raise RuntimeError("store exploded")

        async def fallback(scope, receive, send):
            raise AssertionError("not reached")
        with patch.object(WS.AUTH, "authorize_asgi", authorize), \
                patch.object(WS.SESSION, "authenticated_supabase_plan_store", broken), \
                patch.object(LOGGING.LOG, "_stream", io.StringIO()):
            status, body = _run(WS.WorkspaceMiddleware(fallback), "/v1/projects/%s/workspace" % PROJECT)
        self.assertEqual(status, 503)
        self.assertEqual(body["error"]["code"], "WORKSPACE_UNAVAILABLE")
        self.assertEqual(set(body["error"]), ENVELOPE)
        self.assertIs(body["error"]["retryable"], True)
        self.assertEqual(body["contract"], E.ERROR_CONTRACT_VERSION)
        self.assertTrue(body["error"]["request_id"].startswith("req_"))


class LegacyFence(unittest.TestCase):
    def test_only_development_and_test_open_it(self):
        for value, open_ in (("development", True), ("test", True), ("", True), (" Test ", True),
                             ("production", False), ("Production", False), ("prod", False),
                             ("staging", False), ("preview", False)):
            with patch.dict(os.environ, {"ACS_ENV": value}):
                self.assertIs(ASYNC.legacy_submission_enabled(), open_, repr(value))
                self.assertIs(ASYNC.health_status()["legacy_submission_enabled"], open_, repr(value))
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ACS_ENV", None)
            self.assertIs(ASYNC.legacy_submission_enabled(), True, "unset reads as development")

    def test_an_unknown_environment_answers_like_production(self):
        calls = []

        async def app(scope, receive, send):
            calls.append(scope["path"])

        async def authorized(*args):
            return True
        for path in ("/v1/understand", "/v1/edit"):
            sent = []

            async def send(message):
                sent.append(message)

            async def receive():
                return {"type": "http.request", "body": b"{}"}
            scope = {"type": "http", "method": "POST", "path": path, "headers": [], "state": {}}
            with patch.object(ASYNC.AUTH, "authorize_asgi", side_effect=authorized), \
                    patch.dict(os.environ, {"ACS_ENV": "staging"}):
                asyncio.run(ASYNC.AsyncGenerationMiddleware(app, max_input=1024)(scope, receive, send))
            self.assertEqual(calls, [], path)
            self.assertEqual(sent[0]["status"], 409, path)
            self.assertIn(b"PAID_WORKSPACE_REQUIRED", sent[1]["body"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
