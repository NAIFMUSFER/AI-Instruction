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
  * the server decides the request counts: a client's number may only lower
    them, and each maximum fits its ceiling at list prices;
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
    """The database's answers, or none at all (``down``)."""

    def __init__(self, refuse=None, down=False, position=None):
        self.calls, self.refuse, self.down, self.position = [], refuse, down, position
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
        self.assertEqual(self.executed[-1]["max_provider_calls"], 2, "the server's maximum, not the page's 3")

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
        self.assertEqual(self.executed[-1]["max_provider_calls"], 3 + SPEND.max_requests("retry"),
                         "the 3 used and at most the retry maximum more, not the 12 asked")

    async def test_a_direct_resume_cannot_raise_its_count(self):
        self.table.rows[OLD] = {"id": OLD, "project_id": PROJECT, "created_by": ACTOR, "state": "FAILED",
                                "error_code": "ACS_PROVIDER_BUDGET_EXHAUSTED", "provider_calls": 2,
                                "checkpoint": {"kind": "start"}, "resume_command": dict(command(), job_id=OLD),
                                "created_at": "2026-12-15T10:00:00+00:00"}
        await self.run_job(dict(command(), resume_job_id=OLD, max_provider_calls=12))
        self.assertEqual(self.executed[-1]["max_provider_calls"], 2 + SPEND.max_requests("retry"))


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
            released = await H.release_on_shutdown(self.middleware.tasks, grace=0)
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

    def harness(self, module, case, test, ledger):
        import importlib
        T = importlib.import_module(module)
        SPEND.set_backend(ledger)
        self.addCleanup(SPEND.set_backend, None)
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
    """The server decides the requests a job may send; a client may only lower them."""

    def test_each_maximum_fits_its_ceiling_at_list_prices(self):
        for path in ("quick", "retry", "edit", "reading"):
            top, worst = SPEND.max_requests(path), SPEND.request_worst_cents(path)
            self.assertLessEqual(top * worst, SPEND.CEILING_CENTS[path] + 1e-6, path)
            self.assertTrue(top == SPEND.HARD_MAX_REQUESTS or (top + 1) * worst > SPEND.CEILING_CENTS[path], path)
        self.assertEqual({p: SPEND.max_requests(p) for p in ("quick", "edit", "reading")},
                         {"quick": 7, "edit": 2, "reading": 1})

    def test_a_dearer_model_or_a_larger_output_lowers_the_maximum(self):
        dearest = max(SPEND.USAGE.LIST_PRICES, key=lambda m: SPEND.USAGE.LIST_PRICES[m]["output"])
        with patch.dict(os.environ, {"ACS_LLM_MODEL": dearest}):
            self.assertLess(SPEND.max_requests("quick"), 7)
        with patch.dict(os.environ, {"ACS_LLM_MODEL": "some-unlisted-model"}):
            self.assertLess(SPEND.max_requests("quick"), 7, "an unlisted model is priced at the dearest list price")

    def test_a_client_number_only_lowers(self):
        quick = SERVICE.generation_command(dict(command(), max_provider_calls=12))
        self.assertEqual(quick["max_provider_calls"], SPEND.max_requests("quick"))
        self.assertEqual(SERVICE.generation_command(dict(command(), max_provider_calls=3))["max_provider_calls"], 3)
        edit = {"action": "chat_edit", "job_id": JOB, "expected_head": "plan_head", "notes": [{"text": "كبّر المطبخ"}], "confirmed": True}
        self.assertEqual(SERVICE.chat_command(dict(edit, max_provider_calls=12))["max_provider_calls"], 2)
        self.assertEqual(SERVICE.chat_command(dict(edit, max_provider_calls=1))["max_provider_calls"], 1)
        self.assertEqual(SPEND.clamp_requests("retry", 12), SPEND.max_requests("retry"))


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
                             "a place not retried for ten minutes lapses")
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
        self.assertEqual(out["max_requests"], {"quick": 7, "retry": 7, "edit": 2, "reading": 1})
        for s in out["scopes"]:
            self.assertRegex(s["label"], ARABIC)
        self.assertTrue(out["writer"]["memory"])

        class Store:
            def __init__(self, digest):
                self.digest = digest

            def _request(self, method, path, payload=None):
                return {"ok": True, "day": "2026-12-15", "writer_registered": True, "writer_sha256": self.digest,
                        "counted": {"total": 0}, "rows": [], "alerts": []}
        import hashlib
        key = "k" * 40
        with patch.dict(os.environ, {"ACS_ENV": "production", "ACS_SPEND_LEDGER_KEY": key, "RENDER": ""}):
            mine = ADMIN.spend_section(Store(hashlib.sha256(key.encode()).hexdigest()), ACTOR)
            other = ADMIN.spend_section(Store("0" * 64), ACTOR)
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


if __name__ == "__main__":
    unittest.main()
