"""One money ledger for every paid path (FB-02; issues D4-01, D4-19).

Before a paid provider call or job the server reserves the path's ceiling in US
cents; after it, it settles the reservation to the measured cost
(acs_ai_usage.JobMeasure). A start is allowed only when, for the UTC day,

    settled + open reservations + this ceiling <= cap

for the path's own limit and for the public total; the owner and QA accounts
(ACS_DESIGNER_USER_IDS, explicit ids only, never «*») have their own team
bucket, which counts against neither. The sums live in Postgres
(supabase/migrations/20261216120000_acs_spend_ledger.sql), written under one
advisory lock, so any number of server processes share one count.

A job is held as it goes (the general manager, 2026-12-15): its first hold is
the path's ceiling; before each further AI request the hold must cover the
spend measured so far plus the worst cost of the requests in flight and the
next one, and grows only through the same locked check (extend). Refused, the
request is not sent and the job stops where it is, resumable.

A design's session cap on the provider is its hold (the general manager,
2026-12-15, round 3): the session starts capped at its first hold, and when it
pauses at that cap the hold grows by one step through the same locked check
(extend) before the cap is raised to match (acs_designer_workspace.raise_paused).
Refused, the session stays paused and spends nothing more. The server's own
watcher does this for designs no page follows (WatchBackend: the anon role with
the ledger key, designer holds only). A design started before this rule (its
session cap above its hold) still counts at that cap when no poll has raised its
hold for ten minutes.

Fail closed: when the ledger cannot answer (not installed, key not set or not
registered, database down), no paid work starts and no provider is called.
The process-local memory backend exists only for ACS_ENV development and test
without a ledger key; it is never a fallback.

The request counters of acs_rate_limit (ACS_RL_*) stay as they are; this ledger
is added on top of them.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import os
import threading
import time
import uuid

import acs_ai_usage as USAGE
from acs_logging import LOG
from acs_plan_review import PlanError

PATHS = ("designer", "quick", "edit", "retry", "reading", "photo")
SCOPES = ("total", "team") + PATHS

# Decision 17 (GM, after A30): one run's ceiling, in US cents. A resume continues a
# quick run and is held to the same ceiling, booked to its own path.
CEILING_CENTS = {"quick": 260, "edit": 140, "reading": 20, "retry": 260}

# The day's caps, in US cents: env name and default. The designer's and the
# photos' keep the names and defaults they had (acs_designer_workspace,
# acs_photoreal); see caps().
CAP_ENV = {
    "total": ("ACS_SPEND_CAP_TOTAL_CENTS", 10000),
    "quick": ("ACS_SPEND_CAP_QUICK_CENTS", 3000),
    "edit": ("ACS_SPEND_CAP_EDIT_CENTS", 1500),
    "retry": ("ACS_SPEND_CAP_RETRY_CENTS", 1000),
    "reading": ("ACS_SPEND_CAP_READING_CENTS", 500),
    "team": ("ACS_SPEND_CAP_TEAM_CENTS", 6000),
}
DESIGNER_CAP_ENV, DESIGNER_CAP_DEFAULT = "ACS_DESIGNER_DAILY_CAP_CENTS", 4000
PHOTO_CAP_ENV, PHOTO_CAP_DEFAULT_USD = "ACS_PHOTOREAL_DAILY_CAP_USD", 10.0

# A design is held at its typical cost with a margin, then raised to the spend
# measured so far plus a margin each time a poll reads the session's cost.
DESIGNER_RESERVE_ENV, DESIGNER_RESERVE_DEFAULT = "ACS_DESIGNER_RESERVE_CENTS", 500
DESIGNER_MARGIN_ENV, DESIGNER_MARGIN_DEFAULT = "ACS_DESIGNER_RESERVE_MARGIN_CENTS", 200

KEY_ENV = "ACS_SPEND_LEDGER_KEY"
# Without ACS_SPEND_LEDGER_KEY the key is derived on the server from the provider
# key it already holds (HMAC-SHA256, a fixed label), so no new secret has to be
# typed anywhere. Its SHA-256 is logged once (spend_ledger_key) and shown on the
# owner page for registration; the key itself never leaves the process. A new
# provider key gives a new ledger key: starts are refused until it is registered.
DERIVED_FROM_ENV = "ANTHROPIC_API_KEY"
_DERIVE_LABEL = b"acs-spend-ledger/1"
# The newest ledger migration this server needs; its status says it is applied.
MIGRATION = "20261216170000"
MEMORY_ENVS = frozenset({"development", "test"})

# One AI request at its worst, for the hold it needs before it is sent: the
# stage's whole output allowance and an input allowance, at the configured
# model's list price (acs_ai_usage). The input allowances are the largest
# requests measured (BUDGET §2: generation 0.367 USD, edit 0.675 USD at list
# prices), rounded up. The request counts stay the product's (quick 12, resumes
# included; edit 3; reading 1): money, not the count, stops a job early.
INPUT_ALLOWANCE = {"quick": 24000, "retry": 24000, "edit": 100000, "reading": 20000}

# A design whose session cap is above its hold (one started before the step
# rule) not raised by a poll for this long counts at that cap (the migration's
# interval '10 minutes'). A design started since is capped at its hold.
UNWATCHED_S = 600

# The ledger's day is the UTC date: it turns at 03:00 in Saudi Arabia (UTC+3,
# no daylight saving), as every message says (the general manager, 2026-12-15).
RESET = "يتجدد الحد يوميًا الساعة 3 فجرًا بتوقيت السعودية"

REFUSED = "SPEND_DAILY_CAP_REACHED"
UNAVAILABLE = "SPEND_LEDGER_UNAVAILABLE"
USED = "SPEND_HOLD_USED"
MESSAGES = {
    REFUSED: "بلغ إنفاق اليوم على الذكاء الاصطناعي حدّه المسموح، فلم يبدأ الطلب ولم يُستخدم أي طلب. "
             + RESET + "؛ وصفك وعملك محفوظان.",
    UNAVAILABLE: "تعذّر التحقق من حد الإنفاق اليومي الآن، فلم يبدأ الطلب ولم يُستخدم أي طلب للذكاء الاصطناعي. "
                 "حاول بعد قليل؛ وصفك وعملك محفوظان.",
    USED: "هذا الطلب أُرسل من قبل وانتهى، فلم يبدأ من جديد ولم يُرسل أي طلب للذكاء الاصطناعي. أرسله مرة أخرى من "
          "الصفحة ليبدأ طلبًا جديدًا؛ وصفك وعملك محفوظان.",
}


# A job stopped before its next AI request (the hold could not grow): what the
# member reads on the job, by path kind. What was done is kept.
STOPPED = {
    (REFUSED, "job"): "بلغ إنفاق اليوم على الذكاء الاصطناعي حدّه المسموح أثناء التوليد، فتوقف قبل الطلب التالي ولم "
                      "يُرسل. ما أُنجز محفوظ، ويمكنك استئنافه لاحقًا؛ " + RESET + ".",
    (UNAVAILABLE, "job"): "تعذّر التحقق من حد الإنفاق اليومي قبل الطلب التالي، فتوقف التوليد ولم يُرسل ذلك الطلب. "
                          "ما أُنجز محفوظ، ويمكنك استئنافه بعد قليل.",
    (REFUSED, "edit"): "بلغ إنفاق اليوم على الذكاء الاصطناعي حدّه المسموح قبل أن يكتمل التعديل، فلم يُطبَّق ولم يُرسل "
                       "طلب إضافي. مخططك كما كان، ويمكنك إرسال التعديل مرة أخرى بعد تجدّد الحد؛ " + RESET + ".",
    (UNAVAILABLE, "edit"): "تعذّر التحقق من حد الإنفاق اليومي قبل أن يكتمل التعديل، فلم يُطبَّق ولم يُرسل طلب إضافي. "
                           "مخططك كما كان؛ أرسل التعديل مرة أخرى بعد قليل.",
    (REFUSED, "reading"): "بلغ إنفاق اليوم على الذكاء الاصطناعي حدّه المسموح، فتوقفت القراءة ولم يُرسل طلبها. وصفك "
                          "محفوظ، وأعد القراءة بعد تجدّد الحد؛ " + RESET + ".",
    (UNAVAILABLE, "reading"): "تعذّر التحقق من حد الإنفاق اليومي، فتوقفت القراءة ولم يُرسل طلبها. وصفك محفوظ؛ أعد "
                              "القراءة بعد قليل.",
}


def stopped_message(code, kind="job"):
    """The job's words when the ledger stopped it before a request; None for any other code."""
    return STOPPED.get((code, kind if kind in ("edit", "reading") else "job"))


