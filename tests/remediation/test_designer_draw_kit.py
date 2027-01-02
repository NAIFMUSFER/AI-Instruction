"""The designer's drawing kit: every drawing and the model from building.json alone.

Owner 2026-12-04: «حاول تشوف حل لسرعة البناء: كان من ربع ساعة إلى نص ساعة وأكثر».
In 27 live designs the designer wrote its own drawing program each time, 48 to
196 KB of Python a session, and that writing was most of a design's time.
acs_designer_draw.py is that program written once. These tests draw the pilot
villa (three storeys) and the live warehouse (one storey) and read back what
was drawn: the files the designer must deliver, ACS's own check of them
(acs_drawing_text.check_outputs), the PDF sheets, the DXF layers and blocks,
the model's nodes and cameras, each room's clear size, and the command line the
designer runs. Measured on the pilot villa (21.2 min, USD 6.11, against 32.9
min, USD 8.96 without it), the owner made the kit every design's default on
2026-12-06 («موافق على الاثنين ما دام مافيه جودة اقل»): a session told not to use
it (start(draw_kit=False)) gets the usual designer, its prompt and its files as
they were. Offline: no provider call.
"""
from __future__ import annotations

import collections
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

sys.path.insert(0, str(HERE))

import acs_agent_designer as D  # noqa: E402
import acs_designer_draw as K  # noqa: E402
import acs_drawing_text as TEXT  # noqa: E402
import acs_report_facts as RF  # noqa: E402
from test_agent_designer import FakeAPI  # noqa: E402

FIXTURES = HERE / "fixtures" / "designer"
NEEDED = ("numpy", "matplotlib", "ezdxf", "pypdf", "PIL", "arabic_reshaper", "bidi")
ABSENT = [name for name in NEEDED if importlib.util.find_spec(name) is None]
# CI job «1 · Python contracts» installs the sandbox's packages and sets this:
# there a missing package fails instead of skipping.
REQUIRED = os.environ.get("ACS_REQUIRE_MATPLOTLIB") == "1"
drawn = unittest.skipIf(bool(ABSENT) and not REQUIRED, "the sandbox's drawing packages are not installed: "
                        + ", ".join(ABSENT))
A3_PT = (420 / 25.4 * 72, 297 / 25.4 * 72)


def fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def tiny(rooms, levels=None, floors=None, **more):
    """A small building: one storey of ``rooms`` unless levels and floors are given."""
    building = {"meta": {"type": "residential", "name": "اختبار"}, "wall_t": 0.2, "floor_height": 3.2,
                "site": {"w": 20, "d": 20},
                "levels": levels or [{"id": "L0", "index": 0, "template": "g"}],
                "floors": floors or {"g": {"rooms": rooms}}}
    building.update(more)
    return building


def pair(doors=(), windows=(), other=()):
    """Two rooms side by side, 4 × 4 m each on their wall lines; ``doors`` and
    ``windows`` belong to the west one, ``other`` are the east one's doors."""
    return [{"id": "a", "name": "غرفة", "role": "bedroom", "rect": [2, 2, 4, 4], "doors": list(doors),
             "windows": list(windows)},
            {"id": "b", "name": "الصالة", "role": "living", "rect": [6, 2, 4, 4], "doors": list(other)}]


def block_of(building, name="FLOOR_L0"):
    """The entities of one block of the DXF drawn for ``building``."""
    import ezdxf
    folder = tempfile.mkdtemp(prefix="acs-kit-")
    try:
        path = os.path.join(folder, "plans.dxf")
        K.write_dxf(K.Design(building), path)
        return list(ezdxf.readfile(path).blocks[name])
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def kinds(entities, layer):
    return collections.Counter(e.dxftype() for e in entities if e.dxf.layer == layer)


def texts(entities, layer=None):
    return [e.dxf.text for e in entities if e.dxftype() == "TEXT" and layer in (None, e.dxf.layer)]


def glb(path):
    """(the JSON of a .glb, its binary chunk), the container checked on the way."""
    raw = Path(path).read_bytes()
    magic, version, total = struct.unpack("<III", raw[:12])
    assert (magic, version, total) == (0x46546C67, 2, len(raw)), "a glTF 2 binary of the length it states"
    size, kind = struct.unpack("<II", raw[12:20])
    assert kind == 0x4E4F534A, "the first chunk is JSON"
    doc = json.loads(raw[20:20 + size].decode("utf-8"))
    length, kind = struct.unpack("<II", raw[20 + size:28 + size])
    assert kind == 0x004E4942 and 28 + size + length == len(raw), "the second chunk is the binary, to the end"
    return doc, raw[28 + size:]


class ConceptColumnsAndOpeningSchedule(unittest.TestCase):
    def test_columns_use_actual_boxes_in_sections_facades_cad_and_ifc(self):
        import acs_plan_ifc_elements as IFC
        room = {"id": "covered", "role": "terrace", "walls": "none", "rect": [2, 2, 7, 6],
                "objects": [{"id": "c", "kind": "column", "x": 1, "z": 3, "w": .4, "d": .5, "h": 3.0,
                             "count": 3, "pitch": 2, "dir": "x"}]}
        b = tiny([room], wall_h=3.0)
        b["meta"]["acs_item_anchor"] = "centre"
        design = K.Design(b)
        model = K.build_model(design)
        columns = [box for box in model.boxes if box[1] == "column"]
        self.assertEqual(len(columns), 3)
        self.assertEqual(len([f for f in K.facade_faces(design, model, "S") if f[1] == "wall"]), 3)
        self.assertTrue(any(any(box[2 if c["line"] == "x" else 4] <= c["at"] <= box[5 if c["line"] == "x" else 7]
                                for box in columns) for c in K.section_cuts(design)))
        ifc = IFC._columns([room], "bld.flr_0", {}, 3.0, b["meta"])
        self.assertEqual(len(ifc), 3)
        losses = []
        unmeasured = dict(room, objects=[{"id": "missing-position", "kind": "column"}])
        self.assertEqual(IFC._columns([unmeasured], "bld.flr_0", {}, 3.0, b["meta"], losses), [])
        self.assertIn("missing-position", losses[0]["message"])
        for geom, col in zip(columns, ifc):
            self.assertAlmostEqual(col["cx"], (geom[2] + geom[5]) / 2)
            self.assertAlmostEqual(col["cz"], (geom[4] + geom[7]) / 2)
            self.assertEqual((col["base"], col["h"]), (0.0, 3.0))
        if not ABSENT:
            self.assertEqual(kinds(block_of(b), "A-COLS")["LWPOLYLINE"], 3)
            from unittest.mock import patch
            original = K.Sheet.box
            calls = []
            def spy(sheet, *args, **kw):
                calls.append((args, kw))
                return original(sheet, *args, **kw)
            with patch.object(K.Sheet, "box", spy):
                sheet = K.section_sheet(design, {"line": "z", "at": 5, "letter": "أ"}, "A-201")
            cuts = [v for v, style in calls if style.get("fill") == K.POCHE and abs(v[3] - v[1] - 3) < 1e-6]
            self.assertEqual(len(cuts), 3)
            sheet.fig.clear()

    @drawn
    def test_declared_facade_appearance_preserves_geometry_and_old_defaults(self):
        import copy
        b = tiny(pair(windows=[{"id": "outside", "edge": "N", "offset": 2, "width": 1.5},
                               {"id": "inside", "edge": "E", "offset": 2, "width": 1.0}]))
        # A name or unsupported declaration is not authority to change material.
        b["meta"]["name"] = "اختبار واجهة حجر فاتح وزجاج مظلل"
        plain = K.Design(copy.deepcopy(b))
        unknown = copy.deepcopy(b)
        unknown["meta"][K.FACADE_APPEARANCE_KEY] = {"primary": "invented", "glass": ["tinted"]}
        unknown = K.Design(unknown)
        self.assertEqual(plain.appearance, unknown.appearance)
        b["meta"][K.FACADE_APPEARANCE_KEY] = {"primary": "stone_light", "glass": "tinted"}
        stated = K.Design(b)
        base, model = K.build_model(plain), K.build_model(stated)
        self.assertEqual([(a, {"facade_glass": "glass", "facade_wall": "wall_ext"}.get(m, m), *rest) for a,m,*rest in model.boxes], base.boxes)
        self.assertEqual(model.color("facade_wall"), K.FACADE_PRIMARY["stone_light"][0])
        self.assertEqual(model.color("wall_int"), base.color("wall_int"))
        self.assertEqual(len([box for box in model.boxes if box[1] == "facade_glass"]), 1)
        self.assertEqual(len([box for box in model.boxes if box[1] == "glass"]), 1)
        faces = K.facade_faces(stated, model, "N")
        self.assertIn("facade_wall", {f[1] for f in faces})
        self.assertIn("facade_glass", {f[1] for f in faces})
        sheet = K.facade_sheet(stated, model, "N", "A-301")
        self.assertTrue(any("مظهر عرضي معلن" in note and "حجر فاتح" in note and "زجاج مظلل" in note for note in sheet.notes))
        sheet.fig.clear()
        with tempfile.TemporaryDirectory() as td:
            paths = [Path(td, n + ".glb") for n in ("base", "unknown", "declared")]
            for d, mod, path in zip((plain, unknown, stated), (base, K.build_model(unknown), model), paths):
                K.write_glb(d, mod, str(path))
            self.assertEqual(paths[0].read_bytes(), paths[1].read_bytes(), "invalid declaration cannot change GLB")
            doc, _ = glb(paths[2])
            mats = {m["name"]: m for m in doc["materials"]}
            self.assertEqual(mats["facade_wall"]["pbrMetallicRoughness"]["baseColorFactor"], list(model.color("facade_wall")))
            self.assertEqual(mats["facade_glass"]["pbrMetallicRoughness"]["baseColorFactor"], list(model.color("facade_glass")))
            self.assertEqual(mats["facade_glass"]["extras"], {"acs_visual_only": True, "acs_facade_appearance": "tinted"})
            self.assertNotIn("extras", mats["wall_int"])

    def test_opening_schedule_uses_drawn_twins_once_and_marks_defaults(self):
        b = tiny(pair(doors=[{"id": "d", "edge": "E", "offset": 2, "width": 1, "height": 2.2}],
                      windows=[{"id": "w", "edge": "N", "offset": 2, "width": 1.5}],
                      other=[{"id": "d_twin", "edge": "W", "offset": 2, "width": 1, "height": 2.2}]))
        rows = K.opening_schedule(K.Design(b))
        self.assertEqual(len(rows), 2)
        door, window = rows
        self.assertEqual((door["kind"], door["width"], door["height"], door["sill"]), ("door", 1, 2.2, 0))
        self.assertFalse(door["assumed_height"])
        self.assertAlmostEqual(window["height"], 1.4)
        self.assertTrue(window["assumed_height"] and window["assumed_sill"])


