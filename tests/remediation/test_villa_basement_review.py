"""A villa with a basement gets the whole review, and a bedroom is not entered through its bathroom.

Paid run, 2026-12-23 (two storeys over a basement, 20 x 30 m): the review took the lowest
storey, the basement, for the ground floor. It said the guest WC beside the majlis was not
there, and it walked to no room at all, so it was silent about a master bedroom whose only
way to the hall was its bathroom. The maid's room, drawn at the size asked for with role
"maid", was said not to exist. The plans here are small synthetic ones.
"""
import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "remediation"))
import acs_agent_designer as D  # noqa: E402
import acs_brief_check as BC  # noqa: E402
import acs_reach_door as R  # noqa: E402
import acs_residential_access as A  # noqa: E402
import acs_self_heal as SH  # noqa: E402
import acs_villa_program as V  # noqa: E402
from test_stair_behind_lift import strip  # noqa: E402


def door(edge, offset, width=0.9, kind=None):
    out = {"id": "%s%g" % (edge, offset), "edge": edge, "offset": offset, "width": width, "height": 2.1, "material": "wood"}
    return dict(out, kind=kind) if kind else out


def room(rid, role, rect, doors=(), name=None, objects=()):
    return {"id": rid, "name": name or rid, "role": role, "rect": list(rect), "doors": list(doors),
            "windows": [], "objects": list(objects)}


def villa(basement=True):
    """Ground: entry hall, majlis, guest WC, stair. First: hall, stair, master with its dressing
    room and bathroom, a second bedroom with its own bathroom. Basement: stair and a store."""
    floors = {
        "ground": {"rooms": [
            room("hall", "lobby", [0, 4, 10, 2], [door("W", 1), door("N", 2), door("N", 6), door("S", 1.5), door("S", 5)]),
            room("majlis", "majlis", [0, 0, 5, 4], [door("S", 2)], "مجلس رجال"),
            room("wc", "toilet", [5, 0, 2, 4], [door("S", 1)], "دورة مياه الضيوف"),
            room("living", "living", [7, 0, 3, 4], []),
            room("stair_g", "stairs", [0, 6, 3, 5], [door("N", 1.5)]),
            room("kitchen", "kitchen", [3, 6, 7, 5], [door("N", 2)])]},
        "first": {"rooms": [
            room("up", "lobby", [0, 4, 10, 2], [door("S", 1.5), door("S", 8.9), door("N", 8)], "بهو عائلي"),
            room("stair_f", "stairs", [0, 6, 3, 5], [door("N", 1.5)]),
            room("dress", "dressing", [3, 6, 5, 2], [door("S", 1)], "غرفة ملابس"),
            room("bath", "bathroom", [8, 6, 2, 5], [door("N", 0.9), door("W", 3.5)], "حمام الجناح الرئيسي"),
            room("master", "bedroom", [3, 8, 5, 3], [door("N", 1), door("E", 1.5)], "غرفة النوم الرئيسية"),
            room("bed2", "bedroom", [5, 0, 5, 4], [door("S", 3), door("W", 2)], "غرفة نوم ٢"),
            room("bath2", "bathroom", [0, 0, 5, 4], [door("E", 2)], "حمام غرفة نوم ٢")]},
    }
    levels = [{"id": "L0", "index": 0, "template": "ground"}, {"id": "L1", "index": 1, "template": "first"}]
    if basement:
        floors["basement"] = {"rooms": [room("stair_b", "stairs", [0, 6, 3, 5], [door("E", 2)]),
                                        room("store", "storage", [3, 6, 7, 5], [door("W", 2)])]}
        levels.insert(0, {"id": "B1", "index": -1, "template": "basement"})
    floors["ground"]["rooms"][3]["doors"] = [door("S", 1.5)]
    floors["ground"]["rooms"][0]["doors"].append(door("N", 8.5))
    return {"meta": {"type": "villa"}, "site": {"w": 14, "d": 15}, "wall_t": 0.2, "wall_h": 3.2, "floor_height": 3.2,
            "levels": levels, "floors": floors}


