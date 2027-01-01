# -*- coding: utf-8 -*-
"""Authenticated ASGI boundary for durable ACS Plan-first commands.

This module is deliberately narrow. It exposes only the already-audited
Plan-first command surface over one project-scoped HTTP route, authenticates
before reading the request body, binds actor identity to the verified Supabase
session, and delegates persistence to the request-scoped ``SupabasePlanStore``.

The Canonical ACS Model remains the source of truth. This boundary has no BIM,
3D, CAD, export, compiler, or post-approval replanning route. Provider-backed
``chat_edit`` is executed only through the isolated proposal runner, followed by
a fresh durable canonical reload and lock-aware admission in the trusted parent.
"""
from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any

import acs_api_errors as E
import acs_ingress as INGRESS
import acs_auth as AUTH
import acs_auth_gateway as AUTH_GATEWAY
import acs_plan_bridge as BRIDGE
import acs_plan_chat_orchestration as CHAT
import acs_plan_persisted_commands as PERSIST
import acs_plan_session as SESSION
from acs_plan_review import PlanError, canonical


def _plan_log():
    """acs_logging.LOG, imported when a line is written: the image checks this module's
    imports before acs_logging is copied in (Dockerfile, import-boundary RUN)."""
    from acs_logging import LOG
    return LOG


MAX_BODY_BYTES = 128 * 1024
_ROUTE_PREFIX = "/v1/projects/"
_ROUTE_SUFFIX = "/plan/commands"
_ALLOWED_NON_PROVIDER_ACTIONS = frozenset({
    "review",
    "replace_semantic_locks",
    "set_room_lock",
    "compare",
    "restore",
    "approve",
    "remove_object",
})
_PROVIDER_ACTION = "chat_edit"


def _request_id(scope: dict[str, Any]) -> str:
    state = scope.setdefault("state", {})
    rid = state.get("request_id")
    if isinstance(rid, str) and rid:
        return rid[:64]
    rid = E.new_request_id()
    state["request_id"] = rid
    return rid


def _error_status(code: str) -> int:
    if code in {"AUTH_REQUIRED", "ACS_PROJECT_ACCESS_DENIED", "PROJECT_ACCESS_DENIED", "DESIGNER_NOT_ENABLED"}:
        return 403
    if code == "SESSION_REFRESH_REQUIRED":
        # A job start whose token ends before the job could (acs_workspace_http):
        # the page renews its session and sends the same start once more.
        return 401
    if code in {
        "ACS_PROJECT_NOT_FOUND", "PROJECT_NOT_FOUND",
        "REVISION_NOT_FOUND", "GENERATED_VERSION_NOT_FOUND",
        "PLAN_PROJECT_ROUTE_NOT_FOUND", "PHOTOREAL_NOT_FOUND", "EXAMPLE_NOT_READY",
    }:
        return 404
    if code in {
        "STALE_REVISION",
        "ACS_STALE_REVISION",
        "ACS_REVISION_EXISTS",
        "ACS_APPROVAL_EXISTS", "JOB_LEASE_LOST", "REVISION_EXISTS", "APPROVAL_EXISTS",
        "GENERATION_IN_PROGRESS", "DESIGNER_IN_PROGRESS", "DESIGNER_DAILY_CAP_REACHED", "SPEND_DAILY_CAP_REACHED", "SPEND_HOLD_USED",
        "DESIGNER_ACCOUNT_DAILY_LIMIT", "DESIGNER_TRIES_A_DAY", "DESIGNER_NETWORK_DAILY_LIMIT", "PHOTOREAL_IN_PROGRESS", "PHOTOREAL_ACCOUNT_DAILY_LIMIT",
        "PHOTOREAL_DAILY_CAP_REACHED", "PHOTOREAL_ALBUM_DAILY_LIMIT", "PHOTOREAL_ALBUM_CLOSED",
        "EXAMPLE_PROJECT_NOT_EMPTY", "PLAN_SOURCE_DAILY_LIMIT", "REFERENCE_NOT_APPROVED", "REFERENCE_UNUSABLE",
        "START_BEING_ADMITTED", "START_REFUSED",
    }:
        return 409
    if code in {"GENERATION_BUSY", "UPLOAD_BUSY", "STATE_BUSY", "STORE_UNAVAILABLE", "SPEND_LEDGER_UNAVAILABLE", "SERVER_RESTART",
                "PHOTOREAL_NOT_CONFIGURED", "PHOTOREAL_PAUSED",
                "PHOTOREAL_PROVIDER_KEY", "PHOTOREAL_PROVIDER_CREDIT", "PHOTOREAL_PROVIDER_BUSY",
                "PHOTOREAL_STORE_UNAVAILABLE", "PHOTOREAL_TIMEOUT", "PHOTOREAL_UPSTREAM_REJECTED",
                "REFERENCE_LIBRARY_MISSING"}:
        return 503
    if code == "JOB_RATE_LIMITED":
        return 429
    if code in {"INPUT_LIMIT", "PLAN_COMMAND_BODY_TOO_LARGE", "PHOTOREAL_CAPTURE_TOO_LARGE"}:
        return 413
    return 400


