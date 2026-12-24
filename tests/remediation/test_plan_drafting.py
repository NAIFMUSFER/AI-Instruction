#!/usr/bin/env python3
"""Drafting-layer regressions for ACS plan drawings (stdlib only; runs with python -S).

Synthetic canonical models only. The drafting layer may draw only what the
canonical model states (walls at the model thickness, doors, windows, docks,
explicit stairs) plus disclosed conventions (door swing side/hand). These tests
pin the professional-drawing rules (merged walls, cut openings, swing choice,
dimension chains that close, net areas to wall faces, standard scale and paper,
NCS layer names) and that the provenance-bound projection contract is untouched.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import acs_drafting_standards as STD
import acs_plan_drafting as D
from acs_plan_lock_binding import PlanLockWorkspace
from acs_plan_projection import project, render_svg, to_svg
from acs_plan_review import PlanWorkspace, canonical

BRIEF = "شقة تجريبية بعرض 12 متر"
SVG = "{http://www.w3.org/2000/svg}"


def program():
    start = BRIEF.index("12")
    return [{"id": "width", "metric": "site_width_m", "expected": 12.0, "source": "requested",
             "evidence": "12", "source_span": {"start": start, "end": start + 2}}]


def verified(_model):
    return {"scopes": {"topology": "PASS", "vertical_circulation": "PASS"}, "issues": []}


def door(i, edge, offset, width=0.9, **extra):
    return dict({"id": i, "edge": edge, "offset": offset, "width": width, "height": 2.1, "material": "wood"}, **extra)


def home():
    """Living + bedroom side by side over a corridor; centre-line rectangles, 0.2 m walls."""
    return {
        "meta": {"type": "residential", "name": "drafting-home"},
        "site": {"w": 12.0, "d": 10.0}, "wall_h": 3.0, "wall_t": 0.2, "floor_height": 3.2,
        "levels": [{"index": 0, "template": "g"}],
        "floors": {"g": {"rooms": [
            {"id": "living", "name": "صالة", "role": "living", "rect": [0.1, 0.1, 6.0, 5.0],
             "doors": [door("living_bed", "E", 2.5), door("living_hall", "S", 1.5, 1.6)],
             "windows": [{"id": "living_win", "edge": "N", "offset": 3.0, "width": 2.0, "sill": 0.9, "height": 1.5}]},
            {"id": "bed", "name": "غرفة نوم", "role": "bedroom", "rect": [6.1, 0.1, 4.0, 5.0],
             "doors": [door("bed_living", "W", 2.5), door("bed_hall", "S", 3.0)], "windows": []},
            {"id": "hall", "name": "ممر", "role": "corridor", "rect": [0.1, 5.1, 10.0, 1.5],
             "doors": [door("hall_bed", "N", 9.0), door("hall_entry", "W", 0.75, 1.0)], "windows": []},
            {"id": "porch", "name": "رواق", "role": "porch", "walls": [], "rect": [0.1, 6.6, 3.0, 1.4],
             "doors": [], "windows": []},
        ]}},
    }


def stair_home():
    """Two storeys with an explicit U stair (the same contract the planner authors)."""
    stair = {"id": "st_0_1", "kind": "stairs", "form": "u_return", "x": 1.2, "z": 2.0, "y": 0, "w": 1.9,
             "d": 3.8, "h": 3.4, "rot": 0, "count": 1, "pitch": 1, "dir": "x",
             "stair": {"schema": "acs.stair/1", "source_level_index": 0, "target_level_index": 1,
                       "source_elevation_m": 0, "target_elevation_m": 3.4, "flight_width_m": 0.9,
                       "gap_m": 0.1, "tread_m": 0.25, "risers_per_flight": 9, "entry_landing_m": 0.9,
                       "mid_landing_m": 0.9, "landing_thickness_m": 0.15}}

    def rooms(stairs):
        return [
            {"id": "hall", "name": "ممر", "role": "corridor", "rect": [0.1, 0.1, 6.0, 1.5],
             "doors": [door("hall_core", "S", 1.2)], "windows": []},
            {"id": "core", "name": "الدرج", "role": "stairs", "core_id": "c1", "rect": [0.1, 1.6, 2.4, 4.0],
             "doors": [door("core_hall", "N", 1.2)], "windows": [], "objects": stairs},
            {"id": "living", "name": "صالة", "role": "living", "rect": [2.5, 1.6, 3.6, 4.0],
             "doors": [door("living_hall", "N", 1.8)], "windows": []},
        ]
    return {"meta": {"type": "residential"}, "site": {"w": 12.0, "d": 6.0}, "wall_h": 3.2, "wall_t": 0.2,
            "floor_height": 3.4,
            "levels": [{"index": 0, "template": "g", "elevation": 0}, {"index": 1, "template": "f", "elevation": 3.4}],
            "floors": {"g": {"rooms": rooms([stair])}, "f": {"rooms": rooms([])}}}


def warehouse():
    return {"meta": {"type": "warehouse", "name": "drafting-warehouse"}, "site": {"w": 30.0, "d": 20.0},
            "wall_h": 7.5, "wall_t": 0.2, "floor_height": 8.0,
            "levels": [{"index": 0, "template": "g"}],
            "floors": {"g": {"rooms": [
                {"id": "store", "name": "Storage", "role": "storage", "rect": [0.0, 0.0, 18.0, 16.0],
                 "walls": ["N", "S", "W"], "doors": [], "windows": [], "racks": [], "lanes": [], "stations": [],
                 "docks": []},
                {"id": "ship", "name": "Shipping", "role": "outbound", "rect": [18.0, 0.0, 6.0, 16.0],
                 "walls": ["N", "S", "E"], "doors": [], "windows": [], "racks": [], "lanes": [], "stations": [],
                 "docks": [{"id": "dock_e", "edge": "E", "offset": 4.0, "width": 3.6, "height": 4.2,
                            "count": 2, "pitch": 6.0}]},
            ]}}}


def draft_revision(model):
    ws = PlanWorkspace()
    return ws.propose(copy.deepcopy(model), brief=BRIEF, requirements=program(), expected_head=None,
                      note="drafting fixture")


def drafting(model, level=0):
    rev = draft_revision(model)
    p = project(rev, level)
    return rev, p, D.level_drafting(rev.model, level, p["primitives"], p["source_map"])


def inside(loops, x, z):
    """Even-odd point test over all outline loops (holes included)."""
    hit = False
    for loop in loops:
        for (x1, z1), (x2, z2) in zip(loop, loop[1:] + loop[:1]):
            if (z1 > z) != (z2 > z) and x < x1 + (z - z1) * (x2 - x1) / (z2 - z1):
                hit = not hit
    return hit


class WallTests(unittest.TestCase):
    def test_walls_use_canonical_thickness_and_outer_faces(self):
        _, _, d = drafting(home())
        self.assertEqual(d["wall_thickness_m"], 0.2)
        # Room rectangles are wall centre lines, so the outer faces sit 0.1 m outside them.
        x0, z0, x1, z1 = d["bounds"]
        self.assertAlmostEqual(x0, 0.0)
        self.assertAlmostEqual(z0, 0.0)
        self.assertAlmostEqual(x1, 10.2)
        self.assertAlmostEqual(z1, 8.0)  # the open porch reaches further south than the walls

    def test_shared_wall_is_drawn_once_and_corners_close(self):
        _, _, d = drafting(home())
        loops = d["walls"]["cut"]
        self.assertTrue(inside(loops, 6.1, 1.0), "shared living/bedroom wall")
        self.assertTrue(inside(loops, 6.05, 1.0) and inside(loops, 6.15, 1.0))
        self.assertTrue(inside(loops, 0.03, 0.03), "outer north-west corner is filled")
        self.assertTrue(inside(loops, 10.17, 6.67), "outer south-east corner is filled")
        self.assertFalse(inside(loops, 3.0, 3.0), "room interior is not poche")
        # No double outline: the shared wall's centre line is never an outline edge.
        for loop in loops:
            for (xa, za), (xb, zb) in zip(loop, loop[1:] + loop[:1]):
                self.assertFalse(abs(xa - 6.1) < 1e-9 and abs(xb - 6.1) < 1e-9 and 0.2 < min(za, zb) < 4.0)

    def test_openings_cut_the_wall(self):
        _, _, d = drafting(home())
        loops = d["walls"]["cut"]
        self.assertFalse(inside(loops, 6.1, 2.6), "door through the shared wall")
        self.assertFalse(inside(loops, 3.1, 0.1), "window in the north wall")
        self.assertTrue(inside(loops, 1.0, 0.1), "north wall beside the window")

    def test_low_walls_are_drawn_uncut(self):
        model = home()
        model["floors"]["g"]["rooms"][3]["walls"] = ["W"]
        model["floors"]["g"]["rooms"][3]["wall_h"] = 0.9
        _, _, d = drafting(model)
        self.assertTrue(d["walls"]["low"], "a parapet below the 1.2 m cut plane is an outline")
        self.assertFalse(inside(d["walls"]["cut"], 0.1, 7.5))
        self.assertTrue(inside(d["walls"]["low"], 0.1, 7.5))


class OpeningTests(unittest.TestCase):
    def test_paired_door_is_one_symbol_swinging_into_the_private_room(self):
        _, _, d = drafting(home())
        shared = [o for o in d["doors"] if o["axis"] == "z" and abs(o["fixed"] - 6.1) < 1e-9]
        self.assertEqual(len(shared), 1)
        door_row = shared[0]
        self.assertEqual(door_row["rooms"], ["bed", "living"])
        self.assertEqual(door_row["swing_room"], "bed")
        self.assertEqual(door_row["swing_basis"], "DRAFTING_DEFAULT")
        self.assertEqual(len(door_row["source_ids"]), 2, "both canonical door records keep their identity")
        leaf = door_row["leaves"][0]
        self.assertAlmostEqual(leaf["radius"], 0.9)
        # Swings east into the bedroom from the bedroom face of the wall (x = 6.2).
        self.assertAlmostEqual(leaf["hinge"][0], 6.2)
        self.assertAlmostEqual(leaf["open"][0], 6.2 + 0.9)
        # Hinge on the jamb nearer the bedroom's north corner, so the leaf rests on a wall.
        self.assertAlmostEqual(leaf["hinge"][1], 0.1 + 2.5 - 0.45)

    def test_corridor_door_swings_into_the_room(self):
        _, _, d = drafting(home())
        row = next(o for o in d["doors"] if o["axis"] == "x" and abs(o["fixed"] - 5.1) < 1e-9
                   and abs((o["a"] + o["b"]) / 2 - 9.1) < 1e-6)
        self.assertEqual(row["swing_room"], "bed")
        self.assertLess(row["leaves"][0]["open"][1], 5.1, "opens north, into the bedroom")

    def test_wide_opening_is_a_double_door(self):
        _, _, d = drafting(home())
        row = next(o for o in d["doors"] if abs(o["width"] - 1.6) < 1e-9)
        self.assertEqual(row["kind"], "double")
        self.assertEqual(len(row["leaves"]), 2)
        self.assertAlmostEqual(row["leaves"][0]["radius"], 0.8)

    def test_window_symbol_has_sill_and_glazing_lines(self):
        rev, _, d = drafting(home())
        self.assertEqual(len(d["windows"]), 1)
        sheet = D.sheet_for(rev.model)
        ops = D.plan_ops(d, D.Paper(sheet))
        glaz = [op for op in ops["lines"] if op["layer"] == "A-GLAZ"]
        self.assertEqual(len(glaz), 4)
        zs = sorted(round(op["a"][1], 4) for op in glaz)
        self.assertEqual(zs[0], 0.0)
        self.assertEqual(zs[-1], 0.2)

    def test_warehouse_docks_are_overhead_openings_and_zones_separate(self):
        _, _, d = drafting(warehouse())
        self.assertEqual(len(d["docks"]), 2)
        self.assertEqual({dock["kind"] for dock in d["docks"]}, {"overhead"})
        self.assertFalse(inside(d["walls"]["cut"], 24.0, 4.0), "dock opening in the east wall")
        self.assertTrue(inside(d["walls"]["cut"], 24.0, 7.0), "wall between the two docks")
        # The two zones share an open edge (no wall): it is drawn as a separation line.
        self.assertIn([[18.0, 0.0], [18.0, 16.0]], d["separations"])


class StairTests(unittest.TestCase):
    def test_departing_stair_has_up_arrow_cut_line_and_overhead_flights(self):
        _, _, d = drafting(stair_home(), 0)
        self.assertEqual(len(d["stairs"]), 1)
        stair = d["stairs"][0]
        self.assertEqual(stair["role"], "up")
        self.assertEqual([a["kind"] for a in stair["arrows"]], ["up"])
        self.assertEqual(stair["arrows"][0]["label"], "صعود")
        self.assertIsNotNone(stair["break"], "the 1.2 m plan cut crosses the first flight")
        self.assertTrue(stair["overhead"], "treads above the cut are dashed")
        tag = next(t for t in d["tags"] if t["label"] == "الدرج")
        self.assertEqual(tag["center"], stair["landing_center"], "the stair tag sits on the landing")

    def test_arriving_stair_is_drawn_from_above_with_down_arrow(self):
        _, _, d = drafting(stair_home(), 1)
        self.assertEqual([s["role"] for s in d["stairs"]], ["down"])
        stair = d["stairs"][0]
        self.assertEqual(stair["arrows"][0]["kind"], "down")
        self.assertEqual(stair["overhead"], [])
        self.assertIsNone(stair["break"])


def stair_room_building(kind, rect, stair=None, floor_height=3.2):
    """Two storeys and a stair room with no stair object: the drawings draw its U stair."""
    def rooms():
        room = {"id": "core", "name": "الدرج", "role": "stairs", "core_id": "c1", "rect": list(rect),
                "doors": [door("core_hall", "N", rect[2] / 2)], "windows": []}
        if stair:
            room["stair"] = dict(stair)
        return [{"id": "hall", "name": "ممر", "role": "corridor", "rect": [rect[0], rect[1] - 1.5, rect[2], 1.5],
                 "doors": [door("hall_core", "S", rect[2] / 2)], "windows": []}, room]
    return {"meta": {"type": kind}, "site": {"w": 20, "d": 20}, "floor_height": floor_height, "wall_h": 3.0,
            "wall_t": 0.2, "levels": [{"index": 0, "template": "g"}, {"index": 1, "template": "u"}],
            "floors": {"g": {"rooms": rooms()}, "u": {"rooms": rooms()}}}


class StairDefaultTests(unittest.TestCase):
    """Review 2026-12-01 #4 and #6: drawn stairs took the code limits as defaults (riser 0.188,
    tread 0.254), a warehouse the dwelling ones (0.190 / 0.254), and a flight narrowed to fit
    its room was silent."""

    def stair(self, kind, rect, **extra):
        return drafting(stair_room_building(kind, rect, **extra))[2]

    def test_a_roomy_stair_room_draws_a_comfortable_stair(self):
        d = self.stair("villa", [1, 2, 3.0, 6.0])
        [s] = d["stairs"]
        self.assertEqual((s["risers_total"], s["tread_m"]), (19, 0.285))
        self.assertTrue(0.16 <= s["riser_m"] <= 0.17)
        self.assertTrue(0.60 <= 2 * s["riser_m"] + s["tread_m"] <= 0.65)
        self.assertEqual(s["fitted"], [])
        self.assertNotIn("stair_room_flight_fitted", d["drafting_defaults"])

    def test_a_warehouse_or_a_clinic_draws_the_non_residential_stair(self):
        for kind in ("warehouse", "clinic", "polyclinic"):
            with self.subTest(kind=kind):
                [s] = self.stair(kind, [1, 2, 3.0, 6.0], floor_height=4.0)["stairs"]
                self.assertLessEqual(s["riser_m"], STD.STAIR["general"]["riser_max_m"]["value"])
                self.assertGreaterEqual(s["tread_m"], STD.STAIR["general"]["tread_min_m"]["value"])
                self.assertEqual((s["risers_total"], s["tread_m"]), (23, 0.28), "23 x 0.174 m, not 21 x 0.190")

    def test_a_tight_room_falls_back_to_the_code_limits_before_any_fitting(self):
        [s] = self.stair("villa", [1, 2, 4.0, 4.0])["stairs"]       # a residential layout's 4 x 4 m core
        self.assertEqual((s["risers_total"], s["tread_m"], s["fitted"]), (17, 0.254, []))

    def test_a_flight_narrowed_to_fit_is_said_on_the_sheet(self):
        d = self.stair("villa", [1, 2, 2.4, 6.0], stair={"flight_w": 1.15})    # 971d30a9: 2.30 m in 2.20 m
        [s] = d["stairs"]
        self.assertEqual((s["fitted"], s["flight_width_m"]), (["flight_width_m"], 1.1))
        self.assertIn("stair_room_flight_fitted", d["drafting_defaults"])
        model = stair_room_building("villa", [1, 2, 2.4, 6.0])
        sheet = D.sheet_for(model)
        texts = [op["text"] for op in D.sheet_ops(d, sheet, D.Paper(sheet), model=model, page_number=1, page_count=1,
                                                   title_en="Level 0", revision_id="r", model_hash="m",
                                                   provenance_hash="p", schedule=False) if op["op"] == "text"]
        self.assertIn("قلبة درج رُسمت أضيق أو بنائمة أقصر لتتسع في غرفته؛ راجع مقاس غرفة الدرج", texts)


class AnnotationTests(unittest.TestCase):
    def test_room_tags_report_net_area_to_wall_faces(self):
        _, p, d = drafting(home())
        living = next(t for t in d["tags"] if t["label"] == "صالة")
        self.assertAlmostEqual(living["clear_w_m"], 5.8)
        self.assertAlmostEqual(living["clear_d_m"], 4.8)
        self.assertAlmostEqual(living["net_area_m2"], 27.84)
        self.assertAlmostEqual(living["axis_area_m2"], 30.0)
        porch = next(t for t in d["tags"] if t["label"] == "رواق")
        # Only the porch edge shared with the corridor wall has a wall face to deduct.
        self.assertAlmostEqual(porch["net_area_m2"], 3.0 * 1.3, places=6)
        self.assertEqual(porch["walls_present"], ["N"])
        self.assertEqual([t["number"] for t in d["tags"]], ["S1", "S2", "S3", "S4"])
        self.assertEqual([t["source_id"] for t in d["tags"]], [x["source_id"] for x in p["primitives"]])

    def test_small_room_labels_stay_inside_their_rooms_and_never_overlap(self):
        """Live QA 2026-11-30 (N-8): the warehouse PDF drew the names of its small rooms
        (S6–S11: stairs, toilets, a 1.8 m corridor, first aid) over each other."""
        def room(i, name, rect):
            return {"id": i, "name": name, "role": "office", "rect": rect, "doors": [], "windows": [], "racks": [],
                    "lanes": [], "stations": [], "docks": []}
        row = [("الدرج (أ)", 5.5), ("دورة مياه رجال", 3.0), ("ممر العمال إلى الإدارة", 1.8), ("دورة مياه نساء", 2.6),
               ("إسعافات أولية", 3.4), ("الدرج (ب)", 5.5)]
        rooms, x = [], 0.0
        for k, (name, w) in enumerate(row):
            rooms.append(room("r%d" % k, name, [round(x, 3), 0.0, w, 2.7]))
            x += w
        rooms.append(room("store", "التخزين المبرّد", [0.0, 2.7, 34.2, 43.35]))
        model = {"meta": {"type": "warehouse", "name": "small-rooms"}, "site": {"w": 34.2, "d": 46.05}, "wall_h": 7.5,
                 "wall_t": 0.2, "floor_height": 8.0, "levels": [{"index": 0, "template": "g"}],
                 "floors": {"g": {"rooms": rooms}}}
        rev, _, d = drafting(model)
        sheet = D.sheet_for(rev.model)
        for scale in (sheet["scale"], 200):          # as chosen, and at the live sheet's 1:200
            paper = D.Paper(dict(sheet, mm_per_m=1000.0 / scale))
            boxes, by_number = [], {}
            for op in D.plan_ops(d, paper)["rooms"]:
                x0, _ = paper.to_paper(op["rect"][:2])
                x1, _ = paper.to_paper((op["rect"][0] + op["rect"][2], 0.0))
                for t in op["texts"]:
                    cx, cy = paper.to_paper(t["at"])
                    half = D.text_width_mm(t["text"], t["size"]) / 2
                    self.assertGreaterEqual(t["size"], STD.TEXT_HEIGHT_MM["minimum"] - 1e-9, t["text"])
                    self.assertTrue(x0 <= cx - half and cx + half <= x1, "%s: «%s» runs past its room" % (op["number"], t["text"]))
                    boxes.append((op["number"], (cx - half, cy - 1.15 * t["size"], cx + half, cy + 0.3 * t["size"])))
                by_number[op["number"]] = [t["text"] for t in op["texts"] if t.get("role") == "name"]
            for i, (a, box_a) in enumerate(boxes):
                for b, box_b in boxes[i + 1:]:
                    if a != b:
                        self.assertFalse(min(box_a[2], box_b[2]) > max(box_a[0], box_b[0])
                                         and min(box_a[3], box_b[3]) > max(box_a[1], box_b[1]), "%s over %s at 1:%d" % (a, b, scale))
            # The corridor's name does not fit even on two lines: its number stands in, and the
            # sheet's area schedule names it.
            self.assertEqual(by_number["S3"], ["S3"])
            sheet_texts = [op["text"] for op in D.sheet_ops(d, sheet, paper, model=rev.model, page_number=1, page_count=1,
                                                             title_en="Level 0", revision_id=rev.id, model_hash="m",
                                                             provenance_hash="p", schedule=True) if op["op"] == "text"]
            self.assertIn("ممر العمال إلى الإدارة", sheet_texts)
        self.assertEqual(by_number["S1"], ["الدرج (أ)"], "a name that fits is drawn whole")
        self.assertEqual(by_number["S2"], ["دورة", "مياه رجال"], "a longer name takes two lines before its number")

    def test_stair_labels_stay_inside_their_stair_rooms(self):
        """Live QA 2026-11-30 (A4-1): in the warehouse PDF «صعود» crossed the walls and door
        swings of the stair rooms S6 and S11, and the short level-change steps S16 put theirs
        on the next room's name (S15), where that name cut it to «معو…»."""
        def room(i, name, rect, role="office", **extra):
            return dict({"id": i, "name": name, "role": role, "rect": rect, "doors": [], "windows": [], "racks": [],
                         "lanes": [], "stations": [], "docks": []}, **extra)
        stair = {"risers": 23, "tread_m": 0.279, "flight_w": 1.25, "floor_landing_end": "W"}
        steps = {"id": "steps_1", "kind": "stairs", "x": 0.7, "z": 1.0, "w": 2.0, "d": 1.4, "h": 1.05, "rot": 270,
                 "y": 0.0}   # the designer's steps from +0.15 up to the +1.20 dock level, rising east
        ground = [
            room("corr", "ممر الإدارة", [3.0, 10.9, 22.0, 1.5], "corridor",
                 doors=[door("corr_a", "S", 1.0), door("corr_b", "S", 21.0)]),
            room("stair_a", "الدرج (أ)", [3.0, 12.4, 5.6, 2.7], "stairs", core_id="ca", stair=stair),
            room("wc_m", "دورة مياه رجال", [8.6, 12.4, 3.0, 2.7]),
            room("pass", "ممر العمال إلى الإدارة", [11.6, 12.4, 1.8, 2.7]),
            room("wc_f", "دورة مياه نساء", [13.4, 12.4, 2.6, 2.7]),
            room("aid", "إسعافات أولية", [16.0, 12.4, 3.4, 2.7]),
            room("stair_b", "الدرج (ب)", [19.4, 12.4, 5.6, 2.7], "stairs", core_id="cb",
                 stair=dict(stair, floor_landing_end="E")),
            room("elec", "غرفة الكهرباء الرئيسية", [3.0, 15.1, 7.0, 4.0]),
            room("corr_wk", "ممر خدمات العمال", [10.0, 15.1, 4.6, 2.0], "corridor"),
            room("steps", "درجات فرق المنسوب", [14.6, 15.1, 1.4, 2.0], "circulation", objects=[steps]),
            room("corr_dk", "ممر العمال (منسوب الرصيف)", [16.0, 15.1, 5.0, 2.0], "corridor"),
            room("entry", "مدخل العمال", [21.0, 15.1, 4.0, 2.9]),
            room("cold", "التخزين المبرّد", [3.0, 19.1, 34.0, 33.85], "cold_storage"),
        ]
        upper = [room("stair_a", "الدرج (أ)", [3.0, 12.4, 5.6, 2.7], "stairs", core_id="ca", stair=stair),
                 room("stair_b", "الدرج (ب)", [19.4, 12.4, 5.6, 2.7], "stairs", core_id="cb",
                      stair=dict(stair, floor_landing_end="E")),
                 room("offices", "مكاتب", [8.6, 12.4, 10.8, 2.7])]
        model = {"meta": {"type": "warehouse", "name": "stair-labels"}, "site": {"w": 40.0, "d": 60.0},
                 "wall_h": 3.8, "wall_t": 0.2, "floor_height": 4.0,
                 "levels": [{"index": 0, "template": "g", "elevation": 0.0},
                            {"index": 1, "template": "f", "elevation": 4.0}],
                 "floors": {"g": {"rooms": ground}, "f": {"rooms": upper}}}
        def ink(t, paper):   # a centred line's ink on paper, as the room tags set theirs
            cx, cy = paper.to_paper(t["at"])
            half_w = D.text_width_mm(t["text"], t["size"]) / 2
            return (cx - half_w, cy - 1.15 * t["size"], cx + half_w, cy + 0.3 * t["size"])

        def over(a, b):
            return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])

        rev, _, d = drafting(model)
        sheet = D.sheet_for(rev.model)
        self.assertEqual(sheet["scale"], 200, "the live sheet's scale")
        self.assertEqual(sorted(s["room_id"] for s in d["stairs"]), ["stair_a", "stair_b", "steps"])
        half = d["wall_thickness_m"] / 2
        for scale in (100, 200):
            paper = D.Paper(dict(sheet, mm_per_m=1000.0 / scale))
            ops = D.plan_ops(d, paper)
            clear = {}
            for tag in d["tags"]:
                x, z, w, dd = tag["rect"]
                walls = set(tag["walls_present"])
                a = paper.to_paper((x + half * ("W" in walls), z + half * ("N" in walls)))
                b = paper.to_paper((x + w - half * ("E" in walls), z + dd - half * ("S" in walls)))
                clear[tag["label"]] = (a[0], a[1], b[0], b[1])
            lettering = [ink(t, paper) for op in ops["rooms"] for t in op["texts"]]
            labels = [t for t in ops["texts"] if t["text"] in ("صعود", "نزول")]
            homes = {}
            for t in labels:
                box = ink(t, paper)
                self.assertGreaterEqual(t["size"], STD.TEXT_HEIGHT_MM["minimum"] - 1e-9)
                home = [name for name, c in clear.items()
                        if c[0] <= box[0] and box[2] <= c[2] and c[1] <= box[1] and box[3] <= c[3]]
                self.assertTrue(home, "1:%d: «%s» at %s runs past its stair room" % (scale, t["text"], t["at"]))
                homes.setdefault(home[0], []).append(box)
                for other in lettering + [ink(o, paper) for o in labels if o is not t]:
                    self.assertFalse(over(box, other), "1:%d: «%s» over another label" % (scale, t["text"]))
                for door_op in (o for o in ops["lines"] if o["op"] == "arc"):
                    pts = [paper.to_paper(door_op[k]) for k in ("c", "from", "to")]
                    swing = (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))
                    self.assertFalse(over(box, swing), "1:%d: «%s» across a door swing" % (scale, t["text"]))
            self.assertIn("الدرج (أ)", homes, "the stair rooms keep their «صعود»")
            self.assertIn("الدرج (ب)", homes)
            self.assertTrue(set(homes) <= {"الدرج (أ)", "الدرج (ب)", "درجات فرق المنسوب"}, homes)
            arrows = [s for s in ops["symbols"] if s["op"] == "poly"]
            self.assertEqual(len(arrows), 3, "every stair keeps its arrow, with or without its word")
        # At 1:200 the 1.4 m steps room holds its number only: the arrow alone says the way up.
        self.assertNotIn("درجات فرق المنسوب", homes)

    def test_the_roof_deck_is_one_space_on_its_sheet_and_in_its_schedule(self):
        """Owner journey 2026-11-30: the approved PDF's roof page listed 11 spaces all named
        «سطح» (155.95 m2), each piece of the unoccupied roof deck tagged and fenced with a
        dashed line; the roof is one deck."""
        import acs_roof
        model, _, reason = acs_roof.with_default_roof(copy.deepcopy(home()))
        self.assertIsNone(reason)
        rev = draft_revision(model)
        p = project(rev, 1)
        d = D.level_drafting(rev.model, 1, p["primitives"], p["source_map"])
        self.assertEqual([t["label"] for t in d["tags"]], ["سطح"] * 4, "one piece over each room below")
        self.assertEqual(d["separations"], [], "no line between two pieces of the deck")
        paper = D.Paper(D.sheet_for(rev.model))
        lettered = [[t["text"] for t in op["texts"]] for op in D.plan_ops(d, paper)["rooms"]]
        self.assertEqual(sum(1 for texts in lettered if texts), 1, "the deck is named once")
        total = sum(t["net_area_m2"] for t in d["tags"])
        # Owner 2026-12-01: the label gives the deck's net area (clear between the wall
        # faces), as the page does; #285 had pinned the centreline area here.
        self.assertIn(["سطح", D.room_area_label("S1–S4", total)], lettered)
        rows = D.schedule_tags(d)
        self.assertEqual([(r["number"], r["label"]) for r in rows], [("S1–S4", "سطح")])
        self.assertAlmostEqual(rows[0]["net_area_m2"], total, places=2)
        sheet_texts = [op["text"] for op in D.sheet_ops(d, D.sheet_for(rev.model), paper, model=rev.model, page_number=2,
                                                         page_count=2, title_en="Roof", revision_id=rev.id, model_hash="m",
                                                         provenance_hash="p", schedule=True) if op["op"] == "text"]
        self.assertEqual(sheet_texts.count("سطح"), 1, "one schedule row")
        self.assertEqual([t for t in sheet_texts if t.startswith(("مجموع المساحات", "مساحة السطح"))],
                         ["مساحة السطح داخل الدروة"], "a deck is not summed as floor area")
        self.assertEqual(len(d["tags"]), 4, "each piece keeps its own tag and provenance for the receipts")
        # An occupied floor keeps one tag per room.
        ground = D.level_drafting(rev.model, 0, project(rev, 0)["primitives"], project(rev, 0)["source_map"])
        self.assertFalse([t for t in ground["tags"] if "merged" in t or "merged_into" in t])

    def test_dimension_chains_close_on_the_overall_dimension(self):
        _, _, d = drafting(home())
        sides = {c["side"] for c in d["chains"]}
        self.assertEqual(sides, {"N", "S", "W", "E"})
        for chain in d["chains"]:
            overall = next(c for c in d["chains"] if c["side"] == chain["side"] and c["kind"] == "overall")
            self.assertEqual(chain["points"][0], overall["points"][0])
            self.assertEqual(chain["points"][-1], overall["points"][-1])
            segments = [b - a for a, b in zip(chain["points"], chain["points"][1:])]
            self.assertAlmostEqual(sum(segments), overall["points"][-1] - overall["points"][0], places=6)
        north = {c["kind"]: c["points"] for c in d["chains"] if c["side"] == "N"}
        self.assertEqual(north["overall"], [0.0, 10.2])
        self.assertIn(6.1, north["walls"], "interior wall dimensioned to its centre line")
        self.assertIn(2.1, north["openings"])
        self.assertIn(4.1, north["openings"])
        ranks = [c["rank"] for c in d["chains"] if c["side"] == "N"]
        self.assertEqual(ranks, [0, 1, 2], "openings inside, walls, then overall outermost")

    def test_dimension_text_is_metres_to_the_centimetre(self):
        self.assertEqual(D.fmt_length(3.568), "3.57")
        self.assertEqual(D.fmt_length(4.0), "4.00")
        self.assertEqual(D.fmt_area(27.8449), "27.84 م²")

    def test_short_window_and_wall_share_no_ink_on_the_approved_plan(self):
        model = home()
        model["site"]["d"] = 24
        model["floors"]["g"]["rooms"][1]["windows"] = [
            {"id": "east", "edge": "E", "offset": 2.5, "width": 0.7, "sill": 0.8, "height": 1.5}]
        _, _, draft = drafting(model)
        paper = D.Paper(D.sheet_for(model))
        before = [op for c in draft["chains"] if c["side"] == "E" for op in D.dim_ops(c, paper)]
        after = [op for op in D.plan_ops(draft, paper)["dims"] if op["side"] == "E"]
        by_value = {op["text"]: box for op, box in zip(before, D._dim_text_boxes(before, paper))}
        self.assertTrue(D._overlaps(by_value["0.70"], by_value["5.10"]))
        # A flipped figure never moves or resizes the measured geometry.
        self.assertEqual([dict(d, flip=False) for d in after], [dict(d, flip=False) for d in before])
        for old, new in zip(before, after):
            was, now = D.expand_dim(old, paper), D.expand_dim(new, paper)
            self.assertEqual(was[:-1], now[:-1])
            self.assertEqual(now[-1]["size"], 2.5)
            self.assertEqual(now[-1]["at"][1], (new["a"] + new["b"]) / 2)
        boxes = D._dim_text_boxes(after, paper)
        for i, box in enumerate(boxes):
            self.assertFalse(any(D._overlaps(box, b, 0.4) for b in boxes[:i]))

    def test_tight_opening_chain_is_staggered_together_or_left_intact(self):
        paper = D.Paper({"scale": 200, "mm_per_m": 5, "extents_m": [0, 0, 20, 20], "origin_mm": [40, 40]})
        chain = dict(side="N", kind="openings", face=8, rank=0, points=[6, 9.9, 10.9, 12, 13.8, 14.6, 15.8, 16.4])
        original = D.dim_ops(chain, paper)
        dims = copy.deepcopy(original)
        D._separate_dim_figures(dims, paper, [])
        self.assertGreaterEqual(sum(a["flip"] != b["flip"] for a, b in zip(original, dims)), 2)
        boxes = D._dim_text_boxes(dims, paper)
        for i, box in enumerate(boxes):
            self.assertFalse(any(D._overlaps(box, b, 0.4) for b in boxes[:i]))
        again = copy.deepcopy(dims)
        D._separate_dim_figures(again, paper, [])
        self.assertEqual(again, dims)
        blocked = copy.deepcopy(original)
        D._separate_dim_figures(blocked, paper, [(0, 0, 200, 200)])
        self.assertEqual(blocked, original)

    def test_gross_area_is_measured_to_outer_faces(self):
        _, _, d = drafting(home())
        # Walled footprint 10.2 x 6.7. The porch only meets the corridor's south wall:
        # it is open to the air outside the walls, so neither the footprint nor the
        # rooms' net total counts it; it is given apart (final audit 2026-12-11, AE-1).
        self.assertAlmostEqual(d["gross_area_outer_faces_m2"], 10.2 * 6.7, places=2)
        porch = next(t for t in d["tags"] if t["role"] == "porch")
        self.assertAlmostEqual(d["net_area_open_air_m2"], porch["net_area_m2"], places=2)
        self.assertAlmostEqual(d["net_area_total_m2"], sum(t["net_area_m2"] for t in d["tags"] if t["role"] != "porch"),
                               places=2)
        self.assertLess(d["net_area_total_m2"], d["gross_area_outer_faces_m2"])

    def test_a_pool_its_deck_and_an_outdoor_seat_stay_out_of_the_totals(self):
        """Final audit 2026-12-11 (AE-1): the pool villa's sheet gave a net total of 367.18 m²
        over a 346.50 m² footprint: the pool, its deck and the shaded seat were counted."""
        model = home()
        rooms = model["floors"]["g"]["rooms"]
        del rooms[3]                                    # no porch: the house is 10.2 x 6.7
        rooms += [
            {"id": "seat", "name": "جلسة خارجية مظللة", "role": "terrace", "walls": "none",
             "rect": [0.1, 6.6, 3.0, 3.0], "doors": [], "windows": []},
            {"id": "deck", "name": "سطح المسبح", "role": "deck", "walls": "none",
             "rect": [3.1, 6.6, 7.0, 1.0], "doors": [], "windows": []},
            {"id": "pool", "name": "المسبح", "role": "pool", "walls": "none",
             "rect": [3.1, 7.6, 7.0, 2.0], "doors": [], "windows": []},
        ]
        rev, _, d = drafting(model)
        self.assertAlmostEqual(d["gross_area_outer_faces_m2"], 10.2 * 6.7, places=2)
        inside = sum(t["net_area_m2"] for t in d["tags"] if t["role"] not in ("terrace", "deck", "pool"))
        outside = sum(t["net_area_m2"] for t in d["tags"] if t["role"] in ("terrace", "deck", "pool"))
        self.assertAlmostEqual(d["net_area_total_m2"], inside, places=2)
        self.assertAlmostEqual(d["net_area_open_air_m2"], outside, places=2)
        self.assertLess(d["net_area_total_m2"], d["gross_area_outer_faces_m2"])
        sheet = D.sheet_for(rev.model)
        texts = [op["text"] for op in D.sheet_ops(d, sheet, D.Paper(sheet), model=rev.model, page_number=1,
                                                   page_count=1, title_en="Level 0", revision_id="r",
                                                   model_hash="m", provenance_hash="p", schedule=True)
                 if op["op"] == "text"]
        self.assertIn("مجموع المساحات الصافية الداخلية", texts)
        self.assertIn("مساحات مكشوفة (مسبح، سطح، جلسة خارجية)", texts)
        self.assertIn(D.fmt_area(d["net_area_open_air_m2"]), texts)
        self.assertNotIn("مجموع المساحات الصافية", texts, "the single total is replaced, not repeated")

    def test_recessed_porch_stays_in_the_footprint(self):
        model = home()
        rooms = model["floors"]["g"]["rooms"]
        # A store beside the porch: the porch now has walls on two sides (the corridor's
        # south wall and the store's west wall), so it lies in a notch of the outline.
        rooms[2]["doors"].append(door("hall_store", "S", 4.5))
        rooms.append({"id": "store", "name": "مخزن", "role": "storage", "rect": [3.1, 6.6, 3.0, 1.4],
                      "doors": [door("store_hall", "N", 1.5)], "windows": []})
        _, _, d = drafting(model)
        self.assertGreater(d["gross_area_outer_faces_m2"], 10.2 * 6.7 + 3.0)
        self.assertIn("net_area_open_air_m2", d)


