#!/usr/bin/env python3
"""Bays and chamfers on a room's rect (acs_room_shape): the geometry against closed forms.

The owner asked for curved and angled rooms: semicircular, three-sided and
five-sided bays on exterior walls, and chamfered corners. A room keeps its
``rect`` on the wall centrelines; ``bays`` and ``chamfers`` change its outline.
This suite holds the module's numbers to formulas worked out by hand:

* the area each bay adds and each chamfer takes away, on centrelines and clear
  (between the finished inside faces, walls ``t`` thick);
* a stated clear size turned into centrelines (``bay_for_clear``,
  ``chamfer_for_clear``) and back;
* the outline: its loop, the arc's bulge, its area, its bounds and what is left
  of each edge;
* the overlap of two rooms' outlines;
* the findings in plain Arabic, one code per kind of mistake.

Offline, standard library only.
"""
from __future__ import annotations

import math
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import acs_room_shape as RS  # noqa: E402

T = 0.2


def room(**features):
    out = {"id": "majlis", "rect": [0.0, 0.0, 7.0, 5.5]}
    out.update(features)
    return out


def bay(kind, width, depth, edge="S", offset=3.5, **extra):
    out = {"id": "b", "edge": edge, "kind": kind, "offset": offset, "width": width, "depth": depth}
    out.update(extra)
    return out


def shoelace(points):
    s = 0.0
    for i, (x0, z0) in enumerate(points):
        x1, z1 = points[(i + 1) % len(points)]
        s += x0 * z1 - x1 * z0
    return s / 2.0


def segment(r, h):
    """A circle's segment of radius r and sagitta h."""
    return r * r * math.acos((r - h) / r) - (r - h) * math.sqrt(2 * r * h - h * h)


def inset_polygon_area(points, t):
    """Independent clear area of a polygon bay: each facet moved t / 2 into the bay,
    cut by the host's inside face (v = -t / 2), corners where neighbours meet."""
    lines = []
    for (u0, v0), (u1, v1) in zip(points, points[1:]):
        length = math.hypot(u1 - u0, v1 - v0)
        nu, nv = (v1 - v0) / length, -(u1 - u0) / length
        lines.append((nu, nv, nu * u0 + nv * v0 + t / 2))
    lines = [(0.0, 1.0, -t / 2)] + lines + [(0.0, 1.0, -t / 2)]
    corners = []
    for (a1, b1, c1), (a2, b2, c2) in zip(lines, lines[1:]):
        det = a1 * b2 - b1 * a2
        corners.append(((c1 * b2 - c2 * b1) / det, (a1 * c2 - a2 * c1) / det))
    return abs(shoelace(corners)), corners[-1][0] - corners[0][0]


