"""The exam of the reading on the server (acs_reading_exam) and the owner's button for it. No network, no money:
the database is a small copy of the migration's rules (test_reading_exam_postgres.py holds the real ones).

Run: ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_reading_exam.py
"""
from __future__ import annotations

import os
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests" / "remediation")]
os.environ.setdefault("ACS_ENV", "test")
import acs_admin as A
import acs_api_errors as E
import acs_reading_exam as X
import acs_spend_ledger as SPEND
from acs_generation_job import JobRejected
from acs_plan_review import PlanError
from test_admin_page import OTHER, OWNER, authorize_as


class Store:
    """The table and its two functions."""

    def __init__(self, texts=3, ceiling=900):
        self.rows = [{"words": "فيلا دورين رقم %d" % n, "record": None, "was": []} for n in range(1, texts + 1)]
        self.ceiling, self.lose, self.lose_sent = ceiling, 0, 0

    @staticmethod
    def waits(record):
        error = (record or {}).get("error") or {}
        return record is None or (error.get("sent") is False and error.get("code") != "FACTS_TOO_LONG")

    @staticmethod
    def cents(record):
        if record is None or (record.get("error") or {}).get("sent") is False:
            return 0
        return (record.get("usage") or {}).get("cents", record["worst_cents"]) if record["state"] == "done" else record["worst_cents"]

    def _rpc(self, name, payload):
        assert "p_key" in payload
        spent = sum(self.cents(r["record"]) for r in self.rows)
        if name == "acs_reading_exam":
            left = [n for n, r in enumerate(self.rows, 1) if self.waits(r["record"])]
            return {"texts": len(self.rows), "read": sum(bool(r["record"] and r["record"].get("raw")) for r in self.rows),
                    "waiting": len(left), "spent_cents": spent, "ceiling_cents": self.ceiling,
                    "next": {"exam": self.rows[left[0] - 1].get("exam", "one"), "place": left[0], "words": self.rows[left[0] - 1]["words"]} if left else None}
        assert name == "acs_reading_exam_write", name
        row, record = self.rows[payload["p_place"] - 1], dict(payload["p_record"])
        if record["state"] == "sent" and self.lose_sent:
            self.lose_sent -= 1
            raise PlanError("STORE_UNAVAILABLE", "no answer to a request about to leave")
        if record["state"] == "done" and (row["record"] or {}).get("state") == "sent":
            assert record["id"] == row["record"]["id"], "an answer names its request"
        if record["state"] == "sent" and spent + record["worst_cents"] > self.ceiling:
            return {"ok": False, "why": "ceiling"}
        if record["state"] == "done" and self.lose:
            self.lose -= 1
            raise PlanError("STORE_UNAVAILABLE", "away for a moment")
        row["record"] = record
        row["was"].append(record["state"])
        return {"ok": True}


class Runner:
    """Answers with what it is given: a reply, or the error to raise."""

    def __init__(self, store, *answers, busy=0):
        self.store, self.answers, self.busy, self.asked, self.capacity = store, list(answers), busy, [], 3
        self.ways = []

    def available(self):
        self.busy -= 1
        return 1 if self.busy >= 0 else 2

    def run(self, target, kwargs, timeout_s=None):
        assert target == X.READ.TARGET
        row = next(r for r in self.store.rows if r["words"] == kwargs["text"])
        assert row["record"]["state"] == "sent", "the record is written before the request leaves"
        self.asked.append(kwargs["text"])
        self.ways.append((kwargs["service"], kwargs["effort"]))
        answer = self.answers.pop(0) if self.answers else None
        if isinstance(answer, Exception):
            raise answer
        return answer or {"raw": "{}", "usage": {"cents": 3.0}, "provider_calls": 1}


def away(sent=None, usage=None):
    told = {} if sent is None else {"sent": sent}
    return E.AcsApiError(E.ACS_UPSTREAM_UNAVAILABLE, retryable=False, upstream=dict(told, **({"usage": usage} if usage else {})))


