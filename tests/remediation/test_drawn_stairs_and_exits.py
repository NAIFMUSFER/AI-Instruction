"""Architect's audit 2026-12-23: stairs, escape doors and door symbols as ACS draws them.

- A room stair that states no flight width: flight, floor landing and half landing as
  equal and as wide as the room allows, so the review never reports ACS's own drawing.
- The stair several flats share is authored with 1.20 m flights and landings where its
  room holds them, and an authored stair is measured by the review as a drawn one is.
- A stair no other storey continues is measured too, and told without holding the plan.
- An emergency exit to the outside opens outward (plan, 3D, the designer's sheets).
- Roller and sliding doors have their own symbols; two doors of a room do not cross.
- An industrial building's apron and yard are paving; listed stalls count as bays.

Synthetic plans only. No provider call, no network.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import acs_drafting_standards as STD  # noqa: E402
import acs_life_safety as L  # noqa: E402
import acs_plan_drafting as D  # noqa: E402
import acs_report_facts as R  # noqa: E402
import acs_site_features as SITE  # noqa: E402
import acs_stairs as S  # noqa: E402
import acs_storey_geometry as SG  # noqa: E402

NAMES = ("الدور الأرضي", "الدور الأول", "الدور الثاني")


def door(edge, offset, width=1.0, did="d", **more):
    return dict({"id": did, "edge": edge, "offset": offset, "width": width, "height": 2.1}, **more)


def room(rid, role, rect, doors=(), **more):
    return dict({"id": rid, "name": rid, "role": role, "rect": list(rect), "walls": ["N", "S", "E", "W"],
                 "doors": list(doors), "windows": []}, **more)


def building(rooms, kind="villa", storeys=1, site=None, rise=3.2):
    return {"meta": {"type": kind}, "wall_t": 0.2, "wall_h": 3.0, "floor_height": rise,
            "site": site or {"w": 60, "d": 60},
            "levels": [{"id": "L%d" % i, "index": i, "name": NAMES[i], "template": "f%d" % i} for i in range(storeys)],
            "floors": {"f%d" % i: {"rooms": copy.deepcopy(list(rooms))} for i in range(storeys)}}


def stair_plan(rect, kind="villa", storeys=2, stair=None, rise=3.2):
    """A stair room whose door opens on its floor landing's end, and a living room."""
    x, z, w, d = rect
    own = door("W", d / 2, 1.0) if w >= d else door("N", w / 2, 1.0)
    rooms = [room("stair", "stairs", rect, [own], core_id="core", **({"stair": stair} if stair else {})),
             room("living", "living", [x + w, z, 5, d], [door("S", 1.0)])]
    return building(rooms, kind, storeys, rise=rise)


def drawn(model):
    return D.drawn_room_stairs(model)[0][2]


def codes(items):
    return [i["code"] for i in items]


