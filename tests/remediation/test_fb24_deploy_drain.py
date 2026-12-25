#!/usr/bin/env python3
"""D4-05 (FB-24): a deploy does not cut jobs.

182 deploys from 1 to 12 December, each a restart of the only server, and each one
cut the quick generations and edits it found (a 20 s grace, then FAILED with
PROVIDER_OUTCOME_UNKNOWN, which can be neither resumed nor told plainly). Render
sends SIGTERM to the old server and SIGKILL maxShutdownDelaySeconds later
(render.yaml: 300 s). The server now drains (acs_workspace_http.release_on_shutdown):

- a job start is refused (503 SERVER_RESTART, retryable, in Arabic) before any row,
  quota, money hold or AI request;
- running jobs end on their own within the grace;
- a job still running then is cut: its worker is stopped and its receipt says
  SERVER_RESTART. With saved stages it is resumed through the same generation and
  the same checks as any job; without them its money hold is released and the page
  says to send it again; an edit so cut is not counted in the day's edits;
- a design is left RUNNING: its session goes on and the next server advances it;
- the app's grace, uvicorn's open-request wait and Render's delay agree.

Synthetic stores, a fake ledger day and test worker targets only: no Supabase, no
AI provider. Some tests start real worker processes (acs_generation_job, spawn) and
one starts uvicorn on a socket file in a temporary folder.
"""
import asyncio
import copy
import inspect
import io
import json
import os
from pathlib import Path
import re
import shlex
import signal
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
os.environ.setdefault("ACS_ENV", "test")

import acs_generation_job as JOBS  # noqa: E402
import acs_plan_http as HTTP  # noqa: E402
import acs_supabase_plan_store as STORE  # noqa: E402
import acs_workspace_http as H  # noqa: E402
from lib_loop_probe import work_here  # noqa: E402
from test_connected_workspace import ACTOR, PROJECT, command, model  # noqa: E402
from test_workspace_job_lifecycle import (JOB, OTHER, Allow, Harness, JobsTable, Workspace,  # noqa: E402
                                          authorize, call)

ARABIC = re.compile(r"[؀-ۿ]")
HOLD = "job:" + JOB
# A quick generation's saved stage: the zone outline, one zone of three placed.
STAGE = {"kind": "outline", "zones": ["z1", "z2", "z3"], "pending": ["z2", "z3"]}


def staged_worker(**_):  # pragma: no cover - runs in a spawned worker process
    """A worker that saved a stage, was let one AI request go, and is still in it
    when the deploy cuts it."""
    from acs_workspace_progress import emit, may_send
    emit("LAYOUT", checkpoint=STAGE, completed=1, total=3, provider_calls=2)
    if not may_send(3):
        return "refused"
    time.sleep(120)
    return "never"


def chat_payload():
    return {"action": "chat_edit", "job_id": JOB, "expected_head": "plan_head",
            "notes": [{"text": "وسّع الغرفة"}], "confirmed": True, "max_provider_calls": 3}


def read_payload():
    return {"action": "read_brief", "job_id": JOB, "brief": "فيلا من دورين على أرض 20 × 30 م",
            "confirmed": True, "max_provider_calls": 1}


def hold(job=JOB):
    return H.SPEND.MEMORY.rows.get("job:" + job)


class Drained(Harness):
    """The workspace route, a jobs table with its RLS, an empty ledger day; the drain off."""

    def setUp(self):
        super().setUp()
        H.reset_drain()
        self.addCleanup(H.reset_drain)
        self.addCleanup(H.RUNNING_RECEIPTS.clear)
        self.log = io.StringIO()
        p = patch.object(H.LOG, "_stream", self.log)
        p.start()
        self.addCleanup(p.stop)

    def events(self, name):
        return [json.loads(line) for line in self.log.getvalue().splitlines()
                if line.strip() and json.loads(line).get("event") == name]

    async def settled(self):
        await asyncio.gather(*list(self.middleware.tasks), return_exceptions=True)


