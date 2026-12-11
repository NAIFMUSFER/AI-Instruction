#!/usr/bin/env python3
"""Bays and chamfers reach every reader and mover of a plan (acs_room_shape, PR1).

A room's bays and chamfers are part of the plan: what names, compares, locks,
measures or moves a room takes them along, or refuses with its reason. Checks:

* opening identity: a bay's or chamfer's own doors and windows get IDs, collide
  with the room's, and a new one under a taken ID is renamed;
* the semantic diff names a changed, added or removed feature, and a change to
  its own window as that window's;
* a semantic lock on a feature (a property or the whole of it) holds;
* the room-size editor refuses a size that breaks a feature, a bay that would
  reach a neighbour or leave the site, and carries the features on a size
  that keeps them;
* a void joined to a room keeps its bays where they were drawn, or is refused;
* the street mirror turns bare features with their room, and leaves a plan
  whose features have openings as it is;
* the greedy overlap placement does not place a plan with features;
* the report facts, the page's sizes and the architecture layer tell them.

Offline: no provider call, no network.
"""
from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "remediation"))

import acs_arch as ARCH  # noqa: E402
import acs_opening_identity as OI  # noqa: E402
import acs_plan_integrity as PI  # noqa: E402
import acs_plan_overlap_repair as OR  # noqa: E402
import acs_plan_semantic_diff as SD  # noqa: E402
import acs_plan_semantic_locks as SL  # noqa: E402
import acs_plan_voids as PV  # noqa: E402
import acs_report_facts as F  # noqa: E402
import acs_residential_access as A  # noqa: E402
import acs_residential_generation as R  # noqa: E402
import acs_room_dimensions as RD  # noqa: E402
import acs_room_shape as RS  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402
from test_room_shape_validate import room, sound_majlis, villa  # noqa: E402

MAJLIS = "level_0_majlis_1"
MIRROR = ROOT / "tests" / "remediation" / "fixtures" / "launch_round2" / "entrance_door_job_43d8751b.json"
GROUND, UPPER = "residential_2_ground", "residential_2"
PLOT = {"land": {"w": 20, "d": 25}, "units": 6, "levels": 3, "schema": "acs.plot-rules/1",
        "parking": {"placement": "none", "required": 0}, "streets": ["S"], "dwelling": "apartments",
        "envelope": [2, 2, 16, 20], "setbacks_m": {"N": 2, "S": 3, "E": 2, "W": 2}, "max_coverage": 0.65,
        "window_min_m": 2, "street_width_m": 15, "landing_entries": False, "zoning_requested": False,
        "building_footprint": [2, 2, 16, 20], "unit_area_target_m2": None, "unit_area_tolerance": 0.25,
        "assumptions": []}


def bay(**extra):
    out = {"id": "b", "edge": "S", "kind": "polygon3", "offset": 3.0, "width": 2.0, "depth": 0.6}
    out.update(extra)
    return out


def lone(rect=(2.0, 2.0, 6.0, 5.0), site=(12, 9), neighbour=None, **features):
    """One room on a site, with ``features`` (bays, chamfers), and a neighbour's rect."""
    first = {"id": "r1", "name": "مجلس", "role": "majlis", "rect": list(rect), "walls": ["N", "S", "E", "W"],
             "doors": [], "windows": []}
    first.update(features)
    rooms = [first]
    if neighbour:
        rooms.append({"id": "r2", "name": "مخزن", "role": "storage", "rect": list(neighbour),
                      "walls": ["N", "S", "E", "W"], "doors": [], "windows": []})
    return {"site": {"w": site[0], "d": site[1]}, "wall_t": 0.2, "wall_h": 3.0, "floor_height": 3.2,
            "levels": [{"index": 0, "template": "level_0"}], "floors": {"level_0": {"rooms": rooms}}}


def refused(model, rect):
    try:
        PI.room_edit(model, "level_0", "r1", list(rect))
    except PlanError as error:
        return error.code, str(error)
    return None


