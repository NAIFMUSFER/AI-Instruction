#!/usr/bin/env python3
"""Bays and chamfers in the approved 3D model (room shapes, stage 3).

The compiler (acs_compiler) builds a room's bays and chamfers from
acs_room_shape.wall_runs / plate_pieces / corner_infills, so the glTF the
approved viewer loads (and the OBJ and the phone's USDZ made from it) draws them
truly. This suite reads the glTF the compiler writes, as any reader would, and
checks on a two-storey plan with a curved bay (a window across its chords), a
three-sided bay (a door on its front), a solid chamfer and an open chamfer (a
window on it):

* each facet wall stands on its run, turned to its angle, ``wall_t`` thick, and
  goes on past its joints by the run's extension (a mitred corner);
* the host walls stop at a bay's mouth and at a chamfer's legs;
* an arc is its chords, within CHORD_ERROR_M and at most MAX_ARC_PIECES;
* the floor plate follows the outline: its area is the rooms' area_parts (bays
  added, an open chamfer taken, a solid one kept) within 0.5 %, open over an
  open chamfer's corner, and the solid corner is filled by its infill;
* a door or window on a facet is cut in that facet's wall and stands in it;
* the storey above lays its plate over the bays below it;
* a plan without features draws no part of these;
* the OBJ export carries the same facet walls, vertex for vertex.

The page's own 3D (viewer.js) is checked against the same geometry in
test_room_shape_3d_parity.mjs, and against this glTF, with the USDZ made from it, in
test_room_shape_3d_exports.mjs; the IFC in test_room_shape_ifc.py. The plan is
room_shape_fixture.py's.
Offline: no provider call, no network.
"""
from __future__ import annotations

import copy
import json
import math
import re
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(HERE)]

import acs_compiler as C  # noqa: E402
import acs_room_shape as RS  # noqa: E402
import acs_validate as V  # noqa: E402
from test_obj_export import read_accessor, read_obj  # noqa: E402
from tools.acs_plan_obj_export import gltf_to_obj  # noqa: E402
from room_shape_fixture import FH, H, T, plain, shaped_building  # noqa: E402,F401

EPS = 1e-4
FEATURE_TAG = re.compile(r"\|(b\d+f\d+p\d+|c\d+)(_seg\d+|[dw]\d+)$")


def compiled(model: dict) -> tuple[dict, list[dict]]:
    """The glTF the compiler writes and its parts: [{name, material, pos, tris}]."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "model.gltf"
        C.compile_building(copy.deepcopy(model), str(path))
        gltf = json.loads(path.read_text(encoding="utf-8"))
    parts = []
    for index in gltf["scenes"][gltf.get("scene", 0)]["nodes"]:
        node = gltf["nodes"][index]
        assert not any(k in node for k in ("matrix", "translation", "rotation", "scale", "children")), node
        if "mesh" not in node:
            continue
        for prim in gltf["meshes"][node["mesh"]]["primitives"]:
            pos = read_accessor(gltf, prim["attributes"]["POSITION"])
            idx = [i[0] for i in read_accessor(gltf, prim["indices"])]
            parts.append({"name": node["name"], "material": gltf["materials"][prim["material"]]["name"],
                          "pos": pos, "tris": [tuple(idx[k:k + 3]) for k in range(0, len(idx), 3)]})
    return gltf, parts


def room(model, rid):
    return next(r for f in model["floors"].values() for r in f["rooms"] if r["id"] == rid)


def tag(run) -> str:
    return "b%df%dp%d" % (run["feature"], run["facet"], run["piece"]) if run["kind"] == "bay" else "c%d" % run["feature"]


def local(run, x, z) -> tuple[float, float]:
    """(along, across) of a plan point in the run's frame, from its p0."""
    (x0, z0), (x1, z1) = run["p0"], run["p1"]
    dx, dz = (x1 - x0) / run["length"], (z1 - z0) / run["length"]
    return (x - x0) * dx + (z - z0) * dz, -(x - x0) * dz + (z - z0) * dx