def by_id(model, template):
    return {r["id"]: r for r in model["floors"][template]["rooms"]}


def refs(found):
    return [tuple(i["room_ref"]) for i in found]


class Basement(unittest.TestCase):
    def test_the_storey_entered_from_the_street(self):
        self.assertEqual(A.street_index([{"index": -2}, {"index": -1}, {"index": 0}, {"index": 1}]), 0)
        self.assertEqual(A.street_index([{"index": 1}, {"index": 2}]), 1)
        self.assertEqual(A.street_index([{"index": -1}]), -1)
        self.assertEqual(A.street_index([]), 0)

    def test_the_guest_wc_is_looked_for_on_the_ground_floor(self):
        for basement in (False, True):
            model = villa(basement)
            said = [i["code"] for part in V.check(model, "", []) for i in part]
            self.assertNotIn("VILLA_GUEST_WC_MISSING", said)
            by_id(model, "ground")["wc"]["role"] = "storage"
            said = [i["code"] for part in V.check(model, "", []) for i in part]
            self.assertIn("VILLA_GUEST_WC_MISSING", said)

    def test_a_basement_is_named_in_the_owners_words(self):
        self.assertEqual(V._floor_name(-1), "القبو")
        self.assertEqual(V._floor_name(0), "الدور الأرضي")

    def test_a_room_with_no_door_is_found_over_a_basement_too(self):
        for basement in (False, True):
            model = villa(basement)
            floor = by_id(model, "ground")
            floor["kitchen"]["doors"] = []
            floor["hall"]["doors"] = [d for d in floor["hall"]["doors"] if d["id"] != "S5"]
            self.assertIn(("ground", "kitchen"), refs(A.issues_as_drawn(model)), basement)

    def test_a_basement_room_is_reached_from_its_stair_or_its_own_ramp(self):
        model = villa()
        self.assertEqual([r for r in refs(A.issues_as_drawn(model)) if r[0] == "basement"], [])
        floor = by_id(model, "basement")
        floor["stair_b"]["doors"], floor["store"]["doors"] = [], []
        self.assertIn(("basement", "store"), refs(A.issues_as_drawn(model)))
        floor["store"]["doors"] = [door("E", 2, 3)]         # a car ramp's door in the outside wall
        self.assertNotIn(("basement", "store"), refs(A.issues_as_drawn(model)))

    def test_flats_over_a_basement_are_entered_on_the_ground_floor(self):
        model = strip([("stairs", 5), ("elevator", 2), ("walk", 3)])
        base = {i["message"] for i in A.issues(model)}
        under = copy.deepcopy(model)
        under["floors"]["basement"] = {"rooms": [
            {"id": "b_stairs", "name": "الدرج", "role": "stairs", "rect": [9, 2, 2, 5], "windows": [], "doors": [door("S", 1)]},
            {"id": "b_lobby", "name": "بهو القبو", "role": "lobby", "rect": [9, 7, 2, 5], "windows": [], "doors": [door("N", 1)]}]}
        under["levels"] = [{"id": "B1", "index": -1, "template": "basement"}] + under["levels"]
        # The basement lobby is not asked for a street door, and the ground floor reads as before.
        self.assertEqual({i["message"] for i in A.issues(under)}, base)


