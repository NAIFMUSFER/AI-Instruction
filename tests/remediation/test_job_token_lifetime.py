"""Launch test 2026-12-02: a workspace job and the token it runs with.

A chat edit started at 03:56:42 with a token signed in about an hour earlier.
The server runs a workspace job with the member's own token (no service key)
and the token ended mid-job: at 04:01:57 the worker was refused
(PROJECT_ACCESS_DENIED), the same ended token could not write the failure, and
the row stayed RUNNING. The page was told INTERRUPTED, «توقف الخادم أثناء
المهمة… يمكنك إرسال الطلب مرة أخرى», and the resend was refused with
GENERATION_IN_PROGRESS for 35 minutes. The server had not restarted.

Here, with synthetic stores only (no identity provider, no Supabase, no model
provider):
  * a start whose token ends before the job could is refused before any row,
    quota or provider call (SESSION_REFRESH_REQUIRED, 401, Arabic);
  * a dead job of this process frees its project at once: its lost receipt is
    written with the next request's token, else acs_release_dead_job marks it,
    and before that function is applied (PostgREST 404, PGRST202) everything is
    as before;
  * the owner reads that the sign-in ended, not that the server stopped.
"""
import asyncio
import base64
import copy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import acs_generation_job as JOBS  # noqa: E402
import acs_plan_http as HTTP  # noqa: E402
import acs_supabase_plan_store as STORE  # noqa: E402
import acs_workspace_http as H  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402
from test_connected_workspace import ACTOR, PROJECT, command  # noqa: E402
from test_workspace_job_lifecycle import JobsTable, Workspace, Allow, authorize  # noqa: E402

JOB = "33333333-3333-4333-8333-333333333333"
RESEND = "44444444-4444-4444-8444-444444444444"
OLD = "55555555-5555-4555-8555-555555555555"
OTHER_WORKER = "00000000-0000-4000-8000-0000000000aa"


ISSUED = iter(range(1, 10 ** 6))


def jwt(exp, iat=None):
    """A token shaped like a Supabase access token (the signature is not read);
    each one its own, as each sign-in or renewal is."""
    def part(value):
        return base64.urlsafe_b64encode(json.dumps(value).encode()).decode().rstrip("=")
    claims = {"sub": ACTOR, "exp": exp, "session_id": next(ISSUED), **({"iat": iat} if iat is not None else {})}
    return part({"alg": "HS256", "typ": "JWT"}) + "." + part(claims) + ".c2lnbmF0dXJl"


def minutes_left(minutes):
    now = int(time.time())
    return jwt(now + int(minutes * 60), now + int(minutes * 60) - 3600)   # a one-hour token


async def call(middleware, payload, token):
    scope = {"type": "http", "path": "/v1/projects/%s/workspace" % PROJECT, "method": "POST",
             "headers": [(b"authorization", b"Bearer " + token.encode())], "state": {}, "client": ("127.0.0.1", 1)}
    events = []

    async def receive():
        return {"type": "http.request", "body": json.dumps(payload).encode(), "more_body": False}

    async def send(message):
        events.append(message)

    await middleware(scope, receive, send)
    return events[0]["status"], json.loads(events[1]["body"])


class Jobs(JobsTable):
    """acs_workspace_jobs as one member's tokens reach it: the one-running index,
    acs_release_stale_job (nothing here is 35 minutes old) and, once applied,
    acs_release_dead_job with the checks of its migration. A request made with an
    ended token is refused as PostgREST refuses it (401 -> PROJECT_ACCESS_DENIED)."""

    def __init__(self, dead_job_function=True):
        super().__init__()
        self.dead_job_function = dead_job_function
        self.ended = set()
        self.calls = []

    def member(self, token):
        table = self

        class Member:
            def _request(inner, method, path, payload=None, **kwargs):
                table.calls.append((method, path.split("?", 1)[0]))
                if token in table.ended:
                    raise PlanError("PROJECT_ACCESS_DENIED", "Authenticated actor lacks project access")
                return table._request(method, path, payload, **kwargs)
        return Member()

    def _request(self, method, path, payload=None, **kwargs):
        if path == "/rest/v1/rpc/acs_release_stale_job":
            return 0
        if path == "/rest/v1/rpc/acs_release_dead_job" and self.dead_job_function:
            freed = 0
            for row in self.rows.values():
                if (row["id"] == payload["p_job"] and row["project_id"] == payload["p_project"]
                        and row["state"] == "RUNNING" and row.get("worker_id") == payload["p_worker"]
                        and (row.get("checkpoint") or {}).get("kind") != "designer"):
                    row.update(state="FAILED", error_code="PROVIDER_OUTCOME_UNKNOWN",
                               finished_at=datetime.now(timezone.utc).isoformat())
                    freed += 1
            return freed
        if method == "POST" and not path.startswith("/rest/v1/rpc/") and any(
                r["project_id"] == payload["project_id"] and r["state"] == "RUNNING" and r["id"] != payload["id"]
                for r in self.rows.values()):
            raise PlanError("GENERATION_IN_PROGRESS", "Another job is already running for this project")
        return super()._request(method, path, payload, **kwargs)


