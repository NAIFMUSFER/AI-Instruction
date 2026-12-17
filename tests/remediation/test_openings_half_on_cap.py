"""An openings request that spends its whole cap before the answer.

Live, «إطلاق2-شقق-ج», job 9e851198 (2026-12-04): the first openings request of a
quick generation (one storey, 23 rooms) came back with 16,000 tokens of thinking
and no text. The stage sends one request a room group, so the job failed with
ACS_UPSTREAM_NO_VISIBLE_OUTPUT and the customer was offered a paid resume.
The group is now asked again as two halves, out of the same request budget.
"""
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "remediation"))
import acs_api_errors as E  # noqa: E402
import acs_residential_access as A  # noqa: E402
import acs_residential_generation as R  # noqa: E402
import acs_understand as U  # noqa: E402
from test_entrance_door import DONE, GROUND, as_drawn, entry, live, walled_in  # noqa: E402

BRIEF = "عمارة ثلاثة أدوار في كل دور شقتان"


def thought_out(stage="detail"):
    return E.AcsApiError(E.ACS_UPSTREAM_NO_VISIBLE_OUTPUT, "no text in stage %s" % stage,
                         upstream={"kind": "no_visible_output"})


def provider(asked, most=12, error=thought_out):
    """Answers a request for at most ``most`` rooms with the rooms as drawn; a larger one spends its cap."""
    def call(text, **kw):
        context = json.loads(text)
        asked.append(context)
        if len(context["requested_ids"]) > most:
            raise error()
        return as_drawn(text, **kw)
    return call


class OpeningsHalfOnCapTest(unittest.TestCase):
    def test_a_group_that_spent_its_cap_is_asked_as_two_halves(self):
        asked, model = [], live()
        groups = {t: [r["id"] for r in f["rooms"]] for t, f in model["floors"].items()}
        with patch.object(U, "call_llm", side_effect=provider(asked)):
            result = R.detail(model, BRIEF, {"used": 0, "limit": 8}, requirements=[])
        self.assertEqual(len(asked), 6, "each storey: the whole group once, then its two halves")
        for template, ids in groups.items():
            mine = [c["requested_ids"] for c in asked if c["target_template"] == template]
            self.assertEqual(mine[0], ids)
            self.assertEqual(mine[1] + mine[2], ids, "the halves are the group, in order, nothing twice")
            self.assertLessEqual(abs(len(mine[1]) - len(mine[2])), 1)
            self.assertEqual(len(next(c for c in asked if c["target_template"] == template)["all_rooms"]), len(ids),
                             "a half is still drawn with the whole storey in view")
        self.assertEqual(entry(A.detail_issues(result)), [])   # FB-14: not the D1-31 bedrooms
        print("PASS: a group whose request spent its cap is asked again as two halves and the plan is finished")

    def test_a_half_that_spends_its_cap_too_fails_the_stage_as_before(self):
        asked = []
        with patch.object(U, "call_llm", side_effect=provider(asked, most=0)):
            with self.assertRaises(E.AcsApiError) as failed:
                R.detail(live(), BRIEF, {"used": 0, "limit": 8}, requirements=[])
        self.assertEqual(failed.exception.code, E.ACS_UPSTREAM_NO_VISIBLE_OUTPUT)
        self.assertEqual(len(asked), 2, "the whole group, one half, and no further halving")
        print("PASS: the halving happens once; a half that also spends its cap fails the stage with the same code")

    def test_a_cut_off_answer_is_halved_too_and_other_failures_are_not(self):
        asked = []
        cut = lambda: E.AcsApiError(E.ACS_UPSTREAM_TRUNCATED, "cut off")  # noqa: E731
        with patch.object(U, "call_llm", side_effect=provider(asked, error=cut)):
            R.detail(live(), BRIEF, {"used": 0, "limit": 8}, requirements=[])
        self.assertEqual(len(asked), 6)
        asked = []
        spent = lambda: E.AcsApiError(E.ACS_PROVIDER_BUDGET_EXHAUSTED, retryable=False)  # noqa: E731
        with patch.object(U, "call_llm", side_effect=provider(asked, error=spent)):
            with self.assertRaises(E.AcsApiError) as failed:
                R.detail(live(), BRIEF, {"used": 0, "limit": 8}, requirements=[])
        self.assertEqual(failed.exception.code, E.ACS_PROVIDER_BUDGET_EXHAUSTED)
        self.assertEqual(len(asked), 1, "a spent budget is not a reason to ask for more")
        print("PASS: an answer cut off at the cap is halved as well; a spent budget is not")

    def test_the_halves_come_out_of_the_same_request_budget(self):
        import acs_provider_budget as B
        asked = []

        def counted(text, **kw):
            B.consume()
            return provider(asked)(text, **kw)

        with B.limited(4) as budget:
            with patch.object(U, "call_llm", side_effect=counted):
                with self.assertRaises(E.AcsApiError) as failed:
                    R.detail(live(), BRIEF, budget, requirements=[])
        self.assertEqual(failed.exception.code, E.ACS_PROVIDER_BUDGET_EXHAUSTED)
        self.assertEqual(budget["used"], 4)
        self.assertEqual(len(asked), 4, "three for the first storey, one for the second, none beyond the limit")
        print("PASS: the halves count against the customer's request limit like any other request")

    def test_the_corrective_request_is_halved_with_its_findings(self):
        asked = []
        with patch.object(U, "call_llm", side_effect=provider(asked)):
            with self.assertRaises(R.PlanError) as failed:
                R.detail(walled_in(live()), "عمارة", {"used": 0, "limit": 8}, done=DONE, requirements=[])
        self.assertEqual(failed.exception.code, "PLAN_DETAIL_INCOMPLETE")
        self.assertEqual([c["target_template"] for c in asked], [GROUND] * 3)
        self.assertTrue(all(c["findings_to_correct"] for c in asked), "each half is told what to correct")
        self.assertEqual(asked[1]["requested_ids"] + asked[2]["requested_ids"], asked[0]["requested_ids"])
        print("PASS: a corrective request that spends its cap is asked as two halves, each with the findings")


if __name__ == "__main__":
    unittest.main(verbosity=2)