class RoomLocalItems(unittest.TestCase):
    def setUp(self):
        rooms = pair()
        self.room = rooms[0]
        self.room["furniture"] = [{"x": 2, "z": 1.5, "w": 2, "d": 1, "h": 0.75, "kind": "table"}]
        self.room["racks"] = [{"x": 1, "z": 3, "w": 1.5, "d": 0.5}]
        self.b = tiny(rooms)
        self.b["meta"]["acs_item_anchor"] = "centre"
        self.design = K.Design(self.b)
        self.floor = self.design.floor(self.design.levels[0])

    def test_swing_is_a_quarter_circle_and_respects_door_side(self):
        def door(**said):
            self.room["doors"] = [dict({"id": "d", "edge": "N", "offset": 1.0, "width": 1.0}, **said)]
            design = K.Design(self.b)
            return next(o for o in design.floor(design.levels[0]).openings if o["kind"] == "door")
        o = door()
        self.assertTrue(K.crosses_swing((2.6, 2.2, .2, .2), o, .2))
        self.assertFalse(K.crosses_swing((3.3, 2.9, .2, .2), o, .2))
        self.assertFalse(K.crosses_swing((2.6, 1.5, .2, .2), o, .2))
        o = door(swing_into="out")
        self.assertTrue(K.crosses_swing((2.6, 1.5, .2, .2), o, .2))
        o = door(swing_into="out", kind="sliding")
        self.assertFalse(K.crosses_swing((2.6, 1.5, .2, .2), o, .2))

    def test_objects_report_the_same_swing_as_furniture(self):
        from unittest.mock import Mock
        self.room["doors"] = [{"id": "door", "edge": "N", "offset": 1.0, "width": 1.0}]
        self.room["objects"] = [{"kind": "chair", "x": .7, "z": .35, "w": .2, "d": .2, "h": .8}]
        for sliding in (False, True):
            if sliding:
                self.room["doors"][0]["kind"] = "sliding"
            sheet = Mock()
            sheet.notes = []
            design = K.Design(self.b)
            K.nested_items(sheet, design.floor(design.levels[0]))
            self.assertEqual(bool(sheet.notes), not sliding)
            self.assertEqual(sum(c.kwargs["edge"] == K.RED for c in sheet.box.call_args_list), int(not sliding))

    def test_a_rug_in_a_doors_way_is_not_drawn_as_a_clash(self):
        from unittest.mock import Mock
        self.room["doors"] = [{"id": "door", "edge": "N", "offset": 1.0, "width": 1.0}]
        self.room["objects"] = [{"kind": "rug", "x": .7, "z": .35, "w": .2, "d": .2, "h": .02}]
        sheet, design = Mock(notes=[]), K.Design(self.b)
        K.nested_items(sheet, design.floor(design.levels[0]))
        self.assertEqual(sheet.notes, [])

    def test_circle_uses_its_given_bounds_in_all_drawings(self):
        import math
        feature = {"kind": "paving", "rect": [2, 4, 5, 5], "shape": "circle"}
        form, pts = K._feature_shape(feature)
        self.assertEqual(form, "poly")
        self.assertGreater(len(pts), 24)
        for x, z in pts:
            self.assertAlmostEqual(math.hypot(x - 4.5, z - 6.5), 2.5)
        self.assertEqual(K._feature_shape(dict(feature, rect=[2, 4, 5, 7]))[0], "rect")
        self.assertEqual(K._feature_shape(dict(feature, shape="square"))[0], "rect")

    def test_shared_world_boxes_and_plan(self):
        from unittest.mock import Mock
        sheet = Mock()
        K.nested_items(sheet, self.floor)
        self.assertEqual([c.args for c in sheet.box.call_args_list], [(3, 5, 4.5, 5.5), (3, 3, 5, 4)])
        model = K.build_model(self.design)
        self.assertTrue(any(b[1] == "furn" and b[2:3] == (3,) and b[4:6] == (3, 5) and b[7] == 4
                            for b in model.boxes))
        self.assertTrue(any(b[1] == "rack" and b[2] == 3 and b[4] == 5 for b in model.boxes))

    def test_corners_absolute_rect_rotation_and_invalid(self):
        items = self.room["furniture"]
        items.extend([{"rect": [2.5, 2.5, 1, 1]}, None, {"x": 3, "z": 2}, dict(items[0], x=90)])
        boxes = lambda: [box for _, box in K.item_boxes(self.floor, self.room, "furniture")]
        items[0]["rot"] = 90
        self.assertEqual(boxes(), [(3.5, 2.5, 1, 2), (2.5, 2.5, 1, 1)])
        items[0].pop("rot")
        self.b["meta"].pop("acs_item_anchor")
        self.assertEqual(boxes(), [(4, 3.5, 2, 1), (2.5, 2.5, 1, 1)])

    @drawn
    def test_dxf_uses_same_geometry_on_separate_layers(self):
        entities = block_of(self.b)
        for layer, start in (("A-FURN", (3, -3)), ("A-EQPM", (3, -5))):
            item, = [e for e in entities if e.dxf.layer == layer]
            self.assertEqual(tuple(item[0][:2]), start)


class Packages(unittest.TestCase):
    def test_a_stair_a_lift_and_a_shaft_are_the_ones_the_review_reads(self):
        """«production» holds «duct» and was tinted as a shaft; «الدرج» with no use was not (26 Dec 2026)."""
        tint = {}
        for name, role in (("صالة الإنتاج", "production"), ("المنور", "duct_shaft"), ("الدرج", "other"), ("المصعد", "elevator"),
                           ("بهو المصعد", "lift_lobby")):
            design = K.Design(tiny([dict(pair()[0], name=name, role=role)]))
            floor = design.floor(design.levels[0])
            tint[role] = K.room_fill(floor, floor.rooms[0])
        self.assertEqual({r for r, fill in tint.items() if fill == K.FILLS["core"]}, {"duct_shaft", "other", "elevator"}, tint)

    def test_where_drawings_are_checked_every_package_is_installed(self):
        if REQUIRED:
            self.assertEqual(ABSENT, [], "ACS_REQUIRE_MATPLOTLIB=1 and the drawing kit cannot draw")

    def test_importing_the_kit_loads_no_drawing_package(self):
        # The file sits beside the server's modules: importing it must stay cheap.
        code = ("import sys; sys.path.insert(0, %r); import acs_designer_draw; "
                "print(sorted(m for m in ('numpy', 'matplotlib', 'ezdxf') if m in sys.modules))" % str(ROOT))
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
        self.assertEqual((out.returncode, out.stdout.strip()), (0, "[]"), out.stderr[-600:])


class Drawn(unittest.TestCase):
    """One design drawn once for a whole class."""
    FIXTURE = None

    @classmethod
    def setUpClass(cls):
        cls.out = tempfile.mkdtemp(prefix="acs-kit-")
        cls.building = fixture(cls.FIXTURE)
        Path(cls.out, "building.json").write_text(json.dumps(cls.building, ensure_ascii=False), encoding="utf-8")
        cls.result = K.draw(cls.out)
        cls.design = K.Design(cls.building)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out, ignore_errors=True)

    def path(self, name):
        return os.path.join(self.out, name)

    def dxf(self):
        import ezdxf
        return ezdxf.readfile(self.path("plans.dxf"))


