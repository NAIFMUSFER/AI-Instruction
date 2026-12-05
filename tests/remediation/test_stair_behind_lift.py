"""A lift shaft is not a passage (launch QA round 2, A-104).

Live, 2026-12-04, «إطلاق2-شقق» (quick generation): the common strip was drawn
lobby, then the lift, then the shared stair behind it. The access review walked
through the lift room, so the stair counted as reached and the plan was approved
with a stair entered only through the lift.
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

NOT_A_PASSAGE = "بئر المصعد ليس ممرًا"


def behind_the_lift(model):
    """The fixture's front row redrawn stair, lift, lobby: the stair touches the lift alone."""
    model = copy.deepcopy(model)
    for floor in model["floors"].values():
        by_role = {room["role"]: room for room in floor["rooms"] if not room.get("unit_id")}
        by_role["stairs"]["rect"] = [0, 0, 4, 4]
        by_role["elevator"]["rect"] = [4, 0, 4, 4]
        by_role["entrance"]["rect"] = [8, 0, 12, 4]
    return model


def strip(order):
    """Two storeys, two flats a storey, and a 2 m common strip between them drawn in
    `order` from the back of the plot to the street door (doors on every shared wall)."""
    def room(i, role, rect, unit=None):
        out = {"id": i, "name": i, "role": role, "rect": rect, "walls": ["N", "S", "E", "W"], "doors": [], "windows": []}
        if unit:
            out["unit_id"] = unit
        return out

    def door(room_, edge, offset, width=0.9):
        room_["doors"].append({"id": "%s_%s_%g" % (room_["id"], edge, offset), "edge": edge, "offset": offset,
                               "width": width, "height": 2.1, "material": "wood"})

    floors = {}
    for template, walk in (("ground", "lobby"), ("upper", "landing")):
        rooms, z, common = [], 2.0, []
        for role, depth in order:
            common.append(room("%s_%s" % (template, walk if role == "walk" else role),
                               "lobby" if role == "walk" else role, [9, z, 2, depth]))
            z += depth
        for upper, lower in zip(common, common[1:]):      # each common room opens to the next
            door(upper, "S", 1.0)
            door(lower, "N", 1.0)
        hall = next(r for r in common if r["role"] == "lobby")
        if template == "ground":
            door(hall, "S", 1.0, 1.2)                      # the street door
        rooms += common
        for n, x, edge, other in ((1, 3.0, "E", "W"), (2, 11.0, "W", "E")):
            unit = "apartment_%d" % n
            entrance = room("%s_%s_entrance" % (template, unit), "entrance", [x, 18, 6, 2], unit)
            bedroom = room("%s_%s_bedroom_1" % (template, unit), "bedroom", [x, 20, 6, 4], unit)
            living = room("%s_%s_living_1" % (template, unit), "living", [x, 14, 6, 4], unit)
            door(entrance, edge, 1.0)
            door(hall, other, 19.0 - hall["rect"][1])
            door(entrance, "S", 3.0)
            door(bedroom, "N", 3.0)
            door(entrance, "N", 3.0)
            door(living, "S", 3.0)
            rooms += [entrance, bedroom, living]
        floors[template] = {"rooms": rooms}
    return {"meta": {"type": "residential"}, "site": {"w": 20, "d": 25}, "wall_h": 3.0, "wall_t": 0.2,
            "floor_height": 3.2, "floors": floors,
            "levels": [{"index": 0, "template": "ground"}, {"index": 1, "template": "upper"}]}


BEHIND = [("stairs", 4.0), ("elevator", 2.5), ("walk", 15.5)]      # as drawn on the live project
SOUND = [("elevator", 2.5), ("stairs", 4.0), ("walk", 15.5)]
DOOR = {"width": 0.9, "height": 2.1, "material": "wood"}


def door_into_the_lift():
    """The stair beside the lift and the lobby, touching both, its only door into the lift:
    a door onto the lobby cures it, no room has to move."""
    model = strip(BEHIND)
    for template in ("ground", "upper"):
        rooms = {r["role"]: r for r in model["floors"][template]["rooms"] if not r.get("unit_id")}
        rooms["stairs"]["rect"] = [7, 6, 2, 6.5]
        rooms["stairs"]["doors"] = [dict(DOOR, id="stair_e", edge="E", offset=0.8)]
        lift = rooms["elevator"]
        lift["doors"] = [d for d in lift["doors"] if d["edge"] != "N"] + [dict(DOOR, id="lift_w", edge="W", offset=0.8)]
    return model


def openings(cure):
    """The openings provider: every asked room as drawn; with ``cure`` the stair and the
    common walk also get a door on their shared wall."""
    def provider(text, **kw):
        context = json.loads(text)
        rooms = []
        for room in context["all_rooms"]:
            if room["id"] not in context["requested_ids"]:
                continue
            doors = list(room["doors"])
            if cure and room["role"] == "stairs":
                doors.append(dict(DOOR, id="stair_lobby", edge="E", offset=4.0))
            if cure and room["role"] == "lobby":
                doors.append(dict(DOOR, id="lobby_stair", edge="W", offset=1.5))
            rooms.append({"id": room["id"], "doors": doors, "windows": room["windows"], "points": []})
        return json.dumps({"rooms": rooms}, ensure_ascii=False)
    return provider


