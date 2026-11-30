"""AI photoreal stills, albums and video tours of a project's 3D view, made by
fal.ai (owner 2026-11-30).

The owner places the camera in the project's 3D viewer (the approved model or
the designer's model) and presses «صورة واقعية بالذكاء الاصطناعي» with a time
of day. The page draws that frame once (PNG, long side at most 1536 px) and
posts it to /v1/projects/<id>/workspace/photoreal. The server:

  1. refuses before anything is written or paid when the service is not
     configured (FAL_KEY), the capture is not a PNG within 4 MB and 1536 px,
     the account made its 5 renders of the last 24 hours, the renders of all
     accounts would pass USD 10 in 24 hours, or the project has one running;
  2. records the render RUNNING through acs_photoreal_begin, which sets its
     model and price and checks the limits again in the database, and stores
     the capture in the project's private bucket as <project>/<render>/capture;
  3. sends fal's queue a 15-minute signed URL of that capture with a fixed
     prompt (keep the building and the camera, make the materials, light, sky,
     planting and reflections real) and records fal's request id;
  4. follows the request: a background thread for up to 10 minutes, and every
     poll of the page (action «status»). Once fal completes, the image is
     fetched from fal's CDN, stored as <project>/<render>/render, and the
     render SUCCEEDED. Nothing waits on fal inside a request for more than one
     bounded call.

«ألبوم صور واقعية» (action «album»): one press makes six photoreal views. The
viewer sets six views itself (ALBUM_VIEWS: the front at eye level, the rear and
garden, the pool or courtyard, an aerial three-quarter view, the main living
space, the entrance from the street), draws each once and puts the camera back;
the page posts them one by one under one album id. The first view is checked
against the limits for the whole album (2 albums per account per 24 hours;
6 x the image price within the day's cap), recorded and sent at once. The
other five are recorded and stored as they arrive and sent once the first is
finished, each with that first render as a second reference image
(nano-banana-2/edit takes up to 14 in image_urls) so the six share materials,
colours and light; if the first failed they go without it. An album is one job
of the project: its six run together and nothing else runs beside them. A
failed view is not counted; an album counts once when any view did not fail.
The later views are sent only for an album this server opened through album()
(the limits and the cap checked): this process keeps the albums it opened, and
after a restart sends a later view only once fal confirms the first view's
recorded request id (one fal request belongs to one render). A view of an album
opened by calling the database directly is FAILED, never sent
(PHOTOREAL_ALBUM_UNVERIFIED).

«جولة فيديو» (action «video»): a Kling image-to-video clip of 5 s (or 10 s)
moving slowly around or into the building, from a finished still of the
project (single or album view), optionally ending on a second one (start and
end frames: «من الواجهة إلى المسبح»). 2 per account per 24 hours; its price is
the model's price per second x the duration. The MP4 is stored as
<project>/<render>/video.mp4. A clip can take minutes: the background thread
asks fal every few seconds and the page's polls once each, within an overall
limit (6 minutes for 5 s, 9 for 10 s).

A render is a presentation image of the view («صورة تخيلية للعرض — المرجع هو
المخططات والمجسّم»). It is listed with the project's files under «صور تخيلية»,
is never one of the engineering deliverables (PDF, DXF, IFC, glTF are derived
from the approved revision alone) and never feeds back into the model.

Limits (owner 2026-11-30): per account per 24 hours 5 renders, 2 albums and 2
videos, a failed one not counted; the accounts named in ACS_DESIGNER_USER_IDS
(the owner, QA) are exempt exactly as from the designer's free tier: no
per-account limit, not held to the day's cap, and not counted in it. The cap is
USD 10 of recorded renders x their price in 24 hours, all three kinds together.
Each limit is read from the environment (ACS_PHOTOREAL_PER_ACCOUNT_DAILY,
..._ALBUMS_..., ..._VIDEOS_..., ACS_PHOTOREAL_DAILY_CAP_USD) and checked twice:
against this process's own record of what it sent (one process:
ACS_SINGLE_INSTANCE), and in the database when the render is recorded
(20261130231500_acs_photoreal_ledger.sql). Members only read the rows; the
server writes them through SECURITY DEFINER functions with the member's own
token: acs_photoreal_begin (the database sets the model and the price, counts
the account's own renders, and checks the platform's spend against the cap
without ever returning it) and acs_photoreal_record (RUNNING -> SUCCEEDED |
FAILED | UNCERTAIN, fal's request id written once). In that spend no account
counts for more than its own day's allowance, and the exempt accounts are the
database's own list (acs_private.acs_photoreal_settings), never the caller's.
acs_photoreal_usage returns the caller's own counts only.

A start whose answer from fal was lost (a timeout) is UNCERTAIN in the
database: it may have been charged, so the cap counts it for its 24 hours, even
after a restart; it is not counted for the account («لم تُحسب من صورك اليوم»)
and does not hold the project. A render this process loses track of (no request
id past START_GRACE_S) becomes UNCERTAIN too. An uncertain render whose request
id this process still holds is followed to fal's answer.

fal's refusals become fixed codes with plain Arabic messages; the provider's
text never reaches the owner. A bad key, exhausted credit, a busy service and
timeouts are operator alerts (acs_logging.alert, the designer's mechanism),
and after a key or credit refusal nothing is sent for 10 minutes.
The follower of a render stops as soon as its row is gone (the project was
deleted) or the member can no longer read it; the project's deletion is refused
while a render runs.
Schema: supabase/migrations/20261130180000_acs_photoreal_renders.sql,
20261130210000_acs_photoreal_album_video.sql and
20261130231500_acs_photoreal_ledger.sql.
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

# ── the models: their ids and prices, switched together here ────────────────
# Verified 2026-11-30 on fal's own pages (fal.ai/models/fal-ai/nano-banana-2/edit
# and its API reference): «Your request will cost $0.08 per image» at 1K (2K is
# 1.5x, 4K 2x, 0.5K 0.75x; web search adds $0.015 and is off here). Input:
# prompt, image_urls (up to 14 reference images), num_images 1-4, resolution
# 0.5K|1K|2K|4K, aspect_ratio auto|21:9|16:9|3:2|4:3|5:4|1:1|4:5|3:4|2:3|9:16|...,
# output_format jpeg|png|webp, sync_mode, safety_tolerance, limit_generations,
# enable_web_search. Output: {"images": [{"url", "content_type", ...}], ...}.
# The considered fallback is FLUX.1 Kontext Pro ("fal-ai/flux-pro/kontext",
# about $0.04 an image); it takes one "image_url", so request_body() changes too.
MODEL = {"id": "fal-ai/nano-banana-2/edit", "unit_price_usd": 0.08}
# Verified 2026-11-30 on fal's pages for fal-ai/kling-video/v2.6/pro/image-to-video
# and its API reference: «Videos generated without audio cost $0.07 per second»
# (with native audio $0.14; off here), so 5 s is $0.35 and 10 s $0.70. Input:
# prompt and start_image_url (required), end_image_url (the last frame),
# duration "5"|"10", negative_prompt, generate_audio (default true: sent false),
# voice_ids, enable_safety_checker. Output: {"video": {"url", "content_type":
# "video/mp4", "file_name", "file_size"}}. Same price as Kling 2.5 Turbo Pro
# ("fal-ai/kling-video/v2.5-turbo/pro/image-to-video": $0.35 for 5 s + $0.07 a
# second; image_url / tail_image_url / cfg_scale, so video_body() changes too);
# Kling 3 Pro is $0.112 a second, O3 Standard $0.084.
VIDEO_MODEL = {"id": "fal-ai/kling-video/v2.6/pro/image-to-video", "usd_per_second": 0.07}

QUEUE = "https://queue.fal.run"
TABLE = "/rest/v1/acs_photoreal_renders"     # read only: the rows are written by the RPCs below
BEGIN_RPC = "/rest/v1/rpc/acs_photoreal_begin"
RECORD_RPC = "/rest/v1/rpc/acs_photoreal_record"
USAGE_RPC = "/rest/v1/rpc/acs_photoreal_usage"
RELEASE_RPC = "/rest/v1/rpc/acs_photoreal_release_stale"
# The project's private files bucket (acs_designer_workspace, audit DB-02): its
# policies, its project deletion and its <project>/<id>/<part> names serve
# renders as they serve the designer's deliverables.
BUCKET = "acs-design-files"
KINDS = ("image", "album_item", "video")
# The album's six views, in the order they are made: the first is the reference
# of the other five. The viewer (ui/album-views.mjs) frames each.
ALBUM_VIEWS = ("front", "rear", "pool", "aerial", "living", "entrance")
ALBUM_SIZE = len(ALBUM_VIEWS)
VIDEO_DURATIONS = (5, 10)
PER_ACCOUNT_DAILY = 5
ALBUMS_PER_ACCOUNT_DAILY = 2
VIDEOS_PER_ACCOUNT_DAILY = 2
DAILY_CAP_USD = 10.0
CAPTURE_MAX_BYTES = 4 * 1024 * 1024
CAPTURE_MAX_SIDE = 1536
CAPTURE_MIN_SIDE = 64
MAX_BODY = 6 * 1024 * 1024          # the capture in base64 (4 MB -> 5.4 MB) and the rest
RESULT_MAX_BYTES = 16 * 1024 * 1024
VIDEO_MAX_BYTES = 40 * 1024 * 1024   # the bucket's own limit on one object
STATUS_MAX_BYTES = 256 * 1024
SIGNED_URL_TTL_S = 900               # fal reads the capture when the request leaves its queue
CDN_KEEP_S = 86400                   # fal's copy of the result: we keep our own within minutes
SUBMIT_TIMEOUT_S = 20.0
STATUS_TIMEOUT_S = 10.0
RESULT_TIMEOUT_S = 20.0
DOWNLOAD_TIMEOUT_S = 30.0
VIDEO_DOWNLOAD_TIMEOUT_S = 90.0
RUN_LIMIT_S = 600                    # a render not done in 10 minutes is closed
# An album's later views wait for the first (up to RUN_LIMIT_S), then run.
ALBUM_ITEM_RUN_LIMIT_S = 2 * RUN_LIMIT_S
ALBUM_JOIN_S = 300                   # the other five views join within 5 minutes of the first
VIDEO_RUN_LIMIT_S = {5: 360, 10: 540}
START_GRACE_S = 120                  # a render whose request id never reached the row
STALE_S = 900                        # acs_photoreal_release_stale's own thresholds
ALBUM_STALE_S = 1500
SETTLE_S = 1800                      # an uncertain render settles (and stops holding a deletion)
POLL_EVERY_S = 2.0                   # one status read per render per 2 s, whoever polls
FOLLOW_EVERY_S = 3.0
VIDEO_FOLLOW_EVERY_S = 6.0
ALBUM_POLL_ADVANCE = 2               # views of an album a page poll moves on (the thread does the rest)
PAUSE_S = 600                        # after a key or credit refusal
LIGHTING = ("day", "sunset", "night")
VIEW_SOURCES = ("approved", "designer")
REQUEST_ID = re.compile(r"^[A-Za-z0-9-]{8,80}$")
REVISION_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,160}$")
# Every column: the select is the same before and after the album/video columns
# exist (20261130210000), and view() is what the page reads.
FIELDS = "*"

_PAUSED_MESSAGE = "خدمة الصور الواقعية متوقفة مؤقتًا لسبب تشغيلي من جهتنا، وقد أُبلغ فريق ACS. حاول لاحقًا."
_ERRORS = {
    "PHOTOREAL_NOT_CONFIGURED": "الخدمة غير مفعّلة بعد.",
    "PHOTOREAL_INVALID": "طلب الصورة الواقعية غير صالح. أعد فتح المجسّم ثم حاول مرة أخرى.",
    "PHOTOREAL_CAPTURE_INVALID": "تعذّر قراءة لقطة العرض. أعد فتح المجسّم ثم حاول مرة أخرى.",
    "PHOTOREAL_CAPTURE_TOO_LARGE": "لقطة العرض أكبر من الحد المسموح (٤ ميغابايت). صغّر نافذة العرض ثم حاول مرة أخرى.",
    "PHOTOREAL_IN_PROGRESS": "توجد صور واقعية أو جولة فيديو قيد الإعداد لهذا المشروع. انتظر حتى تكتمل ثم اطلب غيرها.",
    "PHOTOREAL_ACCOUNT_DAILY_LIMIT": "لكل حساب ٥ صور واقعية يوميًا. يمكنك طلب صورة جديدة بعد ٢٤ ساعة من أقدم صورك اليوم.",
    "PHOTOREAL_ALBUM_DAILY_LIMIT": "لكل حساب ألبومان يوميًا. يمكنك طلب ألبوم جديد بعد ٢٤ ساعة من أقدم ألبوماتك اليوم.",
    "PHOTOREAL_VIDEO_DAILY_LIMIT": "لكل حساب جولتا فيديو يوميًا. يمكنك طلب جولة جديدة بعد ٢٤ ساعة من أقدم جولاتك اليوم.",
    "PHOTOREAL_DAILY_CAP_REACHED": "اكتملت الصور الواقعية المتاحة اليوم في المنصة. حاول غدًا؛ مجسّمك ومخططاتك كما هي.",
    "PHOTOREAL_ALBUM_CLOSED": "انتهى وقت إضافة صور هذا الألبوم. ابدأ ألبومًا جديدًا.",
    "PHOTOREAL_SOURCE_INVALID": "اختر صورة واقعية مكتملة من هذا المشروع لتبدأ منها الجولة.",
    "PHOTOREAL_ALBUM_UNVERIFIED": "تعذّر إرسال هذه الصورة من الألبوم لأن بدايته لم تُسجَّل لدينا. ابدأ ألبومًا جديدًا؛ "
                                  "لم تُحسب من صورك اليوم.",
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
# The same refusals said of a video tour.
_VIDEO_ERRORS = {
    "PHOTOREAL_PROVIDER_BUSY": "خدمة الفيديو مزدحمة الآن. حاول بعد دقائق؛ لم تُحسب من جولاتك اليوم.",
    "PHOTOREAL_TIMEOUT": "استغرقت جولة الفيديو وقتًا أطول من المسموح فتوقفنا عن انتظارها. لم تُحسب من جولاتك اليوم؛ حاول مرة أخرى.",
    "PHOTOREAL_REFUSED": "رفضت خدمة الفيديو هذه الصورة. جرّب صورة أخرى؛ لم تُحسب من جولاتك اليوم.",
    "PHOTOREAL_UPSTREAM_REJECTED": "تعذّر إعداد جولة الفيديو لسبب من جهتنا، وقد أُبلغ فريق ACS. لم تُحسب من جولاتك اليوم.",
    "PHOTOREAL_FAILED": "تعذّر إعداد جولة الفيديو. لم تُحسب من جولاتك اليوم؛ حاول مرة أخرى.",
    "PHOTOREAL_STORE_UNAVAILABLE": "تعذّر تجهيز صورة البداية الآن، فلم تُرسل. لم تُحسب من جولاتك اليوم؛ حاول بعد قليل.",
    "PHOTOREAL_INVALID": "طلب جولة الفيديو غير صالح. أعد فتح المجسّم ثم حاول مرة أخرى.",
    "PHOTOREAL_NOT_FOUND": "جولة الفيديو غير متاحة في هذا المشروع.",
}
LIMIT_CODES = {"image": "PHOTOREAL_ACCOUNT_DAILY_LIMIT", "album": "PHOTOREAL_ALBUM_DAILY_LIMIT",
               "video": "PHOTOREAL_VIDEO_DAILY_LIMIT"}
# Refusals only the operator can fix: nothing is sent for PAUSE_S after one.
OPERATOR_CODES = frozenset({"PHOTOREAL_PROVIDER_KEY", "PHOTOREAL_PROVIDER_CREDIT"})
# Raised as ACS_ALERT and listed on /health (the uptime workflow opens an issue).
ALERT_CODES = OPERATOR_CODES | {"PHOTOREAL_PROVIDER_BUSY", "PHOTOREAL_TIMEOUT", "PHOTOREAL_UPSTREAM_REJECTED"}
CREDIT_WORDS = ("balance", "credit", "locked", "billing", "payment", "insufficient", "exhausted")


def message(code, kind="image"):
    if kind == "video" and code in _VIDEO_ERRORS:
        return _VIDEO_ERRORS[code]
    limited = {code_: kind_ for kind_, code_ in LIMIT_CODES.items()}
    if code in limited:
        return account_limit_message(limited[code])
    return _ERRORS.get(code) or _ERRORS["PHOTOREAL_FAILED"]


def refusal(code, kind="image"):
    return PlanError(code, message(code, kind))


# ── configuration ───────────────────────────────────────────────────────────
def _key():
    """The fal key, or None. Never logged, returned or sent anywhere but fal."""
    value = os.environ.get("FAL_KEY", "").strip()
    return value if value and not any(c.isspace() for c in value) and len(value) <= 512 else None


def configured():
    return _key() is not None


def fal_key(kind="image"):
    key = _key()
    if key is None:
        raise refusal("PHOTOREAL_NOT_CONFIGURED", kind)
    return key


def _number(name, default, cast):
    try:
        return max(0, cast(os.environ.get(name, default)))
    except (TypeError, ValueError):
        return default


def per_account_daily():
    return _number("ACS_PHOTOREAL_PER_ACCOUNT_DAILY", PER_ACCOUNT_DAILY, int)


def albums_per_account_daily():
    return _number("ACS_PHOTOREAL_ALBUMS_PER_ACCOUNT_DAILY", ALBUMS_PER_ACCOUNT_DAILY, int)


def videos_per_account_daily():
    return _number("ACS_PHOTOREAL_VIDEOS_PER_ACCOUNT_DAILY", VIDEOS_PER_ACCOUNT_DAILY, int)


def daily_limit(kind):
    return {"image": per_account_daily, "album": albums_per_account_daily, "video": videos_per_account_daily}[kind]()


def daily_cap_usd():
    return _number("ACS_PHOTOREAL_DAILY_CAP_USD", DAILY_CAP_USD, float)


def image_price():
    return float(MODEL["unit_price_usd"])


def album_price():
    """What the cap holds for one album: its six images."""
    return round(ALBUM_SIZE * image_price(), 4)


def video_price(duration):
    return round(duration * float(VIDEO_MODEL["usd_per_second"]), 4)


def prices():
    """The prices the page shows before each action."""
    return {"image": image_price(), "album": album_price(),
            "video": {str(d): video_price(d) for d in VIDEO_DURATIONS}}


def _uuid_text(value):
    try:
        return isinstance(value, str) and str(uuid.UUID(value)) == value
    except ValueError:
        return False


def exempt(actor_id):
    """The designer's exemption list (ACS_DESIGNER_USER_IDS): the owner and QA.
    The database leaves out of the shared cap the accounts of its own list
    (acs_private.acs_photoreal_settings.exempt_accounts), set to the same ids."""
    import acs_designer_workspace as DESIGNER
    return DESIGNER.unlimited(actor_id)


def told_daily_limit(kind="image"):
    """The renders (albums, videos) a day the page tells an account, or None when
    the configured limit holds nobody in practice (as the designer's: 100 or more;
    owner 2026-11-30, ACS_PHOTOREAL_PER_ACCOUNT_DAILY=1000). The server still counts."""
    import acs_designer_workspace as DESIGNER
    limit = daily_limit(kind)
    return limit if limit < DESIGNER.NO_PRACTICAL_LIMIT else None


# The words of a refusal past the account's day, per kind: the count's one, two,
# 3-10 and 11-99 forms; the thing asked for; the account's oldest (one, several);
# and what is not available at a limit of 0.
_LIMIT_WORDS = {
    "image": (("صورة واقعية واحدة", "صورتان واقعيتان", "صور واقعية", "صورة واقعية"), "صورة جديدة",
              ("صورتك", "أقدم صورك اليوم"), "الصور الواقعية"),
    "album": (("ألبوم واحد", "ألبومان", "ألبومات", "ألبومًا"), "ألبوم جديد",
              ("ألبومك", "أقدم ألبوماتك اليوم"), "ألبومات الصور"),
    "video": (("جولة فيديو واحدة", "جولتا فيديو", "جولات فيديو", "جولة فيديو"), "جولة جديدة",
              ("جولتك", "أقدم جولاتك اليوم"), "جولات الفيديو"),
}


def account_limit_message(kind="image"):
    """The refusal of a render, album or video past the account's day, with the
    configured number (owner 2026-11-30: not a fixed five, two or two)."""
    import acs_designer_workspace as DESIGNER
    forms, asked, oldest, things = _LIMIT_WORDS[kind]
    limit = daily_limit(kind)
    if limit < 1:
        return things + " غير متاحة لحسابك حاليًا."
    return ("لكل حساب " + DESIGNER.arabic_count(limit, *forms) + " يوميًا. يمكنك طلب " + asked
            + " بعد ٢٤ ساعة من " + (oldest[0] if limit == 1 else oldest[1]) + ".")


# ── the capture and the requests to fal ─────────────────────────────────────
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


def prompt(lighting, reference=False):
    text = ("Turn this 3D view into a photorealistic architectural render of exactly this building: an exterior "
            "render, or an interior render if the view is inside the building. Keep the camera position, angle, "
            "lens and framing exactly as in this image. Keep the massing and proportions, the number and position "
            "of the floors, windows, doors and stairs, the pool and every site element exactly as shown; do not "
            "add, remove, move or resize anything. Only make the materials, lighting, sky, vegetation and "
            "reflections realistic: real stone, plaster, concrete, glass and metal finishes of contemporary "
            "architecture in Saudi Arabia and the Gulf, and regional planting such as date palms only where "
            "planting is already shown. Time of day: " + TIME_OF_DAY[lighting] + ". Do not add any other "
            "buildings, people, text, logos or watermarks.")
    if reference:
        text = ("The first image is the 3D view to render. " + text + " The second image is a finished "
                "photorealistic render of another view of this same building: use exactly its materials, colours, "
                "finishes, planting and light so that both look like one photo shoot, but keep the camera, framing "
                "and geometry of the first image and never copy the second image's composition.")
    return text


def request_body(image_url, lighting, size, reference_url=None):
    urls = [image_url] + ([reference_url] if reference_url else [])
    return {"prompt": prompt(lighting, reference=bool(reference_url)), "image_urls": urls, "num_images": 1,
            "resolution": "1K", "aspect_ratio": aspect_ratio(*size), "output_format": "png", "sync_mode": False,
            "limit_generations": True, "enable_web_search": False}


VIDEO_NEGATIVE = ("blur, distort, low quality, warping, morphing, melting or bending walls, changing geometry, "
                  "extra floors, new buildings, people, cars, text, watermark, flicker, shaky camera, cuts")


def video_prompt(end_frame=False):
    move = ("The camera moves smoothly from the first view of this building to its last view, as one continuous "
            "slow cinematic move around the same building." if end_frame else
            "Slow, smooth cinematic camera move: a gentle orbit around exactly this building for an exterior view, "
            "or a slow dolly forward through the space for an interior view.")
    return (move + " Keep the building exactly as in the image: its massing, proportions, floors, windows, doors, "
            "materials, pool and planting do not change shape or position; only the camera moves, steadily, "
            "with no cuts. Natural light as in the image. Do not add any new buildings, people, cars, animals, "
            "text, logos or watermarks.")


def video_body(start_url, duration, end_url=None):
    body = {"prompt": video_prompt(end_frame=bool(end_url)), "start_image_url": start_url,
            "duration": str(duration), "negative_prompt": VIDEO_NEGATIVE, "generate_audio": False}
    if end_url:
        body["end_image_url"] = end_url
    return body


def submit_url(model_id=None):
    return QUEUE + "/" + (model_id or MODEL["id"])


def _app(model_id=None):
    """owner/app of the model: fal's status and result URLs omit the endpoint path."""
    return "/".join((model_id or MODEL["id"]).split("/")[:2])