@drawn
class TheVilla(Drawn):
    FIXTURE = "villa_pilot.building"

    def test_every_file_the_designer_must_deliver_is_drawn(self):
        self.assertEqual(self.result["files"], [
            "plans.pdf", "plans.dxf", "model.glb", "renders/site_plan.png", "renders/plan_L0.png",
            "renders/plan_L1.png", "renders/plan_L2.png", "renders/section_1.png", "renders/section_2.png",
            "renders/elevation_N.png", "renders/elevation_E.png", "renders/elevation_S.png", "renders/elevation_W.png",
            "renders/opening_schedule_1.png", "renders/opening_schedule_2.png", "renders/opening_schedule_3.png",
            "renders/view_1.png", "renders/view_2.png", "renders/view_3.png"])
        for name in self.result["files"]:
            self.assertGreater(os.path.getsize(self.path(name)), 2000, name)
        self.assertEqual(self.result["openings_not_drawn"], [])

    def test_acs_own_check_of_the_drawings_finds_nothing(self):
        # What the designer runs before it finishes, and what the server reads the PDF with.
        report = TEXT.check_outputs(self.out)
        self.assertEqual((report["blocking"], report["advisory"]), ([], []))

    def test_the_pdf_is_a3_sheets_site_plans_sections_then_facades_each_stamped(self):
        from pypdf import PdfReader
        pages = PdfReader(self.path("plans.pdf")).pages
        self.assertEqual(self.result["sheets"], ["site_plan", "plan_L0", "plan_L1", "plan_L2", "section_1", "section_2",
                                                 "elevation_N", "elevation_E", "elevation_S", "elevation_W",
                                                 "opening_schedule_1", "opening_schedule_2", "opening_schedule_3"])
        self.assertEqual(len(pages), len(self.result["sheets"]))
        for page in pages:
            self.assertAlmostEqual(float(page.mediabox.width), A3_PT[0], delta=0.5)
            self.assertAlmostEqual(float(page.mediabox.height), A3_PT[1], delta=0.5)
            self.assertIn(K.STAMP_EN, page.extract_text())
        report = TEXT.pdf_report(self.path("plans.pdf"))
        self.assertEqual((report["problems"], report["missing"]), ([], 0))
        self.assertTrue(TEXT.name_drawn("تصميم مبدئي للدراسة", report["words"]), "the Arabic stamp is text")
        self.assertTrue(any("مقطع" in RF.plain(word) for word in report["words"]), "a sheet is named a section")
        for name in K.FACADE_NAMES.values():
            self.assertTrue(TEXT.name_drawn(name, report["words"]), name)

    def test_round5_the_title_strip_names_the_studio_in_arabic(self):
        # Round 5: the strip's head line read «ACS · AI Construction Studio» to an owner who
        # reads Arabic. It names the studio in Arabic; only the brand keeps its letters. The
        # small English stamp under the Arabic one stays: the designer's prompt promises it.
        from pypdf import PdfReader
        self.assertEqual(K.BRAND_AR, "ACS Cube · استوديو البناء")
        self.assertLess(K.text_width(K.BRAND_AR, 1.9), K.STRIP_MM - 8, "the printed brand fits the title strip")
        pdf = PdfReader(self.path("plans.pdf"))
        self.assertEqual(pdf.metadata.creator, "ACS Cube")
        text = "".join(page.extract_text() for page in pdf.pages)
        self.assertNotIn("AI Construction Studio", text)
        self.assertNotIn("Construction Studio", text)
        report = TEXT.pdf_report(self.path("plans.pdf"))
        self.assertTrue(TEXT.name_drawn("استوديو البناء", report["words"]), "the studio's Arabic name is text")

    def test_the_pictures_have_the_sizes_the_page_shows(self):
        from PIL import Image
        for name in self.result["files"]:
            if not name.endswith(".png"):
                continue
            with Image.open(self.path(name)) as image:
                size = image.size
            if "/view_" in name:
                self.assertEqual(size, K.VIEW_PX, name)
            else:
                self.assertEqual(size[0], K.PNG_WIDTH_PX, name)
                self.assertAlmostEqual(size[0] / size[1], 420 / 297, delta=0.01, msg=name)

    def test_the_dxf_is_r2018_in_metres_with_the_layers_and_a_block_a_floor(self):
        doc = self.dxf()
        self.assertEqual((doc.dxfversion, doc.units), ("AC1032", 6))
        self.assertLessEqual({name for name, _ in K.DXF_LAYERS}, {layer.dxf.name for layer in doc.layers})
        placed = [(e.dxf.name, e.dxf.insert.x) for e in doc.modelspace().query("INSERT")]
        self.assertEqual([name for name, _ in placed], ["SITE", "FLOOR_L0", "FLOOR_L1", "FLOOR_L2"])
        self.assertEqual(self.result["dxf_blocks"], [name for name, _ in placed])
        plot_w = self.design.plot[2] - self.design.plot[0]
        for (_, x0), (_, x1) in zip(placed, placed[1:]):
            self.assertAlmostEqual(x1 - x0, plot_w + K.DXF_GAP_M, places=6, msg="side by side, never one on another")
        self.assertEqual(len(doc.audit().errors), 0)

    def test_each_floor_block_draws_its_walls_openings_names_and_stamp(self):
        doc = self.dxf()
        for level in self.design.levels:
            floor, block = self.design.floor(level), list(doc.blocks["FLOOR_" + level["node"]])
            walls = [e for e in block if e.dxf.layer == "A-WALL"]
            self.assertEqual(len(walls), len(floor.wall_rects()))
            self.assertTrue(all(e.dxftype() == "LWPOLYLINE" and e.closed for e in walls))
            self.assertEqual(kinds(block, "A-GLAZ")["LINE"], 3 * sum(o["kind"] == "window" for o in floor.openings))
            names = texts(block, "A-AREA-IDEN")
            for room in floor.rooms:
                self.assertIn(K.room_name(room), names)
            stamp = texts(block, "A-ANNO-TEXT")
            self.assertIn(K.STAMP_AR, stamp)
            self.assertIn(K.STAMP_EN, stamp)
            self.assertTrue(any(level["name"] in line and "منسوب" in line for line in stamp), stamp)

    def test_each_room_is_labelled_with_its_clear_size(self):
        # Owner: a size is the clear one, between the finished inside faces of the walls.
        doc = self.dxf()
        for level in self.design.levels:
            floor = self.design.floor(level)
            sizes = texts(doc.blocks["FLOOR_" + level["node"]], "A-ANNO-DIMS")
            clear = RF.clear_sizes(self.building, floor.rooms)
            for room in floor.rooms:
                clear_w, clear_d = clear[id(room)]
                self.assertIn("%.2f × %.2f" % (clear_w, clear_d), sizes, room.get("id"))
                self.assertLess(clear_w, room["rect"][2])

    def test_a_stair_is_drawn_up_on_the_floors_it_climbs_from_and_down_on_the_last(self):
        """Live 2026-12-07: the DXF's top storey had no stair lines and no «نزول», where the
        PDF and the PNG draw the stair arriving from below (stair_words, one for both)."""
        doc = self.dxf()
        climbs = {level["node"]: bool(self.design.stairs(level)) for level in self.design.levels}
        self.assertEqual(climbs, {"L0": True, "L1": True, "L2": False})
        lines = {}
        for node, climbing in climbs.items():
            block = list(doc.blocks["FLOOR_" + node])
            lines[node] = kinds(block, "A-STAIR")["LINE"]
            self.assertGreater(lines[node], 3, node)
            self.assertEqual(texts(block, "A-STAIR"), ["صعود" if climbing else "نزول"], node)
        self.assertEqual(lines["L2"], lines["L1"], "the flights arriving from L1, as L1 draws them")

    def test_the_model_has_a_node_a_storey_the_roof_the_site_and_named_cameras(self):
        doc, binary = glb(self.path("model.glb"))
        roots = [doc["nodes"][i] for i in doc["scenes"][0]["nodes"]]
        self.assertEqual([n["name"] for n in roots if "camera" not in n], ["L0", "L1", "L2", "ROOF", "SITE"])
        cameras = [n["name"] for n in roots if "camera" in n]
        self.assertEqual(cameras[:2], ["CAM_01_من أعلى", "CAM_02_المدخل"])
        self.assertEqual(cameras[-1], "CAM_%02d_من الخارج" % len(cameras))
        self.assertIn(len(cameras), (4, 5, 6), "two or three cameras stand inside")
        self.assertEqual(cameras, self.result["model"]["cameras"])
        self.assertEqual(len(doc["cameras"]), len(cameras))
        for node in roots:
            if "camera" in node:
                self.assertEqual(len(node["matrix"]), 16)
        self.assertLessEqual({m["name"] for m in doc["materials"]}, set(K.COLORS))
        self.assertEqual(doc["buffers"][0]["byteLength"], len(binary))

    def test_every_mesh_of_the_model_is_whole_and_stands_at_its_storey(self):
        import numpy as np
        doc, binary = glb(self.path("model.glb"))

        def array(index, dtype, width):
            accessor = doc["accessors"][index]
            view = doc["bufferViews"][accessor["bufferView"]]
            self.assertLessEqual(view["byteOffset"] + view["byteLength"], len(binary))
            return np.frombuffer(binary, dtype=dtype, count=accessor["count"] * width,
                                 offset=view["byteOffset"]).reshape(-1, width)

        elevation = {level["node"]: level["elev"] for level in self.design.levels}
        for mesh in doc["meshes"]:
            part = mesh["primitives"][0]
            points = array(part["attributes"]["POSITION"], np.float32, 3)
            normals = array(part["attributes"]["NORMAL"], np.float32, 3)
            index = array(part["indices"], np.uint32, 1)
            self.assertEqual(len(points), len(normals), mesh["name"])
            self.assertEqual(len(index) % 3, 0, mesh["name"])
            self.assertLess(int(index.max()), len(points), mesh["name"])
            self.assertTrue(np.isfinite(points).all(), mesh["name"])
            node = mesh["name"].split("_")[0]
            if node in elevation and "wall" in mesh["name"]:
                self.assertAlmostEqual(float(points[:, 1].min()), elevation[node], places=3, msg=mesh["name"])
                self.assertLessEqual(float(points[:, 1].max()), elevation[node] + self.design.fh + 1e-3, mesh["name"])

    def test_three_views_show_the_building_and_the_third_looks_into_the_ground_floor(self):
        views = self.result["views"]
        self.assertEqual([v["file"] for v in views], ["renders/view_%d.png" % n for n in (1, 2, 3)])
        for view in views:
            self.assertTrue(0.08 < view["covered"] < 0.97, view)
        self.assertIn("السقف مرفوع", views[2]["shows"])
        self.assertLess(views[2]["faces"], views[0]["faces"], "the roof and the storeys above are left out")

    def test_two_sections_cross_each_other(self):
        self.assertEqual(sorted(cut["line"] for cut in self.result["sections"]), ["x", "z"])


class TheFourFacades(unittest.TestCase):
    """25 Dec 2026: a customer asked for the four façades of six flats and the set had none."""
    def setUp(self):
        self.b = tiny(pair())
        room = self.b["floors"]["g"]["rooms"][0]
        x, z, w, d = room["rect"]
        room["windows"] = [{"id": "n", "edge": "N", "offset": 1.0, "width": 0.8, "sill": 1.0, "height": 1.2}]
        room["doors"] = (room.get("doors") or []) + [{"id": "out", "edge": "N", "offset": w - 1.0, "width": 1.0, "height": 2.2}]
        self.window, self.door = x + 1.0, x + w - 1.0
        self.design = K.Design(self.b)
        self.model = K.build_model(self.design)

    def faces(self, edge, part):
        return sorted(f[2:] for f in K.facade_faces(self.design, self.model, edge) if f[1] == part)

    def test_an_opening_stands_where_the_viewer_sees_it(self):
        # From the north the east is on the left: a window near the west end is on the right.
        [glass], [door] = self.faces("N", "glass"), self.faces("N", "door")
        for (u0, v0, u1, v1), at, low, high, wide in ((glass, self.window, 1.0, 2.2, 0.8), (door, self.door, 0.0, 2.2, 1.0)):
            self.assertAlmostEqual((u0 + u1) / 2, -at, places=6)
            self.assertAlmostEqual(u1 - u0, wide, places=6)
            self.assertAlmostEqual(v0, low, places=6)
            self.assertAlmostEqual(v1, high, places=6)
        self.assertGreater(glass[0], door[0])
        for edge in "EW":
            self.assertEqual(self.faces(edge, "door"), [], "a door of the north wall is not on another side")

    def test_the_fence_and_what_stands_in_the_rooms_are_left_out(self):
        self.b["site"] = dict(self.b.get("site") or {}, w=40, d=40, boundary_wall_h=2.4)
        self.b["floors"]["g"]["rooms"][0]["furniture"] = [{"x": 1, "z": 1, "w": 1, "d": 1, "h": 0.7, "kind": "table"}]
        design = K.Design(self.b)
        model = K.build_model(design)
        self.assertTrue(any(b[1] == "boundary" for b in model.boxes) and any(b[1] == "furn" for b in model.boxes))
        box, half = design.box, design.t / 2
        for edge, low, high in (("N", -box[2], -box[0]), ("S", box[0], box[2]), ("E", -box[3], -box[1]), ("W", box[1], box[3])):
            faces = K.facade_faces(design, model, edge)
            self.assertAlmostEqual(min(f[2] for f in faces), low - half, places=6, msg=edge)
            self.assertAlmostEqual(max(f[4] for f in faces), high + half, places=6, msg=edge)
            self.assertLessEqual({f[1] for f in faces}, {"wall", "glass", "door", "roller", "stair"})

    @drawn
    def test_an_open_car_park_has_no_facade_and_keeps_its_other_sheets(self):
        b = tiny([{"id": "p", "name": "مواقف", "role": "parking", "rect": [2, 2, 12, 6], "walls": "none"}])
        with tempfile.TemporaryDirectory(prefix="acs-kit-") as out:
            Path(out, "building.json").write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
            made = K.draw(out, views=False)
            self.assertEqual([n for n in made["files"] if "elevation" in n], [])
            self.assertTrue(Path(out, "plans.pdf").stat().st_size and Path(out, "renders", "plan_L0.png").stat().st_size)

    def test_a_plan_whose_north_is_not_up_names_the_side_it_faces(self):
        self.assertEqual([K.true_side(self.design, e) for e in "NESW"], list("NESW"))
        self.b["meta"]["acs_plan_source"] = {"north": "right"}
        turned = K.Design(self.b)
        self.assertEqual([K.true_side(turned, e) for e in "ESWN"], list("NESW"), "the plan's right side faces north")


@drawn
class TheWarehouse(Drawn):
    FIXTURE = "baiti_warehouse.building"

    def test_one_storey_gives_one_plan_and_no_stair(self):
        self.assertEqual([name for name in self.result["files"] if "/plan_" in name], ["renders/plan_L0.png"])
        self.assertEqual(self.result["dxf_blocks"], ["SITE", "FLOOR_L0"])
        self.assertEqual(self.result["model"]["nodes"], ["L0", "ROOF", "SITE"])
        self.assertEqual(kinds(self.dxf().blocks["FLOOR_L0"], "A-STAIR"), {})

    def test_acs_own_check_of_the_drawings_finds_nothing(self):
        report = TEXT.check_outputs(self.out)
        self.assertEqual((report["blocking"], report["advisory"]), ([], []))

    def test_the_site_block_draws_the_plot_and_what_stands_on_it(self):
        site = list(self.dxf().blocks["SITE"])
        shapes = [f for f in self.design.features if K._feature_shape(f)]
        self.assertGreater(len(shapes), 3)
        self.assertEqual(kinds(site, "A-SITE")["LWPOLYLINE"], len(shapes) + 1 + bool(self.design.setbacks()))
        self.assertIn("%.2f م" % self.design.plot[2], texts(site, "A-ANNO-DIMS"))


