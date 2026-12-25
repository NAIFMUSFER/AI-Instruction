"""FB-02: every paid entry point goes through the money ledger (acs_spend_ledger).

A fake ledger stands in for the database (supabase/migrations/
20261216120000_acs_spend_ledger.sql, tested on real PostgreSQL in
test_spend_ledger_postgres.py). Checked here, offline, with providers faked:

  * quick generation, written edit, brief reading and resume reserve their
    path's ceiling before the rate counters, the job row or any provider call,
    report the measured spend, and settle at the measured cost (released when
    no request was made, kept when a request has no price);
  * the designer start reserves its typical cost; a poll raises the hold to
    the spend + margin; a start that opened nothing is released; the 20 USD
    worst case no longer gates a start;
  * a photo and an album reserve their price before the row and fal;
  * the direct endpoints (development and test only) go through it too;
  * the ledger unreachable or refusing: a plain Arabic refusal, no job row, no
    rate count and zero provider calls; in production there is no process-local
    fallback;
  * the server decides the request counts (quick 12, resumes included; edit
    3; reading 1): a client's number may only lower them;
  * a job is held as it goes (the general manager, 2026-12-15): before each
    AI request its hold must cover the spend so far plus the worst cost of the
    requests in flight and the next one, and grows only through the ledger's
    check. Run by the production executor (its own process): a quick run of
    10 requests completes when money allows; refused, the job stops before
    the request, sends nothing more, keeps what it did and can be resumed;
  * a design nobody watches counts at its session budget (memory backend;
    the SQL in test_spend_ledger_postgres.py);
  * shutdown keeps a running job's hold at no less than its reservation.

    ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_spend_ledger_wiring.py
"""
import asyncio
import os
from pathlib import Path
import re
import sys
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import acs_spend_ledger as SPEND
import acs_workspace_http as H
import acs_workspace_service as SERVICE
import acs_designer_workspace as DW
from acs_plan_review import PlanError
from test_connected_workspace import ACTOR, PROJECT, command
from test_workspace_job_lifecycle import Harness, call

JOB = "33333333-3333-4333-8333-333333333333"
OLD = "55555555-5555-4555-8555-000000000001"
ARABIC = re.compile(r"[؀-ۿ]")


class FakeLedger:
    """The database's answers, or none at all (``down``). ``grow``: whether a
    running job's hold may grow (acs_spend_extend)."""

    def __init__(self, refuse=None, down=False, position=None, grow=True):
        self.calls, self.refuse, self.down, self.position, self.grow = [], refuse, down, position, grow
        self.lock = threading.Lock()

    def _note(self, *call):
        with self.lock:
            self.calls.append(call)
        if self.down:
            raise PlanError("STORE_UNAVAILABLE", "the database did not answer")

    def reserve(self, hold, path, is_team, job_id, cents, cap, actor=None):
        self._note("reserve", hold, path, cents)
        if self.refuse:
            return {"ok": False, "scope": self.refuse, "counted_cents": 0, "cap_cents": 0, "position": self.position}
        return {"ok": True, "hold": hold, "held_cents": cents, "alerts": []}

    def raise_to(self, hold, spent, margin, cap):
        self._note("raise", hold, spent, margin)
        return {"ok": True, "hold": hold, "alerts": []}

    def extend(self, hold, spent, need, cap):
        self._note("extend", hold, spent, need)
        if not self.grow:
            return {"ok": False, "scope": "quick", "hold": hold, "counted_cents": 2990, "cap_cents": 3000}
        return {"ok": True, "hold": hold, "held_cents": need, "alerts": []}

    def settle(self, hold, cents, cap):
        self._note("settle", hold, cents)
        return {"ok": True, "hold": hold, "spent_cents": cents, "alerts": []}

    def release(self, hold):
        self._note("release", hold)
        return {"ok": True, "hold": hold, "state": "RELEASED"}

    def kinds(self):
        return [c[0] for c in self.calls]


def usage(cost):
    return {"usage": {"kind": "layout", "input_tokens": 1000, "output_tokens": 500, "paid_requests": 1,
                      "cost_usd": cost, "price_basis": "list", "duration_ms": 10, "model": "m"}}


class Ledgered(Harness):
    def setUp(self):
        super().setUp()
        self.ledger = FakeLedger()
        SPEND.set_backend(self.ledger)
        self.addCleanup(SPEND.set_backend, None)
        self.executed = []

    async def run_job(self, payload, execute=None, status=202):
        def default(store, project_id, actor_id, cmd, *, on_progress):
            self.executed.append(cmd)
            on_progress(usage(0.5))
            on_progress({"phase": "LAYOUT", "provider_calls": 1})
            return "plan_saved"
        execute = execute or default
        with patch.object(H.SERVICE, "generate_and_save", execute), patch.object(H.SERVICE, "chat_and_save", execute), \
                patch.object(H, "_read_brief", execute):
            code, body = await call(self.middleware, payload)
            self.assertEqual(code, status, body)
            await asyncio.gather(*list(self.middleware.tasks))
        return body


class UsedHold(Harness):
    """Review 2026-12-15 (FB-02 round 4, item 3a): a job id whose hold was
    reserved and then released (here: the member's hourly count refused it) was
    admitted again as "the same request", ran its paid requests with no limit
    check and booked nothing. A hold that is not open is never admitted again."""

    def setUp(self):
        super().setUp()
        SPEND.set_backend(None)
        SPEND.MEMORY.reset()
        self.addCleanup(SPEND.MEMORY.reset)
        self.assertIs(SPEND.backend(None), SPEND.MEMORY)

    async def test_a_released_job_id_is_refused_and_runs_nothing(self):
        refuse = lambda identity, kind="gen", now=None, store=None: {"allowed": False, "retry_after": 60}
        with patch.object(self.limiter, "check", refuse):
            code, body = await call(self.middleware, command())
        self.assertEqual((code, SPEND.MEMORY.rows["job:" + JOB]["state"]), (429, "RELEASED"), body)
        sent = []

        def execute(store, project_id, actor_id, cmd, *, on_progress):
            for i in range(6):
                if on_progress({"spend_ask": {"request": i + 1}}) is not True:
                    break
                sent.append(i)
                on_progress(usage(0.30))
            return "plan_saved"
        with patch.dict(os.environ, {"ACS_SPEND_CAP_QUICK_CENTS": "0"}), \
                patch.object(H.SERVICE, "generate_and_save", execute):
            code, body = await call(self.middleware, command())
            await asyncio.gather(*list(self.middleware.tasks))
        self.assertEqual((code, body["error"]["code"]), (409, SPEND.USED), body)
        self.assertRegex(body["error"]["message"], ARABIC)
        self.assertEqual(sent, [], "no provider request")
        self.assertNotIn(JOB, self.table.rows, "no job")
        self.assertEqual(SPEND.MEMORY.rows["job:" + JOB]["state"], "RELEASED")

    async def test_a_settled_job_id_is_refused_too(self):
        SPEND.reserve(None, "job:" + JOB, "quick", ACTOR, 260, JOB)
        SPEND.settle(None, "job:" + JOB, 120, path="quick")
        code, body = await call(self.middleware, command())
        self.assertEqual((code, body["error"]["code"]), (409, SPEND.USED), body)
        self.assertNotIn(JOB, self.table.rows)

    async def test_an_open_hold_before_the_other_workers_receipt_is_not_ours(self):
        # A second process sees the reservation but the job insert has not
        # committed yet. It must never spend or release the first one's hold.
        SPEND.reserve(None, "job:" + JOB, "quick", ACTOR, 260, JOB)
        with patch.object(H.SERVICE, "generate_and_save", return_value="plan_saved") as run:
            code, body = await call(self.middleware, command())
            await asyncio.gather(*list(self.middleware.tasks))
        self.assertEqual((code, self.limiter.calls, run.call_count), (409, [], 0), body)
        self.assertEqual(body["error"]["code"], "GENERATION_IN_PROGRESS")
        self.assertEqual(SPEND.MEMORY.rows["job:" + JOB]["state"], "HELD")
        self.assertNotIn(JOB, self.table.rows)

    def test_only_an_open_hold_of_the_same_path_and_day_is_the_same_request(self):
        m = SPEND.MemoryBackend()
        cap = dict.fromkeys(SPEND.SCOPES, 10 ** 6)
        self.assertTrue(m.reserve("job:a", "quick", False, None, 260, cap)["ok"])
        again = m.reserve("job:a", "quick", False, None, 260, cap)
        self.assertEqual((again["ok"], again["again"]), (True, True), "a request sent twice")
        self.assertEqual(m.reserve("job:a", "edit", False, None, 140, cap)["scope"], "hold", "another path")
        m.rows["job:a"]["day"] = "2026-01-01"
        self.assertEqual(m.reserve("job:a", "quick", False, None, 260, cap)["scope"], "hold", "another day")
        m.rows["job:a"]["day"] = m._today()
        m.release("job:a")
        self.assertEqual(m.reserve("job:a", "quick", False, None, 260, cap)["scope"], "hold", "released")
        m.reserve("job:b", "quick", False, None, 260, cap)
        m.settle("job:b", 100, cap)
        self.assertEqual(m.reserve("job:b", "quick", False, None, 260, cap)["scope"], "hold", "settled")

    def test_an_older_database_answer_of_a_closed_hold_is_refused_by_the_server(self):
        class Old(FakeLedger):
            def reserve(self, hold, path, is_team, job_id, cents, cap, actor=None):
                return {"ok": True, "hold": hold, "held_cents": 260, "state": "RELEASED", "again": True,
                        "day": SPEND.MEMORY._today()}
        SPEND.set_backend(Old())
        with self.assertRaises(SPEND.Used) as caught:
            SPEND.reserve(None, "job:" + JOB, "quick", ACTOR, 260, JOB)
        self.assertIsInstance(caught.exception, SPEND.Refused, "every caller treats it as a refusal")
        self.assertEqual(caught.exception.code, SPEND.USED)


