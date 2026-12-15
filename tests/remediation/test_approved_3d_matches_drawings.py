#!/usr/bin/env python3
"""The approved 3D shows the building the approved drawings show (live QA, 2026-11-30).

After the approved CAD/BIM exports were completed (QA E-4), two gaps remained on
an AI-designer warehouse:

1. Its approved 3D (glTF, acs_compiler) did not match its drawings: no envelope
   wall around the wall-less rooms, the dock-level cold store and staging at the
   ground floor instead of +1.20, and no stair in the designer's stair rooms.
2. Its enclosed rooms had no walls at all: a designer warehouse states no
   ``walls`` on its rooms, and in an industrial building such a room is an open
   operational zone unless it is an office, so the lobby, toilets, prayer room,
   plant rooms and cold store were drawn and built without walls.

The fixtures are shaped like the QA designer warehouse and clinic (the
designer's schema: no ``walls`` keys, ``floor_level`` on the levels' datum,
stair rooms with ``core_id`` and the designer's ``stair`` figures), admitted
and approved as the workspace does it. Offline: no provider call, no network.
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

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import acs_agent_designer as D  # noqa: E402
import acs_compiler as C  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
import acs_plan_drafting as DR  # noqa: E402
import acs_type_scopes as TS  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_persisted_commands import execute_persisted_plan_command  # noqa: E402
from acs_plan_projection import project  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402

PROJECT = "11111111-1111-4111-8111-111111111111"
ACTOR = "22222222-2222-4222-8222-222222222222"
JOB = "55555555-5555-4555-8555-555555555555"
RISER = 4.0 / 23
EPS = 1e-4


def door(i, edge, offset, width=1.0, height=2.1):
    return {"id": i, "edge": edge, "offset": offset, "width": width, "height": height}


def window(i, edge, offset, width=1.2):
    return {"id": i, "edge": edge, "offset": offset, "width": width, "sill": 0.9, "height": 1.4}


def qa_warehouse():
    """The QA designer warehouse's shape: no room states "walls"; the ground floor
    at +0.15 with the staging and cold store on the +1.20 dock level; a stair core
    with the designer's figures; docks onto a truck court open to the air."""
    stair = {"type": "U", "risers": 23, "riser_m": 0.174, "tread_m": 0.279, "flight_w": 1.25,
             "floor_landing_end": "W", "rise_m": 4.0, "top_landing": False}
    return {
        "meta": {"type": "warehouse", "title": "مستودع تبريد ولوجستيات", "units": "m",
                 "conventions": {"floor_level": "finished floor above the truck court (0.00)",
                                 "wall_h": "wall height above the room's own floor"}},
        "site": {"w": 40.0, "d": 40.0}, "floor_height": 4.0, "wall_h": 11.0, "wall_t": 0.2,
        "levels": [{"id": "L0", "index": 0, "name": "الدور الأرضي", "template": "level_0", "elevation": 0.15},
                   {"id": "L1", "index": 1, "name": "الدور الأول (الإداري)", "template": "level_1", "elevation": 4.15}],
        "floors": {
            "level_0": {"rooms": [
                {"id": "l0_lobby", "name": "الاستقبال والمدخل", "role": "lobby", "rect": [3.0, 6.0, 6.0, 5.0],
                 "floor_level": 0.15, "wall_h": 4.0,
                 "doors": [door("d_main", "N", 3.0, 1.2, 2.4)], "windows": [window("w_lobby", "N", 1.2)]},
                {"id": "stair_a", "name": "الدرج (أ)", "role": "stairs", "core_id": "core_stair_a",
                 "rect": [9.0, 6.0, 5.6, 2.7], "floor_level": 0.15, "wall_h": 4.0, "stair": stair,
                 "doors": [door("d_stair", "S", 1.0)], "windows": []},
                {"id": "l0_wc", "name": "دورة مياه رجال", "role": "toilet_male", "rect": [9.0, 8.7, 3.0, 2.3],
                 "floor_level": 0.15, "wall_h": 3.5, "doors": [door("d_wc", "S", 1.5)], "windows": []},
                {"id": "l0_prayer", "name": "مصلى", "role": "prayer_room", "rect": [12.0, 8.7, 2.6, 2.3],
                 "floor_level": 0.15, "wall_h": 3.5, "doors": [door("d_prayer", "S", 1.3)], "windows": []},
                {"id": "l0_corridor", "name": "ممر العمال", "role": "corridor", "rect": [3.0, 11.0, 11.6, 4.0],
                 "floor_level": 0.15, "wall_h": 4.0, "doors": [door("d_corr_out", "W", 2.0)], "windows": []},
                {"id": "l0_staging", "name": "منطقة التجهيز", "role": "staging", "rect": [14.6, 6.0, 16.0, 9.0],
                 "floor_level": 1.2, "wall_h": 11.0,
                 # FB-01: the interim exit gate holds approval of a hall left only through
                 # another room (WAREHOUSE_HALL_NO_EXIT); the QA shape gets a staff exit.
                 "doors": [door("d_staging_cold", "S", 8.0, 3.0, 3.0), door("d_staging_exit", "N", 8.0)],
                 "windows": [],
                 "docks": [{"id": "dock_e", "edge": "E", "offset": 2.5, "width": 3.0, "height": 3.0,
                            "count": 2, "pitch": 4.0}]},
                {"id": "l0_cold_store", "name": "المخزن المبرّد", "role": "cold_storage",
                 "rect": [3.0, 15.0, 27.6, 20.0], "floor_level": 1.2, "wall_h": 11.0, "doors": [], "windows": []},
                {"id": "l0_truck_court", "name": "ساحة الشاحنات", "role": "truck_court",
                 "rect": [30.6, 6.0, 8.0, 9.0], "doors": [], "windows": []},
            ]},
            "level_1": {"rooms": [
                {"id": "l1_manager", "name": "مكتب المدير", "role": "office", "rect": [3.0, 6.0, 6.0, 5.0],
                 "floor_level": 4.15, "wall_h": 3.8, "doors": [door("d_mgr", "E", 3.8)],
                 "windows": [window("w_mgr", "N", 3.0)]},
                {"id": "stair_a", "name": "الدرج (أ)", "role": "stairs", "core_id": "core_stair_a",
                 "rect": [9.0, 6.0, 5.6, 2.7], "floor_level": 4.15, "wall_h": 3.8,
                 "stair": dict(stair, top_landing=True), "doors": [door("d_stair_1", "S", 1.0)], "windows": []},
                {"id": "l1_open_office", "name": "مكتب مفتوح", "role": "open_office", "rect": [9.0, 8.7, 5.6, 2.3],
                 "floor_level": 4.15, "wall_h": 3.8, "doors": [], "windows": [window("w_open", "E", 1.1)]},
            ]},
        },
    }