class Areas(unittest.TestCase):
    """What each feature adds or takes away, against formulas worked out by hand."""

    def test_a_half_circle_adds_pi_r_squared_over_two(self):
        parts = RS.area_parts(room(bays=[bay("semicircle", 3.0, 1.5)]))
        self.assertAlmostEqual(parts["bays"][0]["area"], math.pi * 1.5 ** 2 / 2, places=9)
        self.assertAlmostEqual(parts["total"], 7.0 * 5.5 + math.pi * 1.5 ** 2 / 2, places=9)

    def test_a_shallow_arc_adds_its_segment(self):
        c, h = 1.5, 0.6
        radius = (c * c + h * h) / (2 * h)
        self.assertAlmostEqual(RS.area_parts(room(bays=[bay("semicircle", 2 * c, h)]))["bay_area"],
                               segment(radius, h), places=9)

    def test_a_three_sided_bay_is_a_trapezoid(self):
        for angle in (30.0, 45.0, 60.0, 90.0):
            extra = {} if angle == 45.0 else {"angle_deg": angle}
            front = 3.0 - 2 * 0.8 / math.tan(math.radians(angle))
            got = RS.area_parts(room(bays=[bay("polygon3", 3.0, 0.8, **extra)]))["bay_area"]
            self.assertAlmostEqual(got, (3.0 + front) / 2 * 0.8, places=9, msg=angle)

    def test_a_five_sided_bay_is_five_triangles_less_the_mouths(self):
        c, h = 1.5, 1.0
        geom = RS._bay_local(bay("polygon5", 2 * c, h))
        alpha, radius = geom["alpha"], geom["R"]
        # its middle chord lies at the stated depth, on an arc through the mouth's ends
        self.assertAlmostEqual(radius * math.sin(alpha), c, places=9)
        self.assertAlmostEqual(radius * (math.cos(alpha / 5) - math.cos(alpha)), h, places=9)
        lengths = [f["length"] for f in geom["facets"]]
        self.assertEqual(len(lengths), 5)
        for length in lengths:
            self.assertAlmostEqual(length, 2 * radius * math.sin(alpha / 5), places=9)
        expected = 5 * radius * radius / 2 * math.sin(2 * alpha / 5) - c * radius * math.cos(alpha)
        self.assertAlmostEqual(RS.area_parts(room(bays=[bay("polygon5", 2 * c, h)]))["bay_area"], expected, places=9)

    def test_a_chamfer_takes_half_its_leg_squared(self):
        parts = RS.area_parts(room(chamfers=[{"id": "c", "corner": "NW", "size": 1.2}]))
        self.assertAlmostEqual(parts["chamfer_area"], 0.72, places=12)
        self.assertAlmostEqual(parts["total"], 38.5 - 0.72, places=12)

    def test_the_parts_are_told_in_words(self):
        parts = RS.area_parts(room(bays=[bay("polygon3", 3.0, 0.8)], chamfers=[{"id": "c", "corner": "NE", "size": 1.0}]))
        self.assertEqual(RS.area_words(parts), "38.50 م² + بروز 1.76 م² − شطف 0.50 م² = 39.76 م²")
        self.assertEqual(RS.area_words(RS.area_parts(room(bays=[bay("polygon3", 3.0, 0.8)]))),
                         "38.50 م² + بروز 1.76 م² = 40.26 م²")

    def test_the_footprint_encloses_the_same_area(self):
        r = room(bays=[bay("polygon3", 3.0, 1.2, edge="S", offset=2.0, id="s"),
                       bay("polygon5", 2.6, 1.0, edge="E", offset=2.75, id="e"),
                       bay("semicircle", 2.8, 1.4, edge="N", offset=4.5, id="n")],
                 chamfers=[{"id": "nw", "corner": "NW", "size": 1.0}, {"id": "se", "corner": "SE", "size": 0.8}])
        self.assertEqual(RS.check_room(r, T), [])
        loop = RS.footprint(r)
        self.assertGreater(shoelace(loop), 0)                 # counterclockwise in (x, z)
        parts = RS.area_parts(r)
        arc_error = abs(shoelace(loop) - parts["total"])
        self.assertLess(arc_error, 0.05)                      # the arc drawn as chords, 1 cm at most
        self.assertGreater(arc_error, 0)


