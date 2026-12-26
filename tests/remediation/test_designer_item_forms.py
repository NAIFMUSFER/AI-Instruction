#!/usr/bin/env python3
"""A designer building's items are built where its drawings put them (live QA, 2026-11-30).

The QA designer warehouse («مستودع اختبار - مهندس») placed its racks, lanes,
stations, furniture and its steps between +0.15 and +1.20 as ``"rect": [x, z,
w, d]``: the north-west corner and size in plan coordinates, like a room's own
rect (its meta.conventions: "racks_lanes_furniture_rect": "absolute plan
coordinates [x, z, w, d]"). The approved 3D reads ``x``/``z`` from the room's
north-west corner (a rack's, lane's or station's own corner, the centre of
furniture and objects). «إكمال قيم المجسّم» read only x/z and removed 73 pieces of
furniture, 7 racks, 8 lanes, 5 stations and the steps; its enclosed rooms also
stayed without walls (the import walls them, this path did not).

The fixture is a subset of that design's own building.json (the rooms and items
copied as the designer wrote them). Offline: no provider call, no network.
"""
from __future__ import annotations

import base64
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import acs_agent_designer as D  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
import acs_plan_drafting as DR  # noqa: E402
import acs_plan_ifc_elements as IFC  # noqa: E402
import acs_type_scopes as TS  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_persisted_commands import execute_persisted_plan_command  # noqa: E402
from acs_plan_projection import project  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402
from test_approved_3d_matches_drawings import boxes  # noqa: E402

PROJECT = "11111111-1111-4111-8111-111111111111"
ACTOR = "22222222-2222-4222-8222-222222222222"
JOB = "55555555-5555-4555-8555-555555555555"
EPS = 1e-3


def light(x, z, h):
    return {"id": "lt0_0", "type": "light", "x": x, "z": z, "h": h}


