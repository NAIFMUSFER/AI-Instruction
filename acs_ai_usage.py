# -*- coding: utf-8 -*-
"""What an AI request costs, and what one job spent, for measurement only.

Nothing here enforces a limit, and no limit reads these numbers. The designer's
daily and pilot caps read the provider's own session cost (acs_agent_designer),
the photoreal ledger its own image prices (acs_photoreal), and every other limit
counts requests (acs_rate_limit, acs_provider_budget, the database caps).
tests/remediation/test_ai_cost_measure.py holds this: a change that makes a limit
read an estimate from here fails it.

Prices are the provider's list prices in US dollars per million tokens, taken from
the Anthropic API reference (its models table and its prompt-caching economics,
cached 2026-11-03). A cache write is priced at the 5-minute rate (1.25 times the
input price); the server sets no cache marks, so cache tokens are normally zero.
A model missing from the table is not priced: no figure is invented for it.

A model in the table is always priced from the table, whatever the environment
says. ACS_PRICE_INPUT_PER_MTOK and ACS_PRICE_OUTPUT_PER_MTOK are a fallback for a
model with no list price only (another provider's model, an unknown id), with the
formula they always had (input and output tokens only, no cache terms). An old
value left on the server therefore cannot misprice a listed model.

A list price follows the endpoint that served the call, not only the requested
id: it applies only when the call went to Anthropic's own endpoint. Another
endpoint answering to a claude-* id (DeepSeek's Anthropic-compatible route, an
unknown host) is priced as an unlisted model (priced_id).

price_basis says which prices were used: "list" (the table), "env_fallback" (the
operator's prices, for an unlisted model), "mixed" (one call or job priced on
both), or none when the model has neither and no figure is given. For a job,
"partial" when some of its requests had no figure: its cost_usd is then the
priced part only, and unpriced_requests says how many are missing from it.
"""
import math
import os
import re
from datetime import datetime, timezone

PRICE_SOURCE = "Anthropic list prices (API reference, cached 2026-11-03)"

# model id -> USD per million tokens
LIST_PRICES = {
    "claude-opus-5-5": {"input": 4.00, "output": 20.00, "cache_read": 0.20, "cache_write": 5.00},
    # Opus 5.6 (released 2026-12-21) keeps Opus 5.5's list prices. Without this row
    # every Opus 5.6 request is unpriced and the spend ledger holds it at its worst case.
    "claude-opus-5-6": {"input": 4.00, "output": 20.00, "cache_read": 0.20, "cache_write": 5.00},
    "claude-sonnet-5": {"input": 2.00, "output": 10.00, "cache_read": 0.20, "cache_write": 2.50},
    "claude-sonnet-5-6": {"input": 2.00, "output": 10.00, "cache_read": 0.10, "cache_write": 2.50},
    "claude-haiku-4-5": {"input": 1.00, "output": 5.00, "cache_read": 0.10, "cache_write": 1.25},
}

# The call stage (acs_understand.call_llm ``stage``) -> the kind of request a
# job's measurement groups it under.
REQUEST_KINDS = {
    "brief_read": "reading", "vision": "reading",
    "single": "layout", "plan": "layout", "outline": "layout", "plan_chunk": "layout",
    "detail": "openings", "repair": "repair", "edit": "edit",
}
KINDS = frozenset(REQUEST_KINDS.values()) | {"other"}

BASES = ("list", "env_fallback", "mixed")
ANTHROPIC_HOST = "api.anthropic.com"

_DATED = re.compile(r"^(.+)-20\d{6}$")
_MODEL = re.compile(r"^[A-Za-z0-9._:-]{1,80}$")


def request_kind(stage):
    return REQUEST_KINDS.get(stage, "other") if isinstance(stage, str) else "other"


def _price(raw):
    raw = (raw or "").strip()
    if not raw:
        return None                      # empty means unset, not zero
    try:
        return float(raw)
    except ValueError:
        return None


def fallback():
    """(input, output) per million tokens from the operator's environment, or None.

    Used only for a model with no list price (estimate)."""
    pin = _price(os.environ.get("ACS_PRICE_INPUT_PER_MTOK", ""))
    pout = _price(os.environ.get("ACS_PRICE_OUTPUT_PER_MTOK", ""))
    if pin is None and pout is None:
        return None
    return (pin or 0.0, pout or 0.0)


def list_price(model):
    """The table's prices for a model id (a dated id reads as its alias), or None."""
    if not isinstance(model, str):
        return None
    name = model.strip()
    import acs_openai as OA
    if name == OA.MODEL:
        return {"input": OA.INPUT_USD_M, "output": OA.OUTPUT_USD_M, "cache_read": OA.INPUT_USD_M,
                "cache_write": OA.INPUT_USD_M}
    if name in LIST_PRICES:
        return LIST_PRICES[name]
    dated = _DATED.match(name)
    return LIST_PRICES.get(dated.group(1)) if dated else None


def priced_id(model, provider=None, host=None):
    """The id a paid attempt is priced under.

    The model id itself when the call went to Anthropic's own endpoint (provider
    "anthropic", or not recorded, and the host api.anthropic.com or the SDK's
    default). On any other endpoint "<provider>/<model>", which no list price
    names: the operator's fallback prices, or no figure."""
    model = str(model)
    if provider in (None, "anthropic") and host in (None, "", ANTHROPIC_HOST):
        return model
    label = "deepseek" if provider == "deepseek" or host == "api.deepseek.com" else "unknown"
    return label + "/" + model