def all_done(model):
    return [template + ":0" for template in model["floors"]]


class AStairBehindTheLift(unittest.TestCase):
    def test_touching_edges_do_not_reach_a_stair_through_the_lift(self):
        found = A.issues(strip(BEHIND), doors=False)
        self.assertEqual([i["room_ref"] for i in found], [["ground", "ground_stairs"], ["upper", "upper_landing"]],
                         "said once a storey, at the first room behind the lift")
        ground, upper = (i["message"] for i in found)
        self.assertIn("لا يُوصل إلى الدرج من المدخل إلا عبر المصعد", ground)
        self.assertIn("لا يُوصل إلى هذا الفراغ من الدرج إلا عبر المصعد", upper)
        for item in found:
            self.assertEqual((item["code"], item["severity"]), ("RESIDENTIAL_ACCESS_DISCONNECTED", "error"))
            self.assertIn(NOT_A_PASSAGE, item["message"])
            self.assertIn("بحافة متلامسة", item["message"])
            self.assertIs(item.get("via_lift"), True, "the generator tells it from a room nothing reaches")
        self.assertEqual(A.issues(strip(SOUND), doors=False), [])
        print("PASS: lobby, lift, stair in a row: the stair and the upper landing are not reached on foot")

    def test_doors_as_drawn_say_the_same_and_the_flats_are_not_listed_again(self):
        found = A.issues(strip(BEHIND), doors=True)
        self.assertEqual([i["room_ref"] for i in found], [["ground", "ground_stairs"], ["upper", "upper_landing"]],
                         "no note per flat room beyond the landing")
        for item in found:
            self.assertIn(NOT_A_PASSAGE, item["message"])
            self.assertIn("الدرج لا يلامس البهو أو الممر المشترك، فانقله أو انقل المصعد حتى يلامسه", item["message"],
                          "no shared wall to put a door on: a room has to move")
            self.assertNotIn("الجدار المشترك", item["message"])
        touching = A.issues(door_into_the_lift(), doors=True)
        self.assertEqual(len(touching), 2)
        self.assertTrue(all("افتح الدرج على البهو أو الممر المشترك مباشرة، بباب على الجدار المشترك بينهما." in i["message"]
                            for i in touching), "the stair touches the lobby: a door on that wall is the cure")
        self.assertEqual(A.issues_as_drawn(strip(BEHIND)), found, "the review reads apartments through the same rule")
        self.assertEqual(A.issues(strip(SOUND), doors=True), [])
        print("PASS: with doors drawn the same two notes, and a stair that opens onto the lobby passes")

    def test_a_stair_with_its_own_way_in_passes_whatever_the_lift_touches(self):
        # The lift between the lobby and the stair, and the stair open to the lobby as well.
        model = strip(BEHIND)
        for template in ("ground", "upper"):
            rooms = {r["role"]: r for r in model["floors"][template]["rooms"] if not r.get("unit_id")}
            rooms["stairs"]["rect"] = [7, 8.5, 2, 4]          # beside the lobby, not behind the lift
            rooms["stairs"]["doors"] = []
        self.assertEqual(A.issues(model, doors=False), [])
        print("PASS: a stair that touches the lobby is reached, with a lift elsewhere on the strip")

    def test_the_generator_repairs_it_before_the_openings(self):
        sound, requirements = apartment_fixture()
        drawn = behind_the_lift(sound)
        self.assertEqual([i["room_ref"][1] for i in A.issues(drawn, doors=False)], ["residential_2_stairs"])
        asked = []

        def provider(text, **kw):
            asked.append((text, kw))
            return json.dumps({"floors": sound["floors"]}, ensure_ascii=False)

        with patch.object(U, "call_llm", side_effect=provider) as paid:
            result = R.prepare_layout(drawn, "عمارة", requirements, {"used": 0, "limit": 8})
        self.assertEqual(paid.call_count, 1, "one repair call")
        text, kw = asked[0]
        self.assertEqual(kw["stage"], "repair")
        self.assertIn(NOT_A_PASSAGE, json.loads(text)["findings"][0]["message"], "the planner is told what is wrong")
        self.assertIn("never only the elevator (a lift is no passage)", kw["system_override"])
        self.assertEqual(A.issues(result, doors=False), [])
        self.assertEqual(result["floors"], sound["floors"])
        print("PASS: the layout stage sends a stair behind the lift to one repair and keeps the sound layout")

    def test_a_repair_that_does_not_cure_it_keeps_the_plan_for_the_review(self):
        # A brief with stated sizes has no computed fallback: a failed layout stage would leave
        # the customer with nothing. The plan is kept; the review blocks its approval.
        sound, requirements = apartment_fixture()
        drawn = behind_the_lift(sound)
        with patch.object(U, "call_llm", return_value=json.dumps({"floors": drawn["floors"]}, ensure_ascii=False)) as paid:
            result = R.prepare_layout(drawn, "عمارة", requirements, {"used": 0, "limit": 8})
        self.assertEqual(paid.call_count, 1, "one repair call, never a second for it")
        self.assertEqual(result["floors"], drawn["floors"])
        self.assertEqual([i["room_ref"][1] for i in A.issues(result, doors=False)], ["residential_2_stairs"])
        with patch.object(U, "call_llm", side_effect=AssertionError("no call when the budget only covers the openings")) as paid:
            kept = R.prepare_layout(drawn, "عمارة", requirements, {"used": 8, "limit": 8})
        self.assertEqual(kept["floors"], drawn["floors"])
        print("PASS: a stair still behind the lift after the repair is kept for the review, not a failed job")

    def test_the_openings_stage_corrects_a_door_into_the_lift_and_never_fails_for_it(self):
        drawn = door_into_the_lift()
        self.assertEqual(A.issues(drawn, doors=False), [], "the rooms touch: a door can cure it")
        self.assertEqual([(i["room_ref"], i.get("via_lift")) for i in A.detail_issues(drawn)],
                         [(["ground", "ground_stairs"], True), (["upper", "upper_landing"], True)])
        asked = []

        def cured(text, **kw):
            asked.append(json.loads(text))
            return openings(True)(text, **kw)

        with patch.object(U, "call_llm", side_effect=cured) as paid:
            result = R.detail(copy.deepcopy(drawn), "عمارة", {"used": 0, "limit": 6}, done=all_done(drawn), requirements=[])
        self.assertEqual(paid.call_count, 2, "one corrective call for each storey template")
        self.assertIn(NOT_A_PASSAGE, asked[0]["findings_to_correct"][0]["message"])
        self.assertEqual(A.detail_issues(result), [])

        with patch.object(U, "call_llm", side_effect=openings(False)) as paid:
            kept = R.detail(copy.deepcopy(drawn), "عمارة", {"used": 0, "limit": 6}, done=all_done(drawn), requirements=[])
        self.assertEqual(paid.call_count, 2)
        self.assertEqual(len(A.detail_issues(kept)), 2, "kept with the finding: the review blocks the approval")

        with patch.object(U, "call_llm", side_effect=AssertionError("no budget left")) as paid:
            R.detail(copy.deepcopy(drawn), "عمارة", {"used": 6, "limit": 6}, done=all_done(drawn), requirements=[])
        self.assertEqual(paid.call_count, 0, "an exhausted budget ends the correction, not the job")

        # A layout that puts the stair behind the lift: no door cures it, so no call is spent.
        behind = strip(BEHIND)
        with patch.object(U, "call_llm", side_effect=AssertionError("the openings cannot move a room")) as paid:
            R.detail(copy.deepcopy(behind), "عمارة", {"used": 0, "limit": 6}, done=all_done(behind), requirements=[])
        self.assertEqual(paid.call_count, 0)
        print("PASS: the openings stage corrects a stair door into the lift when a door can, and keeps the plan either way")

    def test_a_finding_no_door_cures_still_fails_the_openings_stage(self):
        # A window laid over the bedroom's door, which the provider draws again as it is.
        # (A bedroom left with no door is given one for free now: test_openings_free_repairs.)
        drawn = door_into_the_lift()
        bedroom = next(r for r in drawn["floors"]["upper"]["rooms"] if r["id"] == "upper_apartment_1_bedroom_1")
        door = bedroom["doors"][0]
        bedroom["windows"] = [{"edge": door["edge"], "offset": door["offset"], "width": 1.0, "height": 1.2, "sill": 0.9}]
        self.assertIn((["upper", "upper_apartment_1_bedroom_1"], None),
                      [(i.get("room_ref"), i.get("via_lift")) for i in A.detail_issues(drawn)])
        with patch.object(U, "call_llm", side_effect=openings(True)):
            with self.assertRaises(R.PlanError) as failed:
                R.detail(copy.deepcopy(drawn), "عمارة", {"used": 0, "limit": 6}, done=all_done(drawn), requirements=[])
        self.assertEqual(failed.exception.code, "PLAN_DETAIL_INCOMPLETE")
        print("PASS: a finding the openings do not cure is still a failed openings stage")

    def test_both_stages_are_told(self):
        self.assertIn("Stairs touch the lobby or common\ncorridor itself, never only the elevator (a lift is no passage)", R.PLANNING_SYSTEM)
        self.assertIn("the stairs' door is never only into the elevator", R.OPENINGS_SYSTEM)
        print("PASS: the planner and the openings stage are told the stair opens onto the common walk")


if __name__ == "__main__":
    unittest.main(verbosity=1)
