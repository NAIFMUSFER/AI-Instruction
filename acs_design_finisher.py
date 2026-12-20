"""The server's finisher of ACS Designer jobs (FB-23: audit D4-03 and D4-02).

D4-03: a full design was saved only while a signed-in page polled its job (the
only call of acs_designer_workspace.advance was the workspace's job poll). Of
the designs saved before this change the median time from start to save was
1854 s and the slowest 13255 s: the session had ended long before, and the
design waited for its owner to come back. D4-02: a job a dead process left
RUNNING was released only when a new job of its project was inserted, and it
refused the project's and its owner's account deletion meanwhile.

About every FINISH_EVERY_S seconds, with no page open, this process:

  1. releases every project's stale RUNNING rows: a job past 35 minutes, a
     design past 3 hours (or past the end of its wait for the day's limit), as
     FAILED with PROVIDER_OUTCOME_UNKNOWN (DESIGNER_DAY_LIMIT for a design the
     day's limit stopped), its hold settled at what it counts;
  2. reads the running designs from the database and, for each, does what the
     member's poll does: reconcile, then advance (acs_designer_workspace), under
     the same per-job lock and the poll's own throttle, after reading the row
     again under that lock. A finished session's design is admitted, reviewed
     and saved by that same code, so a version the finisher saves carries the
     same review as one a poll saves; it is saved as the job's creator, on the
     head the job started from, and the job's end is stamped with the
     database's clock.

Identity: no member's token and no service key. As the designs watcher, the
anon role (the project's publishable key) with the money ledger's key, calling
only the SECURITY DEFINER functions of 20261217120000_acs_design_finisher.sql
(and the watcher's acs_spend_watch_* for a design's money). Each one-job
function acts on a RUNNING design whose creator is still an owner or editor of
its project, and writes a job only while it is RUNNING, so a poll and the
finisher ending one job (even from two processes during a deploy) end it once.

ACS_DESIGN_FINISHER: on unless set to off (or 0, false, no). It starts only
where the designs watcher can start (acs_spend_ledger.watch_ready). Its state,
counts only, is on the owner's page and GET /admin/health (state()).
"""
from __future__ import annotations

import os
import threading
import time
from datetime import datetime, timezone

import acs_agent_designer as D
import acs_designer_workspace as DW
import acs_spend_ledger as SPEND
from acs_plan_review import PlanError
from acs_plan_store import revision_document, _validate_revision_document
from acs_supabase_plan_store import SupabasePlanStore, _uuid

SETTING = "ACS_DESIGN_FINISHER"
FINISH_EVERY_S = 90.0
FIRST_PASS_S = 30.0               # the first pass after a start, once the app is up
NOBODY = "00000000-0000-0000-0000-000000000000"


def enabled():
    """ACS_DESIGN_FINISHER: on unless it says off (FB-23: on by default)."""
    return os.environ.get(SETTING, "on").strip().lower() not in ("off", "0", "false", "no")


