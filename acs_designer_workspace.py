"""The ACS Designer in the signed-in workspace (beta).

A project owner starts a design from a brief; the run lives in a Claude
Managed Agents session (acs_agent_designer), not in this process. The job row
(acs_workspace_jobs) records the session in its checkpoint, and every poll of
that job, made with the owner's own fresh session, advances it:

  running  -> the job stays RUNNING with a progress phase;
  finished -> building.json is read from the session, normalised for the
              review's explicit forms, admitted on the head the owner started
              from and saved as a normal revision (note "... task:<job_id>"),
              so the existing 2D review, approval and 3D viewer serve it; the
              agent's PDF, DXF, model, renders and report stay downloadable;
  failed   -> the job fails with a fixed code.

Nothing runs between polls, so a deploy or a restart loses nothing and no
long-lived worker holds the owner's token. Access is limited to the accounts
in ACS_DESIGNER_USER_IDS until billing is connected, and all workspace
sessions together may commit at most ACS_DESIGNER_DAILY_CAP_CENTS in 24 hours.
"""
from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime, timedelta, timezone

import acs_agent_designer as D
from acs_plan_review import PlanError

KIND = "designer"
NOTE = "تصميم ACS Designer · "
DAILY_CAP_CENTS = 4000            # USD 40 per rolling 24 hours, all workspace sessions together
SESSION_BUDGET_CENTS = 1000       # USD 10: the most one project may spend
BUILDING_MAX_BYTES = 900_000      # the review's canonical model limit
# A detailed model is large: the live warehouse (2026-11-28) wrote a 14.8 MB
# model.glb, every pallet load modelled. The pilot's were under 0.5 MB.
FILE_MAX_BYTES = 40 * 1024 * 1024
POLL_EVERY_S = 15.0

_ERRORS = {
    "DESIGNER_NOT_ENABLED": "التصميم الكامل بالذكاء متاح حاليًا لحسابات التجربة فقط.",
    "DESIGNER_DAILY_CAP_REACHED": "اكتملت تصاميم اليوم المتاحة في الفترة التجريبية المجانية. حاول غدًا؛ وصفك محفوظ.",
    "DESIGNER_ACCOUNT_DAILY_LIMIT": "لكل حساب تصميمان كاملان يوميًا في الفترة التجريبية المجانية. يمكنك التصميم من جديد بعد ٢٤ ساعة من أقدم تصميميك.",
    "DESIGNER_IN_PROGRESS": "يوجد تصميم جارٍ لهذا المشروع. تابعه حتى ينتهي.",
    "DESIGNER_FAILED": "لم يكتمل التصميم. لم تُحفظ نسخة جديدة؛ يمكنك المحاولة مرة أخرى.",
    "DESIGNER_BUDGET_REACHED": "بلغ المصمم حد تكلفة الجلسة قبل أن يكتب ملف المبنى، فلم تُحفظ نسخة جديدة. "
                               "جرّب وصفًا أقصر أو قسّم المشروع إلى مراحل.",
    "DESIGNER_OUTPUT_MISSING": "انتهى التصميم دون ملف المبنى. لم تُحفظ نسخة.",
    "DESIGNER_OUTPUT_INVALID": "ملف المبنى الناتج غير صالح. لم تُحفظ نسخة.",
    "DESIGNER_NOT_CONFIGURED": "التصميم الكامل متوقف مؤقتًا لسبب تشغيلي من جهتنا، وقد أُبلغ فريق ACS. حاول لاحقًا.",
    "DESIGNER_PROVIDER_CREDIT": "التصميم الكامل متوقف مؤقتًا لسبب تشغيلي من جهتنا، وقد أُبلغ فريق ACS. حاول لاحقًا.",
    "DESIGNER_PROVIDER_BUSY": "خدمة الذكاء الاصطناعي مزدحمة الآن. حاول بعد دقائق.",
    "DESIGNER_START_FAILED": "تعذّر بدء التصميم الآن من جهتنا. حاول بعد دقائق.",
    "DESIGNER_PLAN_INVALID": "تعذّر إرسال مخططك المرفوع إلى المصمم، فلم يبدأ التصميم. أعد اختيار المخطط المحفوظ ثم حاول.",
}


