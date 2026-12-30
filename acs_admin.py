"""The owner's private admin page (public/admin/): what is left of the Anthropic
balance, and the details behind it.

Who may see it: a signed-in Supabase account (the session the workspace routes
verify, acs_auth.authorize_asgi) whose id is in ACS_ADMIN_USER_IDS. The list
holds account ids only: «*» and anything that is not an id are ignored, so the
designer's «*» (ACS_DESIGNER_USER_IDS) can never open this page, and an empty
list opens it to nobody. Every admin route answers 404 to everyone else, signed
in or not, as the /admin/designer routes do without their token. The database
half of the report (public.acs_admin_report) checks its own list
(acs_private.acs_admin_accounts), because the database cannot read Render's
environment and a member's token can call it directly.

What is left of the balance: Anthropic has no API for it. The owner enters the
balance the Console shows and when he read it (acs_private.acs_anthropic_balance);
remaining = that balance - the cost the Cost API reports since then. It is an
estimate and the page says so with the time of the report's last refresh: the
report lands 4-24 hours late (data_refreshed_at), and its amounts are after
discounts and before credits.

The Cost API needs an Admin key (sk-ant-admin..., ACS_ANTHROPIC_ADMIN_KEY) or a
key scoped to the organization, not the generation key. It is never returned,
logged or put in an error: a refusal leaves this module as a fixed code.

Where the Usage and Cost Analytics API is not available to the organization
(it answers 404), the legacy cost report (/v1/organizations/cost_report, daily
buckets only) is read instead, as Anthropic's docs advise. That report has no
today until the UTC day ends, and "since the balance" starts at the start of
the day the balance was read, so the page says the report is daily.

The journey («رحلة المستخدم», review finding 22): for the last 7 and 30 days,
per surface, the distinct anonymous ids that reached each step of the way
(acs_journey), the conversion from the step before, and the most frequent
failure codes, read through public.acs_admin_journey (the same admin list), and
whether this process can write the steps (its write key, never shown).

Transport: raw HTTPS through httpx, as acs_agent_designer. The production SDK
(anthropic==0.125.0, pinned with hashes since FB-15) serves the generation path;
this read-only report keeps its own small client so it never depends on that pin.
"""
from __future__ import annotations

import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

import acs_agent_designer as D
import acs_alert_notify as NOTIFY
import acs_design_library as LIBRARY
import acs_designer_workspace as W
import acs_journey as JOURNEY
import acs_photoreal as P
import acs_spend_ledger as SPEND
from acs_plan_review import PlanError

ADMIN_ENV = "ACS_ADMIN_USER_IDS"
KEY_ENV = "ACS_ANTHROPIC_ADMIN_KEY"
BILLING_URL = "https://platform.claude.com/settings/billing"
ADMIN_KEYS_URL = "https://platform.claude.com/keys/admin-keys"
ORG_SETTINGS_URL = "https://platform.claude.com/settings/organization"
MIGRATION = "supabase/migrations/20261207120000_acs_admin_page.sql"

# ── who ─────────────────────────────────────────────────────────────────────
_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def admin_ids():
    """The account ids in ACS_ADMIN_USER_IDS; «*» and anything else is ignored."""
    raw = os.environ.get(ADMIN_ENV, "")
    return frozenset(v for v in (p.strip().lower() for p in raw.split(",")) if _UUID.match(v))


def is_admin(actor_id):
    return isinstance(actor_id, str) and actor_id.lower() in admin_ids()


async def _discard(message):
    """authorize_asgi answers a refusal itself; the admin routes answer 404 instead."""
    return None


async def admin_actor(scope):
    """The verified account id of an admin, else None (no session, a session that
    does not verify, an account not listed, or an empty list)."""
    if not admin_ids():
        return None
    import acs_auth as AUTH
    if not await AUTH.authorize_asgi(scope, _discard):
        return None
    actor = (scope.get("state") or {}).get("authenticated_user_id")
    return actor if is_admin(actor) else None


# ── the Cost API ────────────────────────────────────────────────────────────
# GET /v1/organizations/analytics/cost (Admin key; beta header below). Without
# time_bucket_width each request returns one row per group over its range, both
# ends rounded down to the hour; a range is at most 31 days, starts on or after
# 2026-01-01 and within the last 365 days. Rows page with has_more/next_page; an
# expired cursor answers 410 and the listing starts again from its first page.
COST_PATH = "/v1/organizations/analytics/cost"
COST_BETA = "analytics-usage-cost-2026-08-24"
COST_EARLIEST = datetime(2026, 1, 1, tzinfo=timezone.utc)
COST_LOOKBACK = timedelta(days=365)
COST_SPAN = timedelta(days=31)
PAGE_LIMIT = 1000
MAX_PAGES = 20
MAX_RESTARTS = 2
TIMEOUT_S = 30.0
CACHE_S = 600            # one range is asked again after 10 minutes
FAILURE_CACHE_S = 60
MIN_INTERVAL_S = 60      # the Cost API is asked at most about once a minute
MAX_CENTS = Decimal(10) ** 15   # no row is larger: anything past it is not a real amount

# The legacy cost report: GET /v1/organizations/cost_report, no beta header,
# daily buckets only (each UTC day once it has ended, empty days included), at
# most 31 buckets a page, rows {amount, currency, model, ...} grouped by
# description. Read when the analytics endpoint answers 404, and for six hours
# after that without asking the analytics endpoint again.
LEGACY_COST_PATH = "/v1/organizations/cost_report"
LEGACY_PAGE_LIMIT = 7
ANALYTICS_MISSING_S = 6 * 3600
_ANALYTICS = {"missing_until": None}

COST_MESSAGES = {
    "ADMIN_KEY_MISSING": "مفتاح المدير غير مضبوط: أنشئ مفتاح Admin في Claude Console ثم أضفه في Render باسم ACS_ANTHROPIC_ADMIN_KEY.",
    "ADMIN_KEY_REJECTED": "رفضت Anthropic مفتاح المدير. أنشئ مفتاح Admin جديدًا في Claude Console وضعه في Render.",
    "ADMIN_COST_UNAVAILABLE": ("ردّت Anthropic بأن تقريري التكلفة (الجديد واليومي القديم) غير متاحين لهذا المفتاح. "
                               "الأضمن مفتاح Admin تنشئه من صفحة Admin keys في Claude Console (يبدأ بـ sk-ant-admin01-) "
                               "وتضعه في Render باسم ACS_ANTHROPIC_ADMIN_KEY، وإن كان حسابك فرديًا فأنشئ منظمة من إعدادات المنظمة أولًا."),
    "ADMIN_COST_BUSY": "خدمة التقارير في Anthropic مشغولة الآن. حاول بعد دقيقة.",
    "ADMIN_COST_UPSTREAM": "تعذّر قراءة تقرير التكلفة من Anthropic. حاول لاحقًا.",
    "ADMIN_COST_UNREACHABLE": "تعذّر الوصول إلى Anthropic. حاول لاحقًا.",
    "ADMIN_COST_PAGING": "تقرير التكلفة أطول من المتوقع ولم يكتمل. حاول لاحقًا.",
    "ADMIN_COST_THROTTLED": "طُلب التقرير قبل أقل من دقيقة؛ يُحدَّث بعد قليل.",
}


