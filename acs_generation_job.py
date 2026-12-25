# -*- coding: utf-8 -*-
# =============================================================================
# acs_generation_job.py — تنفيذ التوليد كوظيفة قابلة للإلغاء فعلاً (F-06).
#
# ما كان يحدث: التوليد يُنفَّذ في خيط داخل ThreadPoolExecutor، والمهلة تُطبَّق على
# الانتظار وحده عبر asyncio.wait_for(shield(fut)). بايثون لا تقتل خيطاً، فالخيط
# المتروك يُكمل نداء المزوّد حتى 600 ثانية أخرى وهو يحتجز أحد ثمانية مقاعد.
# تسعة عملاء متروكين يشبعون المجمّع ويحوّلون كل طلب تالٍ إلى 504 — انهيار متتالٍ.
#
# ما يحدث الآن: كل توليد عملية مستقلّة (multiprocessing). المهلة تُنهي العملية
# فعلاً — terminate ثم kill — فيتحرّر المقعد فوراً ويتوقّف استهلاك المزوّد.
#
# الحدّ المُعلَن بصدق: إلغاء عملية لا يُلغي الطلب الذي وصل مزوّد النموذج بالفعل.
# لا واجهة إلغاء في SDK المزوّد اليوم؛ ما نضمنه أن الخادم لا يبقى محتجَزاً وأن
# الرد المهجور لا يُودَع ولا ينتج مراجعة. الحدّ موصوف هنا لا مُدّعى تجاوزه.
# =============================================================================
import importlib
import multiprocessing
import os
import re
import threading
import time
import uuid

STATE_PENDING = "PENDING"
STATE_RUNNING = "RUNNING"
STATE_SUCCEEDED = "SUCCEEDED"
STATE_FAILED = "FAILED"
STATE_TIMED_OUT = "TIMED_OUT"
STATE_CANCELLED = "CANCELLED"
STATE_REJECTED = "REJECTED"

TERMINAL = (STATE_SUCCEEDED, STATE_FAILED, STATE_TIMED_OUT,
            STATE_CANCELLED, STATE_REJECTED)

EXECUTOR_PROCESS = "process"
EXECUTOR_THREAD = "thread"


def _env(name, default=""):
    v = os.environ.get(name)
    if v is None:
        return default
    v = v.strip()
    return v if v else default


def _env_int(name, default):
    try:
        return int(_env(name, str(default)))
    except (TypeError, ValueError):
        return default


def _env_float(name, default):
    try:
        return float(_env(name, str(default)))
    except (TypeError, ValueError):
        return default


CAPACITY = max(1, _env_int("ACS_JOB_CAPACITY", _env_int("ACS_WORKER_THREADS", 8)))
DEFAULT_TIMEOUT_S = _env_float("ACS_REQUEST_TIMEOUT_S", 840.0)
# A workspace generation runs as a background job the page polls, so no HTTP
# client waits on it: its deadline is its own, long enough for a large staged
# plan (each staged call can think for several minutes).
WORKSPACE_JOB_TIMEOUT_S = _env_float("ACS_WORKSPACE_JOB_TIMEOUT_S", 1800.0)
ADMISSION_WAIT_S = _env_float("ACS_JOB_ADMISSION_WAIT_S", 0.0)
TERMINATE_GRACE_S = _env_float("ACS_JOB_TERMINATE_GRACE_S", 3.0)
# FB-02: how long a worker waits for the server's answer before an AI request
# (the ledger's locked check); no answer is a no, and the request is not sent.
ASK_WAIT_S = 90.0
EXECUTOR = _env("ACS_JOB_EXECUTOR", EXECUTOR_PROCESS).lower()
START_METHOD = _env("ACS_JOB_START_METHOD", "spawn").lower()


class JobRejected(Exception):
    """لا مقعد متاح. الرفض الصريح أصدق من طابور بلا سقف ثم 504 للجميع."""


