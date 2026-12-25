"""First-party journey events (review finding 22) offline: POST /v1/events
(acs_journey), the owner's «رحلة المستخدم» section (acs_admin), the five call
sites in the visitor page and the signed-in workspace, and the privacy page.

The decision for a body over the 8 KB cap: 204 and nothing stored, as for every
other body this route drops, so a page never shows an error from here. A body
declared over the server's 16 MB cap is answered 413 by acs_ingress.BodyCap
before any route, as for every route; both are pinned below.

No network, no database, no paid call: the write is an injected writer, the
sign-in check a stand-in that names the verified account, and the Supabase call
a stand-in for urllib's.
"""
from __future__ import annotations

import asyncio
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import unittest
import urllib.error
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import acs_admin as A  # noqa: E402
import acs_ingress as INGRESS  # noqa: E402
import acs_journey as J  # noqa: E402
import acs_logging as LOGGING  # noqa: E402
import acs_request_admission as ADMISSION  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402
from acs_supabase_plan_store import SupabasePlanStore  # noqa: E402

ANON = "5e1f0c2a-3b4d-4e5f-8a6b-7c8d9e0f1a2b"
OWNER = "0a1b2c3d-0000-4000-8000-00000000000a"
OTHER = "0a1b2c3d-0000-4000-8000-00000000000b"
PROJECT = "9f8e7d6c-5b4a-4392-8170-6f5e4d3c2b1a"
KEY = "k" * 40
BRIEF = "فيلا دورين على أرض ٢٠×٣٠ للعائلة"
FIELDS = {"event", "surface", "kind", "code", "project"}


def body(events, anon=ANON, **extra):
    return json.dumps(dict({"anon_id": anon, "events": events}, **extra), ensure_ascii=False).encode("utf-8")


class Writer:
    """The injected writer: what reached the database, and nothing else."""

    def __init__(self, error=None):
        self.calls, self.error = [], error

    def __call__(self, anon, account, events):
        self.calls.append((anon, account, [dict(e) for e in events]))
        if self.error:
            raise self.error
        return len(events)


def authorize_as(actor):
    async def authorize(scope, send):
        if actor is None:                              # a refusal answers itself
            await send({"type": "http.response.start", "status": 401, "headers": []})
            await send({"type": "http.response.body", "body": b"{}"})
            return False
        scope.setdefault("state", {})["authenticated_user_id"] = actor
        return True
    return authorize


