"""One text request to the second provider, with the interface of acs_openai.

The full designer opens a managed session there: many turns, up to USD 5 and about
17 minutes a design. This asks the same model for the whole design in one streamed
request, as the first provider is asked, so the same review, reading of the
description and correction follow it (acs_openai_design). No tools, no stored
conversation, no redirects, and never a second paid try of the same request.
"""
from __future__ import annotations

import json
import re
import time

import acs_agent_designer as D
from acs_openai import (DESIGN_LIMIT_CENTS, DESIGN_LIMIT_MICRO_USD, DESIGN_OUTPUT_TOKENS,  # noqa: F401
                        DESIGN_TIMEOUT_S, Interrupted, Unavailable, encode)
from acs_openai import Result as _Result

PROVIDER = "anthropic"
LIMIT_KEY = "max_tokens"         # the body's own name for what a reply may use
MODEL = D.MODEL
ENDPOINT = D.API + "/v1/messages"
INPUT_USD_M = 4                 # list prices of the designer's models (a test holds them to the price table)
OUTPUT_USD_M = 20
# Its thinking cannot be turned off; the effort says how much of it there is. A whole
# design is drawn in one go here, with no tool to check it, so it is given more.
EFFORT = {True: "high", False: "medium"}
MAX_BYTES = 16_000_000
_STOPS = {"end_turn": "end_turn", "stop_sequence": "end_turn", "max_tokens": "max_tokens",
          "model_context_window_exceeded": "max_tokens", "refusal": "refusal"}
# Refused before anything ran, so nothing is paid: the request itself, the key, the
# credit (a 400 or 402), the size, the rate, and a service with no room for it.
_REFUSED = frozenset({400, 401, 402, 403, 404, 413, 429, 529})


class Result(_Result):
    @property
    def micro_usd(self):
        return self.input_tokens * INPUT_USD_M + self.output_tokens * OUTPUT_USD_M


def key():
    try:
        return D.api_key()
    except D.DesignerError:
        return ""


def enabled():
    return bool(key())


def payload(instructions, prompt, limit, *, design=False):
    obj = {"model": MODEL, "system": instructions, "max_tokens": limit, "stream": True,
           "output_config": {"effort": EFFORT[bool(design) and limit > 20_000]},
           "messages": [{"role": "user", "content": "Reply with the JSON object alone: no Markdown, no other words.\n" + prompt}]}
    if design:
        cost = (len(encode(obj)) + 2048) * INPUT_USD_M      # a byte per input token, an upper bound
        allowed = (DESIGN_LIMIT_MICRO_USD - cost) // OUTPUT_USD_M
        if allowed < 8192:
            raise Unavailable("size")
        obj["max_tokens"] = min(limit, allowed)
    return obj


def _object(text):
    """The JSON object in a reply that may put a fence or a word around it."""
    start, end = text.find("{"), text.rfind("}")
    return text[start:end + 1] if 0 <= start < end else text.strip()


def _tokens(usage, *names):
    out = 0
    for name in names:
        value = usage.get(name)
        if value is None:
            continue
        if type(value) is not int or value < 0:
            raise Interrupted()
        out += value
    return out


def _kind(response):
    """The service's own name for a refusal, never its message."""
    try:
        name = str(json.loads(response.read())["error"]["type"])
    except Exception:                               # noqa: BLE001 - the status alone is enough
        return ""
    return name if re.fullmatch(r"[a-z_]{1,40}", name) else ""


def _read(response, deadline):
    if response.status_code in _REFUSED:
        raise Unavailable(("http_%d %s" % (response.status_code, _kind(response))).strip())
    if response.status_code != 200:
        raise Interrupted()
    size, given, used, stop, parts = 0, 0, 0, None, []
    for line in response.iter_lines():
        size += len(line)
        if time.monotonic() > deadline or size > MAX_BYTES:
            raise Interrupted()
        if not line.startswith("data:"):
            continue
        event = json.loads(line[5:])
        kind = event.get("type")
        if kind == "message_start":
            # What a cache read or wrote is counted at the full price: never less than was paid.
            given = _tokens(event["message"]["usage"], "input_tokens", "cache_read_input_tokens",
                            "cache_creation_input_tokens")
        elif kind == "content_block_delta" and event["delta"].get("type") == "text_delta":
            parts.append(event["delta"]["text"])
        elif kind == "message_delta":
            stop = event["delta"].get("stop_reason") or stop
            used = _tokens(event.get("usage") or {}, "output_tokens") or used
        elif kind == "error":
            raise Interrupted()
        elif kind == "message_stop":
            break
    else:
        raise Interrupted()                         # cut before its end: the outcome is unknown
    if given <= 0 or stop not in _STOPS:
        raise Interrupted()
    stop = _STOPS[stop]
    text = _object("".join(parts)) if stop == "end_turn" else ""
    return Result(text, given, used, stop if text or stop != "end_turn" else "empty")


def respond(body, timeout=480):
    import httpx
    token = key()
    if not token:
        raise Unavailable("unconfigured")
    headers = {"x-api-key": token, "anthropic-version": D.API_VERSION, "Content-Type": "application/json",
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
