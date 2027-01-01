"""Audit AR-06, AR-09, AR-10: the limit refusals count as Arabic counts and say what
to do, and the plain words that replaced the jargon stay.

AR-06: «تجاوزت 1 عمليات توليد», «بعد 3540 ثانية»: a number was put before a noun
whatever the number. acs_rate_limit.count_text and wait_text (and waitText in the
trust core, which the error panel uses) count one, two, 3-10 and 11 and more.
AR-10: the service's daily cap told a visitor to «run their own copy», and the
signed-in workspace said «تجاوزت حد التوليد» for every refusal, edits and reads
too, with no wait. It now says the limiter's own words, made from the scope and
wait. AR-09: the 1-12 refusal and the locked-room refusal are in plain words.
Offline: no provider, no Supabase.
"""
from __future__ import annotations

import json
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

import acs_api_errors as E
import acs_plan_http as PH
import acs_rate_limit as RL
import acs_workspace_http as H
import test_brief_reader as BR

ROOT = Path(__file__).resolve().parents[2]
HOUR0 = 1_800_000_000


def limiter(**limits):
    return RL.RateLimiter(backend=RL.MemoryBackend(), limits=dict(RL.DEFAULT_LIMITS, **limits),
                          fail_policy=RL.FAIL_CLOSED)


class Counting(unittest.TestCase):
    def test_counts(self):
        forms = ("عملية واحدة", "عمليتان", "عمليات", "عملية")
        for n, text in [(1, "عملية واحدة"), (2, "عمليتان"), (3, "3 عمليات"), (10, "10 عمليات"),
                        (11, "11 عملية"), (99, "99 عملية"), (100, "100 عملية"), (103, "103 عمليات"),
                        (115, "115 عملية")]:
            self.assertEqual(RL.count_text(n, *forms), text, n)

    def test_waits(self):
        for seconds, text in [(0, "دقيقة واحدة"), (60, "دقيقة واحدة"), (61, "دقيقتين"), (600, "10 دقائق"),
                              (3540, "59 دقيقة"), (3599, "ساعة واحدة"), (7200, "ساعتين"),
                              (5 * 3600, "5 ساعات"), (86400, "24 ساعة")]:
            self.assertEqual(RL.wait_text(seconds), text, seconds)

    def test_the_error_panel_counts_the_same_way(self):
        # The trust core is pure: imported and run, not read as text.
        script = ("import {ACS_TRUST as T} from './public/app/trust/core.js';"
                  "console.log(JSON.stringify([1,2,5,11,59,60,61,600,3540,3600,7200].map(T.waitText)))")
        out = subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT, capture_output=True,
                             text=True, timeout=60, check=True).stdout
        self.assertEqual(json.loads(out), ["ثانية واحدة", "ثانيتين", "5 ثوانٍ", "11 ثانية", "59 ثانية",
                                           "دقيقة واحدة", "دقيقتين", "10 دقائق", "59 دقيقة", "ساعة واحدة",
                                           "ساعتين"])


class LimiterWords(unittest.TestCase):
    def test_one_generation_an_hour_is_not_plural(self):
        lim = limiter(gen_hour=1)
        lim.check("1.1.1.1", "gen", now=HOUR0)
        refused = lim.check("1.1.1.1", "gen", now=HOUR0 + 60)
        self.assertEqual(refused["message"], "بلغت حد التوليد في الساعة (عملية واحدة). أعِد المحاولة بعد 59 دقيقة.")

    def test_three_and_eleven(self):
        for limit, words in [(3, "(3 عمليات)"), (11, "(11 عملية)")]:
            lim = limiter(gen_hour=limit)
            for _ in range(limit):
                lim.check("2.2.2.2", "gen", now=HOUR0)
            self.assertIn(words, lim.check("2.2.2.2", "gen", now=HOUR0)["message"])

    def test_the_service_day_is_not_the_visitors_doing(self):
        lim = limiter(global_day=1)
        lim.check("3.3.3.3", "gen", now=HOUR0)
        refused = lim.check("4.4.4.4", "gen", now=HOUR0 + 3600)
        self.assertEqual(refused["scope"], RL.SCOPE_GLOBAL_DAY)
        self.assertIn("ليس ذلك بسبب استخدامك", refused["message"])
        self.assertIn("بعد 23 ساعة", refused["message"])
        for words in ("نسخة", "شغّل", "الخادم"):
            self.assertNotIn(words, refused["message"])
        self.assertNotIn("نسخة", RL.MSG_GLOBAL)


class EveryLimit(unittest.TestCase):
    """refusal_message: the limiter's words for whatever refused."""

    def test_the_decision_names_its_limit(self):
        lim = limiter(edit_hour=1)
        lim.check("actor:x", "edit", now=HOUR0)
        refused = lim.check("actor:x", "edit", now=HOUR0 + 600)
        self.assertEqual(RL.refusal_message(refused), "بلغت حد قراءة الوصف والتعديل في الساعة. أعِد المحاولة بعد 50 دقيقة.")
        self.assertEqual(RL.refusal_message({"allowed": False}), RL.MSG_GLOBAL)


class Refused(unittest.IsolatedAsyncioTestCase):
    """The workspace's read of a brief (an edit-kind request) refused by its hour."""

    call = BR.ReadActionHTTP.call

    def setUp(self):
        H.ACTIVE_JOBS.clear(); H.ACTIVE_PROJECTS.clear()

    async def test_a_refused_read_says_which_limit_and_how_long(self):
        real = limiter(edit_hour=1)
        real.check("actor:x", "edit", now=HOUR0)

        class Limiter:
            def check(self, identity, kind, store=None):
                return real.check("actor:x", kind, now=HOUR0 + 1200)

        store, middleware = BR.JobStore(), H.WorkspaceMiddleware(None)
        with patch.object(H.RL, "default_limiter", return_value=Limiter()):
            status, body = await self.call(middleware, store, BR.read_command())
        self.assertEqual((status, body["error"]["code"]), (429, E.ACS_RATE_LIMITED))
        self.assertEqual(body["error"]["message"], "بلغت حد قراءة الوصف والتعديل في الساعة. أعِد المحاولة بعد 40 دقيقة.")
        self.assertNotIn("تجاوزت حد التوليد", json.dumps(body, ensure_ascii=False))
        self.assertEqual(store.jobs, {})


class PlainWords(unittest.TestCase):
    def test_the_lock_refusal_names_a_room(self):
        words = PH.plan_error_message("LOCK_CONTEXT_CHANGED", "Placement context of a locked plan element changed")
        self.assertIn("غرفة", words)
        self.assertNotIn("سياق", words)

    def test_the_one_to_twelve_refusal(self):
        import acs_workspace_service as S
        from acs_plan_review import PlanError
        with self.assertRaises(PlanError) as caught:
            S.generation_command({"action": "generate", "job_id": "11111111-1111-4111-8111-111111111111", "brief": "فيلا من دورين",
                                  "requirements": ["ثلاث غرف نوم"], "option": "A", "confirmed": True,
                                  "max_provider_calls": 13})
        self.assertEqual((caught.exception.code, str(caught.exception.args[-1])),
                         ("INVALID_BUDGET", "اختر حدًّا من 1 إلى 12."))

if __name__ == "__main__":
    unittest.main(verbosity=2)