def _json_headers(scope: dict[str, Any], length: int):
    rid = _request_id(scope)
    return [
        (b"content-type", b"application/json; charset=utf-8"),
        (b"cache-control", b"no-store, private"),
        (b"x-content-type-options", b"nosniff"),
        (b"x-request-id", rid.encode("ascii", "ignore")),
        (b"content-length", str(length).encode("ascii")),
    ]


async def _send_json(scope: dict[str, Any], send, status: int, payload: dict) -> None:
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    await send({"type": "http.response.start", "status": status, "headers": _json_headers(scope, len(body))})
    await send({"type": "http.response.body", "body": body, "more_body": False})


# Audit BE-07: every refusal a person can see is in plain Arabic. A PlanError whose own
# message is already Arabic is sent as it is; an English one (an engine or store check)
# is replaced by its code's sentence here, or by the plain sentence at the end. The
# English text stays in the server log with the code (_log_plan_error_detail).
_KEPT = " نسختك المحفوظة كما هي."
_STORE_CHECK = "تعذّر قراءة النسخة المحفوظة كما حُفظت، فأوقفنا العملية حفاظًا عليها." + _KEPT + " إن تكرر ذلك فأرسل رقم المرجع للدعم."
_STORE_DOWN = "مخزن المشاريع غير متاح الآن. نسخك المحفوظة لم تُحذف؛ حاول بعد قليل."
_REQUEST_REFUSED = "رفض الخادم الطلب لأن فيه حقولًا لا تُرسل من الصفحة. حدّث الصفحة ثم أعد المحاولة."
_LINKS = "تعذّر ربط الفراغات بمتطلباتك في هذه النسخة، فلم تكتمل العملية." + _KEPT
_LOCKS_CHANGED = "تغيّرت الأقفال منذ فتحت الصفحة. افتح آخر نسخة ثم أعد المحاولة."
_BAD_PLAN = "بيانات المخطط غير صالحة، فلم يُحفظ شيء." + _KEPT
_SIGN_IN = "انتهت جلسة الدخول. سجّل الدخول مجددًا ثم أعد المحاولة."
# D4-05 (FB-24): a job start refused while a deploy stops this process. Nothing was
# started, counted or sent; the same request succeeds on the new instance.
SERVER_RESTART_MESSAGE = ("يُحدَّث الخادم الآن، فلم يبدأ طلبك ولم يُرسل أي طلب للذكاء الاصطناعي ولم يُحتسب عليك شيء. "
                          "أرسله مرة أخرى بعد دقيقة؛ وصفك وعملك محفوظان.")