class SheetTests(unittest.TestCase):
    def test_sheet_says_its_version_and_date(self):
        # Night audit 23 Dec: a printed sheet had no date and only a working id for its version.
        self.assertEqual(D.version_line(3, "2026-12-23T22:30:00+00:00"), "النسخة 3 · 24/12/2026",
                         "the day in Saudi time")
        self.assertEqual(D.version_line(2, "2026-12-23T08:00:00Z"), "النسخة 2 · 23/12/2026")
        self.assertEqual(D.version_line(1, "?"), "النسخة 1", "an unreadable date is left out")
        rev, p, draft = drafting(home())
        line = D.version_line(rev.number, rev.created_at)
        self.assertRegex(line, r"^النسخة \d+ · \d\d/\d\d/\d{4}$")
        import acs_plan_projection as PJ
        svg = PJ.to_svg(rev, 0)
        self.assertIn(line, svg)

    def test_compass_clears_dividers_without_an_explicit_north_note(self):
        rev, _, draft = drafting(home())
        sheet = D.sheet_for(rev.model)
        ops = D.sheet_ops(draft, sheet, D.Paper(sheet), model=rev.model, page_number=1, page_count=1,
                          revision_id="r", model_hash="m", provenance_hash="p", schedule=True)
        circle = next(op for op in ops if op["op"] == "circle" and op["layer"] == "A-ANNO-SYMB")
        cx, cy = circle["c"]
        rules = [op["a"][1] for op in ops if op["op"] == "line" and op["layer"] == "A-ANNO-TTLB"
                 and op["a"][0] < cx < op["b"][0] and op["a"][1] == op["b"][1]]
        self.assertGreater(min(abs(cy - y) for y in rules), circle["r"] + 0.5)
        self.assertNotIn(D.PLAN_NORTH_NOTE_AR, [op.get("text") for op in ops])

    def test_long_arabic_schedule_entry_keeps_its_number_words_and_both_areas(self):
        model = home()
        name = "مصلى الرجال — ٨٠ مصلّيًا — القبلة ٢٤٤° تقريبًا"
        model["floors"]["g"]["rooms"][0]["name"] = name
        revision, _, draft = drafting(model)
        sheet = D.sheet_for(revision.model)
        paper = D.Paper(sheet)
        ops = D.sheet_ops(draft, sheet, paper, model=revision.model, page_number=1, page_count=1,
                          revision_id="r", model_hash="m", provenance_hash="p", schedule=True)
        texts = [op for op in ops if op["op"] == "text"]
        names = [t for t in texts if t.get("role") == "schedule_name"]
        tags = D.schedule_tags(draft)
        self.assertEqual(" ".join(t["text"] for t in names), " ".join(t["label"] for t in tags))
        self.assertEqual(len(names), len(tags) + 1)
        first = tags[0]
        number = next(t for t in texts if t["text"] == first["number"])
        areas = [t for t in texts if t["at"][1] == number["at"][1] and t is not number]
        self.assertEqual([t["text"] for t in areas], [D.fmt_area(first[k]) for k in ("net_area_m2", "axis_area_m2")])
        for line in names[:2]:
            self.assertGreaterEqual(line["size"], 1.8)
            for other in [number, *areas]:
                self.assertFalse(D._overlaps(D._text_box(line, paper), D._text_box(other, paper), 0.4))

    def test_standard_paper_and_scale_choice(self):
        self.assertEqual({k: STD.choose_sheet(20, 25)[k] for k in ("paper", "scale")}, {"paper": "A2", "scale": 100})
        self.assertEqual({k: STD.choose_sheet(18, 15)[k] for k in ("paper", "scale")}, {"paper": "A3", "scale": 100})
        self.assertEqual({k: STD.choose_sheet(8, 6)[k] for k in ("paper", "scale")}, {"paper": "A3", "scale": 50})
        self.assertEqual({k: STD.choose_sheet(120, 80)[k] for k in ("paper", "scale")}, {"paper": "A1", "scale": 200})
        huge = STD.choose_sheet(5000, 3000)
        self.assertFalse(huge["standard_scale"])
        for paper, scale in STD.SHEET_CANDIDATES:
            self.assertIn(scale, STD.PREFERRED_SCALES)
            self.assertIn(paper, STD.PAPER_MM)

    def test_svg_is_a_true_scale_sheet_that_keeps_the_projection_contract(self):
        rev = draft_revision(home())
        p = project(rev, 0)
        out = render_svg(rev, 0)
        root = ET.fromstring(out["svg_text"])
        sheet = D.sheet_for(rev.model)
        pw, ph = sheet["paper_mm"]
        self.assertEqual(root.attrib["width"], "%gmm" % pw)
        self.assertEqual(root.attrib["viewBox"], "0 0 %g %g" % (pw, ph))
        self.assertEqual(root.attrib["data-acs-scale"], "1:%d" % sheet["scale"])
        self.assertEqual(root.attrib["data-acs-drafting-hash"], out["drafting"]["drafting_hash"])
        metadata = json.loads(root.find(SVG + "metadata").text)
        self.assertEqual(canonical(metadata), canonical({k: v for k, v in p.items() if k != "primitives"}))
        groups = root.findall(SVG + "g")
        self.assertEqual(len(groups), len(p["primitives"]), "only room groups are top-level groups")
        paper = D.Paper(sheet)
        for g, prim in zip(groups, p["primitives"]):
            self.assertEqual(g.attrib["data-source-id"], prim["source_id"])
            rect = g.find(SVG + "rect")
            x, z, w, dd = prim["rect_xz_m"]
            px, py = paper.to_paper((x, z))
            self.assertAlmostEqual(float(rect.get("x")), px, places=2)
            self.assertAlmostEqual(float(rect.get("y")), py, places=2)
            self.assertAlmostEqual(float(rect.get("width")), w * paper.k, places=2)
        classes = {e.get("class") for e in root.iter() if e.get("class")}
        for layer in ("A-WALL", "A-WALL-PATT", "A-DOOR", "A-DOOR-SWNG", "A-GLAZ", "A-ANNO-DIMS", "A-AREA-BNDY"):
            self.assertIn(layer, classes)
        text = out["svg_text"]
        self.assertIn("ليست للتنفيذ.", text, "the description a screen reader reads, in Arabic (round 5)")
        self.assertIn("1:%d" % sheet["scale"], text)
        self.assertIn("27.84 م²", text, "net room area in the tag")
        self.assertIn("6 × 5 م", text, "canonical axis size stays in the room description")
        self.assertEqual(out["drafting"]["counts"]["doors"], 4)

    def test_drawing_is_deterministic_and_does_not_mutate_the_model(self):
        rev = draft_revision(home())
        before = rev.model_json
        first = to_svg(rev, 0)
        self.assertEqual(first, to_svg(rev, 0))
        self.assertEqual(rev.model_json, before)

    def test_title_block_carries_scale_units_and_disclaimer(self):
        rev = draft_revision(home())
        text = to_svg(rev, 0)
        for needle in ("المقياس", "الأبعاد بالمتر", D.CONCEPT_STAMP_AR, "جدول المساحات", "A-101"):
            self.assertIn(needle, text)

    def test_round5_every_title_block_line_is_arabic(self):
        """Round 5: the sheet said «Level 0 floor plan · 1:100», «Level 0 floor plan», «A-101 · 1 / 1»,
        «Scale 1:100 at A3 · 1 unit = 1 m», «Dimensions in metres; areas in m2», «Revision …»,
        «Model … Provenance …», «Drafting …», «N» and «CONCEPT PLAN - NOT FOR CONSTRUCTION -
        COMPLIANCE NOT VERIFIED» beside the Arabic lines. Every line is Arabic now: a line with a
        Latin word (two letters or more) says it beside Arabic words; only the brand «ACS», the
        sheet code, the paper, the ratio, «m2» and the working hashes keep Latin letters."""
        import re
        rev = draft_revision(stair_home())
        model = rev.model
        latin_word, arabic = re.compile(r"[A-Za-z]{2,}"), re.compile(r"[\u0600-\u06FF]")
        for level in model["levels"]:
            p = project(rev, level["index"])
            d = D.level_drafting(model, level["index"], p["primitives"], p["source_map"])
            sheet = D.sheet_for(model)
            texts = [op["text"] for op in D.sheet_ops(d, sheet, D.Paper(sheet), model=model, page_number=1,
                                                      page_count=2, revision_id=rev.id, model_hash="m" * 64,
                                                      provenance_hash="p" * 64, schedule=True) if op["op"] == "text"]
            english = [t for t in texts if latin_word.search(t) and not arabic.search(t)
                       and t != (model["meta"].get("name") or "")]
            self.assertEqual(english, [], "a title-block line in English")
            self.assertIn("ACS Cube · استوديو البناء", texts)
            self.assertIn("ش", texts, "north is «ش»")
            self.assertNotIn("N", texts)
            self.assertIn("المقياس 1:%d" % sheet["scale"], texts, "the scale under the drawing")
            self.assertIn("لوحة 1 من 2 · A-101", texts)
            self.assertTrue(any(re.fullmatch(r"\d+ م", t) for t in texts), "the scale bar in metres, «م»")
        svg = to_svg(rev, 0)
        title = ET.fromstring(svg).find(SVG + "title").text
        self.assertEqual(title, "مخطط الدور الأرضي · النسخة %d · ACS Cube" % rev.number, "the tab title")
        for english in ("floor plan", "Scale ", "Dimensions in", "NOT FOR CONSTRUCTION", "Revision ", "Provenance",
                        "Drafting ", "Arrow: plan north", "ACS plan", "Concept floor plan", ">N<"):
            self.assertNotIn(english, svg)
        print("PASS round 5: every line of the sheet's title block is Arabic")

    def test_round5_square_metres_and_the_rooms_read_aloud_are_arabic(self):
        """Round 5: the sheets wrote square metres «m2» («S1 · 27.84 m2», «(m2)») where the
        designer's sheets write «م²», and a screen reader read each room as «S1 · axis
        rectangle 6 × 5 m (30.00 m2) · clear 5.80 × 4.80 m · net area 27.84 m2». Every area
        is «م²» now, in the labels, the schedule and its heading, and each room is read in
        Arabic; only its number «S1» keeps its letter."""
        import re
        rev = draft_revision(home())
        model = rev.model
        p = project(rev, 0)
        d = D.level_drafting(model, 0, p["primitives"], p["source_map"])
        sheet = D.sheet_for(model)
        paper = D.Paper(sheet)
        ops = D.plan_ops(d, paper)
        texts = [t["text"] for room in ops["rooms"] for t in room["texts"]] + [
            op["text"] for op in D.sheet_ops(d, sheet, paper, model=model, page_number=1, page_count=1,
                                             revision_id=rev.id, model_hash="m" * 64, provenance_hash="p" * 64,
                                             schedule=True) if op["op"] == "text"]
        self.assertFalse([t for t in texts if re.search(r"\bm2\b", t)], "no «m2» on the sheet")
        self.assertIn("S1 · \u200f27.84 م²", texts, "the room's label (a right-to-left mark before its figure)")
        self.assertIn("27.84 م²", texts, "its net area in the schedule")
        self.assertIn("30.00 م²", texts, "its centreline area in the schedule")
        self.assertIn("الأبعاد بالمتر، والمساحات بالمتر المربع (م²)", texts)
        self.assertIn("المساحة الصافية والمساحة المحورية (م²)", texts)
        living = next(room for room in ops["rooms"] if room["number"] == "S1")
        self.assertEqual(living["desc"], "S1 · مستطيل على محاور الجدران 6 × 5 م (30.00 م²) · المقاس الصافي 5.80 × 4.80 م"
                                         " · المساحة الصافية 27.84 م²")
        for room in ops["rooms"]:
            self.assertEqual(re.findall(r"[A-Za-z]+", room["desc"]), ["S"], room["desc"])
        root = ET.fromstring(to_svg(rev, 0))
        read = [g.find(SVG + "desc").text for g in root.iter(SVG + "g") if g.get("data-room-number")]
        self.assertIn(living["desc"], read, "the SVG reads the room in Arabic")

    def test_round5_a_room_area_stands_beside_its_figure(self):
        """Round 5 (coordinator, from the rendered sheet): set right to left, «S1 · 7.54 م²» was
        one left-to-right run «S1 · 7.54» with «م²» beside «S1»: the label showed «م² S1 · 7.54».
        A right-to-left mark before the figure («S1 · \u200f7.54 م²») ends the number's run, so
        the figure and its unit stand together and the label reads «S1 · 7.54 م²» right to left
        (Chromium's SVG and the PDF lay it out alike; checked by rendering both). The mark
        takes no width, and the DXF, which sets no direction, is written without it.
        This suite runs on the standard library alone (``python -S``), so the laid-out order
        itself is pinned with the shaping libraries in test_plan_drafting_exports.py."""
        self.assertEqual(D.room_area_label("S1", 7.5449), "S1 · \u200f7.54 م²")
        self.assertEqual(D.room_area_label("S1–S3", 110.56), "S1–S3 · \u200f110.56 م²")
        self.assertNotIn("\u200f", D.fmt_area(7.54), "an area alone needs no mark")
        self.assertEqual(D.text_width_mm(D.room_area_label("S1", 7.54), 2.5), D.text_width_mm("S1 · 7.54 م²", 2.5))
        self.assertEqual(D.plain_text(D.room_area_label("S1", 7.54)), "S1 · 7.54 م²")
        rev = draft_revision(home())
        p = project(rev, 0)
        d = D.level_drafting(rev.model, 0, p["primitives"], p["source_map"])
        areas = [t["text"] for room in D.plan_ops(d, D.Paper(D.sheet_for(rev.model)))["rooms"] for t in room["texts"]
                 if "م²" in t["text"]]
        self.assertTrue(areas)
        for text in areas:
            self.assertRegex(text, r"^(S[\d–S]+ · \u200f)?\d+\.\d\d م²$", "every area label in the drawing: " + repr(text))

        print("PASS round 5: square metres «م²» and every room read aloud in Arabic")


