#!/usr/bin/env python3
"""Bays and chamfers in the checks: the validator and the review agree (acs_room_shape).

A plan whose rooms have bays or chamfers gets the same checks on every path
(owner rule): ``acs_validate.review_building``, which the ACS Designer runs in
its sandbox and the repair prompt reads, and ``acs_plan_review._geometry``,
which blocks approval. Both call ``acs_room_shape.check_room``; this suite
holds them to the same rooms and pairs, and checks:

* a core or envelope space takes no feature;
* a bay that leaves the site, or reaches into a neighbour, is reported by both;
* a chamfer's legs are no shared wall (``_shared_edge``, ``_edge_neighbours``);
* a door on a bay or an open chamfer is a way in (reachability, 4ب);
* the sheets, the 3D model and the IFC draw them (room shapes stage 3), so a plan
  with features is approved like any other: the hold ``ROOM_FEATURE_OUTPUT_PENDING``
  is gone, and the page still names the code for a review stored before;
* the designer's sandbox, which mounts only ``CHECK_FILES``, imports and runs
  the same checks.

Offline: no provider call, no network.
"""
from __future__ import annotations

import copy
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "remediation"))

import acs_plan_review as PR  # noqa: E402
import acs_room_shape as RS  # noqa: E402
import acs_validate as V  # noqa: E402

FIXTURE = ROOT / "tests" / "remediation" / "fixtures" / "geometry" / "owner_villa_plan.json"
FEATURE_CODES = ("INVALID_ROOM_FEATURE", "FEATURE_OUTSIDE_SITE", "FEATURE_OVERLAP")


def villa():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def room(model, rid):
    return next(r for r in model["floors"]["level_0"]["rooms"] if r["id"] == rid)


def sound_majlis(model):
    """The majlis (2.0, 19.7, 7.6 × 5.5) with a five-sided bay on its south wall, a window
    on the bay's front, and an open chamfer at its south-west corner."""
    majlis = room(model, "level_0_majlis_1")
    majlis["windows"] = [{"edge": "S", "height": 1.4, "id": "w_2", "offset": 6.3, "sill": 0.9, "width": 1.2}]
    majlis["bays"] = [{"id": "majlis_bay", "edge": "S", "kind": "polygon5", "offset": 3.8, "width": 3.0, "depth": 1.0,
                       "windows": [{"id": "majlis_bay_w1", "facet": 2, "offset": 0.385, "width": 0.5,
                                    "height": 1.5, "sill": 0.9}]}]
    majlis["chamfers"] = [{"id": "majlis_ch", "corner": "SW", "size": 1.0, "residual": "outside"}]
    return model


def new_issues(model, base):
    return [i for i in V.review_building(model)[0] if i not in base]


def flagged(model, base):
    """(rooms, pairs) the validator reports beyond the plain plan."""
    rooms, pairs = set(), set()
    for text in new_issues(model, base):
        one = re.match(r"\[level_0/([^\]]+)\]", text)
        two = re.match(r"\[level_0\] [^']*'([^']+)' و'([^']+)'", text)
        if two:
            pairs.add(tuple(sorted(two.groups())))
        elif one:
            rooms.add(one.group(1))
    return rooms, pairs


def reviewed(model):
    """(rooms, pairs) acs_plan_review._geometry reports with the feature codes."""
    rooms, pairs = set(), set()
    for item in PR._geometry(model)[0]:
        if item["code"] in ("INVALID_ROOM_FEATURE", "FEATURE_OUTSIDE_SITE"):
            rooms.add(item["path"].rsplit("/", 1)[1])
        elif item["code"] == "FEATURE_OVERLAP":
            pairs.add(tuple(sorted(item["path"][1:])))
    return rooms, pairs


