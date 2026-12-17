"""FB-23: the server finishes a design with no page open, and releases stale jobs.

Audit D4-03: a full design was saved only while a signed-in page polled its job.
Audit D4-02: a job a dead process left RUNNING was never released on a timer.
acs_design_finisher now does, every 90 seconds, what the member's poll did.

Offline. The database is a stand-in of the functions of
supabase/migrations/20261217120000_acs_design_finisher.sql, behind the same
PostgREST transport the real store uses (FakeDB below; the SQL itself is held on
real PostgreSQL by test_fb23_finisher_postgres.py). The provider is the
Managed Agents stand-in of designer_fake_api. No network, no key, nothing paid.
"""
import copy
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import tempfile
import threading
import unittest
import urllib.parse
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import httpx  # noqa: E402

import acs_admin as ADMIN  # noqa: E402
import acs_agent_designer as D  # noqa: E402
import acs_design_finisher as FINISHER  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
import acs_spend_ledger as SPEND  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402
from acs_workspace_http import _job_query  # noqa: E402
from designer_fake_api import DesignerAPI  # noqa: E402

ACTOR = "aaaaaaaa-0000-4000-8000-000000000001"
STRANGER = "aaaaaaaa-0000-4000-8000-000000000002"
PROJECT = "bbbbbbbb-0000-4000-8000-000000000001"
OTHER_PROJECT = "bbbbbbbb-0000-4000-8000-000000000002"
JOB = "cccccccc-0000-4000-8000-000000000001"
JOB2 = "cccccccc-0000-4000-8000-000000000002"
SID = "sesn_0000000042"
BASE, PUBLISHABLE, KEY = "https://db.example.test", "sb_publishable_test", "k" * 48
DB_NOW = "2026-12-17T10:00:00.123456+00:00"      # the database's clock, now()
CLIENT_SAID = "1999-01-01T00:00:00+00:00"        # a finish time a client might send
BRIEF = "فيلا دورين وملحق علوي"
FINISHER_RPCS = ("acs_finisher_designs", "acs_finisher_project", "acs_finisher_revisions",
                 "acs_finisher_save", "acs_finisher_job", "acs_finisher_release_stale")


def at(minutes_ago):
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).isoformat()


def refusal(marker, status=400):
    return status, json.dumps({"code": "P0001", "message": marker}).encode()


class Refused(Exception):
    def __init__(self, marker):
        super().__init__(marker)
        self.marker = marker