QUEUE_TTL_MIN = 2           # a place in line not retried for this long lapses (the migration's interval)


def place_text(position):
    """The member's place in the line of a path, in plain Arabic."""
    return ("أنت رقم %d في الانتظار لهذا النوع من الطلبات. أعد المحاولة بعد قليل، فقد يتحرر جزء من حد اليوم "
            "حين تنتهي الطلبات الجارية؛ ويبقى مكانك محفوظًا ما دمت تعيد المحاولة خلال %s."
            % (position, "دقيقتين" if QUEUE_TTL_MIN == 2 else "%d دقائق" % QUEUE_TTL_MIN))


QUEUE_MESSAGE = ("ينتظر قبلك من رُفض طلبه من هذا النوع بعد أن بلغ إنفاق اليوم حدّه، فلم يبدأ طلبك ولم يُستخدم "
                 "أي طلب للذكاء الاصطناعي، ووصفك وعملك محفوظان. ")


class Refused(PlanError):
    """The day's money is spent for this path or in total, or others refused
    before wait on this path (scope "queue"): nothing started. ``position``: the
    member's place in the path's line (None when the ledger keeps none)."""

    def __init__(self, scope, answer=None):
        answer = answer or {}
        position = answer.get("position")
        position = position if type(position) is int and position >= 1 else None
        if scope == "queue" and position:
            text = QUEUE_MESSAGE + place_text(position)
        else:
            text = MESSAGES[REFUSED] + (" " + place_text(position) if position else "")
        super().__init__(REFUSED, text)
        self.scope = scope
        self.position = position
        self.answer = answer


class Used(Refused):
    """The hold was reserved before and is not open on this path today (released,
    settled, of another path or of an earlier UTC day): a request id used again
    (review 2026-12-15, round 4). Nothing starts and nothing is booked; only a
    hold still HELD on the same path and day is the same request sent twice."""

    def __init__(self, answer=None):
        PlanError.__init__(self, USED, MESSAGES[USED])
        self.scope = "hold"
        self.position = None
        self.answer = answer or {}


def _still_open(answer, path):
    """A hold the ledger found again is the same request only while it is HELD on
    this path and today (UTC). A database without 20261216160000 answers "again"
    for any state; its answer's state, path and day are checked here as well."""
    if answer.get("state") != "HELD":
        return False
    if answer.get("path") is not None and answer.get("path") != path:
        return False
    day = answer.get("day")
    return day is None or str(day)[:10] == datetime.now(timezone.utc).date().isoformat()


