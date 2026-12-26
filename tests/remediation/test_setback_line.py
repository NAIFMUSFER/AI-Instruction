"""A stated setback is kept to the wall's outer face, by a free repair before the plan is saved.

25 Dec 2026, a hotel designed in one request: 6 m in front and 3 m around were asked for, the
rooms' edges stood on those lines, and half the wall stood over them (5.9 m and 2.9 m). Three
findings stopped approval on a sound plan.
"""
import copy
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import acs_agent_designer as AD  # noqa: E402
import acs_brief_check as BC  # noqa: E402
import acs_self_heal as SH  # noqa: E402
import acs_setback_line as L  # noqa: E402

BRIEF = "مبنى مكاتب من دورين على أرض 20 × 24 م شارعها شمالي، ارتداد أمامي 6 م وجانبي 3 م وخلفي 3 م"


def offices(x0=3.0, z0=6.0, x1=17.0, z1=21.0, wall=0.2):
    """Two storeys on the lines x0..x1, z0..z1: two rooms either side of a hall."""
    mid = 8.0

    def storey(prefix):
        return {"rooms": [
            {"id": prefix + "a", "name": "مكتب", "role": "office", "rect": [x0, z0, mid - x0, z1 - z0],
             "doors": [{"id": "d1", "edge": "E", "offset": 5.0, "width": 0.9, "height": 2.1}],
             "windows": [{"id": "w1", "edge": "N", "offset": 2.0, "width": 1.2, "height": 1.2, "sill": 0.9}],
             "points": [{"id": "p1", "type": "light", "x": 2.0, "z": 4.0}]},
            {"id": prefix + "h", "name": "صالة", "role": "hall", "rect": [mid, z0, x1 - mid, z1 - z0],
             "doors": [{"id": "d1", "edge": "W", "offset": 5.0, "width": 0.9, "height": 2.1},
                       {"id": "m", "edge": "N", "offset": 4.0, "width": 1.6, "height": 2.2, "main": True}],
             "windows": []}]}
    return {"floor_height": 3.6, "wall_h": 3.4, "wall_t": wall, "meta": {"type": "office", "name": "مكاتب"},
            "site": {"w": 20, "d": 24, "streets": ["N"]},
            "levels": [{"id": "L0", "index": 0, "name": "الدور الأرضي", "template": "g"},
                       {"id": "L1", "index": 1, "name": "الدور الأول", "template": "t"}],
            "floors": {"g": storey("g"), "t": storey("t")}}


def at(room, opening):
    """An opening's place on the plan."""
    x, z, _, _ = room["rect"]
    return round((x if opening["edge"] in "NS" else z) + opening["offset"], 3)


