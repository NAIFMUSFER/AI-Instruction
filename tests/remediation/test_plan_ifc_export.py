#!/usr/bin/env python3
"""Approved-baseline IFC export regressions for Plan-first v2.

These tests use synthetic canonical residential/warehouse models and the repository's
real IFC exporter. They do not call a provider, claim code compliance, or touch
production data.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import acs_roof
from acs_plan_lock_binding import PlanLockWorkspace
from acs_plan_review import PlanError
from tools import acs_plan_ifc_export as X

BRIEF = "أرض بعرض 20 متر ومخطط معتمد للتصدير BIM/IFC"


def verified(_model):
    return {"scopes": {"topology": "PASS", "vertical_circulation": "PASS"}, "issues": []}


def program():
    start = BRIEF.index("20")
    return [{
        "id": "width", "metric": "site_width_m", "expected": 20.0,
        "source": "requested", "evidence": "20",
        "source_id": "brief:user:site-width",
        "source_span": {"start": start, "end": start + 2},
    }]


def residential_model():
    return {
        "meta": {"type": "residential", "name": "ifc-home"},
        "site": {"w": 20.0, "d": 20.0},
        "floor_height": 3.2, "wall_h": 3.0, "wall_t": 0.15,
        "levels": [{"index": 0, "template": "ground"}],
        "floors": {"ground": {"rooms": [
            {"id": "living", "role": "living", "rect": [0.0, 0.0, 6.0, 5.0],
             "requirement_ids": ["width"], "doors": [], "windows": []},
            {"id": "bed", "role": "bedroom", "rect": [6.0, 0.0, 4.0, 4.0],
             "doors": [], "windows": []},
        ]}},
    }


def warehouse_model():
    return {
        "meta": {"type": "warehouse", "name": "ifc-warehouse"},
        "site": {"w": 20.0, "d": 20.0},
        "floor_height": 8.0, "wall_h": 7.5, "wall_t": 0.2,
        "levels": [{"index": 0, "template": "ground"}],
        "floors": {"ground": {"rooms": [
            {"id": "storage", "role": "storage", "walls": "none",
             "rect": [0.0, 0.0, 20.0, 20.0], "requirement_ids": ["width"],
             # FB-01: the interim exit gate holds approval of a warehouse with no
             # personnel exit (WAREHOUSE_NO_PERSONNEL_EXIT); the hall gets its own.
             "doors": [{"id": "staff-exit", "edge": "S", "offset": 14.0, "width": 1.0,
                        "height": 2.1, "material": "steel"}],
             "windows": [],
             "racks": [{"id": "rack_a", "kind": "pallet", "x": 1.0, "z": 1.0,
                        "w": 8.0, "d": 18.0, "dir": "z", "rows": 2,
                        "aisle": 3.4, "levels": 4, "h": 8.0,
                        "requirement_ids": ["width"]}],
             "docks": [{"id": "dock_n1", "edge": "N", "offset": 4.0,
                        "width": 3.6, "height": 4.2, "count": 1, "pitch": 5.4,
                        "requirement_ids": ["width"]}],
             "lanes": [{"id": "aisle_main", "kind": "forklift", "x": 8.5,
                        "z": 0.0, "w": 3.0, "d": 20.0, "dir": "z"}],
             "stations": []},
        ]}},
    }


def approved_workspace(model, *, semantic_locks=None):
    ws = PlanLockWorkspace(verified)
    rev = ws.propose(copy.deepcopy(model), brief=BRIEF, requirements=program(),
                     expected_head=None, note="initial IFC review")
    if semantic_locks is not None:
        rev = ws.replace_semantic_locks(semantic_locks, expected_head=rev.id,
                                        note="engineer IFC lock set")
    ws.approve(rev.id, expected_head=rev.id, actor_label="test-engineer",
               confirmed=True, acknowledge_concept_only=True)
    return ws, rev


def measured_site_model():
    model = residential_model()
    for room in model["floors"]["ground"]["rooms"]:
        room["rect"][0] += 3
        room["rect"][1] += 7
    model["site"].update(boundary_wall=True, boundary_wall_h=2.4, ground_level_m=-0.45, features=[
        {"id": "car", "kind": "gate", "name": "بوابة سيارات", "edge": "N", "span": [2, 8]},
        {"id": "entry", "kind": "gate", "name": "بوابة مشاة", "edge": "E", "x": 10, "width": 1.5},
        {"id": "parking", "kind": "parking", "rect": [2.5, .3, 5, 5.5], "elev": 0, "bays": 2,
         "stalls": [[2.5, .3, 2.5, 5.5], [5, .3, 2.5, 5.5]]},
    ])
    return model


class ApprovedIfcExportTests(unittest.TestCase):
    def assertCode(self, code, fn):
        with self.assertRaises(PlanError) as got:
            fn()
        self.assertEqual(got.exception.code, code)

    def test_draft_fails_before_bim_exporter_import(self):
        ws = PlanLockWorkspace(verified)
        rev = ws.propose(residential_model(), brief=BRIEF, requirements=program(),
                         expected_head=None, note="draft only")
        sys.modules.pop("acs_bim", None)
        with tempfile.TemporaryDirectory() as td:
            self.assertCode("APPROVAL_REQUIRED", lambda: X.export_approved_ifc(
                ws, rev.id, Path(td) / "draft.ifc"))
        self.assertNotIn("acs_bim", sys.modules)

    def test_exact_approved_residential_ifc_is_hash_bound_and_verifiable(self):
        ws, rev = approved_workspace(residential_model())
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "approved.ifc"
            receipt = X.export_approved_ifc(ws, rev.id, out)
            text = out.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("ISO-10303-21;"))
            self.assertIn("IFCSPACE", text)
            self.assertEqual(receipt["revision_id"], rev.id)
            self.assertEqual(receipt["model_hash"], rev.model_hash)
            self.assertEqual(receipt["provider_calls"], 0)
            self.assertEqual(receipt["regulatory_compliance"], "NOT_VERIFIED")
            self.assertEqual(receipt["structural_safety"], "NOT_VERIFIED")
            self.assertEqual(receipt["ifc_manifest"]["revision_id"], rev.id)
            self.assertEqual(receipt["ifc_manifest"]["model_hash"], rev.model_hash)
            self.assertEqual(receipt["ifc_manifest"]["space_count"], 2)
            self.assertEqual(receipt["artifact_sha256"], hashlib.sha256(out.read_bytes()).hexdigest())
            self.assertTrue(Path(str(out) + ".baseline.json").exists())
            self.assertTrue(X.verify_ifc_export(out)["ok"])

    def test_a_space_is_named_in_arabic_and_keeps_its_id_beside_its_name(self):
        """Owner journey 2026-11-30: IfcSpace LongName held the plan's ids («level_0_closet_1»)
        beside the Arabic Name. LongName is the space's name and floor; the id is ACS_SpaceSource.RoomId,
        which ACS's own importer reads back."""
        import acs_bim
        ws, rev = approved_workspace(residential_model())
        rooms = {r["id"]: r.get("role") for level in rev.model["levels"]
                 for r in rev.model["floors"][level["template"]]["rooms"]}
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "names.ifc"
            X.export_approved_ifc(ws, rev.id, out)
            text = out.read_text(encoding="utf-8")
        staged = acs_bim.stage_import(text, "names.ifc", {}, None, "1970-01-01T00:00:00")
        self.assertTrue(staged["valid"], staged["issues"][:3])
        spaces = [e for e in staged["staging"]["entities"] if e["canonical_kind"] == "space"]
        self.assertEqual(sorted(e["properties"]["number"] for e in spaces), sorted(rooms), "the ids read back")
        import re
        names = re.findall(r"IFCSPACE\('[^']*',#\d+,'([^']*)',\$,\$,#\d+,#\d+,'([^']*)'", text)
        self.assertEqual(len(names), len(rooms))
        decode = lambda v: re.sub(r"\\X2\\([0-9A-F]+)\\X0\\", lambda m: bytes.fromhex(m.group(1)).decode("utf-16-be"), v)
        self.assertEqual(sorted(decode(long) for _, long in names), ["صالة – الدور الأرضي", "غرفة نوم – الدور الأرضي"],
                         "rooms named only by their ids read as their use and floor")
        for name, long in names:
            self.assertNotIn(long, rooms, "LongName is never a plan id")
        self.assertEqual(text.count("'ACS_SpaceSource'"), len(rooms))

    def test_plan_ifc_carries_the_plans_elements_never_exporter_placeholders(self):
        """QA E-4 (2026-11-29): the approved IFC carries the walls, openings, slabs and
        area quantities the approved sheets draw. The general exporter's placeholder
        walls/slabs (IfcWallStandardCase, an invented 0.2 m) still never reach it,
        and what it does not carry is listed in ``losses``, never an empty list."""
        ws, rev = approved_workspace(residential_model())
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "elements.ifc"
            receipt = X.export_approved_ifc(ws, rev.id, out)
            text = out.read_text(encoding="utf-8")
            self.assertEqual(receipt["ifc_scope"], "APPROVED_PLAN_ELEMENTS")
            self.assertIn("IFCSPACE", text)
            self.assertNotIn("IFCWALLSTANDARDCASE", text)
            manifest = receipt["ifc_manifest"]
            for key, entity in X.ELEMENT_ENTITIES.items():
                self.assertEqual(text.count("=%s(" % entity), manifest[key], entity)
            self.assertGreater(manifest["wall_count"], 0)
            self.assertEqual(manifest["slab_count"], 1)
            self.assertEqual(text.count("'Qto_SpaceBaseQuantities'"), 2)
            self.assertTrue(receipt["losses"])
            self.assertIn("slab thickness", " ".join(row["message"] for row in receipt["losses"]))
            # Every wall is the model's stated 0.15 m thick (never an invented 0.2 m).
            import re
            self.assertGreaterEqual(len(re.findall(r"=IFCRECTANGLEPROFILEDEF\(\.AREA\.,\$,#\d+,[0-9.]+,0\.15\);", text)),
                                    manifest["wall_count"])

    def test_warehouse_rack_dock_provenance_and_locks_reach_export_receipt(self):
        selectors = [
            {"kind": "element", "template": "ground", "room_id": "storage",
             "collection": "racks", "element_id": "rack_a"},
            {"kind": "element", "template": "ground", "room_id": "storage",
             "collection": "docks", "element_id": "dock_n1"},
        ]
        ws, rev = approved_workspace(warehouse_model(), semantic_locks=selectors)
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "warehouse.ifc"
            receipt = X.export_approved_ifc(ws, rev.id, out)
            entries = receipt["source_map"]
            rack = next(e for e in entries if e["source"].get("collection") == "racks")
            dock = next(e for e in entries if e["source"].get("collection") == "docks")
            for entry in (rack, dock):
                self.assertEqual(entry["requirement_refs"], [{
                    "requirement_id": "width", "source": "requested",
                    "source_id": "brief:user:site-width",
                    "source_span": program()[0]["source_span"],
                }])
                self.assertNotIn("evidence", entry["requirement_refs"][0])
            self.assertEqual(receipt["semantic_lock_count"], 2)
            self.assertIsNotNone(receipt["semantic_lock_manifest_hash"])
            self.assertEqual(receipt["ifc_manifest"]["space_count"], 1)
            self.assertTrue(X.verify_ifc_export(out)["ok"])

    def test_new_draft_does_not_replace_exportable_frozen_baseline(self):
        ws, approved = approved_workspace(residential_model())
        changed = residential_model()
        changed["floors"]["ground"]["rooms"][1]["rect"] = [6.0, 0.0, 5.0, 4.0]
        draft = ws.propose(changed, brief=BRIEF, requirements=program(),
                           expected_head=ws.head, note="later unapproved draft")
        self.assertNotEqual(draft.id, approved.id)
        with tempfile.TemporaryDirectory() as td:
            receipt = X.export_approved_ifc(ws, approved.id, Path(td) / "baseline.ifc")
            self.assertEqual(receipt["revision_id"], approved.id)
            self.assertCode("APPROVAL_REQUIRED", lambda: X.export_approved_ifc(
                ws, draft.id, Path(td) / "draft.ifc"))

    def test_artifact_tamper_is_detected(self):
        ws, rev = approved_workspace(residential_model())
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "tamper.ifc"
            X.export_approved_ifc(ws, rev.id, out)
            out.write_text(out.read_text(encoding="utf-8") + "\n", encoding="utf-8")
            self.assertCode("ARTIFACT_CHANGED", lambda: X.verify_ifc_export(out))

    def test_site_counts_are_bound_and_gate_leaves_stay_excluded(self):
        model = measured_site_model()
        ws, rev = approved_workspace(model)
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "site.ifc"
            receipt = X.export_approved_ifc(ws, rev.id, out)
            self.assertEqual(ws.get(rev.id).revision.model, model)
            self.assertTrue(X.verify_ifc_export(out)["ok"])
            self.assertEqual(receipt, X.export_approved_ifc(ws, rev.id, out, overwrite=True))
            counts = receipt["ifc_elements"]
            self.assertEqual(counts["boundary_wall_segment_count"], 6)
            self.assertEqual(counts["gate_gap_count"], 2)
            self.assertEqual(counts["parking_stall_marking_count"], 2)
            self.assertEqual(out.read_text().count("=IFCWALL("), counts["wall_count"])
            self.assertEqual(counts["door_count"], 0)
            self.assertEqual(counts["opening_count"], 0)
            losses = {v.get("kind"): v for v in receipt["losses"]}
            self.assertEqual(losses["site_gate"]["count"], 2)
            self.assertIn("الضلف", losses["site_gate"]["message_ar"])
            self.assertEqual(losses["site_paving"]["count"], 1)
            self.assertNotIn("site_boundary_wall", losses)
            self.assertNotIn("site_parking_stall", losses)
            for key in X.SITE_COUNTS:
                changed = copy.deepcopy(receipt)
                changed["ifc_elements"][key] += 1
                self.assertCode("INVALID_BASELINE_RECEIPT", lambda: X.verify_ifc_export(out, changed))
                changed["ifc_manifest"][key] += 1
                changed["ifc_manifest_hash"] = X.digest(changed["ifc_manifest"])
                self.assertCode("ARTIFACT_CHANGED", lambda: X.verify_ifc_export(out, changed))

    def test_independent_ifc_reader_matches_columns_and_dxf_in_two_building_types(self):
        try:
            import ifcopenshell
            import ifcopenshell.geom
            import ifcopenshell.validate
            import ezdxf
        except ImportError as missing:
            self.skipTest("Independent CAD/IFC readers not installed: %s" % missing)
        import acs_designer_draw as kit
        settings = ifcopenshell.geom.settings()
        settings.set("use-world-coords", True)
        for factory in (measured_site_model, warehouse_model):
            with self.subTest(building=factory.__name__), tempfile.TemporaryDirectory() as td:
                model = factory()
                model["meta"]["acs_item_anchor"] = "centre"
                room = model["floors"]["ground"]["rooms"][0]
                room["objects"] = [{"id": "concept-column", "kind": "column", "x": 1, "z": 1,
                                    "w": .4, "d": .5, "h": 2.9, "count": 2, "pitch": 2, "dir": "x"}]
                ws, rev = approved_workspace(model)
                path = Path(td, "test.ifc")
                receipt = X.export_approved_ifc(ws, rev.id, path)
                self.assertTrue(X.verify_ifc_export(path, receipt)["ok"])
                file = ifcopenshell.open(str(path))
                self.assertEqual(file.schema, "IFC4")
                log = ifcopenshell.validate.json_logger()
                ifcopenshell.validate.validate(file, log)
                self.assertEqual(log.statements, [])
                solids = file.by_type("IfcColumn")
                self.assertEqual(len(solids), 2)
                # IFC axes x east, y north, z up -> designer x east, y up, z south.
                def bounds(element):
                    v = ifcopenshell.geom.create_shape(settings, element).geometry.verts
                    p = [(v[i], v[i + 2], -v[i + 1]) for i in range(0, len(v), 3)]
                    return tuple(round(f(a[k] for a in p), 5) for f in (min, max) for k in range(3))
                design = kit.Design(model)
                expected = sorted(tuple(round(n, 5) for n in box[2:]) for box in kit.build_model(design).boxes
                                  if box[1] == "column")
                self.assertEqual(sorted(map(bounds, solids)), expected)
                dxf_path = Path(td, "test.dxf")
                kit.write_dxf(design, str(dxf_path))
                dxf = ezdxf.readfile(str(dxf_path))
                self.assertFalse(dxf.audit().errors)
                self.assertEqual(dxf.header["$INSUNITS"], 6)
                cols = [e for e in dxf.blocks["FLOOR_L0"] if e.dxf.layer == "A-COLS"]
                self.assertEqual(len(cols), len(solids))
                for entity in file.by_type("IfcWall") + file.by_type("IfcSlab") + file.by_type("IfcDoor"):
                    if entity.Representation:
                        self.assertTrue(ifcopenshell.geom.create_shape(settings, entity).geometry.verts)

    def test_measured_stalls_are_marked_and_a_legacy_height_never_draws_a_wall(self):
        model = measured_site_model()
        model["site"]["features"] = model["site"]["features"][-1:]
        with tempfile.TemporaryDirectory() as td:
            for mode in ("open", "legacy"):
                if mode == "open":
                    model["site"]["boundary_wall"] = False
                else:
                    del model["site"]["boundary_wall"]
                ws, rev = approved_workspace(model)
                out = Path(td) / (mode + ".ifc")
                receipt = X.export_approved_ifc(ws, rev.id, out)
                self.assertTrue(X.verify_ifc_export(out)["ok"])
                self.assertNotIn("BOUNDARY_WALL", out.read_text())
                self.assertNotIn("ACS_BoundaryOpenings", out.read_text())
                # 25 Dec 2026: the sheet drew the stalls and the model left them out only because
                # nobody had said whether the land has a wall.
                self.assertEqual({key: receipt["ifc_elements"][key] for key in X.SITE_COUNTS},
                                 {"boundary_wall_segment_count": 0, "gate_gap_count": 0, "parking_stall_marking_count": 2})

    def test_incomplete_or_ambiguous_site_is_reported_and_never_filled_in(self):
        import acs_plan_ifc_elements as elements
        for problem in ("STALL_NOT_MEASURED", "STALL_OVERLAP", "GATE_CORNER",
                        "BOUNDARY_HEIGHT", "PLOT_SIZE_MISSING", "BELOW_IFC_PRECISION"):
            site = measured_site_model()["site"]
            lot = site["features"][-1]
            if problem == "STALL_NOT_MEASURED":
                del lot["stalls"]
            elif problem == "STALL_OVERLAP":
                lot["stalls"][1] = lot["stalls"][0]
            elif problem == "GATE_CORNER":
                site["features"][0]["span"] = [0, 2]
            elif problem == "BOUNDARY_HEIGHT":
                del site["boundary_wall_h"]
            elif problem == "PLOT_SIZE_MISSING":
                del site["w"]
            else:
                site["boundary_wall_h"] = 1e-8
            plot = elements.site_geometry(site)
            self.assertIn(problem, plot["problems"])
            self.assertFalse(plot["walls"] or plot["gaps"] or plot["paint"])
            self.assertIn(problem, elements.site_losses(site)[0]["problem_codes"])

    def test_existing_output_is_not_overwritten_implicitly(self):
        ws, rev = approved_workspace(residential_model())
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "once.ifc"
            X.export_approved_ifc(ws, rev.id, out)
            self.assertCode("OUTPUT_EXISTS", lambda: X.export_approved_ifc(ws, rev.id, out))



