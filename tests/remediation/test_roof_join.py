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
import acs_storey_geometry  # noqa: E402

FIXTURE = ROOT / "tests" / "remediation" / "fixtures" / "launch_round1" / "warehouse_v1.json"


def warehouse(cold_wall=7.0):
    """The launch warehouse shaped as «إطلاق2-مستودع»: storeys 3.6 m apart, a two-storey office
    (its roof at +7.20), a cold room on the ground floor with walls of ``cold_wall`` (its deck at
    ``cold_wall`` + 0.15) and the 10.5 m hall (its deck at +10.65). The ground floor's other
    rooms stop at the office floor's slab: those with nothing above them are roofed at that
    floor, +3.60 (5 cm lower until 25 December 2026)."""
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
        self.assertEqual([(l["index"], l["elevation"]) for l in levels], [(2, 3.6), (3, 7.2), (4, 10.65)],
                         "the low rooms' roof, the office's with the cold room's, and the hall's")
        low, main, hall = levels
        self.assertNotIn("level_0_pump_1", sources(model, low))
        self.assertEqual(main["template"], "roof")
        self.assertIn("level_0_pump_1", sources(model, main), "the cold room is roofed with the office")
        self.assertTrue({"level_1_office_1", "level_1_meeting_1"} <= sources(model, main))
        self.assertEqual(sources(model, hall), {"level_0_warehouse_1"})
        self.assertEqual(report["elevation_m"], 7.2)
        self.assertEqual([(r["level_index"], r["elevation_m"]) for r in report["lower_roofs"]], [(2, 3.6), (4, 10.65)])
        print("PASS L3-16: the cold room's +7.15 deck and the office's +7.20 roof are one roof storey (+7.20); the hall keeps its own")

    def test_roofs_further_apart_stay_separate(self):
        # 6.7 m walls: a deck at +6.85, 0.35 m under the office roof, is a roof storey of its own.
        model, report, _ = acs_roof.with_default_roof(warehouse(cold_wall=6.7))
        self.assertEqual([(l["index"], l["elevation"]) for l in roofs(model)],
                         [(2, 3.6), (3, 6.85), (4, 7.2), (5, 10.65)])
        self.assertEqual(report["level_index"], 4)
        self.assertEqual(sources(model, roofs(model)[1]), {"level_0_pump_1"})
        # 6.9 m walls: +7.05 is 0.15 m under it, one roof storey again.
        model, _, _ = acs_roof.with_default_roof(warehouse(cold_wall=6.9))
        self.assertEqual([l["elevation"] for l in roofs(model)], [3.6, 7.2, 10.65])
        print("PASS L3-16: roofs 0.3 m apart or more stay separate roof storeys; 0.15 m apart they are one")

    def test_a_join_stands_at_the_highest_and_a_stored_version_follows_on_its_next_edit(self):
        # A deck just above the office roof (walls of 7.2 m: +7.35) lifts the joined roof to it,
        # so no wall it covers rises through it.
        model, report, _ = acs_roof.with_default_roof(warehouse(cold_wall=7.2))
        self.assertEqual([l["elevation"] for l in roofs(model)], [3.6, 7.35, 10.65])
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
        self.assertEqual([(l["index"], l["elevation"]) for l in roofs(carried)], [(2, 3.6), (3, 7.2), (4, 10.65)])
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
        self.assertEqual(got, {3.1: {"driver"}, 3.6: {"wing"}, 7.2: {"bed"}})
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
        for change in ({1: -1.0}, {4: 3.0}, {2: 3.65}):   # a storey under the one below; the main roof under the top storey; roofs out of order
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



def stepped(upper, ground=(0, 0, 10, 8)):
    """A two-storey house whose first floor covers only part of the ground floor's hall."""
    return {"meta": {"type": "villa"}, "site": {"w": 20, "d": 20}, "wall_h": 3.0, "floor_height": 3.2,
            "levels": [{"index": 0, "template": "g", "elevation": 0}, {"index": 1, "template": "f", "elevation": 3.2}],
            "floors": {"g": {"rooms": [{"id": "hall", "name": "hall", "role": "living", "rect": list(ground)}]},
                       "f": {"rooms": [{"id": "up%d" % i, "name": "up", "role": "bedroom", "rect": list(r)}
                                       for i, r in enumerate(upper)]}}}