class Unavailable(PlanError):
    """The ledger did not answer: nothing started (fail closed)."""

    def __init__(self, reason):
        super().__init__(UNAVAILABLE, MESSAGES[UNAVAILABLE])
        self.reason = str(reason)[:200]


# ── configuration ───────────────────────────────────────────────────────────
def _int_env(name, default, minimum=0):
    raw = os.environ.get(name, "").strip()
    try:
        value = int(raw) if raw else default
    except ValueError:
        value = default
    return max(minimum, value)


def _photo_cap_cents():
    raw = os.environ.get(PHOTO_CAP_ENV, "").strip()
    try:
        usd = float(raw) if raw else PHOTO_CAP_DEFAULT_USD
    except ValueError:
        usd = PHOTO_CAP_DEFAULT_USD
    return max(0, int(round(usd * 100)))


def caps():
    """Every scope's cap for today, in US cents."""
    out = {scope: _int_env(name, default) for scope, (name, default) in CAP_ENV.items()}
    out["designer"] = _int_env(DESIGNER_CAP_ENV, DESIGNER_CAP_DEFAULT)
    out["photo"] = _photo_cap_cents()
    return out


def designer_reserve_cents():
    return _int_env(DESIGNER_RESERVE_ENV, DESIGNER_RESERVE_DEFAULT, minimum=1)


def designer_margin_cents():
    return _int_env(DESIGNER_MARGIN_ENV, DESIGNER_MARGIN_DEFAULT)


def designer_session_cents():
    """The most one design may spend (acs_designer_workspace.session_budget_cents):
    no step raises a design's hold past it."""
    try:
        import acs_designer_workspace as DW
        return DW.session_budget_cents()
    except Exception:                                           # noqa: BLE001 — its own default
        return 2000


def comparison_accounts():
    """Temporary team accounts for identical briefs on both design paths.

    Server configuration only. Unix expiry followed by comma-separated
    account=provider entries. No wildcard, client field or profile attribute.
    "anthropic" is the managed session, "anthropic-text" the same model asked for
    the whole design in one request (acs_anthropic_text).
    An invalid configuration grants no access.
    """
    raw = os.environ.get("ACS_DESIGNER_QA_ROUTES", "")
    if not raw:
        return {}
    expires, *entries = raw.split(",")
    routes = {}
    try:
        if not time.time() < int(expires) <= time.time() + 86400:
            return {}
        for entry in entries:
            actor, provider = entry.split("=")
            if (str(uuid.UUID(actor)) != actor or actor in routes
                    or provider not in ("openai", "anthropic", "anthropic-text")):
                return {}
            routes[actor] = provider
    except ValueError:
        return {}
    return routes


def team(actor_id):
    """The owner and QA accounts: named one by one in ACS_DESIGNER_USER_IDS («*»
    opens the designer to all and names nobody)."""
    listed = {v.strip() for v in os.environ.get("ACS_DESIGNER_USER_IDS", "").split(",") if v.strip()}
    return isinstance(actor_id, str) and bool(actor_id) and actor_id != "*" and (
        actor_id in listed or actor_id in comparison_accounts())


def _models():
    """The models the AI requests may go to, as acs_provider resolves them: the
    primary (its own default when ACS_LLM_MODEL is unset) and, when one is
    configured, the fallback; [""] when it cannot say (priced at the highest
    listed price)."""
    try:
        import acs_provider as PROV
        import acs_openai as OA
        models = [str(PROV.primary().model or "")]
        if OA.enabled():
            models.append(OA.MODEL)
        fallback = PROV.fallback()
        if fallback.ok:
            models.append(str(fallback.model or ""))
        return models
    except Exception:                                           # noqa: BLE001 — the dearest price is the safe one
        return [""]


def _output_allowance(path):
    if path in ("quick", "retry"):
        import acs_generation as GEN
        return GEN.max_output_tokens()
    if path == "edit":
        return _int_env("ACS_MAX_TOKENS_REPAIR", 48000, minimum=1)
    if path == "reading":
        import acs_brief_reader as BRIEF
        return BRIEF.MAX_TOKENS
    raise ValueError(path)


def request_worst_cents(path):
    """One request at its worst, at list prices: the dearest of the models it
    may go to (the primary, and the fallback when one is configured: FB-02
    round 4, the independent review), a model without a list price counting at
    the highest listed price."""
    dearest = max(USAGE.LIST_PRICES, key=lambda m: USAGE.LIST_PRICES[m]["output"])
    worst = 0.0
    for model in _models():
        usd, _ = USAGE.estimate(model if USAGE.list_price(model) is not None else dearest,
                                INPUT_ALLOWANCE[path], _output_allowance(path))
        worst = max(worst, usd)
    return worst * 100


# FB-02 round 4, the general manager: a design paused at its cap whose next
# step the day's limit refused waits until the next daily reset (00:00 UTC,
# 03:00 in Saudi Arabia) after its first refusal, plus this long. Refused again
# after that, it ends (one turnover at most). The ledger records the wait on the
# hold (20261216170000: wait_until, refused_at) and answers "wait_until".
DAY_WAIT_AFTER_RESET_MIN = 60


def day_wait_until(since):
    """The end of a design's wait for the day's limit that began at ``since``."""
    day = since.astimezone(timezone.utc).date() + timedelta(days=1)
    return datetime(day.year, day.month, day.day, tzinfo=timezone.utc) + timedelta(minutes=DAY_WAIT_AFTER_RESET_MIN)


