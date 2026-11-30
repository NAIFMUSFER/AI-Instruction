"""AI photoreal stills of a project's 3D view, made by fal.ai (owner 2026-11-30).

The owner places the camera in the project's 3D viewer (the approved model or
the designer's model) and presses «صورة واقعية بالذكاء الاصطناعي» with a time
of day. The page draws that frame once (PNG, long side at most 1536 px) and
posts it to /v1/projects/<id>/workspace/photoreal. The server:

  1. refuses before anything is written or paid when the service is not
     configured (FAL_KEY), the capture is not a PNG within 4 MB and 1536 px,
     the account made its 5 renders of the last 24 hours, the renders of all
     accounts would pass USD 10 in 24 hours, or the project has one running;
  2. records the render (acs_photoreal_renders, RUNNING) and stores the capture
     in the project's private bucket as <project>/<render>/capture;
  3. sends fal's queue a 15-minute signed URL of that capture with a fixed
     prompt (keep the building and the camera, make the materials, light, sky,
     planting and reflections real) and records fal's request id;
  4. follows the request: a background thread for up to 10 minutes, and every
     poll of the page (action «status»). Once fal completes, the image is
     fetched from fal's CDN, stored as <project>/<render>/render, and the
     render SUCCEEDED. Nothing waits on fal inside a request for more than one
     bounded call.

A render is a presentation image of the view («صورة تخيلية للعرض — المرجع هو
المخططات والمجسّم»). It is listed with the project's files under «صور تخيلية»,
is never one of the engineering deliverables (PDF, DXF, IFC, glTF are derived
from the approved revision alone) and never feeds back into the model.

Limits (owner 2026-11-30): 5 renders per account per 24 hours, a failed render
not counted; the accounts named in ACS_DESIGNER_USER_IDS (the owner, QA) are
exempt exactly as from the designer's free tier: no per-account limit, not held
to the day's cap, and not counted in it. The cap is USD 10 of recorded renders
x unit price in 24 hours. The counts come from the database
(acs_photoreal_usage) and from this process's own record of what it sent,
whichever is larger: a member's own token can write the rows, so the counts
cannot be lowered by rewriting them (one process: ACS_SINGLE_INSTANCE).

fal's refusals become fixed codes with plain Arabic messages; the provider's
text never reaches the owner. A bad key, exhausted credit, a busy service and
timeouts are operator alerts (acs_logging.alert, the designer's mechanism),
and after a key or credit refusal no render is sent for 10 minutes.
Schema: supabase/migrations/20261130180000_acs_photoreal_renders.sql.
"""
from __future__ import annotations

import base64
import binascii
import json
import os
import re
import struct
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone

from acs_plan_review import PlanError

# ── the model: its id and its price per image, switched together here ───────
# Verified 2026-11-30 on fal's own pages (fal.ai/models/fal-ai/nano-banana-2/edit
# and its API reference): «Your request will cost $0.08 per image» at 1K (2K is
# 1.5x, 4K 2x, 0.5K 0.75x; web search adds $0.015 and is off here). Input:
# prompt, image_urls (required), num_images 1-4, resolution 0.5K|1K|2K|4K,
# aspect_ratio auto|21:9|16:9|3:2|4:3|5:4|1:1|4:5|3:4|2:3|9:16|..., output_format
# jpeg|png|webp, sync_mode, safety_tolerance, limit_generations,
# enable_web_search. Output: {"images": [{"url", "content_type", ...}], ...}.
# The considered fallback is FLUX.1 Kontext Pro ("fal-ai/flux-pro/kontext",
# about $0.04 an image); it takes one "image_url", so request_body() changes too.
MODEL = {"id": "fal-ai/nano-banana-2/edit", "unit_price_usd": 0.08}

QUEUE = "https://queue.fal.run"
TABLE = "/rest/v1/acs_photoreal_renders"
# The project's private files bucket (acs_designer_workspace, audit DB-02): its
# policies, its project deletion and its <project>/<id>/<part> names serve
# renders as they serve the designer's deliverables.
BUCKET = "acs-design-files"
PER_ACCOUNT_DAILY = 5
DAILY_CAP_USD = 10.0
CAPTURE_MAX_BYTES = 4 * 1024 * 1024
CAPTURE_MAX_SIDE = 1536
CAPTURE_MIN_SIDE = 64
MAX_BODY = 6 * 1024 * 1024          # the capture in base64 (4 MB -> 5.4 MB) and the rest
RESULT_MAX_BYTES = 16 * 1024 * 1024
STATUS_MAX_BYTES = 256 * 1024
SIGNED_URL_TTL_S = 900               # fal reads the capture when the request leaves its queue
CDN_KEEP_S = 86400                   # fal's copy of the result: we keep our own within minutes
SUBMIT_TIMEOUT_S = 20.0
STATUS_TIMEOUT_S = 10.0
RESULT_TIMEOUT_S = 20.0
DOWNLOAD_TIMEOUT_S = 30.0
RUN_LIMIT_S = 600                    # a render not done in 10 minutes is closed
START_GRACE_S = 120                  # a render whose request id never reached the row
STALE_S = 900                        # acs_photoreal_release_stale's own threshold
POLL_EVERY_S = 2.0                   # one status read per render per 2 s, whoever polls
FOLLOW_EVERY_S = 3.0
PAUSE_S = 600                        # after a key or credit refusal
LIGHTING = ("day", "sunset", "night")
VIEW_SOURCES = ("approved", "designer")
REQUEST_ID = re.compile(r"^[A-Za-z0-9-]{8,80}$")
REVISION_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,160}$")
FIELDS = ("id,project_id,revision_id,created_by,model,unit_price_usd,lighting,view_source,state,fal_request_id,"
          "capture_path,result_path,error_code,created_at,submitted_at,finished_at")

