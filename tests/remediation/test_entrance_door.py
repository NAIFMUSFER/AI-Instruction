"""The building's entrance door stands on a wall that faces outside.

Live, 2026-12-04, «إطلاق2-شقق-ب» (quick generation, job 43d8751b): the openings stage
drew the lobby's street door on its wall to the stair, half of it over a 0.6 m recess,
while the lobby's whole front wall was free. No entrance opened outside, so every one of
the storey's 23 rooms got «اربط المدخل والممر المشترك…», a note that named no door. The
corrective call did not cure it and the job failed after eight paid requests. The
fixture is that job's last saved plan.
"""
import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "remediation"))
import acs_residential_access as A  # noqa: E402
import acs_residential_generation as R  # noqa: E402
import acs_understand as U  # noqa: E402
from test_workspace_recovery import apartment_fixture  # noqa: E402

LIVE = ROOT / "tests" / "remediation" / "fixtures" / "launch_round2" / "entrance_door_job_43d8751b.json"
GROUND, LOBBY = "residential_2_ground", "residential_2_ground_lobby"
NO_WAY_IN = "لا باب لهذا المدخل على الخارج"
DONE = ["residential_2:0", "residential_2_ground:0"]


def live():
    return json.loads(LIVE.read_text(encoding="utf-8"))


def room(model, rid, template=GROUND):
    return next(r for r in model["floors"][template]["rooms"] if r["id"] == rid)


def entry(found):
    """FB-14 (D1-31): the live flats reach bedrooms only through bedroom 3 or a bathroom; those
    findings ride to the review and are not what these tests are about."""
    return [i for i in found if not (i.get("via_room") or i.get("via_wet"))]


def street_door(model):
    return next(d for d in room(model, LOBBY)["doors"] if d["id"] == "d_lobby_entrance_main")


def walled_in(model):
    """The lobby's front wall behind a yard store: no wall of the lobby takes a door any more."""
    model = copy.deepcopy(model)
    model["floors"][GROUND]["rooms"].append(
        {"id": GROUND + "_store", "name": "مخزن", "role": "storage", "rect": [8.4, 0.5, 3.2, 1.5],
         "walls": ["N", "S", "E", "W"], "windows": [], "points": [],
         "doors": [{"id": "d_store_yard", "edge": "N", "offset": 1.6, "width": 0.9, "height": 2.1, "material": "wood"}]})
    return model


def as_drawn(text, **kw):
    """The openings provider answers with the rooms as they are drawn."""
    context = json.loads(text)
    return json.dumps({"rooms": [{"id": r["id"], "doors": r["doors"], "windows": r["windows"], "points": []}
                                 for r in context["all_rooms"] if r["id"] in context["requested_ids"]]}, ensure_ascii=False)