def instant(value):
    """An ISO-8601 time from the ledger or a job's progress, as aware UTC; None when unreadable."""
    if not isinstance(value, str) or not value:
        return None
    try:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def wait_over(answer, now=None):
    """A refusal of a design's step that came after its wait ended ("wait_until"
    in the answer). False when the ledger names no wait (before 20261216170000)."""
    until = instant((answer or {}).get("wait_until"))
    return until is not None and (now or datetime.now(timezone.utc)) >= until


def hold_key(kind, ident):
    """«<kind>:<uuid>», the ledger's key for one reservation."""
    return "%s:%s" % (kind, uuid.UUID(str(ident)))


# ── backends ────────────────────────────────────────────────────────────────
class PostgresBackend(object):
    """public.acs_spend_* through the member's own store (PostgREST RPC)."""

    def __init__(self, store, key):
        self.store = store
        self.key = key

    def _call(self, name, payload):
        payload = dict(payload, p_key=self.key)
        result = self.store._request("POST", "/rest/v1/rpc/" + name, payload)
        if not isinstance(result, dict) or not isinstance(result.get("ok"), bool):
            raise PlanError("STORE_UNAVAILABLE", "the ledger answered without a result")
        return result

    def reserve(self, hold, path, is_team, job_id, cents, cap, actor=None):
        # The member is the database's auth.uid() (the token), never a parameter.
        return self._call("acs_spend_reserve", {"p_hold": hold, "p_path": path, "p_team": is_team,
                                                "p_job": job_id, "p_cents": cents, "p_caps": cap})

    def raise_to(self, hold, spent, margin, cap):
        return self._call("acs_spend_raise", {"p_hold": hold, "p_spent": spent, "p_margin": margin, "p_caps": cap})

    def extend(self, hold, spent, need, cap):
        return self._call("acs_spend_extend", {"p_hold": hold, "p_spent": spent, "p_need": need, "p_caps": cap})

    def settle(self, hold, cents, cap):
        return self._call("acs_spend_settle", {"p_hold": hold, "p_cents": cents, "p_caps": cap})

    def release(self, hold):
        return self._call("acs_spend_release", {"p_hold": hold})


class WatchBackend(PostgresBackend):
    """The server's own watcher of designs no page follows
    (20261216150000_acs_spend_designer_steps.sql): public.acs_spend_watch_*, the
    anon role with the ledger key, designer holds only. It starts nothing and
    releases nothing."""

    def reserve(self, *args, **kwargs):
        raise Unavailable("the watcher starts nothing")

    def release(self, hold):
        raise Unavailable("the watcher releases nothing")

    def raise_to(self, hold, spent, margin, cap):
        return self._call("acs_spend_watch_raise", {"p_hold": hold, "p_spent": spent, "p_margin": margin,
                                                    "p_caps": cap})

    def extend(self, hold, spent, need, cap):
        return self._call("acs_spend_watch_extend", {"p_hold": hold, "p_spent": spent, "p_need": need, "p_caps": cap})

    def settle(self, hold, cents, cap):
        if cents is None:
            raise Unavailable("the watcher settles a known cost only")
        return self._call("acs_spend_watch_settle", {"p_hold": hold, "p_cents": cents, "p_caps": cap})

    def designs_due(self, quiet_s):
        answer = self._call("acs_spend_watch_designs", {"p_quiet_seconds": int(quiet_s)})
        designs = answer.get("designs")
        if not isinstance(designs, list):
            raise PlanError("STORE_UNAVAILABLE", "the watcher's list is not a list")
        return [d for d in designs if isinstance(d, dict)]


class ServerStore(object):
    """PostgREST as the server itself, with no member's token: the project's
    publishable key (the anon role) and, in each call, the ledger key. Used only
    by the designs watcher, for public.acs_spend_watch_* (as acs_journey writes
    the journey)."""

    acs_server = True
    TIMEOUT_S = 15

    def __init__(self, base, publishable, opener=None):
        self.base, self.publishable = base, publishable
        self.opener = opener

    def _request(self, method, path, payload=None, **kwargs):
        import json
        import urllib.error
        import urllib.request
        if method != "POST" or not path.startswith("/rest/v1/rpc/acs_spend_watch_"):
            raise PlanError("STORE_UNAVAILABLE", "the server store calls the watcher's functions only")
        body = json.dumps(payload or {}, separators=(",", ":")).encode("utf-8")
        request = urllib.request.Request(self.base + path, data=body, method="POST", headers={
            "apikey": self.publishable, "Accept": "application/json", "Content-Type": "application/json",
            "User-Agent": "acs-spend-watch/1.0"})
        opener = self.opener or urllib.request.urlopen
        try:
            with opener(request, timeout=self.TIMEOUT_S) as response:
                status, raw = int(response.status), response.read(1 << 20)
        except urllib.error.HTTPError as exc:
            status, raw = int(exc.code), exc.read(4096)
        except (urllib.error.URLError, TimeoutError, OSError):
            raise PlanError("STORE_UNAVAILABLE", "the database did not answer") from None
        try:
            doc = json.loads(raw.decode("utf-8")) if raw else None
        except (ValueError, UnicodeDecodeError):
            doc = None
        if not 200 <= status < 300:
            code = doc.get("code") if isinstance(doc, dict) else None
            raise PlanError("SPEND_LEDGER_OLD" if status == 404 or code == "PGRST202" else "STORE_UNAVAILABLE",
                            "the watcher's call was refused (%d)" % status)
        return doc