class Base(unittest.IsolatedAsyncioTestCase):
    dead_job_function = True

    def setUp(self):
        self.table = Jobs(self.dead_job_function)
        self.workspace = Workspace("plan_head")
        self.limiter = Allow()
        self.middleware = H.WorkspaceMiddleware(None)
        self.tokens = {}
        # FB-02 round 4: each test starts an empty day in the money ledger (a job id
        # whose hold was released or settled is never admitted again).
        H.SPEND.MEMORY.reset()
        self.addCleanup(H.SPEND.MEMORY.reset)
        for p in (patch.object(H.AUTH, "authorize_asgi", authorize),
                  patch.object(H.SESSION, "authenticated_supabase_plan_store",
                               lambda scope: self.table.member(dict(scope["headers"])[b"authorization"][7:].decode())),
                  patch.object(H.SERVICE, "workspace", lambda *a: self.workspace),
                  patch.object(H.RL, "default_limiter", lambda: self.limiter)):
            p.start()
            self.addCleanup(p.stop)
        for registry in (H.ACTIVE_PROJECTS, H.ACTIVE_JOBS, getattr(H, "UNDELIVERED", {})):
            self.addCleanup(registry.clear)

    def edit(self, job):
        return {"action": "chat_edit", "job_id": job, "expected_head": "plan_head",
                "notes": [{"text": "وسّع المجلس إلى 5 × 6 م"}], "confirmed": True, "max_provider_calls": 3}

    def running(self, job=OLD, *, worker=None, age_s=90, kind=None):
        created = datetime.now(timezone.utc) - timedelta(seconds=age_s)
        self.table.rows[job] = {"id": job, "project_id": PROJECT, "created_by": ACTOR, "state": "RUNNING",
                                "worker_id": worker or H.WORKER_ID, "input_hash": "0" * 64, "phase": "LAYOUT",
                                "provider_calls": 1, "created_at": created.isoformat(),
                                "checkpoint": {"kind": kind} if kind else None,
                                "resume_command": self.edit(job)}

    async def start(self, payload, token, execute=None):
        def unchanged(store, project_id, actor_id, cmd, *, on_progress=None):
            return "plan_edited"
        with patch.object(H.SERVICE, "chat_and_save", execute or unchanged), \
                patch.object(H.SERVICE, "generate_and_save", execute or unchanged):
            status, body = await call(self.middleware, payload, token)
            await asyncio.gather(*list(self.middleware.tasks))
        return status, body

    async def poll(self, job, token):
        status, body = await call(self.middleware, {"action": "job", "job_id": job}, token)
        self.assertEqual(status, 200, body)
        return body["job"]