def qa_clinic():
    """The QA designer clinic's shape: walled rooms (not industrial) and a stair
    core stated by its room only, on both floors."""
    def rooms(level):
        return [
            {"id": "stair_main", "name": "الدرج الرئيسي", "role": "stairs", "core_id": "stair_main",
             "rect": [12.0, 4.0, 5.2, 2.6], "doors": [door("d_st_%d" % level, "N", 1.0)], "windows": []},
            {"id": "corridor", "name": "الممر", "role": "corridor", "rect": [6.0, 2.0, 13.6, 2.0],
             "doors": [door("d_corr_%d" % level, "W", 1.0, 1.4)], "windows": []},
            {"id": "exam_%d" % level, "name": "عيادة", "role": "exam_room", "rect": [6.0, 4.0, 6.0, 4.0],
             "doors": [door("d_exam_%d" % level, "N", 3.0)], "windows": [window("w_exam_%d" % level, "S", 3.0)]},
        ]
    return {"meta": {"type": "polyclinic", "name": "مستوصف"}, "site": {"w": 24.0, "d": 12.0},
            "floor_height": 3.2, "wall_h": 3.0, "wall_t": 0.2,
            "levels": [{"id": "L0", "index": 0, "name": "الدور الأرضي", "template": "level_0"},
                       {"id": "L1", "index": 1, "name": "الدور الأول", "template": "level_1"}],
            "floors": {"level_0": {"rooms": rooms(0)}, "level_1": {"rooms": rooms(1)}}}


# FB-01: clinics and hospitals are closed during the trial at every save (the
# plan's own type is the last check). The QA clinic here stands for one saved
# before the closure, whose approved drawings, 3D and exports still open: it is
# saved with the closure lifted. The closure itself: test_trial_type_gate.py.
def trial_lifted():
    return patch.object(TS, "closed_types", frozenset)