# The refusals a person may send again as they are, unchanged («retryable» in the envelope).
RETRYABLE_PLAN_CODES = frozenset({"SERVER_RESTART", "GENERATION_BUSY", "UPLOAD_BUSY", "STATE_BUSY"})
PLAN_ERROR_ARABIC: dict[str, str] = {
    "AMBIGUOUS_PROVENANCE_TARGET": "عنصر داخل أحد الفراغات بلا معرّف ثابت، فتعذّر ربطه بمتطلباتك." + _KEPT,
    "AMBIGUOUS_ROOM_ID": "في هذه النسخة فراغ بلا معرّف أو بمعرّف مكرّر، فتعذّر إكمال العملية." + _KEPT,
    "APPROVAL_EXISTS": "هذه النسخة معتمدة من قبل، ولا يتغيّر اعتمادها.",
    "APPROVAL_RECEIPT_CHANGED": "لم يكتمل الاعتماد لأن إيصاله لم يُحفظ. حدّث الصفحة ثم أعد المحاولة.",
    "APPROVAL_REQUIRED": "اعتمد النسخة المختارة قبل التحويل والتصدير.",
    "AUTHENTICATED_ACTOR_REQUIRED": _SIGN_IN,
    "AUTH_REQUIRED": _SIGN_IN,
    "BASELINE_CHANGED": "محتوى النسخة المعتمدة لا يطابق إيصال اعتمادها، فأوقفنا العملية حفاظًا على المخطط. أرسل رقم المرجع للدعم.",
    "CAD_DEPENDENCY_UNAVAILABLE": "ملف DXF غير متاح الآن على الخادم. نزّل المخطط بصيغة أخرى، أو حاول لاحقًا.",
    "CAD_EXPORT_INVALID": "لم يجتز ملف DXF الفحص فلم نرسله. نزّل المخطط بصيغة أخرى، أو أرسل رقم المرجع للدعم.",
    "CLIENT_AUTHORITY_FIELD": _REQUEST_REFUSED,
    "CLIENT_PROJECT_AUTHORITY": _REQUEST_REFUSED,
    "DESCRIPTION_REQUIRED": "اكتب وصفًا أو ملاحظة لهذا الطلب ثم أعد المحاولة.",
    "DIFF_TOO_LARGE": "الفرق بين النسختين أكبر من أن يُعرض كاملًا. قارن نسختين أقرب.",
    "DUPLICATE_LOCK": "هذا القفل مضاف من قبل.",
    "DUPLICATE_OPTION": "اخترت النسخة نفسها مرتين للمقارنة. اختر نسخًا مختلفة.",
    "DURABLE_STORE_REQUIRED": _STORE_DOWN,
    "EXPLICIT_APPROVAL_REQUIRED": "اعتماد المخطط يحتاج تأكيدك الصريح في نافذة الاعتماد.",
    "HISTORY_LIMIT": "بلغ هذا المشروع الحد الأعلى للنسخ (100 نسخة)، فلا تُضاف إليه نسخة جديدة. أنشئ مشروعًا جديدًا لمتابعة التعديل؛ نسخ هذا المشروع تبقى كما هي.",
    "INPUT_LIMIT": "الطلب أكبر من الحد المسموح، فلم يُحفظ. اختصره ثم أعد المحاولة.",
    "INVALID_APPROVAL_RECEIPT": _STORE_CHECK,
    "INVALID_DIFF_IDENTITY": "تعذّرت مقارنة النسختين لأن إحداهما بلا قائمة فراغات.",
    "INVALID_DIFF_PROVENANCE": "تعذّرت مقارنة النسختين لأن ربط الفراغات بمتطلباتك غير مكتمل.",
    "INVALID_EDIT": "اكتب التعديل المطلوب بوضوح ثم أعد المحاولة.",
    "INVALID_GEOMETRY": "تعذّر رسم المخطط: في غرفه أو أدواره خلل لم نتعرف عليه. نسختك المحفوظة كما هي.",
    "INVALID_IDENTITY": "معرّف الطلب غير صالح. حدّث الصفحة ثم أعد المحاولة.",
    "INVALID_JSON_KEY": _BAD_PLAN,
    "INVALID_JSON_VALUE": _BAD_PLAN,
    "INVALID_LEVEL": "الدور المطلوب غير موجود في هذه النسخة. اختر دورًا من القائمة.",
    "INVALID_LOCK_MANIFEST": _LOCKS_CHANGED,
    "INVALID_LOCK_SELECTOR": _LOCKS_CHANGED,
    "INVALID_MODEL": _BAD_PLAN,
    "INVALID_OPTION": "إحدى النسخ المختارة للمقارنة غير صالحة. اختر نسخًا من القائمة.",
    "INVALID_PLAN": _BAD_PLAN,
    "INVALID_PLAN_COMMAND": "الطلب غير مكتمل أو غير صالح، فلم يُنفّذ. حدّث الصفحة ثم أعد المحاولة.",
    "INVALID_PROGRAM": "جدول المتطلبات غير صالح، فلم يُحفظ. راجع المتطلبات ثم أعد المحاولة.",
    "INVALID_PROGRAM_RECEIPT": "تعذّرت المقارنة لأن جدول المتطلبات المحفوظ لهذه النسخ غير صالح.",
    "INVALID_PROJECT_ROLE": "يمكن منح الأعضاء دور محرّر أو مشاهد فقط.",
    "INVALID_PROVENANCE": _LINKS,
    "INVALID_PROVENANCE_LINK": _LINKS,
    "INVALID_PROVENANCE_SOURCE_ID": _LINKS,
    "INVALID_REVISION_CHAIN": "لم يُحفظ تعديل المحادثة نسخةً جديدة. نسختك السابقة كما هي؛ أعد المحاولة.",
    "INVALID_REVISION_RECEIPT": _STORE_CHECK,
    "INVALID_STORE": _STORE_DOWN,
    "INVALID_STORED_APPROVAL": _STORE_CHECK,
    "INVALID_STORED_REVISION": _STORE_CHECK,
    "INVALID_STORED_VALUE": _STORE_CHECK,
    "INVALID_STORE_SNAPSHOT": _STORE_CHECK,
    "INVALID_VERIFICATION": "فحص هذه النسخة غير مكتمل، فلا تُعتمد بعد. افتح المراجعة ثم أعد المحاولة.",
    "INVALID_WORKSPACE": _STORE_DOWN,
    "LEVEL_NOT_FOUND": "الدور المطلوب غير موجود في هذه النسخة. اختر دورًا من القائمة.",
    "LOCK_COLLECTION_UNSUPPORTED": "لا يمكن قفل هذا النوع من العناصر.",
    "LOCK_CONTEXT_CHANGED": "هذا التعديل يمس غرفة أو دورًا فيه عنصر مقفل. فكّ القفل أولًا ثم أعد المحاولة.",
    "LOCK_MANIFEST_TAMPERED": _LOCKS_CHANGED,
    "LOCK_RECEIPT_CHANGED": _LOCKS_CHANGED,
    "LOCK_SOURCE_CHANGED": "هذه الأقفال من نسخة أخرى. افتح آخر نسخة ثم أعد اختيار الأقفال.",
    "LOCK_TARGET_NOT_FOUND": "العنصر المراد قفله غير موجود في هذه النسخة. افتح آخر نسخة ثم أعد الاختيار.",
    "LOCK_VIOLATION": "هذا التعديل يمس عنصرًا مقفلًا. عدّل الطلب أو ألغِ قفله أولًا.",
    "MUTATING_VERIFIER": _STORE_CHECK,
    "NON_FINITE": "في المخطط بُعد غير صالح (ليس رقمًا محدودًا)، فلم يُحفظ." + _KEPT,
    "OPTION_COUNT": "اختر من نسختين إلى ثماني نسخ للمقارنة.",
    "OPTION_TYPOLOGY_MISMATCH": "لا يمكن مقارنة نسختين لنوعي مبنى مختلفين.",
    "OPTION_TYPOLOGY_UNKNOWN": "مقارنة مؤشرات النسخ غير متاحة لهذا المشروع لأن نوع المبنى غير مسجّل في نسخه المحفوظة.",
    "PLAN_COMMAND_BODY_TOO_LARGE": "الطلب أكبر من الحد المسموح، فلم يُرسل. اختصره ثم أعد المحاولة.",
    "PLAN_COMMAND_METHOD_NOT_ALLOWED": "طريقة الطلب غير مقبولة. حدّث الصفحة ثم أعد المحاولة.",
    "PLAN_COMMAND_NOT_SUPPORTED": "هذا الأمر غير متاح من الصفحة.",
    "PLAN_GEOMETRY_AREA_EXCEEDS_SITE": "مجموع مساحات الفراغات أكبر من مساحة الأرض، فلا تتسع لها. قلّل عدد الفراغات أو مساحاتها، أو زد مساحة الأرض.",
    "PLAN_NOT_READY": "عالج ملاحظات المراجعة التي لم تُحل بعد، ثم اعتمد النسخة.",
    "PLAN_PROJECT_ROUTE_NOT_FOUND": "المشروع غير موجود أو لا تملك صلاحية فتحه.",
    "PROJECT_ACCESS_DENIED": "لا تملك صلاحية هذا الإجراء في هذا المشروع.",
    "PROJECT_EXISTS": "يوجد مشروع بهذا المعرّف من قبل.",
    "PROJECT_NOT_FOUND": "المشروع غير موجود أو لا تملك صلاحية فتحه.",
    "PROVENANCE_MISMATCH": _LINKS,
    "PROVIDER_AUTHORITY_FIELD": "غيّر رد الذكاء الاصطناعي حقولًا لا يحق له تغييرها، فلم نحفظه." + _KEPT,
    "READ_ONLY": _STORE_DOWN,
    "RESTORE_NOT_NEEDED": "النسخة المختارة هي النسخة الحالية أصلًا.",
    "REVISION_EXISTS": "هذه النسخة محفوظة من قبل. افتح آخر نسخة ثم أعد المحاولة.",
    "REVISION_NOT_FOUND": "النسخة المطلوبة غير موجودة في هذا المشروع. افتح آخر نسخة ثم أعد الاختيار.",
    "ROOM_NOT_FOUND": "الفراغ المحدد غير موجود في هذه النسخة. افتح آخر نسخة ثم أعد الاختيار.",
    "SERVER_RESTART": SERVER_RESTART_MESSAGE,
    "STALE_REVISION": "وصل تعديل أحدث لهذا المشروع. افتح آخر نسخة ثم أعد العملية.",
    "STORED_APPROVAL_TAMPERED": _STORE_CHECK,
    "STORED_LOCK_RECEIPT_TAMPERED": _STORE_CHECK,
    "STORED_MODEL_TAMPERED": _STORE_CHECK,
    "STORED_PROJECT_TAMPERED": _STORE_CHECK,
    "STORED_REVISION_TAMPERED": _STORE_CHECK,
    "STORE_DIR_MISSING": _STORE_DOWN,
    "STORE_INPUT_LIMIT": "حجم هذه النسخة أكبر من حد الحفظ، فلم تُحفظ." + _KEPT,
    "STORE_UNAVAILABLE": _STORE_DOWN,
}
PLAN_ERROR_FALLBACK = "تعذّر إكمال العملية." + _KEPT + " حاول مجددًا، وإن تكرر ذلك فأرسل رقم المرجع للدعم."


