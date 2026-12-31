# -*- coding: utf-8 -*-
# =============================================================================
# acs_understand_api.py  --  خدمة محرّك الفهم (FastAPI)
# يستقبل وصفاً نصّياً (أو PDF) ويعيد Building JSON عبر Claude، ليعرضه موقع العميل.
#
#   pip install fastapi uvicorn anthropic pypdf python-multipart
#   export ANTHROPIC_API_KEY=sk-ant-...
#   export ACS_LLM_MODEL=claude-sonnet-5     # راجع docs.claude.com لأحدث معرّف
#   uvicorn acs_understand_api:app --host 0.0.0.0 --port 8000
#
# نقاط النهاية:
#   POST /v1/understand        {text, model?}            -> {building}
#   POST /v1/understand/pdf    (ملف PDF multipart)        -> {building}
#   GET  /health
# =============================================================================

import os
import json
import re
import time
import asyncio
import threading
import uuid
import concurrent.futures
from collections import defaultdict, deque
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field

import acs_understand as U
import acs_api_errors as E
import acs_logging as LOGGING
import acs_build_info as BUILD
import acs_rate_limit as RL
import acs_spend_ledger as SPEND
import acs_upload_security as UPLOAD
import acs_engineering_authority as EA
import acs_cpu_pool as CPU
import acs_generation_job as JOBS
import acs_provider as PROV
import acs_async_jobs as ASYNC_JOBS
import acs_plan_http as PLAN_HTTP
import acs_auth_gateway as AUTH_GATEWAY

LOG = LOGGING.StructuredLogger(service="ACS Understanding Engine",
                               version=BUILD.SERVICE_VERSION)

SERVICE_NAME = "ACS Understanding Engine"
SERVICE_VERSION = "1.3"

def _production():
    """ACS_ENV as the rest of the server reads it (unset = development)."""
    return os.environ.get("ACS_ENV", "development").strip().lower() == "production"


# Audit BE-12/SEC-04: the interactive docs and the OpenAPI schema listed every
# route of the live server. Production serves neither; development and the
# tests keep them.
_DOCS_OFF = {"docs_url": None, "redoc_url": None, "openapi_url": None} if _production() else {}
app = FastAPI(title="ACS Understanding API", version=SERVICE_VERSION, **_DOCS_OFF)

# ---------------------------------------------------------------------------
# عقد الرد: كل رد — نجاحاً كان أو فشلاً — كائن JSON واحد صالح. لا traceback،
# ولا صفحة HTML، ولا كائنان مُلصقان. راجع acs_api_errors.py.
# ---------------------------------------------------------------------------
REQUEST_ID_HEADER = "X-Request-ID"


def request_id_of(request: Request) -> str:
    rid = getattr(request.state, "request_id", None)
    if rid:
        return rid
    rid = (request.headers.get(REQUEST_ID_HEADER) or "").strip()[:64] or E.new_request_id()
    try:
        request.state.request_id = rid
    except Exception:
        pass
    return rid


def _error_response(request, err: "E.AcsApiError"):
    rid = request_id_of(request)
    body = err.envelope(rid)
    headers = {REQUEST_ID_HEADER: rid}
    if err.retry_after:
        headers["Retry-After"] = str(int(err.retry_after))
    # سجلّ الخادم: الرمز والمعرّف فقط — لا مفاتيح ولا رؤوس تفويض ولا نص الزائر.
    fields = dict(request_id=rid, endpoint=request.url.path,
                  error_code=err.code, status=err.status,
                  upstream_class=(err.upstream or {}).get("kind")
                  if isinstance(getattr(err, "upstream", None), dict) else None,
                  retry_after=err.retry_after)
    # Probes (404/405) are not errors and a client's mistake is a warning; only
    # what the server failed is an error (audit 2026-11-29, RO-04).
    if err.status >= 500:
        LOG.error("request_failed", **fields)
    elif err.status in (404, 405):
        LOG.info("request_failed", **fields)
    else:
        LOG.warn("request_failed", **fields)
    return JSONResponse(status_code=err.status, content=body, headers=headers)


@app.middleware("http")
async def acs_envelope_middleware(request: Request, call_next):
    """يمنح كل طلب معرّفاً، ويضمن أن أي انفلات يخرج مغلّفاً JSON.

    مُسجَّل **قبل** CORS عمداً: Starlette يجعل آخر وسيط مُضاف هو الأخارجي، فيبقى
    CORS محيطاً بهذا — فتحمل ردود الأخطاء ترويسات CORS ويقرأها المتصفّح بدل أن
    يراها فشل شبكة مبهماً. معالج `Exception` وحده يقع خارج CORS، فلا نتّكل عليه.
    """
    rid = request_id_of(request)
    try:
        response = await call_next(request)
    except E.AcsApiError as err:
        return _error_response(request, err)
    except Exception as exc:                       # noqa: BLE001 — لا شيء يخرج غير مغلّف
        # F-18: لا traceback خام في مسار الطلب. الـtraceback يتجاوز التعقيم وقد
        # يحمل جسم طلب المزوّد — أي وصف الزائر — إلى السجلّ.
        LOG.exception("unhandled_request_error", exc,
                      request_id=rid, endpoint=request.url.path,
                      method=request.method)
        # Audit BE-10: the class name is the log line's, never the page's.
        return _error_response(request, E.AcsApiError(E.ACS_INTERNAL))
    response.headers[REQUEST_ID_HEADER] = rid
    return response


# يسمح لموقع العميل (static HTML) بالنداء من المتصفح.
# الافتراضي الآمن هو عناوين الواجهة الرسمية — لا "*" — حتى لا ينفتح
# الخادم للجميع إذا نُشر بلا ضبط. اضبط ACS_ALLOWED_ORIGINS لتجاوزه
# (نطاقات مفصولة بفواصل)؛ "*" مسموح صراحةً للتطوير المحلي فقط.
# نطاق المالك هو عنوان الموقع الأساسي (public/app/boot/api-base.js OFFICIAL_ORIGIN).
_DEFAULT_ORIGIN = "https://acscube.com"
# عناوين الموقع الإضافية (api-base.js OTHER_OFFICIAL_ORIGINS).
_DEFAULT_ORIGINS = (_DEFAULT_ORIGIN + ",https://www.acscube.com,https://sprightly-selkie-d906c3.netlify.app"
                    ",https://naifmusfer.com,https://www.naifmusfer.com")


def _cors_origins():
    values = os.environ.get("ACS_ALLOWED_ORIGINS", _DEFAULT_ORIGINS).split(",")
    origins = [v.strip().rstrip("/") for v in values if v.strip()]
    if _production():
        origins = [o for o in origins if o != "*"]
    return origins or _DEFAULT_ORIGINS.split(",")


_origins = _cors_origins()
# Sign-in and email links return to the official address the page was opened on.
AUTH_GATEWAY.set_official_origins(_origins)
app.add_middleware(PLAN_HTTP.PlanCommandMiddleware)
import acs_workspace_http as WORKSPACE_HTTP
import acs_design_finisher as FINISHER
import acs_openai_design as OAD
app.add_middleware(WORKSPACE_HTTP.WorkspaceMiddleware)
app.add_middleware(ASYNC_JOBS.AsyncGenerationMiddleware)
import acs_ingress as _INGRESS
app.add_middleware(_INGRESS.BodyCap)   # before any parser or admin guard reads a body
app.add_middleware(
    CORSMiddleware, allow_origins=_origins, allow_methods=["GET", "HEAD", "POST"],
    allow_headers=["Authorization", "Content-Type", REQUEST_ID_HEADER, "Idempotency-Key",
                   "X-ACS-Job-ID", "X-ACS-Job-Token", "X-ACS-Admin-Token"],
    expose_headers=[REQUEST_ID_HEADER, "Retry-After"],
)


class SecurityHeaders:
    """Audit SEC-05/BE-12: nosniff was set by two sub-apps only and HSTS nowhere.
    Every response of this server, whichever layer answered it, carries the three
    headers below; a header a layer set itself is kept as it is. CORP same-site
    leaves the page's own requests alone: they are CORS requests, which the policy
    does not govern."""

    HEADERS = ((b"x-content-type-options", b"nosniff"),
               (b"strict-transport-security", b"max-age=31536000"),
               (b"cross-origin-resource-policy", b"same-site"))

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            return await self.app(scope, receive, send)

        async def stamped(message):
            if message.get("type") == "http.response.start":
                headers = list(message.get("headers") or [])
                have = {bytes(k).lower() for k, _ in headers}
                headers += [(k, v) for k, v in self.HEADERS if k not in have]
                message = dict(message, headers=headers)
            await send(message)
        return await self.app(scope, receive, stamped)


app.add_middleware(SecurityHeaders)       # on every response: only the request line is outside it, and it sends none of its own
app.add_middleware(LOGGING.RequestLine)   # one line per request (audit PDPL-09); added last, so outermost


# ── معالجات الاستثناءات: لا مسار فشل واحد يخرج بغير JSON ────────────────────
@app.exception_handler(E.AcsApiError)
async def _h_acs(request: Request, exc: E.AcsApiError):
    return _error_response(request, exc)


@app.exception_handler(RequestValidationError)
async def _h_validation(request: Request, exc: RequestValidationError):
    # لا نُعيد كائن pydantic الخام: قد يحمل جسم الطلب كاملاً في `input`.
    try:
        fields = ".".join(str(p) for p in (exc.errors()[0].get("loc") or [])[-2:])
    except Exception:
        fields = ""
    return _error_response(request, E.AcsApiError(
        E.ACS_VALIDATION_FAILED,
        "بيانات الطلب لا تطابق العقد المطلوب%s." % (" (%s)" % fields if fields else "")))


