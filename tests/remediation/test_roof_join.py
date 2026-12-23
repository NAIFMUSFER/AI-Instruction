"""Launch round 4 (L3-16): roofs a few centimetres apart are one roof storey.

«إطلاق2-مستودع» listed three roof storeys: its cold room's deck on its 7.0 m walls at
+7.15 m, the office roof at +7.20 m (its storey height above the first floor) and the
hall's at +10.65 m. The first two are one roof surface with a 5 cm step, and the customer
saw them as two storeys. Roof heights less than ROOF_JOIN_M (0.3 m) apart are now one roof
level, at the highest of them; heights further apart stay separate roof levels. The page's
twin (public/app/core/roof.mjs) builds the same roofs.
"""
import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import acs_roof  # noqa: E402

FIXTURE = ROOT / "tests" / "remediation" / "fixtures" / "launch_round1" / "warehouse_v1.json"


def warehouse(cold_wall=7.0):
    """The launch warehouse shaped as «إطلاق2-مستودع»: storeys 3.6 m apart, a two-storey office
    (its roof at +7.20), a cold room on the ground floor with walls of ``cold_wall`` (its deck at
    ``cold_wall`` + 0.15) and the 10.5 m hall (its deck at +10.65). The ground floor's other
    rooms stop below the office floor: those with nothing above them are roofed at +3.55."""
    model = json.loads(FIXTURE.read_text(encoding="utf-8"))
    model.pop("_source", None)
    model["floor_height"], model["wall_h"] = 3.6, 10.5
    for level in model["levels"]:
        level["elevation"] = level["index"] * 3.6
    for template, floor in model["floors"].items():
        for room in floor["rooms"]:
            if room["id"] == "level_0_warehouse_1":
                room["wall_h"] = 10.5
            elif room["id"] == "level_0_pump_1":
                room["wall_h"], room["name"] = cold_wall, "غرفة التبريد"
            else:
                room["wall_h"] = 3.4
    return model


def roofs(model):
    return [l for l in model["levels"] if l.get("kind") == "roof"]


def sources(model, level):
    return {r["roof_provenance"]["source_room_id"] for r in model["floors"][level["template"]]["rooms"]}