class Approved:
    """A designer building normalised, admitted and approved as the workspace does it."""

    def __init__(self, raw, brief):
        self.tmp = tempfile.TemporaryDirectory()
        building = D.normalise_building(copy.deepcopy(raw))
        db = SQLitePlanStore(Path(self.tmp.name) / "p.sqlite3")
        db.create_project(PROJECT, owner_id=ACTOR)
        self.store = SQLitePlanStoreAdapter(db)
        self.rid = DW.admit(self.store, PROJECT, ACTOR, {"id": JOB, "expected_head": None,
                                                        "resume_command": {"brief": brief}}, building)
        execute_persisted_plan_command(self.store, PROJECT, {"action": "approve", "expected_head": self.rid,
                                                             "confirmed": True, "acknowledge_concept_only": True},
                                       actor_id=ACTOR, verifier=S.existing_geometry_verifier)
        self.revision = S.workspace(self.store, PROJECT, ACTOR).get(self.rid).revision
        self.model = self.revision.model
        raw_gltf = S.artifact(self.store, PROJECT, ACTOR, {"action": "artifact", "revision_id": self.rid,
                                                           "format": "gltf"})["data_base64"]
        self.gltf = json.loads(base64.b64decode(raw_gltf))

    def draft(self, level_index):
        p = project(self.revision, level_index)
        return DR.level_drafting(self.model, level_index, p["primitives"], p["source_map"])

    def close(self):
        self.tmp.cleanup()


def boxes(gltf, prefix=""):
    """{node name: (min xyz, max xyz)} from each node's POSITION accessor bounds."""
    out = []
    for node in gltf["nodes"]:
        if not node["name"].startswith(prefix):
            continue
        accessor = gltf["accessors"][gltf["meshes"][node["mesh"]]["primitives"][0]["attributes"]["POSITION"]]
        out.append((node["name"], accessor["min"], accessor["max"], node.get("extras") or {}))
    return out


def solid_at(gltf, prefix, x, y, z):
    return [name for name, lo, hi, _ in boxes(gltf, prefix)
            if lo[0] - EPS <= x <= hi[0] + EPS and lo[1] - EPS <= y <= hi[1] + EPS and lo[2] - EPS <= z <= hi[2] + EPS]


def envelope_wall(name):
    """An envelope wall node: WALL|F<level>|<room>|env<edge><k>_seg<n>."""
    parts = name.split("|")
    return parts[0] == "WALL" and len(parts) > 3 and parts[3].startswith("env")


def compiled(building):
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "m.gltf"
        C.compile_building(building, str(out))
        return json.loads(out.read_text(encoding="utf-8"))


def rooms_of(model, template):
    return {r["id"]: r for r in model["floors"][template]["rooms"]}


class EnclosedWarehouseRoomsAreWalledAtImport(unittest.TestCase):
    def test_enclosed_uses_get_walls_and_open_zones_stay_open(self):
        building = D.normalise_building(qa_warehouse())
        ground, upper = rooms_of(building, "level_0"), rooms_of(building, "level_1")
        for rid in ("l0_lobby", "stair_a", "l0_wc", "l0_prayer", "l0_cold_store"):
            self.assertEqual(ground[rid].get("walls"), "full", rid)
        self.assertEqual(upper["l1_open_office"].get("walls"), "full", "an office is enclosed")
        for rid in ("l0_corridor", "l0_staging", "l0_truck_court"):
            self.assertNotIn("walls", ground[rid], "an open zone keeps the open-zone default: " + rid)
        self.assertNotIn("walls", upper["l1_manager"], "an office is already walled by the default")
        notes = [a for a in building["meta"]["assumptions"] if "فراغًا مغلقًا" in a]
        self.assertEqual(len(notes), 1, "one line, in Arabic")
        self.assertTrue(notes[0].startswith("لم يحدّد المصمم جدران 7 فراغًا مغلقًا"), notes[0])
        self.assertIn("المخزن المبرّد", notes[0])
        self.assertEqual(D.normalise_building(copy.deepcopy(building)), building, "stable on a second pass")

    def test_a_stated_wall_a_storage_floor_and_other_buildings_are_left_as_they_are(self):
        building = qa_warehouse()
        ground = rooms_of(building, "level_0")
        ground["l0_cold_store"]["walls"] = "none"                     # stated: kept
        ground["l0_corridor"]["role"] = "storage"                      # a storage floor with its racks
        ground["l0_corridor"]["racks"] = [{"id": "r1", "x": 1, "z": 1, "w": 8, "d": 2.2, "h": 6}]
        ground["l0_prayer"]["role"] = "storage"                        # a store room behind a door
        D.state_enclosed_walls(building)
        self.assertEqual(ground["l0_cold_store"]["walls"], "none")
        self.assertNotIn("walls", ground["l0_corridor"])
        self.assertEqual(ground["l0_prayer"]["walls"], "full")
        clinic = D.normalise_building(qa_clinic())
        self.assertFalse(any("walls" in r for f in clinic["floors"].values() for r in f["rooms"]),
                         "outside an industrial building a room without walls is already walled")

    def test_the_designer_is_told_to_state_walls_for_every_warehouse_room(self):
        self.assertIn('In a warehouse or factory every room states "walls"', D.SYSTEM)


