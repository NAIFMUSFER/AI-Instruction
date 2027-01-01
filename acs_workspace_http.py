"""Authenticated project workspace, with durable generation delivery receipts."""
from __future__ import annotations

import asyncio
import base64
from contextlib import AsyncExitStack
import json
import math
from datetime import datetime, timedelta, timezone
import re
import signal
import threading
import time
import uuid
import weakref

import acs_api_errors as E
from acs_generation_job import CAPACITY as JOB_CAPACITY
import acs_auth as AUTH
import acs_plan_http as HTTP
import acs_plan_session as SESSION
import acs_rate_limit as RL
import acs_request_admission as VISITORS
import acs_supabase_plan_store as STORE
import acs_failure_words as WORDS
import acs_workspace_service as SERVICE
import acs_brief_reader as BRIEF
import acs_plan_sources as SOURCES
import acs_designer_workspace as DESIGNER
import acs_photoreal as PHOTOREAL
import acs_ready_examples as READY
import acs_design_library as LIB
from acs_logging import LOG
from acs_workspace_progress import PHASES
import acs_ai_usage as USAGE
import acs_spend_ledger as SPEND
from acs_plan_review import GeometryRefused, PlanError, digest
from acs_plan_bridge import CHAT_PROPOSED_CODE, CHAT_UNCHANGED_CODE, ChatEditProposedSize, ChatEditUnchanged

ROUTE = re.compile(r"^/v1/projects/([0-9a-f-]+)/workspace(?:(?P<source>/plan-source)|(?P<photoreal>/photoreal))?$")
WORKER_ID = str(uuid.uuid4())
ACTIVE_JOBS = set()
ACTIVE_PROJECTS = {}  # project_id -> the one job_id admitted or running for it
ADMITTING = {}  # (project_id, job_id) -> event, never another caller's receipt
# Starts this process has received and not yet written as a job, and the last words of those it refused:
# (project_id, actor_id, job_id) -> [requests under way, refusal, when, its code]. A page that lost the answer asks by the job's
# id, and must not hear "no such job" of one that is on its way, or lose the reason of one that was refused.
STARTS = {}
STARTS_KEPT, STARTS_KEPT_S = 500, 900
SENT_AGAIN_S = 65           # the page sends a start refused with one of SENT_AGAIN again by itself (spend-wait.mjs: 30 s)
PAID_TASKS = set()
# Hold strong references from the project lock through the job insert and
# provider handoff, independently of the lifetime of the HTTP request.
ADMISSIONS = {}  # admission task -> (designer, actor_id)
# FB-02: a job the money ledger stopped before its next AI request (the day's
# limit, or the ledger did not answer) keeps what it did, like one stopped at
# its request limit.
RESUMABLE_ERRORS = frozenset({"PLAN_DETAIL_INCOMPLETE", "PLAN_LAYOUT_INCOMPLETE",
                              "ACS_PROVIDER_BUDGET_EXHAUSTED", SPEND.REFUSED, SPEND.UNAVAILABLE})


# A reply cut at the output cap, or a job stopped at the worker deadline, after
# a saved stage: resuming re-runs only the unfinished stages from the checkpoint.
# Without a checkpoint it is not offered, because a restart would pay for every
# stage again and meet the same cap or deadline.
# A reply that spent the whole cap thinking (no visible text) is the same case:
# the stage met its output cap, and the low-effort rung can answer it now.
# D4-05 (FB-24): a job a deploy cut (SERVER_RESTART, release_on_shutdown) is the
# same case too: its worker was stopped by the server, not by its own work.
SERVER_RESTART = "SERVER_RESTART"
RESUMABLE_WITH_CHECKPOINT = frozenset({"ACS_UPSTREAM_TRUNCATED", "ACS_TIMEOUT",
                                       "ACS_UPSTREAM_NO_VISIBLE_OUTPUT", SERVER_RESTART})


MAX_PROVIDER_CALLS = 12        # the most one quick generation may use, resumes included
BEYOND_QUICK_MESSAGE = "هذا المشروع أكبر مما يرسمه التوليد السريع ضمن حده الأعلى (12 طلبًا)، فتوقف قبل اكتمال المخطط."


RUNNING_KINDS = {"design": "design", "generate": "generate", "resume": "generate", "chat_edit": "chat_edit"}


# SC-03/V-01: a designer file can weigh 40 MiB. Bound the number in
# memory from the initial read through the final byte to a slow client.
DESIGNER_FILE_SLOTS = 2
DESIGNER_FILE_WAIT_S = 20.0
DESIGNER_FILE_BUSY = "تُنزَّل ملفات تصميم كثيرة الآن. حاول بعد دقيقة."
_designer_file_gates = {}
_booklet_gates = {}
_detached_transfers = set()
# Plan sources reach 10 MiB and captures 6 MiB before parsing. Bound them
# together before reading their bodies, independently of small state polls.
LARGE_BODY_SLOTS = 2
LARGE_BODY_WAIT_S = 15.0
UPLOAD_BUSY = "توجد ملفات كثيرة قيد الرفع الآن. لم يبدأ طلبك ولم يُحتسب عليك شيء. حاول بعد قليل."
_large_body_gates = {}

# Retrieving and projecting a full plan can occupy the default executor
# throughout a burst of opens. Leave threads for job receipts, authentication
# and the deadlines of running work. The browser waits 20 s for a state read.
STATE_READ_SLOTS = 4
STATE_READ_WAIT_S = 14.0
STATE_BUSY = "تُفتح مشاريع كثيرة الآن. أعد المحاولة بعد قليل."
_state_read_gates = {}


class _transfer_slot:
    detached = False

    async def run(self, function, *args):
        # Cancelling an ASGI request does not stop a running thread. Its
        # permit stays occupied until the read or compilation really ends.
        task = asyncio.create_task(asyncio.to_thread(function, *args))
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            self.detached = True
            _detached_transfers.add(task)
            task.add_done_callback(self._finished)
            raise

    def _finished(self, task):
        _detached_transfers.discard(task)
        if not task.cancelled():
            task.exception()
        self._release()

    def _release(self):
        self.gate.release()

    async def __aexit__(self, *exc):
        if not self.detached:
            self._release()


class _limited_transfer(_transfer_slot):
    """One gate per event loop (the server runs one; tests run several)."""

    def __init__(self, gates, size, timeout, code, message):
        self.gates, self.size, self.timeout = gates, size, timeout
        self.code, self.message = code, message

    async def __aenter__(self):
        loop = asyncio.get_running_loop()
        self.gate = self.gates.get(loop)
        if self.gate is None:
            self.gates.clear()
            self.gate = self.gates[loop] = asyncio.Semaphore(self.size)
        try:
            await asyncio.wait_for(self.gate.acquire(), self.timeout)
        except asyncio.TimeoutError:
            raise PlanError(self.code, self.message) from None
        return self


def _designer_file_slot():
    return _limited_transfer(_designer_file_gates, DESIGNER_FILE_SLOTS, DESIGNER_FILE_WAIT_S,
                             "STORE_UNAVAILABLE", DESIGNER_FILE_BUSY)


def _designer_booklet(store, project_id, row):
    """One transient export. The server resolves every file from the authorized job."""
    from acs_building_booklet import compose
    if row.get("project_id") != project_id or not row.get("revision_id"):
        raise PlanError("REVISION_NOT_FOUND", "تعذّر ربط ملفات التصميم بنسخة محفوظة من المشروع. أعِد فتح المشروع وجرّب مرة أخرى.")
    deadline = time.monotonic() + 50
    entries = DESIGNER.files(project_id, row, None, store)
    by_name = {entry["filename"]: entry for entry in entries}
    if len(by_name) != len(entries) or "plans.pdf" not in by_name:
        raise PlanError("REVISION_NOT_FOUND", "تعذّر تحديد مخططات هذه النسخة. افتح الملفات المنفصلة من قائمة التنزيل.")

    def read(name, limit):
        item = by_name[name]
        if (item.get("size_bytes") or 0) > limit:
            raise PlanError("ARTIFACT_TOO_LARGE", "حجم الملف كبير. استخدم الملفات المنفصلة.")
        actual, data = DESIGNER.file(project_id, row, item["file_id"], None, store)
        if actual != name or len(data) > limit:
            raise PlanError("REVISION_NOT_FOUND", "تعذّر التحقق من أحد ملفات هذه النسخة. أعِد المحاولة، وإن تكرر فأنشئ نسخة جديدة.")
        return data

    plans = read("plans.pdf", 12 * 1024**2)
    report = read("report.md", DESIGNER.REPORT_MAX_BYTES) if "report.md" in by_name else None
    revision = row.get("revision_id") or ""
    title = "تصميم المشروع"
    try:
        projects = store._request("GET", "/rest/v1/acs_projects?id=eq." + project_id + "&select=id,name&limit=1")
        if projects and projects[0].get("id") == project_id and projects[0].get("name"):
            title = str(projects[0]["name"])[:100]
    except Exception as exc:
        LOG.warn("booklet_title_unavailable", error_class=type(exc).__name__)
    try:
        photos = PHOTOREAL.booklet_photos(store, project_id, revision, deadline)
    except Exception as exc:
        LOG.warn("booklet_gallery_unavailable", error_class=type(exc).__name__)
        photos = []
    previews = []
    left = 32 * 1024**2 - sum(len(data) for _, _, data in photos)
    for name in sorted(by_name):
        if len(previews) == 6 or left <= 0 or time.monotonic() >= deadline:
            break
        if re.fullmatch(r"(?:view|perspective|render)[_-]?[0-9]+[.](?:png|jpe?g)", name, re.I):
            try:
                data = read(name, min(left, 8 * 1024**2))
            except PlanError:
                continue
            previews.append((name, data))
            left -= len(data)
    try:
        return compose(revision_id=revision, title=title, plans_pdf=plans,
                       report=report, previews=previews, photos=photos)
    except ValueError:
        raise PlanError("STORE_UNAVAILABLE", "تعذّر تجميع الكتيّب. يمكنك تنزيل الملفات منفصلة.") from None


def _needs_large_input(scope, maximum):
    # A chunked body has no declared size. Malformed or oversized lengths
    # are refused by bounded_body before receive, without taking a slot.
    lengths = [v for k, v in scope.get("headers", []) if k.lower() == b"content-length"]
    if not lengths:
        return True
    try:
        return len(lengths) == 1 and HTTP.MAX_BODY_BYTES < int(lengths[0]) <= maximum
    except (TypeError, ValueError):
        return False


# Audit BE-05/BE-06: the requests that cost this server memory or a worker but no
# provider call (a designer file, an export, a plan upload, a direct edit) had no
# per-account limit, so one account could hold the file slots or the export workers
# for everyone. Each is counted per account per hour in this process (render.yaml runs
# one instance); the paid limits stay in acs_rate_limit and its shared counters. The
# numbers are far above what a member's own use reaches: opening the approved 3D is two
# exports, a download one.
ACTOR_HOURLY = {"file": (120, "تنزيل ملفات التصميم"), "export": (150, "تجهيز الملفات والمجسّمات"),
                "upload": (30, "رفع المخططات"), "edit": (300, "التعديلات المباشرة"),
                "words": (120, "قراءة الأوصاف والطلبات المكتوبة"),
                # Every press on «فهمنا من وصفك» is one: free, and never in the way of the start above.
                "answers": (600, "تصحيح ما فهمناه من وصفك")}
_ACTOR_WINDOWS = RL.MemoryBackend(max_keys=20000)


def _actor_hour(actor_id, kind, now=None):
    limit, words = ACTOR_HOURLY[kind]
    allowed, wait, _ = _ACTOR_WINDOWS.hit(kind + ":" + str(actor_id), limit, 3600,
                                          time.time() if now is None else now)
    if not allowed:
        raise E.AcsApiError(E.ACS_RATE_LIMITED, "بلغت حد %s في هذه الساعة. أعِد المحاولة بعد %s."
                            % (words, RL.wait_text(wait)), retryable=True, retry_after=int(wait))


READ_WORDS_S = 30.0
READ_BUSY = "الخادم مشغول بقراءة أوصاف أخرى. لم يبدأ طلبك ولم يُحتسب عليك شيء. أعِد المحاولة بعد قليل."
READ_LONG = ("تأخرت قراءة وصفك أكثر من المتاح، فلم يبدأ طلبك ولم يُحتسب عليك شيء. اكتبه في أسطر وجمل قصيرة، "
             "أو اختصره، ثم أعِد المحاولة.")
_reading = weakref.WeakValueDictionary()    # one reading at a time an account: the other worker stays free


async def _read_words(store, project_id, actor_id, command):
    """(the project, the command read and checked): the one way a command with the customer's own
    words is read. Whose project it is comes first, then the account's hourly count, and the reading
    itself runs in the worker pool, never on this server's one event loop (audit 25-12)."""
    before = await asyncio.to_thread(SERVICE.workspace, store, project_id, actor_id)
    _actor_hour(actor_id, "words")
    read = await _in_turn(actor_id, "read_words", command, *await _reading_named(store, project_id, actor_id, command))
    if "error" in read:
        raise PlanError(read["error"]["code"], read["error"]["message"])
    return before, read


async def _reading_named(store, project_id, actor_id, command):
    """[the finished reading a start names (``reading``)], or [] for a start as before it."""
    import acs_facts_read as FR
    if not isinstance(command, dict) or command.get("action") != "design" or "reading" not in command:
        return []
    if not FR.enabled():                                  # closed while his list was open
        raise PlanError("INVALID_PLAN_COMMAND", FR.CLOSED)
    return [await asyncio.to_thread(FR.of_job, store, project_id, actor_id, command["reading"])]


async def _answer_reading(store, project_id, actor_id, command):
    """«فهمنا من وصفك» as it stands with his answers and changes: free, with no job, applied here alone."""
    import acs_facts_read as FR
    if not FR.enabled():
        raise PlanError("PLAN_COMMAND_NOT_SUPPORTED", FR.CLOSED)
    _actor_hour(actor_id, "answers")
    await asyncio.to_thread(PHOTOREAL.member, store, project_id)      # his own reading, and still a project of his
    stored = await asyncio.to_thread(FR.of_job, store, project_id, actor_id, command.get("reading"))
    read = await _in_turn(actor_id, "read_words", command, stored)
    if "error" in read:
        raise PlanError(read["error"]["code"], read["error"]["message"])
    return {"ok": True, **read}


def _reads_facts():
    import acs_facts_read as FR
    return FR.enabled()


async def _in_turn(actor_id, target, *args, paid=False):
    """What a worker of the pool reads in his words, one reading at a time an account. A reply that was
    ``paid`` for waits for a place instead of being thrown away."""
    import acs_cpu_pool as CPU
    turn, until = _reading.setdefault(actor_id, asyncio.Lock()), time.monotonic() + READ_WORDS_S
    async with turn:
        while True:
            try:
                return await CPU.run(target, args=args, timeout_s=READ_WORDS_S)
            except CPU.PoolSaturated:
                if not paid or time.monotonic() > until:
                    raise PlanError("GENERATION_BUSY", READ_BUSY) from None
            except CPU.PoolTimeout:
                raise PlanError("DESCRIPTION_TOO_LONG", READ_LONG) from None
            await asyncio.sleep(0.5)