class NewJobsAreRefused(Drained):
    def assert_refused(self, status, body):
        self.assertEqual(status, 503, body)
        error = body["error"]
        self.assertEqual((error["code"], error["retryable"]), ("SERVER_RESTART", True))
        self.assertEqual(error["message"], HTTP.SERVER_RESTART_MESSAGE)
        self.assertRegex(error["message"], ARABIC)
        for said in ("لم يبدأ طلبك", "لم يُرسل أي طلب للذكاء الاصطناعي", "لم يُحتسب عليك شيء", "أرسله مرة أخرى"):
            self.assertIn(said, error["message"])

    async def test_every_job_start_is_refused_before_anything_is_written_counted_or_held(self):
        old = "55555555-5555-4555-8555-555555555555"
        self.table.rows[old] = {"id": old, "project_id": PROJECT, "created_by": ACTOR, "state": "FAILED",
                                "error_code": "SERVER_RESTART", "checkpoint": STAGE, "provider_calls": 2,
                                "resume_command": command(), "input_hash": "0" * 64}
        self.assertTrue(H.begin_drain("sigterm"))
        self.workspace = Workspace("plan_head")
        starts = {"generate": dict(command(), expected_head="plan_head"), "chat_edit": chat_payload(),
                  "read_brief": read_payload(),
                  "resume": {"action": "resume", "job_id": JOB, "resume_job_id": old, "confirmed": True,
                             "max_provider_calls": 3}}
        for action, payload in starts.items():
            with self.subTest(action=action):
                self.assert_refused(*await call(self.middleware, payload))
        self.assertEqual(sorted(self.table.rows), [old], "no job row was written")
        self.assertEqual(self.limiter.calls, [], "no generation or edit was counted")
        self.assertEqual(H.SPEND.MEMORY.rows, {}, "no money was held")
        self.assertEqual((H.ACTIVE_PROJECTS, H.RUNNING_RECEIPTS), ({}, {}))
        refusals = self.events("workspace_refused")
        self.assertEqual({(r["error_code"], r["status"]) for r in refusals}, {("SERVER_RESTART", 503)})

    async def test_a_design_start_is_refused_too(self):
        self.workspace.head = None
        patches = [patch.object(H.DESIGNER, "enabled", lambda a: True),
                   work_here(), patch.object(H.DESIGNER, "design_command", lambda c: c),
                   patch.object(H.DESIGNER, "begin", lambda *a, **k: self.fail("a design session opened"))]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        H.begin_drain("shutdown")
        self.assert_refused(*await call(self.middleware, {"action": "design", "job_id": JOB, "expected_head": None,
                                                           "brief": "فيلا من دورين"}))
        self.assertEqual((self.table.rows, self.limiter.calls, H.SPEND.MEMORY.rows), ({}, [], {}))

    async def test_a_drain_that_begins_during_admission_releases_the_hold_it_took(self):
        # SIGTERM between the first check and the count: the second check refuses it,
        # and the money held for it meanwhile is released (nothing was sent).
        taken, reserve = [], H.SPEND.reserve

        def reserved(*a, **k):
            taken.append(1)
            H.begin_drain("sigterm")
            return reserve(*a, **k)
        with patch.object(H.SPEND, "reserve", reserved):
            self.assert_refused(*await call(self.middleware, command()))
        self.assertEqual(taken, [1])
        self.assertEqual(hold()["state"], "RELEASED")
        self.assertEqual((self.table.rows, self.limiter.calls, H.ACTIVE_PROJECTS), ({}, [], {}))

    async def test_shutdown_during_design_reservation_returns_capacity_and_money(self):
        import acs_openai as OA
        import acs_openai_design as OD
        reserve = H.SPEND.reserve

        def pause(*args, **kwargs):
            held = reserve(*args, **kwargs)
            H.begin_drain("sigterm")
            return held

        slots = threading.BoundedSemaphore(1)
        with patch.dict(os.environ, {"ACS_DESIGNER_USER_IDS": ACTOR}), \
                patch.object(H.SPEND, "reserve", pause), patch.object(H.LIB, "enabled", return_value=False), \
                patch.object(OA, "enabled", return_value=True), patch.object(OD, "_SLOTS", slots), \
                patch.object(OD, "start", return_value={"id": JOB, "state": "RUNNING"}) as start, \
                patch.object(H.DESIGNER, "begin") as fallback:
            self.assert_refused(*await call(self.middleware, dict(action="design", job_id=JOB,
                expected_head=None, brief="فيلا من دورين", confirmed=True)))
        self.assertEqual(hold()["state"], "RELEASED")
        self.assertTrue(slots.acquire(blocking=False))
        self.assertEqual((self.table.rows, self.limiter.calls, H.ACTIVE_PROJECTS), ({}, [], {}))
        start.assert_not_called()
        fallback.assert_not_called()

    async def test_shutdown_during_quota_probe_skips_atomic_job_insert(self):
        def probe(*args, tester_edit=False):
            self.assertFalse(tester_edit)
            H.begin_drain("sigterm")
            return dict(H.RL.DEFAULT_LIMITS)

        with patch.object(H, "_job_limits", probe), patch.object(H.SERVICE, "generate_and_save") as run:
            self.assert_refused(*await call(self.middleware, command()))
        self.assertEqual(hold()["state"], "RELEASED")
        self.assertEqual((self.table.rows, self.limiter.calls, H.ACTIVE_PROJECTS), ({}, [], {}))
        run.assert_not_called()

    async def test_a_running_job_is_still_followed_and_its_start_sent_again_reattaches(self):
        gate = threading.Event()
        self.addCleanup(gate.set)

        def execute(store, project_id, actor_id, cmd, *, on_progress):
            gate.wait(10)
            return "plan_saved"
        with patch.object(H.SERVICE, "generate_and_save", execute):
            self.assertEqual((await call(self.middleware, command()))[0], 202)
            H.begin_drain("sigterm")
            status, body = await call(self.middleware, command())          # the same start, its reply lost
            self.assertEqual((status, body["job"]["id"], body["job"]["state"]), (202, JOB, "RUNNING"))
            self.assertEqual((await self.poll())["state"], "RUNNING")
            self.assert_refused(*await call(self.middleware, dict(command(), job_id=OTHER)))
            gate.set()
            await self.settled()
        self.assertEqual(self.table.rows[JOB]["state"], "SUCCEEDED")
        self.assertEqual(self.limiter.calls, ["gen"], "the job sent again was not counted again")


