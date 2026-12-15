#!/usr/bin/env python3
"""Approved CAD/BIM exports carry the whole building (live QA engineer report E-4, 2026-11-29).

On the approved versions of an AI-designer warehouse and clinic the exports lost
most of the building: no stairs on any level (``"stairs": 0`` in every drafting
manifest); no wall on the warehouse ground floor (its open-plan rooms state no
walls, so ``wall_outlines: 0``, an empty A-WALL layer and net area = axis area);
an IFC4 of spaces only (no wall, door, window, slab or stair, no area quantity,
and ``"losses": []``); the dock-level cold store and staging at the ground floor
instead of +1.20; and SVG/DXF files of the floor on screen only.

The fixtures are shaped like those designer buildings (the designer's schema,
normalised and admitted as the workspace admits a design, approved through the
real review): a warehouse whose open-plan zones state ``walls: "none"``, whose
cold store and staging stand on the +1.20 dock level (``floor_level``), with a
stair core stated by the designer (risers, tread, flight width), and a clinic
whose stair cores state nothing but their rooms. Offline: no provider call, no
network, no live data. Needs ezdxf (pinned in requirements.txt).
"""
from __future__ import annotations

import base64
import copy
import json
import re
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import acs_agent_designer as D  # noqa: E402

import acs_designer_workspace as DW  # noqa: E402
import acs_plan_drafting as DR  # noqa: E402
import acs_type_scopes as TS  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_persisted_commands import execute_persisted_plan_command  # noqa: E402
from acs_plan_projection import project  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402
from tools import acs_plan_cad_export as CAD  # noqa: E402
from tools import acs_plan_ifc_export as IFC  # noqa: E402

PROJECT = "11111111-1111-4111-8111-111111111111"
ACTOR = "22222222-2222-4222-8222-222222222222"
JOB = "55555555-5555-4555-8555-555555555555"
SVG = "{http://www.w3.org/2000/svg}"


def door(i, edge, offset, width=1.0, height=2.1):
    return {"id": i, "edge": edge, "offset": offset, "width": width, "height": height}


def window(i, edge, offset, width=1.2):
    return {"id": i, "edge": edge, "offset": offset, "width": width, "sill": 0.9, "height": 1.4}