# An export runs in one of the generation runner's workers (acs_generation_job,
# ACS_JOB_CAPACITY: 8 by default, 3 on Render's starter plan, audit RO-09): exports may
# hold at most half of them, at least one, so a burst of downloads cannot refuse the
# quick generations their worker. An export waits up to 30 s for one; an account has
# at most three exports in preparation at a time.
EXPORT_SLOTS = max(1, JOB_CAPACITY // 2)
EXPORT_WAIT_S = 30.0
EXPORT_PER_ACTOR = 3
EXPORT_BUSY = "تجهيز الملفات مشغول الآن. حاول بعد دقيقة؛ النسخة وملفاتها كما هي."
EXPORT_ACTOR_BUSY = "لديك ملفات قيد التجهيز الآن. انتظر انتهاءها ثم حاول مجددًا."
_export_gates = {}
_export_actors = {}
_compiling = set()


def _workers_in_use():
    # Exports and quick generations share one process pool. Downloading a
    # completed artifact only holds memory, so its worker can be reused.
    admitting = sum(not designer and not task.done() for task, (designer, _) in ADMISSIONS.items())
    return len(PAID_TASKS) + admitting + len(_compiling)


class _export_slot(_transfer_slot):
    """One gate per event loop, as _designer_file_slot."""

    def __init__(self, actor_id):
        self.actor = str(actor_id)

    async def __aenter__(self):
        if _export_actors.get(self.actor, 0) >= EXPORT_PER_ACTOR:
            raise PlanError("STORE_UNAVAILABLE", EXPORT_ACTOR_BUSY)
        loop = asyncio.get_running_loop()
        self.gate = _export_gates.get(loop)
        if self.gate is None:
            _export_gates.clear()
            self.gate = _export_gates[loop] = asyncio.Semaphore(EXPORT_SLOTS)
        _export_actors[self.actor] = _export_actors.get(self.actor, 0) + 1
        try:
            await asyncio.wait_for(self.gate.acquire(), EXPORT_WAIT_S)
        except asyncio.TimeoutError:
            self._leave()
            raise PlanError("STORE_UNAVAILABLE", EXPORT_BUSY) from None
        except BaseException:
            self._leave()
            raise
        return self

    def _leave(self):
        left = _export_actors.get(self.actor, 1) - 1
        if left > 0:
            _export_actors[self.actor] = left
        else:
            _export_actors.pop(self.actor, None)

    async def run(self, function, *args):
        if _workers_in_use() >= JOB_CAPACITY:
            raise PlanError("STORE_UNAVAILABLE", EXPORT_BUSY)
        _compiling.add(self)
        try:
            return await super().run(function, *args)
        finally:
            if not self.detached:
                _compiling.discard(self)

    def _release(self):
        _compiling.discard(self)
        self.gate.release()
        self._leave()


# Multiples of 3 input bytes prevent intermediate padding in base64.
FILE_BLOCK = 3 * 64 * 1024
FILE_STALL_S = 30.0


async def _send_download(scope, send, payload, raw=None):
    """Keep the JSON contract without building additional file-sized copies."""
    metadata = dict(payload)
    encoded = metadata.pop("data_base64", None)
    if raw is not None:
        data = memoryview(raw)
        step = FILE_BLOCK
        length = ((len(data) + 2) // 3) * 4
    elif isinstance(encoded, str) and re.fullmatch(r"[a-zA-Z0-9+/=]*", encoded):
        # Already encoded in an isolated export worker or the image service.
        data = encoded
        step = FILE_BLOCK * 4 // 3
        length = len(data)
    else:
        # Never interpolate arbitrary text into JSON.
        return await asyncio.wait_for(HTTP._send_json(scope, send, 200, payload), FILE_STALL_S)

    if len(data) <= step:
        if raw is not None:
            payload = dict(metadata, data_base64=base64.b64encode(data).decode("ascii"))
        return await asyncio.wait_for(HTTP._send_json(scope, send, 200, payload), FILE_STALL_S)

    prefix = json.dumps(metadata, ensure_ascii=False, separators=(",", ":")).encode("utf-8")[:-1]
    prefix += (b"," if metadata else b"") + b'"data_base64":"'
    suffix = b'"}'
    headers = HTTP._json_headers(scope, len(prefix) + length + len(suffix))

    async def body(chunk, more=True):
        await asyncio.wait_for(send({"type": "http.response.body", "body": chunk, "more_body": more}),
                               FILE_STALL_S)

    await asyncio.wait_for(send({"type": "http.response.start", "status": 200, "headers": headers}), FILE_STALL_S)
    await body(prefix)
    for start in range(0, len(data), step):
        chunk = data[start:start + step]
        await body(base64.b64encode(chunk) if raw is not None else chunk.encode("ascii"))
    await body(suffix, more=False)


def _running_job(store, project_id):
    """The project's one RUNNING job (the database allows one), so any device
    the owner opens follows it; None when there is none or the read fails.

    Launch test 2026-12-02: another device that opened the project during a design
    showed an empty description, «لا يوجد مخطط بعد» and the paid quick options. The
    job's kind and the brief it was given (the owner's own, by the jobs table's RLS)
    travel with it, so the page shows the running design as the starting one did."""
    try:
        rows = store._request("GET", "/rest/v1/acs_workspace_jobs?project_id=eq." + project_id
                              + "&state=eq.RUNNING&select=id,checkpoint,created_at,"
                              "action:resume_command->>action,brief:resume_command->>brief,"
                              "source_id:resume_command->>source_id&limit=1")
    except PlanError:
        return None
    row = rows[0] if isinstance(rows, list) and rows and isinstance(rows[0], dict) else None
    if not row or not isinstance(row.get("id"), str):
        return None
    # What it is, so a page that follows it (another device, cleared storage)
    # names it and words its end as that kind (live QA 2026-12-02, A-3: an edit
    # followed this way failed as «لم يكتمل التوليد السريع» with «راجع وصفك»).
    action = _flat(row, "action", "resume_command", "action")
    brief = _flat(row, "brief", "resume_command", "brief")
    return {"id": row["id"], "design": DESIGNER.is_designer(row), "created_at": row.get("created_at"),
            "kind": _kind_of(row) or RUNNING_KINDS.get(action, "generate"),
            "brief": brief if isinstance(brief, str) and 0 < len(brief) <= SERVICE.QUICK_BRIEF_MAX_CHARS else None}


def _kind_of(row):
    """design / chat_edit / read_plan / generate / read_brief of a job row, or None.

    The row is a whole one or a listing's selected JSON paths (_flat reads both)."""
    if DESIGNER.is_designer(row):
        return "design"
    action = _flat(row, "action", "resume_command", "action")
    if action == "chat_edit":
        return "chat_edit"
    if action == "read_brief":
        return "read_brief"
    if action == "generate":
        return "read_plan" if _flat(row, "source_id", "resume_command", "source_id") else "generate"
    return None


# A listing selects JSON paths, not whole checkpoints: a quick generation's
# checkpoint holds its building and a state read must stay light.
LAST_JOB_FIELDS = ("id,state,error_code,created_at,finished_at,expected_head,revision_id,provider_calls,progress,"
                   "checkpoint_kind:checkpoint->>kind,session_id:checkpoint->>session_id,files_kept:checkpoint->>files,"
                   "unchanged_reason:checkpoint->>reason,unchanged_outcome:checkpoint->>outcome,"
                   "unchanged_question:checkpoint->>question,proposal:checkpoint->>proposal,"
                   "action:resume_command->>action,brief:resume_command->>brief,source_id:resume_command->>source_id,"
                   "requirements:resume_command->>requirements,plot:resume_command->>plot")


def _count(value):
    """A count read from a JSON path as text ("3"), or as the whole row's number."""
    if type(value) is int:
        return value
    return int(value) if isinstance(value, str) and value.isdigit() else None


def _flat(row, alias, column, key):
    """One field of a job listing: the selected JSON path, or the column's own
    key when the store answers whole rows."""
    if alias in row:
        return row[alias]
    value = row.get(column)
    return value.get(key) if isinstance(value, dict) else None


def _json_path(row, key):
    """A JSON value of the job's request, selected as text (->>) or read from the whole row."""
    value = _flat(row, key, "resume_command", key)
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return None
    return value


def _last_failed_job(store, project_id, actor_id, head):
    """The project's latest design, generation or written edit when it FAILED and
    no revision was saved since it started (the head is still the one it began
    from); else None.

    Live 2026-11-29: a paid hospital design failed, the page dropped its job id
    from the browser on seeing it, and the reopened project showed an empty brief,
    «مشروعك جاهز» and «لا يوجد مخطط بعد». This is read from the server, so any
    device, a cleared browser or a tab closed at the time sees what failed, why,
    and the brief it was given (the owner's own, by the jobs table's RLS). A brief
    read saves no revision and has its own card, so it is passed over, however many
    followed the failure; a kept result (GENERATION_CONFLICT) has its own choice."""
    try:
        rows = store._request("GET", "/rest/v1/acs_workspace_jobs?project_id=eq." + project_id
                              + "&created_by=eq." + str(actor_id) + "&resume_command->>action=neq.read_brief"
                              + "&select=" + LAST_JOB_FIELDS + "&order=created_at.desc&limit=1")
    except PlanError:
        return None
    except Exception as exc:      # a notice, never a reason the project cannot open
        LOG.exception("workspace_last_job_unreadable", exc, project=project_id[:8])
        return None
    row = rows[0] if isinstance(rows, list) and rows and isinstance(rows[0], dict) else {}
    if not isinstance(row.get("id"), str) or row.get("state") != "FAILED" or row.get("error_code") == SERVICE.CONFLICT_CODE:
        return None
    repair = needs_repair(row) and row.get("revision_id") == head
    if row.get("expected_head") != head and not repair:
        return None                      # a newer revision was saved since (FB-15: but its own draft)
    action = _flat(row, "action", "resume_command", "action")
    checkpoint_kind = _flat(row, "checkpoint_kind", "checkpoint", "kind")
    source_id = _flat(row, "source_id", "resume_command", "source_id")
    if checkpoint_kind == DESIGNER.KIND:
        kind = "design"
    elif action == "chat_edit":
        kind = "chat_edit"
    elif action == "generate":
        kind = "read_plan" if source_id else "generate"
    else:
        return None
    # The receipt as the job route reports it: its reason, and whether a resume
    # or the designer is the way on.
    checkpoint = {"kind": checkpoint_kind, "session_id": _flat(row, "session_id", "checkpoint", "session_id"),
                  "files": _count(_flat(row, "files_kept", "checkpoint", "files"))} if checkpoint_kind else None
    if checkpoint is not None and checkpoint_kind in ("chat_unchanged", "geometry_refused"):
        # The model's reason, what it found and whether a question of the review is still open,
        # as the job route says them (they were left out: a reopened page said the bare «لم
        # يتغيّر المخطط»). ->> gives true as text.
        checkpoint.update(reason=_flat(row, "unchanged_reason", "checkpoint", "reason"),
                          outcome=_flat(row, "unchanged_outcome", "checkpoint", "outcome"),
                          question=str(_flat(row, "unchanged_question", "checkpoint", "question")).lower() == "true")
    if checkpoint is not None and checkpoint_kind == "proposed_size":
        # Selected as text (->>, as every path here): the proposal's JSON.
        proposal = _flat(row, "proposal", "checkpoint", "proposal")
        if isinstance(proposal, str):
            try:
                proposal = json.loads(proposal)
            except ValueError:
                proposal = None
        checkpoint.update(proposal=proposal)
    job = _job_view({"id": row["id"], "state": "FAILED", "expected_head": row.get("expected_head"),
                     "error_code": row.get("error_code"),
                     "revision_id": row.get("revision_id") if repair else None,
                     "checkpoint": checkpoint,
                     "resume_command": {"action": action, "source_id": source_id} if action else None,
                     "provider_calls": row.get("provider_calls"), "progress": row.get("progress")})["job"]
    brief = _flat(row, "brief", "resume_command", "brief")
    if not isinstance(brief, str) or not brief.strip() or len(brief) > SERVICE.QUICK_BRIEF_MAX_CHARS or brief == DESIGNER.PLAN_BRIEF:
        brief = None                     # the designer's stand-in for «my uploaded plan» is not the owner's words
    # Launch test round 3 (L3-6): on another device the page showed the brief with its
    # appended form lines and every confirmed value empty (plot, storeys, flats, rooms,
    # street, parking). The rows and the plot block the owner confirmed for this attempt
    # travel with its brief, so the page puts them back as he left them.
    requirements, plot = _json_path(row, "requirements"), _json_path(row, "plot")
    if not (brief and isinstance(requirements, list) and 0 < len(requirements) <= 100
            and all(isinstance(r, dict) for r in requirements)):
        requirements = None
    if not (brief and isinstance(plot, dict)):
        plot = None
    return {"id": row["id"], "kind": kind, "error_code": row.get("error_code"),
            "outcome": job.get("outcome"), "proposal": job.get("proposal"),
            **({"decision": job["decision"]} if job.get("decision") else {}),
            "error_message": job.get("error_message"), "way": job.get("way"), "finished_at": row.get("finished_at") or row.get("created_at"),
            # FB-15: a draft saved for repair is the revision its card is about; the page
            # drops the card once the head moves past it (an edit, another version).
            "reference_revision_id": row.get("revision_id") if repair else row.get("expected_head"),
            "can_resume": job.get("can_resume") is True, "beyond_quick": job.get("beyond_quick") is True,
            "provider_calls": row.get("provider_calls") if type(row.get("provider_calls")) is int else 0,
            "files": job.get("files") is True, "brief": brief, "requirements": requirements, "plot": plot,
            **({"revision_id": row.get("revision_id"), "blocking": job.get("blocking") or [],
                "blocking_total": job.get("blocking_total") or 0,
                "counted": False, "next": job.get("next")} if repair else
               {"counted": job["counted"]} if "counted" in job else {})}


def _calls_to_finish(row):
    """Calls a resume would still need, read from the layout the job saved.

    The first call wrote the zone outline; each later call placed zones. At the
    rate measured so far, the rest of the zones and at least one call for doors
    and windows remain. None when the job saved no layout progress."""
    progress = row.get("progress") if isinstance(row.get("progress"), dict) else {}
    checkpoint = row.get("checkpoint") if isinstance(row.get("checkpoint"), dict) else {}
    if checkpoint.get("kind") != "outline":
        return None
    zones, pending = checkpoint.get("zones"), checkpoint.get("pending")
    if isinstance(zones, list) and isinstance(pending, list) and zones:
        total, done = len(zones), len(zones) - len(pending)     # a resumed job keeps these, not the progress
    else:
        done, total = progress.get("completed"), progress.get("total")
    used = row.get("provider_calls")
    if not all(type(x) is int for x in (done, total, used)):
        return None
    if not 0 < done < total or used < 2:
        return None
    return math.ceil((total - done) * (used - 1) / done) + 1


def _beyond_quick(row):
    """A quick generation that cannot finish within the cap.

    It ran out of calls and needs more than the cap leaves; or it failed in any
    way a resume is offered for, with every call already used. A resume has
    nothing left to ask with then: it was offered as paid and refused at once
    (live 2026-12-05, job 1a4ee46b: 12 of 12 used, PLAN_DETAIL_INCOMPLETE)."""
    used = row.get("provider_calls") if type(row.get("provider_calls")) is int else 0
    if used >= MAX_PROVIDER_CALLS:
        return _resumable_failure(row.get("error_code"), row.get("checkpoint"))
    if row.get("error_code") != "ACS_PROVIDER_BUDGET_EXHAUSTED":
        return False
    need = _calls_to_finish(row)
    return need is not None and used + need > MAX_PROVIDER_CALLS


UNMET_DETERMINISTIC_MESSAGE = ("لم يطابق المخطط عدد الأدوار أو أبعاد الأرض التي أكدتها، ولا يغيّرها التصحيح التلقائي. "
                               "راجع عدد الأدوار في الوصف والحقول (ومنها الملحق أو غرفة السطح إن ذكرتها) ثم ابدأ طلبًا جديدًا.")


def unmet_of(progress):
    """The hard findings a job's layout kept (FB-41, progress["unmet"]), checked, or []."""
    items = progress.get("unmet") if isinstance(progress, dict) else None
    out = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict) or not isinstance(item.get("code"), str):
            continue
        kept = {"code": item["code"][:80], "deterministic": item.get("deterministic") is True}
        ref = item.get("room_ref")
        if isinstance(ref, list) and len(ref) == 2 and all(isinstance(v, str) for v in ref):
            kept["room_ref"] = [ref[0][:120], ref[1][:120]]
        for key in ("requirement_id", "metric"):
            if isinstance(item.get(key), str):
                kept[key] = item[key][:160]
        out.append(kept)
        if len(out) >= 40:
            break
    return out


def unmet_deterministic(row):
    return any(i["deterministic"] for i in unmet_of(row.get("progress")))


def _recovered_outcome(ws, row):
    """A RUNNING quick generation whose receipt was lost, recovered from its saved revision:
    its outcome as the worker would have written it (FB-15). Read-only."""
    command = row.get("resume_command") if isinstance(row.get("resume_command"), dict) else {}
    if command.get("action") != "generate" or command.get("source_id"):
        return row
    try:
        revision = ws.get(row["revision_id"])
        report = ws.review(revision.id)
        if not SERVICE.blocking_issues(revision.model, report):
            return row
        every = SERVICE.blocking_list(revision, report, every=True)
        if SERVICE.only_decisions(every):
            return row                   # saved for his word, as the worker's own end says it
    except Exception:
        return row
    progress = dict(row.get("progress") or {}) if isinstance(row.get("progress"), dict) else {}
    progress["blocking"], progress["blocking_total"] = SERVICE.blocking_card(every)
    return dict(row, state="FAILED", error_code=SERVICE.NEEDS_REPAIR_CODE, progress=progress)


def blocking_total_of(progress, blocking):
    """How many findings block the draft in all (FB-15); never fewer than those listed."""
    total = progress.get("blocking_total") if isinstance(progress, dict) else None
    return max(len(blocking), total if type(total) is int and 0 <= total <= 100000 else 0)


def blocking_of(progress):
    """What stops the approval of a «needs repair» job's draft (FB-15, progress["blocking"]),
    checked: each finding's code and its plain Arabic words, or []. ``asked`` marks a line he is
    only asked about: it rests on what was read in his sentences, and the page lists it apart."""
    items = progress.get("blocking") if isinstance(progress, dict) else None
    out, room = [], {False: SERVICE.BLOCKING_SHOWN, True: SERVICE.BLOCKING_SHOWN}
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict) or not isinstance(item.get("code"), str):
            continue
        message, asked = item.get("message") if isinstance(item.get("message"), str) else "", item.get("asked") is True
        room[asked] -= 1
        if room[asked] >= 0:
            out.append({"code": item["code"][:80], "message": message[:400],
                        **({"decision": True} if item.get("decision") is True else {}),
                        **({"asked": True} if asked else {})})
    return out


def needs_repair(row):
    """FB-15: a quick generation whose saved draft its own review blocks: stored FAILED
    with PLAN_NEEDS_REPAIR and the draft's revision id."""
    return (isinstance(row, dict) and row.get("state") == "FAILED"
            and row.get("error_code") == SERVICE.NEEDS_REPAIR_CODE
            and isinstance(row.get("revision_id"), str) and bool(row["revision_id"]))


NEEDS_REPAIR_NEXT = ("الخطوة التالية: افتح المسودة وصحّح ما في القائمة من محرر الغرف أو بتعديل بالكتابة، "
                     "أو عدّل وصفك وأعد التوليد. لا يُعتمد المخطط قبل أن تخلو مراجعته مما يمنع الاعتماد.")
# A finding the owner settles in the review with no new request (a proposed room size, a
# value he may take as designed, a room he may accept as it is): said with the way on.
NEEDS_REPAIR_DECIDE = "وما يقبل قرارك في القائمة (مثل مقاس مقترح) تقبله من ملاحظات المراجعة بلا طلب جديد."


# At most this many «needs repair» jobs a UTC day are given back per account. Each one was
# a paid generation; without a ceiling a brief that always blocks would let one account
# generate without limit. Beyond it they count like any other generation.
NEEDS_REPAIR_GIVEBACK_DAY = 2


def _repair_allowance(store, actor_id, now=None):
    """FB-15: «needs repair» jobs of this account in the generation windows now open (the
    clock hour and the UTC day, as the shared counters count them): the day's first
    NEEDS_REPAIR_GIVEBACK_DAY are given back to their windows, so they are not counted
    against the account's generation limit. Read through the owner's own RLS; a read that
    fails gives nothing back."""
    now = now or datetime.now(timezone.utc)
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    hour = now.replace(minute=0, second=0, microsecond=0)
    try:
        rows = store._request("GET", "/rest/v1/acs_workspace_jobs?created_by=eq." + str(actor_id)
                              + "&state=eq.FAILED&error_code=eq." + SERVICE.NEEDS_REPAIR_CODE
                              + "&created_at=gte." + day.strftime("%Y-%m-%dT%H:%M:%SZ")
                              + "&select=created_at,state,error_code&limit=100")
    except Exception:
        return {}
    if not isinstance(rows, list):
        return {}
    times = []
    for row in rows:
        if not isinstance(row, dict) or row.get("state") != "FAILED" or row.get("error_code") != SERVICE.NEEDS_REPAIR_CODE:
            continue
        try:
            times.append(datetime.fromisoformat(str(row.get("created_at")).replace("Z", "+00:00")))
        except (AttributeError, TypeError, ValueError):
            continue
    given = sorted(t for t in times if t >= day)[:NEEDS_REPAIR_GIVEBACK_DAY]
    allowance = {"gen_day": len(given), "gen_hour": sum(1 for t in given if t >= hour)}
    return {k: v for k, v in allowance.items() if v > 0}


def _resumable_failure(code, checkpoint=None):
    if isinstance(code, str) and code in RESUMABLE_WITH_CHECKPOINT:
        return bool(checkpoint)
    return isinstance(code, str) and (code in RESUMABLE_ERRORS or code.startswith("PLAN_GEOMETRY_"))


# A RUNNING receipt is only true while some process can still finish it. The
# worker deadline terminates the child and its parent then writes a receipt, so
# beyond deadline + grace nobody can: the owning process died (deploy, OOM,
# crash) or its terminal receipt write was lost. Report INTERRUPTED with an
# uncertain provider outcome instead of RUNNING forever. Read-only: nothing is
# resubmitted and the stored receipt is not rewritten.
ORPHAN_GRACE_S = 300
OWN_ORPHAN_AFTER_S = 60