class Exam(unittest.TestCase):
    def setUp(self):
        SPEND.MEMORY.reset()
        self.addCleanup(SPEND.MEMORY.reset)
        for one in (patch.object(X.READ, "plan", lambda text, **way: {"worst_cents": 8.0}), patch.object(X, "BUSY_S", 0),
                    patch("acs_supabase_plan_store.time.sleep", lambda s: None),
                    patch.dict(os.environ, {"ACS_DESIGNER_USER_IDS": OWNER})):
            one.start()
            self.addCleanup(one.stop)

    def run_it(self, store, runner, until=None, draining=lambda: False):
        X.start(store, OWNER, until, draining, runner)
        X._NOW["thread"].join(20)
        self.assertFalse(X._NOW["thread"].is_alive())
        return X._NOW["ended"]

    def held(self):
        return sorted((row["state"], row["spent"]) for row in SPEND.MEMORY.rows.values())

    def test_every_text_once_and_its_reply_kept(self):
        store = Store()
        runner = Runner(store)
        self.assertEqual(self.run_it(store, runner), "done")
        self.assertEqual(runner.asked, [r["words"] for r in store.rows])
        self.assertEqual([r["was"] for r in store.rows], [["sent", "done"]] * 3)
        self.assertEqual(store.rows[0]["record"]["raw"], "{}")
        seen = X.view(store)
        self.assertEqual({k: seen[k] for k in ("texts", "read", "waiting", "spent_cents", "running", "message")},
                         {"texts": 3, "read": 3, "waiting": 0, "spent_cents": 9.0, "running": False, "message": X.ENDED["done"]})
        self.assertNotIn("next", seen, "no text leaves the server")
        self.assertEqual(self.held(), [("SETTLED", 3.0)] * 3, "and the day's ledger has each at what it cost")
        self.assertEqual(self.run_it(store, runner), "done")
        self.assertEqual(len(runner.asked), 3, "none is asked twice")

    def test_an_exam_is_read_the_way_its_name_says(self):
        store = Store()
        priced = []
        for row, exam in zip(store.rows, ("1-short", "4-reader-medium", "5-design-low")):
            row["exam"] = exam
        with patch.object(X.READ, "plan", lambda text, **way: priced.append((way["service"], way["effort"])) or {"worst_cents": 8.0}):
            runner = Runner(store)
            self.assertEqual(self.run_it(store, runner), "done")
        self.assertEqual(runner.ways, [(X.READ.SERVICE, X.READ.EFFORT), ("reader", "medium"), ("design", "low")])
        self.assertEqual(priced, runner.ways, "what is priced is what is sent")

    def test_the_ceiling(self):
        store = Store(ceiling=12)
        runner = Runner(store)
        self.assertEqual(self.run_it(store, runner), "ceiling")
        self.assertEqual(len(runner.asked), 2, "3 + 3 were spent, and the third could cost 8")
        self.assertEqual(self.held(), [("RELEASED", 0.0), ("SETTLED", 3.0), ("SETTLED", 3.0)])

    def test_the_day(self):
        with patch.dict(os.environ, {"ACS_SPEND_CAP_TEAM_CENTS": "10"}):
            store = Store()
            runner = Runner(store)
            self.assertEqual(self.run_it(store, runner), "day")
        self.assertEqual(len(runner.asked), 1)
        self.assertIsNone(store.rows[1]["record"], "what the day refused stays to be asked")

    def test_a_failure_counts_what_it_may_have_cost(self):
        store = Store()
        runner = Runner(store, away(), away(usage={"cents": 2.0}), None)
        self.assertEqual(self.run_it(store, runner), "done")
        self.assertEqual([store.cents(r["record"]) for r in store.rows], [8.0, 2.0, 3.0])
        self.assertEqual(self.held(), [("SETTLED", 2.0), ("SETTLED", 3.0), ("SETTLED", 8.0)])
        self.assertNotIn("sent", store.rows[0]["record"]["error"])

    def test_what_was_not_taken_is_asked_again(self):
        store = Store(texts=1)
        runner = Runner(store, away(sent=False), JobRejected("busy"), None)
        self.assertEqual(self.run_it(store, runner), "done")
        self.assertEqual((len(runner.asked), X.view(store)["spent_cents"]), (3, 3.0))
        self.assertEqual(self.held(), [("RELEASED", 0.0), ("RELEASED", 0.0), ("SETTLED", 3.0)])

    def test_three_without_an_answer_end_it(self):
        store = Store(texts=6)
        runner = Runner(store, None, *[away() for _ in range(5)])
        self.assertEqual(self.run_it(store, runner), "silent")
        self.assertEqual(len(runner.asked), 4)

    def test_a_text_no_request_can_hold(self):
        def plan(text, **way):
            if text.endswith("2"):
                raise PlanError("FACTS_TOO_LONG", "-")
            return {"worst_cents": 8.0}
        store = Store()
        runner = Runner(store)
        with patch.object(X.READ, "plan", plan):
            self.assertEqual(self.run_it(store, runner), "done")
        self.assertEqual((len(runner.asked), store.rows[1]["record"]["error"]["code"]), (2, "FACTS_TOO_LONG"))

    def test_no_service_and_nothing_is_written(self):
        def plan(text, **way):
            raise PlanError(E.ACS_UPSTREAM_NOT_CONFIGURED, "-")
        store = Store()
        with patch.object(X.READ, "plan", plan):
            self.assertEqual(self.run_it(store, Runner(store)), "service")
        self.assertEqual([r["was"] for r in store.rows], [[], [], []])

    def test_customers_first_the_session_and_a_restart(self):
        store = Store(texts=1)
        runner = Runner(store, busy=3)          # one place is free, and it stays for a customer
        self.assertEqual((self.run_it(store, runner), runner.busy), ("done", -2))
        store = Store(texts=1)
        runner = Runner(store)
        runner.capacity, runner.available = 1, lambda: 1
        self.assertEqual(self.run_it(store, runner), "done", "a server with one place reads too")
        for how, why in (({"until": time.time() + 60}, "session"), ({"draining": lambda: True}, "restart")):
            store = Store()
            runner = Runner(store)
            self.assertEqual((self.run_it(store, runner, **how), runner.asked), (why, []))

    def test_a_paid_reply_outlasts_a_pause_of_the_database(self):
        store = Store(texts=1)
        store.lose = 2
        self.assertEqual(self.run_it(store, Runner(store)), "done")
        self.assertEqual(store.rows[0]["record"]["state"], "done")

    def test_a_request_not_known_to_be_written_does_not_leave_and_is_asked_again(self):
        store = Store(texts=2)
        store.lose_sent = 1
        runner = Runner(store)
        self.assertEqual(self.run_it(store, runner), "done")
        self.assertEqual((len(runner.asked), store.rows[0]["was"]), (2, ["done", "sent", "done"]))
        self.assertEqual(self.held(), [("RELEASED", 0.0), ("SETTLED", 3.0), ("SETTLED", 3.0)])

    def test_an_account_whose_readings_count_with_the_customers(self):
        store = Store()
        runner = Runner(store)
        with patch.dict(os.environ, {"ACS_DESIGNER_USER_IDS": "*"}):
            self.assertEqual((self.run_it(store, runner), runner.asked, self.held()), ("account", [], []))

    def test_what_he_is_told(self):
        store = Store()
        self.run_it(store, Runner(store, away()))
        self.assertEqual(X.view(store)["message"], X.ENDED["short"] + "1.")
        store = Store(ceiling=12)
        self.run_it(store, Runner(store))
        self.assertEqual([X.view(store)[k] for k in ("full", "message")], [True, X.ENDED["ceiling"]])
        X._NOW["ended"] = None                  # another server, after a restart
        self.assertEqual([X.view(store)[k] for k in ("full", "message")], [False, X.ENDED["paused"]])
        self.assertIsNone(X.view(Store())["message"], "not begun: nothing to say")

    def test_stop_ends_after_the_text_it_reads(self):
        store = Store()

        class Pressed(Runner):
            def run(self, *args, **kwargs):
                X.stop()
                return super().run(*args, **kwargs)
        runner = Pressed(store)
        self.assertEqual(self.run_it(store, runner), "stopped")
        self.assertEqual((len(runner.asked), store.rows[0]["record"]["state"]), (1, "done"))

    def test_every_end_has_its_words(self):
        import re
        said = set(re.findall(r'return "([a-z]+)"|why = "([a-z]+)"|else "ceiling"|return "(ceiling)"', Path(X.__file__).read_text(encoding="utf-8")))
        self.assertEqual({w for one in said for w in one if w}, set(X.ENDED) - {"short", "paused"})