class JobError(Exception):
    def __init__(self, message, error_class=None, error_at=None):
        Exception.__init__(self, message)
        self.error_class = error_class or "Exception"
        # Where the worker failed (file:line of its innermost frame), for the
        # server log only. Never sent to a client.
        self.error_at = error_at
        self.exit_code = None   # set only when the worker process died

    @property
    def safe_message(self):
        """The worker message only if it is fixed ASCII wording, else None.

        Server logs must not carry user text or secrets. A message with
        digits, quotes or non-ASCII letters may quote a room id, a key or the
        user's (usually Arabic) words, so it is withheld; fixed wording such
        as "invalid opening identity contract" passes. The class and the
        position (error_class, error_at) are always logged.
        """
        text = str(self)
        if not _SAFE_TEXT.fullmatch(text):
            return None
        try:
            import acs_api_errors as _E
            if _E.redact(text) != text:      # key-shaped, even without digits
                return None
        except Exception:                                       # noqa: BLE001
            return None
        return text


_SAFE_TEXT = re.compile(r"[A-Za-z][A-Za-z _.,:;()/-]{0,159}")
_ORIGIN = re.compile(r"[A-Za-z0-9_.-]{1,120}:[0-9]{1,7}")


def _origin(exc):
    """file:line of the innermost traceback frame — a position, never text."""
    try:
        tb, last = exc.__traceback__, None
        while tb is not None:
            last, tb = tb, tb.tb_next
        if last is None:
            return None
        return "%s:%d" % (os.path.basename(last.tb_frame.f_code.co_filename), last.tb_lineno)
    except Exception:                                           # pragma: no cover
        return None


def _unpack_origin(payload):
    """The 4th error field (file:line) if a worker of this version sent one."""
    if isinstance(payload, (tuple, list)) and len(payload) >= 4:
        value = payload[3]
        if isinstance(value, str) and _ORIGIN.fullmatch(value):
            return value
    return None


def _classified_payload(exc):
    """F-34: يحفظ تصنيف AcsApiError عبر حدّ العملية.

    كان الأب يستلم (اسم الصنف، النصّ) وحدهما، فيصير كل عطل مصنَّف في الابنة
    JobError عند الأب، ثم يعيد classify_upstream تصنيفه من الصفر باسم الصنف
    "JobError" — وهو ليس في أي جدول — فينتهي كل شيء إلى ACS_UPSTREAM_UNKNOWN.
    هكذا ضاع تصنيفٌ صحيح صُنع في الابنة، وظهر عطلٌ محلّي «عطلاً من المزوّد».

    ما يُشحَن هنا حقول مغلّف الخطأ نفسها لا غير: رمزٌ من قائمة معلنة، ورسالةٌ
    مُنقّاة سلفاً بـE.redact، ومغلّف upstream وصفيّ. لا أثر استدعاء، ولا نصّ
    توجيه، ولا رد مزوّد خام، ولا مفتاح.
    """
    try:
        from acs_plan_review import PlanError
        if isinstance(exc, PlanError) and isinstance(exc.code, str) and re.fullmatch(r"[A-Z][A-Z0-9_]{0,79}", exc.code):
            out = {"plan_code": exc.code}
            unmet = getattr(exc, "unmet", None)
            if isinstance(unmet, list):
                # FB-41: the findings a kept layout did not clear (codes and room refs).
                out["unmet"] = [{k: i[k] for k in ("code", "room_ref", "requirement_id", "metric", "deterministic")
                                 if k in i} for i in unmet[:40] if isinstance(i, dict)]
            return out
        import acs_api_errors as _E
        if isinstance(exc, _E.AcsApiError):
            up = exc.upstream if isinstance(exc.upstream, dict) else None
            return {"acs_code": exc.code,
                    "message": _E.redact(str(exc.message))[:800],
                    "retryable": bool(exc.retryable),
                    "upstream": up}
    except Exception:                                           # noqa: BLE001
        pass
    return None


def _unpack_err(payload):
    """يقبل الشكل القديم (اسم، نصّ) والجديد (اسم، نصّ، تصنيف) معاً.

    التوافق مقصود: عمليةٌ ابنة من نشرٍ سابق قد تكون ما زالت حيّة أثناء النشر
    المتدرّج، فلا يجوز أن ينكسر الأب على شكلٍ أقصر.
    """
    if isinstance(payload, (tuple, list)):
        if len(payload) >= 3:
            return payload[0], payload[1], payload[2]
        if len(payload) == 2:
            return payload[0], payload[1], None
    return "Exception", str(payload)[:2000], None