class Fixtures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.warehouse = Approved(qa_warehouse(), "مستودع تبريد")
        with trial_lifted():
            cls.clinic = Approved(qa_clinic(), "مستوصف")

    @classmethod
    def tearDownClass(cls):
        cls.warehouse.close()
        cls.clinic.close()


class TheDrawingsWallTheEnclosedRooms(Fixtures):
    def test_lobby_toilet_prayer_and_cold_store_have_walls_on_the_sheet(self):
        tags = {t["role"]: t for t in self.warehouse.draft(0)["tags"]}
        for role in ("lobby", "toilet_male", "prayer_room", "cold_storage"):
            self.assertEqual(sorted(tags[role]["walls_present"]), ["E", "N", "S", "W"], role)
            self.assertLess(tags[role]["net_area_m2"], tags[role]["axis_area_m2"], role)


class TheApproved3dBuildsTheEnvelope(Fixtures):
    def test_the_3d_builds_each_envelope_piece_the_drawings_draw(self):
        gltf = self.warehouse.gltf
        pieces = [p for p in self.warehouse.draft(0)["elements"]["wall_pieces"]
                  if p["basis"] == "ENVELOPE_OF_OPEN_PLAN"]
        self.assertEqual(sorted((p["room"], p["edge"]) for p in pieces),
                         [("l0_corridor", "W"), ("l0_staging", "E"), ("l0_staging", "N")])
        envelope = boxes(gltf, "WALL|F0|")
        self.assertTrue([b for b in envelope if envelope_wall(b[0])], "envelope wall nodes")
        for p in pieces:
            y = 0.15 + p["base"] + 0.2                                 # just above the room's own floor
            for u in (p["u0"] + 0.3, p["u1"] - 0.3):
                x, z = (u, p["fixed"]) if p["axis"] == "x" else (p["fixed"], u)
                self.assertTrue(solid_at(gltf, "WALL|F0|", x, y, z), (p["room"], p["edge"], u))
        parity = gltf["scenes"][0]["extras"]["acs_plan_parity"]
        self.assertEqual(parity["envelope_walls"][0]["pieces"], len(pieces))
        self.assertIn("محيط المبنى جدار كما في المخططات؛ الفراغات المفتوحة بلا جدران داخلية", parity["notes_ar"])

    def test_dock_doors_and_an_outside_door_open_the_envelope(self):
        gltf = self.warehouse.gltf
        for z in (8.5, 12.5):                                          # the two dock doors, 3 m high, at +1.20
            self.assertFalse(solid_at(gltf, "WALL|", 30.6, 1.2 + 1.5, z), z)
            self.assertTrue(solid_at(gltf, "WALL|", 30.6, 1.2 + 4.0, z), "the wall over the dock door")
        self.assertTrue(solid_at(gltf, "WALL|", 30.6, 1.2 + 1.5, 10.5), "between the dock doors")
        self.assertFalse(solid_at(gltf, "WALL|", 3.0, 0.15 + 1.0, 13.0), "the corridor's outside door")
        self.assertTrue(solid_at(gltf, "WALL|", 3.0, 0.15 + 1.0, 11.8))
        self.assertFalse(solid_at(gltf, "WALL|", 34.0, 1.0, 6.0), "no wall around the truck court")
        self.assertFalse(solid_at(gltf, "WALL|", 20.0, 2.0, 10.0), "no internal wall in the open staging")

    def test_a_door_listed_by_one_room_opens_its_neighbours_wall(self):
        gltf = self.warehouse.gltf
        # The staging lists a 3 m door into the cold store, which the import walled.
        self.assertFalse(solid_at(gltf, "WALL|F0|l0_cold_store|", 22.6, 1.2 + 1.5, 15.0))
        self.assertTrue(solid_at(gltf, "WALL|F0|l0_cold_store|", 22.6, 1.2 + 4.0, 15.0), "its lintel")
        self.assertTrue(solid_at(gltf, "WALL|F0|l0_cold_store|", 18.0, 1.2 + 1.5, 15.0))
        draft = self.warehouse.draft(0)
        self.assertTrue(any(abs(d["fixed"] - 15.0) < EPS and d["a"] < 22.6 < d["b"] for d in draft["doors"]),
                        "the drawing shows the same door")