class RoofJoin(unittest.TestCase):
    maxDiff = None

    def test_a_cold_room_5_cm_under_the_office_roof_is_on_that_roof(self):
        model, report, why = acs_roof.with_default_roof(warehouse())
        self.assertIsNone(why)
        levels = roofs(model)
        self.assertEqual([(l["index"], l["elevation"]) for l in levels], [(2, 3.55), (3, 7.2), (4, 10.65)],
                         "the low rooms' roof, the office's with the cold room's, and the hall's")
        low, main, hall = levels
        self.assertNotIn("level_0_pump_1", sources(model, low))
        self.assertEqual(main["template"], "roof")
        self.assertIn("level_0_pump_1", sources(model, main), "the cold room is roofed with the office")
        self.assertTrue({"level_1_office_1", "level_1_meeting_1"} <= sources(model, main))
        self.assertEqual(sources(model, hall), {"level_0_warehouse_1"})
        self.assertEqual(report["elevation_m"], 7.2)
        self.assertEqual([(r["level_index"], r["elevation_m"]) for r in report["lower_roofs"]], [(2, 3.55), (4, 10.65)])
        print("PASS L3-16: the cold room's +7.15 deck and the office's +7.20 roof are one roof storey (+7.20); the hall keeps its own")

    def test_roofs_further_apart_stay_separate(self):
        # 6.7 m walls: a deck at +6.85, 0.35 m under the office roof, is a roof storey of its own.
        model, report, _ = acs_roof.with_default_roof(warehouse(cold_wall=6.7))
        self.assertEqual([(l["index"], l["elevation"]) for l in roofs(model)],
                         [(2, 3.55), (3, 6.85), (4, 7.2), (5, 10.65)])
        self.assertEqual(report["level_index"], 4)
        self.assertEqual(sources(model, roofs(model)[1]), {"level_0_pump_1"})
        # 6.9 m walls: +7.05 is 0.15 m under it, one roof storey again.
        model, _, _ = acs_roof.with_default_roof(warehouse(cold_wall=6.9))
        self.assertEqual([l["elevation"] for l in roofs(model)], [3.55, 7.2, 10.65])
        print("PASS L3-16: roofs 0.3 m apart or more stay separate roof storeys; 0.15 m apart they are one")

    def test_a_join_stands_at_the_highest_and_a_stored_version_follows_on_its_next_edit(self):
        # A deck just above the office roof (walls of 7.2 m: +7.35) lifts the joined roof to it,
        # so no wall it covers rises through it.
        model, report, _ = acs_roof.with_default_roof(warehouse(cold_wall=7.2))
        self.assertEqual([l["elevation"] for l in roofs(model)], [3.55, 7.35, 10.65])
        self.assertEqual(report["elevation_m"], 7.35)
        # The stored version as the server built it before (three roof storeys) gets the joined
        # roof on its next edit (carry_auto_roof rebuilds the automatic roofs).
        stored = copy.deepcopy(acs_roof.with_default_roof(warehouse())[0])
        before = [l for l in stored["levels"] if l.get("kind") != "roof"]
        stored["floors"] = {k: v for k, v in stored["floors"].items() if not k.startswith("roof")}
        three = [{"index": 2, "template": "roof_2", "kind": "roof", "auto": True, "name": "السطح", "elevation": 7.15},
                 {"index": 3, "template": "roof", "kind": "roof", "auto": True, "name": "السطح", "elevation": 7.2},
                 {"index": 4, "template": "roof_3", "kind": "roof", "auto": True, "name": "السطح", "elevation": 10.65}]
        for level in three:
            stored["floors"][level["template"]] = {"rooms": []}
        stored["levels"] = before + three
        carried = acs_roof.carry_auto_roof(stored, copy.deepcopy(stored))
        self.assertEqual([(l["index"], l["elevation"]) for l in roofs(carried)], [(2, 3.55), (3, 7.2), (4, 10.65)])
        print("PASS L3-16: a join stands at its highest roof, and a stored version is roofed so after its next edit")

    def test_the_js_twin_joins_them_the_same(self):
        from test_guest_roof_parity import node
        same = lambda value: json.loads(json.dumps(value, ensure_ascii=False), parse_int=float)
        cases = [{"id": "w%g" % wall, "op": "default", "args": [warehouse(cold_wall=wall)]} for wall in (7.0, 6.7, 7.2)]
        for case, js in zip(cases, node({"cases": cases})):
            self.assertEqual(js["outcome"], "return", js)
            py = acs_roof.with_default_roof(case["args"][0])
            self.assertEqual(same(js["value"][0]), same(py[0]), case["id"])
            self.assertEqual(same(js["value"][1]), same(py[1]), case["id"])
        print("PASS L3-16: the page's roof twin joins and separates the roofs exactly as the server does")


def villa():
    """Two storeys 3.6 m apart over a basement. On the ground floor beside the house: a guest
    wing and a driver's room of one storey, a terrace, a pool and a parking bay; the basement
    runs out under the yard."""
    room = lambda rid, role, rect, **more: {"id": rid, "name": rid, "role": role, "rect": rect, **more}
    return {"meta": {"type": "villa"}, "site": {"w": 40, "d": 30}, "wall_h": 3.3, "floor_height": 3.6,
            "levels": [{"index": -1, "template": "b", "elevation": -3.6}, {"index": 0, "template": "g", "elevation": 0},
                       {"index": 1, "template": "f", "elevation": 3.6}],
            "floors": {"b": {"rooms": [room("cinema", "cinema", [10, 5, 10, 8]), room("store", "storage", [2, 5, 8, 8])]},
                       "g": {"rooms": [room("hall", "living", [10, 5, 10, 8]), room("wing", "majlis", [20, 5, 6, 5]),
                                       room("driver", "driver_room", [2, 20, 3, 3], wall_h=2.8),
                                       room("terrace", "terrace", [10, 13, 10, 3], walls="none"),
                                       room("pool", "pool", [10, 18, 8, 4], walls="none"),
                                       room("cars", "parking", [28, 5, 5, 6], walls="none")]},
                       "f": {"rooms": [room("bed", "bedroom", [10, 5, 10, 8])]}}}


