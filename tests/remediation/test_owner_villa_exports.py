#!/usr/bin/env python3
"""The owner's approved villa, exported as he approved it (owner journey 2026-11-30, run 3).

The fixture is the owner's approved V1 (tests/remediation/fixtures/geometry/
owner_villa_plan.json: its rooms, doors, windows, site and stair parts as approved,
nothing personal beyond room names) with the default roof the review added. The
live journey found, in every download:

* J3-3  the 4.00 m open passage from the corridor into the hall, and the two 2.9 m
        openings, became doors: a wooden leaf in the 3D, a 4 m double door on the
        sheets, a 4.0 x 2.6 m IfcDoor. An opening is now a wall gap without a leaf
        in every format.
* J3-5  the storage room's walls were exported in the warehouse zone blue (#2563eb).
* J3-6  room labels gave clear sizes (kitchen «5.55 × 5.30») against the 5.75 × 5.50
        the page showed; since the owner's decision of 2026-12-01 every label, the
        page's included, gives the clear size (RoomLabels).
* J3-7  the title block cut the project name inside a word («…ومقاسات ال»).
* J3-8  the roof sheet showed no stair head for the two stairs that reach the roof.
* J3-9  no parking bay was named «موقف» and the 30.10 × 28.48 plot was not dimensioned.

Offline and deterministic: no provider call, no network. Needs ezdxf (requirements.txt).
"""
from __future__ import annotations

import copy
import json
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import acs_compiler as C  # noqa: E402
import acs_drafting_standards as STD  # noqa: E402
import acs_plan_drafting as D  # noqa: E402
import acs_roof  # noqa: E402
from acs_geometry_contract import OPEN_PASSAGE_MIN_WIDTH_M, open_passage  # noqa: E402
from acs_plan_lock_binding import PlanLockWorkspace  # noqa: E402
from acs_plan_projection import project  # noqa: E402
from tools.acs_plan_cad_export import export_approved_cad  # noqa: E402
from tools.acs_plan_handoff import compile_approved_baseline  # noqa: E402
from tools.acs_plan_ifc_export import export_approved_ifc, verify_ifc_export  # noqa: E402
from tools.acs_plan_pdf_export import export_approved_pdf  # noqa: E402

FIXTURE = ROOT / "tests" / "remediation" / "fixtures" / "geometry" / "owner_villa_plan.json"
SVG = "{http://www.w3.org/2000/svg}"
LONG_NAME = "فيلا دور أرضي - مخطط المالك مع تعديلات الارتدادات ومقاسات الغرف المكتوبة في الوصف"
# The passage and the two openings: (room listing it, door id, width).
PASSAGES = {("level_0_corridor_1", "d_7", 4.0), ("level_0_living_1", "d_1", 4.0),
            ("level_0_living_1", "d_2", 2.9), ("level_0_hall_1", "d_1", 2.9),
            ("level_0_hall_1", "d_3", 2.9), ("level_0_wash_1", "d_1", 2.9)}
# Their spans on the plan: (axis, wall line, from, to).
SPANS = [("x", 9.3, 8.5, 12.5), ("x", 16.5, 6.6, 9.5), ("x", 17.95, 6.6, 9.5)]


def owner_villa(name=LONG_NAME):
    model = json.loads(FIXTURE.read_text(encoding="utf-8"))
    model["meta"]["name"] = name
    model, _, reason = acs_roof.with_default_roof(model, 1.0)   # «دروة السطح 1.00 م» as approved
    assert reason is None, reason
    return model


def verified(_model):
    return {"scopes": {"topology": "PASS", "vertical_circulation": "PASS"}, "issues": []}


def approved(model):
    ws = PlanLockWorkspace(verified)
    width = model["site"]["w"]
    rev = ws.propose(model, brief="b %g" % width,
                     requirements=[{"id": "w", "metric": "site_width_m", "expected": float(width),
                                    "source": "requested", "evidence": "%g" % width}],
                     expected_head=None, note="owner villa fixture; no provider call")
    ws.approve(rev.id, expected_head=rev.id, actor_label="owner-villa-test", confirmed=True,
               acknowledge_concept_only=True)
    return ws, rev