def qa_warehouse(residue=False):
    """Rooms of the QA designer warehouse's ground floor, as its building.json
    states them (V1, before the chat edit that moved the cold store's north
    wall). ``residue`` adds items whose words the 3D does not spell as its own:
    furniture without a height (a wc, a basin, lockers, a fire pump, a shower)
    and stations of kinds it has no station for (a forklift charger, an eyewash);
    until 2026-11-30 they were removed."""
    rooms = [
        {"id": "l0_break", "name": "استراحة وطعام العمال", "role": "break_room", "rect": [8.5, 6.0, 6.5, 4.9],
         "doors": [{"id": "d1", "edge": "S", "offset": 3.25, "width": 1.0, "height": 2.1}],
         "windows": [{"id": "w1", "edge": "N", "offset": 1.6, "width": 1.8, "height": 1.4, "sill": 0.9},
                     {"id": "w2", "edge": "N", "offset": 4.9, "width": 1.8, "height": 1.4, "sill": 0.9}],
         "floor_level": 0.15, "wall_h": 3.8,
         "furniture": [{"id": "t0", "kind": "table", "rect": [9.0, 6.9, 1.2, 2.2], "seats": 6},
                       {"id": "t1", "kind": "table", "rect": [11.0, 6.9, 1.2, 2.2], "seats": 6},
                       {"id": "k1", "kind": "serving_counter_sink", "rect": [9.0, 10.0, 5.5, 0.6]}],
         "points": [light(3.25, 2.45, 3.5)]},
        {"id": "l0_lobby", "name": "الاستقبال والمدخل", "role": "lobby", "rect": [15.0, 6.0, 5.0, 4.9],
         "doors": [{"id": "d_main", "edge": "N", "offset": 2.5, "width": 1.6, "height": 2.4, "kind": "double", "main": True},
                   {"id": "d2", "edge": "S", "offset": 2.5, "width": 1.2, "height": 2.1}],
         "windows": [{"id": "w1", "edge": "N", "offset": 0.8, "width": 1.0, "height": 2.2, "sill": 0.2},
                     {"id": "w2", "edge": "N", "offset": 4.2, "width": 1.0, "height": 2.2, "sill": 0.2}],
         "floor_level": 0.15, "wall_h": 3.8,
         "furniture": [{"id": "f_desk", "kind": "reception_desk", "rect": [16.2, 8.9, 2.6, 0.7]},
                       {"id": "f_seat", "kind": "sofa", "rect": [15.3, 6.4, 0.8, 2.0]}],
         "points": [light(2.5, 2.45, 3.5)]},
        {"id": "l0_corridor", "name": "ممر", "role": "corridor", "rect": [3.0, 10.9, 22.0, 1.5],
         "doors": [{"id": "d_w", "edge": "W", "offset": 0.75, "width": 1.0, "height": 2.1, "exit": True},
                   {"id": "d_e", "edge": "E", "offset": 0.75, "width": 1.0, "height": 2.1, "exit": True}], "windows": [],
         "floor_level": 0.15, "wall_h": 3.8},
        {"id": "l0_corridor_wk", "name": "ممر خدمات العمال", "role": "corridor", "rect": [10.0, 15.1, 4.6, 2.0],
         "doors": [], "windows": [], "floor_level": 0.15, "wall_h": 4.5, "points": [light(2.3, 1.0, 4.2)]},
        {"id": "l0_level_steps", "name": "درجات فرق المنسوب", "role": "corridor", "rect": [14.6, 15.1, 1.4, 2.0],
         "doors": [{"id": "o_w", "edge": "W", "offset": 1.0, "width": 1.6, "height": 2.4, "kind": "opening"},
                   {"id": "o_e", "edge": "E", "offset": 1.0, "width": 1.6, "height": 2.4, "kind": "opening"}],
         "windows": [], "floor_level": 0.15, "wall_h": 4.5,
         "objects": [{"id": "steps_1", "kind": "steps", "rect": [14.6, 15.1, 1.4, 2.0], "from": 0.15, "to": 1.2,
                      "risers": 6, "direction": "E"}],
         "points": [light(0.7, 1.0, 4.2)]},
        {"id": "l0_corridor_dk", "name": "ممر العمال (منسوب الرصيف)", "role": "corridor", "rect": [16.0, 15.1, 5.0, 2.0],
         "doors": [], "windows": [], "floor_level": 1.2, "wall_h": 3.45, "points": [light(2.5, 1.0, 3.15)]},
        {"id": "l0_cold_store", "name": "التخزين المبرّد (+2 إلى +8°م)", "role": "cold_storage",
         "rect": [10.0, 27.4, 27.0, 24.45], "floor_level": 1.2, "wall_h": 11.0,
         "doors": [{"id": "d_ante", "edge": "W", "offset": 2.0, "width": 3.0, "height": 4.0, "kind": "high_speed"},
                   {"id": "x1", "edge": "S", "offset": 3.9, "width": 1.2, "height": 2.1, "exit": True, "kind": "emergency"},
                   {"id": "x2", "edge": "S", "offset": 16.7, "width": 1.2, "height": 2.1, "exit": True, "kind": "emergency"},
                   {"id": "x3", "edge": "E", "offset": 2.1, "width": 1.2, "height": 2.1, "exit": True, "kind": "emergency"}],
         "windows": [],
         "racks": [{"id": "rk_s1", "kind": "pallet", "type": "selective", "depth": "single", "rect": [10.8, 31.5, 1.1, 18.9],
                    "h": 9.0, "levels": 5, "bays": 7, "pallets_per_bay": 2, "aisle": 4.0, "positions": 70},
                   {"id": "rk_d1", "kind": "pallet", "type": "selective", "depth": "double", "rect": [15.9, 31.5, 2.4, 18.9],
                    "h": 9.0, "levels": 5, "bays": 7, "pallets_per_bay": 2, "aisle": 4.0, "positions": 140}],
         "lanes": [{"id": "aisle_1", "kind": "forklift", "rect": [11.9, 31.5, 4.0, 18.9], "width": 4.0},
                   {"id": "cross_aisle", "kind": "forklift", "rect": [10.1, 27.5, 26.8, 4.0], "width": 4.0},
                   {"id": "rear_walk", "kind": "pedestrian", "rect": [10.1, 50.4, 26.8, 1.35], "width": 1.35}],
         "points": [{"id": "lt0_0", "type": "light", "x": 3.38, "z": 3.06, "h": 10.7}]},
        {"id": "l0_anteroom", "name": "الغرفة العازلة (Anteroom)", "role": "anteroom", "rect": [3.0, 27.4, 7.0, 4.0],
         "doors": [{"id": "d_fz", "edge": "S", "offset": 3.3, "width": 2.5, "height": 3.5, "kind": "high_speed"}],
         "windows": [], "floor_level": 1.2, "wall_h": 11.0, "points": [light(3.5, 2.0, 10.7)]},
        {"id": "l0_freezer", "name": "غرفة التجميد (−18°م)", "role": "freezer", "rect": [3.0, 31.4, 7.0, 20.45],
         "doors": [{"id": "x1", "edge": "W", "offset": 19.4, "width": 1.0, "height": 2.1, "exit": True, "kind": "emergency"}],
         "windows": [], "floor_level": 1.2, "wall_h": 11.0,
         "racks": [{"id": "fz_r1", "kind": "pallet", "type": "selective", "depth": "single", "rect": [3.3, 33.0, 1.1, 17.2],
                    "h": 9.0, "levels": 5, "bays": 6, "pallets_per_bay": 2, "aisle": 3.8, "positions": 60}],
         "lanes": [{"id": "fz_aisle", "kind": "forklift", "rect": [4.4, 33.0, 3.8, 17.2], "width": 3.8}],
         "points": [light(3.5, 3.41, 10.7)]},
    ]
    if residue:
        rooms += [
            {"id": "l0_wc_m", "name": "دورة مياه رجال", "role": "toilet_male", "rect": [8.6, 12.4, 3.0, 2.7],
             "doors": [{"id": "d1", "edge": "N", "offset": 1.5, "width": 1.0, "height": 2.1}], "windows": [],
             "floor_level": 0.15, "wall_h": 3.8,
             "furniture": [{"id": "wc1", "kind": "wc", "rect": [8.8, 13.9, 0.8, 1.0]},
                           {"id": "b1", "kind": "basin", "rect": [10.8, 12.6, 0.6, 0.5]}],
             "points": [light(1.5, 1.35, 3.5)]},
            {"id": "l0_fire_pump", "name": "غرفة مضخات الحريق", "role": "fire_pump", "rect": [20.0, 6.0, 5.0, 4.9],
             "doors": [{"id": "d1", "edge": "S", "offset": 2.5, "width": 1.2, "height": 2.1}], "windows": [],
             "floor_level": 0.15, "wall_h": 3.8,
             "furniture": [{"id": "p_main", "kind": "fire_pump_electric", "rect": [20.5, 8.0, 1.8, 0.9]},
                           {"id": "p_panel", "kind": "controller", "rect": [23.8, 10.1, 1.0, 0.5]}]},
            {"id": "l0_changing", "name": "غرف تبديل الملابس", "role": "locker_room", "rect": [10.0, 17.1, 5.0, 5.3],
             "doors": [{"id": "d1", "edge": "N", "offset": 2.5, "width": 1.0, "height": 2.1}], "windows": [],
             "floor_level": 0.15, "wall_h": 4.5,
             "furniture": [{"id": "lk0", "kind": "locker", "rect": [10.2, 21.8, 0.45, 0.5]},
                           {"id": "lk1", "kind": "locker", "rect": [10.65, 21.8, 0.45, 0.5]},
                           {"id": "bench1", "kind": "bench", "rect": [11.0, 19.3, 2.8, 0.4]},
                           {"id": "sh0", "kind": "shower", "rect": [13.6, 17.4, 1.2, 0.95]},
                           {"id": "rows", "kind": "prayer_rows", "rect": [10.2, 17.4, 2.0, 1.5]}]},
            {"id": "l0_battery", "name": "شحن بطاريات الرافعات الشوكية", "role": "battery_charging",
             "rect": [15.0, 21.1, 6.0, 6.3], "floor_level": 1.2, "wall_h": 3.45,
             "doors": [{"id": "d1", "edge": "E", "offset": 3.15, "width": 3.0, "height": 3.0, "kind": "roller"}],
             "windows": [],
             "stations": [{"id": "chg0", "kind": "forklift_charger", "rect": [15.3, 21.6, 0.6, 1.0]},
                          {"id": "eyewash", "kind": "eyewash", "rect": [20.2, 26.8, 0.5, 0.4]}],
             "points": [light(3.0, 3.15, 3.15)]},
        ]
    return {
        "meta": {"type": "warehouse", "title": "مستودع تبريد ولوجستيات", "units": "m",
                 "conventions": {"x": "west->east", "z": "north->south",
                                 "rect": "[x, z, w, d] of the north-west corner",
                                 "racks_lanes_furniture_rect": "absolute plan coordinates [x, z, w, d]",
                                 "floor_level": "finished floor above the truck court (0.00)"}},
        "site": {"w": 40.0, "d": 60.0}, "floor_height": 4.0, "wall_h": 11.0, "wall_t": 0.2,
        "levels": [{"id": "L0", "index": 0, "name": "الدور الأرضي", "template": "level_0", "elevation": 0.15}],
        "floors": {"level_0": {"rooms": rooms}},
    }


