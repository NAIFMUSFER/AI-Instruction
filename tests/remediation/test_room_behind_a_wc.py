"""A bathroom is no passage, and a villa's bedroom gets its window (live re-verify, N3).

Live, 2026-12-09, villa V1 (quick generation): the kitchen touched the house only at the
guest WC, so the layout check, which reads touching walls as ways through, passed it; the
openings then gave the kitchen its one door into the driver's room, and the review found the
kitchen, the driver's room and its WC cut off. Bedrooms 2-4 on the upper floor, each with
its south wall outside, were left without a window: the free window step ran for flats only.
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

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "villa_program"
NOT_A_PASSAGE = "ودورة المياه ليست ممرًا"
DOOR = {"width": 0.9, "height": 2.1, "material": "wood"}


def villa():
    return json.loads((FIXTURES / "villa_reverify_v1.json").read_text(encoding="utf-8"))


def room(model, template, rid):
    return next(r for r in model["floors"][template]["rooms"] if r["id"] == rid)


def through_the_wc(model):
    """V1 with the kitchen's door onto the guest WC as well, so a walk through doors reaches it."""
    model = copy.deepcopy(model)
    room(model, "ground", "kitchen")["doors"].append(dict(DOOR, id="kitchen_wc", edge="W", offset=1.0))
    room(model, "ground", "guest_wc")["doors"].append(dict(DOOR, id="wc_kitchen", edge="E", offset=1.0))
    return model


def single(model):
    return A.dwelling_kind(model, "فيلا", [])


def windowed(model):
    """V1 with a window on every bedroom's outside wall, as the free step gives them."""
    model = copy.deepcopy(model)
    for rid, edge, offset in (("bedroom2", "S", 2.1), ("bedroom3", "S", 1.5), ("bedroom4", "E", 2.7)):
        room(model, "upper", rid)["windows"] = [{"id": rid + "_w", "edge": edge, "offset": offset,
                                                 "width": 1.2, "height": 1.2, "sill": 0.9}]
    return model


class ABathroomIsNoPassage(unittest.TestCase):
    def test_the_layout_stage_finds_a_kitchen_touching_the_house_only_at_the_wc(self):
        model = villa()
        found = A.issues(model, doors=False, dwelling=single(model))
        self.assertEqual([(i["room_ref"], i.get("via_wet")) for i in found], [(["ground", "kitchen"], True)],
                         "said once, at the kitchen; the driver's room behind it is not listed again")
        message = found[0]["message"]
        for part in ("«المطبخ» لا يُوصل إليه من المدخل إلا عبر «دورة مياه الضيوف»", NOT_A_PASSAGE,
                     "اجعله يلامس ممرًا أو صالة أو بهوًا بحافة متلامسة"):
            self.assertIn(part, message)
        self.assertTrue(A.review_only(found[0]), "kept for the review, never a failed job")
        print("PASS: the layout stage no longer walks through the guest WC to the kitchen")

    def test_doors_through_the_wc_are_no_way_in_either(self):
        model = through_the_wc(villa())
        found = A.issues(model, dwelling=single(model))
        self.assertEqual([(i["room_ref"], i.get("via_wet")) for i in found], [(["ground", "kitchen"], True)])
        self.assertIn("لا يلامس ممرًا أو صالة، فانقله حتى يلامس أحدها ثم افتحه عليه بباب", found[0]["message"])
        # As drawn live (no door into the WC): the kitchen is cut off. The driver's room behind
        # it has a west door onto the yard, so he enters there (2026-12-24); without it, it is cut off too.
        model = villa()
        self.assertEqual([i["room_ref"][1] for i in A.issues(model, dwelling=single(model))], ["kitchen"])
        driver = room(model, "ground", "driver_room")
        driver["doors"] = [d for d in driver["doors"] if d["edge"] != "W"]
        self.assertEqual(sorted(i["room_ref"][1] for i in A.issues(model, dwelling=single(model))),
                         ["driver_bathroom", "driver_room", "kitchen"])
        print("PASS: a kitchen entered only through the guest WC is not reached")

    def test_a_bathroom_entered_from_its_room_and_a_room_with_its_own_way_in_pass(self):
        livable = json.loads((FIXTURES / "villa_livable.json").read_text(encoding="utf-8"))["model"]
        self.assertEqual(A.issues(livable, dwelling=single(livable)), [])
        self.assertEqual(A.issues(livable, doors=False, dwelling=single(livable)), [])
        # V1's kitchen moved beside the living room: it touches the house itself.
        model = villa()
        room(model, "ground", "kitchen")["rect"] = [11.2, 10.7, 2, 3.0]
        self.assertNotIn(["ground", "kitchen"], [i["room_ref"] for i in A.issues(model, doors=False, dwelling=single(model))])
        print("PASS: an en-suite behind its bedroom and a room touching the house raise nothing")

    def test_a_suites_closet_entered_through_its_bathroom_is_sound(self):
        """The pilot villa's «خزانة الجناح» (role storage) opens only into the suite's bathroom."""
        pilot = json.loads((ROOT / "tests/remediation/fixtures/designer/villa_pilot.building")
                           .read_text(encoding="utf-8"))
        model = pilot.get("model", pilot)
        linen = next(r for f in model["floors"].values() for r in f["rooms"] if r["id"] == "level_1_linen")
        self.assertEqual(linen["role"], "storage")
        self.assertNotIn("level_1_linen", [i["room_ref"][1] for i in A.issues(model, dwelling=single(model))])
        # The same room as a bedroom needs its own way in.
        linen["role"] = "bedroom"
        flagged = [i for i in A.issues(model, dwelling=single(model)) if i["room_ref"][1] == "level_1_linen"]
        self.assertTrue(flagged and flagged[0].get("via_wet"))
        print("PASS: a closet behind the suite's bathroom passes; a bedroom there does not")

    def test_the_generator_asks_one_repair_and_keeps_the_plan_when_it_is_not_cured(self):
        model = villa()
        plot = model["meta"]["acs_plot_rules"]
        asked = []

        def same(text, **kw):
            asked.append((json.loads(text), kw))
            return json.dumps({"floors": model["floors"]}, ensure_ascii=False)

        with patch.object(U, "call_llm", side_effect=same) as paid:
            kept = R.prepare_layout(copy.deepcopy(model), "فيلا", [], {"used": 0, "limit": 8}, plot=plot)
        self.assertGreaterEqual(paid.call_count, 1)
        told = [f for f in asked[0][0]["findings"] if f.get("room_ref") == ["ground", "kitchen"]]
        self.assertTrue(told and NOT_A_PASSAGE in told[0]["message"], "the planner is told what is wrong")
        self.assertIn("move a room touching the house only at a bathroom or WC", asked[0][1]["system_override"])
        self.assertEqual(kept["floors"]["ground"], model["floors"]["ground"], "kept for the review, not a failed job")
        print("PASS: the layout stage sends the kitchen to the repair and keeps the plan when it is not cured")

    def test_both_stages_are_told(self):
        self.assertIn("never only a bathroom or WC (a bathroom is no passage)", R.SINGLE_DWELLING_PLANNING)
        self.assertIn("share a bathroom entered from that storey's corridor or hall", R.SINGLE_DWELLING_PLANNING)
        self.assertIn("move a room touching the house only at a bathroom or WC", R.SINGLE_DWELLING_REPAIR)
        self.assertIn("No room's only\ndoor is into a bathroom, a WC or a service room", R.SINGLE_DWELLING_OPENINGS)
        self.assertIn("every bedroom, living room and majlis a window on an exterior wall", R.SINGLE_DWELLING_OPENINGS)
        print("PASS: the planner and the openings stage are told")