class PartlyCovered(unittest.TestCase):
    """23 December 2026: a room under the corner of an upper one had no roof at all. A saved
    villa showed 100 m2 of its first floor open to the sky, one room for an overlap of 0.08 m2."""

    CASES = {
        "corner": ([(6, 5, 6, 6)], [[0, 0, 10, 5], [0, 5, 6, 3]]),
        "set back in front": ([(0, 0.5, 10, 7.5)], [[0, 0, 10, 0.5]]),
        "a sliver is the wall's": ([(0, 0.1, 10, 7.9)], []),
        "covered whole": ([(0, 0, 5, 8), (5, 0, 5, 8)], []),
        "a hole between two": ([(0, 0, 3, 8), (7, 0, 3, 8)], [[3, 0, 4, 8]]),
        "a sliver beside the upper room": ([(0.1, 0, 5.9, 4)], [[6, 0, 4, 4], [0, 4, 10, 4]]),
        "an L round the upper rooms": ([(0, 0, 5, 8), (5, 2, 3, 6)], [[5, 0, 5, 2], [8, 2, 2, 6]]),
    }

    def deck(self, upper):
        model = acs_roof.with_default_roof(stepped(upper))[0]
        return model, [r for level in roofs(model) if level["elevation"] < 5 for r in model["floors"][level["template"]]["rooms"]]

    def test_the_uncovered_part_is_roofed_and_no_more(self):
        for name, (upper, want) in self.CASES.items():
            _, rows = self.deck(upper)
            self.assertEqual(sorted(r["rect"] for r in rows), sorted(want), name)
            self.assertEqual(len({r["id"] for r in rows}), len(rows), name)
            self.assertTrue(all(r["roof_provenance"]["source_room_id"] == "hall" for r in rows), name)

    def test_its_parapet_stands_on_the_outer_edges_only(self):
        rows = {tuple(r["rect"]): r for r in self.deck(self.CASES["corner"][0])[1]}
        back, side = rows[(0, 0, 10, 5)], rows[(0, 5, 6, 3)]
        self.assertEqual((back["walls"], back.get("parapet_spans")), (["N", "W", "E"], None), "the upper room and the side strip share its south edge")
        self.assertEqual((side["walls"], side.get("parapet_spans")), (["S", "W"], None))

    def test_a_ledge_has_no_parapet_in_front_of_the_windows_above(self):
        ledge, = self.deck(self.CASES["set back in front"][0])[1]
        self.assertEqual((ledge["walls"], ledge.get("parapet_spans")), ("none", None))
        model = self.deck(self.CASES["set back in front"][0])[0]
        self.assertEqual(acs_roof._parapet_of(model), acs_storey_geometry.PARAPET_M, "the next edit keeps the building's parapet")
        again = acs_roof.carry_auto_roof(model, copy.deepcopy(model))
        self.assertEqual(again["floors"], model["floors"])

    def test_a_terrace_partly_under_the_house_stays_open(self):
        model = stepped([(6, 5, 6, 6)])
        model["floors"]["g"]["rooms"][0].update(role="terrace", walls="none")
        self.assertEqual([l["elevation"] for l in roofs(acs_roof.with_default_roof(model)[0])], [6.4])

    def test_an_edit_in_steps_leaves_no_roof_behind(self):
        """A plan saved with one roof gets a second in the first step of an edit; the next step
        starts from the saved plan again and used to leave the second one named by no storey."""
        from test_guest_roof_parity import node
        now = acs_roof.with_default_roof(stepped(self.CASES["corner"][0]))[0]
        low, high = roofs(now)
        saved = copy.deepcopy(now)
        saved["levels"].remove(low)
        del saved["floors"][low["template"]]
        first = acs_roof.carry_auto_roof(saved, copy.deepcopy(saved))
        second = acs_roof.carry_auto_roof(saved, copy.deepcopy(first))
        for model in (first, second):
            self.assertEqual(len(roofs(model)), 2)
            self.assertEqual({l["template"] for l in model["levels"]}, set(model["floors"]))
        same = lambda value: json.loads(json.dumps(value, ensure_ascii=False), parse_int=float)
        js, = node({"cases": [{"id": "twice", "op": "carry", "args": [saved, first]}]})
        self.assertEqual(same(js["value"]), same(second))

    def test_the_page_cuts_the_same_pieces(self):
        from test_guest_roof_parity import node
        same = lambda value: json.loads(json.dumps(value, ensure_ascii=False), parse_int=float)
        cases = [{"id": name, "op": "default", "args": [stepped(upper)]} for name, (upper, _) in self.CASES.items()]
        for case, js in zip(cases, node({"cases": cases})):
            self.assertEqual(js["outcome"], "return", js)
            py = acs_roof.with_default_roof(case["args"][0])
            self.assertEqual((same(js["value"][0]), same(js["value"][1])), (same(py[0]), same(py[1])), case["id"])


