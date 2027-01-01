"""Audit BE-05/BE-06: per-account limits on files, exports, uploads and direct edits.

A designer file, an export, a plan upload and a direct edit cost the server memory
or a worker but no provider call, and none had a per-account limit. Each is now
counted per account per hour, and exports hold at most half of the generation
runner's workers, at most three at a time for one account. Offline: the workspace
route with its stores and services stubbed. No network, no key.

    ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_audit_actor_limits.py
"""
import asyncio
import json
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import acs_api_errors as E  # noqa: E402
import acs_rate_limit as RL  # noqa: E402
import acs_workspace_http as H  # noqa: E402
from acs_generation_job import JobRejected  # noqa: E402
from test_connected_workspace import ACTOR, PROJECT  # noqa: E402

OTHER_ACTOR = "99999999-9999-4999-8999-999999999999"
JOB = "55555555-5555-4555-8555-555555555555"
REVISION = "plan_" + "a" * 32


async def call(middleware, payload, actor=ACTOR):
    scope = {"type": "http", "path": "/v1/projects/%s/workspace" % PROJECT, "method": "POST",
             "headers": [], "state": {}, "client": ("127.0.0.1", 1)}
    events = []

    async def receive():
        return {"type": "http.request", "body": json.dumps(payload).encode(), "more_body": False}

    async def send(message):
        events.append(message)

    async def authorize(scope, send):
        scope["state"]["authenticated_user_id"] = actor
        return True

    with patch.object(H.AUTH, "authorize_asgi", authorize):
        await middleware(scope, receive, send)
    headers = dict(events[0].get("headers") or [])
    return events[0]["status"], json.loads(events[1]["body"]), headers


