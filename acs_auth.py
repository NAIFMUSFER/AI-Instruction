# -*- coding: utf-8 -*-
"""Fail-closed authentication admission for ACS cost-bearing routes.

Production defaults to OIDC UserInfo verification. Development may run with auth
turned off, but production may not. Test-token mode is accepted only when
``ACS_ENV=test``. Raw bearer tokens are never logged, returned, or stored; the
short cache is keyed only by SHA-256(token) and stores the verified subject.

``ACS_AUTH_PROVIDER=supabase`` is an explicit adapter for Supabase Auth session
access tokens.  It calls the project's ``/auth/v1/user`` endpoint with the
browser-safe publishable key and derives identity from the returned User ``id``.
The publishable key is configuration, never an ACS server secret or user token.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import acs_api_errors as E
import acs_request_admission as ADMISSION

DIRECT_PROTECTED_PATHS = frozenset({
    "/v1/understand",
    "/v1/edit",
    "/v1/understand/image",
    "/v1/understand/pdf",
})
AUTH_ERROR_CODE = "ACS_AUTH_REQUIRED"
AUTH_UNAVAILABLE_CODE = "ACS_AUTH_UNAVAILABLE"
REQUEST_ID_HEADER = b"x-request-id"
_MAX_USERINFO_BYTES = 32768
_CACHE = {}
_SIGNED_OUT = {}  # short-lived digests, scoped to the device token presented at logout
_CACHE_LOCK = threading.Lock()


class AuthRejected(Exception):
    pass


class AuthUnavailable(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _env(name, default=""):
    return str(os.environ.get(name, default) or "").strip()


def auth_mode():
    env = _env("ACS_ENV", "development").lower()
    raw = _env("ACS_AUTH_MODE").lower()
    if not raw:
        raw = "oidc" if env == "production" else "off"
    if raw not in {"off", "oidc", "test"}:
        return "invalid"
    if env == "production" and raw == "off":
        return "invalid"
    if raw == "test" and env != "test":
        return "invalid"
    return raw


def auth_provider():
    """Return the verifier adapter without silently accepting unknown values."""
    raw = _env("ACS_AUTH_PROVIDER", "oidc").lower()
    return raw if raw in {"oidc", "supabase"} else "invalid"


def _timeout_s():
    try:
        value = float(_env("ACS_AUTH_TIMEOUT_S", "5"))
    except ValueError:
        value = 5.0
    return min(15.0, max(1.0, value))


def _cache_ttl_s():
    try:
        value = int(_env("ACS_AUTH_CACHE_TTL_S", "5"))
    except ValueError:
        value = 5
    return min(30, max(0, value))


def _https_url(raw, *, allow_path=True):
    if not raw:
        return None
    try:
        parsed = urllib.parse.urlsplit(raw)
    except Exception:
        return None
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        return None
    if parsed.username or parsed.password or parsed.fragment or parsed.query:
        return None
    if not allow_path and parsed.path not in ("", "/"):
        return None
    return raw.rstrip("/")


def _userinfo_url():
    provider = auth_provider()
    if provider == "supabase":
        base = _https_url(_env("ACS_AUTH_SUPABASE_URL"), allow_path=False)
        return (base + "/auth/v1/user") if base else None
    if provider == "oidc":
        return _https_url(_env("ACS_AUTH_USERINFO_URL"))
    return None


def readiness_missing():
    mode = auth_mode()
    if mode == "invalid":
        return ["ACS_AUTH_MODE"]
    if mode == "oidc":
        provider = auth_provider()
        if provider == "invalid":
            return ["ACS_AUTH_PROVIDER"]
        if provider == "supabase":
            missing = []
            if not _https_url(_env("ACS_AUTH_SUPABASE_URL"), allow_path=False):
                missing.append("ACS_AUTH_SUPABASE_URL")
            if not _env("ACS_AUTH_SUPABASE_PUBLISHABLE_KEY"):
                missing.append("ACS_AUTH_SUPABASE_PUBLISHABLE_KEY")
            return missing
        if not _userinfo_url():
            return ["ACS_AUTH_USERINFO_URL"]
    if mode == "test" and not _env("ACS_AUTH_TEST_TOKEN"):
        return ["ACS_AUTH_TEST_TOKEN"]
    return []


def health_status():
    mode = auth_mode()
    provider = auth_provider() if mode == "oidc" else None
    missing = readiness_missing()
    return {
        "mode": mode,
        "provider": provider,
        "required": mode != "off",
        "configured": not missing,
        "verifier": ("supabase_user" if mode == "oidc" and provider == "supabase" else
                     "oidc_userinfo" if mode == "oidc" and provider == "oidc" else
                     "test_only" if mode == "test" else
                     "disabled" if mode == "off" else "invalid"),
        "protected_routes": len(DIRECT_PROTECTED_PATHS),
        "cache_ttl_s": _cache_ttl_s(),
        "preauth_admission": {"scope": "process", "max_outbound_concurrency": 16,
                              "per_peer_per_minute": 120, "global_per_minute": 1200,
                              "max_retained_peers": 4096},
    }


def _request_id(scope):
    state = scope.setdefault("state", {})
    rid = state.get("request_id")
    if rid:
        return str(rid)[:64]
    headers = dict(scope.get("headers", []))
    rid = headers.get(REQUEST_ID_HEADER, b"").decode("ascii", "ignore").strip()[:64]
    if not rid:
        rid = E.new_request_id()
    state["request_id"] = rid
    return rid


def _error_body(code, message, request_id):
    return json.dumps({
        "ok": False,
        "error": {
            "code": code,
            "message": message,
            "request_id": request_id,
            "retryable": False,
            "upstream": None,
        },
        "contract": E.ERROR_CONTRACT_VERSION,
    }, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


async def _send_error(scope, send, status, code, message):
    rid = _request_id(scope)
    headers = [
        (b"content-type", b"application/json; charset=utf-8"),
        (b"cache-control", b"no-store, private"),
        (b"x-content-type-options", b"nosniff"),
        (b"x-request-id", rid.encode("ascii", "ignore")),
    ]
    if status == 401:
        headers.append((b"www-authenticate", b"Bearer"))
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body",
                "body": _error_body(code, message, rid), "more_body": False})


def end_local_session(token):
    """Forget this device's verification and reject its exact token locally.

    Provider logout still owns session revocation. This bounded guard covers
    late verification replies and does not store or invalidate other devices.
    """
    key = hashlib.sha256(token.encode("utf-8")).digest()
    expires, _ = token_times(token)
    now = time.monotonic()
    ttl = min(3600, max(30, expires - time.time())) if expires else 300
    with _CACHE_LOCK:
        _CACHE.pop(key, None)
        if len(_SIGNED_OUT) >= 1024:
            for old in [k for k, until in _SIGNED_OUT.items() if until <= now]:
                del _SIGNED_OUT[old]
            if len(_SIGNED_OUT) >= 1024:
                _SIGNED_OUT.pop(next(iter(_SIGNED_OUT)))
        _SIGNED_OUT[key] = now + ttl


def signed_out(token):
    key = hashlib.sha256(token.encode("utf-8")).digest()
    with _CACHE_LOCK:
        if _SIGNED_OUT.get(key, 0) > time.monotonic():
            return True
        _SIGNED_OUT.pop(key, None)
        return False


def forget_subject(subject):
    """After account changes, require fresh verification on every device."""
    with _CACHE_LOCK:
        for key in [k for k, (_, actor) in _CACHE.items() if actor == subject]:
            del _CACHE[key]


def _cached_subject(token):
    ttl = _cache_ttl_s()
    if ttl <= 0:
        return None
    key = hashlib.sha256(token.encode("utf-8")).digest()
    now = time.monotonic()
    with _CACHE_LOCK:
        item = _CACHE.get(key)
        if item and item[0] > now:
            return item[1]
        if item:
            _CACHE.pop(key, None)
    return None


def _cache_subject(token, subject):
    ttl = _cache_ttl_s()
    expires, _ = token_times(token)
    if expires:
        ttl = min(ttl, expires - time.time())
    key = hashlib.sha256(token.encode("utf-8")).digest()
    now = time.monotonic()
    with _CACHE_LOCK:
        # A successful logout while the provider was answering wins, even
        # when verification caching is disabled.
        if _SIGNED_OUT.get(key, 0) > now:
            raise AuthRejected()
        if ttl <= 0:
            return
        if len(_CACHE) >= 1024:
            expired = [k for k, v in _CACHE.items() if v[0] <= now]
            for k in expired[:512]:
                _CACHE.pop(k, None)
            if len(_CACHE) >= 1024:
                _CACHE.pop(next(iter(_CACHE)))
        _CACHE[key] = (now + ttl, subject)


def _verify_test_token(token):
    expected = _env("ACS_AUTH_TEST_TOKEN")
    if not expected:
        raise AuthUnavailable()
    if not hmac.compare_digest(token, expected):
        raise AuthRejected()
    return "ci-authenticated-user"


def _verify_oidc_userinfo(token):
    provider = auth_provider()
    url = _userinfo_url()
    if provider == "invalid" or not url:
        raise AuthUnavailable()
    headers = {
        "Authorization": "Bearer " + token,
        "Accept": "application/json",
        "User-Agent": "acs-auth/1.1",
    }
    subject_field = "sub"
    if provider == "supabase":
        publishable = _env("ACS_AUTH_SUPABASE_PUBLISHABLE_KEY")
        if not publishable:
            raise AuthUnavailable()
        headers["apikey"] = publishable
        subject_field = "id"
    req = urllib.request.Request(url, headers=headers, method="GET")
    opener = urllib.request.build_opener(_NoRedirect())
    try:
        with opener.open(req, timeout=_timeout_s()) as response:
            status = int(getattr(response, "status", 0) or 0)
            if status != 200:
                if status in (401, 403):
                    raise AuthRejected()
                raise AuthUnavailable()
            raw = response.read(_MAX_USERINFO_BYTES + 1)
    except urllib.error.HTTPError as exc:
        if int(getattr(exc, "code", 0) or 0) in (401, 403):
            raise AuthRejected() from None
        raise AuthUnavailable() from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise AuthUnavailable() from None
    if len(raw) > _MAX_USERINFO_BYTES:
        raise AuthUnavailable()
    try:
        payload = json.loads(raw.decode("utf-8"))
    except Exception:
        raise AuthUnavailable() from None
    subject = payload.get(subject_field) if isinstance(payload, dict) else None
    if not isinstance(subject, str) or not subject.strip() or len(subject) > 256:
        raise AuthRejected()
    return subject.strip()


async def _verify(token, mode, scope=None):
    if signed_out(token):
        raise AuthRejected()
    # Never reuse ordinary workspace verification for the owner's panel.
    if not (scope or {}).get("path", "").startswith("/admin/"):
        cached = _cached_subject(token)
        if cached:
            return cached
    if mode == "test":
        subject = _verify_test_token(token)
    elif mode == "oidc":
        try:
            subject = await ADMISSION.run(scope or {}, _verify_oidc_userinfo, token)
        except AuthRejected:
            with _CACHE_LOCK:
                _CACHE.pop(hashlib.sha256(token.encode("utf-8")).digest(), None)
            raise
    else:
        raise AuthUnavailable()
    _cache_subject(token, subject)
    return subject


def token_times(token):
    """(exp, iat) of a JWT access token, in Unix seconds, read without checking
    its signature; (None, None) when the token carries no such claims.

    Only for a token ``authorize_asgi`` has already verified: it says when the
    token ends, never who it belongs to. A workspace job runs with the member's
    own token (the server holds no service key), so a job must not start with a
    token that ends before the job can (live 2026-12-02)."""
    import base64
    parts = token.split(".") if isinstance(token, str) and len(token) <= 8192 else []
    if len(parts) != 3:
        return None, None
    try:
        raw = base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4))
        claims = json.loads(raw.decode("utf-8"))
    except Exception:
        return None, None
    if not isinstance(claims, dict):
        return None, None
    def seconds(value):
        return int(value) if type(value) in (int, float) and 0 < value < 1e11 else None
    return seconds(claims.get("exp")), seconds(claims.get("iat"))


def bearer_times(scope):
    """token_times of the request's one bearer token (see token_times)."""
    from acs_auth_gateway import _bearer
    return token_times(_bearer(scope))


