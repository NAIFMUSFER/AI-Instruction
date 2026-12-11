#!/usr/bin/env python3
"""Bays and chamfers in the approved IFC4 (room shapes, stage 3).

acs_plan_ifc_elements writes a room's bays and chamfers from the same runs as the
3D (acs_room_shape.wall_runs): each facet, each chord of an arc and each chamfer
its own IfcWall on its own axis (a swept rectangle, placed and turned), a solid
chamfer's corner an IfcWall infill, a door or window on a facet an
IfcOpeningElement in that facet's wall; the host walls stop at the bay's mouth
and the chamfer's legs and close their joints. acs_bim gives the room's IfcSpace
its outline (IfcArbitraryClosedProfileDef with an IfcPolyline, arcs as chords)
and the level's IfcSlab follows the outline as the 3D's plate does.

Checked on the plan of room_shape_fixture.py (test_room_shape_3d's), approved
and exported by the owner's path (tools/acs_plan_ifc_export.py):

* the element lists and the written file agree (the exporter's own count check);
* every facet run is one IfcWall at its place, angle and length, tagged with the
  feature and piece it draws (ACS_ElementSource.FeaturePiece);
* the IfcSpace of a room with features is its outline, the others rectangles;
* a facet's door and window void their own facet wall;
* with IfcOpenShell (CI installs 0.9.0.post1): the file is valid IFC4, every
  facet wall's solid stands on its run, the spaces' and the slab's areas are the
  outlines' (0.5 %). Without IfcOpenShell that part is skipped with a note.

Offline: no provider call, no network.
"""
from __future__ import annotations

import copy
import math
import re
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(HERE)]

import acs_room_shape as RS  # noqa: E402
import test_shape_byte_identity as BI  # noqa: E402
from acs_plan_bridge import existing_geometry_verifier  # noqa: E402
from acs_plan_lock_binding import PlanLockWorkspace  # noqa: E402
from room_shape_fixture import T, plain, shaped_building  # noqa: E402
from tools.acs_plan_ifc_export import export_approved_ifc  # noqa: E402

try:
    import ifcopenshell  # noqa: E402
    import ifcopenshell.geom  # noqa: E402
    import ifcopenshell.validate  # noqa: E402
except ImportError:          # CI installs it in the delivery-critical job
    ifcopenshell = None

EPS = 2e-4


def exported(model: dict) -> tuple[str, PlanLockWorkspace, object]:
    with BI.deterministic():
        ws = PlanLockWorkspace(verifier=existing_geometry_verifier)
        rev = ws.propose(copy.deepcopy(model), brief="بيت بشرفات", requirements=[], expected_head=None,
                         note="room shapes ifc")
        BI._force_approve(ws, rev.id)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "model.ifc"
            export_approved_ifc(ws, rev.id, path)
            return path.read_text(encoding="utf-8"), ws, rev


def runs_of(model) -> dict:
    """{(room id, FeaturePiece): run} of every facet run of the plan."""
    out = {}
    for floor in model["floors"].values():
        for room in floor["rooms"]:
            for run in RS.wall_runs(room, T):
                if run["kind"] == "edge":
                    continue
                piece = ("bay_%d_facet_%d_piece_%d" % (run["feature"], run["facet"], run["piece"])
                         if run["kind"] == "bay" else "chamfer_%d" % run["feature"])
                out[(room["id"], piece)] = run
    return out


def entity(text, ref):
    return re.search(r"^%s=(IFC[A-Z0-9]+)\((.*)\);$" % re.escape(ref), text, re.M)


def feature_walls(text) -> dict:
    """{FeaturePiece: (wall ref, rooms)} from the walls' ACS_ElementSource sets."""
    out = {}
    for m in re.finditer(r"^(#\d+)=IFCPROPERTYSINGLEVALUE\('FeaturePiece',\$,IFCLABEL\('([^']*)'\),\$\);$", text, re.M):
        prop, piece = m.group(1), m.group(2)
        for ps in re.finditer(r"^(#\d+)=IFCPROPERTYSET\('[^']*',#\d+,'ACS_ElementSource',\$,\(([^)]*)\)\);$", text, re.M):
            if prop in ps.group(2).split(","):
                link = re.search(r"^#\d+=IFCRELDEFINESBYPROPERTIES\('[^']*',#\d+,\$,\$,\((#\d+)\),%s\);$"
                                 % re.escape(ps.group(1)), text, re.M)
                wall = entity(text, link.group(1))
                rooms = re.match(r"'[^']*',#\d+,'[^']*','([^']*)'", wall.group(2)).group(1)
                out.setdefault(piece, []).append((link.group(1), rooms))
    return out


