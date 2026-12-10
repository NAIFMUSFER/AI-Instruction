#!/usr/bin/env python3
"""Bays and chamfers in every 2D drawing (acs_room_shape, PR2).

A room's bays and chamfers are drawn from one geometry (acs_room_shape) in each
2D output, an arc as an arc. Checks, on the villa with a five-sided bay and an
open chamfer on its majlis (a door on the chamfer) and a segment bay on its
kitchen (a window on the arc):

* the projection gives a shaped room its outline as CAD (x, y, bulge);
* the SVG sheet draws the bay's walls with SVG arcs (inner and outer faces at
  the centreline radius ± half the wall) and the room's outline as its hit area,
  and writes each feature's clear sizes and the area's parts;
* the DXF sheet reads back with ezdxf: wall polylines with bulges whose radii and
  sides are right, a hatch with bulges, the outline on A-AREA, the chamfer door's
  swing as an ARC of the door's width, the feature labels;
* the approved PDF writes the areas with their parts, and its arcs are true arcs;
* the member plan's opening lines, the designer kit's sheet and DXF, the access
  rules (a feature's door or window facing outside), the plot rules (a bay keeps
  the setbacks, the coverage counts it) and the shared solid-corner rule;
* a plan without bays or chamfers takes none of these paths.

Offline: no provider call, no network.
"""
from __future__ import annotations

import copy
import io
import math
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "remediation"))

import ezdxf  # noqa: E402
import pypdf  # noqa: E402

import acs_plan_projection as PP  # noqa: E402
import acs_plot_rules as PR  # noqa: E402
import acs_residential_access as A  # noqa: E402
import acs_room_shape as RS  # noqa: E402
import acs_workspace_service as WS  # noqa: E402
import test_shape_byte_identity as BI  # noqa: E402
from acs_plan_bridge import existing_geometry_verifier  # noqa: E402
from acs_plan_lock_binding import PlanLockWorkspace  # noqa: E402
from test_room_shape_consumers import PLOT  # noqa: E402
from test_room_shape_validate import room, sound_majlis, villa  # noqa: E402
from tools.acs_plan_pdf_export import MM, _PdfSheet, export_approved_pdf  # noqa: E402

KITCHEN, MAJLIS = "level_0_kitchen_1", "level_0_majlis_1"
T = 0.2                       # the villa's walls
KITCHEN_R = 1.3               # the kitchen bay's arc on its centreline (chord 2.4, sagitta 0.8)
HINGE = (2.888984, 24.947563)  # the chamfer door's hinge (drafting default side)


def shaped_villa():
    """The villa with the majlis's bay and chamfer (test_room_shape_validate), a door
    on the chamfer, and a segment bay with a window on the kitchen's north wall."""
    model = sound_majlis(villa())
    kitchen = room(model, KITCHEN)
    kitchen["windows"] = [w for w in kitchen["windows"] if w["edge"] != "N"]
    kitchen["bays"] = [{"id": "kitchen_bay", "edge": "N", "kind": "semicircle", "offset": 2.875, "width": 2.4,
                        "depth": 0.8, "windows": [{"id": "kitchen_bay_w", "facet": 0, "offset": 1.529,
                                                   "width": 1.0, "height": 1.4, "sill": 0.9}]}]
    room(model, MAJLIS)["chamfers"][0]["doors"] = [{"id": "majlis_ch_d", "offset": 0.707, "width": 0.9,
                                                     "height": 2.1}]
    return model


def propose(model):
    ws = PlanLockWorkspace(verifier=existing_geometry_verifier)
    rev = ws.propose(copy.deepcopy(model), brief="فيلا", requirements=[], expected_head=None, note="pr2")
    return ws, rev


def arc_radius(p, q, bulge):
    return math.dist(p[:2], q[:2]) / (2.0 * math.sin(2.0 * math.atan(abs(bulge))))


def arc_middle(p, q, bulge):
    """The arc's middle point: the chord's middle moved by the sagitta, to the right
    of p -> q for a positive bulge (counter-clockwise in a y-up frame)."""
    (x1, y1), (x2, y2) = p[:2], q[:2]
    return ((x1 + x2) / 2 + (y2 - y1) * bulge / 2, (y1 + y2) / 2 - (x2 - x1) * bulge / 2)