def _stair(rect):
    """One connected stair core per storey: the exit gate holds an upper floor without it."""
    return {"id": "stair", "role": "stairs", "core_id": "core_stair", "rect": rect, "doors": [], "windows": []}


def one_roof_model():
    """An L-shaped single storey under the automatic flat roof and its 0.90 m parapet."""
    return acs_roof.with_default_roof(residential_model())[0]


def two_roofs_model():
    """An upper floor over part of the ground floor: the low roof beside it, the high roof over it."""
    model = residential_model()
    ground = model["floors"]["ground"]["rooms"]
    ground.append(_stair([0.0, 5.0, 2.8, 6.0]))
    model["levels"].append({"index": 1, "template": "first"})
    model["floors"]["first"] = {"rooms": [
        {"id": "master", "role": "bedroom", "rect": [0.0, 0.0, 6.0, 5.0], "doors": [], "windows": []},
        _stair([0.0, 5.0, 2.8, 6.0])]}
    return acs_roof.with_default_roof(model)[0]


def open_roof_model():
    """A declared roof level reached by the lift and by the stair, each with its room on the roof."""
    def deck(room_id, rect, walls):
        return {"id": room_id, "role": "roof_deck", "rect": rect, "walls": walls, "wall_h": 1.0,
                "doors": [], "windows": []}

    def shaft(room_id):
        return {"id": room_id, "role": "elevator", "rect": [6.0, 0.0, 2.4, 2.4], "doors": [], "windows": []}

    walls = ["N", "S", "E", "W"]
    model = residential_model()
    model["floors"]["ground"]["rooms"][1:] = [shaft("lift"), _stair([8.4, 0.0, 2.8, 6.0])]
    model["levels"].append({"index": 1, "template": "roof", "kind": "roof", "name": "السطح", "elevation": 3.2})
    model["floors"]["roof"] = {"rooms": [
        deck("deck", [0.0, 0.0, 6.0, 5.0], ["N", "S", "W"]),
        deck("deck_south", [6.0, 2.4, 2.4, 2.6], ["S"]),
        dict(shaft("lift_head"), wall_h=2.6, walls=walls),
        dict(_stair([8.4, 0.0, 2.8, 6.0]), wall_h=2.6, walls=walls,
             doors=[{"id": "to_roof", "edge": "W", "offset": 4.0, "width": 0.9, "height": 2.1}])]}
    return model


