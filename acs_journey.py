"""First-party journey events (review finding 22): POST /v1/events.

Where people leave the way from a brief to a saved design, in our own database
and no third party's. Six fixed steps (public/app/core/journey.mjs sends them):

  visited         the page stayed in view for three seconds, once a page load
  brief_started   the first character typed or file attached in the brief
  preview_shown   the first plan/3D of the visitor's own design, or the
                  workspace's first drawing, on a page load
  plan_drawn      a generation ended with a plan; kind quick | designer
  saved           a design or version saved, or a version approved;
                  kind save | approve
  failed          a generation, save or upload failed; code = the failure code
                  the page already had (A-Z, 0-9, _), never its message

Each carries surface visitor | workspace. The body is
``{"anon_id": <uuid>, "events": [{"event", "surface", "kind"?, "code"?, "project"?}]}``;
anything else in it is ignored. A workspace step without an account this server
verified is dropped (FB-03), and a browser driven by automation
(navigator.webdriver) sends nothing. The anonymous id is the browser's own random
id. The account is the one acs_auth verifies from the session token the request
already carries (the Authorization header), never a value of the body; a
project id is kept only with that account (the database keeps it only for a
member). No IP address, user agent or referrer is read for storage: the client
address is used only by the admission gate, in memory, as for sign-in.

The answer is always 204, so a page can never show an error from here: a body
over 8 KB, malformed, from an origin that is not the site's, over the rate, or
one the database refuses, is dropped. (A declared body over the server's 16 MB
cap is answered 413 by acs_ingress.BodyCap before any route, as for every
route.) At most 20 events a request; an unknown step is left out, not an error.
The gate is acs_request_admission's (the real client address, the trusted
proxy's right-most X-Forwarded-For hop) with a budget of its own, so these
requests never spend the sign-in budget. No paid call, no generation queue.

The write: the server holds no service key (acs_admin), so it calls
public.acs_journey_record with the publishable key and its own write key
(ACS_JOURNEY_WRITE_KEY, 32-256 characters); the database stores rows only when
the key's SHA-256 matches its one row of acs_private.acs_journey_writer
(supabase/migrations/20261208120000_acs_journey_events.sql, and
20261223190000_acs_visit_measure.sql for "visited"). A failed write is
logged once, at warning level, when the state changes, with its code and never
the payload; the owner's admin page shows the state (status()).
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

import acs_ingress as INGRESS
import acs_request_admission as ADMISSION

EVENTS = ("visited", "brief_started", "preview_shown", "plan_drawn", "saved", "failed")
SURFACES = ("visitor", "workspace")
KINDS = {"plan_drawn": ("quick", "designer"), "saved": ("save", "approve")}
MAX_BODY = 8 * 1024
MAX_EVENTS = 20
KEY_ENV = "ACS_JOURNEY_WRITE_KEY"
RECORD_RPC = "acs_journey_record"
MIGRATION = "supabase/migrations/20261208120000_acs_journey_events.sql"
UNKNOWN_CODE = "UNKNOWN"
WRITE_TIMEOUT_S = 4.0
CLEANUP_INTERVAL_S = 3600
CLEANUP_BATCH = 64         # SQL acs_journey_record calls acs_journey_expire(64)
CLEANUP_MAX_BATCHES = 16  # cap each run at 1,024 removals per server
_CODE = re.compile(r"^[A-Z][A-Z0-9_]{1,63}$")

# Same gate, same client identity as sign-in, its own budget: a page sends at
# most one batch every two seconds.
GATE = ADMISSION.AdmissionGate(concurrency=4, per_minute=60, global_per_minute=1200)


def _uuid(value):
    if not isinstance(value, str) or len(value) != 36:
        return None
    try:
        parsed = uuid.UUID(value)
    except (ValueError, AttributeError, TypeError):
        return None
    return str(parsed) if str(parsed) == value.lower() else None


def clean_event(item):
    """One event as stored, or None when it is not one of the fixed steps."""
    if not isinstance(item, dict):
        return None
    event, surface = item.get("event"), item.get("surface")
    if event not in EVENTS or surface not in SURFACES:
        return None
    out = {"event": event, "surface": surface}
    if event in KINDS:
        if item.get("kind") not in KINDS[event]:
            return None
        out["kind"] = item["kind"]
    if event == "failed":
        code = item.get("code")
        out["code"] = code if isinstance(code, str) and _CODE.match(code) else UNKNOWN_CODE
    project = _uuid(item.get("project"))
    if project:
        out["project"] = project
    return out


def parse(raw):
    """(anon_id, events) of a body; (None, []) when it is not one."""
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError, RecursionError):
        return None, []
    if not isinstance(doc, dict):
        return None, []
    anon = _uuid(doc.get("anon_id"))
    items = doc.get("events")
    if anon is None or not isinstance(items, list):
        return None, []
    events = [e for e in (clean_event(item) for item in items[:MAX_EVENTS]) if e]
    return anon, events


def origin_allowed(scope, allowed):
    """No Origin header (a tool, not a page) or the site's own origin."""
    origins = [v for k, v in scope.get("headers") or [] if k.lower() == b"origin"]
    if not origins:
        return True
    if len(origins) > 1:
        return False
    allowed = list(allowed or ())
    return "*" in allowed or origins[0].decode("latin-1").rstrip("/") in [a.rstrip("/") for a in allowed]