class Identity(unittest.TestCase):
    """On a plan whose opening IDs are unique (the villa repeats room-local ones)."""

    def plan(self):
        return lone(bays=[bay(windows=[{"id": "bw1", "facet": 1, "offset": 0.3, "width": 0.4}])],
                    doors=[{"id": "d1", "edge": "N", "offset": 1.0, "width": 0.9}],
                    windows=[{"id": "w1", "edge": "E", "offset": 2.0, "width": 1.2}])

    def test_a_feature_window_gets_its_legacy_id(self):
        model = self.plan()
        del model["floors"]["level_0"]["rooms"][0]["bays"][0]["windows"][0]["id"]
        self.assertEqual(OI.stabilise_opening_ids(model),
                         ["floors.level_0.rooms.r1.bays[0].windows[0].id", "_opening_identity"])
        self.assertEqual(model["floors"]["level_0"]["rooms"][0]["bays"][0]["windows"][0]["id"],
                         "bld_0.level_0.r1.b.window_0")
        self.assertEqual(OI.opening_identity_issues(model), [])
        print("PASS: a bay's window without an ID gets one by its room, its bay and its place")

    def test_a_feature_window_collides_with_the_rooms(self):
        model = self.plan()
        self.assertEqual(OI.opening_identity_issues(model), [])
        model["floors"]["level_0"]["rooms"][0]["bays"][0]["windows"][0]["id"] = "w1"
        self.assertEqual([(i["code"], i["subject"]) for i in OI.opening_identity_issues(model)], [("ID_COLLISION", "w1")])
        model["floors"]["level_0"]["rooms"][0]["bays"][0]["windows"][0]["id"] = "r1"
        self.assertEqual([(i["code"], i["subject"]) for i in OI.opening_identity_issues(model)], [("ID_COLLISION", "r1")],
                         "a room's own ID is reserved")
        print("PASS: a bay's window under the room's window ID, or its room's ID, is a collision")

    def test_a_new_feature_window_under_a_taken_id_is_renamed(self):
        before = self.plan()
        reply = copy.deepcopy(before)
        windows = reply["floors"]["level_0"]["rooms"][0]["bays"][0]["windows"]
        windows.append(dict(windows[0], id="w1", facet=0))
        self.assertEqual(OI.rekey_new_openings(before, reply), ["floors.level_0.rooms.r1.bays[0].windows[1].id"])
        self.assertEqual([w["id"] for w in windows], ["bw1", "r1.window_w1"], "the bay's own window keeps its ID")
        self.assertEqual(OI.stabilise_opening_ids(reply), ["_opening_identity"])
        print("PASS: a window added to a bay under a taken ID is renamed, the bay's own keeps its ID")


class Diff(unittest.TestCase):
    def changes(self, change):
        before = sound_majlis(villa())
        after = copy.deepcopy(before)
        change(room(after, MAJLIS))
        return [{k: c.get(k) for k in ("kind", "change", "collection", "element_id", "feature_collection",
                                        "feature_id", "changed_fields")}
                for c in SD.diff_models(before, after)["changes"]]

    def test_a_deeper_bay_and_its_window(self):
        def change(r):
            r["bays"][0]["depth"] = 0.9
            r["bays"][0]["windows"][0]["width"] = 0.6
        self.assertEqual(self.changes(change), [
            {"kind": "element", "change": "modified", "collection": "bays", "element_id": "majlis_bay",
             "feature_collection": None, "feature_id": None, "changed_fields": ["depth"]},
            {"kind": "element", "change": "modified", "collection": "windows", "element_id": "majlis_bay_w1",
             "feature_collection": "bays", "feature_id": "majlis_bay", "changed_fields": ["width"]}])
        print("PASS: a deeper bay is the bay's change, its wider window the window's")

    def test_a_removed_chamfer_and_an_added_window(self):
        def change(r):
            r["chamfers"] = []
            r["bays"][0]["windows"].append({"id": "majlis_bay_w2", "facet": 0, "offset": 0.3, "width": 0.4})
        rows = self.changes(change)
        self.assertIn({"kind": "element", "change": "removed", "collection": "chamfers", "element_id": "majlis_ch",
                       "feature_collection": None, "feature_id": None, "changed_fields": None}, rows)
        self.assertIn({"kind": "element", "change": "added", "collection": "windows", "element_id": "majlis_bay_w2",
                       "feature_collection": "bays", "feature_id": "majlis_bay", "changed_fields": None}, rows)
        self.assertEqual(len(rows), 2, rows)
        print("PASS: a chamfer taken away and a window added to a bay are named")

    def test_a_malformed_feature_list_is_one_row(self):
        rows = self.changes(lambda r: r.update(bays="S"))
        self.assertEqual([(c["kind"], c["collection"]) for c in rows], [("collection", "bays")])
        print("PASS: a bay list that is not a list is diffed whole")