class StepRoofs:
    """The roof elements of a written IFC4, read back from its STEP records alone."""

    def __init__(self, text):
        import acs_bim
        self.entities = acs_bim.parse_step(text)["step"]["entities"]
        self.storey_of = {}
        for rel in self.of("IFCRELCONTAINEDINSPATIALSTRUCTURE"):
            for ref in rel["args"][4]:
                self.storey_of[ref.n] = self.entities[rel["args"][5].n]
        self.slabs = [self._slab(e) for e in self.of("IFCSLAB") if e["args"][8] == {"enum": "ROOF"}]
        self.parapets = [self._extent(e) for e in self.of("IFCWALL") if e["args"][8] == {"enum": "PARAPET"}]

    def of(self, kind):
        return [e for e in self.entities.values() if e["type"] == kind]

    def _args(self, ref):
        return self.entities[ref.n]["args"]

    def _height(self, placement):
        """World height of an IfcLocalPlacement: every placement above it is upright."""
        total = 0.0
        while placement is not None:
            placement, axis = self._args(placement)
            total += self._args(self._args(axis)[0])[0][2]
        return total

    def _extent(self, entity):
        """(storey elevation, bottom, top) of an element's solids."""
        solids = [self._args(item) for shape in self._args(entity["args"][6])[2] for item in self._args(shape)[3]]
        base = self._height(entity["args"][5])
        lows = [base + self._args(self._args(solid[1])[0])[0][2] for solid in solids]
        return (self.storey_of[entity["id"]]["args"][9], round(min(lows), 6),
                round(max(low + solid[3] for low, solid in zip(lows, solids)), 6))

    def _loop(self, polyline):
        return [tuple(self._args(p)[0]) for p in self._args(polyline)[0]]

    def _slab(self, entity):
        """Its extent and its clear area and openings in plan, model axes."""
        def area(loop):
            return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(loop, loop[1:]))) / 2

        holes, net = [], 0.0
        for shape in self._args(entity["args"][6])[2]:
            for item in self._args(shape)[3]:
                profile = self.entities[self._args(item)[0].n]
                if profile["type"] == "IFCRECTANGLEPROFILEDEF":
                    net += profile["args"][3] * profile["args"][4]
                    continue
                net += area(self._loop(profile["args"][2]))
                for inner in (profile["args"][3] if len(profile["args"]) > 3 else []):
                    loop = self._loop(inner)
                    net -= area(loop)
                    xs, zs = [p[0] for p in loop], [-p[1] for p in loop]
                    holes.append(tuple(round(v, 3) for v in (min(xs), min(zs), max(xs), max(zs))))
        return {"name": entity["args"][2], "extent": self._extent(entity), "net": round(net, 6), "holes": sorted(holes)}


