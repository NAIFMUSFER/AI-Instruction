# -*- coding: utf-8 -*-
"""Narrow browser-facing Supabase Auth gateway for ACS production.

The browser talks only to the already-pinned ACS backend origin. This module
forwards bounded auth requests to the configured Supabase project using the
browser-safe publishable key, never a service-role key. Passwords/tokens are
never logged or persisted by the ACS server.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime
import acs_request_admission as ADMISSION
import acs_rate_limit as RL
import acs_ingress as INGRESS
import acs_auth as AUTH
import acs_api_errors as E
from typing import Any

_MAX_BODY = 32 * 1024
_MAX_UPSTREAM = 256 * 1024
# Every route here, and what it spends of what all members share at the sign-in service.
# That service limits this server's address as one caller, so a route that works without a
# session is held per visitor (VisitorShare): a route added here cannot be left without an
# answer (audit 25 Dec 2026: only the password route was held, and one visitor renewing
# with invented tokens stopped everybody's sign-in).
SESSION = "session"     # needs a signed-in member's token; the general gate is enough
TOKENS = "tokens"       # one of the service's token requests: about 1,800 an hour, 30 at once
MAILS = "mails"         # one of the project's e-mails of the hour
SIGNUPS = "signups"     # counted by _guarded_signup: accounts per network and per day
NOTHING = "nothing"     # no limited request is made for it
_ROUTES = {
    "/v1/auth/signup": SIGNUPS,
    "/v1/auth/signin": TOKENS,
    "/v1/auth/refresh": TOKENS,
    "/v1/auth/google/exchange": TOKENS,
    "/v1/auth/recover": MAILS,
    "/v1/auth/resend-confirmation": MAILS,
    "/v1/auth/google/start": NOTHING,
    "/v1/auth/signout": SESSION,
    "/v1/auth/update-password": SESSION,
    "/v1/auth/projects": SESSION,
    "/v1/auth/bootstrap-project": SESSION,
}


def _env(name: str) -> str:
    return str(os.environ.get(name, "") or "").strip()


def _base() -> str:
    raw = _env("ACS_AUTH_SUPABASE_URL").rstrip("/")
    if not raw.startswith("https://"):
        return ""
    return raw


def _key() -> str:
    return _env("ACS_AUTH_SUPABASE_PUBLISHABLE_KEY")


def matches(path: Any) -> bool:
    return isinstance(path, str) and path in _ROUTES


async def _read_json(receive, scope=None) -> dict:
    body = await INGRESS.bounded_body(scope or {}, receive, _MAX_BODY)
    if body is None:
        raise ValueError("disconnected")
    try:
        value = json.loads(body.decode("utf-8"))
    except Exception as exc:
        raise ValueError("invalid json") from exc
    if not isinstance(value, dict):
        raise ValueError("json object required")
    return value


async def _send(send, status: int, payload: dict) -> None:
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    await send({
        "type": "http.response.start",
        "status": status,
        "headers": [
            (b"content-type", b"application/json; charset=utf-8"),
            (b"cache-control", b"no-store, private"),
            (b"pragma", b"no-cache"),
            (b"x-content-type-options", b"nosniff"),
            (b"content-length", str(len(raw)).encode("ascii")),
        ],
    })
    await send({"type": "http.response.body", "body": raw, "more_body": False})


def _request(method: str, path: str, *, payload: dict | None = None,
             token: str | None = None, prefer: str | None = None,
             limit: int = _MAX_UPSTREAM) -> tuple[int, Any]:
    """One call to Supabase. ``limit`` caps the answer read (256 KB unless a caller
    that expects saved plans asks for more: the data export)."""
    if token and AUTH.signed_out(token):
        return 401, {"error_code": "session_not_found"}
    base, key = _base(), _key()
    if not base or not key:
        return 503, {"error": "AUTH_NOT_CONFIGURED"}
    data = None if payload is None else json.dumps(payload, separators=(",", ":")).encode("utf-8")
    headers = {
        "apikey": key,
        "accept": "application/json",
        "user-agent": "acs-auth-gateway/1.0",
    }
    if data is not None:
        headers["content-type"] = "application/json"
    if token:
        headers["authorization"] = "Bearer " + token
    if prefer:
        headers["prefer"] = prefer
    req = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            status = int(getattr(response, "status", 200) or 200)
            raw = response.read(limit + 1)
    except urllib.error.HTTPError as exc:
        status = int(getattr(exc, "code", 502) or 502)
        raw = exc.read(limit + 1)
    except (urllib.error.URLError, TimeoutError, OSError):
        return 503, {"error": "AUTH_UPSTREAM_UNAVAILABLE"}
    if len(raw) > limit:
        return 502, {"error": "AUTH_UPSTREAM_RESPONSE_TOO_LARGE"}
    if not raw:
        return status, {}
    try:
        return status, json.loads(raw.decode("utf-8"))
    except Exception:
        return 502, {"error": "AUTH_UPSTREAM_INVALID_RESPONSE"}


# ── Sign-in upstream readiness (monitoring only) ─────────────────────────────
# `configured` (both variables set) is not `reachable`: a deleted or unresolvable
# project still looks configured. /health reports only the last cached verdict
# and never opens a socket, because Render restarts the service when /health
# fails and the guest workspace is still useful while sign-in is down.
# /ready/auth runs at most one bounded probe per _PROBE_TTL_S for all callers,
# so public probes cannot amplify traffic to the auth project. Results carry
# states, booleans, HTTP status numbers and timings only: never the project URL
# or host, the key, exception text or an upstream body.
UPSTREAM_CONTRACT = "acs.auth-upstream/1.0"
_PROBE_PATH = "/auth/v1/settings"
_PROBE_TIMEOUT_S = 3.0
_PROBE_TTL_S = 30.0
_PROBE_LOCK = threading.Lock()
_PROBE = {"fingerprint": None, "at": None, "checked_at": None,
          "value": None, "latency_ms": None, "worker": None}
_clock = time.monotonic


def missing_configuration() -> list[str]:
    """Names (never values) of the variables the sign-in gateway lacks."""
    missing = []
    if not _base():
        missing.append("ACS_AUTH_SUPABASE_URL")
    if not _key():
        missing.append("ACS_AUTH_SUPABASE_PUBLISHABLE_KEY")
    return missing


def _probe_settings(base: str, key: str, timeout: float) -> tuple[str, int | None, bool | None]:
    """One GET of the public auth settings the Google button depends on."""
    req = urllib.request.Request(base + _PROBE_PATH, method="GET", headers={
        "apikey": key, "accept": "application/json",
        "user-agent": "acs-auth-gateway/1.0 readiness",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            status = int(getattr(response, "status", 200) or 200)
            raw = response.read(_MAX_UPSTREAM + 1)
    except urllib.error.HTTPError as exc:
        status = int(getattr(exc, "code", 502) or 502)
        try:
            exc.close()
        except Exception:
            pass
        return ("rejected" if status in (401, 403) else "error"), status, None
    except (urllib.error.URLError, TimeoutError, OSError):
        # The same condition that makes the gateway answer AUTH_UPSTREAM_UNAVAILABLE.
        return "unreachable", None, None
    if not 200 <= status < 300 or len(raw) > _MAX_UPSTREAM:
        return "error", status, None
    try:
        settings = json.loads(raw.decode("utf-8"))
    except Exception:
        return "error", status, None
    external = settings.get("external") if isinstance(settings, dict) else None
    if not isinstance(external, dict):
        return "error", status, None
    return "ok", status, external.get("google") is True


def _bounded_probe(base: str, key: str):
    """Run the probe with a hard wall-clock bound.

    urllib's timeout does not cover DNS resolution, so the probe runs in a
    daemon thread. A worker that outlives the bound is reported as unreachable
    and no second worker is started while it is still alive.
    """
    box = {}

    def work():
        try:
            box["value"] = _probe_settings(base, key, _PROBE_TIMEOUT_S)
        except Exception:
            box["value"] = ("error", None, None)

    started = time.perf_counter()
    worker = threading.Thread(target=work, name="acs-auth-readiness-probe", daemon=True)
    worker.start()
    worker.join(_PROBE_TIMEOUT_S + 0.5)
    latency_ms = int((time.perf_counter() - started) * 1000)
    if worker.is_alive():
        return ("unreachable", None, None), latency_ms, worker
    return box.get("value", ("error", None, None)), latency_ms, None


def _status_view(entry: dict | None, now: float) -> dict:
    view = {"contract": UPSTREAM_CONTRACT, "configured": True, "checked": False,
            "ready": False, "reachable": None, "state": "unchecked",
            "google_enabled": None, "http_status": None, "latency_ms": None,
            "checked_at": None, "age_s": None, "ttl_s": _PROBE_TTL_S,
            "timeout_s": _PROBE_TIMEOUT_S}
    if entry is None:
        return view
    state, http_status, google = entry["value"]
    if state == "ok" and google is not True:
        state = "google_not_configured"
    view.update(checked=True, ready=state == "ok", state=state,
                reachable=state != "unreachable", google_enabled=google,
                http_status=http_status, latency_ms=entry["latency_ms"],
                checked_at=entry["checked_at"],
                age_s=round(max(0.0, now - entry["at"]), 1))
    return view


def upstream_status(*, probe: bool = True) -> dict:
    """Sign-in upstream verdict for /health (probe=False) and /ready/auth."""
    base, key = _base(), _key()
    if not base or not key:
        view = _status_view(None, 0.0)
        view.update(configured=False, state="not_configured",
                    missing=missing_configuration())
        return view
    fingerprint = hashlib.sha256((base + "\n" + key).encode("utf-8")).hexdigest()

    def cached():
        if _PROBE["fingerprint"] != fingerprint or _PROBE["value"] is None:
            return None
        return dict(_PROBE)

    entry = cached()
    if not probe or (entry is not None and _clock() - entry["at"] < _PROBE_TTL_S):
        return _status_view(entry, _clock())
    # Single flight: concurrent callers wait for the one probe in progress.
    if not _PROBE_LOCK.acquire(timeout=_PROBE_TIMEOUT_S + 1.0):
        return _status_view(entry, _clock())
    try:
        entry = cached()
        if entry is not None and _clock() - entry["at"] < _PROBE_TTL_S:
            return _status_view(entry, _clock())
        stuck = _PROBE["worker"]
        if stuck is not None and stuck.is_alive():
            value, latency_ms, worker = ("unreachable", None, None), None, stuck
        else:
            value, latency_ms, worker = _bounded_probe(base, key)
        _PROBE.update(fingerprint=fingerprint, at=_clock(), value=value,
                      latency_ms=latency_ms, worker=worker,
                      checked_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        return _status_view(cached(), _clock())
    finally:
        _PROBE_LOCK.release()


def _bearer(scope: dict) -> str:
    raw_headers = scope.get("headers", [])
    if not isinstance(raw_headers, (list, tuple)):
        return ""
    authorization: list[bytes] = []
    for item in raw_headers:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            return ""
        name, value = item
        if not isinstance(name, (bytes, bytearray)) or not isinstance(value, (bytes, bytearray)):
            return ""
        if bytes(name).lower() == b"authorization":
            authorization.append(bytes(value))
            if len(authorization) > 1:
                return ""
    if len(authorization) != 1:
        return ""
    raw = authorization[0].decode("latin-1", "ignore")
    scheme, sep, token = raw.partition(" ")
    if sep != " " or scheme.lower() != "bearer":
        return ""
    token = token.strip()
    return token if token and len(token) <= 8192 else ""


def _email_password(body: dict, *, signup: bool = False) -> tuple[str, str]:
    email = body.get("email")
    password = body.get("password")
    if not isinstance(email, str) or "@" not in email.strip() or len(email) > 320:
        raise ValueError("invalid email")
    if not isinstance(password, str) or len(password) < (8 if signup else 1) or len(password) > 256:
        raise ValueError("invalid password")
    return email.strip(), password


def _auth_code(payload: Any) -> str:
    if isinstance(payload, dict):
        for field in ("error_code", "code", "error"):
            code = payload.get(field)
            if isinstance(code, str) and code:
                return code
    return ""


def _valid_auth_response(status: int, payload: Any) -> bool:
    return (200 <= status < 300 and isinstance(payload, dict)
            and not any(key in payload for key in ("error", "error_code", "error_description", "code"))
            and payload.get("ok", True) is True)


def _safe_auth_error(status: int, payload: Any) -> tuple[int, dict]:
    if status < 400:
        status, payload = 502, {"error": "AUTH_UPSTREAM_INVALID_RESPONSE"}
    message = "تعذّر إكمال تسجيل الدخول. تحقّق من البيانات وحاول مجدداً."
    messages = {
        "invalid_credentials": "البريد الإلكتروني أو كلمة المرور غير صحيحة.",
        "email_not_confirmed": "أكد بريدك الإلكتروني من الرسالة المرسلة إليك، ثم سجّل الدخول.",
        "email_address_not_authorized": "تعذّر إرسال الرسالة لهذا العنوان حاليًا. تواصل مع الدعم أو استخدم Google.",
        "email_address_invalid": "تحقّق من كتابة عنوان البريد الإلكتروني.",
        "email_provider_disabled": "الدخول بالبريد الإلكتروني غير متاح حاليًا. يمكنك استخدام Google.",
        "signup_disabled": "إنشاء الحسابات غير متاح حاليًا. حاول لاحقًا.",
        "AUTH_EMAIL_UNAVAILABLE": "تعذّر إتمام طلب الرسالة حاليًا. حاول لاحقًا أو تواصل مع الدعم.",
        "AUTH_UPSTREAM_INVALID_RESPONSE": "استجابة خدمة الدخول غير مكتملة. حاول مجددًا بعد قليل.",
        "AUTH_UPSTREAM_RESPONSE_TOO_LARGE": "تعذّر قراءة استجابة خدمة الدخول. حاول مجددًا بعد قليل.",
        "session_not_found": "انتهت جلستك. سجّل الدخول مجددًا.",
        "refresh_token_not_found": "انتهت جلستك. سجّل الدخول مجددًا.",
        "refresh_token_already_used": "انتهت جلستك. سجّل الدخول مجددًا.",
        "same_password": "اختر كلمة مرور جديدة تختلف عن الحالية.",
        "insufficient_aal": "تتطلب هذه العملية تحققًا إضافيًا من الهوية. تواصل مع الدعم إن لم يظهر خيار التحقق.",
        "otp_expired": "انتهت صلاحية رابط التأكيد أو الاستعادة. اطلب رسالة جديدة.",
        "reauthentication_needed": "انتهت صلاحية جلسة تغيير كلمة المرور. اطلب رابط استعادة جديدًا.",
        "weak_password": "اختر كلمة مرور قوية لا تقل عن 8 أحرف، ولا تُعِد استخدام كلمة مرور لحساب آخر.",
        "over_email_send_rate_limit": "أُرسلت رسائل كثيرة مؤخرًا. انتظر قليلًا ثم حاول مجددًا.",
        "over_request_rate_limit": "محاولات كثيرة خلال وقت قصير. انتظر قليلًا ثم حاول مجددًا.",
        "AUTH_NOT_CONFIGURED": "خدمة الدخول غير جاهزة حاليًا. حاول لاحقًا.",
        "AUTH_UPSTREAM_UNAVAILABLE": "تعذّر الاتصال بخدمة الدخول. حاول مجددًا بعد قليل.",
        "GOOGLE_NOT_CONFIGURED": "الدخول باستخدام Google غير متاح حاليًا. يمكنك استخدام البريد الإلكتروني.",
        "flow_state_expired": "انتهت مهلة الدخول باستخدام Google. ابدأ المحاولة من جديد.",
        "flow_state_not_found": "لم تكتمل محاولة الدخول باستخدام Google. ابدأ من جديد.",
        "bad_code_verifier": "تعذّر تأكيد محاولة الدخول باستخدام Google. ابدأ من جديد.",
    }
    # The provider can put free-form text (including an address) in `error`.
    # Only public codes with a local message may leave the gateway.
    code = _auth_code(payload)
    if code not in messages:
        code = "AUTH_FAILED"
    if status >= 500:
        message = "خدمة الدخول غير متاحة مؤقتًا. حاول مجددًا؛ لا تحتاج إلى تغيير كلمة المرور."
    elif status == 429:
        message = "محاولات كثيرة خلال وقت قصير. انتظر قليلًا ثم حاول مجددًا."
    message = messages.get(code, message)
    if code == "weak_password" and 400 <= status < 500 and status != 429:
        detail = payload.get("weak_password")
        reasons = detail.get("reasons") if isinstance(detail, dict) else None
        if isinstance(reasons, list) and "pwned" in reasons:
            message = "ظهرت كلمة المرور هذه في تسريب سابق. اختر كلمة مرور جديدة وفريدة لهذا الحساب."
    return status, {"ok": False, "error": {"code": code, "message": message}}


def _observe_email_failure(status: int, payload: Any) -> None:
    # Recovery can be throttled only for a real address. Report the failure
    # operationally without logging addresses, links, IDs or provider text.
    rate = status == 429 and _auth_code(payload) == "over_email_send_rate_limit"
    if not rate and status < 500 and _auth_code(payload) != "email_address_not_authorized":
        return
    try:
        import acs_logging
        acs_logging.LOG.error("ACS_ALERT auth_email_unavailable", status=status,
                              error_code="email_limit" if rate else "email_unavailable")
    except Exception:
        pass


def _email_error(status: int, payload: Any) -> tuple[int, dict]:
    # GoTrue reports failed SMTP sends as a generic 500 unexpected_failure.
    # Neither provider diagnostics nor a suggestion to change a password helps.
    status, result = _safe_auth_error(status, payload)
    _observe_email_failure(status, payload)
    if status >= 500 and result["error"]["code"] == "AUTH_FAILED":
        return _safe_auth_error(status, {"error": "AUTH_EMAIL_UNAVAILABLE"})
    return status, result


_DUPLICATE_SIGNUP = {"email_exists", "user_already_exists", "user_repeated_signup"}
_NEUTRAL_EMAIL_ERRORS = _DUPLICATE_SIGNUP | {
    "user_not_found", "email_already_confirmed", "email_not_confirmed",
    "user_banned", "over_email_send_rate_limit",
}


def _signup(body: dict, *, origin: str | None = None) -> tuple[int, dict]:
    email, password = _email_password(body, signup=True)
    name = body.get("name")
    data = {"name": name.strip()[:160]} if isinstance(name, str) and name.strip() else {}
    status, payload = _request("POST", "/auth/v1/signup" + _email_redirect(origin), payload={
        "email": email,
        "password": password,
        "data": data,
    })
    # New and repeated signups can return bare Users with different identities
    # or a duplicate-address error. Never expose that distinction to a caller.
    duplicate = 400 <= status < 500 and _auth_code(payload) in _DUPLICATE_SIGNUP
    if not duplicate and not _valid_auth_response(status, payload):
        return _email_error(status, payload)
    if duplicate or (isinstance(payload.get("id"), str) and payload["id"].strip()
                     and "access_token" not in payload and "refresh_token" not in payload
                     and payload.get("session") is None):
        # Older clients require a nonempty user.id on pending receipts. This
        # fixed marker is never a real account ID or an authenticated session.
        return 200, {"ok": True, "pending_confirmation": True, "user": {"id": "pending"}, "session": None}
    return _session_result(status, payload)


# The official site's own addresses, as the server allows them (acs_understand_api
# sets them from ACS_ALLOWED_ORIGINS when it starts): the owner's domain (the
# primary address) and the Netlify address serve the same site. Empty, every
# callback is ACS_AUTH_SITE_URL.
OFFICIAL_ORIGINS: tuple[str, ...] = ()


def set_official_origins(origins) -> None:
    global OFFICIAL_ORIGINS
    kept = []
    for origin in origins or ():
        o = str(origin).strip().rstrip("/")
        parsed = urllib.parse.urlsplit(o)
        if (parsed.scheme == "https" and parsed.netloc and parsed.username is None and parsed.password is None
                and not parsed.path and not parsed.query and not parsed.fragment and o not in kept):
            kept.append(o)
    OFFICIAL_ORIGINS = tuple(kept)


def _request_origin(scope: dict) -> str | None:
    """The page's own Origin when it is one of the official addresses, else None."""
    raw_headers = scope.get("headers", [])
    if not isinstance(raw_headers, (list, tuple)):
        return None
    found = [value for item in raw_headers if isinstance(item, (list, tuple)) and len(item) == 2
             for name, value in [item] if isinstance(name, bytes) and name.lower() == b"origin"]
    if len(found) != 1 or not isinstance(found[0], bytes):
        return None
    origin = found[0].decode("latin-1").strip().rstrip("/")
    return origin if origin in OFFICIAL_ORIGINS else None