def _has_arabic(text: str) -> bool:
    return any("\u0600" <= ch <= "\u06ff" for ch in text)


def plan_error_message(code: str, message: Any) -> str:
    """The sentence a person sees for a refused plan command (audit BE-07)."""
    text = str(message or "").strip()
    if text and _has_arabic(text):
        return text
    return PLAN_ERROR_ARABIC.get(str(code or ""), PLAN_ERROR_FALLBACK)


def _log_plan_error_detail(scope: dict[str, Any], code: str, message: str) -> None:
    """The engine's own English detail stays for the operator, never for the page:
    the one line of a refusal that no command refusal line records."""
    try:
        _plan_log().info("plan_error_detail", request_id=_request_id(scope), code=code, detail=message[:300])
    except Exception:  # noqa: BLE001 - a log line never changes the reply
        pass


def _english_detail(exc: Any) -> str | None:
    """The engine's English text of a refusal, for the server log only (audit BE-07)."""
    text = str(getattr(exc, "detail", None) or exc or "")
    return None if not text or _has_arabic(text) else text[:300]


async def _send_plan_error(scope: dict[str, Any], send, exc: PlanError, *, logged: bool = False) -> None:
    """``logged``: the caller's own refusal line already carries the detail, so
    a refusal stays one line under the page's reference (audit BE-03)."""
    code = str(getattr(exc, "code", "INVALID_PLAN_COMMAND") or "INVALID_PLAN_COMMAND")
    detail = _english_detail(exc)
    if detail is not None and not logged:
        _log_plan_error_detail(scope, code, detail)
    await _send_json(
        scope,
        send,
        _error_status(code),
        {
            "ok": False,
            "error": {
                "code": code,
                "message": plan_error_message(code, exc),
                "request_id": _request_id(scope),
                "retryable": code in RETRYABLE_PLAN_CODES,
                "upstream": None,
            },
            "contract": E.ERROR_CONTRACT_VERSION,
        },
    )