class RunningJobsDrain(Drained):
    async def test_running_jobs_end_within_the_grace_while_new_ones_are_refused(self):
        gate = threading.Event()
        self.addCleanup(gate.set)

        def execute(store, project_id, actor_id, cmd, *, on_progress):
            on_progress({"phase": "LAYOUT", "provider_calls": 1})
            gate.wait(10)
            return "plan_saved"
        with patch.object(H.SERVICE, "generate_and_save", execute):
            self.assertEqual((await call(self.middleware, command()))[0], 202)
            started = time.monotonic()
            drain = asyncio.create_task(H.release_on_shutdown(self.middleware.tasks, grace=8, release_wait=1))
            await asyncio.sleep(0.1)
            status, body = await call(self.middleware, dict(command(), job_id=OTHER))
            self.assertEqual((status, body["error"]["code"]), (503, "SERVER_RESTART"))
            threading.Timer(0.3, gate.set).start()
            cut = await drain
            elapsed = time.monotonic() - started
        self.assertEqual(cut, 0)
        self.assertLess(elapsed, 5, "the drain ends when the last job does, not at the grace's end")
        row = self.table.rows[JOB]
        self.assertEqual((row["state"], row["revision_id"], row["error_code"]), ("SUCCEEDED", "plan_saved", None))
        self.assertNotIn(OTHER, self.table.rows)
        self.assertEqual(hold()["state"], "RELEASED", "it made no AI request in this test: nothing is counted")
        self.assertEqual([e["by"] for e in self.events("workspace_drain_started")], ["shutdown"])
        [finished] = self.events("workspace_drain_finished")
        self.assertEqual((finished["cut"], finished["marked"], finished["unwritten"]), (0, 0, 0))
        self.assertEqual(self.events("workspace_job_cut_at_shutdown"), [])

    def test_the_grace_counts_from_sigterm(self):
        with patch.object(H.time, "monotonic", lambda: 1000.0):
            H.begin_drain("sigterm")
        self.assertFalse(H.begin_drain("shutdown"), "the drain begins once")
        self.assertEqual(H.DRAIN, {"since": 1000.0, "by": "sigterm"})