class CostError(Exception):
    """A fixed code only: never the key, the provider's text or its body."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


class _CursorExpired(Exception):
    pass


def admin_key():
    """The Admin key, or None. Never logged, returned or sent anywhere but Anthropic."""
    value = os.environ.get(KEY_ENV, "").strip()
    return value if value and not any(c.isspace() for c in value) and len(value) <= 512 else None


def _floor_hour(at):
    return at.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)


def _iso(at):
    return at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_time(value):
    if not isinstance(value, str) or not value:
        return None
    try:
        at = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)


def earliest_start(now):
    """The first hour the Cost API accepts as a start at ``now``."""
    floor = _floor_hour(now - COST_LOOKBACK) + timedelta(hours=1)
    return max(COST_EARLIEST, floor)


def spans(start, end, now=None):
    """[start, end) as the hour-aligned ranges of at most 31 days the API takes,
    the start held at earliest_start; empty when nothing whole is left."""
    now = now or datetime.now(timezone.utc)
    start = max(_floor_hour(start), earliest_start(now))
    end = _floor_hour(end)
    out = []
    while start < end:
        stop = min(start + COST_SPAN, end)
        out.append((start, stop))
        start = stop
    return out


def cents(value):
    """The API's amount (a decimal string, in cents) as a Decimal."""
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise CostError("ADMIN_COST_UPSTREAM")
    try:
        amount = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise CostError("ADMIN_COST_UPSTREAM") from None
    if not amount.is_finite() or amount < 0 or amount > MAX_CENTS:
        raise CostError("ADMIN_COST_UPSTREAM")
    return amount


def _model(row):
    group = row.get("group") if isinstance(row.get("group"), dict) else {}
    name = group.get("model")
    return name if isinstance(name, str) and 0 < len(name) <= 120 else "other"


class CostClient:
    """The Cost API with the Admin key. ``transport`` lets tests answer offline."""

    def __init__(self, key=None, transport=None):
        key = key or admin_key()
        if not key:
            raise CostError("ADMIN_KEY_MISSING")
        import httpx
        self._error = httpx.HTTPError
        self._http = httpx.Client(base_url=D.API, timeout=TIMEOUT_S, transport=transport,
                                  headers={"x-api-key": key, "anthropic-version": D.API_VERSION})
        self.daily = False             # True once this client reads the legacy daily report

    def _get(self, params, path=COST_PATH):
        headers = {"anthropic-beta": COST_BETA} if path == COST_PATH else {}
        try:
            r = self._http.get(path, params=params, headers=headers)
        except self._error:
            raise CostError("ADMIN_COST_UNREACHABLE") from None
        status = r.status_code
        if status == 410:
            raise _CursorExpired()
        if status in (401, 403):
            raise CostError("ADMIN_KEY_REJECTED")
        if status == 404:
            raise CostError("ADMIN_COST_UNAVAILABLE")
        if status in (429, 529):
            raise CostError("ADMIN_COST_BUSY")
        if status >= 400:
            raise CostError("ADMIN_COST_UPSTREAM")
        try:
            body = r.json()
        except ValueError:
            raise CostError("ADMIN_COST_UPSTREAM") from None
        if not isinstance(body, dict) or not isinstance(body.get("data") or [], list):
            raise CostError("ADMIN_COST_UPSTREAM")
        return body

    def window(self, start, end):
        """({model: cents}, data_refreshed_at) of one range of at most 31 days."""
        for _ in range(MAX_RESTARTS + 1):
            by_model, refreshed, cursor = {}, None, None
            try:
                for _page in range(MAX_PAGES):
                    params = [("starting_at", _iso(start)), ("ending_at", _iso(end)),
                              ("group_by[]", "model"), ("limit", str(PAGE_LIMIT))]
                    if cursor:
                        params.append(("page", cursor))
                    body = self._get(params)
                    for row in body.get("data") or []:
                        if not isinstance(row, dict) or not isinstance(row.get("cost"), dict):
                            raise CostError("ADMIN_COST_UPSTREAM")
                        cost = row["cost"]
                        if cost.get("currency") not in (None, "USD"):
                            raise CostError("ADMIN_COST_UPSTREAM")
                        name = _model(row)
                        by_model[name] = by_model.get(name, Decimal(0)) + cents(cost.get("amount"))
                    refreshed = _parse_time(body.get("data_refreshed_at")) or refreshed
                    if not body.get("has_more"):
                        return by_model, refreshed
                    cursor = body.get("next_page")
                    if not isinstance(cursor, str) or not cursor:
                        raise CostError("ADMIN_COST_UPSTREAM")
                raise CostError("ADMIN_COST_PAGING")
            except _CursorExpired:
                continue                       # the cursor expired: from the first page again
        raise CostError("ADMIN_COST_PAGING")

    def day_window(self, start, end):
        """({model: cents}, end of the last day reported) of whole UTC days
        [start, end), at most 31, from the legacy daily cost report."""
        for _ in range(MAX_RESTARTS + 1):
            by_model, refreshed, cursor = {}, None, None
            try:
                for _page in range(MAX_PAGES):
                    params = [("starting_at", _iso(start)), ("ending_at", _iso(end)), ("bucket_width", "1d"),
                              ("group_by[]", "description"), ("limit", str(LEGACY_PAGE_LIMIT))]
                    if cursor:
                        params.append(("page", cursor))
                    body = self._get(params, LEGACY_COST_PATH)
                    for bucket in body.get("data") or []:
                        if not isinstance(bucket, dict) or not isinstance(bucket.get("results") or [], list):
                            raise CostError("ADMIN_COST_UPSTREAM")
                        for row in bucket.get("results") or []:
                            if not isinstance(row, dict) or row.get("currency") not in (None, "USD"):
                                raise CostError("ADMIN_COST_UPSTREAM")
                            name = _model({"group": row})
                            by_model[name] = by_model.get(name, Decimal(0)) + cents(row.get("amount"))
                        ended = _parse_time(bucket.get("ending_at"))
                        if ended is not None and ended <= end and (refreshed is None or ended > refreshed):
                            refreshed = ended
                    if not body.get("has_more"):
                        return by_model, refreshed
                    cursor = body.get("next_page")
                    if not isinstance(cursor, str) or not cursor:
                        raise CostError("ADMIN_COST_UPSTREAM")
                raise CostError("ADMIN_COST_PAGING")
            except _CursorExpired:
                continue
        raise CostError("ADMIN_COST_PAGING")

    def _total(self, parts, first):
        by_model, refreshed = {}, None
        for part, at in parts:
            for name, amount in part.items():
                by_model[name] = by_model.get(name, Decimal(0)) + amount
            if at is not None and (refreshed is None or at > refreshed):
                refreshed = at
        return {"by_model": by_model, "total": sum(by_model.values(), Decimal(0)), "refreshed_at": refreshed,
                "daily": self.daily, "from": first}

    def cost(self, start, end, now=None):
        """{"by_model", "total", "refreshed_at", "daily", "from"} of [start, end):
        the analytics endpoint by hour in its 31-day ranges, or, where it is not
        available to the organization, the legacy report by whole UTC days."""
        now = now or datetime.now(timezone.utc)
        if not self.daily and analytics_missing():
            self.daily = True
        if not self.daily:
            try:
                first = max(_floor_hour(start), earliest_start(now))
                return self._total([self.window(a, b) for a, b in spans(start, end, now)], first)
            except CostError as exc:
                if exc.code != "ADMIN_COST_UNAVAILABLE":
                    raise
                mark_analytics_missing()
                self.daily = True
        first = max(_floor_day(start), _ceil_day(earliest_start(now)))
        return self._total([self.day_window(a, b) for a, b in day_spans(start, end, now)], first)