def _log_command_refusal(scope: dict[str, Any], project_id: Any, action: Any, code: Any, status: int,
                         detail: str | None = None) -> None:
    """One line per refused or failed plan command (approve, restore, review, locks).
    Audit BE-03: these refusals left only the access line, so a failed approval
    could not be traced from the reference the page shows. Same levels as the
    workspace's own refusal line (acs_workspace_http._log_refusal). ``detail``:
    the engine's English text, which the page is not shown (audit BE-07)."""
    level = "error" if status >= 500 else "warn" if status in (401, 403, 409, 429) else "info"
    extra = {"detail": detail} if detail else {}
    getattr(_plan_log(), level)("plan_command_refused", request_id=_request_id(scope),
                        action=action[:40] if isinstance(action, str) else None,
                        project=str(project_id or "")[:8] or None, error_code=str(code)[:80], status=status,
                        **extra)

def _project_from_path(path: Any) -> tuple[bool, str | None]:
    if not isinstance(path, str):
        return False, None
    if not path.startswith(_ROUTE_PREFIX) or not path.endswith(_ROUTE_SUFFIX):
        return False, None
    raw = path[len(_ROUTE_PREFIX):-len(_ROUTE_SUFFIX)]
    if not raw or "/" in raw:
        return True, None
    try:
        project_id = str(uuid.UUID(raw))
    except (ValueError, AttributeError, TypeError):
        return True, None
    # Do not admit alternate textual identities (hyphenless, braced, uppercase).
    # The route is an authorization selector, so one canonical spelling avoids
    # cache/log/audit ambiguity before membership/RPC authorization runs.
    if raw != project_id:
        return True, None
    return True, project_id