class Paths(Ledgered):
    async def test_quick_generation_is_held_reported_and_settled(self):
        await self.run_job(command())
        hold = "job:" + JOB
        self.assertEqual(self.ledger.calls[0], ("reserve", hold, "quick", 260))
        self.assertIn(("raise", hold, 50.0, 0.0), self.ledger.calls, "the measured spend reaches the ledger")
        self.assertEqual(self.ledger.calls[-1], ("settle", hold, 50.0), "settled at the measured 0.50 USD")
        self.assertEqual(self.limiter.calls, ["gen"], "the request counters still run (ACS_RL_*)")

    async def test_each_ai_request_logs_its_path_and_cost(self):
        lines, info = [], H.LOG.info

        def record(event, **fields):
            lines.append(dict(fields, event=event))
            return info(event, **fields)
        with patch.object(H.LOG, "info", record):
            await self.run_job(command())
        calls = [l for l in lines if l["event"] == "spend_call"]
        self.assertEqual([(c["request_id"], c["path"], c["kind"], c["cost_usd"]) for c in calls],
                         [(JOB, "quick", "layout", 0.5)])
        finished = [l for l in lines if l["event"] == "workspace_job_finished"]
        self.assertEqual((finished[0]["path"], finished[0]["estimated_cost_usd"]), ("quick", 0.5))

    async def test_an_edit_and_a_reading_have_their_own_paths_and_ceilings(self):
        self.workspace.head = "plan_head"
        edit = {"action": "chat_edit", "job_id": JOB, "expected_head": "plan_head",
                "notes": [{"text": "كبّر المطبخ"}], "confirmed": True, "max_provider_calls": 3}
        await self.run_job(edit)
        self.assertEqual(self.ledger.calls[0], ("reserve", "job:" + JOB, "edit", 140))
        self.assertEqual(self.executed[-1]["max_provider_calls"], 3, "the page's 3: the server's maximum")
        await self.run_job(dict(edit, job_id="77777777-7777-4777-8777-777777777777", max_provider_calls=12))
        self.assertEqual(self.executed[-1]["max_provider_calls"], 3, "a client's 12 is lowered to the server's 3")

        def read(store, project_id, actor_id, cmd, *, on_progress):
            on_progress(usage(0.12))
            return ({"floors": 1}, 1)
        other = "66666666-6666-4666-8666-666666666666"
        await self.run_job({"action": "read_brief", "job_id": other, "brief": "فيلا من دورين وأربع غرف نوم ومجلس",
                            "confirmed": True, "max_provider_calls": 1}, read)
        mine = [c for c in self.ledger.calls if c[1] == "job:" + other]
        self.assertEqual((mine[0], mine[-1]), (("reserve", "job:" + other, "reading", 20), ("settle", "job:" + other, 12.0)))

    async def test_a_job_that_made_no_request_is_released(self):
        def nothing(store, project_id, actor_id, cmd, *, on_progress):
            raise PlanError("PLAN_GEOMETRY_ROOM_OVERLAP", "synthetic")
        await self.run_job(command(), nothing)
        self.assertEqual(self.ledger.calls[-1], ("release", "job:" + JOB))

    async def test_an_unpriced_request_keeps_the_reservation(self):
        def unpriced(store, project_id, actor_id, cmd, *, on_progress):
            on_progress(usage(None))
            return "plan_saved"
        await self.run_job(command(), unpriced)
        self.assertEqual(self.ledger.calls[-1], ("settle", "job:" + JOB, None), "kept at its held amount")

    async def test_a_resume_is_held_to_its_own_ceiling_and_count(self):
        self.table.rows[OLD] = {"id": OLD, "project_id": PROJECT, "created_by": ACTOR, "state": "FAILED",
                                "error_code": "ACS_PROVIDER_BUDGET_EXHAUSTED", "provider_calls": 3,
                                "checkpoint": {"kind": "start"}, "resume_command": dict(command(), job_id=OLD),
                                "created_at": "2026-12-15T10:00:00+00:00"}
        await self.run_job({"action": "resume", "job_id": JOB, "resume_job_id": OLD, "confirmed": True,
                            "max_provider_calls": 12})
        self.assertEqual(self.ledger.calls[0], ("reserve", "job:" + JOB, "retry", 260))
        self.assertEqual(self.executed[-1]["max_provider_calls"], 12, "the 3 used count against the same 12")

    async def test_a_direct_resume_cannot_raise_its_count(self):
        self.table.rows[OLD] = {"id": OLD, "project_id": PROJECT, "created_by": ACTOR, "state": "FAILED",
                                "error_code": "ACS_PROVIDER_BUDGET_EXHAUSTED", "provider_calls": 2,
                                "checkpoint": {"kind": "start"}, "resume_command": dict(command(), job_id=OLD),
                                "created_at": "2026-12-15T10:00:00+00:00"}
        await self.run_job(dict(command(), resume_job_id=OLD, max_provider_calls=12))
        self.assertEqual(self.executed[-1]["max_provider_calls"], 12)
        with self.assertRaises(PlanError) as caught:
            SERVICE.generation_command(dict(command(), resume_job_id=OLD, max_provider_calls=13))
        self.assertEqual(caught.exception.code, "INVALID_BUDGET", "never above the quick run's 12")

    async def test_resume_has_a_single_successor_even_after_the_successor_fails(self):
        self.table.rows[OLD] = {"id": OLD, "project_id": PROJECT, "created_by": ACTOR, "state": "FAILED",
                                "error_code": "PLAN_LAYOUT_INCOMPLETE", "provider_calls": 2,
                                "checkpoint": {"kind": "start"}, "resume_command": dict(command(), job_id=OLD)}
        first = {"action": "resume", "job_id": JOB, "resume_job_id": OLD, "confirmed": True,
                 "max_provider_calls": 3}

        def failed(store, project_id, actor_id, cmd, *, on_progress):
            self.executed.append(cmd)
            on_progress(usage(0.12))
            on_progress({"phase": "LAYOUT", "provider_calls": 3})
            raise PlanError("PLAN_LAYOUT_INCOMPLETE", "synthetic")

        await self.run_job(first, failed)
        second = dict(first, job_id="66666666-6666-4666-8666-666666666666")
        replay = await self.run_job(first)
        self.assertEqual(replay["job"]["id"], JOB, "same key may retrieve its receipt")
        self.assertFalse((await self.poll(OLD))["can_resume"])
        self.assertTrue((await self.poll(JOB))["can_resume"])
        for stale in (second, dict(command(), job_id=second["job_id"], resume_job_id=OLD)):
            body = await self.run_job(stale, status=409)
            self.assertEqual(body["error"]["code"], "STALE_REVISION")
        self.assertEqual(self.limiter.calls, ["gen"])
        self.assertEqual(self.ledger.kinds().count("reserve"), 1)
        self.assertEqual(len(self.executed), 1)
        await self.run_job(dict(second, resume_job_id=JOB))
        self.assertEqual(len(self.executed), 2, "the newest checkpoint remains resumable")
        older = (await self.run_job(first))["job"]
        self.assertFalse(older["can_resume"], "replayed receipts must match the latest poll")
        self.assertEqual(older["resumed_by"], second["job_id"])
        self.assertEqual((await self.poll(JOB))["resumed_by"], second["job_id"])

    async def test_refusal_before_insert_does_not_consume_a_checkpoint(self):
        self.table.rows[OLD] = {"id": OLD, "project_id": PROJECT, "created_by": ACTOR, "state": "FAILED",
                                "error_code": "PLAN_LAYOUT_INCOMPLETE", "provider_calls": 2,
                                "checkpoint": {"kind": "start"}, "resume_command": dict(command(), job_id=OLD)}
        payload = {"action": "resume", "job_id": JOB, "resume_job_id": OLD, "confirmed": True,
                   "max_provider_calls": 3}
        for changed in ({"option": "C"}, {"max_provider_calls": 2}):
            body = await self.run_job(dict(command(), resume_job_id=OLD, **changed), status=400)
            self.assertEqual(body["error"]["code"], "INVALID_RESUME")
        self.assertEqual((self.ledger.calls, self.limiter.calls), ([], []))
        self.ledger.refuse = "retry"
        await self.run_job(payload, status=409)
        self.assertTrue((await self.poll(OLD))["can_resume"])
        self.ledger.refuse = None
        await self.run_job(payload)
        self.assertEqual((len(self.executed), self.limiter.calls), (1, ["gen"]))