def arc_centre(p, q, bulge):
    """The arc's centre: left of p -> q for a positive bulge (y-up frame)."""
    (x1, y1), (x2, y2) = p[:2], q[:2]
    chord = math.dist(p[:2], q[:2])
    h = chord / 2.0 / math.tan(2.0 * math.atan(bulge))
    return ((x1 + x2) / 2 - (y2 - y1) / chord * h, (y1 + y2) / 2 + (x2 - x1) / chord * h)


def arcs(loop, closed=True):
    """(start, end, bulge) of each arc piece of a loop of (x, y, bulge)."""
    n = len(loop)
    return [(loop[i], loop[(i + 1) % n], loop[i][2]) for i in range(n if closed else n - 1) if abs(loop[i][2]) > 1e-9]


def svg_radii(d):
    return [float(m.group(1)) for m in re.finditer(r"A([-\d.]+) [-\d.]+ 0 [01] [01] ", d)]


class ShapedDrawings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = shaped_villa()
        with BI.deterministic():
            cls.ws, cls.rev = propose(cls.model)
            cls.p = PP.project(cls.rev, 0)
            cls.svg = PP.render_svg(cls.rev, 0)["svg_text"]
            cls.dxf = PP.to_dxf(cls.rev, 0)["dxf_text"]
        rooms = {r["id"]: r for r in cls.rev.model["floors"]["level_0"]["rooms"]}
        cls.sid = {pr["source"]["room_id"]: pr["source_id"] for pr in cls.p["primitives"]
                   if pr["source"]["room_id"] in rooms}
        cls.kitchen, cls.majlis = rooms[KITCHEN], rooms[MAJLIS]

    # ── projection ──────────────────────────────────────────────────────────
    def test_projection_gives_a_shaped_room_its_outline_as_cad(self):
        by_room = {pr["source"]["room_id"]: pr for pr in self.p["primitives"]}
        kitchen = by_room[KITCHEN]["cad_path_xyb_m"]
        self.assertEqual(kitchen, [[x, -z, -b] for x, z, b in RS.outline_loop(self.kitchen)])
        (start, end, bulge), = arcs(kitchen)
        self.assertLess(bulge, 0, "y = -z turns the arc the other way")
        self.assertAlmostEqual(arc_radius(start, end, bulge), KITCHEN_R, places=5)
        self.assertAlmostEqual(arc_middle(start, end, bulge)[1], -1.2, places=5, msg="it stands out to the north")
        self.assertEqual(len(by_room[MAJLIS]["cad_path_xyb_m"]), 11, "five-sided bay and chamfer: straight pieces")
        self.assertFalse(arcs(by_room[MAJLIS]["cad_path_xyb_m"]))
        plain = [pr for rid, pr in by_room.items() if rid not in (KITCHEN, MAJLIS)]
        self.assertTrue(plain)
        self.assertFalse([pr["source"]["room_id"] for pr in plain if "cad_path_xyb_m" in pr])

    def test_dimension_chains_mark_bay_mouths_chamfer_legs_and_the_projection(self):
        draft = PP._drafting(self.rev, 0, self.p)[3]
        chain = {(c["side"], c["kind"]): c["points"] for c in draft["chains"]}
        # West: the plan runs from the kitchen bay's outer face (z 1.1) to the majlis bay's
        # (26.3); the wall's outer face beside each bay (1.9, 25.3) ends the walls, so the
        # bays stand out 0.80 and 1.00 and no half-wall piece is left.
        self.assertEqual(chain[("W", "overall")], [1.1, 26.3])
        self.assertEqual(chain[("W", "walls")][:2], [1.1, 1.9])
        self.assertEqual(chain[("W", "walls")][-3:], [24.2, 25.3, 26.3], "the chamfer's leg, the face, the bay")
        self.assertEqual(chain[("W", "openings")][:3], [1.1, 1.9, 3.55])
        for key, points in chain.items():
            self.assertGreater(min(b - a for a, b in zip(points, points[1:])), 0.75 * T, key)
        self.assertTrue({3.675, 6.075} <= set(chain[("N", "walls")]), "the kitchen bay's mouth")
        self.assertTrue({3.0, 4.3, 7.3} <= set(chain[("S", "walls")]), "the chamfer's leg and the majlis bay's mouth")

    # ── SVG ─────────────────────────────────────────────────────────────────
    def test_svg_draws_the_bay_walls_and_the_room_outline_with_arcs(self):
        root = ET.fromstring(self.svg)
        ns = "{http://www.w3.org/2000/svg}"
        k = 1000.0 / int(root.get("data-acs-scale").split(":")[1])          # paper mm per metre
        walls = [e.get("d") for e in root.iter(ns + "path") if e.get("class") == "A-WALL"]
        radii = [r for d in walls for r in svg_radii(d)]
        for face in (KITCHEN_R - T / 2, KITCHEN_R + T / 2):
            self.assertTrue(any(abs(r - face * k) < 0.002 for r in radii), (face, radii))
        fills = [e.get("d") for e in root.iter(ns + "path") if e.get("class") == "A-WALL-PATT"]
        self.assertTrue(any(svg_radii(d) for d in fills), "the bay's wall is filled with its arcs")

        def hit(room_id):
            g = next(g for g in root.iter(ns + "g") if g.get("data-source-id") == self.sid[room_id])
            return next(e for e in g if e.get("class") == "room-hit")
        kitchen = hit(KITCHEN)
        self.assertEqual(kitchen.tag, ns + "path")
        self.assertEqual([round(r / k, 4) for r in svg_radii(kitchen.get("d"))], [KITCHEN_R])
        self.assertEqual(hit(MAJLIS).tag, ns + "path")
        self.assertEqual(hit("level_0_bedroom_1").tag, ns + "rect", "a rectangle keeps its rect")

        texts = [e.text for e in root.iter(ns + "text")]
        for words in ("وتر 2.26 × عمق 0.80", "نق داخلي 1.20", "بروز 2.89 × 1.00", "شطف 0.94",
                      "39.22 م² + بروز 2.08 م² − شطف 0.44 م² = 40.86 م²",
                      "29.42 م² + بروز 1.32 م² = 30.74 م²"):
            self.assertIn(words, texts)

    # ── DXF ─────────────────────────────────────────────────────────────────
    def test_dxf_reads_back_with_bulges_radii_and_the_door_swing(self):
        doc = ezdxf.read(io.StringIO(self.dxf))
        msp = doc.modelspace()
        area = {e.get_xdata("ACS_PLAN")[0][1]: e for e in msp.query("LWPOLYLINE") if e.dxf.layer == "A-AREA"}
        kitchen = [tuple(v) for v in area[self.sid[KITCHEN]].get_points("xyb")]
        dx = kitchen[0][0] - RS.outline_loop(self.kitchen)[0][0]          # the sheet's offset along x
        (start, end, bulge), = arcs(kitchen)
        self.assertAlmostEqual(bulge, -RS.outline_loop(self.kitchen)[1][2], places=5)
        self.assertAlmostEqual(arc_radius(start, end, bulge), KITCHEN_R, places=4)
        self.assertAlmostEqual(arc_middle(start, end, bulge)[1], -1.2, places=4)
        self.assertTrue(area[self.sid[MAJLIS]].closed)
        self.assertEqual(len(area[self.sid[MAJLIS]]), 11)

        # The bay's wall band, cut at its window: arcs on its inner and outer faces about
        # the bay's centre, inside the room (z 2.5: the north wall at z 2.0 plus R - 0.8).
        bands = [[tuple(v) for v in e.get_points("xyb")] for e in msp.query("LWPOLYLINE") if e.dxf.layer == "A-WALL"]
        pieces = [(a, b, bul) for loop in bands for a, b, bul in arcs(loop)]
        self.assertEqual(sorted({round(arc_radius(*piece), 3) for piece in pieces}),
                         [round(KITCHEN_R - T / 2, 3), round(KITCHEN_R + T / 2, 3)])
        for piece in pieces:
            cx, cy = arc_centre(*piece)
            self.assertAlmostEqual(cx - dx, 4.875, places=4)
            self.assertAlmostEqual(cy, -2.5, places=4)
            self.assertGreater(arc_middle(*piece)[1], -2.0, "it stands out to the north (CAD y = -z)")

        hatches = [h for h in msp.query("HATCH") if h.dxf.layer == "A-WALL-PATT"]
        bulged = [path for h in hatches for path in h.paths
                  if hasattr(path, "vertices") and any(abs(v[2]) > 1e-9 for v in path.vertices)]
        self.assertTrue(bulged, "the bay's wall is hatched with its arcs")

        swings = [a for a in msp.query("ARC") if a.dxf.layer == "A-DOOR-SWNG"
                  and math.dist((a.dxf.center.x - dx, a.dxf.center.y), (HINGE[0], -HINGE[1])) < 1e-3]
        self.assertEqual(len(swings), 1, "the chamfer door swings from its hinge")
        self.assertAlmostEqual(swings[0].dxf.radius, 0.9, places=4)

        words = [e.dxf.text for e in msp.query("TEXT")]
        for label in ("وتر 2.26 × عمق 0.80", "نق داخلي 1.20", "بروز 2.89 × 1.00", "شطف 0.94"):
            self.assertIn(label, words)

    # ── PDF ─────────────────────────────────────────────────────────────────
    def test_pdf_writes_the_area_parts_of_a_shaped_room(self):
        with BI.deterministic(), tempfile.TemporaryDirectory() as tmp:
            BI._force_approve(self.ws, self.rev.id)
            out = Path(tmp) / "plan.pdf"
            export_approved_pdf(self.ws, self.rev.id, out)
            text = pypdf.PdfReader(str(out)).pages[0].extract_text()
        for number in ("30.74", "29.42", "1.32", "40.86", "39.22", "2.08", "0.44", "2.26", "0.94", "1.20"):
            self.assertIn(number, text)
        self.assertGreaterEqual(text.count("40.86"), 2, "on the tag and as the sum of its parts")

    def test_pdf_draws_a_bulge_as_its_arc(self):
        sheet = _PdfSheet(100.0, None)
        drawn = sheet._bulged([(0.0, 50.0, 1.0), (20.0, 50.0, 0.0)], closed=False)
        numbers = [float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", drawn)]
        points = [(numbers[i] / MM, 100.0 - numbers[i + 1] / MM) for i in range(0, len(numbers) - 1, 2)]
        ends = [points[0]] + points[3::3]                     # every curve's end point
        self.assertGreaterEqual(drawn.count(" c"), 2)
        for x, y in ends:
            self.assertAlmostEqual(math.hypot(x - 10.0, y - 50.0), 10.0, places=3)
        self.assertTrue(any(abs(x - 10.0) < 1e-3 and abs(y - 40.0) < 1e-3 for x, y in ends),
                        "a positive bulge turns as an SVG arc with sweep 1 does")

    # ── the member plan ──────────────────────────────────────────────────────
    def test_member_plan_draws_feature_openings_as_lines(self):
        rows = [o for o in WS.plan_openings(self.model) if o["room_id"] in (KITCHEN, MAJLIS)]
        feature = {(f["kind"], round(f["width"], 3)): f for r in (self.kitchen, self.majlis)
                   for f in RS.feature_openings(r)}
        for kind, width, rid in (("windows", 1.0, KITCHEN), ("doors", 0.9, MAJLIS), ("windows", 0.5, MAJLIS)):
            x1, z1, x2, z2 = next(o["line"] for o in rows if o["room_id"] == rid and o["kind"] == kind
                                  and abs(math.dist((o["line"][0], o["line"][1]), (o["line"][2], o["line"][3])) - width) < 1e-6)
            self.assertAlmostEqual((x1 + x2) / 2, feature[(kind, width)]["point"][0], places=6)
            self.assertAlmostEqual((z1 + z2) / 2, feature[(kind, width)]["point"][1], places=6)

    # ── the designer kit ─────────────────────────────────────────────────────
    def test_designer_kit_draws_and_measures_the_features(self):
        try:
            import acs_designer_draw as K
        except ImportError as missing:          # the kit draws with matplotlib
            self.skipTest(str(missing))
        design = K.Design(copy.deepcopy(self.model))
        floor = design.floor(design.levels[0])
        self.assertEqual(sorted(f["item"]["id"] for f in floor.features), ["kitchen_bay", "majlis_bay", "majlis_ch"])
        kitchen = next(r for r in floor.rooms if r["id"] == KITCHEN)
        self.assertAlmostEqual(K.net_area(floor, kitchen), 30.735, places=3)
        sheet = K.plan_sheet(design, design.levels[0], K.section_cuts(design, ()), "A-101")
        self.assertTrue(any("البروز أو الشطف" in note for note in sheet.notes))
        with tempfile.TemporaryDirectory() as tmp:
            K.write_dxf(design, str(Path(tmp) / "kit.dxf"))
            block = ezdxf.readfile(str(Path(tmp) / "kit.dxf")).blocks.get("FLOOR_L0")
        radii = sorted({round(arc_radius(a, b, bul), 3) for e in block if e.dxftype() == "LWPOLYLINE"
                        for a, b, bul in arcs([tuple(v) for v in e.get_points("xyb")], e.closed)})
        self.assertIn(round(KITCHEN_R - T / 2, 3), radii)
        self.assertIn(round(KITCHEN_R + T / 2, 3), radii)
        words = [e.dxf.text for e in block if e.dxftype() == "TEXT"]
        for label in ("وتر 2.26 × عمق 0.80", "نق داخلي 1.20", "بروز 2.89 × 1.00", "شطف 0.94"):
            self.assertIn(label, words)


class ShapedRules(unittest.TestCase):
    """The rules that read where a room's walls stand take its bays and chamfers."""

    def setUp(self):
        self.model = shaped_villa()
        self.rooms = self.model["floors"]["level_0"]["rooms"]
        self.kitchen, self.majlis = room(self.model, KITCHEN), room(self.model, MAJLIS)

    def test_a_feature_door_or_window_facing_outside(self):
        self.assertEqual([f["feature"] for f in A.feature_outside(self.kitchen, self.rooms, "windows")], ["kitchen_bay"])
        self.assertEqual([f["feature"] for f in A.feature_outside(self.majlis, self.rooms, "doors")], ["majlis_ch"])
        self.assertTrue(A.opens_outside(self.majlis, self.rooms))
        # An indoor room just beyond the bay's window: the window looks into it.
        beyond = {"id": "level_0_store_x", "role": "storage", "rect": [3.0, -1.0, 4.0, 2.05]}
        self.assertEqual(A.feature_outside(self.kitchen, self.rooms + [beyond], "windows"), [])
        self.assertEqual(len(A.feature_outside(self.kitchen, self.rooms + [dict(beyond, role="courtyard")], "windows")), 1,
                         "open air beyond it is outside")
        # A chamfer whose corner is solid has nothing beyond its door.
        self.majlis["chamfers"][0]["residual"] = "solid"
        self.assertEqual(A.feature_outside(self.majlis, self.rooms, "doors"), [])
        bare = copy.deepcopy(self.majlis)
        bare.pop("bays"), bare.pop("chamfers")
        self.assertEqual(A.feature_outside(bare, self.rooms, "doors"), [])

    def test_solid_corners_and_the_footprint(self):
        others = [r for r in self.rooms if r is not self.majlis]
        rect_area = 7.6 * 5.5
        bay = RS.area_parts(self.majlis)["bay_area"]
        self.assertEqual(RS.solid_corners(self.majlis, others), set(), "residual outside")
        self.assertAlmostEqual(RS.footprint_area(self.majlis, others), rect_area + bay - 0.5, places=9)
        self.majlis["chamfers"][0]["residual"] = "solid"
        self.assertEqual(RS.solid_corners(self.majlis, others), {"SW"})
        self.assertAlmostEqual(RS.footprint_area(self.majlis, others), rect_area + bay, places=9)
        del self.majlis["chamfers"][0]["residual"]
        x, z, w, d = self.majlis["rect"]
        self.assertEqual(RS.solid_corners(self.majlis, [[x - 2.0, z + d - 0.5, 2.0, 0.5]]), {"SW"},
                         "unstated: a room against its west leg keeps the corner")
        self.assertEqual(RS.solid_corners(self.majlis, [[x - 2.0, z, 2.0, 0.5]]), set(), "one off its legs does not")
        self.assertEqual(RS.solid_corners(room(self.model, "level_0_bedroom_1"), others), set(), "a rectangle has none")

    def rules(self, faces, coverage=0.9):
        return dict(PLOT, land={"w": 60.0, "d": 60.0}, units=1, levels=2, streets=["N"],
                    setbacks_m={s: 0.0 for s in PR.SIDES}, envelope=faces, envelope_faces=faces,
                    building_footprint=faces, max_coverage=coverage, dwelling="villa")

    def ground(self, model):
        return [r for r in PR._rooms(model, "level_0")]

    def test_a_bay_keeps_the_setbacks_and_counts_in_the_coverage(self):
        bare = copy.deepcopy(self.model)
        for r in bare["floors"]["level_0"]["rooms"]:
            r.pop("bays", None), r.pop("chamfers", None)
        rects = [r["rect"] for t in dict.fromkeys(l["template"] for l in PR._occupied(bare)) for r in PR._rooms(bare, t)]
        h = max(PR.wall_half(bare, r) for t in dict.fromkeys(l["template"] for l in PR._occupied(bare))
                for r in PR._rooms(bare, t))
        x0, z0 = min(r[0] for r in rects) - h, min(r[1] for r in rects) - h
        x1, z1 = max(r[0] + r[2] for r in rects) + h, max(r[1] + r[3] for r in rects) + h
        faces = [x0, z0, x1 - x0, z1 - z0]
        self.assertEqual(PR.envelope_findings(bare, self.rules(faces)), [], "the rectangles keep inside")
        out = {f["room_ref"][1] for f in PR.envelope_findings(self.model, self.rules(faces))}
        self.assertIn(KITCHEN, out, "its bay crosses the north line")
        self.assertIn(MAJLIS, out, "its bay crosses the south line")

        land = 60.0 * 60.0
        plain = sum(r["rect"][2] * r["rect"][3] for r in self.ground(bare))
        covered = sum(PR._covered(r, self.ground(self.model)) for r in self.ground(self.model))
        kitchen_bay = RS.area_parts(self.kitchen)["bay_area"]
        majlis_bay = RS.area_parts(self.majlis)["bay_area"]
        self.assertAlmostEqual(covered, plain + kitchen_bay + majlis_bay - 0.5, places=6)
        wide = [x0 - 5.0, z0 - 5.0, x1 - x0 + 10.0, z1 - z0 + 10.0]
        ratio = (plain + covered) / 2.0 / land                 # between the two
        codes = lambda m: {f["code"] for f in PR.check(m, self.rules(wide, ratio))[0]}
        self.assertNotIn("PLOT_COVERAGE_EXCEEDED", codes(bare))
        self.assertIn("PLOT_COVERAGE_EXCEEDED", codes(self.model))


class PlainPlan(unittest.TestCase):
    """A plan without bays or chamfers takes none of the shaped paths (its bytes are
    pinned in test_shape_byte_identity)."""

    def test_no_outline_no_feature_walls(self):
        model = villa()
        self.assertFalse(RS.features_present(model))
        with BI.deterministic():
            _, rev = propose(model)
            p = PP.project(rev, 0)
            svg = PP.render_svg(rev, 0)["svg_text"]
            dxf = PP.to_dxf(rev, 0)["dxf_text"]
        self.assertFalse([pr for pr in p["primitives"] if "cad_path_xyb_m" in pr])
        root = ET.fromstring(svg)
        ns = "{http://www.w3.org/2000/svg}"
        self.assertFalse([e for e in root.iter(ns + "path") if e.get("class") == "room-hit"])
        self.assertFalse([d for e in root.iter(ns + "path") if e.get("class") in ("A-WALL", "A-WALL-PATT")
                          for d in [e.get("d")] if svg_radii(d)])
        msp = ezdxf.read(io.StringIO(dxf)).modelspace()
        self.assertFalse([e for e in msp.query("LWPOLYLINE") if any(abs(v[0]) > 1e-9 for v in e.get_points("b"))])
        self.assertFalse([o for o in WS.plan_openings(model) if ":" in str(o.get("room_id"))])


if __name__ == "__main__":
    unittest.main()