class FakeDB:
    """The finisher's functions as 20261217120000_acs_design_finisher.sql writes
    them, and the member's job read and PATCH as PostgREST and the jobs table's
    row-level policy answer them (a PATCH writes only a RUNNING row)."""

    def __init__(self, missing=False):
        self.lock = threading.RLock()
        self.missing = missing
        self.projects, self.revisions, self.jobs = {}, {}, {}
        self.calls, self.headers, self.settled, self.ends = [], [], [], []

    # ── fixtures ───────────────────────────────────────────────────────────
    def project(self, project_id, members):
        self.projects[project_id] = {"head": None, "baseline": None, "members": dict(members)}
        self.revisions[project_id] = []

    def job(self, job_id=JOB, project_id=PROJECT, minutes_ago=40, session=SID, **row):
        base = {"id": job_id, "project_id": project_id, "created_by": ACTOR, "expected_head": None,
                "worker_id": None, "state": "RUNNING", "revision_id": None, "error_code": None,
                "created_at": at(minutes_ago), "finished_at": None, "phase": "LAYOUT", "progress": None,
                "checkpoint": dict({"kind": "designer"}, **({"session_id": session} if session else {})),
                "resume_command": {"action": "design", "brief": BRIEF, "confirmed": True, "job_id": job_id},
                "provider_calls": 0}
        base.update(row)
        self.jobs[job_id] = base
        return copy.deepcopy(base)

    # ── the transport ──────────────────────────────────────────────────────
    def transport(self, *, method, url, headers, body, timeout):
        parts = urllib.parse.urlsplit(url)
        assert parts.scheme + "://" + parts.netloc == BASE, url
        with self.lock:
            self.headers.append(dict(headers))
            payload = json.loads(body) if body else None
            if parts.path.startswith("/rest/v1/rpc/"):
                name = parts.path.rsplit("/", 1)[1]
                self.calls.append(name)
                if self.missing and name.startswith("acs_finisher_"):
                    return 404, json.dumps({"code": "PGRST202", "message": "Could not find the function"}).encode()
                if payload.get("p_key") != KEY:
                    return refusal("ACS_SPEND_REFUSED")
                try:
                    answer = getattr(self, name)(payload)
                except Refused as exc:
                    return refusal(exc.marker)
                return 200, json.dumps(answer, ensure_ascii=False).encode()
            return 500, b'{"message":"unexpected"}'

    # ── acs_private.acs_finisher_running_job ───────────────────────────────
    def _running(self, job_id, member=None):
        j = self.jobs.get(job_id)
        if member:                         # the member's own reads: RLS, any state
            if j is None or self.projects[j["project_id"]]["members"].get(member) not in ("owner", "editor"):
                raise Refused("ACS_PROJECT_ACCESS_DENIED")
            return j
        if j is None or j["state"] != "RUNNING" or j["checkpoint"].get("kind") != "designer":
            raise Refused("ACS_FINISHER_JOB_DONE")
        if self.projects[j["project_id"]]["members"].get(j["created_by"]) not in ("owner", "editor"):
            raise Refused("ACS_PROJECT_ACCESS_DENIED")
        return j

    def acs_finisher_designs(self, p):
        rows = [j for j in self.jobs.values() if j["checkpoint"].get("kind") == "designer"
                and (j["state"] == "RUNNING" if p["p_job"] is None else j["id"] == p["p_job"])]
        return {"ok": True, "designs": copy.deepcopy(sorted(rows, key=lambda j: j["created_at"])[:50])}

    def acs_finisher_project(self, p):
        j = self._running(p["p_job"], p.get("p_member"))
        project = self.projects[j["project_id"]]
        actor = p.get("p_member") or j["created_by"]
        revisions = None
        if p["p_after"] is not None:
            revisions = [{"revision_id": d["revision_id"], "number": d["number"], "parent_id": d["parent_id"],
                          "created_by": by, "created_at": d["created_at"], "content_hash": d["content_hash"],
                          "bound_content_hash": d["bound_content_hash"]}
                         for d, by in self.revisions[j["project_id"]] if d["number"] > p["p_after"]][:25]
        return {"id": j["project_id"], "head_revision_id": project["head"], "baseline_revision_id": project["baseline"],
                "memberships": [{"user_id": actor, "role": project["members"].get(actor)}], "revisions": revisions}

    def acs_finisher_revisions(self, p):
        j = self._running(p["p_job"], p.get("p_member"))
        numbers = p["p_numbers"]
        if not numbers or len(numbers) > 25:
            raise Refused("ACS_FINISHER_INVALID")
        return [{"project_id": j["project_id"], "revision_number": d["number"], "revision_json": copy.deepcopy(d),
                 "approval": None} for d, _ in self.revisions[j["project_id"]] if d["number"] in numbers]

    def acs_finisher_save(self, p):
        member = p.get("p_member")
        j = self._running(p["p_job"], member)
        doc, head = p["p_revision"], p["p_expected_head"]
        if not member:                     # acs_save_plan_revision has neither rule
            if not str(doc.get("note") or "").endswith("task:" + j["id"]):
                raise Refused("ACS_FINISHER_NOT_THIS_JOB")
            if head != j["expected_head"]:
                raise Refused("ACS_STALE_REVISION")
        project, rows = self.projects[j["project_id"]], self.revisions[j["project_id"]]
        if project["head"] != head:
            raise Refused("ACS_STALE_REVISION")
        if doc.get("parent_id") != head:
            raise Refused("ACS_INVALID_REVISION_CHAIN")
        previous = 0 if head is None else next(d["number"] for d, _ in rows if d["revision_id"] == head)
        if doc.get("number") != previous + 1:
            raise Refused("ACS_INVALID_REVISION_CHAIN")
        if any(d["revision_id"] == doc["revision_id"] for d, _ in rows):
            raise Refused("ACS_REVISION_EXISTS")
        rows.append((copy.deepcopy(doc), member or j["created_by"]))
        project["head"] = doc["revision_id"]
        return doc

    def acs_finisher_job(self, p):
        try:
            j = self._running(p["p_job"])
        except Refused as exc:
            if exc.marker == "ACS_FINISHER_JOB_DONE":
                return {"ok": True, "updated": 0}
            raise
        patch_ = p["p_patch"]
        if set(patch_) - {"phase", "progress", "checkpoint", "state", "error_code", "revision_id", "finished_at"}:
            raise Refused("ACS_FINISHER_INVALID")
        state = patch_.get("state") or "RUNNING"
        if state not in ("RUNNING", "SUCCEEDED", "FAILED") or \
                ("checkpoint" in patch_ and patch_["checkpoint"].get("kind") != "designer"):
            raise Refused("ACS_FINISHER_INVALID")
        if patch_.get("revision_id") is not None and (state != "SUCCEEDED" or not any(
                d["revision_id"] == patch_["revision_id"] and str(d.get("note") or "").endswith("task:" + j["id"])
                for d, _ in self.revisions[j["project_id"]])):
            raise Refused("ACS_FINISHER_INVALID")
        for k in ("phase", "progress", "checkpoint", "error_code", "revision_id"):
            if k in patch_:
                j[k] = copy.deepcopy(patch_[k])
        j["state"] = state
        if state != "RUNNING":
            j["finished_at"] = DB_NOW      # the database's clock, whatever was sent
            self.settled.append(j["id"])   # acs_spend_settle_job
            self.ends.append((j["id"], "server"))
        return {"ok": True, "updated": 1, "state": state}

    def acs_finisher_release_stale(self, p):
        released = 0
        now = datetime.now(timezone.utc)
        for j in self.jobs.values():
            age = now - datetime.fromisoformat(j["created_at"])
            limit = timedelta(hours=3) if j["checkpoint"].get("kind") == "designer" else timedelta(minutes=35)
            if j["state"] == "RUNNING" and age > limit:
                j.update(state="FAILED", error_code="PROVIDER_OUTCOME_UNKNOWN", finished_at=DB_NOW)
                self.settled.append(j["id"])
                released += 1
        return {"ok": True, "released": released}

    # ── the member's own job read and write (PostgREST, RLS) ───────────────
    def member_job(self, job_id):
        with self.lock:
            return copy.deepcopy(self.jobs.get(job_id))

    def member_patch(self, job_id, payload):
        with self.lock:
            j = self.jobs.get(job_id)
            if j is None or j["state"] != "RUNNING":
                return                     # the policy's USING (state = 'RUNNING'): no row, no error
            j.update(copy.deepcopy(payload))
            if j["state"] != "RUNNING":
                self.ends.append((job_id, "poll"))

    # ── what the tests read ────────────────────────────────────────────────
    def saved(self, project_id=PROJECT):
        return [d for d, _ in self.revisions[project_id]]