ITEMS = ("racks", "lanes", "stations", "furniture", "objects")


def drawn_rects(building):
    """{(room, collection, id): the item's rect as the designer drew it}."""
    return {(r["id"], c, i["id"]): list(i["rect"]) for f in building["floors"].values() for r in f["rooms"]
            for c in ITEMS for i in r.get(c) or [] if "rect" in i}


def plan_rect(room, collection, item):
    """The item's footprint in plan coordinates, read as the approved 3D reads it."""
    rx, rz = room["rect"][:2]
    w, d = item["w"], item["d"]
    if collection == "objects" and item.get("rot") in (90, 270):
        w, d = d, w                                     # a turned stair: its run lies along x
    if collection in ("furniture", "objects"):          # x, z: the centre
        return [rx + item["x"] - w / 2, rz + item["z"] - d / 2, w, d]
    return [rx + item["x"], rz + item["z"], w, d]       # x, z: the north-west corner


def rooms_of(building):
    return {r["id"]: r for f in building["floors"].values() for r in f["rooms"]}


def store():
    tmp = tempfile.TemporaryDirectory()
    db = SQLitePlanStore(Path(tmp.name) / "p.sqlite3")
    db.create_project(PROJECT, owner_id=ACTOR)
    return tmp, SQLitePlanStoreAdapter(db)


def approve(plans, head):
    execute_persisted_plan_command(plans, PROJECT, {"action": "approve", "expected_head": head, "confirmed": True,
                                                    "acknowledge_concept_only": True},
                                   actor_id=ACTOR, verifier=S.existing_geometry_verifier)


def gltf(plans, rid):
    raw = S.artifact(plans, PROJECT, ACTOR, {"action": "artifact", "revision_id": rid, "format": "gltf"})
    return json.loads(base64.b64decode(raw["data_base64"]))


def extent(model, prefix):
    found = boxes(model, prefix)
    assert found, prefix
    lo = [min(b[1][k] for b in found) for k in range(3)]
    hi = [max(b[2][k] for b in found) for k in range(3)]
    return lo, hi