def _auth_site_url(origin: str | None = None) -> str:
    # Server configuration only: never accept a browser-selected email redirect.
    # The default is the primary address, the owner's domain. A sign-in begun on
    # another of the server's own official addresses, such as the Netlify address,
    # returns there (same path), so Google sign-in and email links stay on the
    # address the person is using.
    url = _env("ACS_AUTH_SITE_URL") or "https://acscube.com/"
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or not parsed.netloc or parsed.username is not None or parsed.fragment:
        raise ValueError("invalid configured auth callback")
    netloc = parsed.netloc
    if origin is not None and origin in OFFICIAL_ORIGINS:
        netloc = urllib.parse.urlsplit(origin).netloc
        # These exact secondary origins are registered without a trailing
        # slash in the provider allowlist. Appending it silently falls back
        # to the Site URL and loses the browser's origin-bound Google proof.
        if (origin in ("https://sprightly-selkie-d906c3.netlify.app", "https://www.acscube.com")
                and parsed.path in ("", "/") and not parsed.query):
            return origin
    return urllib.parse.urlunsplit((parsed.scheme, netloc, parsed.path or "/", parsed.query, ""))


def _email_redirect(origin: str | None = None) -> str:
    return "?" + urllib.parse.urlencode({"redirect_to": _auth_site_url(origin)})