def _reraise_classified(classified):
    """يعيد بناء AcsApiError من الحمولة المشحونة ويرفعه كما هو.

    بلا هذا يصير كل عطل مصنَّف JobError عند الأب، ثم يُصنَّف من جديد باسم صنف
    لا يعرفه أي جدول، فينتهي ACS_UPSTREAM_UNKNOWN مهما كان أصله. الرمز يُقبل
    فقط إن كان في القائمة المعلنة — فلا تحقن ابنةٌ مُخترَقة رمزاً مُختلقاً.
    """
    if not isinstance(classified, dict):
        return
    plan_code = classified.get("plan_code")
    if isinstance(plan_code, str) and re.fullmatch(r"[A-Z][A-Z0-9_]{0,79}", plan_code):
        from acs_plan_review import PlanError
        failed = PlanError(plan_code, "تعذّر إكمال مرحلة المخطط؛ راجع تفاصيل المهمة.")
        if isinstance(classified.get("unmet"), list):
            failed.unmet = classified["unmet"]
        raise failed
    code = classified.get("acs_code")
    try:
        import acs_api_errors as _E
    except Exception:                                           # noqa: BLE001
        return
    if code not in _E.HTTP_STATUS:
        return
    up = classified.get("upstream")
    # The worker raised its ACS_ALERT in its own process, whose /health nobody
    # reads (live 2026-11-29: a usage limit reached no operator). Alerted again
    # here, in the process that serves /health and the uptime workflow.
    seen = up if isinstance(up, dict) else {}
    _E.operator_alert(code, seen="worker", status=seen.get("status"), provider=seen.get("provider"),
                      provider_detail=seen.get("detail"))
    raise _E.AcsApiError(code, classified.get("message"),
                         retryable=classified.get("retryable"),
                         upstream=up if isinstance(up, dict) else None)


def _child_message(exc):
    """نصّ الخطأ كما يعبر الأنبوب — مُنقّى وبلا أثر استدعاء.

    كان يُشحَن `str(exc)` خاماً. المسار المصنَّف كان يُنقّى بـE.redact، أما
    المسار **غير** المصنَّف — أي كل استثناء لم يعرفه أحد — فكان يعبر كما هو.
    فإن حمل نصّه مفتاحاً أو إطار أثرِ استدعاء، وصل ذلك إلى JobError عند الأب،
    ومنه إلى السجلّ. المغلّف الخارج إلى العميل كان يُنقّى، لكن السجلّ ليس أقلّ
    حساسية من الجسم.

    قاسه tests/remediation/test_job_boundary.py §ز بعطلٍ نصُّه يحمل الاثنين.
    التنقية هنا هي نفسها المطبَّقة في كل مكان: acs_api_errors.redact.
    """
    text = str(exc)
    try:
        import acs_api_errors as _E
        text = _E.redact(text)
    except Exception:                                           # noqa: BLE001
        pass
    # إطارات أثر الاستدعاء لا تُنقل: الموضع يخصّ الخادم لا المستدعي، وقد
    # يفشي مسارات نشرٍ داخلية. أوّل سطرٍ يبدأ إطاراً يقطع النصّ.
    cut = len(text)
    for marker in ('\n  File "', "\nTraceback (", '\n  File \''):
        at = text.find(marker)
        if 0 <= at < cut:
            cut = at
    return text[:cut][:2000]


def _child(target, kwargs, conn, job_id=None, answers=None):  # pragma: no cover
    """جسم العملية الابنة — تُستورَد الوحدة هنا لا تُنقَل الدالّة.

    job_id: the workspace job this process serves, for its AI log events and its
    usage records (acs_workspace_progress). A thread the generation starts may
    send a usage record too, so every send holds one lock.

    answers: the parent's replies to the worker's questions (FB-02: before each
    AI request, whether the job's money allows it). One question at a time, each
    numbered; an answer that does not come within ASK_WAIT_S is a no."""
    lock = threading.Lock()
    asking = threading.Lock()
    asked = [0]

    def send(kind, payload):
        with lock:
            conn.send((kind, payload))

    def ask(event):
        if answers is None:
            return False
        with asking:
            asked[0] += 1
            send("ask", dict(event, seq=asked[0]))
            deadline = time.monotonic() + ASK_WAIT_S
            while True:
                left = deadline - time.monotonic()
                if left <= 0 or not answers.poll(left):
                    return False
                kind, reply = answers.recv()
                if kind == "answer" and isinstance(reply, dict) and reply.get("seq") == asked[0]:
                    return reply.get("ok") is True
    try:
        mod_name, fn_name = target.split(":", 1)
        mod = importlib.import_module(mod_name)
        fn = getattr(mod, fn_name)
        from acs_workspace_progress import channel, worker
        progress = lambda event: send("progress", event)        # noqa: E731
        worker(job_id, progress, ask)
        with channel(progress, job_id=job_id, ask=ask):
            value = fn(**(kwargs or {}))
        send("ok", value)
    except BaseException as exc:                                # noqa: BLE001
        try:
            send("err", (type(exc).__name__, _child_message(exc),
                         _classified_payload(exc), _origin(exc)))
        except Exception:
            pass
    finally:
        try:
            conn.close()
        except Exception:
            pass