async def authorize_asgi(scope, send):
    """Authorize one protected ASGI request before any request-body read.

    Returns ``True`` only when downstream work may continue. On rejection it emits
    the complete JSON response itself and returns ``False``.
    """
    mode = auth_mode()
    if mode == "off":
        return True
    if mode == "invalid" or readiness_missing():
        await _send_error(scope, send, 503, AUTH_UNAVAILABLE_CODE,
                          "خدمة التحقق من الهوية غير جاهزة حالياً.")
        return False

    # Reject ambiguous duplicate/case-variant bearer headers before verification.
    from acs_auth_gateway import _bearer
    token = _bearer(scope)
    if not token:
        await _send_error(scope, send, 401, AUTH_ERROR_CODE,
                          "يلزم تسجيل الدخول لاستخدام هذه العملية.")
        return False
    try:
        subject = await _verify(token, mode, scope)
    except ADMISSION.AdmissionRejected as exc:
        await _send_error(scope, send, exc.status, exc.code,
                          "محاولات التحقق مشغولة مؤقتًا. حاول بعد قليل.")
        return False
    except AuthRejected:
        await _send_error(scope, send, 401, AUTH_ERROR_CODE,
                          "يلزم تسجيل الدخول لاستخدام هذه العملية.")
        return False
    except AuthUnavailable:
        await _send_error(scope, send, 503, AUTH_UNAVAILABLE_CODE,
                          "خدمة التحقق من الهوية غير جاهزة حالياً.")
        return False

    scope.setdefault("state", {})["authenticated_user_id"] = subject
    return True
