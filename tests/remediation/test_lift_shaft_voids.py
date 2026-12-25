#!/usr/bin/env python3
"""Final audit 524 (A-1): a lift drawn as a room is a shaft, not a floor.

The ready apartments example drew its lift as a room with role «elevator» and no lift
object, so no vertical core was found and every upper floor plate (in the architecture,
the approved 3D and the IFC file) ran straight across the shaft. A lift room that stands
on a lift room of the same footprint on the storey below now opens that storey's slab;
the roof still covers the shaft, and a lift room with nothing below it stays floored.
"""
from __future__ import annotations

import copy
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import acs_arch as A
import acs_plan_ifc_elements as IE
import acs_storey_geometry as SG
from test_plan_ifc_export import approved_workspace
from tools import acs_plan_ifc_export as X

LIFT = [8.0, 0.0, 2.4, 2.4]
CLEAR = [8.075, 0.075, 2.25, 2.25]      # inside the 0.15 m walls drawn on the room's lines


def model():
    return {
        "meta": {"type": "residential", "name": "lift-shaft"},
        "site": {"w": 20.0, "d": 20.0},
        "floor_height": 3.2, "wall_h": 3.0, "wall_t": 0.15,
        "levels": [{"index": 0, "template": "ground"}, {"index": 1, "template": "first"},
                   {"index": 2, "template": "first2"},
                   {"index": 3, "template": "roof", "kind": "roof", "name": "السطح", "elevation": 9.6}],
        "floors": {
            "ground": {"rooms": [
                {"id": "hall", "role": "living", "rect": [0.0, 0.0, 8.0, 6.0], "doors": [], "windows": []},
                {"id": "lift", "role": "elevator", "rect": list(LIFT), "doors": [], "windows": []},
            ]},
            "first": {"rooms": [
                {"id": "bed", "role": "bedroom", "rect": [0.0, 0.0, 8.0, 6.0], "doors": [], "windows": []},
                {"id": "lift", "role": "elevator", "rect": list(LIFT), "doors": [], "windows": []},
                # A lift room with no lift room under it is not a shaft through this floor.
                {"id": "lift2", "role": "elevator", "rect": [8.0, 3.0, 2.4, 2.4], "doors": [], "windows": []},
            ]},
            "first2": {"rooms": [
                {"id": "bed", "role": "bedroom", "rect": [0.0, 0.0, 8.0, 6.0], "doors": [], "windows": []},
                {"id": "lift", "role": "elevator", "rect": list(LIFT), "doors": [], "windows": []},
            ]},
            "roof": {"rooms": [{"id": "deck", "role": "roof", "rect": [0.0, 0.0, 10.4, 6.0]}]},
        },
    }


def inside(loop, x, z):
    hit = False
    for (ax, az), (bx, bz) in zip(loop, loop[1:] + loop[:1]):
        if (az > z) != (bz > z) and x < ax + (z - az) * (bx - ax) / (bz - az):
            hit = not hit
    return hit


def covers(slab, x, z):
    return any(inside(outer, x, z) and not any(inside(h, x, z) for h in holes)
               for outer, holes in slab["profiles"])