async def _discard(message):
    """authorize_asgi answers a refusal itself; this route answers 204 instead."""
    return None


def _has_bearer(scope):
    return any(k.lower() == b"authorization" for k, _ in scope.get("headers") or [])


async def account_of(scope):
    """The account verified from the request's own bearer token, else None."""
    if not _has_bearer(scope):
        return None
    try:
        import acs_auth as AUTH
        if not await AUTH.authorize_asgi(scope, _discard):
            return None
    except Exception:
        return None
    return _uuid(str((scope.get("state") or {}).get("authenticated_user_id") or "").lower())


# ── the write ────────────────────────────────────────────────────────────────
class WriteError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def write_key():
    key = str(os.environ.get(KEY_ENV, "") or "").strip()
    return key if 32 <= len(key) <= 256 else None


def key_sha256():
    """The SHA-256 the database row holds for the configured key (never the key)."""
    key = write_key()
    return hashlib.sha256(key.encode("utf-8")).hexdigest() if key else None


def _store_target():
    base = str(os.environ.get("ACS_AUTH_SUPABASE_URL", "") or "").strip().rstrip("/")
    publishable = str(os.environ.get("ACS_AUTH_SUPABASE_PUBLISHABLE_KEY", "") or "").strip()
    parsed = urllib.parse.urlsplit(base) if base else None
    if not parsed or parsed.scheme != "https" or not parsed.hostname or parsed.path not in ("", "/") \
            or parsed.query or parsed.fragment or parsed.username or not publishable:
        return None, None
    return base, publishable


def configured():
    return write_key() is not None and _store_target()[0] is not None


def supabase_writer(anon, account, events):
    """Calls public.acs_journey_record; the number of rows stored."""
    return _record(anon, account, events)["stored"]