@drawn
class OutdoorObjects(unittest.TestCase):
    def test_clear_pool_panel_keeps_the_closed_envelope_and_glb_alpha(self):
        panel = {"kind": "pool_fence", "id": "p", "rect": [1, 8, 5, .09], "h": 1.55}
        def model_and_part(material):
            data = tiny(pair())
            data["site"]["features"] = [dict(panel, material=material)]
            design = K.Design(data)
            model = K.build_model(design)
            parts = [p for p in model.boxes if p[0] == "SITE" and p[2] == 1 and p[4] == 8]
            self.assertEqual(len(parts), 1)
            return design, model, parts[0]
        _, _, wall = model_and_part("زجاج غير شفاف")
        self.assertEqual(wall[1], "boundary")
        design, model, panel_box = model_and_part("زجاج أمان شفاف")
        self.assertEqual(panel_box[1], "clear_glass")
        self.assertEqual(wall[2:], panel_box[2:])
        self.assertAlmostEqual(panel_box[6]-panel_box[3], 1.55)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "panel.glb")
            K.write_glb(design, model, path)
            data, _ = glb(path)
        mesh, = [m for m in data["meshes"] if m["name"] == "SITE_clear_glass"]
        mat = data["materials"][mesh["primitives"][0]["material"]]
        self.assertEqual(mat["alphaMode"], "BLEND")
        self.assertEqual(mat["pbrMetallicRoughness"]["baseColorFactor"][3], K.COLORS["clear_glass"][3])

    def test_clear_panels_show_the_object_behind_and_leave_nearer_objects_alone(self):
        from unittest.mock import patch
        import numpy as np
        from PIL import Image
        def sample(folder, front, back, reverse=False):
            model = K.Model()
            model.box("SITE", front, -1, 0, 2, 1, 2, 2.1)
            model.box("SITE", back, -1, 0, 1, 1, 2, 1.1)
            if reverse:
                model.boxes.reverse()
            path = os.path.join(folder, "test.png")
            K.render_view(model, [0, 1, 5], [0, 1, 0], path)
            with Image.open(path) as im:
                return np.array(im.convert("RGB"), dtype=float)[50, 80]
        with tempfile.TemporaryDirectory() as tmp, patch.object(K, "VIEW_PX", (160, 100)):
            clear = sample(tmp, "clear_glass", "water")
            other = sample(tmp, "clear_glass", "grass")
            self.assertGreater(np.linalg.norm(clear-other), 18)
            self.assertTrue(np.array_equal(clear, sample(tmp, "clear_glass", "water", True)))
            self.assertTrue(np.array_equal(sample(tmp, "boundary", "clear_glass"),
                                           sample(tmp, "boundary", "water")))

    def test_explicit_objects_do_not_become_surfaces_or_boundary_openings(self):
        items = [{"kind": k, "rect": [1 + i, 0, .6, .2], "edge": "N"} for i, k in
                 enumerate(("pool_chair", "pool_door", "garden_light", "gate_fence", "parking_bench"))]
        items.append({"kind": "fence", "rect": [1, 5, 10, .7]})  # larger area than the pool
        for obj in items:
            self.assertEqual(K._feature_style(obj), ("none", None, 0.0))
            self.assertFalse(K._boundary_gate(obj))
        regular = [{"kind": "pool", "rect": [1, 1, 3, 2]}, {"kind": "pool_deck", "rect": [4, 1, 2, 3]}]
        def parts(features):
            data = tiny([{"id": "r", "name": "غرفة", "rect": [3, 7, 5, 4]}])
            data["site"]["features"] = features
            return [box for box in K.build_model(K.Design(data)).boxes if box[0] == "SITE"]
        original = parts(regular)
        self.assertEqual(sum(box[1] == "water" for box in original), 1)
        self.assertTrue(any(box[1] == "deck" for box in original))
        self.assertEqual(parts(regular + items), original)
        data = tiny([{"id": "r", "name": "غرفة", "rect": [3, 7, 5, 4]}])
        data["site"]["features"] = regular + items
        sheet = K.site_sheet(K.Design(data), "1")
        self.assertTrue(any("حدود بعض التجهيزات" in note for note in sheet.notes))


@drawn
class WhatIsDrawn(unittest.TestCase):
    def test_a_kitchen_asked_at_5_75_by_5_50_is_labelled_5_75_by_5_50(self):
        # The owner's example: the rect runs on the wall lines, 0.2 m wider each way.
        rooms = [{"id": "kitchen", "name": "المطبخ", "role": "kitchen", "rect": [2, 2, 5.95, 5.70]}]
        block = block_of(tiny(rooms))
        self.assertIn("5.75 × 5.50", texts(block, "A-ANNO-DIMS"))
        self.assertIn("31.6 م²", texts(block, "A-AREA-IDEN"))
        # Review 94: the overall dimension runs from the outer faces, as on the PDF (5.95 + 0.20),
        # no longer on the wall lines (5.95) as this test once expected.
        self.assertIn("6.15 م", texts(block, "A-ANNO-DIMS"), "the overall dimension is the outer faces'")

    def test_the_overall_dimensions_run_from_the_outer_faces_as_on_the_pdf(self):
        # Review 94: plans.dxf gave a floor's overall size on its wall lines (8.00 × 6.00) where
        # the PDF's plan of the same floor gives it from the outer faces (8.20 × 6.20) and says
        # so. The DXF now gives the PDF's numbers, from face to face, under the same note.
        from unittest.mock import patch
        building = tiny([{"id": "room", "name": "غرفة", "role": "bedroom", "rect": [0, 0, 8, 6]}])
        block = block_of(building)
        dims = texts(block, "A-ANNO-DIMS")
        self.assertIn(K.OUTER_DIMS_NOTE, dims)
        overall = sorted(value for value in dims if value.endswith(" م"))
        self.assertEqual(overall, ["6.20 م", "8.20 م"])
        lines = sorted(round(abs(e.dxf.end.x - e.dxf.start.x) + abs(e.dxf.end.y - e.dxf.start.y), 3)
                       for e in block if e.dxftype() == "LINE" and e.dxf.layer == "A-ANNO-DIMS")
        self.assertEqual(lines, [0.3] * 4 + [6.2, 8.2], "two ticks a line, from outer face to outer face")
        design, on_pdf, dimension = K.Design(building), [], K.Sheet.dimension

        def record(sheet, p0, p1, offset, value, cap=2.0):
            on_pdf.append(value + " م")
            return dimension(sheet, p0, p1, offset, value, cap)

        with patch.object(K.Sheet, "dimension", record):
            sheet = K.plan_sheet(design, design.levels[0], [], "1")
        self.assertEqual(sorted(on_pdf), overall, "the PDF's plan of the same floor")
        self.assertIn(K.OUTER_DIMS_NOTE, sheet.notes)

    def test_a_door_has_a_leaf_and_its_swing(self):
        block = block_of(tiny(pair(doors=[{"id": "d", "edge": "E", "offset": 2.0, "width": 0.9}])))
        self.assertEqual(kinds(block, "A-DOOR"), {"LINE": 3, "ARC": 1})
        arc = next(e for e in block if e.dxftype() == "ARC")
        self.assertAlmostEqual(arc.dxf.radius, 0.9)
        self.assertAlmostEqual((arc.dxf.end_angle - arc.dxf.start_angle) % 360, 90.0)

    def test_a_wide_door_has_two_leaves(self):
        block = block_of(tiny(pair(doors=[{"id": "d", "edge": "E", "offset": 2.0, "width": 1.6}])))
        self.assertEqual(kinds(block, "A-DOOR"), {"LINE": 4, "ARC": 2})
        self.assertEqual({round(e.dxf.radius, 3) for e in block if e.dxftype() == "ARC"}, {0.8})

    def test_an_open_passage_is_two_jambs_and_no_leaf(self):
        for door in ({"id": "d", "edge": "E", "offset": 2.0, "width": 1.2, "leaf": False},
                     {"id": "d", "edge": "E", "offset": 2.0, "width": 1.2, "type": "opening"},
                     {"id": "d", "edge": "E", "offset": 2.0, "width": 3.0}):
            self.assertEqual(kinds(block_of(tiny(pair(doors=[door]))), "A-DOOR"), {"LINE": 2}, door)

    def test_a_sliding_door_is_a_dashed_line_in_its_opening(self):
        block = block_of(tiny(pair(doors=[{"id": "d", "edge": "E", "offset": 2.0, "width": 1.8, "type": "sliding"}])))
        self.assertEqual(kinds(block, "A-DOOR"), {"LINE": 3})
        self.assertEqual([e.dxf.linetype for e in block if e.dxf.layer == "A-DOOR"].count("DASHED"), 1)

    def test_a_dock_is_an_opening_in_its_wall_for_each_door_it_counts(self):
        # Comparison of 24 Dec 2026: a warehouse whose four loading doors were in its rooms' docks
        # lists had them in the 3D and a blank wall on every sheet.
        def hall(docks, doors=()):
            building = tiny([{"id": "recv", "name": "الاستلام", "role": "receiving", "rect": [2, 2, 14, 10], "walls": "full",
                              "docks": list(docks), "doors": list(doors)}])
            building["meta"]["type"] = "warehouse"
            return building
        dock = {"id": "k", "edge": "W", "offset": 2.5, "width": 3.0, "height": 4.2, "count": 2, "pitch": 5.0}
        floor = K.Design(hall([dock])).floor({"index": 0, "template": "g"})
        self.assertEqual([(o["axis"], o["fixed"], o["a"], o["b"], o["head"], o["style"]) for o in floor.openings],
                         [("z", 2.0, 3.0, 6.0, 4.2, "roller"), ("z", 2.0, 8.0, 11.0, 4.2, "roller")])
        self.assertEqual(kinds(block_of(hall([dock])), "A-DOOR"), kinds(block_of(hall([], [
            {"id": str(i), "edge": "W", "offset": at, "width": 3.0, "kind": "roller"} for i, at in enumerate((2.5, 7.5))])), "A-DOOR"))
        # In the room's doors as well: drawn once. And goods doors are no main entrance.
        same = {"id": "d", "edge": "W", "offset": 2.5, "width": 3.0, "height": 4.2, "kind": "roller"}
        self.assertEqual(len(K.Design(hall([dict(dock, count=1)], [same])).floor({"index": 0, "template": "g"}).openings), 1)
        staff = {"id": "p", "edge": "S", "offset": 3.0, "width": 1.0}
        self.assertEqual(K.Design(hall([dock], [staff])).main_entrance()[1]["item"]["id"], "p")

    def test_a_door_listed_on_both_its_rooms_is_one_door(self):
        block = block_of(tiny(pair(doors=[{"id": "d", "edge": "E", "offset": 2.0, "width": 0.9}],
                                   other=[{"id": "d2", "edge": "W", "offset": 2.0, "width": 0.9}])))
        self.assertEqual(kinds(block, "A-DOOR")["ARC"], 1)

    def test_a_window_over_another_on_the_same_wall_is_two_windows(self):
        # Review 93: a high window over a low one, at the same place on the same wall, was
        # dropped as if the one window were listed twice. Their heights apart, both are drawn.
        low = {"id": "low", "edge": "N", "offset": 2.0, "width": 1.0, "sill": 0.5, "height": 0.7}
        high = {"id": "high", "edge": "N", "offset": 2.0, "width": 1.0, "sill": 1.4, "height": 0.7}
        _, floor = only_floor(tiny(pair(windows=[low, high])))
        self.assertEqual([(o["item"]["id"], o["sill"], round(o["head"], 3)) for o in floor.openings],
                         [("low", 0.5, 1.2), ("high", 1.4, 2.1)])
        self.assertEqual(floor.skipped, [])
        self.assertEqual(kinds(block_of(tiny(pair(windows=[low, high]))), "A-GLAZ")["LINE"], 6)

    def test_a_door_listed_on_both_rooms_at_two_heights_is_still_one_door(self):
        # Its two listings overlap in height: the one door, told twice (review 93 keeps this).
        block = block_of(tiny(pair(doors=[{"id": "d", "edge": "E", "offset": 2.0, "width": 0.9, "height": 2.2}],
                                   other=[{"id": "d2", "edge": "W", "offset": 2.0, "width": 0.9}])))
        self.assertEqual(kinds(block, "A-DOOR")["ARC"], 1)

    def test_a_window_is_three_lines_across_the_wall(self):
        block = block_of(tiny(pair(windows=[{"id": "w", "edge": "N", "offset": 2.0, "width": 1.5}])))
        lines = [e for e in block if e.dxf.layer == "A-GLAZ"]
        self.assertEqual(len(lines), 3)
        self.assertEqual(sorted(round(e.dxf.start.y, 3) for e in lines), [-2.1, -2.0, -1.9])
        self.assertEqual({(round(e.dxf.start.x, 3), round(e.dxf.end.x, 3)) for e in lines}, {(3.25, 4.75)})

    def test_an_opening_no_wall_carries_is_told_and_never_drawn(self):
        rooms = pair(doors=[{"id": "far", "edge": "N", "offset": 12.0, "width": 0.9}, {"id": "bare", "width": 0.9}])
        floor = K.Design(tiny(rooms)).floor({"template": "g"})
        self.assertEqual(floor.skipped, [("a", "far", "no wall under its whole width"),
                                         ("a", "bare", "no edge, offset or width")])
        self.assertEqual(floor.openings, [])
        self.assertEqual(kinds(block_of(tiny(rooms)), "A-DOOR"), {})

    def test_a_basement_is_b1_below_l0(self):
        levels = [{"id": "ground", "index": 0, "template": "g"}, {"id": "basement", "index": -1, "template": "b"}]
        floors = {"g": {"rooms": pair()}, "b": {"rooms": pair()}}
        design = K.Design(tiny(None, levels=levels, floors=floors))
        self.assertEqual([(l["node"], l["name"], l["elev"]) for l in design.levels],
                         [("B1", "القبو", -3.2), ("L0", "الدور الأرضي", 0.0)])
        folder = tempfile.mkdtemp(prefix="acs-kit-")
        try:
            self.assertEqual(K.write_dxf(design, os.path.join(folder, "plans.dxf")), ["SITE", "FLOOR_B1", "FLOOR_L0"])
            made = K.write_glb(design, K.build_model(design), os.path.join(folder, "model.glb"))
            self.assertEqual(made["nodes"], ["B1", "L0", "ROOF", "SITE"])
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def test_the_same_building_gives_the_same_model(self):
        folder = tempfile.mkdtemp(prefix="acs-kit-")
        try:
            made = []
            for name in ("one.glb", "two.glb"):
                design = K.Design(fixture("villa_pilot.building"))
                K.write_glb(design, K.build_model(design), os.path.join(folder, name))
                made.append(Path(folder, name).read_bytes())
            self.assertEqual(made[0], made[1])
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def test_a_camera_stands_in_the_room_the_designer_names(self):
        design = K.Design(tiny(pair(doors=[{"id": "d", "edge": "E", "offset": 2.0, "width": 0.9}])))
        model = K.build_model(design, ["a"])
        inside = [(name, eye) for name, eye, _ in model.cameras if name.endswith("_غرفة")]
        self.assertEqual(len(inside), 1, [name for name, _, _ in model.cameras])
        _, (x, y, z) = inside[0]
        self.assertTrue(2 < x < 6 and 2 < z < 6, (x, z))
        self.assertAlmostEqual(y, 1.6, places=2)

    def test_a_stated_section_is_the_one_cut(self):
        design = K.Design(fixture("villa_pilot.building"))
        cuts = K.section_cuts(design, [("z", 12.5)])
        self.assertEqual((cuts[0]["line"], cuts[1]["line"]), ("z", "x"))
        self.assertLessEqual(abs(cuts[0]["at"] - 12.5), 0.9, "moved off a wall line at most")