def depot(storeys=2):
    """A 10.5 m open-plan hall (walls "none") with a 3.3 m office and a 7 m cold room along it, a
    guard house away from it, a clerk's box on its floor, and with two storeys an office above."""
    room = lambda i, role, rect, h, walls="full", **more: {"id": i, "name": i, "role": role, "rect": rect, "wall_h": h, "walls": walls, **more}
    ground = [room("hall", "storage", [10, 10, 30, 20], 10.5, "none"),
              room("office", "office", [4, 10, 6, 8], 3.3, doors=[{"id": "d", "edge": "E", "offset": 0, "width": 1.0, "height": 2.1}]),
              room("wc", "toilet", [4, 18, 6, 4], 3.3), room("cold", "cold_store", [40, 10, 8, 10], 7.0),
              room("guard", "guard", [0, 0, 3, 3], 3.3), room("box", "office", [20, 15, 4, 4], 3.0)]
    model = {"meta": {"type": "warehouse"}, "site": {"w": 60, "d": 40}, "wall_h": 10.5, "wall_t": .2, "floor_height": 3.6,
             "floors": {"g": {"rooms": ground}}, "levels": [{"index": 0, "template": "g", "elevation": 0.0}]}
    if storeys == 2:
        model["floors"]["u"] = {"rooms": [room("manager", "office", [4, 10, 6, 8], 3.3)]}
        model["levels"].append({"index": 1, "template": "u", "elevation": 3.6})
    return model


def upper(model):
    import acs_plan_drafting as D
    return [(p["edge"], p["fixed"], p["u0"], p["u1"], p["base"], p["top"])
            for p in D.upper_wall_pieces(model, model["levels"][0], model["floors"]["g"]["rooms"])]