class Endpoint(unittest.TestCase):
    """The route as deployed: TestClient on the real ASGI app."""

    def setUp(self):
        from fastapi.testclient import TestClient
        import acs_understand_api as API
        import acs_auth as AUTH
        self.API, self.AUTH = API, AUTH
        self.http = TestClient(API.app)
        self.writer = Writer()
        self.origin = API._origins[0]
        J.reset_status()
        self.addCleanup(J.reset_status)
        for p in (patch.object(J, "GATE", ADMISSION.AdmissionGate(concurrency=4, per_minute=60, global_per_minute=1200)),
                  patch.object(J, "configured", lambda: True),
                  patch.object(J, "supabase_writer", self.writer)):
            p.start()
            self.addCleanup(p.stop)

    def post(self, content, *, actor="none", headers=None):
        hdrs = {"Content-Type": "text/plain;charset=UTF-8", "Origin": self.origin}
        hdrs.update(headers or {})
        if actor != "none":
            hdrs["Authorization"] = "Bearer t"
            with patch.object(self.AUTH, "authorize_asgi", authorize_as(actor)):
                return self.http.post("/v1/events", content=content, headers=hdrs)
        return self.http.post("/v1/events", content=content, headers=hdrs)

    def test_a_valid_batch_is_stored_and_answered_204(self):
        events = [{"event": "brief_started", "surface": "visitor"},
                  {"event": "preview_shown", "surface": "visitor"},
                  {"event": "plan_drawn", "surface": "visitor", "kind": "quick"},
                  {"event": "saved", "surface": "workspace", "kind": "approve"},
                  {"event": "failed", "surface": "workspace", "code": "HEAD_CHANGED"}]
        # FB-03: workspace steps come with the account the server verifies.
        res = self.post(body(events), actor=OTHER)
        self.assertEqual(res.status_code, 204)
        self.assertEqual(res.content, b"")
        self.assertEqual(self.writer.calls, [(ANON, OTHER, events)])
        self.assertEqual(J.status()["state"], "active")
        self.assertEqual(J.status()["stored"], 5)

    def test_an_unknown_step_is_left_out_not_an_error(self):
        res = self.post(body([
            {"event": "page_view", "surface": "visitor"},
            {"event": "brief_started", "surface": "admin"},
            {"event": "plan_drawn", "surface": "visitor"},                       # no kind
            {"event": "saved", "surface": "visitor", "kind": "quick"},           # another step's kind
            {"event": "brief_started", "surface": "visitor", "brief": BRIEF, "name": "مشروعي",
             "kind": "quick", "file": "plan.pdf", "size": 120},
            {"event": "failed", "surface": "visitor", "code": "تعذّر الحفظ على الجهاز", "message": BRIEF},
            "brief_started", None, 7,
        ]))
        self.assertEqual(res.status_code, 204)
        (anon, account, events), = self.writer.calls
        self.assertEqual(events, [{"event": "brief_started", "surface": "visitor"},
                                  {"event": "failed", "surface": "visitor", "code": "UNKNOWN"}])
        stored = json.dumps(self.writer.calls, ensure_ascii=False)
        for word in (BRIEF, "مشروعي", "plan.pdf", "تعذّر"):
            self.assertNotIn(word, stored, "nothing but the step's own fields")
        self.writer.calls.clear()
        self.assertEqual(self.post(body([{"event": "page_view", "surface": "visitor"}])).status_code, 204)
        self.assertEqual(self.writer.calls, [], "nothing left: no write at all")

    def test_more_than_twenty_events_are_trimmed_to_the_first_twenty(self):
        events = [{"event": "failed", "surface": "visitor", "code": "CODE_%02d" % i} for i in range(30)]
        self.assertEqual(self.post(body(events)).status_code, 204)
        (_, _, stored), = self.writer.calls
        self.assertEqual(stored, events[:J.MAX_EVENTS])
        self.writer.calls.clear()
        mixed = [{"event": "page_view", "surface": "visitor"}] * 20 + [{"event": "brief_started", "surface": "visitor"}]
        self.post(body(mixed))
        self.assertEqual(self.writer.calls, [], "the 21st is not read even when the first twenty are dropped")

    def test_a_body_over_8_kb_is_204_and_nothing_is_stored(self):
        events = [{"event": "brief_started", "surface": "visitor", "pad": "x" * 9000}]
        raw = body(events)
        self.assertGreater(len(raw), J.MAX_BODY)
        res = self.post(raw)
        self.assertEqual(res.status_code, 204)
        self.assertEqual(self.writer.calls, [])
        under = body([{"event": "brief_started", "surface": "visitor", "pad": "x" * 8000}])
        self.assertLessEqual(len(under), J.MAX_BODY)
        self.assertEqual(self.post(under).status_code, 204)
        self.assertEqual(len(self.writer.calls), 1, "a body just under the cap is read")

    def test_a_body_declared_over_the_server_cap_is_413_before_the_route(self):
        sent = []

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            sent.append(message)
        scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST",
                 "scheme": "https", "path": "/v1/events", "raw_path": b"/v1/events", "query_string": b"",
                 "root_path": "", "client": ("203.0.113.9", 4000), "server": ("testserver", 443),
                 "headers": [(b"host", b"testserver"), (b"content-type", b"text/plain"),
                             (b"content-length", str(INGRESS.GLOBAL_MAX_BYTES + 1).encode())]}
        asyncio.run(self.API.app(scope, receive, send))
        self.assertEqual(sent[0]["status"], 413)
        self.assertEqual(self.writer.calls, [])

    def test_malformed_bodies_are_204(self):
        for raw in (b"", b"{not json", b"[]", b'"x"', body([], anon=ANON), body([{"event": "brief_started",
                    "surface": "visitor"}], anon="not-an-id"), body([{"event": "brief_started", "surface": "visitor"}],
                    anon=ANON + "0"), json.dumps({"anon_id": ANON, "events": {"0": 1}}).encode(), b"\xff\xfe"):
            with self.subTest(raw=raw[:40]):
                self.assertEqual(self.post(raw).status_code, 204)
        self.assertEqual(self.writer.calls, [])
        self.post(body([{"event": "brief_started", "surface": "visitor"}], anon=ANON.upper()))
        self.assertEqual(self.writer.calls[0][0], ANON, "an id in capitals is the same id")

    def test_no_account_is_ever_taken_from_the_body(self):
        # A visitor step without a token: kept, with no account and no project.
        visitor = [{"event": "plan_drawn", "surface": "visitor", "kind": "quick", "project": PROJECT,
                    "account_id": OWNER, "user_id": OWNER}]
        self.post(body(visitor, account_id=OWNER, account=OWNER, user_id=OWNER))
        (_, account, stored), = self.writer.calls
        self.assertIsNone(account, "no token: no account, whatever the body says")
        self.assertEqual(stored, [{"event": "plan_drawn", "surface": "visitor", "kind": "quick"}],
                         "and no project without an account")
        self.writer.calls.clear()
        # FB-03: a workspace step without a verified account is no one's journey: not stored.
        events = [{"event": "saved", "surface": "workspace", "kind": "save", "project": PROJECT,
                   "account_id": OWNER, "user_id": OWNER}]
        self.post(body(events, account_id=OWNER, account=OWNER, user_id=OWNER))
        self.assertEqual(self.writer.calls, [], "no token: the workspace step is dropped")
        self.post(body(events, account_id=OWNER), actor=OTHER)
        (_, account, stored), = self.writer.calls
        self.assertEqual(account, OTHER, "the account the token names, not the body's")
        self.assertEqual(stored[0]["project"], PROJECT)
        self.writer.calls.clear()
        res = self.post(body(events + visitor, account_id=OWNER), actor=None)
        self.assertEqual(res.status_code, 204, "a refused token is not an error here either")
        (_, account, stored), = self.writer.calls
        self.assertIsNone(account)
        self.assertEqual([e["surface"] for e in stored], ["visitor"], "only the visitor step is kept")
        self.writer.calls.clear()
        self.post(body(events), actor="ci-authenticated-user")
        self.assertEqual(self.writer.calls, [], "a subject that is not an account id is not an account")
        # The three dropped workspace steps are counted as not saved, and apart,
        # so the owner page's figure is whole; the writer's state is untouched.
        st = J.status()
        self.assertEqual((st["unsigned"], st["dropped"], st["state"]), (3, 3, "active"))
        with patch.dict(os.environ, {"ACS_JOURNEY_WRITE_KEY": ""}):
            self.assertEqual(A.journey_writer()["unsigned"], 3)

    def test_nothing_of_the_request_but_its_steps_reaches_the_writer(self):
        self.post(body([{"event": "brief_started", "surface": "visitor"}]),
                  headers={"X-Forwarded-For": "198.51.100.7", "User-Agent": "Secret-Browser/1.0",
                           "Referer": "https://example.test/private-page"})
        (anon, account, events), = self.writer.calls
        text = json.dumps(self.writer.calls)
        for leaked in ("198.51.100.7", "Secret-Browser", "private-page", "testclient"):
            self.assertNotIn(leaked, text)
        self.assertTrue(all(set(e) <= FIELDS for e in events))

    def test_only_the_sites_own_origin_or_none(self):
        events = body([{"event": "brief_started", "surface": "visitor"}])
        self.post(events, headers={"Origin": "https://evil.example"})
        self.assertEqual(self.writer.calls, [], "another site's page")
        self.http.post("/v1/events", content=events)                        # a tool, no Origin header
        self.assertEqual(len(self.writer.calls), 1)
        self.assertEqual(self.post(events, headers={"Origin": self.origin + "/"}).status_code, 204)
        self.assertEqual(len(self.writer.calls), 2)

    def test_the_rate_is_the_admission_gates_and_its_answer_still_204(self):
        events = body([{"event": "brief_started", "surface": "visitor"}])
        with patch.object(J, "GATE", ADMISSION.AdmissionGate(concurrency=4, per_minute=2, global_per_minute=1200)):
            codes = [self.post(events).status_code for _ in range(4)]
        self.assertEqual(codes, [204] * 4)
        self.assertEqual(len(self.writer.calls), 2, "over the rate: dropped")
        self.assertIsNot(J.GATE, ADMISSION.GATE, "a budget of its own, not the sign-in's")
        self.assertIs(J.ADMISSION.identity, ADMISSION.identity)

    def test_a_failed_write_is_logged_once_at_warning_without_the_payload(self):
        logged = io.StringIO()
        self.writer.error = J.WriteError("JOURNEY_UNAVAILABLE")
        events = body([{"event": "failed", "surface": "visitor", "code": "SECRET_CODE_X"}])
        with patch.object(LOGGING.LOG, "_stream", logged):
            for _ in range(3):
                self.assertEqual(self.post(events).status_code, 204)
        lines = [json.loads(line) for line in logged.getvalue().splitlines() if line.strip()]
        failed = [line for line in lines if "journey_write_failed" in json.dumps(line)]
        self.assertEqual(len(failed), 1, logged.getvalue())
        self.assertIn("warn", json.dumps(failed[0]).lower())
        self.assertIn("JOURNEY_UNAVAILABLE", json.dumps(failed[0]))
        for leaked in (ANON, "SECRET_CODE_X", "brief_started"):
            self.assertNotIn(leaked, logged.getvalue())
        self.assertEqual(J.status()["dropped"], 3)
        self.writer.error = None
        with patch.object(LOGGING.LOG, "_stream", logged):
            self.post(events)
        self.assertIn("journey_write_recovered", logged.getvalue())
        self.assertEqual(J.status()["state"], "active")

    def test_a_writer_that_breaks_is_still_204(self):
        self.writer.error = RuntimeError(BRIEF)
        logged = io.StringIO()
        with patch.object(LOGGING.LOG, "_stream", logged), patch.object(self.API.LOG, "_stream", logged):
            self.assertEqual(self.post(body([{"event": "brief_started", "surface": "visitor"}])).status_code, 204)
        self.assertNotIn(BRIEF, logged.getvalue())
        self.assertEqual(J.status()["state"], "JOURNEY_UNAVAILABLE")

    def test_without_the_write_key_nothing_is_sent_anywhere(self):
        with patch.object(J, "configured", lambda: False), patch.object(LOGGING.LOG, "_stream", io.StringIO()):
            self.assertEqual(self.post(body([{"event": "brief_started", "surface": "visitor"}])).status_code, 204)
        self.assertEqual(self.writer.calls, [])
        self.assertEqual(J.status()["state"], "JOURNEY_OFF")

    def test_the_route_is_not_in_the_published_schema(self):
        self.assertNotIn("/v1/events", self.http.get("/openapi.json").json().get("paths", {}))