def _floor_day(at):
    return _floor_hour(at).replace(hour=0)


def _ceil_day(at):
    day = _floor_day(at)
    return day if day == at else day + timedelta(days=1)


def day_spans(start, end, now=None):
    """[start, end) as whole UTC days in ranges of at most 31 days, the start
    held at earliest_start; empty when no whole day is left."""
    now = now or datetime.now(timezone.utc)
    start = max(_floor_day(start), _ceil_day(earliest_start(now)))
    end = _floor_day(end)
    out = []
    while start < end:
        stop = min(start + COST_SPAN, end)
        out.append((start, stop))
        start = stop
    return out


def analytics_missing():
    until = _ANALYTICS["missing_until"]
    return until is not None and time.monotonic() < until


def mark_analytics_missing():
    _ANALYTICS["missing_until"] = time.monotonic() + ANALYTICS_MISSING_S


# One cache for the ranges asked (key: start and end hours), one upstream read at a time.
_COST_CACHE: dict = {}
_COST_LOCK = threading.Lock()
_LAST_FETCH = {"at": None}


def _range_key(start, end):
    return (_iso(_floor_hour(start)), _iso(_floor_hour(end)))


def _fetch(client, key, start, end, now, clock):
    """One range from the API into the cache (10 minutes; a failure 1 minute)."""
    try:
        value = client().cost(start, end, now)
    except CostError as exc:
        _COST_CACHE[key] = (clock + FAILURE_CACHE_S, exc)
        return exc
    _COST_CACHE[key] = (clock + CACHE_S, value)
    return value


def clear_cache():
    with _COST_LOCK:
        _COST_CACHE.clear()
        _LAST_FETCH["at"] = None
        _ANALYTICS["missing_until"] = None
    with _DESIGNER_LOCK:
        _DESIGNER_CACHE.clear()


def _money(amount):
    """Cents (Decimal or int) as a JSON number, to the hundredth of a cent."""
    return float(Decimal(amount).quantize(Decimal("0.0001")))


def _models(by_model):
    rows = sorted(by_model.items(), key=lambda kv: (-kv[1], kv[0]))
    return [{"model": name, "cents": _money(amount)} for name, amount in rows]


def _cost_error(exc):
    out = {"code": exc.code, "message": COST_MESSAGES.get(exc.code, COST_MESSAGES["ADMIN_COST_UPSTREAM"])}
    if getattr(exc, "retry_after_s", None):
        out["retry_after_s"] = exc.retry_after_s
    return out


def remaining_estimate(balance_cents, since_cents):
    """The balance the owner entered less the cost reported since he read it."""
    return Decimal(int(balance_cents)) - Decimal(since_cents)


def anthropic_section(balance, now, *, fresh=False, transport=None):
    """The balance the owner entered, the cost since then and today and this
    month by model (UTC, up to the report's refresh), and the estimate."""
    out = {"key_set": admin_key() is not None, "billing_url": BILLING_URL, "admin_keys_url": ADMIN_KEYS_URL,
           "org_settings_url": ORG_SETTINGS_URL, "balance": None, "today": None, "month": None, "since": None,
           "remaining_cents": None, "refreshed_at": None, "daily": False, "errors": []}
    as_of = None
    if isinstance(balance, dict) and isinstance(balance.get("cents"), int):
        as_of = _parse_time(balance.get("as_of"))
        if as_of is not None:
            out["balance"] = {"cents": balance["cents"], "as_of": _iso(as_of),
                              "updated_at": balance.get("updated_at")}
    if not out["key_set"]:
        out["errors"].append(_cost_error(CostError("ADMIN_KEY_MISSING")))
        return out

    made = []

    def client():
        if not made:
            made.append(CostClient(transport=transport))
        return made[0]

    day = now.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    month = day.replace(day=1)
    asks = [("month", month), ("today", day)]
    if as_of is not None:
        asks.append(("since", as_of))
    refreshed = None
    with _COST_LOCK:
        clock = time.monotonic()
        keys = {name: _range_key(start, now) for name, start in asks}
        current = {name: _COST_CACHE.get(key) for name, key in keys.items()}
        missing = {name for name, hit in current.items()
                   if fresh or hit is None or hit[0] <= clock}
        # The API is asked at most once a minute, all missing ranges together.
        last = _LAST_FETCH["at"]
        throttled = bool(missing) and last is not None and clock - last < MIN_INTERVAL_S
        if missing and not throttled:
            _LAST_FETCH["at"] = clock
        stop = None
        for name, start in asks:
            hit = current[name]
            if stop is not None:
                continue                     # refused for the first range: the others would be too
            if name not in missing:
                value = hit[1]
            elif not throttled:
                value = _fetch(client, keys[name], start, now, now, clock)
            elif hit is not None and isinstance(hit[1], dict):
                value = hit[1]               # older than 10 minutes, but asked again within the minute
            else:
                value = CostError("ADMIN_COST_THROTTLED")
                value.retry_after_s = int(MIN_INTERVAL_S - (clock - last)) + 1
            if isinstance(value, CostError):
                if value.code in ("ADMIN_KEY_REJECTED", "ADMIN_COST_UNAVAILABLE"):
                    stop = value             # the other ranges would be refused the same way
                error = _cost_error(value)
                error["part"] = name
                out["errors"].append(error)
                continue
            if value.get("daily"):
                out["daily"] = True
                if name == "today":
                    continue                 # the daily report has no today until the UTC day ends
            out[name] = {"from": _iso(value["from"]),
                         "total_cents": _money(value["total"]), "by_model": _models(value["by_model"])}
            at = value["refreshed_at"]
            if at is not None and (refreshed is None or at > refreshed):
                refreshed = at
    out["refreshed_at"] = _iso(refreshed) if refreshed else None
    if out["since"] is not None and out["balance"] is not None:
        since = Decimal(str(out["since"]["total_cents"]))
        out["remaining_cents"] = _money(remaining_estimate(out["balance"]["cents"], since))
        # The balance was read after the report's last complete hour: nothing since it is in yet.
        out["since"]["pending"] = refreshed is None or refreshed <= as_of
        out["since"]["clamped"] = _floor_hour(as_of) < earliest_start(now)
        # The daily report counts the whole day the balance was read: the estimate is on the low side.
        out["since"]["day_start"] = bool(out["daily"]) and _floor_day(as_of) < as_of
    return out


# ── the designer's own accounting (Managed Agents sessions) ────────────────
DESIGNER_CACHE_S = 60
DESIGNER_MESSAGES = {
    "DESIGNER_NOT_CONFIGURED": "مفتاح Anthropic الذي يعمل به التوليد غير مضبوط أو مرفوض، فلا تُقرأ جلسات المصمم.",
    "DESIGNER_PROVIDER_CREDIT": "رفضت Anthropic قراءة الجلسات: نفد الرصيد.",
    "DESIGNER_PROVIDER_LIMIT": "رفضت Anthropic قراءة الجلسات: بلغ الحساب حد الإنفاق الذي ضبطته.",
    "DESIGNER_PROVIDER_BUSY": "Anthropic مشغولة الآن. حاول بعد دقيقة.",
    "DESIGNER_LIST_INCOMPLETE": "جلسات هذا الشهر أكثر من أن تُقرأ كاملة؛ لم يُعرض رقم ناقص.",
    "": "تعذّر قراءة جلسات المصمم الذكي من Anthropic. حاول لاحقًا.",
}
_DESIGNER_CACHE: dict = {}
_DESIGNER_LOCK = threading.Lock()