class LowRoofs(unittest.TestCase):
    """23 December 2026: the food-store example showed its guard house, prayer room and pump
    room open to the sky: a room of the ground floor whose walls end under the next storey's
    floor had no roof, in the 3D, the IFC and the drawings."""

    def test_every_uncovered_indoor_room_is_roofed(self):
        model = acs_roof.with_default_roof(warehouse())[0]
        storeys = {l["index"]: model["floors"][l["template"]]["rooms"] for l in model["levels"] if l.get("kind") != "roof"}
        roofed = set().union(*(sources(model, level) for level in roofs(model)))
        above = [r["rect"] for r in storeys[1]]
        bare = {r["id"] for r in storeys[0] if not any(acs_roof._overlaps(r["rect"], other) for other in above)}
        self.assertTrue(bare)
        self.assertEqual(bare - roofed, set(), "no room is left open to the sky")

    def test_a_wing_is_roofed_and_open_air_and_basements_are_not(self):
        model, report, _ = acs_roof.with_default_roof(villa())
        got = {round(l["elevation"], 2): sources(model, l) for l in roofs(model)}
        self.assertEqual(got, {2.95: {"driver"}, 3.45: {"wing"}, 7.2: {"bed"}})
        self.assertEqual([l["index"] for l in roofs(model)], [2, 3, 4], "after every storey, lowest first")
        self.assertEqual((report["elevation_m"], report["level_index"]), (7.2, 4))

    def test_a_low_roof_has_no_parapet_against_the_storey_beside_it(self):
        # The wing (20..26, 5..10) stands along the bedroom's east wall (x = 20, first floor, 5..13).
        model = acs_roof.with_default_roof(villa())[0]
        wing, driver = (next(r for level in roofs(model) for r in model["floors"][level["template"]]["rooms"]
                             if r["roof_provenance"]["source_room_id"] == name) for name in ("wing", "driver"))
        self.assertEqual((wing["walls"], wing.get("parapet_spans")), (["N", "S", "E"], None))
        self.assertEqual(driver["walls"], ["N", "S", "W", "E"])
        # A wing longer than the storey beside it: a parapet only on the stretch past it.
        longer = villa()
        longer["floors"]["g"]["rooms"][1]["rect"] = [20, 5, 6, 12]
        model = acs_roof.with_default_roof(longer)[0]
        wing = model["floors"]["roof_3"]["rooms"][0]
        self.assertEqual((wing["walls"], wing["parapet_spans"]), (["N", "S", "E"], [{"edge": "W", "start_m": 8, "end_m": 12}]))

    def test_storeys_and_roofs_each_rise_with_their_index(self):
        import acs_arch
        codes = lambda model: [i["code"] for i in acs_arch.validate_architecture(acs_arch.compile_architecture(model, "bld_0", None, 0))]
        model = acs_roof.with_default_roof(villa())[0]
        self.assertNotIn("LEVEL_ELEVATION_INCONSISTENT", codes(model))
        for change in ({1: -1.0}, {4: 3.0}, {2: 3.5}):   # a storey under the one below; the main roof under the top storey; roofs out of order
            wrong = copy.deepcopy(model)
            for level in wrong["levels"]:
                level["elevation"] = change.get(level["index"], level["elevation"])
            self.assertIn("LEVEL_ELEVATION_INCONSISTENT", codes(wrong), change)

    def test_the_page_roofs_the_same_rooms(self):
        from test_guest_roof_parity import node
        same = lambda value: json.loads(json.dumps(value, ensure_ascii=False), parse_int=float)
        longer = villa()
        longer["floors"]["g"]["rooms"][1]["rect"] = [20, 5, 6, 12]
        cases = [{"id": name, "op": "default", "args": [model]} for name, model in (("villa", villa()), ("longer", longer))]
        for case, js in zip(cases, node({"cases": cases})):
            self.assertEqual(js["outcome"], "return", js)
            self.assertEqual(same(js["value"][0]), same(acs_roof.with_default_roof(case["args"][0])[0]), case["id"])

    def test_the_wing_roof_is_built_in_the_model_file(self):
        import tempfile
        import acs_compiler
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "villa.gltf"
            acs_compiler.compile_building(acs_roof.with_default_roof(villa())[0], str(path))
            names = [n.get("name", "") for n in json.loads(path.read_text(encoding="utf-8"))["nodes"]]
        for level in ("F2", "F3", "F4"):
            self.assertTrue([n for n in names if "|%s|" % level in n], level)


if __name__ == "__main__":
    unittest.main()
