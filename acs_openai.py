"""OpenAI Responses transport for text. No redirects, remote tools or stored responses.

The sole retry permitted by this adapter is a handoff to the pre-existing
Anthropic path after a definite refusal to start. Never replay a paid stream.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass

PROVIDER = "openai"
LIMIT_KEY = "max_output_tokens"  # the body's own name for what a reply may use
MODEL = "gpt-6.3-astra"
ENDPOINT = "https://api.openai.com/v1/responses"
INPUT_USD_M = 8
OUTPUT_USD_M = 40
# What one design may cost here at most. It was USD 0.80, which left about 13,700
# tokens for the reply: a villa used up to 13,428 of them, and the first apartment
# building a customer asked for was cut off twice (24 Dec 2026). The owner set USD 5
# that day: it is also a design's first money hold (ACS_DESIGNER_RESERVE_CENTS). Only
# what a reply uses is paid; the largest model saved so far (168 rooms) needs 33,000.
DESIGN_LIMIT_MICRO_USD = 5_000_000
DESIGN_LIMIT_CENTS = DESIGN_LIMIT_MICRO_USD // 10_000
DESIGN_OUTPUT_TOKENS = 110_000   # the model's own maximum is 128,000
DESIGN_TIMEOUT_S = 1500          # about 80 tokens a second were measured; this allows 73


def key():
    return os.environ.get("OPENAI_API_KEY", "").strip()


def enabled():
    default = "openai" if os.environ.get("ACS_ENV", "").lower() == "production" else "anthropic"
    # A value left blank in the dashboard is no choice, so it is not a rollback.
    chosen = os.environ.get("ACS_TEXT_PROVIDER", "").strip().lower() or default
    return chosen == "openai" and bool(key())


class Unavailable(Exception):
    """This request could not start. No secret or upstream message is retained."""


class Interrupted(Exception):
    """Outcome unknown. Never launch a second paid generation."""


@dataclass(frozen=True)
class Result:
    text: str
    input_tokens: int
    output_tokens: int
    stop: str

    @property
    def micro_usd(self):
        # Standard short-context list price. Deliberately ignore cache discounts.
        return self.input_tokens * INPUT_USD_M + self.output_tokens * OUTPUT_USD_M


def payload(instructions, prompt, limit, *, design=False):
    obj = {"model": MODEL, "instructions": instructions, "input": "Output format: JSON.\n" + prompt,
           "max_output_tokens": limit, "service_tier": "default", "stream": True, "store": False,
           "reasoning": {"effort": "medium" if design else "low"},
           "text": {"format": {"type": "json_object"}}}
    if design:
        # A byte per input token plus framing leaves a conservative upper
        # bound without a separate token-count API request.
        cost = (len(encode(obj)) + 2048) * INPUT_USD_M
        allowed = (DESIGN_LIMIT_MICRO_USD - cost) // OUTPUT_USD_M
        if allowed < 8192:
            raise Unavailable("size")
        obj["max_output_tokens"] = min(limit, allowed)
    return obj


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def _read(response, deadline):
    status = response.status_code
    if status in (401, 402, 404, 429):
        raise Unavailable("http_%d" % status)
    if status != 200:
        raise Interrupted()
    size = 0
    for line in response.iter_lines():
        size += len(line)
        if time.monotonic() > deadline or size > 16_000_000:
            raise Interrupted()
        if not line.startswith("data:"):
            continue
        event = json.loads(line[5:])
        if event.get("type") not in ("response.completed", "response.incomplete"):
            continue
        data = event["response"]
        usage = data["usage"]
        given, used = usage["input_tokens"], usage["output_tokens"]
        if type(given) is not int or type(used) is not int or given <= 0 or used < 0:
            raise Interrupted()
        if data.get("status") == "incomplete":
            stop = "max_tokens" if (data.get("incomplete_details") or {}).get("reason") == "max_output_tokens" else "refusal"
            return Result("", given, used, stop)
        if data.get("status") != "completed" or event["type"] != "response.completed":
            raise Interrupted()
        parts = [part for item in data["output"] if item.get("type") == "message" for part in item["content"]]
        if any(p.get("type") == "refusal" for p in parts):
            return Result("", given, used, "refusal")
        text = "".join(p["text"] for p in parts if p.get("type") == "output_text").strip()
        return Result(text, given, used, "end_turn" if text else "empty")
    raise Interrupted()


def respond(body, timeout=480):
    import httpx
    token = key()
    if not token:
        raise Unavailable("unconfigured")
    headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json",
               "Accept": "text/event-stream"}
    deadline = time.monotonic() + timeout
    try:
        with httpx.Client(timeout=httpx.Timeout(min(120, timeout), connect=12),
                          follow_redirects=False, trust_env=False) as client:
            with client.stream("POST", ENDPOINT, headers=headers, content=encode(body)) as response:
                return _read(response, deadline)
    except (httpx.ConnectError, httpx.ConnectTimeout):
        raise Unavailable("connect") from None
    except (httpx.HTTPError, KeyError, TypeError, ValueError, AttributeError, UnicodeError):
        raise Interrupted() from None


def text_request(system, prompt, limit, timeout, tel, bill):
    """Participate in the existing per-request allowance and usage ledger."""
    import acs_api_errors as E
    import acs_provider_budget as budget
    body = payload(system, prompt, limit)
    budget.consume()
    try:
        answer = respond(body, timeout)
    except Interrupted:
        raise E.AcsApiError(E.ACS_UPSTREAM_UNAVAILABLE, retryable=False,
                            upstream={"provider": "openai", "outcome_uncertain": True}) from None
    if isinstance(tel.get("_billed"), dict):
        bill(tel["_billed"], MODEL, answer)
    tel.update(provider="openai", model=MODEL, provider_model=MODEL, provider_base_host="api.openai.com",
               input_tokens=answer.input_tokens, output_tokens=answer.output_tokens,
               max_output_tokens=limit, requested_max_tokens=limit, attempts=1,
               output_chars=len(answer.text), completion_chars=len(answer.text),
               stop_reason=answer.stop, transport="stream", complete=answer.stop == "end_turn")
    if not tel["complete"]:
        code = {"max_tokens": E.ACS_UPSTREAM_TRUNCATED, "refusal": E.ACS_UPSTREAM_REFUSED,
                "empty": E.ACS_UPSTREAM_EMPTY_RESPONSE}[answer.stop]
        raise E.AcsApiError(code, upstream={"provider": "openai", "kind": answer.stop})
    return answer.text