class Locks(unittest.TestCase):
    SELECTOR = {"kind": "element", "template": "level_0", "room_id": MAJLIS, "collection": "bays",
                "element_id": "majlis_bay"}

    def verify(self, selector, change):
        source = sound_majlis(villa())
        manifest = SL.build_lock_manifest(source, [selector])
        candidate = copy.deepcopy(source)
        change(room(candidate, MAJLIS))
        try:
            return SL.verify_lock_manifest(source, candidate, manifest)["ok"]
        except PlanError as error:
            return error.code

    def test_a_locked_depth(self):
        depth = dict(self.SELECTOR, properties=["depth"])
        self.assertEqual(self.verify(depth, lambda r: r["bays"][0].update(depth=0.9)), "LOCK_VIOLATION")
        self.assertTrue(self.verify(depth, lambda r: r["bays"][0]["windows"][0].update(width=0.6)))
        print("PASS: a bay's locked depth holds, its window may change")

    def test_a_whole_lock_holds_the_features_openings(self):
        self.assertEqual(self.verify(self.SELECTOR, lambda r: r["bays"][0]["windows"][0].update(width=0.6)),
                         "LOCK_VIOLATION")
        self.assertEqual(self.verify(self.SELECTOR, lambda r: r.update(bays=[])), "LOCK_VIOLATION")
        chamfer = {"kind": "element", "template": "level_0", "room_id": MAJLIS, "collection": "chamfers",
                   "element_id": "majlis_ch", "properties": ["corner", "size"]}
        self.assertEqual(self.verify(chamfer, lambda r: r["chamfers"][0].update(size=1.2)), "LOCK_VIOLATION")
        self.assertEqual(self.verify(chamfer, lambda r: r.update(rect=[2.0, 19.7, 7.7, 5.5])),
                         "LOCK_CONTEXT_CHANGED", "a corner lock is placed by its room")
        print("PASS: a whole-bay lock holds its window, a chamfer lock its corner and size")