class FailClosed(Ledgered):
    async def refused(self, payload, code, status):
        with patch.object(H.SERVICE, "generate_and_save", self.provider), \
                patch.object(H.SERVICE, "chat_and_save", self.provider), patch.object(H, "_read_brief", self.provider):
            got, body = await call(self.middleware, payload)
        self.assertEqual((got, body["error"]["code"]), (status, code), body)
        self.assertRegex(body["error"]["message"], ARABIC)
        self.assertNotIn(JOB, self.table.rows, "no job row")
        self.assertEqual(self.limiter.calls, [], "the request counters are not spent on a refusal")
        return body

    def provider(self, *a, **k):
        raise AssertionError("a provider was called")

    async def test_the_ledger_unreachable_starts_nothing(self):
        self.ledger.down = True
        payloads = [(None, command()),
                    ("plan_head", {"action": "chat_edit", "job_id": JOB, "expected_head": "plan_head",
                                   "notes": [{"text": "كبّر المطبخ"}], "confirmed": True, "max_provider_calls": 2}),
                    (None, {"action": "read_brief", "job_id": JOB, "brief": "فيلا من دورين وأربع غرف نوم ومجلس",
                            "confirmed": True, "max_provider_calls": 1})]
        for head, payload in payloads:
            self.workspace.head = head
            body = await self.refused(payload, SPEND.UNAVAILABLE, 503)
            self.assertIn("لم يبدأ الطلب", body["error"]["message"])

    async def test_a_full_day_starts_nothing(self):
        self.ledger.refuse = "total"
        body = await self.refused(command(), SPEND.REFUSED, 409)
        self.assertIn("حدّه المسموح", body["error"]["message"])

    async def test_a_refused_member_is_told_its_place_in_line(self):
        self.ledger.refuse, self.ledger.position = "quick", 1
        body = await self.refused(command(), SPEND.REFUSED, 409)
        self.assertIn("أنت رقم 1 في الانتظار", body["error"]["message"])
        self.ledger.refuse, self.ledger.position = "queue", 3
        body = await self.refused(command(), SPEND.REFUSED, 409)
        self.assertIn("ينتظر قبلك", body["error"]["message"])
        self.assertIn("أنت رقم 3 في الانتظار", body["error"]["message"])
        self.assertIn("لم يبدأ طلبك", body["error"]["message"])

    async def test_a_refused_resume_sends_nothing(self):
        self.ledger.refuse = "retry"
        self.table.rows[OLD] = {"id": OLD, "project_id": PROJECT, "created_by": ACTOR, "state": "FAILED",
                                "error_code": "ACS_PROVIDER_BUDGET_EXHAUSTED", "provider_calls": 3,
                                "checkpoint": {"kind": "start"}, "resume_command": dict(command(), job_id=OLD),
                                "created_at": "2026-12-15T10:00:00+00:00"}
        await self.refused({"action": "resume", "job_id": JOB, "resume_job_id": OLD, "confirmed": True,
                            "max_provider_calls": 2}, SPEND.REFUSED, 409)

    def test_production_has_no_process_local_fallback(self):
        SPEND.set_backend(None)
        quiet = {"ACS_SPEND_LEDGER_KEY": "", "RENDER": ""}
        for env in ({"ACS_ENV": "production"}, {"ACS_ENV": ""}, {"ACS_ENV": "staging"},
                    {"ACS_ENV": "production", "ACS_SPEND_LEDGER_KEY": "short"},
                    {"ACS_ENV": "development", "RENDER": "true"}, {"ACS_ENV": "test", "RENDER": "true"}):
            with patch.dict(os.environ, dict(quiet, **env)):
                self.assertFalse(SPEND.memory_backend_in_use(), env)
                with self.assertRaises(SPEND.Unavailable):
                    SPEND.reserve(self.table, "job:" + JOB, "quick", ACTOR, 260)
        with patch.dict(os.environ, quiet):
            os.environ.pop("ACS_ENV", None)
            self.assertTrue(SPEND.memory_backend_in_use(), "unset reads as development, as in the rest of the server")
        with patch.dict(os.environ, dict(quiet, ACS_ENV="test", ACS_SPEND_LEDGER_KEY="k" * 40)):
            self.assertFalse(SPEND.memory_backend_in_use(), "a key set means the database ledger")
        with patch.dict(os.environ, {"ACS_ENV": "production", "ACS_SPEND_LEDGER_KEY": "k" * 40}):
            self.assertIsInstance(SPEND.backend(self.table), SPEND.PostgresBackend)
            with self.assertRaises(SPEND.Unavailable):
                SPEND.reserve(None, "job:" + JOB, "quick", ACTOR, 260)   # no signed-in store

    def test_a_lost_settle_is_sent_again(self):
        self.ledger.down = True
        SPEND.settle(self.table, "job:" + JOB, 12.5, path="quick")
        self.assertEqual(SPEND.pending(), 1)
        self.ledger.down = False
        SPEND.reserve(self.table, "job:" + OLD, "edit", ACTOR, 140)
        self.assertEqual(SPEND.pending(), 0)
        self.assertIn(("settle", "job:" + JOB, 12.5), self.ledger.calls)


class Shutdown(Ledgered):
    async def test_a_job_cut_by_shutdown_keeps_its_hold(self):
        self.addCleanup(H.reset_drain)     # D4-05: a drain refuses every later start of the process
        gate = threading.Event()

        def slow(store, project_id, actor_id, cmd, *, on_progress):
            on_progress(usage(0.4))
            gate.wait(5)
            return "plan_saved"
        with patch.object(H.SERVICE, "generate_and_save", slow):
            code, body = await call(self.middleware, command())
            self.assertEqual(code, 202, body)
            for _ in range(100):
                if ("raise", "job:" + JOB, 40.0, 0.0) in self.ledger.calls:
                    break
                await asyncio.sleep(0.01)
            # Its work cannot be stopped (no worker): its receipt is written at once (D4-05).
            released = await H.release_on_shutdown(self.middleware.tasks, grace=0, release_wait=0)
            gate.set()
            await asyncio.gather(*list(self.middleware.tasks))
        self.assertEqual(released, 1)
        settles = [c for c in self.ledger.calls if c[0] == "settle"]
        self.assertEqual(settles[0], ("settle", "job:" + JOB, None), "kept at no less than the reservation")