class TheStairAcsDraws(unittest.TestCase):
    def test_the_landings_are_as_wide_as_the_flights(self):
        # The stair rooms of the audit's plans, whose flights were 1.35-2.20 m over a
        # floor landing of 0.85-1.24 m: (room, storey height, the smallest part now).
        for rect, rise, least in (([15.3, 9.5, 3.2, 5.2], 3.4, 1.15), ([4.0, 4.0, 3.0, 5.0], 3.2, 1.05),
                                  ([4.0, 4.0, 6.0, 4.6], 3.2, 1.55)):
            item = drawn(stair_plan(rect, rise=rise))
            parts = (item["flight_width_m"], item["frame"]["a0"], item["frame"]["mid"])
            self.assertGreaterEqual(min(parts), least, (rect, parts))
            self.assertGreaterEqual(min(parts[1:]), parts[0] - 0.0015, (rect, parts))
            self.assertEqual(L.stair_review(stair_plan(rect, rise=rise)), ([], []), rect)

    def test_every_room_size_keeps_the_rule_and_the_reports_twin(self):
        code = STD.STAIR["dwelling"]["width_min_m"]["value"]
        for kind in ("villa", "apartments"):
            for tenth in range(20, 41, 3):
                for length in range(36, 73, 4):
                    model = stair_plan([4.0, 4.0, tenth / 10, length / 10], kind)
                    item = drawn(model)
                    flight, a0, mid = item["flight_width_m"], item["frame"]["a0"], item["frame"]["mid"]
                    widest = (item["frame"]["span"] - 0.1) / 2
                    self.assertGreaterEqual(flight, min(code, widest) - 0.0015, "never under the code width")
                    if flight > code + 0.0015:
                        self.assertGreaterEqual(min(a0, mid), flight - 0.0015, (kind, tenth, length))
                    self.assertEqual({(f["risers"], f["tread_m"]) for f in R.stair_figures(model)},
                                     {(item["risers_total"], item["tread_m"])}, "the report states the drawn stair")

    def test_the_steps_keep_the_rooms_door_on_the_floor_landing(self):
        # Independent review 2026-12-23: the most comfortable steps put this villa's door on
        # the treads, where steeper legal steps, as wide, keep it on the floor landing.
        def held(offset, width, rect, rise, kind="villa"):
            own = door("E", offset, width)
            rooms = [room("stair", "stairs", rect, [own], core_id="core"),
                     room("living", "living", [rect[0] + rect[2], rect[1], 5, rect[3]], [door("S", 1.0)])]
            model = building(rooms, kind, 2, rise=rise)
            return model, codes(L.stair_review(model)[0])

        model, found = held(0.8, 0.9, [2, 2, 3.2, 5.2], 3.6)
        self.assertEqual(found, [])
        item = drawn(model)
        self.assertGreaterEqual(item["flight_width_m"], 1.0 - 0.0015, "the comfortable width is kept")
        self.assertGreaterEqual(item["frame"]["a0"], 0.8 + 0.45 - 0.1 - L.DOOR_OVERLAP_M - 0.0015)
        # A door further along would take the width below the comfortable one: it is moved, not the stair.
        model, found = held(1.9, 0.9, [2, 2, 3.2, 5.2], 3.6)
        self.assertEqual(found, ["STAIR_DOOR_ON_FLIGHT"])
        # A version the owner approved is told of it, never failed for it.
        import acs_residential_access as RA
        with RA.approved_context(True):
            blocking, notes = L.stair_review(model)
        self.assertEqual((codes(blocking), codes(notes)), ([], ["STAIR_DOOR_ON_FLIGHT"]))

    def test_the_report_states_the_same_steps_for_every_door(self):
        for edge in "NESW":
            for rect in ([4.0, 4.0, 3.2, 5.2], [4.0, 4.0, 5.2, 3.2]):
                for tenth in range(6, 27, 2):
                    for kind in ("villa", "apartments"):
                        model = building([room("stair", "stairs", rect, [door(edge, tenth / 10, 0.9)], core_id="core")],
                                         kind, 2, rise=3.6)
                        item = drawn(model)
                        self.assertEqual({(f["risers"], f["tread_m"]) for f in R.stair_figures(model)},
                                         {(item["risers_total"], item["tread_m"])}, (edge, rect, tenth, kind))

    def test_a_stated_flight_width_is_never_changed(self):
        model = stair_plan([15.3, 9.5, 3.2, 5.2], stair={"flight_w": 1.4}, rise=3.4)
        self.assertEqual(drawn(model)["flight_width_m"], 1.4)
        self.assertIn("STAIR_MAIN_WIDTH", codes(L.stair_review(model)[1]), "the review tells its shorter landing")


def flats(core, unit=None):
    """Two storeys of two flats around one core stair, which ACS authors itself."""
    x, z, w, d = core
    stair = room("stair", "stairs", core, [door("N", w / 2, 1.0)], core_id="core")
    if unit:
        stair["unit_id"] = unit
    rooms = [stair, room("west", "living", [x - 5, z, 5, d], [door("S", 1.0)], unit_id="a"),
             room("east", "living", [x + w, z, 5, d], [door("S", 1.0)], unit_id="b")]
    return building(rooms, "residential", 2)


