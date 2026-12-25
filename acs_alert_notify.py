"""Operator alerts reach the owner at once (owner 2026-12-09: «وين يجيني التنبيه»).

The scheduled uptime workflow (.github/workflows/uptime-alert.yml) asks /health for
alerts and opens a GitHub issue the owner is mailed, but GitHub runs a schedule
when it can: 23 runs in the ten days to 2026-12-09, about two a day instead of
every ten minutes. An AI credit that ran out could reach the owner half a day late.

With ACS_ALERT_GITHUB_TOKEN set on Render (a fine-grained token the owner makes
for this repository only, with Issues read and write; nobody else sees it), the
server opens that same acs-alert issue itself the moment it classifies a refusal
only the owner can fix: GitHub mails him and its app shows it. When an alert issue
is already open the alert is added to it as a comment. Without the token nothing
is sent and the workflow stays the way.

At most one message per code every NOTIFY_EVERY_S from this process. A message
carries the code, what it means and what to do, and the time: never a user's
text, the provider's text or a key. It is sent from a background thread; a
failure is logged at warning level with its status, kept for the admin page,
and never raised.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

TOKEN_ENV = "ACS_ALERT_GITHUB_TOKEN"
REPO_ENV = "ACS_ALERT_GITHUB_REPO"
DEFAULT_REPO = "NAIFMUSFER/AI-Instruction"
LABEL = "acs-alert"
API = "https://api.github.com"
NOTIFY_EVERY_S = 6 * 3600
TIMEOUT_S = 15
TEST_CODE = "ACS_ALERT_TEST"
_REPO = re.compile(r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$")

# What each code means for the owner and what to do. Only these are sent at once:
# a busy or slow provider passes by itself and stays on /health and the admin page.
EXPLAIN = {
    "DESIGNER_PROVIDER_CREDIT": "نفد رصيد Anthropic: المصمم الذكي يرفض التصاميم الجديدة. اشحن الرصيد من صفحة Billing في Claude Console.",
    "DESIGNER_PROVIDER_LIMIT": "بلغ حساب Anthropic حد الإنفاق الشهري الذي ضبطته: المصمم الذكي متوقف. ارفع الحد من صفحة Limits في Claude Console.",
    "DESIGNER_NOT_CONFIGURED": "مفتاح Anthropic للمصمم الذكي مرفوض أو غير مضبوط في Render.",
    "ACS_UPSTREAM_BILLING": "نفد رصيد مزوّد الذكاء الاصطناعي: التوليد السريع والتعديل بالمحادثة متوقفان. اشحن الرصيد من صفحة Billing في Claude Console.",
    "ACS_PROVIDER_LIMIT": "بلغ حساب مزوّد الذكاء الاصطناعي حد الإنفاق الذي ضبطته: التوليد متوقف. ارفع الحد من صفحة Limits في Claude Console.",
    "ACS_UPSTREAM_AUTH": "رفض مزوّد الذكاء الاصطناعي المفتاح: التوليد السريع والتعديل بالمحادثة متوقفان. "
                         "راجع المفتاح في حساب المزوّد، وإن أُلغي فأنشئ غيره وضعه في متغيرات Render.",
    "ACS_UPSTREAM_PERMISSION": "لا يسمح حساب مزوّد الذكاء الاصطناعي لهذا المفتاح بالنموذج المضبوط: التوليد السريع والتعديل بالمحادثة "
                               "متوقفان. راجع صلاحيات المفتاح في حساب المزوّد.",
    "ACS_UPSTREAM_MODEL_REJECTED": "لا يعرف مزوّد الذكاء الاصطناعي اسم النموذج المضبوط في Render: التوليد السريع والتعديل بالمحادثة "
                                   "متوقفان. صحّح الاسم في متغيرات Render.",
    "PHOTOREAL_PROVIDER_CREDIT": "نفد رصيد fal.ai: الصور الواقعية متوقفة. اشحن الرصيد من صفحة Billing في fal.ai.",
    "PHOTOREAL_PROVIDER_KEY": "مفتاح fal.ai (FAL_KEY) مرفوض: الصور الواقعية متوقفة.",
    "DESIGNER_DAILY_CAP_REACHED": "بلغت تكلفة تصاميم آخر 24 ساعة السقف اليومي الذي حددته: التصاميم الجديدة مرفوضة حتى تنخفض. لرفعه غيّر ACS_DESIGNER_DAILY_CAP_CENTS في Render (بالسنت).",
    "ACS_SIGNUP_DAY_FULL": "بلغت الحسابات الجديدة بالبريد حدّها اليومي (200 ما لم تغيّره)، فتوقف إنشاؤها 24 ساعة. قد يكون إقبالًا حقيقيًا أو من يفتح حسابات وهمية: راجع الحسابات الجديدة في صفحة الإدارة. لرفع الحد غيّر ACS_SIGNUPS_DAY في Render.",
    "DATABASE_UPDATE_MISSING": "الخادم المنشور يطلب من قاعدة البيانات شيئًا غير موجود فيها: لم يُطبَّق تحديث قاعدة البيانات (ملفات "
                               "supabase/migrations) قبل النشر، فتفشل بعض طلبات العملاء. سطر ACS_ALERT في سجل Render يسمّي "
                               "الناقص. طبّق التحديث، أو أعد النسخة السابقة من الخادم.",
    "DESIGNER_LIST_INCOMPLETE": "تعذّر على الخادم قراءة قائمة تصاميم اليوم من Anthropic، فأوقف التصاميم الجديدة احتياطًا حتى يعرف ما أُنفق.",
    "DESIGNER_REPLY_CUT": "توقف تصميم قبل أن يكتمل لأن المبنى أكبر من حد الطول المضبوط للطلب الواحد. لم يُحتسب "
                          "عليه، لكن تكلفته دُفعت. إن تكرر فارفع الحد (DESIGN_OUTPUT_TOKENS في acs_openai.py).",
    "TEXT_SERVICE_REFUSED": "رفضت خدمة OpenAI مفتاحنا أو رصيدنا: التصاميم والتوليد السريع والتعديل بالكتابة تنتقل إلى الطريق "
                            "الاحتياطي الأبطأ والأغلى، أو تتعطل. راجع الرصيد والمفتاح في حساب OpenAI، ثم المتغير OPENAI_API_KEY في Render.",
    "TEXT_SERVICE_FULL": "رفضت خدمة OpenAI طلباتنا مرات متتالية بسبب الازدحام أو حد عدد الطلبات: تنتقل الطلبات إلى الطريق "
                         "الاحتياطي الأبطأ والأغلى. إن استمر ذلك فراجع حدود الاستخدام (Limits) في حساب OpenAI.",
    TEST_CODE: "تنبيه تجربة أرسلته من صفحة الإدارة: وصولك هذا الإيميل يعني أن التنبيه الفوري يعمل. أغلق هذا البلاغ.",
}
NOTIFY_CODES = frozenset(EXPLAIN) - {TEST_CODE}

_LOCK = threading.Lock()
_SENT = {}
_STATUS = {"state": "idle", "at": None, "code": None, "error": None}


class NotifyError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def token():
    value = str(os.environ.get(TOKEN_ENV, "") or "").strip()
    return value if 20 <= len(value) <= 512 and not any(c.isspace() for c in value) else None


def repo():
    value = str(os.environ.get(REPO_ENV, "") or "").strip() or DEFAULT_REPO
    return value if _REPO.match(value) else None


def configured():
    return token() is not None and repo() is not None


def _saudi(when):
    return (when.astimezone(timezone.utc) + timedelta(hours=3)).strftime("%Y-%m-%d %H:%M") + " بتوقيت السعودية"


def message(code, when=None):
    """(title, body) of the issue or comment for ``code``: fixed words only."""
    when = when or datetime.now(timezone.utc)
    words = EXPLAIN.get(code, "تنبيه تشغيل.")
    title = "تنبيه تشغيل ACS: " + _saudi(when)
    body = (words + "\n\nالرمز: " + code + " — الوقت: " + _saudi(when) +
            "\n\nأرسله الخادم فور حدوثه (acs_alert_notify.py). يغلق الفحص الآلي هذا البلاغ حين يعود كل شيء سليمًا.")
    return title, body


def _call(method, path, payload=None, opener=None):
    request = urllib.request.Request(API + path, method=method, headers={
        "Authorization": "Bearer " + (token() or ""), "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "acs-alert/1.0",
        "Content-Type": "application/json"},
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None)
    try:
        with (opener or urllib.request.urlopen)(request, timeout=TIMEOUT_S) as response:
            status, raw = int(response.status), response.read(65536)
    except urllib.error.HTTPError as exc:
        raise NotifyError("GITHUB_%d" % int(exc.code)) from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise NotifyError("GITHUB_UNREACHABLE") from None
    if not 200 <= status < 300:
        raise NotifyError("GITHUB_%d" % status)
    try:
        return json.loads(raw.decode("utf-8")) if raw else None
    except (ValueError, UnicodeDecodeError):
        raise NotifyError("GITHUB_UNREADABLE") from None


def send(code, when=None, opener=None):
    """Opens the acs-alert issue, or comments on the one already open; its link."""
    if not configured():
        raise NotifyError("ALERT_NOTICE_OFF")
    title, body = message(code, when)
    base = "/repos/" + repo()
    found = _call("GET", base + "/issues?labels=" + LABEL + "&state=open&per_page=1", opener=opener)
    issue = found[0] if isinstance(found, list) and found and isinstance(found[0], dict) else None
    if issue and isinstance(issue.get("number"), int):
        _call("POST", base + "/issues/%d/comments" % issue["number"], {"body": body}, opener=opener)
        return issue.get("html_url")
    made = _call("POST", base + "/issues", {"title": title, "body": body, "labels": [LABEL]}, opener=opener)
    return made.get("html_url") if isinstance(made, dict) else None


def _note(state, code, error=None):
    with _LOCK:
        _STATUS.update(state=state, at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                       code=code, error=error)


def _run(code, opener=None):
    try:
        send(code, opener=opener)
    except NotifyError as exc:
        _note("failed", code, exc.code)
        try:
            from acs_logging import LOG
            LOG.warn("alert_notice_failed", error_code=exc.code, alert=code)
        except Exception:                                       # noqa: BLE001
            pass
        return False
    except Exception:                                           # noqa: BLE001
        _note("failed", code, "ALERT_NOTICE_ERROR")
        return False
    _note("sent", code)
    return True


def notify(code, now=None, background=True, opener=None):
    """Sends ``code`` to the owner when it is one to act on, the token is set and
    it was not sent in the last NOTIFY_EVERY_S. True when a message was started."""
    code = str(code)
    if code not in NOTIFY_CODES or not configured():
        return False
    now = time.time() if now is None else now
    with _LOCK:
        last = _SENT.get(code)
        if last is not None and 0 <= now - last < NOTIFY_EVERY_S:
            return False
        _SENT[code] = now
    if background:
        threading.Thread(target=_run, args=(code, opener), name="acs-alert-notice", daemon=True).start()
    else:
        _run(code, opener)
    return True


def send_test(opener=None):
    """The admin page's «أرسل تنبيه تجربة»: (link, None) or (None, error code)."""
    if not configured():
        return None, "ALERT_NOTICE_OFF"
    try:
        link = send(TEST_CODE, opener=opener)
    except NotifyError as exc:
        _note("failed", TEST_CODE, exc.code)
        return None, exc.code
    _note("sent", TEST_CODE)
    return (link if isinstance(link, str) and link.startswith("https://github.com/") else None), None


def status():
    with _LOCK:
        out = dict(_STATUS)
    out["configured"] = configured()
    return out


def reset():
    with _LOCK:
        _SENT.clear()
        _STATUS.update(state="idle", at=None, code=None, error=None)