class RoofsInTheApprovedIfc(unittest.TestCase):
    """The file carries the roof the approved 3D draws (night audit 2026-12-23): the plate
    of every roof level as an IfcSlab .ROOF. and its parapets as IfcWall .PARAPET., in the
    storey under it. The byte records of the plans with no roof level
    (test_shape_byte_identity) did not change."""

    def exported(self, model):
        """(receipt, roofs read back, STEP text) of the approved plan's file."""
        ws, rev = approved_workspace(model)
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "roof.ifc"
            receipt = X.export_approved_ifc(ws, rev.id, out)
            self.assertTrue(X.verify_ifc_export(out, receipt)["ok"])
            text = out.read_text(encoding="utf-8")
        return receipt, StepRoofs(text), text

    def roof_note(self, receipt):
        notes = [l["message"] for l in receipt["losses"] if l["message"].startswith("roof construction")]
        self.assertEqual(len(notes), 1)
        return notes[0]

    def test_one_roof_closes_the_building(self):
        receipt, roofs, text = self.exported(one_roof_model())
        self.assertEqual([s["extent"] for s in roofs.slabs], [(0.0, 3.0, 3.2)], "the 0.20 m the storey leaves over the walls, top at the roof")
        # 46 m2 on the wall lines, out to the outer faces of the 0.15 m walls round its 30 m of outline.
        self.assertAlmostEqual(roofs.slabs[0]["net"], 6.0 * 5.0 + 4.0 * 4.0 + 30 * 0.075 + 4 * 0.075 ** 2, 4,
                               "both rooms are covered, nothing else is")
        self.assertEqual(roofs.slabs[0]["holes"], [])
        # The L's six edges, 0.90 m high, on the plate.
        self.assertEqual(roofs.parapets, [(0.0, 3.2, 4.1)] * 6)
        self.assertEqual((receipt["ifc_elements"]["roof_slab_count"], receipt["ifc_elements"]["parapet_count"]), (1, 6))
        self.assertEqual(receipt["ifc_elements"]["slab_count"], 2, "the floor slab and the roof")
        self.assertEqual(text.count("=IFCBUILDINGSTOREY("), 1, "a roof is not a storey")
        # Said of it what is true: a flat plate of an unstated thickness, a default roof, no build-up.
        self.assertEqual(text.count("('Basis',$,IFCLABEL('APPROVED_3D_ROOF_PLATE'),"), 1)
        self.assertEqual(text.count("('Basis',$,IFCLABEL('APPROVED_3D_ROOF_PARAPET'),"), 6)
        self.assertEqual(text.count("('RoofSource',$,IFCLABEL('system_default'),"), 7)
        self.assertEqual(text.count("('ThicknessStated',$,IFCBOOLEAN(.F.),"), 2)
        for word in ("layers", "slope", "drainage", "waterproofing", "structure", "not modelled"):
            self.assertIn(word, self.roof_note(receipt))

    def test_two_roofs_stand_at_their_own_heights_over_their_own_storeys(self):
        receipt, roofs, _ = self.exported(two_roofs_model())
        heights = [l["elevation"] for l in two_roofs_model()["levels"] if l.get("kind") == "roof"]
        self.assertEqual(len(heights), 2)
        low, high = sorted(heights)
        self.assertLess(low, high)
        self.assertEqual(high, 6.4)
        by_top = {s["extent"][2]: s for s in roofs.slabs}
        self.assertEqual(sorted(by_top), [low, high])
        self.assertEqual(by_top[low]["extent"], (0.0, round(low - 0.2, 6), low), "the low roof is the ground floor's")
        self.assertEqual(by_top[high]["extent"], (3.2, 6.2, 6.4), "the high roof is the upper floor's")
        # Out to the outer faces of its walls, and up to the storey beside it.
        self.assertAlmostEqual(by_top[low]["net"], 4.15 * 4.0, 4)
        self.assertAlmostEqual(by_top[high]["net"], 6.0 * 5.0 + 2.8 * 6.0 + 34 * 0.075 + 4 * 0.075 ** 2, 4)
        self.assertEqual({p[1] for p in roofs.parapets}, {low, high}, "each roof has its parapet on it")
        self.assertEqual({p[0] for p in roofs.parapets if p[1] == low}, {0.0})
        self.assertEqual({p[0] for p in roofs.parapets if p[1] == high}, {3.2})
        self.assertEqual(receipt["ifc_elements"]["roof_slab_count"], 2)
        # The stair stops under the high roof, whose plate the 3D leaves whole: said, not cut.
        self.assertEqual(by_top[high]["holes"], [])

    def test_a_lift_and_a_stair_that_reach_the_roof_open_its_plate(self):
        receipt, roofs, _ = self.exported(open_roof_model())
        self.assertEqual(len(roofs.slabs), 1)
        holes = roofs.slabs[0]["holes"]
        self.assertEqual(len(holes), 2)
        self.assertEqual(holes[0], (6.075, 0.075, 8.325, 2.325), "the lift shaft, clear of its walls")
        self.assertTrue(8.4 < holes[1][0] < holes[1][2] < 11.2 and holes[1][3] < 6.0, "the stairwell in its room")
        self.assertEqual({(p[1], p[2]) for p in roofs.parapets}, {(3.2, 4.2)})
        # The lift and stair heads are rooms on the roof: their walls and door are not parapets.
        heads = [e for e in roofs.of("IFCWALL") if e["args"][2].startswith("bld_0.flr_1.wall_")]
        self.assertTrue(heads)
        self.assertEqual({e["args"][8]["enum"] for e in heads} & {"PARAPET"}, set())
        self.assertEqual(len([e for e in roofs.of("IFCDOOR") if e["args"][2].startswith("bld_0.flr_1.")]), 1)
        self.assertEqual(receipt["ifc_elements"]["roof_slab_count"], 1)

    def test_a_stair_under_a_closed_plate_is_said(self):
        """The 3D's automatic roof has no opening over a stair that rises to it: the file
        shows the same closed plate, and says so instead of leaving it to be found."""
        model = residential_model()
        model["floors"]["ground"]["rooms"].append(dict(_stair([0.0, 5.0, 2.8, 6.0]), stair={"to": "roof"}))
        receipt, roofs, _ = self.exported(acs_roof.with_default_roof(model)[0])
        self.assertEqual([s["holes"] for s in roofs.slabs], [[]])
        said = [l for l in receipt["losses"] if "reach this roof" in l["message"]]
        self.assertEqual([(l["entity_id"], l["severity"]) for l in said], [("bld_0.flr_1", "WARNING")])
        self.assertIn("stair(s) stair", said[0]["message"])

    def test_no_roof_level_gives_no_roof(self):
        """Nothing is invented over a plan that states no roof, and a roof changes no storey."""
        import acs_plan_ifc_elements as elements
        receipt, roofs, text = self.exported(residential_model())
        self.assertEqual((roofs.slabs, roofs.parapets), ([], []))
        self.assertNotIn("ROOF", text)
        self.assertNotIn("roof_slab_count", receipt["ifc_elements"])
        self.assertNotIn("parapet_count", receipt["ifc_elements"])
        self.assertEqual(self.roof_note(receipt), "roof construction, structural grid, columns, foundations and MEP "
                                                  "are not modelled and are not exported")
        seen = []
        real = elements.collect
        elements.collect = lambda *a, **k: seen.append(real(*a, **k)) or seen[-1]
        try:
            self.exported(residential_model())
            self.exported(one_roof_model())
        finally:
            elements.collect = real
        plain, roofed = seen
        self.assertEqual(roofed["levels"][:1], plain["levels"], "the storey's own elements are the same")
        self.assertEqual([lv.get("kind") for lv in roofed["levels"]], [None, "roof"])

    def test_a_changed_roof_no_longer_matches_its_receipt(self):
        ws, rev = approved_workspace(one_roof_model())
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "roof.ifc"
            receipt = X.export_approved_ifc(ws, rev.id, out)
            text = out.read_text(encoding="utf-8").replace("APPROVED_3D_ROOF_PLATE", "APPROVED_3D_LEVEL_PLATE")
            out.write_text(text, encoding="utf-8")
            changed = dict(receipt, artifact_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
                           artifact_bytes=len(text.encode("utf-8")))
            with self.assertRaisesRegex(PlanError, "IFC roof elements no longer match"):
                X.verify_ifc_export(out, changed)

    def test_the_roof_stands_where_the_approved_3d_draws_it(self):
        """Read by IfcOpenShell and set against the 3D's own boxes; CI's delivery job has both."""
        try:
            import ifcopenshell
            import ifcopenshell.geom
            import ifcopenshell.validate
            import acs_compiler
        except ImportError as missing:
            self.skipTest("IfcOpenShell or numpy is not installed here: %s" % missing)
        import base64
        import struct
        settings = ifcopenshell.geom.settings()
        settings.set("use-world-coords", True)

        def bounds(points):
            return [round(f(p[k] for p in points), 3) + 0.0 for f in (min, max) for k in range(3)]

        def solid(element):
            v = ifcopenshell.geom.create_shape(settings, element).geometry.verts
            return [(v[i], v[i + 2], -v[i + 1]) for i in range(0, len(v), 3)]     # the model's x, y (up), z

        def drawn(path):
            doc = json.loads(Path(path).read_text(encoding="utf-8"))
            data = base64.b64decode(doc["buffers"][0]["uri"].split(",", 1)[1])
            out = {}
            for node in doc["nodes"]:
                accessor = doc["accessors"][doc["meshes"][node["mesh"]]["primitives"][0]["attributes"]["POSITION"]]
                at = doc["bufferViews"][accessor["bufferView"]]["byteOffset"] + accessor.get("byteOffset", 0)
                out[node["name"]] = [struct.unpack_from("<3f", data, at + 12 * i) for i in range(accessor["count"])]
            return out

        for case in (one_roof_model, two_roofs_model, open_roof_model):
            model = case()
            with self.subTest(case=case.__name__), tempfile.TemporaryDirectory() as td:
                ws, rev = approved_workspace(model)
                X.export_approved_ifc(ws, rev.id, Path(td) / "roof.ifc")
                acs_compiler.compile_building(copy.deepcopy(model), str(Path(td) / "roof.gltf"))
                nodes = drawn(Path(td) / "roof.gltf")
                ifc = ifcopenshell.open(str(Path(td) / "roof.ifc"))
                log = ifcopenshell.validate.json_logger()
                ifcopenshell.validate.validate(ifc, log)
                self.assertEqual(log.statements, [], "valid IFC4")
                for level in (l for l in model["levels"] if l.get("kind") == "roof"):
                    index = level["index"]
                    plate = [box for name, box in nodes.items() if name.startswith("FLOOR|F%d|slab|" % index)]
                    rails = [box for name, box in nodes.items() if name.startswith("WALL|F%d|" % index)]
                    self.assertTrue(plate and rails)
                    slab, = [e for e in ifc.by_type("IfcSlab") if e.Name == "bld_0.flr_%d.roof" % index]
                    walls = [bounds(solid(e)) for e in ifc.by_type("IfcWall")
                             if e.Name.startswith("bld_0.flr_%d." % index)]
                    self.assertEqual(bounds(solid(slab)), bounds([p for box in plate for p in box]))
                    self.assertAlmostEqual(
                        sum((b[3] - b[0]) * (b[5] - b[2]) for b in map(bounds, plate)),
                        StepRoofs((Path(td) / "roof.ifc").read_text(encoding="utf-8")).slabs[
                            [e.Name for e in ifc.by_type("IfcSlab") if e.PredefinedType == "ROOF"].index(slab.Name)]["net"],
                        places=2, msg="the same openings are cut")
                    # Every piece of the 3D's parapet is in one IFC wall, and no wall is outside them.
                    self.assertEqual(bounds([p for w in walls for p in (w[:3], w[3:])]),
                                     bounds([p for box in rails for p in box]))
                    for piece in map(bounds, rails):
                        self.assertTrue(any(all(w[k] - 2e-3 <= piece[k] and piece[k + 3] <= w[k + 3] + 2e-3
                                                for k in range(3)) for w in walls), piece)


if __name__ == "__main__":
    unittest.main(verbosity=2)