def _naive(at):
    return at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


def _session_stats(sessions):
    running = [s for s in sessions if s.get("status") in ("running", "rescheduling")]
    failed = [s for s in sessions if W._ended_unconfirmed(s)]
    ended = [s for s in sessions if s.get("status") not in ("running", "rescheduling")]
    spent = sum(D._cents((s.get("usage") or {}).get("list_cost")) for s in sessions)
    ended_spent = sum(D._cents((s.get("usage") or {}).get("list_cost")) for s in ended)
    return {"designs": len(sessions), "running": len(running), "failed": len(failed),
            "spent_cents": spent,
            "average_cents": round(ended_spent / len(ended), 2) if ended else None}


# Audit BR-10: the page showed only totals. Each design of the month with what it
# cost, and the accounts by what their designs cost (the sessions' own metadata:
# no database read). Ids are cut to 8 characters; the owner's and QA's accounts
# are marked, as the cap leaves them out.
DESIGN_ROWS = 30
ACCOUNT_ROWS = 20


def _short(value):
    return value[:8] if isinstance(value, str) and _UUID.match(value.lower()) else None


def _design_costs(sessions, excluded):
    rows, accounts = [], {}
    for s in sessions:
        meta = s.get("metadata") if isinstance(s.get("metadata"), dict) else {}
        actor = meta.get("actor") if isinstance(meta.get("actor"), str) else ""
        cost = D._cents((s.get("usage") or {}).get("list_cost"))
        state = ("running" if s.get("status") in ("running", "rescheduling")
                 else "unconfirmed" if W._ended_unconfirmed(s) else "ended")
        rows.append({"created_at": str(s.get("created_at") or "")[:19], "account": _short(actor),
                     "project": _short(meta.get("project")), "state": state, "cost_cents": cost,
                     "excluded": actor in excluded})
        one = accounts.setdefault(actor, {"account": _short(actor), "designs": 0, "spent_cents": 0,
                                          "excluded": actor in excluded})
        one["designs"] += 1
        one["spent_cents"] += cost
    rows.sort(key=lambda r: r["created_at"], reverse=True)
    ranked = sorted(accounts.values(), key=lambda a: (-a["spent_cents"], -a["designs"]))
    return {"rows": rows[:DESIGN_ROWS], "total": len(rows),
            "accounts": ranked[:ACCOUNT_ROWS], "accounts_total": len(ranked)}


