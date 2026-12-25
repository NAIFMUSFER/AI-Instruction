# -*- coding: utf-8 -*-
"""One word table for failures (audit 25 Dec 2026: service1#1, service2#2, integration#1,
member_journey#1).

A job row keeps the code of what went wrong. The words were asked of the edit's and the
generator's tables only, so a locked room, a store that was away or a busy AI service ended as
«تعذّر إكمال التعديل.» with «راجع طلب التعديل وأرسله مرة أخرى»: he paid again for the same
refusal. Now ``acs_failure_words`` says the reason for every code, and one word for the way on.

    ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_failure_words.py
"""
import ast
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import acs_api_errors as E
import acs_designer_workspace as DESIGNER
import acs_plan_http as DIRECT
import acs_workspace_http as HTTP
import acs_workspace_service as SERVICE

KINDS = {"generate": {"action": "generate", "brief": "فيلا"}, "chat_edit": {"action": "chat_edit"},
         "read_plan": {"action": "generate", "source_id": "11111111-1111-4111-8111-111111111111"},
         "read_brief": {"action": "read_brief", "brief": "فيلا"}, "design": None}


def job(kind, code, **more):
    """The server's own answer for a job of ``kind`` that ended with ``code``."""
    row = {"id": "22222222-2222-4222-8222-222222222222", "state": "FAILED", "error_code": code,
           "expected_head": "33333333-3333-4333-8333-333333333333", "revision_id": None, "checkpoint": None,
           "resume_command": KINDS[kind], "provider_calls": 1, "progress": None, "created_at": "2026-12-25T10:00:00Z"}
    if kind == "design":
        row["checkpoint"] = {"kind": DESIGNER.KIND, "session_id": "sesn_1", "files": 2}
    row.update(more)
    return HTTP._job_view(row)["job"]


def upstream_codes():
    """Every code of the AI service and of our own server that a worker can store."""
    return sorted(c for c in E.CODES if c not in {E.ACS_NOT_FOUND, E.ACS_METHOD_NOT_ALLOWED})


# What is ours or the AI service's: the customer is never sent back to what he wrote.
OURS = {"ACS_TIMEOUT", "ACS_INTERNAL", "ACS_NOT_CONFIGURED", "ACS_INTEGRATION_ERROR", "ACS_PROVIDER_LIMIT",
        "ACS_UPSTREAM_AUTH", "ACS_UPSTREAM_PERMISSION", "ACS_UPSTREAM_MODEL_REJECTED", "ACS_UPSTREAM_BAD_REQUEST",
        "ACS_UPSTREAM_BILLING", "ACS_UPSTREAM_MAX_TOKENS", "ACS_UPSTREAM_RATE_LIMIT", "ACS_UPSTREAM_OVERLOADED",
        "ACS_UPSTREAM_UNAVAILABLE", "ACS_UPSTREAM_TIMEOUT", "ACS_UPSTREAM_CONNECTION", "ACS_UPSTREAM_EMPTY_RESPONSE",
        "ACS_UPSTREAM_INVALID_JSON", "ACS_UPSTREAM_TRAILING_JSON", "ACS_UPSTREAM_UNKNOWN", "ACS_UPSTREAM_NOT_CONFIGURED",
        "STORE_UNAVAILABLE", "GENERATION_BUSY", "GENERATION_WORKER_FAILED", "GENERATION_FAILED", "SERVER_RESTART",
        "PROVIDER_OUTCOME_UNKNOWN", "SPEND_DAILY_CAP_REACHED", "SPEND_LEDGER_UNAVAILABLE", "A_CODE_NOBODY_WORDED",
        "DESIGNER_REPLY_CUT", "DESIGNER_START_FAILED", "DESIGNER_PROVIDER_BUSY", "DESIGNER_PROVIDER_CREDIT",
        "DESIGNER_PROVIDER_LIMIT", "DESIGNER_NOT_CONFIGURED", "DESIGNER_FAILED", "DESIGNER_OUTPUT_INVALID",
        "DESIGNER_OUTPUT_MISSING", "DESIGNER_SESSION_GONE", "DESIGNER_START_UNCONFIRMED", "DESIGNER_DAY_LIMIT"}