class Designer(Ledgered):
    def design_patches(self, begin):
        self.workspace.head = None
        return [patch.object(H.DESIGNER, "enabled", lambda a: True),
                patch.object(H.DESIGNER, "design_command", lambda c: c),
                patch.object(H.DESIGNER, "plan_options", lambda c: None),
                patch.object(H.DESIGNER, "unlimited", lambda a: False),
                patch.object(H.DESIGNER, "designs_counted", lambda *a: 0),
                patch.object(H.DESIGNER, "cap_precheck", lambda *a, **k: self.fail("the 20 USD pre-check")),
                patch.object(H.LIB, "enabled", lambda: False),
                patch.object(H.DESIGNER, "begin", begin)]

    async def design(self, begin):
        payload = {"action": "design", "job_id": JOB, "expected_head": None, "brief": "فيلا من دورين"}
        ps = self.design_patches(begin)
        for p in ps:
            p.start()
        try:
            return await call(self.middleware, payload)
        finally:
            for p in ps:
                p.stop()

    async def test_a_design_holds_its_typical_cost_before_its_session(self):
        opened = []
        status, body = await self.design(lambda *a, **k: opened.append(a) or {"kind": "designer", "session_id": "sesn_1"})
        self.assertEqual(status, 202, body)
        self.assertEqual(self.ledger.calls[0], ("reserve", "job:" + JOB, "designer", 500))
        self.assertEqual(len(opened), 1)
        self.assertNotIn("release", self.ledger.kinds())

    async def test_a_second_process_cannot_open_a_session_on_an_existing_hold(self):
        SPEND.set_backend(SPEND.MEMORY)
        SPEND.reserve(None, "job:" + JOB, "designer", ACTOR, 500, JOB)
        opened = []
        status, body = await self.design(lambda *a, **k: opened.append(a) or
                                         {"kind": "designer", "session_id": "sesn_1"})
        self.assertEqual((status, self.limiter.calls, len(opened)), (409, [], 0), body)
        self.assertEqual(body["error"]["code"], "GENERATION_IN_PROGRESS")
        self.assertEqual(SPEND.MEMORY.rows["job:" + JOB]["state"], "HELD")
        self.assertNotIn(JOB, self.table.rows)

    async def test_unreachable_or_refused_opens_no_session(self):
        for down, refuse, code in ((True, None, SPEND.UNAVAILABLE), (False, "designer", SPEND.REFUSED)):
            self.ledger.down, self.ledger.refuse = down, refuse
            opened = []
            status, body = await self.design(lambda *a, **k: opened.append(a))
            self.assertEqual((body["error"]["code"], opened), (code, []))
            self.assertRegex(body["error"]["message"], ARABIC)
            self.assertNotIn(JOB, self.table.rows)

    async def test_a_start_that_opened_nothing_is_released(self):
        def refused(*a, **k):
            raise PlanError("DESIGNER_ACCOUNT_DAILY_LIMIT", "حد الحساب")
        status, body = await self.design(refused)
        self.assertEqual(body["error"]["code"], "DESIGNER_ACCOUNT_DAILY_LIMIT")
        self.assertEqual(self.ledger.calls[-1], ("release", "job:" + JOB))

    def test_a_poll_raises_the_hold_and_the_end_settles_it(self):
        row = {"id": JOB, "state": "RUNNING", "checkpoint": {"kind": "designer", "session_id": "sesn_1"},
               "created_at": "2026-12-15T10:00:00+00:00"}
        DW._LAST.pop(JOB, None)
        with patch.object(DW.D, "status", lambda *a, **k: {"cost_cents": 640, "active_seconds": 120}), \
                patch.object(DW, "_finished", lambda s: None), patch.object(DW, "_patch", lambda *a: None):
            DW.advance(self.table, PROJECT, ACTOR, row, client=object(), now=1e9)
        self.assertEqual(self.ledger.calls[-1], ("raise", "job:" + JOB, 640, SPEND.designer_margin_cents()))
        with patch.object(DW, "_patch", lambda *a: None), patch.object(DW, "purge_now", lambda *a: {}):
            DW._fail(self.table, PROJECT, row, "DESIGNER_FAILED")
        self.assertEqual(self.ledger.calls[-1], ("settle", "job:" + JOB, None), "an end without a cost keeps the hold")

    def test_the_designer_start_no_longer_holds_20_usd(self):
        seen = {}
        with patch.object(DW.D, "start", lambda *a, **k: seen.update(k) or {"session_id": "sesn_x0000000000"}), \
                patch.object(DW, "sessions_counted", lambda *a: 0):
            DW.begin(PROJECT, JOB, "فيلا", client=object(), actor_id="someone-else", per_account=2)
        self.assertEqual((seen["capped"], seen["cap_cents"]), (False, None))


class Photo(unittest.TestCase):
    """A photo and an album are held at their price before the row and fal
    (fixtures of test_photoreal.py and test_photoreal_album_video.py)."""

    def harness(self, module, case, test, ledger, key=None):
        """The ledger answers from outside this process, so the server holds its
        write key as in production (``key``: "" for a server that lacks it)."""
        import importlib
        from test_photoreal import SERVER_KEY
        T = importlib.import_module(module)
        SPEND.set_backend(ledger)
        self.addCleanup(SPEND.set_backend, None)
        env = patch.dict(os.environ, {SPEND.KEY_ENV: SERVER_KEY if key is None else key, SPEND.DERIVED_FROM_ENV: ""})
        env.start()
        self.addCleanup(env.stop)
        base = getattr(T, case)(test)
        base.setUp()
        self.addCleanup(base.doCleanups)
        return base

    def test_a_photo_is_held_at_its_price_then_settled(self):
        import acs_photoreal as P
        ledger = FakeLedger()
        base = self.harness("test_photoreal", "Limits", "test_one_render_at_a_time_per_project", ledger)
        base.start()
        reserve = [c for c in ledger.calls if c[0] == "reserve"]
        self.assertEqual(len(reserve), 1)
        self.assertTrue(reserve[0][1].startswith("photo:"))
        self.assertEqual(reserve[0][2:], ("photo", P.image_price() * 100))
        self.assertEqual(len(base.fal.of("submit")), 1)
        self.assertEqual(ledger.calls[-1], ("settle", reserve[0][1], P.image_price() * 100), "fal took it: its price")
        written = [path for _, path in base.store.calls if "/rpc/" in path and "usage" not in path and "stale" not in path]
        self.assertEqual(written, [P.SERVER_RPCS[P.BEGIN_RPC], P.SERVER_RPCS[P.RECORD_RPC]],
                         "the shared counts move with the server's key, never by the member's own functions")

    def test_a_server_without_its_write_key_starts_no_photo(self):
        # The refusal is right: a database counts the photos of every customer, and
        # without the key the server could only ask as the member. Nothing is sent
        # and the money held for the photo is given back.
        ledger = FakeLedger()
        base = self.harness("test_photoreal", "Limits", "test_one_render_at_a_time_per_project", ledger, key="")
        with self.assertRaises(PlanError) as caught:
            base.start()
        self.assertEqual(caught.exception.code, "STORE_UNAVAILABLE")
        self.assertRegex(str(caught.exception), ARABIC)
        self.assertEqual((base.fal.calls, base.store.rows), ([], {}))
        self.assertEqual(ledger.kinds(), ["reserve", "release"])

    def test_an_album_is_held_whole_before_its_first_view(self):
        import acs_photoreal as P
        ledger = FakeLedger()
        base = self.harness("test_photoreal_album_video", "Album",
                            "test_the_first_view_goes_alone_then_five_carry_it_as_a_reference", ledger)
        base.view(0)
        reserve = [c for c in ledger.calls if c[0] == "reserve"]
        self.assertEqual(len(reserve), 1)
        self.assertTrue(reserve[0][1].startswith("album:"))
        self.assertEqual(reserve[0][2:], ("photo", P.ALBUM_SIZE * P.image_price() * 100))
        self.assertEqual(ledger.calls[-1], ("settle", reserve[0][1], None), "the whole album stays booked")

    def test_a_photo_refusal_names_the_place_in_line(self):
        base = self.harness("test_photoreal", "Limits", "test_one_render_at_a_time_per_project",
                            FakeLedger(refuse="photo", position=2))
        with self.assertRaises(PlanError) as caught:
            base.start()
        self.assertEqual(caught.exception.code, "PHOTOREAL_DAILY_CAP_REACHED")
        self.assertIn("أنت رقم 2 في الانتظار", str(caught.exception))
        self.assertEqual(base.fal.calls, [])

    def test_the_ledger_unreachable_or_refusing_sends_nothing_to_fal(self):
        for ledger, code in ((FakeLedger(down=True), SPEND.UNAVAILABLE), (FakeLedger(refuse="photo"), "PHOTOREAL_DAILY_CAP_REACHED"),
                             (FakeLedger(refuse="total"), SPEND.REFUSED)):
            base = self.harness("test_photoreal", "Limits", "test_one_render_at_a_time_per_project", ledger)
            with self.assertRaises(PlanError) as caught:
                base.start()
            self.assertEqual(caught.exception.code, code)
            self.assertRegex(str(caught.exception), ARABIC)
            self.assertEqual((base.fal.calls, base.store.rows), ([], {}), "no call to fal and no render row")
            album = self.harness("test_photoreal_album_video", "Album",
                                 "test_the_first_view_goes_alone_then_five_carry_it_as_a_reference", ledger)
            with self.assertRaises(PlanError):
                album.view(0)
            self.assertEqual(album.fal.calls, [])


