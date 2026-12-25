"""Audit of 25 Dec 2026: one list of room words, and the designers told the numbers the review holds.

The designers were asked for rooms called «meeting» and «prayer_hall» while the review's tables
knew «meeting_room» and «prayer_room»: an office was told it had no prayer room beside the one it
had, and the people of its meeting rooms were not counted. And the sizes, exits and people counts
a design is reviewed by never reached the designer who drew it.

Here: a room is read under every word its use goes by (acs_geometry_contract.SAME_ROOM) by the
packs, the store's check, the drawings and the import; the text both design services are sent
(acs_design_rules) names every word a check compares, from the checks' own source, and the
numbers the checks hold, from the checks' own constants.

Synthetic buildings and short synthetic briefs only; no network and no paid call.
Run: ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_design_rules.py
"""
from __future__ import annotations

import ast
import copy
import importlib
import os
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
os.environ.setdefault("ACS_ENV", "test")

import acs_geometry_contract as GC  # noqa: E402
import acs_type_review as TR  # noqa: E402
import acs_typology_common as C  # noqa: E402
import typology_fixtures as F  # noqa: E402
import warehouse_planning as WP  # noqa: E402

PACKS = ("office", "retail", "school", "mosque", "hotel")
OLD = {"meeting_room": "meeting", "prayer_room": "prayer_hall", "guest_room": "hotel_room"}


def pack(name):
    return importlib.import_module("acs_typology_" + name)


def renamed(building, words=OLD):
    """``building`` with its rooms under the words the designers were asked for."""
    building = copy.deepcopy(building)
    for floor in building["floors"].values():
        for room in floor["rooms"]:
            room["role"] = words.get(room["role"], room["role"])
    return building


def codes(found):
    return sorted((f["code"], f["severity"], f.get("room") or "") for half in found for f in half)