class TheReason(unittest.TestCase):
    def test_every_code_has_arabic_words_for_every_kind_of_job(self):
        codes = set(upstream_codes()) | set(DIRECT.PLAN_ERROR_ARABIC) | set(SERVICE.CHAT_FAILURES) | OURS
        for kind in KINDS:
            for code in sorted(codes):
                text = job(kind, code)["error_message"]
                self.assertRegex(text or "", "[؀-ۿ]", (kind, code))
                self.assertNotRegex(text, r"[A-Z]{3,}_", (kind, code))

    def test_the_words_are_those_the_rest_of_the_server_says(self):
        for kind in ("chat_edit", "generate", "design"):
            self.assertEqual(job(kind, "LOCK_VIOLATION")["error_message"], DIRECT.PLAN_ERROR_ARABIC["LOCK_VIOLATION"])
            self.assertEqual(job(kind, "ACS_UPSTREAM_OVERLOADED")["error_message"], E.MESSAGE_AR["ACS_UPSTREAM_OVERLOADED"])
        self.assertEqual(job("chat_edit", "STORE_UNAVAILABLE")["error_message"], DIRECT.PLAN_ERROR_ARABIC["STORE_UNAVAILABLE"])

    def test_stages_are_said_to_be_kept_only_when_he_can_go_on_from_them(self):
        for kind in KINDS:
            for code in sorted(OURS | {"ACS_PROVIDER_BUDGET_EXHAUSTED", "PLAN_DETAIL_INCOMPLETE", "PLAN_LAYOUT_INCOMPLETE"}):
                view = job(kind, code)
                if not view["can_resume"]:
                    self.assertNotRegex(view["error_message"], "احتُفظ بالمراحل|استأنف", (kind, code))


