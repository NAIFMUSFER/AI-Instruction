"""The owner's private admin page (acs_admin, /admin/overview, /admin/balance,
public/admin/) offline.

No network and no paid call: httpx.MockTransport answers the Cost API and the
Managed Agents sessions list as their references document, the Supabase store
answers through a fake transport, and the sign-in check is replaced by a stand-in
that names the verified account.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import acs_admin as A  # noqa: E402
import acs_agent_designer as D  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402
from acs_supabase_plan_store import SupabasePlanStore  # noqa: E402

ADMIN_KEY = "test-admin-credential-0001"           # not a real key's shape
GEN_KEY = "test-generation-credential-0002"
OWNER = "0a1b2c3d-0000-4000-8000-00000000000a"
OTHER = "0a1b2c3d-0000-4000-8000-00000000000b"
NOW = datetime(2026, 12, 7, 15, 30, tzinfo=timezone.utc)


def at(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


class CostAPI:
    """The Cost API: one row per model per request range, paged as asked."""

    def __init__(self, rows=None, page_size=1, refreshed="2026-12-07T09:00:00Z", expire_once=False):
        self.rows = rows if rows is not None else [("model-a", "41280.000000"), ("model-b", "1999.500000")]
        self.page_size, self.refreshed, self.expire_once = page_size, refreshed, expire_once
        self.sent = []
        self.status = None

    def __call__(self, request):
        self.sent.append(request)
        if self.status is not None:
            return httpx.Response(self.status, json={"error": {"message": "echo " + request.headers.get("x-api-key", "")}})
        assert request.url.path == A.COST_PATH, request.url.path
        q = request.url.params
        page = int(q.get("page", "page_0").split("_")[1])
        if self.expire_once and page > 0:
            self.expire_once = False
            return httpx.Response(410, json={"error": {"type": "invalid_request_error", "message": "cursor expired"}})
        chunk = self.rows[page * self.page_size:(page + 1) * self.page_size]
        more = (page + 1) * self.page_size < len(self.rows)
        data = [{"starting_at": q["starting_at"], "ending_at": q["ending_at"], "group": {"model": m},
                 "cost": {"currency": "USD", "amount": amount, "list_amount": amount, "requests": 3}}
                for m, amount in chunk]
        return httpx.Response(200, json={"data": data, "has_more": more,
                                         "next_page": "page_%d" % (page + 1) if more else None,
                                         "data_refreshed_at": self.refreshed})


def client(api):
    return A.CostClient(key=ADMIN_KEY, transport=httpx.MockTransport(api))


class LegacyCostAPI:
    """The analytics endpoint answers 404 (not available to the organization);
    the legacy report answers one bucket per whole UTC day asked, paged by its
    limit, as its reference documents."""

    def __init__(self, days=None, legacy_status=None):
        self.days = days or {}
        self.legacy_status = legacy_status
        self.sent = []

    def legacy(self):
        return [r for r in self.sent if r.url.path == A.LEGACY_COST_PATH]

    def __call__(self, request):
        self.sent.append(request)
        if request.url.path == A.COST_PATH:
            return httpx.Response(404, json={"type": "error", "error": {"type": "not_found_error", "message": "Not found"}})
        assert request.url.path == A.LEGACY_COST_PATH, request.url.path
        assert "anthropic-beta" not in request.headers, "the legacy report takes no beta header"
        if self.legacy_status is not None:
            return httpx.Response(self.legacy_status, json={"error": {"message": "echo " + request.headers.get("x-api-key", "")}})
        q = request.url.params
        start, end, limit = at(q["starting_at"]), at(q["ending_at"]), int(q["limit"])
        assert (q["bucket_width"], q.get_list("group_by[]")) == ("1d", ["description"])
        assert start.hour == end.hour == start.minute == end.minute == 0, "whole UTC days"
        assert 1 <= limit <= 31
        buckets, day = [], start
        while day < end:
            rows = [{"amount": amount, "currency": "USD", "model": model,
                     "cost_type": "tokens" if model else "web_search",
                     "description": "usage" if model else "Web Search", "workspace_id": None}
                    for model, amount in self.days.get(day.strftime("%Y-%m-%d"), [])]
            buckets.append({"starting_at": A._iso(day), "ending_at": A._iso(day + timedelta(days=1)), "results": rows})
            day += timedelta(days=1)
        page = int(q.get("page", "page_0").split("_")[1])
        chunk = buckets[page * limit:(page + 1) * limit]
        more = (page + 1) * limit < len(buckets)
        return httpx.Response(200, json={"data": chunk, "has_more": more,
                                         "next_page": "page_%d" % (page + 1) if more else None})


DAYS = {"2026-11-22": [("model-a", "700.0")],
        "2026-12-01": [("model-a", "1000.0")],
        "2026-12-05": [("model-a", "200.0"), (None, "50.0")],
        "2026-12-06": [("model-b", "25.5")]}


class CostClient(unittest.TestCase):
    def setUp(self):
        A.clear_cache()
        self.addCleanup(A.clear_cache)

    def test_pages_are_followed_and_summed_by_model(self):
        api = CostAPI(rows=[("model-a", "100.250000"), ("model-b", "50.000000"), ("model-a", "0.750000")])
        out = client(api).cost(at("2026-12-01T00:00:00Z"), NOW, NOW)
        self.assertEqual(out["by_model"], {"model-a": Decimal("101.000000"), "model-b": Decimal("50.000000")})
        self.assertEqual(out["total"], Decimal("151"))
        self.assertEqual(out["refreshed_at"], at("2026-12-07T09:00:00Z"))
        self.assertEqual([r.url.params.get("page") for r in api.sent], [None, "page_1", "page_2"])
        first = api.sent[0]
        self.assertEqual(first.url.params["starting_at"], "2026-12-01T00:00:00Z")
        self.assertEqual(first.url.params["ending_at"], "2026-12-07T15:00:00Z", "the end is the last whole hour")
        self.assertEqual(first.url.params.get_list("group_by[]"), ["model"])
        self.assertEqual(first.url.params["limit"], "1000")
        self.assertEqual(first.headers["x-api-key"], ADMIN_KEY)
        self.assertEqual(first.headers["anthropic-version"], D.API_VERSION)
        self.assertEqual(first.headers["anthropic-beta"], A.COST_BETA)
        self.assertEqual(first.url.host, "api.anthropic.com")

    def test_an_expired_cursor_starts_the_listing_again(self):
        api = CostAPI(rows=[("model-a", "1.000000"), ("model-b", "2.000000")], expire_once=True)
        out = client(api).cost(at("2026-12-01T00:00:00Z"), NOW, NOW)
        self.assertEqual(out["total"], Decimal("3"), "nothing counted twice after the restart")
        self.assertEqual([r.url.params.get("page") for r in api.sent], [None, "page_1", None, "page_1"])

    def test_a_cursor_that_keeps_expiring_is_refused_not_returned_short(self):
        def expired(request):
            if request.url.params.get("page"):
                return httpx.Response(410, json={})
            return httpx.Response(200, json={"data": [], "has_more": True, "next_page": "page_1"})
        with self.assertRaises(A.CostError) as raised:
            A.CostClient(key=ADMIN_KEY, transport=httpx.MockTransport(expired)).cost(
                at("2026-12-01T00:00:00Z"), NOW, NOW)
        self.assertEqual(raised.exception.code, "ADMIN_COST_PAGING")

    def test_a_listing_past_the_page_bound_is_refused(self):
        endless = httpx.MockTransport(lambda r: httpx.Response(200, json={"data": [], "has_more": True,
                                                                         "next_page": "page_x"}))
        with self.assertRaises(A.CostError) as raised:
            A.CostClient(key=ADMIN_KEY, transport=endless).window(at("2026-12-01T00:00:00Z"), at("2026-12-02T00:00:00Z"))
        self.assertEqual(raised.exception.code, "ADMIN_COST_PAGING")

    def test_amounts_are_decimal_cents(self):
        self.assertEqual(A.cents("41280.000000"), Decimal("41280"))
        self.assertEqual(A.cents("0.000001"), Decimal("0.000001"))
        self.assertEqual(A.cents(12), Decimal(12))
        for bad in ("", "abc", "NaN", "Infinity", "-1.5", "1e999999", None, 1.5, True, {"amount": 1}):
            with self.subTest(bad=bad), self.assertRaises(A.CostError) as raised:
                A.cents(bad)
            self.assertEqual(raised.exception.code, "ADMIN_COST_UPSTREAM")
        # A row whose amount is not a number fails the read; it is never skipped.
        api = CostAPI(rows=[("model-a", "12.0"), ("model-b", "twelve")], page_size=5)
        with self.assertRaises(A.CostError):
            client(api).cost(at("2026-12-01T00:00:00Z"), NOW, NOW)

    def test_ranges_are_split_into_31_days_from_the_hour(self):
        start = at("2026-09-01T10:45:00Z")
        parts = A.spans(start, NOW, NOW)
        self.assertEqual(parts[0][0], at("2026-09-01T10:00:00Z"))
        self.assertEqual(parts[-1][1], at("2026-12-07T15:00:00Z"))
        for (a, b), nxt in zip(parts, parts[1:] + [None]):
            self.assertLessEqual(b - a, timedelta(days=31))
            if nxt:
                self.assertEqual(b, nxt[0], "no gap and no overlap")
        self.assertEqual(len(parts), 4)
        api = CostAPI(rows=[("model-a", "10.000000")], page_size=5)
        out = client(api).cost(start, NOW, NOW)
        self.assertEqual(len(api.sent), 4, "one request per range")
        self.assertEqual(out["total"], Decimal("40"))
        self.assertEqual([r.url.params["starting_at"] for r in api.sent],
                         [A._iso(a) for a, _ in parts])

    def test_the_start_is_held_to_what_the_api_accepts(self):
        self.assertEqual(A.spans(at("2025-06-01T00:00:00Z"), at("2026-01-02T00:00:00Z"), at("2026-03-01T00:00:00Z"))[0][0],
                         at("2026-01-01T00:00:00Z"), "nothing before 2026-01-01")
        late = at("2027-12-31T12:00:00Z")
        first = A.spans(at("2026-01-01T00:00:00Z"), late, late)[0][0]
        self.assertGreater(first, late - timedelta(days=365), "within the last 365 days")
        self.assertEqual(A.spans(at("2026-12-07T15:10:00Z"), NOW, NOW), [], "no whole hour yet: no request")

    def test_refusals_are_fixed_codes_without_the_provider_text_or_the_key(self):
        cases = {401: "ADMIN_KEY_REJECTED", 403: "ADMIN_KEY_REJECTED", 404: "ADMIN_COST_UNAVAILABLE",
                 429: "ADMIN_COST_BUSY", 529: "ADMIN_COST_BUSY", 400: "ADMIN_COST_UPSTREAM", 500: "ADMIN_COST_UPSTREAM"}
        for status, code in cases.items():
            api = CostAPI()
            api.status = status
            with self.subTest(status=status), self.assertRaises(A.CostError) as raised:
                client(api).cost(at("2026-12-01T00:00:00Z"), NOW, NOW)
            self.assertEqual(raised.exception.code, code)
            self.assertNotIn(ADMIN_KEY, repr(raised.exception) + str(raised.exception.args))

        def down(request):
            raise httpx.ConnectError("refused: " + ADMIN_KEY)
        with self.assertRaises(A.CostError) as raised:
            A.CostClient(key=ADMIN_KEY, transport=httpx.MockTransport(down)).cost(at("2026-12-01T00:00:00Z"), NOW, NOW)
        self.assertEqual(raised.exception.code, "ADMIN_COST_UNREACHABLE")
        self.assertIsNone(raised.exception.__cause__)
        self.assertTrue(raised.exception.__suppress_context__, "the transport's text is not chained")

    def test_without_the_analytics_endpoint_the_legacy_daily_report_is_read(self):
        api = LegacyCostAPI(DAYS)
        out = client(api).cost(at("2026-11-20T10:00:00Z"), NOW, NOW)
        self.assertEqual(api.sent[0].url.path, A.COST_PATH, "the analytics endpoint is asked first")
        self.assertEqual(len(api.legacy()), 3, "17 whole days in pages of %d" % A.LEGACY_PAGE_LIMIT)
        first = api.legacy()[0].url.params
        self.assertEqual((first["starting_at"], first["ending_at"]), ("2026-11-20T00:00:00Z", "2026-12-07T00:00:00Z"),
                         "the day the range starts in, to the last whole UTC day")
        self.assertEqual(out["by_model"], {"model-a": Decimal("1900.0"), "other": Decimal("50.0"),
                                           "model-b": Decimal("25.5")})
        self.assertEqual(out["total"], Decimal("1975.5"))
        self.assertTrue(out["daily"])
        self.assertEqual(out["from"], at("2026-11-20T00:00:00Z"))
        self.assertEqual(out["refreshed_at"], at("2026-12-07T00:00:00Z"), "the end of the last day reported")
        self.assertEqual(api.sent[0].headers["anthropic-beta"], A.COST_BETA)
        for r in api.sent:
            self.assertEqual(r.headers["anthropic-version"], D.API_VERSION)
            self.assertEqual(r.headers["x-api-key"], ADMIN_KEY)

    def test_the_analytics_endpoint_is_not_asked_again_for_six_hours(self):
        clock = [5000.0]
        with patch.object(A.time, "monotonic", lambda: clock[0]):
            api = LegacyCostAPI(DAYS)
            client(api).cost(at("2026-12-01T00:00:00Z"), NOW, NOW)
            client(api).cost(at("2026-12-01T00:00:00Z"), NOW, NOW)
            self.assertEqual([r.url.path for r in api.sent].count(A.COST_PATH), 1)
            clock[0] += A.ANALYTICS_MISSING_S + 1
            client(api).cost(at("2026-12-01T00:00:00Z"), NOW, NOW)
            self.assertEqual([r.url.path for r in api.sent].count(A.COST_PATH), 2, "asked again after six hours")

    def test_no_whole_day_yet_asks_nothing_of_the_legacy_report(self):
        api = LegacyCostAPI(DAYS)
        out = client(api).cost(at("2026-12-07T00:00:00Z"), NOW, NOW)
        self.assertEqual(api.legacy(), [], "today is not in the daily report until the UTC day ends")
        self.assertEqual((out["total"], out["refreshed_at"], out["daily"]), (Decimal(0), None, True))

    def test_both_reports_missing_or_refusing_are_fixed_codes(self):
        cases = {404: "ADMIN_COST_UNAVAILABLE", 401: "ADMIN_KEY_REJECTED", 429: "ADMIN_COST_BUSY", 500: "ADMIN_COST_UPSTREAM"}
        for status, code in cases.items():
            A.clear_cache()
            api = LegacyCostAPI(DAYS, legacy_status=status)
            with self.subTest(status=status), self.assertRaises(A.CostError) as raised:
                client(api).cost(at("2026-12-01T00:00:00Z"), NOW, NOW)
            self.assertEqual(raised.exception.code, code)
            self.assertNotIn(ADMIN_KEY, repr(raised.exception) + str(raised.exception.args))
        self.assertIn("منظمة", A.COST_MESSAGES["ADMIN_COST_UNAVAILABLE"])

    def test_a_legacy_row_that_is_not_dollars_or_not_an_amount_is_refused(self):
        for bad in ({"2026-12-02": [("model-a", "12x")]}, {"2026-12-02": [("model-a", "-1")]}):
            A.clear_cache()
            with self.subTest(bad=bad), self.assertRaises(A.CostError) as raised:
                client(LegacyCostAPI(bad)).cost(at("2026-12-01T00:00:00Z"), NOW, NOW)
            self.assertEqual(raised.exception.code, "ADMIN_COST_UPSTREAM")

        def euros(request):
            if request.url.path == A.COST_PATH:
                return httpx.Response(404, json={})
            return httpx.Response(200, json={"data": [{"starting_at": "2026-12-01T00:00:00Z", "ending_at": "2026-12-02T00:00:00Z",
                                                       "results": [{"amount": "1.0", "currency": "EUR", "model": "m"}]}],
                                             "has_more": False, "next_page": None})
        A.clear_cache()
        with self.assertRaises(A.CostError) as raised:
            client(euros).cost(at("2026-12-01T00:00:00Z"), NOW, NOW)
        self.assertEqual(raised.exception.code, "ADMIN_COST_UPSTREAM")

    def test_a_missing_key_never_calls_out(self):
        with patch.dict(os.environ, {A.KEY_ENV: ""}):
            with self.assertRaises(A.CostError) as raised:
                A.CostClient(transport=httpx.MockTransport(lambda r: self.fail("no request without a key")))
            self.assertEqual(raised.exception.code, "ADMIN_KEY_MISSING")
            for value in ("", "   ", "two words", "x" * 600):
                with patch.dict(os.environ, {A.KEY_ENV: value}):
                    self.assertIsNone(A.admin_key(), value[:20])


class Anthropic(unittest.TestCase):
    def setUp(self):
        A.clear_cache()
        self.addCleanup(A.clear_cache)
        self.clock = [1000.0]
        p = patch.object(A.time, "monotonic", lambda: self.clock[0])
        p.start()
        self.addCleanup(p.stop)
        p = patch.dict(os.environ, {A.KEY_ENV: ADMIN_KEY})
        p.start()
        self.addCleanup(p.stop)

    def section(self, api, balance=None, now=NOW, fresh=False):
        return A.anthropic_section(balance, now, fresh=fresh, transport=httpx.MockTransport(api))

    def test_the_remaining_estimate(self):
        self.assertEqual(A.remaining_estimate(20000, Decimal("1234.5")), Decimal("18765.5"))
        self.assertEqual(A.remaining_estimate(100, Decimal("250")), Decimal("-150"), "an overrun shows as one")
        api = CostAPI(rows=[("model-a", "1500.000000"), ("model-b", "250.500000")], page_size=5)
        out = self.section(api, {"cents": 20000, "as_of": "2026-12-05T08:00:00+00:00",
                                 "updated_at": "2026-12-05T08:01:00+00:00"})
        self.assertEqual(out["balance"]["cents"], 20000)
        self.assertEqual(out["since"]["total_cents"], 1750.5)
        self.assertEqual(out["remaining_cents"], 18249.5)
        self.assertFalse(out["since"]["pending"])
        self.assertFalse(out["since"]["clamped"])
        self.assertEqual(out["refreshed_at"], "2026-12-07T09:00:00Z")
        self.assertEqual(out["month"]["by_model"][0], {"model": "model-a", "cents": 1500.0})
        self.assertEqual(out["errors"], [])
        starts = sorted({r.url.params["starting_at"] for r in api.sent})
        self.assertEqual(starts, ["2026-12-01T00:00:00Z", "2026-12-05T08:00:00Z", "2026-12-07T00:00:00Z"],
                         "this month, today, and since the balance was read")

    def test_the_daily_report_has_no_today_and_counts_the_balance_day_whole(self):
        api = LegacyCostAPI(DAYS)
        out = self.section(api, {"cents": 20000, "as_of": "2026-12-05T08:00:00+00:00"})
        self.assertEqual(out["errors"], [])
        self.assertTrue(out["daily"])
        self.assertIsNone(out["today"], "no today until the UTC day ends")
        self.assertEqual(out["month"]["from"], "2026-12-01T00:00:00Z")
        self.assertEqual(out["month"]["total_cents"], 1275.5)
        self.assertEqual(out["month"]["by_model"], [{"model": "model-a", "cents": 1200.0},
                                                    {"model": "other", "cents": 50.0},
                                                    {"model": "model-b", "cents": 25.5}])
        self.assertEqual(out["since"]["from"], "2026-12-05T00:00:00Z", "the whole day the balance was read")
        self.assertEqual(out["since"]["total_cents"], 275.5)
        self.assertEqual(out["remaining_cents"], 19724.5)
        self.assertTrue(out["since"]["day_start"])
        self.assertFalse(out["since"]["pending"])
        self.assertEqual(out["refreshed_at"], "2026-12-07T00:00:00Z")
        self.assertEqual(out["org_settings_url"], A.ORG_SETTINGS_URL)
        self.assertEqual(len(api.sent), 3, "the analytics endpoint once, then the month and since the balance")
        # A balance read today: nothing since it is in the daily report yet.
        A.clear_cache()
        today = self.section(LegacyCostAPI(DAYS), {"cents": 5000, "as_of": "2026-12-07T09:00:00+00:00"})
        self.assertTrue(today["since"]["pending"])
        self.assertEqual(today["remaining_cents"], 5000.0)

    def test_both_reports_missing_stop_the_other_ranges_and_link_the_organization(self):
        api = LegacyCostAPI(DAYS, legacy_status=404)
        out = self.section(api, {"cents": 100, "as_of": "2026-12-06T00:00:00+00:00"})
        self.assertEqual([e["code"] for e in out["errors"]], ["ADMIN_COST_UNAVAILABLE"])
        self.assertEqual(len(api.sent), 2, "the analytics endpoint and the legacy report, once each")
        self.assertFalse(out["daily"])
        self.assertIsNone(out["remaining_cents"])

    def test_the_hourly_report_marks_nothing_daily(self):
        out = self.section(CostAPI(rows=[("model-a", "10.0")], page_size=5), {"cents": 100, "as_of": "2026-12-06T10:00:00+00:00"})
        self.assertFalse(out["daily"])
        self.assertFalse(out["since"]["day_start"])
        self.assertIsNotNone(out["today"])

    def test_a_balance_read_after_the_last_refresh_is_pending(self):
        out = self.section(CostAPI(rows=[], refreshed="2026-12-07T09:00:00Z"),
                           {"cents": 5000, "as_of": "2026-12-07T12:00:00+00:00"})
        self.assertTrue(out["since"]["pending"])
        self.assertEqual(out["remaining_cents"], 5000.0)
        A.clear_cache()
        old = self.section(CostAPI(rows=[]), {"cents": 5000, "as_of": "2026-01-01T00:00:00+00:00"},
                           now=at("2027-06-01T00:00:00Z"))
        self.assertTrue(old["since"]["clamped"], "older than the API's 365 days")

    def test_answers_are_cached_and_the_api_is_asked_at_most_once_a_minute(self):
        api = CostAPI(page_size=5)
        first = self.section(api)
        asked = len(api.sent)
        self.assertEqual(asked, 2, "this month and today")
        self.clock[0] += 300
        self.assertEqual(self.section(api), first)
        self.assertEqual(len(api.sent), asked, "within 10 minutes nothing is asked again")
        # A new range (a balance entered) within the minute of the last read waits.
        self.clock[0] = 1000.0 + A.MIN_INTERVAL_S / 2
        A._LAST_FETCH["at"] = 1000.0
        waiting = self.section(api, {"cents": 100, "as_of": "2026-12-06T00:00:00+00:00"})
        self.assertEqual(len(api.sent), asked)
        self.assertEqual([e["code"] for e in waiting["errors"]], ["ADMIN_COST_THROTTLED"])
        self.assertGreater(waiting["errors"][0]["retry_after_s"], 0)
        self.assertIsNotNone(waiting["month"], "the cached ranges are still shown")
        self.clock[0] = 1000.0 + A.MIN_INTERVAL_S + 1
        later = self.section(api, {"cents": 100, "as_of": "2026-12-06T00:00:00+00:00"})
        self.assertEqual(len(api.sent), asked + 1, "only the missing range is read")
        self.assertEqual(later["errors"], [])
        # After 10 minutes, or when asked to, the ranges are read again (still once a minute).
        self.clock[0] += A.CACHE_S + 1
        self.section(api, {"cents": 100, "as_of": "2026-12-06T00:00:00+00:00"})
        self.assertEqual(len(api.sent), asked + 4)
        self.clock[0] += 5
        stale = self.section(api, fresh=True)
        self.assertEqual(len(api.sent), asked + 4, "a refresh within the minute shows the last answer")
        self.assertEqual(stale["errors"], [])

    def test_a_failure_is_held_for_a_minute_and_stops_the_other_ranges(self):
        api = CostAPI()
        api.status = 401
        out = self.section(api, {"cents": 100, "as_of": "2026-12-06T00:00:00+00:00"})
        self.assertEqual(len(api.sent), 1, "a refused key is not tried for every range")
        self.assertEqual([e["code"] for e in out["errors"]], ["ADMIN_KEY_REJECTED"])
        self.assertIsNone(out["remaining_cents"])
        self.clock[0] += A.FAILURE_CACHE_S / 2
        self.section(api, {"cents": 100, "as_of": "2026-12-06T00:00:00+00:00"})
        self.assertEqual(len(api.sent), 1)

    def test_without_the_key_the_page_says_how_to_add_it(self):
        with patch.dict(os.environ, {A.KEY_ENV: ""}):
            out = self.section(lambda r: self.fail("no request without a key"),
                               {"cents": 100, "as_of": "2026-12-06T00:00:00+00:00"})
        self.assertFalse(out["key_set"])
        self.assertEqual(out["errors"][0]["code"], "ADMIN_KEY_MISSING")
        self.assertIn("ACS_ANTHROPIC_ADMIN_KEY", out["errors"][0]["message"])
        self.assertIn("Render", out["errors"][0]["message"])
        self.assertEqual(out["balance"]["cents"], 100, "the entered balance is still shown")
        self.assertEqual(out["billing_url"], "https://platform.claude.com/settings/billing")


def sessions_api(sessions):
    def handler(request):
        assert request.url.path == "/v1/sessions", request.url.path
        since = request.url.params.get("created_at[gte]", "")
        return httpx.Response(200, json={"data": [s for s in sessions if s["created_at"] >= since], "next_page": None})
    return D.Client(key=GEN_KEY, transport=httpx.MockTransport(handler))


def session(sid, actor, created, status, spent, cap=2000, outcome="satisfied"):
    return {"id": sid, "status": status, "created_at": created,
            "metadata": {"acs": D.PRODUCT_TAG, "actor": actor},
            "usage": {"list_cost": {"amount": str(spent), "currency": "USD"}},
            "budget": {"max_list_cost": {"amount": str(cap), "currency": "USD"}},
            "outcome_evaluations": [{"result": outcome}] if outcome else []}


class Designer(unittest.TestCase):
    def setUp(self):
        A.clear_cache()
        self.addCleanup(A.clear_cache)

    def test_spend_against_the_cap_is_the_caps_own_count(self):
        sessions = [
            session("sesn_a00000001", OTHER, "2026-12-07T10:00:00Z", "idle", 300),
            session("sesn_a00000002", OTHER, "2026-12-07T11:00:00Z", "running", 100, cap=1500),
            session("sesn_a00000003", OWNER, "2026-12-07T12:00:00Z", "idle", 900),
            session("sesn_a00000004", OTHER, "2026-12-06T09:00:00Z", "terminated", 500, outcome=None),
            session("sesn_a00000005", OTHER, "2026-12-02T09:00:00Z", "idle", 700),
        ]
        with patch.dict(os.environ, {"ACS_DESIGNER_USER_IDS": "*," + OWNER, "ACS_DESIGNER_DAILY_CAP_CENTS": "4000"}):
            client = sessions_api(sessions)
            out = A.designer_section(NOW, client=client)
            self.assertEqual(out["committed_24h_cents"],
                             D.committed_cents(client, D.PRODUCT_TAG, "2026-12-06T15:30:00", exclude_actors={OWNER}))
        # The running one counts at its cap; the owner's design is left out of the cap.
        self.assertEqual(out["committed_24h_cents"], 300 + 1500)
        self.assertEqual(out["daily_cap_cents"], 4000)
        self.assertEqual(out["day"], {"designs": 3, "running": 1, "failed": 0, "spent_cents": 1300,
                                      "average_cents": 600.0})
        self.assertEqual(out["month"]["designs"], 5)
        self.assertEqual(out["month"]["failed"], 1, "ended without the grader's verdict")
        self.assertEqual(out["month"]["average_cents"], round((300 + 900 + 500 + 700) / 4, 2))
        self.assertIsNone(out["error"])

    def test_a_list_that_cannot_be_read_says_so_and_shows_no_number(self):
        def refuse(request):
            return httpx.Response(401, json={"error": {"type": "authentication_error", "message": "x"}})
        out = A.designer_section(NOW, client=D.Client(key=GEN_KEY, transport=httpx.MockTransport(refuse)))
        self.assertEqual(out["error"]["code"], "DESIGNER_NOT_CONFIGURED")
        self.assertIsNone(out["committed_24h_cents"])
        self.assertIsNone(out["month"])


class Store:
    """A Supabase store stand-in recording the RPCs asked."""

    def __init__(self, report=None, error=None, journey=None):
        self.calls, self.report, self.error = [], report, error
        self.journey = journey if journey is not None else {"windows": []}

    def _rpc(self, name, payload):
        self.calls.append((name, payload))
        if self.error:
            raise self.error
        if name == A.JOURNEY_RPC:
            return self.journey
        return self.report if name == A.REPORT_RPC else {"cents": payload["p_cents"], "as_of": payload["p_as_of"]}


REPORT = {
    "balance": {"cents": 20000, "as_of": "2026-12-05T08:00:00+00:00", "updated_at": "2026-12-05T08:01:00+00:00"},
    "accounts": {"total": 12, "active_7d": 4}, "projects": {"total": 30, "new_7d": 3},
    "designs": {"finished": 9, "finished_month": 2, "finished_today": 1, "failed_month": 1, "running": 0},
    "quick": {"finished": 40, "finished_month": 8, "finished_today": 2, "failed_month": 3},
    "failures_7d": [{"kind": "generate", "code": "ACS_UPSTREAM_BILLING", "count": 2}],
    "photoreal": {"spend_24h_usd": 0.24, "counted_24h_usd": 0.16, "spend_today_usd": 0.24, "spend_month_usd": 1.2,
                  "images_month": 10, "albums_month": 1, "videos_month": 0},
}


class StoreMapping(unittest.TestCase):
    def store(self, status, body):
        def transport(*, method, url, headers, body: bytes | None, timeout):
            return status, json.dumps(answer).encode()
        answer = body
        return SupabasePlanStore("https://example.supabase.co", "publishable", "token", actor_id=OWNER,
                                 transport=transport)

    def test_the_report_functions_not_installed_and_not_listed(self):
        missing = self.store(404, {"code": "PGRST202", "message": "Could not find the function"})
        with self.assertRaises(PlanError) as raised:
            missing._rpc(A.REPORT_RPC, {})
        self.assertEqual(raised.exception.code, "ADMIN_REPORT_MISSING")
        listed = self.store(400, {"code": "P0001", "message": "ACS_ADMIN_NOT_LISTED"})
        data, error = A.db_report(listed, OWNER)
        self.assertIsNone(data)
        self.assertEqual(error["code"], "ADMIN_NOT_LISTED")
        self.assertEqual(error["sql"], "insert into acs_private.acs_admin_accounts(user_id) values ('%s');" % OWNER)
        bad = self.store(400, {"code": "P0001", "message": "ACS_ADMIN_BALANCE_INVALID"})
        self.assertEqual(A.set_balance(bad, OWNER, 100, NOW)[1]["code"], "ADMIN_BALANCE_INVALID")
        other = self.store(404, {"code": "PGRST202", "message": "x"})
        with self.assertRaises(PlanError) as raised:
            other._rpc("acs_something_else", {})
        self.assertEqual(raised.exception.code, "STORE_UNAVAILABLE", "only the admin functions are named")


class Guard(unittest.TestCase):
    def test_the_list_holds_account_ids_only(self):
        cases = {"": set(), "*": set(), " * , ": set(), "not-an-id,*": set(),
                 OWNER.upper() + " , *": {OWNER}, OWNER + "," + OTHER: {OWNER, OTHER}}
        for raw, expected in cases.items():
            with self.subTest(raw=raw), patch.dict(os.environ, {A.ADMIN_ENV: raw}):
                self.assertEqual(set(A.admin_ids()), expected)
        with patch.dict(os.environ, {A.ADMIN_ENV: "*", "ACS_DESIGNER_USER_IDS": "*," + OWNER}):
            self.assertFalse(A.is_admin(OWNER), "the designer's list never opens this page")


def authorize_as(actor, calls=None):
    async def authorize(scope, send):
        if calls is not None:
            calls.append(scope.get("path"))
        if actor is None:
            await send({"type": "http.response.start", "status": 401, "headers": []})
            await send({"type": "http.response.body", "body": b"{}"})
            return False
        scope.setdefault("state", {})["authenticated_user_id"] = actor
        return True
    return authorize


class Routes(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient
        import acs_understand_api as API
        import acs_auth as AUTH
        self.API, self.AUTH = API, AUTH
        self.http = TestClient(API.app)
        A.clear_cache()
        self.addCleanup(A.clear_cache)

    def ask(self, actor, env, method="GET", path="/admin/overview", calls=None, headers=None, **kw):
        with patch.dict(os.environ, env), patch.object(self.AUTH, "authorize_asgi", authorize_as(actor, calls)):
            return self.http.request(method, path, headers=dict(headers or {}, Authorization="Bearer t"), **kw)

    def test_everyone_but_a_listed_account_gets_404(self):
        cases = (
            ("no session", None, {A.ADMIN_ENV: OWNER}),
            ("a signed-in account not listed", OTHER, {A.ADMIN_ENV: OWNER}),
            ("an empty list", OWNER, {A.ADMIN_ENV: ""}),
            ("«*»", OWNER, {A.ADMIN_ENV: "*"}),
            ("the designer's «*» and ids", OWNER, {A.ADMIN_ENV: "", "ACS_DESIGNER_USER_IDS": "*," + OWNER}),
            ("a subject that is not an id", "ci-authenticated-user", {A.ADMIN_ENV: OWNER + ",ci-authenticated-user"}),
        )
        for label, actor, env in cases:
            for method, path in (("GET", "/admin/overview"), ("POST", "/admin/balance")):
                with self.subTest(label=label, path=path):
                    with patch.object(A, "overview", side_effect=AssertionError("not reached")), \
                            patch.object(A, "set_balance", side_effect=AssertionError("not reached")):
                        res = self.ask(actor, env, method, path, json={"balance_usd": "1", "as_of": "2026-12-01T00:00:00Z"})
                    self.assertEqual(res.status_code, 404)
                    self.assertEqual(res.json()["error"]["code"], "ACS_NOT_FOUND")
                    self.assertNotIn(OWNER, res.text)

    def test_an_empty_list_asks_no_sign_in_check(self):
        calls = []
        self.assertEqual(self.ask(OWNER, {A.ADMIN_ENV: ""}, calls=calls).status_code, 404)
        self.assertEqual(calls, [])

    def test_any_other_method_is_404_even_for_the_owner(self):
        for method, path in (("POST", "/admin/overview"), ("DELETE", "/admin/overview"), ("PUT", "/admin/overview"),
                             ("GET", "/admin/balance"), ("PATCH", "/admin/balance"), ("OPTIONS", "/admin/balance")):
            with self.subTest(method=method, path=path):
                self.assertEqual(self.ask(OWNER, {A.ADMIN_ENV: OWNER}, method, path).status_code, 404)

    def test_the_routes_are_not_in_the_published_schema(self):
        paths = self.http.get("/openapi.json").json().get("paths", {})
        self.assertNotIn("/admin/overview", paths)
        self.assertNotIn("/admin/balance", paths)

    def overview_env(self):
        return {A.ADMIN_ENV: OWNER, A.KEY_ENV: ADMIN_KEY, "ACS_DESIGNER_USER_IDS": "*", "FAL_KEY": ""}

    def test_the_owner_reads_the_overview_and_no_secret_leaves_the_server(self):
        store = Store(report=REPORT)
        api = CostAPI(rows=[("model-a", "1500.000000")], page_size=5)
        # The route reads the real clock, so the design is an hour old whatever the
        # day the suite runs on (a fixed date fell out of the 24-hour window a day later).
        an_hour_ago = (datetime.now(timezone.utc) - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        designer = sessions_api([session("sesn_b00000001", OTHER, an_hour_ago, "idle", 300)])
        real = A.overview

        def overview(scope, actor, *, fresh=False):
            return real(scope, actor, fresh=fresh, store=store, cost_transport=httpx.MockTransport(api),
                        designer_client=designer)
        with patch.object(A, "overview", overview):
            res = self.ask(OWNER, self.overview_env())
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.headers["cache-control"], "no-store")
        body = res.json()
        self.assertEqual(body["anthropic"]["balance"]["cents"], 20000)
        self.assertEqual(body["anthropic"]["remaining_cents"], 18500.0)
        self.assertEqual(body["usage"]["accounts"], {"total": 12, "active_7d": 4})
        self.assertEqual(body["photoreal"]["ledger"]["counted_24h_usd"], 0.16)
        self.assertEqual(body["settings"]["designer"]["open_to_all"], True)
        self.assertEqual(body["settings"]["admin_key_set"], True)
        self.assertEqual(body["designer"]["day"]["designs"], 1)
        self.assertEqual(store.calls[0], (A.REPORT_RPC, {"p_images": 5, "p_albums": 2, "p_videos": 2}))
        # FB-03: from the trial's start, without the owner's and QA accounts («*» names nobody).
        self.assertEqual(store.calls[1], (A.JOURNEY_RPC, {"p_since": "2026-12-15T00:00:00Z", "p_exclude": []}),
                         "the journey through the same admin-only path")
        self.assertEqual(body["journey"]["windows"], [])
        self.assertIsNone(body["journey"]["error"])
        self.assertNotIn(ADMIN_KEY, res.text)
        self.assertNotIn(GEN_KEY, res.text)
        self.assertNotRegex(res.text, r"sk-ant-")

    def test_no_secret_in_a_refusal_either(self):
        api = CostAPI()
        api.status = 401                                   # its body echoes the key it was sent
        real = A.overview

        def overview(scope, actor, *, fresh=False):
            # NOW, not the real clock: in the first hour of a month no hour is over yet, so nobody is asked
            # and nobody refuses (the suite failed at 00:28 UTC on 1 January 2027).
            return real(scope, actor, fresh=fresh, now=NOW, store=Store(error=PlanError("ADMIN_NOT_LISTED", "x")),
                        cost_transport=httpx.MockTransport(api),
                        designer_client=D.Client(key=GEN_KEY, transport=httpx.MockTransport(
                            lambda r: httpx.Response(500, json={"error": {"message": GEN_KEY}}))))
        import io
        import acs_logging as LOGGING
        logged = io.StringIO()
        with patch.object(A, "overview", overview), patch.object(self.API.LOG, "_stream", logged), \
                patch.object(LOGGING.LOG, "_stream", logged):
            res = self.ask(OWNER, self.overview_env())
            # Every failure on the way in: no session, a wrong method, a bad balance.
            self.ask(None, self.overview_env())
            self.ask(OWNER, self.overview_env(), "POST", "/admin/overview")
            self.ask(OWNER, self.overview_env(), "POST", "/admin/balance", json={"balance_usd": ADMIN_KEY})
        self.assertEqual(res.status_code, 200)
        for secret in (ADMIN_KEY, GEN_KEY):
            self.assertNotIn(secret, logged.getvalue(), "nor in the server's log")
        body = res.json()
        self.assertEqual(body["anthropic"]["errors"][0]["code"], "ADMIN_KEY_REJECTED")
        self.assertEqual(body["database_error"]["code"], "ADMIN_NOT_LISTED")
        self.assertIn(OWNER, body["database_error"]["sql"], "the owner is told the line to run")
        self.assertIsNone(body["usage"])
        self.assertEqual(body["journey"]["error"]["code"], "ADMIN_NOT_LISTED", "not asked again after the report's refusal")
        for secret in (ADMIN_KEY, GEN_KEY):
            self.assertNotIn(secret, res.text)

    def test_the_key_missing_is_said_in_arabic_without_a_key(self):
        env = dict(self.overview_env(), **{A.KEY_ENV: ""})
        real = A.overview
        with patch.object(A, "overview", lambda scope, actor, fresh=False: real(
                scope, actor, store=Store(report=REPORT), designer_client=sessions_api([]))):
            body = self.ask(OWNER, env).json()
        self.assertFalse(body["settings"]["admin_key_set"])
        self.assertEqual(body["anthropic"]["errors"][0]["code"], "ADMIN_KEY_MISSING")

    def test_the_balance_is_saved_bounded(self):
        store = Store()
        env = {A.ADMIN_ENV: OWNER}
        with patch.object(A, "_store", lambda scope: store):
            ok = self.ask(OWNER, env, "POST", "/admin/balance",
                          json={"balance_usd": "125.40", "as_of": "2026-12-05T08:00:00.000Z"})
            self.assertEqual(ok.status_code, 200, ok.text)
            self.assertEqual(store.calls, [(A.BALANCE_RPC, {"p_cents": 12540, "p_as_of": "2026-12-05T08:00:00Z"})])
            future = (datetime.now(timezone.utc) + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
            for body in ({"balance_usd": "-1", "as_of": "2026-12-05T08:00:00Z"},
                         {"balance_usd": "1.234", "as_of": "2026-12-05T08:00:00Z"},
                         {"balance_usd": "1000000.01", "as_of": "2026-12-05T08:00:00Z"},
                         {"balance_usd": "1e999999", "as_of": "2026-12-05T08:00:00Z"},
                         {"balance_usd": "NaN", "as_of": "2026-12-05T08:00:00Z"},
                         {"balance_usd": True, "as_of": "2026-12-05T08:00:00Z"},
                         {"balance_usd": "10", "as_of": "2025-12-31T23:00:00Z"},
                         {"balance_usd": "10", "as_of": future},
                         {"balance_usd": "10", "as_of": "yesterday"},
                         {"balance_usd": "10", "as_of": "2026-12-05T08:00:00Z", "extra": 1},
                         ["10"]):
                with self.subTest(body=body):
                    res = self.ask(OWNER, env, "POST", "/admin/balance", json=body)
                    self.assertEqual(res.status_code, 400)
                    self.assertEqual(res.json()["error"]["code"], "ADMIN_BALANCE_INVALID")
            res = self.ask(OWNER, env, "POST", "/admin/balance", content=b"{not json",
                           headers={"Content-Type": "application/json"})
            self.assertEqual(res.status_code, 400)
        self.assertEqual(len(store.calls), 1, "nothing refused reached the database")
        with patch.object(A, "_store", lambda scope: Store(error=PlanError("ADMIN_NOT_LISTED", "x"))):
            res = self.ask(OWNER, env, "POST", "/admin/balance", json={"balance_usd": "1", "as_of": "2026-12-05T08:00:00Z"})
        self.assertEqual(res.status_code, 403)
        self.assertIn("acs_admin_accounts", res.json()["error"]["sql"])


class Settings(unittest.TestCase):
    def test_admin_reports_the_effective_local_cap_and_scan_policy_without_paths(self):
        for socket_path, required, mode in [("", "0", "format_only"), ("", "", "format_only"), (" ", "0 ", "format_only"),
                                            ("", "false", "format_only"), ("", "1", "unavailable"), ("", "yes", "unavailable"),
                                            ("/private/example.sock", "1", "required")]:
            with patch.dict(os.environ, ACS_RL_GLOBAL_DAY="400", ACS_PLAN_SCAN_REQUIRED=required,
                            ACS_PLAN_SCAN_SOCKET=socket_path, ACS_DESIGN_REFERENCES="0"):
                settings = A.settings_section()
                self.assertEqual(settings["server_limits"], {"daily_requests": 100, "library_references": False,
                                                              "plan_scan": mode})
                self.assertNotIn("/private/", json.dumps(settings))

    def test_settings_say_yes_or_no_for_the_key_and_never_carry_it(self):
        env = {A.KEY_ENV: ADMIN_KEY, A.ADMIN_ENV: OWNER + "," + OTHER, "ACS_DESIGNER_USER_IDS": OWNER,
               "ACS_DESIGNER_PER_ACCOUNT_DAILY": "3", "ACS_DESIGNER_SESSION_BUDGET_CENTS": "1500"}
        with patch.dict(os.environ, env):
            s = A.settings_section()
        self.assertEqual(s["admin_key_set"], True)
        self.assertEqual(s["admin_accounts"], 2)
        self.assertEqual(s["designer"]["open_to_all"], False)
        self.assertEqual(s["designer"]["per_account"], 3)
        self.assertEqual((s["designer"]["limit_scope"], s["designer"]["limit_since"]),
                         ("trial", "2026-12-09T00:00:00+00:00"), "owner 2026-12-09: counted over the whole trial")
        with patch.dict(os.environ, dict(env, ACS_DESIGNER_LIMIT_SINCE="24h")):
            s = A.settings_section()
        self.assertEqual((s["designer"]["limit_scope"], s["designer"]["limit_since"]), ("day", None))
        self.assertEqual(s["designer"]["session_budget_cents"], 1500)
        self.assertEqual(s["designer"]["listed_accounts"], 1)
        self.assertNotIn(ADMIN_KEY, json.dumps(s))

    def test_the_last_provider_alert_comes_first(self):
        import acs_logging as LOGGING
        now = 2_000_000_000.0
        with patch.dict(LOGGING._ALERTS, {}, clear=True):
            LOGGING.alert("PHOTOREAL_PROVIDER_BUSY", now=now - 7200)
            LOGGING.alert("DESIGNER_PROVIDER_CREDIT", now=now - 600)
            out = A.alerts_section(now=now)
        self.assertEqual([a["code"] for a in out], ["DESIGNER_PROVIDER_CREDIT", "PHOTOREAL_PROVIDER_BUSY"])
        self.assertEqual(out[0]["minutes_ago"], 10)
        self.assertIn("Anthropic", out[0]["label"])


class Page(unittest.TestCase):
    """public/admin/: no inline script or style, nothing from another origin, not
    indexed, and no public page links to it."""

    def test_the_page_is_private_and_self_contained(self):
        html = (ROOT / "public/admin/index.html").read_text(encoding="utf-8")
        self.assertIn('<meta name="robots" content="noindex, nofollow">', html)
        self.assertEqual(re.findall(r"<script(?![^>]*\bsrc=)[^>]*>", html), [], "no inline script")
        self.assertNotIn("<style", html)
        self.assertIsNone(re.search(r"\sstyle\s*=", html))
        self.assertIsNone(re.search(r"\son[a-z]+\s*=", html), "no inline handler")
        for ref in re.findall(r'(?:src|href)="([^"]+)"', html):
            self.assertTrue(ref.startswith(("/", "./", "#")) or ref == "https://platform.claude.com/settings/billing",
                            ref)
        self.assertIn('src="/app/boot/api-base.js"', html, "the site's single API origin")
        module = (ROOT / "public/admin/admin.mjs").read_text(encoding="utf-8")
        self.assertNotIn("innerHTML", module)
        self.assertNotIn("onrender.com", module, "the API origin is read from api-base.js only")
        self.assertIn("أضف هذا الرقم إلى ACS_ADMIN_USER_IDS في Render", html)
        self.assertIn("تقديري — آخر تحديث من Anthropic: ", module)
        render = module[module.index("function renderAnthropic"):module.index("function renderDesigner")]
        self.assertIn("a.daily", render, "the page says when the report is daily")
        self.assertIn("a.since.day_start", render)
        self.assertIn('e.code === "ADMIN_COST_UNAVAILABLE"', render)
        self.assertIn("a.org_settings_url", render)
        toml = (ROOT / "netlify.toml").read_text(encoding="utf-8")
        for path in ("'/admin'", "'/admin/*'"):
            block = toml.split("for = " + path, 1)[1].split("[[headers]]", 1)[0]
            self.assertIn('X-Robots-Tag = "noindex, nofollow"', block, path)

    def test_no_public_page_links_to_it(self):
        found = []
        for path in (ROOT / "public").rglob("*"):
            if path.is_dir() or "vendor" in path.parts or path.parts[-2:-1] == ("admin",):
                continue
            if path.suffix not in (".html", ".js", ".mjs", ".css", ".txt", ".xml", ".json"):
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            if re.search(r"""["'(]/admin(?:/|\.html|["')?#])""", text):
                found.append(str(path.relative_to(ROOT)))
        self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