def _n(value):
    return value if type(value) is int and value > 0 else 0


def estimate(model, input_tokens, output_tokens, cache_read=0, cache_write=0):
    """(usd, basis) for one model's tokens.

    A listed model: the table's prices, basis "list", whatever the environment
    says. An unlisted model: the operator's fallback prices when set, basis
    "env_fallback"; else (None, None), no figure."""
    price = list_price(model)
    if price is not None:
        cost = (_n(input_tokens) * price["input"] + _n(output_tokens) * price["output"]
                + _n(cache_read) * price["cache_read"] + _n(cache_write) * price["cache_write"]) / 1e6
        return round(cost, 6), "list"
    env = fallback()
    if env is None:
        return None, None
    cost = _n(input_tokens) / 1e6 * env[0] + _n(output_tokens) / 1e6 * env[1]
    return round(cost, 6), "env_fallback"


def bill(billed, model, usage):
    """Add one paid attempt's usage (an SDK usage object) to ``billed``, by model."""
    if usage is None or not isinstance(model, str):
        return
    entry = billed.setdefault(model[:80], {"requests": 0, "input_tokens": 0, "output_tokens": 0,
                                           "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0})
    entry["requests"] += 1
    for key in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"):
        entry[key] += _n(getattr(usage, key, None))


def estimate_billed(billed):
    """(usd, basis) for every paid attempt of one call; (None, None) if any model is unpriced."""
    total, bases = 0.0, set()
    for model, entry in billed.items():
        cost, basis = estimate(model, entry["input_tokens"], entry["output_tokens"],
                               entry["cache_read_input_tokens"], entry["cache_creation_input_tokens"])
        if cost is None:
            return None, None
        total += cost
        bases.add(basis)
    if not bases:
        return None, None
    return round(total, 6), bases.pop() if len(bases) == 1 else "mixed"


def _iso(moment):
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")[:-4] + "Z"


def _now():
    return datetime.now(timezone.utc)


class JobMeasure(object):
    """What one workspace job spent and when each of its phases ran.

    Kept by the server process that runs the job (acs_workspace_http._finish) from
    the worker's progress events, and stored with the job row under
    progress["measure"]. Numbers, kinds, model ids and times only."""

    MAX_PHASES = 40

    def __init__(self, phase=None, now=None):
        self.phases = [{"phase": phase, "start": _iso(now or _now()), "end": None}]
        self.requests = self.paid = self.unpriced = 0
        self.tokens = {"input_tokens": 0, "output_tokens": 0,
                       "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
        self.cost, self.bases, self.models, self.kinds = 0.0, set(), {}, {}

    def phase(self, name, now=None):
        current = self.phases[-1]
        if current["phase"] is None:
            current["phase"] = name
            return
        if current["phase"] == name:
            return
        moment = _iso(now or _now())
        current["end"] = moment
        if len(self.phases) < self.MAX_PHASES:
            self.phases.append({"phase": name, "start": moment, "end": None})

    def usage(self, record, now=None):
        """Add one AI request (one llm_generation event of the job)."""
        if not isinstance(record, dict):
            return
        end = now or _now()
        kind = record.get("kind") if record.get("kind") in KINDS else "other"
        duration = _n(record.get("duration_ms"))
        cost = record.get("cost_usd")
        priced = isinstance(cost, (int, float)) and not isinstance(cost, bool) and math.isfinite(cost) and cost >= 0
        self.requests += 1
        self.paid += _n(record.get("paid_requests"))
        for key in self.tokens:
            self.tokens[key] += _n(record.get(key))
        if priced:
            self.cost += cost
            if record.get("price_basis") in BASES:
                self.bases.add(record["price_basis"])
        else:
            self.unpriced += 1
        model = record.get("model")
        if isinstance(model, str) and _MODEL.match(model) and (model in self.models or len(self.models) < 6):
            self.models[model] = self.models.get(model, 0) + 1
        start = end.timestamp() - duration / 1000.0
        entry = self.kinds.setdefault(kind, {"requests": 0, "paid_requests": 0, "input_tokens": 0,
                                             "output_tokens": 0, "cost_usd": 0.0, "duration_ms": 0,
                                             "start": None, "end": None})
        entry["requests"] += 1
        entry["paid_requests"] += _n(record.get("paid_requests"))
        entry["input_tokens"] += _n(record.get("input_tokens"))
        entry["output_tokens"] += _n(record.get("output_tokens"))
        entry["cost_usd"] = round(entry["cost_usd"] + (cost if priced else 0.0), 6)
        entry["duration_ms"] += duration
        first = datetime.fromtimestamp(start, timezone.utc)
        if entry["start"] is None or _iso(first) < entry["start"]:
            entry["start"] = _iso(first)
        entry["end"] = _iso(end)

    def close(self, now=None):
        if self.phases[-1]["end"] is None:
            self.phases[-1]["end"] = _iso(now or _now())

    def view(self):
        basis = (None if not self.bases else self.bases.copy().pop() if len(self.bases) == 1 else "mixed")
        if basis is not None and self.unpriced:
            basis = "partial"                # cost_usd is the priced requests only
        return {"v": 1, "phases": [dict(p) for p in self.phases],
                "requests": self.requests, "paid_requests": self.paid, **self.tokens,
                "cost_usd": round(self.cost, 6) if self.requests > self.unpriced or not self.requests else None,
                "unpriced_requests": self.unpriced, "price_basis": basis,
                "models": dict(self.models), "kinds": {k: dict(v) for k, v in self.kinds.items()}}