class TheWayOn(unittest.TestCase):
    def test_a_fault_of_ours_never_sends_him_back_to_his_words(self):
        for kind in KINDS:
            for code in sorted(OURS):
                self.assertIn(job(kind, code)["way"], {"wait", "again", "shorter", "resume"}, (kind, code))

    def test_a_locked_room_is_unlocked_not_paid_for_again(self):
        for kind in ("chat_edit", "generate", "design"):
            for code in ("LOCK_VIOLATION", "LOCK_CONTEXT_CHANGED"):
                self.assertEqual(job(kind, code)["way"], "unlock", (kind, code))

    def test_each_way(self):
        for kind, code, way in (("chat_edit", "STALE_REVISION", "latest"), ("generate", "ACS_UPSTREAM_RATE_LIMIT", "wait"),
                                ("generate", "STORE_UNAVAILABLE", "again"), ("chat_edit", "ACS_UPSTREAM_TRUNCATED", "shorter"),
                                ("design", "DESIGNER_REPLY_CUT", "again"), ("generate", "ACS_UPSTREAM_REFUSED", "edit"),
                                ("design", "DESIGNER_BUDGET_REACHED", "edit"), ("chat_edit", "INVALID_GEOMETRY", "edit")):
            self.assertEqual(job(kind, code)["way"], way, (kind, code))
        self.assertEqual(job("generate", "PLAN_DETAIL_INCOMPLETE", checkpoint={"stage": "layout"})["way"], "resume")
        self.assertNotIn("way", HTTP._job_view({"id": "1", "state": "RUNNING", "error_code": None})["job"])

    def test_one_place_asks_the_tables(self):
        """A copy of the chain in the job route or in the design's card fails here."""
        for name in ("acs_workspace_http.py", "acs_designer_workspace.py"):
            tree = ast.parse((ROOT / name).read_text(encoding="utf-8"))
            called = {n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
            self.assertFalse(called & {"geometry_failure_message", "chat_failure_message", "stopped_message",
                                       "unchanged_chat_message", "proposed_message"}, name)


class ThePageSaysIt(unittest.TestCase):
    """The page's own words (failure-words.mjs), run on the server's own answers."""

    def cards(self, jobs, state):
        script = ("import * as W from './public/app/ui/failure-words.mjs';let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{const {jobs,state}=JSON.parse(s);"
                  "console.log(JSON.stringify(jobs.map(j=>[W.failureReason(j),W.failureNext(j,state),W.retryLabel(j,state)])));});")
        done = subprocess.run(["node", "--input-type=module", "-e", script], input=json.dumps({"jobs": jobs, "state": state}),
                              capture_output=True, text=True, timeout=60, cwd=str(ROOT))
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_the_page_words_every_way_for_what_was_asked(self):
        from acs_failure_words import WAYS
        ways = sorted(set(WAYS) - {"resume", "shorter"})
        for kind in ("chat_edit", "read_plan", "generate"):
            told = {way: on for way, (_, on, _) in zip(ways, self.cards(
                [job(kind, "ACS_TIMEOUT") | {"kind": kind, "way": way, "can_resume": False} for way in ways], {"head": "R1"}))}
            if kind == "read_plan":     # it is read again as it is: his words are not at fault
                self.assertEqual(told.pop("edit"), told["again"])
            self.assertEqual(len(set(told.values())), len(told), (kind, told))

    def test_the_page_keeps_no_table_of_codes_of_its_own(self):
        """A code the page has never seen is worded as the known ones are: by the server's answer."""
        asked = [job(kind, code) | {"kind": kind} for kind in ("generate", "chat_edit", "read_plan", "design")
                 for code in sorted(OURS | set(upstream_codes()))]
        state = {"head": "R1", "designer_daily_limit": 2}
        known, unseen = (self.cards(jobs, state) for jobs in (
            asked, [j | {"error_code": "A_CODE_THE_PAGE_NEVER_SAW"} for j in asked]))
        for j, one, other in zip(asked, known, unseen):
            self.assertEqual(one, other, (j["kind"], j["error_code"]))

    def test_no_card_says_a_fault_of_ours_is_in_his_words(self):
        asked = [(kind, code) for kind in ("generate", "chat_edit", "read_plan", "design") for code in sorted(OURS)]
        cards = self.cards([job(kind, code) | {"kind": kind} for kind, code in asked], {"head": "R1", "designer_daily_limit": 2})
        for (kind, code), (reason, on, button) in zip(asked, cards):
            self.assertNotIn(reason, ("لم يكتمل التصميم.", "تعذّر إكمال التعديل.", "تعذّر إكمال التوليد."), (kind, code))
            self.assertNotRegex(on, "راجع وصفك|راجع طلب التعديل", (kind, code))
            if kind == "design":
                self.assertTrue(on.endswith("هذه المحاولة لا تُحسب من تصاميم الفترة التجريبية."), (code, on))

    def test_the_locked_room_and_the_last_design(self):
        lock, last = (self.cards([job(kind, "LOCK_VIOLATION") | {"kind": kind}], state)[0] for kind, state in (
            ("chat_edit", {"head": "R1"}), ("design", {"designer_daily_limit": 2, "designer_remaining": 0})))
        self.assertIn("ألغِ القفل", lock[1])
        self.assertNotIn("مرة أخرى", lock[1])
        self.assertIn("لم يبق لحسابك تصميم كامل", last[1])
        self.assertNotEqual(last[2], "صمّم مرة أخرى")


class WhatCounts(unittest.TestCase):
    """member_journey#1: the card of a design says whether it used one of his designs."""

    def last(self, code):
        row = {"id": "22222222-2222-4222-8222-222222222222", "state": "FAILED", "error_code": code, "expected_head": None,
               "revision_id": None, "checkpoint_kind": DESIGNER.KIND, "session_id": "sesn_1", "files_kept": "0",
               "action": "design", "source_id": None, "brief": "فيلا", "requirements": None, "plot": None,
               "provider_calls": 1, "progress": None, "created_at": "2026-12-25T10:00:00Z", "finished_at": "2026-12-25T10:09:00Z"}

        class Store:
            def _request(self, *_a, **_k):
                return [row]
        return HTTP._last_failed_job(Store(), "44444444-4444-4444-8444-444444444444", "a", None)

    def test_the_reopened_card_carries_what_the_job_said(self):
        for code in sorted({*DESIGNER.COUNTED_ENDS, "DESIGNER_REPLY_CUT", "SERVER_RESTART", "LOCK_VIOLATION"}):
            card = self.last(code)
            self.assertIs(card["counted"], code in DESIGNER.COUNTED_ENDS, code)
            self.assertEqual((card["counted"], card["way"], card["error_message"]),
                             tuple(job("design", code)[k] for k in ("counted", "way", "error_message")), code)


if __name__ == "__main__":
    unittest.main(verbosity=1)