class StandardsTableTests(unittest.TestCase):
    def test_layer_names_follow_ncs_pattern_and_plot_widths_are_iso(self):
        import re
        for name, spec in STD.LAYERS.items():
            self.assertRegex(name, r"^[ACM]-[A-Z]{4}(-[A-Z]{4})?$")
            self.assertIn(spec["lw"], STD.ISO_LINE_WIDTHS_MM)
            self.assertIn(spec["lt"], STD.LINETYPE_MM)
            self.assertTrue(re.fullmatch(r"#[0-9a-f]{6}", spec["svg"]))
        for height in STD.TEXT_HEIGHT_MM.values():
            self.assertGreaterEqual(height, 1.8)

    def test_dimensional_rules_carry_their_basis(self):
        for table in (STD.DOOR_CLEAR_WIDTH_MIN_M, STD.DOOR_NOMINAL_LEAF_M, STD.WALL_THICKNESS_M,
                      STD.CORRIDOR_WIDTH_MIN_M, STD.HABITABLE_ROOM_MIN, STD.STAIR["general"], STD.STAIR["dwelling"]):
            for row in table.values():
                self.assertIn(row["basis"], ("CODE_REFERENCE", "PRACTICE"))
                self.assertIn(row["source"], STD.SOURCES)
        self.assertTrue(STD.door_clear_width_ok(0.82))
        self.assertFalse(STD.door_clear_width_ok(0.76))
        self.assertTrue(STD.corridor_ok(1.2, "within_dwelling"))
        self.assertFalse(STD.corridor_ok(0.85, "within_dwelling"))
        good = STD.stair_ok(0.17, 0.28, "general")
        self.assertTrue(good["riser_ok"] and good["tread_ok"] and good["comfort_ok"])
        self.assertFalse(STD.stair_ok(0.20, 0.24, "dwelling")["riser_ok"])
        self.assertEqual(STD.model_size_m(2.5, 100), 0.25)
        self.assertEqual(STD.scale_bar_length_m(100), (5.0, 5))


