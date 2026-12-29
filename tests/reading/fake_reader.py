"""The service of a dry run: it answers with a reply made from the labels, and can spoil it on purpose.

``read_facts`` stands in for acs_facts_read.read_facts in the runner's worker process. It holds the network
shut and refuses to work beside a provider's key, so a dry run that ends well sent nothing.
"""
from __future__ import annotations

import copy
import os
import random
import socket
import sys
import time

TARGET = "fake_reader:read_facts"
WORST_CENTS = 8.0                                          # what the default service costs at the most (contract 4.2)
_KEYS = ("ANTHROPIC", "OPENAI", "ACS_LLM", "ACS_ANTHROPIC", "ACS_OPENAI", "FAL_", "ACS_TEXT_PROVIDER", "ACS_READING_FACTS",
         "ACS_ALLOWED_MODELS", "ACS_PRICE")
asked_outside = []                                         # what tried to reach the network in this process


def without_keys(environ=os.environ):
    """Takes everything a provider is reached or paid with out of the environment. Names alone are read."""
    for name in [n for n in environ if n.upper().startswith(_KEYS) or "API_KEY" in n.upper()]:
        del environ[name]


def shut_the_network():
    """Every way out of this process raises, and is counted."""
    def refuse(*args, **kwargs):
        asked_outside.append(1)
        raise ConnectionError("a dry run reaches no network")
    socket.create_connection = socket.getaddrinfo = refuse
    socket.socket.connect = socket.socket.connect_ex = refuse


def read_facts(text, max_provider_calls=1, service="text", raw=None, act=None, seconds=0.5):
    """What acs_facts_read.read_facts gives, and how often this worker tried the network. ``act`` fails as a
    service or a worker can."""
    shut_the_network()
    before = len(asked_outside)                            # a forked worker holds the list of its parent
    if any(n.upper().startswith(_KEYS) or "API_KEY" in n.upper() for n in os.environ):
        raise RuntimeError("a provider's key reached the worker of a dry run")
    if act == "die":                                       # the worker is killed: nobody knows what was paid
        os._exit(9)
    if act == "hang":
        time.sleep(600)
    if act == "call":
        try:
            socket.create_connection(("127.0.0.1", 9))
        except ConnectionError:
            pass
    if act == "lost":
        raise RuntimeError("the line broke")
    usage = {"input": 2000 + len(text), "output": len(raw or "") // 2, "cents": 2.5, "seconds": seconds}
    if act in ("unsent", "refused", "too_long"):
        import acs_api_errors as E
        from acs_plan_review import PlanError
        if act == "too_long":
            raise PlanError("FACTS_TOO_LONG", "")
        raise E.AcsApiError(E.ACS_UPSTREAM_CONNECTION if act == "unsent" else E.ACS_UPSTREAM_REFUSED, retryable=False,
                            upstream={"sent": False} if act == "unsent" else {"usage": usage})
    return {"raw": raw, "provider_calls": 1, "usage": usage, "asked_outside": len(asked_outside) - before}


# ── faults ───────────────────────────────────────────────────────────────────
_OTHER_ROLE = {"majlis": "store", "store": "majlis", "kitchen": "office", "bathroom": "store", "wc": "store", "bedroom": "office", "room": "office"}
_OTHER_SIDE = {"N": "S", "S": "N", "E": "W", "W": "E", "front": "back", "back": "front", "sides": "front", "all": "back"}
_OTHER_WHAT = {"footprint": "total", "total": "footprint", "clear": "floor", "floor": "building", "building": "clear"}


def _quote(fact, _):
    return {**fact, "quote": fact["quote"] + " زيادة"}


def _number(fact, _):
    for name in ("value", "total", "above", "area", "w", "d", "width"):
        if name in fact:
            return {**fact, name: fact[name] + 1}
    return None


def _scope(fact, kinds):
    if fact.get("scope"):
        return {k: v for k, v in fact.items() if k not in ("scope", "scope_quote")}
    if fact.get("only") or "flat" not in kinds[fact["kind"]].get("scopes", ()):
        return None
    return {**fact, "scope": "flat", "scope_quote": fact["quote"]}


def _role(fact, _):
    if not fact.get("role") or fact["kind"] == "entrance":
        return None
    return {**{k: v for k, v in fact.items() if k != "name"}, "role": _OTHER_ROLE.get(fact["role"], "bathroom")}


def _side(fact, _):
    return {**fact, "side": _OTHER_SIDE[fact["side"]]} if fact.get("side") else None


def _what(fact, _):
    return {**fact, "what": _OTHER_WHAT[fact["what"]]} if fact.get("what") else None


def _state(fact, kinds):
    if "state" not in kinds[fact["kind"]].get("codes", ()):
        return None
    return {**fact, "state": "asked" if fact.get("state") == "ruled_out" else "ruled_out"}


def _kind(fact, _):
    keep = {k: v for k, v in fact.items() if k in ("quote", "scope", "scope_quote", "only", "part_of", "when", "bound")}
    kind = fact["kind"]
    if kind in ("plot", "building"):
        other = {**fact, "kind": "building" if kind == "plot" else "plot"}
        other.pop("what", None)
        return other
    if kind in ("rooms", "flats", "parking", "docks") and "value" in fact:
        return {**keep, "kind": "docks" if kind == "parking" else "parking" if kind == "docks" else "flats" if kind == "rooms" else "rooms",
                "value": fact["value"], **({"role": "room"} if kind == "flats" else {})}
    if kind in ("annex", "basement"):
        return {**fact, "kind": "basement" if kind == "annex" else "annex"}
    if kind == "room_size":
        return {**keep, "kind": "building", **{k: fact[k] for k in ("w", "d") if k in fact}}
    if kind == "room_area":
        return {**keep, "kind": "building", "area": fact["value"]}
    if kind == "storeys" and "total" in fact:
        return {**keep, "kind": "basement", "value": fact["total"]}
    return {**keep, "kind": "entrance", "side": fact["side"]} if kind == "street" and "side" in fact else None


FAULTS = {"quote": _quote, "number": _number, "scope": _scope, "role": _role, "side": _side, "kind": _kind, "what": _what, "state": _state,
          "drop": lambda fact, _: [], "cut": None, "slow": None}


def spoil(reply, kind, rate, seed):
    """(the reply with ``kind`` planted in a share of its facts, how many). The same seed plants the same."""
    from acs_facts import KINDS
    chance, facts, planted = random.Random("%s %s" % (kind, seed)), [], 0
    for fact in reply["facts"]:
        other = FAULTS[kind](copy.deepcopy(fact), KINDS) if chance.random() < rate and fact["kind"] not in ("unclear", "wish") else None
        planted += other is not None
        facts += [fact] if other is None else [other] if other else []
    return {**reply, "facts": facts}, planted


if __name__ == "__main__":
    sys.exit("run tests/reading/run_reading.py")