def message(code):
    return _ERRORS.get(code)


def _listed():
    return {v.strip() for v in os.environ.get("ACS_DESIGNER_USER_IDS", "").split(",") if v.strip()}


def enabled(actor_id):
    """Signed-in accounts that may start a design. «*» opens it to every account
    (owner 2026-11-29: free for users until payments are switched on)."""
    listed = _listed()
    return isinstance(actor_id, str) and bool(actor_id) and (actor_id in listed or "*" in listed)


def unlimited(actor_id):
    """Accounts named in the list (the owner, QA) have no limit (owner
    2026-11-29): neither the per-account limit nor the day's cap, and their
    designs do not count against the cap the other accounts share."""
    return isinstance(actor_id, str) and actor_id in _listed()


PER_ACCOUNT_DAILY = 2       # owner 2026-11-29: two designs a day per account


def per_account_daily():
    try:
        return max(0, int(os.environ.get("ACS_DESIGNER_PER_ACCOUNT_DAILY", PER_ACCOUNT_DAILY)))
    except ValueError:
        return PER_ACCOUNT_DAILY


def designs_today(store, actor_id, now=None):
    """Designs this account opened in the last 24 h (a start the provider refused
    opened no session and is not counted). Read through the owner's own RLS."""
    since = ((now or datetime.now(timezone.utc)) - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    rows = store._request("GET", "/rest/v1/acs_workspace_jobs?created_by=eq." + actor_id
                          + "&checkpoint->>kind=eq." + KIND + "&checkpoint->>session_id=not.is.null"
                          + "&created_at=gte." + since + "&select=id&limit=50")
    if not isinstance(rows, list):
        raise PlanError("STORE_UNAVAILABLE", "تعذّر التحقق من حصة التصميم. حاول لاحقًا.")
    return len(rows)


def daily_cap_cents():
    try:
        return max(0, int(os.environ.get("ACS_DESIGNER_DAILY_CAP_CENTS", DAILY_CAP_CENTS)))
    except ValueError:
        return DAILY_CAP_CENTS


def _refuse(code, status_hint=None):
    return PlanError(code, _ERRORS.get(code, "تعذّر التصميم."))


# With a saved plan (start mode «عندي مخطط جاهز أرفعه»), an empty brief means
# «transcribe my plan»; the drawing is the input, the brief only adds to it.
PLAN_BRIEF = "صمّم المبنى كما في مخططي المرفوع."


def design_command(command):
    from acs_workspace_service import checked_command
    out = checked_command(command, {"job_id", "brief", "expected_head", "confirmed",
                                    "source_id", "source_mode", "source_read"})
    if out.get("confirmed") is not True:
        raise PlanError("EXPLICIT_CONFIRMATION_REQUIRED", "أكد بدء التصميم الكامل أولًا.")
    plan_options(out)                    # refused here, before any job or paid call
    brief = out.get("brief")
    if out.get("source_id") is not None and isinstance(brief, str) and not brief.strip():
        out["brief"] = brief = PLAN_BRIEF
    if not isinstance(brief, str) or not 1 <= len(brief.strip()) <= D.BRIEF_MAX_CHARS:
        raise PlanError("DESCRIPTION_REQUIRED", "اكتب وصف المشروع ضمن الحد المسموح.")
    expected = out.get("expected_head")
    if expected is not None and (not isinstance(expected, str) or len(expected) > 160):
        raise PlanError("STALE_REVISION", "معرّف النسخة غير صالح.")
    return out


def plan_options(command):
    """The saved plan a design starts from, or None: {mode, scale, north,
    floors: [{source_id, level}]}, checked as the plan reader checks it
    (acs_plan_sources.read_options). The plot section is hidden in upload mode,
    so «the drawing's extent is the plot» needs no width and depth here: the
    designer reads them from the drawing."""
    if command.get("source_id") is None:
        if command.get("source_mode") is not None or command.get("source_read") is not None:
            raise PlanError("INVALID_PLAN_SOURCE", "اختر المخطط المحفوظ أولًا.")
        return None
    import acs_plan_sources as PS
    mode = command.get("source_mode")
    if mode not in D.PLAN_POLICY:
        raise PlanError("INVALID_PLAN_SOURCE", "اختر ما نفعل بالمخطط.")
    read = command.get("source_read") if command.get("source_read") is not None else {}
    extent = isinstance(read, dict) and read.get("scale") == {"kind": "extent"}
    probe = {"source_id": command.get("source_id"), "requirements": None,
             "source_read": dict(read, scale=None) if extent else read}
    options = PS.read_options(probe)
    if len(options["floors"]) > D.PLAN_FLOOR_MAX:
        raise PlanError("INVALID_PLAN_SOURCE", "اختر حتى %d أدوار للمصمم." % D.PLAN_FLOOR_MAX)
    return {"mode": mode, "scale": {"kind": "extent"} if extent else options["scale"],
            "north": options["north"], "floors": options["floors"]}


def read_plan(store, project_id, options):
    """The saved drawings (the originals, not the previews) for start()."""
    import acs_plan_sources as PS
    floors = []
    for floor in options["floors"]:
        row, raw = PS.read_source(store, project_id, floor["source_id"], "original")
        media = row.get("media_type")
        floors.append({"level": floor["level"], "media_type": media, "data": raw,
                       "page": row.get("page") if media == "application/pdf" else None})
    return {"mode": options["mode"], "scale": options["scale"], "north": options["north"], "floors": floors}


def is_designer(row):
    checkpoint = row.get("checkpoint") if isinstance(row, dict) else None
    return isinstance(checkpoint, dict) and checkpoint.get("kind") == KIND


# One start at a time in this process (one uvicorn process, render.yaml): two
# starts at the same moment could both pass the daily cap before either session
# exists.
_START = threading.Lock()


def sessions_today(client, actor_id, since):
    """The account's designs in the window, as the provider holds them: each
    session carries its account in its metadata, which the user cannot edit."""
    return sum(1 for s in D.pilot_sessions(client, D.PRODUCT_TAG, since)
               if (s.get("metadata") or {}).get("actor") == actor_id)


def begin(project_id, job_id, brief, client=None, actor_id=None, per_account=None, plan=None):
    """Open the session for one design; returns the job checkpoint.

    ``per_account`` (None for listed accounts) is checked again here, under the
    start lock, against the provider's own sessions: the pre-check reads the
    jobs table, which two parallel starts both pass and which a user's own role
    can write (audit 2026-11-29, BR-02)."""
    since = (datetime.now(timezone.utc) - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%S")
    try:
        with _START:
            client = client or D.Client()
            if per_account is not None and isinstance(actor_id, str) and \
                    sessions_today(client, actor_id, since) >= per_account:
                raise _refuse("DESIGNER_ACCOUNT_DAILY_LIMIT")
            meta = {"project": project_id, "job": job_id}
            if isinstance(actor_id, str) and actor_id:
                meta["actor"] = actor_id
            listed = _listed() - {"*"}
            out = D.start(brief, "ACS " + project_id[:8], SESSION_BUDGET_CENTS, client,
                          tag=D.PRODUCT_TAG, metadata=meta,
                          cap_cents=None if unlimited(actor_id) else daily_cap_cents(), since=since,
                          capped=not unlimited(actor_id), exclude_actors=listed, plan=plan)
    except D.DesignerError as exc:
        # Nothing ran: «لم يكتمل التصميم» would say a design started and stopped.
        raise _refuse(exc.code if exc.code in _ERRORS else "DESIGNER_START_FAILED") from None
    except PlanError:
        raise                  # a refusal of ours (the account's daily design) stays as it is
    except Exception as exc:   # a reply that is not JSON, a missing id (audit DP-01)
        try:
            from acs_logging import LOG
            LOG.exception("designer_start_failed", exc, job_id=job_id)
        except Exception:
            pass
        raise _refuse("DESIGNER_START_FAILED") from None
    return {"kind": KIND, "session_id": out["session_id"]}


# ── polling ──────────────────────────────────────────────────────────────────
_LOCKS: dict = {}
_LAST: dict = {}
_GUARD = threading.Lock()


def _lock(job_id):
    with _GUARD:
        return _LOCKS.setdefault(job_id, threading.Lock())


# Said in the design's own assumptions, which the review shows beside it, when
# the session ended before the independent grader confirmed the design.
UNCONFIRMED = {
    "budget": "توقف المصمم عند حد تكلفة الجلسة قبل أن يكمل المقيّم المستقل مراجعته. "
              "التصميم محفوظ كما كتبه؛ راجعه مع تقرير المصمم ونتائج فحص ACS قبل الاعتماد.",
    "rejected": "لم يعتمد المقيّم المستقل التصميم كاملًا. التصميم محفوظ كما كتبه؛ "
                "راجعه مع تقرير المصمم ونتائج فحص ACS قبل الاعتماد.",
    "stopped": "توقفت جلسة المصمم قبل أن يكمل المقيّم المستقل مراجعته. التصميم محفوظ كما كتبه؛ "
               "راجعه مع تقرير المصمم ونتائج فحص ACS قبل الاعتماد.",
}


def _unconfirmed(status):
    """Why the grader did not confirm the design (a key of UNCONFIRMED)."""
    spent, budget = status.get("cost_cents") or 0, status.get("budget_cents") or 0
    if budget and spent >= budget - 25:
        return "budget"
    results = [o.get("result") for o in status.get("outcomes") or []]
    return "rejected" if results and results[-1] == "failed" else "stopped"


def _finished(status):
    """('import' | 'fail' | None) for a session status."""
    if status.get("status") == "terminated":
        return "fail"
    if status.get("status") != "idle":
        return None
    results = [o.get("result") for o in status.get("outcomes") or []]
    last = results[-1] if results else None
    return "import" if last in ("satisfied", "max_iterations_reached") else "fail"


def _patch(store, project_id, job_id, payload):
    from acs_workspace_http import _job_query
    store._request("PATCH", _job_query(project_id, job_id), payload)


# Audit 2026-11-29 (DP-01): a start whose session id was never saved (the
# checkpoint PATCH failed, or the reply could not be read) stayed RUNNING with no
# session; polls never advanced it and every new design answered «يوجد تصميم
# جارٍ» for good, while the session it opened could still spend up to its cap.
STALE_START_S = 300            # a start with no session id after 5 minutes
STALE_RUN_S = 3 * 3600         # a run whose session cannot be read after 3 hours


def _age_s(row, now=None):
    value = row.get("created_at")
    if not isinstance(value, str):
        return None
    try:
        started = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    started = started if started.tzinfo else started.replace(tzinfo=timezone.utc)
    return ((now or datetime.now(timezone.utc)) - started).total_seconds()


def find_session(job_id, client=None):
    """The session a start opened for ``job_id``, found by its metadata."""
    client = client or D.Client()
    for s in D.pilot_sessions(client, D.PRODUCT_TAG):
        sid = s.get("id")
        if (s.get("metadata") or {}).get("job") == job_id and isinstance(sid, str) and D.SESSION_ID.match(sid):
            return sid
    return None


def reconcile(store, project_id, row, client=None, now=None):
    """A RUNNING designer job that lost its session: attach the session it opened,
    or close it. Cheap (no call) unless the job is 5 minutes old without a session.
    Returns the row as it now stands."""
    if row.get("state") != "RUNNING" or not is_designer(row):
        return row
    age = _age_s(row, now)
    if age is None:
        return row
    checkpoint = row.get("checkpoint") if isinstance(row.get("checkpoint"), dict) else {}
    if not checkpoint.get("session_id") and age > STALE_START_S:
        try:
            found = find_session(row["id"], client)
        except D.DesignerError:
            if age <= STALE_RUN_S:
                return row                     # the provider will answer later
            found = None
        if found:                              # the paid run is kept and followed
            checkpoint = dict(checkpoint, session_id=found)
            _patch(store, project_id, row["id"], {"checkpoint": checkpoint})
            return dict(row, checkpoint=checkpoint)
        return _fail(store, project_id, row, "DESIGNER_START_FAILED")
    return row


def _building(session_id, project_id, client):
    files = D.outputs(session_id, client, tag=D.PRODUCT_TAG, project_id=project_id)
    found = [f for f in files if f.get("filename") == "building.json"]
    if not found:
        raise _refuse("DESIGNER_OUTPUT_MISSING")
    _, raw = D.download(session_id, found[-1]["file_id"], client, tag=D.PRODUCT_TAG, project_id=project_id)
    if len(raw) > BUILDING_MAX_BYTES:
        raise _refuse("DESIGNER_OUTPUT_INVALID")
    try:
        building = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise _refuse("DESIGNER_OUTPUT_INVALID") from None
    if not isinstance(building, dict) or not isinstance(building.get("floors"), dict):
        raise _refuse("DESIGNER_OUTPUT_INVALID")
    return D.normalise_building(building)


def admit(store, project_id, actor_id, row, building):
    """Save the design as a revision on the head the owner started from."""
    import acs_workspace_service as SERVICE
    command = row.get("resume_command") or {}
    ws = SERVICE.workspace(store, project_id, actor_id)
    if ws.head != row.get("expected_head"):
        marker = SERVICE.adoption_marker(row["id"])
        for revision in ws.history():
            if (revision.get("note") or "").endswith(marker):
                return revision["revision_id"]       # saved by an earlier poll that could not mark the job
        raise PlanError("STALE_REVISION", "تغيّرت النسخة الحالية أثناء التصميم؛ لم تُحفظ نسخة فوقها.")
    admitted = {"brief": command.get("brief") or "", "requirements": D.requirements_for(building),
                "expected_head": row.get("expected_head")}
    return SERVICE._admit_generated(store, project_id, actor_id, admitted, building, ws, source_receipt=None,
                                    on_progress=None, note=NOTE + SERVICE.adoption_marker(row["id"]),
                                    fresh_defaults=False)


def _life_safety_notes(building):
    """ACS checks every imported design itself (audit ENG-01): a design the agent
    graded can still lack an exit. Each defect becomes a plain note at the head
    of the design's assumptions, which the owner reads in the review and report."""
    try:
        import acs_life_safety as SAFETY
        notes = SAFETY.summary_ar(SAFETY.check(building))
    except Exception:
        return
    meta = building.get("meta") if isinstance(building.get("meta"), dict) else None
    if notes and meta is not None:
        prior = meta.get("assumptions") if isinstance(meta.get("assumptions"), list) else []
        meta["assumptions"] = list(dict.fromkeys(notes)) + prior


def advance(store, project_id, actor_id, row, client=None, now=None):
    """Bring a RUNNING designer job up to date; returns the row to report."""
    if row.get("state") != "RUNNING" or not is_designer(row):
        return row
    job_id = row["id"]
    lock = _lock(job_id)
    if not lock.acquire(blocking=False):
        return row                                   # another poll is advancing it
    try:
        moment = time.monotonic() if now is None else now
        if moment - _LAST.get(job_id, -1e9) < POLL_EVERY_S:
            return row
        _LAST[job_id] = moment
        session_id = row["checkpoint"]["session_id"]
        try:
            status = D.status(session_id, client, tag=D.PRODUCT_TAG, project_id=project_id)
        except D.DesignerError as exc:
            if exc.status == 404:
                return _fail(store, project_id, row, "DESIGNER_FAILED")
            age = _age_s(row)
            if age is not None and age > STALE_RUN_S:
                # Unreadable for 3 hours (a rotated key, a lost account): close it
                # instead of answering «جارٍ» for good (audit DP-01).
                return _fail(store, project_id, row, "DESIGNER_FAILED")
            return row                               # transient: the next poll asks again
        verdict = _finished(status)
        if verdict is None:
            phase = "REVIEW" if status.get("outcomes") else "LAYOUT"
            minutes = int((status.get("active_seconds") or 0) // 60)
            update = {"phase": phase, "progress": {"completed": minutes, "total": 30}}
            _patch(store, project_id, job_id, update)
            return dict(row, **update)
        # The owner paid for the run: whenever it ended, a design the agent wrote is
        # saved for the owner's review, which ACS checks like any other version. Only
        # the grader's confirmation is missing, and the design itself says so.
        why = _unconfirmed(status) if verdict == "fail" else None
        try:
            building = _building(session_id, project_id, client)
        except PlanError as exc:
            code = str(exc.code)[:80]
            if why is not None and code == "DESIGNER_OUTPUT_MISSING":
                code = "DESIGNER_BUDGET_REACHED" if why == "budget" else "DESIGNER_FAILED"
            return _fail(store, project_id, row, code)
        if why is not None:
            meta = building.setdefault("meta", {}) if isinstance(building.get("meta", {}), dict) else None
            if meta is not None:
                notes = meta.get("assumptions") if isinstance(meta.get("assumptions"), list) else []
                meta["assumptions"] = [UNCONFIRMED[why]] + notes
        _life_safety_notes(building)
        try:
            revision_id = admit(store, project_id, actor_id, row, building)
        except PlanError as exc:
            return _fail(store, project_id, row, str(exc.code)[:80])
        done = {"state": "SUCCEEDED", "revision_id": revision_id, "error_code": None, "phase": "SAVING",
                "finished_at": datetime.now(timezone.utc).isoformat()}
        _patch(store, project_id, job_id, done)
        return dict(row, **done)
    finally:
        lock.release()


def _fail(store, project_id, row, code):
    failed = {"state": "FAILED", "error_code": code, "finished_at": datetime.now(timezone.utc).isoformat()}
    _patch(store, project_id, row["id"], failed)
    return dict(row, **failed)


# ── files ────────────────────────────────────────────────────────────────────
def files(project_id, row, client=None):
    if not is_designer(row):
        raise PlanError("REVISION_NOT_FOUND", "لا توجد ملفات تصميم لهذه المهمة.")
    try:
        return D.outputs(row["checkpoint"]["session_id"], client, tag=D.PRODUCT_TAG, project_id=project_id,
                         deliverables=True)
    except D.DesignerError:
        raise PlanError("STORE_UNAVAILABLE", "تعذّر قراءة ملفات التصميم. حاول لاحقًا.") from None


def file(project_id, row, file_id, client=None):
    if not is_designer(row):
        raise PlanError("REVISION_NOT_FOUND", "لا توجد ملفات تصميم لهذه المهمة.")
    allowed = {f["file_id"] for f in files(project_id, row, client)}
    if file_id not in allowed:
        raise PlanError("REVISION_NOT_FOUND", "الملف غير متاح لهذا التصميم.")
    try:
        name, data = D.download(row["checkpoint"]["session_id"], file_id, client, tag=D.PRODUCT_TAG,
                                project_id=project_id)
    except D.DesignerError:
        raise PlanError("STORE_UNAVAILABLE", "تعذّر تنزيل الملف. حاول لاحقًا.") from None
    if len(data) > FILE_MAX_BYTES:
        raise PlanError("ARTIFACT_TOO_LARGE", "الملف أكبر من الحد المسموح للتنزيل.")
    return name, data
