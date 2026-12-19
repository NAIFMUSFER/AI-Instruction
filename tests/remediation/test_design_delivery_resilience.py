"""A paid text worker may outlive the submitting request and lose a store reply."""
import asyncio
import json
import threading
import unittest
from unittest.mock import patch

import acs_openai as OA
import acs_openai_design as OD
import acs_workspace_http as H
import test_designer_workspace as fixture
from test_workspace_admission_resilience import Block


class Delivery(unittest.IsolatedAsyncioTestCase):
    design = fixture.Http.design
    load = fixture.Http.load
    poll = fixture.Http.poll

    async def asyncSetUp(self):
        fixture.Http.setUp(self)
        self.addCleanup(H.reset_drain)
        self.enterContext(patch.object(H.SPEND, "_OVERRIDE", H.SPEND.MEMORY))
        self.enterContext(patch.object(H.LIB, "enabled", return_value=False))
        self.enterContext(patch.object(OA, "enabled", return_value=True))
        self.enterContext(patch.object(OD, "_render", side_effect=self.render))
        body = json.dumps({"program": {}, "building": json.loads(fixture.VILLA), "report": "تجربة"})
        self.reply = OA.Result(body, 120, 750, "end_turn")
        self.paid = self.enterContext(patch.object(OA, "respond", return_value=self.reply))
        self.ended = asyncio.Event()
        loop = asyncio.get_running_loop()
        original = OD._run
        def worker(*args):
            try:
                return original(*args)
            finally:
                loop.call_soon_threadsafe(self.ended.set)
        self.enterContext(patch.object(OD, "_run", worker))

    @staticmethod
    def render(store, row, revision, *args):
        return dict(row["checkpoint"], files=5)

    async def run_job(self):
        status, response = await self.design()
        self.assertEqual(status, 202, response)
        await asyncio.wait_for(self.ended.wait(), 3)
        self.assertEqual(self.paid.call_count, 1)
        self.assertEqual(len(self.admitted), 1)
        self.assertEqual(self.api.sent, [])
        return self.table.rows[fixture.JOB]

    async def test_saturated_local_pool_refuses_before_money_quota_job_or_remote_fallback(self):
        gate = threading.BoundedSemaphore(1)
        with patch.object(OD, "_SLOTS", gate), gate:
            status, response = await self.design()
        self.assertEqual(status, 503)
        self.assertEqual((response["error"]["code"], response["error"]["retryable"]), ("GENERATION_BUSY", True))
        self.assertEqual((self.table.rows, self.limiter.calls, H.SPEND.MEMORY.rows), ({}, [], {}))
        self.assertEqual(self.api.sent, [])
        self.paid.assert_not_called()

    async def test_rejected_hold_gives_back_the_reserved_worker(self):
        gate = threading.BoundedSemaphore(1)
        def stop(*args):
            self.assertFalse(gate.acquire(blocking=False))
            raise H.PlanError("SPEND_DAILY_CAP_REACHED", "synthetic limit")
        with patch.object(OD, "_SLOTS", gate), patch.object(H.SPEND, "reserve", stop):
            status, response = await self.design()
        self.assertEqual((status, response["error"]["code"]), (409, "SPEND_DAILY_CAP_REACHED"))
        self.assertTrue(gate.acquire(blocking=False))
        self.assertEqual((self.table.rows, self.limiter.calls, self.api.sent), ({}, [], []))
        self.paid.assert_not_called()

    async def test_worker_launch_failure_releases_capacity_and_hold_without_fallback(self):
        gate = threading.BoundedSemaphore(1)
        with patch.object(OD, "_SLOTS", gate), patch.object(OD, "_launch", side_effect=RuntimeError):
            _, response = await self.design()
        self.assertEqual(response["error"]["code"], "DESIGNER_START_FAILED")
        self.assertEqual(self.table.rows[fixture.JOB]["state"], "FAILED")
        self.assertEqual(H.SPEND.MEMORY.rows[H.SPEND.hold_key("job", fixture.JOB)]["state"], "RELEASED")
        self.assertTrue(gate.acquire(blocking=False))
        self.assertEqual(self.api.sent, [])
        self.paid.assert_not_called()

    async def test_deploy_waits_for_the_accepted_local_design_within_its_deadline(self):
        response = Block(lambda *a: self.reply)
        self.paid.side_effect = response
        self.assertEqual((await self.design())[0], 202)
        await asyncio.wait_for(response.entered.wait(), 2)
        drain = asyncio.create_task(H.release_on_shutdown(self.middleware.tasks, grace=3))
        try:
            await asyncio.sleep(0)
            self.assertFalse(drain.done(), "the paid worker is still running")
        finally:
            response.release.set()
            self.assertEqual(await drain, 0)
            await asyncio.wait_for(self.ended.wait(), 2)
        self.assertEqual(self.table.rows[fixture.JOB]["state"], "SUCCEEDED")
        self.assertEqual(self.paid.call_count, 1)

    async def test_expired_deploy_deadline_does_not_cancel_or_replay_the_worker(self):
        response = Block(lambda *a: self.reply)
        self.paid.side_effect = response
        self.assertEqual((await self.design())[0], 202)
        await asyncio.wait_for(response.entered.wait(), 2)
        try:
            self.assertEqual(await H.release_on_shutdown(self.middleware.tasks, grace=0.01), 0)
            self.assertTrue(OD.running(fixture.JOB))
        finally:
            response.release.set()
            await asyncio.wait_for(self.ended.wait(), 2)
        self.assertEqual(self.table.rows[fixture.JOB]["state"], "SUCCEEDED")
        self.assertEqual(self.paid.call_count, 1)

    async def test_lost_append_reply_uses_only_the_matching_saved_revision(self):
        with patch.object(OD.DW, "admit", side_effect=H.PlanError("STORE_UNAVAILABLE", "lost reply")), \
                patch.object(OD.DW, "_saved_by_job", return_value="saved_once") as marker:
            self.assertEqual((await self.design())[0], 202)
            await asyncio.wait_for(self.ended.wait(), 2)
        marker.assert_called_once_with(self.table, fixture.PROJECT, fixture.ACTOR, fixture.JOB)
        row = self.table.rows[fixture.JOB]
        self.assertEqual((row["state"], row["revision_id"]), ("SUCCEEDED", "saved_once"))
        self.assertEqual(self.paid.call_count, 1)

    async def test_lost_saving_checkpoint_after_append_preserves_the_draft(self):
        original = OD._update
        def lossy(store, row, **changes):
            if changes.get("phase") == "SAVING" and "state" not in changes:
                raise H.PlanError("STORE_UNAVAILABLE", "synthetic checkpoint loss")
            return original(store, row, **changes)
        with patch.object(OD, "_update", lossy):
            row = await self.run_job()
        self.assertEqual((row["state"], row["revision_id"]), ("SUCCEEDED", "plan_designed"))
        self.assertEqual(row["phase"], "SAVING")
        self.assertEqual(row["checkpoint"]["saved_revision"], "plan_designed")
        self.assertTrue(row["checkpoint"]["files_error"])

    async def test_lost_success_receipt_never_relabels_a_saved_revision_as_failed(self):
        original = OD._finish
        def lossy(store, row, **changes):
            if changes["state"] == "SUCCEEDED":
                raise H.PlanError("STORE_UNAVAILABLE", "synthetic reply loss")
            return original(store, row, **changes)
        with patch.object(OD, "_finish", lossy):
            row = await self.run_job()
        self.assertEqual(row["state"], "RUNNING")
        if OD.pending():
            await asyncio.gather(*(asyncio.wrap_future(job) for job in OD.pending()))
        with patch.object(OD.DW, "_age_s", return_value=5), \
                patch.object(OD.DW, "_saved_by_job", return_value="plan_designed"):
            current = OD.DW.advance(self.table, fixture.PROJECT, fixture.ACTOR, row)
        self.assertEqual((current["state"], current["revision_id"]), ("SUCCEEDED", "plan_designed"))
        self.assertEqual(self.paid.call_count, 1)

    async def test_recover_the_append_even_if_the_worker_died_before_the_saving_checkpoint(self):
        row = {"id": fixture.JOB, "project_id": fixture.PROJECT, "created_by": fixture.ACTOR,
               "state": "RUNNING", "worker_id": "old", "phase": "REVIEW",
               "checkpoint": {"kind": "designer", "session_id": "oai_old", "cost_cents": 28}}
        self.table.rows[fixture.JOB] = row.copy()
        with patch.object(OD.DW, "_age_s", return_value=OD.MAX_AGE + 1), \
                patch.object(OD.DW, "_saved_by_job", return_value="plan_designed") as marker, \
                patch.object(OD.DW, "_settle") as settle:
            current = OD.DW.advance(self.table, fixture.PROJECT, fixture.ACTOR, row)
        self.assertEqual((current["state"], current["revision_id"]), ("SUCCEEDED", "plan_designed"))
        self.assertEqual(current["phase"], "SAVING")
        self.assertTrue(current["checkpoint"]["files_error"])
        marker.assert_called_once_with(self.table, fixture.PROJECT, fixture.ACTOR, fixture.JOB)
        self.assertEqual(settle.call_args.args[-1], 28)
        self.paid.assert_not_called()