def status_url(request_id, model_id=None):
    return QUEUE + "/" + _app(model_id) + "/requests/" + request_id + "/status"


def result_url(request_id, model_id=None):
    return QUEUE + "/" + _app(model_id) + "/requests/" + request_id


def _headers(key, submit=False):
    headers = {"Authorization": "Key " + key, "Accept": "application/json", "User-Agent": "acs-photoreal/1"}
    if submit:
        headers.update({"Content-Type": "application/json",
                        # No request history at fal; its copy of the result expires in a day.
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


def submit(key, body, model_id=None):
    """fal's request id for one queued render or video."""
    try:
        status, data = _http("POST", submit_url(model_id), headers=_headers(key, submit=True),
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
    """What this process sent to fal in the last 24 hours, one entry per image,
    album view (keyed album#index, reserved for all six when the album opens)
    or video. ``account``: it counts for its account (not after a failure);
    ``spent``: its price counts for the day's cap (dropped only when fal never
    took it). An album counts once while any of its views counts."""

    def __init__(self):
        self.items, self.lock = {}, threading.Lock()

    def _recent(self, now):
        cutoff = now - 86400
        for key in [k for k, v in self.items.items() if v["at"] < cutoff]:
            del self.items[key]
        return list(self.items.values())

    def add(self, key, actor_id, price, exempt_account, now=None, kind="image", group=None):
        with self.lock:
            self.items[key] = {"at": time.time() if now is None else now, "actor": actor_id, "price": price,
                               "exempt": exempt_account, "account": True, "spent": True, "kind": kind,
                               "group": group}

    def failed(self, key, spent):
        with self.lock:
            item = self.items.get(key)
            if item is not None:
                item["account"] = False
                item["spent"] = item["spent"] and spent

    def account(self, actor_id, kind="image", now=None):
        with self.lock:
            mine = [v for v in self._recent(time.time() if now is None else now)
                    if v["actor"] == actor_id and v["account"] and v["kind"] == kind]
            return len({v["group"] for v in mine}) if kind == "album" else len(mine)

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
_SIZES: dict = {}                    # album view -> its capture's (width, height), for its later request
_FOLLOWING: set = set()              # albums a background thread follows
# Albums whose later views this process may send: opened here through album()
# (the limits and the cap checked), or, after a restart, whose first view fal
# knows by its recorded request id. album id -> when (time.monotonic()).
_OPENED_ALBUMS: dict = {}
OPENED_KEEP_S = 2 * ALBUM_STALE_S


def _lock(render_id):
    with _GUARD:
        return _LOCKS.setdefault(render_id, threading.Lock())


def _slot(album_id, index):
    return album_id + "#" + str(index)


def kind_of(row):
    kind = row.get("kind") if isinstance(row, dict) else None
    return kind if kind in KINDS else "image"


def _ledger_key(row):
    if kind_of(row) == "album_item" and row.get("album_id") is not None:
        return _slot(row["album_id"], row.get("album_index") or 0)
    return row["id"]


# ── the records (acs_photoreal_renders, with the signed-in member's token) ──
# The member reads the rows; the server writes them only through
# acs_photoreal_begin and acs_photoreal_record (20261130231500).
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


def result_part(kind):
    return "video.mp4" if kind == "video" else "render"


def _row_query(project_id, render_id):
    return TABLE + "?project_id=eq." + project_id + "&id=eq." + render_id


def read(store, project_id, render_id):
    rows = store._request("GET", _row_query(project_id, render_id) + "&select=" + FIELDS)
    if not isinstance(rows, list) or len(rows) > 1:
        raise PlanError("STORE_UNAVAILABLE", "تعذّر قراءة حالة الصورة الواقعية. حاول لاحقًا.")
    return rows[0] if rows and isinstance(rows[0], dict) else None


def album_rows(store, project_id, album_id):
    rows = store._request("GET", TABLE + "?project_id=eq." + project_id + "&album_id=eq." + album_id
                          + "&select=" + FIELDS + "&order=album_index.asc&limit=" + str(ALBUM_SIZE))
    if not isinstance(rows, list):
        raise PlanError("STORE_UNAVAILABLE", "تعذّر قراءة حالة الألبوم. حاول لاحقًا.")
    return [r for r in rows if isinstance(r, dict)]


def _lead(store, project_id, album_id):
    return next((r for r in album_rows(store, project_id, album_id) if (r.get("album_index") or 0) == 0), None)


def _record(store, project_id, render_id, event, request_id=None, error_code=None):
    """One move of a render (acs_photoreal_record): «submitted» (fal's request
    id, written once), «uncertain» (sent, fal's answer lost), «succeeded» (the
    stored result), «failed». The row as written, or None when the move does not
    apply (not this member's render, or no longer in a state it moves from)."""
    out = store._request("POST", RECORD_RPC, {"p_project": project_id, "p_render": render_id, "p_event": event,
                                              "p_request_id": request_id, "p_error_code": error_code})
    return out if isinstance(out, dict) and out.get("id") == render_id else None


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
    """This account's own counts of the last 24 hours (acs_photoreal_usage):
    {"account": images, "albums": albums, "videos": videos}, a failed or
    uncertain one not counted. Nothing of any other account, and no spend."""
    out = store._request("POST", USAGE_RPC, {})
    counted = {}
    for name in ("account", "albums", "videos"):
        value = out.get(name) if isinstance(out, dict) else None
        if type(value) is int and value >= 0:
            counted[name] = value
    if "account" not in counted:
        raise PlanError("STORE_UNAVAILABLE", "تعذّر التحقق من حصة الصور الواقعية. حاول لاحقًا.")
    return counted


_USAGE_KEYS = {"image": "account", "album": "albums", "video": "videos"}


def _used(counted, actor_id, kind):
    """This account's count of ``kind`` today, or None when the database cannot say."""
    value = counted.get(_USAGE_KEYS[kind])
    return None if value is None else max(value, LEDGER.account(actor_id, kind))


def _check_limits(actor_id, price, kind="image"):
    """What this process sent, whatever the rows say (a project deleted takes
    its renders with it): the account's own count and the day's spend. The
    database checks its own counts again in acs_photoreal_begin, under one lock
    for every start, and they survive a restart of this process."""
    if LEDGER.account(actor_id, kind) >= daily_limit(kind):
        raise refusal(LIMIT_CODES[kind], kind)
    if LEDGER.spend() + price > daily_cap_usd() + 1e-9:
        _log("warn", "photoreal_daily_cap_reached", spend_usd=round(LEDGER.spend(), 2), source="process")
        raise refusal("PHOTOREAL_DAILY_CAP_REACHED", kind)


def _stale_after(row):
    return ALBUM_STALE_S if kind_of(row) == "album_item" else STALE_S


def _make_room(store, project_id, album_id=None, kind="image"):
    """One job at a time per project (an album's six views are one job): a
    running one refuses, unless every one is past its deadline (released by
    acs_photoreal_release_stale)."""
    rows = store._request("GET", TABLE + "?project_id=eq." + project_id + "&state=eq.RUNNING&select=" + FIELDS
                          + "&limit=" + str(ALBUM_SIZE + 2))
    if not isinstance(rows, list):
        raise PlanError("STORE_UNAVAILABLE", "تعذّر التحقق من الصور الجارية. حاول لاحقًا.")
    others = [r for r in rows if isinstance(r, dict) and not (album_id and r.get("album_id") == album_id)]
    if not others:
        return
    ages = [(_age_s(r), _stale_after(r)) for r in others]
    if all(age is not None and age > limit for age, limit in ages):
        released = store._request("POST", RELEASE_RPC, {"p_project": project_id})
        if type(released) is int and released > 0:
            return
    raise refusal("PHOTOREAL_IN_PROGRESS", kind)


_BEGIN_REFUSALS = frozenset({"PHOTOREAL_INVALID", "PHOTOREAL_ALBUM_CLOSED", "PHOTOREAL_SOURCE_INVALID",
                             "PHOTOREAL_IN_PROGRESS", "PHOTOREAL_DAILY_CAP_REACHED"}) | frozenset(LIMIT_CODES.values())
_ALLOWANCE = {"image": "image", "album_item": "album", "video": "video"}


def _begin(store, project_id, actor_id, render_id, kind, free, **fields):
    """Record a render RUNNING (acs_photoreal_begin): the database writes the
    row for this member, sets its model and price from its own settings,
    counts the account's renders of this kind against ``p_limit`` and the
    platform's spend (the exempt accounts of its own list left out, every
    account counted for at most its allowance) against the day's cap, and
    answers only whether the start fits. ``fields``: lighting, view_source,
    revision, album_id, index, view_name, duration, source_id, end_id.
    Returns (row, created): created False when the render already exists (the
    same start sent again)."""
    message_kind = "video" if kind == "video" else "image"
    payload = {"p_project": project_id, "p_render": render_id, "p_kind": kind,
               "p_lighting": fields.get("lighting"), "p_view_source": fields.get("view_source"),
               "p_revision": fields.get("revision"), "p_album": fields.get("album_id"),
               "p_album_index": fields.get("index"), "p_view_name": fields.get("view_name"),
               "p_duration": fields.get("duration"), "p_source": fields.get("source_id"), "p_end": fields.get("end_id"),
               # The exempt accounts are held to no limit and no cap (as from the designer's free tier).
               "p_limit": None if free else daily_limit(_ALLOWANCE[kind]),
               "p_cap_usd": None if free else daily_cap_usd(),
               # Every account's allowance: no account weighs on the cap for more than it.
               "p_images": per_account_daily(), "p_albums": albums_per_account_daily(),
               "p_videos": videos_per_account_daily()}
    try:
        out = store._request("POST", BEGIN_RPC, payload)
    except PlanError as exc:
        if exc.code == "PHOTOREAL_IN_PROGRESS":       # the database's one-job rule, under concurrency
            raise refusal("PHOTOREAL_IN_PROGRESS", message_kind) from None
        if exc.code == "PROJECT_ACCESS_DENIED":
            raise PlanError("PROJECT_ACCESS_DENIED", "المشروع غير متاح لهذا الحساب.") from None
        _log("error", "photoreal_begin_unrecorded", exc, request_id=render_id, kind=kind)
        raise PlanError("STORE_UNAVAILABLE", "تعذّر تسجيل طلب الصورة الواقعية الآن، فلم يُرسل شيء. حاول بعد قليل.") from None
    refused = out.get("refused") if isinstance(out, dict) else None
    if refused in _BEGIN_REFUSALS:
        if refused == "PHOTOREAL_DAILY_CAP_REACHED":
            _log("warn", "photoreal_daily_cap_reached", source="database")
        raise refusal(refused, message_kind)
    row = out.get("render") if isinstance(out, dict) else None
    if not isinstance(row, dict) or row.get("id") != render_id or row.get("project_id") != project_id:
        raise PlanError("STORE_UNAVAILABLE", "لم يصل تأكيد حفظ طلب الصورة.")
    return row, out.get("created") is True


def _price(row, default):
    """The price the database recorded for the row (its settings), for this
    process's own record."""
    value = row.get("unit_price_usd")
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0 else default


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


def is_mp4(data):
    return len(data) >= 12 and data[4:8] == b"ftyp"


def view(row):
    """A render as the page reads it: never the request id or storage path. An
    UNCERTAIN render (sent, fal's answer lost) is a failed one for the owner:
    it is not counted for the account; only the day's cap still counts it."""
    state, kind = row.get("state"), kind_of(row)
    if state == "UNCERTAIN":
        state = "FAILED"
    code = row.get("error_code") if state == "FAILED" else None
    done = state == "SUCCEEDED" and bool(row.get("result_path"))
    out = {"id": row.get("id"), "kind": kind, "state": state, "lighting": row.get("lighting"),
           "view_source": row.get("view_source"), "revision_id": row.get("revision_id"),
           "created_at": row.get("created_at"), "finished_at": row.get("finished_at"),
           "error_code": code, "error_message": message(code, kind) if state == "FAILED" else None,
           "image": done and kind != "video"}
    if kind == "album_item":
        out.update(album_id=row.get("album_id"), album_index=row.get("album_index"), view_name=row.get("view_name"))
    if kind == "video":
        out.update(video=done, duration_s=row.get("duration_s"), source_render_id=row.get("source_render_id"),
                   end_render_id=row.get("end_render_id"))
    return out


def album_view(rows, album_id):
    """An album as the page reads it: its views in order and where it stands."""
    items = sorted((view(r) for r in rows), key=lambda v: v.get("album_index") or 0)
    states = {v["state"] for v in items}
    state = "RUNNING" if "RUNNING" in states else "SUCCEEDED" if "SUCCEEDED" in states else "FAILED"
    lead = items[0] if items else {}
    return {"id": album_id, "state": state, "size": ALBUM_SIZE, "lighting": lead.get("lighting"),
            "created_at": lead.get("created_at"), "items": items}


def _end(store, project_id, row, code, spent):
    """A render that failed: not counted for its account. ``spent``: fal may
    have taken it, so its price stays in the day's cap: recorded FAILED with
    fal's request id when it is known, UNCERTAIN when it is not (a lost answer;
    durable, so a restart does not forget it). Not ``spent``: fal never took it,
    FAILED and left out of the cap."""
    request_id = row.get("fal_request_id") or _REQUESTS.get(row["id"])
    event = "uncertain" if spent and not request_id else "failed"
    payload = {"state": "UNCERTAIN" if event == "uncertain" else "FAILED", "error_code": code, "finished_at": _now()}
    updated = None
    try:
        updated = _record(store, project_id, row["id"], event,
                          request_id=None if row.get("fal_request_id") or not spent else request_id, error_code=code)
        if updated is None and event == "uncertain":
            # The row has a request id this process did not see: FAILED keeps it, and it counts.
            updated = _record(store, project_id, row["id"], "failed", error_code=code)
    except Exception as exc:
        _log("error", "photoreal_fail_unrecorded", exc, request_id=row["id"], error_code=code)
    LEDGER.failed(_ledger_key(row), spent)
    _REQUESTS.pop(row["id"], None)
    _log("warn", "photoreal_render_failed", request_id=row["id"], error_code=code, kind=kind_of(row),
         uncertain=event == "uncertain")
    return dict(row, **updated) if updated else dict(row, **payload)


def _record_request(store, project_id, row, request_id):
    """fal has the request: keep its id (in memory too, if the row write is lost)."""
    _REQUESTS[row["id"]] = request_id
    update = {"fal_request_id": request_id, "submitted_at": _now()}
    for attempt in range(3):
        try:
            return _record(store, project_id, row["id"], "submitted", request_id=request_id) or dict(row, **update)
        except Exception as exc:
            if attempt == 2:
                # The follower holds the id in memory and still finishes it.
                _log("error", "photoreal_request_id_unrecorded", exc, request_id=row["id"])
            else:
                time.sleep(0.5 * (attempt + 1))
    return dict(row, **update)


# ── start: one image ────────────────────────────────────────────────────────
def _checked(command, allowed, kind="image"):
    if not isinstance(command, dict) or set(command) - (set(allowed) | {"action"}):
        raise refusal("PHOTOREAL_INVALID", kind)
    return command


def _render_id(value, kind="image"):
    if not _uuid_text(value):
        raise refusal("PHOTOREAL_INVALID", kind)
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
    free, price = exempt(actor_id), image_price()
    capture_name = object_name(project_id, render_id, "capture")
    with _START:
        _make_room(store, project_id)
        if not free:
            _check_limits(actor_id, price)
        row, created = _begin(store, project_id, actor_id, render_id, "image", free, lighting=lighting,
                              view_source=source, revision=revision)
        if not created:                                    # written by a twin of this request
            return {"ok": True, "render": view(row)}
        LEDGER.add(render_id, actor_id, _price(row, price), free)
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
    row = _record_request(store, project_id, row, request_id)
    _log("info", "photoreal_render_started", request_id=render_id, lighting=lighting, view_source=source)
    follow_later(store, project_id, row)
    return {"ok": True, "render": view(row)}


# ── «ألبوم صور واقعية»: six views, one job ──────────────────────────────────
def _album_reply(store, project_id, album_id):
    return {"ok": True, "album": album_view(album_rows(store, project_id, album_id), album_id)}


def album(store, project_id, actor_id, command):
    """One view of an album: index 0 opens it (limits for the whole album,
    sent at once); 1-5 join it (stored now, sent with the first render as a
    reference once that one is finished)."""
    key = fal_key()
    command = _checked(command, {"album_id", "render_id", "index", "view", "lighting", "view_source",
                                 "revision_id", "capture_base64"})
    album_id, render_id = _render_id(command.get("album_id")), _render_id(command.get("render_id"))
    index, view_name = command.get("index"), command.get("view")
    lighting, source = command.get("lighting", "day"), command.get("view_source")
    if (type(index) is not int or not 0 <= index < ALBUM_SIZE or view_name not in ALBUM_VIEWS
            or lighting not in LIGHTING or source not in VIEW_SOURCES or album_id == render_id):
        raise refusal("PHOTOREAL_INVALID")
    raw, size = capture(command.get("capture_base64"))
    prior = read(store, project_id, render_id)
    if prior is not None:                                  # the same view, sent again
        if prior.get("album_id") != album_id:
            raise refusal("PHOTOREAL_INVALID")
        return _album_reply(store, project_id, album_id)
    held = paused()
    if held:
        raise refusal(held)
    if index == 0:
        return _album_open(store, project_id, actor_id, key, command, album_id, render_id, view_name, raw, size)
    return _album_join(store, project_id, actor_id, key, album_id, render_id, index, view_name, raw, size)


def _album_open(store, project_id, actor_id, key, command, album_id, render_id, view_name, raw, size):
    lighting, source = command.get("lighting", "day"), command["view_source"]
    revision = known_revision(store, project_id, command.get("revision_id"))
    free, price = exempt(actor_id), image_price()
    capture_name = object_name(project_id, render_id, "capture")
    with _START:
        _make_room(store, project_id)
        if album_rows(store, project_id, album_id):          # an album id is opened once
            raise refusal("PHOTOREAL_INVALID")
        if not free:
            _check_limits(actor_id, album_price(), "album")
        row, created = _begin(store, project_id, actor_id, render_id, "album_item", free, lighting=lighting,
                              view_source=source, revision=revision, album_id=album_id, index=0,
                              view_name=view_name)
        if not created:
            return _album_reply(store, project_id, album_id)
        # The whole album is held against the cap and the account now; its later
        # views are this process's to send.
        _opened(album_id)
        price = _price(row, price)
        for i in range(ALBUM_SIZE):
            LEDGER.add(_slot(album_id, i), actor_id, price, free, kind="album", group=album_id)
    _SIZES[render_id] = size

    def release_rest():
        for i in range(1, ALBUM_SIZE):
            LEDGER.failed(_slot(album_id, i), spent=False)
    with _lock(render_id):
        try:
            _object(store, "POST", capture_name, raw, "image/png")
            url = signed_url(store, capture_name)
        except Exception as exc:
            _log("error", "photoreal_capture_unstored", exc, request_id=render_id)
            _end(store, project_id, row, "PHOTOREAL_STORE_UNAVAILABLE", spent=False)
            release_rest()
            raise refusal("PHOTOREAL_STORE_UNAVAILABLE") from None
        try:
            request_id = submit(key, request_body(url, lighting, size))
        except ProviderError as exc:
            _alert(exc.code, exc.status, "album_submit")
            _end(store, project_id, row, exc.code, spent=exc.uncertain)
            release_rest()
            raise refusal(exc.code) from None
        _record_request(store, project_id, row, request_id)
    _log("info", "photoreal_album_started", request_id=album_id, lighting=lighting, view_source=source)
    follow_album_later(store, project_id, album_id)
    return _album_reply(store, project_id, album_id)


def _album_join(store, project_id, actor_id, key, album_id, render_id, index, view_name, raw, size):
    lead = _lead(store, project_id, album_id)
    if lead is None or lead.get("created_by") != actor_id:
        raise refusal("PHOTOREAL_INVALID")
    age = _age_s(lead)
    if age is None or age > ALBUM_JOIN_S:
        raise refusal("PHOTOREAL_ALBUM_CLOSED")
    capture_name = object_name(project_id, render_id, "capture")
    with _START:
        _make_room(store, project_id, album_id)
        # The view takes the album's time of day, view source and revision (the
        # database copies them from the album's first view); the album was held
        # against the limits when it opened.
        row, created = _begin(store, project_id, actor_id, render_id, "album_item", exempt(actor_id),
                              album_id=album_id, index=index, view_name=view_name)
        if not created:
            return _album_reply(store, project_id, album_id)
    _SIZES[render_id] = size
    with _lock(render_id):
        try:
            _object(store, "POST", capture_name, raw, "image/png")
        except Exception as exc:
            _log("error", "photoreal_capture_unstored", exc, request_id=render_id)
            _end(store, project_id, row, "PHOTOREAL_STORE_UNAVAILABLE", spent=False)
            return _album_reply(store, project_id, album_id)
        try:
            lead = read(store, project_id, lead["id"]) or lead
        except PlanError:
            pass
        if lead.get("state") != "RUNNING":                # the first is done: send this one now
            _send_view(store, project_id, row, key, lead, size)
    follow_album_later(store, project_id, album_id)
    return _album_reply(store, project_id, album_id)


def _opened(album_id):
    now = time.monotonic()
    with _GUARD:
        for old in [a for a, at in _OPENED_ALBUMS.items() if now - at > OPENED_KEEP_S]:
            del _OPENED_ALBUMS[old]
        _OPENED_ALBUMS[album_id] = now


def _album_trusted(store, project_id, row, lead, key):
    """Whether this server opened the album of a later view, so the view may be
    sent at the platform's cost. True when this process opened it through
    album() (the limits and the cap checked). After a restart: True when its
    first view was sent by this server (recorded by the same account with fal's
    request id, which fal knows); False when it cannot have been (an album
    opened by calling the database directly: no request id, or one fal does not
    know); None when fal cannot say now (asked again on the next poll)."""
    album_id = row.get("album_id")
    with _GUARD:
        if album_id in _OPENED_ALBUMS:
            return True
    request_id = lead.get("fal_request_id") if isinstance(lead, dict) else None
    if (not isinstance(request_id, str) or not REQUEST_ID.fullmatch(request_id) or not lead.get("submitted_at")
            or lead.get("created_by") != row.get("created_by") or lead.get("album_id") != album_id
            or (lead.get("album_index") or 0) != 0 or lead.get("state") not in ("SUCCEEDED", "FAILED", "UNCERTAIN")):
        return False
    try:
        status, data = _http("GET", status_url(request_id, MODEL["id"]), headers=_headers(key),
                             timeout=STATUS_TIMEOUT_S, limit=STATUS_MAX_BYTES)
    except Unreachable:
        return None
    if status in (200, 202) and _doc(data).get("status") in ("IN_QUEUE", "IN_PROGRESS", "COMPLETED"):
        _opened(album_id)
        return True
    if status in (400, 404, 410, 422):
        return False
    return None


def _send_view(store, project_id, row, key, lead, size):
    """Send one later view of an album, with the first render as its reference
    when the first succeeded; only a view of an album this server opened
    (_album_trusted), never one of an album opened around it. The row as it
    stands (FAILED when fal refused, or when the album is not the server's)."""
    trusted = _album_trusted(store, project_id, row, lead, key)
    if not trusted:
        age = _age_s(row)
        if trusted is False or (age is not None and age > ALBUM_ITEM_RUN_LIMIT_S):
            _log("warn", "photoreal_album_unverified", request_id=row["id"], album=row.get("album_id"))
            return _end(store, project_id, row, "PHOTOREAL_ALBUM_UNVERIFIED", spent=False)
        return row                                   # fal cannot say now: never sent unchecked
    try:
        url = signed_url(store, row["capture_path"])
        reference = None
        if lead is not None and lead.get("state") == "SUCCEEDED" and lead.get("result_path"):
            reference = signed_url(store, lead["result_path"])
    except Exception as exc:
        _log("error", "photoreal_capture_unsigned", exc, request_id=row["id"])
        return row
    try:
        request_id = submit(key, request_body(url, row["lighting"], size, reference))
    except ProviderError as exc:
        _alert(exc.code, exc.status, "album_submit")
        return _end(store, project_id, row, exc.code, spent=exc.uncertain)
    return _record_request(store, project_id, row, request_id)


def _capture_size(store, project_id, row):
    """The stored capture's size, when this process no longer holds it."""
    size = _SIZES.get(row["id"])
    if size:
        return size
    try:
        return png_size(_object(store, "GET", row["capture_path"]) or b"")
    except Exception:
        return None


def album_status(store, project_id, actor_id, command):
    """Where an album stands; a poll moves on at most ALBUM_POLL_ADVANCE of
    its running views (one bounded call each), the thread the rest."""
    command = _checked(command, {"album_id"})
    album_id = _render_id(command.get("album_id"))
    rows = album_rows(store, project_id, album_id)
    if not rows:
        raise refusal("PHOTOREAL_NOT_FOUND")
    running = sorted((r for r in rows if _live(r)), key=lambda r: _LAST.get(r["id"], 0))
    moved = {}
    for row in running[:ALBUM_POLL_ADVANCE]:
        moved[row["id"]] = advance(store, project_id, row)
    return {"ok": True, "album": album_view([moved.get(r["id"], r) for r in rows], album_id)}


# ── «جولة فيديو»: Kling image-to-video from a finished still ────────────────
def _still(store, project_id, render_id):
    """A finished photoreal still of this project (single or album view)."""
    row = read(store, project_id, render_id)
    if (row is None or row.get("state") != "SUCCEEDED" or kind_of(row) == "video"
            or row.get("result_path") != object_name(project_id, render_id, "render")):
        raise refusal("PHOTOREAL_SOURCE_INVALID", "video")
    return row


def video(store, project_id, actor_id, command):
    key = fal_key("video")
    command = _checked(command, {"render_id", "source_render_id", "end_render_id", "duration"}, "video")
    render_id = _render_id(command.get("render_id"), "video")
    source_id = _render_id(command.get("source_render_id"), "video")
    end_id = command.get("end_render_id")
    if end_id is not None:
        end_id = _render_id(end_id, "video")
    duration = command.get("duration", 5)
    if type(duration) is not int or duration not in VIDEO_DURATIONS or render_id in (source_id, end_id) \
            or end_id == source_id:
        raise refusal("PHOTOREAL_INVALID", "video")
    prior = read(store, project_id, render_id)
    if prior is not None:
        return {"ok": True, "render": view(prior)}
    source = _still(store, project_id, source_id)
    end = _still(store, project_id, end_id) if end_id else None
    held = paused()
    if held:
        raise refusal(held, "video")
    free, price = exempt(actor_id), video_price(duration)
    with _START:
        _make_room(store, project_id, kind="video")
        if not free:
            _check_limits(actor_id, price, "video")
        # The clip takes its still's time of day, view source and revision (the database copies them).
        row, created = _begin(store, project_id, actor_id, render_id, "video", free, duration=duration,
                              source_id=source_id, end_id=end_id)
        if not created:
            return {"ok": True, "render": view(row)}
        LEDGER.add(render_id, actor_id, _price(row, price), free, kind="video")
    try:
        start_url = signed_url(store, source["result_path"])
        end_url = signed_url(store, end["result_path"]) if end else None
    except Exception as exc:
        _log("error", "photoreal_video_source_unsigned", exc, request_id=render_id)
        _end(store, project_id, row, "PHOTOREAL_STORE_UNAVAILABLE", spent=False)
        raise refusal("PHOTOREAL_STORE_UNAVAILABLE", "video") from None
    try:
        request_id = submit(key, video_body(start_url, duration, end_url), VIDEO_MODEL["id"])
    except ProviderError as exc:
        _alert(exc.code, exc.status, "video_submit")
        _end(store, project_id, row, exc.code, spent=exc.uncertain)
        raise refusal(exc.code, "video") from None
    row = _record_request(store, project_id, row, request_id)
    _log("info", "photoreal_video_started", request_id=render_id, duration_s=duration, end_frame=bool(end_id))
    follow_later(store, project_id, row)
    return {"ok": True, "render": view(row)}


# ── following a render until it is stored ───────────────────────────────────
def _doc(data):
    try:
        out = json.loads(data.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return {}
    return out if isinstance(out, dict) else {}


def _model_of(row):
    if kind_of(row) == "video":
        return VIDEO_MODEL["id"]
    return MODEL["id"]


def run_limit(row):
    kind = kind_of(row)
    if kind == "video":
        return VIDEO_RUN_LIMIT_S.get(row.get("duration_s"), VIDEO_RUN_LIMIT_S[VIDEO_DURATIONS[-1]])
    if kind == "album_item" and (row.get("album_index") or 0) > 0:
        return ALBUM_ITEM_RUN_LIMIT_S
    return RUN_LIMIT_S


def _settling(row):
    """An UNCERTAIN render whose request id is known after all (recorded, or
    held by this process): it is settled by fal's answer, as a running one."""
    return row.get("state") == "UNCERTAIN" and bool(row.get("fal_request_id") or _REQUESTS.get(row.get("id")))


def advance(store, project_id, row, force=False):
    """Bring a RUNNING render (or an uncertain one whose request id is known)
    up to date: one bounded call to fal, and the result fetched and stored once
    fal completes. Returns the row as it stands."""
    if not isinstance(row, dict) or not (row.get("state") == "RUNNING" or _settling(row)):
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
            if kind_of(row) == "album_item" and (row.get("album_index") or 0) > 0:
                return _waiting_view(store, project_id, row, age)
            if age is not None and age > START_GRACE_S:
                # Lost track (a restart between fal's answer and its record):
                # it may have been sent, so it stays in the cap, uncertain.
                return _end(store, project_id, row, "PHOTOREAL_FAILED", spent=True)
            return row
        if age is not None and age > run_limit(row):
            _alert("PHOTOREAL_TIMEOUT", stage="run")
            return _end(store, project_id, row, "PHOTOREAL_TIMEOUT", spent=True)
        key = _key()
        if key is None:
            return row                               # closed by the run limit
        model = _model_of(row)
        try:
            status, data = _http("GET", status_url(request_id, model), headers=_headers(key),
                                 timeout=STATUS_TIMEOUT_S, limit=STATUS_MAX_BYTES)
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


def _waiting_view(store, project_id, row, age):
    """A later album view not sent yet: sent once the first view is finished
    (inside this render's lock); never sent past the album's limit."""
    try:
        lead = _lead(store, project_id, row["album_id"])
    except PlanError:
        return row
    if lead is not None and lead.get("state") == "RUNNING":
        if age is not None and age > ALBUM_ITEM_RUN_LIMIT_S:
            return _end(store, project_id, row, "PHOTOREAL_TIMEOUT", spent=False)
        return row
    held = paused()
    if held:
        return _end(store, project_id, row, held, spent=False)
    key = _key()
    size = _capture_size(store, project_id, row) if key else None
    if key is None or size is None:
        if age is not None and age > START_GRACE_S + RUN_LIMIT_S:
            return _end(store, project_id, row, "PHOTOREAL_FAILED", spent=False)
        return row
    return _send_view(store, project_id, row, key, lead, size)


def _collect(store, project_id, row, request_id, key):
    kind = kind_of(row)
    try:
        status, data = _http("GET", result_url(request_id, _model_of(row)), headers=_headers(key),
                             timeout=RESULT_TIMEOUT_S, limit=STATUS_MAX_BYTES)
    except Unreachable:
        return row
    if status == 400 or status == 429:
        return row                                   # still finishing, or busy: the next poll
    if status != 200:
        code = "PHOTOREAL_FAILED" if status == 404 else provider_refusal(status, data)
        _alert(code, status, "result")
        return _end(store, project_id, row, code, spent=True)
    doc = _doc(data)
    if kind == "video":
        found = doc.get("video")
        url = found.get("url") if isinstance(found, dict) else None
        limit, timeout = VIDEO_MAX_BYTES, VIDEO_DOWNLOAD_TIMEOUT_S
    else:
        images = doc.get("images")
        url = images[0].get("url") if isinstance(images, list) and images and isinstance(images[0], dict) else None
        limit, timeout = RESULT_MAX_BYTES, DOWNLOAD_TIMEOUT_S
    if not isinstance(url, str) or not media_url_allowed(url):
        _log("error", "photoreal_result_unusable", request_id=row["id"])
        return _end(store, project_id, row, "PHOTOREAL_FAILED", spent=True)
    try:
        status, body = _http("GET", url, timeout=timeout, limit=limit)
    except Unreachable:
        return row
    if status in (403, 404, 410):
        return _end(store, project_id, row, "PHOTOREAL_FAILED", spent=True)
    if status != 200:
        return row
    if kind == "video":
        media = "video/mp4" if is_mp4(body) else None
    else:
        media = image_media(body)
    if len(body) > limit or media is None:
        _log("error", "photoreal_result_unusable", request_id=row["id"], status=status)
        return _end(store, project_id, row, "PHOTOREAL_FAILED", spent=True)
    name = object_name(project_id, row["id"], result_part(kind))
    try:
        _object(store, "POST", name, body, media if media in ("image/png", "video/mp4") else "application/octet-stream")
    except Exception as exc:
        _log("error", "photoreal_result_unstored", exc, request_id=row["id"])
        return row                                   # stored by a later poll
    try:
        # The database names the stored result itself (<project>/<render>/render or video.mp4).
        updated = _record(store, project_id, row["id"], "succeeded",
                          request_id=None if row.get("fal_request_id") else request_id)
    except Exception as exc:
        _log("error", "photoreal_result_unrecorded", exc, request_id=row["id"])
        return row
    if updated is None:
        return read(store, project_id, row["id"]) or row
    _REQUESTS.pop(row["id"], None)
    _log("info", "photoreal_render_saved", request_id=row["id"], bytes=len(body), kind=kind)
    return dict(row, **updated)


def _sleep(seconds):
    time.sleep(seconds)


def _spawn(target):
    thread = threading.Thread(target=target, name="acs-photoreal", daemon=True)
    thread.start()
    return thread


# A follower stops when the member can no longer read the row (the token or the
# membership is gone), or after this many reads in a row that failed.
_GONE_CODES = frozenset({"PROJECT_ACCESS_DENIED", "PROJECT_NOT_FOUND"})
FOLLOW_READ_FAILURES = 3


def _live(row):
    return isinstance(row, dict) and (row.get("state") == "RUNNING" or _settling(row))


def _stopped(render_id, why):
    """A follower that stops on its own: nothing more is asked of fal for it."""
    _log("warn", "photoreal_follow_stopped", request_id=render_id, reason=why)
    return None


def follow(store, project_id, row):
    """Follow one render or video until it ends or passes its run limit; the
    page's polls may finish it first (they share the per-render lock). It stops
    at once when the row is gone (its project was deleted) or the member can no
    longer read it, and after FOLLOW_READ_FAILURES failed reads in a row: fal is
    never asked again about a result with nowhere to go (None then)."""
    deadline = time.monotonic() + run_limit(row) + 30
    every = VIDEO_FOLLOW_EVERY_S if kind_of(row) == "video" else FOLLOW_EVERY_S
    failures = 0
    while time.monotonic() < deadline:
        _sleep(every)
        try:
            current = read(store, project_id, row["id"])
        except PlanError as exc:
            if exc.code in _GONE_CODES:
                return _stopped(row["id"], "unreadable")
            failures += 1
        except Exception:
            failures += 1
        else:
            failures = 0
        if failures:
            if failures >= FOLLOW_READ_FAILURES:
                return _stopped(row["id"], "unreadable")
            continue                                 # never asks fal without the row as it stands
        if current is None:
            return _stopped(row["id"], "gone")
        if not _live(current):
            return current
        if not current.get("fal_request_id") and _REQUESTS.get(row["id"]):
            current = dict(current, fal_request_id=_REQUESTS[row["id"]])
        try:
            row = advance(store, project_id, current, force=True)
        except Exception as exc:
            _log("error", "photoreal_follow_failed", exc, request_id=row.get("id"))
            row = current
        if not _live(row):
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


def follow_album(store, project_id, album_id):
    """Follow an album's views until each has ended and no more can join; then
    release what was held for views that never came. It stops as follow()
    does when the album is gone or no longer readable."""
    started = time.monotonic()
    deadline = started + ALBUM_ITEM_RUN_LIMIT_S + 60
    rows, failures = [], 0
    try:
        while time.monotonic() < deadline:
            _sleep(FOLLOW_EVERY_S)
            try:
                current = album_rows(store, project_id, album_id)
            except PlanError as exc:
                if exc.code in _GONE_CODES:
                    _stopped(album_id, "unreadable")
                    break
                failures += 1
            except Exception:
                failures += 1
            else:
                failures = 0
            if failures:
                if failures >= FOLLOW_READ_FAILURES:
                    _stopped(album_id, "unreadable")
                    break
                continue
            if not current:                              # its project was deleted
                _stopped(album_id, "gone")
                break
            rows = current
            running = [r for r in rows if _live(r)]
            for row in running:
                if not row.get("fal_request_id") and _REQUESTS.get(row["id"]):
                    row = dict(row, fal_request_id=_REQUESTS[row["id"]])
                try:
                    advance(store, project_id, row, force=True)
                except Exception as exc:
                    _log("error", "photoreal_follow_failed", exc, request_id=row.get("id"))
            if not running and (len(rows) >= ALBUM_SIZE or time.monotonic() - started > ALBUM_JOIN_S):
                break
    finally:
        # The views last seen keep what they hold; the places no view took are released.
        present = {r.get("album_index") for r in rows}
        for i in range(ALBUM_SIZE):
            if i not in present:
                LEDGER.failed(_slot(album_id, i), spent=False)
        _FOLLOWING.discard(album_id)
    return rows


def follow_album_later(store, project_id, album_id):
    if album_id in _FOLLOWING:
        return None
    _FOLLOWING.add(album_id)
    try:
        return _spawn(lambda: follow_album(store, project_id, album_id))
    except Exception as exc:
        _FOLLOWING.discard(album_id)
        _log("error", "photoreal_follow_unstarted", exc, request_id=album_id)
        return None


# ── the other actions ───────────────────────────────────────────────────────
def status(store, project_id, actor_id, command):
    command = _checked(command, {"render_id"})
    row = read(store, project_id, _render_id(command.get("render_id")))
    if row is None:
        raise refusal("PHOTOREAL_NOT_FOUND")
    return {"ok": True, "render": view(advance(store, project_id, row))}


def listing(store, project_id, actor_id, command):
    """The project's renders, albums and videos, newest first, with what the
    buttons need: the service on or off, the prices, and what the account has
    left today of each kind."""
    _checked(command, set())
    rows = store._request("GET", TABLE + "?project_id=eq." + project_id + "&select=" + FIELDS
                          + "&order=created_at.desc&limit=60")
    if not isinstance(rows, list):
        raise PlanError("STORE_UNAVAILABLE", "تعذّر قراءة الصور التخيلية. حاول لاحقًا.")
    free, enabled = exempt(actor_id), configured()
    out = {"ok": True, "enabled": enabled, "unlimited": free, "per_day": per_account_daily(), "remaining": None,
           "albums_per_day": albums_per_account_daily(), "albums_remaining": None,
           "videos_per_day": videos_per_account_daily(), "videos_remaining": None,
           "prices": prices(), "album_views": list(ALBUM_VIEWS), "video_durations": list(VIDEO_DURATIONS),
           "video_end_frame": True, "renders": [view(r) for r in rows if isinstance(r, dict)]}
    if enabled and not free:
        try:
            counted = usage(store)
        except PlanError:
            counted = None
        if counted is not None:
            for kind, field in (("image", "remaining"), ("album", "albums_remaining"), ("video", "videos_remaining")):
                used = _used(counted, actor_id, kind)
                if used is None:
                    continue
                left = max(0, daily_limit(kind) - used)
                # 100 a day or more: nothing to tell while some are left, but a spent day
                # still reads 0, so the page stops the button (review 2026-11-30 #4).
                if told_daily_limit(kind) is not None or left == 0:
                    out[field] = left
    return out


def file(store, project_id, actor_id, command):
    import acs_designer_workspace as DW
    command = _checked(command, {"render_id"})
    render_id = _render_id(command.get("render_id"))
    row = read(store, project_id, render_id)
    kind = kind_of(row)
    name = object_name(project_id, render_id, result_part(kind))
    if row is None or row.get("state") != "SUCCEEDED" or row.get("result_path") != name:
        raise refusal("PHOTOREAL_NOT_FOUND", kind)
    try:
        data = _object(store, "GET", name)
    except DW.StoredMissing:
        raise refusal("PHOTOREAL_NOT_FOUND", kind) from None
    media = ("video/mp4" if is_mp4(data) else None) if kind == "video" else image_media(data)
    return {"ok": True, "media_type": media or "application/octet-stream",
            "data_base64": base64.b64encode(data).decode("ascii"), "render": view(row)}


ACTIONS = {"start": start, "status": status, "list": listing, "file": file, "album": album,
           "album_status": album_status, "video": video}


def handle(store, project_id, actor_id, command):
    """One action of /v1/projects/<id>/workspace/photoreal."""
    action = command.get("action") if isinstance(command, dict) else None
    if action not in ACTIONS:
        raise PlanError("PLAN_COMMAND_NOT_SUPPORTED", "الأمر غير مدعوم للصور الواقعية.")
    return ACTIONS[action](store, project_id, actor_id, command)