class Agreement(unittest.TestCase):
    """The validator and the review report the same rooms and pairs."""

    def setUp(self):
        self.base = V.review_building(villa())[0]

    def cases(self):
        out = {}
        model = sound_majlis(villa())
        out["sound"] = (model, set(), set())
        model = sound_majlis(villa())
        room(model, "level_0_majlis_1")["bays"][0]["depth"] = 1.6        # deeper than five chords allow
        out["too deep"] = (model, {"level_0_majlis_1"}, set())
        model = villa()
        room(model, "level_0_majlis_1")["bays"] = [
            {"id": "west_bay", "edge": "W", "kind": "polygon3", "offset": 2.75, "width": 3.0, "depth": 1.0}]
        for r in model["floors"]["level_0"]["rooms"]:                 # the plot's edge at the majlis' west wall
            r["rect"][0] -= 1.5
        out["off the site"] = (model, {"level_0_majlis_1"}, set())
        model = villa()
        room(model, "level_0_majlis_1")["bays"] = [
            {"id": "north_bay", "edge": "N", "kind": "polygon3", "offset": 2.5, "width": 2.4, "depth": 0.8}]
        out["into a neighbour"] = (model, set(), {("level_0_bathroom_4", "level_0_majlis_1")})
        model = villa()
        room(model, "level_0_majlis_1")["bays"] = [
            {"id": "north_bay", "edge": "N", "kind": "polygon3", "offset": 4.0, "width": 2.4, "depth": 0.8}]
        out["into two neighbours"] = (model, set(), {("level_0_bathroom_4", "level_0_majlis_1"),
                                                     ("level_0_majlis_1", "level_0_wash_1")})
        model = villa()
        room(model, "level_0_stair_w")["chamfers"] = [{"id": "c", "corner": "NW", "size": 0.5}]
        out["a stair"] = (model, {"level_0_stair_w"}, set())
        return out

    def test_the_same_rooms_and_pairs(self):
        for name, (model, rooms, pairs) in self.cases().items():
            with self.subTest(name):
                self.assertEqual(flagged(model, self.base), (rooms, pairs))
                self.assertEqual(reviewed(model), (rooms, pairs))

    def test_plain_rooms_do_not_repeat_shape_detection_for_every_pair(self):
        rooms = [{"id": f"r{i}", "rect": [4 * i, 0, 4, 4]} for i in range(24)]
        model = {"site": {"w": 100, "d": 10}, "wall_t": .2, "wall_h": 3, "floor_height": 3.2,
                 "floors": {"g": {"rooms": rooms}}, "levels": [{"template": "g", "index": 0}]}
        for check in (V.review_building, PR._geometry):
            with self.subTest(check=check.__name__), patch.object(RS, "has_shape", wraps=RS.has_shape) as detect:
                check(model)
                self.assertLessEqual(detect.call_count, 3 * len(rooms))

    def test_overlap_flag_belongs_to_the_room_even_when_an_id_is_repeated(self):
        model = self.cases()["into a neighbour"][0]
        rooms = model["floors"]["level_0"]["rooms"]
        duplicate = {"id": "level_0_majlis_1", "rect": [0, 0, 1, 1]}
        rooms.append(duplicate)
        for ordered in (rooms, list(reversed(rooms))):
            model["floors"]["level_0"]["rooms"] = ordered
            issues = V.review_building(model)[0]
            self.assertTrue(any("المعرّف مكرّر" in msg for msg in issues))
            self.assertTrue(any("بروز يتداخل" in msg and "level_0_majlis_1" in msg
                                and "level_0_bathroom_4" in msg for msg in issues))
            self.assertEqual(reviewed(model)[1], {("level_0_bathroom_4", "level_0_majlis_1")})

    def test_a_plan_without_features_reports_nothing_new(self):
        model = villa()
        for r in model["floors"]["level_0"]["rooms"]:
            r["bays"], r["chamfers"] = [], None
        self.assertEqual(new_issues(model, self.base), [])
        self.assertEqual([i for i in PR._geometry(model)[0] if i["code"] in FEATURE_CODES], [])
        self.assertNotIn("space_shape_delta_m2", PR._geometry(villa())[1])

    def test_the_findings_are_plain_arabic_naming_the_room(self):
        for name, (model, rooms, pairs) in self.cases().items():
            for text in new_issues(model, self.base):
                self.assertRegex(text, "[؀-ۿ]{3}", name)
        stair = self.cases()["a stair"][0]
        self.assertIn("[level_0/level_0_stair_w] حيّز نواة أو غلاف لا يأخذ بروزًا ولا شطفًا",
                      "\n".join(new_issues(stair, self.base)))
        off = self.cases()["off the site"][0]
        self.assertTrue(any("بروزها يخرج عن مسطح البناء" in t for t in new_issues(off, self.base)))

    def test_the_review_measures_what_features_add(self):
        model = sound_majlis(villa())
        issues, metrics = PR._geometry(model)
        self.assertEqual(issues, [])
        parts = RS.area_parts(room(model, "level_0_majlis_1"))
        self.assertAlmostEqual(metrics["space_shape_delta_m2"], parts["bay_area"] - parts["chamfer_area"], places=12)
        self.assertEqual(metrics["space_rect_area_m2"], PR._geometry(villa())[1]["space_rect_area_m2"])

    def test_a_polygon_is_still_refused(self):
        model = villa()
        room(model, "level_0_majlis_1")["polygon"] = [[0, 0], [1, 0], [1, 1]]
        self.assertIn("UNSUPPORTED_NON_RECTANGULAR_SPACE", [i["code"] for i in PR._geometry(model)[0]])