class Routes(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient
        import acs_auth as AUTH
        import acs_understand_api as API
        self.AUTH, self.http, self.store = AUTH, TestClient(API.app), Store()

    def ask(self, method="GET", actor=OWNER, listed=OWNER, **kw):
        with patch.dict(os.environ, {A.ADMIN_ENV: listed}), patch.object(self.AUTH, "authorize_asgi", authorize_as(actor)), \
                patch.object(A, "_store", lambda scope: self.store), patch.object(X, "start") as started:
            answer = self.http.request(method, "/admin/reading-exam", headers={"Authorization": "Bearer t"}, **kw)
        return answer, started

    def test_only_the_owner_and_only_his_press(self):
        for actor, listed in ((None, OWNER), (OTHER, OWNER), (OWNER, "*"), (OWNER, "")):
            for method in ("GET", "POST"):
                answer, started = self.ask(method, actor, listed, **({"json": {"action": "start"}} if method == "POST" else {}))
                self.assertEqual((answer.status_code, started.called), (404, False))
        for method in ("PUT", "DELETE", "OPTIONS"):
            self.assertEqual(self.ask(method)[0].status_code, 404)
        answer, started = self.ask()
        self.assertEqual((answer.status_code, answer.json()["waiting"], started.called), (200, 3, False))
        self.assertNotIn("فيلا", answer.text)
        for body in ({}, {"action": "again"}, [], None):
            answer, started = self.ask("POST", json=body)
            self.assertEqual((answer.status_code, started.called), (503, False))
        answer, started = self.ask("POST", json={"action": "start"})
        self.assertEqual((answer.status_code, started.call_count), (200, 1))
        self.assertNotIn("/admin/reading-exam", self.http.get("/openapi.json").json().get("paths", {}))

    def test_a_database_that_refuses_starts_nothing(self):
        def refuse(name, payload):
            raise PlanError("ADMIN_NOT_LISTED", "-")
        self.store._rpc = refuse
        answer, started = self.ask("POST", json={"action": "start"})
        self.assertEqual((answer.status_code, started.called), (503, False))


if __name__ == "__main__":
    unittest.main(verbosity=1)
