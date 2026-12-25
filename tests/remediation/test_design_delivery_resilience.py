"""A paid text worker may outlive the submitting request and lose a store reply."""
import asyncio
import json
import threading
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import acs_openai as OA
import acs_openai_design as OD
import acs_workspace_http as H
import test_designer_workspace as fixture
import test_job_token_lifetime as session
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
        self.assertFalse(OD.DW.counts_as_design(self.table.rows[fixture.JOB]))
        self.assertEqual(OD.DW.designs_counted(self.table, fixture.ACTOR), 0)
        self.assertEqual(H.SPEND.MEMORY.rows[H.SPEND.hold_key("job", fixture.JOB)]["state"], "RELEASED")
        self.assertTrue(gate.acquire(blocking=False))
        self.assertEqual(self.api.sent, [])
        self.paid.assert_not_called()

    async def test_an_unknown_outcome_keeps_the_money_and_not_the_members_design(self):
        """The service may have charged us: the hold stays whole. The member received nothing."""
        self.paid.side_effect = OA.Interrupted()
        self.assertEqual((await self.design())[0], 202)
        await asyncio.wait_for(self.ended.wait(), 3)
        row = self.table.rows[fixture.JOB]
        self.assertEqual(row["error_code"], "PROVIDER_OUTCOME_UNKNOWN")
        self.assertFalse(OD.DW.counts_as_design(row))
        self.assertEqual(OD.DW.designs_counted(self.table, fixture.ACTOR), 0)
        hold = H.SPEND.MEMORY.rows[H.SPEND.hold_key("job", fixture.JOB)]
        self.assertEqual((hold["state"], hold["spent"]), ("SETTLED", hold["held"]))

    async def test_three_unreadable_replies_use_no_design_and_a_fourth_is_refused_before_anything(self):
        self.paid.return_value = OA.Result("ليس ملف مبنى", 125, 82, "end_turn")
        with patch.dict("os.environ", {"ACS_DESIGNER_USER_IDS": "*", "ACS_DESIGNER_PER_ACCOUNT": "2"}):
            for n in range(1, 4):
                self.ended.clear()
                status, response = await self.design(job_id="%08d-7777-4777-8777-777777777777" % n)
                self.assertEqual(status, 202, response)
                await asyncio.wait_for(self.ended.wait(), 3)
            self.assertEqual({r["error_code"] for r in self.table.rows.values()}, {"DESIGNER_OUTPUT_INVALID"})
            self.assertEqual(OD.DW.designs_counted(self.table, fixture.ACTOR), 0)
            before = len(self.table.rows), len(self.limiter.calls), len(H.SPEND.MEMORY.rows), self.paid.call_count
            status, response = await self.design(job_id="00000004-7777-4777-8777-777777777777")
        self.assertEqual((status, response["error"]["code"]), (409, "DESIGNER_TRIES_A_DAY"))
        self.assertIn("ولم يُحتسب عليك", response["error"]["message"])
        self.assertEqual((len(self.table.rows), len(self.limiter.calls), len(H.SPEND.MEMORY.rows), self.paid.call_count), before)

    async def test_local_worker_renews_an_expiring_session_before_spend_but_reattaches_without_it(self):
        payload = dict(action="design", brief="فيلا على أرض ٢٠ في ٢٥", confirmed=True,
                       expected_head=None, job_id=fixture.JOB)
        status, response = await session.call(self.middleware, payload, session.minutes_left(3))
        self.assertEqual(status, 401)
        self.assertEqual(response["error"]["code"], "SESSION_REFRESH_REQUIRED")
        self.assertEqual((self.table.rows, self.limiter.calls, H.SPEND.MEMORY.rows), ({}, [], {}))
        self.paid.assert_not_called()
        self.assertEqual((await session.call(self.middleware, payload, session.minutes_left(59)))[0], 202)
        await asyncio.wait_for(self.ended.wait(), 3)
        status, response = await session.call(self.middleware, payload, session.minutes_left(1))
        self.assertEqual((status, response["job"]["state"]), (202, "SUCCEEDED"))
        self.assertEqual(self.paid.call_count, 1)

    async def test_two_projects_cannot_spend_the_same_last_trial_design_on_different_providers(self):
        second = dict(action="design", brief="فيلا على أرض ٢٠ في ٢٥", confirmed=True,
                      expected_head=None, job_id="77777777-7777-4777-8777-777777777777")
        other = "88888888-8888-4888-8888-888888888888"
        blocked = Block(lambda *a, **kw: dict(kind="designer", session_id="sesn_not_real"))
        with patch.dict("os.environ", {"ACS_DESIGNER_USER_IDS": "*", "ACS_DESIGNER_PER_ACCOUNT": "1"}), \
                patch.object(OD.DW, "begin", blocked):
            with patch.object(OA, "enabled", return_value=False):
                first = asyncio.create_task(self.design())
                await asyncio.wait_for(blocked.entered.wait(), 3)
            try:
                with self.assertRaises(H.PlanError) as waiting:
                    await self.middleware._start_design(self.table, other, fixture.ACTOR, second)
                self.assertEqual(waiting.exception.code, "GENERATION_BUSY")
            finally:
                blocked.release.set()
                self.assertEqual((await first)[0], 202)
            with self.assertRaises(H.PlanError) as refused:
                await self.middleware._start_design(self.table, other, fixture.ACTOR, second)
            self.assertEqual(refused.exception.code, "DESIGNER_ACCOUNT_DAILY_LIMIT")
            self.assertEqual(OD.DW.designs_counted(self.table, fixture.ACTOR), 1)
        self.paid.assert_not_called()
        self.assertEqual((len(self.table.rows), len(H.SPEND.MEMORY.rows), self.limiter.calls), (1, 1, ["gen"]))

    def test_failed_starts_cannot_hide_counted_trial_designs_after_the_first_page(self):
        stopped = [{"id": str(uuid.UUID(int=i)), "state": "FAILED", "session_id": "oai_1",
                    "error_code": "DESIGNER_START_FAILED"} for i in range(1, 51)]
        counted = [{"id": str(uuid.UUID(int=i)), "state": "SUCCEEDED", "session_id": "oai_1"} for i in (51, 52)]
        with patch.object(self.table, "_request", side_effect=[stopped, counted]) as read:
            self.assertEqual(OD.DW.designs_counted(self.table, fixture.ACTOR), 2)
        self.assertIn("order=id.asc", read.call_args_list[0].args[1])
        self.assertIn("&id=gt." + stopped[-1]["id"], read.call_args_list[1].args[1])
        with patch.object(self.table, "_request", side_effect=[stopped, stopped]):
            with self.assertRaises(H.PlanError) as refused:
                OD.DW.designs_counted(self.table, fixture.ACTOR)
        self.assertEqual(refused.exception.code, "STORE_UNAVAILABLE")

    async def test_lost_backup_checkpoint_reattaches_the_existing_managed_session_without_spending_twice(self):
        self.paid.side_effect = OA.Unavailable("http_429")
        original = OD._update
        def drop_session_id(store, row, **changes):
            checkpoint = changes.get("checkpoint", {})
            if str(checkpoint.get("session_id")).startswith("sesn_"):
                raise H.PlanError("STORE_UNAVAILABLE", "lost backup checkpoint")
            return original(store, row, **changes)
        with patch.object(OD, "_update", drop_session_id):
            self.assertEqual((await self.design())[0], 202)
            await asyncio.wait_for(self.ended.wait(), 3)
        row = self.table.rows[fixture.JOB]
        self.assertEqual(row["state"], "RUNNING")
        self.assertTrue(OD.DW.unconfirmed(row))
        self.assertEqual(OD.DW.designs_counted(self.table, fixture.ACTOR), 1)
        self.assertEqual(H.SPEND.MEMORY.rows[H.SPEND.hold_key("job", fixture.JOB)]["state"], "HELD")
        # The first provider spent over five minutes before a definite refusal.
        # The new session needs a full discovery window of its own.
        row["created_at"] = (datetime.now(timezone.utc) - timedelta(minutes=8)).isoformat()
        with patch.object(OD.DW, "find_session", return_value=None):
            self.assertEqual((await self.poll())[1]["job"]["state"], "RUNNING")
        self.assertEqual((await self.design())[0], 202)
        self.assertEqual((await self.poll())[1]["job"]["state"], "RUNNING")
        self.assertFalse(OD.DW.unconfirmed(row))
        self.assertEqual(row["checkpoint"]["session_id"], next(iter(self.api.sessions)))
        self.assertEqual(row["checkpoint"]["provider"], "anthropic")
        self.assertEqual(len(self.api.posted("/v1/sessions")), 1)
        self.assertEqual(self.paid.call_count, 1)
        self.assertEqual(self.limiter.calls, ["gen"])

    async def test_backup_cannot_start_before_its_recovery_marker_is_durable(self):
        self.paid.side_effect = OA.Unavailable("http_429")
        original = OD._update
        def drop_intent(store, row, **changes):
            if changes.get("phase") == "START_UNCONFIRMED":
                raise H.PlanError("STORE_UNAVAILABLE", "missing handoff marker")
            return original(store, row, **changes)
        with patch.object(OD, "_update", drop_intent):
            self.assertEqual((await self.design())[0], 202)
            await asyncio.wait_for(self.ended.wait(), 3)
        self.assertEqual(self.api.sent, [])
        row = self.table.rows[fixture.JOB]
        self.assertEqual((row["state"], row["error_code"]), ("FAILED", "STORE_UNAVAILABLE"))
        self.assertFalse(OD.DW.counts_as_design(row))
        self.assertEqual(OD.DW.designs_counted(self.table, fixture.ACTOR), 0)
        self.assertEqual(H.SPEND.MEMORY.rows[H.SPEND.hold_key("job", fixture.JOB)]["spent"], 0)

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

    async def test_a_design_the_deploy_outlasts_ends_at_once_with_its_true_reason(self):
        """Audit 25 Dec 2026: nothing marked it, so the member read half an hour later of an
        unknown end, with one of his two designs used and his project closed until then."""
        response = Block(lambda *a: self.reply)
        self.paid.side_effect = response
        self.assertEqual((await self.design())[0], 202)
        await asyncio.wait_for(response.entered.wait(), 2)
        row = self.table.rows[fixture.JOB]
        try:
            self.assertEqual(await H.release_on_shutdown(self.middleware.tasks, grace=0.01), 1)
            self.assertEqual((row["state"], row["error_code"]), ("FAILED", "SERVER_RESTART"))
            self.assertFalse(OD.DW.counts_as_design(row))
            self.assertEqual(OD.DW.designs_counted(self.table, fixture.ACTOR), 0)
            hold = H.SPEND.MEMORY.rows[H.SPEND.hold_key("job", fixture.JOB)]
            self.assertEqual((hold["state"], hold["spent"]), ("SETTLED", hold["held"]),
                             "the service may have charged for it: our money, kept whole")
        finally:
            response.release.set()
            await asyncio.wait_for(self.ended.wait(), 2)
        self.assertEqual((row["state"], row["error_code"], self.admitted), ("FAILED", "SERVER_RESTART", []),
                         "a reply that comes after the end changes nothing")
        self.assertEqual(self.paid.call_count, 1)
        words = H._job_view(row)["job"]["error_message"]
        for part in ("أُعيد تشغيله", "من جهتنا", "لم يُحتسب عليك", "وصفك محفوظ"):
            self.assertIn(part, words)
        H.reset_drain()                                     # the next server
        self.paid.side_effect = None
        self.ended.clear()
        status, _ = await self.design(job_id="77777777-7777-4777-8777-777777777777")
        self.assertEqual(status, 202, "the project is free for the same request")
        await asyncio.wait_for(self.ended.wait(), 3)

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


if __name__ == "__main__":
    unittest.main()