def server_store():
    """The watcher's store, or None when ACS_AUTH_SUPABASE_URL (https) or its
    publishable key is not set."""
    import urllib.parse
    base = str(os.environ.get("ACS_AUTH_SUPABASE_URL", "") or "").strip().rstrip("/")
    publishable = str(os.environ.get("ACS_AUTH_SUPABASE_PUBLISHABLE_KEY", "") or "").strip()
    parsed = urllib.parse.urlsplit(base) if base else None
    if not parsed or parsed.scheme != "https" or not parsed.hostname or parsed.path not in ("", "/") \
            or parsed.query or parsed.fragment or parsed.username or not publishable:
        return None
    return ServerStore(base, publishable)


class MemoryBackend(object):
    """The same rules in this process only: ACS_ENV development and test."""

    def __init__(self):
        self.lock = threading.Lock()
        self.rows = {}
        self.alerts = {}
        self.queue = {}             # (day, path, team, actor) -> [ticket, seen]
        self.joined = {}            # (day, path, team) -> places taken
        self.tickets = 0

    def reset(self):
        """Tests: an empty day."""
        with self.lock:
            self.rows.clear()
            self.alerts.clear()
            self.queue.clear()
            self.joined.clear()

    def _wait(self, day, path, is_team, actor, now):
        """The line of a path, as the migration keeps it: places of an earlier day
        or not retried for QUEUE_TTL_MIN lapse; returns (mine, ahead)."""
        for key, (_, seen) in list(self.queue.items()):
            if key[0] < day or now - seen > QUEUE_TTL_MIN * 60:
                del self.queue[key]
        if not actor:
            return None, 0
        mine = self.queue.get((day, path, is_team, actor))
        ahead = sum(1 for (d, p, t, a), (ticket, _) in self.queue.items()
                    if (d, p, t) == (day, path, is_team) and a != actor and (mine is None or ticket < mine[0]))
        return mine, ahead

    def _take_place(self, day, path, is_team, actor, now):
        key = (day, path, is_team, actor)
        if key in self.queue:
            self.queue[key][1] = now
        else:
            self.tickets += 1
            self.queue[key] = [self.tickets, now]
            self.joined[key[:3]] = self.joined.get(key[:3], 0) + 1

    @staticmethod
    def _today():
        return datetime.now(timezone.utc).date().isoformat()

    @staticmethod
    def _open(row, now=None):
        """What a HELD row counts: a design not raised for UNWATCHED_S, its session budget."""
        now = time.monotonic() if now is None else now
        if row["path"] == "designer" and row.get("max") is not None and now - row["touched"] > UNWATCHED_S:
            return max(row["held"], row["max"])
        return row["held"]

    def _counts(self, row):
        if row["state"] == "HELD":
            return self._open(row)
        return (row["spent"] or 0) if row["state"] == "SETTLED" else 0

    def counted(self, day):
        out = dict.fromkeys(SCOPES, 0.0)
        for row in self.rows.values():
            if row["day"] != day:
                continue
            cents = self._counts(row)
            if row["team"]:
                out["team"] += cents
            else:
                out["total"] += cents
                out[row["path"]] += cents
        return out

    def _alerts(self, day, cap):
        got, noted = self.counted(day), []
        for scope in SCOPES:
            for threshold in (50, 80):
                if cap.get(scope, 0) > 0 and got[scope] * 100 >= cap[scope] * threshold \
                        and (day, scope, threshold) not in self.alerts:
                    self.alerts[(day, scope, threshold)] = got[scope]
                    noted.append({"scope": scope, "threshold": threshold, "counted_cents": got[scope],
                                  "cap_cents": cap[scope]})
        return noted

    def reserve(self, hold, path, is_team, job_id, cents, cap, actor=None):
        with self.lock:
            day, now = self._today(), time.monotonic()
            if hold in self.rows:
                row = self.rows[hold]
                # Only a hold still open on the same path and day is a request sent twice.
                if row["state"] == "HELD" and row["path"] == path and row["day"] == day:
                    return {"ok": True, "hold": hold, "held_cents": row["held"], "state": "HELD", "again": True,
                            "day": day, "path": path, "alerts": []}
                return {"ok": False, "scope": "hold", "hold": hold, "state": row["state"], "path": row["path"],
                        "day": row["day"]}
            mine, ahead = self._wait(day, path, is_team, actor, now)
            if ahead:
                self._take_place(day, path, is_team, actor, now)
                return {"ok": False, "scope": "queue", "position": ahead + 1}
            got = self.counted(day)
            for scope in (("team",) if is_team else (path, "total")):
                if got[scope] + cents > cap[scope]:
                    if actor:
                        self._take_place(day, path, is_team, actor, now)
                    return {"ok": False, "scope": scope, "counted_cents": got[scope], "cap_cents": cap[scope],
                            "position": 1 if actor else None}
            if actor:
                self.queue.pop((day, path, is_team, actor), None)
            budget = cap.get("designer_session") if path == "designer" else None
            self.rows[hold] = {"path": path, "team": is_team, "job": job_id, "day": day, "held": float(cents),
                               "reported": 0.0, "spent": None, "state": "HELD", "basis": None, "touched": now,
                               "max": float(budget) if isinstance(budget, (int, float)) else None}
            return {"ok": True, "hold": hold, "held_cents": cents, "state": "HELD", "alerts": self._alerts(day, cap)}

    def raise_to(self, hold, spent, margin, cap):
        with self.lock:
            row = self.rows.get(hold)
            if row is None or row["state"] != "HELD":
                return {"ok": row is not None, "hold": hold, "state": row and row["state"], "alerts": []}
            row["reported"] = max(row["reported"], spent)
            # A design's margin stops at its session cap: past it the session pauses.
            ahead = spent + margin if row.get("max") is None else min(spent + margin, row["max"])
            row["held"] = max(row["held"], spent, ahead)
            row["touched"] = time.monotonic()
            return {"ok": True, "hold": hold, "state": "HELD", "held_cents": row["held"],
                    "alerts": self._alerts(row["day"], cap)}

    def extend(self, hold, spent, need, cap):
        with self.lock:
            row = self.rows.get(hold)
            if row is None or row["state"] != "HELD":
                return {"ok": False, "scope": "hold", "hold": hold, "state": row and row["state"]}
            now, today = time.monotonic(), self._today()
            grows = need > row["held"]
            # A hold of an earlier day that grows moves to today, all of it: today's
            # figure is checked with it (a design paused overnight resumes on today's limit).
            moves = grows and row["day"] < today
            if grows:
                mine = self._open(row, now)
                got = self.counted(today if moves else row["day"])
                less = 0 if moves else mine
                for scope in (("team",) if row["team"] else (row["path"], "total")):
                    if got[scope] - less + max(need, mine) > cap[scope]:
                        if row["path"] == "designer":          # its wait for the day's limit (20261216170000)
                            moment = datetime.now(timezone.utc)
                            row["wait_until"] = row.get("wait_until") or day_wait_until(moment).isoformat()
                            row["refused_at"] = moment.isoformat()
                        return {"ok": False, "scope": scope, "hold": hold, "held_cents": row["held"],
                                "need_cents": need, "counted_cents": got[scope], "cap_cents": cap[scope],
                                "wait_until": row.get("wait_until")}
            if moves:
                row["day"] = today
            row["held"] = max(row["held"], need)
            row["reported"] = max(row["reported"], spent)
            row["touched"] = now
            row["refused_at"] = None
            return {"ok": True, "hold": hold, "state": "HELD", "held_cents": row["held"],
                    "alerts": self._alerts(row["day"], cap) if grows else []}

    def settle(self, hold, cents, cap):
        with self.lock:
            row = self.rows.get(hold)
            if row is None:
                return {"ok": False, "hold": hold, "state": None}
            if row["state"] == "HELD" or (row["state"] == "SETTLED" and row["basis"] == "reserved" and cents is not None):
                row["spent"] = max(self._open(row), row["reported"]) if cents is None else max(cents, row["reported"])
                row["basis"] = "reserved" if cents is None else "measured"
                row["state"] = "SETTLED"
                return {"ok": True, "hold": hold, "state": "SETTLED", "spent_cents": row["spent"],
                        "basis": row["basis"], "alerts": self._alerts(row["day"], cap)}
            return {"ok": True, "hold": hold, "state": row["state"], "spent_cents": row["spent"], "again": True,
                    "alerts": []}

    def release(self, hold):
        with self.lock:
            row = self.rows.get(hold)
            if row is None or row["state"] != "HELD":
                return {"ok": row is not None, "hold": hold, "state": row and row["state"], "again": True}
            row["spent"] = row["reported"]
            row["state"] = "SETTLED" if row["reported"] > 0 else "RELEASED"
            row["basis"] = "measured" if row["reported"] > 0 else "released"
            return {"ok": True, "hold": hold, "state": row["state"], "spent_cents": row["spent"]}

    def settle_job(self, job_id, measure=None):
        """The migration's acs_spend_settle_job, for a released job: it settles
        at what the hold counts, never below what was reported, and never reads
        the job row's measure (written with the member's token; 20261216170000)."""
        with self.lock:
            for row in self.rows.values():
                if row["job"] == job_id and row["state"] == "HELD":
                    row["spent"] = max(self._open(row), row["reported"])
                    row["basis"] = "reserved"
                    row["state"] = "SETTLED"

    def designs_due(self, quiet_s, now=None):
        """The open designs no poll has touched for ``quiet_s`` seconds (the
        migration's acs_spend_watch_designs, without its jobs: the caller looks
        their sessions up)."""
        with self.lock:
            now = time.monotonic() if now is None else now
            return [{"hold": hold, "job_id": row["job"], "held_cents": row["held"], "max_cents": row.get("max")}
                    for hold, row in sorted(self.rows.items(), key=lambda kv: kv[1]["touched"])
                    if row["state"] == "HELD" and row["path"] == "designer" and row["job"]
                    and now - row["touched"] >= quiet_s]

    def status(self):
        with self.lock:
            day, now = self._today(), time.monotonic()
            lines = {}
            for (d, path, is_team, _), (_, seen) in self.queue.items():
                if d == day and now - seen <= QUEUE_TTL_MIN * 60:
                    lines[(path, is_team)] = lines.get((path, is_team), 0) + 1
            keys = set(lines) | {(p, t) for (d, p, t) in self.joined if d == day}
            waiting = [{"path": p, "bucket": "team" if t else "public", "now": lines.get((p, t), 0),
                        "today": self.joined.get((day, p, t), 0)} for p, t in sorted(keys)]
            return {"day": day, "migration": MIGRATION, "writer_registered": True, "counted": self.counted(day),
                    "rows": [],
                    "waiting": waiting,
                    "alerts": [{"scope": s, "threshold": t, "counted_cents": c} for (d, s, t), c in
                               sorted(self.alerts.items()) if d == day]}


