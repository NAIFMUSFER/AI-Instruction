"""Audit P2b: daily limits for edits, uploads and projects, and a request log
that keeps to the privacy page.

- SC-04: chat edits and brief reads had only an hourly limit (30), so one account
  could spend the server's whole daily cap on them. They are now counted per
  account over 24 h (ACS_RL_EDIT_DAY, 60). The owner and QA have no limit.
- SEC-02: plan uploads and new projects had no limit at all. The database holds a
  rolling 24-hour cap (20261209200000_acs_daily_caps.sql). An upload is counted
  before its bytes are stored. Each refusal is said in Arabic.
- PDPL-09: uvicorn's access line wrote the client's address and the full path,
  with its project and job ids. The privacy page says only numbers and
  classifications are logged. The server now runs with --no-access-log, and
  acs_logging.RequestLine writes the method, the path with its ids masked, the
  status and the duration.
"""
import asyncio
import io
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import acs_api_errors as E  # noqa: E402
import acs_auth_gateway as G  # noqa: E402
import acs_logging as LOGGING  # noqa: E402
import acs_plan_http as PLAN_HTTP  # noqa: E402
import acs_plan_sources as SOURCES  # noqa: E402
import acs_supabase_plan_store as STORE  # noqa: E402
import acs_workspace_http as H  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402
from test_workspace_job_lifecycle import ACTOR, PROJECT, Harness  # noqa: E402

JOB = "55555555-5555-4555-8555-555555555555"
NOW = datetime(2026, 12, 9, 18, 0, tzinfo=timezone.utc)


class EditRows:
    """The account's job rows as the daily edit count reads them (its own RLS)."""

    def __init__(self, ages_s, fail=False, now=NOW):
        self.created = [(now - timedelta(seconds=s)).isoformat() for s in sorted(ages_s, reverse=True)]
        self.fail, self.paths = fail, []

    def _request(self, method, path, payload=None, **kwargs):
        self.paths.append(path)
        if self.fail:
            raise PlanError("STORE_UNAVAILABLE", "Supabase plan store is unavailable")
        assert method == "GET" and "resume_command->>action=in.(chat_edit,read_brief)" in path, path
        assert "created_by=eq." + ACTOR in path and "order=created_at.asc" in path, path
        since = datetime.fromisoformat(path.split("created_at=gte.", 1)[1].split("&", 1)[0].replace("Z", "+00:00"))
        limit = int(path.rsplit("limit=", 1)[1])
        return [{"created_at": c} for c in self.created if datetime.fromisoformat(c) >= since][:limit]


class EditDayCount(unittest.TestCase):
    def test_the_sixtieth_edit_of_the_day_is_the_last(self):
        self.assertEqual(H.edit_day_limit(), 60)
        self.assertIsNone(H._edit_day_wait(EditRows([600 * n for n in range(1, 60)]), ACTOR, now=NOW), "59: one more")
        # 60 in the last 24 h, the oldest 20 h ago: free again in 4 h.
        wait = H._edit_day_wait(EditRows([20 * 3600] + [60 * n for n in range(1, 60)]), ACTOR, now=NOW)
        self.assertEqual(wait, 4 * 3600)
        self.assertIn("بلغت حد اليوم للتعديل بالكتابة وقراءة الوصف (60 في 24 ساعة)", H.edit_day_message(wait))
        self.assertIn("بعد نحو 4 ساعات", H.edit_day_message(wait))
        self.assertIn("بعد نحو ساعة", H.edit_day_message(300))

    def test_edits_older_than_a_day_do_not_count(self):
        rows = EditRows([25 * 3600] * 30 + [60 * n for n in range(1, 31)])
        self.assertIsNone(H._edit_day_wait(rows, ACTOR, now=NOW))

    def test_the_setting_moves_the_limit(self):
        with patch.dict("os.environ", {"ACS_RL_EDIT_DAY": "5"}):
            self.assertEqual(H._edit_day_wait(EditRows([3600 * n for n in range(1, 6)]), ACTOR, now=NOW), 19 * 3600)

    def test_the_owner_and_qa_have_no_limit(self):
        rows = EditRows([60 * n for n in range(1, 80)])
        with patch.object(H.DESIGNER, "unlimited", lambda actor: actor == ACTOR):
            self.assertIsNone(H._edit_day_wait(rows, ACTOR, now=NOW))
        self.assertEqual(rows.paths, [], "not even read")

    def test_an_unreadable_count_leaves_the_hourly_and_server_limits(self):
        stream = io.StringIO()
        with patch.object(LOGGING.LOG, "_stream", stream):
            self.assertIsNone(H._edit_day_wait(EditRows([], fail=True), ACTOR, now=NOW))
        line = json.loads(stream.getvalue())
        self.assertEqual((line["level"], line["event"], line["error_class"]), ("warn", "workspace_edit_day_unchecked", "PlanError"))