def _record(anon, account, events):
    key = write_key()
    base, publishable = _store_target()
    if key is None or base is None:
        raise WriteError("JOURNEY_OFF")
    body = json.dumps({"p_key": key, "p_anon": anon, "p_account": account, "p_events": events},
                      ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    request = urllib.request.Request(base + "/rest/v1/rpc/" + RECORD_RPC, data=body, method="POST", headers={
        "apikey": publishable, "Accept": "application/json", "Content-Type": "application/json",
        "User-Agent": "acs-journey/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=WRITE_TIMEOUT_S) as response:
            status, raw = int(response.status), response.read(4096)
    except urllib.error.HTTPError as exc:
        status, raw = int(exc.code), exc.read(4096)
    except (urllib.error.URLError, TimeoutError, OSError):
        raise WriteError("JOURNEY_UNAVAILABLE") from None
    try:
        doc = json.loads(raw.decode("utf-8")) if raw else None
    except (ValueError, UnicodeDecodeError):
        doc = None
    if 200 <= status < 300 and isinstance(doc, dict) and type(doc.get("stored")) is int:
        return doc
    marker = doc.get("message") if isinstance(doc, dict) else None
    code = doc.get("code") if isinstance(doc, dict) else None
    if status == 404 or code == "PGRST202":
        raise WriteError("JOURNEY_MISSING")
    if marker == "ACS_JOURNEY_REFUSED":
        raise WriteError("JOURNEY_REFUSED")
    raise WriteError("JOURNEY_UNAVAILABLE")


# ── what this process saw (the admin page) ──────────────────────────────────
_LOCK = threading.Lock()
_STATUS = {"state": "idle", "since": None, "stored": 0, "dropped": 0, "unsigned": 0}


_CLEANUP = {"state": "idle", "attempted": None, "expired": 0}


def cleanup_status():
    with _LOCK:
        out = dict(_CLEANUP)
    stamp = out.pop("attempted")
    out["minutes"] = None if stamp is None else int(max(0, time.monotonic() - stamp) // 60)
    return out


async def cleanup_once():
    """Expire old steps without a visit or a fabricated user. No service key.

    The existing RPC verifies the same writer key before each bounded batch,
    skips locked rows, then returns without inserting when p_anon is null.
    Never count maintenance as a real visit or a successful event write.
    """
    removed = 0
    state = "off"
    try:
        if configured():
            for _ in range(CLEANUP_MAX_BATCHES):
                doc = await asyncio.to_thread(_record, None, None, [])
                expired = doc.get("expired")
                if doc["stored"] != 0 or type(expired) is not int or not 0 <= expired <= CLEANUP_BATCH:
                    raise WriteError("JOURNEY_UNAVAILABLE")
                removed += expired
                if expired < CLEANUP_BATCH:
                    state = "ok"
                    break
            else:
                state = "limit"
    except Exception:
        # A bad response or outage must not stop the next cycle. Never log
        # provider errors, keys, request bodies or identifiers.
        state = "error"
    with _LOCK:
        previous = _CLEANUP["state"]
        _CLEANUP.update(state=state, expired=removed, attempted=time.monotonic())
    if state != previous and state in ("error", "off", "limit"):
        import acs_logging as LOGGING
        LOGGING.LOG.warn("journey_cleanup_" + state)


async def cleanup_loop():
    """One cycle at startup and then hourly, independent of client traffic."""
    while True:
        await cleanup_once()
        await asyncio.sleep(CLEANUP_INTERVAL_S)


def _note_unsigned(count):
    """Workspace steps dropped for want of a verified account (FB-03): counted in
    "dropped", so the page's "not saved" figure is whole, and apart in "unsigned";
    the writer's state is not touched (nothing was written)."""
    with _LOCK:
        _STATUS["dropped"] += count
        _STATUS["unsigned"] += count


def _note(state, *, stored=0, dropped=0, clock=time.time):
    with _LOCK:
        before = _STATUS["state"]
        if state != before:
            _STATUS["state"], _STATUS["since"] = state, clock()
        _STATUS["stored"] += stored
        _STATUS["dropped"] += dropped
    if state != before and state not in ("idle", "active"):
        import acs_logging as LOGGING
        LOGGING.LOG.warn("journey_write_failed", error_code=state)       # never the payload
    elif state == "active" and before not in ("idle", "active"):
        import acs_logging as LOGGING
        LOGGING.LOG.info("journey_write_recovered")


def status():
    with _LOCK:
        out = dict(_STATUS)
    since = out.pop("since")
    out["minutes"] = None if since is None else int(max(0, time.time() - since) // 60)
    return out


def reset_status():
    with _LOCK:
        _STATUS.update(state="idle", since=None, stored=0, dropped=0, unsigned=0)
        _CLEANUP.update(state="idle", attempted=None, expired=0)


async def handle(scope, receive, *, allowed_origins=(), writer=None):
    """Records what it can of one request and never raises: the route answers 204."""
    try:
        release = GATE.acquire(scope)
    except ADMISSION.AdmissionRejected:
        return
    handed = False
    try:
        if not origin_allowed(scope, allowed_origins):
            return
        try:
            raw = await INGRESS.bounded_body(scope, receive, MAX_BODY, deadline_seconds=10)
        except Exception:                          # too large, malformed, too slow
            return
        anon, events = parse(raw or b"")
        if anon is None or not events:
            return
        account = await account_of(scope)
        if account is None:
            # FB-03: a workspace step comes from a signed-in page; without an
            # account this server verified, it is no one's journey (a bot, a
            # script, an expired session) and is not stored.
            kept = [item for item in events if item["surface"] != "workspace"]
            if len(kept) < len(events):
                _note_unsigned(len(events) - len(kept))
            events = kept
            if not events:
                return
            for item in events:
                item.pop("project", None)
        if writer is None:
            if not configured():
                _note("JOURNEY_OFF", dropped=len(events))
                return
            writer = supabase_writer

        def work():
            try:
                stored = writer(anon, account, events)
            except WriteError as exc:
                return exc.code, 0
            except Exception:
                return "JOURNEY_UNAVAILABLE", 0
            finally:
                release()
            return "active", stored if isinstance(stored, int) else 0
        handed = True
        # The slot is freed by the write itself, even if this request is cancelled.
        state, stored = await asyncio.shield(asyncio.to_thread(work))
        _note(state, stored=stored, dropped=0 if state == "active" else len(events))
    except Exception:
        return
    finally:
        if not handed:
            release()
