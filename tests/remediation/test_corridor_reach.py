"""A room cut off from the storey's corridor is reached for free (re-verify N2).

Live, 2026-12-09 (job cb1d63bc, a two-storey villa on 20 × 30 m, quick generation):
the upper storey's second bedroom sat 2.2 m east of the end of the upper corridor, on
the corridor's own line. The layout check found it cut off from the stair, two paid
repairs left it where it was, and the customer's first generation failed with
PLAN_LAYOUT_INCOMPLETE. The layout stage now lengthens the corridor along its own axis
until it meets the room, kept only when that adds nothing but the strip itself.
"""
import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import acs_residential_access as A  # noqa: E402
import acs_residential_generation as R  # noqa: E402
import acs_understand as U  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402

FIXTURE = ROOT / "tests" / "remediation" / "fixtures" / "villa_cut_off_bedroom.json"


def live_job():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return data["building"], data["brief"], data["requirements"]


def room(model, template, rid):
    return next(r for r in model["floors"][template]["rooms"] if r["id"] == rid)


def cut_off(model):
    return [i["room_ref"] for i in A.issues(model, doors=False, dwelling=A.SINGLE_DWELLING)
            if not i.get("via_wet") and not i.get("via_lift")]


class CorridorReach(unittest.TestCase):
    def test_the_live_layout_has_one_room_cut_off(self):
        model, _, _ = live_job()
        self.assertEqual(cut_off(model), [["upper", "bedroom2"]])
        print("PASS: the live job's layout leaves the upper second bedroom cut off from the stair")

    def test_the_corridor_is_lengthened_to_the_room(self):
        model, _, _ = live_job()
        self.assertEqual(room(model, "upper", "upper_corridor")["rect"], [5.0, 9.0, 6.2, 1.5])
        self.assertEqual(R._corridor_reaches(model, "upper", "bedroom2"),
                         [("upper_corridor", [5.0, 9.0, 9.6, 1.5])],
                         "on under the bedroom by the run a door and its frame need")
        print("PASS: the corridor runs on along its own line until it shares 1.2 m with the bedroom")

    def test_the_first_generation_keeps_the_layout(self):
        model, brief, requirements = live_job()
        sent = []

        def provider(text, **kw):
            sent.append(json.loads(text))
            return json.dumps({"floors": sent[-1]["building"]["floors"]}, ensure_ascii=False)

        with patch.object(U, "call_llm", side_effect=provider):
            result = R.prepare_layout(copy.deepcopy(model), brief, requirements, {"used": 4, "limit": 12})
        self.assertEqual(cut_off(result), [], "every room is reached from the stair or the entrance")
        self.assertEqual(room(result, "upper", "upper_corridor")["rect"], [5.0, 9.0, 9.6, 1.5])
        self.assertEqual(room(result, "upper", "bedroom2")["rect"], [13.4, 5.5, 4.0, 3.5], "the bedroom stays")
        for findings in (s["findings"] for s in sent):
            self.assertNotIn(["upper", "bedroom2"], [f.get("room_ref") for f in findings],
                             "the cut-off bedroom no longer needs a paid repair")
        notes = (result.get("meta") or {}).get("assumptions") or []
        self.assertTrue(any("مُدّ «ممر الدور العلوي» حتى «غرفة نوم ٢»" in n and "صافيًا" in n for n in notes),
                        "the review says what was lengthened, in clear sizes")
        print("PASS: the live job's layout is kept, with the corridor lengthened and a note for the review")

    def test_no_paid_call_is_needed_for_it(self):
        model, brief, requirements = live_job()
        with patch.object(U, "call_llm", side_effect=AssertionError("no paid call")):
            result = R.prepare_layout(copy.deepcopy(model), brief, requirements, {"used": 12, "limit": 12})
        self.assertEqual(cut_off(result), [])
        print("PASS: with the budget spent, the free lengthening still saves the layout")

    def test_a_strip_that_runs_into_another_room_is_not_drawn(self):
        model, brief, requirements = live_job()
        model = copy.deepcopy(model)
        model["floors"]["upper"]["rooms"].append({
            "id": "linen", "name": "خزانة", "role": "storage", "rect": [11.2, 9.0, 1.2, 1.5]})
        self.assertEqual(R._corridor_reaches(model, "upper", "bedroom2"), [("upper_corridor", [5.0, 9.0, 9.6, 1.5])])
        with patch.object(U, "call_llm", return_value=json.dumps({"floors": model["floors"]}, ensure_ascii=False)) as paid:
            with self.assertRaises(PlanError) as failed:
                R.prepare_layout(model, brief, requirements, {"used": 4, "limit": 12})
        self.assertEqual(failed.exception.code, "PLAN_LAYOUT_INCOMPLETE")
        sent = json.loads(paid.call_args_list[0].args[0])
        self.assertIn(["upper", "bedroom2"], [f.get("room_ref") for f in sent["findings"]
                                              if f.get("code") == "RESIDENTIAL_ACCESS_DISCONNECTED"],
                      "what the free fix cannot reach still goes to the paid repair")
        self.assertEqual(room(sent["building"], "upper", "upper_corridor")["rect"], [5.0, 9.0, 6.2, 1.5])
        print("PASS: a corridor is never lengthened through another room; the repair is asked instead")

    def test_a_room_off_the_corridor_line_gets_no_strip(self):
        model, _, _ = live_job()
        model = copy.deepcopy(model)
        room(model, "upper", "bedroom2")["rect"] = [13.4, 4.0, 4.0, 3.5]   # its edge 1.5 m short of the line
        self.assertEqual(R._corridor_reaches(model, "upper", "bedroom2"), [])
        print("PASS: only a room on the corridor's line or across its end is reached this way")

    def test_across_the_end_the_strip_stops_at_the_wall(self):
        model, _, _ = live_job()
        model = copy.deepcopy(model)
        room(model, "upper", "bedroom2")["rect"] = [13.4, 8.5, 4.0, 3.5]   # facing the corridor's end
        self.assertEqual(R._corridor_reaches(model, "upper", "bedroom2"),
                         [("upper_corridor", [5.0, 9.0, 8.4, 1.5])])
        print("PASS: a room across the corridor's end is met at its wall")


if __name__ == "__main__":
    unittest.main()