class EditDayAdmission(Harness):
    """The workspace refuses the 61st edit before the hourly limiter or any job row."""

    def setUp(self):
        super().setUp()
        self.started = []

        async def finish(store, project_id, actor_id, cmd):
            self.started.append(cmd)
        p = patch.object(self.middleware, "_finish", finish)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(H.ACTIVE_PROJECTS.clear)

    async def admit(self, action, rows):
        return await self.middleware._admit(rows, PROJECT, ACTOR, {"action": action}, JOB, "0" * 64)

    # The workspace counts against the real clock, so these rows are aged from it, not
    # from NOW: rows aged from a fixed day leave the 24 h window once that day has passed.
    async def test_a_chat_edit_over_the_day_is_refused_with_its_wait(self):
        rows = EditRows([60 * n for n in range(1, 61)], now=datetime.now(timezone.utc))
        with self.assertRaises(E.AcsApiError) as caught:
            await self.admit("chat_edit", rows)
        self.assertEqual(caught.exception.code, E.ACS_RATE_LIMITED)
        self.assertIn("حد اليوم للتعديل", str(caught.exception))
        self.assertEqual((self.limiter.calls, self.started), ([], []), "no hour spent, nothing started")

    async def test_a_brief_read_counts_the_same(self):
        with self.assertRaises(E.AcsApiError):
            await self.admit("read_brief", EditRows([60 * n for n in range(1, 61)], now=datetime.now(timezone.utc)))

    async def test_a_quick_generation_is_not_counted_as_an_edit(self):
        table = self.table
        table.paths = []
        original = table._request

        def watched(method, path, payload=None, **kwargs):
            table.paths.append(path)
            return original(method, path, payload, **kwargs)
        with patch.object(table, "_request", watched):
            await self.middleware._admit(table, PROJECT, ACTOR, {"action": "generate"}, JOB, "0" * 64)
        self.assertFalse(any("resume_command->>action" in p for p in table.paths))
        self.assertEqual(self.limiter.calls, ["gen"])