def designer_warehouse():
    """A cold-store warehouse in the designer's schema: an admin block at grade
    (+0.15), open-plan staging and cold store on the +1.20 dock level, a stair core
    with the designer's own figures, and a truck court open to the air."""
    stair = {"type": "U", "risers": 23, "riser_m": 0.174, "tread_m": 0.279, "flight_w": 1.25,
             "floor_landing_end": "W", "rise_m": 4.0}
    return {
        "meta": {"type": "warehouse", "name": "مستودع تبريد",
                 "conventions": {"floor_level": "finished floor above the truck court (0.00)"}},
        "site": {"w": 40.0, "d": 40.0}, "floor_height": 4.0, "wall_h": 11.0, "wall_t": 0.2,
        "levels": [{"id": "L0", "index": 0, "name": "الدور الأرضي", "template": "level_0", "elevation": 0.15},
                   {"id": "L1", "index": 1, "name": "الدور الأول (الإداري)", "template": "level_1", "elevation": 4.15}],
        "floors": {
            "level_0": {"rooms": [
                {"id": "l0_lobby", "name": "الاستقبال", "role": "lobby", "rect": [3.0, 6.0, 6.0, 5.0],
                 "floor_level": 0.15, "wall_h": 3.8,
                 "doors": [door("d_main", "N", 3.0, 1.2, 2.4), door("d_lobby_corr", "S", 3.0)],
                 "windows": [window("w_lobby", "N", 1.2)]},
                {"id": "stair_a", "name": "الدرج (أ)", "role": "stairs", "core_id": "core_stair_a",
                 "rect": [9.0, 6.0, 5.6, 2.7], "floor_level": 0.15, "wall_h": 3.8, "stair": stair,
                 "doors": [door("d_stair", "S", 1.0)], "windows": []},
                {"id": "l0_office", "name": "مكتب الاستلام", "role": "office", "rect": [9.0, 8.7, 5.6, 2.3],
                 "floor_level": 0.15, "wall_h": 3.8, "doors": [door("d_office", "S", 2.8)],
                 "windows": []},
                {"id": "l0_corridor", "name": "ممر العمال", "role": "corridor", "rect": [3.0, 11.0, 11.6, 4.0],
                 "floor_level": 0.15, "wall_h": 3.8, "doors": [door("d_corr_staging", "E", 2.0)], "windows": []},
                {"id": "l0_staging", "name": "منطقة الاستلام والشحن", "role": "staging", "walls": "none",
                 "rect": [14.6, 6.0, 16.0, 9.0], "floor_level": 1.2, "wall_h": 11.0,
                 "doors": [], "windows": [],
                 "docks": [{"id": "dock_e", "edge": "E", "offset": 2.5, "width": 3.0, "height": 3.0,
                            "count": 2, "pitch": 4.0}]},
                {"id": "l0_cold_store", "name": "التخزين المبرّد", "role": "cold_storage", "walls": "none",
                 "rect": [3.0, 15.0, 27.6, 20.0], "floor_level": 1.2, "wall_h": 11.0,
                 # FB-01: the interim exit gate holds approval of a hall left only through
                 # another room (WAREHOUSE_HALL_NO_EXIT); the hall gets a staff exit.
                 "doors": [door("d_cold_exit", "S", 4.0)], "windows": []},
                {"id": "l0_truck_court", "name": "ساحة الشاحنات", "role": "truck_court", "walls": "none",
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


def designer_clinic():
    """A two-storey clinic in the designer's schema: walled rooms, a stair core and a
    lift on both floors stated by room only, and an entrance porch open to the air."""
    def rooms(level):
        return [
            {"id": "stair_main", "name": "الدرج الرئيسي", "role": "stairs", "core_id": "stair_main",
             "rect": [12.0, 4.0, 5.2, 2.6], "doors": [door("d_st_%d" % level, "N", 1.0)], "windows": []},
            {"id": "lift_1", "name": "مصعد", "role": "elevator", "core_id": "lift_1",
             "rect": [17.2, 4.0, 2.4, 2.6], "doors": [door("d_lift_%d" % level, "N", 1.2, 1.1)], "windows": []},
            {"id": "corridor", "name": "الممر", "role": "corridor", "rect": [6.0, 2.0, 13.6, 2.0],
             "doors": [door("d_corr_%d" % level, "W", 1.0, 1.4)], "windows": []},
            {"id": "exam_%d" % level, "name": "عيادة %d" % (level + 1), "role": "exam_room",
             "rect": [6.0, 4.0, 6.0, 4.0], "doors": [door("d_exam_%d" % level, "N", 3.0)],
             "windows": [window("w_exam_%d" % level, "S", 3.0, 1.5)]},
        ]
    ground = rooms(0) + [{"id": "porch", "name": "مظلة المدخل", "role": "porch", "walls": "none",
                          "rect": [3.0, 2.0, 3.0, 2.0], "doors": [], "windows": []}]
    return {"meta": {"type": "polyclinic", "name": "مستوصف"}, "site": {"w": 24.0, "d": 12.0},
            "floor_height": 3.2, "wall_h": 3.0, "wall_t": 0.2,
            "levels": [{"id": "L0", "index": 0, "name": "الدور الأرضي", "template": "level_0"},
                       {"id": "L1", "index": 1, "name": "الدور الأول", "template": "level_1"}],
            "floors": {"level_0": {"rooms": ground}, "level_1": {"rooms": rooms(1)}}}


# FB-01: clinics and hospitals are closed during the trial at every save (the
# plan's own type is the last check). The QA clinic here stands for one saved
# before the closure, whose approved drawings, 3D and exports still open: it is
# saved with the closure lifted. The closure itself: test_trial_type_gate.py.
def trial_lifted():
    return patch.object(TS, "closed_types", frozenset)


class Approved:
    """A designer building admitted and approved as the workspace does it."""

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
        self.ws = S.workspace(self.store, PROJECT, ACTOR)
        self.revision = self.ws.get(self.rid).revision
        self.model = self.revision.model

    def artifact(self, fmt, level_index=None):
        command = {"action": "artifact", "revision_id": self.rid, "format": fmt}
        if level_index is not None:
            command["level_index"] = level_index
        result = S.artifact(self.store, PROJECT, ACTOR, command)
        return base64.b64decode(result["data_base64"]), result["receipt"]

    def draft(self, level_index):
        p = project(self.revision, level_index)
        return DR.level_drafting(self.model, level_index, p["primitives"], p["source_map"])

    def close(self):
        self.tmp.cleanup()


def inside(loops, x, z):
    hit = False
    for loop in loops:
        for (x1, z1), (x2, z2) in zip(loop, loop[1:] + loop[:1]):
            if (z1 > z) != (z2 > z) and x < x1 + (z - z1) * (x2 - x1) / (z2 - z1):
                hit = not hit
    return hit


def dxf_layers(raw: bytes) -> dict:
    import io
    import ezdxf
    doc = ezdxf.read(io.StringIO(raw.decode("utf-8")))
    counts = {}
    for entity in doc.modelspace():
        counts[entity.dxf.layer] = counts.get(entity.dxf.layer, 0) + 1
    return counts


class Fixtures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.warehouse = Approved(designer_warehouse(), "مستودع تبريد")
        with trial_lifted():
            cls.clinic = Approved(designer_clinic(), "مستوصف")

    @classmethod
    def tearDownClass(cls):
        cls.warehouse.close()
        cls.clinic.close()


class StairsOnEveryLevel(Fixtures):
    def test_stair_rooms_are_drawn_up_below_and_down_above(self):
        for case, cores in ((self.warehouse, {"stair_a"}), (self.clinic, {"stair_main"})):
            ground, upper = case.draft(0), case.draft(1)
            for draft, role, arrow in ((ground, "up", "صعود"), (upper, "down", "نزول")):
                rooms = {s["room_id"]: s for s in draft["stairs"]}
                self.assertEqual(set(rooms), cores, "every stair core is drawn on every level it serves")
                for stair in rooms.values():
                    self.assertEqual(stair["role"], role)
                    self.assertEqual([a["label"] for a in stair["arrows"]], [arrow], "arrow and label")
                    self.assertGreater(len(stair["solid"]) + len(stair["overhead"]), 20,
                                       "treads, stringers and landing")
            up = ground["stairs"][0]
            self.assertIsNotNone(up["break"], "the 1.2 m cut crosses the flight going up")
            self.assertTrue(up["overhead"], "what is above the cut is dashed")
            tag = next(t for t in ground["tags"] if t["role"] == "stairs")
            self.assertEqual(tag["center"], up["landing_center"], "the stair's name sits on its landing")

    def test_the_designers_stated_stair_is_drawn_as_stated_and_any_other_is_disclosed(self):
        stated = self.warehouse.draft(0)["stairs"][0]
        self.assertEqual((stated["risers_total"], stated["tread_m"], stated["flight_width_m"], stated["rise_m"]),
                         (23, 0.279, 1.25, 4.0))
        self.assertEqual((stated["drafting_defaults"], stated["fitted"], stated["floor_landing_end"]), ([], [], "W"))
        self.assertNotIn("stair_room_flights_from_drafting_standards", self.warehouse.draft(0)["drafting_defaults"])
        fitted = self.clinic.draft(0)
        self.assertEqual(fitted["stairs"][0]["drafting_defaults"], ["risers", "tread_m", "flight_width_m"])
        self.assertEqual(fitted["stairs"][0]["risers_total"], 18, "3.2 m at the 178 mm general maximum riser")
        self.assertIn("stair_room_flights_from_drafting_standards", fitted["drafting_defaults"])

    def test_every_sheet_format_counts_the_stairs(self):
        for case in (self.warehouse, self.clinic):
            _, pdf = case.artifact("pdf")
            # The admission adds the unoccupied roof deck (its own page, no stair room).
            self.assertEqual([page["drafting"]["counts"]["stairs"] for page in pdf["pages"]],
                             [1, 1] + [0] * (len(pdf["pages"]) - 2))
            for fmt in ("svg", "dxf"):
                for level in (0, 1):
                    raw, receipt = case.artifact(fmt, level)
                    self.assertEqual(receipt["drafting"]["counts"]["stairs"], 1, (fmt, level))
                    if fmt == "dxf":
                        self.assertGreater(dxf_layers(raw).get("A-FLOR-STRS", 0), 20)
                    else:
                        root = ET.fromstring(raw.decode("utf-8"))
                        self.assertTrue(root.findall(".//%spath[@class='A-FLOR-STRS']" % SVG))


class EnvelopeAroundOpenPlans(Fixtures):
    def test_the_warehouse_ground_floor_has_its_walls(self):
        draft = self.warehouse.draft(0)
        loops = draft["walls"]["cut"]
        self.assertTrue(loops, "wall outlines on the ground floor")
        self.assertTrue(inside(loops, 3.0, 25.0), "the cold store's west outline is a wall")
        self.assertTrue(inside(loops, 20.0, 35.0), "the cold store's south outline is a wall")
        self.assertTrue(inside(loops, 30.6, 10.5), "the staging's east wall faces the truck court")
        self.assertTrue(inside(loops, 30.6, 14.5))
        self.assertFalse(inside(loops, 20.0, 15.0), "no internal wall between the two open-plan zones")
        self.assertFalse(inside(loops, 34.0, 6.0), "the truck court is open to the air: no envelope around it")
        self.assertFalse(inside(loops, 30.6, 8.5), "a dock door opens the envelope")
        self.assertIn("envelope_wall_on_open_plan_outline", draft["drafting_defaults"])
        cold = next(t for t in draft["tags"] if t["role"] == "cold_storage")
        self.assertLess(cold["net_area_m2"], cold["axis_area_m2"], "net area is to the wall faces")
        # West, east and south are the envelope (half a wall each); north opens to the corridor and staging.
        self.assertAlmostEqual(cold["net_area_m2"], (27.6 - 0.2) * (20.0 - 0.1), places=6)
        self.assertIsNotNone(draft["gross_area_outer_faces_m2"])
        self.assertGreater(draft["gross_area_outer_faces_m2"], sum(
            t["axis_area_m2"] for t in draft["tags"] if t["role"] != "truck_court") - 1e-6)
        self.assertEqual(cold.get("floor_level_m"), 1.2, "the dock level is on the room's tag")

    def test_the_dxf_wall_layer_and_the_pdf_area_table_carry_the_walls(self):
        raw, receipt = self.warehouse.artifact("dxf", 0)
        self.assertGreater(receipt["drafting"]["counts"]["wall_outlines"], 0)
        self.assertGreater(dxf_layers(raw).get("A-WALL", 0), 0, "A-WALL is not empty")
        _, pdf = self.warehouse.artifact("pdf")
        ground = pdf["pages"][0]["drafting"]
        self.assertGreater(ground["counts"]["wall_outlines"], 0)
        self.assertLess(ground["net_area_total_m2"], sum(
            t["axis_area_m2"] for t in self.warehouse.draft(0)["tags"]))

    def test_rooms_that_state_walls_keep_them_and_a_porch_stays_open(self):
        draft = self.clinic.draft(0)
        loops = draft["walls"]["cut"]
        self.assertTrue(inside(loops, 7.0, 8.0), "the exam room's own south wall")
        self.assertFalse(inside(loops, 3.0, 3.0), "the porch is open to the air: no wall around it")
        self.assertNotIn("envelope_wall_on_open_plan_outline", draft["drafting_defaults"],
                         "a building whose rooms state their walls gets nothing added")


class Ifc4CarriesTheBuilding(Fixtures):
    def ifc(self, case):
        raw, receipt = case.artifact("ifc")
        return raw.decode("utf-8"), receipt

    def test_walls_doors_windows_slabs_stairs_and_quantities(self):
        for case in (self.warehouse, self.clinic):
            text, receipt = self.ifc(case)
            self.assertEqual(receipt["schema"], "acs.plan-ifc-export/1.2")
            self.assertEqual(receipt["ifc_scope"], "APPROVED_PLAN_ELEMENTS")
            elements = receipt["ifc_elements"]
            for key in ("wall_count", "door_count", "window_count", "slab_count", "stair_count"):
                self.assertGreater(elements[key], 0, key)
            for key, entity in IFC.ELEMENT_ENTITIES.items():
                self.assertEqual(text.count("=%s(" % entity), elements[key], entity)
            self.assertEqual(text.count("'Qto_SpaceBaseQuantities'"), elements["space_count"])
            self.assertIn("'NetFloorArea'", text)
            self.assertIn("'GrossFloorArea'", text)
            self.assertIn("IFCRELVOIDSELEMENT", text)
            self.assertIn("IFCRELFILLSELEMENT", text)
            self.assertIn("'Pset_WallCommon'", text)
            self.assertNotIn("IFCWALLSTANDARDCASE", text, "never the general exporter's placeholder walls")
            self.assertEqual(elements["stair_count"], 1, "each stair connection once, on the floor it rises from")

    def test_losses_say_what_is_not_exported(self):
        for case in (self.warehouse, self.clinic):
            _, receipt = self.ifc(case)
            self.assertTrue(receipt["losses"], "never an empty list")
            self.assertEqual(receipt["losses"], receipt["ifc_manifest"]["losses"])
            messages = " ".join(row["message"] for row in receipt["losses"])
            self.assertIn("slab thickness", messages)
            self.assertIn("materials", messages)
        _, clinic = self.ifc(self.clinic)
        self.assertTrue(any("drafting standards" in row["message"] for row in clinic["losses"]),
                        "a stair the model does not state is disclosed")
        _, warehouse = self.ifc(self.warehouse)
        self.assertTrue(any("split levels" in row["message"] for row in warehouse["losses"]))

    def test_split_level_rooms_stand_on_the_dock_level(self):
        text, receipt = self.ifc(self.warehouse)
        rows = dict(re.findall(r"^(#\d+)=(.*);$", text, re.M))

        def world_z(placement):
            z = 0.0
            while placement and placement != "$":
                parent, axis = re.match(r"IFCLOCALPLACEMENT\((#\d+|\$),(#\d+)\)", rows[placement]).groups()
                point = re.match(r"IFCAXIS2PLACEMENT3D\((#\d+),", rows[axis]).group(1)
                z += float(re.match(r"IFCCARTESIANPOINT\(\(([^)]*)\)\)", rows[point]).group(1).split(",")[2])
                placement = parent
            return round(z, 6)

        # A space's plan id is its ACS_SpaceSource RoomId (its LongName is its Arabic name and floor).
        values = {ref: m.group(1) for ref, body in rows.items()
                  for m in [re.match(r"IFCPROPERTYSINGLEVALUE\('RoomId',\$,IFCIDENTIFIER\('([^']*)'\),\$\)", body)] if m}
        sources = {ref: values[m.group(1)] for ref, body in rows.items()
                   for m in [re.match(r"IFCPROPERTYSET\('[^']*',#\d+,'ACS_SpaceSource',\$,\((#\d+)\)\)", body)] if m}
        room_of = {m.group(1): sources[m.group(2)] for body in rows.values()
                   for m in [re.match(r"IFCRELDEFINESBYPROPERTIES\('[^']*',#\d+,\$,\$,\((#\d+)\),(#\d+)\)", body)]
                   if m and m.group(2) in sources}
        z = {}
        for ref, body in rows.items():
            if body.startswith("IFCSPACE("):
                args = body[len("IFCSPACE("):].split(",")
                self.assertNotIn(args[7].strip("'"), room_of.values(), "LongName is the space's name, not its id")
                z[room_of[ref]] = world_z(args[5])
        self.assertEqual(z["l0_cold_store"], 1.2, "the cold store's floor is at +1.20, not the storey's +0.15")
        self.assertEqual(z["l0_staging"], 1.2)
        self.assertEqual(z["l0_lobby"], 0.15)
        self.assertEqual(receipt["ifc_elements"]["split_level_spaces"], 2)

    def test_the_receipt_verifies_and_a_removed_wall_is_caught(self):
        case = self.warehouse
        ws = case.ws
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "approved.ifc"
            IFC.export_approved_ifc(ws, case.rid, out)
            self.assertTrue(IFC.verify_ifc_export(out)["ok"])
            receipt = json.loads(Path(str(out) + ".baseline.json").read_text(encoding="utf-8"))
            lines = out.read_text(encoding="utf-8").splitlines()
            wall = next(i for i, line in enumerate(lines) if "=IFCWALL(" in line)
            del lines[wall]
            out.write_text("\n".join(lines) + "\n", encoding="utf-8")
            import hashlib
            receipt["artifact_sha256"] = hashlib.sha256(out.read_bytes()).hexdigest()
            receipt["artifact_bytes"] = out.stat().st_size
            with self.assertRaises(PlanError) as caught:
                IFC.verify_ifc_export(out, receipt)
            self.assertEqual(caught.exception.code, "ARTIFACT_CHANGED")


class AllFloorsInOneFile(Fixtures):
    def test_one_svg_holds_every_floor_sheet(self):
        raw, receipt = self.warehouse.artifact("svg", "all")
        levels = [lv["index"] for lv in self.warehouse.model["levels"]]
        self.assertEqual(levels[:2], [0, 1])
        self.assertEqual((receipt["level_index"], receipt["level_indices"]), ("all", levels))
        root = ET.fromstring(raw.decode("utf-8"))
        sheets = root.findall("%sg[@class='acs-sheet']" % SVG)
        self.assertEqual([g.attrib["data-level-index"] for g in sheets], [str(i) for i in levels])
        self.assertEqual([lv["counts"]["stairs"] for lv in receipt["drafting"]["levels"]][:2], [1, 1])
        meta = json.loads(root.find("%smetadata" % SVG).text)
        self.assertEqual(meta["level_indices"], levels)
        self.assertEqual(meta["revision_id"], self.warehouse.rid)

    def test_one_dxf_puts_each_floor_on_its_own_layers(self):
        raw, receipt = self.warehouse.artifact("dxf", "all")
        self.assertEqual(receipt["level_index"], "all")
        layers = dxf_layers(raw)
        prefixes = tuple("L%d-" % lv["index"] for lv in self.warehouse.model["levels"])
        for prefix in ("L0-", "L1-"):
            self.assertGreater(layers.get(prefix + "A-WALL", 0), 0)
            self.assertGreater(layers.get(prefix + "A-FLOR-STRS", 0), 0)
            self.assertGreater(layers.get(prefix + "A-AREA", 0), 0)
        self.assertFalse([name for name in layers if not name.startswith(prefixes)],
                         "every entity is on a level layer")
        self.assertEqual([lv["layer_prefix"] for lv in receipt["drafting"]["levels"]], list(prefixes))

    def test_the_single_floor_file_is_unchanged_and_other_levels_are_refused(self):
        raw, receipt = self.clinic.artifact("dxf", 1)
        self.assertEqual(receipt["level_index"], 1)
        self.assertNotIn("level_indices", receipt)
        self.assertTrue(all(not name.startswith(("L0-", "L1-", "L2-")) for name in dxf_layers(raw)))
        with tempfile.TemporaryDirectory() as td:
            for bad in ("both", None, 1.0):
                with self.assertRaises(PlanError) as caught:
                    CAD.export_approved_cad(self.clinic.ws, self.clinic.rid, bad, Path(td) / "x.svg")
                self.assertEqual(caught.exception.code, "INVALID_LEVEL")
            out = Path(td) / "set.dxf"
            CAD.export_approved_cad(self.clinic.ws, self.clinic.rid, "all", out)
            self.assertEqual(CAD.verify_cad_export(out)["level_index"], "all")


if __name__ == "__main__":
    unittest.main(verbosity=2)