class TheSharedStair(unittest.TestCase):
    def authored(self, model):
        out, report, reason = S.with_default_stairs(model)
        self.assertIsNone(reason, report)
        return out

    def widths(self, model):
        s = S.stair_connections(self.authored(model))[0]["object"]["stair"]
        return s["flight_width_m"], s["entry_landing_m"], s["mid_landing_m"]

    def test_flights_and_landings_are_1_20_m_where_the_core_holds_them(self):
        self.assertEqual(self.widths(flats([6, 4, 3.0, 5.4])), (1.2, 1.2, 1.2))
        self.assertEqual(self.widths(flats([6, 4, 3.0, 5.4], unit="a")), (1.0, 1.0, 1.0), "a flat's own stair")
        self.assertEqual(self.widths(flats([6, 4, 2.4, 5.4])), (1.0, 1.0, 1.0), "a core too narrow keeps 1.0 m")

    def test_the_review_measures_the_authored_stair_once(self):
        model = self.authored(flats([6, 4, 2.4, 5.4]))
        rows = [(level["index"], r["id"]) for level, r, item, _ in D.drawn_room_stairs(model) if item]
        self.assertEqual(sorted(rows), [(0, "stair"), (1, "stair")], "one stair a storey, none twice")
        blocking, notes = L.stair_review(model)
        self.assertEqual(blocking, [])
        self.assertEqual(codes(notes), ["STAIR_MAIN_WIDTH"])
        self.assertIn("عرض القلبة 1.00 م", notes[0]["message"])
        self.assertEqual(L.stair_review(self.authored(flats([6, 4, 3.0, 5.4]))), ([], []), "1.20 m has nothing to say")


class TheStairToAnUndrawnRoof(unittest.TestCase):
    def test_a_missing_floor_landing_is_told_and_never_blocks(self):
        model = stair_plan([4.0, 4.0, 2.95, 3.65], storeys=1, rise=3.6)
        blocking, notes = L.stair_review(model)
        self.assertEqual(blocking, [])
        [note] = [n for n in notes if n["code"] == "STAIR_ROOM_SHORT"]
        self.assertEqual(note["severity"], "advisory")
        self.assertTrue(note["message"].startswith("تنبيه درج: "))
        self.assertIn("بسطة الدور عند أول الدرج", note["message"])
        joined = L.stair_review(stair_plan([4.0, 4.0, 2.95, 3.65], storeys=2, rise=3.6))[0]
        self.assertEqual(codes(joined), ["STAIR_ROOM_SHORT"], "the same stair between two storeys still blocks")


def level(model):
    return D.level_drafting(model, 0, [], [])


def across(d, leaf):
    """How far a leaf's open end stands from the wall line, signed (+ is south or east)."""
    k = 1 if d["axis"] == "x" else 0
    return leaf["open"][k] - d["fixed"]


def gltf_nodes(model):
    import acs_compiler
    with tempfile.TemporaryDirectory(prefix="acs-exits-") as folder:
        path = Path(folder) / "m.gltf"
        acs_compiler.compile_building(copy.deepcopy(model), str(path))
        return json.loads(path.read_text(encoding="utf-8"))["nodes"]