class RoomEdit(unittest.TestCase):
    def test_a_size_that_keeps_the_bay(self):
        model = lone(bays=[bay()], chamfers=[{"id": "c", "corner": "NW", "size": 1.0}])
        self.assertIsNone(refused(model, (2.0, 2.0, 7.0, 5.0)))
        r1 = model["floors"]["level_0"]["rooms"][0]
        self.assertEqual(r1["rect"], [2.0, 2.0, 7.0, 5.0])
        self.assertEqual((r1["bays"][0]["offset"], r1["chamfers"][0]["size"]), (3.0, 1.0), "features keep their offsets")
        print("PASS: a wider room keeps its bay where it was drawn")

    def test_a_size_that_breaks_the_bay(self):
        code, message = refused(lone(bays=[bay()]), (2.0, 2.0, 3.5, 5.0))
        self.assertEqual(code, PI.REFUSED_CODE)
        self.assertIn("لا يبقى البروز أو الشطف صالحًا", message)
        self.assertIn("مقاسات تعمل في هذا الموضع", message, "the sizes offered keep the bay too")
        code, message = refused(lone(chamfers=[{"id": "c", "corner": "NW", "size": 2.5}]), (2.0, 2.0, 2.4, 5.0))
        self.assertIn("لا يبقى البروز أو الشطف صالحًا", message)
        print("PASS: a room too short for its bay or chamfer is refused, with sizes that work")

    def test_a_window_slid_into_the_mouth(self):
        # The window (5.0-6.0 m on the south wall) slides back inside a 4.8 m wall, to
        # 3.8-4.8 m: into the bay's mouth (2.0-4.0 m).
        model = lone(bays=[bay()], windows=[{"id": "w", "edge": "S", "offset": 5.5, "width": 1.0}])
        code, message = refused(model, (2.0, 2.0, 4.8, 5.0))
        self.assertIn("لا يبقى البروز أو الشطف صالحًا: نافذة على الجدار الجنوبي تقع في فتحة البروز «b»", message)
        self.assertEqual(model["floors"]["level_0"]["rooms"][0]["windows"][0]["offset"], 5.5, "nothing saved")
        self.assertIsNone(refused(lone(windows=[{"id": "w", "edge": "S", "offset": 5.5, "width": 1.0}]),
                                  (2.0, 2.0, 4.8, 5.0)), "without the bay the window slides")
        print("PASS: a window the new size would slide into a bay's mouth refuses the size")

    def test_a_bay_that_would_leave_the_site_or_reach_a_neighbour(self):
        code, message = refused(lone(bays=[bay()]), (2.0, 2.0, 6.0, 6.6))
        self.assertIn("يخرج بروزها عن حدود الأرض (12 × 9 م)", message)
        self.assertNotIn("يخرج عن حدود الأرض", message, "the room itself stays inside")
        code, message = refused(lone(bays=[bay()], neighbour=(2.0, 7.8, 6.0, 1.0)), (2.0, 2.0, 6.0, 5.5))
        self.assertIn("يتداخل بروزها مع «مخزن»", message)
        self.assertNotIn("يتداخل مع", message, "the room itself does not reach it")
        print("PASS: a bay pushed off the site or into a neighbour is refused")


class Voids(unittest.TestCase):
    def shaped(self, rect, **features):
        out = {"id": "a", "rect": list(rect), "doors": [], "windows": []}
        out.update(features)
        return out

    def test_a_join_keeps_the_bays_where_they_were(self):
        north = bay(edge="N", offset=2.0, width=1.6, depth=0.5)
        grown = PV._join(self.shaped((0, 0, 4, 3), bays=[north]), "W", (4, 0, 2, 3))
        self.assertEqual((grown["rect"], grown["bays"][0]["offset"]), ([0, 0, 6, 3], 2.0))
        before = self.shaped((2, 0, 4, 3), bays=[north])
        grown = PV._join(before, "E", (0, 0, 2, 3))
        self.assertEqual((grown["rect"], grown["bays"][0]["offset"]), ([0, 0, 6, 3], 4.0),
                         "the corner moved back by 2 m: the bay is 2 m further from it")

        def mouth(r):
            return [(r["rect"][0] + lo, r["rect"][0] + hi) for lo, hi in RS.feature_spans(r, "N")]
        self.assertEqual(mouth(grown), mouth(before), "the bay stands where it was drawn")
        self.assertEqual(mouth(grown), [(3.2, 4.8)])
        print("PASS: a void joined to a room keeps its bay where it was drawn")

    def test_a_join_that_takes_a_featured_wall_is_refused(self):
        east = bay(edge="E", offset=1.5, width=1.6, depth=0.5)
        self.assertIsNone(PV._join(self.shaped((0, 0, 4, 3), bays=[east]), "W", (4, 0, 2, 3)))
        ne = {"id": "c", "corner": "NE", "size": 1.0}
        self.assertIsNone(PV._join(self.shaped((0, 0, 4, 3), chamfers=[ne]), "W", (4, 0, 2, 3)))
        unsound = bay(edge="N", offset=2.0, width=1.6, depth=3.0)
        self.assertIsNone(PV._join(self.shaped((0, 0, 4, 3), bays=[unsound]), "W", (4, 0, 2, 3)))
        self.assertIsNotNone(PV._join(self.shaped((0, 0, 4, 3), chamfers=[dict(ne, corner="NW")]), "W", (4, 0, 2, 3)))
        print("PASS: a void is not joined across a wall that has a bay or a chamfer, nor to an unsound room")

    def test_a_bay_in_the_void(self):
        rooms = [self.shaped((0, 0, 4, 3), bays=[bay(edge="E", offset=1.5, width=1.6, depth=0.5)])]
        self.assertTrue(PV._bay_in(rooms, (4, 0, 2, 3)))
        self.assertFalse(PV._bay_in(rooms, (4.6, 0, 2, 3)))
        self.assertFalse(PV._bay_in([self.shaped((0, 0, 4, 3))], (4, 0, 2, 3)))
        print("PASS: a void a bay reaches into is not empty floor")