class SupabaseWrite(unittest.TestCase):
    """public.acs_journey_record through urllib, answered by a stand-in."""
    ENV = {J.KEY_ENV: KEY, "ACS_AUTH_SUPABASE_URL": "https://example.supabase.co",
           "ACS_AUTH_SUPABASE_PUBLISHABLE_KEY": "publishable-key"}

    def answer(self, status, payload, sent):
        class Response:
            def __init__(self):
                self.status = status

            def read(self, n=-1):
                return json.dumps(payload).encode()

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def urlopen(request, timeout):
            sent.append((request, timeout))
            if status >= 400:
                raise urllib.error.HTTPError(request.full_url, status, "x", {}, io.BytesIO(json.dumps(payload).encode()))
            return Response()
        return urlopen

    def test_the_rpc_is_called_with_the_publishable_key_and_the_write_key_in_the_body(self):
        sent = []
        events = [{"event": "brief_started", "surface": "visitor"}]
        with patch.dict(os.environ, self.ENV), patch("urllib.request.urlopen", self.answer(200, {"stored": 1, "expired": 0}, sent)):
            self.assertTrue(J.configured())
            self.assertEqual(J.supabase_writer(ANON, OWNER, events), 1)
        (request, timeout), = sent
        self.assertEqual(request.full_url, "https://example.supabase.co/rest/v1/rpc/acs_journey_record")
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.get_header("Apikey"), "publishable-key")
        self.assertIsNone(request.get_header("Authorization"), "no service key, no user token")
        self.assertEqual(json.loads(request.data), {"p_key": KEY, "p_anon": ANON, "p_account": OWNER, "p_events": events})
        self.assertLessEqual(timeout, 5)

    def test_refusals_become_codes(self):
        cases = ((404, {"code": "PGRST202", "message": "Could not find the function"}, "JOURNEY_MISSING"),
                 (400, {"code": "P0001", "message": "ACS_JOURNEY_REFUSED"}, "JOURNEY_REFUSED"),
                 (500, {"message": "boom"}, "JOURNEY_UNAVAILABLE"),
                 (200, {"unexpected": True}, "JOURNEY_UNAVAILABLE"))
        for status, payload, code in cases:
            with self.subTest(code=code, status=status), patch.dict(os.environ, self.ENV), \
                    patch("urllib.request.urlopen", self.answer(status, payload, [])):
                with self.assertRaises(J.WriteError) as raised:
                    J.supabase_writer(ANON, None, [])
                self.assertEqual(raised.exception.code, code)

        def offline(request, timeout):
            raise urllib.error.URLError("offline")
        with patch.dict(os.environ, self.ENV), patch("urllib.request.urlopen", offline):
            with self.assertRaises(J.WriteError) as raised:
                J.supabase_writer(ANON, None, [])
        self.assertEqual(raised.exception.code, "JOURNEY_UNAVAILABLE")

    def test_no_key_or_no_store_is_off(self):
        for env in ({J.KEY_ENV: ""}, {J.KEY_ENV: "short"}, {J.KEY_ENV: "k" * 257},
                    dict(self.ENV, ACS_AUTH_SUPABASE_URL="http://example.supabase.co"),
                    dict(self.ENV, ACS_AUTH_SUPABASE_PUBLISHABLE_KEY="")):
            with self.subTest(env=sorted(env)), patch.dict(os.environ, dict(self.ENV, **env)):
                self.assertFalse(J.configured())
                with self.assertRaises(J.WriteError) as raised:
                    J.supabase_writer(ANON, None, [])
                self.assertEqual(raised.exception.code, "JOURNEY_OFF")