class HourlyWindow(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(H, "_ACTOR_WINDOWS", RL.MemoryBackend(max_keys=64))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_an_account_is_refused_past_its_hour_in_arabic(self):
        limit, words = H.ACTOR_HOURLY["file"]
        for _ in range(limit):
            H._actor_hour(ACTOR, "file", now=1000.0)
        with self.assertRaises(E.AcsApiError) as refused:
            H._actor_hour(ACTOR, "file", now=1000.0)
        error = refused.exception
        self.assertEqual((error.code, error.status), (E.ACS_RATE_LIMITED, 429))
        self.assertIn(words, error.message)
        self.assertIn("أعِد المحاولة بعد ساعة واحدة", error.message)
        self.assertEqual(error.retry_after, 3600)

    def test_another_account_or_another_kind_is_not_held_by_it(self):
        limit, _ = H.ACTOR_HOURLY["upload"]
        for _ in range(limit):
            H._actor_hour(ACTOR, "upload", now=1000.0)
        H._actor_hour(OTHER_ACTOR, "upload", now=1000.0)
        H._actor_hour(ACTOR, "file", now=1000.0)
        with self.assertRaises(E.AcsApiError):
            H._actor_hour(ACTOR, "upload", now=1000.0)

    def test_the_hour_passes(self):
        limit, _ = H.ACTOR_HOURLY["edit"]
        for _ in range(limit):
            H._actor_hour(ACTOR, "edit", now=1000.0)
        with self.assertRaises(E.AcsApiError) as refused:
            H._actor_hour(ACTOR, "edit", now=1000.0 + 3000)
        self.assertIn("بعد 10 دقائق", refused.exception.message)   # audit AR-06: not «10 دقيقة»
        H._actor_hour(ACTOR, "edit", now=1000.0 + 3601)

    def test_the_limits_are_far_above_a_members_own_use(self):
        self.assertEqual({k: v[0] for k, v in H.ACTOR_HOURLY.items()},
                         {"file": 120, "export": 150, "upload": 30, "edit": 300, "words": 120,
                          "answers": 600})      # a free press on «فهمنا من وصفك», kept apart from the start
        self.assertEqual(H.EXPORT_PER_ACTOR, 3)

    def test_exports_take_half_the_generation_slots_the_server_has(self):
        # Audit RO-09: the export slots follow ACS_JOB_CAPACITY, so the three slots
        # Render's starter plan has leave two for generations, not none.
        from acs_generation_job import CAPACITY
        self.assertEqual(H.EXPORT_SLOTS, max(1, CAPACITY // 2))

    def test_render_runs_three_generations_at_once(self):
        # Audit RO-09: each generation is a process of its own; eight at once (the
        # code's default) could pass the starter plan's 512 MB.
        text = (Path(__file__).resolve().parents[2] / "render.yaml").read_text(encoding="utf-8")
        lines = [line.strip() for line in text.splitlines()]
        at = lines.index("- key: ACS_JOB_CAPACITY")
        self.assertEqual(lines[at + 1], 'value: "3"')
        self.assertIn("plan: starter", lines)


class ThroughTheRoute(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.middleware = H.WorkspaceMiddleware(None)
        self.exports = []
        self.release = threading.Event()
        self.started = threading.Semaphore(0)
        self.reject = False

        def artifact(store, project_id, actor_id, command):
            if self.reject:
                raise JobRejected("all 8 generation slots are busy")
            self.exports.append(actor_id)
            self.started.release()
            self.release.wait(5)
            return {"ok": True, "format": command.get("format"), "data_base64": ""}

        for p in (patch.object(H, "_ACTOR_WINDOWS", RL.MemoryBackend(max_keys=64)),
                  patch.object(H.SESSION, "authenticated_supabase_plan_store", lambda scope: object()),
                  patch.object(H.SERVICE, "workspace", lambda *a: None),
                  patch.object(H.SERVICE, "isolated_artifact", artifact),
                  patch.object(H.SERVICE, "edit_geometry", lambda *a: {"ok": True}),
                  patch.object(H, "_read_job", lambda store, project_id, job_id: {"id": job_id, "state": "SUCCEEDED"}),
                  patch.object(H.DESIGNER, "file", lambda *a: ("model.glb", b"glTF")),
                  patch.object(H, "_export_gates", {}), patch.object(H, "_export_actors", {}),
                  # The account's own limit is under test, not the server's slots (3 on
                  # Render leaves one export slot): every slot an account may hold, and one more.
                  patch.object(H, "JOB_CAPACITY", H.EXPORT_PER_ACTOR + 1),
                  patch.object(H, "EXPORT_SLOTS", H.EXPORT_PER_ACTOR + 1)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.release.set)

    async def started_exports(self, count):
        for _ in range(count):
            self.assertTrue(await asyncio.to_thread(self.started.acquire, True, 5), "the export started")

    async def test_designer_files_are_counted_per_account(self):
        with patch.dict(H.ACTOR_HOURLY, {"file": (2, "تنزيل ملفات التصميم")}):
            ask = {"action": "designer_file", "job_id": JOB, "file_id": "file_glb0000001"}
            for _ in range(2):
                status, body, _ = await call(self.middleware, ask)
                self.assertEqual((status, body["name"]), (200, "model.glb"))
            status, body, headers = await call(self.middleware, ask)
            self.assertEqual((status, body["error"]["code"]), (429, E.ACS_RATE_LIMITED))
            self.assertIn("بلغت حد تنزيل ملفات التصميم في هذه الساعة", body["error"]["message"])
            self.assertTrue(body["error"]["retryable"])
            self.assertIn("أعِد المحاولة بعد ساعة واحدة", body["error"]["message"])
            status, body, _ = await call(self.middleware, ask, actor=OTHER_ACTOR)
            self.assertEqual(status, 200, "another account keeps its own hour")

    async def test_direct_edits_are_counted_per_account(self):
        with patch.dict(H.ACTOR_HOURLY, {"edit": (1, "التعديلات المباشرة")}):
            ask = {"action": "edit_geometry"}
            self.assertEqual((await call(self.middleware, ask))[0], 200)
            status, body, _ = await call(self.middleware, ask)
            self.assertEqual(status, 429)
            self.assertIn("التعديلات المباشرة", body["error"]["message"])

    async def test_one_account_has_at_most_three_exports_in_preparation(self):
        ask = {"action": "artifact", "format": "pdf", "revision_id": REVISION}
        running = [asyncio.create_task(call(self.middleware, ask)) for _ in range(H.EXPORT_PER_ACTOR)]
        await self.started_exports(H.EXPORT_PER_ACTOR)
        status, body, _ = await call(self.middleware, ask)
        self.assertEqual((status, body["error"]["message"]), (503, H.EXPORT_ACTOR_BUSY))
        other =asyncio.create_task(call(self.middleware, ask, actor=OTHER_ACTOR))
        await self.started_exports(1)
        self.release.set()
        for status, body, _ in await asyncio.gather(*running, other):
            self.assertEqual(status, 200)
        self.assertEqual(self.exports.count(ACTOR), H.EXPORT_PER_ACTOR)
        self.assertEqual(H._export_actors, {}, "every slot given back")
        self.assertEqual((await call(self.middleware, ask))[0], 200, "free again once they are done")

    async def test_exports_hold_at_most_their_share_of_the_workers(self):
        ask = {"action": "artifact", "format": "pdf", "revision_id": REVISION}
        with patch.object(H, "EXPORT_SLOTS", 1), patch.object(H, "EXPORT_WAIT_S", 0.2):
            first = asyncio.create_task(call(self.middleware, ask))
            await self.started_exports(1)
            status, body, _ = await call(self.middleware, ask, actor=OTHER_ACTOR)
            self.assertEqual((status, body["error"]["message"]), (503, H.EXPORT_BUSY))
            self.release.set()
            self.assertEqual((await first)[0], 200)
        self.assertEqual(self.exports, [ACTOR], "the refused export never reached a worker")
        self.assertEqual(H._export_actors, {})

    async def test_a_full_runner_is_said_as_such(self):
        self.reject = True
        status, body, _ = await call(self.middleware, {"action": "artifact", "format": "pdf", "revision_id": REVISION})
        self.assertEqual((status, body["error"]["message"]), (503, H.EXPORT_BUSY))
        self.assertNotIn("تعذّر فتح مساحة المشروع", body["error"]["message"])
        self.assertEqual(H._export_actors, {})

    async def test_exports_are_counted_per_account(self):
        self.release.set()
        with patch.dict(H.ACTOR_HOURLY, {"export": (1, "تجهيز الملفات والمجسّمات")}):
            ask = {"action": "artifact", "format": "pdf", "revision_id": REVISION}
            self.assertEqual((await call(self.middleware, ask))[0], 200)
            status, body, _ = await call(self.middleware, ask)
            self.assertEqual(status, 429)
            self.assertIn("تجهيز الملفات والمجسّمات", body["error"]["message"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
