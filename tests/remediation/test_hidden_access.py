"""What a small overlap hides reaches the paid repair (live job f5637e48).

Live, 2026-12-11 (a two-storey villa on 20 × 30 m, quick generation, owner-approved run):
the ground living room ran 0.25 m into the stair room and the upper storey had no
corridor. Access is measured on a sound layout only, so the one repair call was told of
the overlap alone. Once the overlap was gone, six upstairs rooms and the driver's room
were found cut off from the stair; seven findings after one counted as no progress, no
second call was made and the job failed with PLAN_LAYOUT_INCOMPLETE after 4 of 8 calls.

The layout stage now measures access as it will stand once a sliver overlap is trimmed
(or the plot envelope is put right), so the first repair hears of the cut-off rooms too,
and a repair that clears the overlaps counts as progress for its second call.
"""
import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import acs_plot_rules as P  # noqa: E402
import acs_residential_generation as R  # noqa: E402
import acs_understand as U  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402
from villa_hidden_access_fixture import live_job  # noqa: E402

UPSTAIRS = {"bedroom_master", "bathroom_master", "bedroom_2", "bedroom_3", "bedroom_4", "bathroom_shared"}


def rules_for(brief, requirements, plot):
    return P.resolve(P.validate_input(plot), brief, requirements, "A")


def room(model, template, rid):
    return next(r for r in model["floors"][template]["rooms"] if r["id"] == rid)


def run(model, brief, requirements, plot, replies, used=3):
    """prepare_layout with a provider that answers each repair call from ``replies``
    (floors -> floors) and counts it, as the live budget does; returns (outcome, the
    contexts the repair calls were sent). 8 calls, ``used`` spent by the outline and chunks."""
    sent, budget = [], {"used": used, "limit": 8}

    def provider(text, **kw):
        budget["used"] += 1
        sent.append(json.loads(text))
        floors = copy.deepcopy(sent[-1]["building"]["floors"])
        reply = replies[min(len(sent), len(replies)) - 1]
        return json.dumps({"floors": reply(floors)}, ensure_ascii=False)

    with patch.object(U, "call_llm", side_effect=provider):
        try:
            outcome = R.prepare_layout(model, brief, requirements, budget, plot=plot)
        except PlanError as exc:
            outcome = exc
    return outcome, sent


def cut_off(findings, template="upper"):
    return {f["room_ref"][1] for f in findings
            if f.get("code") == "RESIDENTIAL_ACCESS_DISCONNECTED" and f.get("room_ref", [None])[0] == template}


def same(floors):
    return floors


class HiddenAccess(unittest.TestCase):
    def test_the_first_repair_hears_of_the_cut_off_rooms(self):
        model, brief, requirements, plot = live_job()
        outcome, sent = run(model, brief, requirements, rules_for(brief, requirements, plot), [same])
        self.assertIsInstance(outcome, PlanError)
        self.assertEqual(outcome.code, "PLAN_LAYOUT_INCOMPLETE")
        first = sent[0]["findings"]
        self.assertIn(["ground", "living_hall", "stairs_gf"],
                      [f.get("path") for f in first if f.get("code") == "ROOM_OVERLAP"])
        self.assertEqual(cut_off(first), UPSTAIRS, "every upstairs room with no way to the landing")
        behind_wc = [f.get("room_ref") for f in first if f.get("via_wet")]
        self.assertIn(["ground", "driver_room1"], behind_wc,
                      "and the driver's room reached only through the guests' WC, as the review will say")
        print("PASS: the live job's first repair is told of the overlap and of the seven rooms it hides")

    def test_the_overlap_is_not_trimmed_off_a_stated_size(self):
        model, brief, requirements, plot = live_job()
        _, sent = run(model, brief, requirements, rules_for(brief, requirements, plot), [same])
        self.assertEqual(room(sent[0]["building"], "ground", "living_hall")["rect"], [1.6, 11.3, 6.2, 5.2],
                         "the living room keeps its stated 6 × 5 m clear; the repair moves what must move")
        print("PASS: the probe that measures access never changes the layout sent to the repair")

    def test_a_repair_that_clears_a_deep_overlap_earns_its_second_call(self):
        model, brief, requirements, plot = live_job()
        # 0.8 m into the stair: deeper than any trim, so nothing can be measured behind it.
        room(model, "ground", "living_hall")["rect"] = [1.6, 11.3, 6.75, 5.2]
        rules = rules_for(brief, requirements, plot)

        def clear_overlap(floors):
            for r in floors["ground"]["rooms"]:
                if r["id"] == "living_hall":
                    r["rect"] = [1.6, 12.85, 6.2, 5.2]   # below the stair room
                if r["id"] == "kitchen_main":
                    r["rect"] = [1.6, 18.05, 4.2, 3.7]
            return floors

        outcome, sent = run(model, brief, requirements, rules, [clear_overlap, same])
        self.assertEqual([f.get("code") for f in sent[0]["findings"] if f.get("severity") == "error"], ["ROOM_OVERLAP"],
                         "with nothing to measure behind it, the first repair hears of the overlap only")
        self.assertEqual(len(sent), 2, "rooms that no longer overlap are progress: the second call is made")
        self.assertEqual(cut_off(sent[1]["findings"]), UPSTAIRS, "and it is told of the cut-off rooms")
        self.assertIsInstance(outcome, PlanError, "a repair that changes nothing still fails, as before")
        print("PASS: a repair that clears a deep overlap earns the second call, told what the overlap hid")

    def test_no_second_call_without_room_for_the_openings(self):
        model, brief, requirements, plot = live_job()
        room(model, "ground", "living_hall")["rect"] = [1.6, 11.3, 6.75, 5.2]

        def clear_overlap(floors):
            for r in floors["ground"]["rooms"]:
                if r["id"] == "living_hall":
                    r["rect"] = [1.6, 12.85, 6.2, 5.2]
                if r["id"] == "kitchen_main":
                    r["rect"] = [1.6, 18.05, 4.2, 3.7]
            return floors

        outcome, sent = run(model, brief, requirements, rules_for(brief, requirements, plot), [clear_overlap], used=5)
        self.assertIsInstance(outcome, PlanError)
        self.assertEqual(len(sent), 1, "8 − 6 calls leave too few for a repair and the openings")
        print("PASS: the second call still never spends the calls the openings stage needs")

    def test_the_probe_is_only_taken_for_slivers(self):
        model, brief, requirements, plot = live_job()
        room(model, "ground", "living_hall")["rect"] = [1.6, 11.3, 6.75, 5.2]
        _, sent = run(model, brief, requirements, rules_for(brief, requirements, plot), [same])
        self.assertEqual(cut_off(sent[0]["findings"]), set(),
                         "an overlap deeper than a trim is the repair's to move; nothing is guessed behind it")
        print("PASS: behind an overlap deeper than a trim nothing is measured")


if __name__ == "__main__":
    unittest.main()
