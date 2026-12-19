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

    def test_open_site_can_have_markings_but_a_legacy_height_never_enables_site_export(self):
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
                if mode == "open":
                    self.assertEqual(receipt["ifc_elements"]["parking_stall_marking_count"], 2)
                else:
                    self.assertFalse(set(X.SITE_COUNTS).intersection(receipt["ifc_elements"]))
                    self.assertNotIn("PARKING_STALL_MARKING", out.read_text())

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