def svg_texts(svg: str, layer=None) -> list:
    root = ET.fromstring(svg)
    return [t.text for t in root.iter(SVG + "text") if layer is None or t.get("data-layer") == layer]


def boxes_overlap(a, b):
    return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])


def on_span(x0, z0, x1, z1, span, tol=0.01):
    """True when a plan segment lies in a passage's wall (0.2 m) between its jambs."""
    axis, line, a, b = span
    if axis == "x":
        return (abs(z0 - line) <= 0.11 and abs(z1 - line) <= 0.11
                and min(x0, x1) > a + tol and max(x0, x1) < b - tol)
    return (abs(x0 - line) <= 0.11 and abs(x1 - line) <= 0.11
            and min(z0, z1) > a + tol and max(z0, z1) < b - tol)


class OwnerVilla(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = owner_villa()
        cls.before = copy.deepcopy(cls.model)
        cls.ws, cls.rev = approved(cls.model)
        cls.temp = tempfile.TemporaryDirectory()
        out = Path(cls.temp.name)
        cls.out = out
        cls.svg_receipt = export_approved_cad(cls.ws, cls.rev.id, 0, out / "ground.svg")
        cls.roof_receipt = export_approved_cad(cls.ws, cls.rev.id, 1, out / "roof.svg")
        cls.dxf_receipt = export_approved_cad(cls.ws, cls.rev.id, 0, out / "ground.dxf")
        cls.pdf_receipt = export_approved_pdf(cls.ws, cls.rev.id, out / "plans.pdf")
        cls.ifc_receipt = export_approved_ifc(cls.ws, cls.rev.id, out / "model.ifc")
        cls.gltf_receipt = compile_approved_baseline(cls.ws, cls.rev.id, out / "model.gltf")
        cls.svg = (out / "ground.svg").read_text(encoding="utf-8")
        cls.roof_svg = (out / "roof.svg").read_text(encoding="utf-8")
        cls.ifc = (out / "model.ifc").read_text(encoding="utf-8")
        cls.gltf = json.loads((out / "model.gltf").read_text(encoding="utf-8"))
        cls.sheet = D.sheet_for(cls.rev.model)
        cls.paper = D.Paper(cls.sheet)
        p0, p1 = project(cls.rev, 0), project(cls.rev, 1)
        cls.ground = D.level_drafting(cls.rev.model, 0, p0["primitives"], p0["source_map"])
        cls.roof = D.level_drafting(cls.rev.model, 1, p1["primitives"], p1["source_map"])
        cls.ops = D.plan_ops(cls.ground, cls.paper)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_exports_leave_the_approved_model_as_it_was(self):
        self.assertEqual(self.model, self.before)

    def pdf_text(self):
        from pypdf import PdfReader
        return [page.extract_text() or "" for page in PdfReader(str(self.out / "plans.pdf")).pages]


class OpenPassages(OwnerVilla):
    """J3-3: an opening wider than a door, or one its source calls an opening, has no leaf."""

    def test_the_rule(self):
        self.assertEqual(OPEN_PASSAGE_MIN_WIDTH_M, 2.4)
        self.assertTrue(open_passage({"width": 4.0, "material": "wood"}))
        self.assertTrue(open_passage({"width": 2.41}))
        self.assertFalse(open_passage({"width": 2.4}), "a 2.4 m double door keeps its leaves")
        self.assertFalse(open_passage({"width": 1.4}))
        for words in ({"kind": "opening"}, {"name": "فتحة المطبخ"}, {"type": "archway"}, {"label": "passage"}):
            self.assertTrue(open_passage(dict(words, width=1.2)), words)
        self.assertTrue(open_passage({"width": 0.9, "leaf": False}))
        for door in ({"width": 3.0, "kind": "garage"}, {"width": 3.0, "name": "باب كراج"},
                     {"width": 3.6, "kind": "sliding"}, {"width": 3.2, "material": "glass"}):
            self.assertFalse(open_passage(door), door)
        self.assertFalse(open_passage({"width": 3.6}, industrial=True), "a warehouse's wide door is a roller door")
        self.assertTrue(open_passage({"width": 3.6, "kind": "opening"}, industrial=True))
        rooms = {r["id"]: r for r in self.model["floors"]["level_0"]["rooms"]}
        found = {(rid, d["id"], d["width"]) for rid, r in rooms.items() for d in r["doors"] if open_passage(d)}
        self.assertEqual(found, PASSAGES, "the 4.00 m passage and the two 2.9 m openings, as each room lists them")

    def test_no_leaf_in_the_3d(self):
        leaves = [n for n in self.gltf["nodes"] if n["name"].startswith("DOOR|")]
        rooms = {r["id"]: r for r in self.model["floors"]["level_0"]["rooms"]}
        built = set()
        for node in leaves:   # a shared leaf lists both rooms' records; a single one is named by its own
            _, _, rid, index = node["name"].split("|")
            sources = (node.get("extras") or {}).get("acs_opening_sources") or [
                {"room_id": rid, "opening_id": rooms[rid]["doors"][int(index)]["id"]}]
            built |= {(src["room_id"], src["opening_id"]) for src in sources}
        records = {(rid, d["id"]) for rid, r in rooms.items() for d in r["doors"]}
        self.assertEqual(built, records - {(rid, did) for rid, did, _ in PASSAGES},
                         "every door keeps its leaf; the passage and the two openings have none")

        def bounds(node):
            acc = self.gltf["accessors"][self.gltf["meshes"][node["mesh"]]["primitives"][0]["attributes"]["POSITION"]]
            return acc["min"], acc["max"]
        for node in leaves:
            lo, hi = bounds(node)
            for span in SPANS:
                self.assertFalse(on_span(lo[0], lo[2], hi[0], hi[2], span, tol=-0.01), (node["name"], span))
        # The wall stays open below the head (2.6 m): no wall piece fills a passage.
        for node in self.gltf["nodes"]:
            if not node["name"].startswith("WALL|F0|"):
                continue
            lo, hi = bounds(node)
            if lo[1] >= 2.6 - 1e-6:
                continue  # the lintel over the opening
            for axis, line, a, b in SPANS:
                along = hi[2] - lo[2] <= 0.3      # a piece of the wall the opening is in
                inside = along and lo[2] - 1e-6 <= line <= hi[2] + 1e-6 and lo[0] < b - 0.05 and hi[0] > a + 0.05
                self.assertFalse(inside, (node["name"], line))

    def test_sheets_draw_an_opening_without_a_leaf_or_swing(self):
        openings = [d for d in self.ground["doors"] if d["kind"] == "opening"]
        self.assertEqual(sorted((d["axis"], d["fixed"], d["a"], d["b"]) for d in openings),
                         sorted(("x", line, a, b) for _, line, a, b in SPANS))
        for door in openings:
            self.assertEqual(door["leaves"], [])
            self.assertIsNone(door["swing_room"])
        self.assertFalse([d for d in self.ground["doors"] if d["kind"] != "opening" and d["width"] > 2.4])
        self.assertEqual(self.svg_receipt["drafting"]["counts"]["doors"], 26)
        self.assertEqual(self.svg_receipt["drafting"]["counts"]["open_passages"], 3)
        # Each opening's head is drawn dashed on both wall faces, no leaf line or arc.
        heads = [op for op in self.ops["lines"] if op["op"] == "line" and op["layer"] == "A-FLOR-OVHD"]
        self.assertEqual(len(heads), 2 * len(openings))
        for op in self.ops["lines"]:
            if op["op"] == "arc":  # a leaf closes on its wall face: none closes across an opening
                for span in SPANS:
                    self.assertFalse(on_span(*op["to"], *op["to"], span), (op["layer"], op["to"]))

    def test_dxf_has_no_door_at_an_opening(self):
        import ezdxf
        msp = ezdxf.readfile(str(self.out / "ground.dxf")).modelspace()
        arcs = list(msp.query("ARC[layer=='A-DOOR-SWNG']"))
        self.assertEqual(len(arcs), sum(len(d["leaves"]) for d in self.ground["doors"]))
        for e in msp.query("LINE[layer=='A-DOOR']"):
            for span in SPANS:
                self.assertFalse(on_span(e.dxf.start.x, -e.dxf.start.y, e.dxf.end.x, -e.dxf.end.y, span))
        for arc in arcs:
            for span in SPANS:
                self.assertFalse(on_span(arc.dxf.center.x, -arc.dxf.center.y, arc.dxf.center.x, -arc.dxf.center.y,
                                         span), "no swing at an opening")
        heads = list(msp.query("LINE[layer=='A-FLOR-OVHD']"))
        self.assertEqual(len(heads), 6, "the three heads, dashed on both faces")

    def test_ifc_opening_element_without_door(self):
        rows = dict(re.findall(r"^(#\d+)=(.*);$", self.ifc, re.M))
        doors = [v for v in rows.values() if v.startswith("IFCDOOR(")]
        self.assertEqual(len(doors), 26)
        widths = [float(v.rstrip(")").split(",")[9]) for v in doors]
        self.assertTrue(all(w <= 2.4 + 1e-6 for w in widths), widths)
        passages = {k: v for k, v in rows.items() if v.startswith("IFCOPENINGELEMENT(") and "passage" in v}
        self.assertEqual(len(passages), 3)
        for ref, value in passages.items():
            self.assertIn("'open passage, no door leaf'", value)
            self.assertTrue(any(v.startswith("IFCRELVOIDSELEMENT(") and v.endswith("," + ref + ")") for v in rows.values()),
                            "the passage voids its wall")
            self.assertFalse(any(v.startswith("IFCRELFILLSELEMENT(") and ("," + ref + ",") in v for v in rows.values()),
                             "nothing fills it")
        elements = self.ifc_receipt["ifc_elements"]
        self.assertEqual((elements["door_count"], elements["passage_count"], elements["opening_count"]), (26, 3, 51))
        self.assertTrue(verify_ifc_export(self.out / "model.ifc")["ok"])
        try:
            import ifcopenshell
        except ImportError:  # the independent reader runs where CI installs it (delivery-critical)
            return
        f = ifcopenshell.open(str(self.out / "model.ifc"))
        self.assertEqual(len(f.by_type("IfcDoor")), 26)
        filled = {rel.RelatingOpeningElement.id() for rel in f.by_type("IfcRelFillsElement")}
        named = [o for o in f.by_type("IfcOpeningElement") if "passage" in (o.Name or "")]
        self.assertEqual(len(named), 3)
        self.assertFalse(filled & {o.id() for o in named})
        self.assertTrue(all(o.VoidsElements for o in named))


class WallMaterials(OwnerVilla):
    """J3-5: exported walls take the viewer's wall colour, never a UI accent."""
    ACCENTS = {h.lower() for h in C.ROLE_COLOR.values()} | {"#2563eb"}

    def test_no_export_material_uses_a_ui_accent(self):
        names = [m["name"] for m in self.gltf["materials"]]
        self.assertNotIn("wall@#2563eb", names)
        for name in names:
            tint = name.split("@", 1)[1].lower() if "@" in name else None
            self.assertNotIn(tint, self.ACCENTS, name)
        storage = [n for n in self.gltf["nodes"] if n["name"].startswith("WALL|F0|level_0_storage_1|")]
        self.assertTrue(storage)
        for node in storage:
            material = self.gltf["meshes"][node["mesh"]]["primitives"][0]["material"]
            self.assertEqual(self.gltf["materials"][material]["name"], "wall")
            self.assertEqual(node["extras"]["acs_optional_wall_finish"], "plaster", "the viewer's plaster")

    def test_a_requested_colour_and_an_open_zone_keep_theirs(self):
        def materials(model):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "m.gltf"
                C.compile_building(model, path)
                return [m["name"] for m in json.loads(path.read_text())["materials"]]
        home = {"meta": {"type": "residential"}, "site": {"w": 10, "d": 10}, "wall_h": 3, "wall_t": 0.2,
                "levels": [{"index": 0, "template": "g"}],
                "floors": {"g": {"rooms": [{"id": "store", "role": "storage", "rect": [1, 1, 3, 3], "doors": [],
                                            "windows": []},
                                           {"id": "office", "role": "office", "rect": [4, 1, 3, 3], "doors": [],
                                            "windows": [], "wall_color": "#c0a080"}]}}}
        names = materials(home)
        self.assertNotIn("wall@#2563eb", names)
        self.assertNotIn("wall@#94a3b8", names)
        self.assertIn("wall@#c0a080", names, "a colour the owner asked for stays")
        warehouse = copy.deepcopy(home)
        warehouse["meta"]["type"] = "warehouse"
        warehouse["floors"]["g"]["rooms"][0]["walls"] = "full"
        # A factory's two stores stood on the street (2026-12-23): the front came out in the zone's
        # blue. The code is the paint round an open zone's floor, never a wall.
        self.assertNotIn("wall@#2563eb", materials(warehouse), "a walled store is a wall")
        warehouse["floors"]["g"]["rooms"][0]["walls"] = "none"
        self.assertIn("paint_zone@#2563eb", materials(warehouse), "an open zone keeps its code on the floor")

    def test_an_open_porch_takes_no_zone_band_colour(self):
        """Owner, project k V3 (2026-12-08): the porch and the covered walk to the annex
        (walls "none") were drawn with the warehouse's blue zone bands. Outside industrial
        buildings the band takes a requested colour, else the floor's own finish."""
        def bands(model):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "m.gltf"
                C.compile_building(model, path)
                g = json.loads(path.read_text())
            out = {}
            for n in g["nodes"]:
                bits = n["name"].split("|")
                if "mesh" in n and bits[0] == "FLOOR" and bits[3].startswith(("zone", "label")):
                    out.setdefault(bits[2], set()).add(
                        g["materials"][g["meshes"][n["mesh"]]["primitives"][0]["material"]]["name"])
            return out
        rooms = [{"id": "porch", "role": "porch", "walls": "none", "rect": [1, 1, 8, 2.5]},
                 {"id": "walk", "role": "storage", "walls": "none", "rect": [1, 5, 8, 2]},
                 {"id": "shade", "role": "porch", "walls": "none", "rect": [1, 8, 4, 2], "wall_color": "#c0a080"}]
        home = {"meta": {"type": "villa"}, "site": {"w": 12, "d": 12}, "wall_h": 3, "wall_t": 0.2,
                "levels": [{"index": 0, "template": "g"}],
                "floors": {"g": {"rooms": [dict(r, doors=[], windows=[]) for r in rooms]}}}
        self.assertEqual(bands(home), {"porch": {"floor"}, "walk": {"floor"}, "shade": {"paint_zone@#c0a080"}})
        warehouse = copy.deepcopy(home)
        warehouse["meta"]["type"] = "warehouse"
        self.assertEqual(bands(warehouse), {"porch": {"paint_zone@#2563eb"}, "walk": {"paint_zone@#2563eb"},
                                            "shade": {"paint_zone@#c0a080"}}, "a warehouse keeps its zone code")


class RoomLabels(OwnerVilla):
    """A label gives the room's clear size and net area; the schedule names both areas.

    Owner decision 2026-12-01 (acs_room_dimensions): sizes are clear between the
    finished inside faces of the walls unless he says centreline. #285 (J3-6) had
    the labels give the centreline rectangle («5.75 × 5.50» for this kitchen, whose
    walls stand on those lines); the assertions that pinned that old convention now
    pin the clear size, «5.55 × 5.30», on every sheet format and in the IFC."""

    def test_labels_give_the_clear_size_and_net_area(self):
        areas = svg_texts(self.svg, "A-AREA-IDEN")
        self.assertIn("5.55 × 5.30", areas, "the kitchen between its wall faces")
        self.assertIn("S1 · \u200f29.41 م²", areas, "its net area (a right-to-left mark before the figure)")
        self.assertNotIn("5.75 × 5.50", areas, "a centreline size is never written without «محوري»")
        self.assertFalse(any(t.startswith("محوري") for t in areas), "no label here is a centreline one")
        kitchen = next(t for t in self.ground["tags"] if t["label"] == "مطبخ")
        self.assertEqual((kitchen["clear_w_m"], kitchen["clear_d_m"]), (5.55, 5.30))
        self.assertAlmostEqual(kitchen["net_area_m2"], 5.55 * 5.30, places=2)
        page = self.pdf_text()[0]
        self.assertIn("5.55 × 5.30", page)
        self.assertNotIn("5.75 × 5.50", page)
        import ezdxf
        texts = [e.dxf.text for e in ezdxf.readfile(str(self.out / "ground.dxf")).modelspace().query("TEXT")]
        self.assertIn("5.55 × 5.30", texts)
        self.assertNotIn("5.75 × 5.50", texts)
        # Round 5: the DXF writes square metres «م²» as the SVG and PDF do (it read «m2»).
        self.assertIn("S1 · 29.41 م²", texts, "the DXF's area label, without the SVG's direction mark")
        self.assertIn("الأبعاد بالمتر، والمساحات بالمتر المربع (م²)", texts, "the DXF's title block")
        self.assertFalse([t for t in texts if re.search(r"\bm2\b", t)], "no «m2» left in the DXF")

    def test_the_label_is_the_one_clear_size_rule(self):
        import acs_room_dimensions as RD
        sizes = RD.clear_sizes(self.rev.model)
        for tag in self.ground["tags"]:
            room = next(p["source"]["room_id"] for p in project(self.rev, 0)["primitives"]
                        if p["source_id"] == tag["source_id"])
            w, d = sizes[(self.ground["template"], room)]
            self.assertEqual((round(w, 3), round(d, 3)), (tag["clear_w_m"], tag["clear_d_m"]), tag["label"])

    def test_the_schedule_says_net_and_centreline_area(self):
        texts = svg_texts(self.svg, "A-ANNO-TEXT")
        self.assertIn("المساحة الصافية والمساحة المحورية (م²)", texts)
        self.assertIn("الصافية", texts)
        self.assertIn("المحورية", texts, "the centreline column says it is centreline")
        self.assertNotIn("التصميم", texts)
        self.assertIn("29.41 م²", texts, "the kitchen's net area")
        self.assertIn("31.62 م²", texts, "and its centreline area, in its own column")
        self.assertIn("مقاسات الغرف صافية بين أوجه الجدران · المحورية: على محاور الجدران",
                      svg_texts(self.svg, "A-ANNO-NOTE"))

    def test_ifc_spaces_carry_the_clear_size(self):
        self.assertIn("ACS_SpaceSize", self.ifc)
        self.assertIn("'ClearWidth',$,IFCLENGTHMEASURE(5.55)", self.ifc)
        self.assertIn("'ClearDepth',$,IFCLENGTHMEASURE(5.3)", self.ifc)


class TitleBlock(OwnerVilla):
    """J3-7: the project name is never cut inside a word."""

    def name_lines(self, svg):
        texts = svg_texts(svg, "A-ANNO-TEXT")
        start = texts.index("المشروع") + 1
        return texts[start:texts.index("اللوحة")]

    def test_a_long_arabic_name_wraps_at_a_word_boundary(self):
        lines = self.name_lines(self.svg)
        self.assertEqual(len(lines), 2)
        self.assertEqual(" ".join(lines), LONG_NAME, "every word, none cut")
        words = set(LONG_NAME.split())
        self.assertTrue(all(w in words for line in lines for w in line.split()))
        lines_op, size = D.title_lines(LONG_NAME, STD.TITLE_BLOCK_WIDTH_MM - 8.0, STD.TEXT_HEIGHT_MM["subtitle"],
                                       STD.TEXT_HEIGHT_MM["minimum"])
        self.assertGreaterEqual(size, STD.TEXT_HEIGHT_MM["minimum"])
        for line in lines_op:
            self.assertLessEqual(D.text_width_mm(line, size), STD.TITLE_BLOCK_WIDTH_MM - 8.0)
        page = self.pdf_text()[0]
        for line in lines:  # pypdf reads the ActualText: the logical Arabic
            self.assertIn(line, page)

    def test_short_name_one_line_and_too_long_ends_after_a_whole_word(self):
        room, top, least = 82.0, STD.TEXT_HEIGHT_MM["subtitle"], STD.TEXT_HEIGHT_MM["minimum"]
        self.assertEqual(D.title_lines("فيلا المالك", room, top, least), (["فيلا المالك"], top))
        endless = " ".join("الغرفة%d" % i for i in range(80))
        lines, size = D.title_lines(endless, room, top, least)
        self.assertEqual((len(lines), size), (2, least))
        self.assertTrue(lines[-1].endswith(" " + D.ELLIPSIS))
        shown = (" ".join(lines)[:-len(D.ELLIPSIS)]).split()
        self.assertEqual(shown, endless.split()[:len(shown)], "whole words, in order, then «…»")
        for line in lines:
            self.assertLessEqual(D.text_width_mm(line, size), room)
        one, _ = D.title_lines("ب" * 300, room, top, least)
        self.assertEqual(len(one), 1)
        self.assertTrue(one[0].endswith(D.ELLIPSIS))


class SiteAndPlot(OwnerVilla):
    """J3-9: parking bays named «موقف»; the plot dimensioned; no label over another."""

    def test_parking_bays_are_named_on_every_sheet(self):
        self.assertEqual(sorted(t for t in svg_texts(self.svg, "A-SITE-IDEN") if t.startswith("موقف")),
                         ["موقف 1", "موقف 2"])
        import ezdxf
        msp = ezdxf.readfile(str(self.out / "ground.dxf")).modelspace()
        self.assertEqual(sorted(e.dxf.text for e in msp.query("TEXT") if e.dxf.text.startswith("موقف")),
                         ["موقف 1", "موقف 2"])
        page = self.pdf_text()[0]  # the extractor may set the figure on either side of the word
        for n in ("1", "2"):
            self.assertRegex(page, r"موقف %s|%s موقف" % (n, n))
        for text in self.ops["site_texts"]:
            if text.get("role") == "site_parking":
                bay = next(f for f in self.ground["site"]["features"] if f.get("parking_label") == text["text"])
                x, z, w, d = bay["rect"]
                box = D._text_box(text, self.paper)
                (x0, y0), (x1, y1) = self.paper.to_paper((x, z)), self.paper.to_paper((x + w, z + d))
                self.assertTrue(x0 <= box[0] and box[2] <= x1 and y0 <= box[1] and box[3] <= y1, "inside its bay")

    def test_one_bay_says_moqef_and_a_counted_surface_says_how_many(self):
        model = owner_villa()
        features = model["site"]["features"]
        model["site"]["features"] = [f for f in features if f["id"] != "parking_2"]
        p = dict(D._site(model, model["levels"][0])[0])
        self.assertEqual([f["parking_label"] for f in p["features"] if f.get("parking_label")], ["موقف"])
        bay = next(f for f in model["site"]["features"] if f["id"] == "parking_1")
        bay["count"] = 2
        p = dict(D._site(model, model["levels"][0])[0])
        self.assertEqual([f["parking_label"] for f in p["features"] if f.get("parking_label")], ["موقفان"])

    def test_the_plot_is_dimensioned(self):
        plot = [op for op in self.ops["dims"] if op["chain"] == "plot"]
        self.assertEqual(sorted((op["side"], op["text"]) for op in plot), [("N", "30.10"), ("W", "28.48")])
        self.assertIn("30.10", svg_texts(self.svg, "A-ANNO-DIMS"))
        self.assertIn("28.48", svg_texts(self.svg, "A-ANNO-DIMS"))
        import ezdxf
        msp = ezdxf.readfile(str(self.out / "ground.dxf")).modelspace()
        measured = [round(d.get_measurement(), 2) for d in msp.query("DIMENSION")]
        self.assertIn(30.1, measured)
        self.assertIn(28.48, measured)
        page = self.pdf_text()[0]
        self.assertIn("30.10", page)
        self.assertIn("28.48", page)
        # Beyond the building's own chains on its side, inside the plan's part of the sheet.
        for op in plot:
            mine = [c for c in self.ground["chains"] if c["side"] == op["side"]]
            outer = min(c["face"] - self.paper.m(10 + 7 * c["rank"]) for c in mine)
            self.assertLess(op["line"], outer - self.paper.m(6.9), "one chain spacing beyond the building's")
        roof_plot = [op for op in D.plan_ops(self.roof, self.paper)["dims"] if op["chain"] == "plot"]
        self.assertEqual(roof_plot, [], "the plot is dimensioned on the ground-floor sheet")

    def test_no_label_collides(self):
        texts = [t for room in self.ops["rooms"] for t in room["texts"]] + self.ops["texts"] + self.ops["site_texts"]
        texts += [part for op in self.ops["dims"] for part in D.expand_dim(op, self.paper) if part["op"] == "text"]
        boxes = [(t, D._text_box(t, self.paper)) for t in texts]
        new = [(t, b) for t, b in boxes if t.get("role") == "site_parking"]
        plot_texts = {op["text"] for op in self.ops["dims"] if op["chain"] == "plot"}
        new += [(t, b) for t, b in boxes if t["layer"] == "A-ANNO-DIMS" and t["text"] in plot_texts]
        self.assertEqual(len(new), 4)
        for text, box in new:
            for other, other_box in boxes:
                if other is text:
                    continue
                self.assertFalse(boxes_overlap(box, other_box), (text["text"], other["text"]))


class RoofStairHeads(OwnerVilla):
    """J3-8: the two stairs that reach the roof arrive on the roof sheet."""

    def test_the_roof_sheet_draws_both_stair_heads(self):
        arrivals = [s for s in self.roof["stairs"] if s.get("arrival") == "roof"]
        self.assertEqual(sorted(s["room_id"] for s in arrivals), ["level_0_stair_ne", "level_0_stair_w"])
        for stair in arrivals:
            self.assertEqual(stair["role"], "down")
            self.assertEqual([a["label"] for a in stair["arrows"]], ["نزول"])
            self.assertGreater(len(stair["solid"]), 10, "the flights and landing in outline")
            room = next(r for r in self.model["floors"]["level_0"]["rooms"] if r["id"] == stair["room_id"])
            x, z, w, d = room["rect"]
            for seg in stair["solid"]:
                for px, pz in seg:
                    self.assertTrue(x - 1e-6 <= px <= x + w + 1e-6 and z - 1e-6 <= pz <= z + d + 1e-6)
        self.assertEqual(svg_texts(self.roof_svg, "A-FLOR-STRS").count("نزول"), 2)
        self.assertEqual(self.roof_receipt["drafting"]["counts"]["stairs"], 2)

    def test_the_roof_deck_is_still_one_space(self):
        names = svg_texts(self.roof_svg, "A-FLOR-IDEN")
        self.assertEqual(names, ["سطح"], "#281: the deck is named once")

    def test_only_a_stair_that_reaches_the_roof_arrives(self):
        model = owner_villa()
        for room in model["floors"]["level_0"]["rooms"]:
            if room["id"] == "level_0_stair_w":
                for obj in room["objects"]:
                    obj["h"] = min(obj["h"], 1.9)          # its flights stop short of the roof
        ws, rev = approved(model)
        p = project(rev, 1)
        roof = D.level_drafting(rev.model, 1, p["primitives"], p["source_map"])
        self.assertEqual([s["room_id"] for s in roof["stairs"]], ["level_0_stair_ne"])
        stated = owner_villa()
        for room in stated["floors"]["level_0"]["rooms"]:
            if room["role"] == "stairs":
                room["objects"] = []
                room["stair"] = {"to": "roof"} if room["id"] == "level_0_stair_w" else {}
        ws, rev = approved(stated)
        p = project(rev, 1)
        roof = D.level_drafting(rev.model, 1, p["primitives"], p["source_map"])
        self.assertEqual([s["room_id"] for s in roof["stairs"]], ["level_0_stair_w"], "a stair that says so")

    def test_the_ground_floor_and_the_3d_are_unchanged(self):
        self.assertEqual([s["role"] for s in self.ground["stairs"]], ["none", "none"])
        self.assertFalse([n for n in self.gltf["nodes"] if "|stair_room|" in n["name"]],
                         "the approved 3D builds the designer's own stair parts, no second stair")


if __name__ == "__main__":
    unittest.main(verbosity=2)