class TheEmergencyExit(unittest.TestCase):
    EDGES = {"N": (3.0, -1), "S": (3.0, 1), "W": (2.0, -1), "E": (2.0, 1)}

    def hall(self, exits):
        return building([room("hall", "warehouse", [10, 10, 12, 8], exits)], "warehouse")

    def test_it_opens_outward_on_every_side_single_or_double(self):
        for edge, (offset, out) in self.EDGES.items():
            for width in (1.0, 1.8):
                [d] = level(self.hall([door(edge, offset, width, "x", kind="exit")]))["doors"]
                self.assertEqual(len(d["leaves"]), 2 if width > 1.5 else 1)
                for leaf in d["leaves"]:
                    self.assertGreater(across(d, leaf) * out, 0.5, (edge, width))
                self.assertEqual((d["outward"], d["exit_label"]), (out, D.EXIT_LABEL))

    def test_only_an_exit_to_the_outside_turns(self):
        [plain] = level(self.hall([door("N", 3.0)]))["doors"]
        self.assertGreater(across(plain, plain["leaves"][0]), 0.5, "an ordinary outside door opens in, as before")
        two = building([room("hall", "warehouse", [10, 10, 12, 8], [door("S", 3.0, name="مخرج طوارئ داخلي")]),
                        room("office", "office", [10, 18, 12, 4], [door("S", 1.0, did="o")])], "warehouse")
        inner = next(d for d in level(two)["doors"] if d["fixed"] == 18.0)
        self.assertNotIn("exit_label", inner)
        self.assertEqual(inner["swing_basis"], "DRAFTING_DEFAULT")

    def test_its_label_stands_outside_and_clear_of_the_leaf(self):
        for edge, (offset, out) in self.EDGES.items():
            model = self.hall([door(edge, offset, 1.2, "x", name="مخرج طوارئ")])
            draft = level(model)
            paper = D.Paper(D.sheet_for(model))
            [text] = [op for op in D.plan_ops(draft, paper)["texts"] if op.get("text") == D.EXIT_LABEL]
            [d] = draft["doors"]
            u, v = text["at"] if d["axis"] == "x" else text["at"][::-1]
            size, half = paper.m(text["size"]), paper.m(D.text_width_mm(D.EXIT_LABEL, text["size"])) / 2
            # Read upward on the west and east walls: the text stands to the left of its baseline.
            self.assertGreater(min((v - d["fixed"]) * out, (v - size - d["fixed"]) * out), 0.1, edge)
            self.assertTrue(u - half >= d["b"] or u + half <= d["a"], "beside the opening, off the leaf's swing")

    def test_the_3d_and_the_designers_sheets_open_it_the_same_way(self):
        model = self.hall([door("N", 3.0, 1.2, "x", kind="exit"), door("S", 3.0, 1.2, "y")])
        told = {n["name"]: (n.get("extras") or {}).get("acs_door") for n in gltf_nodes(model)
                if n["name"].startswith("DOOR|")}
        self.assertEqual(sorted(str(v.get("opens")) for v in told.values()), ["None", "outward"])
        import acs_designer_draw as K
        design = K.Design(copy.deepcopy(model))
        exits = {o["edge"]: K.door_into(o) for o in design.floor(design.levels[0]).openings}
        self.assertEqual(exits, {"N": -1.0, "S": -1.0}, "the exit out of the north wall, the other door in")