class UploadDayCap(unittest.TestCase):
    CHECKED = {"row": {"id": "11111111-1111-4111-8111-111111111111", "sha256": "a" * 64, "media_type": "image/png",
                       "preview_media_type": "image/png"}, "original": b"x", "preview": b"y"}

    class Sources:
        def __init__(self, count):
            self.count, self.calls = count, []

        def _request(self, method, path, payload=None, **kwargs):
            self.calls.append((method, path))
            if method == "GET" and "created_by=eq." in path and "created_at=gte." in path:
                return [{"id": str(n)} for n in range(min(self.count, int(path.rsplit("limit=", 1)[1])))]
            raise AssertionError((method, path))

    def test_the_hundred_and_first_upload_of_a_day_stores_nothing(self):
        store = self.Sources(100)
        with patch.object(SOURCES, "object_request", side_effect=AssertionError("bytes stored")):
            with self.assertRaises(PlanError) as caught:
                SOURCES.save_source(store, PROJECT, ACTOR, self.CHECKED)
        self.assertEqual(caught.exception.code, "PLAN_SOURCE_DAILY_LIMIT")
        self.assertIn("بلغت حد اليوم لرفع المخططات", str(caught.exception))
        self.assertEqual(PLAN_HTTP._error_status("PLAN_SOURCE_DAILY_LIMIT"), 409)

    def test_under_the_cap_the_upload_goes_on(self):
        store = self.Sources(99)
        with patch.object(SOURCES, "object_request", side_effect=RuntimeError("stored")):
            with self.assertRaises(RuntimeError):
                SOURCES.save_source(store, PROJECT, ACTOR, self.CHECKED)

    def test_the_databases_refusal_is_said_in_arabic(self):
        reply = json.dumps({"code": "P0001", "message": "ACS_UPLOAD_DAILY_LIMIT"}).encode()
        store = STORE.SupabasePlanStore("https://example.supabase.co", "sb_publishable_ci_only", "member-token",
                                        actor_id=ACTOR, transport=lambda **k: (400, reply))
        with self.assertRaises(PlanError) as caught:
            store._request("POST", "/rest/v1/acs_plan_sources?on_conflict=id", {"id": "x"})
        self.assertEqual(caught.exception.code, "PLAN_SOURCE_DAILY_LIMIT")
        self.assertIn("100 ملف في 24 ساعة", str(caught.exception))

    def test_the_project_cap_is_said_in_arabic(self):
        replies = [(200, {"id": "verified"}), (400, {"code": "P0001", "message": "ACS_PROJECT_DAILY_LIMIT"})]
        with patch.object(G, "_request", side_effect=replies):
            status, body = G._projects("session", {"action": "create", "name": "واحد وثلاثون"})
        self.assertEqual((status, body["error"]["code"]), (429, "PROJECT_DAILY_LIMIT"))
        self.assertIn("أنشأت 30 مشروعًا خلال 24 ساعة", body["error"]["message"])

    def test_the_migration_holds_the_same_numbers(self):
        sql = (ROOT / "supabase" / "migrations" / "20261209200000_acs_daily_caps.sql").read_text(encoding="utf-8")
        self.assertIn("interval '1 day') >= 30 then\n    raise exception 'ACS_PROJECT_DAILY_LIMIT'", sql)
        self.assertIn("interval '1 day') >= %d then\n    raise exception 'ACS_UPLOAD_DAILY_LIMIT'" % SOURCES.UPLOAD_DAY, sql)
        self.assertEqual(sql.count("(select auth.uid()) is not null"), 2, "rows written without an account are not counted")
        for trigger in ("acs_projects_daily_cap before insert on public.acs_projects",
                        "acs_plan_sources_daily_cap before insert on public.acs_plan_sources"):
            self.assertIn("create trigger " + trigger, sql)


class RequestLog(unittest.TestCase):
    def run_app(self, path, status=200, client=("203.0.113.9", 5123)):
        async def app(scope, receive, send):
            await send({"type": "http.response.start", "status": status, "headers": []})
            await send({"type": "http.response.body", "body": b"{}"})

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            pass
        stream = io.StringIO()
        with patch.object(LOGGING.LOG, "_stream", stream):
            asyncio.run(LOGGING.RequestLine(app)({"type": "http", "method": "POST", "path": path, "client": client},
                                                 receive, send))
        return stream.getvalue()

    def test_one_line_with_the_ids_masked_and_no_address(self):
        raw = self.run_app("/v1/projects/0f8fad5b-d9cb-469f-a165-70867728950e/workspace", 409)
        line = json.loads(raw)
        self.assertEqual((line["event"], line["method"], line["endpoint"], line["status"]),
                         ("http_request", "POST", "/v1/projects/:id/workspace", 409))
        self.assertIsInstance(line["duration_ms"], int)
        self.assertNotIn("203.0.113.9", raw)
        self.assertNotIn("0f8fad5b", raw)

    def test_paths_keep_their_names_and_lose_their_ids(self):
        cases = {"/health": "/health", "/v1/admin/report": "/v1/admin/report",
                 "/v1/jobs/1234": "/v1/jobs/:id",
                 "/v1/projects/abcdef0123456789abcdef/files/model.glb": "/v1/projects/:id/files/model.glb"}
        for path, masked in cases.items():
            self.assertEqual(LOGGING.masked_path(path), masked)

    def test_the_server_writes_no_access_line_and_this_one_is_outermost(self):
        docker = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        cmd = [line for line in docker.splitlines() if line.startswith("CMD ")]
        self.assertEqual(len(cmd), 1)
        self.assertIn("--no-access-log", cmd[0])
        api = (ROOT / "acs_understand_api.py").read_text(encoding="utf-8")
        added = re.findall(r"^app\.add_middleware\(\s*([\w.]+)", api, re.M)
        self.assertEqual(added[-1], "LOGGING.RequestLine", "added last: Starlette runs it first, around every route")


if __name__ == "__main__":
    unittest.main()