MEMORY = MemoryBackend()
_OVERRIDE = None          # tests: set_backend(fake)
_PENDING = []             # settles and releases that did not reach the ledger, tried again later
_PENDING_LOCK = threading.Lock()


def set_backend(backend):
    """Tests only: every call goes to ``backend`` (None restores the choice)."""
    global _OVERRIDE
    _OVERRIDE = backend


def _env():
    # Unset reads as development, as everywhere in the server (acs_understand_api.
    # IS_PRODUCTION); the image sets ACS_ENV=production (Dockerfile, render.yaml).
    # Set but blank, or any other name, is not a development run.
    return os.environ.get("ACS_ENV", "development").strip().lower()


def memory_backend_in_use():
    """The process-local ledger: development and test runs only, with no ledger
    key, and never on a Render host (Render sets RENDER on every service)."""
    return (_OVERRIDE is None and _env() in MEMORY_ENVS and not os.environ.get(KEY_ENV, "").strip()
            and not os.environ.get("RENDER", "").strip())


def ledger_key():
    """(key, source): the ledger's write key, "env" or "derived", or ("", None)."""
    import hashlib
    import hmac
    key = os.environ.get(KEY_ENV, "").strip()
    if key:
        return key, "env"
    base = os.environ.get(DERIVED_FROM_ENV, "").strip()
    if len(base) < 32:
        return "", None
    return hmac.new(base.encode("utf-8"), _DERIVE_LABEL, hashlib.sha256).hexdigest(), "derived"