class Direct(unittest.TestCase):
    """The direct endpoints (development and test only) book their ceiling too."""

    class Request:
        def __init__(self):
            self.headers, self.client, self.scope = {}, None, {"state": {"authenticated_user_id": ACTOR}}

    def test_guard_reserves_and_fails_closed(self):
        import acs_understand_api as API
        import acs_api_errors as E

        class Allow:
            def check(self, ip, kind):
                return {"allowed": True}
        with patch.object(API, "_LIMITER", Allow()):
            for kind, path in (("gen", "quick"), ("edit", "edit")):
                ledger = FakeLedger()
                SPEND.set_backend(ledger)
                API.guard(self.Request(), kind, path)
                self.assertEqual(ledger.calls[0][2:], (path, SPEND.CEILING_CENTS[path]))
                self.assertEqual(ledger.calls[1][0], "settle")
            for ledger, code in ((FakeLedger(down=True), E.ACS_NOT_CONFIGURED), (FakeLedger(refuse="total"), E.ACS_RATE_LIMITED)):
                SPEND.set_backend(ledger)
                with self.assertRaises(E.AcsApiError) as caught:
                    API.guard(self.Request(), "gen")
                self.assertEqual(caught.exception.code, code)
        SPEND.set_backend(None)


class Counts(unittest.TestCase):
    """The server decides the requests a job may send (the general manager,
    2026-12-15: quick 12, resumes included; edit 3; reading 1); a client may
    only lower them. Money, not the count, stops a job early (AsYouGo)."""

    def test_the_products_counts(self):
        self.assertEqual(SERVICE.generation_command(dict(command(), max_provider_calls=12))["max_provider_calls"], 12)
        self.assertEqual(SERVICE.generation_command(dict(command(), max_provider_calls=3))["max_provider_calls"], 3)
        with self.assertRaises(PlanError) as caught:
            SERVICE.generation_command(dict(command(), max_provider_calls=13))
        self.assertEqual(caught.exception.code, "INVALID_BUDGET")
        edit = {"action": "chat_edit", "job_id": JOB, "expected_head": "plan_head", "notes": [{"text": "كبّر المطبخ"}], "confirmed": True}
        self.assertEqual(SERVICE.chat_command(dict(edit, max_provider_calls=12))["max_provider_calls"], 3)
        self.assertEqual(SERVICE.chat_command(dict(edit, max_provider_calls=3))["max_provider_calls"], 3)
        self.assertEqual(SERVICE.chat_command(dict(edit, max_provider_calls=1))["max_provider_calls"], 1)
        import acs_brief_reader as BRIEF
        reading = {"action": "read_brief", "job_id": JOB, "brief": "فيلا من دورين وأربع غرف نوم ومجلس", "confirmed": True}
        self.assertEqual(BRIEF.read_command(dict(reading, max_provider_calls=1))["max_provider_calls"], 1)
        with self.assertRaises(PlanError):
            BRIEF.read_command(dict(reading, max_provider_calls=2))
        self.assertEqual(H.MAX_PROVIDER_CALLS, 12)

    def test_a_worst_request_fits_its_paths_first_hold(self):
        for path in ("quick", "retry", "edit", "reading"):
            self.assertLessEqual(SPEND.request_worst_cents(path), SPEND.CEILING_CENTS[path], path)

    def test_a_worst_request_is_priced_at_the_dearest_model_it_may_go_to(self):
        # FB-02 round 4 (independent review): a request the fallback answers is
        # counted at the fallback's price when it is dearer, or at the highest
        # listed price when it has none; a fallback not configured is not counted.
        import acs_ai_usage as USAGE
        cheap, dear = (min(USAGE.LIST_PRICES, key=lambda m: USAGE.LIST_PRICES[m]["output"]),
                       max(USAGE.LIST_PRICES, key=lambda m: USAGE.LIST_PRICES[m]["output"]))

        def at(model):
            return USAGE.estimate(model, SPEND.INPUT_ALLOWANCE["quick"], SPEND._output_allowance("quick"))[0] * 100

        drop = ("ACS_LLM_PROVIDER", "ACS_LLM_MODEL", "ACS_LLM_BASE_URL", "ACS_LLM_API_KEY", "ACS_LLM_FALLBACK_PROVIDER",
                "ACS_LLM_FALLBACK_MODEL", "ACS_LLM_FALLBACK_BASE_URL", "ACS_LLM_FALLBACK_API_KEY", "ANTHROPIC_API_KEY")
        primary = {"ACS_LLM_PROVIDER": "anthropic", "ACS_LLM_MODEL": cheap, "ACS_LLM_API_KEY": "sk-ant-synthetic-primary"}
        fallback = {"ACS_LLM_FALLBACK_PROVIDER": "anthropic", "ACS_LLM_FALLBACK_MODEL": dear,
                    "ACS_LLM_FALLBACK_API_KEY": "sk-ant-synthetic-fallback"}
        for env, worst, why in ((primary, at(cheap), "no fallback: the primary's price"),
                                (dict(primary, **fallback), at(dear), "a dearer fallback: its price"),
                                (dict(primary, **dict(fallback, ACS_LLM_FALLBACK_MODEL="unlisted-model")), at(dear),
                                 "a fallback without a list price: the highest listed price"),
                                (dict(primary, **{k: v for k, v in fallback.items() if k != "ACS_LLM_FALLBACK_API_KEY"}),
                                 at(cheap), "a fallback without its key is never used, never counted")):
            with self.subTest(why), patch.dict("os.environ", env):
                for name in drop:
                    if name not in env:
                        os.environ.pop(name, None)
                self.assertAlmostEqual(SPEND.request_worst_cents("quick"), worst, places=6)
        self.assertLess(at(cheap), at(dear))


