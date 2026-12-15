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

A design nobody watches (no poll has raised its hold for ten minutes) counts at
its session budget until a poll raises it again or it is settled.

Fail closed: when the ledger cannot answer (not installed, key not set or not
registered, database down), no paid work starts and no provider is called.
The process-local memory backend exists only for ACS_ENV development and test
without a ledger key; it is never a fallback.

The request counters of acs_rate_limit (ACS_RL_*) stay as they are; this ledger
is added on top of them.
"""
from __future__ import annotations

from datetime import datetime, timezone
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
MEMORY_ENVS = frozenset({"development", "test"})

# One AI request at its worst, for the hold it needs before it is sent: the
# stage's whole output allowance and an input allowance, at the configured
# model's list price (acs_ai_usage). The input allowances are the largest
# requests measured (BUDGET §2: generation 0.367 USD, edit 0.675 USD at list
# prices), rounded up. The request counts stay the product's (quick 12, resumes
# included; edit 3; reading 1): money, not the count, stops a job early.
INPUT_ALLOWANCE = {"quick": 24000, "retry": 24000, "edit": 100000, "reading": 20000}

# A design not raised by a poll for this long counts at its session budget (the
# migration's interval '10 minutes').
UNWATCHED_S = 600

REFUSED = "SPEND_DAILY_CAP_REACHED"
UNAVAILABLE = "SPEND_LEDGER_UNAVAILABLE"
MESSAGES = {
    REFUSED: "بلغ إنفاق اليوم على الذكاء الاصطناعي حدّه المسموح، فلم يبدأ الطلب ولم يُستخدم أي طلب. "
             "يتجدد الحد مع بداية اليوم التالي (منتصف الليل بتوقيت غرينتش)؛ وصفك وعملك محفوظان.",
    UNAVAILABLE: "تعذّر التحقق من حد الإنفاق اليومي الآن، فلم يبدأ الطلب ولم يُستخدم أي طلب للذكاء الاصطناعي. "
                 "حاول بعد قليل؛ وصفك وعملك محفوظان.",
}


# A job stopped before its next AI request (the hold could not grow): what the
# member reads on the job, by path kind. What was done is kept.
STOPPED = {
    (REFUSED, "job"): "بلغ إنفاق اليوم على الذكاء الاصطناعي حدّه المسموح أثناء التوليد، فتوقف قبل الطلب التالي ولم "
                      "يُرسل. ما أُنجز محفوظ، ويمكنك استئنافه لاحقًا؛ يتجدد الحد مع بداية اليوم التالي "
                      "(منتصف الليل بتوقيت غرينتش).",
    (UNAVAILABLE, "job"): "تعذّر التحقق من حد الإنفاق اليومي قبل الطلب التالي، فتوقف التوليد ولم يُرسل ذلك الطلب. "
                          "ما أُنجز محفوظ، ويمكنك استئنافه بعد قليل.",
    (REFUSED, "edit"): "بلغ إنفاق اليوم على الذكاء الاصطناعي حدّه المسموح قبل أن يكتمل التعديل، فلم يُطبَّق ولم يُرسل "
                       "طلب إضافي. مخططك كما كان، ويمكنك إرسال التعديل مرة أخرى بعد أن يتجدد الحد مع بداية اليوم "
                       "التالي (منتصف الليل بتوقيت غرينتش).",
    (UNAVAILABLE, "edit"): "تعذّر التحقق من حد الإنفاق اليومي قبل أن يكتمل التعديل، فلم يُطبَّق ولم يُرسل طلب إضافي. "
                           "مخططك كما كان؛ أرسل التعديل مرة أخرى بعد قليل.",
    (REFUSED, "reading"): "بلغ إنفاق اليوم على الذكاء الاصطناعي حدّه المسموح، فتوقفت القراءة ولم يُرسل طلبها. وصفك "
                          "محفوظ؛ أعد القراءة بعد أن يتجدد الحد مع بداية اليوم التالي (منتصف الليل بتوقيت غرينتش).",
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
    what a design nobody watches counts at."""
    try:
        import acs_designer_workspace as DW
        return DW.session_budget_cents()
    except Exception:                                           # noqa: BLE001 — its own default
        return 2000


