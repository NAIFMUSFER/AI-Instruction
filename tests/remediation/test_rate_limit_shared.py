#!/usr/bin/env python3
"""The quick-request limits counted in the project's Postgres (review
2026-11-30, finding #21; acs_rate_limit §6b, migration
20261201120000_acs_rate_limit_windows.sql).

acs_rate_limit kept a member's window counters in one process's memory: a
restart reset every count, and a second instance would have doubled every
limit. Here, against a stand-in of public.acs_rate_limit_check that keeps the
SQL's rules (one atomic decision-and-count per call, windows aligned to the
hour and the UTC day, the settings' ceilings, the subject taken from the
member's token), and through the real SupabasePlanStore wire:

  * restart: a new limiter (empty memory) over the same counters keeps the
    count, and refuses where the process-local limiter alone would admit;
  * two instances share one count instead of one each;
  * concurrent checks from two instances admit exactly the limit, each with
    one call that decides and counts (no read-then-write on the client);
  * window roll-over: the hour starts again at the hour, the day keeps
    counting until UTC midnight, and Retry-After is the time to the window end;
  * fallback: before the migration (PostgREST 404 naming the function), when
    the database is unreachable or answers nonsense, the in-process limits
    stand exactly as before (never fewer), and /health says which store is
    active and why;
  * no subject change: the call carries the member's own token and no
    identity, IP or service key.

The real SQL is exercised on PostgreSQL in test_rate_limit_postgres.py.
"""
from __future__ import annotations

import json
import math
import os
import sys
import threading
import unittest
import urllib.error
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)

import acs_rate_limit as RL                                       # noqa: E402
from acs_plan_review import PlanError                             # noqa: E402
import acs_supabase_plan_store as STORE                           # noqa: E402
from acs_supabase_plan_store import SupabasePlanStore             # noqa: E402

ACTOR = "11111111-1111-4111-8111-111111111111"
OTHER = "22222222-2222-4222-8222-222222222222"
HOUR0 = 1_796_119_200            # 2026-12-01T10:00:00Z, on an hour and 10 h into a UTC day
WIDE = {"gen_hour": 1000, "gen_day": 1000, "edit_hour": 1000, "global_day": 100000}


class Database:
    """public.acs_rate_limit_check as the migration writes it. One lock per
    call stands for the row locks of its upserts; a refusal counts nothing."""

    def __init__(self, now, settings=None):
        self.now = now
        self.rows = {}
        self.lock = threading.Lock()
        self.settings = dict(settings or RL.DEFAULT_LIMITS)

    def _hit(self, name, subject, window, limit, consume):
        start = math.floor(self.now / window) * window
        wait = max(1, min(window, math.ceil(start + window - self.now)))
        key = (name, subject, start)
        n = self.rows.get(key, 0)
        if consume and n < limit:
            self.rows[key] = n + 1
            return True, 0
        return (False, wait) if n >= limit else (True, 0)

    def check(self, actor, payload):
        with self.lock:
            kind = payload["p_kind"]
            if kind not in ("gen", "edit"):
                raise PlanError("STORE_UNAVAILABLE", "22023")
            lim = {k: min(payload.get("p_" + k) or self.settings[k], self.settings[k]) for k in self.settings}
            subject = "actor:" + actor
            steps = [("global_day", "ALL", 86400, False)]
            steps += ([("gen_hour", subject, 3600, True), ("gen_day", subject, 86400, True)] if kind == "gen"
                      else [("edit_hour", subject, 3600, True)])
            steps += [("global_day", "ALL", 86400, True)]
            for name, who, window, consume in steps:
                ok, wait = self._hit(name, who, window, lim[name], consume)
                if not ok:
                    return {"allowed": False, "scope": name, "retry_after": wait}
            return {"allowed": True, "scope": None, "retry_after": 0}

    def count(self, name, subject):
        window = 3600 if name.endswith("hour") else 86400
        return self.rows.get((name, subject, math.floor(self.now / window) * window), 0)


class MemberStore:
    """The member's store: its token is the subject; it records every call."""

    def __init__(self, db, actor=ACTOR):
        self.db, self.actor_id, self.calls = db, actor, []

    def _request(self, method, path, payload=None, **kwargs):
        self.calls.append((method, path, dict(payload or {})))
        if method != "POST" or path != RL.SHARED_PATH:
            raise AssertionError(path)
        return self.db.check(self.actor_id, payload)