class TheDesignersRectIsReadAsTheDrawingPutsIt(unittest.TestCase):
    def test_shared_bedroom_retains_both_single_beds_and_the_clear_gap_in_3d(self):
        import acs_compiler as C
        room = {"id": "boys", "name": "غرفة نوم الأولاد", "role": "bedroom", "rect": [3, 6, 4, 4.5],
                "doors": [{"id": "d1", "edge": "S", "offset": 3, "width": .9, "height": 2.1}],
                "windows": [{"id": "w1", "edge": "N", "offset": 2, "width": 1.2, "height": 1.4, "sill": .9}],
                "objects": [{"id": "b1", "kind": "bed_single", "rect": [3.2, 6.2, 1.05, 2.05], "h": .5},
                            {"id": "b2", "kind": "bed_single", "rect": [5.75, 6.2, 1.05, 2.05], "h": .5},
                            {"id": "w", "kind": "wardrobe", "rect": [3.2, 9.7, 2, .6], "h": 2.3}]}
        model = D.normalise_building({"site": {"w": 20, "d": 25}, "wall_t": .2, "wall_h": 3, "floor_height": 3.2,
                                      "levels": [{"index": 0, "template": "ground"}], "meta": {"type": "villa"},
                                      "floors": {"ground": {"rooms": [room]}}})
        builder = C.Builder()
        count = {"requested": 0, "generated": 0, "by_kind": {}, "generic_box": []}
        C.build_objects(builder, rooms_of(model)["boys"], "ground", 0, count)
        self.assertEqual(count["by_kind"], {"bed_single": 2, "wardrobe": 1})
        self.assertEqual(count["generated"], 3)
        beds = {}
        for vertices, *_, label in builder.parts:
            if "bed_single" in label:
                beds.setdefault(label, []).extend(vertices[:, 0])
        left, right = sorted((min(xs), max(xs)) for xs in beds.values())
        self.assertAlmostEqual(right[0] - left[1], 1.5, places=5)

    def test_nothing_is_removed_and_every_item_stays_where_it_is_drawn(self):
        raw = qa_warehouse()
        drawn = drawn_rects(raw)
        building = D.normalise_building(copy.deepcopy(raw))
        rooms = rooms_of(building)
        for (rid, collection, iid), rect in drawn.items():
            items = {i["id"]: i for i in rooms[rid].get(collection) or []}
            self.assertIn(iid, items, "kept: %s/%s/%s" % (rid, collection, iid))
            item = items[iid]
            self.assertNotIn("rect", item, "one position: the 3D's")
            got = plan_rect(rooms[rid], collection, item)
            self.assertTrue(all(abs(a - b) <= 1e-6 for a, b in zip(got, rect)), (rid, iid, got, rect))
        notes = building["meta"]["assumptions"]
        self.assertFalse([n for n in notes if "فأُزيلت" in n], "nothing removed: %s" % notes)
        self.assertEqual(D.normalise_building(copy.deepcopy(building)), building, "stable on a second pass")

    def test_the_3d_reads_corners_for_racks_lanes_and_stations_and_centres_for_the_rest(self):
        room = {"rect": [10.0, 17.1, 27.0, 24.45]}
        rack = {"rect": [10.8, 21.2, 1.1, 18.9]}
        desk = {"rect": [10.8, 21.2, 1.1, 18.9]}
        station = {"id": "chg0", "kind": "forklift_charger", "rect": [15.3, 21.6, 0.6, 1.0]}
        D._read_designer_form(rack, room, "racks")
        D._read_designer_form(desk, room, "furniture")
        D._read_designer_form(station, room, "stations")
        self.assertEqual({k: rack[k] for k in "xzwd"}, {"x": 0.8, "z": 4.1, "w": 1.1, "d": 18.9})
        self.assertEqual({k: desk[k] for k in "xzwd"}, {"x": 1.35, "z": 13.55, "w": 1.1, "d": 18.9})
        self.assertEqual({k: station[k] for k in "xzwd"}, {"x": 5.3, "z": 4.5, "w": 0.6, "d": 1.0})
        stated = {"x": 1.0, "z": 2.0, "w": 3.0, "d": 4.0, "rect": [10.8, 21.2, 1.1, 18.9]}
        D._read_designer_form(stated, room, "lanes")
        self.assertEqual(stated, {"x": 1.0, "z": 2.0, "w": 3.0, "d": 4.0, "rect": [10.8, 21.2, 1.1, 18.9]},
                         "a stated x, z, w or d is never replaced")
        for bad in ([1, 2, 3], [1, 2, 0, 4], [1, 2, float("nan"), 4], "1,2,3,4"):
            item = {"rect": bad}
            D._read_designer_form(item, room, "furniture")
            self.assertEqual(item, {"rect": bad}, "not a plan rectangle: left as it is")

    def test_a_racks_type_and_bays_are_its_depth_and_bay(self):
        building = D.normalise_building(qa_warehouse())
        racks = {r["id"]: r for room in rooms_of(building).values() for r in room.get("racks") or []}
        self.assertEqual({k: racks["rk_s1"][k] for k in ("dir", "depth", "rows", "depth_type", "levels", "aisle", "h")},
                         {"dir": "z", "depth": 1.1, "rows": 1, "depth_type": "single", "levels": 5, "aisle": 4.0, "h": 9.0})
        self.assertEqual((racks["rk_d1"]["depth"], racks["rk_d1"]["depth_type"], racks["rk_d1"]["rows"]), (2.4, "double", 1))
        import math
        for rack in racks.values():
            self.assertEqual(math.floor(rack["d"] / rack["bay"]), rack["bays"], "every bay the designer drew")
            self.assertLess(abs(rack["bay"] - rack["d"] / rack["bays"]), 1e-5)

    def test_the_steps_are_the_3ds_stair_from_their_room_floor_up_to_the_dock_level(self):
        building = D.normalise_building(qa_warehouse())
        [steps] = rooms_of(building)["l0_level_steps"]["objects"]
        self.assertEqual({k: steps[k] for k in ("kind", "x", "z", "w", "d", "h", "y", "rot", "count")},
                         {"kind": "stairs", "x": 0.7, "z": 1.0, "w": 2.0, "d": 1.4, "h": 1.05, "y": 0.0, "rot": 270,
                          "count": 1}, "rising 1.05 m eastwards over the room's 1.4 m")
        down = {"kind": "steps", "rect": [1.4, 48.6, 1.6, 1.4], "from": 0.0, "to": 1.2, "down": "N"}
        D._read_designer_form(down, {"rect": [0, 40, 10, 10]}, "objects")
        self.assertEqual((down["rot"], down["w"], down["d"], down["h"]), (0, 1.6, 1.4, 1.2), "down north: up south")
        self.assertNotIn("y", down, "no room floor stated: the 3D's own default, stated")
        reverse = {"kind": "steps", "rect": [0, 0, 2.0, 1.0], "from": 1.2, "to": 0.15, "direction": "E"}
        D._read_designer_form(reverse, {"rect": [0, 0, 5, 5], "floor_level": 0.15}, "objects")
        self.assertEqual((reverse["rot"], reverse["y"], reverse["h"]), (90, 0.0, 1.05), "going east is going down")
        other = {"kind": "machine", "rect": [0, 0, 2.0, 1.0], "from": 0.0, "to": 1.0}
        D._read_designer_form(other, {"rect": [0, 0, 5, 5]}, "objects")
        self.assertEqual(other["kind"], "machine", "only steps are read as a stair")

    def test_an_item_is_never_removed_for_a_word_the_3d_does_not_know(self):
        """GM 2026-11-30: words are read as the 3D's own kinds first; what has no
        kind but its footprint is a neutral block at its category's height."""
        raw = qa_warehouse(residue=True)
        drawn = drawn_rects(raw)
        building = D.normalise_building(raw)
        rooms = rooms_of(building)
        notes = building["meta"]["assumptions"]
        self.assertFalse([n for n in notes if "فأُزيلت" in n], notes)
        heights = {f["id"]: (f["kind"], f["h"], f["mat"]) for r in ("l0_wc_m", "l0_fire_pump", "l0_changing")
                   for f in rooms[r]["furniture"]}
        self.assertEqual(heights, {
            "wc1": ("wc", 0.8, "furn"), "b1": ("basin", 0.9, "furn"),            # the library's toilet and sink
            "p_main": ("fire_pump_electric", 1.2, "furn"), "p_panel": ("controller", 1.2, "furn"),   # equipment
            "lk0": ("locker", 1.8, "furn"), "lk1": ("locker", 1.8, "furn"),      # lockers and cabinets
            "bench1": ("bench", 0.9, "furn"), "sh0": ("shower", 0.1, "furn"),    # a low fixture; the library's shower, a tray
            "rows": ("prayer_rows", 0.02, "furn"),                               # the library's rug: on the floor
        })
        [charger] = rooms["l0_battery"]["stations"]
        self.assertEqual({k: charger[k] for k in ("id", "kind", "name", "h", "count")},
                         {"id": "chg0", "kind": "charger", "name": "شاحن رافعات", "h": 0.5, "count": 1},
                         "a charger station at the 3D's own height")
        [eyewash] = rooms["l0_battery"]["furniture"]
        self.assertEqual({k: eyewash[k] for k in ("id", "kind", "name", "h", "mat")},
                         {"id": "eyewash", "kind": "eyewash", "name": "محطة غسل عيون", "h": 0.9, "mat": "furn"},
                         "no 3D station: a neutral block with the furniture")
        for (rid, collection, iid), rect in drawn.items():
            if (rid, collection, iid) == ("l0_battery", "stations", "eyewash"):
                rid, collection = "l0_battery", "furniture"
            item = next(i for i in rooms[rid][collection] if i["id"] == iid)
            got = plan_rect(rooms[rid], collection, item)
            self.assertTrue(all(abs(a - b) <= 1e-6 for a, b in zip(got, rect)), (rid, iid, got, rect))
        self.assertIn("لم يحدّد المصمم ارتفاع 6 عناصر من العناصر التي لا يعرف المجسّم نوعها، فرُسمت كتلًا محايدة بمساحتها المرسومة "
                      "وبارتفاع افتراضي لفئتها: المعدات والمضخات 1.2 م (2)، الخزائن والدواليب 1.8 م (2)، "
                      "التجهيزات الصحية والمنخفضة 0.9 م (2).", notes)
        self.assertIn("ليس في المجسّم نوع يناسب محطة عمل واحدة، فرُسمت مع الأثاث كتلًا محايدة بمساحتها المرسومة.", notes)
        self.assertEqual(D.normalise_building(copy.deepcopy(building)), building, "stable on a second pass")

    def test_only_an_item_without_its_position_or_footprint_is_removed(self):
        room = {"id": "r", "rect": [0, 0, 10, 10],
                "furniture": [{"id": "a", "kind": "locker", "x": 1, "z": 1},                 # no footprint
                              {"id": "b", "kind": "locker", "w": 1, "d": 1}],                # no position
                "stations": [{"id": "c", "kind": "eyewash", "x": 1, "z": 1}]}               # no footprint
        building = {"meta": {"type": "warehouse"}, "floors": {"g": {"rooms": [room]}}}
        counts = D.fill_3d_defaults(building)
        self.assertEqual({k: v for k, v in counts["removed"].items() if v}, {"furniture": 2, "stations": 1})
        self.assertEqual(room["furniture"], [])

    def test_the_designer_is_asked_for_the_form_the_import_reads(self):
        from tools.acs_plan_handoff import LANE_KINDS, STATION_KINDS
        text = " ".join(D.SYSTEM.split())
        self.assertIn('states "rect": [x, z, w, d] in the same plan coordinates as the rooms', text)
        self.assertIn('"h", its height', text)
        for kinds, word in ((STATION_KINDS, 'stations "kind" ('), (LANE_KINDS, 'lanes "kind" ('),
                            (set(D.RACK_STANDARD), 'Racks state "kind" (')):
            listed = text[text.index(word) + len(word):].split(")")[0].replace(" or ", ", ")
            self.assertEqual({k.strip() for k in listed.split(",")}, set(kinds), word)
        self.assertIn('{"kind": "steps", "rect", "from": lower level, "to": upper level, "direction": "N|S|E|W", the way up}',
                      text)