def extent(run, parts) -> tuple[float, float, float, float, float, float]:
    """(along min, along max, across min, across max, y min, y max) of parts' vertices."""
    pts = [p for part in parts for p in part["pos"]]
    loc = [local(run, p[0], p[2]) for p in pts]
    return (min(a for a, _ in loc), max(a for a, _ in loc), min(c for _, c in loc), max(c for _, c in loc),
            min(p[1] for p in pts), max(p[1] for p in pts))


def top_triangles(part) -> list:
    """The part's triangles on its top face, in plan."""
    top = max(p[1] for p in part["pos"])
    out = []
    for a, b, c in part["tris"]:
        pa, pb, pc = part["pos"][a], part["pos"][b], part["pos"][c]
        if all(abs(p[1] - top) < 1e-6 for p in (pa, pb, pc)):
            out.append(((pa[0], pa[2]), (pb[0], pb[2]), (pc[0], pc[2])))
    return out


def tri_area(t) -> float:
    (ax, az), (bx, bz), (cx, cz) = t
    return abs((bx - ax) * (cz - az) - (cx - ax) * (bz - az)) / 2.0


def in_tri(p, t) -> bool:
    (ax, az), (bx, bz), (cx, cz) = t
    d1 = (p[0] - bx) * (az - bz) - (ax - bx) * (p[1] - bz)
    d2 = (p[0] - cx) * (bz - cz) - (bx - cx) * (p[1] - cz)
    d3 = (p[0] - ax) * (cz - az) - (cx - ax) * (p[1] - az)
    return not ((d1 < 0 or d2 < 0 or d3 < 0) and (d1 > 0 or d2 > 0 or d3 > 0))