# ── the admin section ───────────────────────────────────────────────────────
def surface(ids, reached, both, failures=()):
    return {"ids": ids, "reached": reached, "both": both, "failures": list(failures)}


JOURNEY = {"windows": [
    {"days": 7, "surfaces": {
        "visitor": surface(80, {"visited": 80, "brief_started": 40, "preview_shown": 20, "plan_drawn": 12, "saved": 3, "failed": 9},
                           {"visited>brief_started": 36, "brief_started>preview_shown": 18, "preview_shown>plan_drawn": 12, "plan_drawn>saved": 3},
                           [{"code": "LOCAL_PROGRAM_UNSUPPORTED", "events": 11, "ids": 7},
                            {"code": "DRAFT_CHANGED", "events": 2, "ids": 2}]),
        "workspace": surface(0, {}, {})},
     "accounts": {"signed_up": 5, "started": 2, "version": 3, "approved": 1, "names": ["x"]}},
    {"days": 30, "surfaces": {
        "visitor": surface(3, {"brief_started": 0, "preview_shown": 3, "plan_drawn": 9, "saved": 1},
                           {"brief_started>preview_shown": 0, "preview_shown>plan_drawn": 99, "plan_drawn>saved": 1},
                           [{"code": "not a code", "events": 1, "ids": 1}]),
        "workspace": surface(5, {"brief_started": 5, "preview_shown": 4, "plan_drawn": 3, "saved": 2, "failed": 1},
                             {"brief_started>preview_shown": 4, "preview_shown>plan_drawn": 3, "plan_drawn>saved": 2},
                             [{"code": "HEAD_CHANGED", "events": 1, "ids": 1}])}}],
    "expired": 0, "as_of": "2026-12-08T10:00:00Z"}