class Walls(unittest.TestCase):
    """A chamfer's legs are no shared wall, and a door on a feature is a way in."""

    def test_the_legs_are_left_out_of_a_shared_wall(self):
        a, b = (0.0, 0.0, 7.0, 5.5), (7.0, 0.0, 3.0, 5.5)
        ra = {"id": "a", "rect": list(a), "chamfers": [{"id": "c", "corner": "NE", "size": 1.0}]}
        self.assertEqual(V._shared_edge(a, b), 5.5)
        self.assertEqual(V._shared_edge(a, b, ra, {"rect": list(b)}), 4.5)
        self.assertEqual(V._shared_edge(b, a, {"rect": list(b)}, ra), 4.5)
        top = (0.0, -2.0, 7.0, 2.0)
        self.assertEqual(V._shared_edge(a, top, ra, {"rect": list(top)}), 6.0)
        self.assertEqual(V._shared_edge(a, top), 7.0)

    def test_a_neighbour_only_beside_the_legs_is_no_neighbour(self):
        rect = (0.0, 0.0, 7.0, 5.5)
        me = {"id": "a", "rect": list(rect), "chamfers": [{"id": "c", "corner": "NE", "size": 2.0}]}
        others = [("b", (7.0, 0.0, 3.0, 1.5)), ("c", (7.0, 1.5, 3.0, 4.0))]
        rooms = {"b": {"id": "b", "rect": [7.0, 0.0, 3.0, 1.5]}, "c": {"id": "c", "rect": [7.0, 1.5, 3.0, 4.0]}}
        self.assertEqual(V._edge_neighbours(rect, "E", others), ["b", "c"])
        self.assertEqual(V._edge_neighbours(rect, "E", others, None, me, rooms), ["c"])
        self.assertEqual(V._edge_neighbours(rect, "E", others, (3.0, 4.0), me, rooms), ["c"])
        self.assertEqual(V._edge_neighbours(rect, "E", others, (0.5, 1.0), me, rooms), [])

    def test_only_the_touching_side_needs_its_chamfer_legs(self):
        rect = (0., 0., 5., 5.)
        me = {"id": "a", "rect": list(rect), "chamfers": [{"id": "c", "corner": "NE", "size": 1.}]}
        for edge, (dx, dz) in {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}.items():
            others = [(name, (dx * (5 + gap), dz * (5 + gap), 5., 5.))
                      for name, gap in (("far", 2 * V.GEOM_TOL), ("near", V.GEOM_TOL / 2))]
            with self.subTest(edge=edge), patch.object(RS, "legs", wraps=RS.legs) as legs:
                self.assertEqual(V._edge_neighbours(rect, edge, others, (2., 3.), me), ["near"])
                self.assertEqual(legs.call_count, 1)

    def test_a_door_on_a_bay_is_a_way_in(self):
        def model(door_on_bay):
            hall = {"id": "hall", "rect": [0.0, 0.0, 6.0, 4.0], "doors": [], "walls": ["N", "S", "E", "W"]}
            if door_on_bay:
                hall["bays"] = [{"id": "porch", "edge": "N", "kind": "polygon3", "offset": 3.0, "width": 2.6,
                                 "depth": 0.6, "doors": [{"id": "d_in", "facet": 1, "offset": 0.7, "width": 1.0}]}]
            else:
                hall["doors"] = [{"id": "d_in", "edge": "W", "offset": 2.0, "width": 1.0}]
            bed = {"id": "bedroom", "rect": [6.0, 0.0, 4.0, 4.0],
                   "doors": [{"id": "d_bed", "edge": "W", "offset": 2.0, "width": 0.9}]}
            return {"site": {"w": 10.0, "d": 4.0}, "meta": {"type": "residential", "strict": True}, "wall_t": 0.2,
                    "levels": [{"index": 0, "template": "g"}], "floors": {"g": {"rooms": [hall, bed]}}}
        reach = [t for t in V.review_building(model(False))[0] if "لا يوصل إليه" in t]
        self.assertEqual(reach, [])                       # the hall's west door is on the plot line
        bay_model = model(True)
        bay_model["site"]["d"], bay_model["floors"]["g"]["rooms"][0]["rect"][1] = 5.0, 1.0
        bay_model["floors"]["g"]["rooms"][1]["rect"][1] = 1.0
        issues = V.review_building(bay_model)[0]
        self.assertEqual([t for t in issues if "لا يوصل إليه" in t or "بلا باب" in t], [], issues)
        self.assertTrue(V._feature_entrance(bay_model["floors"]["g"]["rooms"][0]))
        solid = {"chamfers": [{"corner": "NW", "size": 1.0, "residual": "solid", "doors": [{"offset": 0.7}]}]}
        self.assertFalse(V._feature_entrance(solid))