def _unread(event):
    """A worker's progress when its caller reads none (the direct routes of the API): only a
    text service's refusal is kept, for the owner's alert in the process that serves /health."""
    told = event.get("refused") if isinstance(event, dict) else None
    if isinstance(told, dict) and type(told.get("status")) is int:
        import acs_openai
        acs_openai.heard(str(told.get("provider")), told["status"], str(told.get("kind") or ""))


def _asker(on_progress):
    """The question a worker asks before each AI request (FB-02), put to the
    caller's progress callback: False stops the request. The workspace's
    callback answers it for every job whose money it holds
    (acs_workspace_http); a caller that holds none (no callback, or one that
    only reads progress) lets it go."""
    if on_progress is None:
        return lambda event: True
    return lambda event: on_progress(event) is not False


def _answer(reply, question, on_progress):
    """The parent's answer to a worker's question; a failure to decide is a no."""
    seq = question.get("seq") if isinstance(question, dict) else None
    try:
        ok = _asker(on_progress)({k: v for k, v in question.items() if k != "seq"})
    except Exception:                                           # noqa: BLE001 — fail closed
        ok = False
    try:
        reply.send(("answer", {"seq": seq, "ok": ok is True}))
    except Exception:                                           # pragma: no cover — the worker is gone
        pass


class GenerationJob(object):
    """وظيفة توليد واحدة — بحالة معلنة وإلغاء حقيقي."""

    __slots__ = ("id", "state", "created_at", "started_at", "finished_at",
                 "request_id", "target", "result", "error", "error_class",
                 "error_code", "error_at", "job_id",
                 "_proc", "_parent", "_lock", "_cancelled", "timeout_s")

    def __init__(self, target, request_id=None, timeout_s=None, job_id=None):
        self.id = "job_" + uuid.uuid4().hex[:16]
        # The workspace job (acs_workspace_jobs.id) this run serves, if any: every
        # AI log event of the run carries it (acs_understand telemetry).
        self.job_id = job_id
        self.state = STATE_PENDING
        self.created_at = time.time()
        self.started_at = None
        self.finished_at = None
        self.request_id = request_id
        self.target = target
        self.result = None
        self.error = None
        self.error_class = None
        # F-34: رمز التصنيف كما صُنع في الابنة — يظهر في سجلّ generation_job
        # فيُقرأ العطل المحلّي عطلاً محلياً في التليمتري لا «عطل مزوّد».
        self.error_code = None
        self.error_at = None
        self.timeout_s = float(timeout_s or DEFAULT_TIMEOUT_S)
        self._proc = None
        self._parent = None
        self._lock = threading.Lock()
        self._cancelled = False

    # ------------------------------------------------------------ إلغاء ----
    def cancel(self, reason=STATE_CANCELLED):
        """يُنهي العملية فعلاً. آمن للاستدعاء مرّتين، ولا يترك عملية يتيمة."""
        with self._lock:
            self._cancelled = True
            proc = self._proc
            if self.state in TERMINAL:
                return self.state
            self.state = reason
            self.finished_at = time.time()
        if proc is not None and proc.is_alive():
            try:
                proc.terminate()
                proc.join(TERMINATE_GRACE_S)
            except Exception:                                   # pragma: no cover
                pass
            if proc.is_alive():
                try:
                    proc.kill()
                    proc.join(TERMINATE_GRACE_S)
                except Exception:                               # pragma: no cover
                    pass
        return self.state

    @property
    def cancelled(self):
        return self._cancelled

    def duration_ms(self):
        end = self.finished_at or time.time()
        start = self.started_at or self.created_at
        return int((end - start) * 1000)

    def snapshot(self):
        return {"id": self.id, "state": self.state, "request_id": self.request_id,
                "target": self.target, "created_at": self.created_at,
                "started_at": self.started_at, "finished_at": self.finished_at,
                "duration_ms": self.duration_ms(),
                "error_class": self.error_class,
                "error_code": self.error_code,
                "timeout_s": self.timeout_s}