class CutWorkers(Drained):
    """Real worker processes, stopped as a deploy stops them."""

    def setUp(self):
        super().setUp()
        self.runner = JOBS.JobRunner(capacity=2, executor=JOBS.EXECUTOR_PROCESS, start_method="spawn")
        self.target, self.kwargs = None, {}

        def execute(store, project_id, actor_id, cmd, *, on_progress):
            return JOBS.default_runner().run(self.target, dict(self.kwargs), job_id=cmd["job_id"],
                                             request_id=cmd["job_id"], on_progress=on_progress, timeout_s=120)
        for p in (patch.object(JOBS, "_DEFAULT", self.runner),
                  patch.object(H.SERVICE, "generate_and_save", execute),
                  patch.object(H.SERVICE, "chat_and_save", execute)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.stop_all)

    def stop_all(self):
        with self.runner._lock:
            jobs = list(self.runner._in_flight.values())
        for job in jobs:
            job.cancel()

    async def until(self, check, seconds=60):
        deadline = time.monotonic() + seconds
        while not check():
            if time.monotonic() > deadline:
                self.fail("timed out waiting for the worker")
            await asyncio.sleep(0.05)

    def worker_alive(self):
        with self.runner._lock:
            jobs = list(self.runner._in_flight.values())
        return any(job._proc is not None and job._proc.is_alive() for job in jobs)

    async def cut(self):
        started = time.monotonic()
        marked = await H.release_on_shutdown(self.middleware.tasks, grace=0.1, release_wait=20)
        self.assertLess(time.monotonic() - started, 15, "a stopped worker ends its job at once")
        self.assertEqual(self.runner.in_flight(), 0, "no worker is left running")
        self.assertEqual(self.events("workspace_worker_failed"), [], "a worker the server stopped is no fault")
        self.assertEqual(self.events("workspace_job_released_at_shutdown"), [], "the job wrote its own receipt")
        return marked

    async def test_a_job_with_saved_stages_is_cut_resumable_and_its_hold_is_kept(self):
        self.target = "test_fb24_deploy_drain:staged_worker"
        self.assertEqual((await call(self.middleware, command()))[0], 202)
        await self.until(lambda: (self.table.rows[JOB].get("checkpoint") == STAGE
                                  and H.JOB_HOLDS.get(JOB, {}).get("granted") == 1))
        self.assertEqual(await self.cut(), 1)
        row = self.table.rows[JOB]
        self.assertEqual((row["state"], row["error_code"], row["checkpoint"], row["provider_calls"]),
                         ("FAILED", "SERVER_RESTART", STAGE, 2))
        self.assertEqual(H.CUT_JOBS[JOB], "receipt")
        [cut] = self.events("workspace_job_cut_at_shutdown")
        self.assertEqual((cut["request_id"], cut["checkpoint"], cut["cause"]),
                         (JOB, True, "GENERATION_WORKER_FAILED"))
        # One AI request was let go and its cost is unknown: the hold is kept, never released.
        self.assertEqual((hold()["state"], hold()["basis"]), ("SETTLED", "reserved"))
        job = await self.poll()
        self.assertTrue(job["can_resume"])
        self.assertEqual(job["error_message"], H.RESTART_RESUME_MESSAGE + H.SERVICE.spent_text(2))
        self.assertIn("استأنف المراحل المحفوظة", job["error_message"])

    async def test_a_job_with_nothing_saved_is_cut_and_its_hold_released(self):
        self.target, self.kwargs = "acs_generation_job:_sleep_forever", {"seconds": 120}
        self.assertEqual((await call(self.middleware, command()))[0], 202)
        await self.until(self.worker_alive)
        self.assertEqual(await self.cut(), 1)
        row = self.table.rows[JOB]
        self.assertEqual((row["state"], row["error_code"]), ("FAILED", "SERVER_RESTART"))
        self.assertEqual(hold()["state"], "RELEASED", "no AI request was sent: nothing is counted against the day")
        job = await self.poll()
        self.assertFalse(job["can_resume"])
        self.assertEqual(job["error_message"], H.RESTART_AGAIN_MESSAGE)
        self.assertIn("أرسل الطلب مرة أخرى بالوصف نفسه", job["error_message"])
        # A page opened later (another device) reads the same from the project's state.
        last = H._last_failed_job(self.table, PROJECT, ACTOR, None)
        self.assertEqual((last["kind"], last["error_code"], last["can_resume"], last["error_message"]),
                         ("generate", "SERVER_RESTART", False, H.RESTART_AGAIN_MESSAGE))

    async def test_a_written_edit_cut_is_sent_again(self):
        self.workspace = Workspace("plan_head")
        self.target, self.kwargs = "acs_generation_job:_sleep_forever", {"seconds": 120}
        status, body = await call(self.middleware, chat_payload())
        self.assertEqual(status, 202, body)
        await self.until(self.worker_alive)
        self.assertEqual(await self.cut(), 1)
        self.assertEqual(self.table.rows[JOB]["error_code"], "SERVER_RESTART")
        job = await self.poll()
        self.assertFalse(job["can_resume"])
        self.assertEqual(job["error_message"], H.SERVICE.CHAT_FAILURES["SERVER_RESTART"] + " نسختك كما هي.")
        self.assertEqual(hold()["state"], "RELEASED")

    def test_a_stopped_job_starts_no_worker_again(self):
        self.assertEqual(JOBS.stop_job(JOB), 0, "nothing was running for it")
        with self.assertRaises(JOBS.JobRejected):
            self.runner.run("acs_generation_job:_echo", {"value": 1}, job_id=JOB)
        self.assertEqual((self.runner.in_flight(), self.runner.stats()["submitted"]), (0, 0))
        self.assertEqual(self.runner.run("acs_generation_job:_echo", {"value": 1}, job_id=OTHER), 1)