class DarkBasement(unittest.TestCase):
    """A real villa with a games hall in its basement could not be approved: the review asked
    for a window in an outside wall, and earth stands behind that wall (2026-12-23)."""

    def dark(self, role, storey="basement", up=0):
        model = villa()
        for level in model["levels"]:
            level["index"] += up
        model["floors"][storey]["rooms"].append(room("games", role, [0, 0, 6, 5], name="صالة ألعاب"))
        found = A.room_quality(model)
        return [[i for i in part if i["code"] == "ROOM_NO_EXTERIOR_WINDOW" and i["room_ref"][1] == "games"] for part in found]

    def test_a_games_hall_below_ground_is_a_note_that_says_what_it_needs(self):
        for up in (0, 1):               # numbered -1, or 0 by a plan that counts from the basement
            blocking, notes = self.dark("living", up=up)
            self.assertEqual((len(blocking), len(notes)), (0, 1))
            self.assertIn("تهوية ميكانيكية", notes[0]["message"])
            self.assertNotIn("أضف نافذة", notes[0]["message"])

    def test_a_bedroom_below_ground_still_stops_the_approval(self):
        for role in ("bedroom", "maid_room", "driver_room"):
            blocking, _ = self.dark(role)
            self.assertEqual(len(blocking), 1, role)
            self.assertIn("منور", blocking[0]["message"])

    def test_above_ground_nothing_changes(self):
        for up in (0, 1):
            blocking, _ = self.dark("living", "ground", up)
            self.assertIn("أضف نافذة", blocking[0]["message"])


class ReadingCorner(unittest.TestCase):
    def test_a_corner_is_not_held_to_the_sitting_rooms_minimum(self):
        for name, held in (("ركن قراءة عائلي", False), ("الركن الهادئ", False), ("زاوية قهوة", False),
                           ("صالة عائلية", True), ("صالة الركن", True), ("", True)):
            row = A.minimum_of(room("nook", "living", [0, 0, 2.2, 4.2], name=name))
            self.assertEqual(row is not None, held, name)
        self.assertIsNotNone(A.minimum_of(room("b", "bedroom", [0, 0, 2.2, 4.2], name="ركن النوم")), "a bedroom stays a bedroom")