class AJobNeverStartsWithATokenThatEndsFirst(Base):
    def starts(self):
        self.table.rows[OLD] = {"id": OLD, "project_id": PROJECT, "created_by": ACTOR, "state": "FAILED",
                                "error_code": "PLAN_LAYOUT_INCOMPLETE", "checkpoint": {"kind": "start"},
                                "provider_calls": 1, "resume_command": dict(command(), expected_head="plan_head"),
                                "input_hash": "0" * 64}
        return {"generate": dict(command(), expected_head="plan_head"),
                "chat_edit": self.edit(JOB),
                "read_brief": {"action": "read_brief", "job_id": JOB, "confirmed": True, "max_provider_calls": 1,
                               "brief": "فيلا سكنية على أرض 20 × 30 م من دورين"},
                "resume": {"action": "resume", "job_id": JOB, "resume_job_id": OLD, "confirmed": True,
                           "max_provider_calls": 3}}

    async def test_every_start_with_a_token_ending_before_the_deadline_is_refused_before_anything(self):
        for action, payload in self.starts().items():
            with self.subTest(action=action):
                before = sorted(self.table.rows)
                status, body = await self.start(payload, minutes_left(25))
                self.assertEqual((status, body["error"]["code"]), (401, "SESSION_REFRESH_REQUIRED"), body)
                self.assertIn("جلسة دخولك", body["error"]["message"])
                self.assertIn("لم يُرسل أي طلب", body["error"]["message"])
                self.assertEqual(sorted(self.table.rows), before, "no job row is written")
                self.assertEqual(self.limiter.calls, [], "no quota is counted")
                self.assertEqual((H.ACTIVE_PROJECTS, H.ACTIVE_JOBS), ({}, set()), "nothing is reserved or run")

    async def test_the_same_start_with_a_renewed_token_runs(self):
        for action, payload in self.starts().items():
            with self.subTest(action=action):
                self.table.rows.pop(JOB, None)
                H.SPEND.MEMORY.reset()     # a new start (FB-02 round 4: a used job id is never admitted again)
                status, body = await self.start(payload, minutes_left(59))
                self.assertEqual(status, 202, body)
                self.assertEqual(self.table.rows[JOB]["state"], "SUCCEEDED" if action != "read_brief" else "FAILED")

    def test_the_line_is_the_worker_deadline_and_its_receipt(self):
        need = JOBS.WORKSPACE_JOB_TIMEOUT_S + H.JOB_TOKEN_MARGIN_S
        now = 1_800_000_000

        def scope(token):
            return {"headers": [(b"authorization", b"Bearer " + token.encode())]}
        H._job_token_check(scope(jwt(now + need, now + need - 3600)), now=now)
        for token in (jwt(now + need - 1, now + need - 3601), jwt(now + 60, now - 3540), jwt(now + 60)):
            with self.assertRaises(PlanError) as refused:
                H._job_token_check(scope(token), now=now)
            self.assertEqual(refused.exception.code, "SESSION_REFRESH_REQUIRED")
        self.assertEqual(HTTP._error_status("SESSION_REFRESH_REQUIRED"), 401)
        self.assertGreaterEqual(need, 1800, "the 30-minute worker deadline at least")
        # Nothing to read (the test identity, a malformed token), or tokens that
        # live less than a job (exp - iat): no renewal could help, so admitted.
        for token in ("ci-test-token", "a.b.c", jwt(now + 600, now - 300)):
            H._job_token_check(scope(token), now=now)

    async def test_following_a_started_job_is_never_refused(self):
        status, _ = await self.start(self.edit(JOB), minutes_left(59))
        self.assertEqual(status, 202)
        status, body = await call(self.middleware, self.edit(JOB), minutes_left(2))   # the same start, resent
        self.assertEqual((status, body["job"]["id"]), (202, JOB))
        self.assertEqual((await self.poll(JOB, minutes_left(2)))["state"], "SUCCEEDED")