class SplitLevelsStandOnTheirFloor(Fixtures):
    def test_the_dock_level_rooms_are_raised_to_plus_1_20(self):
        gltf = self.warehouse.gltf
        for rid in ("l0_cold_store", "l0_staging"):
            raised = boxes(gltf, "FLOOR|F0|%s|raised_" % rid)
            self.assertTrue(raised, rid)
            self.assertAlmostEqual(max(hi[1] for _, _, hi, _ in raised), 1.2, places=6)
            self.assertAlmostEqual(min(lo[1] for _, lo, _, _ in raised), 0.15, places=6, msg="solid to the plate")
        walls = boxes(gltf, "WALL|F0|l0_cold_store|")
        self.assertAlmostEqual(min(lo[1] for _, lo, _, _ in walls), 1.2, places=6, msg="its walls stand on its floor")
        self.assertAlmostEqual(max(hi[1] for _, _, hi, _ in walls), 1.2 + 11.0, places=6)
        lobby = boxes(gltf, "WALL|F0|l0_lobby|")
        self.assertAlmostEqual(min(lo[1] for _, lo, _, _ in lobby), 0.15, places=6)
        self.assertFalse(boxes(gltf, "FLOOR|F0|l0_lobby|raised_"))
        floors = {(r["level_index"], r["room_id"]): r["floor_level_m"]
                  for r in gltf["scenes"][0]["extras"]["acs_plan_parity"]["raised_floors"]}
        self.assertEqual(floors, {(0, "l0_staging"): 1.2, (0, "l0_cold_store"): 1.2})

    def test_a_sunken_room_opens_the_plate_and_stands_below_it(self):
        model = {"meta": {"type": "residential"}, "site": {"w": 12, "d": 10}, "floor_height": 3.2, "wall_h": 3.0,
                 "wall_t": 0.2, "levels": [{"index": 0, "template": "g"}],
                 "floors": {"g": {"rooms": [
                     {"id": "hall", "role": "living", "rect": [0, 0, 6, 5], "doors": [], "windows": []},
                     {"id": "pit", "role": "majlis", "rect": [6, 0, 4, 5], "floor_level": -0.45,
                      "doors": [], "windows": []}]}}}
        gltf = compiled(model)
        self.assertFalse(solid_at(gltf, "FLOOR|F0|slab|", 8.0, -0.05, 2.5), "the level plate is open over it")
        sunken = boxes(gltf, "FLOOR|F0|pit|sunken_")
        self.assertAlmostEqual(max(hi[1] for _, _, hi, _ in sunken), -0.45, places=6)
        self.assertAlmostEqual(min(lo[1] for _, lo, _, _ in boxes(gltf, "WALL|F0|pit|")), -0.45, places=6)