def _started_at(row):
    value = row.get("created_at")
    if not isinstance(value, str):
        return None
    try:
        started = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return started if started.tzinfo else started.replace(tzinfo=timezone.utc)


def _orphaned(row, now=None):
    if row.get("state") != "RUNNING" or row.get("id") in ACTIVE_JOBS:
        return False
    if DESIGNER.is_designer(row):
        # The run lives in its Managed Agents session; polls and the server's
        # finisher (acs_design_finisher, FB-23) advance it, and the finisher
        # releases one past 3 hours.
        return False
    started = _started_at(row)
    if started is None:
        return False
    from acs_generation_job import DEFAULT_TIMEOUT_S, WORKSPACE_JOB_TIMEOUT_S
    own = row.get("worker_id") == WORKER_ID
    limit = OWN_ORPHAN_AFTER_S if own else max(DEFAULT_TIMEOUT_S, WORKSPACE_JOB_TIMEOUT_S) + ORPHAN_GRACE_S
    return ((now or datetime.now(timezone.utc)) - started).total_seconds() > limit



def _failure_fields(exc):
    """What failed and where, without user text or secrets.

    A JobError only wraps the worker's own exception, so log that exception's
    class and position (file:line), its message only when it is fixed ASCII
    wording, and the exit code of a worker that died. Other failures happened
    in this process: their class is already logged, their position is added. One
    from a worker of the pool has its first word: the class that failed there.
    """
    from acs_cpu_pool import WorkerCrashed
    from acs_generation_job import JobError, _origin
    if isinstance(exc, WorkerCrashed):
        return {"worker_error_class": str(exc).split(":")[0][:80]}
    if isinstance(exc, JobError):
        return {"worker_error_class": str(exc.error_class)[:80], "worker_error_at": exc.error_at,
                "worker_error_message": exc.safe_message, "worker_exit_code": exc.exit_code}
    return {"error_at": _origin(exc)}


IN_PROGRESS_MESSAGE = ("توجد مهمة توليد أو تعديل جارية لهذا المشروع. تابعها حتى تنتهي ثم افتح آخر نسخة؛ "
                       "لم يُرسل أي طلب إلى الذكاء الاصطناعي.")


# A workspace job runs with the member's own access token: the server holds no
# service key, and a Supabase access token lasts one hour. Live 2026-12-02 a chat
# edit started with minutes left on its token, and its worker was refused when
# the token ended. A start (generate, chat_edit, read_brief, resume) now needs a
# token that outlives the worker deadline and the receipt written after it. The
# page renews its session before a start, so this refusal is the defence: the
# page renews and sends the same start once more, and the owner never sees it.
# Local text designs use the same protection. Remote sessions continue
# independently and each poll advances them with the current token.
JOB_TOKEN_MARGIN_S = 120
SESSION_REFRESH_CODE = "SESSION_REFRESH_REQUIRED"
SENT_AGAIN = {"SPEND_DAILY_CAP_REACHED", SESSION_REFRESH_CODE}
SESSION_REFRESH_MESSAGE = ("تنتهي جلسة دخولك قبل أن تكتمل هذه المهمة، فلم نبدأها ولم يُرسل أي طلب. "
                           "أعد تحميل الصفحة ثم أرسل الطلب مرة أخرى.")


def _job_token_check(scope, now=None, *, worker_s=None):
    """Refuse a job start whose bearer token ends before its worker could."""
    from acs_generation_job import WORKSPACE_JOB_TIMEOUT_S
    exp, iat = AUTH.bearer_times(scope)
    if exp is None:
        return                  # not a JWT (the test identity): nothing to read
    need = (WORKSPACE_JOB_TIMEOUT_S if worker_s is None else worker_s) + JOB_TOKEN_MARGIN_S
    if exp - (time.time() if now is None else now) >= need:
        return
    if iat is not None and exp - iat < need:
        # No renewed token would last long enough: refusing would refuse every start.
        LOG.warn("workspace_token_lifetime_short", lifetime_s=exp - iat, needed_s=int(need))
        return
    raise PlanError(SESSION_REFRESH_CODE, SESSION_REFRESH_MESSAGE)


def _release_stale(store, project_id):
    """Expire this project's RUNNING job if no worker can still finish it (audit P0-3).
    Returns how many were released; a store that cannot say releases none."""
    try:
        released = store._request("POST", "/rest/v1/rpc/acs_release_stale_job", {"p_project": project_id})
    except PlanError:
        return 0
    return released if type(released) is int else 0


# A job of this process whose worker has ended, still RUNNING in its row: live
# 2026-12-02, a chat edit's token ended mid-job, the worker was refused
# (PROJECT_ACCESS_DENIED) and the same ended token could not write the failure.
# The page was told INTERRUPTED and «أرسل الطلب مرة أخرى», and the resend was
# refused for 35 minutes (acs_release_stale_job). Such a job is provably over:
# no other process holds this WORKER_ID, and this one no longer runs it. Its
# project is freed at once, and its row then says what the page is told.
#
# The receipts this process could not write, by job id: the next request of
# the project writes it with its own member's token (the jobs table lets the
# job's creator finish it), so the row keeps the job's real outcome.
UNDELIVERED = {}
UNDELIVERED_MAX = 256


def _remember_undelivered(project_id, job_id, payload, unsure=None):
    """``unsure``: the row of a paid job whose version this process could not look for."""
    UNDELIVERED.pop(job_id, None)
    for oldest in list(UNDELIVERED)[:max(0, len(UNDELIVERED) - UNDELIVERED_MAX + 1)]:
        UNDELIVERED.pop(oldest, None)
    UNDELIVERED[job_id] = {"project_id": project_id, "payload": dict(payload), "unsure": unsure}


def _finished_late(store, project_id, row, payload):
    """What a paid job that ended without its version really left: the version, when it was
    saved and only the answer was lost, or saved now from the result it still holds while
    nothing came after the version it began from. Else ``payload`` as it is. Raises PlanError
    while the store is away. ``row``: id, created_by, expected_head and resume_command."""
    ws = SERVICE.workspace(store, project_id, row["created_by"])
    saved = SERVICE.saved_by(ws, row["id"])
    bare = {k: v for k, v in payload.items() if k != "checkpoint"}
    if saved is None and SERVICE.generated_version(dict(row, **payload)) and ws.head == row.get("expected_head"):
        try:
            saved = SERVICE.adopt_generated_version(store, project_id, row["created_by"], dict(row, **payload), ws.head)
        except PlanError as exc:
            if exc.code == "STORE_UNAVAILABLE":
                raise
            # Refused as it would have been in time; a version saved meanwhile leaves the choice.
            return payload if exc.code == "STALE_REVISION" else dict(bare, error_code=str(exc.code)[:80])
        ws = SERVICE.workspace(store, project_id, row["created_by"])
    if saved is None:
        return payload
    LOG.info("workspace_paid_result_found", request_id=row["id"], error_code=payload.get("error_code"))
    found = _recovered_outcome(ws, dict(row, state="SUCCEEDED", error_code=None, revision_id=saved,
                                        progress=payload.get("progress")))
    return dict(bare, **{k: found[k] for k in ("state", "error_code", "revision_id", "progress")})


def _dead(row, project_id):
    """A RUNNING job of this process that nobody can still finish: its worker
    is not running here (ACTIVE_JOBS) nor being admitted (ACTIVE_PROJECTS), and
    it is not a design (a design's run lives in its Managed Agents session and
    each poll advances it)."""
    return (isinstance(row, dict) and row.get("state") == "RUNNING" and row.get("worker_id") == WORKER_ID
            and isinstance(row.get("id"), str) and row["id"] not in ACTIVE_JOBS
            and ACTIVE_PROJECTS.get(project_id) != row["id"]
            and _flat(row, "checkpoint_kind", "checkpoint", "kind") != DESIGNER.KIND)


def _deliver_lost(store, project_id, row):
    """The receipt this process could not write for a dead job (_dead), written
    now with this member's token: the row as finished, or None when there is
    none or it could not be written (not the job's creator, store down)."""
    lost = UNDELIVERED.get(row["id"])
    if lost is None or lost["project_id"] != project_id:
        return None
    try:
        if lost.get("unsure"):
            lost.update(payload=_finished_late(store, project_id, lost["unsure"], lost["payload"]), unsure=None)
        # Only a RUNNING row of its creator takes it (the table's RLS); the answer
        # says whether it did, without the row's checkpoint.
        written = store._request("PATCH", "/rest/v1/acs_workspace_jobs?project_id=eq." + project_id
                                 + "&select=id,state&id=eq." + row["id"], lost["payload"],
                                 prefer="return=representation")
    except PlanError:
        return None
    if not (isinstance(written, list) and written and isinstance(written[0], dict)
            and written[0].get("state") in ("SUCCEEDED", "FAILED")):
        return None
    UNDELIVERED.pop(row["id"], None)
    LOG.info("workspace_receipt_delivered_late", request_id=row["id"], state=lost["payload"].get("state"),
             error_code=lost["payload"].get("error_code"))
    return dict(row, **lost["payload"])


# Audit RO-05: a deploy ends this process while its jobs run. Their rows stayed RUNNING
# under this WORKER_ID, which the next process cannot release (it has its own), so the
# project stayed locked until the 35-minute stale release.
#
# D4-05 (FB-24): 182 deploys from 1 to 12 December (up to 34 a day), and each one cut
# the jobs it found with a 20 s grace. Render sends SIGTERM to the old instance about
# a minute after the new one takes the traffic, and SIGKILL maxShutdownDelaySeconds
# later (render.yaml: RENDER_SHUTDOWN_DELAY_S, Render's most). From SIGTERM, or the
# app's shutdown hook when no signal was seen, this process drains:
# - it admits no new job: a start is refused with SERVER_RESTART (503, retryable, in
#   Arabic) before any row, quota, hold or AI request (_refuse_while_draining);
# - each running job has until SHUTDOWN_GRACE_S after the drain began to end on its own;
# - a job still running then is cut (_cut_job): the money ledger lets it send no
#   further AI request, its worker is stopped, and its own task writes its receipt,
#   FAILED with SERVER_RESTART, keeping the checkpoint its finished stages wrote. With
#   a checkpoint it is resumed like any other (RESUMABLE_WITH_CHECKPOINT: the same
#   generate_and_save and the same checks); without one the page says to send it
#   again. Its hold is released when it sent no AI request, else kept at no less than
#   its reservation (_settle_cut);
# - a receipt still unwritten RELEASE_WAIT_S later is written here, what
#   acs_release_dead_job would write, with the job's own member's token and only
#   while its row is still RUNNING, so the next process finds the project free.
# Remote design sessions continue across deployments. Locally running text
# designs share the shutdown grace and never replay an interrupted request.
# Neither is in RUNNING_RECEIPTS, which is for killable worker processes.
# The worst case, with no signal seen (the drain begins at the lifespan shutdown):
# HTTP_DRAIN_S + SHUTDOWN_GRACE_S + RELEASE_WAIT_S + RELEASE_WRITE_S, under
# RENDER_SHUTDOWN_DELAY_S (tests/remediation/test_fb24_deploy_drain.py reads both files).
RENDER_SHUTDOWN_DELAY_S = 300  # render.yaml maxShutdownDelaySeconds: from SIGTERM to SIGKILL
HTTP_DRAIN_S = 20              # Dockerfile: uvicorn --timeout-graceful-shutdown, before the lifespan shutdown
SHUTDOWN_GRACE_S = 230.0       # from the drain's start, for the running jobs to end on their own
RELEASE_WAIT_S = 15.0          # for the jobs cut to write their own receipts
RELEASE_WRITE_S = 25.0         # the last writes: a hold (two ledger calls) and a receipt, 8 s each at most
DRAIN = {"since": None, "by": None}
CUT_JOBS = {}          # job_id -> None (cut), "receipt" (it wrote its own) or "released" (written here)
RUNNING_RECEIPTS = {}  # job_id -> (store, project_id) while its task runs
# FB-02: the money ledger's reservation of each job this process runs, by job
# id (_job_hold). Settled when the job ends, at shutdown, or by the database
# when the job is released as dead or stale.
JOB_HOLDS = {}


def _job_hold(held, worst=None):
    """A job's hold as this process follows it: the ledger's key and path, the
    job's measure, the spend last reported, the cents held, the AI requests let
    go, those of them whose end was told, and why the ledger stopped it (None
    while it has not). ``worst``: what one request of this job can cost, where
    the job knows it better than its path."""
    return {"hold": held["hold"], "path": held["path"], "measure": None, "reported": 0,
            "held_cents": float(held.get("held_cents") or 0), "granted": 0, "answered": 0, "stopped": None,
            "worst_cents": worst, "lock": threading.Lock()}


def _answered(held, call):
    """One call's record came: the requests it was let go for have ended. A call
    that asked a second service after the first refused it was let go twice."""
    count = call.get("let_go")
    if type(count) is not int:
        count = max(1, call.get("paid_requests") if type(call.get("paid_requests")) is int else 0)
    with held["lock"]:
        held["answered"] += count


def _in_flight(held):
    """The requests let go whose end nobody told: each may have been paid for."""
    with held["lock"]:
        return max(0, held["granted"] - held["answered"])


def _spend_gate(store, held, measure):
    """Before each AI request of a job (the general manager, 2026-12-15): its hold
    must cover the spend measured so far, plus the worst cost of the requests
    still in flight and of this one (an unpriced request counts at its worst).
    When it does not, the hold grows through the ledger's locked check (the
    path's limit and the total, or the team bucket). Refused or unanswered: no
    (the request is not sent; the job stops resumable). A job with no hold here
    holds no money and is let go."""
    if held is None:
        return True
    with held["lock"]:
        if held["stopped"]:
            return False
        view = measure.view() if measure is not None else {}
        priced = SPEND.measured_cents(view) or 0.0
        # A call may carry several paid attempts in one record; each was let go here.
        done = max(view.get(k) if type(view.get(k)) is int else 0 for k in ("requests", "paid_requests"))
        unpriced = view.get("unpriced_requests") if type(view.get("unpriced_requests")) is int else 0
        flying = max(0, held["granted"] - done)
        worst = held.get("worst_cents") or SPEND.request_worst_cents(held["path"])
        need = round(priced + worst * (unpriced + flying + 1), 4)
        if need > held["held_cents"]:
            answer = SPEND.extend(store, held["hold"], priced, need, path=held["path"])
            if not answer.get("ok"):
                held["stopped"] = answer.get("stop") or SPEND.UNAVAILABLE
                return False
            held["held_cents"] = max(held["held_cents"], float(answer.get("held_cents") or need))
        held["granted"] += 1
        return True


def _spend_path(command):
    """The ledger path of a workspace job."""
    action = command.get("action")
    if action == "chat_edit":
        return "edit"
    if action == "read_brief":
        return "reading"
    return "retry" if command.get("resume_job_id") else "quick"


def _settle_cut(store, held, measure_view=None):
    """The hold of a job cut at shutdown, or whose worker was stopped or died with
    a request in flight: released when the job let no AI request
    go and measured none (each request asks the gate first, and a cut job is let
    go no more): nothing was sent. Else its measured spend is reported and the
    hold kept at no less than its reservation (the request the worker was stopped
    in may not be counted yet)."""
    with held["lock"]:
        held["stopped"] = held["stopped"] or SERVER_RESTART
        granted = held["granted"]
    if measure_view is None and held.get("measure") is not None:
        measure_view = held["measure"].view()
    requests = measure_view.get("requests") if isinstance(measure_view, dict) else None
    if granted == 0 and not requests and not held.get("reported"):
        return SPEND.release(store, held["hold"], path=held["path"])
    cents = SPEND.measured_cents(measure_view) if measure_view is not None else None
    if cents is not None:
        SPEND.report(store, held["hold"], cents, 0, path=held["path"])
    return SPEND.settle(store, held["hold"], None, path=held["path"])


def _settle_shutdown(store, job_id):
    """A job this process cannot finish: settled as a cut job (_settle_cut)."""
    held = JOB_HOLDS.pop(job_id, None)
    if held:
        _settle_cut(store, held)


def begin_drain(by):
    """Stop admitting jobs, once; the grace counts from here. True the first time."""
    if DRAIN["since"] is not None:
        return False
    DRAIN.update(since=time.monotonic(), by=by)
    return True


def reset_drain():
    """A process that starts admits jobs (also each test's app)."""
    DRAIN.update(since=None, by=None)
    CUT_JOBS.clear()


def _drain_started():
    LOG.info("workspace_drain_started", by=DRAIN["by"], running=len(RUNNING_RECEIPTS),
             grace_s=SHUTDOWN_GRACE_S)


DRAIN_MESSAGE = HTTP.SERVER_RESTART_MESSAGE    # 503, retryable (acs_plan_http)


def _refuse_while_draining():
    """A job start while this process drains: refused before any row, quota, hold
    or AI request (the new instance already takes the traffic)."""
    if DRAIN["since"] is not None:
        raise PlanError(SERVER_RESTART, DRAIN_MESSAGE)


def _install_drain_signal(loop):
    """SIGTERM starts the drain at once: uvicorn's own handler (installed before
    the lifespan starts) then stops the server and waits HTTP_DRAIN_S for open
    requests before the lifespan shutdown. Chained: the handler that was there
    still runs. Left as it is off the main thread, or where no handler was set
    (a test's process). True when installed."""
    if threading.current_thread() is not threading.main_thread():
        return False
    previous = signal.getsignal(signal.SIGTERM)
    if not callable(previous) or getattr(previous, "acs_drain", False):
        return False

    def on_sigterm(signum, frame):
        if begin_drain("sigterm"):
            try:
                # Logged by the event loop, never inside the signal handler.
                loop.call_soon_threadsafe(_drain_started)
            except RuntimeError:
                pass
        previous(signum, frame)

    on_sigterm.acs_drain = True
    signal.signal(signal.SIGTERM, on_sigterm)
    return True


def _cut_job(job_id):
    """A job still running at the grace's end: the money ledger lets it send no
    further AI request, and its worker is stopped (its run then ends as a worker
    that died, and no further run of it starts). Returns how many workers stopped."""
    held = JOB_HOLDS.get(job_id)
    if held is not None:
        with held["lock"]:
            held["stopped"] = held["stopped"] or SERVER_RESTART
    from acs_generation_job import stop_job
    return stop_job(job_id)


def _cut_by_restart(job_id, exc=None):
    """A job the drain cut, or whose worker a signal ended while this process was
    stopping (a platform that signals every process of the service)."""
    if job_id in CUT_JOBS:
        return True
    from acs_generation_job import JobError
    code = getattr(exc, "exit_code", None)
    return DRAIN["since"] is not None and isinstance(exc, JobError) and type(code) is int and code < 0