class TheIncident(Base):
    """The job's token ends mid-job; the page polls and resends with a renewed one."""

    async def ended_mid_job(self):
        first = minutes_left(59)

        def execute(store, project_id, actor_id, cmd, *, on_progress=None):
            on_progress({"phase": "UNDERSTANDING", "provider_calls": 1})
            self.table.ended.add(first)                 # 04:01:57: the token ends
            on_progress({"phase": "REVIEW", "provider_calls": 1})
            return "never"
        status, body = await self.start(self.edit(JOB), first, execute)
        self.assertEqual(status, 202, body)
        row = self.table.rows[JOB]
        # The same ended token could not write the failure: the row still runs.
        self.assertEqual((row["state"], row.get("error_code")), ("RUNNING", None))
        self.assertNotIn(JOB, H.ACTIVE_JOBS)

    async def test_the_receipt_the_ended_token_could_not_write_is_kept_by_this_process(self):
        await self.ended_mid_job()
        kept = H.UNDELIVERED[JOB]
        self.assertEqual((kept["project_id"], kept["payload"]["state"], kept["payload"]["error_code"],
                          kept["payload"]["provider_calls"]), (PROJECT, "FAILED", "PROJECT_ACCESS_DENIED", 1))

    def test_the_kept_receipts_are_bounded(self):
        for n in range(H.UNDELIVERED_MAX + 40):
            H._remember_undelivered(PROJECT, "job-%d" % n, {"state": "FAILED"})
        self.assertEqual(len(H.UNDELIVERED), H.UNDELIVERED_MAX)
        self.assertIn("job-%d" % (H.UNDELIVERED_MAX + 39), H.UNDELIVERED)
        self.assertNotIn("job-0", H.UNDELIVERED, "the oldest go first")

    async def test_the_page_reads_that_the_sign_in_ended_and_the_row_says_so(self):
        await self.ended_mid_job()
        job = await self.poll(JOB, minutes_left(59))
        self.assertEqual((job["state"], job["error_code"]), ("FAILED", "PROJECT_ACCESS_DENIED"))
        self.assertIn("انتهت جلسة دخولك أثناء المهمة", job["error_message"])
        self.assertIn("لم تُحفظ", job["error_message"])
        self.assertIn("إرسال الطلب مرة أخرى", job["error_message"])
        self.assertNotIn("توقف الخادم", job["error_message"])
        self.assertFalse(job["can_resume"])
        row = self.table.rows[JOB]
        self.assertEqual((row["state"], row["error_code"], row["provider_calls"]), ("FAILED", "PROJECT_ACCESS_DENIED", 1))
        self.assertNotIn(JOB, H.UNDELIVERED)
        status, body = await self.start(self.edit(RESEND), minutes_left(59))
        self.assertEqual(status, 202, body)
        self.assertEqual(self.table.rows[RESEND]["state"], "SUCCEEDED", "«أرسل الطلب مرة أخرى» runs at once")

    async def test_a_resend_before_any_poll_is_admitted_at_once(self):
        await self.ended_mid_job()
        status, body = await self.start(self.edit(RESEND), minutes_left(59))
        self.assertEqual(status, 202, body)
        self.assertEqual(self.table.rows[JOB]["error_code"], "PROJECT_ACCESS_DENIED")
        self.assertEqual(self.table.rows[RESEND]["state"], "SUCCEEDED")
        job = await self.poll(JOB, minutes_left(59))
        self.assertIn("انتهت جلسة دخولك", job["error_message"])

    def test_every_kind_of_job_says_the_sign_in_ended(self):
        for original in (self.edit(JOB), command(), {"action": "read_brief", "brief": "x" * 30},
                         {"action": "generate", "source_id": "s"}):
            view = H._job_view({"id": JOB, "state": "FAILED", "error_code": "PROJECT_ACCESS_DENIED",
                                "resume_command": original})["job"]
            self.assertIn("انتهت جلسة دخولك أثناء المهمة", view["error_message"])
            self.assertNotIn("توقف الخادم", view["error_message"])


class ADeadJobOfThisProcess(Base):
    """No receipt was kept (its outcome is unknown): acs_release_dead_job ends it."""

    async def test_a_poll_releases_it_and_the_page_is_told_what_the_row_says(self):
        self.running(age_s=H.OWN_ORPHAN_AFTER_S + 30)
        job = await self.poll(OLD, minutes_left(59))
        self.assertEqual((job["state"], job["error_code"]), ("FAILED", "PROVIDER_OUTCOME_UNKNOWN"))
        self.assertEqual(self.table.rows[OLD]["state"], "FAILED")
        self.assertEqual((await self.poll(OLD, minutes_left(59)))["state"], "FAILED", "the next read says the same")
        status, body = await self.start(self.edit(RESEND), minutes_left(59))
        self.assertEqual(status, 202, body)

    async def test_a_resend_releases_it_at_once(self):
        self.running(age_s=5)
        status, body = await self.start(self.edit(RESEND), minutes_left(59))
        self.assertEqual(status, 202, body)
        self.assertEqual((self.table.rows[OLD]["state"], self.table.rows[OLD]["error_code"]),
                         ("FAILED", "PROVIDER_OUTCOME_UNKNOWN"))
        self.assertEqual(self.table.rows[RESEND]["state"], "SUCCEEDED")

    async def test_a_job_that_may_still_finish_is_never_released(self):
        for label, setup in (("another server's job", lambda: self.running(worker=OTHER_WORKER)),
                             ("a job this process runs", lambda: (self.running(), H.ACTIVE_JOBS.add(OLD))),
                             ("a design", lambda: self.running(kind="designer"))):
            with self.subTest(label):
                H.ACTIVE_JOBS.clear()
                H.SPEND.MEMORY.reset()     # a new start (FB-02 round 4: a used job id is never admitted again)
                setup()
                status, body = await self.start(self.edit(RESEND), minutes_left(59))
                self.assertEqual((status, body["error"]["code"]), (409, "GENERATION_IN_PROGRESS"), label)
                self.assertEqual(self.table.rows[OLD]["state"], "RUNNING", label)
                self.assertNotIn(RESEND, self.table.rows)
        H.ACTIVE_JOBS.clear()