class ClearSizes(unittest.TestCase):
    """A stated size is clear, between the finished inside faces (owner, 2026-12-01)."""

    def test_a_three_sided_bay_loses_t_tan_half_angle(self):
        for angle in (45.0, 60.0, 90.0):
            extra = {} if angle == 45.0 else {"angle_deg": angle}
            shape = RS.shape_of(room(bays=[bay("polygon3", 3.0, 0.8, **extra)]), T)["bays"][0]
            self.assertAlmostEqual(shape["clear_width"], 3.0 - T * math.tan(math.radians(angle) / 2), places=9)
            self.assertAlmostEqual(shape["clear_depth"], 0.8, places=9)

    def test_a_three_sided_bay_clear_area(self):
        theta, a, width, h = math.radians(45.0), 0.0, 3.0, 0.8
        u_left = lambda v: a + T / 2 * math.sin(theta) + (v + T / 2 * math.cos(theta)) * math.cos(theta) / math.sin(theta)
        bottom = width - 2 * (u_left(-T / 2) - a)
        top = width - 2 * (u_left(h - T / 2) - a)
        got = RS.area_parts(room(bays=[bay("polygon3", width, h)]), T)["bay_area"]
        self.assertAlmostEqual(got, (bottom + top) / 2 * h, places=9)

    def test_an_arc_bay_clear_width_and_area(self):
        c, h = 1.5, 0.9
        radius = (c * c + h * h) / (2 * h)
        r = room(bays=[bay("semicircle", 2 * c, h)])
        shape = RS.shape_of(r, T)["bays"][0]
        self.assertAlmostEqual(shape["clear_width"], 2 * math.sqrt(c * c - h * T), places=9)
        self.assertAlmostEqual(shape["clear_depth"], h, places=9)
        self.assertAlmostEqual(RS.area_parts(r, T)["bay_area"], segment(radius - T / 2, h), places=9)

    def test_a_five_sided_bay_clear_area_by_moving_each_facet(self):
        geom = RS._bay_local(bay("polygon5", 3.2, 1.1))
        area, width = inset_polygon_area(geom["points"], T)
        shape = RS.shape_of(room(bays=[bay("polygon5", 3.2, 1.1)]), T)["bays"][0]
        self.assertAlmostEqual(shape["clear_width"], width, places=9)
        self.assertAlmostEqual(shape["clear_depth"], 1.1, places=9)
        self.assertAlmostEqual(RS.area_parts(room(bays=[bay("polygon5", 3.2, 1.1)]), T)["bay_area"], area, places=9)

    def test_no_wall_means_the_centreline_size(self):
        for kind, w, h in (("polygon3", 3.0, 0.8), ("polygon5", 3.0, 1.0), ("semicircle", 3.0, 1.0)):
            r = room(bays=[bay(kind, w, h)])
            self.assertAlmostEqual(RS.shape_of(r, 0.0)["bays"][0]["clear_width"], w, places=9)
            self.assertAlmostEqual(RS.area_parts(r, 0.0)["bay_area"], RS.area_parts(r)["bay_area"], places=12)

    def test_a_stated_clear_size_becomes_centrelines_and_back(self):
        for kind, cw, cd, angle in (("polygon3", 2.5, 0.8, None), ("polygon3", 2.5, 0.8, 60.0),
                                    ("semicircle", 2.6, 1.2, None), ("polygon5", 3.0, 1.0, None)):
            size = RS.bay_for_clear(kind, cw, cd, T, angle)
            extra = {"angle_deg": angle} if angle else {}
            shape = RS.shape_of(room(bays=[bay(kind, size["width"], size["depth"], **extra)]), T)["bays"][0]
            self.assertAlmostEqual(shape["clear_width"], cw, places=7, msg=kind)
            self.assertAlmostEqual(shape["clear_depth"], cd, places=9, msg=kind)
        self.assertAlmostEqual(RS.bay_for_clear("semicircle", 2.6, 1.2, T)["width"], 2 * math.sqrt(1.3 ** 2 + 1.2 * T))
        self.assertIsNone(RS.bay_for_clear("hexagon", 2.0, 1.0, T))
        self.assertIsNone(RS.bay_for_clear("polygon3", -1.0, 1.0, T))

    def test_a_chamfer_clear_leg(self):
        self.assertAlmostEqual(RS.chamfer_for_clear(1.5, 0.2), 1.5 + 0.2 * (1 - 1 / math.sqrt(2)), places=12)
        self.assertAlmostEqual(RS.chamfer_for_clear(1.5, 0.2) - 1.5, 0.0586, places=4)   # the plan's +0.059 m
        self.assertAlmostEqual(RS.chamfer_clear(RS.chamfer_for_clear(1.5, 0.2), 0.2), 1.5, places=12)
        parts = RS.area_parts(room(chamfers=[{"id": "c", "corner": "SW", "size": RS.chamfer_for_clear(1.5, T)}]), T)
        self.assertAlmostEqual(parts["chamfer_area"], 1.125, places=12)

    def test_the_shape_in_words(self):
        r = room(bays=[bay("polygon5", RS.bay_for_clear("polygon5", 3.0, 1.2, T)["width"], 1.2, edge="N")],
                 chamfers=[{"id": "c", "corner": "NW", "size": RS.chamfer_for_clear(1.5, T)}])
        r["bays"][0]["offset"] = 4.0
        self.assertEqual(RS.check_room(r, T), [])
        self.assertEqual(RS.shape_words(r, T),
                         "بروز خماسي الأضلاع 3.00 × 1.20 على الجدار الشمالي، شطف 1.50 في الزاوية الشمالية الغربية")
        self.assertEqual(RS.shape_words(room(), T), "")


