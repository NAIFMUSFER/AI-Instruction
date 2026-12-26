"""Rooms entered from the street or the yard need no way from the lobby (2026-12-24).

A block of flats whose guard's room opened to the yard, as they do, was refused: «اربط المدخل
والممر المشترك والدرج والمصعد». Any block with shops on the street was refused the same way.
A room with its own outside door is still held when it is one of the building's own: a bedroom,
a corridor or the stair. No provider call.
"""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import acs_residential_access as A
import review_plans as RP
import typology_fixtures as TF


def door(edge, offset, width=1.0):
    return {"edge": edge, "offset": offset, "width": width}


def block():
    """Lobby and stair in the middle, a room west and its bathroom, one flat upstairs."""
    ground = [
        {"id": "lobby", "name": "بهو", "role": "lobby", "rect": [6, 4, 4, 4], "doors": [door("N", 2, 1.4), door("S", 2, 1.2)], "windows": []},
        {"id": "stair", "name": "درج", "role": "stairs", "rect": [6, 8, 4, 5], "doors": [door("N", 2, 1.2)], "windows": []},
        {"id": "side", "name": "غرفة الحارس", "role": "bedroom", "rect": [1, 4, 5, 4], "doors": [door("W", 2), door("S", 1, .9)], "windows": []},
        {"id": "side_wc", "name": "حمام", "role": "bathroom", "rect": [1, 8, 2.4, 2], "doors": [door("N", 1, .9)], "windows": []}]
    flat = [
        {"id": "up", "name": "بهو", "role": "lobby", "rect": [6, 4, 4, 4], "doors": [door("S", 2, 1.2), door("W", 2)], "windows": []},
        {"id": "stair", "name": "درج", "role": "stairs", "rect": [6, 8, 4, 5], "doors": [door("N", 2, 1.2)], "windows": []},
        {"id": "hall", "name": "ممر", "role": "corridor", "unit_id": "a", "rect": [4, 4, 2, 6], "doors": [door("E", 2), door("W", 2)], "windows": []},
        {"id": "bed", "name": "غرفة نوم", "role": "bedroom", "unit_id": "a", "rect": [0, 4, 4, 4], "doors": [door("E", 2)], "windows": []}]
    return {"levels": [{"index": 0, "template": "g"}, {"index": 1, "template": "f"}],
            "floors": {"g": {"rooms": ground}, "f": {"rooms": flat}}}


def held(building, **kw):
    return sorted(i["room_ref"][1] for i in A.issues(building, **kw) if i["room_ref"][0] == "g")


def side(building, **changes):
    building = copy.deepcopy(building)
    building["floors"]["g"]["rooms"][2].update(changes)
    return building