class LiftShaftVoids(unittest.TestCase):
    def test_architecture_opens_each_floor_over_a_stacked_lift_room(self):
        arch = A.compile_architecture(model(), "bld_0")
        lifts = [v for v in arch["voids"] if v["footprint_source"] == "lift_room"]
        self.assertEqual([(v["level_index"], v["rect"]) for v in lifts], [(1, CLEAR), (2, CLEAR)])
        for v in lifts:
            self.assertEqual((v["type"], v["core_type"]), ("FLOOR_OPENING", "ELEVATOR_SHAFT"))
        self.assertFalse([v for v in arch["voids"] if v["level_index"] == 3], "the roof covers the shaft")
        self.assertEqual(arch["issues"], A.compile_architecture(model(), "bld_0")["issues"])

    def test_the_plate_runs_on_under_the_shafts_outside_wall(self):
        """Cut to the wall's centre line, the floor left a slot in the front of a real hotel
        beside each lift, one under every storey (2026-12-23)."""
        import acs_pbr as P
        holes = [v["rect"] for v in A.compile_architecture(model(), "bld_0")["voids"] if v["level_index"] == 1]
        strips = P.slab_strips(0.0, 0.0, 14.8, 6.0, holes)
        middle = LIFT[0] + LIFT[2] / 2

        def floor(x, z):
            return any(sx <= x <= sx + w and sz <= z <= sz + d for sx, sz, w, d in strips)

        self.assertTrue(floor(middle, 0.05), "under the lift's outside wall")
        self.assertFalse(floor(middle, 1.2), "the shaft itself stays open")

    def test_a_lift_object_keeps_its_own_core_and_is_not_opened_twice(self):
        m = model()
        for tmpl in ("ground", "first", "first2"):
            m["floors"][tmpl]["rooms"][1]["objects"] = [{"kind": "elevator", "x": 1.2, "z": 1.2}]
        arch = A.compile_architecture(m, "bld_0")
        self.assertFalse([v for v in arch["voids"] if v["footprint_source"] == "lift_room"])
        self.assertTrue([v for v in arch["voids"] if v["core_type"] == "ELEVATOR_SHAFT"])

    def test_a_moved_lift_room_upstairs_is_not_a_shaft(self):
        m = model()
        m["floors"]["first"]["rooms"][1]["rect"] = [8.0, 0.0, 2.4, 2.0]
        lifts = [v for v in A.compile_architecture(m, "bld_0")["voids"] if v["footprint_source"] == "lift_room"]
        self.assertEqual([v["level_index"] for v in lifts], [], "no shaft runs through a floor it does not stand on")
        self.assertEqual(SG.lift_shafts(m), {})

    def test_ifc_slabs_leave_the_shaft_open(self):
        shafts = SG.lift_shafts(building := model())
        self.assertEqual([[rect for _, rect in shafts.get(id(level), [])] for level in building["levels"]],
                         [[], [(8.075, 0.075, 2.25, 2.25)], [(8.075, 0.075, 2.25, 2.25)], []])
        seen = {}
        real = IE.collect

        def spy(*args, **kwargs):
            seen["elements"] = real(*args, **kwargs)
            return seen["elements"]

        # The IFC exporter wants a roof's stated sizes; the occupied storeys are what matter here.
        building = model()
        building["levels"] = building["levels"][:3]
        building["floors"].pop("roof")
        # FB-01: the interim exit gate holds approval of an upper floor no stair
        # reaches (EXIT_COUNT): the approved building gets its stair.
        for tmpl in ("ground", "first", "first2"):
            building["floors"][tmpl]["rooms"].append({"id": "stair", "role": "stairs", "core_id": "core_stair",
                                                      "rect": [12.0, 0.0, 2.8, 6.0], "doors": [], "windows": []})
        ws, rev = approved_workspace(building)
        IE.collect = spy
        try:
            with tempfile.TemporaryDirectory() as td:
                X.export_approved_ifc(ws, rev.id, Path(td) / "lift.ifc")
        finally:
            IE.collect = real
        slabs = {lv["index"]: lv["slabs"] for lv in seen["elements"]["levels"]}
        cx, cz = LIFT[0] + LIFT[2] / 2, LIFT[1] + LIFT[3] / 2
        self.assertTrue(any(covers(s, cx, cz) for s in slabs[0]), "the ground floor under the lift stays")
        for index in (1, 2):
            self.assertFalse(any(covers(s, cx, cz) for s in slabs[index]),
                             "storey %d caps the lift shaft" % index)
            self.assertTrue(any(covers(s, 4.0, 3.0) for s in slabs[index]), "the rest of the floor stays")
        upstairs = copy.deepcopy(model()["floors"]["first"]["rooms"][2]["rect"])
        self.assertTrue(any(covers(s, upstairs[0] + 1.2, upstairs[1] + 2.0) for s in slabs[1]),
                        "a lift room with nothing under it keeps its floor")


if __name__ == "__main__":
    unittest.main(verbosity=2)