class TheApproved3dBuildsThemWhereTheyAreDrawn(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp, cls.plans = store()
        cls.raw = qa_warehouse()
        building = D.normalise_building(copy.deepcopy(cls.raw))
        cls.rid = DW.admit(cls.plans, PROJECT, ACTOR, {"id": JOB, "expected_head": None,
                                                     "resume_command": {"brief": "مستودع تبريد"}}, building)
        approve(cls.plans, cls.rid)
        cls.revision = S.workspace(cls.plans, PROJECT, ACTOR).get(cls.rid).revision
        cls.gltf = gltf(cls.plans, cls.rid)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def assert_at(self, prefix, rect, y0=None, y1=None):
        lo, hi = extent(self.gltf, prefix)
        x, z, w, d = rect
        self.assertLess(max(abs(lo[0] - x), abs(lo[2] - z), abs(hi[0] - x - w), abs(hi[2] - z - d)), 0.06,
                        (prefix, lo, hi, rect))
        if y0 is not None:
            self.assertLess(abs(lo[1] - y0), EPS, (prefix, lo))
        if y1 is not None:
            self.assertLess(abs(hi[1] - y1), EPS, (prefix, hi))

    def test_racks_lanes_and_furniture_stand_on_their_drawn_rectangles(self):
        drawn = drawn_rects(self.raw)
        self.assert_at("FURN|F0|l0_cold_store|rack0r", drawn[("l0_cold_store", "racks", "rk_s1")], y1=1.2 + 0.12 + 8.8 * 0.8 + 0.035)
        self.assert_at("FURN|F0|l0_cold_store|rack1r", drawn[("l0_cold_store", "racks", "rk_d1")])
        self.assert_at("FURN|F0|l0_freezer|rack0r", drawn[("l0_freezer", "racks", "fz_r1")])
        self.assert_at("SAFETY|F0|l0_freezer|lane0", drawn[("l0_freezer", "lanes", "fz_aisle")], y0=1.2)
        self.assert_at("FURN|F0|l0_cold_store|post0", drawn[("l0_cold_store", "racks", "rk_s1")], y0=1.2, y1=10.2)
        for k, lane in enumerate(("aisle_1", "cross_aisle", "rear_walk")):
            self.assert_at("SAFETY|F0|l0_cold_store|lane%d" % k, drawn[("l0_cold_store", "lanes", lane)], y0=1.2)
        self.assert_at("FURN|F0|l0_break|table0", drawn[("l0_break", "furniture", "t0")], y0=0.15, y1=0.9)
        self.assert_at("FURN|F0|l0_break|serving_counter_sink2", drawn[("l0_break", "furniture", "k1")], y0=0.15)
        self.assert_at("FURN|F0|l0_lobby|reception_desk0", drawn[("l0_lobby", "furniture", "f_desk")], y0=0.15)

    def test_the_steps_rise_from_015_to_120_eastwards_in_the_3d_and_on_the_sheet(self):
        x, z, w, d = drawn_rects(self.raw)[("l0_level_steps", "objects", "steps_1")]
        treads = [b for b in boxes(self.gltf, "OBJ|F0|l0_level_steps|") if 0.1 < b[2][1] - b[1][1] < 0.5]
        # 1.05 m in risers of at most 0.17 m, rounded up as every stair ACS draws
        # (round 5, 2026-12-07): seven of 0.15 m. The object's own "risers" is not
        # part of the steps form the designer is given, and rounding to the nearest
        # (six of 0.175 m) only matched it by chance.
        self.assertEqual(len(treads), 7, "seven risers of 0.15 m")
        treads.sort(key=lambda b: b[1][0])
        self.assertLess(abs(treads[0][1][0] - x), EPS, "the lowest step at the west end")
        self.assertLess(abs(treads[-1][2][0] - (x + w)), EPS, "the highest at the east end")
        self.assertLess(abs(treads[0][1][1] - 0.15), EPS)
        self.assertLess(abs(treads[-1][2][1] - 1.2), EPS, "up to the dock level")
        self.assertEqual([b[1][1] < c[1][1] for b, c in zip(treads, treads[1:])], [True] * 6, "rising eastwards")
        for _, lo, hi, _ in treads:
            self.assertTrue(z - EPS <= lo[2] and hi[2] <= z + d + EPS, "across the room")
        p = project(self.revision, 0)
        sheet = DR.level_drafting(self.revision.model, 0, p["primitives"], p["source_map"])
        [drawn] = [s for s in sheet["stairs"] if s["room_id"] == "l0_level_steps"]
        self.assertEqual((drawn["basis"], drawn["risers_per_flight"], drawn["rise_m"]), ("STAIR_OBJECT", 7, 1.05))
        self.assertEqual(drawn["box"]["center"], [round(x + w / 2, 4), round(z + d / 2, 4)], "where the designer drew it")


class CompletingA3dSavedInTheDesignersForm(unittest.TestCase):
    """«إكمال قيم المجسّم» on a version saved before the import read the designer's
    form (the QA warehouse's V4): items kept in place, enclosed rooms walled."""

    def setUp(self):
        self.tmp, self.plans = store()
        self.addCleanup(self.tmp.cleanup)
        saved = qa_warehouse(residue=True)
        for room in rooms_of(saved).values():                # as the import of that day left it
            for door in room["doors"]:
                door.setdefault("material", "wood")
        self.saved = saved
        self.rid = DW.admit(self.plans, PROJECT, ACTOR, {"id": JOB, "expected_head": None,
                                                        "resume_command": {"brief": "مستودع تبريد"}},
                            copy.deepcopy(saved))
        approve(self.plans, self.rid)

    def test_the_new_version_keeps_every_item_where_drawn_and_walls_the_enclosed_rooms(self):
        with self.assertRaises(PlanError) as refused:
            gltf(self.plans, self.rid)
        self.assertEqual(refused.exception.code, "DOWNSTREAM_GEOMETRY_NOT_SPECIFIED", "the live refusal")
        result = S.complete_openings(self.plans, PROJECT, ACTOR, {"action": "complete_openings",
                                                                  "expected_head": self.rid})
        done = result["completed_3d"]
        self.assertEqual({k: v for k, v in done["removed"].items() if v}, {}, "nothing is removed")
        head = result["head"]
        ws = S.workspace(self.plans, PROJECT, ACTOR)
        model = ws.get(head).model
        rooms = rooms_of(model)
        for (rid, collection, iid), rect in drawn_rects(qa_warehouse()).items():
            item = next(i for i in rooms[rid][collection] if i["id"] == iid)
            got = plan_rect(rooms[rid], collection, item)
            self.assertTrue(all(abs(a - b) <= 1e-6 for a, b in zip(got, rect)), (rid, iid, got, rect))
        # N-4: the enclosed rooms are walled here as at import, said in the same line.
        for rid in ("l0_wc_m", "l0_lobby", "l0_break", "l0_battery", "l0_cold_store", "l0_anteroom", "l0_freezer",
                    "l0_fire_pump", "l0_changing"):
            self.assertEqual(rooms[rid].get("walls"), "full", rid)
        for rid in ("l0_corridor", "l0_corridor_wk", "l0_level_steps", "l0_corridor_dk"):
            self.assertNotIn("walls", rooms[rid], "an open zone stays open: " + rid)
        self.assertEqual(done["walled"], 9)
        # A4-3: the version is named by what was done; nothing was removed, so no removal is said.
        self.assertEqual(ws.get(head).revision.note,
                         "إكمال قيم المجسّم بالقيم الافتراضية المعلنة ووضع العناصر في مواضعها المرسومة "
                         "وإحاطة الفراغات المغلقة بجدرانها")
        notes = model["meta"]["assumptions"]
        walls = [n for n in notes if "فراغًا مغلقًا" in n]
        self.assertEqual(len(walls), 1)
        self.assertTrue(walls[0].startswith("لم تكن محدّدة في النسخة السابقة جدران 9 فراغًا مغلقًا في هذا المبنى الصناعي"),
                        walls[0])
        self.assertFalse([n for n in notes if "فأُزيلت" in n], notes)
        self.assertIn("لم تكن محدّدة في النسخة السابقة ارتفاع 6 عناصر من العناصر التي لا يعرف المجسّم نوعها، فرُسمت كتلًا محايدة "
                      "بمساحتها المرسومة وبارتفاع افتراضي لفئتها: المعدات والمضخات 1.2 م (2)، الخزائن والدواليب "
                      "1.8 م (2)، التجهيزات الصحية والمنخفضة 0.9 م (2).", notes)
        self.assertNotIn("walls", rooms_of(ws.get(self.rid).model)["l0_wc_m"], "the approved version is unchanged")
        approve(self.plans, head)
        built = gltf(self.plans, head)
        self.assertEqual(built["extras"]["acs_plan_baseline"]["revision_id"], head)
        self.assertTrue(boxes(built, "FURN|F0|l0_cold_store|rack0r"), "the racks are built")
        self.assertTrue(boxes(built, "OBJ|F0|l0_level_steps|"), "the steps are built")
        self.assertTrue([n for n in built["nodes"] if n["name"].startswith("WALL|F0|l0_wc_m|")], "the wc has its walls")
        lo, hi = extent(built, "FURN|F0|l0_changing|locker0")
        self.assertEqual([round(v, 3) for v in (lo[0], lo[2], hi[0], hi[2], hi[1])], [10.2, 21.8, 10.65, 22.3, 1.95],
                         "a locker: its drawn footprint, 1.8 m above the room's floor")
        self.assertTrue(boxes(built, "FURN|F0|l0_battery|st0_"), "the charger station is built")
        self.assertTrue(boxes(built, "FURN|F0|l0_battery|محطة غسل عيون"), "the eyewash is built, as a block")
        # The IFC hosts the wc's door in its wall now (live: 31 doors and windows without a host wall).
        def wc_doors(rid):
            level = IFC.collect(ws.get(rid).model, {0: project(ws.get(rid).revision, 0)})["levels"][0]
            return {o["tag"]: o["host"] for o in level["openings"] if o["rooms"] == ["l0_wc_m"]}
        self.assertEqual(wc_doors(self.rid), {"d1": None}, "before: no wall to host it")
        hosted = wc_doors(head)
        self.assertTrue(hosted and all(hosted.values()), hosted)
        with self.assertRaises(PlanError) as nothing:
            S.complete_openings(self.plans, PROJECT, ACTOR, {"action": "complete_openings", "expected_head": head})
        self.assertEqual(nothing.exception.code, "INVALID_GEOMETRY", "a second press saves nothing")

    def test_walls_alone_are_completed_too(self):
        building = D.normalise_building(copy.deepcopy(self.saved))
        for room in rooms_of(building).values():
            room.pop("walls", None)                          # a version saved before the import walled rooms
        building["meta"]["assumptions"] = [a for a in building["meta"]["assumptions"] if "فراغًا مغلقًا" not in a]
        tmp, plans = store()
        self.addCleanup(tmp.cleanup)
        rid = DW.admit(plans, PROJECT, ACTOR, {"id": JOB, "expected_head": None,
                                               "resume_command": {"brief": "مستودع"}}, building)
        result = S.complete_openings(plans, PROJECT, ACTOR, {"action": "complete_openings", "expected_head": rid})
        self.assertEqual((result["completed_3d"]["walled"], any(result["completed_3d"]["removed"].values()),
                          any(result["completed_3d"]["filled"].values())), (9, False, False))
        self.assertEqual(S.workspace(plans, PROJECT, ACTOR).get(result["head"]).revision.note,
                         "إكمال قيم المجسّم بإحاطة الفراغات المغلقة بجدرانها", "walls alone: walls alone are said")

    def test_the_version_note_says_a_removal_only_when_one_was_made(self):
        """Live QA 2026-11-30 (A4-3): after «إكمال قيم المجسّم» the version note read
        «…وإزالة العناصر الناقصة» although nothing was removed."""
        none = {"doors": 0, "objects": 0}
        self.assertEqual(S.complete_note({"filled": {"doors": 3, "objects": 0}, "removed": none, "walled": 0}),
                         "إكمال قيم المجسّم بالقيم الافتراضية المعلنة")
        self.assertEqual(S.complete_note({"filled": {"doors": 3}, "removed": {"objects": 1}, "walled": 2}),
                         "إكمال قيم المجسّم بالقيم الافتراضية المعلنة وإحاطة الفراغات المغلقة بجدرانها وإزالة العناصر الناقصة")
        self.assertEqual(S.complete_note({"filled": none, "removed": {"objects": 1}, "walled": 0}),
                         "إكمال قيم المجسّم بإزالة العناصر الناقصة")


def qa_clinic():
    """Rooms of the QA designer clinic's ground floor (polyclinic, 2026-11-29) as its
    building.json states them: furniture with room-local "x", "z", "w", "d" and no
    stated convention. Its own plans.dxf draws 50 of the floor's 55 pieces at the
    north-west-corner reading of x/z and none at the centre reading."""
    rooms = [
        {"id": "level_0_reception", "name": "الاستقبال والتسجيل", "role": "reception", "rect": [11.6, 10.8, 5.2, 3.2],
         "doors": [{"id": "d1", "edge": "W", "offset": 2.6, "width": 0.9, "height": 2.1, "to": "level_0_entrance"}],
         "windows": [],
         "furniture": [{"id": "f1", "type": "counter", "x": 0.3, "z": 0.8, "w": 0.6, "d": 2.2, "h": 1.05},
                       {"id": "f2", "type": "desk", "x": 2.8, "z": 0.3, "w": 1.6, "d": 0.7, "h": 0.75},
                       {"id": "f3", "type": "cabinet", "x": 4.4, "z": 0.3, "w": 0.5, "d": 2.4, "h": 1.8}],
         "points": [{"id": "pt1", "type": "light", "x": 2.6, "z": 1.6}]},
        {"id": "level_0_er", "name": "غرفة الطوارئ والإسعافات الأولية", "role": "treatment_room", "rect": [7.0, 2.0, 4.6, 4.4],
         "doors": [{"id": "d1", "edge": "W", "offset": 2.2, "width": 1.2, "height": 2.1, "to": "outside"},
                   {"id": "d2", "edge": "S", "offset": 2.9, "width": 1.2, "height": 2.1}],
         "windows": [{"id": "w1", "edge": "N", "offset": 2.3, "width": 1.6, "height": 1.2, "sill": 0.9}],
         "furniture": [{"id": "f1", "type": "stretcher", "x": 1.4, "z": 0.6, "w": 0.8, "d": 2.0, "h": 0.8},
                       {"id": "f2", "type": "trolley", "x": 3.4, "z": 0.4, "w": 0.8, "d": 0.5, "h": 0.9},
                       {"id": "f3", "type": "basin", "x": 3.6, "z": 3.5, "w": 0.6, "d": 0.45, "h": 0.85},
                       {"id": "f4", "type": "bench", "x": 3.4, "z": 1.4, "w": 0.9, "d": 0.6, "h": 0.9}],
         "points": [{"id": "pt1", "type": "light", "x": 2.3, "z": 2.2}]},
        {"id": "level_0_entrance", "name": "المدخل والبهو", "role": "entrance", "rect": [7.0, 8.4, 4.6, 8.2],
         "doors": [{"id": "d1", "edge": "W", "offset": 4.1, "width": 2.0, "height": 2.1, "to": "outside"},
                   {"id": "d2", "edge": "N", "offset": 2.3, "width": 1.8, "height": 2.1},
                   {"id": "d5", "edge": "E", "offset": 5.0, "width": 0.9, "height": 2.1, "to": "level_0_reception"}],
         "windows": [{"id": "w1", "edge": "W", "offset": 1.5, "width": 1.6, "height": 1.8, "sill": 0.3}],
         "furniture": [], "points": [{"id": "pt1", "type": "light", "x": 2.3, "z": 4.1}]},
    ]
    return {"meta": {"type": "polyclinic", "name": "مستوصف خاص - عيادات أهلية", "units": "m", "north": "-z"},
            "site": {"w": 30.0, "d": 25.0}, "floor_height": 3.2, "wall_h": 3.0, "wall_t": 0.2,
            "levels": [{"id": "L0", "index": 0, "name": "الدور الأرضي", "template": "level_0"}],
            "floors": {"level_0": {"rooms": rooms}}}


def drawn_corners(building):
    """{(room, id): [x, z, w, d]}: each piece of furniture where the designer drew it, in plan coordinates."""
    return {(r["id"], f["id"]): [r["rect"][0] + f["x"], r["rect"][1] + f["z"], f["w"], f["d"]]
            for fl in building["floors"].values() for r in fl["rooms"] for f in r.get("furniture") or []}


class TheClinicsFurnitureStandsWhereItIsDrawn(unittest.TestCase):
    """The QA clinic's furniture stood half its size north-west of where the designer
    drew it: x/z are its north-west corner, the 3D reads them as its centre.

    FB-01: clinics are closed during the trial at every save, so the QA clinic is
    saved here with the closure lifted, as one saved before it (the closure itself:
    test_trial_type_gate.py)."""

    def setUp(self):
        lifted = patch.object(TS, "closed_types", frozenset)
        lifted.start()
        self.addCleanup(lifted.stop)

    def test_its_corners_become_the_3ds_centres_once(self):
        raw = qa_clinic()
        rooms = rooms_of(raw)
        inside = [D._inside(f, rooms[rid], centre) for rid in rooms for f in rooms[rid].get("furniture") or []
                  for centre in (False, True)]
        self.assertTrue(all(inside[0::2]), "every piece inside its room read from its corner")
        self.assertFalse(all(inside[1::2]), "not read from its centre (the counter would leave the reception)")
        drawn = drawn_corners(raw)
        building = D.normalise_building(copy.deepcopy(raw))
        self.assertEqual(building["meta"][D.ITEM_ANCHOR_KEY], D.ITEM_ANCHOR)
        rooms = rooms_of(building)
        for (rid, fid), rect in drawn.items():
            f = next(f for f in rooms[rid]["furniture"] if f["id"] == fid)
            self.assertTrue(all(abs(a - b) <= 1e-6 for a, b in zip(plan_rect(rooms[rid], "furniture", f), rect)),
                            (rid, fid))
            self.assertTrue(D._inside(f, rooms[rid], True), (rid, fid))
        self.assertEqual(D.normalise_building(copy.deepcopy(building)), building, "never moved twice")
        self.assertFalse([a for a in building["meta"].get("assumptions") or [] if "أثاث" in a and "مركز" in a],
                         "a change of form, not an assumption")

    def test_the_approved_3d_builds_it_on_the_drawn_rectangle_and_a_completion_never_moves_it_again(self):
        tmp, plans = store()
        self.addCleanup(tmp.cleanup)
        building = D.normalise_building(qa_clinic())
        rooms_of(building)["level_0_er"]["doors"][0].pop("material")        # something left to complete
        rid = DW.admit(plans, PROJECT, ACTOR, {"id": JOB, "expected_head": None,
                                               "resume_command": {"brief": "مستوصف"}}, building)
        result = S.complete_openings(plans, PROJECT, ACTOR, {"action": "complete_openings", "expected_head": rid})
        self.assertEqual(result["completed_3d"]["filled"]["doors"], 1)
        head = result["head"]
        before = rooms_of(S.workspace(plans, PROJECT, ACTOR).get(rid).model)
        after = rooms_of(S.workspace(plans, PROJECT, ACTOR).get(head).model)
        for rid_ in before:
            self.assertEqual([(f["x"], f["z"]) for f in before[rid_].get("furniture") or []],
                             [(f["x"], f["z"]) for f in after[rid_].get("furniture") or []], "not moved again")
        approve(plans, head)
        built = gltf(plans, head)
        drawn = drawn_corners(qa_clinic())
        for (room, fid), name in ((("level_0_reception", "f1"), "FURN|F0|level_0_reception|counter0"),
                                  (("level_0_er", "f3"), "FURN|F0|level_0_er|basin2")):
            lo, hi = extent(built, name)
            x, z, w, d = drawn[(room, fid)]
            self.assertLess(max(abs(lo[0] - x), abs(lo[2] - z), abs(hi[0] - x - w), abs(hi[2] - z - d)), EPS, name)

    def test_a_saved_version_is_never_moved_by_a_completion(self):
        """A version saved before this import read corners (no mark): «إكمال قيم
        المجسّم» completes its values and leaves every position as saved."""
        tmp, plans = store()
        self.addCleanup(tmp.cleanup)
        saved = qa_clinic()
        for room in rooms_of(saved).values():
            for door in room["doors"]:
                door.setdefault("material", "wood")
        rid = DW.admit(plans, PROJECT, ACTOR, {"id": JOB, "expected_head": None,
                                               "resume_command": {"brief": "مستوصف"}}, copy.deepcopy(saved))
        result = S.complete_openings(plans, PROJECT, ACTOR, {"action": "complete_openings", "expected_head": rid})
        after = rooms_of(S.workspace(plans, PROJECT, ACTOR).get(result["head"]).model)
        for rid_, room in rooms_of(saved).items():
            self.assertEqual([(f["x"], f["z"]) for f in room["furniture"]] if "furniture" in room else [],
                             [(f["x"], f["z"]) for f in after[rid_].get("furniture") or []], rid_)

    def test_items_that_fit_only_as_centres_are_left_as_centres(self):
        room = {"id": "r", "rect": [0, 0, 4, 4], "doors": [], "windows": [],
                "furniture": [{"id": "a", "kind": "desk", "x": 3.5, "z": 0.5, "w": 1.0, "d": 0.8, "h": 0.75}]}
        building = {"meta": {"type": "office"}, "floors": {"g": {"rooms": [room]}},
                    "levels": [{"id": "L0", "index": 0, "template": "g"}]}
        self.assertEqual(D.read_item_corners(building), 0, "its corner reading would leave the room")
        self.assertEqual((room["furniture"][0]["x"], building["meta"][D.ITEM_ANCHOR_KEY]), (3.5, D.ITEM_ANCHOR))
        self.assertEqual(D.read_item_corners(building), 0, "marked: never read again")


if __name__ == "__main__":
    unittest.main(verbosity=2)