class AVillaBedroomGetsItsWindow(unittest.TestCase):
    def test_the_free_step_gives_each_windowless_bedroom_a_window_on_its_outside_wall(self):
        model = villa()
        plot = model["meta"]["acs_plot_rules"]
        named = R._free_windows(model, plot)
        self.assertEqual(named, ["غرفة نوم ٢", "غرفة نوم ٣", "غرفة نوم ٤"])
        got = {rid: [(w["edge"], w["offset"]) for w in room(model, "upper", rid)["windows"]]
               for rid in ("bedroom2", "bedroom3", "bedroom4")}
        self.assertEqual(got, {"bedroom2": [("S", 2.1)], "bedroom3": [("S", 1.5)], "bedroom4": [("E", 2.7)]})
        self.assertIn("أُضيفت نافذة 1.2 × 1.2 م على جدار خارجي لـ«غرفة نوم ٢»", model["meta"]["assumptions"][-1])
        self.assertEqual(R._free_windows(model, plot), [], "never twice")
        print("PASS: bedrooms 2-4 get a window on their outside wall, said in the assumptions")

    def test_the_openings_stage_runs_it_for_a_villa(self):
        model = windowed(through_the_wc(villa()))
        for rid in ("bedroom2", "bedroom3", "bedroom4"):
            room(model, "upper", rid)["windows"] = []
        plot = model["meta"]["acs_plot_rules"]

        def as_drawn(text, **kw):
            context = json.loads(text)
            return json.dumps({"rooms": [{"id": r["id"], "doors": r["doors"], "windows": r["windows"], "points": []}
                                         for r in context["all_rooms"] if r["id"] in context["requested_ids"]]},
                              ensure_ascii=False)

        with patch.object(U, "call_llm", side_effect=as_drawn):
            done = R.detail(copy.deepcopy(model), "فيلا", {"used": 0, "limit": 6},
                            done=[t + ":0" for t in model["floors"]], requirements=[], plot=plot)
        for rid in ("bedroom2", "bedroom3", "bedroom4"):
            self.assertTrue(room(done, "upper", rid)["windows"], rid + " has a window")
        self.assertEqual([i["room_ref"] for i in A.detail_issues(done, single(done))], [["ground", "kitchen"]],
                         "the kitchen behind the WC is kept for the review, never a failed job")
        print("PASS: a villa's openings stage gives the bedrooms their window and keeps the plan")


if __name__ == "__main__":
    unittest.main(verbosity=1)