class StairRoomsHoldTheirStair(Fixtures):
    def test_the_designers_stated_stair_is_built_tread_by_tread(self):
        gltf = self.warehouse.gltf
        parts = boxes(gltf, "OBJ|F0|stair_a|stair_room|")
        self.assertEqual(len(parts), 11 + 1 + 10, "flight A, the half landing, flight B")
        self.assertFalse(boxes(gltf, "OBJ|F1|stair_a|stair_room|"), "built once, on the floor it rises from")
        first = next(b for b in parts if b[0].endswith("flight_a_01"))
        self.assertAlmostEqual(first[2][1], 0.15 + RISER, places=5)
        landing = next(b for b in parts if b[0].endswith("half_landing"))
        self.assertAlmostEqual(landing[2][1], 0.15 + 12 * RISER, places=5)
        last = next(b for b in parts if b[0].endswith("flight_b_10"))
        self.assertAlmostEqual(last[2][1], 0.15 + 22 * RISER, places=5)
        for _, lo, hi, extras in parts:
            self.assertTrue(9.0 + 0.1 - EPS <= lo[0] and hi[0] <= 14.6 - 0.1 + EPS, "inside the stair room")
            self.assertTrue(6.0 + 0.1 - EPS <= lo[2] and hi[2] <= 8.7 - 0.1 + EPS)
            self.assertEqual({k: extras["acs_stair_room"][k] for k in ("room_id", "core_id", "source_level_index",
                                                                       "target_level_index")},
                             {"room_id": "stair_a", "core_id": "core_stair_a", "source_level_index": 0,
                              "target_level_index": 1})
        [row] = gltf["scenes"][0]["extras"]["acs_plan_parity"]["stair_rooms"]
        self.assertEqual((row["risers"], row["tread_m"], row["flight_width_m"], row["rise_m"]), (23, 0.279, 1.25, 4.0))
        self.assertEqual((row["stated"], row["drafting_defaults"], row["fitted"]),
                         (["flight_width_m", "risers", "tread_m"], [], []))

    def test_the_floor_above_is_open_over_the_flights(self):
        gltf = self.warehouse.gltf
        upper = self.warehouse.draft(1)
        [stair] = [s for s in upper["stairs"] if s["room_id"] == "stair_a"]
        self.assertEqual(stair["role"], "down")
        x, z = stair["landing_center"]                                 # over the half landing
        self.assertFalse(solid_at(gltf, "FLOOR|F1|slab|", x, 4.15 - 0.05, z))
        self.assertTrue(solid_at(gltf, "FLOOR|F1|slab|", 6.0, 4.15 - 0.05, 8.0), "the rest of the plate")

    def test_a_stair_room_without_figures_uses_the_drafting_defaults_and_says_so(self):
        gltf = self.clinic.gltf
        self.assertEqual(len(boxes(gltf, "OBJ|F0|stair_main|stair_room|")), 8 + 1 + 8, "18 risers at 3.2 m")
        parity = gltf["scenes"][0]["extras"]["acs_plan_parity"]
        [row] = parity["stair_rooms"]
        self.assertEqual(row["drafting_defaults"], ["risers", "tread_m", "flight_width_m"])
        self.assertIn("الدرج مبني داخل غرفته كما في المخططات، وما لم يذكره النموذج من قيمه من قيم الرسم القياسية",
                      parity["notes_ar"])
        self.assertFalse(parity["envelope_walls"], "the clinic's rooms state their walls: nothing added")


class OtherBuildingsAreUnchanged(unittest.TestCase):
    def test_walled_rooms_without_stairs_or_split_levels_add_nothing(self):
        clinic = qa_clinic()
        for floor in clinic["floors"].values():
            floor["rooms"] = [r for r in floor["rooms"] if r["role"] != "stairs"]
        gltf = compiled(clinic)
        self.assertNotIn("acs_plan_parity", gltf["scenes"][0]["extras"])
        names = [n["name"] for n in gltf["nodes"]]
        self.assertFalse([n for n in names if envelope_wall(n) or "|stair_room|" in n or "raised_" in n])

    def test_a_local_warehouse_inside_its_envelope_room_gets_no_wall_around_its_zones(self):
        model = json.loads((ROOT / "tests/phase3/fixtures/base_fixtures.json").read_text(encoding="utf-8"))["warehouse"]
        pieces = DR.level_drafting(model, 0, [], [])["elements"]["wall_pieces"]
        self.assertFalse([p for p in pieces if p["basis"] == "ENVELOPE_OF_OPEN_PLAN"],
                         "the zones lie inside the walled envelope room: their edges are not the outline")
        gltf = compiled(model)
        self.assertFalse([n for n in gltf["nodes"] if envelope_wall(n["name"])])
        self.assertFalse(solid_at(gltf, "WALL|", 0.0, 1.0, 15.0), "the receiving's door opens the envelope wall")
        self.assertTrue(solid_at(gltf, "WALL|", 0.0, 1.0, 10.0))


if __name__ == "__main__":
    unittest.main(verbosity=2)
