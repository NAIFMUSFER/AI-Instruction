"""Audit 2026-11-29, first batch: the pre-auth gate counts real visitors, bodies
are capped before any parser or guard, refused workspace calls leave a log line,
and operator alerts reach /health for the uptime workflow. No network."""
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

import acs_ingress as INGRESS  # noqa: E402
import acs_logging as LOGGING  # noqa: E402
from acs_request_admission import AdmissionGate, AdmissionRejected, identity  # noqa: E402


def scope(peer="10.28.245.193", xff=None, path="/v1/auth/signin", method="POST", headers=()):
    h = [(b"content-type", b"application/json")] + list(headers)
    if xff is not None:
        h.append((b"x-forwarded-for", xff.encode()))
    return {"type": "http", "method": method, "path": path, "headers": h, "client": (peer, 443), "state": {}}


class RealVisitor(unittest.TestCase):
    """Render's proxy is the socket peer of every request: keyed on it, one
    client could exhaust the 120/min bucket that every visitor shared."""

    def test_visitors_behind_the_same_proxy_have_their_own_bucket(self):
        gate = AdmissionGate(per_minute=2, global_per_minute=100)
        for _ in range(2):
            gate.acquire(scope(xff="203.0.113.7"))()
        with self.assertRaises(AdmissionRejected):
            gate.acquire(scope(xff="203.0.113.7"))
        gate.acquire(scope(xff="198.51.100.20"))()   # another visitor is not locked out
        self.assertEqual(set(gate.peers), {"203.0.113.7", "198.51.100.20"})

    def test_a_client_cannot_choose_its_bucket(self):
        # The client writes the left part; the trusted proxy appends the real address.
        self.assertEqual(identity(scope(xff="1.2.3.4, 203.0.113.7")), "203.0.113.7")
        self.assertEqual(identity(scope(xff="not-an-ip")), "10.28.245.193")
        self.assertEqual(identity(scope()), "10.28.245.193", "no forwarded header: the socket peer")
        self.assertEqual(identity({"client": ("test-peer", 1)}), "test-peer")


def run_cap(sc, body=b"{}"):
    reached, sent = [], []

    async def app(s, receive, send):
        reached.append(s["path"])
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message):
        sent.append(message)

    asyncio.run(INGRESS.BodyCap(app)(sc, receive, send))
    return reached, sent[0]["status"], (json.loads(sent[1]["body"]) if sent[0]["status"] != 200 else None)


class BodyCap(unittest.TestCase):
    """The admin designer routes parsed a 28 MB body before their token check."""

    def test_an_admin_body_over_16_kb_is_refused_before_any_route_or_guard(self):
        reached, status, body = run_cap(scope(path="/admin/designer/sessions",
                                              headers=[(b"content-length", b"28600000")]))
        self.assertEqual((reached, status, body["error"]["code"]), ([], 413, "ACS_PAYLOAD_TOO_LARGE"))
        reached, status, _ = run_cap(scope(path="/admin/designer/sessions",
                                           headers=[(b"transfer-encoding", b"chunked")]))
        self.assertEqual((reached, status), ([], 413), "an unbounded admin body is refused too")

    def test_ordinary_requests_pass_and_only_huge_bodies_are_refused(self):
        self.assertEqual(run_cap(scope(path="/admin/designer/sessions", headers=[(b"content-length", b"300")]))[:2],
                         (["/admin/designer/sessions"], 200))
        self.assertEqual(run_cap(scope(path="/v1/projects/p/workspace/plan-source",
                                       headers=[(b"content-length", str(11 * 1024 * 1024).encode())]))[1], 200,
                         "a 10-12 MB plan upload keeps its own route's cap")
        self.assertEqual(run_cap(scope(path="/v1/understand", headers=[(b"content-length", str(17 << 20).encode())]))[1], 413)
        self.assertEqual(run_cap(scope(path="/admin/designer/sessions/sesn_x", method="GET"))[1], 200)