async def _release_receipt(job_id, store, project_id):
    """The receipt of a cut job that could not write its own: 1 when written."""
    payload = {"state": "FAILED", "error_code": SERVER_RESTART,
               "finished_at": datetime.now(timezone.utc).isoformat()}
    try:
        await asyncio.to_thread(_settle_shutdown, store, job_id)
    except Exception as exc:  # noqa: BLE001 - the ledger keeps the hold; the release goes on
        LOG.warn("workspace_shutdown_settle_failed", request_id=job_id, cause=type(exc).__name__)
    try:
        written = await asyncio.to_thread(
            store._request, "PATCH", "/rest/v1/acs_workspace_jobs?project_id=eq." + project_id
            + "&select=id,state&state=eq.RUNNING&id=eq." + job_id, payload, prefer="return=representation")
    except Exception as exc:  # noqa: BLE001 - one job's store never stops the others
        LOG.warn("workspace_shutdown_release_failed", request_id=job_id,
                 cause=str(getattr(exc, "code", type(exc).__name__))[:80])
        return 0
    if not (isinstance(written, list) and written):
        return 0
    CUT_JOBS[job_id] = "released"
    UNDELIVERED.pop(job_id, None)
    LOG.info("workspace_job_released_at_shutdown", request_id=job_id, error_code=SERVER_RESTART)
    return 1


async def release_on_shutdown(tasks, grace=None, release_wait=None):
    """Drain this process's jobs (above). Returns how many were cut and marked
    FAILED with SERVER_RESTART, by their own receipt or here."""
    if begin_drain("shutdown"):
        _drain_started()
    if grace is None:
        grace = SHUTDOWN_GRACE_S - (time.monotonic() - DRAIN["since"])
    # An admission that outlived its HTTP request can hand off to a worker
    # while we wait. Re-read the task set within the same grace period.
    deadline = time.monotonic() + grace
    while True:
        pending = [task for task in (*ADMISSIONS, *tasks) if not task.done()]
        left = deadline - time.monotonic()
        if not pending or left <= 0:
            break
        await asyncio.wait(pending, timeout=left)
    # A design may have launched in one of the admissions above. Wait only
    # for the remaining grace.
    import acs_openai_design as OD
    designs = OD.pending()
    if designs and left > 0:
        await asyncio.wait([asyncio.wrap_future(job) for job in designs], timeout=left)
    cut = [job_id for job_id in list(RUNNING_RECEIPTS) if job_id not in CUT_JOBS]
    for job_id in cut:
        CUT_JOBS[job_id] = None
    if cut:
        stopped = await asyncio.gather(*(asyncio.to_thread(_cut_job, job_id) for job_id in cut),
                                       return_exceptions=True)
        for job_id, outcome in zip(cut, stopped):
            if isinstance(outcome, BaseException):
                LOG.warn("workspace_job_cut_failed", request_id=job_id, cause=type(outcome).__name__)
        pending = [task for task in list(tasks) if not task.done()]
        if pending:
            await asyncio.wait(pending, timeout=RELEASE_WAIT_S if release_wait is None else release_wait)
    left = list(RUNNING_RECEIPTS.items())
    # A design still waiting for its reply dies with this process: said now, with its true
    # reason, not half an hour later as an unknown end that uses one of the member's designs.
    ended, *_ = await asyncio.gather(
        asyncio.gather(*(asyncio.to_thread(OD.let_go, *design) for design in OD.unfinished())),
        *(_release_receipt(job_id, store, project_id) for job_id, (store, project_id) in left))
    marked = sum(1 for job_id in set(cut) | {job_id for job_id, _ in left} if CUT_JOBS.get(job_id)) + sum(ended)
    LOG.info("workspace_drain_finished", by=DRAIN["by"], cut=len(cut), marked=marked,
             designs_ended=sum(ended), local_designs=len(OD.pending()), unwritten=len(RUNNING_RECEIPTS), seconds=round(time.monotonic() - DRAIN["since"], 1))
    return marked


def _release_unknown(store, project_id, row):
    """A dead job (_dead) whose outcome this process does not hold, marked FAILED
    with PROVIDER_OUTCOME_UNKNOWN by acs_release_dead_job. None when nothing was
    released, also before that function is applied (PostgREST 404, PGRST202):
    the 35-minute release is then the way on, as before."""
    try:
        released = store._request("POST", "/rest/v1/rpc/" + STORE.DEAD_JOB_RPC,
                                  {"p_project": project_id, "p_job": row["id"], "p_worker": WORKER_ID})
    except PlanError as exc:
        if exc.code != "DEAD_JOB_RELEASE_MISSING":
            LOG.warn("workspace_dead_job_unreleased", request_id=row["id"], error_code=str(exc.code)[:80])
        return None
    if type(released) is not int or released < 1:
        return None
    UNDELIVERED.pop(row["id"], None)
    LOG.info("workspace_dead_job_released", request_id=row["id"])
    return dict(row, state="FAILED", error_code="PROVIDER_OUTCOME_UNKNOWN",
                finished_at=datetime.now(timezone.utc).isoformat())


def _release_dead(store, project_id, row):
    """End a dead job (_dead): its own receipt, else an unknown outcome."""
    return _deliver_lost(store, project_id, row) or _release_unknown(store, project_id, row)


def _own_dead_job(store, project_id):
    """The project's RUNNING job when it is a dead job of this process, else None."""
    try:
        rows = store._request("GET", "/rest/v1/acs_workspace_jobs?project_id=eq." + project_id
                              + "&state=eq.RUNNING&select=id,state,worker_id,created_at,"
                              "checkpoint_kind:checkpoint->>kind&limit=1")
    except PlanError:
        rows = None
    row = rows[0] if isinstance(rows, list) and rows and isinstance(rows[0], dict) else None
    if row is None:
        # Another member's job is not readable here (the table's RLS), but this
        # process knows the jobs it ran; acs_release_dead_job checks the rest.
        job_id = next((j for j, lost in list(UNDELIVERED.items()) if lost["project_id"] == project_id), None)
        row = {"id": job_id, "state": "RUNNING", "worker_id": WORKER_ID} if job_id else None
    return row if _dead(row, project_id) else None


def _free_project(store, project_id):
    """End the project's RUNNING job if no worker can still finish it. True when it was ended."""
    dead = _own_dead_job(store, project_id)
    return bool((dead and _release_dead(store, project_id, dead)) or _release_stale(store, project_id))


def busy(store, project_id):
    """Is a job at work in this project? One a crashed server left behind does not count, for the
    free commands that wait for a job's end as for a new paid start."""
    return bool(_running_job(store, project_id)) and not _free_project(store, project_id)


def _require_quota(decision):
    if decision.get("degraded"):
        raise PlanError("STORE_UNAVAILABLE", "تعذّر التحقق من حصة التوليد. حاول لاحقًا.")
    if not decision.get("allowed"):
        wait = decision.get("retry_after", 60)
        message = edit_day_message(wait) if decision.get("scope") == "edit_day" else RL.refusal_message(decision)
        raise E.AcsApiError(E.ACS_RATE_LIMITED, message, retryable=True, retry_after=wait)


def _unlimited_tester(store, actor_id):
    return (isinstance(store, STORE.SupabasePlanStore)
            and store.is_unlimited_project_tester(actor_id) is True)


def _is_tester_edit(store, actor_id, action):
    return (action == "chat_edit" and isinstance(store, STORE.SupabasePlanStore)
            and store.is_project_tester(actor_id) is True)


def _job_limits(store, actor_id, kind, allowance, *, tester_edit=False):
    """Return the limits to spend atomically, or check the local development store."""
    # SIGTERM may have arrived while reserving money or reading allowances.
    # The local path below consumes quota immediately.
    _refuse_while_draining()
    limiter = RL.default_limiter()
    identity = "actor:" + actor_id
    if isinstance(store, STORE.SupabasePlanStore) and store.uses_server_writes():
        pilot = _unlimited_tester(store, actor_id)
        _refuse_while_draining()
        decision, limits = limiter.probe_job(identity, kind, allowance, tester_edit=tester_edit,
                                             unlimited_tester=pilot)
        _require_quota(decision)
        if kind == "edit" and not pilot and not DESIGNER.unlimited(actor_id):
            limits["edit_day"] = edit_day_limit()
        return limits
    _require_quota(limiter.check(identity, kind, store=store,
                                 **({"allowance": allowance} if allowance else {})))
    return None


def _designer_job_limits(store, actor_id, allowance):
    limits = _job_limits(store, actor_id, "gen", allowance)
    if limits is not None and not DESIGNER.design_trial_exempt(store, actor_id):
        limits["design_trial"] = DESIGNER.trial_admission()
    return limits


async def _trial_balance(store, actor_id, enabled, limit):
    """Best-effort display only. A slow counter cannot block opening a plan."""
    if not enabled or limit is None:
        return {}
    try:
        usage = await asyncio.wait_for(
            asyncio.to_thread(DESIGNER.trial_usage, store, actor_id, preview=True), STORE.TRIAL_PREVIEW_TIMEOUT_S)
    except (PlanError, TimeoutError) as exc:
        LOG.warn("trial_balance_unavailable", error_code=getattr(exc, "code", "PREVIEW_TIMEOUT"))
        return {"designer_remaining": None}
    if usage is None:
        return {}
    return {"designer_remaining": max(0, limit - usage["used"] - usage["pending"]),
            "designer_pending": usage["pending"]}


_DESIGN_OPENING = "يجري بدء تصميم آخر لحسابك. لم يُحتسب هذا الطلب. حاول بعد قليل."


def _server_start_job(store, row, limits):
    result = store.start_job(row, limits)
    rows, answer = result.get("rows"), result.get("decision")
    if rows != [] and rows != [{"id": row["id"], "state": "RUNNING"}]:
        raise PlanError("STORE_UNAVAILABLE", "لم يصل تأكيد حفظ المهمة، فلم تبدأ. أعِد المحاولة بعد قليل.")
    if limits is not None and (rows or answer is not None):
        if not isinstance(answer, dict) or answer.get("allowed") is not bool(rows):
            raise PlanError("STORE_UNAVAILABLE", "لم يصل تأكيد حصتك من المهام، فلم تبدأ. أعِد المحاولة بعد قليل.")
        if not rows and "design_trial" in limits and row["resume_command"]["action"] == "design":
            # The transaction refused the insert before spending a rate window.
            # An unconfirmed start can still fail and return its slot.
            if answer.get("scope") == "design_pending":
                raise PlanError("GENERATION_BUSY", _DESIGN_OPENING)
            if answer.get("scope") == "design_trial":
                raise PlanError("DESIGNER_ACCOUNT_DAILY_LIMIT", DESIGNER.message("DESIGNER_ACCOUNT_DAILY_LIMIT"))
        kind = "edit" if row["resume_command"]["action"] in EDIT_ACTIONS else "gen"
        try:
            _require_quota(RL.default_limiter().record_job("actor:" + row["created_by"], kind, limits, answer))
        except RL.SharedStoreUnavailable:
            raise PlanError("STORE_UNAVAILABLE", "تعذّر التحقق من حصة التوليد. حاول لاحقًا.") from None
    return rows


def _insert_job(store, project_id, row, limits=None):
    """Write a RUNNING job row. The database admits one RUNNING row per project
    across every server instance; a row left by a dead worker is released once
    (at once when the worker was this process's, else after its deadline) and
    the write retried, otherwise the project is busy."""
    for attempt in (0, 1):
        # The shared path only spends quota at the insert. Check here even on
        # retry after a stale lease, as the probe and reference reads took time.
        # A reused reading already saved its revision and must keep its receipt.
        if limits is not None:
            _refuse_while_draining()
        try:
            if isinstance(store, STORE.SupabasePlanStore) and store.uses_server_writes():
                return _server_start_job(store, row, limits)
            return store._request("POST", "/rest/v1/acs_workspace_jobs?on_conflict=id", row,
                                  prefer="resolution=ignore-duplicates,return=representation")
        except PlanError as exc:
            if exc.code != "GENERATION_IN_PROGRESS":
                raise
            if attempt:
                raise PlanError("GENERATION_IN_PROGRESS", IN_PROGRESS_MESSAGE) from None
            if not _free_project(store, project_id):
                raise PlanError("GENERATION_IN_PROGRESS", IN_PROGRESS_MESSAGE) from None


def _id(value):
    try:
        if not isinstance(value, str) or str(uuid.UUID(value)) != value:
            raise ValueError()
    except ValueError:
        raise PlanError("INVALID_IDENTITY", "معرّف الطلب غير صالح.") from None
    return value


def _job_query(project_id, job_id):
    return "/rest/v1/acs_workspace_jobs?project_id=eq." + project_id + "&id=eq." + job_id


def _read_job(store, project_id, job_id):
    rows = store._request("GET", _job_query(project_id, job_id))
    if not isinstance(rows, list) or len(rows) > 1:
        raise PlanError("STORE_UNAVAILABLE", "تعذّر قراءة حالة المهمة. حدّث الصفحة وأعِد المحاولة.")
    return rows[0] if rows else None


def _resume_successor(store, project_id, actor_id, source_id):
    """Look for a committed child receipt, never a reservation or a denied start.
    The partial unique index also arbitrates simultaneous inserts by two servers."""
    rows = store._request("GET", "/rest/v1/acs_workspace_jobs?project_id=eq." + project_id
                          + "&created_by=eq." + actor_id + "&resume_command->>resume_job_id=eq." + source_id
                          + "&select=id&limit=1")
    if not isinstance(rows, list) or (rows and (not isinstance(rows[0], dict) or not rows[0].get("id"))):
        raise PlanError("STORE_UNAVAILABLE", "تعذّر التحقق من حالة الاستئناف. حدّث الصفحة وأعِد المحاولة.")
    return rows[0]["id"] if rows else None


async def _current_job_view(store, project_id, actor_id, row):
    # A replay of the initial command and a poll must show the same saved
    # decision, including on another worker after a lost response.
    kept = SERVICE.generated_version(row) is not None
    if kept or SERVICE.proposal_of(row) is not None:
        ws = await asyncio.to_thread(SERVICE.workspace, store, project_id, actor_id)
        saved = SERVICE.saved_by(ws, row["id"])
        if kept and saved is None and ws.head == row.get("expected_head"):
            # No newer version kept it out, only a store that was away: saved now, nothing to choose.
            row = await asyncio.to_thread(_finished_late, store, project_id, row, row)
        row = dict(row, adopted_revision_id=saved, superseded=ws.head != row.get("expected_head"))
    result = _job_view(await asyncio.to_thread(DESIGNER.with_files, store, project_id, row))
    if result["job"]["can_resume"]:
        child = await asyncio.to_thread(_resume_successor, store, project_id, actor_id, row["id"])
        if child:
            result["job"].update(can_resume=False, resumed_by=child,
                                 error_message="سبق استئناف هذه المهمة. افتح أحدث حالة للمشروع للمتابعة.")
    return result


async def _reattach_job(store, project_id, actor_id, job_id, fingerprint, *, local=True):
    """A concurrent request may only read its own matching receipt. The first
    request owns the hold even before it has inserted the job. Sharing that hold
    could count quota twice or release it while a different worker is spending."""
    event = ADMITTING.get((project_id, job_id)) if local else None
    if event is not None:
        try:
            await asyncio.wait_for(event.wait(), timeout=5)
        except asyncio.TimeoutError:
            pass
    prior = await asyncio.to_thread(_read_job, store, project_id, job_id)
    if not prior:
        raise PlanError("GENERATION_IN_PROGRESS",
                        "لم يتأكد بدء المهمة الأولى بعد. حدّث حالة المشروع قبل المتابعة. لم يبدأ طلب إضافي.")
    if prior.get("input_hash") != fingerprint:
        raise PlanError("STALE_REVISION", "معرّف المهمة مستخدم لطلب مختلف. لم يبدأ طلب إضافي.")
    return await _current_job_view(store, project_id, actor_id, prior)


def _reuse_design_reading(store, project_id, actor_id, command, options, job_id, fingerprint):
    """A designer run that would read a file this owner's earlier run read for the
    same request: that run's saved design, as this project's new revision and a
    finished job of no session (no paid call, not one of the day's designs).
    None when there is none, or it cannot be saved here (the paid run goes ahead)."""
    prior = SOURCES.prior_reading(store, project_id, actor_id, command, options, "design", DESIGNER.plan_options)
    if prior is None:
        return None
    stated = command.get("requirements") if isinstance(command.get("requirements"), list) else []
    try:
        revision_id = SERVICE.admit_prior_reading(
            store, project_id, actor_id, command, prior,
            note=SOURCES.REUSED_READING + " · " + SERVICE.adoption_marker(job_id),
            requirements=lambda building: DESIGNER.D.requirements_for(building, stated, command.get("brief") or "",
                                                                      command.get("typed_lines")))
    except PlanError as exc:
        if exc.code in SERVICE.REUSE_STOP_CODES:
            raise
        return None
    row = {"id": job_id, "project_id": project_id, "created_by": actor_id, "input_hash": fingerprint,
           "expected_head": command.get("expected_head"), "worker_id": WORKER_ID, "state": "RUNNING",
           "resume_command": dict(command, action="design"), "phase": "SAVING", "provider_calls": 0,
           "checkpoint": {"kind": DESIGNER.KIND, "session_id": None,
                          "reused_reading": {k: prior.get(k) for k in
                                             ("project_id", "job_id", "revision_id", "created_at", "same_project")}}}
    inserted = _insert_job(store, project_id, row)
    if not isinstance(inserted, list) or not inserted:
        raise PlanError("STORE_UNAVAILABLE", "لم يصل تأكيد حفظ المهمة، فلم تبدأ. أعِد المحاولة بعد قليل.")
    done = {"state": "SUCCEEDED", "revision_id": revision_id, "finished_at": datetime.now(timezone.utc).isoformat()}
    store._request("PATCH", _job_query(project_id, job_id), done)
    return dict(row, **done)


def _public_progress(progress):
    """The job's progress as the page reads it: its counts, without the server's
    measurement of tokens, cost and phase times (FB-03)."""
    if isinstance(progress, dict) and "measure" in progress:
        return {k: v for k, v in progress.items() if k != "measure"}
    return progress