class JobRunner(object):
    """سعة محدودة + تنفيذ في عملية قابلة للإنهاء."""

    def __init__(self, capacity=None, executor=None, start_method=None):
        self.capacity = int(capacity or CAPACITY)
        self.executor = (executor or EXECUTOR).lower()
        self._sem = threading.BoundedSemaphore(self.capacity)
        self._in_flight = {}
        # D4-05: the workspace jobs a deploy's drain stopped; no further run of them starts.
        self._stopped_jobs = set()
        self._lock = threading.Lock()
        self._stats = {"submitted": 0, "succeeded": 0, "failed": 0,
                       "timed_out": 0, "rejected": 0, "cancelled": 0}
        method = (start_method or START_METHOD)
        try:
            self._ctx = multiprocessing.get_context(method)
        except ValueError:                                      # pragma: no cover
            self._ctx = multiprocessing.get_context()

    # ------------------------------------------------------------ قياسات ---
    def in_flight(self):
        with self._lock:
            return len(self._in_flight)

    def available(self):
        return max(0, self.capacity - self.in_flight())

    def stats(self):
        with self._lock:
            return dict(self._stats)

    def health_status(self):
        return {"executor": self.executor, "capacity": self.capacity,
                "in_flight": self.in_flight(), "available": self.available(),
                "cancellable": self.executor == EXECUTOR_PROCESS,
                "start_method": getattr(self._ctx, "_name", "unknown"),
                "stats": self.stats(),
                "boundary_note": ("terminating the worker frees the server slot and "
                                  "stops local work; a request already accepted by "
                                  "the model provider is not recalled — no provider "
                                  "cancellation API is claimed")}

    # ------------------------------------------------------------ تشغيل ----
    def run(self, target, kwargs=None, timeout_s=None, request_id=None,
            on_event=None, on_progress=None, job_id=None):
        """ينفّذ target ("module:function") ويعيد النتيجة أو يرفع JobError.

        عند المهلة: تُنهى العملية، يتحرّر المقعد، ويُرفَع TimeoutError."""
        job = GenerationJob(target, request_id=request_id, timeout_s=timeout_s, job_id=job_id)
        if not self._sem.acquire(blocking=ADMISSION_WAIT_S > 0,
                                 timeout=ADMISSION_WAIT_S or None):
            job.state = STATE_REJECTED
            job.finished_at = time.time()
            with self._lock:
                self._stats["rejected"] += 1
            if on_event:
                on_event(job)
            raise JobRejected("all %d generation slots are busy" % self.capacity)
        with self._lock:
            stopped = job_id is not None and job_id in self._stopped_jobs
            if not stopped:
                self._in_flight[job.id] = job
                self._stats["submitted"] += 1
        if stopped:
            self._sem.release()
            job.state = STATE_REJECTED
            job.finished_at = time.time()
            if on_event:
                on_event(job)
            raise JobRejected("the server is stopping: workspace job %s starts no worker" % job_id)
        try:
            return self._execute(job, kwargs or {}, on_event, on_progress)
        finally:
            with self._lock:
                self._in_flight.pop(job.id, None)
            try:
                self._sem.release()
            except ValueError:                                  # pragma: no cover
                pass

    def stop_job(self, job_id):
        """A deploy's drain (acs_workspace_http.release_on_shutdown): the workers
        serving workspace job ``job_id`` are stopped, and no further run of it
        starts. Each stopped run ends as a worker that died (JobError, its exit
        code the signal's, negative). Returns how many were stopped."""
        if job_id is None:
            return 0
        with self._lock:
            self._stopped_jobs.add(job_id)
            jobs = [job for job in self._in_flight.values() if job.job_id == job_id]
        for job in jobs:
            job.cancel(STATE_CANCELLED)
        return len(jobs)

    def _execute(self, job, kwargs, on_event, on_progress=None):
        if self.executor == EXECUTOR_THREAD:
            return self._execute_thread(job, kwargs, on_event, on_progress)
        parent, child = self._ctx.Pipe(duplex=False)
        # FB-02: the worker's questions come on the first pipe, the answers go back on this one.
        answers, reply = self._ctx.Pipe(duplex=False)
        proc = self._ctx.Process(target=_child, args=(job.target, kwargs, child, job.job_id, answers),
                                 daemon=True)
        job._proc = proc
        job._parent = parent
        job.started_at = time.time()
        job.state = STATE_RUNNING
        proc.start()
        if job.cancelled and proc.is_alive():
            proc.terminate()                # stopped (stop_job) before its worker started
        child.close()                       # الأب لا يحتفظ بطرف الكتابة
        answers.close()                     # ولا بطرف قراءة الأجوبة
        # ملاحظة دقيقة: TimeoutError في بايثون ٣ صنف فرعي من OSError. لو رُفِعت
        # داخل هذه المحاولة لالتقطها معالج (EOFError, OSError) وحوّلها JobError،
        # فتضيع المهلة ولا يراها المستدعي. لذلك تُرفَع بعد الخروج من المحاولة.
        timed_out = False
        try:
            deadline = time.monotonic() + job.timeout_s
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not parent.poll(remaining):
                    timed_out = True
                    job.cancel(STATE_TIMED_OUT)
                    break
                kind, payload = parent.recv()
                if kind == "ask":
                    _answer(reply, payload, on_progress)
                    continue
                if kind != "progress":
                    break
                (on_progress or _unread)(payload)
        except (EOFError, OSError) as exc:
            if timed_out:                       # لا نُخفي المهلة خلف خطأ أنبوب
                raise
            job.state = STATE_FAILED
            job.error_class = type(exc).__name__
            job.finished_at = time.time()
            with self._lock:
                self._stats["failed"] += 1
            if on_event:
                on_event(job)
            # رمزُ خروج الابنة هو الدليل الوحيد على *كيف* ماتت: 0 خرجت طبيعياً
            # بلا إرسال · موجب رفعت استثناءً · سالب قتلتها إشارة (‑9 = SIGKILL،
            # ‑11 = خطأ تجزئة). بلا هذا السطر يبدو كل موت واحداً، فيُقرأ عطلُ
            # بيئةٍ عطلاً في نقل التصنيف. أثبت هذا الرقمُ فعلاً أن الابنة كانت
            # تُعيد تنفيذ ملفّ الاختبار (spawn/_fixup_main_from_path) وتموت
            # قبل الإرسال، لا أن الحدّ يفقد التصنيف.
            code = None
            try:
                proc.join(TERMINATE_GRACE_S)
                code = proc.exitcode
            except Exception:                                   # pragma: no cover
                code = None
            died = JobError(
                "the generation worker died before returning a result "
                "(child exit code: %s)" % ("unknown" if code is None else code),
                type(exc).__name__)
            died.exit_code = code if type(code) is int else None
            raise died
        finally:
            for end in (parent, reply):
                try:
                    end.close()
                except Exception:                               # pragma: no cover
                    pass
            if proc.is_alive():
                proc.terminate()
            proc.join(TERMINATE_GRACE_S)
            if proc.is_alive():                                 # pragma: no cover
                proc.kill()
                proc.join(TERMINATE_GRACE_S)
        if timed_out:
            with self._lock:
                self._stats["timed_out"] += 1
            if on_event:
                on_event(job)
            raise TimeoutError("generation exceeded %d s and the worker was "
                               "terminated" % int(job.timeout_s))
        job.finished_at = time.time()
        if kind == "ok":
            job.state = STATE_SUCCEEDED
            job.result = payload
            with self._lock:
                self._stats["succeeded"] += 1
            if on_event:
                on_event(job)
            return payload
        job.state = STATE_FAILED
        job.error_class, job.error, classified = _unpack_err(payload)
        job.error_at = _unpack_origin(payload)
        if isinstance(classified, dict):
            job.error_code = classified.get("acs_code")
        with self._lock:
            self._stats["failed"] += 1
        if on_event:
            on_event(job)
        _reraise_classified(classified)     # F-34: التصنيف يعبر حدّ العملية
        raise JobError(job.error, job.error_class, job.error_at)

    def _execute_thread(self, job, kwargs, on_event, on_progress=None):
        """مسار احتياطي للتطوير فقط — لا يضمن الإلغاء، ويقول ذلك."""
        box = {}

        def _run():
            try:
                mod_name, fn_name = job.target.split(":", 1)
                fn = getattr(importlib.import_module(mod_name), fn_name)
                from acs_workspace_progress import channel
                with channel(on_progress, job_id=job.job_id, ask=_asker(on_progress)):
                    box["ok"] = fn(**kwargs)
            except BaseException as exc:                        # noqa: BLE001
                box["err"] = (type(exc).__name__, str(exc)[:2000],
                              _classified_payload(exc), _origin(exc))

        th = threading.Thread(target=_run, daemon=True)
        job.started_at = time.time()
        job.state = STATE_RUNNING
        th.start()
        th.join(job.timeout_s)
        if th.is_alive():
            job.state = STATE_TIMED_OUT
            job.finished_at = time.time()
            with self._lock:
                self._stats["timed_out"] += 1
            if on_event:
                on_event(job)
            raise TimeoutError("generation exceeded %d s; the thread executor cannot "
                               "cancel the worker — use the process executor"
                               % int(job.timeout_s))
        job.finished_at = time.time()
        if "err" in box:
            job.state = STATE_FAILED
            job.error_class, job.error, classified = _unpack_err(box["err"])
            job.error_at = _unpack_origin(box["err"])
            if isinstance(classified, dict):
                job.error_code = classified.get("acs_code")
            with self._lock:
                self._stats["failed"] += 1
            if on_event:
                on_event(job)
            _reraise_classified(classified)  # F-34: نفس السلوك في المسارين
            raise JobError(job.error, job.error_class, job.error_at)
        job.state = STATE_SUCCEEDED
        job.result = box.get("ok")
        with self._lock:
            self._stats["succeeded"] += 1
        if on_event:
            on_event(job)
        return job.result