class TheDoorSymbols(unittest.TestCase):
    def ops(self, d):
        return D._leafless_ops(d)

    def test_a_roller_door_is_a_dashed_line_across_its_opening(self):
        model = building([room("hall", "warehouse", [10, 10, 12, 8], [door("N", 5.0, 5.0, kind="roller")])], "factory")
        [d] = level(model)["doors"]
        self.assertEqual((d["kind"], d["leaves"], d["swing_room"]), ("roller", [], None))
        [line] = self.ops(d)
        self.assertEqual((line["layer"], line["a"], line["b"]), ("A-FLOR-OVHD", [12.5, 10.0], [17.5, 10.0]))

    def test_a_sliding_door_is_two_overlapping_panels(self):
        model = building([room("a", "living", [2, 2, 5, 4], [door("S", 2.5, 2.0, name="باب منزلق للحديقة")])])
        [d] = level(model)["doors"]
        self.assertEqual((d["kind"], d["leaves"]), ("sliding", []))
        ops = self.ops(d)
        self.assertEqual({op["layer"] for op in ops}, {"A-DOOR"})
        xs = [sorted(p[0] for op in ops[i:i + 4] for p in (op["a"], op["b"])) for i in (0, 4)]
        self.assertEqual((xs[0][0], xs[1][-1]), (3.5, 5.5), "the panels fill the opening")
        self.assertGreater(xs[0][-1], xs[1][0], "and overlap in the middle")

    def test_the_words_that_name_a_leaf_and_the_ones_that_do_not(self):
        for record, style in (({"kind": "roller"}, "roller"), ({"type": "sectional_dock"}, "roller"),
                              ({"name": "باب رول"}, "roller"), ({"kind": "sliding"}, "sliding"),
                              ({"name": "باب الكراج"}, "single"), ({"name": "باب غرفة البترول"}, "single"),
                              ({"kind": "exit", "name": "مخرج طوارئ"}, "single"), ({"width": 1.4}, "double"), ({}, "single")):
            self.assertEqual(SG.leaf_style(record), style, record)

    def test_two_doors_of_a_pantry_do_not_cross(self):
        # A 1.9 m deep pantry with a 0.9 m door to the dining room and one to the kitchen,
        # facing each other: both opened into it and met in the middle.
        model = building([room("dining", "dining", [2, 2, 5, 4]),
                          room("pantry", "pantry", [2, 6, 3, 1.8], [door("N", 2.0, 0.9, "p1"), door("S", 2.0, 0.9, "p2")]),
                          room("kitchen", "kitchen", [2, 7.8, 5, 4])])
        doors = level(model)["doors"]
        self.assertEqual(len(doors), 2)
        self.assertFalse(SG._sweeps_meet(*(SG._sweep(d["leaves"][0]) for d in doors)))
        self.assertTrue(all(d["swing_room"] in d["rooms"] for d in doors))


class TheIndustrialYard(unittest.TestCase):
    SITE = {"w": 60, "d": 60, "features": [
        {"id": "f_apron", "name": "ساحة أمام باب التحميل", "role": "apron", "rect": [20, 0, 7, 6]},
        {"id": "f_rear", "name": "ساحة خلفية للتوسعة", "role": "yard", "rect": [3, 44, 34, 12]},
        {"id": "f_lawn", "name": "حديقة", "kind": "garden", "rect": [40, 44, 10, 10]},
        {"id": "f_cars", "name": "مواقف الموظفين", "role": "parking", "rect": [30, 0, 7.5, 5],
         "stalls": [[30, 0, 2.5, 5], [32.5, 0, 2.5, 5], {"rect": [35, 0, 2.5, 5]}, "بلا مقاس"]}]}

    def kinds(self, model):
        return {f["id"]: f["kind"] for f in SITE.survey(model["site"], industrial=SITE.is_industrial(model))[0]}

    def test_the_working_yard_is_paved_and_a_villas_is_as_before(self):
        rooms = [room("hall", "warehouse", [10, 10, 12, 8], [door("N", 3.0)])]
        plant = building(rooms, "factory", site=copy.deepcopy(self.SITE))
        self.assertEqual(self.kinds(plant), {"f_apron": "paving", "f_rear": "paving", "f_lawn": "green", "f_cars": "paving"})
        home = building(rooms, "villa", site=copy.deepcopy(self.SITE))
        self.assertEqual((self.kinds(home)["f_apron"], self.kinds(home)["f_rear"]), ("paving", "green"))
        self.assertEqual([f["kind"] for f in SITE.site_features(
            {"features": [{"name": "ساحة مناورة", "rect": [0, 0, 9, 9]}]}, industrial=True)], ["paving"], "by its name")
        drawn_kinds = {f["id"]: f["kind"] for f in level(plant)["site"]["features"]}
        self.assertEqual(drawn_kinds["f_rear"], "paving", "the sheets")
        yard = next(n for n in gltf_nodes(plant) if "f_rear" in n["name"])
        self.assertIn("paving", yard["name"], "the 3D")

    def test_listed_stalls_are_counted(self):
        cars = next(f for f in SITE.survey(self.SITE)[0] if f["id"] == "f_cars")
        self.assertEqual((cars.get("parking"), cars.get("bays")), (True, 3), "the stalls with a size, not the note")


if __name__ == "__main__":
    unittest.main(verbosity=2)
