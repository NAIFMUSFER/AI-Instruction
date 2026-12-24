"""Exercise client disconnects and overload against the in-memory job table and ledger."""
import asyncio
import threading
import unittest
from unittest.mock import patch

import acs_openai as OA
import acs_workspace_http as H
from test_workspace_job_lifecycle import ACTOR, JOB, OTHER, PROJECT, Harness, call, command


class Block:
    """A synchronous stage already running in a thread, even if its waiter is cancelled."""

    def __init__(self, stage):
        self.stage = stage
        self.loop = asyncio.get_running_loop()
        self.entered = asyncio.Event()
        self.release = threading.Event()

    def __call__(self, *args, **kwargs):
        self.loop.call_soon_threadsafe(self.entered.set)
        if not self.release.wait(5):
            raise AssertionError("test stalled")
        return self.stage(*args, **kwargs)


class Admission(Harness):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(H.SPEND, "_OVERRIDE", H.SPEND.MEMORY))
        self.enterContext(patch.object(H.LIB, "enabled", return_value=False))
        self.execute = self.enterContext(patch.object(H.SERVICE, "generate_and_save", return_value="saved"))

    async def drain(self):
        await asyncio.gather(*list(getattr(H, "ADMISSIONS", ())), return_exceptions=True)
        await asyncio.gather(*list(self.middleware.tasks))
        # The project is let go by a callback of the finished task, a turn or two later.
        for _ in range(200):
            if not H.ACTIVE_PROJECTS and not H.ADMITTING:
                break
            await asyncio.sleep(.01)
        self.assertEqual((H.ACTIVE_PROJECTS, H.ADMITTING), ({}, {}))

    def money(self):
        return H.SPEND.MEMORY.rows[H.SPEND.hold_key("job", JOB)]["state"]

    async def disconnect(self, stage, payload):
        request = asyncio.create_task(call(self.middleware, payload))
        try:
            await asyncio.wait_for(stage.entered.wait(), 2)
            request.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await asyncio.wait_for(request, 1)
            self.assertEqual(self.money(), "HELD")
            self.assertEqual(H.ACTIVE_PROJECTS, {PROJECT: JOB})
        finally:
            stage.release.set()
            await self.drain()

    async def test_disconnect_during_managed_start_keeps_session_and_its_hold(self):
        design = dict(action="design", brief="فيلا على أرض ٢٠ في ٢٥", confirmed=True, expected_head=None, job_id=JOB)
        begin = Block(lambda *a, **kw: dict(kind="designer", session_id="sesn_local"))
        with patch.dict("os.environ", {"ACS_DESIGNER_USER_IDS": ACTOR}), \
                patch.object(OA, "enabled", return_value=False), patch.object(H.DESIGNER, "begin", begin):
            await self.disconnect(begin, design)
            self.assertEqual(self.table.rows[JOB]["checkpoint"]["session_id"], "sesn_local")
            self.assertEqual(self.money(), "HELD")  # the active session settles at its own end
            self.assertEqual(self.limiter.calls, ["gen"])

    async def test_disconnect_during_insert_still_delivers_once(self):
        insert = Block(H._insert_job)
        with patch.object(H, "_insert_job", insert):
            await self.disconnect(insert, command())
        self.assertEqual(self.table.rows[JOB]["state"], "SUCCEEDED")
        self.assertEqual(self.money(), "RELEASED")  # mock worker made zero paid requests
        self.assertEqual((await call(self.middleware, command()))[0], 202)
        self.assertEqual(self.execute.call_count, 1)
        self.assertEqual(self.limiter.calls, ["gen"])

    async def test_disconnect_during_reservation_then_refusal_releases_the_hold(self):
        reserve = H.SPEND.reserve
        blocked = Block(lambda value: value)
        def pause(*args, **kwargs):
            return blocked(reserve(*args, **kwargs))
        with patch.object(H.SPEND, "reserve", pause), \
                patch.object(H, "_job_limits", side_effect=H.PlanError("STORE_UNAVAILABLE", "test")):
            await self.disconnect(blocked, command())
        self.assertEqual(self.money(), "RELEASED")
        self.assertEqual(self.table.rows, {})
        self.execute.assert_not_called()

    async def test_reusing_the_job_id_on_a_different_project_never_pins_that_project(self):
        self.addCleanup(H.ACTIVE_PROJECTS.pop, OTHER, None)
        original = H._read_job
        def scoped(store, project, job):
            row = original(store, project, job)
            return row if row and row["project_id"] == project else None
        worker = Block(lambda *a, **kw: "saved")
        with patch.object(H, "_read_job", scoped), patch.object(H.SERVICE, "generate_and_save", worker):
            self.assertEqual((await call(self.middleware, command()))[0], 202)
            try:
                await asyncio.wait_for(worker.entered.wait(), 3)
                with self.assertRaises(H.PlanError):
                    await self.middleware._start({}, self.table, OTHER, ACTOR, command())
                self.assertEqual(H.ACTIVE_PROJECTS, {PROJECT: JOB})
                self.assertEqual(self.limiter.calls, ["gen"])
            finally:
                worker.release.set()
                await asyncio.gather(*list(self.middleware.tasks))
        accepted = await self.middleware._start({}, self.table, OTHER, ACTOR, dict(command(), job_id=OTHER))
        self.assertEqual(accepted["job"]["id"], OTHER)
        await self.drain()

    async def test_full_worker_pool_allows_reconnect_and_refuses_new_starts_cleanly(self):
        execute = Block(lambda *a, **kw: "saved")
        with patch.object(H, "JOB_CAPACITY", 1), patch.object(H.SERVICE, "generate_and_save", execute):
            try:
                await self.middleware._start({}, self.table, OTHER, ACTOR, dict(command(), job_id=OTHER))
                await asyncio.wait_for(execute.entered.wait(), 2)
                retry = await self.middleware._start({}, self.table, OTHER, ACTOR, dict(command(), job_id=OTHER))
                self.assertEqual(retry["job"]["id"], OTHER)
                status, response = await call(self.middleware, command())
                self.assertEqual((status, response["error"]["code"], response["error"]["retryable"]),
                                 (503, "GENERATION_BUSY", True))
                self.assertEqual(self.limiter.calls, ["gen"])
                self.assertEqual(len(H.SPEND.MEMORY.rows), 1)
            finally:
                execute.release.set()
                await self.drain()
        self.assertEqual((await call(self.middleware, command()))[0], 202)
        await self.drain()

    async def test_pending_admission_uses_one_slot_before_reserving_money(self):
        insert = Block(H._insert_job)
        with patch.object(H, "JOB_CAPACITY", 1), patch.object(H, "_insert_job", insert):
            first = asyncio.create_task(call(self.middleware, command()))
            try:
                await asyncio.wait_for(insert.entered.wait(), 2)
                with self.assertRaises(H.PlanError) as caught:
                    await asyncio.wait_for(self.middleware._start({}, self.table, OTHER, ACTOR,
                                                                  dict(command(), job_id=OTHER)), 1)
                self.assertEqual(caught.exception.code, "GENERATION_BUSY")
                self.assertEqual(len(H.SPEND.MEMORY.rows), 1)
                self.assertEqual(self.limiter.calls, ["gen"])
            finally:
                insert.release.set()
                await first
                await self.drain()
        self.assertEqual(self.execute.call_count, 1)


if __name__ == "__main__":
    unittest.main()