class ResumeAfterCut(unittest.IsolatedAsyncioTestCase):
    """The resumed job goes through the same generation and the same admission
    (_admit_generated: checks, review, compare-and-swap) as any other."""

    def setUp(self):
        from acs_plan_store import SQLitePlanStore
        from acs_plan_store_port import SQLitePlanStoreAdapter
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        db = SQLitePlanStore(Path(self.temp.name) / "plans.sqlite3")
        db.create_project(PROJECT, owner_id=ACTOR)
        table = JobsTable()

        class Store(SQLitePlanStoreAdapter):
            def _request(inner, *a, **k):
                return table._request(*a, **k)
        self.store, self.table, self.limiter = Store(db), table, Allow()
        self.generated = model()
        self.runs, self.stopped = [], threading.Event()
        case = self

        class Runner:
            """The worker side: the job the deploy cuts saved a stage and is in its
            next AI request; it ends as a stopped worker does (exit code -15)."""

            def run(inner, target, kwargs, **controls):
                case.runs.append((controls.get("job_id"), copy.deepcopy(kwargs)))
                if controls.get("job_id") == JOB:
                    controls["on_progress"]({"phase": "LAYOUT", "checkpoint": STAGE, "completed": 1, "total": 3,
                                             "provider_calls": 2})
                    case.stopped.wait(30)
                    died = JOBS.JobError("the generation worker died before returning a result "
                                         "(child exit code: -15)", "EOFError")
                    died.exit_code = -15
                    raise died
                return {"building": copy.deepcopy(case.generated), "provider_calls": 1}

            def stop_job(inner, job_id):
                case.stopped.set()
                return 1
        self.middleware = H.WorkspaceMiddleware(None)
        H.SPEND.MEMORY.reset()
        self.addCleanup(H.SPEND.MEMORY.reset)
        H.reset_drain()
        self.addCleanup(H.reset_drain)
        self.addCleanup(H.RUNNING_RECEIPTS.clear)
        runner = Runner()
        for p in (patch.object(H.AUTH, "authorize_asgi", authorize),
                  patch.object(H.SESSION, "authenticated_supabase_plan_store", lambda scope: self.store),
                  patch.object(H.RL, "default_limiter", lambda: self.limiter),
                  patch.object(JOBS, "default_runner", lambda: runner),
                  patch.object(H.LOG, "_stream", io.StringIO())):
            p.start()
            self.addCleanup(p.stop)

    def head(self):
        return H.SERVICE.workspace(self.store, PROJECT, ACTOR).head

    async def started(self, payload):
        status, body = await call(self.middleware, payload)
        self.assertEqual(status, 202, body)
        return body

    async def cut_job(self):
        await self.started(command())
        for _ in range(200):
            if (self.table.rows[JOB].get("checkpoint") or {}).get("kind") == "outline":
                break
            await asyncio.sleep(0.02)
        self.assertEqual(await H.release_on_shutdown(self.middleware.tasks, grace=0.1, release_wait=10), 1)
        row = self.table.rows[JOB]
        self.assertEqual((row["state"], row["error_code"], row["checkpoint"]), ("FAILED", "SERVER_RESTART", STAGE))
        H.reset_drain()                     # the next server: it admits jobs
        return {"action": "resume", "job_id": OTHER, "resume_job_id": JOB, "confirmed": True,
                "max_provider_calls": 3}

    async def test_the_resumed_job_continues_from_the_stage_and_is_saved_through_the_same_checks(self):
        resume = await self.cut_job()
        with patch.object(H.SERVICE, "_admit_generated", wraps=H.SERVICE._admit_generated) as admit:
            await self.started(resume)
            await asyncio.gather(*list(self.middleware.tasks))
        [(job, kwargs)] = [run for run in self.runs if run[0] == OTHER]
        self.assertEqual((kwargs["resume"], kwargs["used_calls"]), (STAGE, 2), "from the saved stage, its calls counted")
        row = self.table.rows[OTHER]
        self.assertEqual((row["state"], row["error_code"]), ("SUCCEEDED", None), row)
        self.assertEqual(self.head(), row["revision_id"])
        [call_args] = admit.call_args_list
        self.assertEqual((call_args.args[3]["job_id"], call_args.args[3]["resume_job_id"]), (OTHER, JOB))
        self.assertEqual(self.limiter.calls, ["gen", "gen"])

    async def test_a_resumed_result_that_fails_the_checks_is_refused_as_a_fresh_one_is(self):
        self.generated = model()
        self.generated["floors"]["ground"]["rooms"][1]["rect"] = [4, 0, 8, 8]     # B overlaps A
        resume = await self.cut_job()
        await self.started(resume)
        await asyncio.gather(*list(self.middleware.tasks))
        resumed = self.table.rows[OTHER]
        await self.started(dict(command(), job_id="66666666-6666-4666-8666-666666666666"))
        await asyncio.gather(*list(self.middleware.tasks))
        fresh = self.table.rows["66666666-6666-4666-8666-666666666666"]
        self.assertEqual((resumed["state"], fresh["state"]), ("FAILED", "FAILED"))
        self.assertTrue(resumed["error_code"] == "INVALID_GEOMETRY" or resumed["error_code"].startswith("PLAN_GEOMETRY_"),
                        resumed["error_code"])
        self.assertEqual(resumed["error_code"], fresh["error_code"])
        self.assertIsNone(self.head(), "neither was saved")