class SetbackLine(unittest.TestCase):

    def setUp(self):
        self.rows = BC.extract(BRIEF)
        self.assertEqual(len([r for r in self.rows if r["metric"] == "stated_setback_m"]), 3)

    def short(self, model, rows=None):
        found = BC.check(model, BC.current_rows(self.rows if rows is None else rows, BRIEF), BRIEF)[0]
        return [f for f in found if "الارتداد" in str(f.get("message"))]

    def test_the_wall_moves_in_on_every_storey_and_nothing_else_moves(self):
        before = offices()
        kept = copy.deepcopy(before)
        self.assertEqual(len(self.short(before)), 3)
        after, notes = L.pull_in(before, self.rows, BRIEF, disclose=False)
        self.assertEqual(before, kept, "the model given is never changed")
        self.assertEqual(len(notes), 4)
        self.assertEqual(self.short(after), [])
        for template in ("g", "t"):
            old, new = before["floors"][template]["rooms"], after["floors"][template]["rooms"]
            self.assertEqual([r["rect"] for r in new], [[3.1, 6.1, 4.9, 14.8], [8.0, 6.1, 8.9, 14.8]])
            for a, b in zip(old, new):
                for kind in ("doors", "windows"):
                    self.assertEqual([at(a, o) for o in a[kind]], [at(b, o) for o in b[kind]])
            a, b = old[0]["points"][0], new[0]["points"][0]
            self.assertEqual((3 + a["x"], 6 + a["z"]), (round(3.1 + b["x"], 6), round(6.1 + b["z"], 6)))

    def test_the_same_repair_on_every_path_with_one_row(self):
        after, _, rows, _ = SH.heal(offices(), self.rows, BRIEF)
        rows = [r for r in rows if r["step"] == "setback"]
        self.assertEqual(self.short(after), [])
        self.assertEqual([r["status"] for r in rows], ["applied"])
        self.assertIn("أُدخل الجدار الخارجي الشمالي 10 سم", rows[0]["text"])
        shown = SH.view_rows(SH.stamp(after, rows))[-1]
        self.assertEqual((shown["state"], shown["room"], shown["before"]), ("صُحّح", "المبنى", ""))

    def test_the_owners_own_drawing_waits_for_his_yes(self):
        model = offices()
        after, _, rows, _ = SH.heal(model, self.rows, BRIEF, hold=True)
        self.assertEqual(after["floors"], model["floors"])
        row = next(r for r in rows if r["step"] == "setback")
        self.assertEqual(row["status"], "proposed")
        self.assertIn("يُدخل الجدار", row["text"])
        self.assertEqual(self.short(SH.apply_patch(model, row["patch"])), [])

    def test_a_room_he_sized_is_asked_about_first(self):
        brief = BRIEF + "، ومكتب 4.8 × 14.8 م"
        rows = BC.extract(brief)
        after, _, made, _ = SH.heal(offices(), rows, brief)
        sized = SH._stated_rooms(offices(), rows, brief)
        self.assertTrue(sized)
        row = next(r for r in made if r["step"] == "setback")
        self.assertEqual(row["status"], "proposed")
        self.assertEqual(after["floors"]["g"]["rooms"][0]["rect"], [3.0, 6.0, 5.0, 15.0])

    def test_what_it_leaves_alone(self):
        for model in (offices(3.1, 6.1, 16.9, 20.9), offices(2.0, 5.0, 18.0, 22.0)):
            same, notes = L.pull_in(model, self.rows, BRIEF)      # kept already; short by a metre
            self.assertIs(same, model)
            self.assertEqual(notes, [])
        model = offices()
        self.assertIs(L.pull_in(model, [], "مبنى مكاتب من دورين")[0], model, "no setback stated")
        locked, notes = L.pull_in(offices(), self.rows, BRIEF, locked=[("t", "ta")])
        self.assertEqual([r["rect"][0] for r in locked["floors"]["t"]["rooms"]], [3.0, 8.0])
        self.assertEqual(locked["floors"]["t"]["rooms"][1]["rect"][2], 8.9, "the east side has no locked room")
        racks = offices()
        racks["floors"]["g"]["rooms"][0]["racks"] = {"count": 4}
        self.assertEqual(L.pull_in(racks, self.rows, BRIEF)[0]["floors"]["g"]["rooms"][0]["rect"][0], 3.0)

    def test_a_door_that_would_leave_its_wall_stops_that_side(self):
        model = offices()
        model["floors"]["g"]["rooms"][0]["windows"][0].update(offset=0.62)      # 2 cm from the corner
        after, notes = L.pull_in(model, self.rows, BRIEF)
        self.assertEqual(after["floors"]["g"]["rooms"][0]["rect"][0], 3.0)
        self.assertEqual(after["floors"]["t"]["rooms"][0]["rect"][0], 3.0, "never one storey without the other")
        self.assertEqual(len(notes), 3)

    def test_a_desk_against_the_outer_wall_goes_in_with_it(self):
        """It stayed on its place on the plan, and the wall that moved in stood on it."""
        model = offices()
        for template in ("g", "t"):
            model["floors"][template]["rooms"][0]["furniture"] = [
                {"kind": "desk", "x": 0.4, "z": 7.0, "w": 0.6, "d": 1.4}, {"kind": "chair", "x": 1.2, "z": 7.0, "w": 0.5, "d": 0.5}]
        after, _ = L.pull_in(model, self.rows, BRIEF)
        for template in ("g", "t"):
            desk, chair = after["floors"][template]["rooms"][0]["furniture"]
            self.assertAlmostEqual(desk["x"] - 0.3, 0.1, places=6, msg="against the wall's face, as it was")
            self.assertAlmostEqual(chair["x"], 1.1, places=6, msg="its place on the plan")

    def test_the_design_is_told_where_a_setback_ends(self):
        words = " ".join(AD.system_prompt(True).split())
        self.assertIn("a setback ends at the wall's outer face", words)
        self.assertIn("3.10 for a 3 m setback, 0.20 m walls", words)


if __name__ == "__main__":
    unittest.main()