class Owner(unittest.TestCase):
    def test_owner_and_qa_book_to_their_own_bucket(self):
        with patch.dict(os.environ, {"ACS_DESIGNER_USER_IDS": "*," + ACTOR}):
            self.assertTrue(SPEND.team(ACTOR))
            self.assertFalse(SPEND.team("someone-else"))
            self.assertFalse(SPEND.team("*"))
        with patch.dict(os.environ, {"ACS_DESIGNER_USER_IDS": "*"}):
            self.assertFalse(SPEND.team(ACTOR), "«*» names nobody")

    def test_the_caps_and_their_defaults(self):
        names = [n for n, _ in SPEND.CAP_ENV.values()] + ["ACS_DESIGNER_DAILY_CAP_CENTS", "ACS_PHOTOREAL_DAILY_CAP_USD"]
        with patch.dict(os.environ, {n: "" for n in names}):
            self.assertEqual(SPEND.caps(), {"total": 10000, "quick": 3000, "edit": 1500, "retry": 1000,
                                            "reading": 500, "team": 6000, "designer": 4000, "photo": 1000})
        self.assertEqual(SPEND.CEILING_CENTS, {"quick": 260, "edit": 140, "reading": 20, "retry": 260})

    def test_the_memory_ledger_keeps_the_same_line(self):
        m = SPEND.MemoryBackend()
        cap = dict.fromkeys(SPEND.SCOPES, 10 ** 6)
        cap.update(quick=260)
        a, b, c, d = ("a", "b", "c", "d")
        self.assertTrue(m.reserve("job:1", "quick", False, None, 260, cap, actor=a)["ok"])
        self.assertEqual(m.reserve("job:2", "quick", False, None, 260, cap, actor=b)["position"], 1)
        self.assertEqual(m.reserve("job:3", "quick", False, None, 260, cap, actor=c),
                         {"ok": False, "scope": "queue", "position": 2})
        self.assertTrue(m.reserve("job:4", "edit", False, None, 140, cap, actor=d)["ok"], "another path has no line")
        self.assertTrue(m.reserve("job:5", "quick", True, None, 260, cap, actor=d)["ok"], "the team has its own line")
        m.release("job:1")
        self.assertEqual(m.reserve("job:6", "quick", False, None, 260, cap, actor=c)["scope"], "queue", "no jumping ahead")
        self.assertTrue(m.reserve("job:7", "quick", False, None, 260, cap, actor=b)["ok"], "the first in line starts")
        self.assertEqual(m.reserve("job:8", "quick", False, None, 260, cap, actor=c)["scope"], "quick")
        with patch.object(SPEND.time, "monotonic", lambda: 10 ** 9):
            self.assertEqual(m.reserve("job:9", "quick", False, None, 260, cap, actor=d)["position"], 1,
                             "a place not retried for two minutes lapses")
        self.assertIsNone(m.reserve("job:10", "quick", False, None, 260, cap)["position"], "no member, no place")

    def test_the_owner_page_section(self):
        import acs_admin as ADMIN
        SPEND.MEMORY.reset()
        self.addCleanup(SPEND.MEMORY.reset)
        with patch.dict(os.environ, {"ACS_ENV": "test", "ACS_SPEND_LEDGER_KEY": "", "RENDER": "",
                                     "ACS_DESIGNER_USER_IDS": ""}):
            SPEND.reserve(None, "job:" + JOB, "quick", ACTOR, 1600)
            out = ADMIN.spend_section(None, ACTOR)
        scopes = {s["scope"]: s for s in out["scopes"]}
        self.assertEqual(list(scopes), list(ADMIN.SPEND_SCOPES))
        self.assertEqual((scopes["quick"]["counted_cents"], scopes["quick"]["cap_cents"], scopes["quick"]["percent"],
                          scopes["quick"]["alert"]), (1600.0, 3000, 53, 50))
        self.assertEqual(scopes["total"]["alert"], None)
        self.assertEqual(out["worst_request_cents"], {p: round(SPEND.request_worst_cents(p), 2)
                                                      for p in ("quick", "retry", "edit", "reading")})
        self.assertEqual((out["unwatched"], out["error"] if "error" in out else None), (0, None))
        for s in out["scopes"]:
            self.assertRegex(s["label"], ARABIC)
        self.assertTrue(out["writer"]["memory"])
        self.assertEqual((out["watcher"]["running"], out["watcher"]["at"]), (False, None))
        self.assertIn("لا يعمل مراقب التصاميم", out["watcher"]["message"])

        class Store:
            def __init__(self, digest, migration=SPEND.MIGRATION):
                self.digest, self.migration = digest, migration

            def _request(self, method, path, payload=None):
                return {"ok": True, "day": "2026-12-15", "writer_registered": True, "writer_sha256": self.digest,
                        "counted": {"total": 0}, "rows": [], "alerts": [], "waiting": [], "migration": self.migration}
        import hashlib
        key = "k" * 40
        with patch.dict(os.environ, {"ACS_ENV": "production", "ACS_SPEND_LEDGER_KEY": key, "RENDER": "",
                                     "ACS_AUTH_SUPABASE_URL": ""}):
            mine = ADMIN.spend_section(Store(hashlib.sha256(key.encode()).hexdigest()), ACTOR)
            other = ADMIN.spend_section(Store("0" * 64), ACTOR)
            old = ADMIN.spend_section(Store("0" * 64, migration=None), ACTOR)
            once = ADMIN.spend_section(Store("0" * 64, migration="20261216150000"), ACTOR)
            wait = ADMIN.spend_section(Store("0" * 64, migration="20261216160000"), ACTOR)
        self.assertIsNone(mine["error"])
        self.assertEqual(old["error"]["code"], "SPEND_LEDGER_STEPS_OLD", "a database without 150000 is named")
        self.assertIn("20261216150000_acs_spend_designer_steps.sql", old["error"]["message"])
        self.assertIn("20261216160000_acs_spend_reserve_once.sql", old["error"]["message"])
        self.assertEqual(once["error"]["code"], "SPEND_LEDGER_ONCE_OLD", "a database without 160000 is named")
        self.assertIn("20261216160000_acs_spend_reserve_once.sql", once["error"]["message"])
        self.assertNotIn("20261216150000", once["error"]["message"])
        self.assertIn("20261216170000_acs_spend_design_day_wait.sql", once["error"]["message"])
        self.assertEqual(wait["error"]["code"], "SPEND_LEDGER_WAIT_OLD", "a database without 170000 is named")
        self.assertEqual(wait["error"]["message"].count("supabase/migrations/"), 1)
        self.assertIn("20261216170000_acs_spend_design_day_wait.sql", wait["error"]["message"])
        self.assertIn("ACS_AUTH_SUPABASE_URL", mine["watcher"]["message"], "the watcher names what it lacks")
        self.assertNotIn("sql", mine["writer"])
        self.assertEqual(mine["writer"]["message"], "مفتاح الدفتر مضبوط ومسجّل في قاعدة البيانات.")
        self.assertIn("acs_spend_writer", other["writer"]["sql"])
        self.assertNotIn(key, other["writer"]["sql"], "the key itself is never shown")
        self.assertIn("غير مسجّل", other["writer"]["message"])

    def test_the_memory_ledger_keeps_the_same_rules(self):
        m = SPEND.MemoryBackend()
        cap = dict.fromkeys(SPEND.SCOPES, 10 ** 6)
        cap.update(total=300, quick=260, team=100)
        self.assertTrue(m.reserve("job:a", "quick", False, None, 260, cap)["ok"])
        self.assertEqual(m.reserve("job:b", "quick", False, None, 1, cap)["scope"], "quick")
        self.assertEqual(m.reserve("job:c", "edit", False, None, 41, cap)["scope"], "total")
        self.assertTrue(m.reserve("job:d", "edit", True, None, 100, cap)["ok"], "the team bucket is apart")
        self.assertEqual([a["threshold"] for a in m.reserve("job:e", "edit", False, None, 1, cap)["alerts"]], [])
        m.raise_to("job:a", 300, 0, cap)
        self.assertEqual(m.release("job:a")["state"], "SETTLED", "a reported spend is never released to zero")


# ── a job held as it goes (the general manager, 2026-12-15) ─────────────────
# The provider as the server reaches it in production, with a fake key; the
# container's own endpoint and price settings are dropped so the list price shows.
PROVIDER = {"ACS_LLM_PROVIDER": "anthropic", "ACS_LLM_MODEL": "claude-sonnet-5",
            "ANTHROPIC_API_KEY": "sk-ant-" + "f" * 40, "ACS_UPSTREAM_BACKOFF_S": "0"}
DROP = ("ANTHROPIC_BASE_URL", "ACS_LLM_BASE_URL", "ACS_LLM_API_KEY", "ACS_LLM_FALLBACK_PROVIDER",
        "ACS_LLM_FALLBACK_API_KEY", "ACS_ALLOWED_MODELS", "ACS_PRICE_INPUT_PER_MTOK", "ACS_PRICE_OUTPUT_PER_MTOK")
# One request: 25 000 tokens in and 30 000 out, 0.35 USD at the model's list
# price (2 and 10 USD per million); its worst is 0.368 USD (acs_spend_ledger).
TOKENS, CENTS = (25000, 30000), 35.0


def money_job(requests, pooled=0):
    """A worker's AI requests (runs in its own process): ``requests`` one after
    another, then ``pooled`` from two pool threads (as acs_understand.
    understand_deep), under the quick run's count of 12. Every request that
    reaches the fake provider is told to the parent ({"sent": n}) on the job's
    own channel, in order with the worker's questions."""
    import types
    from concurrent.futures import ThreadPoolExecutor
    import acs_workspace_progress as PROGRESS
    from acs_provider_budget import limited
    state, lock = {"n": 0}, threading.Lock()

    class Usage:
        input_tokens, output_tokens = TOKENS

    class Block:
        type, text = "text", '{"ok": true}'

    class Message:
        content, stop_reason, usage = [Block()], "end_turn", Usage()

    class Stream:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get_final_message(self):
            return Message()

    class Messages:
        def _sent(self):
            with lock:
                state["n"] += 1
                PROGRESS._PROCESS["sink"]({"sent": state["n"]})

        def create(self, **kw):
            self._sent()
            return Message()

        def stream(self, **kw):
            self._sent()
            return Stream()

    class Client:
        def __init__(self, api_key=None, base_url=None, timeout=None, max_retries=None):
            self.messages = Messages()
    module = types.ModuleType("anthropic")
    module.Anthropic, module.__version__ = Client, "0.47.0"
    sys.modules["anthropic"] = module
    import acs_understand as U
    with limited(12):
        for i in range(requests):
            U.call_llm("الطلب %d" % i, stage="single")
        if pooled:
            with ThreadPoolExecutor(max_workers=2) as pool:
                list(pool.map(lambda i: U.call_llm("التفاصيل %d" % i, stage="detail"), range(pooled)))
    return state["n"]


def counting_job(requests):
    """The development executor's worker (a thread of the server): asks before each request."""
    from acs_provider_budget import consume, limited
    with limited(12):
        for _ in range(requests):
            consume()
    return requests


class Store:
    """The job row's writes (PATCH), as _finish sends them."""

    def __init__(self):
        self.patches = []

    def _request(self, method, path, payload=None, **kwargs):
        assert method == "PATCH", (method, path)
        self.patches.append(dict(payload))