def finisher(db):
    return FINISHER.FinisherStore(BASE, PUBLISHABLE, KEY, transport=db.transport)


class MemberStore(FINISHER.FinisherStore):
    """The member's poll, as the workspace's job poll drives it: their own reads
    and save, their PATCH under the table's policy. Not the server's finisher."""

    acs_server = False
    acs_finisher = False

    def __init__(self, db, job):
        super().__init__(BASE, PUBLISHABLE, KEY, job, transport=db.transport)
        self.db = db

    def _call(self, name, payload):
        return super()._call(name, dict(payload, p_member=self._actor_id))

    def _request(self, method, path, payload=None, *, prefer=None):
        if path == _job_query(self._project_id, self._job_id):
            if method == "GET":
                found = self.db.member_job(self._job_id)
                return [] if found is None else [found]
            if method == "PATCH":
                self.db.member_patch(self._job_id, payload)
                return None
        return super()._request(method, path, payload, prefer=prefer)

    def read(self):
        return self.db.member_job(self._job_id)


class PollStore(SQLitePlanStoreAdapter):
    """The poll's stand-in of test_failures_visible: the SQLite revision store,
    plus the job PATCHes advance() sends."""

    def __init__(self, db):
        super().__init__(db)
        self.patches = []

    def _request(self, method, path, payload=None, **kwargs):
        assert method == "PATCH", method
        self.patches.append(payload)