def space_profiles(text) -> dict:
    """{IfcSpace name: its body's profile entity}."""
    out = {}
    for name, shape in re.findall(r"^#\d+=IFCSPACE\('[^']*',#\d+,'([^']*)',\$,\$,#\d+,(#\d+),", text, re.M):
        rep = entity(text, re.search(r"\((#\d+)\)", entity(text, shape).group(2)).group(1)).group(2)
        solid = entity(text, re.search(r"\((#\d+)\)\)?$", rep).group(1)).group(2)
        out[name] = entity(text, solid.split(",")[0]).group(1)
    return out


class ShapedIfc(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = shaped_building()
        cls.text, cls.ws, cls.rev = exported(cls.model)
        cls.walls = feature_walls(cls.text)
        cls.runs = runs_of(cls.model)

    def test_each_facet_is_its_own_ifcwall(self):
        for (rid, piece), run in self.runs.items():
            found = [w for w in self.walls.get(piece, []) if w[1] == rid]
            self.assertEqual(len(found), 1, (rid, piece))
        # A chamfer's solid corner too.
        self.assertEqual([w[1] for w in self.walls.get("solid_SW", [])], ["hall"])
        self.assertNotIn("solid_SE", self.walls, "an open chamfer has no infill")
        # The exporter's own check held (IFCWALL written == walls listed), and the walls
        # are on their axes: a facet's placement is its run's start (less the joint's
        # extension), its X direction the run's, its box the run's length.
        for (rid, piece), run in self.runs.items():
            ref = next(w[0] for w in self.walls[piece] if w[1] == rid)
            args = entity(self.text, ref).group(2).split(",")
            placement = entity(self.text, args[5]).group(2).split(",")
            axis = entity(self.text, placement[1]).group(2).split(",")
            point = [float(v) for v in entity(self.text, axis[0]).group(2).strip("()").split(",")]
            xdir = [float(v) for v in entity(self.text, axis[2]).group(2).strip("()").split(",")]
            (x0, z0), (x1, z1) = run["p0"], run["p1"]
            dx, dz = (x1 - x0) / run["length"], (z1 - z0) / run["length"]
            self.assertAlmostEqual(point[0], x0 - dx * run["ext0"], delta=EPS)
            self.assertAlmostEqual(point[1], -(z0 - dz * run["ext0"]), delta=EPS)     # IFC y is -z
            self.assertAlmostEqual(xdir[0], dx, delta=1e-5)
            self.assertAlmostEqual(xdir[1], -dz, delta=1e-5)
            body = re.search(r"IFCRECTANGLEPROFILEDEF\(\.AREA\.,\$,#\d+,([-\d.E]+),([-\d.E]+)\)",
                             self._solid_profile(args[6]))
            self.assertAlmostEqual(float(body.group(1)), run["length"] + run["ext0"] + run["ext1"], delta=EPS)
            self.assertAlmostEqual(float(body.group(2)), T, delta=1e-9)
        print("PASS: %d facet walls are IfcWalls on their own axes" % len(self.runs))

    def _solid_profile(self, shape_ref):
        shape = entity(self.text, shape_ref).group(2)
        rep = entity(self.text, re.search(r"\((#\d+)\)", shape).group(1)).group(2)
        solid = entity(self.text, re.search(r"\((#\d+)\)\)?$", rep).group(1)).group(2)
        prof = entity(self.text, solid.split(",")[0])
        return prof.group(1) + "(" + prof.group(2) + ")"

    def test_a_shaped_room_is_its_outline_as_an_ifcspace(self):
        profiles = space_profiles(self.text)
        kinds = sorted(set(profiles.values()))
        self.assertEqual(kinds, ["IFCARBITRARYCLOSEDPROFILEDEF", "IFCRECTANGLEPROFILEDEF"])
        self.assertEqual(sum(1 for k in profiles.values() if k == "IFCARBITRARYCLOSEDPROFILEDEF"), 2)
        print("PASS: the hall's and the bedroom's IfcSpaces are their outlines, the upper room a rectangle")

    def test_facet_openings_void_their_facet_wall(self):
        door = re.search(r"^#\d+=IFCDOOR\('[^']*',#\d+,'([^']*)',.*,'bed_bay_d',", self.text, re.M)
        self.assertIsNotNone(door)
        voids = re.findall(r"^#\d+=IFCRELVOIDSELEMENT\('[^']*',#\d+,\$,\$,(#\d+),(#\d+)\);$", self.text, re.M)
        fills = dict((v, d) for v, d in re.findall(r"^#\d+=IFCRELFILLSELEMENT\('[^']*',#\d+,\$,\$,(#\d+),(#\d+)\);$",
                                                    self.text, re.M))
        door_ref = re.search(r"^(#\d+)=IFCDOOR\([^;]*'bed_bay_d',", self.text, re.M).group(1)
        void = next(v for v, d in fills.items() if d == door_ref)
        host = next(w for w, v in voids if v == void)
        front = next(w[0] for w in self.walls["bay_0_facet_1_piece_0"] if w[1] == "bed")
        self.assertEqual(host, front)
        chamfer_window = re.search(r"^(#\d+)=IFCWINDOW\([^;]*'bed_ch_w',", self.text, re.M).group(1)
        void = next(v for v, d in fills.items() if d == chamfer_window)
        self.assertEqual(next(w for w, v in voids if v == void),
                         next(w[0] for w in self.walls["chamfer_0"] if w[1] == "bed"))
        # The curved bay's window: one flat window per chord it crosses, each in its chord.
        arc = re.findall(r"^(#\d+)=IFCWINDOW\([^;]*'hall_bay_w',", self.text, re.M)
        crossed = [run for (rid, piece), run in self.runs.items() if rid == "hall" and run["kind"] == "bay" and run["cuts"]]
        self.assertEqual(len(arc), len(crossed))
        for ref in arc:
            host = next(w for w, v in voids if v == next(v for v, d in fills.items() if d == ref))
            piece = next(p for p, ws in self.walls.items() for w in ws if w[0] == host)
            self.assertTrue(piece.startswith("bay_0_facet_0_piece_"), piece)
        print("PASS: the bay door, the chamfer window and the %d chord windows void their own walls" % len(arc))

    def test_the_receipt_names_the_chord_windows(self):
        sidecar = None
        with BI.deterministic():
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "model.ifc"
                receipt = export_approved_ifc(self.ws, self.rev.id, path)
                sidecar = Path(str(path) + ".baseline.json").read_text(encoding="utf-8")
        self.assertIn("hall_bay_w", sidecar)
        self.assertIn("one flat window per chord of the arc", sidecar)
        self.assertTrue(receipt)
        print("PASS: the receipt says the curved bay's window is one flat window per chord")

    def test_a_plan_without_features_writes_none_of_this(self):
        text, _, _ = exported(plain(self.model))
        self.assertNotIn("FeaturePiece", text)
        self.assertNotIn("one flat window per chord", text)
        self.assertEqual(sorted(space_profiles(text).values()), ["IFCRECTANGLEPROFILEDEF"] * 3)
        print("PASS: without features no facet wall is written")


@unittest.skipIf(ifcopenshell is None, "IfcOpenShell is not installed")
class ShapedIfcRead(unittest.TestCase):
    """An independent reader: IfcOpenShell builds every solid and checks the schema."""

    @classmethod
    def setUpClass(cls):
        cls.model = shaped_building()
        text, _, _ = exported(cls.model)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "model.ifc"
            path.write_text(text, encoding="utf-8")
            cls.f = ifcopenshell.open(str(path))
        cls.settings = ifcopenshell.geom.settings()
        cls.settings.set(cls.settings.USE_WORLD_COORDS, True)
        cls.runs = runs_of(cls.model)

    def shape(self, product):
        g = ifcopenshell.geom.create_shape(self.settings, product).geometry
        v = g.verts
        return [(v[i], v[i + 1], v[i + 2]) for i in range(0, len(v), 3)], \
            [tuple(g.faces[i:i + 3]) for i in range(0, len(g.faces), 3)]

    @staticmethod
    def source(product):
        for rel in product.IsDefinedBy or []:
            ps = getattr(rel, "RelatingPropertyDefinition", None)
            if ps is not None and ps.is_a("IfcPropertySet") and ps.Name == "ACS_ElementSource":
                return {p.Name: p.NominalValue.wrappedValue for p in ps.HasProperties}
        return {}

    @staticmethod
    def top_area(verts, faces):
        top = max(p[2] for p in verts)
        area = 0.0
        for a, b, c in faces:
            pa, pb, pc = verts[a], verts[b], verts[c]
            if all(abs(p[2] - top) < 1e-6 for p in (pa, pb, pc)):
                area += abs((pb[0] - pa[0]) * (pc[1] - pa[1]) - (pc[0] - pa[0]) * (pb[1] - pa[1])) / 2.0
        return area

    def test_the_file_is_valid_ifc4(self):
        log = ifcopenshell.validate.json_logger()
        ifcopenshell.validate.validate(self.f, log)
        self.assertEqual(log.statements, [])
        print("PASS: IfcOpenShell validates the shaped IFC4 (%d walls)" % len(self.f.by_type("IfcWall")))

    def test_each_facet_wall_solid_stands_on_its_run(self):
        seen = 0
        for wall in self.f.by_type("IfcWall"):
            src = self.source(wall)
            if "FeaturePiece" not in src or src["FeaturePiece"].startswith("solid_"):
                continue
            run = self.runs[(wall.Description, src["FeaturePiece"])]
            verts, _ = self.shape(wall)
            (x0, z0), (x1, z1) = run["p0"], run["p1"]
            dx, dz = (x1 - x0) / run["length"], (z1 - z0) / run["length"]
            # IFC plan (x, y) is the model's (x, -z).
            along = [(x - x0) * dx + (-y - z0) * dz for x, y, _ in verts]
            across = [-(x - x0) * dz + (-y - z0) * dx for x, y, _ in verts]
            self.assertAlmostEqual(min(along), -run["ext0"], delta=EPS)
            self.assertAlmostEqual(max(along), run["length"] + run["ext1"], delta=EPS)
            self.assertAlmostEqual(min(across), -T / 2, delta=EPS)
            self.assertAlmostEqual(max(across), T / 2, delta=EPS)
            seen += 1
        self.assertEqual(seen, len(self.runs))
        print("PASS: IfcOpenShell builds %d facet walls on their runs" % seen)

    def test_spaces_and_slab_have_the_outlines_areas(self):
        rooms = {r["id"]: r for f in self.model["floors"].values() for r in f["rooms"]}
        for space in self.f.by_type("IfcSpace"):
            rid = next(v for k, v in self.source_space(space).items() if k == "RoomId")
            room = rooms[rid]
            loop = RS.footprint(room)
            want = abs(RS._signed_area(loop))
            got = self.top_area(*self.shape(space))
            self.assertLess(abs(got - want) / want, 0.005, (rid, got, want))
        ground = [s for s in self.f.by_type("IfcSlab") if s.Name.startswith("bld_0.flr_0.")]
        self.assertEqual(len(ground), 1)
        got = self.top_area(*self.shape(ground[0]))
        g = self.model["floors"]["g"]["rooms"]
        solid = sum(c["size"] ** 2 / 2.0 for r in g for c in r.get("chamfers", [])
                    if c["corner"] in RS.solid_corners(r, [o for o in g if o is not r]))
        want = sum(RS.area_parts(r)["total"] for r in g) + solid
        self.assertLess(abs(got - want) / want, 0.005, (got, want))
        print("PASS: the IfcSpaces and the ground slab have the outlines' areas (%.3f m2 slab)" % got)

    @staticmethod
    def source_space(space):
        for rel in space.IsDefinedBy or []:
            ps = getattr(rel, "RelatingPropertyDefinition", None)
            if ps is not None and ps.is_a("IfcPropertySet") and ps.Name == "ACS_SpaceSource":
                return {p.Name: p.NominalValue.wrappedValue for p in ps.HasProperties}
        return {}


if __name__ == "__main__":
    if ifcopenshell is None:
        print("NOTE: IfcOpenShell is not installed here; the IFC is checked as text only "
              "(CI installs ifcopenshell==0.9.0.post1 and reads it)")
    unittest.main(verbosity=1)