class FinisherStore(SupabasePlanStore):
    """The plan store as the server's finisher: PostgREST as the anon role with
    the ledger key, never a member's token. Unbound, it lists the running
    designs and releases stale rows; bound to one job (for_job), it is that
    job's creator's store for that job's project, as advance() uses a member's."""

    acs_server = True             # acs_spend_ledger: the watcher's functions (WatchBackend)
    acs_finisher = True           # acs_designer_workspace: a job ended by the server
    _EXTRA_ERRORS = {
        "ACS_FINISHER_JOB_DONE": ("FINISHER_JOB_DONE", "لم تعد المهمة تصميمًا جاريًا."),
        "ACS_FINISHER_NOT_THIS_JOB": ("FINISHER_NOT_THIS_JOB", "The version is not this job's"),
        "ACS_FINISHER_INVALID": ("FINISHER_INVALID", "The finisher's write was refused"),
        "ACS_SPEND_REFUSED": ("SPEND_KEY_REFUSED", "The ledger key is not registered"),
    }

    def __init__(self, base, publishable, key, job=None, *, transport=None, timeout_s=8.0):
        actor = job.get("created_by") if isinstance(job, dict) else None
        # The access token is never sent (_headers): the anon role is the apikey's.
        super().__init__(base, publishable, "anon", actor_id=actor if isinstance(actor, str) else NOBODY,
                         timeout_s=timeout_s, transport=transport)
        if not isinstance(key, str) or not 32 <= len(key) <= 256:
            raise PlanError("SPEND_KEY_MISSING", "مفتاح سجل الإنفاق غير مضبوط على الخادم.")
        self._key = key
        self._job_id = self._project_id = None
        if job is not None:
            self._job_id = _uuid(job.get("id"), "job_id")
            self._project_id = _uuid(job.get("project_id"), "project_id")

    def for_job(self, job):
        """This store bound to one running design."""
        return FinisherStore(self._base, self._publishable_key, self._key, job,
                             transport=self._transport, timeout_s=self._timeout_s)

    def _headers(self, *, prefer=None):
        headers = {"apikey": self._publishable_key, "Accept": "application/json",
                   "Content-Type": "application/json", "User-Agent": "acs-design-finisher/1.0"}
        if prefer is not None:
            headers["Prefer"] = prefer
        return headers

    def _call(self, name, payload):
        return super()._request("POST", "/rest/v1/rpc/" + name, dict(payload, p_key=self._key))

    def _bound(self, project_id=None):
        if self._job_id is None:
            raise PlanError("PROJECT_ACCESS_DENIED", "The finisher's store is bound to no job")
        if project_id is not None and _uuid(project_id, "project_id") != self._project_id:
            raise PlanError("PROJECT_ACCESS_DENIED", "The finisher's store is bound to another project")

    def _request(self, method, path, payload=None, *, prefer=None):
        if method == "POST" and path.startswith("/rest/v1/rpc/acs_spend_watch_"):
            return super()._request(method, path, payload, prefer=prefer)      # its payload has the key
        if self._job_id is not None:
            from acs_workspace_http import _job_query
            if path == _job_query(self._project_id, self._job_id):
                if method == "GET":
                    found = self.reread()
                    return [] if found is None else [found]
                if method == "PATCH" and isinstance(payload, dict):
                    answer = self._call("acs_finisher_job", {"p_job": self._job_id, "p_patch": payload})
                    if not isinstance(answer, dict) or answer.get("updated") != 1:
                        # Ended meanwhile, by a poll or another process's finisher:
                        # this write did nothing, and its end is not this one's.
                        raise PlanError("FINISHER_JOB_DONE", "لم تعد المهمة تصميمًا جاريًا.")
                    return None
        raise PlanError("STORE_UNAVAILABLE", "The finisher's store calls its own functions only")

    # ── the unbound store ──────────────────────────────────────────────────
    def designs(self):
        """The running designs, oldest first (at most 50 a pass)."""
        answer = self._call("acs_finisher_designs", {"p_job": None})
        rows = answer.get("designs") if isinstance(answer, dict) else None
        if not isinstance(rows, list):
            raise PlanError("STORE_UNAVAILABLE", "The finisher's list is not a list")
        return [r for r in rows if isinstance(r, dict) and isinstance(r.get("id"), str)
                and isinstance(r.get("project_id"), str) and isinstance(r.get("created_by"), str)
                and isinstance(r.get("checkpoint"), dict)]

    def release_stale(self):
        """Every project's stale RUNNING rows released; how many."""
        answer = self._call("acs_finisher_release_stale", {})
        released = answer.get("released") if isinstance(answer, dict) else None
        if type(released) is not int or released < 0:
            raise PlanError("STORE_UNAVAILABLE", "The finisher's release answered without a count")
        return released

    def prune_trial(self):
        """Only rolling-day accounts have a moving expiration boundary."""
        if DW.limit_scope() == "day":
            result = self._call("acs_finisher_prune_trial", {})
            if not isinstance(result, dict) or result.get("ok") is not True:
                raise PlanError("STORE_UNAVAILABLE", "Trial cleanup was not confirmed")

    # ── the store bound to one job ─────────────────────────────────────────
    def reread(self):
        """The job's row as the database holds it now, or None."""
        self._bound()
        answer = self._call("acs_finisher_designs", {"p_job": self._job_id})
        rows = answer.get("designs") if isinstance(answer, dict) else None
        if not isinstance(rows, list) or len(rows) > 1:
            raise PlanError("STORE_UNAVAILABLE", "The finisher's read is not one job")
        return rows[0] if rows and isinstance(rows[0], dict) else None

    def _project_read(self, project_id, *, after=None):
        self._bound(project_id)
        row = self._call("acs_finisher_project", {"p_job": self._job_id, "p_after": after})
        if not isinstance(row, dict) or row.get("id") != project_id:
            raise PlanError("STORED_PROJECT_TAMPERED", "Invalid project read receipt")
        memberships = row.get("memberships")
        if (not isinstance(memberships, list) or len(memberships) != 1
                or not isinstance(memberships[0], dict) or memberships[0].get("user_id") != self._actor_id
                or memberships[0].get("role") not in {"owner", "editor"}):
            raise PlanError("PROJECT_ACCESS_DENIED", "The job's creator lacks project access")
        return row

    def _revision_rows(self, project_id, numbers):
        self._bound(project_id)
        return self._call("acs_finisher_revisions", {"p_job": self._job_id, "p_numbers": [int(n) for n in numbers]})

    def save_revision(self, project_id, *, actor_id, revision, expected_head):
        self._assert_actor(actor_id)
        self._bound(project_id)
        doc = revision_document(revision)
        result = self._call("acs_finisher_save", {"p_job": self._job_id, "p_expected_head": expected_head,
                                                  "p_revision": doc})
        _validate_revision_document(result)
        if result != doc:
            raise PlanError("STORED_REVISION_TAMPERED", "Supabase write receipt changed the canonical revision")
        return result

    def save_approval(self, project_id, *, actor_id, approval, expected_head):
        raise PlanError("PROJECT_ACCESS_DENIED", "The finisher approves nothing")

    def create_project(self, *, name):
        raise PlanError("PROJECT_ACCESS_DENIED", "The finisher creates nothing")