class DesignsGoOn(Drained):
    async def test_a_design_is_left_running_at_shutdown(self):
        self.workspace.head = None
        patches = [patch.object(H.DESIGNER, "enabled", lambda a: True),
                   work_here(), patch.object(H.DESIGNER, "design_command", lambda c: c),
                   patch.object(H.DESIGNER, "plan_options", lambda c: None),
                   patch.object(H.DESIGNER, "unlimited", lambda a: False),
                   patch.object(H.DESIGNER, "designs_counted", lambda *a: 0),
                   patch.object(H.LIB, "enabled", lambda: False),
                   patch.object(H.DESIGNER, "begin", lambda *a, **k: {"kind": "designer", "session_id": "sesn_1"})]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        status, body = await call(self.middleware, {"action": "design", "job_id": JOB, "expected_head": None,
                                                     "brief": "فيلا من دورين"})
        self.assertEqual(status, 202, body)
        before = copy.deepcopy(self.table.rows[JOB])
        self.assertEqual((before["state"], before["checkpoint"]["session_id"]), ("RUNNING", "sesn_1"))
        self.assertNotIn(JOB, H.RUNNING_RECEIPTS, "a design is not this process's to finish")
        self.assertEqual(await H.release_on_shutdown(self.middleware.tasks, grace=0, release_wait=0), 0)
        self.assertEqual(self.table.rows[JOB], before, "left RUNNING, its session and hold untouched")
        self.assertEqual(hold()["state"], "HELD")
        self.assertNotIn(JOB, H.CUT_JOBS)
        self.assertFalse(H._orphaned(self.table.rows[JOB]))