def limiter(limits=None):
    return RL.RateLimiter(backend=RL.MemoryBackend(), limits=limits or dict(RL.DEFAULT_LIMITS),
                          fail_policy=RL.FAIL_CLOSED)


def supabase(transport, actor=ACTOR):
    return SupabasePlanStore("https://example.supabase.co", "sb_publishable_ci_only", "member-access-token",
                             actor_id=actor, transport=transport)


def answer(status, reply):
    """A transport answering every request with (status, reply as JSON)."""
    seen = []

    def transport(*, method, url, headers, body=None, timeout):
        seen.append({"method": method, "url": url, "headers": dict(headers), "body": body})
        return status, json.dumps(reply).encode("utf-8")
    return transport, seen


MISSING = {"code": "PGRST202", "details": "Searched for the function public.acs_rate_limit_check with parameters "
           "p_edit_hour, p_gen_day, p_gen_hour, p_global_day, p_kind or with a single unnamed json/jsonb parameter, "
           "but no matches were found in the schema cache.", "hint": None,
           "message": "Could not find the function public.acs_rate_limit_check(p_edit_hour, p_gen_day, p_gen_hour, "
                      "p_global_day, p_kind) in the schema cache"}


class RestartAndInstances(unittest.TestCase):
    def test_a_restart_keeps_the_count(self):
        db = Database(HOUR0 + 600)
        first = limiter()
        admitted = [first.check("actor:" + ACTOR, "gen", now=db.now, store=MemberStore(db))["allowed"]
                    for _ in range(8)]
        self.assertEqual(admitted, [True] * 8)
        self.assertEqual(db.count("gen_hour", "actor:" + ACTOR), 8)
        # The process restarts: a new limiter, its memory empty.
        restarted = limiter()
        d = restarted.check("actor:" + ACTOR, "gen", now=db.now, store=MemberStore(db))
        self.assertFalse(d["allowed"], "the restart must not hand back the hour's 8 generations")
        self.assertEqual((d["code"], d["scope"], d["retry_after"]), (RL.ACS_RATE_LIMITED, RL.SCOPE_GEN_HOUR, 3000))
        self.assertIn("8", d["message"])
        # Witness: the process-local limiter alone admits again after a restart.
        self.assertTrue(limiter().check("actor:" + ACTOR, "gen", now=db.now)["allowed"])

    def test_two_instances_share_one_count(self):
        db = Database(HOUR0 + 60)
        a, b = limiter(), limiter()
        results = [(a if i % 2 else b).check("actor:" + ACTOR, "edit", now=db.now, store=MemberStore(db))
                   for i in range(40)]
        self.assertEqual(sum(r["allowed"] for r in results), 30, "one quota of 30 an hour for both instances")
        self.assertEqual({r["scope"] for r in results if not r["allowed"]}, {RL.SCOPE_EDIT_HOUR})
        # Witness: two process-local limiters admit 30 each.
        a2, b2 = limiter(), limiter()
        local = [(a2 if i % 2 else b2).check("actor:" + ACTOR, "edit", now=db.now) for i in range(80)]
        self.assertEqual(sum(r["allowed"] for r in local), 60)

    def test_the_platform_day_is_one_count_for_every_instance(self):
        db = Database(HOUR0, settings=dict(RL.DEFAULT_LIMITS, global_day=5))
        instances = [limiter(dict(RL.DEFAULT_LIMITS, global_day=5)) for _ in range(3)]
        actors = ["%08d-0000-4000-8000-000000000000" % n for n in range(6)]
        results = [instances[n % 3].check("actor:" + a, "gen", now=db.now, store=MemberStore(db, a))
                   for n, a in enumerate(actors)]
        self.assertEqual([r["allowed"] for r in results], [True] * 5 + [False])
        self.assertEqual(results[-1]["scope"], RL.SCOPE_GLOBAL_DAY)
        # Audit AR-10: the service's day, with the wait of its sliding window.
        self.assertEqual(results[-1]["message"], RL.global_message(results[-1]["retry_after"]))
        self.assertEqual(db.count("global_day", "ALL"), 5)