# يُسجَّل على صنف Starlette **وعلى** صنف FastAPI معاً: مُوجِّه Starlette يرمي
# صنفه الأعلى عند 404/405، والبحث عن المعالج يصعد في سلسلة الوراثة لا ينزل —
# فمعالجٌ مسجَّل على الصنف الفرعي وحده لا يلتقط 404 إطلاقاً، فتعود صيغة
# {"detail": "..."} الافتراضية بدل المغلّف.
@app.exception_handler(StarletteHTTPException)
@app.exception_handler(HTTPException)
async def _h_http(request: Request, exc):
    status = int(getattr(exc, "status_code", 500) or 500)
    code = {400: E.ACS_BAD_REQUEST, 404: E.ACS_NOT_FOUND, 405: E.ACS_METHOD_NOT_ALLOWED,
            413: E.ACS_PAYLOAD_TOO_LARGE, 422: E.ACS_UNPROCESSABLE,
            429: E.ACS_RATE_LIMITED, 503: E.ACS_NOT_CONFIGURED,
            504: E.ACS_TIMEOUT}.get(status, E.ACS_INTERNAL)
    detail = exc.detail if isinstance(getattr(exc, "detail", None), str) else None
    # نصوص Starlette الجاهزة إنجليزية وعامّة؛ رسالتنا العربية أوضح للمستخدم.
    if detail in ("Not Found", "Method Not Allowed", "Internal Server Error",
                  "Unprocessable Entity", "Bad Request", None, ""):
        detail = None
    err = E.AcsApiError(code, detail or E.MESSAGE_AR.get(code), status=status)
    ra = (getattr(exc, "headers", None) or {}).get("Retry-After")
    if ra:
        err.retry_after = ra
    return _error_response(request, err)


@app.exception_handler(Exception)
async def _h_any(request: Request, exc: Exception):
    return _error_response(request, E.AcsApiError(E.ACS_INTERNAL))

# ---------------------------------------------------------------------------
# حماية الخادم العام: حدّ طلبات لكل IP + حدّ يومي إجمالي + حدّ حجم النص.
# الخادم مفتوح للزوّار، والمفتاح عليه — بلا هذا يمكن استنزاف الرصيد في دقائق.
# ---------------------------------------------------------------------------
def env_int(name, default):
    """قراءة عدد صحيح من البيئة بلا إسقاط الخدمة عند الاستيراد.

    F-19: كان `int(os.environ.get(...))` يرفع ValueError على القيمة الفارغة،
    و`.env.example` نفسه يشحن `ACS_MAX_BUILDING=` و`ACS_MAX_UPLOAD_MB=` فارغَين
    مع تعليمة `cp .env.example .env` — فينكسر استيراد الوحدة كلّها ولا يقلع
    الخادم إطلاقاً. القيمة الفارغة أو غير الرقمية أو غير الموجبة تعود إلى
    الافتراضي المُعلن. نفس المعالجة الموجودة أصلاً في acs_rate_limit.env_int.
    """
    default = int(default)
    raw = os.environ.get(name)
    if raw is None or not str(raw).strip():
        return default
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        return default
    return value if value > 0 else default


RL_GEN_HOUR  = env_int("ACS_RL_GEN_HOUR", 8)       # توليد/زائر/ساعة
RL_GEN_DAY   = env_int("ACS_RL_GEN_DAY", 25)       # توليد/زائر/يوم
RL_EDIT_HOUR = env_int("ACS_RL_EDIT_HOUR", 30)     # تعديلات/زائر/ساعة
RL_GLOBAL_DAY = RL.limits_from_env()["global_day"]  # سقف يومي للخادم كله
MAX_TEXT = env_int("ACS_MAX_TEXT", 60000)          # حرفاً لكل طلب
MAX_UPLOAD = env_int("ACS_MAX_UPLOAD_MB", 12) * 1024 * 1024
MAX_BUILDING = env_int("ACS_MAX_BUILDING", 900000)   # حجم النموذج في /v1/edit
# F-20: سقف مجموع أحرف الملاحظات في /v1/edit و/v1/understand/image. كان الحقل
# بلا أي حدّ حجم ويُمرَّر إلى المُوجّه بـtruncate=False، فأربعون ملاحظة بعشرة
# ملايين حرف تُقبل وتُنسخ عبر حدّ العملية.
MAX_NOTES = env_int("ACS_MAX_NOTES_CHARS", 20000)
# ACS_ALLOWED_MODELS إن ضُبط يعلو كل شيء. وإلّا تُشتقّ القائمة من المزوّد
# المحلول — فالافتراضي المدفون `claude-sonnet-5,claude-haiku-4-5` كان يرفض كل
# معرّف deepseek، فيقلع الخادم ثم يردّ /ready بـ503 على ضبطٍ صحيح تماماً.
# على المزوّد anthropic (الافتراضي) الناتج مطابقٌ حرفياً لما كان.
ALLOWED_MODELS = PROV.allowed_models()


def _upload_error(exc):
    """يحوّل رفض الرفع إلى مغلّف الخطأ القياسي — 4xx لا 500، وبلا اسم ملفّ خام."""
    code = getattr(exc, "code", "UPLOAD_REJECTED")
    too_big = code in ("IMAGE_TOO_LARGE", "PDF_TOO_LARGE", "JSON_TOO_LARGE",
                       "DXF_TOO_LARGE", "IMAGE_TOO_MANY_PIXELS",
                       "IMAGE_SIDE_TOO_LARGE", "IMAGE_PIXEL_BUDGET_EXCEEDED",
                       "PDF_TOO_MANY_PAGES", "TOO_MANY_FILES")
    api = E.AcsApiError(
        E.ACS_PAYLOAD_TOO_LARGE if too_big else E.ACS_UNPROCESSABLE,
        getattr(exc, "message_ar", None) or "تعذّر قبول الملفّ المرفوع.")
    return api


def _safe_model(m):
    """لا يختار الزائر النموذج — إلا من قائمة مسموحة صراحةً."""
    m = (m or "").strip()
    return m if m in ALLOWED_MODELS else None

# F-04: الحدّ صار في acs_rate_limit — مخزن ذرّي مشترك (Redis) أو ذاكرة محدودة
# المفاتيح. الحدّ داخل العملية وحده كان يتضاعف مع كل عامل ومع كل نسخة، ويتسرّب
# مع كل هوية مزوّرة. التفاصيل والاختبارات في acs_rate_limit.py.
TRUSTED_HOPS = RL.trusted_hops()
_LIMITER = RL.default_limiter()


def _client_ip(request: Request) -> str:
    """هويّة العميل — منطق الرؤوس كلّه في acs_rate_limit.client_identity.

    X-Real-IP لم يعد يُصدَّق افتراضياً: كان يمنح كل طلب دلواً جديداً."""
    try:
        headers = {k.lower(): v for k, v in request.headers.items()}
    except Exception:                                           # pragma: no cover
        headers = {}
    peer = request.client.host if request.client else None
    return RL.client_identity(headers, peer)


def _too_many(msg, wait):
    """429 دائماً بجسد JSON صالح وترويسة Retry-After — الحدود كما هي بلا تخفيف."""
    return E.AcsApiError(E.ACS_RATE_LIMITED, msg, retryable=True,
                         retry_after=max(1, int(wait or 60)))


def guard(request: Request, kind: str = "gen", path: str = "quick"):
    """يطبّق الحدّ المشترك. الترتيب محفوظ: العام يُفحَص بلا استهلاك، ثم حدّ
    الزائر، ثم يُستهلك العام — وإلا أطفأ زائرٌ مرفوضٌ الخدمة للجميع.

    FB-02: then the money ledger (acs_spend_ledger), before any provider call.
    These direct endpoints run only in development and test (acs_async_jobs
    closes them elsewhere); their cost is not measured per call, so the
    path's whole ceiling is booked and kept."""
    ip = _client_ip(request)
    decision = _LIMITER.check(ip, kind)
    if not decision.get("allowed"):
        raise _too_many(decision.get("message")
                        or "تجاوزت الحدّ المسموح. أعِد المحاولة لاحقاً.",
                        decision.get("retry_after"))
    actor = (request.scope.get("state") or {}).get("authenticated_user_id")
    hold = SPEND.hold_key("call", uuid.uuid4())
    try:
        SPEND.reserve(None, hold, path, actor if isinstance(actor, str) else None, SPEND.CEILING_CENTS[path])
    except SPEND.Refused as exc:
        raise _too_many(str(exc), 3600)
    except SPEND.Unavailable as exc:
        raise E.AcsApiError(E.ACS_NOT_CONFIGURED, str(exc), retryable=True)
    SPEND.settle(None, hold, None, path=path)
    return decision


def _cap(text: str) -> str:
    if len(text) > MAX_TEXT:
        raise E.AcsApiError(E.ACS_PAYLOAD_TOO_LARGE,
                            "الوصف طويل جداً (%d حرف). الحدّ %d — اختصره أو قسّمه."
                            % (len(text), MAX_TEXT))
    return text


#: سقوف مسح الوزن. المسح نفسه يجب ألّا يصير هجوماً على بنيةٍ متداخلة.
_WEIGH_MAX_NODES = 20000
_WEIGH_MAX_DEPTH = 12