class RuntimePackagingTests(unittest.TestCase):
    PROBE = '''
import json, sys
from pathlib import Path
import acs_plan_drafting, acs_plan_projection
assert Path(acs_plan_drafting.__file__).resolve().parent == Path.cwd()
from acs_plan_review import PlanWorkspace
model = json.loads(sys.argv[1])
rev = PlanWorkspace().propose(model, brief="b 12", requirements=[{"id": "w", "metric": "site_width_m",
    "expected": 12.0, "source": "requested", "evidence": "12"}], expected_head=None, note="probe")
svg = acs_plan_projection.to_svg(rev, 0)
assert "A-WALL" in svg and "1:" in svg
print("DRAFTING RUNTIME PACKAGING PASS")
'''

    def test_image_copy_set_can_draw_a_plan_sheet(self):
        copied = []
        for line in (ROOT / "Dockerfile").read_text().splitlines():
            words = shlex.split(line, comments=True)
            if words and words[0] == "COPY":
                copied += [(Path(s), Path(words[-1])) for s in words[1:-1] if (ROOT / s).is_file()]
        names = {source.name for source, _ in copied}
        self.assertIn("acs_plan_drafting.py", names)
        self.assertIn("acs_drafting_standards.py", names)
        with tempfile.TemporaryDirectory(prefix="acs-image-copy-") as tmp:
            for source, destination in copied:
                dest = Path(tmp) / destination
                if not destination.suffix:
                    dest /= source.name
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / source, dest)
            run = subprocess.run([sys.executable, "-I", "-S", "-c",
                                  "import sys; sys.path.insert(0, %r)\n" % tmp + self.PROBE, json.dumps(home())],
                                 cwd=tmp, capture_output=True, text=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr[-2000:])
        self.assertIn("DRAFTING RUNTIME PACKAGING PASS", run.stdout)