class Outline(unittest.TestCase):
    def test_no_feature_is_the_rectangle(self):
        for value in (None, []):
            r = room(bays=value, chamfers=value)
            self.assertFalse(RS.has_shape(r))
            self.assertEqual(RS.bounds(r), [0.0, 0.0, 7.0, 5.5])
            self.assertEqual(RS.edge_spans(r, "N"), [(0.0, 7.0)])
            self.assertEqual(RS.check_room(r), [])
            self.assertEqual(sorted(map(tuple, RS.footprint(r))), [(0.0, 0.0), (0.0, 5.5), (7.0, 0.0), (7.0, 5.5)])
            self.assertAlmostEqual(shoelace(RS.footprint(r)), 38.5, places=12)
        self.assertFalse(RS.has_shape(room()))
        self.assertTrue(RS.has_shape(room(bays="x")))           # stated, malformed: the check says so

    def test_bounds_take_each_bay_box(self):
        r = room(bays=[bay("semicircle", 3.0, 1.5, edge="N"), bay("polygon3", 2.0, 0.6, edge="E", offset=2.0)])
        self.assertEqual([round(v, 9) for v in RS.bounds(r)], [0.0, -1.5, 7.6, 5.5])
        r = room(bays=[bay("polygon5", 2.0, 0.9, edge="W", offset=2.0), bay("polygon3", 3.0, 1.0, edge="S")])
        self.assertEqual([round(v, 9) for v in RS.bounds(r)], [-0.9, 0.0, 7.0, 6.5])

    def test_the_arc_is_one_segment_bulging_outward(self):
        r = room(bays=[bay("semicircle", 3.0, 1.0, edge="S")])
        arcs = [s for s in RS.boundary(r) if s["bulge"]]
        self.assertEqual(len(arcs), 1)
        self.assertAlmostEqual(arcs[0]["bulge"], 1.0 / 1.5, places=12)   # sagitta over half the chord
        self.assertEqual((arcs[0]["edge"], arcs[0]["id"], arcs[0]["kind"]), ("S", "b", "bay"))
        # the loop runs S from east to west, so the arc runs from x = 5 to x = 2
        self.assertEqual([round(v, 9) for v in arcs[0]["a"] + arcs[0]["b"]], [5.0, 5.5, 2.0, 5.5])

    def test_what_is_left_of_an_edge(self):
        r = room(bays=[bay("polygon3", 2.0, 0.6, edge="N", offset=4.0)],
                 chamfers=[{"id": "c", "corner": "NW", "size": 1.0}])
        self.assertEqual(RS.edge_spans(r, "N"), [(1.0, 3.0), (5.0, 7.0)])
        self.assertEqual(RS.feature_spans(r, "N"), [(0.0, 1.0), (3.0, 5.0)])
        self.assertEqual(RS.edge_spans(r, "W"), [(1.0, 5.5)])
        self.assertEqual(RS.legs(r, "W"), (1.0, 5.5, 5.5))

    def test_openings_on_features_have_a_point_and_a_normal(self):
        r = room(bays=[bay("polygon3", 3.0, 0.8, windows=[{"facet": 1, "offset": 0.7, "width": 1.0}])],
                 chamfers=[{"id": "c", "corner": "NE", "size": 1.0, "doors": [{"offset": 0.7, "width": 0.9}]}])
        bay_window, chamfer_door = RS.feature_openings(r)
        self.assertEqual([round(v, 9) for v in bay_window["point"]], [3.5, 6.3])   # the front, its middle
        self.assertEqual([round(v, 9) for v in bay_window["normal"]], [0.0, 1.0])
        self.assertAlmostEqual(chamfer_door["facet_length"], math.sqrt(2), places=12)
        self.assertEqual([round(v, 9) for v in chamfer_door["normal"]], [round(1 / math.sqrt(2), 9), round(-1 / math.sqrt(2), 9)])
        self.assertTrue(RS.has_feature_door(r))