class StreetRooms(unittest.TestCase):
    def test_a_guards_room_opens_to_the_yard(self):
        self.assertEqual(held(block()), [], "the guard's room and its bathroom")
        for role, name in (("guard", "غرفة"), ("guard_room", "غرفة"), ("driver_room", "سائق"), ("office", "مكتب حارس الأمن"),
                           ("other", "غرفة السائق"), ("bedroom", "غرفة البواب")):
            self.assertEqual(held(side(block(), role=role, name=name)), [], role + " " + name)
        print("PASS: a guard's or a driver's room with a door to the yard needs no way from the lobby")

    def test_a_shop_opens_to_the_street(self):
        for role in ("shop", "retail", "showroom", "electrical", "pump_room", "storage"):
            self.assertEqual(held(side(block(), role=role, name="محل")), [], role)
        print("PASS: a shop or a plant room under flats is entered from the street")

    def test_shops_under_flats_with_an_entrance_of_their_own(self):
        """26 Dec 2026: three shops under two flats, each part with its own street door, could not be approved: the
        flats' lobby was not read as an entrance under the word the designer is told to use, nor a shop's store as its own."""
        def shops(change=lambda own: None):
            model = TF.mixed_use()
            change({r["id"]: r for r in model["floors"]["ground"]["rooms"]})
            return model
        report = RP.review(shops())
        self.assertTrue(report["can_approve"], report["issues"])
        self.assertEqual(held(shops(lambda own: (own["shop_03"].update(role="restaurant"), own["store_03"].update(role="kitchen")))), [],
                         "a restaurant's kitchen is behind it")
        def no_street_door(own):
            own["res_lobby"]["doors"] = [d for d in own["res_lobby"]["doors"] if d["edge"] != "N"]
        note, = A.issues(shops(no_street_door))
        self.assertEqual(note["room_ref"], ["ground", "res_lobby"])
        self.assertIn("لا باب لهذا المدخل على الخارج", note["message"])
        def no_door_to_the_stair(own):
            own["stairs"]["doors"] = []
            own["res_lobby"]["doors"] = [d for d in own["res_lobby"]["doors"] if d["edge"] == "N"]
        note, = A.issues(shops(no_door_to_the_stair))
        self.assertEqual(note["room_ref"], ["ground", "stairs"])
        self.assertIn("لا باب يُمر منه بين «الدرج» و«مدخل السكن»", note["message"])
        print("PASS: shops under flats, each part entered from the street; the door that is missing is named")

    def test_open_parking_under_flats_is_reached_from_outside(self):
        def raised(walls, role="parking"):
            model = RP.flats()
            floor = model["floors"]["ground"]
            floor["rooms"] = [r for r in floor["rooms"] if r["id"] in ("g_lobby", "g_stair")] + [
                RP.room(rid, role, [x, 0, 6.5, 12], name="مواقف", walls=walls) for rid, x in (("west", 0), ("east", 9.5))]
            for r in floor["rooms"]:
                r["doors"] = [d for d in r["doors"] if d["edge"] in "NS"]
            return sorted(i["room_ref"][1] for i in A.issues(model))
        for walls in ("none", [], ["N"], ["N", "S"]):
            for role in ("parking", "carport"):
                with self.subTest(walls=walls, role=role):
                    self.assertEqual(raised(walls, role), [])
        self.assertEqual(raised("full"), ["east", "west"], "walled on every side with no way out")
        self.assertEqual(raised(["N", "W", "S"]), ["west"], "its one open side gives onto the stair's wall")

    def test_a_room_of_the_building_is_still_held(self):
        for role, name in (("bedroom", "غرفة نوم"), ("living", "صالة"), ("corridor", "ممر السائق"), ("majlis", "مجلس الحارس")):
            self.assertIn("side", held(side(block(), role=role, name=name)), role + " " + name)
        shut = side(block(), doors=[door("S", 1, .9)])
        self.assertEqual(held(shut), ["side", "side_wc"], "with no door of its own the guard's room is cut off")
        cut = block(); cut["floors"]["g"]["rooms"][0]["doors"] = [door("N", 2, 1.4)]; cut["floors"]["g"]["rooms"][1]["doors"] = []
        self.assertEqual(held(cut), ["stair"], "a shop's or a guard's door never stands for the way to the stair")
        print("PASS: bedrooms, corridors and the stair still need the way from the entrance")

    def test_only_on_the_ground_floor(self):
        upstairs = block()
        upstairs["floors"]["f"]["rooms"].append({"id": "g2", "name": "غرفة الحارس", "role": "bedroom", "rect": [10, 4, 3, 4],
                                                 "doors": [door("E", 2)], "windows": []})
        self.assertIn("g2", [i["room_ref"][1] for i in A.issues(upstairs)])
        print("PASS: an upper storey has no street")

    def test_one_dwelling(self):
        home = {"levels": [{"index": 0, "template": "g"}], "floors": {"g": {"rooms": [
            dict(block()["floors"]["g"]["rooms"][0], role="entrance", unit_id="v"),
            dict(block()["floors"]["g"]["rooms"][2], unit_id="v"), dict(block()["floors"]["g"]["rooms"][3], unit_id="v")]}}}
        one = dict(every=True, dwelling=A.SINGLE_DWELLING)
        rooms = home["floors"]["g"]["rooms"]
        rooms[1].update(role="driver_room", name="غرفة السائق")
        self.assertEqual(held(home, **one), [], "a villa's driver is entered from the yard")
        rooms[1].update(role="storage", name="مخزن")
        self.assertIn("side", held(home, **one), "a villa's large store still needs a way from the house")
        rooms[1].update(role="women_entrance", name="مدخل النساء")
        self.assertIn("side", held(home, **one), "a women's entrance still needs a way into the house")
        rooms[0]["doors"] = []
        self.assertIn("lobby", held(home, **one), "and does not stand for the street door the main entrance lacks")
        print("PASS: in a villa only the staff's rooms are entered from the yard")


if __name__ == "__main__":
    unittest.main()