def apartments():
    """The live apartment layout (rooms and walls, no openings), as test_entrance_faces_street has it."""
    model = json.loads(MIRROR.read_text(encoding="utf-8"))
    for floor in model["floors"].values():
        for r in floor["rooms"]:
            r["doors"], r["windows"], r["points"] = [], [], []
    return model


def apartment_room(model, template, name):
    return next(r for r in model["floors"][template]["rooms"] if r["id"] == "%s_apartment_1_%s" % (template, name))


class StreetMirror(unittest.TestCase):
    def featured(self):
        model = apartments()
        for template in (GROUND, UPPER):
            bedroom = apartment_room(model, template, "bedroom_1")      # [2.0, 14.8, 4.2, 4.7]
            bedroom["bays"] = [{"id": "bed_bay", "edge": "S", "kind": "polygon3", "offset": 3.0, "width": 1.6,
                                "depth": 0.5}]
            living = apartment_room(model, template, "living_1")        # [2.0, 2.0, 5.2, 4.2]
            living["chamfers"] = [{"id": "liv_ch", "corner": "NW", "size": 1.0, "residual": "outside"},
                                  {"id": "liv_ch2", "corner": "NE", "size": 0.6}]
        return model

    def test_bare_features_turn_with_their_room(self):
        model = self.featured()
        turned, side = R._street_mirror(model, PLOT, A.dwelling_kind(model))
        self.assertEqual(side, "S")
        for template in (GROUND, UPPER):
            bedroom = apartment_room(turned, template, "bedroom_1")
            self.assertEqual(bedroom["rect"], [2.0, 4.5, 4.2, 4.7])
            self.assertEqual(bedroom["bays"], [{"id": "bed_bay", "edge": "N", "kind": "polygon3", "offset": 3.0,
                                                "width": 1.6, "depth": 0.5}])
            living = apartment_room(turned, template, "living_1")
            self.assertEqual(living["rect"], [2.0, 17.8, 5.2, 4.2])
            self.assertEqual([c["corner"] for c in living["chamfers"]], ["SW", "SE"])
            # The same outline, turned: z -> 24 - z.
            for before, after in ((apartment_room(model, template, "bedroom_1"), bedroom),
                                  (apartment_room(model, template, "living_1"), living)):
                b0, b1 = RS.bounds(before), RS.bounds(after)
                self.assertAlmostEqual(b1[1], 24 - b0[3])
                self.assertAlmostEqual(b1[3], 24 - b0[1])
                self.assertEqual((b1[0], b1[2]), (b0[0], b0[2]))
                self.assertAlmostEqual(RS.area_parts(after)["total"], RS.area_parts(before)["total"])
                self.assertEqual(RS.check_room(after, 0.2), [])
        print("PASS: a bay on the street side comes to the far side, a chamfer to the turned corner")

    def test_features_with_openings_or_unsound_stay(self):
        model = self.featured()
        apartment_room(model, GROUND, "bedroom_1")["bays"][0]["windows"] = [
            {"id": "bw", "facet": 1, "offset": 0.3, "width": 0.4}]
        self.assertIsNone(R._street_mirror(model, PLOT, A.dwelling_kind(model)), "a feature's window is not turned")
        model = self.featured()
        apartment_room(model, UPPER, "bedroom_1")["bays"][0]["depth"] = 5.0
        self.assertIsNone(R._street_mirror(model, PLOT, A.dwelling_kind(model)), "an unsound bay is not turned")
        print("PASS: a plan whose features have openings, or are unsound, is not mirrored")


    def test_either_axis(self):
        """The helper on both axes: a bay on a side along the turn is measured from its other end."""
        def plan():
            return {"rect": [0.0, 0.0, 6.0, 4.0], "chamfers": [{"id": "c1", "corner": "NE", "size": 1.0},
                                                               {"id": "c2", "corner": "SW", "size": 0.8}],
                    "bays": [{"id": "n", "edge": "N", "kind": "polygon5", "offset": 2.0, "width": 1.8, "depth": 0.6},
                             {"id": "e", "edge": "E", "kind": "semicircle", "offset": 2.4, "width": 1.6, "depth": 0.5}]}
        self.assertEqual(RS.check_room(plan(), 0.2), [])
        for axis, edges, offsets, corners in ((0, ["N", "W"], [4.0, 2.4], ["NW", "SE"]),
                                              (1, ["S", "E"], [2.0, 1.6], ["SE", "NW"])):
            before, after = plan(), plan()
            R._mirror_features(after, axis)
            self.assertEqual([b["edge"] for b in after["bays"]], edges)
            self.assertEqual([b["offset"] for b in after["bays"]], offsets)
            self.assertEqual([c["corner"] for c in after["chamfers"]], corners)
            b0, b1 = RS.bounds(before), RS.bounds(after)
            size = (6.0, 4.0)[axis]
            self.assertAlmostEqual(b1[axis], size - b0[axis + 2])
            self.assertAlmostEqual(b1[axis + 2], size - b0[axis])
            self.assertAlmostEqual(RS.area_parts(after)["total"], RS.area_parts(before)["total"])
            self.assertEqual(RS.check_room(after, 0.2), [])
        print("PASS: mirrored across x or z, the features keep their outline turned")