class ThroughTheBathroom(unittest.TestCase):
    def test_a_bedroom_entered_only_through_its_bathroom_is_found(self):
        for basement in (False, True):
            found = A.issues_as_drawn(villa(basement))
            self.assertEqual(refs(found), [("first", "master")])
            self.assertTrue(found[0]["via_wet"])
            self.assertIn("ودورة المياه ليست ممرًا", found[0]["message"])
            self.assertEqual(found[0]["through"], "bath")

    def test_an_office_is_not_read_as_a_home(self):
        model = villa()
        for floor in model["floors"].values():
            for r in floor["rooms"]:
                r["role"] = {"bedroom": "office", "majlis": "meeting_room"}.get(r["role"], r["role"])
        self.assertEqual(A.issues_as_drawn(model), [])

    def test_the_door_opens_through_the_dressing_room_and_the_bathroom_turns_private(self):
        model = villa()
        given = copy.deepcopy(model)
        fixed, notes = R.open_door(model)
        self.assertEqual(model, given)
        self.assertEqual(A.issues_as_drawn(fixed), [])
        self.assertEqual(len(notes), 1)
        for word in ("بهو عائلي", "غرفة ملابس", "غرفة النوم الرئيسية", "خاصًّا"):
            self.assertIn(word, notes[0])
        rooms = by_id(fixed, "first")
        self.assertEqual([d["edge"] for d in rooms["bath"]["doors"]], ["W"])
        self.assertEqual(V.private_bedroom(rooms["bath"], list(rooms.values()))["id"], "master")
        new = [d for d in rooms["dress"]["doors"] if d["edge"] == "N"]
        twin = [d for d in rooms["up"]["doors"] if d["id"].startswith("d_reach_")]
        self.assertEqual(len(new), 1)
        self.assertAlmostEqual(new[0]["offset"] + 3, twin[0]["offset"])
        self.assertEqual({t: [r["rect"] for r in f["rooms"]] for t, f in fixed["floors"].items()},
                         {t: [r["rect"] for r in f["rooms"]] for t, f in given["floors"].items()})

    def test_the_bedroom_itself_is_opened_when_it_touches_the_hall(self):
        model = villa()
        rooms = model["floors"]["first"]["rooms"]
        rooms[:] = [r for r in rooms if r["id"] != "dress"]
        master = by_id(model, "first")["master"]
        master.update(rect=[3, 6, 5, 5], doors=[door("E", 3.5)])
        fixed, notes = R.open_door(model)
        self.assertEqual(A.issues_as_drawn(fixed), [])
        self.assertEqual([d["edge"] for d in by_id(fixed, "first")["master"]["doors"]], ["E", "N"])
        self.assertNotIn("غرفة ملابس", notes[0])

    def test_the_door_keeps_clear_of_a_wardrobe(self):
        model = villa()
        by_id(model, "first")["dress"]["objects"] = [
            {"id": "o1", "kind": "wardrobe", "x": 3.5, "z": 0.5, "w": 2.6, "d": 0.6, "h": 2.3, "count": 1}]
        fixed, _ = R.open_door(model)
        new = next(d for d in by_id(fixed, "first")["dress"]["doors"] if d["edge"] == "N")
        self.assertLessEqual(new["offset"] + 0.45, 3.5 - 1.3 + 1e-6)
        by_id(model, "first")["dress"]["objects"][0].update(x=2.5, w=4.6)
        self.assertIs(R.open_door(model)[0], model)

    def test_a_locked_room_is_left_as_it_is(self):
        model = villa()
        self.assertIs(R.open_door(model, locked=(("first", "dress"),))[0], model)
        fixed, _ = R.open_door(model, locked=(("first", "bath"),))
        self.assertEqual(len(by_id(fixed, "first")["bath"]["doors"]), 2)

    def test_the_bathroom_keeps_its_hall_door_when_another_bedroom_needs_it(self):
        model = villa()
        rooms = by_id(model, "first")
        rooms["bath2"].update(role="storage", name="مخزن")
        fixed, notes = R.open_door(model)
        self.assertEqual(A.issues_as_drawn(fixed), [])
        self.assertEqual(sorted(d["edge"] for d in by_id(fixed, "first")["bath"]["doors"]), ["N", "W"])
        self.assertNotIn("خاصًّا", notes[0])

    def test_the_repair_is_recorded_like_the_others(self):
        fixed, notes, rows, _ = SH.heal(villa(), [], "")
        self.assertEqual(A.issues_as_drawn(fixed), [])
        mine = [r for r in rows if r["step"] == "reach_door"]
        self.assertTrue(mine and all(r["status"] == "applied" for r in mine))
        self.assertIn("reach_door", SH.RULES)
        self.assertTrue(any("بدل المرور" in n for n in notes))
        # A plan read from the owner's own file waits for his yes.
        kept, _, rows, _ = SH.heal(villa(), [], "", hold=True)
        self.assertEqual(refs(A.issues_as_drawn(kept)), [("first", "master")])
        self.assertEqual({r["status"] for r in rows if r["step"] == "reach_door"}, {"proposed"})


class StaffBedrooms(unittest.TestCase):
    def test_the_role_every_check_reads(self):
        model = {"floors": {"g": {"rooms": [
            {"id": "a", "name": "غرفة خادمة", "role": "maid"}, {"id": "b", "name": "غرفة السائق", "role": "Driver"},
            {"id": "c", "name": "استراحة السائقين", "role": "driver"}, {"id": "d", "name": "غرفة عامل نظافة", "role": "maid"}]}}}
        D.name_staff_bedrooms(model)
        self.assertEqual([r["role"] for r in model["floors"]["g"]["rooms"]], ["maid_room", "driver_room", "driver", "maid"])

    def test_a_stated_size_finds_the_room_under_either_role(self):
        for role in ("maid", "maid_room"):
            self.assertTrue(BC.in_family({"name": "غرفة خادمة", "role": role}, "maid_room"))
        self.assertFalse(BC.in_family({"name": "غرفة نوم ١", "role": "bedroom"}, "maid_room"))


if __name__ == "__main__":
    unittest.main()