def server_store():
    """The finisher's unbound store, or None where the designs watcher could not
    run either (acs_spend_ledger.watch_ready: the ledger key, the project's
    https address and its publishable key, and no process-local ledger)."""
    if not SPEND.watch_ready():
        return None
    base = SPEND.server_store()
    try:
        return FinisherStore(base.base, base.publishable, SPEND.ledger_key()[0])
    except PlanError:
        return None


# ── one pass ─────────────────────────────────────────────────────────────────
_STATE = {"started_at": None, "last_run_at": None, "last_error": None, "release_error": None,
          "last_counts": {}, "running_last": None, "released_last": None,
          "saved": 0, "failed": 0, "released": 0}
_STATE_LOCK = threading.Lock()
_THREAD = None


def _code(exc):
    return str(getattr(exc, "code", "") or type(exc).__name__)[:80]


def finish_one(store, row, client=None):
    """What the finisher did for one running design (a word for its counts)."""
    project_id, actor_id = row["project_id"], row["created_by"]
    try:
        row = DW.reconcile(store, project_id, row, client)
        if row.get("state") != "RUNNING":
            return "failed"                          # its start never opened a session
        if not row["checkpoint"].get("session_id"):
            return "starting"
        read = {}

        def reread():
            read["row"] = store.reread()
            return read["row"]

        out = DW.advance(store, project_id, actor_id, row, client, reread=reread)
    except PlanError as exc:
        if exc.code == "FINISHER_JOB_DONE":
            return "ended_elsewhere"                 # its end was written by another, not this pass
        raise
    if out.get("state") == "RUNNING":
        return "running"
    if out is read.get("row") or (out.get("checkpoint") or {}).get("ended_by") != "server":
        return "ended_elsewhere"                     # a poll (or another process) ended it first
    return "saved" if out.get("state") == "SUCCEEDED" else "failed"