class AsYouGo(unittest.TestCase):
    """A quick run held as it goes, run by the production executor: its own
    process (spawn), the real gate (acs_workspace_http._spend_gate) and a fake
    ledger in the server."""

    def run_job(self, ledger, requests, pooled=0):
        import acs_generation_job as JOBS
        SPEND.set_backend(ledger)
        self.addCleanup(SPEND.set_backend, None)
        runner = JOBS.JobRunner(capacity=1, executor="process", start_method="spawn")
        seen, store = [], Store()

        def execute(store_, project_id, actor_id, cmd, *, on_progress=None):
            def watch(event):
                if isinstance(event, dict) and "sent" in event:
                    seen.append(("sent", event["sent"]))
                    return None
                answer = on_progress(event)
                if isinstance(event, dict) and "spend_ask" in event:
                    seen.append(("ask", answer))
                return answer
            # As acs_workspace_service.generate_and_save calls its runner.
            runner.run("test_spend_ledger_wiring:money_job", {"requests": requests, "pooled": pooled},
                       request_id=cmd["job_id"], job_id=cmd["job_id"], on_progress=watch, timeout_s=120)
            return "rev-money"
        H.JOB_HOLDS[JOB] = H._job_hold({"hold": "job:" + JOB, "path": "quick", "held_cents": 260})
        self.addCleanup(H.JOB_HOLDS.pop, JOB, None)
        env = dict(PROVIDER, ACS_ENV=os.environ.get("ACS_ENV") or "test")
        with patch.dict(os.environ, env), patch.object(H.SERVICE, "generate_and_save", execute):
            for key in DROP:
                os.environ.pop(key, None)
            self.worst = SPEND.request_worst_cents("quick")
            asyncio.run(H.WorkspaceMiddleware(None)._finish(store, PROJECT, ACTOR, {"action": "generate", "job_id": JOB}))
        receipt = next(p for p in reversed(store.patches) if "state" in p)
        return seen, receipt

    def test_a_quick_run_of_10_requests_completes_when_money_allows(self):
        ledger = FakeLedger()
        seen, receipt = self.run_job(ledger, 6, pooled=4)
        self.assertEqual((receipt["state"], receipt["revision_id"]), ("SUCCEEDED", "rev-money"))
        self.assertEqual([e for e in seen if e[0] == "sent"][-1], ("sent", 10))
        self.assertEqual([e for e in seen if e[0] == "ask"], [("ask", True)] * 10, "asked before each of the 10")
        self.assertEqual(receipt["progress"]["measure"]["requests"], 10)
        extends = [c for c in ledger.calls if c[0] == "extend"]
        self.assertGreaterEqual(len(extends), 3, "the first hold (2.60 USD) covers 7; the hold grew for the rest")
        for _, hold, spent, need in extends:
            self.assertEqual(hold, "job:" + JOB)
            self.assertGreater(need, 260)
            self.assertGreaterEqual(need, spent + self.worst - 1e-6, "the spend so far and the next request at its worst")
        self.assertGreaterEqual(extends[-1][3], 9 * CENTS + self.worst - 1e-6)
        self.assertEqual(ledger.calls[-1], ("settle", "job:" + JOB, 10 * CENTS), "settled at its real cost")

    def test_a_refused_raise_stops_the_run_before_its_request(self):
        ledger = FakeLedger(grow=False)
        seen, receipt = self.run_job(ledger, 10)
        refused = seen.index(("ask", False))
        self.assertEqual(seen[:refused], [e for i in range(1, 8) for e in (("ask", True), ("sent", i))],
                         "seven requests within the first hold, each asked before it left")
        self.assertEqual([e for e in seen[refused:] if e[0] == "sent"], [], "zero provider calls after the refusal")
        extends = [c for c in ledger.calls if c[0] == "extend"]
        self.assertEqual(extends, [("extend", "job:" + JOB, 7 * CENTS, round(7 * CENTS + self.worst, 4))],
                         "one raise asked, for the eighth request; refused")
        self.assertEqual((receipt["state"], receipt["error_code"], receipt["provider_calls"]),
                         ("FAILED", SPEND.REFUSED, 7))
        measured = receipt["progress"]["measure"]
        self.assertEqual((measured["paid_requests"], measured["cost_usd"]), (7, 7 * CENTS / 100),
                         "the eighth is measured as a call that was never sent: nothing paid")
        self.assertEqual(ledger.calls[-1], ("settle", "job:" + JOB, 7 * CENTS), "the seven are paid for, no more")
        row = dict(receipt, id=JOB, resume_command=command(), checkpoint={"kind": "start"})
        view = H._job_view(row)["job"]
        self.assertTrue(view["can_resume"], "what was done is kept and can be resumed")
        self.assertEqual(view["error_message"], SPEND.stopped_message(SPEND.REFUSED))
        self.assertIn("ما أُنجز محفوظ", view["error_message"])


