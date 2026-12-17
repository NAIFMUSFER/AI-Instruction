"""Audit RO-05: a deploy must not leave a member's project locked behind a RUNNING job.

When the process is told to stop (lifespan.shutdown), each job still running after
the grace is cut; a receipt the job did not write itself is written FAILED with
SERVER_RESTART (D4-05, FB-24: it was PROVIDER_OUTCOME_UNKNOWN), with its own member's
store and only while its row is still RUNNING. A job that ends within the grace keeps
the receipt it wrote itself. Synthetic stores only: no Supabase, no model provider.
The drain itself (refusals, resumes, holds, the grace's sum) is
tests/remediation/test_fb24_deploy_drain.py.
"""
import asyncio
import io
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import acs_workspace_http as H
from acs_plan_review import PlanError
from test_connected_workspace import PROJECT, command
from test_workspace_job_lifecycle import JOB, OTHER, Harness, call


class Recording:
    """A member's store that records the paths it is asked to change."""

    def __init__(self, table):
        self.table, self.paths = table, []

    def _request(self, method, path, payload=None, **kwargs):
        self.paths.append((method, path))
        return self.table._request(method, path, payload, **kwargs)


class Down:
    def _request(self, method, path, payload=None, **kwargs):
        raise PlanError("STORE_UNAVAILABLE", "Supabase plan store is unavailable")


class ShutdownRelease(Harness):
    def setUp(self):
        super().setUp()
        self.gate = threading.Event()
        self.started = False
        self.log = io.StringIO()
        for p in (patch.object(H.SERVICE, "generate_and_save", self.execute),
                  patch.object(H.SERVICE, "chat_and_save", self.execute),
                  patch.object(H.LOG, "_stream", self.log)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(H.RUNNING_RECEIPTS.clear)
        H.reset_drain()
        self.addCleanup(H.reset_drain)    # a drain refuses every later start of the process

    def execute(self, store, project_id, actor_id, cmd, *, on_progress):
        # A provider request still in flight when the deploy stops the process.
        self.gate.wait(10)
        return "plan_saved"

    async def asyncTearDown(self):
        self.gate.set()
        await asyncio.gather(*list(self.middleware.tasks))
        if self.started:
            self.assertEqual(H.RUNNING_RECEIPTS, {}, "a finished task leaves no receipt to release")
        self.assertEqual(H.ACTIVE_PROJECTS, {})

    async def start(self):
        status, body = await call(self.middleware, command())
        self.assertEqual(status, 202, body)
        self.started = True
        self.assertEqual(self.table.rows[JOB]["state"], "RUNNING")
        self.assertIn(JOB, H.RUNNING_RECEIPTS)

    async def test_a_job_still_running_after_the_grace_is_released(self):
        await self.start()
        # This job's work never ends by itself (no worker to stop): its receipt is written here.
        released = await H.release_on_shutdown(self.middleware.tasks, grace=0.1, release_wait=0.1)
        self.assertEqual(released, 1)
        row = self.table.rows[JOB]
        self.assertEqual((row["state"], row["error_code"]), ("FAILED", "SERVER_RESTART"))
        self.assertTrue(row.get("finished_at"))
        self.assertIn("workspace_job_released_at_shutdown", self.log.getvalue())
        job = await self.poll()
        self.assertEqual((job["state"], job["error_code"]), ("FAILED", "SERVER_RESTART"))

    async def test_a_job_that_ends_within_the_grace_keeps_its_own_receipt(self):
        await self.start()
        threading.Timer(0.05, self.gate.set).start()
        released = await H.release_on_shutdown(self.middleware.tasks, grace=5)
        self.assertEqual(released, 0)
        row = self.table.rows[JOB]
        self.assertEqual((row["state"], row.get("revision_id")), ("SUCCEEDED", "plan_saved"))
        self.assertNotIn("workspace_job_released_at_shutdown", self.log.getvalue())

    async def test_only_a_row_still_running_is_changed(self):
        self.table.rows[JOB] = {"id": JOB, "project_id": PROJECT, "state": "SUCCEEDED", "revision_id": "plan_saved"}
        store = Recording(self.table)
        H.RUNNING_RECEIPTS[JOB] = (store, PROJECT)
        released = await H.release_on_shutdown(set(), grace=0)
        self.assertEqual(released, 0)
        self.assertEqual((self.table.rows[JOB]["state"], self.table.rows[JOB]["revision_id"]), ("SUCCEEDED", "plan_saved"))
        [(method, path)] = store.paths
        self.assertEqual(method, "PATCH")
        self.assertIn("project_id=eq." + PROJECT, path)
        self.assertIn("&state=eq.RUNNING", path)
        self.assertTrue(path.endswith("&id=eq." + JOB))

    async def test_one_store_that_cannot_answer_does_not_stop_the_others(self):
        self.running(age_s=10, worker=H.WORKER_ID, job=OTHER)
        H.RUNNING_RECEIPTS[JOB] = (Down(), PROJECT)
        H.RUNNING_RECEIPTS[OTHER] = (self.table, PROJECT)
        released = await H.release_on_shutdown(set(), grace=0)
        self.assertEqual(released, 1)
        self.assertEqual(self.table.rows[OTHER]["state"], "FAILED")
        self.assertIn("workspace_shutdown_release_failed", self.log.getvalue())
        self.assertIn("STORE_UNAVAILABLE", self.log.getvalue())

    async def test_the_lifespan_shutdown_releases_before_the_app_hears_it(self):
        await self.start()
        heard = []

        async def app(scope, receive, send):
            message = await receive()
            heard.append((message["type"], self.table.rows[JOB]["state"]))
            await send({"type": "lifespan.startup.complete"})
            message = await receive()
            heard.append((message["type"], self.table.rows[JOB]["state"]))
            await send({"type": "lifespan.shutdown.complete"})

        messages = iter([{"type": "lifespan.startup"}, {"type": "lifespan.shutdown"}])
        sent = []

        async def receive():
            return next(messages)

        async def send(message):
            sent.append(message["type"])

        with patch.object(H, "SHUTDOWN_GRACE_S", 0.1), patch.object(H, "RELEASE_WAIT_S", 0.1):
            await H.WorkspaceMiddleware(app)({"type": "lifespan"}, receive, send)
        self.assertEqual(heard, [("lifespan.startup", "RUNNING"), ("lifespan.shutdown", "FAILED")])
        self.assertEqual(sent, ["lifespan.startup.complete", "lifespan.shutdown.complete"])
        self.assertEqual(self.table.rows[JOB]["error_code"], "SERVER_RESTART")


if __name__ == "__main__":
    unittest.main()