_PAUSED_MESSAGE = "خدمة الصور الواقعية متوقفة مؤقتًا لسبب تشغيلي من جهتنا، وقد أُبلغ فريق ACS. حاول لاحقًا."
_ERRORS = {
    "PHOTOREAL_NOT_CONFIGURED": "الخدمة غير مفعّلة بعد.",
    "PHOTOREAL_INVALID": "طلب الصورة الواقعية غير صالح. أعد فتح المجسّم ثم حاول مرة أخرى.",
    "PHOTOREAL_CAPTURE_INVALID": "تعذّر قراءة لقطة العرض. أعد فتح المجسّم ثم حاول مرة أخرى.",
    "PHOTOREAL_CAPTURE_TOO_LARGE": "لقطة العرض أكبر من الحد المسموح (٤ ميغابايت). صغّر نافذة العرض ثم حاول مرة أخرى.",
    "PHOTOREAL_IN_PROGRESS": "توجد صورة واقعية قيد الإعداد لهذا المشروع. انتظر حتى تكتمل ثم اطلب غيرها.",
    "PHOTOREAL_ACCOUNT_DAILY_LIMIT": "لكل حساب ٥ صور واقعية يوميًا. يمكنك طلب صورة جديدة بعد ٢٤ ساعة من أقدم صورك اليوم.",
    "PHOTOREAL_DAILY_CAP_REACHED": "اكتملت الصور الواقعية المتاحة اليوم في المنصة. حاول غدًا؛ مجسّمك ومخططاتك كما هي.",
    "PHOTOREAL_PAUSED": _PAUSED_MESSAGE,
    "PHOTOREAL_PROVIDER_KEY": _PAUSED_MESSAGE,
    "PHOTOREAL_PROVIDER_CREDIT": _PAUSED_MESSAGE,
    "PHOTOREAL_PROVIDER_BUSY": "خدمة الصور الواقعية مزدحمة الآن. حاول بعد دقائق؛ لم تُحسب من صورك اليوم.",
    "PHOTOREAL_TIMEOUT": "استغرقت الصورة وقتًا أطول من المسموح فتوقفنا عن انتظارها. لم تُحسب من صورك اليوم؛ حاول مرة أخرى.",
    "PHOTOREAL_REFUSED": "رفضت خدمة الصور هذه اللقطة. جرّب زاوية عرض أخرى؛ لم تُحسب من صورك اليوم.",
    "PHOTOREAL_UPSTREAM_REJECTED": "تعذّر إعداد الصورة الواقعية لسبب من جهتنا، وقد أُبلغ فريق ACS. لم تُحسب من صورك اليوم.",
    "PHOTOREAL_FAILED": "تعذّر إعداد الصورة الواقعية. لم تُحسب من صورك اليوم؛ حاول مرة أخرى.",
    "PHOTOREAL_STORE_UNAVAILABLE": "تعذّر حفظ لقطة العرض الآن، فلم تُرسل. لم تُحسب من صورك اليوم؛ حاول بعد قليل.",
    "PHOTOREAL_NOT_FOUND": "الصورة غير متاحة في هذا المشروع.",
}
# Refusals only the operator can fix: no render is sent for PAUSE_S after one.
OPERATOR_CODES = frozenset({"PHOTOREAL_PROVIDER_KEY", "PHOTOREAL_PROVIDER_CREDIT"})
# Raised as ACS_ALERT and listed on /health (the uptime workflow opens an issue).
ALERT_CODES = OPERATOR_CODES | {"PHOTOREAL_PROVIDER_BUSY", "PHOTOREAL_TIMEOUT", "PHOTOREAL_UPSTREAM_REJECTED"}
CREDIT_WORDS = ("balance", "credit", "locked", "billing", "payment", "insufficient", "exhausted")


def message(code):
    return _ERRORS.get(code) or _ERRORS["PHOTOREAL_FAILED"]


def refusal(code):
    return PlanError(code, message(code))


# ── configuration ───────────────────────────────────────────────────────────
def _key():
    """The fal key, or None. Never logged, returned or sent anywhere but fal."""
    value = os.environ.get("FAL_KEY", "").strip()
    return value if value and not any(c.isspace() for c in value) and len(value) <= 512 else None


def configured():
    return _key() is not None


def fal_key():
    key = _key()
    if key is None:
        raise refusal("PHOTOREAL_NOT_CONFIGURED")
    return key