def _job_view(row):
    state = row.get("state")
    original = row.get("resume_command") or {}
    can_restart = isinstance(original,dict) and original.get('action') == 'generate' and not original.get('source_id')
    reading = isinstance(original, dict) and original.get("action") == "read_brief"
    failed = state in {"FAILED", "INTERRUPTED", "CANCELLED"}
    chat = isinstance(original, dict) and original.get("action") == "chat_edit"
    view = {"ok": True, "job": {"id": row["id"], "state": state,
        "revision_id": row.get("revision_id"), "reference_revision_id": row.get("expected_head"),
        "error_code": row.get("error_code"),
        "error_message": WORDS.reason(row) if failed else None,
        "phase": row.get("phase"), "progress": _public_progress(row.get("progress")),
        # When the job was created: the page's clock counts from it on every device
        # and every reopening, not from when the page was opened (launch test 2026-12-02).
        "created_at": row.get("created_at"),
        "provider_calls": row.get("provider_calls", 0),
        "can_resume": not reading and bool(row.get("checkpoint") or can_restart) and state == "FAILED" and _resumable_failure(row.get("error_code"), row.get("checkpoint")) and not row.get("resumed_by"),
        "choice": None if reading else _choice(row),
        "storage": "supabase", "automatic_resubmission": False}}
    kind = _kind_of(row)
    if kind:
        view["job"]["kind"] = kind
    if failed and row.get("error_code") == SERVER_RESTART and not DESIGNER.is_designer(row):
        # D4-05: a job a deploy cut. An edit or a reading keeps no stages: it is sent
        # again. A generation with saved stages is resumed; without them, sent again.
        if chat or reading:
            view["job"]["can_resume"] = False
        else:
            view["job"]["error_message"] = _restart_message(row, view["job"]["can_resume"])
    if failed and SERVICE.unchanged_outcome(row):
        view["job"]["outcome"] = SERVICE.unchanged_outcome(row)
    kept = SERVICE.proposal_of(row)
    if failed and kept is not None:
        shown = SERVICE.public_proposal(kept["proposal"])
        if shown is not None:
            view["job"]["proposal"] = dict(shown, adopted_revision_id=row.get("adopted_revision_id"))
            decision = SERVICE.size_decision(row)
            if decision:
                target = view["job"]
                target.update(decision=decision, can_resume=False)
                if decision["state"] == "RESOLVED":
                    target.update(state="SUCCEEDED", revision_id=row["adopted_revision_id"],
                                  error_code=None, error_message=None)
                elif decision["state"] == "SUPERSEDED":
                    target.update(error_code="STALE_REVISION", proposal=None,
                                  error_message="تغيّرت النسخة بعد عرض هذا المقاس. افتح آخر نسخة لمراجعة التعديل.")
                elif "requested_area_m2" in decision:
                    target["error_message"] += (
                        " مساحة الغرفة المطلوبة %g م² والمقترحة %g م²."
                        % (decision["requested_area_m2"], decision["proposed_area_m2"]))
                    if decision["shortfall_m2"]:
                        target["error_message"] += " النقص %g م²." % decision["shortfall_m2"]
    if reading:
        # A brief read saves no revision: its receipt carries the validated program.
        view["job"]["kind"] = "read_brief"
        checkpoint = row.get("checkpoint") if isinstance(row.get("checkpoint"), dict) else {}
        if state == "SUCCEEDED" and checkpoint.get("kind") == "brief_program":
            view["job"]["program"] = BRIEF.usable(checkpoint.get("program"))
        elif state == "SUCCEEDED" and checkpoint.get("kind") == "brief_facts":
            import acs_facts_read as FR
            view["job"].update(FR.shown(checkpoint))
    if DESIGNER.is_designer(row):
        view["job"]["kind"] = "design"
        view["job"]["can_resume"] = False
        view["job"]["notices"] = DESIGNER.notices(row)
        # Its session wrote files the owner can still download, whatever became of
        # it: as many as the run's end counted (live QA 2026-11-30: «files: true»
        # with an empty list); a job from before that count says it had a session.
        checkpoint = row.get("checkpoint") or {}
        if checkpoint.get("provider") in ("openai", "anthropic"):
            # The page needs of it only how the design is made: one request answered here,
            # whichever service it asks, or a managed session.
            view["job"]["provider"] = ("openai" if DESIGNER.by_text(row)
                                       else checkpoint["provider"])
        counted = checkpoint.get("files")
        view["job"]["files"] = counted > 0 if type(counted) is int else bool(checkpoint.get("session_id"))
        if DESIGNER.files_withheld(row):
            view["job"]["files"] = False     # a design of a type closed during the trial (FB-01, S1)
        # Audit UXD-09: the failure card says whether this run used one of the account's designs.
        view["job"]["counted"] = DESIGNER.counts_as_design(row)
    elif not reading and needs_repair(row):
        # FB-15: the draft is saved and its review blocks it. Said plainly with what
        # blocks it and what to do; no paid resume is offered, and the attempt is not
        # counted against the account's generation limit.
        blocking = blocking_of(row.get("progress"))
        view["job"].update(outcome=SERVICE.NEEDS_REPAIR_OUTCOME, can_resume=False, counted=False,
                           blocking=blocking, blocking_total=blocking_total_of(row.get("progress"), blocking),
                           error_message=SERVICE.NEEDS_REPAIR_MESSAGE
                           + (" " + UNMET_DETERMINISTIC_MESSAGE if unmet_deterministic(row) else ""),
                           next=NEEDS_REPAIR_NEXT + (" " + NEEDS_REPAIR_DECIDE
                                                     if any(b.get("decision") and not b.get("asked")
                                                            for b in blocking) else ""))
    elif not reading and state == "FAILED" and unmet_deterministic(row):
        # FB-41: a storey or plot count the layout misses and no repair can change
        # (acs_residential_generation.DETERMINISTIC_METRICS): a resume would pay for
        # the same finding again, so it is not offered; the message says what to change.
        view["job"].update(can_resume=False, error_message=UNMET_DETERMINISTIC_MESSAGE)
    elif not reading and state == "FAILED" and _beyond_quick(row):
        # A resume could only add the calls left under the cap: never enough
        # to finish, so it is not offered. The full designer is (where enabled).
        view["job"].update(can_resume=False, beyond_quick=True, error_message=BEYOND_QUICK_MESSAGE)
    if view["job"]["choice"] and view["job"]["choice"]["adopted_revision_id"]:
        view["job"]["error_message"] = "حُفظت نتيجة طلبك كنسخة جديدة. النسخة التي كانت قبلها محفوظة في سجل النسخ ويمكن استعادتها."
    if state == "FAILED" and view["job"]["error_code"]:
        view["job"]["way"] = WORDS.way(row, can_resume=view["job"]["can_resume"])
    return view


RESTART_RESUME_MESSAGE = ("توقف التوليد قبل أن يكتمل لأن الخادم أُعيد تشغيله لتحديثه. احتُفظ بالمراحل التي اكتملت، "
                          "ونسختك كما هي؛ استأنف المراحل المحفوظة لإكمال ما بقي.")
RESTART_AGAIN_MESSAGE = ("توقف التوليد قبل أن يكتمل لأن الخادم أُعيد تشغيله لتحديثه، فلم تُحفظ نسخة ونسختك كما هي. "
                         "أرسل الطلب مرة أخرى بالوصف نفسه؛ لا يلزمك تغيير شيء.")
RESTART_READ_RESUME_MESSAGE = ("توقفت قراءة المخطط قبل أن تكتمل لأن الخادم أُعيد تشغيله لتحديثه. احتُفظ بالمراحل "
                               "التي اكتملت والملف محفوظ؛ استأنفها لإكمال القراءة.")
RESTART_READ_AGAIN_MESSAGE = ("توقفت قراءة المخطط قبل أن تكتمل لأن الخادم أُعيد تشغيله لتحديثه، فلم تُحفظ نسخة. "
                              "الملف محفوظ؛ أعد قراءة المخطط ولا يلزمك رفعه من جديد.")


def _restart_message(row, resumable):
    """A generation or a plan reading a deploy cut (SERVER_RESTART): what happened,
    what was kept, the next step, and what it used."""
    if _kind_of(row) == "read_plan":
        text = RESTART_READ_RESUME_MESSAGE if resumable else RESTART_READ_AGAIN_MESSAGE
    else:
        text = RESTART_RESUME_MESSAGE if resumable else RESTART_AGAIN_MESSAGE
    return text + SERVICE.spent_text(row.get("provider_calls"))


def _choice(row):
    """Explicit owner choice for a generated version kept after a newer revision."""
    kept = SERVICE.generated_version(row)
    if kept is None:
        return None
    building = kept["building"]
    floors = building.get("floors") if isinstance(building.get("floors"), dict) else {}
    return {"kind": "generated_version", "options": ["keep_edit", "use_generated"],
            "current_head": kept.get("current_head"), "adopted_revision_id": row.get("adopted_revision_id"),
            "generated_summary": {"levels": len(building.get("levels") or []),
                                  "rooms": sum(len(f.get("rooms") or []) for f in floors.values() if isinstance(f, dict))}}


def _read_brief(store, project_id, actor_id, command, *, on_progress=None):
    """One validated brief read: (checkpoint, provider_calls). Writes no revision. Of a reading into facts,
    the reply as it came and its calls: _facts_receipt checks it."""
    if command.get("facts"):
        import acs_facts_read as FR
        return FR.asked(command, on_progress=on_progress)
    program, calls = BRIEF.read_and_check(command, on_progress=on_progress)
    return {"kind": "brief_program", "program": program}, calls


async def _facts_receipt(actor_id, command, raw, calls):
    """The reply of a reading into facts, held to his text: (checkpoint, provider_calls)."""
    import acs_facts_read as FR
    try:
        found = await _in_turn(actor_id, "check_facts", command["brief"], raw, command.get("building_type"), paid=True)
    except PlanError as exc:
        raise FR.refusal("FACTS_TOO_LONG") if exc.code == "DESCRIPTION_TOO_LONG" else exc
    if found is None:
        raise FR.refusal("FACTS_UNREADABLE")
    return FR.receipt(command, *found), calls


async def _read_before(store, project_id, actor_id, command):
    """The same words read before in this project by this account: that job, its reply checked again
    with the type chosen now. No job, no count and no money. None: it is read. The answer is whole and its
    job has ended, so nobody polls it: that job's own view keeps the type it was read with."""
    import acs_facts_read as FR
    row = await asyncio.to_thread(FR.stored, store, project_id, actor_id, FR.key(command["brief"]))
    if row is None:
        return None
    try:
        _, reading = await _in_turn(actor_id, "check_facts", command["brief"], row["checkpoint"]["reply"],
                                    command.get("building_type"))
        view = _job_view(dict(row, checkpoint=dict(row["checkpoint"], reading=reading)))
    except PlanError:           # busy, or too long for now: said, never paid for a second time
        raise
    except Exception as exc:  # noqa: BLE001 — a receipt that cannot be read is no reading
        LOG.warn("facts_receipt_unread", request_id=str(row.get("id"))[:40], error_class=type(exc).__name__)
        return None
    view["job"].update(reused=True, provider_calls=0)
    return view


def _worst_cents(command):
    """The most the one request of a reading into facts can cost."""
    import acs_facts_read as FR
    return FR.plan(command["brief"])["worst_cents"]


async def _told(project_id, actor_id, command, start):
    """Run a paid start (``start``, its coroutine), known by its job's id from the first moment."""
    now = time.monotonic()
    over = [key for key, (under_way, *_) in STARTS.items() if not under_way]
    for key in over:
        if now - STARTS[key][2] > STARTS_KEPT_S or len(STARTS) >= STARTS_KEPT:
            del STARTS[key]
    key = project_id, actor_id, str(command.get("job_id"))[:64]
    entry = STARTS.setdefault(key, [0, None, now, None])
    entry[0] += 1
    entry[1] = entry[3] = None
    try:
        return await start
    except PlanError as exc:
        entry[1], entry[3] = HTTP.plan_error_message(str(exc.code), exc), str(exc.code)
        raise
    except E.AcsApiError as exc:
        entry[1], entry[3] = exc.message, str(exc.code)
        raise
    except Exception:
        entry[1] = "تعذّر بدء طلبك بسبب عطل عندنا، فلم يبدأ شيء. أرسله مرة أخرى بعد قليل."
        raise
    finally:
        entry[0] -= 1
        entry[2] = time.monotonic()
        if not entry[0] and entry[1] is None:
            STARTS.pop(key, None)


def _no_such_job(project_id, actor_id, job_id):
    """Why a job asked about has no row: still being admitted here, refused here, or never received."""
    under_way, refusal, when, code = STARTS.get((project_id, actor_id, job_id)) or (0, None, 0, None)
    again = code in SENT_AGAIN and time.monotonic() - when < SENT_AGAIN_S
    if again and not under_way:                            # true whether the page that sent it still tries or was closed
        return PlanError("START_BEING_ADMITTED", "%s ولم يبدأ بعد. إن توقفت إعادة المحاولة (أُغلقت الصفحة التي أرسلته مثلًا) فسيُتاح لك الإرسال هنا خلال نحو دقيقة. لا ترسل طلبًا جديدًا الآن." % (
            "طلبك ينتظر دوره" if code == "SPEND_DAILY_CAP_REACHED" else "وصل طلبك إلى الخادم"))
    if under_way or (project_id, job_id) in ADMITTING:
        return PlanError("START_BEING_ADMITTED", "وصل طلبك إلى الخادم، ونجهّزه الآن. لا ترسل طلبًا جديدًا.")
    if refusal:
        return PlanError("START_REFUSED", refusal)
    return PlanError("REVISION_NOT_FOUND", "المهمة غير متاحة لهذا الحساب والمشروع.")


def _action_of(names):
    action = names.get("action")
    return action[:40] if isinstance(action, str) else None


def _log_legacy_layout(scope, names):
    """The page asks for the approved 3D file in its legacy layout only after its
    viewer could not read the compact one (ui/connected-workspace.mjs exportFile).
    The second request hides that from the member; this line is how the operator
    learns that a compact file failed somewhere."""
    LOG.warn("approved_3d_legacy_layout_served", request_id=HTTP._request_id(scope), action=_action_of(names),
             project=str(names.get("project_id") or "")[:8] or None)


def _log_refusal(scope, names, code, status):
    """One line per refused or failed workspace request (audit 2026-11-29: the
    designer start that failed at 23:48 left only the access line). A client's
    own mistake is info; anything the operator must look at is warn or error."""
    if code in {"GENERATION_BUSY", "UPLOAD_BUSY", "STATE_BUSY"}:
        level = "warn"
    elif code in {"START_BEING_ADMITTED", "START_REFUSED"}:      # an answer about a start, asked again every few seconds
        level = "info"
    else:
        level = "error" if status >= 500 else "warn" if status in (401, 403, 409, 429) else "info"
    getattr(LOG, level)("workspace_refused", request_id=HTTP._request_id(scope), action=_action_of(names),
                        project=str(names.get("project_id") or "")[:8] or None, error_code=str(code)[:80], status=status)


EDIT_ACTIONS = ("chat_edit", "read_brief")
EDIT_DAY = 60


def edit_day_limit():
    """Chat edits and brief reads one account may start in 24 h (ACS_RL_EDIT_DAY)."""
    return RL.env_int("ACS_RL_EDIT_DAY", EDIT_DAY, minimum=1)


