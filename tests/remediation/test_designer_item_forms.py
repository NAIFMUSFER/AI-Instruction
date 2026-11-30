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

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import acs_agent_designer as D  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
import acs_plan_drafting as DR  # noqa: E402
import acs_plan_ifc_elements as IFC  # noqa: E402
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
    wall). ``residue`` adds the items the 3D still cannot draw: furniture of a kind
    its library does not know, without a height, and stations of kinds it has no
    station for."""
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

    def test_what_the_3d_still_cannot_draw_is_removed_and_said_as_before(self):
        building = D.normalise_building(qa_warehouse(residue=True))
        rooms = rooms_of(building)
        self.assertEqual(rooms["l0_wc_m"]["furniture"], [], "a wc and a basin: no height, a kind the 3D library lacks")
        self.assertEqual(rooms["l0_battery"]["stations"], [], "a forklift charger, an eyewash: no 3D station kind")
        removed = [n for n in building["meta"]["assumptions"] if "فأُزيلت" in n]
        self.assertEqual(removed, ["لم يحدّد المصمم موضع بعض العناصر أو أبعادها، أو لم تكن قيمها صالحة للمجسّم، "
                                   "فأُزيلت من هذه النسخة: قطع الأثاث 2، محطات العمل 2."])
        self.assertEqual(len(rooms["l0_cold_store"]["racks"]) + len(rooms["l0_freezer"]["racks"]), 3, "the rest is kept")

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
        self.assertEqual(len(treads), 6, "six risers, as the designer stated")
        treads.sort(key=lambda b: b[1][0])
        self.assertLess(abs(treads[0][1][0] - x), EPS, "the lowest step at the west end")
        self.assertLess(abs(treads[-1][2][0] - (x + w)), EPS, "the highest at the east end")
        self.assertLess(abs(treads[0][1][1] - 0.15), EPS)
        self.assertLess(abs(treads[-1][2][1] - 1.2), EPS, "up to the dock level")
        self.assertEqual([b[1][1] < c[1][1] for b, c in zip(treads, treads[1:])], [True] * 5, "rising eastwards")
        for _, lo, hi, _ in treads:
            self.assertTrue(z - EPS <= lo[2] and hi[2] <= z + d + EPS, "across the room")
        p = project(self.revision, 0)
        sheet = DR.level_drafting(self.revision.model, 0, p["primitives"], p["source_map"])
        [drawn] = [s for s in sheet["stairs"] if s["room_id"] == "l0_level_steps"]
        self.assertEqual((drawn["basis"], drawn["risers_per_flight"], drawn["rise_m"]), ("STAIR_OBJECT", 6, 1.05))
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
        self.assertEqual({k: v for k, v in done["removed"].items() if v}, {"furniture": 2, "stations": 2},
                         "only what the 3D cannot draw: the wc, the basin, the charger and the eyewash")
        head = result["head"]
        ws = S.workspace(self.plans, PROJECT, ACTOR)
        model = ws.get(head).model
        rooms = rooms_of(model)
        for (rid, collection, iid), rect in drawn_rects(qa_warehouse()).items():
            item = next(i for i in rooms[rid][collection] if i["id"] == iid)
            got = plan_rect(rooms[rid], collection, item)
            self.assertTrue(all(abs(a - b) <= 1e-6 for a, b in zip(got, rect)), (rid, iid, got, rect))
        # N-4: the enclosed rooms are walled here as at import, said in the same line.
        for rid in ("l0_wc_m", "l0_lobby", "l0_break", "l0_battery", "l0_cold_store", "l0_anteroom", "l0_freezer"):
            self.assertEqual(rooms[rid].get("walls"), "full", rid)
        for rid in ("l0_corridor", "l0_corridor_wk", "l0_level_steps", "l0_corridor_dk"):
            self.assertNotIn("walls", rooms[rid], "an open zone stays open: " + rid)
        self.assertEqual(done["walled"], 7)
        notes = model["meta"]["assumptions"]
        walls = [n for n in notes if "فراغًا مغلقًا" in n]
        self.assertEqual(len(walls), 1)
        self.assertTrue(walls[0].startswith("لم تكن محدّدة في النسخة السابقة جدران 7 فراغًا مغلقًا في هذا المبنى الصناعي"),
                        walls[0])
        self.assertIn("لم تكن محدّدة في النسخة السابقة موضع بعض العناصر أو أبعادها، أو لم تكن قيمها صالحة للمجسّم، "
                      "فأُزيلت من هذه النسخة: قطع الأثاث 2، محطات العمل 2.", notes)
        self.assertNotIn("walls", rooms_of(ws.get(self.rid).model)["l0_wc_m"], "the approved version is unchanged")
        approve(self.plans, head)
        built = gltf(self.plans, head)
        self.assertEqual(built["extras"]["acs_plan_baseline"]["revision_id"], head)
        self.assertTrue(boxes(built, "FURN|F0|l0_cold_store|rack0r"), "the racks are built")
        self.assertTrue(boxes(built, "OBJ|F0|l0_level_steps|"), "the steps are built")
        self.assertTrue([n for n in built["nodes"] if n["name"].startswith("WALL|F0|l0_wc_m|")], "the wc has its walls")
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
                          any(result["completed_3d"]["filled"].values())), (7, False, False))


if __name__ == "__main__":
    unittest.main(verbosity=2)