class OperatorAlerts(unittest.TestCase):
    """«أُبلغ فريق ACS» was a log line nobody reads; /health now lists the codes of
    the last hour for the uptime workflow, which opens a GitHub issue."""

    def setUp(self):
        LOGGING._ALERTS.clear()

    def test_recent_alerts_are_reported_and_old_ones_drop(self):
        # a day, not an hour, since 2026-12-09: GitHub runs the workflow about twice a day
        LOGGING.alert("DESIGNER_PROVIDER_CREDIT", now=100.0)   # 25 hours before: dropped
        LOGGING.alert("ACS_UPSTREAM_BILLING", now=86500.0)
        self.assertEqual(LOGGING.recent_alerts(now=100.0 + 25 * 3600),
                         [{"code": "ACS_UPSTREAM_BILLING", "minutes_ago": 60}])

    def test_the_designer_credit_refusal_raises_an_alert(self):
        import httpx
        import acs_agent_designer as D
        credit = httpx.Response(400, json={"error": {"type": "invalid_request_error",
                                                     "message": "Your credit balance is too low."}})
        client = D.Client(key="k" * 40, transport=httpx.MockTransport(lambda r: credit))
        with self.assertRaises(D.DesignerError):
            D.status("sesn_b000000001", client=client)
        self.assertEqual([a["code"] for a in LOGGING.recent_alerts()], ["DESIGNER_PROVIDER_CREDIT"])

    def test_health_carries_the_alerts(self):
        source = (ROOT / "acs_understand_api.py").read_text(encoding="utf-8")
        self.assertIn('"alerts": LOGGING.recent_alerts(),', source)
        workflow = (ROOT / ".github" / "workflows" / "uptime-alert.yml").read_text(encoding="utf-8")
        for needle in ('cron: "7,17,27,37,47,57 * * * *"', ".alerts // []", "gh issue create --label acs-alert",
                       'gh issue close "$open"', "PROBLEM: ${{ steps.probe.outputs.problem }}"):
            self.assertIn(needle, workflow)
        self.assertNotIn("uses:", workflow, "no third-party action holds the token")


class RefusalsAreLogged(unittest.TestCase):
    """The designer start that failed at 23:48 left only the access-log line."""

    def test_a_refused_workspace_call_writes_one_line_at_the_right_level(self):
        import acs_workspace_http as WORK
        stream = io.StringIO()
        with patch.object(LOGGING.LOG, "_stream", stream):
            WORK._log_refusal({"state": {"request_id": "req_1"}}, {"action": "design", "project_id": "abcdef12-x"},
                              "DESIGNER_ACCOUNT_DAILY_LIMIT", 409)
            WORK._log_refusal({"state": {}}, {}, "STORE_UNAVAILABLE", 503)
            WORK._log_refusal({"state": {}}, {"action": "state"}, "STALE_REVISION", 400)
        lines = [json.loads(x) for x in stream.getvalue().splitlines()]
        self.assertEqual([(x["level"], x["event"], x["error_code"]) for x in lines],
                         [("warn", "workspace_refused", "DESIGNER_ACCOUNT_DAILY_LIMIT"),
                          ("error", "workspace_refused", "STORE_UNAVAILABLE"),
                          ("info", "workspace_refused", "STALE_REVISION")])
        self.assertEqual((lines[0]["action"], lines[0]["project"], lines[0]["request_id"]), ("design", "abcdef12", "req_1"))

    def test_a_legacy_3d_file_served_after_an_unreadable_compact_one_leaves_a_line(self):
        """Review 2026-12-05: the page's second request hides an unreadable compact 3D
        file from the member, so without this line nobody would learn of it."""
        import acs_workspace_http as WORK
        stream = io.StringIO()
        with patch.object(LOGGING.LOG, "_stream", stream):
            WORK._log_legacy_layout({"state": {"request_id": "req_2"}}, {"action": "artifact", "project_id": "abcdef12-x"})
        line = json.loads(stream.getvalue())
        self.assertEqual((line["level"], line["event"], line["action"], line["project"], line["request_id"]),
                         ("warn", "approved_3d_legacy_layout_served", "artifact", "abcdef12", "req_2"))
        source = (ROOT / "acs_workspace_http.py").read_text(encoding="utf-8")
        self.assertIn('if command.get("layout") == "legacy":\n                    _log_legacy_layout(scope, locals())', source)
        self.assertEqual(source.count("_log_legacy_layout("), 2, "written for the legacy request alone")