class TheLightWellStaysOpen(unittest.TestCase):
    """Round 5 (2026-12-07): the designer now names its light well «منور» (role courtyard)
    on every storey. Unnamed it was a hole in the kit's slabs; named it stays one, on the
    model and on the sections, as in ACS's approved 3D (acs_storey_geometry.plate)."""
    WELL = (9.1, 11.8, 10.9, 15.4)      # inside the walls around it (wall_t 0.2)

    def design(self):
        building = fixture("light_well_flats.building")
        for template, floor in building["floors"].items():
            floor["rooms"].append({"id": template + "_light_well", "name": "منور", "role": "courtyard",
                                   "rect": [9.0, 11.7, 2.0, 3.8], "doors": [], "windows": []})
        return K.Design(building)

    def test_no_slab_spans_the_light_well(self):
        x0, z0, x1, z1 = self.WELL
        model = K.build_model(self.design())
        over = sorted({b[0] for b in model.boxes if b[1] == "slab" and b[2] < x1 - 1e-6 and b[5] > x0 + 1e-6
                       and b[4] < z1 - 1e-6 and b[7] > z0 + 1e-6})
        self.assertEqual(over, [])
        self.assertTrue(any(b[1] == "slab" and b[0] == "L1" for b in model.boxes), "the storey's own floor stands")


class TheStairArrivesOnAFloor(unittest.TestCase):
    """Owner 2026-12-10, touring a designer's villa: «في الدرج طلعت بالتجول ما اقدر ادخل
    الدور الاول مافيه مسار». The kit opened the whole stair room in the slab above, so the
    top tread stood 1.26 m below the opening's edge with no floor to step on. The slab now
    opens over the flights, the landing and the well: one riser above the top tread lies
    the storey's floor, and no slab covers a tread."""

    def designs(self):
        from test_designer_deliverables import flats
        out = {name: K.Design(fixture(name + ".building")) for name in ("villa_kit", "villa_pilot", "light_well_flats")}
        out["one flight"] = K.Design(D.normalise_building(flats(stair_rect=(7.5, 16.6, 1.6, 5.4))))
        return out

    @staticmethod
    def slab_at(model, node, x, z):
        return [b for b in model.boxes if b[0] == node and b[1] == "slab"
                and b[2] - 1e-6 <= x <= b[5] + 1e-6 and b[4] - 1e-6 <= z <= b[7] + 1e-6]

    def test_the_top_tread_steps_onto_the_floor_above_and_no_slab_covers_a_tread(self):
        climbed = set()
        for name, design in self.designs().items():
            model = K.build_model(design)
            for level in design.levels:
                upper = design.above(level)
                for room, layout in design.stairs(level):
                    with self.subTest(building=name, storey=level["node"], room=room.get("id")):
                        self.assertIsNotNone(upper, "a stair climbs to a storey")
                        flights = [f for f in layout["flights"] if f["steps"]]
                        u0, u1, top = flights[-1]["steps"][-1]
                        ahead = 1.0 if u1 > u0 else -1.0
                        x, z = K.plan_point(layout, u1 + ahead * 0.15, (flights[-1]["v0"] + flights[-1]["v1"]) / 2)
                        floor = self.slab_at(model, upper["node"], x, z)
                        self.assertTrue(floor, "a floor beyond the top tread")
                        self.assertAlmostEqual(max(b[6] for b in floor) - (level["elev"] + top), layout["each"], places=3,
                                               msg="one riser up from the top tread")
                        for flight in flights:
                            for a, b, _ in flight["steps"]:
                                x, z = K.plan_point(layout, (a + b) / 2, (flight["v0"] + flight["v1"]) / 2)
                                self.assertEqual(self.slab_at(model, upper["node"], x, z), [], "head room over each tread")
                        if layout["landing"]:
                            a, b, _ = layout["landing"]
                            x, z = K.plan_point(layout, (a + b) / 2, (layout["room"][2] + layout["room"][3]) / 2)
                            self.assertEqual(self.slab_at(model, upper["node"], x, z), [], "head room over the landing")
                        climbed.add(len(flights))
        self.assertEqual(climbed, {1, 2}, "a stair of two flights and one of one flight were climbed")