def _string_weight(value, budget, _depth=0, _seen=None):
    """مجموع أطوال **كل** السلاسل داخل قيمة، بمسحٍ محدود يتوقّف عند الميزانية.

    يُحسَب المفتاح والقيمة معاً: كلاهما يصل التوجيه.
    """
    if _seen is None:
        _seen = [0]                                   # عدّاد عُقَد مشترك
    total = 0
    if _depth > _WEIGH_MAX_DEPTH:
        return budget + 1                             # عمق مريب: يُعدّ تجاوزاً
    if isinstance(value, str):
        return len(value)
    if isinstance(value, dict):
        items = value.items()
    elif isinstance(value, (list, tuple)):
        items = ((None, v) for v in value)
    else:
        # كائن pydantic أو ما شابه: تُقرأ حقوله المعلنة إن وُجدت.
        data = getattr(value, "__dict__", None)
        if not isinstance(data, dict):
            return 0
        items = data.items()
    for key, item in items:
        _seen[0] += 1
        if _seen[0] > _WEIGH_MAX_NODES:
            return budget + 1                         # بنية أوسع من أن تُقاس
        if isinstance(key, str):
            total += len(key)
        total += _string_weight(item, budget, _depth + 1, _seen)
        if total > budget:
            return total                              # خروج مبكر: لا مسح زائد
    return total


def _cap_notes(notes) -> None:
    """F-20: سقف على الملاحظات — نصّاً واحداً أو قائمة كائنات.

    كان MAX_NOTES غير موجود أصلاً: الحقل `notes` في /v1/edit يُفحص عدده (٤٠)
    ولا يُفحص حجمه، ثم يُدرَج حرفياً في نصّ التوجيه بـtruncate=False.
    """
    if not notes:
        return
    if isinstance(notes, str):
        total = len(notes)
    else:
        # W1-E: كان العدّ مقصوراً على أربعة مفاتيح — text/layer/floor/room —
        # فأيّ مفتاحٍ آخر لا يُحسب إطلاقاً. مقيس: `[{"kind": "A"*10_000_000}]`
        # يمرّ، و`[{"kind": "A"*5_000_000}] × 40` (٢٠٠ م.ب) يمرّ كذلك، بينما
        # ٣٠ ٠٠٠ حرفاً في `text` تُرفض. والملاحظات تُدرَج في التوجيه
        # بـ`truncate=False`، فالمقياس يجب أن يكون ما يصل التوجيه فعلاً:
        # **كل** سلسلة في الملاحظة، مهما كان مفتاحها وعمقها.
        total = _string_weight(notes, MAX_NOTES)
    if total > MAX_NOTES:
        raise E.AcsApiError(
            E.ACS_PAYLOAD_TOO_LARGE,
            "الملاحظات طويلة جداً (%d حرف). الحدّ %d — اختصرها أو أرسلها على دفعات."
            % (total, MAX_NOTES))