class Store:
    def __init__(self, answer=None, error=None):
        self.calls, self.answer, self.error = [], answer, error

    def _rpc(self, name, payload):
        self.calls.append((name, payload))
        if self.error:
            raise self.error
        return self.answer


class AdminSection(unittest.TestCase):
    def setUp(self):
        J.reset_status()
        self.addCleanup(J.reset_status)

    def test_distinct_ids_per_step_and_the_conversion_from_the_step_before(self):
        windows = A.shape_journey(JOURNEY)
        self.assertEqual([w["days"] for w in windows], [7, 30])
        visitor = windows[0]["surfaces"]["visitor"]
        self.assertEqual(visitor["ids"], 80)
        self.assertEqual([(s["step"], s["ids"], s["from_previous_pct"]) for s in visitor["steps"]], [
            ("visited", 80, None), ("brief_started", 40, 45.0), ("preview_shown", 20, 45.0), ("plan_drawn", 12, 60.0), ("saved", 3, 25.0)])
        self.assertEqual(visitor["failed_ids"], 9)
        self.assertEqual(visitor["failures"][0], {"code": "LOCAL_PROGRAM_UNSUPPORTED", "events": 11, "ids": 7})
        empty = windows[0]["surfaces"]["workspace"]
        self.assertEqual([s["from_previous_pct"] for s in empty["steps"]], [None] * 5, "nobody before: no share")
        odd = windows[1]["surfaces"]["visitor"]
        self.assertEqual([s["from_previous_pct"] for s in odd["steps"]], [None, None, None, 100.0, 11.1],
                         "never over 100%, never divided by none")
        self.assertEqual(odd["failures"][0]["code"], "UNKNOWN", "a code is a code, never text")
        self.assertEqual(windows[1]["surfaces"]["workspace"]["steps"][4]["from_previous_pct"], 66.7)
        self.assertEqual(windows[0]["accounts"], {"signed_up": 5, "started": 2, "version": 3, "approved": 1}, "counts only")
        self.assertIsNone(windows[1]["accounts"], "a database that does not say is not zero")

    def test_an_answer_that_is_not_one_is_none(self):
        for bad in (None, [], {"windows": "x"}, {"windows": ["x"]}):
            self.assertIsNone(A.shape_journey(bad))

    def test_the_section_reads_the_admin_function_and_never_breaks_the_page(self):
        store = Store(JOURNEY)
        with patch.dict(os.environ, {"ACS_DESIGNER_USER_IDS": "", "ACS_JOURNEY_TRIAL_START": ""}):
            out = A.journey_section(store, OWNER)
        # FB-03: from the trial's start (default 2026-12-15), without the owner's and QA accounts.
        self.assertEqual(store.calls, [(A.JOURNEY_RPC, {"p_since": "2026-12-15T00:00:00Z", "p_exclude": []})])
        self.assertEqual((out["since"], out["excluded"]), ("2026-12-15T00:00:00Z", 0))
        self.assertIsNone(out["error"])
        self.assertEqual(len(out["windows"]), 2)
        with patch.dict(os.environ, {"ACS_DESIGNER_USER_IDS": "", "ACS_JOURNEY_TRIAL_START": ""}):
            told = A.journey_section(Store(dict(JOURNEY, excluded=14)), OWNER)
        self.assertEqual(told["excluded"], 14, "the accounts the database left out, its own lists included")
        missing = A.journey_section(Store(error=PlanError("ADMIN_JOURNEY_MISSING", "x")), OWNER)
        self.assertIn(J.MIGRATION, missing["error"]["message"])
        trial = A.journey_section(Store(error=PlanError("ADMIN_JOURNEY_TRIAL_MISSING", "x")), OWNER)
        self.assertIn(A.JOURNEY_TRIAL_MIGRATION, trial["error"]["message"])
        self.assertIsNone(trial["windows"], "no numbers that would count the owner or the time before the trial")
        listed = A.journey_section(Store(error=PlanError("ADMIN_NOT_LISTED", "x")), OWNER)
        self.assertEqual(listed["error"]["code"], "ADMIN_NOT_LISTED")
        broken = A.journey_section(Store(error=RuntimeError("x")), OWNER)
        self.assertIsNotNone(broken["error"])
        self.assertIsNone(broken["windows"])
        shared = {"code": "STORE_UNAVAILABLE", "message": "x"}
        self.assertEqual(A.journey_section(None, OWNER, shared)["error"], shared, "the report's own error, not asked twice")

    def test_the_function_missing_is_named_by_the_store(self):
        def transport(*, method, url, headers, body, timeout):
            return 404, json.dumps({"code": "PGRST202", "message": "Could not find the function"}).encode()
        store = SupabasePlanStore("https://example.supabase.co", "publishable", "token", actor_id=OWNER, transport=transport)
        with self.assertRaises(PlanError) as raised:
            store._rpc("acs_admin_journey", {})
        self.assertEqual(raised.exception.code, "ADMIN_JOURNEY_MISSING")
        with self.assertRaises(PlanError) as raised:
            store._rpc(A.JOURNEY_RPC, {"p_since": "2026-12-15T00:00:00Z", "p_exclude": []})
        self.assertEqual(raised.exception.code, "ADMIN_JOURNEY_TRIAL_MISSING")

    def test_the_writer_shows_the_keys_hash_never_the_key(self):
        with patch.dict(os.environ, {J.KEY_ENV: ""}):
            self.assertEqual(A.journey_writer()["state"], "no_key")
            self.assertNotIn("sql", A.journey_writer())
        with patch.dict(os.environ, {J.KEY_ENV: KEY}):
            writer = A.journey_writer()
            self.assertEqual(writer["state"], "idle")
            digest = hashlib.sha256(KEY.encode()).hexdigest()
            self.assertIn("'%s'" % digest, writer["sql"])
            self.assertIn("acs_private.acs_journey_writer", writer["sql"])
            self.assertNotIn(KEY, json.dumps(writer))
            J._note("active", stored=4)
            self.assertNotIn("sql", A.journey_writer(), "once rows are stored the line is not needed")
            J._note("JOURNEY_REFUSED", dropped=2)
            refused = A.journey_writer()
            self.assertIn(digest, refused["sql"])
            self.assertEqual((refused["stored"], refused["dropped"]), (4, 2))
            self.assertNotIn(KEY, json.dumps(refused))
        for state in ("no_key", "idle", "active", "JOURNEY_OFF", "JOURNEY_MISSING", "JOURNEY_REFUSED", "JOURNEY_UNAVAILABLE"):
            self.assertRegex(A.WRITER_MESSAGES[state], r"[؀-ۿ]", "Arabic for the owner")


    def test_the_owner_page_has_the_section(self):
        html = (ROOT / "public/admin/index.html").read_text(encoding="utf-8")
        self.assertIn('<h2 id="hJourney">رحلة المستخدم</h2>', html)
        self.assertIn('<div id="journey"></div>', html)
        module = (ROOT / "public/admin/admin.mjs").read_text(encoding="utf-8")
        self.assertIn("renderJourney(data.journey, data.database_error);", module)
        section = module[module.index("function renderJourney"):module.index("function renderSettings")]
        for step in ("visited", "brief_started", "preview_shown", "plan_drawn", "saved"):
            self.assertIn(step, module[module.index("const JOURNEY_STEPS"):module.index("function renderJourney")])
        self.assertIn("from_previous_pct", section)
        self.assertNotIn("innerHTML", section)


