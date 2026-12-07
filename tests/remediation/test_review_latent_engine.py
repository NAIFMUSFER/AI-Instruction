"""Review fixes for engine paths no shipped screen reaches yet (latent or
console-only), each checked on the Python side; the JS twins are checked in the
phase suites named beside each case.

Offline: no network, no paid calls.
Run: python3 tests/remediation/test_review_latent_engine.py
"""
from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import acs_distance as DIST  # noqa: E402
import acs_egress as EG  # noqa: E402
import acs_navigation as NAV  # noqa: E402
import acs_occupancy as OCC  # noqa: E402
import acs_relations as REL  # noqa: E402
import acs_render as RD  # noqa: E402
import acs_rules as RU  # noqa: E402
import acs_runtime as RT  # noqa: E402
import acs_workspace as WSP  # noqa: E402

# The small office the phase-2 rule suite uses (tests/phase2/test_rules.js LONG).
LONG = {"meta": {"type": "office"}, "site": {"w": 60, "d": 20}, "wall_h": 3, "wall_t": 0.2,
        "floor_height": 3.2, "levels": [{"index": 0, "template": "g"}],
        "floors": {"g": {"rooms": [
            {"id": "r1", "rect": [0, 0, 4, 4], "doors": [{"edge": "E", "offset": 2, "width": 0.9}]},
            {"id": "hall", "rect": [4, 0, 24, 4], "doors": [{"edge": "W", "offset": 2, "width": 0.9},
                                                            {"edge": "E", "offset": 2, "width": 0.9}]},
            {"id": "r2", "rect": [28, 0, 4, 4], "doors": [{"edge": "W", "offset": 2, "width": 0.9}]}]}}}


def subject(b, sid):
    rels = REL.build_relationships(b, "bld_0")
    return RU.resolve_subject(b, rels, sid, "bld_0", nav=NAV, egress=EG, distance=DIST)


class RuleInputUnit(unittest.TestCase):
    """Review 55 (JS twin: tests/phase2/test_rules.js §30)."""

    def _door(self, width):
        b = copy.deepcopy(LONG)
        b["floors"]["g"]["rooms"][0]["doors"][0]["clear_width_m"] = width
        return subject(b, "DOOR:bld_0.g.r1.door_0")

    def test_declared_unit_does_not_relabel_the_value(self):
        rs, rule = RU.rule_by_id("TEST_ONLY.NUMERIC_MIN_001", None)
        rule = copy.deepcopy(rule)
        rule["inputs"][0]["unit"] = "mm"
        res = RU.evaluate_rule(rule, self._door(0.95), {"evaluated_at": "T0"}, None, None)
        self.assertEqual(res["status"], "PASS", res.get("reason"))
        self.assertEqual((res["actual"]["display_value"], res["actual"]["display_unit"]), (950, "mm"))
        self.assertEqual(res["inputs"]["door.clear_width"]["unit"], "m")

    def test_shipped_rule_unchanged(self):
        rs, rule = RU.rule_by_id("TEST_ONLY.NUMERIC_MIN_001", None)
        res = RU.evaluate_rule(rule, self._door(0.85), {"evaluated_at": "T0"}, rs, None)
        self.assertEqual(res["status"], "FAIL")


class RuntimeModeCase(unittest.TestCase):
    """Review 44 (JS twin: tests/phase4/test_collision.js)."""

    def test_lower_case_mode_is_stored_normalised(self):
        st = RT.create_runtime_state({"defaults": {}}, "walk", None, [0, 0, 0])
        self.assertEqual(st["navigation_mode"], "WALK")
        self.assertEqual(st["issues"], [])

    def test_move_check_uses_the_walk_contract(self):
        # an empty scene: WALK needs a walkable surface and refuses; a mode that
        # fell back to the default contract (collision off) would allow it
        scene = {"defaults": {}, "spatial_index": None,
                 "walkability": {"obstacles": [], "surfaces": [], "portals": []}}
        st = RT.create_runtime_state(scene, "WALK", None, [0, 0, 0])
        st["navigation_mode"] = "walk"
        res = RT.move_query(scene, st, [0, 0, 0], [1, 0, 0])
        self.assertFalse(res["allowed"])
        self.assertNotEqual(res.get("reason"), "collision disabled by contract")