class BeforeTheMigrationIsApplied(Base):
    """PostgREST answers 404 (PGRST202) for acs_release_dead_job: as today."""
    dead_job_function = False

    async def test_an_unknown_outcome_is_interrupted_and_the_project_waits_as_before(self):
        self.running(age_s=H.OWN_ORPHAN_AFTER_S + 30)
        job = await self.poll(OLD, minutes_left(59))
        self.assertEqual((job["state"], job["error_code"]), ("INTERRUPTED", "PROVIDER_OUTCOME_UNKNOWN"))
        self.assertEqual(self.table.rows[OLD]["state"], "RUNNING")
        status, body = await self.start(self.edit(RESEND), minutes_left(59))
        self.assertEqual((status, body["error"]["code"]), (409, "GENERATION_IN_PROGRESS"))
        self.assertIn(("POST", "/rest/v1/rpc/acs_release_dead_job"), self.table.calls)
        self.assertIn(("POST", "/rest/v1/rpc/acs_release_stale_job"), self.table.calls)

    async def test_a_kept_receipt_still_frees_the_project_with_the_existing_grants(self):
        first = minutes_left(59)

        def execute(store, project_id, actor_id, cmd, *, on_progress=None):
            self.table.ended.add(first)
            raise PlanError("PROJECT_ACCESS_DENIED", "Authenticated actor lacks project access")
        await self.start(self.edit(JOB), first, execute)
        self.assertEqual(self.table.rows[JOB]["state"], "RUNNING")
        status, body = await self.start(self.edit(RESEND), minutes_left(59))
        self.assertEqual(status, 202, body)
        self.assertEqual(self.table.rows[JOB]["error_code"], "PROJECT_ACCESS_DENIED")

    def test_the_store_reports_the_missing_function(self):
        missing = {"code": "PGRST202", "details": "Searched for the function public.acs_release_dead_job with "
                   "parameters p_job, p_project, p_worker", "hint": None,
                   "message": "Could not find the function public.acs_release_dead_job(p_job, p_project, p_worker) "
                              "in the schema cache"}
        for status, body in ((404, missing), (404, {}), (400, {"code": "PGRST202", "message": "x"})):
            store = STORE.SupabasePlanStore("https://example.supabase.co", "sb_publishable_x", "token", actor_id=ACTOR,
                                            transport=lambda **kw: (status, json.dumps(body).encode()))
            with self.assertRaises(PlanError) as refused:
                store._request("POST", "/rest/v1/rpc/acs_release_dead_job", {"p_project": PROJECT})
            self.assertEqual(refused.exception.code, "DEAD_JOB_RELEASE_MISSING")
            self.assertIsNone(H._release_unknown(store, PROJECT, {"id": OLD}))
        # Another function's 404 is not mistaken for it.
        store = STORE.SupabasePlanStore("https://example.supabase.co", "sb_publishable_x", "token", actor_id=ACTOR,
                                        transport=lambda **kw: (404, json.dumps(missing).encode()))
        with self.assertRaises(PlanError) as refused:
            store._request("POST", "/rest/v1/rpc/acs_release_stale_job", {"p_project": PROJECT})
        self.assertEqual(refused.exception.code, "STORE_UNAVAILABLE")


if __name__ == "__main__":
    unittest.main(verbosity=2)