class HallAndLowRooms(unittest.TestCase):
    """2026-12-23: in a one-storey warehouse the guard house and the offices stood under the hall's
    roof, 7 m above their walls; and in every warehouse the hall was open above a lower room
    beside it, its racks in sight from the street."""
    maxDiff = None

    def test_one_storey_roofs_low_rooms_at_their_own_height(self):
        model = acs_roof.with_default_roof(depot(1))[0]
        self.assertEqual([(l["index"], l["elevation"], sources(model, l)) for l in roofs(model)],
                         [(1, 3.45, {"office", "wc", "guard"}), (2, 7.15, {"cold"}), (3, 10.65, {"hall", "box"})])

    def test_a_box_within_the_hall_has_the_halls_roof(self):
        model = acs_roof.with_default_roof(depot())[0]
        self.assertFalse([l for l in roofs(model) if "box" in sources(model, l)])

    def test_a_lower_ceiling_and_a_counter_stay_under_the_one_roof(self):
        model = depot(1)
        for room, height in zip(model["floors"]["g"]["rooms"], (3.6, 3.0, 2.4, 3.6, 3.0, 1.1)):
            room["wall_h"] = height
        self.assertEqual([l["elevation"] for l in roofs(acs_roof.with_default_roof(model)[0])], [3.75])

    def test_the_halls_wall_goes_on_above_the_low_rooms(self):
        two, one = (acs_roof.with_default_roof(depot(n))[0] for n in (2, 1))
        # Above the office's upper storey from its roof (+7.20), above the WC from its own (+3.60, the storey).
        self.assertEqual(upper(two), [("E", 40, 10, 20, 7.2, 10.5), ("W", 10, 10, 18, 7.2, 10.5), ("W", 10, 18, 22, 3.6, 10.5)])
        self.assertEqual(upper(one), [("E", 40, 10, 20, 7.15, 10.5), ("W", 10, 10, 22, 3.45, 10.5)])
        # No parapet stands in that wall's place, and none is left out elsewhere.
        cold = next(r for l in roofs(one) for r in one["floors"][l["template"]]["rooms"] if r["roof_provenance"]["source_room_id"] == "cold")
        self.assertEqual(cold["walls"], ["N", "S", "E"])

    def test_no_wall_is_added_where_heights_agree_or_a_wall_is_stated(self):
        same = depot(1)
        for room in same["floors"]["g"]["rooms"]:
            room["wall_h"] = 10.5
        walled = depot(1)
        walled["floors"]["g"]["rooms"][0]["walls"] = "full"
        self.assertEqual((upper(same), upper(walled)), ([], []))

    def test_the_page_builds_the_same_roofs_and_walls(self):
        from test_guest_roof_parity import node
        import subprocess
        same = lambda value: json.loads(json.dumps(value, ensure_ascii=False), parse_int=float)
        script = ("const {upperWalls}=await import(process.argv[1]),{wallHeights}=await import(process.argv[3]);const m=JSON.parse(process.argv[2]);"
                  "const rows=m.levels.map(l=>({level:l,index:l.index,at:l.elevation,rooms:m.floors[l.template].rooms}));"
                  "console.log(JSON.stringify([...upperWalls(m.levels[0],rows,(r,row)=>wallHeights(m,rows,row).get(r))].flatMap(([,runs])=>"
                  "runs.map(p=>[p.edge,p.fixed,p.start,p.end,p.bottom,p.top]))))")
        for n in (1, 2):
            js = node({"cases": [{"id": "depot", "op": "default", "args": [depot(n)]}]})[0]
            model = acs_roof.with_default_roof(depot(n))[0]
            self.assertEqual(same(js["value"][0]), same(model))
            run = subprocess.run(["node", "--input-type=module", "-e", script,
                                  (ROOT / "public/app/core/room-dimensions.mjs").as_uri(), json.dumps(model),
                                  (ROOT / "public/app/core/storey-geometry.mjs").as_uri()],
                                 capture_output=True, text=True, timeout=60)
            self.assertEqual(run.returncode, 0, run.stderr[:600])
            self.assertEqual(same(json.loads(run.stdout)), same(upper(model)))

    def test_the_files_carry_that_wall_and_the_doors_stay_in_the_wall_below(self):
        import tempfile
        import ifcopenshell
        from test_launch_deliverables import exports, gltf_nodes, saved
        model = saved("warehouse_v1")
        ground = model["floors"][model["levels"][0]["template"]]["rooms"]
        ground[0]["walls"] = "none"                 # the hall [6, 6, 60.2, 40.2], 11.8 m; its rooms along x = 66.2
        model = acs_roof.with_default_roof(model)[0]
        with tempfile.TemporaryDirectory() as temp:
            exports(model, temp)
            nodes, _ = gltf_nodes(Path(temp) / "a.gltf")
            ifc = ifcopenshell.open(str(Path(temp) / "a.ifc"))
        high = [v for name, v in nodes.items() if name.startswith("WALL|F0|level_0_warehouse_1|envE")
                and min(z for _, _, z in v) > 15.7 and min(y for _, y, _ in v) > 3 and abs(max(y for _, y, _ in v) - 11.8) < .01]
        # One roof stands at +4.00 along the office block, the other at +8.0 over its upper storey.
        self.assertEqual(sorted({round(min(y for _, y, _ in v), 2) for v in high}), [4.0, 8.0])
        height = lambda wall: max(item.Depth for rep in wall.Representation.Representations
                                  for item in rep.Items if item.is_a("IfcExtrudedAreaSolid"))
        walls = ifc.by_type("IfcWall")
        self.assertEqual(len([w for w in walls if round(height(w), 2) in (3.8, 7.85)
                              and w.ObjectPlacement.RelativePlacement.Location.Coordinates[2] > 3]) > 0, True)
        hosts = [d.FillsVoids[0].RelatingOpeningElement.VoidsElements[0].RelatingBuildingElement
                 for d in ifc.by_type("IfcDoor") if d.FillsVoids]
        self.assertTrue(hosts)
        for wall in hosts:
            self.assertLess(wall.ObjectPlacement.RelativePlacement.Location.Coordinates[2], 3)


if __name__ == "__main__":
    unittest.main()