class Overlap(unittest.TestCase):
    def test_a_bay_into_the_neighbour(self):
        a = room(bays=[bay("polygon3", 3.0, 0.8, edge="E", offset=2.75)])
        b = {"id": "hall", "rect": [7.0, 0.0, 4.0, 5.5]}
        area = RS.area_parts(a)["bay_area"]
        self.assertAlmostEqual(RS.overlap_area(a, b), area, places=9)
        self.assertAlmostEqual(RS.bay_overlap(a, b), area, places=9)
        self.assertAlmostEqual(RS.bay_overlap(b, a), area, places=9)

    def test_rooms_side_by_side_share_nothing(self):
        a = room(bays=[bay("polygon3", 3.0, 0.8, edge="N", offset=2.75)])
        b = {"id": "hall", "rect": [7.0, 0.0, 4.0, 5.5]}
        self.assertEqual(RS.bay_overlap(a, b), 0.0)
        self.assertAlmostEqual(RS.overlap_area(a, b), 0.0, places=12)

    def test_a_graze_narrower_than_the_tolerance_is_not_an_overlap(self):
        a = room(bays=[bay("polygon3", 3.0, 0.8, edge="E", offset=2.75)])
        b = {"id": "hall", "rect": [7.79, 0.0, 4.0, 5.5]}    # 1 cm of the bay's front reaches it
        self.assertGreater(RS.overlap_area(a, b), 0.0)
        self.assertEqual(RS.bay_overlap(a, b), 0.0)
        self.assertGreater(RS.bay_overlap(a, b, tol=0.0), 0.0)

    def test_a_chamfer_leaves_its_corner_to_a_neighbour(self):
        a = room(chamfers=[{"id": "c", "corner": "SE", "size": 2.0}])
        b = {"id": "x", "rect": [6.0, 4.5, 1.0, 1.0]}       # in the cut corner, touching the facet
        self.assertAlmostEqual(RS.overlap_area(a, b), 0.0, places=12)