class EditDayCount(unittest.TestCase):
    """An edit or a reading a deploy cut is not counted in the day's 60."""

    class Rows:
        def __init__(self, codes):
            now = time.time()
            self.rows = [{"created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 60 * (n + 1))),
                          "error_code": code} for n, code in enumerate(codes)]
            self.paths = []

        def _request(self, method, path, payload=None, **kwargs):
            self.paths.append(path)
            # PostgREST: or=(error_code.is.null,error_code.neq.X) keeps the rows not X.
            matched = re.search(r"&or=\(error_code\.is\.null,error_code\.neq\.([A-Z_]+)\)&", path)
            rows = [r for r in self.rows if not matched or r["error_code"] != matched.group(1)]
            return sorted(rows, key=lambda r: r["created_at"])[:int(path.rsplit("limit=", 1)[1])]

    def test_a_cut_edit_is_not_counted(self):
        limit = H.edit_day_limit()
        cut = self.Rows([None] * (limit - 1) + ["SERVER_RESTART"])
        self.assertIsNone(H._edit_day_wait(cut, ACTOR))
        self.assertIn("&or=(error_code.is.null,error_code.neq.SERVER_RESTART)&", cut.paths[0])
        self.assertIsNotNone(H._edit_day_wait(self.Rows([None] * (limit - 1) + ["CHAT_EDIT_UNCHANGED"]), ACTOR),
                             "any other ending is counted as before")


class GraceAndPlatform(unittest.TestCase):
    """render.yaml, the Dockerfile and the app say the same seconds."""

    def test_render_waits_the_most_it_allows(self):
        text = (ROOT / "render.yaml").read_text(encoding="utf-8")
        found = re.findall(r"^\s+maxShutdownDelaySeconds:\s*(\d+)\s*$", text, re.M)
        self.assertEqual(found, ["300"])
        # Render: 1 to 300 seconds, and not on a service with a persistent disk.
        self.assertEqual(int(found[0]), H.RENDER_SHUTDOWN_DELAY_S)
        self.assertNotRegex(text, r"(?m)^\s+disk:")

    def test_uvicorn_is_the_first_process_and_waits_http_drain_s(self):
        docker = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        [line] = [line for line in docker.splitlines() if line.startswith("CMD ")]
        argv = json.loads(line[4:])
        self.assertEqual(argv[:2], ["sh", "-c"])
        words = shlex.split(argv[2])
        self.assertEqual(words[:2], ["exec", "uvicorn"], "SIGTERM reaches uvicorn, not a shell in front of it")
        self.assertEqual(words[words.index("--timeout-graceful-shutdown") + 1], str(H.HTTP_DRAIN_S))
        self.assertIn("--no-access-log", words)

    def test_the_drain_ends_before_sigkill(self):
        worst = H.HTTP_DRAIN_S + H.SHUTDOWN_GRACE_S + H.RELEASE_WAIT_S + H.RELEASE_WRITE_S
        self.assertLess(worst, H.RENDER_SHUTDOWN_DELAY_S)
        self.assertGreaterEqual(H.RENDER_SHUTDOWN_DELAY_S - worst, 5, "seconds left for the process to exit")
        self.assertGreaterEqual(H.SHUTDOWN_GRACE_S, 200, "jobs get minutes, not the old 20 s")
        # The last writes: a hold (report and settle) and a receipt, each at the store's timeout.
        store_timeout = inspect.signature(STORE.SupabasePlanStore.__init__).parameters["timeout_s"].default
        self.assertIsInstance(store_timeout, (int, float))
        self.assertGreaterEqual(H.RELEASE_WRITE_S, 3 * store_timeout)
        # A stopped worker is joined twice at most before its job writes its receipt.
        self.assertLessEqual(2 * JOBS.TERMINATE_GRACE_S, H.RELEASE_WAIT_S)

    def test_the_query_before_a_deploy_shows_the_designs_a_deploy_cuts(self):
        """Audit 25-12: it left out every «designer» job «because a deploy does not cut it»,
        while a text design is one request held by this server."""
        import acs_openai_design as OD
        query = re.search(r"```sql\n(.*?)```", (ROOT / "docs" / "RUNBOOK.md").read_text(encoding="utf-8"), re.S).group(1)
        self.assertRegex(query, r"<> 'designer'\s+or checkpoint->>'session_id' like '" + re.escape(OD.SESSION_PREFIX.replace("_", "\\_")) + "%'")

    def test_the_cut_code_is_resumable_from_a_checkpoint_only(self):
        self.assertIn("SERVER_RESTART", H.RESUMABLE_WITH_CHECKPOINT)
        self.assertTrue(H._resumable_failure("SERVER_RESTART", STAGE))
        self.assertFalse(H._resumable_failure("SERVER_RESTART", None))
        self.assertNotIn("PROVIDER_OUTCOME_UNKNOWN", H.RESUMABLE_ERRORS | H.RESUMABLE_WITH_CHECKPOINT)
        self.assertEqual(HTTP._error_status("SERVER_RESTART"), 503)
        self.assertEqual(HTTP.plan_error_message("SERVER_RESTART", "x"), HTTP.SERVER_RESTART_MESSAGE)
        for text in (HTTP.SERVER_RESTART_MESSAGE, H.RESTART_RESUME_MESSAGE, H.RESTART_AGAIN_MESSAGE,
                     H.RESTART_READ_RESUME_MESSAGE, H.RESTART_READ_AGAIN_MESSAGE,
                     H.SERVICE.CHAT_FAILURES["SERVER_RESTART"], H.SERVICE.geometry_failure_message("SERVER_RESTART"),
                     H.BRIEF.failure_message("SERVER_RESTART")):
            self.assertRegex(text, ARABIC)
            self.assertNotRegex(text, r"[A-Za-z]{3,}", text)