class TheEntranceDoor(unittest.TestCase):
    def test_the_review_says_it_once_at_the_lobby_with_the_wall_that_takes_the_door(self):
        found = entry(A.detail_issues(live()))
        self.assertEqual([i["room_ref"] for i in found], [[GROUND, LOBBY]], "one note, not one for each of 23 rooms")
        note = found[0]
        self.assertEqual((note["code"], note["severity"]), ("RESIDENTIAL_ACCESS_DISCONNECTED", "error"))
        self.assertIs(note.get("no_way_in"), True)
        self.assertIn(NO_WAY_IN + ": باب الدخول الرئيسي يجب أن يقع كله على جدار خارجي لا يلامسه فراغ آخر.", note["message"])
        self.assertIn("الحافة N من هذا الفراغ خارجية بطول 3.2 م وتتسع له.", note["message"])
        self.assertEqual(entry(A.issues_as_drawn(live())), found, "the review reads the same note")
        print("PASS: a street door on the wall to the stair is one note at the lobby, naming the free front wall")

    def test_what_stays_cut_off_is_still_listed_after_it(self):
        model = live()
        bedroom = room(model, GROUND + "_apartment_1_bedroom_2")
        bathroom = room(model, GROUND + "_apartment_1_bathroom_3")
        bedroom["doors"] = []
        bathroom["doors"] = [d for d in bathroom["doors"] if d["edge"] != "W"]
        self.assertEqual([i["room_ref"][1] for i in entry(A.issues(model))],
                         [LOBBY, GROUND + "_apartment_1_bedroom_2"],
                         "the walk goes on from the entrance: a bedroom without a door is not hidden")
        print("PASS: a room nothing reaches is listed beside the entrance note")

    def test_a_lobby_no_wall_of_which_takes_a_door_is_told_to_move(self):
        found = entry(A.detail_issues(walled_in(live())))
        self.assertEqual([i["room_ref"] for i in found], [[GROUND, LOBBY]])
        self.assertIn(NO_WAY_IN, found[0]["message"])
        self.assertIn("لا جدار خارجي لهذا الفراغ يتسع لباب (0.9 م)، فانقله إلى واجهة المبنى ثم افتح بابه عليها.", found[0]["message"])
        print("PASS: a lobby with 0.6 m of exterior wall is told to move to the building front")

    def test_the_door_moves_to_the_front_wall_for_free(self):
        model = live()
        before = copy.deepcopy(model)
        self.assertEqual((street_door(model)["edge"], street_door(model)["offset"]), ("S", 2.6))
        self.assertTrue(R._entrance_door(model, None, A.dwelling_kind(model)))
        door = street_door(model)
        self.assertEqual((door["edge"], door["offset"], door["width"]), ("N", 1.6, 1.1), "centred on the 3.2 m front wall")
        self.assertEqual(entry(A.detail_issues(model)), [])
        self.assertIn("نُقل باب الدخول الرئيسي في «بهو المدخل» إلى جدار خارجي", model["meta"]["assumptions"][-1])
        door.update(edge="S", offset=2.6)
        del model["meta"]["assumptions"]
        self.assertEqual(model, before, "nothing else changes")
        sound = live()
        street_door(sound).update(edge="N", offset=1.6)
        self.assertFalse(R._entrance_door(sound, None, A.dwelling_kind(sound)), "an entrance that opens outside is left alone")
        print("PASS: the lobby's street door moves from the wall to the stair to its free front wall")

    def test_its_own_wall_first_when_that_wall_has_room(self):
        model = live()
        stair = room(model, GROUND + "_stairs")
        stair["rect"] = [8.4, 7.0, 1.8, 4.2]                       # 1.4 m of the lobby's back wall is free
        for holder, name in ((room(model, LOBBY), "d_lobby_stairs"), (stair, "d_stairs_lobby")):
            next(d for d in holder["doors"] if d["id"] == name)["offset"] = 0.7
        street_door(model)["offset"] = 1.9                         # half of it still over the stair
        # Access only: the stair moved here on this storey alone, which the geometry check tells too.
        self.assertEqual([i["room_ref"][1] for i in entry(A.issues(model))], [LOBBY])
        self.assertTrue(R._entrance_door(model, None, A.dwelling_kind(model)))
        door = street_door(model)
        self.assertEqual((door["edge"], door["offset"]), ("S", 2.35), "slid along its own wall, clear of the stair")
        self.assertEqual(entry(A.issues(model)), [])
        print("PASS: a door half over the stair slides along its own wall where that wall has room")

    def test_a_lobby_without_any_street_door_gets_one(self):
        model = live()
        lobby = room(model, LOBBY)
        lobby["doors"] = [d for d in lobby["doors"] if d["id"] != "d_lobby_entrance_main"]
        self.assertEqual([i["room_ref"][1] for i in entry(A.detail_issues(model))], [LOBBY])
        self.assertTrue(R._entrance_door(model, None, A.dwelling_kind(model)))
        self.assertEqual(lobby["doors"][-1], {"id": LOBBY + "_entrance_door", "edge": "N", "offset": 1.6, "width": 1.1,
                                              "height": 2.1, "material": "wood"})
        self.assertEqual(entry(A.detail_issues(model)), [])
        self.assertIn("أُضيف باب الدخول الرئيسي على جدار خارجي لـ«بهو المدخل»", model["meta"]["assumptions"][-1])
        print("PASS: a lobby with no street door at all gets one on its front wall")

    def test_with_plot_rules_never_on_a_neighbours_line(self):
        model = live()
        for floor in model["floors"].values():                     # the building drawn on the plot's north line
            for item in floor["rooms"]:
                item["rect"][1] -= 2.0
        plot = {"land": {"w": 20, "d": 25}, "units": 6, "levels": 3, "schema": "acs.plot-rules/1",
                "parking": {"placement": "none", "required": 0}, "streets": ["S"], "dwelling": "apartments",
                "envelope": [2, 0, 16, 23], "setbacks_m": {"N": 0, "S": 2, "E": 2, "W": 2}, "max_coverage": 0.7,
                "window_min_m": 2, "street_width_m": 15, "landing_entries": False, "zoning_requested": False,
                "building_footprint": [2, 0, 16, 23], "unit_area_target_m2": None, "unit_area_tolerance": 0.25,
                "assumptions": []}
        kind = A.dwelling_kind(model)
        self.assertFalse(R._entrance_door(model, plot, kind), "the only free wall is on the neighbour's line")
        self.assertEqual(street_door(model)["edge"], "S")
        self.assertTrue(R._entrance_door(model, dict(plot, streets=["N"]), kind), "the same wall on a street takes it")
        self.assertEqual(street_door(model)["edge"], "N")
        print("PASS: with plot rules the door goes on a street wall, never on a neighbour's line")

    def test_resuming_the_failed_job_finishes_without_a_paid_request(self):
        # The job spent its eight requests. Resumed with both room groups done, the free step
        # cures the only finding, so no corrective call is needed and the plan is saved.
        with patch.object(U, "call_llm", side_effect=AssertionError("nothing left to pay for")) as paid:
            result = R.detail(live(), "عمارة ثلاثة أدوار في كل دور شقتان", {"used": 8, "limit": 8}, done=DONE, requirements=[])
        self.assertEqual(paid.call_count, 0)
        self.assertEqual(entry(A.detail_issues(result)), [])
        self.assertEqual(street_door(result)["edge"], "N")
        print("PASS: the failed job's saved plan passes the openings check with no further request")

    def test_the_corrective_call_is_told_which_door_when_no_free_step_cures_it(self):
        model = walled_in(live())
        asked = []

        def provider(text, **kw):
            asked.append(json.loads(text))
            return as_drawn(text, **kw)

        with patch.object(U, "call_llm", side_effect=provider) as paid:
            with self.assertRaises(R.PlanError) as failed:
                R.detail(model, "عمارة", {"used": 0, "limit": 8}, done=DONE, requirements=[])
        self.assertEqual(failed.exception.code, "PLAN_DETAIL_INCOMPLETE")
        self.assertEqual(paid.call_count, 1, "the ground storey's rooms only")
        self.assertEqual(asked[0]["target_template"], GROUND)
        self.assertEqual([i["room_ref"] for i in asked[0]["findings_to_correct"]], [[GROUND, LOBBY]])
        self.assertIn(NO_WAY_IN, asked[0]["findings_to_correct"][0]["message"])
        print("PASS: where no wall takes the door the corrective call gets the one note, for the ground storey")

    def test_the_layout_stage_finds_an_entrance_without_an_exterior_wall(self):
        sound, requirements = apartment_fixture()
        kind = A.dwelling_kind(sound, "عمارة", requirements)
        self.assertEqual(R._entrance_wall_findings(sound, kind), [])
        self.assertEqual(R._entrance_wall_findings(live(), A.dwelling_kind(live())), [])
        boxed = walled_in(live())
        found = R._entrance_wall_findings(boxed, A.dwelling_kind(boxed))
        self.assertEqual([(i["code"], i["room_ref"]) for i in found], [("LAYOUT_ENTRANCE_NO_EXTERIOR_WALL", [GROUND, LOBBY])])
        self.assertIn("at least 0.9 m of wall that no other room touches", found[0]["fix"])
        print("PASS: an entrance with no exterior wall for its door is a layout finding")

    def test_it_rides_on_one_repair_and_never_fails_the_layout(self):
        sound, requirements = apartment_fixture()
        drawn = copy.deepcopy(sound)
        floor = drawn["floors"]["residential_2"]
        entrance = next(r for r in floor["rooms"] if r["role"] == "entrance" and not r.get("unit_id"))
        x, z, w, d = entrance["rect"]
        self.assertEqual(z, 0, "the fixture's entrance is on the front line")
        entrance["rect"] = [x, 1.0, w, d - 1.0]                    # a store drawn in front of it
        floor["rooms"].append({"id": "residential_2_front_store", "name": "مخزن", "role": "storage", "rect": [x, 0, w, 1.0]})
        soft = R._entrance_wall_findings(drawn, A.dwelling_kind(drawn, "عمارة", requirements))
        self.assertEqual([i["code"] for i in soft], ["LAYOUT_ENTRANCE_NO_EXTERIOR_WALL"])
        asked = []

        def cured(text, **kw):
            asked.append((json.loads(text), kw))
            return json.dumps({"floors": sound["floors"]}, ensure_ascii=False)

        with patch.object(U, "call_llm", side_effect=cured) as paid:
            result = R.prepare_layout(copy.deepcopy(drawn), "عمارة", requirements, {"used": 0, "limit": 8})
        self.assertEqual(paid.call_count, 1)
        self.assertEqual(asked[0][1]["stage"], "repair")
        self.assertIn("LAYOUT_ENTRANCE_NO_EXTERIOR_WALL", [i.get("code") for i in asked[0][0]["findings"]])
        self.assertEqual(result["floors"], sound["floors"])

        with patch.object(U, "call_llm", return_value=json.dumps({"floors": drawn["floors"]}, ensure_ascii=False)) as paid:
            kept = R.prepare_layout(copy.deepcopy(drawn), "عمارة", requirements, {"used": 0, "limit": 8})
        self.assertEqual(paid.call_count, 1, "one repair call, never a second for it")
        self.assertEqual(kept["floors"], drawn["floors"], "kept: the finding alone is not a failed job")
        with patch.object(U, "call_llm", side_effect=AssertionError("the budget only covers the openings")):
            R.prepare_layout(copy.deepcopy(drawn), "عمارة", requirements, {"used": 8, "limit": 8})
        print("PASS: an entrance behind another room is sent to one repair call and is never a failed layout")


if __name__ == "__main__":
    unittest.main(verbosity=1)