@drawn
class SiteSurfaceLayers(unittest.TestCase):
    def site(self, features):
        data = tiny([{"id": "a", "name": "غرفة", "rect": [15, 15, 4, 4]}])
        data["site"]["features"] = features
        d = K.Design(data)
        model = K.build_model(d)
        return ([b for b in model.boxes if b[:2] == ("SITE", "paving")],
                [p for p in model.tops if p[:2] == ("SITE", "paving")], d.ground)

    def test_extra_tiles_cannot_lift_a_separate_path(self):
        tiles = [{"kind": "paving", "rect": [i % 12, i // 12, 1, 1]} for i in range(144)]
        walk = {"kind": "path", "rect": [12, 0, 0.2, 2]}
        before, _, _ = self.site([walk])
        after, _, y = self.site(tiles + [walk])
        self.assertEqual(len(after), 145)
        self.assertEqual(after[-1], before[0])
        for slab in after:
            self.assertAlmostEqual(slab[6] - y, 0.02)

    def test_an_inset_path_still_shows_against_grass(self):
        garden = {"kind": "garden", "rect": [0, 0, 12, 12]}
        path = {"kind": "path", "rect": [2, 2, 1, 8]}
        slabs, _, y = self.site([path, garden])
        self.assertEqual(len(slabs), 1)
        self.assertGreater(slabs[0][6] - y, K.SITE_STYLE["garden"][2])
        self.assertLessEqual(slabs[0][6] - y, K.SITE_STYLE["garden"][2] + .004001)

    def test_overlapping_markers_are_distinct_and_bounded_even_in_a_dense_stack(self):
        features = [{"kind": "paving", "rect": [1, 1, 8 - i / 20, 8]} for i in range(100)]
        features.append({"kind": "paving", "rect": [2, 2, 2, 2], "shape": "circle"})
        slabs, tops, y = self.site(features)
        heights = [b[6] for b in slabs] + [t[3] for t in tops]
        self.assertEqual(len(heights), 101)
        # GLB vertex coordinates are single precision.
        self.assertEqual(len({struct.pack("<f", h) for h in heights}), len(heights))
        self.assertAlmostEqual(min(heights) - y, 0.02)
        self.assertLessEqual(max(heights) - y, 0.024001)


class LevelApproach(unittest.TestCase):
    def building(self, edge="N"):
        room = {"id": "entry", "name": "مدخل", "role": "entrance", "rect": [6, 6, 8, 8],
                "doors": [{"id": "e1", "edge": edge, "offset": 4.15, "width": 1.2}]}
        def strip(a, b):
            if edge in ("S", "E"):
                a, b = 20 - b, 20 - a
            return [9.35, a, 1.8, b-a] if edge in ("N", "S") else [a, 9.35, b-a, 1.8]

        gate = {"id": "gp", "kind": "gate", "edge": edge, "name": "بوابة المشاة",
                "span": [9.35, 11.15], "rect": strip(0, .2)}
        walk = {"kind": "path", "name": "مسار المشاة المستوي", "rect": strip(.2, 5.9)}
        return tiny([room], site={"w": 20, "d": 20, "boundary_wall": True, "boundary_wall_h": 2.4,
                                  "features": [gate, walk]})

    def paving(self, building):
        return [b[2:] for b in K.build_model(K.Design(building)).boxes if b[:2] == ("SITE", "paving")]

    def test_one_flush_strip_replaces_both_markers_at_all_four_frontages(self):
        for edge, rect in {"N": (9.35, 0, 11.15, 5.9), "S": (9.35, 14.1, 11.15, 20),
                           "W": (0, 9.35, 5.9, 11.15), "E": (14.1, 9.35, 20, 11.15)}.items():
            with self.subTest(edge=edge):
                building = self.building(edge)
                [(x0, base, z0, x1, top, z1)] = self.paving(building)
                self.assertEqual((base, top), (-.15, 0))
                self.assertEqual(tuple(round(v, 4) for v in (x0, z0, x1, z1)), rect)
                self.assertEqual(building, self.building(edge))

    def test_no_invented_grade_at_car_gates_disconnected_paths_or_explicit_levels(self):
        for who, change in [(0, {"name": "بوابة السيارات"}), (1, {"name": "garden path"}),
                            (1, {"rect": [9.35, .2, 1.8, 5.1]}), (1, {"kind": "ramp"}),
                            (1, {"step_free": False}), (1, {"elevation_m": -.08}),
                            (1, {"name": "ممر غير مستوي"}), (1, {"name": "not a level path"})]:
            with self.subTest(change=change):
                building = self.building()
                building["site"]["features"][who].update(change)
                paving = self.paving(building)
                self.assertEqual(len(paving), 2)
                self.assertTrue(all(box[4] < 0 for box in paving))

    def test_measured_step_in_route_is_never_paved_over(self):
        building = self.building()
        building["site"]["features"].append({"kind": "steps", "rect": [9.35, 4, 1.8, .6]})
        self.assertTrue(all(box[4] < 0 for box in self.paving(building)))


class EachStreetItsOwnWidth(unittest.TestCase):
    """Owner 2026-12-08: a land on two streets or more, each with its own width. The site
    sheet labels «شارع عرض W م» per street and the model's asphalt band is that wide; a
    site without street_widths_m keeps one street_width_m for every street, as before."""
    ROOM = [{"id": "a", "name": "غرفة", "role": "bedroom", "rect": [6, 6, 4, 4]}]

    def bands(self, design):
        plot = design.plot
        out = {}
        for b in K.build_model(design).boxes:
            if b[0] == "SITE" and b[1] == "asphalt":
                side = "N" if b[7] <= plot[1] else "S" if b[4] >= plot[3] else "W" if b[5] <= plot[0] else "E"
                out[side] = round(b[7] - b[4] if side in "NS" else b[5] - b[2], 3)
        return out

    def test_each_street_is_its_own_width(self):
        design = K.Design(tiny(self.ROOM, site={"w": 20, "d": 20, "streets": ["S", "E", "N"], "street_width_m": 20,
                                                "street_widths_m": {"E": 12}}))
        self.assertEqual([design.street_width(e) for e in "SENW"], [20.0, 12.0, None, None])
        self.assertEqual(self.bands(design), {"S": 20.0, "E": 12.0, "N": 10.0})

    def test_an_old_site_keeps_one_width_for_every_street(self):
        design = K.Design(tiny(self.ROOM, site={"w": 20, "d": 20, "streets": ["N", "E"], "street_width_m": 16}))
        self.assertEqual([design.street_width(e) for e in "NE"], [16.0, 16.0])
        self.assertEqual(self.bands(design), {"N": 16.0, "E": 16.0})
        listed = K.Design(tiny(self.ROOM, site={"w": 20, "d": 20, "streets": [{"side": "W", "width": 8}, "S"]}))
        self.assertEqual([listed.street_width(e) for e in "WS"], [8.0, None])


@drawn
class TheTopStoreyStairInTheDXF(unittest.TestCase):
    """Live 2026-12-07 (three storeys, two flats a floor): plans.dxf drew the stair of the
    ground and first storeys and nothing in the second's stair room; plans.pdf and its
    PNG draw its flights with «نزول»."""

    def test_the_dxf_draws_what_the_pdf_draws_on_every_storey(self):
        building = fixture("light_well_flats.building")
        design = K.Design(building)
        top = max(design.levels, key=lambda l: l["index"])
        self.assertEqual(design.stairs(top), [], "no stair climbs from the top storey")
        words = {level["node"]: sorted(w for _, w in K.stair_words(design, level, design.floor(level)).values())
                 for level in design.levels}
        self.assertEqual(words, {"L0": ["صعود"], "L1": ["صعود"], "L2": ["نزول"]})
        for level in design.levels:
            block = block_of(building, "FLOOR_" + level["node"])
            with self.subTest(storey=level["node"]):
                self.assertGreater(kinds(block, "A-STAIR")["LINE"], 10)
                self.assertEqual(texts(block, "A-STAIR"), words[level["node"]])


class TheStairIsCountedAsACSDrawsIt(unittest.TestCase):
    """Round 5 (2026-12-07): the kit counted round(rise / 0.17) risers, while ACS's
    sheets and the report's facts round up: a 3.3 m storey had 19 risers of 0.174 m
    on the designer's drawings and 20 of 0.165 m on ACS's. A plain stair object
    (the 3D's straight run) was rounded too, in the compiler and on the sheets."""

    def test_the_kit_the_facts_and_the_sheets_count_the_same_risers(self):
        import copy
        import acs_plan_drafting as DR
        from test_designer_deliverables import flats, warehouse
        tall = warehouse()
        tall["floor_height"] = 3.3
        cases = {"3.3 m": flats(floor_height=3.3), "3.2 m": flats(), "2.8 m": flats(floor_height=2.8),
                 "3.5 m": flats(floor_height=3.5), "tight": flats(stair_rect=(7.5, 16.6, 2.4, 3.6)),
                 "stated": flats(stair={"risers": 18}), "warehouse 3.3 m": tall}
        for name, building in cases.items():
            with self.subTest(building=name):
                model = D.normalise_building(copy.deepcopy(building))
                design = K.Design(model)
                kit = {(layout["risers"], round(layout["each"], 4))
                       for level in design.levels for _, layout in design.stairs(level)}
                facts = {(f["risers"], f["riser_m"]) for f in RF.stair_figures(model)}
                sheets = {(s["risers_total"], round(s["riser_m"], 4))
                          for level in model["levels"] if isinstance(level.get("index"), int)
                          for s in DR.level_drafting(model, level["index"], [], [])["stairs"]
                          if s.get("basis") == "STAIR_ROOM" and not s.get("arrival")}
                self.assertTrue(kit, "the kit draws a stair")
                self.assertEqual(kit, facts)
                self.assertEqual(kit, sheets)
        design = K.Design(D.normalise_building(flats(floor_height=3.3)))
        layout = design.stairs(design.levels[0])[0][1]
        self.assertEqual((layout["risers"], round(layout["each"], 4)), (20, 0.165), "no riser over 0.17 m")
        self.assertEqual(K.stair_layout(design, design.stairs(design.levels[0])[0][0], 3.3)["risers"], 20,
                         "counted the same without the floor's clear sizes")

    def test_a_plain_stair_object_is_rounded_up_in_the_3d_and_on_the_sheets(self):
        import acs_compiler as C
        import acs_plan_drafting as DR

        class Boxes:
            def __init__(self):
                self.parts = []

            def add_box(self, *args, **kw):
                self.parts.append(args)
        for h, steps in ((3.2, 19), (3.3, 20), (3.4, 20), (2.8, 17)):
            with self.subTest(h=h):
                obj = {"id": "s", "kind": "stairs", "x": 2, "z": 2, "w": 1, "d": 4, "h": h}
                bld = Boxes()
                C.build_object(bld, obj, "stairs", 0.0, 0.0, 0.0, "g", "hall", 0)
                self.assertEqual(len(bld.parts) - 2, steps, "the steps, beside the two handrails")
                drawn = DR._object_stair({"id": "hall", "rect": [0, 0, 6, 6]}, obj, 0)
                self.assertEqual((drawn["risers_per_flight"], drawn["box"]["n"]), (steps, steps))
                self.assertLessEqual(h / steps, 0.17 + 1e-9)


class Paper:
    """A sheet without matplotlib, a millimetre a metre: what dimension_chain draws kept."""
    k = 1.0

    def __init__(self):
        self.chains, self.offsets = [], []

    @staticmethod
    def P(u, v):
        return (u, v)

    def chain(self, points, offset, labels, cap=2.0):
        self.chains.append((points, labels))
        self.offsets.append(offset)


def only_floor(building):
    design = K.Design(building)
    return design, design.floor(design.levels[0])


class OnThePlan(unittest.TestCase):
    """Owner 2026-12-06 («موافق على الاثنين ما دام مافيه جودة اقل»): the kit's
    plans gave only the overall dimensions, and in small rooms a name could
    stand on a door's swing. Each plan now carries a string of every room's
    clear size along two faces, and a name keeps clear of the swings."""

    def test_the_south_string_is_each_rooms_clear_size_and_adds_up_to_the_overall(self):
        _, floor = only_floor(tiny(pair()))
        paper, t, own = Paper(), floor.d.t, floor.bounds()
        self.assertTrue(K.dimension_chain(paper, floor, "S"))
        [(points, labels)] = paper.chains
        marks = [round(u, 3) for u, _ in points]
        self.assertEqual(marks, [1.9, 2.1, 5.9, 6.1, 9.9, 10.1], "outer face, each room's inside faces, outer face")
        self.assertEqual(labels, {1: "3.80", 3: "3.80"}, "the clear sizes; the walls between them unlabelled")
        self.assertAlmostEqual(marks[-1] - marks[0], own[2] - own[0] + t, msg="the overall dimension beside it")
        self.assertEqual({round(v, 3) for _, v in points}, {round(own[3] + t / 2, 3)}, "on the south face")

    def test_a_kitchen_asked_at_5_75_reads_5_75_in_the_string(self):
        rooms = [{"id": "kitchen", "name": "المطبخ", "role": "kitchen", "rect": [2, 2, 5.95, 5.70]},
                 {"id": "hall", "name": "الصالة", "role": "living", "rect": [7.95, 2, 4, 5.70]}]
        paper = Paper()
        self.assertTrue(K.dimension_chain(paper, only_floor(tiny(rooms))[1], "S"))
        self.assertEqual(sorted(paper.chains[0][1].values()), ["3.80", "5.75"])

    def test_an_upper_floor_smaller_than_the_one_below_has_its_dimensions_past_its_outline(self):
        # The measured villa (2026-12-06): the ground floor's maid's room stands
        # 1.70 m south of the first floor, and the first floor's strings crossed
        # its dashed outline. They now stand where the ground floor's stand.
        south = {"id": "c", "name": "غرفة الخادمة", "role": "bedroom", "rect": [2, 6, 4, 2]}
        levels = [{"id": "L0", "index": 0, "template": "g"}, {"id": "L1", "index": 1, "template": "f"}]
        design = K.Design(tiny(None, levels=levels, floors={"g": {"rooms": pair() + [south]}, "f": {"rooms": pair()}}))
        ground, upper = (design.floor(level) for level in design.levels)
        for floor, past in ((ground, 0.0), (upper, 2.0)):
            paper = Paper()
            self.assertEqual(K.beyond(paper, floor, "S"), past)
            self.assertEqual(K.beyond(paper, floor, "W"), 0.0)
            self.assertTrue(K.dimension_chain(paper, floor, "S"))
            self.assertEqual(paper.offsets, [-4.5 - past])

    @drawn
    def test_a_dimension_number_stands_on_a_white_ground_that_breaks_the_lines_under_it(self):
        # The measured villa's first floor: section line أ ran through a "4.00".
        sheet = K.Sheet(K.Design(tiny(pair())), "اختبار", 1)
        written = []
        sheet.text = lambda x, y, value, **style: written.append((value, style.get("back")))
        sheet.dimension((10.0, 10.0), (90.0, 10.0), -9.0, "17.20")
        sheet.chain([(10.0, 10.0), (50.0, 10.0), (90.0, 10.0)], -4.5, {0: "4.00", 1: "3.80"})
        self.assertEqual(written, [("17.20", True), ("4.00", True), ("3.80", True)])

    def test_a_face_with_one_room_has_no_string(self):
        paper = Paper()
        self.assertFalse(K.dimension_chain(paper, only_floor(tiny(pair()))[1], "W"))
        self.assertEqual(paper.chains, [])

    def test_a_free_box_is_what_no_obstacle_covers_widest_first(self):
        boxes = K.free_boxes((0.0, 0.0, 4.0, 4.0), [(3.0, 0.0, 4.0, 1.0)])
        self.assertEqual(boxes[:2], [(0.0, 0.0, 3.0, 4.0), (0.0, 1.0, 4.0, 4.0)])
        self.assertEqual(K.free_boxes((0.0, 0.0, 1.0, 1.0), [(0.0, 0.0, 1.0, 0.8)]), [], "none under 0.35 m")

    def test_a_door_swing_is_the_square_its_leaf_sweeps_inside_the_room(self):
        rooms = [{"id": "wc", "name": "حمام", "role": "bathroom", "rect": [2, 2, 1.5, 1.6],
                  "doors": [{"id": "d", "edge": "S", "offset": 0.75, "width": 0.9}]}]
        [swing] = K.swing_boxes(only_floor(tiny(rooms))[1])
        self.assertEqual(tuple(round(v, 3) for v in swing), (2.3, 2.6, 3.2, 3.5))

    @drawn
    def test_the_numbered_key_prints_the_whole_room_name_and_checks_the_visible_suffix(self):
        from matplotlib.backends.backend_pdf import PdfPages
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        # Synthetic 1:200 floor. The last word of the first name used to be
        # cut off in the key, even though there was room for a second line.
        names = ["الحمام الخاص بالغرفة متعددة الأسرة", "الحمام الخاص بالغرفة متعددة الاستخدامات",
                 "خزانة ملابس الضيوف المخصصة للأنشطة الداخلية ومستلزمات الغرف الصغيرة"]
        rooms = [{"id": "r%d" % i, "name": name, "role": "bathroom",
                  "rect": [1 + i * 8, 1 + i * 8, 2.4, 2.7]} for i, name in enumerate(names)]
        rooms.append({"id": "hall", "name": "صالة", "role": "living", "rect": [34, 34, 6, 6]})
        building = tiny(rooms, site={"w": 46, "d": 46})
        d = K.Design(building)
        sheet = K.plan_sheet(d, d.levels[0], [], "A-101")
        self.assertEqual(sheet.scale, 200)
        self.assertEqual([r[1] for r in sheet.key], names)
        self.assertEqual(sheet.key[0][2:], ("2.20 × 2.50", "5.5 م²"))
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            (out / "building.json").write_text(json.dumps(building, ensure_ascii=False), encoding="utf-8")
            renders = out / "renders"
            renders.mkdir()
            sheet.png(renders / "plan_L0.png")
            section = K.section_sheet(d, K.section_cuts(d, [])[0], "A-201")
            section.png(renders / "section_1.png")
            with PdfPages(out / "plans.pdf") as pdf:
                pdf.savefig(sheet.fig)
                pdf.savefig(section.fig)
            report = TEXT.pdf_report(out / "plans.pdf")
            floor = [label for label in report["labels"] if label[0] == 1]
            for name in names:
                self.assertTrue(TEXT.name_drawn(name, floor), name)
            result = TEXT.check_outputs(out)
            self.assertEqual((result["blocking"], result["advisory"]), ([], []))
            # Editing a model after export must still expose a genuinely missing name.
            absent = "الحمام الخاص بالغرفة متعددة الشرفات"
            rooms[0]["name"] = absent
            (out / "building.json").write_text(json.dumps(building, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(TEXT.check_outputs(out)["advisory"],
                             ["room names not found as written in plans.pdf: " + absent])
        canvas = FigureCanvasAgg(sheet.fig)
        canvas.draw()
        strip = [t for t in sheet.ax.texts if t.get_position()[0] > K.FRAME_MM[2] - K.STRIP_MM]
        numbers = [t for t in strip if t.get_color() == K.RED and t.get_text().isdecimal()]
        self.assertEqual([t.get_text() for t in numbers], ["1", "2", "3"])
        top = max(t.get_position()[1] for t in numbers)
        bounds = [t.get_window_extent(canvas.get_renderer()) for t in strip
                  if K.FRAME_MM[1] + 27 < t.get_position()[1] <= top]
        self.assertGreater(len(bounds), 4 * len(names), "the names wrap within the strip")
        self.assertFalse(any(a.overlaps(b) for i, a in enumerate(bounds) for b in bounds[i + 1:]))

    @drawn
    def test_a_rooms_name_keeps_clear_of_its_doors_swing(self):
        # A WC 1.30 x 1.40 clear whose door swings over the middle of the room,
        # where the name used to stand: it stands in the strip the leaf leaves free.
        rooms = [{"id": "wc", "name": "حمام", "role": "bathroom", "rect": [2, 2, 1.5, 1.6],
                  "doors": [{"id": "d", "edge": "S", "offset": 0.75, "width": 0.9}]}]
        design, floor = only_floor(tiny(rooms))
        swings = K.swing_boxes(floor)
        sheet = K.Sheet(design, "اختبار", 1)
        sheet.fit((1.9, 1.9, 3.6, 3.7), pad=(17, 17, 13, 13))
        written = []
        sheet.text = lambda x, y, value, **style: written.append((x, y, value))
        K.label_room(sheet, floor, floor.rooms[0], swings=swings)
        corners = [sheet.P(swings[0][0], swings[0][1]), sheet.P(swings[0][2], swings[0][3])]
        (x0, x1), (y0, y1) = sorted(p[0] for p in corners), sorted(p[1] for p in corners)
        self.assertEqual([value for _, _, value in written], ["حمام", "1.30 × 1.40", "1.8 م²"])
        for x, y, value in written:
            self.assertFalse(x0 < x < x1 and y0 < y < y1, value)


class TheCommandLine(unittest.TestCase):
    def run_kit(self, *args):
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            code = K.main(list(args))
        return code, said.getvalue()

    def folder(self, building=None):
        path = tempfile.mkdtemp(prefix="acs-kit-")
        self.addCleanup(shutil.rmtree, path, True)
        if building is not None:
            Path(path, "building.json").write_text(building if isinstance(building, str) else
                                                   json.dumps(building, ensure_ascii=False), encoding="utf-8")
        return path

    def test_help_names_the_files_and_the_options(self):
        code, said = self.run_kit("--help")
        self.assertEqual(code, 0)
        for word in ("plans.pdf", "plans.dxf", "model.glb", "--section", "--camera"):
            self.assertIn(word, said)

    def test_a_wrong_option_is_refused_before_anything_is_drawn(self):
        for args in (("--section", "y=3"), ("--section", "z=north"), ("--section",), ("--camera",)):
            code, said = self.run_kit(self.folder(), *args)
            self.assertEqual(code, 2, args)
            self.assertTrue(said.startswith("ERROR: "), said)

    def test_a_building_that_cannot_be_drawn_says_why(self):
        for building, why in ((None, "building.json cannot be read"), ("{not json", "building.json cannot be read"),
                              ("[]", "building.json is not an object"), ({"floors": []}, "building.json has no floors"),
                              ({"floors": {"g": {"rooms": [{"id": "a"}]}}}, "building.json has no room with a rect to draw")):
            code, said = self.run_kit(self.folder(building))
            self.assertEqual(code, 1, building)
            self.assertIn("ERROR: " + why, said)
            self.assertNotIn("Drawn.", said)

    @drawn
    def test_run_as_the_sandbox_runs_it_beside_the_modules_it_mounts(self):
        # The sandbox mounts the checks folder read-only and runs the file by its path.
        import acs_agent_designer as AG
        checks, out, elsewhere = self.folder(), self.folder(), self.folder()
        for name in {AG.DRAW_KIT_FILE, *AG.CHECK_FILES, *AG.CHECK_DATA}:
            shutil.copy(ROOT / name, checks)
        rooms = pair(doors=[{"id": "d", "edge": "E", "offset": 2.0, "width": 0.9},
                            {"id": "far", "edge": "N", "offset": 12.0, "width": 0.9}],
                     windows=[{"id": "w", "edge": "N", "offset": 2.0, "width": 1.5}],
                     other=[{"id": "front", "edge": "S", "offset": 2.0, "width": 1.0, "main": True}])
        Path(out, "building.json").write_text(json.dumps(tiny(rooms), ensure_ascii=False), encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        env.update({"PYTHONIOENCODING": "utf-8", "MPLBACKEND": "Agg"})
        ran = subprocess.run([sys.executable, os.path.join(checks, "acs_designer_draw.py"), out, "--camera", "a",
                              "--section", "z=4"], capture_output=True, text=True, encoding="utf-8", cwd=elsewhere,
                             env=env, timeout=300)
        self.assertEqual(ran.returncode, 0, ran.stdout[-800:] + ran.stderr[-800:])
        result = json.loads(ran.stdout[:ran.stdout.rindex("}") + 1])
        self.assertEqual(result["openings_not_drawn"],
                         [{"level": "الدور الأرضي", "room": "a", "opening": "far", "why": "no wall under its whole width"}])
        self.assertIn("NOTE: 1 opening(s) could not be drawn", ran.stdout)
        self.assertTrue(ran.stdout.rstrip().endswith("look at each before you finish."))
        self.assertEqual(result["sections"][0]["line"], "z")
        self.assertIn("CAM_03_غرفة", result["model"]["cameras"])
        for name in result["files"]:
            self.assertTrue(os.path.getsize(os.path.join(out, name)) > 1000, name)
        self.assertEqual(TEXT.check_outputs(out)["blocking"], [])


class ToldToTheDesigner(unittest.TestCase):
    """Every session gets the kit, the README that names it and the agent told
    to run it, unless it is told not to; then it is the usual designer."""

    def setUp(self):
        D._UPLOADED.clear()
        self.api = FakeAPI()

    def start(self, **more):
        out = D.start("فيلا دورين على أرض ٢٠ في ٣٠ متر", "villa", client=self.api.client(), **more)
        return out, self.api.posted("/v1/sessions")[-1]

    def test_every_design_draws_with_the_kit(self):
        self.assertIs(D.DRAW_KIT_DEFAULT, True)
        out, session = self.start()
        self.assertIs(out["draw_kit"], True)
        self.assertEqual(session["metadata"], {"acs": D.PILOT_TAG, "draw_kit": "1"})
        self.assertIn("/acs_checks/" + D.DRAW_KIT_FILE, [r["mount_path"] for r in session["resources"]])
        [agent] = self.api.posted("/v1/agents")
        self.assertEqual((agent["name"], agent["system"]), (D.DRAW_KIT_AGENT_NAME, D.system_prompt(True)))

    def test_told_not_to_the_usual_designer_is_as_it_was(self):
        self.assertIs(D.system_prompt(), D.SYSTEM)
        self.assertIs(D.checks_readme(), D.CHECKS_README)
        self.assertNotIn(D.DRAW_KIT_FILE, D.CHECK_FILES)
        for text in (D.SYSTEM, D.CHECKS_README, D.RUBRIC):
            self.assertNotIn("acs_designer_draw", text)
        out, session = self.start(draw_kit=False)
        self.assertNotIn("draw_kit", out)
        self.assertEqual(session["metadata"], {"acs": D.PILOT_TAG})
        self.assertEqual(sorted(r["mount_path"] for r in session["resources"]),
                         sorted("/acs_checks/" + n for n in ("README.md",) + D.CHECK_FILES + D.CHECK_DATA))
        [agent] = self.api.posted("/v1/agents")
        self.assertEqual((agent["name"], agent["system"]), (D.AGENT_NAME, D.SYSTEM))

    def test_a_session_asked_to_draw_with_the_kit_gets_the_file_and_its_own_agent(self):
        out, session = self.start(draw_kit=True)
        self.assertIs(out["draw_kit"], True)
        self.assertEqual(session["metadata"], {"acs": D.PILOT_TAG, "draw_kit": "1"})
        self.assertEqual(sorted(r["mount_path"] for r in session["resources"]),
                         sorted("/acs_checks/" + n for n in ("README.md", D.DRAW_KIT_FILE) + D.CHECK_FILES + D.CHECK_DATA))
        [agent] = self.api.posted("/v1/agents")
        self.assertEqual((agent["name"], agent["system"]), (D.DRAW_KIT_AGENT_NAME, D.system_prompt(True)))
        self.assertEqual(agent["metadata"]["fingerprint"], D.agent_fingerprint(True))
        self.assertNotEqual(D.agent_fingerprint(True), D.agent_fingerprint())
        [event] = session["initial_events"]
        self.assertEqual(event["rubric"], {"type": "text", "content": D.RUBRIC}, "graded by the same rubric")
        bundle = dict(D.check_bundle(True))
        self.assertEqual(bundle[D.DRAW_KIT_FILE], (ROOT / D.DRAW_KIT_FILE).read_bytes())
        self.assertIn("acs_designer_draw", bundle["README.md"].decode("utf-8"))
        self.assertLessEqual({"acs_report_facts.py", "acs_drawing_text.py"}, set(bundle), "the two modules it reads")

    def test_unsaid_takes_the_default_and_anything_but_true_is_the_usual_designer(self):
        self.assertIs(D.uses_draw_kit(), True)
        self.assertIs(D.uses_draw_kit(None), True)
        self.assertIs(D.uses_draw_kit(True), True)
        for asked in (False, "1", 1, "true"):
            self.assertIs(D.uses_draw_kit(asked), False, asked)

    def test_the_designer_changes_a_file_with_edits_and_never_writes_it_again(self):
        """The measured villa wrote its script 7 times and report.md 4 times,
        whole, with no edit (115k characters): every character written is time."""
        for prompt in (D.SYSTEM, D.system_prompt(True)):
            self.assertIn("change only the\nlines concerned with the edit tool", prompt)
            self.assertIn("never write the whole file again", prompt)
            self.assertIn("bring report.md up to date\n   from it (with edits)", prompt)
            self.assertNotIn("rewrite report.md", prompt)

    def test_the_two_agents_stand_side_by_side_and_neither_is_rewritten(self):
        for kit in (False, True, False, True):
            self.start(draw_kit=kit)
        self.assertEqual([a["name"] for a in self.api.posted("/v1/agents")], [D.AGENT_NAME, D.DRAW_KIT_AGENT_NAME])
        rewritten = [r.url.path for r in self.api.sent if r.method == "POST" and r.url.path.startswith("/v1/agents/")]
        self.assertEqual(rewritten, [], "a design with the kit never changes the usual designer's agent")

    def test_the_kit_prompt_draws_with_one_command_and_keeps_every_other_step(self):
        usual, kit = D.SYSTEM, D.system_prompt(True)
        begin, end = "6. Draw", "7. Look: "
        self.assertEqual(kit[:kit.index(begin)], usual[:usual.index(begin)], "steps 1 to 5 are the same")
        self.assertEqual(kit[kit.index(end):], usual[usual.index(end):], "steps 7 to 9 and the schema are the same")
        step = kit[kit.index(begin):kit.index(end)]
        self.assertIn("python3 %s/acs_designer_draw.py %s" % (D.CHECKS_DIR, D.OUTPUTS_DIR), step)
        self.assertIn("Write no drawing or modelling code of your own", step)
        for told in ("mplot3d", "(trimesh): walls", "pygltflib or by"):
            self.assertIn(told, usual)
            self.assertNotIn(told, step)
        self.assertLess(len(kit), len(usual))

    def test_what_the_prompt_promises_is_what_the_kit_does(self):
        step = D.DRAW_KIT_STEP
        self.assertEqual((K.STAMP_AR, K.STAMP_EN, K.OUTPUTS), (D.STAMP_AR, D.STAMP_EN, D.OUTPUTS_DIR))
        self.assertIn(K.STAMP_AR, step)
        self.assertIn(K.STAMP_EN, step)
        for layer, _ in K.DXF_LAYERS:
            self.assertIn(layer, step)
        for name in ("plans.pdf", "plans.dxf", "model.glb", "renders/site_plan.png", "renders/plan_<floor>.png",
                     "renders/section_1.png", "section_2.png", "renders/elevation_N.png", "renders/view_1.png", "view_3.png",
                     "CAM_01_من أعلى", "CAM_02_المدخل", "CAM_<n>_من الخارج", "ROOF", "SITE", "B1",
                     "--section z=<m>", "--section x=<m>", "--camera <room id>"):
            self.assertIn(name, step)
        for option in ("--section", "--camera"):
            self.assertIn(option, K.__doc__)
        source = (ROOT / D.DRAW_KIT_FILE).read_text(encoding="utf-8")
        for reason in ("no wall under its whole width", "no edge, offset or width"):
            self.assertIn(reason, step)
            self.assertIn('"%s"' % reason, source)
        self.assertIn('"ERROR: "', source)

    def test_the_sandbox_installs_what_the_kit_draws_with(self):
        pinned = {pin.split("==")[0] for pin in D.ENV_PIP}
        self.assertLessEqual({"numpy", "matplotlib", "ezdxf", "arabic-reshaper", "python-bidi", "pillow"}, pinned)

    def test_the_kit_ships_in_the_image_the_server_uploads_it_from(self):
        copied = " ".join(line for line in (ROOT / "Dockerfile").read_text(encoding="utf-8").splitlines()
                          if line.startswith("COPY "))
        self.assertIn(D.DRAW_KIT_FILE, copied)

    def test_the_operator_asks_for_the_kit_on_one_pilot_session(self):
        from unittest.mock import patch
        from fastapi.testclient import TestClient
        import acs_understand_api as API
        token, calls = "t" * 40, []

        def start(brief, title, budget_cents, **more):
            calls.append(more)
            return {"session_id": "sesn_k000000001", "status": "running", "budget_cents": budget_cents}
        with patch.dict(os.environ, {"ACS_DESIGNER_ADMIN_TOKEN": token}), patch.object(D, "start", start):
            http, headers = TestClient(API.app), {"X-ACS-Admin-Token": token}
            for body in ({"brief": "فيلا"}, {"brief": "فيلا", "draw_kit": False}, {"brief": "فيلا", "draw_kit": True}):
                self.assertEqual(http.post("/admin/designer/sessions", json=body, headers=headers).status_code, 200)
            refused = http.post("/admin/designer/sessions", json={"brief": "فيلا", "draw_kit": "yes please"}, headers=headers)
        self.assertEqual(calls, [{"draw_kit": None}, {"draw_kit": None}, {"draw_kit": True}])
        self.assertEqual(refused.status_code, 422)


class AskedForOnOneDesign(unittest.TestCase):
    """Every workspace design draws with the kit (the default, read in
    ToldToTheDesigner). Only the listed accounts (the owner, QA) may also ask
    for it by name, as they did while it was measured; the page never sends the
    field. (start() is replaced here: what it is passed is what is read.)"""
    PROJECT, JOB = "11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222"

    def begin(self, actor, asked):
        from unittest.mock import patch
        import acs_designer_workspace as DW
        seen = {}

        def start(*args, **kwargs):
            seen.update(kwargs)
            return dict({"session_id": "sesn_x0000000000"}, **({"draw_kit": True} if kwargs.get("draw_kit") else {}))
        with patch.object(DW.D, "start", start), \
                patch.dict("os.environ", {"ACS_DESIGNER_USER_IDS": "*,owner-1"}):
            checkpoint = DW.begin(self.PROJECT, self.JOB, "فيلا", client=object(), actor_id=actor,
                                  draw_kit=asked)
        return seen["draw_kit"], checkpoint

    def test_a_listed_account_that_asks_gets_the_kit_and_the_job_remembers_it(self):
        asked, checkpoint = self.begin("owner-1", True)
        self.assertIs(asked, True)
        self.assertEqual(checkpoint, {"kind": "designer", "session_id": "sesn_x0000000000", "draw_kit": True})

    def test_a_listed_account_that_does_not_ask_designs_as_before(self):
        for value in (False, None, "1"):
            asked, checkpoint = self.begin("owner-1", value)
            self.assertIsNone(asked)
            self.assertEqual(checkpoint, {"kind": "designer", "session_id": "sesn_x0000000000"})

    def test_any_other_account_that_asks_designs_as_before(self):
        asked, checkpoint = self.begin("someone-else", True)
        self.assertIsNone(asked)
        self.assertNotIn("draw_kit", checkpoint)

    def test_the_design_command_takes_the_field_only_as_true(self):
        import acs_designer_workspace as DW
        from acs_workspace_service import PlanError
        command = {"action": "design", "job_id": self.JOB, "brief": "فيلا دورين", "expected_head": None, "confirmed": True}
        self.assertNotIn("draw_kit", DW.design_command(dict(command)))
        self.assertIs(DW.design_command(dict(command, draw_kit=True))["draw_kit"], True)
        for value in (False, "true", 1):
            with self.assertRaises(PlanError) as refused:
                DW.design_command(dict(command, draw_kit=value))
            self.assertEqual(refused.exception.code, "INVALID_PLAN_COMMAND")

    def test_the_page_never_asks_for_the_kit(self):
        for path in sorted((ROOT / "public").rglob("*")):
            if path.suffix in (".js", ".mjs", ".html"):
                self.assertNotIn("draw_kit", path.read_text(encoding="utf-8"), path.name)


if __name__ == "__main__":
    unittest.main()