class RuntimeIsolatePerLevel(unittest.TestCase):
    """Review 72 (JS twin: tests/phase4/test_visibility.js)."""

    def test_isolating_a_room_on_one_floor(self):
        sp = "bld_0.typical.kitchen"
        scene = {"defaults": {},
                 "rooms": [{"runtime_room_id": "runtime:room:%s@%d" % (sp, i), "space_id": sp,
                            "space_instance_id": "%s@%d" % (sp, i), "level_index": i} for i in (0, 1)],
                 "objects": [{"runtime_object_id": "runtime:obj:door@%d" % i, "space_id": sp,
                              "level_index": i, "discipline": "ARCHITECTURE"} for i in (0, 1)]
                 + [{"runtime_object_id": "runtime:obj:nolevel", "space_id": sp,
                     "level_index": None, "discipline": "ARCHITECTURE"}]}
        st = RT.create_runtime_state(scene, None, None, [0, 0, 0])
        RT.set_visibility(st, scene, "ISOLATE_ROOM", "runtime:room:%s@1" % sp)
        vis = {o["runtime_object_id"]: o["visible"] for o in RT.effective_visibility(st, scene)["objects"]}
        self.assertTrue(vis["runtime:obj:door@1"])
        self.assertFalse(vis["runtime:obj:door@0"])
        self.assertFalse(vis["runtime:obj:nolevel"])


class StrictNoPathSaysAlternative(unittest.TestCase):
    """Review 39 (JS twin: tests/phase2/test_nav.js)."""

    def setUp(self):
        self.b = {"levels": [{"index": 0, "template": "g"}],
                  "floors": {"g": {"rooms": [{"id": i, "rect": [k * 3, 0, 3, 3]}
                                             for k, i in enumerate("abc")]}}}
        self.rels = [
            {"id": "rel1", "type": "DOOR_CONNECTS", "from": "bld_0.g.a", "to": "bld_0.g.b",
             "via": "d1", "status": "confirmed", "meta": {"template": "g"}},
            {"id": "rel2", "type": "DOOR_CONNECTS", "from": "bld_0.g.b", "to": "bld_0.g.c",
             "via": "d2", "status": "unresolved", "meta": {"template": "g"}}]

    def test_target_without_eligible_edges(self):
        p = NAV.find_path(self.b, self.rels, "bld_0.g.a", "bld_0.g.c")
        self.assertEqual(p["status"], "NO_PATH")
        self.assertIs(p.get("unresolved_alternative_exists"), True)

    def test_source_without_eligible_edges(self):
        p = NAV.find_path(self.b, self.rels, "bld_0.g.c", "bld_0.g.a")
        self.assertEqual(p["status"], "NO_PATH")
        self.assertIs(p.get("unresolved_alternative_exists"), True)


class ExitInTheOriginRoom(unittest.TestCase):
    """Review 45 (JS twin: tests/phase2/test_eg.js)."""

    ONE = {"levels": [{"index": 0, "template": "g"}],
           "floors": {"g": {"rooms": [{"id": "room", "name": "room", "rect": [0, 0, 4, 3],
                                       "doors": [{"edge": "S", "offset": 1.5, "width": 1.0,
                                                  "exit": True}]}]}}}

    def test_found_in_zero_hops_and_measured(self):
        rels = REL.build_relationships(self.ONE, "bld_0")
        r = EG.find_egress(self.ONE, rels, "bld_0.g.room")
        self.assertEqual(r["status"], "FOUND", r["reason"])
        self.assertEqual(r["route"]["hops"], 0)
        self.assertEqual(r["distance_status"], "COMPLETE")
        self.assertAlmostEqual(r["distance"], 1.581, places=3)
        self.assertEqual(r["unreachable_exits"], [])
        self.assertEqual(EG.find_egress(self.ONE, rels, "bld_0.g.room@0")["status"], "FOUND")
        self.assertEqual(EG.find_egress(self.ONE, rels, "bld_0.g.room@1")["status"], "NO_PATH")