_KEY_LOGGED = set()


def _log_key_once(key, source):
    import hashlib
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
    if digest not in _KEY_LOGGED:
        _KEY_LOGGED.add(digest)
        LOG.info("spend_ledger_key", source=source, key_sha256=digest)


def backend(store):
    """The ledger for this request, or Unavailable. Never a process-local count
    in production."""
    if _OVERRIDE is not None:
        return _OVERRIDE
    if memory_backend_in_use():
        return MEMORY
    key, source = ledger_key()
    if not key or not 32 <= len(key) <= 256:
        raise Unavailable("ledger key not set")
    _log_key_once(key, source)
    if store is None or not hasattr(store, "_request"):
        raise Unavailable("no signed-in store")
    if getattr(store, "acs_server", False) is True:
        return WatchBackend(store, key)                         # the server's own watcher
    return PostgresBackend(store, key)


def watch_ready():
    """Whether the designs watcher can reach the real ledger here: its key set,
    the project's address and publishable key set, and no process-local ledger."""
    key = ledger_key()[0]
    return _OVERRIDE is None and not memory_backend_in_use() and 32 <= len(key) <= 256 \
        and server_store() is not None


def _log_alerts(answer, path):
    for alert in (answer or {}).get("alerts") or []:
        if isinstance(alert, dict):
            LOG.warn("spend_alert", scope=alert.get("scope"), threshold=alert.get("threshold"),
                     counted_cents=alert.get("counted_cents"), cap_cents=alert.get("cap_cents"), path=path,
                     day=datetime.now(timezone.utc).date().isoformat())


# ── the server's calls ──────────────────────────────────────────────────────
def reserve(store, hold, path, actor_id, cents, job_id=None):
    """Hold ``cents`` for one paid call or job, or raise Refused / Unavailable.
    Returns {"hold", "path", "team", "held_cents", "again"}; "again": the same
    hold key is still held on this path today (a request sent twice), so it is
    not this call's to release. A hold key used before and no longer open raises
    Used (a Refused): nothing starts."""
    if path not in PATHS:
        raise ValueError(path)
    is_team = team(actor_id)
    cap = caps()
    if path == "designer":
        # The session's cap at its start is this hold (round 3): the hold's max_cents.
        cap["designer_session"] = round(float(cents), 4)
    try:
        ledger = backend(store)
        _flush(store)
        answer = ledger.reserve(hold, path, is_team, str(job_id) if job_id else None, round(float(cents), 4), cap,
                                actor=actor_id if isinstance(actor_id, str) and actor_id else None)
    except Unavailable as exc:
        LOG.error("spend_ledger_unavailable", path=path, hold=hold, reason=exc.reason)
        raise
    except Exception as exc:                                    # noqa: BLE001 — fail closed
        LOG.error("spend_ledger_unavailable", path=path, hold=hold, reason=type(exc).__name__,
                  code=getattr(exc, "code", None))
        raise Unavailable(type(exc).__name__)
    if (not answer.get("ok") and answer.get("scope") == "hold") or \
            (answer.get("ok") and answer.get("again") and not _still_open(answer, path)):
        LOG.warn("spend_hold_used", path=path, hold=hold, state=answer.get("state"), held_path=answer.get("path"),
                 day=answer.get("day"))
        raise Used(answer)
    if not answer.get("ok"):
        LOG.warn("spend_refused", path=path, hold=hold, scope=answer.get("scope"), team=is_team,
                 counted_cents=answer.get("counted_cents"), cap_cents=answer.get("cap_cents"), cents=cents,
                 position=answer.get("position"))
        raise Refused(answer.get("scope"), answer)
    LOG.info("spend_reserved", path=path, hold=hold, team=is_team, held_cents=answer.get("held_cents"),
             again=bool(answer.get("again")))
    _log_alerts(answer, path)
    return {"hold": hold, "path": path, "team": is_team, "held_cents": answer.get("held_cents", cents),
            "again": bool(answer.get("again"))}


def _later(kind, hold, store, *args):
    with _PENDING_LOCK:
        if len(_PENDING) < 1000:
            _PENDING.append((kind, hold, store, args))


def _flush(store=None):
    """Settles and releases that did not reach the ledger, tried once more, with
    the store of the call that made them (or this call's)."""
    with _PENDING_LOCK:
        todo = list(_PENDING)
        del _PENDING[:]
    for kind, hold, saved, args in todo:
        try:
            getattr(backend(saved or store), kind)(hold, *args)
            LOG.info("spend_pending_done", hold=hold, kind=kind)
        except Exception:                                       # noqa: BLE001
            _later(kind, hold, saved or store, *args)