class SigtermStartsTheDrain(unittest.TestCase):
    """uvicorn's own SIGTERM handler still runs: the server stops, after the drain began."""

    APP = textwrap.dedent('''
        import asyncio
        import sys
        sys.path.insert(0, {root!r})
        import acs_workspace_http as H

        async def inner(scope, receive, send):
            assert scope["type"] == "lifespan"
            while True:
                message = await receive()
                if message["type"] == "lifespan.startup":
                    print("PROBE loop=%s" % type(asyncio.get_running_loop()).__module__.split(".")[0], flush=True)
                    await send({{"type": "lifespan.startup.complete"}})
                elif message["type"] == "lifespan.shutdown":
                    print("PROBE drain_by=%s" % H.DRAIN["by"], flush=True)
                    await send({{"type": "lifespan.shutdown.complete"}})
                    return

        app = H.WorkspaceMiddleware(inner)
    ''')

    def test_sigterm_to_uvicorn(self):
        # The image runs uvicorn[standard]: uvloop where it installs (Linux), else asyncio.
        loops = ["asyncio"]
        try:
            import uvloop  # noqa: F401
            loops.append("uvloop")
        except ImportError:
            pass
        for loop in loops:
            with self.subTest(loop=loop):
                self.sigterm(loop)

    def sigterm(self, loop):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "drain_probe.py").write_text(self.APP.format(root=str(ROOT)), encoding="utf-8")
            out_path = Path(folder, "out.log")
            env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
            env["ACS_ENV"] = "test"
            with open(out_path, "wb") as out:
                proc = subprocess.Popen(
                    [sys.executable, "-m", "uvicorn", "drain_probe:app", "--app-dir", folder,
                     "--uds", str(Path(folder, "s.sock")), "--lifespan", "on", "--no-access-log", "--loop", loop,
                     "--timeout-graceful-shutdown", "2"],
                    stdout=out, stderr=subprocess.STDOUT, env=env, cwd=folder)
                try:
                    deadline = time.monotonic() + 60
                    while "Application startup complete" not in out_path.read_text(encoding="utf-8", errors="replace"):
                        self.assertIsNone(proc.poll(), out_path.read_text(encoding="utf-8", errors="replace"))
                        self.assertLess(time.monotonic(), deadline, "uvicorn did not start")
                        time.sleep(0.1)
                    proc.send_signal(signal.SIGTERM)
                    code = proc.wait(timeout=60)
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait()
            text = out_path.read_text(encoding="utf-8", errors="replace")
        self.assertEqual(code, 0, text)
        self.assertIn("PROBE loop=%s" % loop, text)
        self.assertIn("workspace_drain_signal_ready", text)
        self.assertIn("PROBE drain_by=sigterm", text, "the drain began at SIGTERM, before the lifespan shutdown")
        started = [json.loads(line) for line in text.splitlines()
                   if line.startswith("{") and '"workspace_drain_started"' in line]
        self.assertEqual([line["by"] for line in started], ["sigterm"])
        self.assertIn("workspace_drain_finished", text)


if __name__ == "__main__":
    unittest.main()