class ApprovedReceiptTests(unittest.TestCase):
    def test_approved_svg_and_cad_receipts_describe_the_drafting(self):
        from tools import acs_plan_cad_export, acs_plan_svg_export
        ws = PlanLockWorkspace(verified)
        rev = ws.propose(home(), brief=BRIEF, requirements=program(), expected_head=None, note="approved")
        ws.approve(rev.id, expected_head=rev.id, actor_label="test-engineer", confirmed=True,
                   acknowledge_concept_only=True)
        with tempfile.TemporaryDirectory() as td:
            svg_receipt = acs_plan_svg_export.export_approved_svg(ws, rev.id, 0, Path(td) / "a.svg")
            cad_receipt = acs_plan_cad_export.export_approved_cad(ws, rev.id, 0, Path(td) / "b.svg")
            for receipt in (svg_receipt, cad_receipt):
                drafting_row = receipt["drafting"]
                self.assertEqual(drafting_row["schema"], D.SCHEMA)
                self.assertEqual(drafting_row["scope"], D.SCOPE)
                self.assertIn("door_swing_side", drafting_row["drafting_defaults"])
                self.assertIn("structural_grid", drafting_row["not_drawn"])
            self.assertEqual(svg_receipt["drafting"]["drafting_hash"], cad_receipt["drafting"]["drafting_hash"])
            self.assertTrue(acs_plan_svg_export.verify_svg_export(Path(td) / "a.svg")["ok"])
            self.assertTrue(acs_plan_cad_export.verify_cad_export(Path(td) / "b.svg")["ok"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