def _google_start(body: dict, *, origin: str | None = None) -> tuple[int, dict]:
    # Only a PKCE challenge crosses this boundary. The verifier remains in the
    # initiating browser tab until the one-time code exchange.
    challenge = body.get("code_challenge")
    if not isinstance(challenge, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", challenge):
        raise ValueError("invalid PKCE challenge")
    base, callback = _base(), _auth_site_url(origin)
    parsed = urllib.parse.urlsplit(base)
    if (not parsed.hostname or parsed.scheme != "https" or parsed.username is not None
            or parsed.path or parsed.query or parsed.fragment
            or urllib.parse.urlsplit(callback).query):
        return _safe_auth_error(503, {"error": "AUTH_NOT_CONFIGURED"})
    # During a domain migration Supabase may accept the site's Netlify URL
    # only. Restart *before* OAuth on that site. Never relay a callback code,
    # session or PKCE verifier between origins, or accept a client destination.
    if (_env("ACS_GOOGLE_USE_NETLIFY") == "1" and origin in OFFICIAL_ORIGINS
            and origin in ("https://acscube.com", "https://www.acscube.com")
            and "https://sprightly-selkie-d906c3.netlify.app" in OFFICIAL_ORIGINS):
        return 200, {"google_entry": "netlify"}
    status, settings = _request("GET", "/auth/v1/settings")
    if status >= 400:
        return _safe_auth_error(status, settings)
    external = settings.get("external") if isinstance(settings, dict) else None
    if not isinstance(external, dict) or external.get("google") is not True:
        return _safe_auth_error(503, {"error": "GOOGLE_NOT_CONFIGURED"})
    query = urllib.parse.urlencode({
        "provider": "google", "redirect_to": callback,
        "code_challenge": challenge, "code_challenge_method": "s256",
        "scopes": "openid email profile", "prompt": "select_account",
    })
    return 200, {"url": base + "/auth/v1/authorize?" + query, "redirect_to": callback}


def _google_exchange(body: dict) -> tuple[int, dict]:
    code, verifier = body.get("auth_code"), body.get("code_verifier")
    if not isinstance(code, str) or len(code) != 36:
        raise ValueError("invalid auth code")
    code = str(uuid.UUID(code))
    if not isinstance(verifier, str) or not re.fullmatch(r"[A-Za-z0-9._~-]{43,128}", verifier):
        raise ValueError("invalid PKCE verifier")
    status, payload = _request("POST", "/auth/v1/token?grant_type=pkce", payload={
        "auth_code": code, "code_verifier": verifier,
    })
    return _session_result(status, payload)


def _session_result(status: int, payload: Any) -> tuple[int, dict]:
    if not _valid_auth_response(status, payload):
        return _safe_auth_error(status, payload)
    if (any(not isinstance(payload.get(k), str) or not payload[k].strip()
            for k in ("access_token", "refresh_token"))
            or not isinstance(payload.get("user"), dict)
            or not isinstance(payload["user"].get("id"), str) or not payload["user"]["id"].strip()):
        return _safe_auth_error(502, {"error": "AUTH_UPSTREAM_INVALID_RESPONSE"})
    # ACS consumes only the Supabase session. Google API tokens have no purpose
    # here and must not be returned to, or stored by, this application.
    return status, {k: payload[k] for k in
                    ("access_token", "refresh_token", "expires_in", "expires_at", "token_type", "user")
                    if k in payload}


def _email_action(body: dict, *, confirmation: bool = False, origin: str | None = None) -> tuple[int, dict]:
    email = body.get("email")
    if not isinstance(email, str) or "@" not in email.strip() or len(email) > 320:
        raise ValueError("invalid email")
    payload = {"email": email.strip()}
    if confirmation:
        payload["type"] = "signup"
    path = "/auth/v1/resend" if confirmation else "/auth/v1/recover"
    status, result = _request("POST", path + _email_redirect(origin), payload=payload)
    # Per-address cooldowns may only occur for actual accounts. They must
    # produce the same receipt as unknown accounts and accepted requests.
    neutral = 400 <= status < 500 and _auth_code(result) in _NEUTRAL_EMAIL_ERRORS
    if neutral:
        _observe_email_failure(status, result)
    if not neutral and (not _valid_auth_response(status, result)
                        or not set(result) <= {"message_id"}):
        return _email_error(status, result)
    return 200, {"ok": True, "message": "إذا كان البريد مسجّلًا ويحتاج هذه الخطوة، تحقّق من الوارد والبريد غير المرغوب فيه. قد يمنع حدّ الإرسال وصول الرسالة. حاول لاحقًا أو تواصل معنا."}


def _update_password(token: str, body: dict) -> tuple[int, dict]:
    password = body.get("password")
    if not token:
        return 401, {"ok": False, "error": {"code": "AUTH_REQUIRED", "message": "افتح رابط الاستعادة من بريدك أولاً."}}
    if not isinstance(password, str) or not 8 <= len(password) <= 256:
        raise ValueError("invalid password")
    # GoTrue verifies the bearer and changes only its user's password. Never
    # accept an email, user id, role or metadata in this update payload.
    status, result = _request("PUT", "/auth/v1/user", token=token, payload={"password": password})
    if not _valid_auth_response(status, result):
        return _safe_auth_error(status, result)
    if not isinstance(result.get("id"), str) or not result["id"].strip():
        return _safe_auth_error(502, {"error": "AUTH_UPSTREAM_INVALID_RESPONSE"})
    AUTH.forget_subject(result["id"])
    return 200, {"ok": True}


def _signin(body: dict) -> tuple[int, dict]:
    email, password = _email_password(body)
    status, payload = _request(
        "POST", "/auth/v1/token?grant_type=password",
        payload={"email": email, "password": password},
    )
    if 400 <= status < 500 and _auth_code(payload) in ("invalid_grant", "user_not_found"):
        return _safe_auth_error(400, {"error": "invalid_credentials"})
    return _session_result(status, payload)


def _refresh(body: dict) -> tuple[int, dict]:
    refresh = body.get("refresh_token")
    if not isinstance(refresh, str) or not refresh or len(refresh) > 8192:
        raise ValueError("invalid refresh token")
    status, payload = _request(
        "POST", "/auth/v1/token?grant_type=refresh_token",
        payload={"refresh_token": refresh},
    )
    return _session_result(status, payload)


def _signout(token: str) -> tuple[int, dict]:
    if not token:
        return 401, {"ok": False, "error": {"code": "AUTH_REQUIRED", "message": "يلزم تسجيل الدخول."}}
    # This device only (product decision 2026-12-02). Supabase's default scope is
    # global: it revoked every session's refresh token, so one sign-out on a phone
    # signed the owner out on the desktop too, whose token then ended mid-job.
    status, payload = _request("POST", "/auth/v1/logout?scope=local", token=token)
    if status >= 400:
        return _safe_auth_error(status, payload)
    AUTH.end_local_session(token)
    return 200, {"ok": True}


PROJECT_DAILY_MESSAGE = "أنشأت 30 مشروعًا خلال 24 ساعة، وهو حد اليوم. افتح أحد مشاريعك أو احذف ما لا تحتاجه، أو أنشئ مشروعًا جديدًا غدًا."
PROJECT_TEST_MESSAGE = "استخدمت المشروعين المتاحين لهذا الحساب في التجربة. افتح أحدهما من قائمة «المشروع» لتعديله."


def _project_cap_refusal(status, rows):
    """Translate only known insert refusals. A tester's project cap is not a daily throttle."""
    if status < 400 or not isinstance(rows, dict):
        return None
    if rows.get("message") == "ACS_PROJECT_TEST_LIMIT":
        return 409, {"ok": False, "error": {"code": "PROJECT_TEST_LIMIT", "message": PROJECT_TEST_MESSAGE}}
    if rows.get("message") == "ACS_PROJECT_DAILY_LIMIT":
        return 429, {"ok": False, "error": {"code": "PROJECT_DAILY_LIMIT", "message": PROJECT_DAILY_MESSAGE}}
    return None


def _safe_project_error(status: int) -> tuple[int, dict]:
    if status == 401:
        return 401, {"ok": False, "error": {"code": "AUTH_REQUIRED", "message": "انتهت جلسة الدخول. سجّل الدخول مجددًا."}}
    message = "تعذّر فتح المشروع أو إنشاؤه. حاول مجددًا؛ لا تحتاج إلى تغيير إعدادات تسجيل الدخول."
    if status == 403:
        message = "تعذّر فتح المشروع أو إنشاؤه بسبب صلاحيات المشروع. تواصل مع دعم الموقع."
    elif status == 429:
        message = "طلبات مشاريع كثيرة خلال وقت قصير. انتظر قليلًا ثم حاول مجددًا."
    return status, {"ok": False, "error": {"code": "PROJECT_ACCESS_FAILED", "message": message}}


# Launch test 2026-12-02 (V-8): a sign-in that remembers no project (a new device,
# or after a sign-out, which forgets it on that device) opened the account's
# oldest project. It now opens the project used last: the one whose saved version
# changed last (updated_at), or the one where the account's latest job started
# after that, whichever is later.
PROJECT_FIELDS = "id,name,owner_id,created_at,updated_at"


def _when(value: Any) -> float | None:
    """A PostgREST timestamp as seconds, or None."""
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


# Owner's phone 2026-12-08: his list showed a project another account had shared with
# him to view only. It opened on nothing (the workspace is for its owner and editors),
# and its delete was refused. A project is offered when this account owns it or edits it.
OPENABLE_ROLES = frozenset({"owner", "editor"})


def _uuid_text(value: Any) -> str | None:
    try:
        return value if isinstance(value, str) and str(uuid.UUID(value)) == value else None
    except ValueError:
        return None


def _owned_filter(uid: str) -> str:
    """The PostgREST filter for this account's own projects ('' when uid is not an id)."""
    return "&owner_id=eq." + uid if _uuid_text(uid) else ""


def _shared_roles(token: str, uid: str, rows: list) -> dict | None:
    """This account's role in each listed project another account owns: one read, and
    only when the list has such a project. None when it cannot be read."""
    others = [r["id"] for r in rows if isinstance(r, dict) and _uuid_text(r.get("id"))
              and r.get("owner_id") not in (None, uid)]
    if not others:
        return {}
    if not _uuid_text(uid):
        return None
    status, members = _request("GET", "/rest/v1/acs_project_members?select=project_id,role&user_id=eq." + uid
                               + "&project_id=in.(" + ",".join(others) + ")", token=token)
    if status >= 400 or not isinstance(members, list):
        return None
    return {m.get("project_id"): m.get("role") for m in members if isinstance(m, dict)}


def _can_open(row: dict, uid: str, roles: dict | None) -> bool:
    """Owned (or no owner in the row), or shared to edit. A role that could not be read
    keeps the project: the database decides what it may do."""
    if row.get("owner_id") in (None, uid):
        return True
    return roles is None or roles.get(row.get("id")) in OPENABLE_ROLES


def _last_used(token: str, newest: dict, uid: str = "") -> dict:
    """``newest`` (the latest saved project), or the project of the account's
    latest job when that job started after it. A job or project that cannot be
    read changes nothing: the sign-in still opens ``newest``."""
    status, jobs = _request("GET", "/rest/v1/acs_workspace_jobs?select=project_id,created_at"
                                   "&order=created_at.desc&limit=1", token=token)
    job = jobs[0] if status < 400 and isinstance(jobs, list) and jobs and isinstance(jobs[0], dict) else {}
    pid, started = job.get("project_id"), _when(job.get("created_at"))
    used = _when(newest.get("updated_at")) or _when(newest.get("created_at"))
    if not isinstance(pid, str) or pid == newest.get("id") or started is None or (used is not None and started <= used):
        return newest
    try:
        if str(uuid.UUID(pid)) != pid:
            return newest
    except ValueError:
        return newest
    status, rows = _request("GET", "/rest/v1/acs_projects?select=" + PROJECT_FIELDS + "&id=eq." + pid + _owned_filter(uid)
                            + "&limit=1", token=token)
    row = rows[0] if status < 400 and isinstance(rows, list) and rows and isinstance(rows[0], dict) else None
    return row if row and isinstance(row.get("id"), str) and row["id"] == pid else newest


FIRST_PROJECT_NAME = "مشروعي الأول"


def _bootstrap_project(token: str, body: dict) -> tuple[int, dict]:
    if not token:
        return 401, {"ok": False, "error": {"code": "AUTH_REQUIRED", "message": "يلزم تسجيل الدخول."}}
    status, user = _request("GET", "/auth/v1/user", token=token)
    if status >= 500 or status == 429:
        return _safe_auth_error(status, user)
    if status != 200 or not isinstance(user, dict) or not isinstance(user.get("id"), str):
        return 401, {"ok": False, "error": {"code": "AUTH_REQUIRED", "message": "جلسة الدخول غير صالحة."}}
    uid = user["id"]
    selected = body.get("project_id")
    q = "/rest/v1/acs_projects?select=" + PROJECT_FIELDS + "&order=updated_at.desc,created_at.desc&limit=1"
    if selected is not None:
        if not isinstance(selected, str) or str(uuid.UUID(selected)) != selected:
            raise ValueError("invalid project selection")
        q += "&id=eq." + selected
    else:
        # Owner's phone 2026-12-08: a sign-in opens one of the account's own projects,
        # never one another account shared with it (a viewer cannot open a workspace).
        q += _owned_filter(uid)
    p_status, projects = _request("GET", q, token=token)
    if p_status >= 400:
        return _safe_project_error(p_status)
    if not isinstance(projects, list):
        return _safe_auth_error(502, {"error": "AUTH_UPSTREAM_INVALID_RESPONSE"})
    if projects and selected is not None and isinstance(projects[0], dict) \
            and not _can_open(projects[0], uid, _shared_roles(token, uid, projects[:1])):
        # Shared with this account to view only: the workspace would refuse it, and so
        # would a delete. The page forgets it and opens one of the account's own.
        projects = []
    if isinstance(projects, list) and projects:
        project = projects[0] if selected is not None or not isinstance(projects[0], dict) else _last_used(token, projects[0], uid)
        return 200, {"ok": True, "project": project, "created": False, "user": {"id": uid, "email": user.get("email")}}
    if selected is not None:
        return 404, {"ok": False, "error": {"code": "PROJECT_NOT_AVAILABLE", "message": "المشروع المحدد غير متاح لهذا الحساب."}}
    # Audit UXF-07: a new account opened on a card asking it to name a project
    # before it saw anything. The first project now takes a default name; a name
    # sent with the sign-up is kept as before.
    name = body.get("name")
    name = name.strip() if isinstance(name, str) else ""
    if len(name) > 200:
        return 400, {"ok": False, "error": {"code": "PROJECT_NAME_REQUIRED",
                                            "message": "اسم المشروع أطول من 200 حرف؛ اختصره ثم تابع."}}
    name = name or FIRST_PROJECT_NAME
    c_status, created = _request(
        "POST", "/rest/v1/acs_projects",
        payload={"owner_id": uid, "name": name}, token=token,
        prefer="return=representation",
    )
    if c_status >= 400:
        return _project_cap_refusal(c_status, created) or _safe_project_error(c_status)
    row = created[0] if isinstance(created, list) and created else created
    if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"]:
        return _safe_auth_error(502, {"error": "AUTH_UPSTREAM_INVALID_RESPONSE"})
    return 200, {"ok": True, "project": row, "created": True, "user": {"id": uid, "email": user.get("email")}}


# ── Deleting a project or the account (audit 2026-11-29, DB-01) ─────────────
# The database does the authorisation (owner only, never while a job runs) in
# public.acs_project_delete_prepare / acs_delete_project / acs_delete_my_account.
# Stored plan files and the designer's stored deliverables are removed through
# the Storage API between the two project calls: it deletes the bytes too, and
# SQL may not delete storage objects.
_DELETE_REFUSALS = {
    "ACS_PROJECT_BUSY": (409, "يوجد تصميم أو توليد جارٍ في هذا المشروع. انتظر حتى ينتهي ثم احذفه؛ لم يُحذف شيء."),
    "ACS_PROJECT_ACCESS_DENIED": (403, "يحذف المشروعَ مالكُه فقط؛ لم يُحذف شيء."),
    "ACS_PROJECT_FILES_REMAIN": (503, "تعذّر حذف ملفات المشروع المحفوظة الآن، فلم يُحذف المشروع. حاول بعد قليل."),
    "ACS_ACCOUNT_HAS_PROJECTS": (409, "بقي مشروع لم يُحذف، فلم يُحذف الحساب. حاول مرة أخرى."),
    "ACS_ACCOUNT_BUSY": (409, "حسابك قيد التحديث. أعد محاولة حذف الحساب بعد قليل."),
    "ACS_ACCOUNT_JOB_RUNNING": (409, "أحد طلبات حسابك ما زال قيد التنفيذ. أعد محاولة حذف الحساب عند انتهاء الطلب أو بعد مرور 3 ساعات من بدئه أو انتهاء فترة الانتظار اليومية إن وُجدت."),
    # Review 2026-11-30 (#3): the drawings a design run left at the AI provider go first.
    "ACS_PROJECT_PROVIDER_FILES_REMAIN": (503, "تعذّر الآن حذف مخططاتك التي أُرسلت إلى مزوّد الذكاء الاصطناعي للتصميم، "
                                                "فلم يُحذف المشروع. حاول بعد قليل."),
    # Review 2026-11-30 (#14): asked before anything is deleted.
    "ACS_ACCOUNT_HAS_DEPENDENCIES": (409, "ما زالت بيانات في مشروع لا تملكه مرتبطة بحسابك، فلم يُحذف شيء: لا الحساب "
                                          "ولا مشاريعه. تواصل مع فريق ACS لحذفها."),
}
# Once the projects are gone the account itself may still fail: said as it is
# (review 2026-11-30, #14: the owner read that nothing was deleted).
ACCOUNT_LEFT_MESSAGE = "حُذفت مشاريعك (%d)، وتعذّر حذف الحساب نفسه الآن. حاول حذف الحساب مرة أخرى بعد قليل."
# Review 31: a project refused after others were already deleted said «لم يُحذف
# شيء». It now says how many went, how many are left, that the account stays,
# and why; deleting the account again resumes from the projects left.
ACCOUNT_PARTLY_MESSAGE = "حُذف بعض مشاريعك (%d من %d)، ولم يُحذف الباقي (%d) ولا الحساب نفسه. %s"
ACCOUNT_PARTLY_REASONS = {
    "PROJECT_BUSY": "يوجد تصميم أو توليد جارٍ في أحد المشاريع الباقية. انتظر حتى ينتهي ثم احذف الحساب مرة أخرى.",
    "AUTH_REQUIRED": "انتهت جلسة الدخول. سجّل الدخول مجددًا ثم احذف الحساب مرة أخرى.",
}
ACCOUNT_PARTLY_RETRY = "حاول حذف الحساب مرة أخرى بعد قليل."
DEFAULT_PROJECT_NAME = "مشروعي"
ACCOUNT_DELETE_CONFIRM = "delete-my-account"


def _account_partly_deleted(refused: tuple[int, dict], deleted: int, owned: int) -> tuple[int, dict]:
    """The refusal of one project, said with what the account's deletion already did."""
    status, body = refused
    error = dict(body.get("error") or {}) if isinstance(body, dict) else {}
    reason = ACCOUNT_PARTLY_REASONS.get(error.get("code"), ACCOUNT_PARTLY_RETRY)
    if error.get("code") == "PROJECT_BUSY" and body.get("files_processed"):
        reason = "قد حُذفت بعض ملفات المشروع الجاري. " + reason
    error["message"] = ACCOUNT_PARTLY_MESSAGE % (deleted, owned, owned - deleted,
                                                 reason)
    return status, {"ok": False, "error": error, "account_deleted": False,
                    "projects_deleted": deleted, "projects_left": owned - deleted}


def _delete_refusal(status: int, payload: Any) -> tuple[int, dict]:
    message = payload.get("message") if isinstance(payload, dict) else None
    if message in _DELETE_REFUSALS:
        code_status, text = _DELETE_REFUSALS[message]
        return code_status, {"ok": False, "error": {"code": message.replace("ACS_", "", 1), "message": text}}
    if status == 401:
        return _safe_project_error(401)
    return (503 if status >= 500 or status in (404, 429) else status), {"ok": False, "error": {
        "code": "PROJECT_DELETE_FAILED", "message": "تعذّر الحذف الآن؛ لم يُحذف المشروع. حاول بعد قليل."}}


# acs_project_delete_prepare lists a project's stored objects in both private
# buckets: plan files by their plain name, the designer's deliverables (audit
# DB-02, 20261129192814_acs_design_files.sql) prefixed with their bucket.
PLAN_SOURCES_BUCKET = "acs-plan-sources"
DESIGN_FILES_BUCKET = "acs-design-files"


PROVIDER_FILE = "provider-file:"


def _stored_objects(names: Any, project_id: str) -> dict[str, list[str]] | None:
    """{bucket: [object names]} of one project, and under PROVIDER_FILE the ids
    of the drawings a design run left at the AI provider; None for a list that
    names anything outside the project."""
    if not isinstance(names, list):
        return None
    buckets: dict[str, list[str]] = {PLAN_SOURCES_BUCKET: [], DESIGN_FILES_BUCKET: [], PROVIDER_FILE: []}
    for entry in names:
        if not isinstance(entry, str):
            return None
        if entry.startswith(PROVIDER_FILE):
            if not re.fullmatch(r"file_[A-Za-z0-9]{8,64}", entry[len(PROVIDER_FILE):]):
                return None
            buckets[PROVIDER_FILE].append(entry[len(PROVIDER_FILE):])
            continue
        bucket, name = PLAN_SOURCES_BUCKET, entry
        if entry.startswith(DESIGN_FILES_BUCKET + ":"):
            bucket, name = DESIGN_FILES_BUCKET, entry[len(DESIGN_FILES_BUCKET) + 1:]
        if not name.startswith(project_id + "/"):
            return None
        buckets[bucket].append(name)
    return buckets


def _delete_project_rows(token: str, project_id: str) -> tuple[int, dict] | None:
    """Delete one project the caller owns; None when done, else the refusal."""
    from acs_openai_design import forget_project_answers

    status, names = _request("POST", "/rest/v1/rpc/acs_project_delete_prepare", payload={"p_project": project_id}, token=token)
    if status >= 400:
        return _delete_refusal(status, names)
    buckets = _stored_objects(names, project_id)
    if buckets is None:
        return _safe_auth_error(502, {})
    if not _delete_provider_files(project_id, buckets.pop(PROVIDER_FILE)):
        return _delete_refusal(503, {"message": "ACS_PROJECT_PROVIDER_FILES_REMAIN"})
    # Each object from its own bucket; the project stays while any is left.
    for bucket, objects in buckets.items():
        for start in range(0, len(objects), 500):
            s_status, _ = _request("DELETE", "/storage/v1/object/" + bucket,
                                   payload={"prefixes": objects[start:start + 500]}, token=token)
            if s_status >= 400:
                return _delete_refusal(503, {"message": "ACS_PROJECT_FILES_REMAIN"})
    status, done = _request("POST", "/rest/v1/rpc/acs_delete_project", payload={"p_project": project_id}, token=token)
    if status >= 400:
        code_status, refusal = _delete_refusal(status, done)
        if refusal["error"]["code"] == "PROJECT_BUSY" and names:
            # A request can start between the two RPCs. The storage API has
            # already processed the file list even though the project survives.
            refusal["files_processed"] = True
            refusal["error"]["message"] = ("هناك عملية جارية الآن. بقي المشروع، وقد حُذفت بعض ملفاته. "
                                           "أعد محاولة حذف المشروع بعد انتهاء العملية.")
        return code_status, refusal
    forget_project_answers(project_id)
    return None


def _delete_provider_files(project_id: str, file_ids: list[str]) -> bool:
    """Delete at the AI provider the drawings a design run of the project left
    there (review 2026-11-30, #3); False while any could not be deleted now. With
    no provider key nothing can delete them: the operator is alerted and the
    files expire on their own (acs_agent_designer.PLAN_FILE_EXPIRES_S)."""
    if not file_ids:
        return True
    import acs_agent_designer as DESIGNER
    try:
        deleted, left = DESIGNER.delete_files(file_ids)
    except DESIGNER.DesignerError as exc:
        _log_provider_files("ACS_ALERT designer_plan_files_undeletable", project_id, 0, len(file_ids), exc.code)
        return exc.code == "DESIGNER_NOT_CONFIGURED"
    _log_provider_files("designer_plan_files_deleted", project_id, len(deleted), len(left), None)
    return not left


def _log_provider_files(event: str, project_id: str, deleted: int, left: int, code: str | None) -> None:
    try:
        import acs_logging
        (acs_logging.LOG.error if event.startswith("ACS_ALERT") else acs_logging.LOG.info)(
            event, project=project_id[:8], deleted=deleted, left=left, error_code=code)
    except Exception:
        pass


def _owned_project_ids(token: str, uid: str) -> list[str] | None:
    status, rows = _request("GET", "/rest/v1/acs_projects?select=id&owner_id=eq." + uid + "&limit=200", token=token)
    if status >= 400 or not isinstance(rows, list) or any(not isinstance(r, dict) or not isinstance(r.get("id"), str) for r in rows):
        return None
    return [r["id"] for r in rows]


# Launch test 2026-12-06 (L3-16): the project list was 47 bare names, six of them the
# same, with no date or state. Each project now comes with the day it last changed and
# the state of its latest version, from the project row itself: its head is the latest
# version and its baseline the approved one (the plan store moves both), so no
# revision is read.
_LIST_FIELDS = PROJECT_FIELDS + ",head_revision_id,baseline_revision_id"
PROJECT_LIST = "/rest/v1/acs_projects?select=" + _LIST_FIELDS + "&order=created_at.desc&limit=200"


def _project_rows(token: str, uid: str) -> tuple[int, Any]:
    """List openable projects in one account-scoped read under the caller's RLS.

    A projects-first scan runs the membership predicate on every account's
    projects. Start instead at acs_project_members_user_idx. The database seeds
    an immutable owner membership in the same transaction as project creation.
    Filter before the limit so viewer-only shares don't displace editable rows.
    """
    if _uuid_text(uid):
        path = ("/rest/v1/acs_project_members?select=user_id,role,project:acs_projects!inner(" + _LIST_FIELDS + ")"
                "&user_id=eq." + uid + "&role=in.(owner,editor)&order=project(created_at).desc&limit=200")
        status, members = _request("GET", path, token=token)
        if status == 200 and isinstance(members, list):
            projects = []
            for member in members:
                row = member.get("project") if isinstance(member, dict) else None
                if (not isinstance(row, dict) or member.get("user_id") != uid
                        or not _uuid_text(row.get("id")) or not _uuid_text(row.get("owner_id"))
                        or member.get("role") != ("owner" if row["owner_id"] == uid else "editor")):
                    return 502, {"error": "AUTH_UPSTREAM_INVALID_RESPONSE"}
                projects.append(row)
            return status, projects
        # Older PostgREST versions or a stale relationship cache can reject
        # embedding or related ordering. Do not retry a throttle or outage.
        if not (status in (300, 400, 404) and isinstance(members, dict)
                and members.get("code") in ("PGRST100", "PGRST118", "PGRST200", "PGRST201", "PGRST205")):
            return (status, members) if status >= 400 else (502, {"error": "AUTH_UPSTREAM_INVALID_RESPONSE"})
    status, rows = _request("GET", PROJECT_LIST, token=token)
    if status < 400 and isinstance(rows, list):
        roles = _shared_roles(token, uid, rows)
        rows = [row for row in rows if not isinstance(row, dict) or _can_open(row, uid, roles)]
    return status, rows


def _listed(row: dict, uid: str = "") -> dict:
    """One project of the list: id, name, created_at, updated_at and ``state`` —
    EMPTY (no version yet), DRAFT (the latest version is not approved) or APPROVED.
    ``shared`` marks a project another account owns and shared with this one to edit
    (its owner alone deletes it). The owner's id stays on the server."""
    head = row.get("head_revision_id")
    state = "EMPTY" if not head else "APPROVED" if head == row.get("baseline_revision_id") else "DRAFT"
    out = {key: row.get(key) for key in ("id", "name", "created_at", "updated_at")}
    out["state"] = state
    if row.get("owner_id") not in (None, uid):
        out["shared"] = True
    return out


def _projects(token: str, body: dict) -> tuple[int, dict]:
    if not token:
        return 401, {"ok": False, "error": {"code": "AUTH_REQUIRED", "message": "يلزم تسجيل الدخول."}}
    status, user = _request("GET", "/auth/v1/user", token=token)
    if status >= 400:
        return _safe_auth_error(status, user)
    if not isinstance(user, dict) or not isinstance(user.get("id"), str):
        return _safe_auth_error(502, {})
    action = body.get("action", "list")
    if action == "list":
        status, rows = _project_rows(token, user["id"])
    elif action == "create":
        name = body.get("name")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 200:
            raise ValueError("project name required")
        status, rows = _request("POST", "/rest/v1/acs_projects", token=token,
                                payload={"owner_id": user["id"], "name": name.strip()}, prefer="return=representation")
        refused = _project_cap_refusal(status, rows)
        if refused:
            return refused
    elif action == "delete":
        project_id = body.get("project_id")
        if not isinstance(project_id, str) or str(uuid.UUID(project_id)) != project_id:
            raise ValueError("invalid project id")
        refused = _delete_project_rows(token, project_id)
        if refused:
            return refused
        status, rows = _project_rows(token, user["id"])
        if status < 400 and isinstance(rows, list) and not any(
                isinstance(r, dict) and r.get("owner_id") in (None, user["id"]) for r in rows):
            # Only after a delete, check ownership directly before creating a
            # replacement. 200 newer shares could hide a perfectly good project.
            if _uuid_text(user["id"]):
                check, owned = _request("GET", "/rest/v1/acs_projects?select=" + _LIST_FIELDS
                                        + _owned_filter(user["id"]) + "&order=created_at.desc&limit=1", token=token)
                if check >= 400:
                    return _safe_auth_error(check, owned)
                if (check != 200 or not isinstance(owned, list) or len(owned) > 1
                        or any(not isinstance(r, dict) or not _uuid_text(r.get("id"))
                               or r.get("owner_id") != user["id"] for r in owned)):
                    return _safe_auth_error(502, {"error": "AUTH_UPSTREAM_INVALID_RESPONSE"})
                if owned:
                    return 200, {"ok": True, "projects": [_listed(r, user["id"]) for r in owned + rows[:199]]}
            # Signing in opens a project: the last one deleted is replaced by an empty one
            # (projects others shared with this account are not its own to open first).
            status, rows = _request("POST", "/rest/v1/acs_projects", token=token,
                                    payload={"owner_id": user["id"], "name": DEFAULT_PROJECT_NAME}, prefer="return=representation")
            refused = _project_cap_refusal(status, rows)
            if refused:
                return refused
    elif action == "rename":
        # Audit UXAD-09: the owner renames a project. The database lets an owner change the
        # name column only (grant update (name), policy acs_projects_update_owner); the filter
        # on owner_id makes a project shared with this account refuse plainly here.
        project_id, name = body.get("project_id"), body.get("name")
        if not isinstance(project_id, str) or str(uuid.UUID(project_id)) != project_id:
            raise ValueError("invalid project id")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 200:
            return 400, {"ok": False, "error": {"code": "PROJECT_NAME_REQUIRED",
                                                "message": "اكتب اسمًا للمشروع لا يزيد على 200 حرف."}}
        status, renamed = _request("PATCH", "/rest/v1/acs_projects?id=eq." + project_id + "&owner_id=eq." + user["id"],
                                   token=token, payload={"name": name.strip()}, prefer="return=representation")
        if status >= 400:
            if status == 401:
                return _safe_project_error(status)
            return (status if status in (403, 429) else 503), {"ok": False, "error": {
                "code": "PROJECT_RENAME_FAILED", "message": "تعذّر تغيير الاسم الآن؛ بقي الاسم كما هو. حاول بعد قليل."}}
        if not isinstance(renamed, list) or len(renamed) != 1:
            return 404, {"ok": False, "error": {"code": "PROJECT_RENAME_NOT_OWNER",
                                                "message": "يغيّر اسمَ المشروع مالكُه فقط."}}
        status, rows = _project_rows(token, user["id"])
    elif action == "export":
        # Audit PDPL-04: a copy of the member's own data (_export_account, _export_project).
        return _export_project(token, user["id"], body) if "project_id" in body else _export_account(token, user)
    elif action == "delete_account":
        if body.get("confirm") != ACCOUNT_DELETE_CONFIRM:
            raise ValueError("account deletion needs its confirmation")
        owned = _owned_project_ids(token, user["id"])
        if owned is None:
            return _delete_refusal(503, {})
        # Review 2026-11-30 (#14): what would still hold the account is known
        # before any project is deleted, never after.
        status, blockers = _request("POST", "/rest/v1/rpc/acs_account_delete_blockers", payload={}, token=token)
        if status >= 400 or not isinstance(blockers, list):
            return _delete_refusal(503 if status < 400 else status, blockers)
        if blockers:
            return _delete_refusal(409, {"message": "ACS_ACCOUNT_HAS_DEPENDENCIES"})
        for deleted, project_id in enumerate(owned):
            refused = _delete_project_rows(token, project_id)
            if refused:
                return _account_partly_deleted(refused, deleted, len(owned)) if deleted else refused
        status, done = _request("POST", "/rest/v1/rpc/acs_delete_my_account", payload={}, token=token)
        if status >= 400:
            code_status, refusal = _delete_refusal(status, done)
            if owned:
                message = ACCOUNT_LEFT_MESSAGE % len(owned)
                if refusal["error"]["code"] == "ACCOUNT_JOB_RUNNING":
                    message = f"حُذفت مشاريعك ({len(owned)}) وبقي الحساب. " + refusal["error"]["message"]
                refusal["error"].update(code="ACCOUNT_DELETE_INCOMPLETE", message=message)
                refusal["projects_deleted"] = len(owned)
            return code_status, refusal
        AUTH.forget_subject(user["id"])
        AUTH.end_local_session(token)
        return 200, {"ok": True, "account_deleted": True, "projects_deleted": len(owned)}
    else:
        raise ValueError("unsupported project action")
    if status >= 400:
        return _safe_auth_error(status, rows)
    if not isinstance(rows, list) or any(not isinstance(r, dict) or not isinstance(r.get("id"), str) for r in rows):
        return _safe_auth_error(502, {})
    if action == "create" and len(rows) != 1:
        return _safe_auth_error(502, {})
    if action in ("list", "delete", "rename"):
        rows = [_listed(row, user["id"]) for row in rows]
    return 200, {"ok": True, "projects": rows}


# ── A copy of the member's own data (audit 2026-12-09, PDPL-04) ─────────────
# «تنزيل نسخة من بياناتي» in the project settings. The page asks first for the account
# (who it is, the projects it owns, the projects others shared with it), then for each
# project it owns, a few versions at a time (the largest saved version is about 250 KB),
# and saves one JSON file. A project another account shared is named with the role
# only: what is in it is its owner's. Uploaded plans, drawings and pictures are listed
# by name and date; the files themselves download from the project.
EXPORT_FORMAT = "acs.data-export/1"
EXPORT_PAGE = 8
EXPORT_UPSTREAM_MAX = 4 * 1024 * 1024
EXPORT_NOT_OWNED = "هذا المشروع ليس من مشاريعك، فلا يدخل في نسخة بياناتك."
_EXPORT_PROJECT = "id,name,owner_id,created_at,updated_at,head_revision_id,baseline_revision_id"
_EXPORT_PARTS = {
    "approvals": "acs_plan_approvals?select=revision_id,approved_at,approval_json&order=approved_at.asc",
    "uploads": "acs_plan_sources?select=name,media_type,byte_size,page,page_count,created_at&order=created_at.asc",
    "jobs": "acs_workspace_jobs?select=id,state,phase,error_code,revision_id,created_at,finished_at&order=created_at.asc",
    "pictures": "acs_photoreal_renders?select=kind,view_name,lighting,state,created_at,finished_at&order=created_at.asc",
}


def _export_read(token: str, path: str, limit: int = _MAX_UPSTREAM) -> list | None:
    status, rows = _request("GET", "/rest/v1/" + path, token=token, limit=limit)
    if status >= 400 or not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        return None
    return rows


def _export_unavailable() -> tuple[int, dict]:
    return 503, {"ok": False, "error": {"code": "EXPORT_UNAVAILABLE",
                 "message": "تعذّر تجهيز نسخة بياناتك الآن. حاول بعد قليل؛ لم يتغير شيء في حسابك."}}


def _export_account(token: str, user: dict) -> tuple[int, dict]:
    uid = _uuid_text(user.get("id"))
    if not uid:
        return _safe_auth_error(502, {})
    owned = _export_read(token, "acs_projects?select=" + _EXPORT_PROJECT + "&owner_id=eq." + uid
                         + "&order=created_at.asc&limit=1000")
    members = _export_read(token, "acs_project_members?select=project_id,role,created_at&user_id=eq." + uid
                           + "&limit=1000")
    if owned is None or members is None:
        return _export_unavailable()
    mine = {r.get("id") for r in owned}
    shared = [m for m in members if _uuid_text(m.get("project_id")) and m.get("project_id") not in mine]
    names = {}
    if shared:
        rows = _export_read(token, "acs_projects?select=id,name&id=in.(" + ",".join(m["project_id"] for m in shared) + ")")
        if rows is None:
            return _export_unavailable()
        names = {r.get("id"): r.get("name") for r in rows}
    account = {key: user.get(key) for key in ("id", "email", "phone", "created_at", "last_sign_in_at", "email_confirmed_at")}
    account["profile"] = user.get("user_metadata") if isinstance(user.get("user_metadata"), dict) else {}
    account["sign_in_methods"] = sorted({i["provider"] for i in user.get("identities") or []
                                         if isinstance(i, dict) and isinstance(i.get("provider"), str)})
    return 200, {"ok": True, "format": EXPORT_FORMAT, "account": account,
                 "projects": [_listed(r, uid) for r in owned],
                 "shared_with_me": [{"id": m["project_id"], "name": names.get(m["project_id"]), "role": m.get("role"),
                                     "since": m.get("created_at")} for m in shared]}


def _export_project(token: str, uid: str, body: dict) -> tuple[int, dict]:
    project_id, offset = body.get("project_id"), body.get("offset", 0)
    if not _uuid_text(project_id) or not _uuid_text(uid):
        raise ValueError("invalid project id")
    if type(offset) is not int or not 0 <= offset <= 100000 or offset % EXPORT_PAGE:
        raise ValueError("invalid export offset")
    rows = _export_read(token, "acs_projects?select=" + _EXPORT_PROJECT + "&id=eq." + project_id + "&owner_id=eq." + uid)
    if rows is None:
        return _export_unavailable()
    if len(rows) != 1:
        return 404, {"ok": False, "error": {"code": "EXPORT_NOT_OWNED", "message": EXPORT_NOT_OWNED}}
    versions = _export_read(token, "acs_plan_revisions?select=revision_id,revision_number,parent_revision_id,created_at,revision_json"
                            "&project_id=eq." + project_id + "&order=revision_number.asc&limit=%d&offset=%d"
                            % (EXPORT_PAGE + 1, offset), limit=EXPORT_UPSTREAM_MAX)
    if versions is None:
        return _export_unavailable()
    project = _listed(rows[0], uid)
    project.update({key: rows[0].get(key) for key in ("head_revision_id", "baseline_revision_id")})
    out = {"ok": True, "project": project, "versions": versions[:EXPORT_PAGE],
           "next_offset": offset + EXPORT_PAGE if len(versions) > EXPORT_PAGE else None}
    if offset == 0:
        for name, path in _EXPORT_PARTS.items():
            part = _export_read(token, path + "&project_id=eq." + project_id + "&limit=1000")
            if part is None:
                return _export_unavailable()
            out[name] = part
        members = _export_read(token, "acs_project_members?select=user_id,role,created_at&project_id=eq." + project_id)
        if members is None:
            return _export_unavailable()
        # Who else may open it, by role: their account ids are their own data.
        out["members"] = [{"role": m.get("role"), "since": m.get("created_at"), "you": m.get("user_id") == uid}
                          for m in members]
    return 200, out


SIGNIN_THROTTLED = "محاولات دخول كثيرة من هذا الجهاز. انتظر دقيقة ثم حاول مجددًا."
SIGNIN_LOCKED = ("محاولات دخول خاطئة كثيرة لهذا البريد. انتظر 15 دقيقة ثم حاول مجددًا، "
                 "أو استعد كلمة المرور من «نسيت كلمة المرور».")


class SigninGuard:
    """Sign-in attempts per visitor and wrong passwords per email (audit SEC-01).

    Nothing slowed password guessing on one account. Here one visitor (the address the
    trusted proxy saw) may try to sign in 10 times a minute; one email may fail 8 times in
    15 minutes from one visitor, and 30 times from all of them (so a stranger cannot lock
    the owner of an email out by failing on purpose from one place). A success clears
    that visitor's failures for the email. Memory is bounded; the oldest entries go first.
    What an attempt spends of the allowance all members share is VisitorShare's.
    """

    def __init__(self, *, per_minute=10, email_failures=8, email_failures_all=30,
                 window=900, max_entries=8192, clock=time.monotonic):
        self.per_minute, self.email_failures = per_minute, email_failures
        self.email_failures_all, self.window = email_failures_all, window
        self.max_entries, self.clock, self.lock = max_entries, clock, threading.Lock()
        self.attempts, self.failures = {}, {}

    @staticmethod
    def email_key(body):
        email = body.get("email") if isinstance(body, dict) else None
        if not isinstance(email, str) or not email.strip():
            return None
        return hashlib.sha256(email.strip().lower().encode("utf-8")).hexdigest()[:32]

    def _count(self, table, key, span, now):
        entry = table.get(key)
        return entry[1] if entry and now - entry[0] < span else 0

    def _bump(self, table, key, span, now):
        entry = table.get(key)
        start, count = (entry if entry and now - entry[0] < span else (now, 0))
        table.pop(key, None)
        table[key] = (start, count + 1)
        while len(table) > self.max_entries:
            table.pop(next(iter(table)))

    def admit(self, visitor, email):
        """None when the attempt may go on, else the refusal to send."""
        with self.lock:
            now = self.clock()
            if email and (self._count(self.failures, (email, visitor), self.window, now) >= self.email_failures
                          or self._count(self.failures, (email, None), self.window, now) >= self.email_failures_all):
                return 429, {"ok": False, "error": {"code": "ACS_SIGNIN_LOCKED", "message": SIGNIN_LOCKED}}
            if self._count(self.attempts, visitor, 60, now) >= self.per_minute:
                return 429, {"ok": False, "error": {"code": "ACS_SIGNIN_THROTTLED", "message": SIGNIN_THROTTLED}}
            self._bump(self.attempts, visitor, 60, now)
            return None

    def outcome(self, visitor, email, status, payload):
        if not email:
            return
        code = (payload.get("error") or {}).get("code") if isinstance(payload, dict) else None
        with self.lock:
            now = self.clock()
            if status < 400:
                self.failures.pop((email, visitor), None)
            elif code == "invalid_credentials":
                self._bump(self.failures, (email, visitor), self.window, now)
                self._bump(self.failures, (email, None), self.window, now)


SIGNIN_GUARD = SigninGuard()


class VisitorShare:
    """One visitor's part of an allowance all members share: ``burst`` requests at once,
    then one every ``every`` seconds. Memory is bounded; the least recent go first."""

    def __init__(self, burst, every, *, max_entries=8192, clock=time.monotonic):
        self.burst, self.every, self.max_entries, self.clock = burst, every, max_entries, clock
        self.left, self.lock = {}, threading.Lock()

    def _store(self, visitor, left, now):
        self.left.pop(visitor, None)
        self.left[visitor] = (left, now)
        while len(self.left) > self.max_entries:
            self.left.pop(next(iter(self.left)))

    def _now(self, visitor):
        now = self.clock()
        left, at = self.left.get(visitor, (self.burst, now))
        return min(self.burst, left + (now - at) / self.every), now

    def take(self, visitor):
        """0 when the request may go on, else the seconds until one may."""
        with self.lock:
            left, now = self._now(visitor)
            if left < 1:
                return (1 - left) * self.every
            self._store(visitor, left - 1, now)
            return 0

    def charge(self, visitor, more):
        """What the answer showed the request to have cost beyond its one."""
        with self.lock:
            left, now = self._now(visitor)
            self._store(visitor, max(left - more, -self.burst), now)


# A member renews about once an hour, so an office or a family behind one address stays far
# below 300 token requests an hour, a sixth of what the service gives all members together.
SHARES = {TOKENS: VisitorShare(15, 12), MAILS: VisitorShare(4, 600)}
# A renewal or a Google return the service does not recognise costs this much more: a real
# page drops its session at the first one, only a made-up token comes again.
UNKNOWN_TOKEN_COST = 3
SHARE_SPENT = {TOKENS: "طلبات دخول كثيرة من شبكتك خلال وقت قصير. أعِد المحاولة بعد %s.",
               MAILS: "طلبات بريد كثيرة من شبكتك. أعِد المحاولة بعد %s، واستخدم أحدث رابط وصلك."}


async def _within_share(scope, function, *args, **kwargs):
    """Run a request that spends a shared allowance, inside this visitor's part of it."""
    path = scope.get("path")
    kind, visitor = _ROUTES[path], ADMISSION.identity(scope)
    wait = SHARES[kind].take(visitor)
    if wait:
        return 429, {"ok": False, "error": {"code": "ACS_AUTH_SHARE_SPENT",
                                            "message": SHARE_SPENT[kind] % RL.wait_text(wait)}}
    status, payload = await ADMISSION.run(scope, function, *args, **kwargs)
    if kind == TOKENS and function is not _signin and status in (400, 401, 403):
        SHARES[kind].charge(visitor, UNKNOWN_TOKEN_COST)
    return status, payload


async def _guarded_signin(scope, body):
    visitor, email = ADMISSION.identity(scope), SIGNIN_GUARD.email_key(body)
    refusal = SIGNIN_GUARD.admit(visitor, email)
    if refusal:
        return refusal
    status, payload = await _within_share(scope, _signin, body)
    SIGNIN_GUARD.outcome(visitor, email, status, payload)
    return status, payload


# FB-28 (D4-10): nothing limited new accounts, and each brings its own free design.
# One network opens at most this many with an email in an hour, and all of them
# together this many in a day (the owner is alerted). The same email tried again is
# the same account. A Google account is not counted here: Google limits those, and
# acs_designer_workspace.address_refusal limits the free designs of either kind.
SIGNUPS_HOUR, SIGNUPS_DAY = 5, 200
SIGNUPS_BY_NETWORK, SIGNUPS_TODAY = RL.NewcomersPerNetwork(3600), RL.NewcomersPerNetwork(86400)
SIGNUP_THROTTLED = ("أُنشئت حسابات كثيرة من شبكتك خلال ساعة. انتظر ساعة ثم حاول مجددًا، "
                    "أو ادخل بحساب Google.")
SIGNUP_CLOSED_TODAY = "بلغت الحسابات الجديدة حدّها لهذا اليوم. حاول غدًا، أو ادخل بحساب Google."


async def _guarded_signup(scope, body, origin):
    email = SigninGuard.email_key(body)
    if not email:
        return await ADMISSION.run(scope, _signup, body, origin=origin)   # refused there: no email
    network, counted = ADMISSION.identity(scope), []
    for counter, key, limit, code, words in (
            (SIGNUPS_BY_NETWORK, network, RL.env_int("ACS_SIGNUPS_PER_NETWORK_HOUR", SIGNUPS_HOUR, minimum=1),
             "ACS_SIGNUP_THROTTLED", SIGNUP_THROTTLED),
            (SIGNUPS_TODAY, "all", RL.env_int("ACS_SIGNUPS_DAY", SIGNUPS_DAY, minimum=1),
             "ACS_SIGNUP_DAY_FULL", SIGNUP_CLOSED_TODAY)):
        answer = counter.take(key, email, limit)
        if answer is None:
            for before, at in counted:
                before.give_back(at, email)
            if counter is SIGNUPS_TODAY:
                try:
                    import acs_logging
                    acs_logging.LOG.warn("ACS_ALERT signup_day_full", error_code=code)
                    acs_logging.alert(code)
                except Exception:   # an alert never breaks the refusal itself
                    pass
            return 429, {"ok": False, "error": {"code": code, "message": words}}
        if answer == "new":
            counted.append((counter, key))
    status = 500
    try:
        status, payload = await ADMISSION.run(scope, _signup, body, origin=origin)
        return status, payload
    finally:
        if status >= 400:           # no account was opened
            for counter, key in counted:
                counter.give_back(key, email)


async def maybe_handle(scope, receive, send) -> bool:
    """Handle one ACS auth route and return True; otherwise return False."""
    if scope.get("type") != "http" or not matches(scope.get("path")):
        return False
    if str(scope.get("method") or "").upper() != "POST":
        await _send(send, 405, {"ok": False, "error": {"code": "METHOD_NOT_ALLOWED", "message": "هذا الإجراء غير متاح هنا. حدّث الصفحة وأعِد المحاولة."}})
        return True
    try:
        body = await _read_json(receive, scope)
        path = scope.get("path")
        token = _bearer(scope)
        origin = _request_origin(scope)
        if path == "/v1/auth/signup":
            status, payload = await _guarded_signup(scope, body, origin)
        elif path == "/v1/auth/signin":
            status, payload = await _guarded_signin(scope, body)
        elif path == "/v1/auth/refresh":
            status, payload = await _within_share(scope, _refresh, body)
        elif path == "/v1/auth/signout":
            status, payload = await ADMISSION.run(scope, _signout, token)
        elif path == "/v1/auth/recover":
            status, payload = await _within_share(scope, _email_action, body, origin=origin)
        elif path == "/v1/auth/resend-confirmation":
            status, payload = await _within_share(scope, _email_action, body, confirmation=True, origin=origin)
        elif path == "/v1/auth/update-password":
            status, payload = await ADMISSION.run(scope, _update_password, token, body)
        elif path == "/v1/auth/projects":
            status, payload = await ADMISSION.run(
                scope, _projects, token, body,
                queue_read=bool(token) and body.get("action", "list") == "list")
        elif path == "/v1/auth/google/start":
            status, payload = await ADMISSION.run(scope, _google_start, body, origin=origin)
        elif path == "/v1/auth/google/exchange":
            status, payload = await _within_share(scope, _google_exchange, body)
        else:
            status, payload = await ADMISSION.run(scope, _bootstrap_project, token, body)
    except E.AcsApiError as exc:
        status, payload = exc.status, exc.envelope(E.new_request_id())
    except ADMISSION.AdmissionRejected as exc:
        # The same gate stands before project actions: a member who is already in is not
        # told that signing in is busy.
        busy = ("طلبات كثيرة الآن. لم يتغير شيء في مشروعك. حاول بعد قليل." if _ROUTES[scope.get("path")] == SESSION
                else "محاولات الدخول مشغولة مؤقتًا. حاول بعد قليل.")
        status, payload = exc.status, {"ok": False, "error": {"code": exc.code, "message": busy}}
    except OverflowError:
        status, payload = 413, {"ok": False, "error": {"code": "INPUT_LIMIT", "message": "الطلب أكبر من الحد المسموح."}}
    except ValueError:
        status, payload = 400, {"ok": False, "error": {"code": "INVALID_AUTH_REQUEST", "message": "بيانات الدخول غير مكتملة أو غير صالحة."}}
    except Exception:
        # Preserve the JSON error contract without reflecting provider/SQL details.
        status, payload = _safe_auth_error(502, {"error": "AUTH_UPSTREAM_UNAVAILABLE"})
    await _send(send, status, payload if isinstance(payload, dict) else {"ok": False})
    return True