# ── the five moments, in the pages ──────────────────────────────────────────
def calls(source):
    """Every journey('<event>', {...}) call of a module: (event, the fields' keys, surface, kinds)."""
    out = []
    for match in re.finditer(r"\bjourney\(\s*", source):
        start, depth, i = match.end(), 1, match.end()
        while depth and i < len(source):
            depth += {"(": 1, ")": -1}.get(source[i], 0)
            i += 1
        args = source[start:i - 1]
        head = re.match(r"""(['"])(\w+)\1\s*,\s*""", args)
        if not head:
            out.append((None, args, None, set()))
            continue
        keys = set(re.findall(r"[{,]\s*(\w+)\s*:", args[head.end():]))
        surface = re.findall(r"surface\s*:\s*'(\w+)'", args)
        kinds = set(re.findall(r"'(quick|designer|save|approve)'", args))
        out.append((head.group(2), keys, surface, kinds))
    return out


SITES = {
    "visitor": ("public/app/ui/guest-workspace.js", "public/app/ui/guest-software-studio.mjs", "public/app/trust/wiring.js"),
    "workspace": ("public/app/ui/connected-workspace.mjs", "public/app/ui/plan-upload.mjs"),
}


class TrialReport(unittest.TestCase):
    """FB-03: the owner's report starts at the trial and leaves out the owner and QA."""

    def test_the_left_out_accounts_are_the_designer_exemption_list(self):
        import acs_designer_workspace as W
        qa = "0a1b2c3d-0000-4000-8000-00000000000c"
        listed = " %s , *, %s,not-an-id ,%s" % (OWNER.upper(), qa, OWNER)
        store = Store({"windows": []})
        with patch.dict(os.environ, {"ACS_DESIGNER_USER_IDS": listed, "ACS_JOURNEY_TRIAL_START": ""}):
            self.assertTrue(W.unlimited(qa) and not W.unlimited(OTHER), "the same list exempts them from the limit")
            out = A.journey_section(store, OWNER)
        (name, payload), = store.calls
        self.assertEqual(name, "acs_admin_journey_since")
        self.assertEqual(payload["p_exclude"], sorted([OWNER, qa]), "ids only: «*» and words name nobody")
        self.assertEqual(out["excluded"], 2)
        source = (ROOT / "acs_admin.py").read_text(encoding="utf-8")
        self.assertIn("W._listed()", source.split("def journey_excluded", 1)[1].split("def ", 1)[0],
                      "read from the server's list, never written into the code")

    def test_the_trial_start_is_a_setting_with_a_default(self):
        for value, expected in (("", "2026-12-15T00:00:00Z"), ("2027-01-02", "2027-01-02T00:00:00Z"),
                                ("2027-01-02T09:30:00+03:00", "2027-01-02T06:30:00Z"),
                                ("not a date", "2026-12-15T00:00:00Z")):
            with self.subTest(value=value), patch.dict(os.environ, {"ACS_JOURNEY_TRIAL_START": value}):
                store = Store({"windows": []})
                out = A.journey_section(store, OWNER)
                self.assertEqual(store.calls[0][1]["p_since"], expected)
                self.assertEqual(out["since"], expected)

    def test_the_report_function_only_reads(self):
        sql = (ROOT / A.JOURNEY_TRIAL_MIGRATION).read_text(encoding="utf-8")
        sql = sql[sql.index("function public.acs_admin_journey_since"):]
        body = sql.split("as $$", 1)[1].split("$$;", 1)[0].lower()
        for verb in ("delete ", "insert ", "update ", "truncate", "acs_journey_expire"):
            self.assertNotIn(verb, body, "the report deletes and changes nothing")
        self.assertIn("stable security definer", sql)
        self.assertIn("acs_is_admin()", body)