class Placement(unittest.TestCase):
    def test_a_plan_with_features_is_not_placed(self):
        plain = lone(neighbour=(3.0, 3.0, 3.0, 3.0))
        self.assertIsNotNone(OR.place_nonoverlapping(plain), "the placement places the plain overlap")
        shaped = lone(neighbour=(3.0, 3.0, 3.0, 3.0), bays=[bay(offset=2.0, depth=0.5)])
        self.assertIsNone(OR.place_nonoverlapping(shaped))
        print("PASS: the greedy placement leaves a plan with bays to the owner")


class Told(unittest.TestCase):
    TABLE = "| الفراغ | المقاس | المساحة |\n|---|---|---|\n| مجلس | 7.40 × 5.30 | %s |\n"

    def test_report_facts(self):
        model = sound_majlis(villa())
        row = next(r for level in F.facts(model)["levels"] for r in level["rooms"] if r["name"] == "مجلس")
        self.assertEqual((row["w"], row["d"]), (7.4, 5.3), "the clear rectangle is the room's size")
        self.assertEqual(row["area_total"], 40.86)
        self.assertEqual(row["area_words"], "39.22 م² + بروز 2.08 م² − شطف 0.44 م² = 40.86 م²")
        self.assertIn("بروز خماسي الأضلاع", row["shape"])
        for value in (None, [], [{}], "x", {}, 0, False, [[]]):     # its own test, without importing the module
            self.assertEqual(F._has_features({"bays": value}), RS.has_shape({"bays": value}), value)
            self.assertEqual(ARCH._has_features({"chamfers": value}), RS.has_shape({"chamfers": value}), value)
        plain = next(r for level in F.facts(villa())["levels"] for r in level["rooms"] if r["name"] == "مجلس")
        self.assertNotIn("area_total", plain)
        self.assertIn("| مجلس | 7.40 × 5.30؛ بروز خماسي الأضلاع", F.facts_markdown(model))
        self.assertEqual(F.mismatches(F.facts_markdown(model), model), [])
        # A report may state the room's whole area, its rectangle's or its axes'.
        for stated in ("40.86", "39.22", "41.80"):
            self.assertEqual(F.mismatches(self.TABLE % stated, model), [], stated)
        self.assertEqual([m["kind"] for m in F.mismatches(self.TABLE % "48.00", model)], ["room_area"])
        # 40.48 m² is within the tolerance of the whole area only (not of 39.22 nor of 41.80).
        self.assertEqual(F.mismatches(self.TABLE % "40.48", model), [])
        self.assertEqual([m["kind"] for m in F.mismatches(self.TABLE % "40.48", villa())], ["room_area"],
                         "without the bay and the chamfer, that area is wrong")
        print("PASS: the report facts tell the bay and the chamfer, and accept the whole area")

    def test_room_dimensions(self):
        model = sound_majlis(villa())
        view = RD.view(model)
        self.assertEqual(view["clear"]["level_0/" + MAJLIS], RD.view(villa())["clear"]["level_0/" + MAJLIS])
        self.assertEqual(list(view["shape"]), ["level_0/" + MAJLIS])
        self.assertEqual(view["shape"]["level_0/" + MAJLIS]["area"], "39.22 م² + بروز 2.08 م² − شطف 0.44 م² = 40.86 م²")
        self.assertNotIn("shape", RD.view(villa()))
        self.assertEqual(RD.shape_label(room(model, MAJLIS), model),
                         "بروز خماسي الأضلاع 2.89 × 1.00 على الجدار الجنوبي، شطف 0.94 في الزاوية الجنوبية الغربية")
        self.assertEqual(RD.shape_label(room(villa(), MAJLIS), villa()), "")
        self.assertEqual(RD.area_label(room(villa(), MAJLIS), villa()), "")
        self.assertIn("+ بروز", R._clear_text(room(model, MAJLIS), model, area=True))
        self.assertEqual(R._clear_text(room(villa(), MAJLIS), villa(), area=True), "7.40 × 5.30 م (39.2 م²)")
        print("PASS: the page's sizes keep the clear rectangle and tell the features beside it")

    def test_the_architecture_layer_gives_the_space_its_outline(self):
        # Room shapes stage 3: the 3D, the drawings and the IFC draw bays and chamfers
        # truly, so the space is no longer its rectangle here; the layer says only that
        # its own (axis-aligned) walls stay on the rectangle's edges.
        model = sound_majlis(villa())
        arch = ARCH.compile_architecture(model)
        sid = "bld_0.level_0." + MAJLIS
        self.assertFalse([a for a in arch["approximations"] if a["reason"] == "SPACE_SHAPE_APPROXIMATED"])
        self.assertEqual([a["space_id"] for a in arch["approximations"]
                          if a["reason"] == "SPACE_SHAPE_WALLS_ON_RECTANGLE"], [sid])
        self.assertFalse([i for i in arch["issues"] if i["code"] == "SPACE_SHAPE_UNSUPPORTED"])
        space = next(s for s in arch["spaces"] if s["space_id"] == sid)
        self.assertEqual(space["boundary_basis"], "outline")
        self.assertEqual(space["outline"], [[round(x, 6), round(z, 6)] for x, z in RS.footprint(room(model, MAJLIS))])
        # Centrelines: the rectangle, the five-sided bay added, the open chamfer taken.
        parts = RS.area_parts(room(model, MAJLIS))
        self.assertAlmostEqual(space["area_m2"], 7.6 * 5.5 + parts["bay_area"] - 0.5, places=6)
        plain = ARCH.compile_architecture(villa())
        self.assertFalse([a for a in plain["approximations"] if a["reason"].startswith("SPACE_SHAPE")])
        self.assertFalse([s for s in plain["spaces"] if "outline" in s])
        print("PASS: the architecture layer gives a featured room its outline and says its walls are the rectangle's")


if __name__ == "__main__":
    unittest.main(verbosity=1)