class Gate(unittest.TestCase):
    """acs_workspace_http._spend_gate, one question at a time."""

    def setUp(self):
        self.ledger = FakeLedger()
        SPEND.set_backend(self.ledger)
        self.addCleanup(SPEND.set_backend, None)
        import acs_ai_usage as USAGE
        self.measure = USAGE.JobMeasure("UNDERSTANDING")
        self.held = H._job_hold({"hold": "job:" + JOB, "path": "quick", "held_cents": 260})
        self.worst = SPEND.request_worst_cents("quick")

    def ask(self):
        return H._spend_gate(None, self.held, self.measure)

    def test_no_hold_holds_no_money(self):
        self.assertTrue(H._spend_gate(None, None, self.measure))
        self.assertEqual(self.ledger.calls, [])

    def test_requests_in_flight_count_at_their_worst(self):
        fit = int(260 // self.worst)
        for _ in range(fit):
            self.assertTrue(self.ask())
        self.assertEqual(self.ledger.calls, [], "within the first hold: no question to the ledger")
        self.assertTrue(self.ask())
        self.assertEqual(self.ledger.calls, [("extend", "job:" + JOB, 0.0, round((fit + 1) * self.worst, 4))])
        self.assertEqual(self.held["held_cents"], round((fit + 1) * self.worst, 4))

    def test_priced_requests_count_at_their_cost_and_unpriced_at_their_worst(self):
        self.held["held_cents"] = 150.0
        for _ in range(3):
            self.assertTrue(self.ask())
        self.measure.usage(usage(0.5)["usage"])
        self.measure.usage(usage(0.5)["usage"])
        self.measure.usage(usage(None)["usage"])
        self.assertTrue(self.ask())
        self.assertEqual(self.ledger.calls, [("extend", "job:" + JOB, 100.0, round(100 + 2 * self.worst, 4))])

    def test_refused_or_unanswered_stops_for_good(self):
        for ledger, stop in ((FakeLedger(grow=False), SPEND.REFUSED), (FakeLedger(down=True), SPEND.UNAVAILABLE)):
            SPEND.set_backend(ledger)
            self.held = H._job_hold({"hold": "job:" + JOB, "path": "quick", "held_cents": 260})
            self.held["granted"] = 7
            self.assertFalse(self.ask())
            self.assertEqual(self.held["stopped"], stop)
            self.assertFalse(self.ask())
            self.assertEqual(len([c for c in ledger.calls if c[0] == "extend"]), 1, "asked once")
            self.assertEqual(self.held["granted"], 7)

    def test_a_hold_closed_meanwhile_stops_as_unchecked(self):
        class Closed(FakeLedger):
            def extend(self, hold, spent, need, cap):
                return {"ok": False, "scope": "hold", "hold": hold, "state": "SETTLED"}
        SPEND.set_backend(Closed())
        self.held["granted"] = 7
        self.assertFalse(self.ask())
        self.assertEqual(self.held["stopped"], SPEND.UNAVAILABLE)

    def test_the_development_executor_asks_too(self):
        import acs_generation_job as JOBS
        import acs_api_errors as E
        runner = JOBS.JobRunner(capacity=1, executor="thread")
        answers = iter([True, True, False])
        asked = []

        def progress(event):
            if isinstance(event, dict) and "spend_ask" in event:
                asked.append(event["spend_ask"]["request"])
                return next(answers)
        with self.assertRaises(Exception) as caught:
            runner.run("test_spend_ledger_wiring:counting_job", {"requests": 5}, on_progress=progress, timeout_s=30)
        self.assertIn(E.ACS_PROVIDER_BUDGET_EXHAUSTED, str(getattr(caught.exception, "code", caught.exception)))
        self.assertEqual(asked, [1, 2, 3], "stopped at the third: nothing asked after the refusal")
        self.assertEqual(runner.run("test_spend_ledger_wiring:counting_job", {"requests": 4}, timeout_s=30), 4,
                         "a caller that holds no money lets it go")

    def test_each_path_says_its_stop_in_arabic(self):
        for code in (SPEND.REFUSED, SPEND.UNAVAILABLE):
            texts = {kind: SPEND.stopped_message(code, kind) for kind in ("job", "edit", "reading")}
            self.assertEqual(len(set(texts.values())), 3)
            for text in texts.values():
                self.assertRegex(text, ARABIC)
                self.assertIn("لم يُرسل", text)
        self.assertIsNone(SPEND.stopped_message("ACS_PROVIDER_BUDGET_EXHAUSTED"))
        self.assertIn(SPEND.REFUSED, H.RESUMABLE_ERRORS)
        self.assertIn(SPEND.UNAVAILABLE, H.RESUMABLE_ERRORS)


class MemoryAsYouGo(unittest.TestCase):
    """The memory backend keeps the migration's rules for a growing hold and an
    unwatched design (the SQL itself: test_spend_ledger_postgres.py)."""

    def test_a_hold_grows_only_within_its_path_and_the_total(self):
        m = SPEND.MemoryBackend()
        cap = dict.fromkeys(SPEND.SCOPES, 10 ** 6)
        cap.update(total=700, quick=500, team=300)
        self.assertTrue(m.reserve("job:a", "quick", False, None, 260, cap)["ok"])
        self.assertEqual(m.extend("job:a", 100, 200, cap)["held_cents"], 260, "never lowered")
        self.assertEqual(m.extend("job:a", 245, 400, cap)["held_cents"], 400)
        self.assertEqual(m.extend("job:a", 400, 501, cap)["scope"], "quick")
        self.assertTrue(m.reserve("job:b", "edit", False, None, 250, cap)["ok"])
        self.assertEqual(m.extend("job:a", 400, 460, cap)["scope"], "total")
        self.assertEqual(m.counted(m._today())["quick"], 400, "a refusal changes nothing")
        self.assertTrue(m.reserve("job:t", "quick", True, None, 260, cap)["ok"])
        self.assertTrue(m.extend("job:t", 0, 300, cap)["ok"], "the team bucket is apart")
        self.assertEqual(m.extend("job:t", 0, 301, cap)["scope"], "team")
        m.settle("job:a", 380, cap)
        self.assertEqual(m.extend("job:a", 380, 420, cap)["scope"], "hold", "a settled hold does not grow")

    def test_an_unwatched_design_counts_at_its_session_budget(self):
        m = SPEND.MemoryBackend()
        cap = dict.fromkeys(SPEND.SCOPES, 10 ** 6)
        cap.update(designer=3000, designer_session=2000)
        clock = [1000.0]
        with patch.object(SPEND.time, "monotonic", lambda: clock[0]):
            day = m._today()
            self.assertTrue(m.reserve("job:d", "designer", False, None, 500, cap)["ok"])
            self.assertEqual(m.counted(day)["designer"], 500)
            clock[0] += SPEND.UNWATCHED_S + 1
            self.assertEqual(m.counted(day)["designer"], 2000, "nobody watched it for ten minutes")
            self.assertEqual(m.reserve("job:e", "designer", False, None, 1500, cap)["scope"], "designer",
                             "a start a watched design would allow is refused")
            m.raise_to("job:d", 640, 300, cap)
            self.assertEqual(m.counted(day)["designer"], 940, "a poll brings it back to its spend and margin")
            self.assertTrue(m.reserve("job:e", "designer", False, None, 1500, cap)["ok"])
            clock[0] += SPEND.UNWATCHED_S + 1
            self.assertEqual(m.settle("job:d", None, cap)["spent_cents"], 2000, "settled unknown at its budget")
            self.assertEqual(m.settle("job:e", None, cap)["spent_cents"], 2000)
        self.assertEqual(SPEND.UNWATCHED_S, 600)

    def test_a_design_start_carries_its_session_budget(self):
        seen = []

        class Watch(FakeLedger):
            def reserve(self, hold, path, is_team, job_id, cents, cap, actor=None):
                seen.append((path, cap.get("designer_session")))
                return FakeLedger.reserve(self, hold, path, is_team, job_id, cents, cap, actor)
        SPEND.set_backend(Watch())
        self.addCleanup(SPEND.set_backend, None)
        with patch.dict(os.environ, {"ACS_DESIGNER_SESSION_BUDGET_CENTS": ""}):
            SPEND.reserve(None, "job:" + JOB, "designer", ACTOR, 500)
            SPEND.reserve(None, "job:" + OLD, "quick", ACTOR, 260)
        # The platform's session budget is the hold itself (round 3): each later
        # step raises both together, never past the design's whole budget.
        self.assertEqual(seen, [("designer", 500), ("quick", None)])

    def test_the_owner_page_counts_each_line(self):
        m = SPEND.MemoryBackend()
        cap = dict.fromkeys(SPEND.SCOPES, 10 ** 6)
        cap.update(quick=260)
        m.reserve("job:1", "quick", False, None, 260, cap, actor="a")
        m.reserve("job:2", "quick", False, None, 260, cap, actor="b")
        m.reserve("job:3", "quick", False, None, 260, cap, actor="b")
        m.reserve("job:4", "quick", False, None, 260, cap, actor="c")
        self.assertEqual(m.status()["waiting"], [{"path": "quick", "bucket": "public", "now": 2, "today": 2}])
        with patch.object(SPEND.time, "monotonic", lambda: 10 ** 9):
            self.assertEqual(m.status()["waiting"], [{"path": "quick", "bucket": "public", "now": 0, "today": 2}],
                             "places not retried for two minutes no longer wait; today's count stays")



class DerivedKey(unittest.TestCase):
    """No ledger key typed anywhere: the server derives it from the provider key it
    already holds, logs only its SHA-256, and an explicit key still wins."""
    PROVIDER = "sk-ant-" + "q" * 40

    def _env(self, **extra):
        env = {k: v for k, v in os.environ.items() if k not in (SPEND.KEY_ENV, SPEND.DERIVED_FROM_ENV)}
        env.update(extra)
        return patch.dict(os.environ, env, clear=True)

    def test_derived_from_the_provider_key_alone(self):
        import hashlib
        import hmac
        with self._env(ANTHROPIC_API_KEY=self.PROVIDER):
            key, source = SPEND.ledger_key()
        self.assertEqual(source, "derived")
        self.assertEqual(key, hmac.new(self.PROVIDER.encode(), b"acs-spend-ledger/1", hashlib.sha256).hexdigest())
        self.assertNotIn(self.PROVIDER, key)
        self.assertTrue(32 <= len(key) <= 256)

    def test_an_explicit_key_wins_and_nothing_gives_nothing(self):
        with self._env(ANTHROPIC_API_KEY=self.PROVIDER, ACS_SPEND_LEDGER_KEY="k" * 40):
            self.assertEqual(SPEND.ledger_key(), ("k" * 40, "env"))
        with self._env():
            self.assertEqual(SPEND.ledger_key(), ("", None))
        with self._env(ANTHROPIC_API_KEY="short"):
            self.assertEqual(SPEND.ledger_key(), ("", None))

    def test_the_derived_key_does_not_turn_off_the_memory_ledger_in_tests(self):
        with self._env(ANTHROPIC_API_KEY=self.PROVIDER, ACS_ENV="test"):
            self.assertTrue(SPEND.memory_backend_in_use())

    def test_production_without_a_typed_key_uses_the_derived_one_and_logs_only_its_hash(self):
        import hashlib
        with self._env(ANTHROPIC_API_KEY=self.PROVIDER, ACS_ENV="production"), \
                patch.object(SPEND.LOG, "info") as info:
            SPEND._KEY_LOGGED.clear()

            class Store:
                def _request(self, *a, **k):
                    return None
            got = SPEND.backend(Store())
            SPEND.backend(Store())
        self.assertIsInstance(got, SPEND.PostgresBackend)
        self.assertEqual(info.call_count, 1, "logged once")
        fields = info.call_args.kwargs
        self.assertEqual(fields["source"], "derived")
        self.assertEqual(len(fields["key_sha256"]), 64)
        self.assertNotIn(self.PROVIDER, repr(info.call_args))
        derived = __import__("hmac").new(self.PROVIDER.encode(), b"acs-spend-ledger/1", hashlib.sha256).hexdigest()
        self.assertEqual(fields["key_sha256"], hashlib.sha256(derived.encode()).hexdigest())
        self.assertNotIn(derived, repr(info.call_args), "the key itself is never logged")


if __name__ == "__main__":
    unittest.main()