async def _read_json(receive, *, max_body_bytes=MAX_BODY_BYTES, file_fields=(), scope=None) -> dict:
    try:
        body = await INGRESS.bounded_body(scope or {}, receive, max_body_bytes)
    except E.AcsApiError as exc:
        if exc.status == 413:
            raise PlanError("PLAN_COMMAND_BODY_TOO_LARGE", "Plan-first command body exceeds the bounded request limit") from None
        raise
    if body is None:
        raise PlanError("INVALID_PLAN_COMMAND", "Request disconnected before command admission")
    try:
        raw = body.decode("utf-8")
        value = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise PlanError("INVALID_PLAN_COMMAND", "Plan-first command body must be valid UTF-8 JSON") from None
    if not isinstance(value, dict):
        raise PlanError("INVALID_PLAN_COMMAND", "Plan-first command body must be one JSON object")
    # Only the dedicated authenticated file route names opaque base64 fields.
    # Geometry/command limits remain unchanged for the surrounding document.
    if any(k in value and not isinstance(value[k], str) for k in file_fields):
        raise PlanError("INVALID_PLAN_COMMAND", "File data must be a base64 string")
    canonical({k: v for k, v in value.items() if k not in file_fields})
    return value


class PlanCommandMiddleware:
    """Intercept ACS auth routes plus the authenticated project command route.

    Authentication runs before plan-command ``receive`` is touched. The project
    UUID is route selection only; effective authorization remains the actor-bound
    Supabase membership/RPC contract. Client JSON cannot supply project or actor
    authority.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            return await self.app(scope, receive, send)

        # Browser auth is deliberately served through the already-pinned ACS
        # backend origin, so the frontend CSP needs no new remote connect-src.
        if AUTH_GATEWAY.matches(scope.get("path")):
            await AUTH_GATEWAY.maybe_handle(scope, receive, send)
            return None

        matched, project_id = _project_from_path(scope.get("path"))
        if not matched:
            return await self.app(scope, receive, send)
        if project_id is None:
            return await _send_plan_error(
                scope,
                send,
                PlanError("PLAN_PROJECT_ROUTE_NOT_FOUND", "Plan-first project route requires a canonical UUID"),
            )
        if str(scope.get("method") or "").upper() != "POST":
            return await _send_json(
                scope,
                send,
                405,
                {
                    "ok": False,
                    "error": {
                        "code": "PLAN_COMMAND_METHOD_NOT_ALLOWED",
                        "message": PLAN_ERROR_ARABIC["PLAN_COMMAND_METHOD_NOT_ALLOWED"],
                        "request_id": _request_id(scope),
                        "retryable": False,
                        "upstream": None,
                    },
                    "contract": E.ERROR_CONTRACT_VERSION,
                },
            )

        # Critical ordering: verify the bearer and establish the trusted subject
        # before any request-body byte is consumed.
        if not await AUTH.authorize_asgi(scope, send):
            return None

        try:
            command = await _read_json(receive, scope=scope)
            action = command.get("action")
            if action not in _ALLOWED_NON_PROVIDER_ACTIONS and action != _PROVIDER_ACTION:
                raise PlanError(
                    "PLAN_COMMAND_NOT_SUPPORTED",
                    "This command is not exposed by the authenticated HTTP boundary",
                )

            state = scope.get("state")
            actor_id = state.get("authenticated_user_id") if isinstance(state, dict) else None
            if not isinstance(actor_id, str) or not actor_id.strip():
                raise PlanError("AUTH_REQUIRED", "Authenticated PlanStore session is required")

            store = SESSION.authenticated_supabase_plan_store(scope)
            if action == _PROVIDER_ACTION:
                # The old command URL is an alias to the same durable admission
                # boundary; it cannot bypass confirmation, budget or idempotency.
                import acs_workspace_http as WORKSPACE
                import acs_workspace_service as SERVICE
                SERVICE.chat_command(command)
                if not hasattr(self, "paid_workspace"):
                    self.paid_workspace = WORKSPACE.WorkspaceMiddleware(None)
                result = await self.paid_workspace._start(
                    scope, store, project_id, actor_id.strip(), command)
            else:
                result = await asyncio.to_thread(
                    PERSIST.execute_persisted_plan_command,
                    store,
                    project_id,
                    command,
                    actor_id=actor_id.strip(),
                    provider_model=None,
                    verifier=BRIDGE.existing_geometry_verifier,
                )
        except E.AcsApiError as exc:
            _log_command_refusal(scope, project_id, locals().get("action"), exc.code, exc.status)
            return await _send_json(scope, send, exc.status, exc.envelope(_request_id(scope)))
        except PlanError as exc:
            code = str(getattr(exc, "code", "INVALID_PLAN_COMMAND") or "INVALID_PLAN_COMMAND")
            _log_command_refusal(scope, project_id, locals().get("action"), code, _error_status(code),
                                 _english_detail(exc))
            return await _send_plan_error(scope, send, exc, logged=True)
        except ValueError as exc:
            # Audit BE-10: a value the command carries that the engine cannot use
            # is the request's fault (400), not a server failure (500). Logged
            # with its class and place only, as a failure is.
            act = locals().get("action")
            _plan_log().exception("plan_command_invalid", exc, request_id=_request_id(scope),
                                  action=act[:40] if isinstance(act, str) else None,
                                  project=str(project_id or "")[:8] or None)
            return await _send_plan_error(scope, send, PlanError("INVALID_PLAN_COMMAND", "invalid value"),
                                          logged=True)
        except Exception as exc:
            # Do not reflect transport/provider/database exception details or
            # credentials. The log line carries only the exception class and
            # where it was raised (acs_logging), under the request id the page shows.
            act = locals().get("action")
            _plan_log().exception("plan_command_failed", exc, request_id=_request_id(scope),
                          action=act[:40] if isinstance(act, str) else None,
                          project=str(project_id or "")[:8] or None)
            return await _send_json(
                scope,
                send,
                500,
                {
                    "ok": False,
                    "error": {
                        "code": "PLAN_COMMAND_INTERNAL",
                        "message": PLAN_ERROR_FALLBACK,
                        "request_id": _request_id(scope),
                        "retryable": False,
                        "upstream": None,
                    },
                    "contract": E.ERROR_CONTRACT_VERSION,
                },
            )

        return await _send_json(
            scope,
            send,
            202 if action == _PROVIDER_ACTION else 200,
            {
                "ok": True,
                "result": result,
                "contract": E.ERROR_CONTRACT_VERSION,
            },
        )