def _number(name, default, cast):
    try:
        return max(0, cast(os.environ.get(name, default)))
    except (TypeError, ValueError):
        return default


def per_account_daily():
    return _number("ACS_PHOTOREAL_PER_ACCOUNT_DAILY", PER_ACCOUNT_DAILY, int)


def daily_cap_usd():
    return _number("ACS_PHOTOREAL_DAILY_CAP_USD", DAILY_CAP_USD, float)


def _uuid_text(value):
    try:
        return isinstance(value, str) and str(uuid.UUID(value)) == value
    except ValueError:
        return False


def exempt(actor_id):
    """The designer's exemption list (ACS_DESIGNER_USER_IDS): the owner and QA."""
    import acs_designer_workspace as DESIGNER
    return DESIGNER.unlimited(actor_id)


def excluded_accounts():
    """The exempt accounts, whose renders the shared cap does not count."""
    import acs_designer_workspace as DESIGNER
    return sorted(v for v in DESIGNER._listed() if _uuid_text(v))


# ── the capture and the request to fal ──────────────────────────────────────
def png_size(raw):
    """(width, height) of a PNG, or None."""
    if len(raw) < 24 or raw[:8] != b"\x89PNG\r\n\x1a\n" or raw[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", raw[16:24])


def capture(value):
    """The posted capture: (PNG bytes, (width, height)), checked here whatever
    the page did (4 MB, 1536 px on the long side)."""
    if not isinstance(value, str) or not value:
        raise refusal("PHOTOREAL_CAPTURE_INVALID")
    if len(value) > (CAPTURE_MAX_BYTES * 4) // 3 + 8:
        raise refusal("PHOTOREAL_CAPTURE_TOO_LARGE")
    try:
        raw = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        raise refusal("PHOTOREAL_CAPTURE_INVALID") from None
    if len(raw) > CAPTURE_MAX_BYTES:
        raise refusal("PHOTOREAL_CAPTURE_TOO_LARGE")
    size = png_size(raw)
    if size is None or min(size) < CAPTURE_MIN_SIDE or max(size) > CAPTURE_MAX_SIDE:
        raise refusal("PHOTOREAL_CAPTURE_INVALID")
    return raw, size


ASPECT_RATIOS = {"21:9": 21 / 9, "16:9": 16 / 9, "3:2": 3 / 2, "4:3": 4 / 3, "5:4": 5 / 4, "1:1": 1.0,
                 "4:5": 4 / 5, "3:4": 3 / 4, "2:3": 2 / 3, "9:16": 9 / 16}


def aspect_ratio(width, height):
    """The model's ratio nearest the capture when it is within 4 %, so the
    framing is kept; else «auto», which follows the input image."""
    ratio = width / float(height)
    name, value = min(ASPECT_RATIOS.items(), key=lambda item: abs(item[1] - ratio))
    return name if abs(value - ratio) / ratio <= 0.04 else "auto"


TIME_OF_DAY = {
    "day": "bright midday daylight under a clear blue sky, with crisp natural sun shadows",
    "sunset": "golden-hour sunset, a warm low sun, long soft shadows and a glowing orange and pink sky",
    "night": "night, a deep blue night sky, warm architectural lighting on the facades and light glowing "
             "from the windows",
}


def prompt(lighting):
    return ("Turn this 3D view into a photorealistic architectural render of exactly this building: an exterior "
            "render, or an interior render if the view is inside the building. Keep the camera position, angle, "
            "lens and framing exactly as in this image. Keep the massing and proportions, the number and position "
            "of the floors, windows, doors and stairs, the pool and every site element exactly as shown; do not "
            "add, remove, move or resize anything. Only make the materials, lighting, sky, vegetation and "
            "reflections realistic: real stone, plaster, concrete, glass and metal finishes of contemporary "
            "architecture in Saudi Arabia and the Gulf, and regional planting such as date palms only where "
            "planting is already shown. Time of day: " + TIME_OF_DAY[lighting] + ". Do not add any other "
            "buildings, people, text, logos or watermarks.")


def request_body(image_url, lighting, size):
    return {"prompt": prompt(lighting), "image_urls": [image_url], "num_images": 1, "resolution": "1K",
            "aspect_ratio": aspect_ratio(*size), "output_format": "png", "sync_mode": False,
            "limit_generations": True, "enable_web_search": False}


def submit_url():
    return QUEUE + "/" + MODEL["id"]


def _app():
    """owner/app of the model: fal's status and result URLs omit the endpoint path."""
    return "/".join(MODEL["id"].split("/")[:2])


def status_url(request_id):
    return QUEUE + "/" + _app() + "/requests/" + request_id + "/status"


def result_url(request_id):
    return QUEUE + "/" + _app() + "/requests/" + request_id


def _headers(key, submit=False):
    headers = {"Authorization": "Key " + key, "Accept": "application/json", "User-Agent": "acs-photoreal/1"}
    if submit:
        headers.update({"Content-Type": "application/json",
                        # No request history at fal; its copy of the image expires in a day.
                        "X-Fal-Store-IO": "0",
                        "X-Fal-Object-Lifecycle-Preference": json.dumps({"expiration_duration_seconds": CDN_KEEP_S})})
    return headers


def media_url_allowed(url):
    """fal's CDN only: https on fal.media or its bucket on Google Storage."""
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or parts.username or parts.password or parts.port not in (None, 443):
        return False
    return host == "fal.media" or host.endswith(".fal.media") or (
        host == "storage.googleapis.com" and parts.path.startswith("/falserverless/"))


class _Redirects(urllib.request.HTTPRedirectHandler):
    """Only a download from fal's CDN follows a redirect, and only to fal's CDN.
    A call that carries the key never does."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if req.get_method() == "GET" and not req.has_header("Authorization") and media_url_allowed(newurl):
            return super().redirect_request(req, fp, code, msg, headers, newurl)
        return None


_OPENER = urllib.request.build_opener(_Redirects)


class Unreachable(Exception):
    """No answer from fal (network error or timeout)."""

    def __init__(self, timeout=False):
        super().__init__("unreachable")
        self.timeout = timeout


def _http(method, url, *, headers=None, body=None, timeout, limit):
    """(status, bytes) of one bounded request. Tests replace this function."""
    request = urllib.request.Request(url, data=body, headers=headers or {}, method=method)
    try:
        with _OPENER.open(request, timeout=timeout) as response:
            return response.status, response.read(limit + 1)
    except urllib.error.HTTPError as exc:
        try:
            data = exc.read(8192)
        except Exception:
            data = b""
        return exc.code, data
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        reason = getattr(exc, "reason", exc)
        raise Unreachable(timeout=isinstance(exc, TimeoutError) or isinstance(reason, TimeoutError)) from None


def provider_refusal(status, body):
    """fal's refusal as one of our codes. Its text is read only to tell an
    account refusal (credit, a locked account) and never leaves this function."""
    text = (body or b"")[:4096].decode("utf-8", "replace").lower()
    if status == 402 or (status in (400, 401, 403) and any(w in text for w in CREDIT_WORDS)):
        return "PHOTOREAL_PROVIDER_CREDIT"
    if status in (401, 403):
        return "PHOTOREAL_PROVIDER_KEY"
    if status == 429 or status >= 500:
        return "PHOTOREAL_PROVIDER_BUSY"
    if "content_policy" in text:
        return "PHOTOREAL_REFUSED"
    return "PHOTOREAL_UPSTREAM_REJECTED"


class ProviderError(Exception):
    """A request fal did not take, or an answer we did not get. ``uncertain``:
    fal may have taken it (a timeout), so its price stays counted."""

    def __init__(self, code, status=None, uncertain=False):
        super().__init__(code)
        self.code, self.status, self.uncertain = code, status, uncertain


def submit(key, body):
    """fal's request id for one queued render."""
    try:
        status, data = _http("POST", submit_url(), headers=_headers(key, submit=True),
                             body=json.dumps(body).encode("utf-8"), timeout=SUBMIT_TIMEOUT_S, limit=STATUS_MAX_BYTES)
    except Unreachable as exc:
        # A timeout does not prove fal refused it: the request may be queued.
        raise ProviderError("PHOTOREAL_TIMEOUT" if exc.timeout else "PHOTOREAL_PROVIDER_BUSY",
                            uncertain=exc.timeout) from None
    if status not in (200, 201, 202):
        raise ProviderError(provider_refusal(status, data), status)
    try:
        request_id = json.loads(data.decode("utf-8")).get("request_id")
    except (ValueError, UnicodeDecodeError, AttributeError):
        request_id = None
    if not isinstance(request_id, str) or not REQUEST_ID.fullmatch(request_id):
        raise ProviderError("PHOTOREAL_UPSTREAM_REJECTED", status, uncertain=True)
    return request_id


# ── operator alerts and the pause after a key or credit refusal ─────────────
_PAUSE = {"until": 0.0, "code": None}


def _log(level, event, exc=None, **fields):
    try:
        from acs_logging import LOG
        if exc is not None:
            LOG.exception(event, exc, **fields)
        else:
            getattr(LOG, level)(event, **fields)
    except Exception:
        pass


def _alert(code, status=None, stage=None):
    """An ERROR-level ACS_ALERT line and a /health alert (the designer's
    mechanism: the uptime workflow opens an issue the owner is mailed)."""
    if code not in ALERT_CODES:
        return
    try:
        import acs_logging
        acs_logging.LOG.error("ACS_ALERT photoreal_provider", error_code=code, status=status, stage=stage)
        acs_logging.alert(code)
    except Exception:
        pass
    if code in OPERATOR_CODES:
        _PAUSE.update(until=time.monotonic() + PAUSE_S, code=code)


def paused():
    """The operator refusal that paused new renders, or None."""
    return _PAUSE["code"] if time.monotonic() < _PAUSE["until"] else None


# ── what this process sent (the counts a member's token cannot lower) ──────
class Ledger:
    """Renders this process sent to fal in the last 24 hours. ``account``: it
    counts for its account (not after a failure); ``spent``: its price counts
    for the day's cap (dropped only when fal refused it outright)."""

    def __init__(self):
        self.items, self.lock = {}, threading.Lock()

    def _recent(self, now):
        cutoff = now - 86400
        for key in [k for k, v in self.items.items() if v["at"] < cutoff]:
            del self.items[key]
        return list(self.items.values())

    def add(self, render_id, actor_id, price, exempt_account, now=None):
        with self.lock:
            self.items[render_id] = {"at": time.time() if now is None else now, "actor": actor_id, "price": price,
                                     "exempt": exempt_account, "account": True, "spent": True}

    def failed(self, render_id, spent):
        with self.lock:
            item = self.items.get(render_id)
            if item is not None:
                item["account"] = False
                item["spent"] = item["spent"] and spent

    def account(self, actor_id, now=None):
        with self.lock:
            return sum(1 for v in self._recent(time.time() if now is None else now)
                       if v["actor"] == actor_id and v["account"])

    def spend(self, now=None):
        with self.lock:
            return sum(v["price"] for v in self._recent(time.time() if now is None else now)
                       if v["spent"] and not v["exempt"])

    def clear(self):
        with self.lock:
            self.items.clear()


LEDGER = Ledger()
_START = threading.Lock()            # the checks and the reservation, one start at a time
_GUARD = threading.Lock()
_LOCKS: dict = {}
_LAST: dict = {}
_REQUESTS: dict = {}                 # render id -> fal request id, kept if its row write is lost


def _lock(render_id):
    with _GUARD:
        return _LOCKS.setdefault(render_id, threading.Lock())


# ── the records (acs_photoreal_renders, with the signed-in member's token) ──
def _now():
    return datetime.now(timezone.utc).isoformat()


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


def object_name(project_id, render_id, part):
    return project_id + "/" + render_id + "/" + part


def _row_query(project_id, render_id):
    return TABLE + "?project_id=eq." + project_id + "&id=eq." + render_id


def read(store, project_id, render_id):
    rows = store._request("GET", _row_query(project_id, render_id) + "&select=" + FIELDS)
    if not isinstance(rows, list) or len(rows) > 1:
        raise PlanError("STORE_UNAVAILABLE", "تعذّر قراءة حالة الصورة الواقعية. حاول لاحقًا.")
    return rows[0] if rows and isinstance(rows[0], dict) else None


def _patch(store, project_id, render_id, payload):
    """The row as updated, or None when it was not (no longer RUNNING, or not
    this member's: the table's update policy)."""
    rows = store._request("PATCH", _row_query(project_id, render_id), payload, prefer="return=representation")
    return rows[0] if isinstance(rows, list) and rows and isinstance(rows[0], dict) else None


def member(store, project_id):
    """Membership, checked before a capture of up to 6 MB is read."""
    rows = store._request("GET", "/rest/v1/acs_projects?id=eq." + project_id + "&select=id&limit=1")
    if not isinstance(rows, list) or not rows:
        raise PlanError("PROJECT_ACCESS_DENIED", "المشروع غير متاح لهذا الحساب.")


def known_revision(store, project_id, revision_id):
    """The revision the view shows, when it is one of the project's; else None."""
    if not isinstance(revision_id, str) or not REVISION_ID.fullmatch(revision_id):
        return None
    rows = store._request("GET", "/rest/v1/acs_plan_revisions?project_id=eq." + project_id + "&revision_id=eq."
                          + urllib.parse.quote(revision_id, safe="") + "&select=revision_id&limit=1")
    return revision_id if isinstance(rows, list) and rows else None


def usage(store):
    """{"account": this account's renders in 24 h (failed ones not counted),
    "spend_usd": all accounts' renders x price in 24 h, the exempt excluded}."""
    out = store._request("POST", "/rest/v1/rpc/acs_photoreal_usage", {"p_exclude": excluded_accounts()})
    account = out.get("account") if isinstance(out, dict) else None
    spend = out.get("spend_usd") if isinstance(out, dict) else None
    if type(account) is not int or account < 0 or isinstance(spend, bool) or not isinstance(spend, (int, float)) \
            or spend < 0:
        raise PlanError("STORE_UNAVAILABLE", "تعذّر التحقق من حصة الصور الواقعية. حاول لاحقًا.")
    return {"account": account, "spend_usd": float(spend)}


def _check_limits(store, actor_id, price):
    counted = usage(store)
    if max(counted["account"], LEDGER.account(actor_id)) >= per_account_daily():
        raise refusal("PHOTOREAL_ACCOUNT_DAILY_LIMIT")
    if max(counted["spend_usd"], LEDGER.spend()) + price > daily_cap_usd() + 1e-9:
        _log("warn", "photoreal_daily_cap_reached", spend_usd=round(max(counted["spend_usd"], LEDGER.spend()), 2))
        raise refusal("PHOTOREAL_DAILY_CAP_REACHED")


def _make_room(store, project_id):
    """One render at a time per project: a running one refuses, unless it is
    past every deadline (released by acs_photoreal_release_stale)."""
    rows = store._request("GET", TABLE + "?project_id=eq." + project_id + "&state=eq.RUNNING&select=" + FIELDS
                          + "&limit=1")
    if not isinstance(rows, list):
        raise PlanError("STORE_UNAVAILABLE", "تعذّر التحقق من الصور الجارية. حاول لاحقًا.")
    if not rows:
        return
    age = _age_s(rows[0]) if isinstance(rows[0], dict) else None
    if age is not None and age > STALE_S:
        released = store._request("POST", "/rest/v1/rpc/acs_photoreal_release_stale", {"p_project": project_id})
        if type(released) is int and released > 0:
            return
    raise refusal("PHOTOREAL_IN_PROGRESS")


def _insert(store, row):
    try:
        inserted = store._request("POST", TABLE + "?on_conflict=id", row,
                                  prefer="resolution=ignore-duplicates,return=representation")
    except PlanError as exc:
        if exc.code == "PHOTOREAL_IN_PROGRESS":       # the database's one-running index
            raise refusal("PHOTOREAL_IN_PROGRESS") from None
        raise
    if not isinstance(inserted, list):
        raise PlanError("STORE_UNAVAILABLE", "لم يصل تأكيد حفظ طلب الصورة.")
    return inserted[0] if inserted and isinstance(inserted[0], dict) else None


def signed_url(store, name):
    """A SIGNED_URL_TTL_S link to one stored object, for fal to read."""
    out = store._request("POST", "/storage/v1/object/sign/" + BUCKET + "/" + name, {"expiresIn": SIGNED_URL_TTL_S})
    signed = (out.get("signedURL") or out.get("signedUrl")) if isinstance(out, dict) else None
    prefix = "/object/sign/" + BUCKET + "/" + name + "?"
    if isinstance(signed, str) and signed.startswith(prefix):
        return store._base + "/storage/v1" + signed
    if isinstance(signed, str) and signed.startswith(store._base + "/storage/v1" + prefix):
        return signed
    raise PlanError("STORE_UNAVAILABLE", "تعذّر تجهيز رابط لقطة العرض.")


def _object(store, method, name, raw=None, media=None):
    import acs_designer_workspace as DW
    return DW.object_request(store, method, name, raw, media)


def image_media(data):
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def view(row):
    """A render as the page reads it: never the request id or storage path."""
    state = row.get("state")
    code = row.get("error_code") if state == "FAILED" else None
    return {"id": row.get("id"), "state": state, "lighting": row.get("lighting"),
            "view_source": row.get("view_source"), "revision_id": row.get("revision_id"),
            "created_at": row.get("created_at"), "finished_at": row.get("finished_at"),
            "error_code": code, "error_message": message(code) if state == "FAILED" else None,
            "image": state == "SUCCEEDED" and bool(row.get("result_path"))}


def _end(store, project_id, row, code, spent):
    """A render that failed: not counted for its account; its price stays in
    the day's spend unless fal refused it outright (``spent`` False)."""
    payload = {"state": "FAILED", "error_code": code, "finished_at": _now()}
    try:
        _patch(store, project_id, row["id"], payload)
    except Exception as exc:
        _log("error", "photoreal_fail_unrecorded", exc, request_id=row["id"], error_code=code)
    LEDGER.failed(row["id"], spent)
    _REQUESTS.pop(row["id"], None)
    _log("warn", "photoreal_render_failed", request_id=row["id"], error_code=code)
    return dict(row, **payload)


# ── start ───────────────────────────────────────────────────────────────────
def _checked(command, allowed):
    if not isinstance(command, dict) or set(command) - (set(allowed) | {"action"}):
        raise refusal("PHOTOREAL_INVALID")
    return command


def _render_id(value):
    if not _uuid_text(value):
        raise refusal("PHOTOREAL_INVALID")
    return value


def start(store, project_id, actor_id, command):
    key = fal_key()
    command = _checked(command, {"render_id", "lighting", "view_source", "revision_id", "capture_base64"})
    render_id = _render_id(command.get("render_id"))
    lighting = command.get("lighting", "day")
    source = command.get("view_source")
    if lighting not in LIGHTING or source not in VIEW_SOURCES:
        raise refusal("PHOTOREAL_INVALID")
    raw, size = capture(command.get("capture_base64"))
    prior = read(store, project_id, render_id)
    if prior is not None:
        return {"ok": True, "render": view(prior)}        # the same start, sent again
    held = paused()
    if held:
        raise refusal(held)
    revision = known_revision(store, project_id, command.get("revision_id"))
    free, price = exempt(actor_id), float(MODEL["unit_price_usd"])
    capture_name = object_name(project_id, render_id, "capture")
    with _START:
        _make_room(store, project_id)
        if not free:
            _check_limits(store, actor_id, price)
        row = _insert(store, {"id": render_id, "project_id": project_id, "revision_id": revision,
                              "model": MODEL["id"], "unit_price_usd": price, "lighting": lighting,
                              "view_source": source, "capture_path": capture_name})
        if row is None:                                    # written by a twin of this request
            prior = read(store, project_id, render_id)
            if prior is None:
                raise PlanError("PROJECT_ACCESS_DENIED", "المشروع غير متاح لهذا الحساب.")
            return {"ok": True, "render": view(prior)}
        LEDGER.add(render_id, actor_id, price, free)
    try:
        _object(store, "POST", capture_name, raw, "image/png")
        url = signed_url(store, capture_name)
    except Exception as exc:
        _log("error", "photoreal_capture_unstored", exc, request_id=render_id)
        _end(store, project_id, row, "PHOTOREAL_STORE_UNAVAILABLE", spent=False)
        raise refusal("PHOTOREAL_STORE_UNAVAILABLE") from None
    try:
        request_id = submit(key, request_body(url, lighting, size))
    except ProviderError as exc:
        _alert(exc.code, exc.status, "submit")
        _end(store, project_id, row, exc.code, spent=exc.uncertain)
        raise refusal(exc.code) from None
    _REQUESTS[render_id] = request_id
    update = {"fal_request_id": request_id, "submitted_at": _now()}
    for attempt in range(3):                 # fal has the request: keep its id
        try:
            row = _patch(store, project_id, render_id, update) or dict(row, **update)
            break
        except Exception as exc:
            if attempt == 2:
                # The follower below holds the id in memory and still finishes it.
                _log("error", "photoreal_request_id_unrecorded", exc, request_id=render_id)
                row = dict(row, **update)
            else:
                time.sleep(0.5 * (attempt + 1))
    _log("info", "photoreal_render_started", request_id=render_id, lighting=lighting, view_source=source)
    follow_later(store, project_id, row)
    return {"ok": True, "render": view(row)}


# ── following a render until it is stored ───────────────────────────────────
def _doc(data):
    try:
        out = json.loads(data.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return {}
    return out if isinstance(out, dict) else {}


def advance(store, project_id, row, force=False):
    """Bring a RUNNING render up to date: one bounded call to fal, and the
    image fetched and stored once fal completes. Returns the row as it stands."""
    if not isinstance(row, dict) or row.get("state") != "RUNNING":
        return row
    render_id = row["id"]
    lock = _lock(render_id)
    if not lock.acquire(blocking=False):
        return row                                   # another poll is advancing it
    try:
        moment = time.monotonic()
        if not force and moment - _LAST.get(render_id, -1e9) < POLL_EVERY_S:
            return row
        _LAST[render_id] = moment
        request_id = row.get("fal_request_id") or _REQUESTS.get(render_id)
        age = _age_s(row)
        if not request_id:
            if age is not None and age > START_GRACE_S:
                return _end(store, project_id, row, "PHOTOREAL_FAILED", spent=True)
            return row
        if age is not None and age > RUN_LIMIT_S:
            _alert("PHOTOREAL_TIMEOUT", stage="run")
            return _end(store, project_id, row, "PHOTOREAL_TIMEOUT", spent=True)
        key = _key()
        if key is None:
            return row                               # closed by the run limit
        try:
            status, data = _http("GET", status_url(request_id), headers=_headers(key), timeout=STATUS_TIMEOUT_S,
                                 limit=STATUS_MAX_BYTES)
        except Unreachable:
            return row
        if status == 404:
            return _end(store, project_id, row, "PHOTOREAL_FAILED", spent=True)
        if status in (401, 402, 403):
            code = provider_refusal(status, data)
            _alert(code, status, "status")
            return _end(store, project_id, row, code, spent=True)
        if status not in (200, 202):
            return row                               # 429 and 5xx: asked again on the next poll
        doc = _doc(data)
        if doc.get("status") != "COMPLETED":
            return row
        if doc.get("error") or doc.get("error_type"):
            text = (str(doc.get("error_type") or "") + " " + str(doc.get("error") or "")).lower()
            code = "PHOTOREAL_REFUSED" if "content_policy" in text else "PHOTOREAL_FAILED"
            return _end(store, project_id, row, code, spent=True)
        return _collect(store, project_id, row, request_id, key)
    finally:
        lock.release()


def _collect(store, project_id, row, request_id, key):
    try:
        status, data = _http("GET", result_url(request_id), headers=_headers(key), timeout=RESULT_TIMEOUT_S,
                             limit=STATUS_MAX_BYTES)
    except Unreachable:
        return row
    if status == 400 or status == 429:
        return row                                   # still finishing, or busy: the next poll
    if status != 200:
        code = "PHOTOREAL_FAILED" if status == 404 else provider_refusal(status, data)
        _alert(code, status, "result")
        return _end(store, project_id, row, code, spent=True)
    images = _doc(data).get("images")
    url = images[0].get("url") if isinstance(images, list) and images and isinstance(images[0], dict) else None
    if not isinstance(url, str) or not media_url_allowed(url):
        _log("error", "photoreal_result_unusable", request_id=row["id"])
        return _end(store, project_id, row, "PHOTOREAL_FAILED", spent=True)
    try:
        status, image = _http("GET", url, timeout=DOWNLOAD_TIMEOUT_S, limit=RESULT_MAX_BYTES)
    except Unreachable:
        return row
    if status in (403, 404, 410):
        return _end(store, project_id, row, "PHOTOREAL_FAILED", spent=True)
    if status != 200:
        return row
    media = image_media(image)
    if len(image) > RESULT_MAX_BYTES or media is None:
        _log("error", "photoreal_result_unusable", request_id=row["id"], status=status)
        return _end(store, project_id, row, "PHOTOREAL_FAILED", spent=True)
    name = object_name(project_id, row["id"], "render")
    try:
        _object(store, "POST", name, image, media if media == "image/png" else "application/octet-stream")
    except Exception as exc:
        _log("error", "photoreal_result_unstored", exc, request_id=row["id"])
        return row                                   # stored by a later poll
    done = {"state": "SUCCEEDED", "result_path": name, "error_code": None, "finished_at": _now()}
    if not row.get("fal_request_id"):
        done.update(fal_request_id=request_id, submitted_at=row.get("submitted_at") or _now())
    try:
        updated = _patch(store, project_id, row["id"], done)
    except Exception as exc:
        _log("error", "photoreal_result_unrecorded", exc, request_id=row["id"])
        return row
    if updated is None:
        return read(store, project_id, row["id"]) or row
    _REQUESTS.pop(row["id"], None)
    _log("info", "photoreal_render_saved", request_id=row["id"], bytes=len(image))
    return dict(row, **updated)


def _sleep(seconds):
    time.sleep(seconds)


def _spawn(target):
    thread = threading.Thread(target=target, name="acs-photoreal", daemon=True)
    thread.start()
    return thread


def follow(store, project_id, row):
    """Follow one render until it ends or passes its run limit; the page's
    polls may finish it first (they share the per-render lock)."""
    deadline = time.monotonic() + RUN_LIMIT_S + 30
    while time.monotonic() < deadline:
        _sleep(FOLLOW_EVERY_S)
        try:
            current = read(store, project_id, row["id"]) or row
        except Exception:
            current = row
        if current.get("state") != "RUNNING":
            return current
        if not current.get("fal_request_id") and _REQUESTS.get(row["id"]):
            current = dict(current, fal_request_id=_REQUESTS[row["id"]])
        try:
            row = advance(store, project_id, current, force=True)
        except Exception as exc:
            _log("error", "photoreal_follow_failed", exc, request_id=row.get("id"))
            row = current
        if row.get("state") != "RUNNING":
            return row
    return row


def follow_later(store, project_id, row):
    """follow() in a background thread with this request's store and token
    (valid for about an hour; a render is closed after 10 minutes)."""
    try:
        return _spawn(lambda: follow(store, project_id, row))
    except Exception as exc:
        _log("error", "photoreal_follow_unstarted", exc, request_id=row.get("id"))
        return None


# ── the other actions ───────────────────────────────────────────────────────
def status(store, project_id, actor_id, command):
    command = _checked(command, {"render_id"})
    row = read(store, project_id, _render_id(command.get("render_id")))
    if row is None:
        raise refusal("PHOTOREAL_NOT_FOUND")
    return {"ok": True, "render": view(advance(store, project_id, row))}


def listing(store, project_id, actor_id, command):
    """The project's renders, newest first, with what the button needs: the
    service on or off, and the account's renders left today."""
    _checked(command, set())
    rows = store._request("GET", TABLE + "?project_id=eq." + project_id + "&select=" + FIELDS
                          + "&order=created_at.desc&limit=30")
    if not isinstance(rows, list):
        raise PlanError("STORE_UNAVAILABLE", "تعذّر قراءة الصور التخيلية. حاول لاحقًا.")
    free, enabled = exempt(actor_id), configured()
    out = {"ok": True, "enabled": enabled, "unlimited": free, "per_day": per_account_daily(), "remaining": None,
           "renders": [view(r) for r in rows if isinstance(r, dict)]}
    if enabled and not free:
        try:
            used = max(usage(store)["account"], LEDGER.account(actor_id))
            out["remaining"] = max(0, per_account_daily() - used)
        except PlanError:
            pass
    return out


def file(store, project_id, actor_id, command):
    import acs_designer_workspace as DW
    command = _checked(command, {"render_id"})
    render_id = _render_id(command.get("render_id"))
    row = read(store, project_id, render_id)
    name = object_name(project_id, render_id, "render")
    if row is None or row.get("state") != "SUCCEEDED" or row.get("result_path") != name:
        raise refusal("PHOTOREAL_NOT_FOUND")
    try:
        data = _object(store, "GET", name)
    except DW.StoredMissing:
        raise refusal("PHOTOREAL_NOT_FOUND") from None
    return {"ok": True, "media_type": image_media(data) or "application/octet-stream",
            "data_base64": base64.b64encode(data).decode("ascii"), "render": view(row)}


ACTIONS = {"start": start, "status": status, "list": listing, "file": file}


def handle(store, project_id, actor_id, command):
    """One action of /v1/projects/<id>/workspace/photoreal."""
    action = command.get("action") if isinstance(command, dict) else None
    if action not in ACTIONS:
        raise PlanError("PLAN_COMMAND_NOT_SUPPORTED", "الأمر غير مدعوم للصور الواقعية.")
    return ACTIONS[action](store, project_id, actor_id, command)