class Review(unittest.TestCase):
    """The sheets, the 3D model and the IFC draw bays and chamfers (stage 3): no hold."""

    def test_the_hold_is_lifted(self):
        # Stage 2 held such a plan (ROOM_FEATURE_OUTPUT_PENDING) until the outputs drew
        # the features; they do now, so nothing in the review waits for them.
        self.assertFalse(hasattr(PR, "feature_pending"))

    def test_the_review_treats_a_plan_with_features_as_any_other(self):
        import acs_roof
        from acs_plan_bridge import existing_geometry_verifier
        from acs_plan_lock_binding import PlanLockWorkspace
        ws = PlanLockWorkspace(verifier=existing_geometry_verifier)
        model, _, _ = acs_roof.with_default_roof(sound_majlis(villa()), 1.0)
        rev = ws.propose(model, brief="فيلا دور أرضي", requirements=[], expected_head=None, note="bays")
        result = ws.review(rev.id)
        self.assertFalse([i for i in result["issues"] if i["code"] == "ROOM_FEATURE_OUTPUT_PENDING"])
        self.assertEqual(result["scopes"]["rectangular_geometry"], "PASS")
        self.assertFalse([i for i in result["issues"] if i["code"] in FEATURE_CODES])
        plain, _, _ = acs_roof.with_default_roof(villa(), 1.0)
        rev = ws.propose(plain, brief="فيلا دور أرضي", requirements=[], expected_head=rev.id, note="plain")
        base = ws.review(rev.id)
        # The same findings, the same verdict: the bay and the chamfer add no blocking issue.
        codes = lambda r: sorted((i["code"], i.get("severity")) for i in r["issues"])  # noqa: E731
        self.assertEqual(codes(result), codes(base))
        self.assertEqual(result["can_approve"], base["can_approve"])

    def test_the_workspace_tells_the_new_codes_in_arabic(self):
        from acs_workspace_service import GEOMETRY_MESSAGES
        for code in FEATURE_CODES:
            self.assertRegex(GEOMETRY_MESSAGES[code], "^[؀-ۿ]")
        page = (ROOT / "public" / "app" / "ui" / "connected-workspace.mjs").read_text(encoding="utf-8")
        # A review stored before the hold was lifted can still name it: the page keeps
        # its Arabic name, which no longer says the drawings cannot show the features.
        name = re.search(r"ROOM_FEATURE_OUTPUT_PENDING:'([^']*)'", page)
        self.assertIsNotNone(name)
        self.assertRegex(name.group(1), "^[؀-ۿ]")
        self.assertNotIn("لا تُظهره", name.group(1))

    def test_a_feature_requirement_link_is_checked_like_any_other(self):
        model = sound_majlis(villa())
        room(model, "level_0_majlis_1")["bays"][0]["windows"][0]["requirement_ids"] = ["missing"]
        with self.assertRaises(PR.PlanError) as refused:
            PR._validate_provenance_links(model, [{"id": "r1", "metric": "x"}])
        self.assertEqual(refused.exception.code, "INVALID_PROVENANCE_LINK")
        room(model, "level_0_majlis_1")["bays"][0]["windows"][0]["requirement_ids"] = ["r1"]
        PR._validate_provenance_links(model, [{"id": "r1", "metric": "x"}])


class Sandbox(unittest.TestCase):
    """The designer's sandbox mounts only CHECK_FILES and must check features as the server does."""

    def test_the_checks_import_and_agree_with_only_the_mounted_files(self):
        import acs_agent_designer as D
        import acs_report_facts as RF
        self.assertIn("acs_room_shape.py", D.CHECK_FILES)
        self.assertIn("| (shared) | acs_room_shape |", D.CHECKS_README)
        model = sound_majlis(villa())
        room(model, "level_0_majlis_1")["bays"].append(
            {"id": "deep", "edge": "W", "kind": "semicircle", "offset": 2.75, "width": 2.0, "depth": 1.5})
        server = {"issues": V.review_building(model)[0], "facts": RF.facts_markdown(model)}
        self.assertTrue(any("«deep»" in t for t in server["issues"]))
        self.assertIn("بروز خماسي الأضلاع", server["facts"])
        with tempfile.TemporaryDirectory() as tmp:
            for name, data in D.check_bundle():
                (Path(tmp) / name).write_bytes(data)
            code = ("import sys, json; sys.path.insert(0, %r); import acs_validate, acs_report_facts, "
                    "acs_plan_integrity; b = json.loads(sys.stdin.read()); "
                    "print(json.dumps({'issues': acs_validate.review_building(b)[0], "
                    "'facts': acs_report_facts.facts_markdown(b)}))" % tmp)
            run = subprocess.run([sys.executable, "-I", "-c", code], input=json.dumps(model),
                                 capture_output=True, text=True, cwd=tmp)
        self.assertEqual(run.returncode, 0, run.stderr[-800:])
        self.assertEqual(json.loads(run.stdout), server)


if __name__ == "__main__":
    unittest.main(verbosity=2)