def pending():
    with _PENDING_LOCK:
        return len(_PENDING)


def report(store, hold, spent_cents, margin=0, path=None):
    """A running job's spend so far: the hold becomes max(held, spent + margin).
    Never refused; a failure is logged and the job goes on (it is running)."""
    if not hold or not isinstance(spent_cents, (int, float)) or isinstance(spent_cents, bool) or spent_cents < 0:
        return None
    try:
        answer = backend(store).raise_to(hold, round(float(spent_cents), 4), round(float(margin), 4), caps())
    except Exception as exc:                                    # noqa: BLE001
        LOG.warn("spend_raise_failed", hold=hold, path=path, reason=type(exc).__name__)
        return None
    _log_alerts(answer, path)
    return answer


def extend(store, hold, spent_cents, need_cents, path=None):
    """Before a running job's next AI request: grow its hold to ``need_cents``
    (the spend measured so far plus the worst cost of the requests in flight and
    the next one) through the ledger's locked check. Returns {"ok": True, ...},
    or {"ok": False, "stop": REFUSED | UNAVAILABLE}: the request is not sent.
    Never raises (fail closed)."""
    spent = round(max(0.0, float(spent_cents or 0)), 4)
    need = round(float(need_cents), 4)
    try:
        answer = backend(store).extend(hold, spent, need, caps())
    except Unavailable as exc:
        LOG.error("spend_ledger_unavailable", path=path, hold=hold, reason=exc.reason, step="extend")
        return {"ok": False, "stop": UNAVAILABLE}
    except Exception as exc:                                    # noqa: BLE001 — fail closed
        LOG.error("spend_ledger_unavailable", path=path, hold=hold, reason=type(exc).__name__,
                  code=getattr(exc, "code", None), step="extend")
        return {"ok": False, "stop": UNAVAILABLE}
    if not answer.get("ok"):
        LOG.warn("spend_extend_refused", path=path, hold=hold, scope=answer.get("scope"),
                 counted_cents=answer.get("counted_cents"), cap_cents=answer.get("cap_cents"),
                 held_cents=answer.get("held_cents"), need_cents=need, state=answer.get("state"))
        # A hold no longer open (settled or released meanwhile) is not the day's
        # limit: the job's money cannot be checked, and it stops all the same.
        return dict(answer, stop=UNAVAILABLE if answer.get("scope") == "hold" else REFUSED)
    LOG.info("spend_extended", path=path, hold=hold, held_cents=answer.get("held_cents"), need_cents=need)
    _log_alerts(answer, path)
    return answer


def settle(store, hold, cents, path=None):
    """The real cost of a reservation (None: unknown, kept at its held amount).
    A settle that cannot reach the ledger is kept and tried again."""
    if not hold:
        return None
    value = None if cents is None else round(max(0.0, float(cents)), 4)
    try:
        answer = backend(store).settle(hold, value, caps())
    except Exception as exc:                                    # noqa: BLE001
        LOG.warn("spend_settle_failed", hold=hold, path=path, reason=type(exc).__name__)
        _later("settle", hold, store, value, caps())
        return None
    LOG.info("spend_settled", hold=hold, path=path, spent_cents=answer.get("spent_cents"), basis=answer.get("basis"))
    _log_alerts(answer, path)
    return answer


def release(store, hold, path=None):
    """A reservation whose call was never sent."""
    if not hold:
        return None
    try:
        answer = backend(store).release(hold)
    except Exception as exc:                                    # noqa: BLE001
        LOG.warn("spend_release_failed", hold=hold, path=path, reason=type(exc).__name__)
        _later("release", hold, store)
        return None
    LOG.info("spend_released", hold=hold, path=path, state=answer.get("state"))
    return answer


def designs_due(store, quiet_s):
    """The open designs no poll has touched for ``quiet_s`` seconds, oldest
    first: {"hold", "job_id", "held_cents", "max_cents"} and, from the real ledger,
    "project_id" and "session_id" (the job's). Raises Unavailable or PlanError
    when the ledger cannot answer."""
    ledger = backend(store)
    if not hasattr(ledger, "designs_due"):
        raise Unavailable("this ledger lists no designs")
    return ledger.designs_due(quiet_s)


def measured_cents(measure):
    """The cost of a JobMeasure view in cents, or None when no request was priced."""
    if not isinstance(measure, dict) or type(measure.get("requests")) is not int or measure["requests"] < 1:
        return None
    cost = measure.get("cost_usd")
    if not isinstance(cost, (int, float)) or isinstance(cost, bool) or cost < 0:
        return None
    return round(cost * 100, 4)


def settle_measure(store, hold, measure, path=None):
    """Settle from a job's measure: the measured cost when it priced every
    request, else kept at its held amount (an unpriced request has no figure)."""
    cents = measured_cents(measure)
    if cents is not None and isinstance(measure, dict) and measure.get("unpriced_requests"):
        cents = None
    return settle(store, hold, cents, path=path)


def settle_end(store, hold, measure, path=None):
    """A job's end: released when it made no request (every call to the model is
    measured, a failed one too); else settle_measure."""
    if isinstance(measure, dict) and measure.get("requests") == 0:
        return release(store, hold, path=path)
    return settle_measure(store, hold, measure, path=path)


def status(store):
    """Today's ledger for the owner's page (admin accounts only, in Postgres)."""
    ledger = backend(store)
    if isinstance(ledger, PostgresBackend):
        result = store._request("POST", "/rest/v1/rpc/acs_spend_status", {})
        if not isinstance(result, dict):
            raise PlanError("STORE_UNAVAILABLE", "the ledger status is not a document")
        return result
    return ledger.status()