def _edit_day_wait(store, actor_id, now=None):
    """Audit SC-04: edits had only an hourly limit, so one account could spend the
    server's whole daily cap on them. Counted from the account's own job rows (its
    RLS), as the designer's daily count is. Returns the seconds to wait, or None.
    When the rows cannot be read, the hourly and server limits stand alone, as they
    do when the shared counters do not answer."""
    if DESIGNER.unlimited(actor_id) or _unlimited_tester(store, actor_id):
        return None
    limit, now = edit_day_limit(), now or datetime.now(timezone.utc)
    since = (now - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        # D4-05: an edit or a reading a deploy cut (SERVER_RESTART) is not counted.
        rows = store._request("GET", "/rest/v1/acs_workspace_jobs?created_by=eq." + actor_id
                              + "&resume_command->>action=in.(" + ",".join(EDIT_ACTIONS) + ")&created_at=gte." + since
                              + "&or=(error_code.is.null,error_code.neq." + SERVER_RESTART + ")"
                              + "&select=created_at&order=created_at.asc&limit=" + str(limit))
    except Exception as exc:  # noqa: BLE001 — the other limits still hold
        rows = exc
    if not isinstance(rows, list):
        LOG.warn("workspace_edit_day_unchecked", error_class=type(rows).__name__[:60])
        return None
    if len(rows) < limit:
        return None
    try:
        oldest = datetime.fromisoformat(str(rows[0].get("created_at")).replace("Z", "+00:00"))
        return max(60, min(86400, int((oldest + timedelta(days=1) - now).total_seconds())))
    except (AttributeError, TypeError, ValueError):
        return 3600


def edit_day_message(wait):
    hours = max(1, math.ceil(wait / 3600))
    return ("بلغت حد اليوم للتعديل بالكتابة وقراءة الوصف (%d في 24 ساعة). يمكنك المتابعة بعد نحو %s."
            % (edit_day_limit(), "ساعة" if hours == 1 else "ساعتين" if hours == 2 else "%d ساعات" % hours if hours <= 10 else "%d ساعة" % hours))


class WorkspaceMiddleware:
    def __init__(self, app):
        self.app = app
        self.tasks = PAID_TASKS

    async def _finish(self, store, project_id, actor_id, command):
        payload = {"state": "FAILED", "error_code": "GENERATION_FAILED"}
        spent, unsure = {}, None
        # FB-03: what the job spent and when each phase ran, stored with the job
        # under progress["measure"] (the page never sees it: _job_view). A resumed
        # job's first phase is the one its first event names. A chat edit has no
        # phase of its own: its whole time is recorded as its edit, and the
        # default phase its provider-call counts carry (acs_workspace_progress.
        # spent) does not move it.
        editing = command.get("action") == "chat_edit"
        measure = USAGE.JobMeasure("EDITING" if editing else None if command.get("resume_job_id")
                                   else "UNDERSTANDING")
        held = JOB_HOLDS.get(command["job_id"])
        if held is not None:
            held["measure"] = measure
        counts, unmet, blocking, blocking_total = {}, [], [], [0]
        # Whether the job holds saved stages (a resume starts from its source's), for the log of a cut.
        staged = [bool(command.get("resume_job_id"))]
        restarted = False
        try:
            execute = {"chat_edit": SERVICE.chat_and_save, "read_brief": _read_brief}.get(command["action"], SERVICE.generate_and_save)
            def progress(event):
                if isinstance(event, dict) and isinstance(event.get("spend_ask"), dict):
                    # FB-02: asked before each AI request; False: not sent.
                    return _spend_gate(store, held, measure)
                if isinstance(event, dict) and isinstance(event.get("usage"), dict):
                    measure.usage(event["usage"])   # written with the next phase event and the receipt
                    if held is not None:
                        _answered(held, event["usage"])
                    # FB-02 (D4-39): one line per AI request, with its path and cost.
                    call = event["usage"]
                    LOG.info("spend_call", request_id=command["job_id"], path=_spend_path(command),
                             kind=str(call.get("kind") or "")[:40] or None,
                             cost_usd=call.get("cost_usd") if isinstance(call.get("cost_usd"), (int, float)) else None,
                             paid_requests=call.get("paid_requests") if type(call.get("paid_requests")) is int else None,
                             price_basis=str(call.get("price_basis") or "")[:20] or None)
                    # FB-02: the spend so far, kept by the ledger with the server's key,
                    # so a crash settles from it and never below it.
                    cents = SPEND.measured_cents(measure.view()) if held is not None else None
                    if cents is not None and cents > held.get("reported", 0):
                        held["reported"] = cents
                        SPEND.report(store, held["hold"], cents, 0, path=held["path"])
                    return
                if isinstance(event, dict) and isinstance(event.get("refused"), dict):
                    # A text service refused our key, our credit or our rate: the owner is told.
                    told = event["refused"]
                    if type(told.get("status")) is int:
                        import acs_openai
                        acs_openai.heard(str(told.get("provider")), told["status"], str(told.get("kind") or ""))
                    return
                if isinstance(event, dict) and isinstance(event.get("unmet"), list):
                    # FB-41: the findings a kept layout did not clear, for the receipt and the log.
                    unmet[:] = unmet_of({"unmet": event["unmet"]})
                    return
                if not isinstance(event, dict) or event.get("phase") not in PHASES:
                    return
                if not editing:
                    measure.phase(event["phase"])
                counts.clear()
                counts.update({k:v for k,v in event.items()
                               if k in {"completed", "total"} and type(v) is int and v >= 0})
                update = {"phase":event["phase"], "progress":dict(counts, measure=measure.view())}
                if type(event.get("provider_calls")) is int:
                    update["provider_calls"] = spent["provider_calls"] = event["provider_calls"]
                if isinstance(event.get("checkpoint"), dict):
                    update["checkpoint"] = event["checkpoint"]
                    staged[0] = True
                try:
                    store._request("PATCH", _job_query(project_id, command["job_id"]), update)
                except PlanError as exc:
                    # Progress is advisory and cumulative: the next event rewrites
                    # counts and the latest checkpoint. A transient store failure
                    # must not kill a worker that may already have paid provider
                    # requests. Authorization failures still stop the job.
                    if exc.code != "STORE_UNAVAILABLE":
                        raise
                    LOG.warn("workspace_progress_write_failed", request_id=command["job_id"], error_code=exc.code)
            # Chat edits spend provider requests too; their counts must reach the receipt.
            rid = await asyncio.to_thread(execute, store, project_id, actor_id, command, on_progress=progress)
            if command["action"] == "read_brief" and command.get("facts"):
                rid = await _facts_receipt(actor_id, command, *rid)
            payload = {"state": "SUCCEEDED", "revision_id": rid, "error_code": None}
            if command["action"] == "read_brief":
                # What was read is the receipt's result; no revision is written.
                payload.update(revision_id=None, checkpoint=rid[0], provider_calls=rid[1])
                spent.pop("provider_calls", None)
        except TimeoutError:
            payload["error_code"] = E.ACS_TIMEOUT
        except (PlanError, E.AcsApiError) as exc:
            payload["error_code"] = str(exc.code)[:80]
            if isinstance(getattr(exc, "unmet", None), list):
                unmet[:] = unmet_of({"unmet": exc.unmet})
            if isinstance(exc, SERVICE.PlanNeedsRepair):
                # FB-15: the draft is saved and its review still blocks it: the job ends
                # «needs repair» (FAILED with its revision), never SUCCEEDED.
                payload["revision_id"] = exc.revision_id
                blocking[:] = blocking_of({"blocking": exc.blocking})
                blocking_total[0] = max(len(blocking), int(getattr(exc, "total", 0) or 0))
            if isinstance(exc, (SERVICE.GeneratedVersionConflict, ChatEditProposedSize)):
                payload["checkpoint"] = exc.checkpoint()
            elif (isinstance(exc, ChatEditUnchanged)
                  or command["action"] == "chat_edit" and isinstance(exc, GeometryRefused)) and exc.checkpoint():
                # The model's reason for leaving the plan as it was, or what stopped the
                # drawing of his edit, for the owner's message; best effort, the code alone still says it.
                try:
                    await asyncio.to_thread(store._request, "PATCH", _job_query(project_id, command["job_id"]),
                                            {"checkpoint": exc.checkpoint()})
                except Exception:
                    pass
        except Exception as exc:
            from acs_generation_job import JobRejected, JobError
            payload["error_code"] = "GENERATION_BUSY" if isinstance(exc, JobRejected) else "GENERATION_WORKER_FAILED" if isinstance(exc, JobError) else "GENERATION_FAILED"
            restarted = _cut_by_restart(command["job_id"], exc)
            if not restarted:     # a worker the server stopped is no fault to look into
                LOG.error("workspace_worker_failed", request_id=command["job_id"], error_class=type(exc).__name__,
                          error_code=payload["error_code"], **_failure_fields(exc))
        if (payload["state"] == "FAILED" and not payload.get("revision_id") and getattr(store, "patience_s", 0)
                and command["action"] != "read_brief"):
            # Paid for: what it left is looked for before it is called a failure.
            row = {"id": command["job_id"], "created_by": actor_id, "expected_head": command.get("expected_head"),
                   "resume_command": command}
            try:
                payload = await asyncio.to_thread(_finished_late, store, project_id, row, payload)
                blocking[:] = blocking_of(payload.get("progress"))
                blocking_total[0] = blocking_total_of(payload.get("progress"), blocking)
            except PlanError:
                unsure = row        # the store is still away: looked for when the receipt is delivered
            except Exception as exc:
                LOG.error("workspace_paid_result_unread", request_id=command["job_id"], error_class=type(exc).__name__)
        ended = payload["state"] == "FAILED" and "checkpoint" not in payload     # a kept result says its own end
        restarted = ended and (restarted or command["job_id"] in CUT_JOBS)
        if restarted:
            # D4-05: a deploy cut it. Said as such, never as its own failure; what it
            # saved is kept, and with saved stages it can be resumed.
            CUT_JOBS.setdefault(command["job_id"], None)
            LOG.info("workspace_job_cut_at_shutdown", request_id=command["job_id"], path=_spend_path(command),
                     cause=payload.get("error_code"), checkpoint=staged[0],
                     provider_calls=spent.get("provider_calls"))
            payload["error_code"] = SERVER_RESTART
        elif held is not None and held.get("stopped") and ended:
            # The ledger stopped the job before a request: said as such, never as
            # its request limit; what it did is kept and it can be resumed.
            LOG.warn("spend_job_stopped", request_id=command["job_id"], path=held["path"],
                     stop=held["stopped"], error_code=payload.get("error_code"), held_cents=held["held_cents"])
            payload["error_code"] = held["stopped"]
        measure.close()
        measured = measure.view()
        LOG.info("workspace_job_finished", request_id=command["job_id"], state=payload["state"], error_code=payload.get("error_code"),
                 ai_requests=measured["requests"], input_tokens=measured["input_tokens"],
                 output_tokens=measured["output_tokens"], estimated_cost_usd=measured["cost_usd"],
                 price_basis=measured["price_basis"], unpriced_requests=measured["unpriced_requests"],
                 path=_spend_path(command),
                 **({"unmet_codes": sorted({i["code"] for i in unmet}),
                     "unmet_rooms": ["/".join(i["room_ref"]) for i in unmet if "room_ref" in i][:20],
                     "unmet_deterministic": any(i["deterministic"] for i in unmet)} if unmet else {}),
                 **({"review_blocking": blocking_total[0],
                     "review_blocking_codes": sorted({i["code"] for i in blocking})[:20]} if blocking else {}))
        held = JOB_HOLDS.pop(command["job_id"], None)
        if held is not None and (restarted or _in_flight(held)):
            # Released when it let no AI request go; else kept at no less than its
            # reservation (the request its worker was stopped in has no figure). So is
            # any job whose worker ended, at its deadline or by itself, with a request
            # sent and no word of it: the measure alone would book it as never sent.
            await asyncio.to_thread(_settle_cut, store, held, measured)
        elif held is not None:
            # The ledger settles the job at its measured cost, keeps the reservation
            # when a request has no price, and releases it when none was made.
            await asyncio.to_thread(SPEND.settle_end, store, held["hold"], measured, held["path"])
        payload["finished_at"] = datetime.now(timezone.utc).isoformat()
        payload.update(spent)  # the terminal receipt carries the last known provider count
        payload["progress"] = dict(counts, measure=measured, **({"unmet": unmet} if unmet else {}),
                                   **({"blocking": blocking, "blocking_total": blocking_total[0]} if blocking else {}))
        if payload.get("checkpoint", {}).get("kind") in (SERVICE.GENERATED_VERSION, "proposed_size") and unsure is None:
            # Keep the paid version before the terminal receipt: never discarded,
            # never saved over the newer revision; the owner chooses later. Written
            # like a progress checkpoint so it maps onto lease-fenced job writes.
            try:
                await asyncio.to_thread(store._request, "PATCH", _job_query(project_id, command["job_id"]),
                                        {"checkpoint": payload.pop("checkpoint")})
            except Exception:
                # Not kept: never offer a choice we cannot honour. A proposal that
                # could not be kept is said as an edit that changed nothing.
                payload["error_code"] = (CHAT_UNCHANGED_CODE if payload.get("error_code") == CHAT_PROPOSED_CODE
                                         else "STALE_REVISION")
        try:
            await asyncio.to_thread(store._request, "PATCH", _job_query(project_id, command["job_id"]), payload)
            if restarted:
                CUT_JOBS[command["job_id"]] = "receipt"
        except Exception as exc:
            # The revision append is durable even if this delivery receipt fails.
            # A later job read recovers by its immutable revision task marker, and
            # the next request of the project writes this receipt (_deliver_lost).
            _remember_undelivered(project_id, command["job_id"], payload, unsure)
            LOG.warn("workspace_receipt_undelivered", request_id=command["job_id"], state=payload["state"],
                     error_code=payload.get("error_code"), cause=str(getattr(exc, "code", type(exc).__name__))[:80])

    async def _start(self, scope, store, project_id, actor_id, command):
        reading = command.get("action") == "read_brief"
        before, read = await _read_words(store, project_id, actor_id, command)
        command = read["command"]
        job_id = _id(command.get("job_id"))
        fingerprint = digest(command)
        prior = await asyncio.to_thread(_read_job, store, project_id, job_id)
        if prior:
            if prior.get("input_hash") != fingerprint:
                raise PlanError("STALE_REVISION", "معرّف المهمة مستخدم لطلب مختلف؛ لم يبدأ توليد آخر.")
            return await _current_job_view(store, project_id, actor_id, prior)
        if command.get("facts"):
            known = await _read_before(store, project_id, actor_id, command)
            if known is not None:
                return known
        _refuse_while_draining()      # D4-05: a deploy is stopping this process
        # Its worker runs with this token: before any row, quota or provider call.
        _job_token_check(scope)
        if not reading and before.head != command.get("expected_head"):
            raise PlanError("STALE_REVISION", "افتح آخر نسخة قبل التوليد.")
        if not reading:
            await asyncio.to_thread(SERVICE.ensure_history_capacity, before,
                                    tester_edits=(command.get("action") == "chat_edit" or
                                                  await asyncio.to_thread(_unlimited_tester, store, actor_id)))
        if command.get("action") == "chat_edit":
            await asyncio.to_thread(SERVICE.refuse_closed_head, before)     # FB-01: before any row, quota or paid call
        elif not reading:
            await asyncio.to_thread(SERVICE.refuse_locked_head, before)
        return await self._admit_once(store, project_id, actor_id, command, job_id, fingerprint, design=False)

    async def _admit_once(self, store, project_id, actor_id, command, job_id, fingerprint, *, design, scope=None):
        """Take a project and process slot together, before any hold, quota or job write.

        The worker pool runs quick jobs. Designer sessions have their own
        workers and the same bound here only while opening. Reattaching never
        takes a slot, even when full. The database still arbitrates replicas.
        """
        # Resolve the entitlement before checking slots. Do not yield between
        # checking the in-flight dictionaries and registering the admission.
        exempt = design and await asyncio.to_thread(DESIGNER.design_trial_exempt, store, actor_id)
        if ACTIVE_PROJECTS.get(project_id) == job_id:
            return await _reattach_job(store, project_id, actor_id, job_id, fingerprint)
        if project_id in ACTIVE_PROJECTS:
            raise PlanError("GENERATION_IN_PROGRESS", "توجد مهمة جارية لهذا المشروع. تابعها حتى تنتهي.")
        # Until the first session checkpoint is durable, an upload and a
        # text design on different projects could both see the same final
        # trial allowance. Allow one such admission per limited account.
        if design and not exempt and any(
                kind and actor == actor_id and not task.done() for task, (kind, actor) in ADMISSIONS.items()):
            raise PlanError("GENERATION_BUSY", _DESIGN_OPENING)
        used = (sum(kind and not task.done() for task, (kind, _) in ADMISSIONS.items())
                if design else _workers_in_use())
        if used >= JOB_CAPACITY:
            raise PlanError("GENERATION_BUSY", "كل مسارات التوليد مشغولة حاليًا. لم يبدأ طلبك ولم يُحتسب عليك شيء. حاول بعد قليل.")

        def finished(task):
            ADMISSIONS.pop(task, None)
            ADMITTING.pop((project_id, job_id)).set()
            # A worker for the same UUID on another project cannot own
            # this project's admission or keep it busy after a refusal.
            owner = RUNNING_RECEIPTS.get(job_id)
            if (not owner or owner[1] != project_id) and ACTIVE_PROJECTS.get(project_id) == job_id:
                ACTIVE_PROJECTS.pop(project_id, None)
            # Retrieve any exception even if the HTTP waiter went away.
            if not task.cancelled():
                task.exception()

        ACTIVE_PROJECTS[project_id] = job_id
        ADMITTING[project_id, job_id] = asyncio.Event()
        args = store, project_id, actor_id, command, job_id, fingerprint
        task = asyncio.create_task(self._admit_design(*args, scope=scope) if design else self._admit(*args))
        ADMISSIONS[task] = (design, actor_id)
        task.add_done_callback(finished)
        # Cancelling a to_thread waiter cannot stop a ledger transaction,
        # database insert or provider call already running in its thread.
        # Let admission finish and own its hold through that entire interval.
        return await asyncio.shield(task)

    async def _start_design(self, store, project_id, actor_id, command, *, scope=None):
        """Open an ACS Designer run for this project (beta accounts only).

        The job row is written first, then the session is opened and recorded in
        the row's checkpoint; polls of the job advance it (acs_designer_workspace)."""
        if not DESIGNER.enabled(actor_id):
            raise PlanError("DESIGNER_NOT_ENABLED", DESIGNER.message("DESIGNER_NOT_ENABLED"))
        before, read = await _read_words(store, project_id, actor_id, command)
        command = read["command"]
        job_id = _id(command.get("job_id"))
        fingerprint = digest(dict(command, action="design"))
        prior = await asyncio.to_thread(_read_job, store, project_id, job_id)
        if prior:
            if prior.get("input_hash") != fingerprint:
                raise PlanError("STALE_REVISION", "معرّف المهمة مستخدم لطلب مختلف؛ لم يبدأ تصميم آخر.")
            return await _current_job_view(store, project_id, actor_id, prior)
        _refuse_while_draining()      # D4-05: a deploy is stopping this process
        if before.head != command.get("expected_head"):
            raise PlanError("STALE_REVISION", "افتح آخر نسخة قبل التصميم.")
        await asyncio.to_thread(SERVICE.refuse_locked_head, before)
        await asyncio.to_thread(SERVICE.ensure_history_capacity, before,
                                tester_edits=await asyncio.to_thread(_unlimited_tester, store, actor_id))
        return await self._admit_once(store, project_id, actor_id, command, job_id, fingerprint,
                                      design=True, scope=scope)

    async def _admit_design(self, store, project_id, actor_id, command, job_id, fingerprint, *, scope):
        held, opened, release_worker, network, place = None, False, None, None, None
        try:
            running = await asyncio.to_thread(store._request, "GET",
                "/rest/v1/acs_workspace_jobs?project_id=eq." + project_id
                + "&state=eq.RUNNING&checkpoint->>kind=eq." + DESIGNER.KIND
                + "&select=id,state,created_at,checkpoint&limit=1")
            if not isinstance(running, list):
                raise PlanError("STORE_UNAVAILABLE", "تعذّر التحقق من المهام الجارية. أعِد المحاولة بعد قليل.")
            if running and isinstance(running[0], dict):
                # A start that lost its session, or a run past 3 h, is closed here
                # instead of blocking the project for good (audit DP-01).
                current = await asyncio.to_thread(DESIGNER.reconcile, store, project_id, running[0])
                if current.get("state") == "RUNNING":
                    raise PlanError("DESIGNER_IN_PROGRESS", DESIGNER.message("DESIGNER_IN_PROGRESS"))
            elif running:
                raise PlanError("DESIGNER_IN_PROGRESS", DESIGNER.message("DESIGNER_IN_PROGRESS"))
            # The same saved file read before for the same request: that reading,
            # free and identical, unless the owner asks to read again (review 2026-12-01 #12).
            options = DESIGNER.plan_options(command)
            if options and command.get("reread") is not True:
                reused = await asyncio.to_thread(_reuse_design_reading, store, project_id, actor_id, command,
                                                 options, job_id, fingerprint)
                if reused is not None:
                    return _job_view(reused)
            # Free for users while payments are off (owner 2026-11-29): a few designs
            # per account, over the whole trial (owner 2026-12-09), so one account
            # cannot spend the day's cap for all.
            exempt = await asyncio.to_thread(DESIGNER.design_trial_exempt, store, actor_id)
            if not exempt:
                if await asyncio.to_thread(DESIGNER.designs_counted, store, actor_id) >= DESIGNER.per_account_limit():
                    raise PlanError("DESIGNER_ACCOUNT_DAILY_LIMIT", DESIGNER.message("DESIGNER_ACCOUNT_DAILY_LIMIT"))
                await asyncio.to_thread(DESIGNER.refuse_unsaved_again, store, actor_id)
            # FB-28: and a few accounts per network, so new accounts are not new free designs.
            if not exempt and scope:
                network = VISITORS.identity(scope)
                place = DESIGNER.take_network_place(network, actor_id)
            # Upload mode: the owner's saved drawing goes to the designer with the
            # brief (owner 2026-11-29: it was left behind and a generic villa came out).
            plan = await asyncio.to_thread(DESIGNER.read_plan, store, project_id, options) if options else None
            _refuse_while_draining()  # asked again after the reads above, before the hold
            # Local capacity is independent of provider availability. A busy
            # worker pool must never divert a request to a paid backup.
            import acs_openai as OA
            pinned = SPEND.comparison_accounts().get(actor_id) if plan is None else None
            # A caller-specified text budget cannot fund a managed session.
            # Pin before admission so both immediate and worker-side failures
            # respect that ceiling. Uncapped requests retain normal failover.
            text_limit = command.get("openai_max_cents")
            if text_limit is not None:
                if pinned in ("anthropic", "anthropic-text") or plan is not None:
                    raise PlanError("INVALID_PLAN_COMMAND", "لا يتوافق حد التكلفة مع طريقة التصميم المطلوبة.")
                pinned = "openai"
            import acs_anthropic_text as AT
            import acs_openai_design as OD
            asked = ([] if plan is not None or pinned == "anthropic" else
                     OD.services(command["brief"], command.get("building_type")) if pinned is None else
                     [to for to in (AT if pinned == "anthropic-text" else OA,) if to.enabled()])
            if asked:
                _job_token_check(scope or {}, worker_s=OD.MAX_AGE)
                release_worker = OD.reserve_worker()
            elif pinned in ("openai", "anthropic-text"):
                raise DESIGNER._refuse("DESIGNER_START_FAILED")
            # FB-02: the design's first hold is taken in the money ledger before the
            # generation is counted and the job written (audit V-04). Its session is
            # capped at the same figure; each further step is granted by the ledger
            # first (DESIGNER.raise_paused), and the run's end settles it at its cost.
            held = await asyncio.to_thread(SPEND.reserve, store, SPEND.hold_key("job", job_id), "designer",
                                           actor_id, text_limit or DESIGNER.first_hold_cents(), job_id)
            if held["again"]:
                return await _reattach_job(store, project_id, actor_id, job_id, fingerprint, local=False)
            # A refused or duplicate insert spends no shared or local quota.
            allowance = await asyncio.to_thread(_repair_allowance, store, actor_id)
            limits = await asyncio.to_thread(_designer_job_limits, store, actor_id, allowance)
            # Search before either provider. Send the full brief together with
            # matching parts only. The owner's own drawing stands alone.
            references = None if plan else await asyncio.to_thread(LIB.design_context, store, command)
            row = {"id": job_id, "project_id": project_id, "created_by": actor_id, "input_hash": fingerprint,
                   "expected_head": command.get("expected_head"), "worker_id": WORKER_ID, "state": "RUNNING",
                   "resume_command": dict(command, action="design", require_match=not plan), "phase": "UNDERSTANDING",
                   "checkpoint": {"kind": DESIGNER.KIND, "session_id": None}, "provider_calls": 0}
            inserted = await asyncio.to_thread(_insert_job, store, project_id, row, limits)
            if not isinstance(inserted, list) or not inserted:
                raise PlanError("STORE_UNAVAILABLE", "لم يصل تأكيد حفظ المهمة، فلم تبدأ. أعِد المحاولة بعد قليل.")
            try:
                if release_worker is not None:
                    # From here the worker returns its slot on every outcome.
                    release, release_worker = release_worker, None
                    try:
                        started = await asyncio.to_thread(
                            OD.start, store, row, references, release_worker=release, pinned=bool(pinned),
                            to=asked[0])
                    except OA.Unavailable:
                        if pinned:  # Fixed comparisons and explicit cost limits.
                            raise DESIGNER._refuse("DESIGNER_START_FAILED") from None
                    else:
                        opened = True
                        return _job_view(started)
                checkpoint = await asyncio.to_thread(
                    DESIGNER.begin, project_id, job_id, command["brief"], None, actor_id, plan,
                    command.get("draw_kit") is True, **({"references": references} if references else {}),
                    **({"doubts": command["doubts"]} if "doubts" in command else {}),
                    **({"chosen": command["building_type"]} if command.get("building_type") else {}))
            except asyncio.CancelledError:
                # The process itself stopped after its drain deadline. A launch
                # in a thread may still succeed. Let reconciliation settle it.
                opened = True
                raise
            except PlanError as exc:
                if getattr(exc, "may_have_run", False) and held is not None and not held["again"]:
                    # FB-02 round 4: the provider answered, so a session may run unseen:
                    # its hold is kept at its held amount (an unknown cost), never released.
                    opened = True
                    await asyncio.to_thread(SPEND.settle, store, held["hold"], None, "designer")
                failed = {"state": "FAILED", "error_code": str(exc.code)[:80],
                          "finished_at": datetime.now(timezone.utc).isoformat()}
                await asyncio.to_thread(store._request, "PATCH", _job_query(project_id, job_id), failed)
                raise
            opened = True     # the session exists: its hold is settled by the run's end
            # A start whose answer was lost stays RUNNING as «بدء غير مؤكد» while its
            # session is looked for (review 2026-11-30, #5): never «nothing ran».
            update = {"checkpoint": checkpoint}
            if DESIGNER.unconfirmed({"checkpoint": checkpoint}):
                update["phase"] = "START_UNCONFIRMED"
            for attempt in range(3):   # the paid session exists: keep its id
                try:
                    await asyncio.to_thread(store._request, "PATCH", _job_query(project_id, job_id), update)
                    break
                except Exception:
                    if attempt == 2:
                        # DESIGNER.reconcile finds the session by its job later.
                        LOG.error("designer_checkpoint_lost", request_id=job_id)
                        raise
                    await asyncio.sleep(0.5 * (attempt + 1))
            LOG.info("designer_job_started", request_id=job_id)
            return _job_view(dict(row, **update))
        finally:
            if release_worker is not None:
                release_worker()
            if place == "new" and not opened:
                DESIGNER.FREE_BY_NETWORK.give_back(network, actor_id)     # no design began
            if held is not None and not opened and not held["again"]:
                await asyncio.to_thread(SPEND.release, store, held["hold"], "designer")

    async def _admit(self, store, project_id, actor_id, command, job_id, fingerprint):
        source = None
        if "resume_job_id" in command:
            source_id = _id(command["resume_job_id"])
            source = await asyncio.to_thread(_read_job, store, project_id, source_id)
            if not source or not _job_view(source)["job"]["can_resume"]:
                raise PlanError("INVALID_RESUME", "لا توجد مرحلة محفوظة قابلة للاستئناف.")
            child = await asyncio.to_thread(_resume_successor, store, project_id, actor_id, source_id)
            if child == job_id:
                return await _reattach_job(store, project_id, actor_id, job_id, fingerprint, local=False)
            if child:
                raise PlanError("STALE_REVISION", "سبق استئناف هذه المهمة. افتح أحدث حالة للمشروع للمتابعة.")
            SERVICE.check_resume_binding(source, command)
            if source.get("provider_calls", 0) >= command["max_provider_calls"]:
                raise PlanError("INVALID_RESUME", "لم يتبقّ طلب ضمن الحد الذي اخترته للاستئناف.")
        if command.get("source_id"):
            options, rows = SOURCES.read_options(command), []
            for floor in options["floors"]:
                rows.append(await asyncio.to_thread(SOURCES.source, store, project_id, floor["source_id"]))
            SOURCES.check_file_scale(rows, options["scale"])
        # FB-02: the path's ceiling is held in the money ledger before the request
        # is counted, the job written or any provider called; refused, or the
        # ledger silent, nothing starts. Released if the job does not start here.
        path = _spend_path(command)
        held = await asyncio.to_thread(SPEND.reserve, store, SPEND.hold_key("job", job_id), path, actor_id,
                                       SPEND.CEILING_CENTS[path], job_id)
        if held["again"]:
            return await _reattach_job(store, project_id, actor_id, job_id, fingerprint, local=False)
        started = False
        try:
            view = await self._admit_held(store, project_id, actor_id, command, job_id, fingerprint, held, source)
            started = view.pop("_started", False)
            return view
        finally:
            if not started and not held["again"]:
                await asyncio.to_thread(SPEND.release, store, held["hold"], path)

    async def _admit_held(self, store, project_id, actor_id, command, job_id, fingerprint, held, source):
        # Reuse the deployment's shared admission limiter. Job reattachment above
        # consumes no generation quota and never creates another provider request.
        # The member's store carries the count to the counters every instance
        # shares and a restart keeps (acs_rate_limit.SharedWindows).
        # Asked again after the reads and the hold above, before anything is counted
        # (a refusal here releases the hold: _admit).
        _refuse_while_draining()
        worst = await asyncio.to_thread(_worst_cents, command) if command.get("facts") else None
        edit = command["action"] in EDIT_ACTIONS
        tester_edit = (command["action"] == "chat_edit" and
                       await asyncio.to_thread(_is_tester_edit, store, actor_id, command["action"]))
        wait = await asyncio.to_thread(_edit_day_wait, store, actor_id) if edit and not tester_edit else None
        if wait:
            raise E.AcsApiError(E.ACS_RATE_LIMITED, edit_day_message(wait), retryable=True, retry_after=wait)
        # FB-15: a «needs repair» job of this account is given back to the generation
        # windows it was counted in: it is not counted against the limit.
        allowance = None if edit else await asyncio.to_thread(_repair_allowance, store, actor_id)
        limits = await asyncio.to_thread(_job_limits, store, actor_id, "edit" if edit else "gen", allowance,
                                         tester_edit=tester_edit)
        row = {"id": job_id, "project_id": project_id, "created_by": actor_id,
               "input_hash": fingerprint, "expected_head": command.get("expected_head"),
               "worker_id": WORKER_ID, "state": "RUNNING",
               "resume_command": command, "phase":"UNDERSTANDING"}
        if source is not None:
            row.update(checkpoint=source.get("checkpoint") or {"kind":"start"}, provider_calls=source.get("provider_calls",0), phase=source.get("phase"))
        inserted = await asyncio.to_thread(_insert_job, store, project_id, row, limits)
        if not isinstance(inserted, list):
            raise PlanError("STORE_UNAVAILABLE", "لم يصل تأكيد حفظ المهمة، فلم تبدأ. أعِد المحاولة بعد قليل.")
        if not inserted:
            prior = await asyncio.to_thread(_read_job, store, project_id, job_id)
            if not prior or prior.get("input_hash") != fingerprint:
                raise PlanError("PROJECT_ACCESS_DENIED", "هذه المهمة لا تخص هذا المشروع. افتح المشروع وابدأ المهمة من جديد.")
            return await _current_job_view(store, project_id, actor_id, prior)
        JOB_HOLDS[job_id] = _job_hold(held, worst)
        task = asyncio.create_task(self._finish(store, project_id, actor_id, command))
        self.tasks.add(task)
        ACTIVE_JOBS.add(job_id)
        RUNNING_RECEIPTS[job_id] = (store, project_id)
        task.add_done_callback(lambda _: RUNNING_RECEIPTS.pop(job_id, None))
        ACTIVE_PROJECTS.setdefault(project_id, job_id)
        task.add_done_callback(self.tasks.discard)
        task.add_done_callback(lambda _: ACTIVE_JOBS.discard(job_id))
        task.add_done_callback(lambda _: ACTIVE_PROJECTS.pop(project_id, None)
                               if ACTIVE_PROJECTS.get(project_id) == job_id else None)
        return dict(_job_view(row), _started=True)

    async def __call__(self, scope, receive, send):
        if scope.get("type") == "lifespan":
            async def shutdown_receive():
                message = await receive()
                if message.get("type") == "lifespan.startup":
                    # D4-05: a process that starts admits jobs, and SIGTERM begins its drain.
                    reset_drain()
                    if _install_drain_signal(asyncio.get_running_loop()):
                        LOG.info("workspace_drain_signal_ready", grace_s=SHUTDOWN_GRACE_S)
                if message.get("type") == "lifespan.shutdown":
                    await release_on_shutdown(self.tasks)
                return message
            return await self.app(scope, shutdown_receive, send)
        if scope.get("type") != "http":
            return await self.app(scope, receive, send)
        path = scope.get("path", "")
        matched = ROUTE.fullmatch(path)
        if not matched:
            return await self.app(scope, receive, send)
        if scope.get("method") != "POST":
            return await HTTP._send_json(scope, send, 405, {"ok": False, "error": {"code": "METHOD_NOT_ALLOWED", "message": "هذا الإجراء غير متاح هنا. حدّث الصفحة وأعِد المحاولة."}})
        if not await AUTH.authorize_asgi(scope, send):
            return None
        async with AsyncExitStack() as slots:
            return await self._authorized_request(scope, receive, send, matched, slots)

    async def _authorized_request(self, scope, receive, send, matched, slots):
        raw_file = None
        try:
            project_id = _id(matched.group(1))
            actor_id = (scope.get("state") or {}).get("authenticated_user_id")
            store = SESSION.authenticated_supabase_plan_store(scope)
            source_route = bool(matched.group("source"))
            photoreal_route = bool(matched.group("photoreal"))
            if source_route:
                # Membership is checked before reading a potentially large file.
                await asyncio.to_thread(SERVICE.workspace, store, project_id, actor_id)
            elif photoreal_route:
                await asyncio.to_thread(PHOTOREAL.member, store, project_id)
            limit = SOURCES.MAX_BODY if source_route else PHOTOREAL.MAX_BODY if photoreal_route else HTTP.MAX_BODY_BYTES
            intake = None
            if limit > HTTP.MAX_BODY_BYTES and _needs_large_input(scope, limit):
                intake = await slots.enter_async_context(_limited_transfer(
                    _large_body_gates, LARGE_BODY_SLOTS, LARGE_BODY_WAIT_S, "UPLOAD_BUSY", UPLOAD_BUSY))
            try:
                command = await HTTP._read_json(
                    receive, scope=scope, max_body_bytes=limit if intake else HTTP.MAX_BODY_BYTES,
                    file_fields=("data_base64", "preview_base64") if source_route
                    else ("capture_base64",) if photoreal_route else ())
            except PlanError as exc:
                if photoreal_route and exc.code == "PLAN_COMMAND_BODY_TOO_LARGE":
                    raise PHOTOREAL.refusal("PHOTOREAL_CAPTURE_TOO_LARGE") from None
                raise
            action = command.get("action")
            if photoreal_route:
                # AI photoreal stills of the 3D view (acs_photoreal): presentation only.
                if action == "file":
                    slot = await slots.enter_async_context(_designer_file_slot())
                    result = await slot.run(PHOTOREAL.handle, store, project_id, actor_id, command)
                elif intake is not None:
                    result = await intake.run(PHOTOREAL.handle, store, project_id, actor_id, command)
                else:
                    result = await asyncio.to_thread(PHOTOREAL.handle, store, project_id, actor_id, command)
            elif source_route:
                if action == "upload":
                    import acs_cpu_pool as CPU
                    _actor_hour(actor_id, "upload")
                    checked = await CPU.run("validate_plan_source", args=(command,))
                    save = intake.run if intake is not None else asyncio.to_thread
                    result = {"ok": True, "source": await save(SOURCES.save_source, store, project_id, actor_id, checked)}
                elif action == "inspect":
                    # A DXF's parts and one drawn, before saving: nothing stored, no paid call.
                    import acs_cpu_pool as CPU
                    _actor_hour(actor_id, "upload")
                    checked = await CPU.run("inspect_plan_source", args=(command,))
                    if "error" in checked:
                        raise PlanError(checked["error"]["code"], checked["error"]["message"])
                    result = dict(checked, ok=True)
                elif action == "list":
                    SERVICE.checked_command(command, set())
                    result = {"ok": True, "sources": await asyncio.to_thread(SOURCES.list_sources, store, project_id)}
                elif action == "download":
                    SERVICE.checked_command(command, {"source_id"})
                    _actor_hour(actor_id, "file")
                    slot = await slots.enter_async_context(_designer_file_slot())
                    row, raw_file = await slot.run(SOURCES.read_source, store, project_id, command.get("source_id"))
                    result = {"ok": True, "name": row["name"], "media_type": row["media_type"]}
                elif action == "preview":
                    SERVICE.checked_command(command, {"source_id"})
                    result = await asyncio.to_thread(SOURCES.preview_of, store, project_id, command.get("source_id"))
                    redraw = result.pop("redraw", None)
                    if redraw is not None:
                        # A DXF preview saved before its Arabic was shaped is drawn again from
                        # the file (A4-5); if that cannot be done now, the saved one is shown.
                        import acs_cpu_pool as CPU
                        try:
                            drawn = await CPU.run("redraw_plan_preview", args=(redraw,))
                        except (CPU.PoolSaturated, CPU.PoolTimeout, CPU.WorkerCrashed):
                            drawn = None
                        if isinstance(drawn, dict) and "error" not in drawn:
                            SOURCES.remember_redrawn(redraw, drawn)
                            result = drawn
                    result = dict(result, ok=True)
                elif action == "delete":
                    SERVICE.checked_command(command, {"source_id"})
                    result = dict(await asyncio.to_thread(SOURCES.delete_source, store, project_id, actor_id,
                                                          command.get("source_id")), ok=True)
                else:
                    raise PlanError("PLAN_COMMAND_NOT_SUPPORTED", "الأمر غير مدعوم لملفات المخطط.")
            elif action in {"generate", "chat_edit", "read_brief"}:
                start = self._start(scope, store, project_id, actor_id, command)
                result = await (start if action == "read_brief" else _told(project_id, actor_id, command, start))
            elif action == "design":
                result = await _told(project_id, actor_id, command,
                                     self._start_design(store, project_id, actor_id, command, scope=scope))
            elif action == "answer_reading":
                result = await _answer_reading(store, project_id, actor_id, command)
            elif action == "design_rows":
                # The rows the review will hold the design to, listed in the owner's
                # confirmation before the start (round 5, 2026-12-07). No job, no provider request.
                if not DESIGNER.enabled(actor_id):
                    raise PlanError("DESIGNER_NOT_ENABLED", DESIGNER.message("DESIGNER_NOT_ENABLED"))
                _, read = await _read_words(store, project_id, actor_id, command)
                result = {"ok": True, "rows": read["rows"], **{k: read[k] for k in ("clashes", "doubts") if read[k]}}
            elif action in {"designer_files", "designer_file", "designer_booklet"}:
                SERVICE.checked_command(command, {"job_id", "file_id"} if action == "designer_file" else {"job_id"})
                await asyncio.to_thread(SERVICE.workspace, store, project_id, actor_id)
                row = await asyncio.to_thread(_read_job, store, project_id, _id(command.get("job_id")))
                if not row:
                    raise PlanError("REVISION_NOT_FOUND", "المهمة غير متاحة لهذا الحساب والمشروع.")
                # Our own Storage first (audit DB-02), the provider's session otherwise.
                if action == "designer_files":
                    result = {"ok": True, "files": await asyncio.to_thread(DESIGNER.files, project_id, row, None, store),
                              "notices": DESIGNER.notices(await asyncio.to_thread(
                                  DESIGNER.with_files, store, project_id, row)),
                              # «أعد استيراد التصميم» is offered for a saved design whose building.json we keep.
                              "reimport": await asyncio.to_thread(DESIGNER.reimport_ready, store, project_id, row, actor_id)}
                elif action == "designer_booklet":
                    _actor_hour(actor_id, "file")
                    slot = await slots.enter_async_context(_limited_transfer(
                        _booklet_gates, 1, 8.0, "STORE_UNAVAILABLE", "يجري تجهيز كتيّب آخر. أعد المحاولة بعد قليل."))
                    raw_file = await slot.run(_designer_booklet, store, project_id, row)
                    result = {"ok": True, "name": "booklet.pdf"}
                else:
                    _actor_hour(actor_id, "file")
                    slot = await slots.enter_async_context(_designer_file_slot())
                    name, raw_file = await slot.run(DESIGNER.file, project_id, row, command.get("file_id"), None, store)
                    result = {"ok": True, "name": name}
            elif action == "reimport_design":
                # A saved design imported again from its stored building.json with the
                # current importer (owner 2026-12-01): no provider call and no quota.
                SERVICE.checked_command(command, {"job_id", "expected_head", "preview", "confirmed", "later_edits"})
                result = await asyncio.to_thread(DESIGNER.reimport, store, project_id, actor_id, command)
            elif action == "ready_examples":
                # Which «ابدأ بمثال» examples have a ready design (owner 2026-12-09).
                # A read of ACS's own table; no provider request.
                SERVICE.checked_command(command, set())
                result = {"ok": True, "examples": await asyncio.to_thread(READY.listed, store)}
            elif action in {"reference_status", "share_reference", "withdraw_reference"}:
                # The member's consent to ACS using an approved version as a reference
                # design (owner 2026-12-10, option «أ»), off until ticked: the database
                # copies the member's own approved version, without names or place, and
                # a withdrawal deletes it at once (acs_design_library). No provider request.
                SERVICE.checked_command(command, {"revision_id"})
                rid = command.get("revision_id")
                if not isinstance(rid, str) or not 0 < len(rid) <= 160:
                    raise PlanError("INVALID_PLAN_COMMAND", "النسخة غير محددة.")
                await asyncio.to_thread(SERVICE.workspace, store, project_id, actor_id)
                call = {"reference_status": LIB.status, "share_reference": LIB.share,
                        "withdraw_reference": LIB.withdraw}[action]
                result = dict(await asyncio.to_thread(call, store, project_id, rid), ok=True)
            elif action == "open_example":
                # An example's ready design saved as V1 of this empty project: no
                # provider request, no job and no trial quota (acs_ready_examples).
                SERVICE.checked_command(command, {"example_id"})
                if ACTIVE_PROJECTS.get(project_id) or await asyncio.to_thread(busy, store, project_id):
                    raise PlanError("GENERATION_IN_PROGRESS", IN_PROGRESS_MESSAGE)
                rid = await asyncio.to_thread(READY.open_example, store, project_id, actor_id,
                                              command.get("example_id"))
                result = await asyncio.to_thread(SERVICE.view, store, project_id, actor_id, rid)
            elif action in ("draft_model", "example_model"):
                # The 3D of a draft before its approval: its own saved model, a read. The second
                # name is the first's of 24 Dec 2026, for a page opened before this version.
                SERVICE.checked_command(command, {"revision_id"})
                from acs_edit_preview import draft_model
                result = dict(await asyncio.to_thread(draft_model, store, project_id, actor_id,
                                                      command.get("revision_id")), ok=True)
            elif action == "brief_read_latest":
                # The newest validated read of this project by this account, for
                # another device before any revision exists. No provider request.
                SERVICE.checked_command(command, set())
                await asyncio.to_thread(SERVICE.workspace, store, project_id, actor_id)
                rows = await asyncio.to_thread(store._request, "GET",
                    "/rest/v1/acs_workspace_jobs?project_id=eq." + project_id + "&created_by=eq." + actor_id
                    + "&state=eq.SUCCEEDED&checkpoint->>kind=eq.brief_program"
                    + "&select=id,checkpoint,created_at,resume_command&order=created_at.desc&limit=1")
                if not isinstance(rows, list):
                    raise PlanError("STORE_UNAVAILABLE", "تعذّر قراءة البرنامج المقروء المحفوظ. أعِد المحاولة، وإن تكرر فأعِد رفع المخطط.")
                found = next((r for r in rows if isinstance(r, dict) and isinstance(r.get("checkpoint"), dict)
                              and r["checkpoint"].get("kind") == "brief_program"), None)
                program = BRIEF.usable(found["checkpoint"].get("program")) if found else None
                original = found.get("resume_command") if found and isinstance(found.get("resume_command"), dict) else {}
                brief = original.get("brief") if isinstance(original.get("brief"), str) and len(original["brief"]) <= SERVICE.QUICK_BRIEF_MAX_CHARS else None
                result = {"ok": True, "read": {"job_id": found.get("id"), "created_at": found.get("created_at"),
                                               "brief": brief, "program": program} if program and brief else None}
            elif action == "resume":
                SERVICE.checked_command(command, {"job_id", "resume_job_id", "max_provider_calls", "confirmed"})
                if command.get("confirmed") is not True:
                    raise PlanError("EXPLICIT_CONFIRMATION_REQUIRED", "أكد الاستئناف وعدد طلبات الذكاء الاصطناعي قبل المتابعة.")
                old = await asyncio.to_thread(_read_job, store, project_id, _id(command.get("resume_job_id")))
                if not old or not isinstance(old.get("resume_command"), dict) or old["resume_command"].get("action") != "generate":
                    raise PlanError("INVALID_RESUME", "هذه المهمة القديمة لا تحتوي بيانات استئناف. ابدأ طلبًا جديدًا من وصفك المحفوظ.")
                # The owner chooses how many more calls to spend; the earlier ones
                # count against the same cap, so the resumed job may use them all.
                extra = command.get("max_provider_calls")
                if type(extra) is not int or not 1 <= extra <= MAX_PROVIDER_CALLS:
                    raise PlanError("INVALID_BUDGET", "اختر حدًّا من 1 إلى 12.")
                if _beyond_quick(old):
                    raise PlanError("INVALID_RESUME", BEYOND_QUICK_MESSAGE)
                used = old.get("provider_calls") if type(old.get("provider_calls")) is int else 0
                resumed = dict(old["resume_command"], job_id=_id(command.get("job_id")), resume_job_id=old["id"],
                               max_provider_calls=min(MAX_PROVIDER_CALLS, used + extra))
                result = await _told(project_id, actor_id, resumed, self._start(scope, store, project_id, actor_id, resumed))
            elif action == "state":
                SERVICE.checked_command(command, {"revision_id"})
                async with _limited_transfer(_state_read_gates, STATE_READ_SLOTS, STATE_READ_WAIT_S,
                                             "STATE_BUSY", STATE_BUSY) as slot:
                    result = await slot.run(SERVICE.view, store, project_id, actor_id, command.get("revision_id"))
                import acs_openai as OA
                result["designer_enabled"] = DESIGNER.enabled(actor_id)
                route = SPEND.comparison_accounts().get(actor_id) or ("openai" if OA.enabled() else "anthropic")
                # What the page needs of it is the wait: one request, or a managed session.
                result["designer_text_provider"] = "openai" if route == "anthropic-text" else route
                # The listed accounts (the owner, QA) have no daily limit; the page
                # tells the limit only to the accounts it holds (QA 2026-11-29).
                result["designer_unlimited"] = await asyncio.to_thread(
                    DESIGNER.design_trial_exempt, store, actor_id)
                # The designs this account is told it has, or None: listed, or a limit
                # of 100 or more (owner 2026-11-30: open to everyone, 1000 a day). The
                # key keeps its first name; designer_limit_scope says whether they are
                # the trial's (owner 2026-12-09) or a day's.
                result["designer_daily_limit"] = None if result["designer_unlimited"] else DESIGNER.account_limit(actor_id)
                result["designer_limit_scope"] = DESIGNER.limit_scope()
                # The description's limit for a design, for the counter under it.
                result["designer_brief_max_chars"] = DESIGNER.D.BRIEF_MAX_CHARS
                if _reads_facts():        # his words are read and said back to him before a full design
                    result["reading_facts"] = True
                result["running_job"], result["last_failed_job"], balance = await asyncio.gather(
                    asyncio.to_thread(_running_job, store, project_id),
                    asyncio.to_thread(_last_failed_job, store, project_id, actor_id, result.get("head")),
                    _trial_balance(store, actor_id, result["designer_enabled"], result["designer_daily_limit"]))
                result.update(balance)
            elif action == "research":
                SERVICE.checked_command(command, {"city", "building_type"})
                await asyncio.to_thread(SERVICE.workspace, store, project_id, actor_id)
                from acs_design_research import research
                result = await asyncio.to_thread(research, command.get("city", ""), command.get("building_type", "residential"))
            elif action == "job":
                SERVICE.checked_command(command, {"job_id"})
                row = await asyncio.to_thread(_read_job, store, project_id, _id(command.get("job_id")))
                if not row:
                    raise _no_such_job(project_id, actor_id, command["job_id"])
                designer = DESIGNER.is_designer(row)
                if row["state"] == "RUNNING" and designer:
                    row = await asyncio.to_thread(DESIGNER.reconcile, store, project_id, row)
                if row["state"] == "RUNNING" and designer and row["checkpoint"].get("session_id"):
                    # Read again under the job's lock: the server's finisher may have
                    # ended it since the read above (FB-23); then it is left as it is.
                    job_id = row["id"]
                    row = await asyncio.to_thread(DESIGNER.advance, store, project_id, actor_id, row,
                                                  reread=lambda: _read_job(store, project_id, job_id))
                if row["state"] != "RUNNING" and designer and row["checkpoint"].get("plan_files"):
                    # The run is over: its drawings leave the provider (a delete that failed is retried).
                    row = await asyncio.to_thread(DESIGNER.purge_plan_files, store, project_id, row)
                if row["state"] != "RUNNING" and designer and row["checkpoint"].get("ended_by") == "server":
                    # Ended by the server's finisher, which has no Storage access: its
                    # files are copied to our Storage now, with this member's token.
                    await asyncio.to_thread(DESIGNER.mirror_later, store, project_id, row)
                # A job of this process whose receipt could not be written (its
                # token had ended): written now, so the row holds its real outcome
                # and the project is free (live 2026-12-02).
                if _dead(row, project_id) and row["id"] in UNDELIVERED:
                    row = await asyncio.to_thread(_deliver_lost, store, project_id, row) or row
                # A finished worker that could not mark its job left its revision in
                # history. A design is saved and marked by advance() alone, and a job
                # whose worker runs in this process is marked by it: neither loads
                # the project on every poll.
                if row["state"] == "RUNNING" and not designer and row["id"] not in ACTIVE_JOBS:
                    ws = await asyncio.to_thread(SERVICE.workspace, store, project_id, actor_id)
                    saved = SERVICE.saved_by(ws, row["id"])
                    if saved:
                        # FB-15: a quick generation's draft its review blocks is
                        # «needs repair» here too, never SUCCEEDED.
                        row = await asyncio.to_thread(_recovered_outcome, ws,
                                                      dict(row, state="SUCCEEDED", revision_id=saved))
                # Any other dead job of this process is released before the page is
                # told it ended, so «أرسل الطلب مرة أخرى» is admitted at once.
                if _dead(row, project_id) and _orphaned(row):
                    row = await asyncio.to_thread(_release_unknown, store, project_id, row) or row
                if _orphaned(row):
                    row = dict(row, state="INTERRUPTED", error_code="PROVIDER_OUTCOME_UNKNOWN")
                result = await _current_job_view(store, project_id, actor_id, row)
            elif action == "adopt_generated":
                # Owner's explicit choice. No quota and no provider request: the
                # version was already paid for by its job.
                SERVICE.checked_command(command, {"job_id", "expected_head", "confirmed"})
                if command.get("confirmed") is not True:
                    raise PlanError("EXPLICIT_CONFIRMATION_REQUIRED", "أكد اختيار النتيجة المحفوظة أولًا.")
                row = await asyncio.to_thread(_read_job, store, project_id, _id(command.get("job_id")))
                if not row:
                    raise PlanError("REVISION_NOT_FOUND", "المهمة غير متاحة لهذا الحساب والمشروع.")
                rid = await asyncio.to_thread(SERVICE.adopt_generated_version, store, project_id, actor_id,
                                              row, command.get("expected_head"))
                result = await asyncio.to_thread(SERVICE.view, store, project_id, actor_id, rid)
                result["job"] = _job_view(dict(row, adopted_revision_id=rid))["job"]
            elif action == "adopt_proposed_size":
                # «مقاس مقترح»: the owner takes the size a chat edit proposed. No
                # quota and no provider request: the edit was paid for by its job.
                SERVICE.checked_command(command, {"job_id", "expected_head", "confirmed", "question_id"})
                if command.get("confirmed") is not True:
                    raise PlanError("EXPLICIT_CONFIRMATION_REQUIRED", "أكد اختيار المقاس المقترح أولًا.")
                row = await asyncio.to_thread(_read_job, store, project_id, _id(command.get("job_id")))
                if not row or row.get("created_by") != actor_id or row.get("project_id") != project_id:
                    raise PlanError("REVISION_NOT_FOUND", "المهمة غير متاحة لهذا الحساب والمشروع.")
                decision = SERVICE.size_decision(row)
                if (not decision or command.get("question_id") != decision["id"]
                        or command.get("expected_head") != decision["revision_id"]):
                    raise PlanError("STALE_REVISION", "تغيّر السؤال أو النسخة. حدّث المشروع قبل الاختيار.")
                try:
                    rid = await asyncio.to_thread(SERVICE.adopt_proposed_size, store, project_id, actor_id,
                                                  row, decision["revision_id"])
                except PlanError as exc:
                    # Two devices may both validate before the store's head CAS.
                    # A losing writer can acknowledge only this exact job's saved draft.
                    if exc.code != "STALE_REVISION":
                        raise
                    ws = await asyncio.to_thread(SERVICE.workspace, store, project_id, actor_id)
                    rid = SERVICE.saved_by(ws, row["id"])
                    if not rid:
                        raise
                result = await asyncio.to_thread(SERVICE.view, store, project_id, actor_id, rid)
                result["job"] = _job_view(dict(row, adopted_revision_id=rid))["job"]
            elif action == "generated_versions":
                SERVICE.checked_command(command, set())
                rows = await asyncio.to_thread(store._request, "GET",
                    "/rest/v1/acs_workspace_jobs?project_id=eq." + project_id + "&error_code=eq." + SERVICE.CONFLICT_CODE
                    + "&state=eq.FAILED&select=id,created_at,expected_head&order=created_at.desc&limit=5")
                if not isinstance(rows, list):
                    raise PlanError("STORE_UNAVAILABLE", "تعذّر قراءة النسخ المحفوظة. حدّث الصفحة وأعِد المحاولة.")
                ws = await asyncio.to_thread(SERVICE.workspace, store, project_id, actor_id)
                result = {"ok": True, "versions": [{"job_id": r.get("id"), "created_at": r.get("created_at"),
                                                    "adopted_revision_id": SERVICE.saved_by(ws, r.get("id") or "")}
                                                   for r in rows[:5] if isinstance(r, dict) and isinstance(r.get("id"), str)]}
            elif action == "edit_geometry":
                _actor_hour(actor_id, "edit")
                result = await asyncio.to_thread(SERVICE.edit_geometry, store, project_id, actor_id, command)
            elif action == "add_boundary":
                _actor_hour(actor_id, "edit")
                result = await asyncio.to_thread(SERVICE.add_boundary, store, project_id, actor_id, command)
            elif action == "set_roof":
                result = await asyncio.to_thread(SERVICE.set_roof, store, project_id, actor_id, command)
            elif action == "complete_openings":
                result = await asyncio.to_thread(SERVICE.complete_openings, store, project_id, actor_id, command)
            elif action == "accept_design_value":
                result = await asyncio.to_thread(SERVICE.accept_design_value, store, project_id, actor_id, command)
            elif action == "accept_room_finding":
                result = await asyncio.to_thread(SERVICE.accept_room_finding, store, project_id, actor_id, command)
            elif action == "accept_repair":
                result = await asyncio.to_thread(SERVICE.accept_repair, store, project_id, actor_id, command)
            elif action == "clear_sizes_version":
                result = await asyncio.to_thread(SERVICE.clear_sizes_version, store, project_id, actor_id, command)
            elif action == "close_voids":
                result = await asyncio.to_thread(SERVICE.close_voids_version, store, project_id, actor_id, command)
            elif action == "ensuite_version":
                result = await asyncio.to_thread(SERVICE.ensuite_version, store, project_id, actor_id, command)
            elif action == "stair_door_version":
                result = await asyncio.to_thread(SERVICE.stair_door_version, store, project_id, actor_id, command)
            elif action == "street_answer":
                result = await asyncio.to_thread(SERVICE.street_answer, store, project_id, actor_id, command)
            elif action == "artifact":
                _actor_hour(actor_id, "export")
                from acs_generation_job import JobRejected
                slot = await slots.enter_async_context(_export_slot(actor_id))
                try:
                    result = await slot.run(SERVICE.isolated_artifact, store, project_id, actor_id, command)
                except JobRejected:
                    raise PlanError("STORE_UNAVAILABLE", EXPORT_BUSY) from None
                if command.get("layout") == "legacy":
                    _log_legacy_layout(scope, locals())
            else:
                raise PlanError("PLAN_COMMAND_NOT_SUPPORTED", "الأمر غير مدعوم في مساحة المشروع.")
        except PlanError as exc:
            _log_refusal(scope, locals(), str(exc.code), HTTP._error_status(str(exc.code)))
            return await HTTP._send_plan_error(scope, send, exc)
        except E.AcsApiError as exc:
            _log_refusal(scope, locals(), exc.code, exc.status)
            return await HTTP._send_json(scope, send, exc.status, exc.envelope(HTTP._request_id(scope)))
        except Exception as exc:
            LOG.exception("workspace_failed", exc, request_id=HTTP._request_id(scope),
                          action=_action_of(locals()), project=str(locals().get("project_id") or "")[:8] or None)
            # Audit BE-10: the same envelope as every other failure (its five fields
            # and the contract), with the code the page knows.
            return await HTTP._send_json(scope, send, 503, {"ok": False, "error": {"code": "WORKSPACE_UNAVAILABLE", "message": "تعذّر فتح مساحة المشروع. حاول مجددًا؛ نسخك المحفوظة لم تُحذف.",
                                                                     "request_id": HTTP._request_id(scope), "retryable": True, "upstream": None},
                                                         "contract": E.ERROR_CONTRACT_VERSION})
        # Outside the exception-to-JSON conversion: a disconnected transport
        # must never receive a second set of headers after delivery started.
        if raw_file is not None or isinstance(result, dict) and "data_base64" in result:
            return await _send_download(scope, send, result, raw_file)
        return await HTTP._send_json(scope, send, 202 if action in {"generate", "chat_edit", "resume", "read_brief", "design"} else 200, result)