def designer_section(now, *, client=None, fresh=False):
    """Spend of the last 24 hours against the daily cap, as the cap counts it
    (acs_agent_designer.committed_cents, the owner's and QA's designs left out),
    and the designs of the day and of the month from the same sessions list."""
    since24 = _naive(now - timedelta(hours=24))
    month = now.astimezone(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    key = since24[:16]
    with _DESIGNER_LOCK:
        hit = _DESIGNER_CACHE.get("last")
        if hit and hit[0] == key and hit[1] > time.monotonic() and not fresh:
            return hit[2]
        out = {"daily_cap_cents": W.daily_cap_cents(), "session_budget_cents": W.session_budget_cents(),
               "committed_24h_cents": None, "day": None, "month": None, "designs": None, "error": None}
        try:
            client = client or D.Client()
            listed = W._listed() - {"*"}
            out["committed_24h_cents"] = D.committed_cents(client, D.PRODUCT_TAG, since24, exclude_actors=listed)
            sessions = D.pilot_sessions(client, D.PRODUCT_TAG, min(since24, _naive(month)))
            out["day"] = _session_stats([s for s in sessions if str(s.get("created_at") or "") >= since24])
            in_month = [s for s in sessions if str(s.get("created_at") or "") >= _naive(month)]
            out["month"] = _session_stats(in_month)
            out["designs"] = _design_costs(in_month, listed)
        except D.DesignerError as exc:
            out["error"] = {"code": exc.code, "message": DESIGNER_MESSAGES.get(exc.code, DESIGNER_MESSAGES[""])}
        except Exception:                          # a listing that is not what the API documents
            out["error"] = {"code": "DESIGNER_LIST_FAILED", "message": DESIGNER_MESSAGES[""]}
        _DESIGNER_CACHE["last"] = (key, time.monotonic() + DESIGNER_CACHE_S, out)
        return out


# ── our database (one aggregate RPC, the caller's own token) ───────────────
REPORT_RPC = "acs_admin_report"
BALANCE_RPC = "acs_admin_set_balance"
BALANCE_MAX_CENTS = 100_000_000          # USD 1,000,000; the table holds the same bound

JOURNEY_TRIAL_MIGRATION = "supabase/migrations/20261223190000_acs_visit_measure.sql"

DB_MESSAGES = {
    "ADMIN_REPORT_MISSING": "دالة تقرير المالك غير مثبّتة في قاعدة البيانات: طبّق " + MIGRATION + ".",
    "ADMIN_JOURNEY_MISSING": "دالة رحلة المستخدم غير مثبّتة في قاعدة البيانات: طبّق " + JOURNEY.MIGRATION + ".",
    "ADMIN_JOURNEY_TRIAL_MISSING": ("دالة رحلة المستخدم منذ بداية التجربة غير مثبّتة في قاعدة البيانات: طبّق "
                                    + JOURNEY.MIGRATION + " إن لم يُطبَّق بعد، ثم "
                                    + JOURNEY_TRIAL_MIGRATION + "."),
    "ADMIN_NOT_LISTED": "حسابك غير مسجّل مديرًا في قاعدة البيانات.",
    "ADMIN_BALANCE_INVALID": "الرصيد أو تاريخه غير صالح.",
}


def _store(scope):
    import acs_plan_session as SESSION
    return SESSION.authenticated_supabase_plan_store(scope)


def _db_error(exc, actor_id):
    code = exc.code if isinstance(exc, PlanError) else "STORE_UNAVAILABLE"
    out = {"code": code, "message": DB_MESSAGES.get(code, "تعذّر قراءة قاعدة البيانات. حاول لاحقًا.")}
    if code == "ADMIN_NOT_LISTED" and isinstance(actor_id, str) and _UUID.match(actor_id.lower()):
        out["sql"] = "insert into acs_private.acs_admin_accounts(user_id) values ('%s');" % actor_id.lower()
    return out


def db_report(store, actor_id):
    try:
        data = store._rpc(REPORT_RPC, {"p_images": P.per_account_daily(), "p_albums": P.albums_per_account_daily(),
                                       "p_videos": P.VIDEOS_PER_ACCOUNT_DAILY})
    except PlanError as exc:
        return None, _db_error(exc, actor_id)
    return data, None


def parse_balance(body, now=None):
    """(cents, as_of) of the owner's form, else None. The balance is in dollars
    with at most two decimals; its time is when he read it (not in the future)."""
    now = now or datetime.now(timezone.utc)
    if not isinstance(body, dict) or set(body) - {"balance_usd", "as_of"}:
        return None
    raw = body.get("balance_usd")
    if isinstance(raw, bool) or not isinstance(raw, (str, int, float)):
        return None
    text = str(raw).strip()
    if not text or len(text) > 32:
        return None
    try:
        usd = Decimal(text)
        if not usd.is_finite() or usd < 0 or usd > Decimal(BALANCE_MAX_CENTS) / 100 \
                or usd != usd.quantize(Decimal("0.01")):
            return None
    except (ArithmeticError, ValueError):          # decimal's InvalidOperation, Overflow
        return None
    amount = int(usd * 100)
    as_of = _parse_time(body.get("as_of"))
    if amount > BALANCE_MAX_CENTS or as_of is None or as_of < COST_EARLIEST or as_of > now + timedelta(minutes=5):
        return None
    return amount, as_of


def set_balance(store, actor_id, amount, as_of):
    try:
        data = store._rpc(BALANCE_RPC, {"p_cents": amount, "p_as_of": _iso(as_of)})
    except PlanError as exc:
        return None, _db_error(exc, actor_id)
    return data, None


# ── the journey (review finding 22) ─────────────────────────────────────────
# FB-03: the report from the trial's start, without the owner's and QA accounts
# (20261215120000, and 20261223190000 for the visits and the outside accounts). It reads only: the earlier
# acs_admin_journey also deleted rows older than 180 days when read.
JOURNEY_RPC = "acs_admin_journey_since"
# The trial's start for the journey report: ACS_JOURNEY_TRIAL_START, an ISO-8601
# time (UTC when it names no zone). A value that cannot be read counts from here.
JOURNEY_TRIAL_START = "2026-12-15T00:00:00+00:00"
JOURNEY_STEPS = ("visited", "brief_started", "preview_shown", "plan_drawn", "saved")
JOURNEY_SURFACES = ("visitor", "workspace")
JOURNEY_FAILURES = 10
JOURNEY_ACCOUNTS = ("signed_up", "started", "version", "approved")   # the outside accounts of a window
_JOURNEY_CODE = re.compile(r"^[A-Z][A-Z0-9_]{1,63}$")
WRITER_MESSAGES = {
    "no_key": "لم يُضبط مفتاح كتابة الرحلة (" + JOURNEY.KEY_ENV + ") في Render، فلا تُحفظ الخطوات. "
              "أضف قيمة عشوائية من 32 حرفًا أو أكثر.",
    "idle": "لم تصل خطوات منذ بدء تشغيل الخادم. إن لم يُسجَّل المفتاح في قاعدة البيانات بعد فشغّل السطر أدناه في Supabase.",
    "active": "تُحفظ الخطوات في قاعدة البيانات.",
    "JOURNEY_OFF": "قاعدة البيانات غير مضبوطة على الخادم، فلا تُحفظ الخطوات.",
    "JOURNEY_MISSING": "دالة حفظ الرحلة غير مثبّتة في قاعدة البيانات: طبّق " + JOURNEY.MIGRATION + ".",
    "JOURNEY_REFUSED": "رفضت قاعدة البيانات مفتاح الكتابة: شغّل السطر أدناه في Supabase ليُسجَّل المفتاح المضبوط في Render.",
    "JOURNEY_UNAVAILABLE": "تعذّر حفظ خطوات الرحلة في قاعدة البيانات مؤخرًا.",
}


def _count(value):
    return value if type(value) is int and value >= 0 else 0


def journey_writer():
    """Whether this process writes the steps, and the SQL that registers its key
    (the key's SHA-256: the key itself never leaves the server)."""
    st = JOURNEY.status()
    digest = JOURNEY.key_sha256()
    state = st["state"] if digest else "no_key"
    out = {"key_set": digest is not None, "state": state, "minutes": st["minutes"],
           "stored": st["stored"], "dropped": st["dropped"], "unsigned": st.get("unsigned", 0),
           "cleanup": JOURNEY.cleanup_status(),
           "message": WRITER_MESSAGES.get(state, WRITER_MESSAGES["JOURNEY_UNAVAILABLE"])}
    if digest and state in ("idle", "JOURNEY_REFUSED"):
        out["sql"] = ("insert into acs_private.acs_journey_writer(id, key_sha256) values (true, '%s') "
                      "on conflict (id) do update set key_sha256 = excluded.key_sha256, updated_at = now();" % digest)
    return out


def shape_journey(data):
    """acs_admin_journey's counts as the page shows them: per window and surface,
    each step's distinct ids, the share of those who reached the step before and
    reached this one too, and the failure codes. None when the answer is not one."""
    if not isinstance(data, dict) or not isinstance(data.get("windows"), list):
        return None
    windows = []
    for window in data["windows"][:2]:
        if not isinstance(window, dict):
            return None
        sides = window.get("surfaces") if isinstance(window.get("surfaces"), dict) else {}
        surfaces = {}
        for side in JOURNEY_SURFACES:
            raw = sides.get(side) if isinstance(sides.get(side), dict) else {}
            reached = raw.get("reached") if isinstance(raw.get("reached"), dict) else {}
            both = raw.get("both") if isinstance(raw.get("both"), dict) else {}
            steps = []
            for i, step in enumerate(JOURNEY_STEPS):
                pct = None
                if i:
                    before = _count(reached.get(JOURNEY_STEPS[i - 1]))
                    pair = min(_count(both.get(JOURNEY_STEPS[i - 1] + ">" + step)), before)
                    pct = round(pair * 100.0 / before, 1) if before else None
                steps.append({"step": step, "ids": _count(reached.get(step)), "from_previous_pct": pct})
            failures = []
            for row in (raw.get("failures") if isinstance(raw.get("failures"), list) else [])[:JOURNEY_FAILURES]:
                if isinstance(row, dict):
                    code = row.get("code")
                    failures.append({"code": code if isinstance(code, str) and _JOURNEY_CODE.match(code) else "UNKNOWN",
                                     "events": _count(row.get("events")), "ids": _count(row.get("ids"))})
            surfaces[side] = {"ids": _count(raw.get("ids")), "steps": steps,
                              "failed_ids": _count(reached.get("failed")), "failures": failures}
        people = window.get("accounts")
        windows.append({"days": _count(window.get("days")), "surfaces": surfaces,
                        # None from a database without 20261223190000: not known is not zero.
                        "accounts": {k: _count(people.get(k)) for k in JOURNEY_ACCOUNTS}
                        if isinstance(people, dict) else None})
    return windows


def journey_since():
    """Where the journey report starts (UTC): ACS_JOURNEY_TRIAL_START, else the default."""
    raw = os.environ.get("ACS_JOURNEY_TRIAL_START", "").strip()
    for value in (raw, JOURNEY_TRIAL_START):
        if not value:
            continue
        try:
            when = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            continue
        return (when if when.tzinfo else when.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
    raise AssertionError("JOURNEY_TRIAL_START is not a date")


def journey_excluded():
    """The accounts the journey report leaves out: the owner and QA, named by the
    list that exempts them from the free designer limit (ACS_DESIGNER_USER_IDS,
    acs_designer_workspace.unlimited); «*» opens the designer to all and names nobody."""
    return sorted({v.lower() for v in W._listed() if _UUID.match(v.lower())})


def journey_section(store, actor_id, db_error=None):
    """The journey for the page; read-only, through the same admin-only path."""
    since, excluded = journey_since(), journey_excluded()
    out = {"writer": journey_writer(), "windows": None, "error": None,
           "since": _iso(since), "excluded": len(excluded)}
    if store is None or db_error is not None:
        out["error"] = db_error or {"code": "STORE_UNAVAILABLE", "message": "تعذّر قراءة قاعدة البيانات. حاول لاحقًا."}
        return out
    try:
        data = store._rpc(JOURNEY_RPC, {"p_since": _iso(since), "p_exclude": excluded})
    except PlanError as exc:
        out["error"] = _db_error(exc, actor_id)
        return out
    except Exception:                              # never breaks the rest of the page
        out["error"] = _db_error(None, actor_id)
        return out
    out["windows"] = shape_journey(data)
    if out["windows"] is None:
        out["error"] = _db_error(None, actor_id)
    elif type(data.get("excluded")) is int:
        out["excluded"] = data["excluded"]        # the lists the database holds count too
    return out


# ── the money ledger (FB-02) ────────────────────────────────────────────────
SPEND_MIGRATION = "supabase/migrations/20261216120000_acs_spend_ledger.sql"
SPEND_MIGRATIONS = (SPEND_MIGRATION, "supabase/migrations/20261216130000_acs_spend_queue.sql",
                    "supabase/migrations/20261216140000_acs_spend_extend.sql",
                    "supabase/migrations/20261216150000_acs_spend_designer_steps.sql",
                    "supabase/migrations/20261216160000_acs_spend_reserve_once.sql",
                    "supabase/migrations/20261216170000_acs_spend_design_day_wait.sql")
SPEND_SCOPES = ("total", "designer", "quick", "edit", "retry", "reading", "photo", "team")
SPEND_LABELS = {
    "total": "المجموع العام (كل الحسابات عدا المالك والاختبار)",
    "designer": "المصمم الذكي (التصميم الكامل)",
    "quick": "التوليد السريع",
    "edit": "التعديلات المكتوبة",
    "retry": "الاستئناف بعد التوقف",
    "reading": "قراءة الوصف بالذكاء الاصطناعي",
    "photo": "الصور الواقعية",
    "team": "حسابات المالك والاختبار (حد منفصل لا يُحسب في المجموع العام)",
}
SPEND_ERRORS = {
    "SPEND_LEDGER_MISSING": "دفتر الإنفاق غير مثبّت في قاعدة البيانات: طبّق بالترتيب " + "، ثم ".join(SPEND_MIGRATIONS)
                            + ". إلى أن يُطبَّق لا يبدأ أي طلب مدفوع.",
    # The ledger answers, but without 20261216140000: a job whose hold must grow
    # before its next request is stopped (the database has no acs_spend_extend).
    "SPEND_LEDGER_OLD": "دفتر الإنفاق في قاعدة البيانات أقدم من الخادم: طبّق بالترتيب " + "، ثم ".join(SPEND_MIGRATIONS[2:])
                        + ". إلى أن تُطبَّق تتوقف المهمة قبل طلبها التالي كلما احتاجت حجزًا أكبر من حجزها الأول.",
    # Without 20261216150000: the server's watcher has no functions to call.
    "SPEND_LEDGER_STEPS_OLD": "دفتر الإنفاق في قاعدة البيانات أقدم من الخادم: طبّق بالترتيب "
                              + "، ثم ".join(SPEND_MIGRATIONS[3:])
                              + ". إلى أن تُطبَّق لا يتابع الخادم التصاميم التي أُغلقت صفحتها، فيبقى التصميم الذي "
                                "بلغ حد تكلفته متوقفًا حتى تُفتح صفحته، وقد لا يكمل تصميم توقف قبل أن يتجدد الحد اليومي.",
    # Without 20261216160000: the database answers a request id used again as
    # the same request whatever its hold's state; the server refuses it alone.
    "SPEND_LEDGER_ONCE_OLD": "دفتر الإنفاق في قاعدة البيانات أقدم من الخادم: طبّق بالترتيب "
                             + "، ثم ".join(SPEND_MIGRATIONS[4:])
                             + ". إلى أن يُطبَّقا لا ترفض قاعدة البيانات بنفسها طلبًا أُرسل من قبل وانتهى (يرفضه الخادم "
                               "وحده)، ويُوقَف التصميم الذي ينتظر حد اليوم بعد ثلاث ساعات من بدئه دون أن ينتظر تجدّد الحد.",
    # Without 20261216170000 only: the 3-hour rule ends a design waiting on the day's limit.
    "SPEND_LEDGER_WAIT_OLD": "دفتر الإنفاق في قاعدة البيانات أقدم من الخادم: طبّق " + SPEND_MIGRATIONS[5]
                             + ". إلى أن يُطبَّق يُوقَف التصميم الذي ينتظر حد اليوم بعد ثلاث ساعات من بدئه دون أن ينتظر "
                               "تجدّد الحد، وتُحتسب المهمة التي تُطلَق بعد توقفها بالتكلفة المكتوبة في سجلها، وهو سجل "
                               "يستطيع العضو تعديله.",
    "ADMIN_NOT_LISTED": "حسابك غير مسجّل مالكًا في قاعدة البيانات، فلا يُقرأ دفتر الإنفاق.",
}


def spend_writer():
    """Whether the ledger key is set here, and the SQL that registers its SHA-256
    (never the key)."""
    import hashlib
    key, source = SPEND.ledger_key()
    if SPEND.memory_backend_in_use():
        return {"key_set": bool(key), "memory": True,
                "message": "بيئة تطوير أو اختبار: الدفتر في ذاكرة هذه العملية وحدها."}
    if not 32 <= len(key) <= 256:
        return {"key_set": False, "memory": False,
                "message": "لا مفتاح للدفتر على الخادم: لم يُضبط ACS_SPEND_LEDGER_KEY (من 32 إلى 256 حرفًا) "
                           "ولا مفتاح Anthropic يُشتق منه، فلا يبدأ أي طلب مدفوع."}
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
    return {"key_set": True, "memory": False, "source": source,
            "message": ("مفتاح الدفتر مضبوط على الخادم." if source == "env" else
                        "مفتاح الدفتر مشتق على الخادم من مفتاح Anthropic (لا يُعرض). إذا تغيّر مفتاح Anthropic "
                        "تغيّر مفتاح الدفتر، فسجّل بصمته الجديدة."),
            "sql": ("insert into acs_private.acs_spend_writer(id, key_sha256) values (true, '%s') "
                    "on conflict (id) do update set key_sha256 = excluded.key_sha256, updated_at = now();" % digest)}


# The server's watcher of designs no page follows (acs_designer_workspace.watch_once).
WATCH_ERRORS = {
    "SPEND_LEDGER_OLD": "قاعدة البيانات لا تعرف دوال المراقب بعد (طبّق " + SPEND_MIGRATIONS[3] + ")",
    "DESIGNER_NOT_CONFIGURED": "مفتاح Anthropic غير مضبوط على الخادم",
}


def spend_watcher():
    """Whether the server watches designs no page follows, in a plain line, and
    when it last looked (shown by the page as a time)."""
    state = W.watcher_state()
    out = {"running": state["running"], "at": state["last_run_at"]}
    if SPEND.memory_backend_in_use():
        out["message"] = "بيئة تطوير أو اختبار: لا يعمل مراقب التصاميم، فيتابع التصميمَ من يفتح صفحته فقط."
    elif not state["ready"]:
        out["message"] = ("مراقب التصاميم لا يعمل على هذا الخادم: يلزمه ACS_SPEND_LEDGER_KEY وACS_AUTH_SUPABASE_URL "
                          "وACS_AUTH_SUPABASE_PUBLISHABLE_KEY. إلى أن يعمل يبقى التصميم الذي بلغ حد تكلفته متوقفًا "
                          "حتى تُفتح صفحته.")
    elif not state["running"]:
        out["message"] = "مراقب التصاميم لم يبدأ على هذا الخادم بعد؛ يبدأ مع تشغيله."
    elif state["last_error"]:
        out["message"] = ("مراقب التصاميم يعمل، لكن آخر جولة له تعذّرت: "
                          + WATCH_ERRORS.get(state["last_error"], "تعذّر الوصول إلى قاعدة البيانات أو إلى المصمم") + ".")
    else:
        counts = state["last_counts"]
        out["message"] = ("مراقب التصاميم يعمل كل دقيقة للتصاميم التي أُغلقت صفحتها. خطوات التكلفة التي أعطاها منذ "
                          "تشغيل الخادم: " + str(state["raised"]) + "، والتصاميم التي تنتظر اتساع الحد اليومي في آخر "
                          "جولة: " + str(counts.get("refused", 0)) + ".")
    return out


# FB-23: the server's finisher of designs (acs_design_finisher), counts only.
FINISHER_MIGRATION = "supabase/migrations/20261217120000_acs_design_finisher.sql"
FINISHER_ERRORS = {
    "FINISHER_MISSING": "قاعدة البيانات لا تعرف دوال حفظ التصاميم على الخادم بعد (طبّق " + FINISHER_MIGRATION + ")",
    "SPEND_KEY_REFUSED": "قاعدة البيانات لا تعرف مفتاح الدفتر بعد (سجّل بصمته كما يقول قسم الإنفاق)",
    "DESIGNER_NOT_CONFIGURED": "مفتاح Anthropic غير مضبوط على الخادم",
}


def design_finisher():
    """Whether the server saves a finished design with no page open and releases
    jobs a dead process left running, in a plain line, and when it last looked
    (shown by the page as a time). Counts only: no job, project or person."""
    import acs_design_finisher as FINISHER
    state = FINISHER.state()
    out = {"running": state["running"], "at": state["last_run_at"]}
    later = "يُحفظ التصميم حين تُفتح صفحته، ولا تتحرر مهمة عالقة إلا عند بدء مهمة جديدة في مشروعها أو حذفه."
    if not state["on"]:
        out["message"] = "حفظ التصاميم على الخادم متوقف بالإعداد ACS_DESIGN_FINISHER=off: " + later
    elif SPEND.memory_backend_in_use():
        out["message"] = "بيئة تطوير أو اختبار: لا يحفظ الخادم التصاميم بنفسه. " + later
    elif not state["ready"]:
        out["message"] = ("حفظ التصاميم على الخادم لا يعمل هنا: يلزمه ما يلزم مراقب التصاميم (ACS_SPEND_LEDGER_KEY "
                          "وACS_AUTH_SUPABASE_URL وACS_AUTH_SUPABASE_PUBLISHABLE_KEY). إلى أن يعمل " + later)
    elif not state["running"]:
        out["message"] = "حفظ التصاميم على الخادم لم يبدأ بعد؛ يبدأ مع تشغيل الخادم."
    elif state["last_error"]:
        out["message"] = ("حفظ التصاميم على الخادم يعمل، لكن آخر جولة له تعذّرت: "
                          + FINISHER_ERRORS.get(state["last_error"], "تعذّر الوصول إلى قاعدة البيانات أو إلى المصمم") + ".")
    else:
        out["message"] = ("يحفظ الخادم كل 90 ثانية تقريبًا التصميم الذي انتهت جلسته ولو لم تكن صفحته مفتوحة، ويحرر "
                          "المهام العالقة (بعد 35 دقيقة، والتصميم بعد 3 ساعات). التصاميم الجارية في آخر جولة: "
                          + str(state["running_last"] or 0) + ". منذ تشغيل الخادم حفظ " + str(state["saved"])
                          + " وأنهى " + str(state["failed"]) + " دون حفظ، وحرّر " + str(state["released"])
                          + " مهمة عالقة (في آخر جولة: " + str(state["released_last"] or 0) + ").")
        if state["release_error"]:
            out["message"] += (" تعذّر تحرير المهام العالقة في آخر جولة: "
                               + FINISHER_ERRORS.get(state["release_error"], "تعذّر الوصول إلى قاعدة البيانات") + ".")
    return out


def _cents_value(value):
    try:
        return round(float(value), 2)
    except (TypeError, ValueError):
        return None


def spend_section(store, actor_id, db_error=None):
    """Today's money ledger (UTC day): each path's spend and limit, the public
    total, the owner/QA bucket and the alerts at 50% and 80%. Read-only."""
    caps = SPEND.caps()
    out = {"day": None, "writer": spend_writer(), "registered": None, "scopes": [], "alerts": [], "error": None,
           "ceilings_cents": dict(SPEND.CEILING_CENTS, designer=SPEND.designer_reserve_cents()),
           # One AI request at its worst: what a job's hold must cover before each request.
           "worst_request_cents": {p: round(SPEND.request_worst_cents(p), 2) for p in ("quick", "retry", "edit", "reading")},
           "unwatched": 0, "watcher": spend_watcher(), "finisher": design_finisher()}
    if store is None and not SPEND.memory_backend_in_use():
        out["error"] = db_error or {"code": "STORE_UNAVAILABLE", "message": "تعذّر قراءة قاعدة البيانات. حاول لاحقًا."}
        return out
    try:
        data = SPEND.status(store)
    except SPEND.Unavailable as exc:
        out["error"] = {"code": exc.code, "message": out["writer"]["message"]}
        return out
    except PlanError as exc:
        out["error"] = {"code": exc.code, "message": SPEND_ERRORS.get(exc.code)
                        or _db_error(exc, actor_id)["message"]}
        return out
    except Exception:                              # never breaks the rest of the page
        out["error"] = _db_error(None, actor_id)
        return out
    counted = data.get("counted") if isinstance(data.get("counted"), dict) else {}
    rows = [r for r in data.get("rows") or [] if isinstance(r, dict)]
    alerts = [a for a in data.get("alerts") or [] if isinstance(a, dict)]
    lines = [w for w in data.get("waiting") or [] if isinstance(w, dict)]
    if "waiting" not in data:
        out["error"] = {"code": "SPEND_LEDGER_OLD", "message": SPEND_ERRORS["SPEND_LEDGER_OLD"]}
    elif data.get("migration") == "20261216150000":
        out["error"] = {"code": "SPEND_LEDGER_ONCE_OLD", "message": SPEND_ERRORS["SPEND_LEDGER_ONCE_OLD"]}
    elif data.get("migration") == "20261216160000":
        out["error"] = {"code": "SPEND_LEDGER_WAIT_OLD", "message": SPEND_ERRORS["SPEND_LEDGER_WAIT_OLD"]}
    elif data.get("migration") != SPEND.MIGRATION:
        out["error"] = {"code": "SPEND_LEDGER_STEPS_OLD", "message": SPEND_ERRORS["SPEND_LEDGER_STEPS_OLD"]}
    out["day"], out["registered"] = data.get("day"), data.get("writer_registered")
    sql = out["writer"].get("sql") or ""
    if out["registered"] and data.get("writer_sha256") and data["writer_sha256"] in sql:
        out["writer"].pop("sql", None)                 # registered, and it is this server's key
        out["writer"]["message"] = "مفتاح الدفتر مضبوط ومسجّل في قاعدة البيانات."
    elif out["writer"].get("key_set") and not out["writer"].get("memory"):
        out["writer"]["message"] = ("مفتاح الدفتر على الخادم غير مسجّل في قاعدة البيانات، فلا يبدأ أي طلب مدفوع. "
                                    "شغّل السطر التالي في محرر SQL في Supabase:")
    for scope in SPEND_SCOPES:
        def ours(r):
            return (r.get("bucket") == "team") == (scope == "team") and (scope in ("total", "team")
                                                                          or r.get("path") == scope)
        mine = [r for r in rows if ours(r)]
        waits = [w for w in lines if ours(w)]
        spent = _cents_value(counted.get(scope)) or 0.0
        cap = caps.get(scope, 0)
        reached = [a.get("threshold") for a in alerts if a.get("scope") == scope]
        out["scopes"].append({
            "scope": scope, "label": SPEND_LABELS[scope], "counted_cents": spent, "cap_cents": cap,
            "open": sum(int(r.get("open") or 0) for r in mine),
            "open_cents": round(sum(_cents_value(r.get("open_cents")) or 0 for r in mine), 2),
            "settled_cents": round(sum(_cents_value(r.get("settled_cents")) or 0 for r in mine), 2),
            "unknown": sum(int(r.get("unknown") or 0) for r in mine),
            # The line of this path today: members waiting now, and places taken today.
            "waiting_now": sum(int(w.get("now") or 0) for w in waits),
            "waiting_today": sum(int(w.get("today") or 0) for w in waits),
            "percent": int(spent * 100 // cap) if cap > 0 else None,
            "alert": max([t for t in reached if t in (50, 80)], default=None)})
    out["unwatched"] = sum(int(r.get("unwatched") or 0) for r in rows)
    out["alerts"] = [{"scope": a.get("scope"), "label": SPEND_LABELS.get(a.get("scope"), str(a.get("scope"))),
                      "threshold": a.get("threshold"), "noted_at": a.get("noted_at")} for a in alerts]
    return out


# ── settings and alerts ─────────────────────────────────────────────────────
ALERT_LABELS = {
    "DESIGNER_PROVIDER_CREDIT": "المصمم الذكي: نفد رصيد Anthropic",
    "DESIGNER_PROVIDER_LIMIT": "المصمم الذكي: بلغ حساب Anthropic حد الإنفاق الذي ضبطته",
    "DESIGNER_NOT_CONFIGURED": "المصمم الذكي: مفتاح Anthropic مرفوض أو غير مضبوط",
    "ACS_UPSTREAM_BILLING": "التوليد: نفد رصيد مزوّد الذكاء الاصطناعي",
    "ACS_PROVIDER_LIMIT": "التوليد: بلغ حساب المزوّد حد الإنفاق",
    "ACS_UPSTREAM_AUTH": "التوليد: رفض المزوّد المفتاح",
    "ACS_UPSTREAM_PERMISSION": "التوليد: المفتاح لا يملك صلاحية النموذج المضبوط",
    "ACS_UPSTREAM_MODEL_REJECTED": "التوليد: اسم النموذج المضبوط مرفوض",
    "PHOTOREAL_PROVIDER_KEY": "الصور الواقعية: مفتاح fal مرفوض",
    "PHOTOREAL_PROVIDER_CREDIT": "الصور الواقعية: نفد رصيد fal",
    "PHOTOREAL_PROVIDER_BUSY": "الصور الواقعية: خدمة fal مشغولة",
    "PHOTOREAL_TIMEOUT": "الصور الواقعية: انتهت المهلة",
    "PHOTOREAL_UPSTREAM_REJECTED": "الصور الواقعية: رفضت fal الطلب",
    "DESIGNER_DAILY_CAP_REACHED": "المصمم الذكي: بلغ الإنفاق السقف اليومي، والتصاميم الجديدة متوقفة",
    "DESIGNER_REPLY_CUT": "المصمم الذكي: توقف تصميم عند حد الطول قبل أن يكتمل",
    "TEXT_SERVICE_REFUSED": "التصميم والتعديل: رفضت خدمة OpenAI المفتاح أو الرصيد",
    "TEXT_SERVICE_FULL": "التصميم والتعديل: خدمة OpenAI مزدحمة أو بلغنا حد طلباتها",
    "DESIGNER_LIST_INCOMPLETE": "المصمم الذكي: تعذّرت قراءة إنفاق اليوم، فتوقفت التصاميم الجديدة احتياطًا",
    "DATABASE_UPDATE_MISSING": "قاعدة البيانات: ينقصها تحديث يحتاجه الخادم المنشور",
}
ALERT_WINDOW_S = 30 * 86400


def alerts_section(now=None):
    """The operator alerts this server process recorded (newest first); the
    latest is the last provider refusal. Kept in memory: a restart forgets them."""
    import acs_logging as LOGGING
    items = sorted(LOGGING.recent_alerts(now=now, window_s=ALERT_WINDOW_S), key=lambda a: a["minutes_ago"])
    return [{"code": a["code"], "minutes_ago": a["minutes_ago"],
             "label": ALERT_LABELS.get(a["code"], a["code"])} for a in items]


def settings_section():
    import acs_plan_sources
    import acs_rate_limit
    listed = W._listed()
    return {
        "designer": {"per_account": W.per_account_limit(), "limit_scope": W.limit_scope(),
                     "limit_since": W.limit_window_start().isoformat() if W.limit_scope() == "trial" else None,
                     "daily_cap_cents": W.daily_cap_cents(),
                     "session_budget_cents": W.session_budget_cents(), "open_to_all": "*" in listed,
                     "listed_accounts": len(listed - {"*"})},
        "photoreal": {"configured": P.configured(), "per_account_daily": P.per_account_daily(),
                      "albums_per_account_daily": P.albums_per_account_daily(),
                      "videos_per_account_daily": P.VIDEOS_PER_ACCOUNT_DAILY, "daily_cap_usd": P.daily_cap_usd()},
        "server_limits": {"daily_requests": acs_rate_limit.limits_from_env()["global_day"],
                          "library_references": LIBRARY.enabled(),
                          "plan_scan": acs_plan_sources.scan_mode()},
        "admin_key_set": admin_key() is not None,
        "admin_accounts": len(admin_ids()),
    }


def photoreal_section(db):
    """The ledger's own sums (the renders table) against the daily cap, and what
    this server process sent in the last 24 hours."""
    data = (db or {}).get("photoreal") if isinstance(db, dict) else None
    return {"daily_cap_usd": P.daily_cap_usd(), "process_24h_usd": round(P.LEDGER.spend(), 4),
            "ledger": data if isinstance(data, dict) else None}


def overview(scope, actor_id, *, fresh=False, now=None, store=None, cost_transport=None, designer_client=None):
    """Everything the page shows, in one answer. Never the Admin key."""
    now = now or datetime.now(timezone.utc)
    db, db_error = None, None
    try:
        store = store or _store(scope)
    except Exception as exc:                       # the store is not configured here
        db_error = _db_error(exc, actor_id)
    else:
        db, db_error = db_report(store, actor_id)
    db = db if isinstance(db, dict) else None
    journey = journey_section(None if db_error else store, actor_id, db_error)
    usage = {k: db.get(k) for k in ("accounts", "projects", "designs", "quick", "failures_7d")} if db else None
    if usage is not None:
        usage["references"] = LIBRARY.counts(store)
    return {
        "generated_at": _iso(now),
        "anthropic": anthropic_section((db or {}).get("balance"), now, fresh=fresh, transport=cost_transport),
        "designer": designer_section(now, client=designer_client, fresh=fresh),
        "photoreal": photoreal_section(db),
        "usage": usage,
        "database_error": db_error,
        "journey": journey,
        "spend": spend_section(None if db_error else store, actor_id, db_error),
        "settings": settings_section(),
        "alerts": alerts_section(),
        "alert_notice": NOTIFY.status(),
    }