class OccupancyAuditReady(unittest.TestCase):
    """Review 74 (JS twin: tests/phase2/test_occ.js)."""

    def test_ready_for_verification_is_counted(self):
        store = json.loads((ROOT / "acs_occupancy.json").read_text(encoding="utf-8"))
        store["classifications"] = [{"id": "c1", "subject_id": "BUILDING:bld_0",
                                     "subject_type": "BUILDING", "status": "READY_FOR_VERIFICATION",
                                     "pack_id": "TEST_ONLY.OCCPACK", "group": "TEST_OCC_A"}]
        a = OCC.audit(store)
        self.assertEqual((a["ready_for_verification"], a["candidate"]), (1, 0))
        self.assertEqual(OCC.resolve_occupancy("BUILDING:bld_0", store)["status"], "CANDIDATE")


class RenderDriftComparesMasks(unittest.TestCase):
    """Review 79 (JS twin: tests/phase7/test_render.js)."""

    @staticmethod
    def feats(x0, bw=10):
        w, h = 40, 20
        wall, bg = RD.SEMANTIC_CLASSES.index("WALL"), RD.SEMANTIC_CLASSES.index("BACKGROUND")
        sem, obj = [bg] * (w * h), [0] * (w * h)
        for y in range(5, 15):
            for x in range(x0, x0 + bw):
                sem[y * w + x], obj[y * w + x] = wall, 1
        return RD.geometry_features({"width": w, "height": h, "model_hash": "m", "camera_id": "c",
                                     "object_names": {1: "wall_1"},
                                     "buffers": {"SEMANTIC_MASK": sem, "OBJECT_ID": obj}})["features"]

    def test_moved_block_is_drift(self):
        d = RD.detect_drift(self.feats(2), self.feats(28))
        self.assertEqual(d["status"], "REJECTED")
        self.assertEqual({x["type"] for x in d["drifts"]}, {"FOOTPRINT_DRIFT", "WALL_LAYOUT_DRIFT"})

    def test_small_shift_and_same_place_pass(self):
        self.assertEqual(RD.detect_drift(self.feats(2, 30), self.feats(3, 30))["status"], "PASS")
        self.assertEqual(RD.detect_drift(self.feats(2), self.feats(2))["status"], "PASS")


class WorkspaceTreeLevels(unittest.TestCase):
    """Review 46 (JS twins: tests/phase6/test_workspace.js, test_dom.js)."""

    MODEL = {"site": {"w": 20, "d": 20},
             "levels": [{"index": 0, "name": "G", "template": "g"},
                        {"index": 1, "name": "F1", "template": "g"}],
             "floors": {"g": {"rooms": [{"id": "majlis", "name": "majlis", "rect": [0, 0, 4, 4],
                                         "doors": [{"id": "door_a", "edge": "S", "offset": 1,
                                                    "width": 0.9}]}]}}}

    def test_rows_carry_their_level_and_the_inspector_follows_it(self):
        proj = {"model": copy.deepcopy(self.MODEL), "building_id": "bld_0"}
        tree = WSP.project_tree(proj)
        flat = WSP.flatten_tree(tree, ["project", "site", "bld_0", "bld_0.flr_0",
                                       "bld_0.flr_0.spaces", "bld_0.flr_1", "bld_0.flr_1.spaces"])
        sp = [r for r in flat["rows"] if r["kind"] == "SPACE"]
        self.assertEqual([r["level_index"] for r in sp], [0, 1])
        self.assertEqual(WSP.inspector_model(proj, "door_a", level=1)["identity"]["level"], 1)
        self.assertEqual(WSP.inspector_model(proj, "bld_0.g.majlis", level=1)["identity"]["level"], 1)
        self.assertEqual(WSP.inspector_model(proj, "bld_0.g.majlis")["identity"]["level"], 0)
        self.assertEqual(WSP.inspector_model(proj, "bld_0.g.majlis", level=7)["identity"]["level"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=1)