class CallSites(unittest.TestCase):
    def test_each_surface_calls_the_five_steps(self):
        for side, files in SITES.items():
            seen, kinds = set(), set()
            for name in files:
                source = (ROOT / name).read_text(encoding="utf-8")
                self.assertRegex(source, r"import\s*\{\s*journey\s*\}\s*from\s*'\.\./core/journey\.mjs'", name)
                found = calls(source)
                self.assertTrue(found, name)
                for event, keys, surface, kind in found:
                    with self.subTest(file=name, event=event):
                        self.assertIn(event, J.EVENTS, "a step of the list, named as a literal")
                        self.assertLessEqual(keys, {"surface", "kind", "code", "project"}, "no other field is sent")
                        self.assertTrue(set(surface) <= {side} and (surface or "surface" in keys))
                        seen.add(event)
                        kinds |= kind
            with self.subTest(surface=side):
                self.assertEqual(seen, set(J.EVENTS) - {"visited"})
        client = (ROOT / "public/app/core/journey.mjs").read_text(encoding="utf-8")
        self.assertIn("send:()=>journey('visited',{surface:", client, "the visit is the client's own, on every page load")
        self.assertIn("designer", kinds_of("public/app/ui/connected-workspace.mjs"))
        self.assertIn("approve", kinds_of("public/app/ui/connected-workspace.mjs"))

    def test_the_moments_are_where_they_happen(self):
        workspace = (ROOT / "public/app/ui/connected-workspace.mjs").read_text(encoding="utf-8")
        self.assertRegex(workspace, r"\$\('cwBrief'\)\.addEventListener\('input',e=>\{if\(e\.isTrusted&&[^\n]*journey\('brief_started'",
                         "a person typing, not the page filling the brief")
        self.assertIn("journey('preview_shown',{surface:'workspace',project:projectId});", draw_body(workspace))
        handle = workspace[workspace.index("async function handleJob(job)"):]
        succeeded = handle[handle.index("if(job.state==='SUCCEEDED')"):handle.index("if(job.choice&&")]
        self.assertIn("journey('plan_drawn',{surface:'workspace',kind:job.kind==='design'?'designer':'quick'", succeeded)
        failed = handle[handle.index("if(['FAILED','INTERRUPTED'].includes(job.state))"):]
        # Bound this to the failed-job branch, independent of comment length.
        before_stop = failed[:failed.index("stopProgress();")]
        self.assertIn("if(job.decision?.state==='WAITING_FOR_DECISION')", before_stop)
        self.assertIn("else{journey('failed',{surface:'workspace',code:job.error_code||job.state,project:projectId});", before_stop)
        api = workspace[workspace.index("async function api(body, commands=false)"):workspace.index("function dropSharedState")]
        self.assertIn("journeyOf(body,e);throw e;", api, "a refused save or start, then the error as before")
        self.assertIn("'approve'", workspace[workspace.index("function journeyOf"):][:900])
        guest = (ROOT / "public/app/ui/guest-workspace.js").read_text(encoding="utf-8")
        self.assertRegex(guest, r"\$\('descText'\)\?\.addEventListener\('input', event => \{ if \(event\.isTrusted")
        self.assertIn("journey('plan_drawn', { surface: 'visitor', kind: 'quick' });", guest)
        upload = (ROOT / "public/app/ui/plan-upload.mjs").read_text(encoding="utf-8")
        self.assertIn("journey('brief_started',{surface:'workspace'", upload)
        wiring = (ROOT / "public/app/trust/wiring.js").read_text(encoding="utf-8")
        self.assertIn("savedSubject?.()==='draft'", wiring, "the visitor's own draft, not the example")

    def test_the_module_is_loaded_by_the_page_and_sends_only_from_the_official_origin(self):
        main = (ROOT / "public/app/main.js").read_text(encoding="utf-8")
        self.assertIn("import './core/journey.mjs';", main)
        client = (ROOT / "public/app/core/journey.mjs").read_text(encoding="utf-8")
        self.assertIn("const official=Array.isArray(api?.officialOrigins)?api.officialOrigins:[api?.officialOrigin];", client)
        self.assertIn("!official.includes(location.origin)||api.source?.()!=='configured'", client)
        base = (ROOT / "public/app/boot/api-base.js").read_text(encoding="utf-8")
        self.assertIn("officialOrigins: [OFFICIAL_ORIGIN].concat(OTHER_OFFICIAL_ORIGINS).map(norm)", base)
        self.assertIn("api.url('/v1/events')", client)
        self.assertNotRegex(client, r"https?://", "no other host is named")