async def _read_capped(upload, budget, seen=0):
    """F-21: يقرأ الملفّ المرفوع على دفعات ويتوقّف فور تجاوز MAX_UPLOAD.

    كان `await file.read()` يُحضر الجسد كلّه إلى الذاكرة قبل أي فحص حجم، وكان
    MAX_UPLOAD مُعلناً في /health وغير مستعمَل في أي مقارنة في المستودع كلّه
    (موضعان فقط: تعريفه وعرضه). جسد ٤ غيغابايت كان يصير مقيماً في الذاكرة قبل
    أن يُستشار حدّ الاثني عشر ميغابايت.
    """
    chunks = []
    total = 0
    while True:
        chunk = await upload.read(262144)
        if not chunk:
            break
        total += len(chunk)
        if total + seen > budget:
            raise E.AcsApiError(
                E.ACS_PAYLOAD_TOO_LARGE,
                "حجم الرفع أكبر من الحدّ المسموح (%d ميغابايت)."
                % (budget // (1024 * 1024)))
        chunks.append(chunk)
    return b"".join(chunks), total


# ---------------------------------------------------------------------------
# مهلة صريحة على كل توليد: العامل المحجوز بلا سقف يبتلع خيطاً ثم تقتله البوّابة،
# فيصل العميل انقطاعٌ بلا جسد رد — لا يمكن تصنيفه ولا عرضه. هنا نردّ 504 بجسد JSON.
# الخيط المتروك يُكمل ثم تُهمَل نتيجته: بايثون لا تقتل خيطاً، ولا ندّعي أننا نفعل.
# ---------------------------------------------------------------------------
REQUEST_TIMEOUT_S = float(os.environ.get("ACS_REQUEST_TIMEOUT_S", "840"))
_POOL = concurrent.futures.ThreadPoolExecutor(
    max_workers=env_int("ACS_WORKER_THREADS", 8),
    thread_name_prefix="acs-gen")
_JOBS = JOBS.default_runner()

# ── أهداف الوظائف: أسماءٌ لا حرفيّاتٍ مبعثرة ────────────────────────────────
# لا يتغيّر شيء في زمن التشغيل — القيم هي القيم نفسها. الفرق أن «أي وحدة
# تنفّذ التوليد» صار نقطةَ ضبطٍ مسمّاة بدل أربع سلاسل متكرّرة.
#
# ولماذا يهمّ: العامل يعمل في **عملية أخرى** تستورد الوحدة باسمها
# (`importlib.import_module`). فترقيعُ `acs_understand.understand` في عملية
# الاختبار لا يبلغ الابنة إطلاقاً — تنادي الأصل. ثلاثة توكيدات في
# tests/phase9_2/test_backend_contract.py كانت تعتمد على ذلك الترقيع، فكانت
# تُدخِل عطلاً لا يراه الخادم قطّ، ويصل المستخدمَ عطلُ الأصل بدله:
#     متوقَّع 504/ACS_TIMEOUT · واقع 502/ACS_UPSTREAM_UNKNOWN (RuntimeError)
# صار بإمكان الاختبار أن يوجّه الهدف إلى وحدة عطلٍ حقيقية، فيقع العطل حيث
# يقع في الإنتاج: داخل العامل، وعبر حدّ العملية نفسه.
TARGET_UNDERSTAND = "acs_understand:understand"
TARGET_UNDERSTAND_IMAGES = "acs_understand:understand_images"
TARGET_APPLY_NOTES = "acs_understand:apply_notes"

# ---------------------------------------------------------------------------
# KI-14/F-46 · مجمّع العمل الحاسوبيّ. مدقّقات الرفع كانت تُستدعى متزامنةً داخل
# `async def`، فتوقف الحلقة كلّها: ٤٤٩ms لصورة واحدة مقبولة، و١٤٩٠ms لدفعة
# **مرفوضة** — أي أن الرفض نفسه كان سلاح حرمانٍ من الخدمة. القياس في
# tests/remediation/test_event_loop.py.
# ---------------------------------------------------------------------------
_CPU = CPU.default_pool()


async def _validate(target, *args):
    """يشغّل مدقّقاً معلناً خارج الحلقة، ويترجم أعطال المجمّع إلى مغلّف الأخطاء.

    الرفض (UploadRejected) يصعد كما هو ليعالجه `_upload_error` بلا تغيير في
    عقد الأخطاء. أما الإشباع والمهلة وموت العامل فأعطال خادم مصنّفة.
    """
    try:
        return await CPU.run(target, args)
    except CPU.PoolSaturated as exc:
        LOG.warn("validation_rejected", detail=str(exc)[:200],
                 in_flight=_CPU.in_flight())
        raise E.AcsApiError(
            E.ACS_RATE_LIMITED,
            "الخادم مشغول بفحص ملفّات أخرى. أعِد المحاولة بعد قليل.",
            retryable=True, retry_after=15)
    except CPU.PoolTimeout:
        LOG.warn("validation_timeout", target=target,
                 timeout_s=_CPU.timeout_s)
        raise E.AcsApiError(
            E.ACS_TIMEOUT,
            "تجاوز فحص الملفّ مهلة الخادم. قلّل حجم الملفّ أو عدد الصفحات.")
    except CPU.WorkerCrashed as exc:
        LOG.warn("validation_worker_crashed", target=target,
                 detail=str(exc)[:120])
        raise E.AcsApiError(
            E.ACS_UPSTREAM_UNKNOWN,
            "تعذّر فحص الملفّ على الخادم. أعِد المحاولة.", retryable=True)


async def run_job(target, kwargs, what="التوليد", seconds=None, request_id=None):
    """F-06: التوليد عملية مستقلّة تُنهى فعلاً عند المهلة.

    كان الخيط المتروك يُكمل نداء المزوّد ويحتجز مقعده حتى ٦٠٠ ثانية أخرى، فيشبع
    المجمّع ويحوّل كل طلب تالٍ إلى 504. الآن يُنهى العامل ويتحرّر المقعد فوراً."""
    limit = float(seconds or REQUEST_TIMEOUT_S)
    loop = asyncio.get_running_loop()
    started = time.time()

    def _event(job):
        LOG.info("generation_job", request_id=job.request_id, job_id=job.id,
                 state=job.state, target=job.target,
                 duration_ms=job.duration_ms(), error_class=job.error_class,
                 # F-34: الرمز المصنَّف في الابنة. بلا هذا كان السجلّ يقول
                 # error_class=AcsApiError ولا يقول أي عطل هو.
                 error_code=job.error_code)

    def _call():
        return _JOBS.run(target, kwargs, timeout_s=limit,
                         request_id=request_id, on_event=_event)

    try:
        return await loop.run_in_executor(_POOL, _call)
    except JOBS.JobRejected as exc:
        LOG.warn("generation_rejected", request_id=request_id,
                 detail=str(exc)[:200], in_flight=_JOBS.in_flight())
        raise E.AcsApiError(
            E.ACS_RATE_LIMITED,
            "الخادم مشغول بالكامل الآن. أعِد المحاولة بعد قليل.",
            retryable=True, retry_after=30)
    except TimeoutError:
        LOG.warn("generation_timeout", request_id=request_id, target=target,
                 duration_ms=int((time.time() - started) * 1000),
                 slot_released=True, available=_JOBS.available())
        raise E.AcsApiError(
            E.ACS_TIMEOUT,
            "تجاوز %s مهلة الخادم (%d ثانية). قصّر الوصف أو قسّمه ثم أعِد المحاولة."
            % (what, int(limit)))
    except JOBS.JobError as exc:
        raise E.classify_upstream(exc, provider=_resolved_provider())


async def run_bounded(fn, what="التوليد", seconds=None):
    """مسار متوافق قديم — محفوظ للاستدعاءات الخارجية. لا يُستعمل في أي مسار
    توليد داخل هذا الملفّ: الخيط المتروك بعد المهلة لا يُلغى، وهذا سبب F-06."""
    limit = float(seconds or REQUEST_TIMEOUT_S)
    loop = asyncio.get_running_loop()
    fut = loop.run_in_executor(_POOL, fn)
    fut.add_done_callback(lambda ft: ft.cancelled() or ft.exception())
    try:
        return await asyncio.wait_for(asyncio.shield(fut), timeout=limit)
    except asyncio.TimeoutError:
        raise E.AcsApiError(
            E.ACS_TIMEOUT,
            "تجاوز %s مهلة الخادم (%d ثانية). قصّر الوصف أو قسّمه ثم أعِد المحاولة."
            % (what, int(limit)))


def _report(building: dict) -> dict:
    """تقرير التغطية: ماذا طلب العميل وأين نُفِّذ كل بند."""
    meta = building.get("meta", {}) or {}
    return {"requirements": meta.get("requirements") or [],
            "extras": meta.get("extras") or [],
            "added": meta.get("added") or []}


class UnderstandReq(BaseModel):
    # F-24: pydantic v2 يقبل inf/nan افتراضياً (allow_inf_nan=True). كان
    # {"text":"x","site_w":1e400,"site_d":1e400} يمرّ فيصير site_w = inf، ثم
    # يرفع acs_generation.plan_strategy الخطأ OverflowError عند
    # `int(area / AREA_PER_ZONE[kind])` — وهو ليس ضمن `except (TypeError,
    # ValueError)` هناك — فيهرب إلى except العام في العملية الابنة ويظهر
    # للمستخدم 502 «عطل غير مصنّف من مزوّد النموذج». عطلٌ محلّي يُنسب إلى طرف
    # ثالث، ويستهلك مقعد توليد وعملية كاملة بلا أي تكلفة رموز على المهاجم.
    model_config = ConfigDict(allow_inf_nan=False)

    text: str
    model: str | None = None
    btype: str | None = None      # auto | residential | warehouse | office | retail
    strict: bool | None = None    # التزام حرفي بوصف العميل: لا إضافات قياسية
    site_w: float | None = Field(default=None, gt=0, le=100000)
    site_d: float | None = Field(default=None, gt=0, le=100000)
    floors: int | None = Field(default=None, ge=1, le=400)
    deep: bool | None = None      # فرض/تعطيل التوليد على مرحلتين


def _model_configured() -> str:
    """معرّف النموذج الفعليّ بعد حلّ المزوّد — لا الافتراضي المدفون."""
    return (PROV.primary().model or "").strip()


def _api_key_configured() -> bool:
    """وجود المفتاح فقط — قيمته لا تُقرأ ولا تُطبع ولا تُعاد بأي شكل.

    القرار كلّه في acs_provider (الجديد والقديم، ولمن يُقبل كلٌّ منهما).
    """
    return bool(PROV.primary().api_key)


def _resolved_provider() -> str:
    """اسم المزوّد المحلول فعلاً — لا اسمٌ مكتوب حرفياً.

    W1-D: كانت أربعةُ مواضع تنادي `E.classify_upstream(e)` بلا `provider=`،
    فتأخذ الافتراضَ "anthropic". على نشرٍ deepseek — وهو النشر الحيّ — كان كلُّ
    عطلٍ يُرفع من طبقة الواجهة يُنسَب إلى anthropic، بما في ذلك موتُ عمليتنا
    نحن تحت ضغط الذاكرة. وهذا أسوأ من حقلٍ غائب: غيابٌ يُقرأ معلومةً.
    """
    try:
        return PROV.primary().provider or "unknown"
    except Exception:                                             # noqa: BLE001
        return "unknown"


def _key_env_name() -> str:
    """أسماء المتغيّرات المقبولة للمفتاح — أسماءٌ لا قيم. تُشتقّ من عقد المزوّد
    الواحد، فلا يوجد في هذا الملفّ اسمُ متغيّرٍ سرّيّ مكتوبٌ حرفياً."""
    p = PROV.primary()
    names = ["ACS_LLM_API_KEY"]
    legacy = (PROV.PROVIDER_SPEC.get(p.provider or "") or {}).get(
        "legacy_key_env")
    if legacy:
        names.append(legacy)
    return "/".join(names)


@app.get("/")
def root():
    """صفحة حالة بسيطة — حتى لا يظهر Not Found لمن يفتح الجذر."""
    return {"ok": True,
            "service": SERVICE_NAME,
            "version": SERVICE_VERSION,
            "status": "running",
            "health": "/health",
            "ready": "/ready",
            "error_contract": E.ERROR_CONTRACT_VERSION,
            "endpoints": ["/v1/understand", "/v1/edit",
                          "/v1/understand/image", "/v1/understand/pdf"],
            **({"docs": app.docs_url} if app.docs_url else {})}


@app.get("/health")
def health():
    """حياة العملية، وما تحتاجه الصفحة ومراقبة التشغيل فقط.

    Audit SSC-06/BE-12: this answer was public and listed the limits, the models,
    the rate-limit store, the upload limits, the worker pool and the sign-in
    state. It now holds what its public readers use: Render's health check and
    the uptime workflow (`ok`, and `alerts`: the operator codes of the last day,
    codes and minutes only, which uptime-alert.yml turns into an issue without
    any credential), the legacy page (`api_key_configured`/`key` as booleans and
    the hourly generation limit it states), and the build CI compares with
    /version (public too). The rest is the owner's: GET /admin/health."""
    return {"ok": True,
            "service": SERVICE_NAME,
            "version": SERVICE_VERSION,
            "error_contract": E.ERROR_CONTRACT_VERSION,
            "api_key_configured": _api_key_configured(),
            "key": _api_key_configured(),          # توافق خلفي
            "limits": {"gen_hour": RL_GEN_HOUR},   # what the page says to the visitor
            "alerts": LOGGING.recent_alerts(),
            "build": {k: v for k, v in BUILD.build_info().items()
                      if k in ("version", "git_sha_short", "built_at",
                               "provenance_verified")}}


def health_detail():
    """حياة العملية + كفاية الضبط، كاملةً للمالك (GET /admin/health). `key`
    و`model` مُبقيان لتوافق واجهات قديمة. لا يظهر هنا أي سرّ:
    `api_key_configured` منطقيّ لا قيمة."""
    return {"ok": True,
            "service": SERVICE_NAME,
            "version": SERVICE_VERSION,
            "error_contract": E.ERROR_CONTRACT_VERSION,
            "model_configured": _model_configured(),
            "api_key_configured": _api_key_configured(),
            "allowed_models": sorted(ALLOWED_MODELS),
            "allowed_origins_count": len(_origins),
            "model": _model_configured(),          # توافق خلفي
            "key": _api_key_configured(),          # توافق خلفي
            "limits": {"gen_hour": RL_GEN_HOUR, "gen_day": RL_GEN_DAY,
                       "edit_hour": RL_EDIT_HOUR, "global_day": RL_GLOBAL_DAY,
                       "max_text": MAX_TEXT,
                       "max_upload_bytes": MAX_UPLOAD,
                       "max_building_chars": MAX_BUILDING,
                       "request_timeout_s": int(REQUEST_TIMEOUT_S)},
            # حالة الأنظمة الفرعية — بلا أي سرّ ولا عنوان مخزن ولا كلمة مرور
            "rate_limit": RL.health_status(),
            "uploads": UPLOAD.health_status(),
            "engineering_changes": EA.health_status(),
            "logging": LOGGING.health_status(),
            # Codes the operator must act on, from the last hour (no detail).
            "alerts": LOGGING.recent_alerts(),
            "generation_jobs": JOBS.health_status(),
            "async_generation": ASYNC_JOBS.health_status(),
            # حالة مزوّد النموذج — أسماء ومضيف فقط. لا مفتاح، ولا عنوان كامل
            # (قد يحمل اعتماداً مضمَّناً)، ولا رصيد حساب ولا أي حالة فوترة.
            "llm": PROV.health_status(),
            # The two services text and full designs go to (acs_openai_design.services).
            "text_services": OAD.services_status(),
            # KI-14/F-46: حالة مجمّع العمل الحاسوبيّ. `isolated=false` يعني
            # أن المنصّة منعت spawn وأننا على خيوط — تدهورٌ مُعلَن لا صامت.
            "cpu_pool": CPU.health_status(),
            # آخر حكمٍ مخزَّن لخدمة الدخول — لا يفتح هذا المسار مقبساً أبداً، فيبقى
            # /health حيّاً حين تتعطّل خدمة الدخول (Render يعيد التشغيل عند فشله).
            # الفحص الفعليّ في /ready/auth. بلا عنوان ولا مفتاح ولا نصّ خطأ.
            "auth_upstream": AUTH_GATEWAY.upstream_status(probe=False),
            # FB-23: the server's finisher of designs and its release of stale
            # jobs, counts only (no job, project or person).
            "design_finisher": FINISHER.state(),
            "build": {k: v for k, v in BUILD.build_info().items()
                      if k in ("version", "git_sha_short", "built_at",
                               "provenance_verified")}}


@app.get("/version")
def version():
    """أصل البناء — SHA وطابع زمني ونسخ المخطّطات. لا سرّ ولا مسار ملفّ.

    بلا هذا لا يستطيع تحقّقٌ إنتاجيّ أن يقول أيّ نسخة قاسها."""
    info = BUILD.build_info()
    return {"service": info["service"],
            "version": info["version"],
            "git_sha": info["git_sha"],
            "git_sha_short": info["git_sha_short"],
            "git_branch": info["git_branch"],
            "built_at": info["built_at"],
            "provenance_verified": info["provenance_verified"],
            "schema_versions": dict(info["schema_versions"],
                                    error_contract=E.ERROR_CONTRACT_VERSION,
                                    engineering_changes=EA.SCHEMA)}


@app.get("/ready")
def ready():
    """جاهزية التوليد فعلاً: مفتاح مضبوط + نموذج ضمن المسموح + المكتبة مُثبَّتة.
    الحياة (/health) شيء والجاهزية شيء آخر — الخلط بينهما يخفي خادماً حيّاً عاجزاً."""
    missing = []
    if not _api_key_configured():
        missing.append(_key_env_name())           # الاسم فقط، بلا قيمة
    model = _model_configured()
    if not model:
        missing.append("ACS_LLM_MODEL")
    elif model not in ALLOWED_MODELS:
        missing.append("ACS_ALLOWED_MODELS")
    _p = PROV.primary()
    if _p.state == PROV.UNKNOWN_PROVIDER:
        missing.append("ACS_LLM_PROVIDER")
    elif _p.state == PROV.MISSING_BASE_URL:
        missing.append("ACS_LLM_BASE_URL")
    try:
        import anthropic                          # noqa: F401
        sdk = True
    except Exception:
        sdk = False
        missing.append("anthropic")
    if missing:
        raise E.AcsApiError(
            E.ACS_NOT_CONFIGURED,
            "الخادم حيّ لكنه غير جاهز للتوليد. ناقص: %s" % ", ".join(missing))
    return {"ok": True, "ready": True, "service": SERVICE_NAME,
            "version": SERVICE_VERSION, "model_configured": model,
            "api_key_configured": True, "sdk": sdk}


@app.get("/ready/auth")
def ready_auth():
    """جاهزية خدمة الدخول فعلاً: هل يصل الخادم إلى مشروع المصادقة الآن؟

    «مضبوط» لا يعني «متاح»: مشروعٌ محذوف أو لا يُحَلّ اسمه يبقى مضبوطاً. هذا
    المسار للمراقبة: يفحص مرّة واحدة على الأكثر كل ثلاثين ثانية بمهلة محدودة،
    ويردّ 503 حين يتعذّر الدخول، بينما يبقى /health و/ready (التوليد) كما هما،
    لأن وضع الضيف يعمل بلا دخول. لا يظهر عنوان المشروع ولا المفتاح ولا نصّ خطأ."""
    status = AUTH_GATEWAY.upstream_status(probe=True)
    if not status["configured"]:
        raise E.AcsApiError(
            E.ACS_NOT_CONFIGURED,
            "خدمة الدخول غير مضبوطة على الخادم. ناقص: %s"
            % ", ".join(status.get("missing") or []))
    if not status["ready"]:
        raise E.AcsApiError(
            E.ACS_UPSTREAM_UNAVAILABLE,
            "خدمة الدخول غير متاحة الآن. وضع الضيف ما زال يعمل.",
            upstream={"provider": "acs-auth", "kind": status["state"],
                      "status": status["http_status"]},
            retryable=status["state"] in ("unreachable", "error", "unchecked"))
    return {"ok": True, "ready": True, "service": SERVICE_NAME,
            "version": SERVICE_VERSION, "auth": status}


def _generation_summary(meta):
    """ملخّص آمن للواجهة: تصنيف وأرقام مجمّعة — لا نصّ زائر ولا محتوى رد."""
    g = meta.get("acs_generation") or {}
    if not g:
        return None
    st = g.get("stages") or []
    return {"strategy": g.get("strategy"), "size_class": g.get("size_class"),
            "estimated_output_tokens": g.get("estimated_output_tokens"),
            "max_output_tokens": g.get("max_output_tokens"),
            "escalations": g.get("escalations", 0),
            "stages": len(st),
            "stop_reasons": sorted({s.get("stop_reason") for s in st
                                    if s.get("stop_reason")}),
            "output_tokens_total": sum(s.get("output_tokens") or 0 for s in st),
            "input_tokens_total": sum(s.get("input_tokens") or 0 for s in st),
            "stage_detail": [{"stage": s.get("stage"), "depth": s.get("depth"),
                              "stop_reason": s.get("stop_reason"),
                              "output_tokens": s.get("output_tokens"),
                              "input_tokens": s.get("input_tokens"),
                              "max_output_tokens": s.get("max_output_tokens"),
                              "parsed": s.get("parsed"),
                              "error": s.get("error")} for s in st[:12]]}


async def _engineering_authority(building):
    """F-01 — سلطة التغيير الهندسي.

    كان النظام يُصلح النموذج حسابياً بعد التوليد بلا إفصاح: يُزيح الغرف، ويقلّصها،
    ويضيف أبواباً وكواشف دخان ومرشّات وأفياشاً. صار ذلك كلّه اقتراحات تُعرَض ولا
    تُطبَّق. النموذج المُعاد هنا هو مخرج التوليد نفسه، ولا يوجد مسار إيداع تلقائي.

    الاقتراحات تُعاد في الرد لا داخل النموذج، حتى لا يغيّر الإفصاحُ بصمةَ النموذج."""
    try:
        # KI-14/F-46: كان هذا النداء يعمل على الحلقة في كل رد ناجح. قياساً:
        # ٢٫٨ms عند ٢٠ غرفة · ٣٩٨ms عند ١٦٠٠ · ٥٧١٤ms عند ٨٤٠٠ — والأخير
        # نموذجٌ تحت سقف ACS_MAX_BUILDING. أي خمس ثوانٍ من الشلل على **نجاح**.
        # W1-B: يعود النموذج المُطبَّع مع الخطّة. كان `ea_plan` يطبّق
        # SAFE_NORMALIZATION داخل العامل على نسخته المُسلسَلة وحدها، فيعلن الردّ
        # تطبيعاتٍ لا يحويها النموذج المُعاد، وتصف البصماتُ كائنَ العامل لا
        # الكائنَ المُعاد. مقيس: floor_height تعود None إلى العميل بينما الردّ
        # يعلنها 3.2 — وهي بالضبط عائلة KI-25 (baseY = index × floor_height).
        out = await _validate("ea_plan_model", building)
        plan = out["plan"]
        normalised = out["building"]
    except Exception as exc:                                    # noqa: BLE001
        LOG.exception("engineering_plan_failed", exc)
        return {"available": False, "applied": False, "auto_commit_path": False,
                "proposals": [], "proposal_count": 0,
                "detail": "NOT EVALUATED — the proposal planner did not run"}, None
    return {"available": True,
            "applied": False,
            "auto_commit_path": False,
            "engineering_authority": False,
            "requires_user_confirmation": bool(plan["proposals"]),
            "proposal_count": len(plan["proposals"]),
            "model_hash_before": plan["model_hash_before"],
            "model_hash_after": plan["model_hash_after"],
            "model_unchanged": plan["unchanged"],
            "safe_normalisations": plan["safe_changes"],
            "model_validation": out.get("model_validation"),
            "review_requirements": plan.get("review_requirements") or [],
            "proposals": plan["proposals"],
            "registry": plan["registry"]}, normalised


async def _edit_diff(before, after):
    """فرق مُسطَّح بين نموذجين — للعرض قبل الاستبدال، لا للإيداع."""
    try:
        # KI-14/F-46: الفرق المسطَّح يمرّ على النموذجين كاملين — خارج الحلقة.
        return await _validate("ea_flat_diff", before, after)
    except Exception as exc:                                    # noqa: BLE001
        LOG.exception("edit_diff_failed", exc)
        return {"available": False,
                "detail": "NOT EVALUATED — the diff could not be computed"}


async def _understand_payload(building):
    # W1-B: التطبيع أوّلاً، ثم العدّ والردّ — على النموذج نفسه الذي سيخرج.
    # كان العدّ يسبق `_engineering_authority`، فحتى لو عاد نموذجٌ مُطبَّع لكانت
    # الأعداد والبصمات تصف كائناً آخر. إن لم يعمل المخطّط (`None`) يبقى
    # النموذج كما وصل — لا يُخترَع تطبيع ولا يُدَّعى.
    authority, normalised = await _engineering_authority(building)
    if isinstance(normalised, dict) and normalised.get("floors") is not None:
        building = normalised
    nr = sum(len(f.get("rooms", [])) for f in building["floors"].values())
    meta = building.get("meta", {})
    validation = authority.get("model_validation") or {
        "schema": "acs.model-diagnostics/1.0.0", "status": "NOT_EVALUATED",
        "issue_count": None, "known_issue_count": 0, "scopes": {},
        "review_required": True, "compliance": "NOT_EVALUATED"}
    return {"ok": True, "building": building, "levels": len(building["levels"]),
            "rooms": nr, "type": meta.get("type"),
            "mode": meta.get("acs_mode", "single"),
            "generation": _generation_summary(meta),
            "engineering_authority": authority,
            "model_validation": validation,
            "review_requirements": authority.get("review_requirements") or [],
            "engineering_proposals": authority.get("proposals") or [],
            "compliance": {"status": "NOT_EVALUATED",
                           "note": "لا حزمة أنظمة موثّقة محمّلة — هذا تحقّق نموذج "
                                   "هندسي وليس مطابقة أنظمة."},
            "issues": validation["issue_count"], "report": _report(building)}


@app.post("/v1/understand")
async def understand(req: UnderstandReq, request: Request):
    if not req.text.strip():
        raise E.AcsApiError(E.ACS_BAD_REQUEST, "النص فارغ.")
    _cap(req.text)
    guard(request, "gen")
    rid = request_id_of(request)
    text = req.text
    hints = []
    if req.site_w and req.site_d:
        hints.append("أبعاد الأرض/مسطح البناء: العرض %.1f م (محور X) × العمق %.1f م (محور Z)."
                     % (float(req.site_w), float(req.site_d)))
    if req.floors:
        hints.append("عدد الأدوار: %d." % int(req.floors))
    if hints:
        text = "[معطيات الموقع من العميل] " + " ".join(hints) + "\n" + text
    bt = req.btype if (req.btype and req.btype != "auto") else None

    # أبعاد الأرض وعدد الأدوار تصل إلى مقدّر حجم المخرج: القرار «مرحلة واحدة
    # أم مراحل» يحتاجها، وبدونها يُقدَّر مبنى ٩٦٠٠ م² كأنه غرفة.
    _kwargs = dict(description=text, model=_safe_model(req.model), deep=req.deep,
                   strict=bool(req.strict), btype=bt,
                   site_w=req.site_w, site_d=req.site_d, floors=req.floors)
    try:
        building = await run_job(TARGET_UNDERSTAND, _kwargs,
                                 "الفهم والتوليد", request_id=rid)
    except E.AcsApiError:
        raise                                     # مصنّف سلفاً — لا تُعِد تغليفه
    except Exception as e:
        LOG.exception("generation_failed", e, request_id=rid,
                      endpoint="/v1/understand")
        raise E.classify_upstream(e, provider=_resolved_provider())
    return await _understand_payload(building)


class EditReq(BaseModel):
    building: dict
    notes: list[dict]
    model: str | None = None


@app.post("/v1/edit")
async def edit(req: EditReq, request: Request):
    """ينفّذ ملاحظات المهندس على النموذج ويعيد الفرق قبل أي استبدال.

    F-01: هذا المسار يستبدل النموذج كاملاً بمخرج نموذج لغوي. صار الرد يحمل
    engineering_diff و requires_confirmation، فلا يستبدل العميل نموذجه بلا عرض
    ما تغيّر. الخادم لا يودع شيئاً — لا يملك مشروعاً أصلاً."""
    if not req.notes:
        raise E.AcsApiError(E.ACS_BAD_REQUEST, "لا توجد ملاحظات.")
    guard(request, "edit", "edit")
    rid = request_id_of(request)
    LOG.info("edit_requested", request_id=rid, endpoint="/v1/edit",
             notes=len(req.notes))
    # F-19: النموذج الوارد JSON غير موثوق — الحجم والعمق وعدد المفاتيح ومفاتيح
    # تلويث النموذج الأولي تُفحَص قبل أي معالجة.
    # KI-14/F-46: التسلسل والتحقّق كلاهما حاسوبيّ ويكبر مع النموذج (٩٠٠ ك.ب
    # مسموحة، عمق ٤٠، مئة ألف مفتاح). قياسه اليوم ~١٠ms، وهو دون العتبة —
    # لكنّه يكبر مع المدخل، والمبدأ واحد: لا تحليل مدخلٍ غير موثوق على الحلقة.
    try:
        await _validate("validate_json_bytes",
                        json.dumps(req.building, ensure_ascii=False)
                        .encode("utf-8"))
    except UPLOAD.UploadRejected as exc:
        LOG.warn("upload_rejected", request_id=rid, endpoint="/v1/edit",
                 error_code=exc.code, detail=getattr(exc, "detail", None))
        raise _upload_error(exc)
    if len(json.dumps(req.building, ensure_ascii=False)) > MAX_BUILDING:
        raise E.AcsApiError(E.ACS_PAYLOAD_TOO_LARGE,
                            "النموذج كبير جداً للتعديل — قلّل التفاصيل أو عدّل دوراً واحداً.")
    if len(req.notes) > 40:
        raise E.AcsApiError(E.ACS_PAYLOAD_TOO_LARGE,
                            "عدد الملاحظات كبير (%d) — أرسلها على دفعات." % len(req.notes))
    # F-20: العدد وحده لا يكفي — الحجم كان بلا أي حدّ، والنصّ يُمرَّر إلى
    # المُوجّه بـtruncate=False فلا يقصّه MAX_DESC_CHARS أيضاً.
    _cap_notes(req.notes)
    try:
        out = await run_job(TARGET_APPLY_NOTES,
                            dict(building=req.building, notes=req.notes,
                                 model=_safe_model(req.model)),
                            "تنفيذ التعديلات", request_id=rid)
    except E.AcsApiError:
        raise
    except Exception as e:
        LOG.exception("edit_failed", e, request_id=rid, endpoint="/v1/edit")
        raise E.classify_upstream(e, provider=_resolved_provider())
    payload = await _understand_payload(out)
    payload["engineering_diff"] = await _edit_diff(req.building, out)
    payload["requires_confirmation"] = True
    payload["change_id"] = "EDIT_MODEL_REPLACEMENT"
    payload["confirmation_note"] = (
        "هذا الرد اقتراح استبدال للنموذج كاملاً. اعرض الفرق على المستخدم قبل "
        "اعتماده — الخادم لا يودع ولا يملك سلطة هندسية.")
    return payload


@app.post("/v1/understand/image")
async def understand_image(
    request: Request,
    files: list[UploadFile] = File(...),
    site_w: float | None = Form(None),
    site_d: float | None = Form(None),
    floors: int | None = Form(None),
    notes: str = Form(""),
    btype: str | None = Form(None),
    strict: str | None = Form(None),
    model: str | None = Form(None),
):
    """يقرأ مخططاً معمارياً مرسوماً (صورة/صور) بالرؤية ويبني النموذج."""
    import base64, traceback
    guard(request, "gen")
    # F-05: لا ثقة باسم الملفّ ولا بـContent-Type. البايتات تُشمّ وتُفكّ فعلاً
    # وتُعاد ترميزاً بلا بيانات وصفية قبل أن تغادر الخادم. لا إعادة وسم صامتة.
    rid = request_id_of(request)
    _cap_notes(notes)
    raw = []
    seen = 0
    for f in files:
        data, size = await _read_capped(f, MAX_UPLOAD, seen)
        seen += size
        raw.append((data, f.content_type))
    try:
        checked = await _validate("validate_images", raw)
    except UPLOAD.UploadRejected as exc:
        LOG.warn("upload_rejected", request_id=rid, endpoint="/v1/understand/image",
                 error_code=exc.code, detail=getattr(exc, "detail", None),
                 files=len(raw))
        raise _upload_error(exc)
    imgs = [(c["media_type"],
             base64.standard_b64encode(c["normalized"]).decode("ascii"))
            for c in checked]
    if not imgs:
        raise E.AcsApiError(E.ACS_BAD_REQUEST, "لم تُرفع صور.")
    LOG.info("upload_accepted", request_id=rid, endpoint="/v1/understand/image",
             files=len(imgs),
             pixels=sum(c["width"] * c["height"] for c in checked))
    bt = btype if (btype and btype != "auto") else None
    _strict = str(strict) in ("1", "true", "True")
    try:
        building = await run_job(TARGET_UNDERSTAND_IMAGES,
                                 dict(images=imgs, site_w=site_w, site_d=site_d,
                                      floors=floors, model=_safe_model(model),
                                      notes=notes, strict=_strict, btype=bt),
                                 "قراءة المخطط", request_id=rid)
    except E.AcsApiError:
        raise
    except Exception as e:
        LOG.exception("vision_generation_failed", e, request_id=rid,
                      endpoint="/v1/understand/image")
        raise E.classify_upstream(e, provider=_resolved_provider())
    return await _understand_payload(building)


@app.post("/v1/understand/pdf")
async def understand_pdf(request: Request, file: UploadFile = File(...),
                         btype: str | None = Form(None),
                         model: str | None = Form(None)):
    guard(request, "gen")
    rid = request_id_of(request)
    # F-21: القراءة محدودة بـMAX_UPLOAD قبل أن يصير الجسد مقيماً في الذاكرة.
    data, _ = await _read_capped(file, MAX_UPLOAD)
    # F-05: لا ملفّ مؤقّت، ولا اسم ملفّ في السجلّ، ولا توقيع مفترض. التحقّق يقرأ
    # البايتات في الذاكرة، ويرفض التوقيع الخاطئ والمشفّر والمقطوع وعدد الصفحات
    # قبل استخراج أي نصّ — فلا يصير خطأ العميل خطأ 500 من المحلّل.
    try:
        checked = await _validate("validate_pdf", data)
    except UPLOAD.UploadRejected as exc:
        LOG.warn("upload_rejected", request_id=rid, endpoint="/v1/understand/pdf",
                 error_code=exc.code, detail=getattr(exc, "detail", None))
        raise _upload_error(exc)
    text = checked["text"]
    LOG.info("upload_accepted", request_id=rid, endpoint="/v1/understand/pdf",
             pages=checked["pages"], chars=len(text),
             truncated=bool(checked.get("truncated")))
    try:
        if len(text.strip()) < 50:
            raise E.AcsApiError(
                E.ACS_UNPROCESSABLE,
                "PDF بلا نص — يبدو مخططاً مرسوماً/مصوّراً. أرسله كصورة إلى "
                "/v1/understand/image ليُقرأ بالرؤية (الموقع يفعل ذلك تلقائياً).")
        text = _cap(text)
        building = await run_job(
            TARGET_UNDERSTAND,
            dict(description=text, model=_safe_model(model),
                 btype=(btype if (btype and btype != "auto") else None)),
            "فهم PDF", request_id=rid)
    except E.AcsApiError:
        raise
    except Exception as e:
        LOG.exception("pdf_generation_failed", e, request_id=rid,
                      endpoint="/v1/understand/pdf")
        raise E.classify_upstream(e, provider=_resolved_provider())
    payload = await _understand_payload(building)
    payload["chars"] = len(text)
    payload["pdf_pages"] = checked["pages"]
    return payload


# ---------------------------------------------------------------------------
# ACS Designer pilot (Claude Managed Agents, acs_agent_designer). Operated by
# the owner's team only: every route answers 404 unless ACS_DESIGNER_ADMIN_TOKEN
# is set (32+ characters) and presented in X-ACS-Admin-Token. Errors carry a
# fixed code only, never provider text or the brief.
# ---------------------------------------------------------------------------
DESIGNER_TOKEN_HEADER = "X-ACS-Admin-Token"


class DesignerStart(BaseModel):
    model_config = ConfigDict(extra="forbid")
    brief: str = Field(min_length=1, max_length=8000)
    title: str | None = Field(default=None, max_length=80)
    budget_cents: int = 800
    # True: this session draws with ACS's drawing kit (acs_designer_draw) instead of
    # writing its own drawing program. Every design does since 2026-12-06
    # (acs_agent_designer.DRAW_KIT_DEFAULT), so leaving it out changes nothing.
    draw_kit: bool = False


# Audit SEC-AUTHZ-08: the guard answered 404 and kept no trace, and reads of
# customers' sessions (tag=designer) were not recorded. Every call is now logged
# (designer_admin_call: route, tag, outcome, and the caller's address as a keyed
# hash, never the token or the address), and an address that presented a wrong
# token DESIGNER_GUARD_FAILURES times within DESIGNER_GUARD_WINDOW_S is answered
# 404 without the token being compared until the window passes. The key of the
# hash is made per process: the hash ties one process's lines together and
# cannot be turned back into the address.
DESIGNER_GUARD_FAILURES = 10
DESIGNER_GUARD_WINDOW_S = 900
_DESIGNER_FAILED = RL.MemoryBackend(max_keys=5000)
_DESIGNER_CALLER_KEY = os.urandom(32)


def _designer_caller(request: Request) -> str:
    import hashlib
    import hmac
    return hmac.new(_DESIGNER_CALLER_KEY, _client_ip(request).encode("utf-8"), hashlib.sha256).hexdigest()[:16]


def _designer_guard(request: Request):
    import hmac
    caller, now = _designer_caller(request), time.time()
    seen = {"route": getattr(request.scope.get("route"), "path", None) or request.url.path[:120],
            "tag": (request.query_params.get("tag") or "designer-pilot")[:40], "caller": caller,
            "request_id": request_id_of(request)}
    if not _DESIGNER_FAILED.hit(caller, DESIGNER_GUARD_FAILURES, DESIGNER_GUARD_WINDOW_S, now, consume=False)[0]:
        LOG.warn("designer_admin_call", outcome="throttled", **seen)
        raise HTTPException(status_code=404)
    token = os.environ.get("ACS_DESIGNER_ADMIN_TOKEN", "")
    given = request.headers.get(DESIGNER_TOKEN_HEADER) or ""
    if len(token) < 32 or not hmac.compare_digest(token.encode("utf-8"), given.encode("utf-8")):
        _DESIGNER_FAILED.hit(caller, DESIGNER_GUARD_FAILURES, DESIGNER_GUARD_WINDOW_S, now)
        LOG.warn("designer_admin_call", outcome="refused", **seen)
        raise HTTPException(status_code=404)
    LOG.info("designer_admin_call", outcome="allowed", **seen)


def _designer(request: Request, work):
    _designer_guard(request)
    import acs_agent_designer as DESIGNER
    try:
        return work(DESIGNER)
    except DESIGNER.DesignerError as exc:
        LOG.error("designer_refused", request_id=request_id_of(request), error_code=exc.code)
        return JSONResponse(status_code=exc.status, content={"error": {"code": exc.code}})


def _designer_tag(tag):
    """The pilot's sessions by default; a workspace design with tag=designer."""
    if tag not in ("designer-pilot", "designer"):
        raise HTTPException(status_code=404)
    return tag


@app.post("/admin/designer/sessions", include_in_schema=False)
def designer_start(request: Request, body: DesignerStart):
    return _designer(request, lambda D: D.start(body.brief, body.title, body.budget_cents,
                                                draw_kit=True if body.draw_kit else None))


@app.get("/admin/designer/sessions/{session_id}", include_in_schema=False)
def designer_status(request: Request, session_id: str, tag: str = "designer-pilot"):
    return _designer(request, lambda D: D.status(session_id, tag=_designer_tag(tag)))


@app.get("/admin/designer/sessions/{session_id}/timeline", include_in_schema=False)
def designer_timeline(request: Request, session_id: str, tag: str = "designer-pilot", steps: bool = True):
    """Where a run's time went, from the session's own events (no model is called)."""
    return _designer(request, lambda D: D.timeline(session_id, tag=_designer_tag(tag), steps=steps))


@app.post("/admin/designer/sessions/{session_id}/resume", include_in_schema=False)
def designer_resume(request: Request, session_id: str):
    return _designer(request, lambda D: D.resume(session_id))


@app.get("/admin/designer/sessions/{session_id}/files", include_in_schema=False)
def designer_files(request: Request, session_id: str, tag: str = "designer-pilot"):
    return _designer(request, lambda D: {"files": D.outputs(session_id, tag=_designer_tag(tag))})


@app.get("/admin/designer/sessions/{session_id}/files/{file_id}", include_in_schema=False)
def designer_file(request: Request, session_id: str, file_id: str, tag: str = "designer-pilot"):
    import mimetypes
    from fastapi.responses import Response

    def work(D):
        name, data = D.download(session_id, file_id, tag=_designer_tag(tag))
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", name or "file")[:120]
        kind = mimetypes.guess_type(safe)[0] or "application/octet-stream"
        return Response(content=data, media_type=kind,
                        headers={"Content-Disposition": 'attachment; filename="%s"' % safe})
    return _designer(request, work)


# ---------------------------------------------------------------------------
# First-party journey events (review finding 22, acs_journey): the five steps
# from a brief to a saved design, in our own database. Always 204, whatever the
# body: the page never shows an error from here. Left out of the OpenAPI schema.
# ---------------------------------------------------------------------------
import acs_journey as JOURNEY


@app.post("/v1/events", include_in_schema=False)
async def journey_events(request: Request):
    await JOURNEY.handle(request.scope, request.receive, allowed_origins=_origins)
    return Response(status_code=204)


# ---------------------------------------------------------------------------
# The owner's admin page (public/admin/, acs_admin): what is left of the
# Anthropic balance, and the details. Every route answers 404, to every method
# but its own, unless the caller's verified Supabase account is listed in
# ACS_ADMIN_USER_IDS (ids only: «*» opens nothing). Left out of the OpenAPI
# schema. The Admin key (ACS_ANTHROPIC_ADMIN_KEY) never leaves the server.
# ---------------------------------------------------------------------------
import acs_admin as ADMIN
import acs_alert_notify as NOTIFY

_ADMIN_METHODS = ["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
_NO_STORE = {"Cache-Control": "no-store"}
_ADMIN_DB_STATUS = {"ADMIN_BALANCE_INVALID": 400, "ADMIN_NOT_LISTED": 403}


async def _admin(request: Request, method: str):
    if request.method != method:
        raise HTTPException(status_code=404)
    actor = await ADMIN.admin_actor(request.scope)
    if actor is None:
        raise HTTPException(status_code=404)
    return actor


@app.api_route("/admin/overview", methods=_ADMIN_METHODS, include_in_schema=False)
async def admin_overview(request: Request):
    actor = await _admin(request, "GET")
    body = await asyncio.to_thread(ADMIN.overview, request.scope, actor,
                                   fresh=request.query_params.get("fresh") == "1")
    return JSONResponse(content=body, headers=_NO_STORE)


@app.api_route("/admin/health", methods=_ADMIN_METHODS, include_in_schema=False)
async def admin_health(request: Request):
    """Everything /health said before audit SSC-06: the limits, the models, the
    stores, the worker pools and the sign-in state, for the owner only."""
    await _admin(request, "GET")
    return JSONResponse(content=health_detail(), headers=_NO_STORE)


@app.api_route("/admin/balance", methods=_ADMIN_METHODS, include_in_schema=False)
async def admin_balance(request: Request):
    """The balance the owner read in the Claude Console, and when."""
    actor = await _admin(request, "POST")
    try:
        parsed = ADMIN.parse_balance(json.loads(await request.body() or b"null"))
    except ValueError:
        parsed = None
    if parsed is None:
        error = {"code": "ADMIN_BALANCE_INVALID", "message": ADMIN.DB_MESSAGES["ADMIN_BALANCE_INVALID"]}
        return JSONResponse(status_code=400, content={"error": error}, headers=_NO_STORE)
    try:
        store = ADMIN._store(request.scope)
    except Exception as exc:                       # the store is not configured here
        saved, error = None, ADMIN._db_error(exc, actor)
    else:
        saved, error = await asyncio.to_thread(ADMIN.set_balance, store, actor, *parsed)
    if error:
        LOG.warn("admin_balance_refused", request_id=request_id_of(request), error_code=error["code"])
        return JSONResponse(status_code=_ADMIN_DB_STATUS.get(error["code"], 503), content={"error": error},
                            headers=_NO_STORE)
    LOG.info("admin_balance_set", request_id=request_id_of(request))
    return JSONResponse(content={"balance": saved}, headers=_NO_STORE)


_ALERT_TEST_STATUS = {"ALERT_NOTICE_OFF": 409}
_ALERT_TEST_WORDS = {"ALERT_NOTICE_OFF": "التنبيه الفوري غير مفعّل: ضع ACS_ALERT_GITHUB_TOKEN في Render.",
                     "GITHUB_401": "رفض GitHub المفتاح: تأكد أنه صالح ولم تنتهِ مدته.",
                     "GITHUB_403": "المفتاح لا يملك صلاحية Issues: Read and write على هذا المستودع.",
                     "GITHUB_404": "لم يجد GitHub المستودع بهذا المفتاح: اختر هذا المستودع عند إنشائه."}


@app.api_route("/admin/alert-test", methods=_ADMIN_METHODS, include_in_schema=False)
async def admin_alert_test(request: Request):
    """«أرسل تنبيه تجربة»: the owner checks the alert reaches him (acs_alert_notify)."""
    actor = await _admin(request, "POST")
    link, error = await asyncio.to_thread(NOTIFY.send_test)
    if error:
        LOG.warn("admin_alert_test_failed", request_id=request_id_of(request), error_code=error)
        words = _ALERT_TEST_WORDS.get(error, "لم يُرسل التنبيه: تعذّر الوصول إلى GitHub.")
        return JSONResponse(status_code=_ALERT_TEST_STATUS.get(error, 502),
                            content={"error": {"code": error, "message": words}}, headers=_NO_STORE)
    LOG.info("admin_alert_test_sent", request_id=request_id_of(request))
    return JSONResponse(content={"sent": True, "link": link}, headers=_NO_STORE)


@app.api_route("/admin/reading-exam", methods=_ADMIN_METHODS, include_in_schema=False)
async def admin_reading_exam(request: Request):
    """The exam of the reading (acs_reading_exam): GET how far it is, POST {"action": "start" | "stop"}.
    Starting it spends money: only the owner's own press does."""
    import acs_auth as AUTH
    import acs_reading_exam as EXAM
    import acs_workspace_http as WORKSPACE
    actor = await _admin(request, request.method if request.method == "POST" else "GET")
    try:
        if request.method == "POST":
            action = json.loads(await request.body() or b"null")
            action = action.get("action") if isinstance(action, dict) else None
            if action not in ("start", "stop"):
                raise ValueError("action")
        store = ADMIN._store(request.scope)
        if request.method == "POST" and action == "stop":
            EXAM.stop()
        elif request.method == "POST":
            await asyncio.to_thread(EXAM.view, store)         # the database's list and the server's key, before anything
            EXAM.start(store, actor, AUTH.bearer_times(request.scope)[0],
                       draining=lambda: WORKSPACE.DRAIN["since"] is not None)
            LOG.info("reading_exam_started", request_id=request_id_of(request))
        body = await asyncio.to_thread(EXAM.view, store)
    except ValueError:                             # PlanError is one of them
        return JSONResponse(status_code=503, headers=_NO_STORE, content={"error": {
            "code": "READING_EXAM_UNAVAILABLE", "message": "القياس غير متاح الآن. حاول بعد قليل."}})
    return JSONResponse(content=body, headers=_NO_STORE)


# ---------------------------------------------------------------------------
# §14 تحقّق الإقلاع: يُعلن كفاية الضبط **بأسماء المتغيّرات وحدها**. لا تُطبع قيمة
# سرّ ولا جزء منها ولا طولها. خادم ناقص الضبط يقلع ويردّ 503 مصنّفاً من /ready —
# أوضح من خادم يقلع صامتاً ثم يفشل عند أول توليد بعد دقيقة انتظار.
# ---------------------------------------------------------------------------
@app.on_event("startup")
def _startup_env_check():
    ok, missing = [], []
    (ok if _api_key_configured() else missing).append(_key_env_name())
    model = _model_configured()
    (ok if model else missing).append("ACS_LLM_MODEL")
    if model and model not in ALLOWED_MODELS:
        missing.append("ACS_ALLOWED_MODELS")
    (ok if _origins else missing).append("ACS_ALLOWED_ORIGINS")
    _p, _f = PROV.primary(), PROV.fallback()
    if _p.state == PROV.UNKNOWN_PROVIDER:
        missing.append("ACS_LLM_PROVIDER")
    elif _p.state == PROV.MISSING_BASE_URL:
        missing.append("ACS_LLM_BASE_URL")
    print("[ACS-BOOT] %s v%s · error-contract=%s" %
          (SERVICE_NAME, SERVICE_VERSION, E.ERROR_CONTRACT_VERSION))
    print("[ACS-BOOT] port=%s host=0.0.0.0 timeout=%ds origins=%d models=%d"
          % (os.environ.get("PORT", "8000"), int(REQUEST_TIMEOUT_S),
             len(_origins), len(ALLOWED_MODELS)))
    print("[ACS-BOOT] configured: %s" % (", ".join(sorted(ok)) or "—"))
    # المزوّد يُعلَن عند الإقلاع باسمه ومضيفه: نشرٌ يظنّ نفسه على deepseek بينما
    # يُنادي api.anthropic.com عطلٌ صامتٌ تماماً في السجلّ بلا هذا السطر.
    print("[ACS-BOOT] llm provider=%s model=%s host=%s transport=%s state=%s"
          % (_p.provider, _p.model, _p.base_host or "sdk-default",
             _p.transport, _p.state))
    print("[ACS-BOOT] llm fallback=%s%s (on_billing=%s)"
          % (_f.provider or "none",
             (" model=%s host=%s" % (_f.model, _f.base_host or "sdk-default"))
             if _f.ok else " [%s]" % _f.state,
             PROV.fallback_on_billing()))
    if missing:
        print("[ACS-BOOT] MISSING (names only): %s" % ", ".join(sorted(set(missing))))
        print("[ACS-BOOT] الخدمة حيّة لكن /ready سيردّ 503 حتى يكتمل الضبط.")
    # F-47: قرار حدّ المعدّل يُتَّخذ عند الإقلاع لا يُؤجَّل إلى تحذير في /health.
    # ضبطٌ إنتاجيّ بحدٍّ محليّ العملية وبلا إقرار صريح — أو بإقرارٍ تنقضه
    # المنصّة بإعلانها تزامناً أكبر من واحد — لا يجوز الإقلاع عليه: السقف
    # اليوميّ العامّ يصير قابلاً للمضاعفة بعدد النسخ بلا أن يعلم أحد.
    inv = RL.production_invariant()
    print("[ACS-BOOT] rate-limit invariant: %s (distributed=%s, concurrency=%s)"
          % (inv["state"], inv["distributed"], inv["declared_concurrency"]))
    if not inv["ok"]:
        print("[ACS-BOOT] REFUSING TO START — %s" % inv["detail"])
        raise RL.ProductionInvariantError("%s: %s" % (inv["state"], inv["detail"]))
    # F-46: العمّال يُوقظون قبل أوّل طلب حقيقيّ، فلا يدفع أوّل مستخدمٍ ثمن spawn.
    _cpu = _CPU.warmup()
    print("[ACS-BOOT] cpu pool: executor=%s isolated=%s workers=%d queue=%d"
          % (_cpu["executor"], _cpu["isolated"], _cpu["workers"], _cpu["queue"]))
    # FB-02 round 3: a design no page follows is given its next step (or waits)
    # by the server itself, about every minute, from the database's own list.
    print("[ACS-BOOT] design watcher: %s" % ("on" if WORKSPACE_HTTP.DESIGNER.start_watcher() else "off"))
    # FB-23: a finished design is saved, and a job a dead process left RUNNING is
    # released, by the server itself about every 90 seconds, with no page open.
    # ACS_DESIGN_FINISHER=off stops it; "off" here also when the watcher's
    # identity (the ledger key, the project's address and key) is missing.
    print("[ACS-BOOT] design finisher: %s" % ("on" if FINISHER.start() else "off"))


# Start maintenance only after the existing production boot checks pass.
async def _sweep_design_replies():
    while True:
        OAD.sweep_answers()
        await asyncio.sleep(60)


@app.on_event("startup")
async def _start_retention():
    if _production() and not getattr(app.state, "retention_tasks", None):
        app.state.retention_tasks = (asyncio.create_task(_sweep_design_replies()),
                                     asyncio.create_task(JOURNEY.cleanup_loop()))


@app.on_event("shutdown")
async def _stop_retention():
    tasks = getattr(app.state, "retention_tasks", ())
    app.state.retention_tasks = ()
    for task in tasks:
        task.cancel()
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)