class Atomicity(unittest.TestCase):
    def test_concurrent_checks_from_two_instances_admit_exactly_the_limit(self):
        db = Database(HOUR0 + 1200)
        instances = [limiter(WIDE), limiter(WIDE)]      # memory out of the way: the database decides
        stores, admitted, start = [], [], threading.Barrier(16)
        lock = threading.Lock()

        def worker(i):
            store = MemberStore(db)
            with lock:
                stores.append(store)
            start.wait()
            for _ in range(5):
                d = instances[i % 2].check("actor:" + ACTOR, "gen", now=db.now, store=store)
                with lock:
                    admitted.append(d["allowed"])

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(16)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sum(admitted), 8, "80 attempts, a limit of 8 (the settings' ceiling over 1000 asked)")
        self.assertEqual(db.count("gen_hour", "actor:" + ACTOR), 8, "a refusal counts nothing")
        calls = [c for s in stores for c in s.calls]
        # One call per check, and it is the call that decides and counts: no
        # read of the counter followed by a write from the client.
        self.assertEqual(len(calls), 80)
        self.assertEqual({(m, p) for m, p, _ in calls}, {("POST", RL.SHARED_PATH)})


class WindowRollOver(unittest.TestCase):
    def test_the_hour_starts_again_and_the_day_keeps_counting(self):
        db = Database(HOUR0 + 3599)
        lim = limiter(WIDE)
        store = MemberStore(db)
        self.assertEqual(sum(lim.check("actor:" + ACTOR, "gen", now=db.now, store=store)["allowed"]
                             for _ in range(9)), 8)
        refused = lim.check("actor:" + ACTOR, "gen", now=db.now, store=store)
        self.assertEqual((refused["scope"], refused["retry_after"]), (RL.SCOPE_GEN_HOUR, 1))
        db.now = HOUR0 + 3600                                    # 11:00:00Z: a new hour
        self.assertTrue(lim.check("actor:" + ACTOR, "gen", now=db.now, store=store)["allowed"])
        for hour in (1, 2):                                      # the day reaches 24
            db.now = HOUR0 + 3600 * hour + 5
            for _ in range(8):
                lim.check("actor:" + ACTOR, "gen", now=db.now, store=store)
        self.assertEqual(db.count("gen_day", "actor:" + ACTOR), 24)
        db.now = HOUR0 + 3 * 3600 + 5
        self.assertTrue(lim.check("actor:" + ACTOR, "gen", now=db.now, store=store)["allowed"])
        day = lim.check("actor:" + ACTOR, "gen", now=db.now, store=store)
        self.assertEqual(db.count("gen_day", "actor:" + ACTOR), 25)
        self.assertEqual(day["scope"], RL.SCOPE_GEN_DAY)
        midnight = (HOUR0 // 86400 + 1) * 86400
        self.assertEqual(day["retry_after"], midnight - db.now)
        self.assertEqual(day["retry_after"], 39595)                 # 13:00:05Z to 24:00Z
        db.now = midnight                                         # a new UTC day
        self.assertTrue(lim.check("actor:" + ACTOR, "gen", now=db.now, store=store)["allowed"])

    def test_one_member_does_not_spend_another_members_hour(self):
        db = Database(HOUR0 + 10)
        lim = limiter(WIDE)
        for _ in range(8):
            lim.check("actor:" + ACTOR, "gen", now=db.now, store=MemberStore(db, ACTOR))
        self.assertFalse(lim.check("actor:" + ACTOR, "gen", now=db.now, store=MemberStore(db, ACTOR))["allowed"])
        self.assertTrue(lim.check("actor:" + OTHER, "gen", now=db.now, store=MemberStore(db, OTHER))["allowed"])


class Fallback(unittest.TestCase):
    def test_before_the_migration_the_process_limits_stand_and_health_says_so(self):
        transport, seen = answer(404, MISSING)
        lim = limiter(dict(RL.DEFAULT_LIMITS, gen_hour=2))
        before = RL.health_status(limiter=lim, env={})
        self.assertEqual((before["store"], before["shared"]["state"]), ("memory", RL.SHARED_UNVERIFIED))
        store = supabase(transport)
        results = [lim.check("actor:" + ACTOR, "gen", now=HOUR0, store=store) for _ in range(3)]
        self.assertEqual([r["allowed"] for r in results], [True, True, False], "the in-process limit is kept")
        self.assertEqual(results[2]["scope"], RL.SCOPE_GEN_HOUR)
        self.assertEqual(len(seen), 2, "a request the process refuses costs no database call")
        h = RL.health_status(limiter=lim, env={"ACS_ENV": "production", "ACS_SINGLE_INSTANCE": "1"})
        self.assertEqual(h["store"], "memory")
        self.assertEqual(h["shared"]["state"], RL.SHARED_NOT_INSTALLED)
        self.assertEqual(h["shared"]["last_fallback"], RL.SHARED_MISSING_CODE)
        self.assertEqual(h["shared"]["rpc"], "acs_rate_limit_check")
        self.assertIn("SHARED_STORE_NOT_INSTALLED", h["warnings"])
        self.assertIn("PROCESS_LOCAL_RATE_LIMIT", h["warnings"])
        self.assertTrue(h["production_invariant"]["ok"])

    def test_an_unreachable_database_keeps_the_process_limits(self):
        # The store's own transport (urllib), its network failing.
        for failure in (urllib.error.URLError("db-host.internal:5432 refused"), TimeoutError("db-host.internal")):
            lim = limiter(dict(RL.DEFAULT_LIMITS, edit_hour=1))
            with patch.object(STORE.urllib.request, "urlopen", side_effect=failure) as opened:
                first = lim.check("actor:" + ACTOR, "edit", now=HOUR0, store=supabase(None))
                second = lim.check("actor:" + ACTOR, "edit", now=HOUR0, store=supabase(None))
            self.assertEqual(opened.call_count, 1)
            self.assertTrue(first["allowed"])
            self.assertFalse(second["allowed"], "never fewer limits than before the shared store")
            h = RL.health_status(limiter=lim, env={})
            self.assertEqual((h["store"], h["shared"]["state"]), ("memory", RL.SHARED_UNREACHABLE))
            self.assertEqual(h["shared"]["last_fallback"], "STORE_UNAVAILABLE")
            self.assertIn("SHARED_STORE_UNREACHABLE", h["warnings"])
            self.assertNotIn("db-host.internal", json.dumps(h))

    def test_an_error_or_a_malformed_answer_keeps_the_process_limits(self):
        for status, body, kind in ((500, {"message": "boom"}, "STORE_UNAVAILABLE"),
                                   (200, [], "MALFORMED_ANSWER"),
                                   (200, {"allowed": "yes"}, "MALFORMED_ANSWER"),
                                   (200, {"allowed": False, "scope": "elsewhere", "retry_after": 5}, "MALFORMED_ANSWER"),
                                   (200, {"allowed": False, "scope": "gen_hour", "retry_after": 0}, "MALFORMED_ANSWER")):
            transport, _ = answer(status, body)
            lim = limiter()
            self.assertTrue(lim.check("actor:" + ACTOR, "gen", now=HOUR0, store=supabase(transport))["allowed"])
            h = RL.health_status(limiter=lim, env={})
            self.assertEqual((h["shared"]["state"], h["shared"]["last_fallback"]), (RL.SHARED_UNREACHABLE, kind))

    def test_a_store_of_another_subject_is_not_used(self):
        db = Database(HOUR0)
        lim = limiter()
        store = MemberStore(db, OTHER)
        self.assertTrue(lim.check("actor:" + ACTOR, "gen", now=db.now, store=store)["allowed"])
        self.assertTrue(lim.check("203.0.113.9", "gen", now=db.now, store=MemberStore(db))["allowed"])
        self.assertEqual(store.calls, [])
        self.assertEqual(db.rows, {})
        shared = RL.health_status(limiter=lim, env={})["shared"]
        self.assertEqual((shared["state"], shared["fallbacks"], shared["last_fallback"]),
                         (RL.SHARED_UNVERIFIED, 2, "SUBJECT_MISMATCH"), "the store was never asked")

    def test_a_refusal_of_the_process_or_a_closed_backend_makes_no_call(self):
        db = Database(HOUR0)
        store = MemberStore(db)
        lim = limiter(dict(RL.DEFAULT_LIMITS, gen_hour=1))
        lim.check("actor:" + ACTOR, "gen", now=db.now, store=store)
        refused = lim.check("actor:" + ACTOR, "gen", now=db.now, store=store)
        self.assertFalse(refused["allowed"])
        self.assertEqual(len(store.calls), 1)

        class Down(RL.RateLimitBackend):
            def hit(self, *a, **k):
                raise RL.BackendOperationError("down")

            def healthy(self):
                return False
        closed = RL.RateLimiter(backend=Down(), fail_policy=RL.FAIL_CLOSED)
        d = closed.check("actor:" + ACTOR, "gen", store=store)
        self.assertFalse(d["allowed"])
        self.assertTrue(d["degraded"], "fail closed stays fail closed")
        self.assertEqual(len(store.calls), 1)

    def test_a_request_the_shared_counters_refuse_spends_nothing_in_the_process(self):
        """Review 60: the in-process hour, day and platform day were spent before
        the shared counters refused, so a refused member used up the process's
        day and a guest on the same process was refused for nothing served."""
        class Refusing:
            def check(self, store, identity, kind, limits):
                return False, 3600, RL.SCOPE_GEN_DAY

        limits = dict(RL.DEFAULT_LIMITS, global_day=2)
        lim = RL.RateLimiter(backend=RL.MemoryBackend(), limits=limits, fail_policy=RL.FAIL_CLOSED,
                             shared=Refusing())
        member = "actor:" + ACTOR
        for i in range(30):
            d = lim.check(member, "gen", now=HOUR0 + i, store=MemberStore(Database(HOUR0)))
            self.assertEqual((d["allowed"], d["scope"]), (False, RL.SCOPE_GEN_DAY))
        for _ in range(3):
            self.assertFalse(lim.check(member, "edit", now=HOUR0 + 40, store=MemberStore(Database(HOUR0)))["allowed"])
        for scope, who in ((RL.SCOPE_GEN_HOUR, member), (RL.SCOPE_GEN_DAY, member),
                           (RL.SCOPE_EDIT_HOUR, member), (RL.SCOPE_GLOBAL_DAY, "")):
            self.assertEqual(lim.peek(scope, who, now=HOUR0 + 60), 0, scope + " spent by a refused request")
        guest = [lim.check("203.0.113.9", "gen", now=HOUR0 + 60)["allowed"] for _ in range(3)]
        self.assertEqual(guest, [True, True, False], "the platform's in-process day is whole for a guest")

    def test_an_admitted_request_is_spent_once_in_each_place(self):
        db = Database(HOUR0 + 30)
        lim = limiter()
        for _ in range(3):
            self.assertTrue(lim.check("actor:" + ACTOR, "gen", now=db.now, store=MemberStore(db))["allowed"])
        self.assertEqual((lim.peek(RL.SCOPE_GEN_HOUR, "actor:" + ACTOR, now=db.now),
                          lim.peek(RL.SCOPE_GEN_DAY, "actor:" + ACTOR, now=db.now),
                          lim.peek(RL.SCOPE_GLOBAL_DAY, now=db.now)), (3, 3, 3))
        self.assertEqual((db.count("gen_hour", "actor:" + ACTOR), db.count("global_day", "ALL")), (3, 3))
        # Refused in the process: spent there as it always was (the hour, not the
        # day it stopped at), and the shared counters are not asked.
        tight = limiter(dict(RL.DEFAULT_LIMITS, gen_day=1))
        store = MemberStore(db)
        tight.check("actor:" + OTHER, "gen", now=db.now, store=MemberStore(db, OTHER))
        refused = tight.check("actor:" + OTHER, "gen", now=db.now, store=store)
        self.assertEqual((refused["allowed"], refused["scope"]), (False, RL.SCOPE_GEN_DAY))
        self.assertEqual(store.calls, [])
        self.assertEqual((tight.peek(RL.SCOPE_GEN_HOUR, "actor:" + OTHER, now=db.now),
                          tight.peek(RL.SCOPE_GEN_DAY, "actor:" + OTHER, now=db.now)), (2, 1))

    def test_a_fail_open_backend_failure_is_counted_once(self):
        class Down(RL.RateLimitBackend):
            def hit(self, *a, **k):
                raise RL.BackendOperationError("down")

            def healthy(self):
                return False
        db = Database(HOUR0)
        lim = RL.RateLimiter(backend=Down(), fail_policy=RL.FAIL_OPEN)
        d = lim.check("actor:" + ACTOR, "gen", now=db.now, store=MemberStore(db))
        self.assertTrue(d["allowed"] and d["degraded"])
        self.assertEqual(lim.backend_errors()[0], 1)
        self.assertEqual(db.count("gen_hour", "actor:" + ACTOR), 1, "the shared counters still decide")

    def test_global_day_boundaries_across_identities(self):
        for configured, ceiling in (("400", 100), ("17", 17)):
            lim = limiter(RL.limits_from_env({"ACS_RL_GLOBAL_DAY": configured}))
            for n in range(ceiling):
                self.assertTrue(lim.check("actor:" + str(n), "edit" if n % 2 else "gen", now=HOUR0)["allowed"])
            refused = lim.check("actor:other", "gen", now=HOUR0)
            self.assertEqual((refused["allowed"], refused["scope"]), (False, RL.SCOPE_GLOBAL_DAY))
            self.assertEqual(lim.peek(RL.SCOPE_GLOBAL_DAY, now=HOUR0), ceiling)
            self.assertTrue(lim.check("actor:other", "gen", now=HOUR0 + 86400)["allowed"])

    def test_without_a_store_nothing_changes(self):
        lim = limiter(dict(RL.DEFAULT_LIMITS, gen_hour=2))
        self.assertEqual([lim.check("198.51.100.7", "gen", now=HOUR0)["allowed"] for _ in range(3)],
                         [True, True, False])
        self.assertEqual(RL.health_status(limiter=lim, env={})["shared"]["state"], RL.SHARED_UNVERIFIED)


class Wire(unittest.TestCase):
    def test_the_member_token_and_the_limits_only(self):
        transport, seen = answer(200, {"allowed": True, "scope": None, "retry_after": 0})
        lim = limiter()
        self.assertTrue(lim.check("actor:" + ACTOR, "edit", now=HOUR0, store=supabase(transport))["allowed"])
        (call,) = seen
        self.assertEqual(call["method"], "POST")
        self.assertEqual(call["url"], "https://example.supabase.co/rest/v1/rpc/acs_rate_limit_check")
        self.assertEqual(call["headers"]["Authorization"], "Bearer member-access-token")
        self.assertEqual(call["headers"]["apikey"], "sb_publishable_ci_only")
        body = json.loads(call["body"])
        self.assertEqual(body, {"p_kind": "edit", "p_gen_hour": 8, "p_gen_day": 25, "p_edit_hour": 30,
                                "p_global_day": 100})
        self.assertNotIn(ACTOR, call["body"].decode("utf-8"), "the subject comes from the token, not the body")
        self.assertNotIn("service_role", json.dumps(call["headers"]).lower())

    def test_a_shared_refusal_is_the_same_429_contract(self):
        transport, _ = answer(200, {"allowed": False, "scope": "gen_day", "retry_after": 7200})
        lim = limiter()
        d = lim.check("actor:" + ACTOR, "gen", now=HOUR0, store=supabase(transport))
        self.assertEqual((d["allowed"], d["code"], d["scope"], d["retry_after"]),
                         (False, RL.ACS_RATE_LIMITED, RL.SCOPE_GEN_DAY, 7200))
        # Audit AR-06: counted as Arabic counts, with the wait of the sliding day.
        self.assertEqual(d["message"], "بلغت حد التوليد خلال 24 ساعة (25 عملية). أعِد المحاولة بعد ساعتين.")
        self.assertNotIn("degraded", d)

    def test_health_after_the_migration(self):
        transport, _ = answer(200, {"allowed": True, "scope": None, "retry_after": 0})
        lim = limiter()
        lim.check("actor:" + ACTOR, "gen", now=HOUR0, store=supabase(transport))
        h = RL.health_status(limiter=lim, env={"ACS_ENV": "production", "ACS_SINGLE_INSTANCE": "1"})
        self.assertEqual(h["store"], "postgres")
        self.assertEqual(h["shared"], {"store": "postgres", "rpc": "acs_rate_limit_check", "state": "active",
                                       "checks": 1, "fallbacks": 0, "last_fallback": None})
        self.assertNotIn("PROCESS_LOCAL_RATE_LIMIT", h["warnings"])
        self.assertNotIn("member-access-token", json.dumps(h))
        # The boot rule is unchanged: one instance stays declared until the
        # operator decides otherwise (the in-process check still runs first).
        self.assertEqual((h["backend"], h["distributed"]), ("memory", False))
        self.assertEqual(h["production_invariant"]["state"], RL.INVARIANT_SINGLE)

    def test_the_messages_of_the_process_check_count_in_arabic(self):
        lim = limiter(dict(RL.DEFAULT_LIMITS, gen_hour=1, edit_hour=1))
        lim.check("1.1.1.1", "gen", now=HOUR0)
        lim.check("1.1.1.1", "edit", now=HOUR0)
        gen = lim.check("1.1.1.1", "gen", now=HOUR0 + 60)
        edit = lim.check("1.1.1.1", "edit", now=HOUR0 + 60)
        # Audit AR-06: «1 عمليات» was said for one generation.
        self.assertEqual(gen["message"], "بلغت حد التوليد في الساعة (عملية واحدة). أعِد المحاولة بعد 59 دقيقة.")
        self.assertEqual(edit["message"], "بلغت حد قراءة الوصف والتعديل في الساعة. أعِد المحاولة بعد 59 دقيقة.")


if __name__ == "__main__":
    unittest.main(verbosity=2)