def kinds_of(name):
    found = set()
    for _, _, _, kinds in calls((ROOT / name).read_text(encoding="utf-8")):
        found |= kinds
    return found


def draw_body(source):
    start = source.index("function draw({keep=false}={}) {")
    return source[start:source.index("\n}\n", start)]


class Privacy(unittest.TestCase):
    def test_the_privacy_page_says_what_is_recorded(self):
        page = (ROOT / "public/privacy.html").read_text(encoding="utf-8")
        arabic, english = page.split('<section class="card en"', 1)
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", arabic))
        for words in ("خطوات الاستخدام", "للزائر بلا حساب مجهولة، أما بعد دخولك فيُحفظ معها حسابك", "بدء الوصف، ورؤية المعاينة، ورسم المخطط، والحفظ، والإخفاق",
                      "لا عند أي طرف ثالث", "لا يُحفظ معها نصّ وصفك", "180 يومًا", "30 يومًا",
                      "Do Not Track", "Global Privacy Control"):
            self.assertIn(words, text)
        en = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", english))
        for words in ("Usage steps", "anonymous for a visitor without an account", "no third party", "180 days", "30 days", "Do Not Track", "Global Privacy Control"):
            self.assertIn(words, en)
        self.assertEqual(J.MAX_EVENTS, 20)
        sql = (ROOT / J.MIGRATION).read_text(encoding="utf-8")
        self.assertIn("interval '180 days'", sql, "the page's 180 days is the database's")

    def test_live_monitors_send_global_privacy_control(self):
        # Every browser check that opens the live site sends GPC, so it is never counted
        # as a visitor; the public guest monitor sets it on its whole context, before any
        # page, because it also forbids a guest every /v1/ request.
        gpc = "Object.defineProperty(Navigator.prototype"
        for rel in ("tests/production/verify_live_browser.js", "tests/deploy/verify_page_boot.js",
                    "tests/deploy/verify_public_guest.js"):
            source = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("'globalPrivacyControl'", source, rel)
            self.assertIn(gpc, source, rel)
        guest = (ROOT / "tests/deploy/verify_public_guest.js").read_text(encoding="utf-8")
        self.assertLess(guest.index("context.addInitScript(()=>Object.defineProperty(Navigator.prototype,'globalPrivacyControl'"),
                        guest.index("await context.newPage()"), "set before the first page opens")
        journey = (ROOT / "public/app/core/journey.mjs").read_text(encoding="utf-8")
        self.assertIn("n.globalPrivacyControl===true", journey, "the client reads the same signal")


if __name__ == "__main__":
    unittest.main()