class Findings(unittest.TestCase):
    """Each mistake has its code and a plain Arabic sentence naming the feature."""

    def codes(self, r, t=T):
        return [f["code"] for f in RS.check_room(r, t)]

    def test_each_kind_of_mistake(self):
        cases = [
            (room(bays={"edge": "N"}), "FEATURES_NOT_LIST"),
            (room(bays=[bay("polygon3", 1.0, 0.2, offset=1.0 + i) for i in range(5)]), "TOO_MANY_FEATURES"),
            (room(bays=[3]), "FEATURE_NOT_OBJECT"),
            (room(bays=[bay("polygon3", 1.0, 0.2, offset=1.5), bay("polygon3", 1.0, 0.2, offset=4.5)]), "FEATURE_ID_DUPLICATE"),
            (room(bays=[dict(bay("polygon3", 1.0, 0.2), id="")]), "FEATURE_ID_INVALID"),
            (room(bays=[bay("polygon3", 1.0, 0.2, edge="X")]), "BAY_EDGE_INVALID"),
            (room(bays=[bay("hexagon", 1.0, 0.2)]), "BAY_KIND_INVALID"),
            (room(bays=[bay("polygon3", -1.0, 0.2)]), "BAY_SIZE_INVALID"),
            (room(bays=[bay("semicircle", 2.0, 0.5, angle_deg=30)]), "BAY_ANGLE_NOT_POLYGON3"),
            (room(bays=[bay("polygon3", 2.0, 0.5, angle_deg=95)]), "BAY_ANGLE_INVALID"),
            (room(bays=[bay("polygon3", 2.0, 1.0)]), "BAY_FRONT_NOT_POSITIVE"),
            (room(bays=[bay("semicircle", 2.0, 1.2)]), "BAY_TOO_DEEP"),
            (room(bays=[bay("polygon5", 2.0, 0.96)]), "BAY_TOO_DEEP"),
            (room(bays=[bay("polygon3", 3.0, 0.5, offset=1.55)]), "BAY_OUTSIDE_EDGE"),
            (room(bays=[bay("polygon3", 2.0, 0.5, offset=2.0), dict(bay("polygon3", 2.0, 0.5, offset=4.1), id="b2")]),
             "BAYS_OVERLAP"),
            (room(chamfers=[{"id": "c", "corner": "XX", "size": 1.0}]), "CHAMFER_CORNER_INVALID"),
            (room(chamfers=[{"id": "c", "corner": "NW", "size": 1.0}, {"id": "d", "corner": "NW", "size": 1.0}]),
             "CHAMFER_CORNER_DUPLICATE"),
            (room(chamfers=[{"id": "c", "corner": "NW", "size": 0}]), "CHAMFER_SIZE_INVALID"),
            (room(chamfers=[{"id": "c", "corner": "NW", "size": 1.0, "residual": "garden"}]), "CHAMFER_RESIDUAL_INVALID"),
            (room(chamfers=[{"id": "c", "corner": "NW", "size": 1.0, "residual": "solid",
                             "doors": [{"offset": 0.7, "width": 0.9}]}]), "DOOR_ON_SOLID_CHAMFER"),
            (room(chamfers=[{"id": "c", "corner": "NW", "size": 0.05}]), "CHAMFER_TOO_SMALL"),
            (room(chamfers=[{"id": "c", "corner": "NW", "size": 4.0}, {"id": "d", "corner": "SW", "size": 2.0}]),
             "CHAMFER_TOO_LARGE"),
            (room(bays=[bay("polygon3", 3.0, 0.8, windows=[{"facet": 1}])]), "FEATURE_OPENING_INVALID"),
            (room(bays=[bay("polygon3", 3.0, 0.8, windows=[{"facet": 1, "offset": 1.3, "width": 1.0}])]),
             "FEATURE_OPENING_OUTSIDE_FACET"),
            (room(chamfers=[{"id": "c", "corner": "NW", "size": 1.0}],
                  windows=[{"edge": "N", "offset": 0.5, "width": 0.8}]), "OPENING_ON_CHAMFER_LEG"),
            (room(bays=[bay("polygon3", 3.0, 0.8)], windows=[{"edge": "S", "offset": 3.5, "width": 1.2}]),
             "OPENING_IN_BAY_MOUTH"),
        ]
        for r, code in cases:
            found = RS.check_room(r, T)
            self.assertIn(code, [f["code"] for f in found], (code, found))
            for f in found:
                self.assertRegex(f["message"], "[؀-ۿ]", code)
                self.assertNotIn("None", f["message"], code)

    def test_a_sound_room_has_none(self):
        r = room(bays=[bay("polygon3", 3.0, 0.8, windows=[{"facet": 1, "offset": 0.7, "width": 1.0}],
                           doors=[{"facet": 0, "offset": 0.55, "width": 0.8}])],
                 chamfers=[{"id": "c", "corner": "NE", "size": 1.0, "residual": "outside",
                            "doors": [{"offset": 0.7, "width": 0.9}]}],
                 windows=[{"edge": "S", "offset": 0.9, "width": 1.0}, {"edge": "N", "offset": 3.0, "width": 1.2}])
        self.assertEqual(RS.check_room(r, T), [])

    def test_the_mouth_keeps_a_wall_thickness_from_the_corner(self):
        ok = room(bays=[bay("polygon3", 3.0, 0.5, offset=1.5 + T)])
        self.assertEqual(self.codes(ok), [])
        self.assertEqual(self.codes(room(bays=[bay("polygon3", 3.0, 0.5, offset=1.5 + T - 0.01)])), ["BAY_OUTSIDE_EDGE"])
        # and from a chamfer's leg on the same edge
        near = room(bays=[bay("polygon3", 3.0, 0.5, edge="N", offset=1.0 + 1.5 + T)],
                    chamfers=[{"id": "c", "corner": "NW", "size": 1.0}])
        self.assertEqual(self.codes(near), [])
        near["bays"][0]["offset"] -= 0.02
        self.assertEqual(self.codes(near), ["BAY_OUTSIDE_EDGE"])

    def test_a_long_arc_is_refused_beyond_64_chords(self):
        big = {"id": "hall", "rect": [0.0, 0.0, 400.0, 10.0], "bays": [bay("semicircle", 300.0, 150.0, offset=200.0)]}
        self.assertEqual([f["code"] for f in RS.check_room(big, T)], ["BAY_ARC_TOO_LARGE"])

    def test_the_messages_name_the_feature_in_the_owners_words(self):
        found = RS.check_room(room(bays=[dict(bay("polygon3", 2.0, 1.0), id="بروز المجلس")]), T)
        self.assertEqual(len(found), 1)
        self.assertIn("«بروز المجلس»", found[0]["message"])
        unnamed = RS.check_room(room(chamfers=[{"corner": "NW", "size": 0}]), T)
        self.assertTrue(any("الشطف رقم 1" in f["message"] for f in unnamed), unnamed)
        self.assertFalse(any(re.search(r"\bpolygon|\bchamfer\b", f["message"]) and "polygon3" not in f["message"]
                             for f in unnamed))

    def test_numbers_are_written_as_the_sheets_write_them(self):
        self.assertEqual(RS.fmt(1.2), "1.20")
        self.assertEqual(RS.fmt(-0.0), "0.00")
        self.assertEqual([RS.fmt(v) for v in (0.125, 0.375, 0.625, 0.875)], ["0.12", "0.38", "0.62", "0.88"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