class ShapedCompiler(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = shaped_building()
        cls.gltf, cls.parts = compiled(cls.model)
        cls.hall, cls.bed = room(cls.model, "hall"), room(cls.model, "bed")

    def named(self, prefix):
        return [p for p in self.parts if p["name"].startswith(prefix)]

    def test_the_plan_is_a_sound_one(self):
        # The outputs are measured on a plan the checks pass: nothing reported on its rooms.
        found = [i for i in V.review_building(copy.deepcopy(self.model))[0] if "/hall]" in i or "/bed]" in i]
        self.assertEqual(found, [])
        self.assertEqual(RS.check_room(self.hall, T), [])
        self.assertEqual(RS.check_room(self.bed, T), [])
        print("PASS: the shaped plan passes the checks")

    def test_facet_walls_stand_on_their_runs_at_their_angles(self):
        checked = 0
        for r in (self.hall, self.bed):
            for run in RS.wall_runs(r, T):
                if run["kind"] == "edge":
                    continue
                parts = self.named("WALL|F0|%s|%s_seg" % (r["id"], tag(run)))
                self.assertTrue(parts, (r["id"], tag(run)))
                a0, a1, c0, c1, y0, y1 = extent(run, parts)
                self.assertAlmostEqual(a0, -run["ext0"], delta=EPS, msg=tag(run))
                self.assertAlmostEqual(a1, run["length"] + run["ext1"], delta=EPS, msg=tag(run))
                self.assertAlmostEqual(c0, -T / 2, delta=EPS, msg=tag(run))
                self.assertAlmostEqual(c1, T / 2, delta=EPS, msg=tag(run))
                self.assertAlmostEqual(y0, 0.0, delta=EPS)
                self.assertAlmostEqual(y1, H, delta=EPS)
                checked += 1
        # The curved bay's chords, the three facets and the two chamfers.
        runs = [x for r in (self.hall, self.bed) for x in RS.wall_runs(r, T) if x["kind"] != "edge"]
        self.assertEqual(checked, len(runs))
        self.assertGreater(len(runs), 3 + 2 + 2)
        # A chamfer turns 45 degrees; the joint goes on past by t/2 * tan(22.5 degrees).
        chamfer = next(x for x in RS.wall_runs(self.bed, T) if x["kind"] == "chamfer")
        self.assertAlmostEqual(chamfer["ext0"], T / 2 * math.tan(math.radians(22.5)), places=9)
        self.assertAlmostEqual(chamfer["length"], 1.0 * math.sqrt(2), places=9)
        print("PASS: %d facet walls stand on their runs, turned and mitred" % checked)

    def test_host_walls_leave_the_bay_mouth_and_the_chamfer_legs_open(self):
        for r in (self.hall, self.bed):
            x, z, w, d = r["rect"]
            for run in RS.wall_runs(r, T):
                if run["kind"] != "edge":
                    continue
                parts = self.named("WALL|F0|%s|w%sp%d_seg" % (r["id"], run["edge"], run["piece"]))
                self.assertTrue(parts, (r["id"], run["edge"], run["piece"]))
                a0, a1, c0, c1, _, _ = extent(run, parts)
                self.assertGreaterEqual(a0, -run["ext0"] - EPS)
                self.assertLessEqual(a1, run["length"] + run["ext1"] + EPS)
                self.assertLessEqual(max(abs(c0), abs(c1)), T / 2 + EPS)
            # No host wall stands in a bay's mouth or across a chamfer's corner: each goes
            # on past its joint there by its own extension, no further.
            hosts = [run for run in RS.wall_runs(r, T) if run["kind"] == "edge"]
            for edge in RS.EDGES:
                for s0, s1 in RS.feature_spans(r, edge):
                    lo = s0 + max([h["ext1"] for h in hosts if h["edge"] == edge and abs(h["u1"] - s0) < 1e-9] + [0.0])
                    hi = s1 - max([h["ext0"] for h in hosts if h["edge"] == edge and abs(h["u0"] - s1) < 1e-9] + [0.0])
                    lo, hi = lo + EPS, hi - EPS
                    for part in self.named("WALL|F0|%s|w%s" % (r["id"], edge)):
                        for p in part["pos"]:
                            u = (p[0] - x) if edge in "NS" else (p[2] - z)
                            self.assertFalse(lo < u < hi, (r["id"], edge, part["name"], u))
        hall_n = [p for p in self.named("WALL|F0|hall|wN")]
        self.assertEqual(sorted({p["name"].split("|")[3].split("_")[0] for p in hall_n}), ["wNp0", "wNp1"])
        print("PASS: the host walls stop at the bay's mouth and the chamfers' legs")

    def test_an_arc_is_its_chords_within_the_chord_error(self):
        bay = self.hall["bays"][0]
        chords = [x for x in RS.wall_runs(self.hall, T) if x["kind"] == "bay"]
        self.assertTrue(2 <= len(chords) <= RS.MAX_ARC_PIECES)
        c, h = bay["width"] / 2.0, bay["depth"]
        radius = (c * c + h * h) / (2 * h)
        x, z = self.hall["rect"][:2]
        # North edge: along +x, outward -z; the arc's centre is (R - h) inside the mouth.
        centre = (x + bay["offset"], z + (radius - h))
        for run in chords:
            for px, pz in (run["p0"], run["p1"]):
                self.assertAlmostEqual(math.hypot(px - centre[0], pz - centre[1]), radius, places=6)
            sagitta = radius - math.sqrt(radius * radius - (run["length"] / 2) ** 2)
            self.assertLessEqual(sagitta, RS.CHORD_ERROR_M + 1e-9)
        ends = sorted([tuple(round(v, 6) for v in chords[0]["p0"]), tuple(round(v, 6) for v in chords[-1]["p1"])])
        self.assertEqual(ends, [(x + bay["offset"] - c, z), (x + bay["offset"] + c, z)])
        # The 3D chord walls are these chords (the walls test checks each one's place).
        names = {p["name"].split("|")[3].split("_")[0] for p in self.named("WALL|F0|hall|b0f0p")}
        self.assertEqual(len(names), len(chords))
        print("PASS: the curved bay is %d chords, each within %.0f mm of its arc" % (len(chords), RS.CHORD_ERROR_M * 1000))

    def test_the_floor_plate_follows_the_outline(self):
        slabs = [p for p in self.named("FLOOR|F0|slab|") if "plinth" not in p["name"]]
        tris = [t for part in slabs for t in top_triangles(part)]
        area = sum(tri_area(t) for t in tris)
        rooms = self.model["floors"]["g"]["rooms"]
        solid = sum(c["size"] ** 2 / 2.0 for r in rooms for c in r.get("chamfers", [])
                    if c["corner"] in RS.solid_corners(r, [o for o in rooms if o is not r]))
        expected = sum(RS.area_parts(r)["total"] for r in rooms) + solid
        self.assertLess(abs(area - expected) / expected, 0.005, (area, expected))
        # Open over the open chamfer's corner, closed over the solid one and over each bay.
        bx, bz, bw, bd = self.bed["rect"]
        hx, hz, hw, hd = self.hall["rect"]
        covered = lambda p: any(in_tri(p, t) for t in tris)  # noqa: E731
        self.assertFalse(covered((bx + bw - 0.15, bz + bd - 0.15)), "the open chamfer's corner")
        self.assertTrue(covered((hx + 0.15, hz + hd - 0.15)), "the solid chamfer's corner")
        self.assertTrue(covered((hx + 4.0, hz - 1.0)), "inside the curved bay")
        self.assertTrue(covered((bx + bw + 0.6, bz + 3.0)), "inside the three-sided bay")
        self.assertFalse(covered((hx + 1.0, hz - 0.5)), "beside the bay, outside the hall")
        print("PASS: the floor plate is %.3f m2 against %.3f m2 of the outlines" % (area, expected))

    def test_a_solid_corner_is_filled_to_its_outer_faces(self):
        infill = self.named("WALL|F0|hall|solid_SW")
        self.assertEqual(len(infill), 1)
        want = RS.corner_infills(self.hall, T, {"SW"})[0]["points"]
        got = {(round(p[0], 6), round(p[2], 6)) for p in infill[0]["pos"]}
        self.assertEqual(got, {(round(x, 6), round(z, 6)) for x, z in want})
        self.assertEqual({round(p[1], 6) for p in infill[0]["pos"]}, {0.0, H})
        self.assertFalse(self.named("WALL|F0|bed|solid_"), "an open chamfer has no infill")
        print("PASS: the solid corner is filled")

    def check_cut(self, r, run, key, part_name, y0, y1):
        cut = next(c for c in run["cuts"] if c["key"] == key)
        opening = self.named(part_name)
        self.assertEqual(len(opening), 1, part_name)
        a0, a1, c0, c1, oy0, oy1 = extent(run, opening)
        self.assertAlmostEqual(a0, cut["u0"], delta=EPS)
        self.assertAlmostEqual(a1, cut["u1"], delta=EPS)
        self.assertLessEqual(max(abs(c0), abs(c1)), T / 2)
        self.assertAlmostEqual(oy0, y0, delta=EPS)
        self.assertAlmostEqual(oy1, y1, delta=EPS)
        # The facet's wall is cut there: no piece of it stands across the opening.
        for seg in self.named("WALL|F0|%s|%s_seg" % (r["id"], tag(run))):
            s0, s1, _, _, sy0, sy1 = extent(run, [seg])
            across = s0 < cut["u1"] - EPS and s1 > cut["u0"] + EPS
            self.assertFalse(across and sy0 < y1 - EPS and sy1 > y0 + EPS, seg["name"])
        return a1 - a0

    def test_doors_and_windows_on_facets_are_cut_in_their_walls(self):
        width = 0.0
        runs = [x for x in RS.wall_runs(self.hall, T) if x["kind"] == "bay" and x["cuts"]]
        self.assertGreaterEqual(len(runs), 2, "the window crosses chords")
        for run in runs:
            span = self.check_cut(self.hall, run, "windows", "WINDOW|F0|hall|%sw0" % tag(run), 0.9, 2.3)
            width += span - (run["ext0"] if run["cuts"][0]["u0"] < 0 else 0) \
                - (run["ext1"] if run["cuts"][0]["u1"] > run["length"] else 0)
        # Laid on the chords, the window's 1.6 m along the arc is within the chords' shortening.
        self.assertLess(abs(width - 1.6) / 1.6, 0.01, width)
        front = next(x for x in RS.wall_runs(self.bed, T) if x["kind"] == "bay" and x["facet"] == 1)
        self.check_cut(self.bed, front, "doors", "DOOR|F0|bed|b0f1p0d0", 0.0, 2.1)
        chamfer = next(x for x in RS.wall_runs(self.bed, T) if x["kind"] == "chamfer")
        self.check_cut(self.bed, chamfer, "windows", "WINDOW|F0|bed|c0w0", 1.0, 2.2)
        self.assertEqual(self.named("DOOR|F0|bed|b0f1p0d0")[0]["material"][:4], "door")
        print("PASS: the arc window (%d chords), the bay door and the chamfer window are cut in their walls"
              % len(runs))

    def test_the_floor_above_closes_over_the_bays_below(self):
        caps = [p for p in self.named("FLOOR|F1|slab|shape_")]
        self.assertEqual(len(caps), 2)
        bays = [b["points"] for r in (self.hall, self.bed) for b in RS.plate_pieces(r, 0.0)["bays"]]
        self.assertEqual(len(bays), 2)
        for pts in bays:
            # One cap is this bay's polygon, every corner of it (to the glTF's float precision).
            near = lambda cap: all(any(math.hypot(p[0] - x, p[2] - z) < 1e-5 for p in cap["pos"])  # noqa: E731
                                   for x, z in pts)
            self.assertEqual(sum(1 for cap in caps if near(cap)), 1)
        for cap in caps:
            self.assertAlmostEqual(max(p[1] for p in cap["pos"]), FH, delta=EPS)
        print("PASS: the upper floor's plate closes over both bays below")

    def test_a_glass_room_frames_the_panes_of_its_facets(self):
        # A glass wall's panes (plans study G-24) on a bay's chords and a chamfer: each pane
        # in its frame, the frame's members along the pane's own run, as a straight wall's.
        model = copy.deepcopy(self.model)
        room(model, "hall")["walls"] = "glass"
        _, parts = compiled(model)
        hall = room(model, "hall")
        checked = 0
        for run in RS.wall_runs(hall, T):
            if run["kind"] == "edge":
                continue
            head = "WALL|F0|hall|%s_seg" % tag(run)
            panes = [p for p in parts if p["name"].startswith(head) and "_frame" not in p["name"]]
            frames = [p for p in parts if p["name"].startswith(head) and "_frame" in p["name"]]
            self.assertTrue(panes and frames, tag(run))
            self.assertEqual({p["material"] for p in panes}, {"window"}, tag(run))
            a0, a1, c0, c1, _, _ = extent(run, frames)
            self.assertGreaterEqual(a0, -run["ext0"] - EPS, tag(run))
            self.assertLessEqual(a1, run["length"] + run["ext1"] + EPS, tag(run))
            self.assertAlmostEqual(c0, -T / 2 - 0.01, delta=EPS, msg=tag(run))
            self.assertAlmostEqual(c1, T / 2 + 0.01, delta=EPS, msg=tag(run))
            checked += 1
        self.assertGreater(checked, 10)
        print("PASS: a glass room frames the panes of its %d facet walls along their runs" % checked)

    def test_a_plan_without_features_draws_none_of_this(self):
        _, parts = compiled(plain(self.model))
        names = [p["name"] for p in parts]
        self.assertFalse([n for n in names if "shape_" in n or "|solid_" in n or FEATURE_TAG.search(n)])
        self.assertTrue([p for p in self.parts if FEATURE_TAG.search(p["name"])])
        print("PASS: a plan without features has no facet, infill or shaped plate")

    def test_the_obj_carries_the_facet_walls(self):
        text, _, _ = gltf_to_obj(self.gltf)
        objects, vertices, _, _ = read_obj(text)
        by_name = {o["name"]: o for o in objects}
        checked = 0
        for part in self.parts:
            if not (FEATURE_TAG.search(part["name"]) or "|solid_" in part["name"] or "shape_" in part["name"]):
                continue
            obj = by_name[part["name"]]
            got = vertices[obj["v0"]:obj["v0"] + obj["vertices"]]
            self.assertEqual(obj["triangles"], len(part["tris"]))
            self.assertEqual(len(got), len(part["pos"]))
            for a, b in zip(got, part["pos"]):
                # The OBJ writes the glTF's positions to 0.1 mm (tools/acs_plan_obj_export).
                self.assertTrue(all(abs(u - v) <= 5.01e-5 for u, v in zip(a, b)), (part["name"], a, b))
            checked += 1
        self.assertGreater(checked, 20)
        print("PASS: the OBJ carries %d facet, infill and plate parts vertex for vertex" % checked)


if __name__ == "__main__":
    unittest.main(verbosity=1)