def finish_once(store=None, client=None):
    """One pass of the finisher; returns its counts by outcome, or None when the
    database could not list the running designs."""
    store = server_store() if store is None else store
    moment = datetime.now(timezone.utc).isoformat()
    if store is None:
        with _STATE_LOCK:
            _STATE.update(last_run_at=moment, last_error="NOT_CONFIGURED")
        return None
    released, release_error = None, None
    try:
        released = store.release_stale()
    except Exception as exc:                                    # noqa: BLE001 — the designs go on
        release_error = _code(exc)
        DW._warn("design_finisher_release_failed", error_code=release_error)
    if isinstance(store, FinisherStore):
        try:
            store.prune_trial()
        except Exception as exc:                                # never block the delivery loop
            DW._warn("design_trial_cleanup_failed", error_code=_code(exc))
    try:
        rows = store.designs()
        if rows and client is None:
            client = D.Client()
    except Exception as exc:                                    # noqa: BLE001 — told on the owner's page
        code = _code(exc)
        with _STATE_LOCK:
            _STATE.update(last_run_at=moment, last_error=code, release_error=release_error,
                          released_last=released,
                          released=_STATE["released"] + (released or 0))
        DW._warn("design_finisher_failed", error_code=code)
        return None
    counts = {}
    for row in rows:
        try:
            outcome = finish_one(store.for_job(row), row, client)
        except Exception as exc:                                # noqa: BLE001 — the next design goes on
            outcome = "error"
            DW._warn("design_finisher_item_failed", request_id=row.get("id"), error_code=_code(exc))
        counts[outcome] = counts.get(outcome, 0) + 1
    with _STATE_LOCK:
        _STATE.update(last_run_at=moment, last_error=None, release_error=release_error,
                      last_counts=dict(counts), running_last=len(rows), released_last=released,
                      saved=_STATE["saved"] + counts.get("saved", 0),
                      failed=_STATE["failed"] + counts.get("failed", 0),
                      released=_STATE["released"] + (released or 0))
    if counts or released:
        DW._note("design_finisher", n_released=released or 0, **{"n_" + k: v for k, v in sorted(counts.items())})
    return counts


def start(every_s=FINISH_EVERY_S, first_s=FIRST_PASS_S):
    """The finisher's thread, once per process; False when it is not started
    (ACS_DESIGN_FINISHER off, or the watcher's identity not available here)."""
    global _THREAD
    if not enabled() or not SPEND.watch_ready():
        return False
    with _STATE_LOCK:
        if _THREAD is not None and _THREAD.is_alive():
            return True

        def loop():
            time.sleep(min(first_s, every_s))
            while True:
                try:
                    finish_once()
                except Exception as exc:                        # noqa: BLE001 — never ends the thread
                    DW._warn("design_finisher_failed", error_code=type(exc).__name__)
                time.sleep(every_s)

        _THREAD = threading.Thread(target=loop, name="acs-design-finisher", daemon=True)
        _THREAD.start()
        _STATE["started_at"] = datetime.now(timezone.utc).isoformat()
    return True


def state():
    """What the finisher did in this process, counts only (no job, project or
    person), for the owner's page and GET /admin/health."""
    with _STATE_LOCK:
        out = dict(_STATE, last_counts=dict(_STATE["last_counts"]))
    out["on"] = enabled()
    out["ready"] = SPEND.watch_ready()
    out["running"] = _THREAD is not None and _THREAD.is_alive()
    out["every_s"] = FINISH_EVERY_S
    return out