class PlanCommandRefusalsAreLogged(unittest.TestCase):
    """Audit BE-03: approve, restore, review and the lock commands go through the
    plan-command route, whose refusals and failures wrote no line of their own."""

    PROJECT = "11111111-1111-4111-8111-111111111111"

    def _run(self, failure):
        import acs_plan_http as HTTP
        from acs_plan_review import PlanError  # noqa: F401  (raised by the cases)

        async def authorize(sc, send):
            sc.setdefault("state", {})["authenticated_user_id"] = "22222222-2222-4222-8222-222222222222"
            return True

        def execute(*args, **kwargs):
            raise failure

        body = json.dumps({"action": "approve", "revision_id": "r1"}).encode("utf-8")

        async def receive():
            return {"type": "http.request", "body": body, "more_body": False}

        sent = []

        async def send(message):
            sent.append(message)

        async def fallback(sc, rc, sd):
            raise AssertionError("not reached")

        sc = {"type": "http", "method": "POST", "path": "/v1/projects/" + self.PROJECT + "/plan/commands",
              "headers": [(b"authorization", b"Bearer t")], "query_string": b"", "state": {}}
        stream = io.StringIO()
        with patch.object(HTTP.AUTH, "authorize_asgi", authorize), \
             patch.object(HTTP.SESSION, "authenticated_supabase_plan_store", lambda sc: object()), \
             patch.object(HTTP.PERSIST, "execute_persisted_plan_command", execute), \
             patch.object(LOGGING.LOG, "_stream", stream):
            asyncio.run(HTTP.PlanCommandMiddleware(fallback)(sc, receive, send))
        status = next(m["status"] for m in sent if m["type"] == "http.response.start")
        payload = json.loads(b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body"))
        return status, payload, [json.loads(x) for x in stream.getvalue().splitlines()]

    def test_a_refusal_writes_one_line_under_the_reference_the_page_shows(self):
        from acs_plan_review import PlanError
        for code, level, status in (("STALE_REVISION", "info", 409), ("APPROVAL_REQUIRED", "info", None),
                                    ("STORE_UNAVAILABLE", "error", None)):
            got, payload, lines = self._run(PlanError(code, "x"))
            if status:
                self.assertEqual(got, status)
            self.assertEqual(len(lines), 1, code)
            line = lines[0]
            self.assertEqual((line["event"], line["error_code"], line["action"], line["project"], line["status"]),
                             ("plan_command_refused", code, "approve", self.PROJECT[:8], got))
            self.assertEqual(line["level"], "error" if got >= 500 else "warn" if got in (401, 403, 409, 429) else "info")
            self.assertEqual(line["request_id"], payload["error"]["request_id"], "the line carries the page's reference")
            self.assertTrue(payload["error"]["request_id"].startswith("req_"))

    def test_an_unexpected_failure_is_logged_with_its_class_and_never_its_text(self):
        status, payload, lines = self._run(RuntimeError("postgres://user:hunter2@db/x"))
        self.assertEqual(status, 500)
        self.assertEqual(payload["error"]["code"], "PLAN_COMMAND_INTERNAL")
        self.assertEqual(len(lines), 1)
        line = lines[0]
        self.assertEqual((line["level"], line["event"], line["action"], line["project"]),
                         ("error", "plan_command_failed", "approve", self.PROJECT[:8]))
        self.assertEqual(line["request_id"], payload["error"]["request_id"])
        self.assertNotIn("hunter2", json.dumps(lines) + json.dumps(payload))

    def test_the_workspace_failure_answer_carries_its_reference_too(self):
        source = (ROOT / "acs_workspace_http.py").read_text(encoding="utf-8")
        self.assertIn('"code": "WORKSPACE_UNAVAILABLE"', source)
        start = source.index('"code": "WORKSPACE_UNAVAILABLE"')
        self.assertIn('"request_id": HTTP._request_id(scope)', source[start:start + 300])
        guard = (ROOT / "public" / "app" / "boot" / "engine-guard.js").read_text(encoding="utf-8")
        self.assertIn('if(typeof rid==="string"&&/^[A-Za-z0-9_-]{4,64}$/.test(rid))failed.requestId=rid;', guard)


if __name__ == "__main__":
    unittest.main(verbosity=2)