def team(actor_id):
    """The owner and QA accounts: named one by one in ACS_DESIGNER_USER_IDS («*»
    opens the designer to all and names nobody)."""
    listed = {v.strip() for v in os.environ.get("ACS_DESIGNER_USER_IDS", "").split(",") if v.strip()}
    return isinstance(actor_id, str) and bool(actor_id) and actor_id != "*" and actor_id in listed


def _model():
    """The model the AI requests go to, as acs_provider resolves it (its own
    default when ACS_LLM_MODEL is unset); "" when it cannot say (priced at the
    highest listed price)."""
    try:
        import acs_provider as PROV
        return str(PROV.primary().model or "")
    except Exception:                                           # noqa: BLE001 — the dearest price is the safe one
        return ""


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
    """One request at its worst, at list prices: the configured model's, or the
    highest listed price when the model has none."""
    model = _model()
    if USAGE.list_price(model) is None:
        model = max(USAGE.LIST_PRICES, key=lambda m: USAGE.LIST_PRICES[m]["output"])
    usd, _ = USAGE.estimate(model, INPUT_ALLOWANCE[path], _output_allowance(path))
    return usd * 100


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
                return {"ok": True, "hold": hold, "held_cents": row["held"], "state": row["state"], "again": True,
                        "alerts": []}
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
            row["held"] = max(row["held"], spent + margin)
            row["touched"] = time.monotonic()
            return {"ok": True, "hold": hold, "state": "HELD", "held_cents": row["held"],
                    "alerts": self._alerts(row["day"], cap)}

    def extend(self, hold, spent, need, cap):
        with self.lock:
            row = self.rows.get(hold)
            if row is None or row["state"] != "HELD":
                return {"ok": False, "scope": "hold", "hold": hold, "state": row and row["state"]}
            now = time.monotonic()
            grows = need > row["held"]
            if grows:
                got, mine = self.counted(row["day"]), self._open(row, now)
                for scope in (("team",) if row["team"] else (row["path"], "total")):
                    if got[scope] - mine + max(need, mine) > cap[scope]:
                        return {"ok": False, "scope": scope, "hold": hold, "held_cents": row["held"],
                                "need_cents": need, "counted_cents": got[scope], "cap_cents": cap[scope]}
            row["held"] = max(row["held"], need)
            row["reported"] = max(row["reported"], spent)
            row["touched"] = now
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

    def settle_job(self, job_id, measure):
        """The migration's acs_spend_settle_job, for a released job."""
        cents = None
        if isinstance(measure, dict) and type(measure.get("requests")) is int and measure["requests"] > 0 \
                and isinstance(measure.get("cost_usd"), (int, float)) and not isinstance(measure["cost_usd"], bool) \
                and 0 <= measure["cost_usd"] <= 10000 and not measure.get("unpriced_requests"):
            cents = round(measure["cost_usd"] * 100, 4)
        with self.lock:
            for row in self.rows.values():
                if row["job"] == job_id and row["state"] == "HELD":
                    vouched = max(row["held"], row["reported"])     # the member's measure is believed within it
                    row["spent"] = max(self._open(row), row["reported"]) if cents is None \
                        else max(min(cents, vouched), row["reported"])
                    row["basis"] = "reserved" if cents is None else "measured"
                    row["state"] = "SETTLED"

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
            return {"day": day, "writer_registered": True, "counted": self.counted(day), "rows": [],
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


def backend(store):
    """The ledger for this request, or Unavailable. Never a process-local count
    in production."""
    if _OVERRIDE is not None:
        return _OVERRIDE
    if memory_backend_in_use():
        return MEMORY
    key = os.environ.get(KEY_ENV, "").strip()
    if not key or not 32 <= len(key) <= 256:
        raise Unavailable("ledger key not set")
    if store is None or not hasattr(store, "_request"):
        raise Unavailable("no signed-in store")
    return PostgresBackend(store, key)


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
    hold key was reserved before (a request sent twice), so it is not this
    call's to release."""
    if path not in PATHS:
        raise ValueError(path)
    is_team = team(actor_id)
    cap = caps()
    if path == "designer":
        cap["designer_session"] = designer_session_cents()     # what it counts at when nobody watches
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