class Finisher(unittest.TestCase):
    def setUp(self):
        for p in (patch.dict(os.environ, {"ACS_ENV": "test"}),
                  patch.object(DW, "_spawn", lambda target: self.spawned.append(target))):
            p.start()
            self.addCleanup(p.stop)
        os.environ.pop(SPEND.KEY_ENV, None)
        os.environ.pop("RENDER", None)
        self.assertTrue(SPEND.memory_backend_in_use(), "the process-local ledger: nothing reaches a real one")
        self.spawned = []
        DW._LAST.clear()
        DW._MISSING.clear()
        self.addCleanup(DW._MIRRORING.clear)
        self.db = FakeDB()
        self.db.project(PROJECT, {ACTOR: "owner"})
        self.api = DesignerAPI()
        self.api.sessions[SID] = {"id": SID, "status": "running", "usage": {},
                                  "metadata": {"acs": D.PRODUCT_TAG, "project": PROJECT, "job": JOB}}
        self.store = finisher(self.db)

    def finish(self):
        """One pass of the finisher, a turn after the last one (its throttle)."""
        DW._LAST.clear()
        return FINISHER.finish_once(self.store, self.api.client())

    # ── 1. saved with no page open ─────────────────────────────────────────
    def test_a_finished_design_is_saved_with_no_page_open(self):
        self.db.job()
        self.assertEqual(self.finish(), {"running": 1}, "the session still works: nothing to save yet")
        self.assertEqual(self.db.jobs[JOB]["state"], "RUNNING")
        self.api.finish(SID)
        self.assertEqual(self.finish(), {"saved": 1})
        job, [doc] = self.db.jobs[JOB], self.db.saved()
        self.assertEqual((job["state"], job["error_code"], job["revision_id"]), ("SUCCEEDED", None, doc["revision_id"]))
        self.assertEqual(self.db.projects[PROJECT]["head"], doc["revision_id"])
        self.assertTrue(doc["note"].endswith("task:" + JOB), "the job's own version")
        self.assertEqual(self.db.revisions[PROJECT][0][1], ACTOR, "saved as the job's creator")
        self.assertEqual(job["checkpoint"]["ended_by"], "server")
        self.assertEqual(self.db.ends, [(JOB, "server")], "ended once")
        self.assertEqual(self.finish(), {}, "nothing left running")
        self.assertEqual(self.db.saved(), [doc])
        # The finisher has no Storage access: the files are copied at the member's
        # next poll or open (acs_workspace_http, ended_by), not here.
        self.assertEqual(self.spawned, [])
        # Its identity: the anon role's publishable key and the ledger key, never a
        # member's token, and only its own functions.
        self.assertTrue(all("Authorization" not in h and h.get("apikey") == PUBLISHABLE for h in self.db.headers))
        self.assertTrue(set(self.db.calls) <= set(FINISHER_RPCS), self.db.calls)

    def test_the_true_finish_time_is_the_databases_clock(self):
        self.db.job(minutes_ago=50)
        self.api.finish(SID)
        self.finish()
        self.assertEqual(self.db.jobs[JOB]["finished_at"], DB_NOW, "now() when the finisher ended it")
        # The member comes back hours later: their poll reads the ended job and
        # writes nothing; the finish time stays the one the server stamped.
        job = self.db.member_job(JOB)
        member = MemberStore(self.db, job)
        DW._LAST.clear()
        out = DW.advance(member, PROJECT, ACTOR, dict(job, state="RUNNING"), self.api.client(), reread=member.read)
        self.assertEqual((out["state"], out["finished_at"]), ("SUCCEEDED", DB_NOW))
        self.assertEqual(self.db.jobs[JOB]["finished_at"], DB_NOW)
        self.assertEqual(len(self.db.saved()), 1)

    def test_the_database_stamps_the_end_whatever_the_finisher_sends(self):
        self.db.job()
        bound = self.store.for_job(self.db.member_job(JOB))
        DW._patch(bound, PROJECT, JOB, {"state": "FAILED", "error_code": "X", "finished_at": CLIENT_SAID,
                                        "checkpoint": {"kind": "designer", "session_id": SID}})
        self.assertEqual(self.db.jobs[JOB]["finished_at"], DB_NOW)
        with self.assertRaises(PlanError) as ended:
            DW._patch(bound, PROJECT, JOB, {"state": "SUCCEEDED"})
        self.assertEqual(ended.exception.code, "FINISHER_JOB_DONE", "a second end writes nothing and says so")
        self.assertEqual(self.db.jobs[JOB]["state"], "FAILED")

    # ── 2. the same review as a poll ───────────────────────────────────────
    def test_the_finishers_version_carries_the_same_review_as_a_polls(self):
        # The member's poll, as before FB-23: SQLite store, the same session.
        with tempfile.TemporaryDirectory() as tmp:
            sqlite = SQLitePlanStore(Path(tmp) / "p.sqlite3")
            sqlite.create_project(PROJECT, owner_id=ACTOR)
            poll = PollStore(sqlite)
            api = DesignerAPI()
            api.sessions[SID] = copy.deepcopy(self.api.sessions[SID])
            api.finish(SID)
            DW._LAST.clear()
            by_poll = DW.advance(poll, PROJECT, ACTOR, self.db.job(), api.client())
            ws = S.workspace(poll, PROJECT, ACTOR)
            poll_rev = ws.get(ws.head)
            poll_doc = {"model": poll_rev.model, "requirements": json.loads(poll_rev.requirements_json),
                        "brief": poll_rev.brief, "note": poll_rev.note}
        self.assertEqual(by_poll["state"], "SUCCEEDED", by_poll.get("error_code"))
        DW._MIRRORING.clear()
        self.spawned.clear()
        # The server's finisher, the same session, no page open.
        self.db.jobs.clear()
        self.db.job()
        self.api.finish(SID)
        self.assertEqual(self.finish(), {"saved": 1})
        [doc] = self.db.saved()
        self.assertEqual({k: doc[k] for k in ("model", "requirements", "brief", "note")}, poll_doc,
                         "the same design, requirements and checks saved")
        by_server = self.db.jobs[JOB]["checkpoint"]
        self.assertIn("review", by_server)
        self.assertEqual(by_server["review"], by_poll["checkpoint"]["review"], "the same review kept with the job")
        self.assertEqual({k: v for k, v in by_server.items() if k != "ended_by"}, by_poll["checkpoint"])
        self.assertEqual(self.db.jobs[JOB]["error_code"], by_poll["error_code"])

    # ── 3. a poll and the finisher end a job once ──────────────────────────
    def test_the_poll_and_the_finisher_at_once_in_one_process(self):
        """The finisher holds the job's lock while the session is read; the poll
        that arrives meanwhile returns the row untouched; its next turn reads the
        ended job and writes nothing."""
        job = self.db.job()
        self.api.finish(SID)
        entered, release = threading.Event(), threading.Event()
        real = self.api.__call__

        def gated(request):
            if request.method == "GET" and request.url.path == "/v1/sessions/" + SID and not entered.is_set():
                entered.set()
                release.wait(10)
            return real(request)

        client = D.Client(key="sk-test", transport=httpx.MockTransport(gated))
        member = MemberStore(self.db, job)
        DW._LAST.clear()
        counts = []
        worker = threading.Thread(target=lambda: counts.append(FINISHER.finish_once(self.store, client)))
        worker.start()
        self.assertTrue(entered.wait(10), "the finisher is reading the session")
        polled = DW.advance(member, PROJECT, ACTOR, job, self.api.client(), now=1e12, reread=member.read)
        self.assertEqual(polled["state"], "RUNNING", "the poll did not advance it: the finisher holds it")
        release.set()
        worker.join(20)
        self.assertEqual(counts, [{"saved": 1}])
        self.assertEqual(len(self.db.saved()), 1)
        self.assertEqual(self.db.ends, [(JOB, "server")])
        again = DW.advance(member, PROJECT, ACTOR, job, self.api.client(), now=2e12, reread=member.read)
        self.assertEqual((again["state"], again["checkpoint"].get("ended_by")), ("SUCCEEDED", "server"))
        self.assertEqual((len(self.db.saved()), self.db.ends), (1, [(JOB, "server")]), "nothing written twice")

    def test_the_poll_first_then_the_finisher_reads_the_ended_job(self):
        job = self.db.job()
        self.api.finish(SID)
        member = MemberStore(self.db, job)
        DW._LAST.clear()
        polled = DW.advance(member, PROJECT, ACTOR, job, self.api.client(), reread=member.read)
        self.assertEqual(polled["state"], "SUCCEEDED", polled.get("error_code"))
        self.assertNotIn("ended_by", self.db.jobs[JOB]["checkpoint"])
        # The finisher had listed the job as running before the poll ended it.
        DW._LAST.clear()
        self.assertEqual(FINISHER.finish_one(self.store.for_job(job), job, self.api.client()), "ended_elsewhere")
        self.assertEqual((len(self.db.saved()), self.db.ends), (1, [(JOB, "poll")]))

    def test_two_processes_past_their_reads_at_once_still_end_it_once(self):
        """A deploy runs two processes for a moment: each has its own lock and
        throttle, and both read the job RUNNING before either ends it. The
        database decides: one version (the second save finds the job's own), one
        end (a job no longer RUNNING is not written)."""
        job = self.db.job()
        self.api.finish(SID)

        class Unremembered(dict):              # each process its own throttle
            def get(self, key, default=None):
                return default

            def __setitem__(self, key, value):
                pass

        gate = threading.Barrier(2, timeout=20)
        hooks = []
        DW.ON_END.append(lambda row, by: hooks.append((row["id"], by)))
        self.addCleanup(DW.ON_END.clear)

        class GatedFinisher(FINISHER.FinisherStore):
            def reread(self):
                row = super().reread()
                gate.wait()
                return row

        server = GatedFinisher(BASE, PUBLISHABLE, KEY, job, transport=self.db.transport)
        member = MemberStore(self.db, job)
        out = {}

        def by_server():
            out["server"] = FINISHER.finish_one(server, job, self.api.client())

        def by_poll():
            row = DW.advance(member, PROJECT, ACTOR, job, self.api.client(),
                             reread=lambda: (member.read(), gate.wait())[0])
            out["poll"] = row["state"]

        with patch.object(DW, "_LAST", Unremembered()), \
                patch.object(DW, "_lock", lambda job_id: threading.Lock()):
            threads = [threading.Thread(target=by_server), threading.Thread(target=by_poll)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(30)
        self.assertEqual(out.get("poll"), "SUCCEEDED")
        self.assertIn(out.get("server"), ("saved", "ended_elsewhere"))
        [doc] = self.db.saved()
        job_now = self.db.jobs[JOB]
        self.assertEqual((job_now["state"], job_now["revision_id"]), ("SUCCEEDED", doc["revision_id"]))
        [(_, by)] = self.db.ends
        self.assertEqual(by, "server" if out["server"] == "saved" else "poll", "the end written is the one counted")
        self.assertEqual([h for h in hooks if h[1] == "server"], [(JOB, "server")] if by == "server" else [],
                         "the finisher reports only an end it wrote (D4-04's hook)")

    # ── 4. a session gone, and stale rows ──────────────────────────────────
    def test_a_session_gone_at_the_provider_is_said_and_not_counted(self):
        self.db.job()
        del self.api.sessions[SID]
        for _ in range(DW.MISSING_POLLS - 1):
            self.assertEqual(self.finish(), {"running": 1}, "one answer that finds no session is not the end")
        self.assertEqual(self.finish(), {"failed": 1})
        job = self.db.jobs[JOB]
        self.assertEqual((job["state"], job["error_code"], job["finished_at"]), ("FAILED", DW.SESSION_GONE, DB_NOW))
        self.assertFalse(DW.counts_as_design(job), "not one of the account's designs")
        text = DW.failure_message(DW.SESSION_GONE)
        self.assertIn("لم يُحتسب عليك", text)
        self.assertIn("وصفك محفوظ", text)
        self.assertEqual(self.db.saved(), [])

    def test_stale_rows_are_released_each_pass_and_no_longer_block(self):
        self.db.project(OTHER_PROJECT, {ACTOR: "owner"})
        self.db.job(JOB, PROJECT, minutes_ago=4 * 60, session=None)          # a design a dead process left
        self.db.job(JOB2, OTHER_PROJECT, minutes_ago=36, session=None,
                    checkpoint={"kind": "chat_edit"})                         # any other job past 35 minutes
        self.assertEqual(self.finish(), {})
        for job_id in (JOB, JOB2):
            job = self.db.jobs[job_id]
            self.assertEqual((job["state"], job["error_code"], job["finished_at"]),
                             ("FAILED", "PROVIDER_OUTCOME_UNKNOWN", DB_NOW))
        self.assertEqual(sorted(self.db.settled), sorted([JOB, JOB2]), "each hold settled at what it counts")
        self.assertFalse([j for j in self.db.jobs.values() if j["state"] == "RUNNING"],
                         "no RUNNING row left: a new job or the project's deletion is no longer refused")
        state = FINISHER.state()
        self.assertEqual((state["released_last"], state["running_last"]), (2, 0))
        self.assertEqual(self.finish(), {})
        self.assertEqual(FINISHER.state()["released_last"], 0)

    def test_a_young_job_is_left_running(self):
        self.db.job(JOB, PROJECT, minutes_ago=40, session=None, checkpoint={"kind": "designer", "start": "x"})
        self.db.project(OTHER_PROJECT, {ACTOR: "owner"})
        self.db.job(JOB2, OTHER_PROJECT, minutes_ago=10, session=None, checkpoint={"kind": "chat_edit"})
        DW._LAST.clear()
        FINISHER.finish_once(self.store, self.api.client())
        self.assertEqual(self.db.jobs[JOB2]["state"], "RUNNING", "a job of 10 minutes is genuinely running")

    def test_a_creator_who_left_the_project_is_not_written_for(self):
        self.db.job()
        self.db.projects[PROJECT]["members"] = {STRANGER: "owner"}
        self.api.finish(SID)
        self.assertEqual(self.finish(), {"error": 1})
        self.assertEqual((self.db.jobs[JOB]["state"], self.db.saved()), ("RUNNING", []))

    # ── 5. the owner's page and /admin/health ──────────────────────────────
    def test_functions_not_installed_are_said_on_the_owners_page(self):
        db = FakeDB(missing=True)
        self.assertIsNone(FINISHER.finish_once(finisher(db), self.api.client()))
        state = FINISHER.state()
        self.assertEqual((state["last_error"], state["release_error"]), ("FINISHER_MISSING", "FINISHER_MISSING"))
        with patch.object(FINISHER, "state", lambda: dict(state, on=True, ready=True, running=True)), \
                patch.object(SPEND, "memory_backend_in_use", lambda: False):
            line = ADMIN.design_finisher()
        self.assertIn(ADMIN.FINISHER_MIGRATION, line["message"])

    def test_the_owners_line_gives_counts_only(self):
        self.db.job()
        self.api.finish(SID)
        self.finish()
        state = FINISHER.state()
        self.assertEqual((state["last_error"], state["every_s"]), (None, FINISHER.FINISH_EVERY_S))
        with patch.object(FINISHER, "state", lambda: dict(state, on=True, ready=True, running=True)), \
                patch.object(SPEND, "memory_backend_in_use", lambda: False):
            line = ADMIN.design_finisher()
        self.assertIn("كل 90 ثانية", line["message"])
        self.assertIn("حرّر", line["message"])
        flat = json.dumps(state) + json.dumps(line, ensure_ascii=False)
        for secret in (JOB, PROJECT, ACTOR, SID, KEY):
            self.assertNotIn(secret, flat, "no job, project, person, session or key")
        with patch.dict(os.environ, {FINISHER.SETTING: "off"}):
            self.assertFalse(FINISHER.enabled())
            self.assertIn("ACS_DESIGN_FINISHER=off", ADMIN.design_finisher()["message"])
            self.assertFalse(FINISHER.start(), "off: no thread")
        self.assertTrue(FINISHER.enabled(), "on unless set to off")
        self.assertIn("بيئة تطوير أو اختبار", ADMIN.design_finisher()["message"])
        self.assertFalse(FINISHER.start(), "a test run never starts it: the process-local ledger")


class PollRoute(unittest.IsolatedAsyncioTestCase):
    """The member's job poll (acs_workspace_http, action «job»): it reads the
    job again under the job's lock, and copies to our Storage the files of a
    design the finisher ended (it has no Storage access itself)."""

    def setUp(self):
        import acs_workspace_http as H
        from test_workspace_job_lifecycle import ACTOR as MEMBER, Allow, JobsTable, authorize
        self.H, self.member, self.table = H, MEMBER, JobsTable()
        self.mirrored, self.advanced = [], []
        for p in (patch.object(H.AUTH, "authorize_asgi", authorize),
                  patch.object(H.SESSION, "authenticated_supabase_plan_store", lambda scope: self.table),
                  patch.object(H.RL, "default_limiter", lambda: Allow()),
                  patch.object(H.DESIGNER, "mirror_later",
                               lambda store, project_id, row, client=None: self.mirrored.append(row["id"])),
                  patch.dict(os.environ, {"ACS_DESIGNER_USER_IDS": MEMBER})):
            p.start()
            self.addCleanup(p.stop)

    def row(self, **fields):
        from test_workspace_job_lifecycle import PROJECT as HERE_PROJECT
        base = {"id": JOB, "project_id": HERE_PROJECT, "created_by": self.member, "state": "RUNNING",
                "error_code": None, "expected_head": None, "created_at": at(20), "finished_at": None,
                "revision_id": None, "provider_calls": 0, "phase": "LAYOUT", "progress": None,
                "checkpoint": {"kind": "designer", "session_id": SID},
                "resume_command": {"action": "design", "brief": BRIEF, "confirmed": True, "job_id": JOB}}
        base.update(fields)
        self.table.rows[JOB] = base
        return base

    async def poll(self):
        from test_workspace_job_lifecycle import call
        status, body = await call(self.H.WorkspaceMiddleware(None), {"action": "job", "job_id": JOB})
        self.assertEqual(status, 200, body)
        return body

    async def test_the_poll_reads_the_job_again_under_its_lock(self):
        self.row()

        def advance(store, project_id, actor_id, row, client=None, now=None, reread=None):
            self.table.rows[JOB].update(state="SUCCEEDED", finished_at=DB_NOW,
                                        checkpoint={"kind": "designer", "session_id": SID, "ended_by": "server"})
            fresh = reread()
            self.advanced.append(fresh["state"])
            return fresh

        with patch.object(self.H.DESIGNER, "advance", advance):
            await self.poll()
        self.assertEqual(self.advanced, ["SUCCEEDED"], "the row as the database holds it under the lock")
        self.assertEqual(self.mirrored, [JOB], "a design the finisher ended: its files copied now")

    async def test_a_design_the_finisher_saved_has_its_files_copied_at_the_poll(self):
        self.row(state="SUCCEEDED", finished_at=DB_NOW, revision_id="rev-1",
                 checkpoint={"kind": "designer", "session_id": SID, "ended_by": "server"})
        await self.poll()
        self.assertEqual(self.mirrored, [JOB])
        self.mirrored.clear()
        self.row(state="SUCCEEDED", finished_at=DB_NOW, revision_id="rev-1",
                 checkpoint={"kind": "designer", "session_id": SID})
        await self.poll()
        self.assertEqual(self.mirrored, [], "a poll's own end copied them when it ended it")


class Settings(unittest.TestCase):
    ROOT = Path(__file__).resolve().parents[2]

    def test_declared_shipped_and_kept_off_the_public_health(self):
        render = (self.ROOT / "render.yaml").read_text(encoding="utf-8")
        self.assertIn("key: " + FINISHER.SETTING, render)
        docker = (self.ROOT / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("acs_design_finisher.py", docker)
        api = (self.ROOT / "acs_understand_api.py").read_text(encoding="utf-8")
        public = api.split("def health():", 1)[1].split("\ndef ", 1)[0]
        detail = api.split("def health_detail():", 1)[1].split("\ndef ", 1)[0]
        self.assertNotIn("FINISHER", public, "the public /health is unchanged")
        self.assertIn('"design_finisher": FINISHER.state()', detail)
        self.assertIn("FINISHER.start()", api)
        runbook = (self.ROOT / "docs" / "RUNBOOK.md").read_text(encoding="utf-8")
        self.assertIn(FINISHER.SETTING, runbook)
        self.assertNotIn("بعد توقف مفاجئ يحرّرها `acs_release_stale_job` بعد 35 دقيقة", runbook,
                         "D4-02: no timer released them; the old line implied one")

    def test_the_finishers_store_refuses_what_is_not_its_own(self):
        store = FINISHER.FinisherStore(BASE, PUBLISHABLE, KEY, transport=FakeDB().transport)
        for call in (lambda: store.create_project(name="x"),
                     lambda: store.save_approval(PROJECT, actor_id=FINISHER.NOBODY, approval={}, expected_head=None),
                     lambda: store._request("GET", "/rest/v1/acs_projects?id=eq." + PROJECT),
                     lambda: store.reread()):
            with self.assertRaises(PlanError):
                call()
        with self.assertRaises(PlanError):
            FINISHER.FinisherStore(BASE, PUBLISHABLE, "short", transport=FakeDB().transport)


if __name__ == "__main__":
    unittest.main(verbosity=2)