_DEFAULT = None
_DEFAULT_LOCK = threading.Lock()


def default_runner():
    global _DEFAULT
    with _DEFAULT_LOCK:
        if _DEFAULT is None:
            _DEFAULT = JobRunner()
        return _DEFAULT


def stop_job(job_id):
    """Stop the worker of workspace job ``job_id`` and start none for it again
    (JobRunner.stop_job). Returns how many were stopped."""
    return default_runner().stop_job(job_id)


def reset_default_runner():
    """للاختبار فقط."""
    global _DEFAULT
    with _DEFAULT_LOCK:
        _DEFAULT = None


def health_status():
    return default_runner().health_status()


# ------------------------------------------------- أهداف اختبارية معلنة ----
def _sleep_forever(seconds=86400.0, **_):                       # pragma: no cover
    """هدف اصطناعي: مزوّد لا يردّ. يُستعمل في اختبار الإلغاء وحده."""
    marker = _env("ACS_JOB_TEST_MARKER", "")
    if marker:
        try:
            with open(marker, "w", encoding="utf-8") as f:
                f.write(str(os.getpid()))
        except Exception:
            pass
    time.sleep(float(seconds))
    return "never"


def _echo(value=None, **_):                                     # pragma: no cover
    return value


def _boom(message="synthetic provider failure", **_):           # pragma: no cover
    raise RuntimeError(message)


def _boom_classified(code=None, **_):                           # pragma: no cover
    """هدف اصطناعي: عطلٌ **مصنَّف** كما يصنعه مسار النموذج داخل الابنة.

    يثبت F-34 عبر عملية حقيقية: قبل الإصلاح كان هذا الرمز يصل الأب
    JobError(error_class="AcsApiError") ثم يُعاد تصنيفه ACS_UPSTREAM_UNKNOWN
    فيصير 502 «عطل من مزوّد النموذج» عن عطل محلّي بحت.
    """
    import acs_api_errors as _E
    raise _E.AcsApiError(code or _E.ACS_INTEGRATION_ERROR,
                         upstream={"provider": "anthropic", "kind": "TypeError",
                                   "fault": "local_integration",
                                   "parameter": "thinking"})