class OneListOfRoomWords(unittest.TestCase):
    def test_a_room_is_read_under_every_word_its_use_goes_by(self):
        for word in ("meeting", "meeting_room", "Conference Room", "boardroom"):
            self.assertEqual(GC.read_role(word, {"meeting_room", "office"}), "meeting_room", word)
        self.assertEqual(GC.read_role("prayer_hall", {"prayer_room"}), "prayer_room", "an office's")
        self.assertEqual(GC.read_role("prayer_room", {"prayer_hall", "women_prayer_hall"}), "prayer_hall", "a mosque's")
        self.assertEqual(GC.read_role("hotel_room", {"guest_room", "suite"}), "guest_room")
        self.assertEqual(GC.read_role("archive", {"office"}), "archive", "a word of no group stays itself")
        self.assertIn("musalla", GC.every_word({"prayer_room", "office"}))
        words = [w for group in GC.SAME_ROOM for w in group]
        self.assertEqual(len(words), len(set(words)), "a word names one room")

    def test_the_packs_say_the_same_of_a_building_under_either_word(self):
        for name in ("office", "hotel", "school"):
            with self.subTest(pack=name):
                module, building = pack(name), getattr(F, name)()
                self.assertEqual(codes(module.check(renamed(building), {})), codes(module.check(building, {})))

    def test_an_office_is_not_told_it_lacks_the_prayer_room_it_has(self):
        office = renamed(F.office())
        self.assertTrue([r for f in office["floors"].values() for r in f["rooms"] if r["role"] == "prayer_hall"])
        found = TR.review(office, "مبنى مكاتب")
        self.assertNotIn("OFFICE_NO_PRAYER_ROOM", [f["code"] for f in found["blocking"] + found["advisory"]])
        bare = renamed(F.office(), {"prayer_room": "storage"})
        self.assertIn("OFFICE_NO_PRAYER_ROOM", [f["code"] for f in TR.review(bare, "مبنى مكاتب")["advisory"]])

    def test_its_people_are_counted_under_either_word(self):
        loads = pack("office").LOADS
        for new, old in OLD.items():
            if new not in loads:
                continue
            rooms = [{"id": "a", "role": new, "rect": [0, 0, 10, 8]}]
            other = C.read_roles({"floors": {"f": {"rooms": [dict(rooms[0], role=old)]}}}, set(loads))
            self.assertEqual(C.occupant_load(other["floors"]["f"]["rooms"], loads), C.occupant_load(rooms, loads))
        school = pack("school").LOADS
        for word, like in (("open_office", "office"), ("meeting_room", "waiting_room")):
            a, b = ([{"id": "a", "role": w, "rect": [0, 0, 10, 8]}] for w in (word, like))
            self.assertEqual(C.occupant_load(a, school), C.occupant_load(b, school), word)
            self.assertGreater(C.occupant_load(a, school), 0)

    def test_a_room_read_under_another_word_keeps_its_clear_size(self):
        building = {"meta": {"type": "office"}, "wall_t": 0.2, "wall_h": 3.2,
                    "levels": [{"index": 0, "template": "g"}],
                    "floors": {"g": {"rooms": [{"id": "m", "name": "اجتماعات", "role": "meeting", "rect": [0, 0, 6, 4],
                                                "doors": [], "windows": [], "walls": "full"}]}}}
        with C.measured_clear(building):
            room = C.read_roles(building, {"meeting_room"})["floors"]["g"]["rooms"][0]
            self.assertEqual(room["role"], "meeting_room")
            self.assertLess(C.min_side(room), 4)
        self.assertEqual(building["floors"]["g"]["rooms"][0]["role"], "meeting", "the saved plan keeps its word")

    def test_a_flat_above_the_shops_keeps_its_own_rooms(self):
        """A family's prayer corner is not a public prayer room counted at 0.65 m2 a person."""
        building = {"floors": {"f": {"rooms": [
            {"id": "a", "role": "prayer", "rect": [0, 0, 3, 3], "unit_id": "flat_1"},
            {"id": "b", "role": "prayer", "rect": [3, 0, 3, 3]}]}}}
        known = pack("retail").KNOWN_ROLES
        self.assertEqual([r["role"] for r in C.read_roles(building, known, flats=False)["floors"]["f"]["rooms"]],
                         ["prayer", "prayer_room"])

    def test_what_stops_a_plan_only_by_a_newly_read_word_is_told(self):
        """A one-storey office with one outside door: 200 m2 of offices and a 60 m2 meeting room."""
        def office(word):
            rooms = [("work", "open_office", [0, 0, 20, 8]), ("meet", word, [0, 8, 10, 6]),
                     ("lobby", "lobby", [10, 8, 10, 6])]
            return {"meta": {"type": "office"}, "wall_t": 0.2, "wall_h": 3.2, "site": {"w": 30, "d": 30},
                    "levels": [{"index": 0, "template": "g"}],
                    "floors": {"g": {"rooms": [
                        {"id": i, "name": i, "role": r, "rect": rect, "windows": [],
                         "doors": [{"id": "d", "edge": "S", "offset": 5, "width": 1.0}] if i == "lobby" else []}
                        for i, r, rect in rooms]}}}
        def short(word):
            found = TR.review(office(word), "مبنى مكاتب")
            return [(half, f["message"]) for half in ("blocking", "advisory") for f in found[half]
                    if f["code"] == "EGRESS_EXITS_SHORT"]
        self.assertEqual([half for half, _ in short("meeting_room")], ["blocking"], "read as before: it blocks as before")
        self.assertEqual([half for half, _ in short("meeting")], ["advisory"], "newly counted: told, and still approvable")
        self.assertEqual(short("meeting")[0][1], short("meeting_room")[0][1], "the same people are counted")

    def test_no_other_module_keeps_its_own_list(self):
        """The groups live in acs_geometry_contract: a review, drawing or import module that lists two
        words of one room beside each other keeps a copy that will differ one day."""
        # A home's own rooms are acs_residential_access's; many older lists name a toilet's words.
        allowed = {"acs_geometry_contract.py", "acs_residential_access.py"}
        pairs = [set(g) for g in GC.SAME_ROOM if "toilet" not in g]
        copies = []
        for path in sorted(ROOT.glob("*.py")):
            if path.name in allowed:
                continue
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, (ast.Set, ast.Tuple, ast.List)):
                    words = {e.value for e in node.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)}
                    copies += [(path.name, node.lineno, sorted(words & g)) for g in pairs if len(words & g) > 1]
        self.assertEqual(copies, [], "use acs_geometry_contract.every_word or read_role")


if __name__ == "__main__":
    unittest.main(verbosity=2)
