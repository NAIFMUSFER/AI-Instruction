"""The ground-floor PDF, SVG and DXF sheets draw the plot's pools, gardens, paths and gates.

Owner 2026-11-29: «أضف مسبح» put a pool in the villa's site. The page's plan and
now the approved 3D show it, but the downloaded PDF, SVG and DXF sheets did not.
The sheets read the site through acs_site_features (the twin of siteFeatures() in
the page): pools in light blue with «مسبح w × d م», gardens in green, decks and
paving in their own tones, gates as markers on the plot line, all on the A-SITE-*
layers. A sheet without site features keeps its exact content and hash.
"""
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
sys.path.insert(0, str(ROOT / "tests" / "remediation"))

import acs_drafting_standards as STD  # noqa: E402
import acs_plan_drafting as D  # noqa: E402
from acs_plan_lock_binding import PlanLockWorkspace  # noqa: E402
from acs_plan_projection import project, to_svg  # noqa: E402
from tools.acs_plan_cad_export import export_approved_cad  # noqa: E402
from tools.acs_plan_pdf_export import export_approved_pdf  # noqa: E402

SVG = "{http://www.w3.org/2000/svg}"
# The owner's edited villa (V2): garden, paths, gates (tests/remediation/test_site_features.mjs).
OWNER_SITE = {"w": 20, "d": 25,
              "gates": [{"x": 9, "id": "gate_guest", "edge": "N", "name": "بوابة الضيوف", "width": 1.2},
                        {"x": 15, "id": "gate_car", "edge": "N", "name": "بوابة السيارات", "width": 5.4}],
              "paths": [{"id": "path_guest", "rect": [8.3, 0, 1.4, 6]}],
              "garden": [{"id": "garden_lawn", "name": "الحديقة الخلفية", "rect": [0.2, 18.2, 9.2, 6.6]},
                         {"id": "play_area", "name": "منطقة لعب الأطفال", "rect": [15.4, 18.6, 4.2, 6]},
                         {"id": "pool_1", "kind": "pool", "name": "مسبح", "rect": [9.6, 21.4, 5, 3], "depth_m": 1.4}]}
POOL_LABEL = "مسبح 5 × 3 م"
# The launch villa's site (launch QA round 2, V-102): a pool deck within the back
# garden, a shaded car park on the paved front yard.
LAUNCH_SITE = {"w": 18, "d": 28, "streets": ["S"], "street_width_m": 20, "features": [
    {"id": "garden_back", "kind": "green", "name": "الحديقة الخلفية", "rect": [0, 0, 18, 9.6]},
    {"id": "pool_1", "kind": "pool", "name": "المسبح", "rect": [9.5, 2.5, 6, 3], "depth": 1.4, "basis": "water clear"},
    {"id": "pool_deck", "kind": "deck", "name": "سطح المسبح", "rect": [8.5, 1.5, 8, 5]},
    {"id": "carport_1", "kind": "paving", "name": "موقف مظلل لسيارتين", "rect": [12, 22.5, 5.5, 5.5], "stalls": 2,
     "canopy_h": 2.6},
    {"id": "front_yard", "kind": "paving", "name": "الفناء الأمامي", "rect": [0, 22.2, 18, 5.8]},
    {"id": "gate_car", "kind": "gate", "name": "بوابة السيارات", "edge": "S", "x": 14.75, "width": 5}]}


def verified(_model):
    return {"scopes": {"topology": "PASS", "vertical_circulation": "PASS"}, "issues": []}


def villa(site):
    """A two-storey villa (the delivery fixture's) set 4 m in and 6 m back on the owner's 20 x 25 m plot."""
    def door(i, edge, offset=4):
        return {"id": i, "edge": edge, "offset": offset, "width": 1.2, "height": 2.2, "material": "wood"}
    # FE-1 (2026-12-08): the doorway to the stair room on its floor landing, as in the
    # delivery fixture; mid-wall it opened onto the rising flight (a blocking finding).
    rooms = [{"id": "living", "name": "مجلس العائلة", "role": "living", "rect": [4, 6, 8, 8], "walls": ["N", "S", "W", "E"],
              "doors": [door("entry", "N"), door("core_access", "E", 1.5)],
              "windows": [{"id": "west_window", "edge": "W", "offset": 4, "width": 2, "height": 1.5, "sill": 0.9}]},
             {"id": "stairs", "name": "نواة درج", "role": "stairs", "core_id": "stair_core", "rect": [12, 6, 4, 8],
              "walls": ["N", "S", "W", "E"], "doors": [door("living_access", "W", 1.5)], "windows": []}]
    # The street door is the ground storey's alone: upstairs it opened onto a fall (audit 25 Dec 2026).
    upper = copy.deepcopy(rooms)
    upper[0]["doors"] = upper[0]["doors"][1:]
    return {"meta": {"type": "residential", "name": "Owner site villa"}, "site": copy.deepcopy(site),
            "wall_h": 4.05, "wall_t": 0.2, "floor_height": 3.2,
            "levels": [{"index": 0, "template": "home", "elevation": 0}, {"index": 1, "template": "upper", "elevation": 4.2}],
            "floors": {"home": {"rooms": rooms}, "upper": {"rooms": upper}}}


def approved(model):
    ws = PlanLockWorkspace(verified)
    width = model["site"]["w"]
    rev = ws.propose(model, brief="b %g" % width,
                     requirements=[{"id": "w", "metric": "site_width_m", "expected": float(width),
                                    "source": "requested", "evidence": "%g" % width}],
                     expected_head=None, note="site drawing fixture; no provider call")
    ws.approve(rev.id, expected_head=rev.id, actor_label="site-drawings-test", confirmed=True,
               acknowledge_concept_only=True)
    return ws, rev


def draft_of(model, level=0):
    ws, rev = approved(model)
    p = project(rev, level)
    return D.level_drafting(rev.model, level, p["primitives"], p["source_map"])


class SiteOnTheSheets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = villa(OWNER_SITE)
        cls.before = copy.deepcopy(cls.model)
        cls.ws, cls.rev = approved(cls.model)
        cls.temp = tempfile.TemporaryDirectory()
        out = Path(cls.temp.name)
        cls.svg_receipt = export_approved_cad(cls.ws, cls.rev.id, 0, out / "ground.svg")
        cls.dxf_receipt = export_approved_cad(cls.ws, cls.rev.id, 0, out / "ground.dxf")
        cls.pdf_receipt = export_approved_pdf(cls.ws, cls.rev.id, out / "plans.pdf")
        cls.svg = (out / "ground.svg").read_text(encoding="utf-8")
        cls.dxf_path = out / "ground.dxf"
        cls.pdf_path = out / "plans.pdf"
        cls.sheet = D.sheet_for(cls.rev.model)
        cls.paper = D.Paper(cls.sheet)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_svg_has_the_pool_gardens_path_and_gates(self):
        root = ET.fromstring(self.svg)
        site = root.find("%sg[@data-acs-site='ground-floor']" % SVG)
        self.assertIsNotNone(site)
        features = {(g.get("data-site-feature"), g.get("data-site-id")): g for g in site.findall("%sg" % SVG)}
        self.assertEqual(sorted(features), [("green", "garden_lawn"), ("green", "play_area"),
                                            ("paving", "path_guest"), ("pool", "pool_1")])
        for (kind, sid), rect in (
                (("pool", "pool_1"), [9.6, 21.4, 5, 3]), (("green", "garden_lawn"), [0.2, 18.2, 9.2, 6.6]),
                (("green", "play_area"), [15.4, 18.6, 4.2, 6]), (("paving", "path_guest"), [8.3, 0, 1.4, 6])):
            path = features[(kind, sid)].find("%spath" % SVG)
            self.assertEqual(path.get("class"), STD.SITE_KIND_LAYERS[kind] + " site-area")
            points = [tuple(map(float, xy.split())) for xy in re.findall(r"[ML]([-\d.]+ [-\d.]+)", path.get("d"))]
            x0, y0 = self.paper.to_paper((rect[0], rect[1]))
            x1, y1 = self.paper.to_paper((rect[0] + rect[2], rect[1] + rect[3]))
            self.assertAlmostEqual(min(p[0] for p in points), x0, places=2)
            self.assertAlmostEqual(max(p[0] for p in points), x1, places=2)
            self.assertAlmostEqual(min(p[1] for p in points), y0, places=2)
            self.assertAlmostEqual(max(p[1] for p in points), y1, places=2)
        self.assertEqual(features[("pool", "pool_1")].find("%stitle" % SVG).text, "مسبح")
        style = root.find("%sstyle" % SVG).text
        self.assertIn(".A-SITE-POOL.site-area{fill:#cfe6f5}", style)
        self.assertIn(".A-SITE-PLNT.site-area{fill:#e2eed6}", style)
        gates = site.find("%spath[@class='A-SITE-GATE']" % SVG)
        self.assertIsNotNone(gates, "gates are marked on the plot line")
        texts = {t.text for t in root.iter("%stext" % SVG) if t.get("data-layer") == "A-SITE-IDEN"}
        self.assertTrue({POOL_LABEL, "الحديقة الخلفية", "منطقة لعب الأطفال", "بوابة الضيوف", "بوابة السيارات"} <= texts)
        print("PASS: the SVG draws the pool (light blue, «%s»), both gardens, the path and both gates" % POOL_LABEL)

    def test_dxf_has_them_on_their_own_layers(self):
        import ezdxf
        doc = ezdxf.readfile(self.dxf_path)
        msp = doc.modelspace()
        self.assertFalse(doc.audit().has_errors)
        for name, spec in STD.SITE_LAYERS.items():
            self.assertEqual(doc.layers.get(name).dxf.color, spec["aci"])
        pool = list(msp.query('HATCH[layer=="A-SITE-POOL"]'))
        self.assertEqual(len(pool), 1)
        corners = sorted({(round(v[0], 6), round(v[1], 6)) for path in pool[0].paths for v in path.vertices})
        self.assertEqual(corners, [(9.6, -24.4), (9.6, -21.4), (14.6, -24.4), (14.6, -21.4)], "CAD y is -z")
        self.assertEqual(len(msp.query('HATCH[layer=="A-SITE-PLNT"]')), 2)
        self.assertEqual(len(msp.query('HATCH[layer=="A-SITE-PAVE"]')), 1)
        self.assertEqual(len(msp.query('LINE[layer=="A-SITE-GATE"]')), 6, "two gates, each a line and two ticks")
        labels = [t.dxf.text for t in msp.query('TEXT[layer=="A-SITE-IDEN"]')]
        self.assertIn(POOL_LABEL, labels)
        self.assertIn("الحديقة الخلفية", labels)
        for entity in msp:
            self.assertIn(entity.dxf.layer, set(STD.LAYERS) | set(STD.SITE_LAYERS))
            self.assertEqual(entity.dxf.color, 256, "colour ByLayer")
        print("PASS: the DXF holds the pool, gardens, path and gates on the A-SITE-* layers")

    def test_pdf_has_the_pool_text_and_tone(self):
        from pypdf import PdfReader
        reader = PdfReader(self.pdf_path)
        ground, upper = (page.get_contents().get_data() for page in reader.pages)
        for text in (POOL_LABEL, "الحديقة الخلفية", "منطقة لعب الأطفال"):
            self.assertIn(("﻿" + text).encode("utf-16-be").hex().upper().encode(), ground)
        self.assertIn(b"0.8118 0.902 0.9608 rg", ground, "the pool's light-blue water tone")
        self.assertIn("مسبح", reader.pages[0].extract_text())
        self.assertNotIn(("﻿" + POOL_LABEL).encode("utf-16-be").hex().upper().encode(), upper,
                         "the site belongs to the ground-floor sheet only")
        print("PASS: the PDF ground-floor sheet carries «مسبح» and the pool's tone; the upper floor does not")

    def test_receipts_count_what_is_drawn(self):
        rows = [self.svg_receipt["drafting"], self.dxf_receipt["drafting"], self.pdf_receipt["pages"][0]["drafting"]]
        self.assertEqual(len({row["drafting_hash"] for row in rows}), 1, "one drafting, three formats")
        for row in rows:
            self.assertEqual({k: v for k, v in row["counts"].items() if k.startswith("site_")},
                             {"site_pools": 1, "site_gardens": 2, "site_decks": 0, "site_paving": 1, "site_gates": 2})
            self.assertEqual(row["site_layers"], ["A-SITE-GATE", "A-SITE-IDEN", "A-SITE-PAVE", "A-SITE-PLNT", "A-SITE-POOL"])
            self.assertEqual(row["skipped"], [])
        upper = self.pdf_receipt["pages"][1]["drafting"]
        self.assertNotIn("site_pools", upper["counts"])
        self.assertEqual(self.rev.model, self.before, "exporting never changes the approved model")
        print("PASS: the SVG, DXF and PDF receipts share one drafting hash and count the site honestly")


class SiteLayerTable(unittest.TestCase):
    def test_site_layers_follow_the_drawing_standard(self):
        self.assertFalse(set(STD.SITE_LAYERS) & set(STD.LAYERS))
        for name, spec in STD.SITE_LAYERS.items():
            self.assertRegex(name, r"^A-SITE-[A-Z]{4}$")
            self.assertIn(spec["lw"], STD.ISO_LINE_WIDTHS_MM)
            self.assertIn(spec["lt"], STD.LINETYPE_MM)
            for key in ("svg", "fill"):
                if key in spec:
                    self.assertRegex(spec[key], r"^#[0-9a-f]{6}$")
            self.assertIs(STD.layer_spec(name), spec)
        self.assertEqual(set(STD.SITE_KIND_LAYERS), {"pool", "green", "deck", "paving"})
        print("PASS: the A-SITE-* layers use NCS names, ISO line widths and the plan's own tones")


class SheetsWithoutSite(unittest.TestCase):
    def test_no_site_features_means_the_same_sheet(self):
        bare = draft_of(villa({"w": 20, "d": 25}))
        self.assertNotIn("site", bare)
        for extra in ({"garden": [{"name": "x", "rect": [0, 0, -1, 2]}, None, "pool"], "features": "no"},
                      {"paths": [[0, 0, 1, 1]], "gates": "N"}):
            self.assertEqual(draft_of(villa(dict({"w": 20, "d": 25}, **extra))), bare, json.dumps(extra)[:80])
        ws, rev = approved(villa({"w": 20, "d": 25}))
        svg = to_svg(rev, 0)
        self.assertNotIn("A-SITE", svg)
        self.assertNotIn("data-acs-site", svg)
        print("PASS: a malformed or empty site leaves the sheet, its hash and its layers exactly as before")

    def test_off_plot_items_are_disclosed_not_drawn(self):
        site = {"w": 20, "d": 25, "garden": [{"id": "far_pool", "kind": "pool", "name": "مسبح", "rect": [18, 20, 5, 3]}],
                "gates": [{"id": "g", "name": "بوابة", "edge": "N", "x": "9"}]}
        draft = draft_of(villa(site))
        self.assertNotIn("site", draft)
        self.assertEqual(draft["skipped"], [
            {"site_item": "pool", "id": "far_pool", "name": "مسبح", "reason": "OUTSIDE_PLOT"},
            {"site_item": "gate", "id": "g", "name": "بوابة", "reason": "GATE_NOT_PLACED"}])
        print("PASS: a pool off the plot and a gate without a numeric position are listed as skipped")

    def test_a_deck_rings_its_pool_and_upper_floors_show_no_site(self):
        pilot = json.loads((ROOT / "tests/remediation/fixtures/designer/villa_pilot.building").read_text(encoding="utf-8"))
        ws, rev = approved(pilot)
        p = project(rev, 0)
        draft = D.level_drafting(rev.model, 0, p["primitives"], p["source_map"])
        by_id = {f["id"]: f for f in draft["site"]["features"]}
        self.assertEqual([f["kind"] for f in draft["site"]["features"]], ["paving", "deck", "pool"], "painted as the page")
        self.assertAlmostEqual(by_id["pool_deck"]["area_m2"], 11 * 6 - 8 * 4, places=6)
        self.assertEqual(len(by_id["pool_deck"]["loops"]), 2, "outer edge and the pool's opening")
        self.assertEqual(by_id["pool"]["label"], "مسبح 8 × 4 م")
        self.assertEqual(by_id["pool"]["depth_m"], 1.5)
        self.assertLess(by_id["pool_deck"]["label_at"][1], 23, "the deck's name sits beside the pool, not on it")
        self.assertEqual(len(draft["site"]["gates"]), 3)
        upper = [lv["index"] for lv in rev.model["levels"] if lv["index"] != 0][0]
        p1 = project(rev, upper)
        self.assertNotIn("site", D.level_drafting(rev.model, upper, p1["primitives"], p1["source_map"]))
        print("PASS: the pilot's deck rings its pool, and only the ground-floor sheet shows the site")


class PlacesKnownByTheirName(unittest.TestCase):
    """25 Dec 2026: a school's pitch, its pupils' entrance and its play area were named in the design and on no
    sheet. A place ACS knows no form for (a pond, an assembly point) is its outline and its name, with no tone."""
    PLACES = {"pitch": ("green", "ملعب كرة قدم", [22, 10, 16, 12]), "way": ("paving", "مدخل الطلاب", [12, 0.5, 6, 4]),
              "play": ("paving", "منطقة ألعاب", [22, 24, 8, 6]), "load": ("paving", "منطقة تحميل", [30, 0.5, 6, 6]),
              "pond": ("area", "بركة أسماك", [32, 24, 5, 4]), "meet": ("area", "نقطة التجمع", [2, 24, 5, 4])}

    def test_every_sheet_draws_and_names_them(self):
        import ezdxf
        site = {"w": 40, "d": 32, "features": [{"id": sid, "kind": "zone", "name": name, "rect": rect}
                                               for sid, (_kind, name, rect) in self.PLACES.items()]}
        ws, rev = approved(villa(site))
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp)
            export_approved_cad(ws, rev.id, 0, out / "g.svg")
            export_approved_cad(ws, rev.id, 0, out / "g.dxf")
            export_approved_pdf(ws, rev.id, out / "g.pdf")
            svg, pdf = (out / "g.svg").read_text(encoding="utf-8"), (out / "g.pdf").read_bytes()
            msp = ezdxf.readfile(out / "g.dxf").modelspace()
            root = ET.fromstring(svg)
        drawn = {g.get("data-site-id"): (g.get("data-site-feature"), g.find("%stitle" % SVG).text)
                 for g in root.iter("%sg" % SVG) if g.get("data-site-feature")}
        self.assertEqual(drawn, {sid: (kind, name) for sid, (kind, name, _rect) in self.PLACES.items()})
        written = {t.text for t in root.iter("%stext" % SVG) if t.get("data-layer") == "A-SITE-IDEN"}
        names = {name for _kind, name, _rect in self.PLACES.values()}
        self.assertTrue(names <= written, names - written)
        self.assertNotIn(".A-SITE-AREA.site-area", root.find("%sstyle" % SVG).text, "no tone")
        self.assertTrue(names <= {t.dxf.text for t in msp.query('TEXT[layer=="A-SITE-IDEN"]')})
        self.assertEqual((len(msp.query('HATCH[layer=="A-SITE-AREA"]')), len(msp.query('LINE[layer=="A-SITE-AREA"]'))), (0, 8))
        from pypdf import PdfReader
        import io
        page = PdfReader(io.BytesIO(pdf)).pages[0].get_contents().get_data()
        for name in names:
            self.assertIn(("﻿" + name).encode("utf-16-be").hex().upper().encode(), page, name)

    def test_a_sheet_without_such_a_place_has_no_layer_for_it(self):
        ws, rev = approved(villa(OWNER_SITE))
        with tempfile.TemporaryDirectory() as temp:
            export_approved_cad(ws, rev.id, 0, Path(temp) / "g.svg")
            self.assertNotIn("A-SITE-AREA", (Path(temp) / "g.svg").read_text(encoding="utf-8"))


class SurfacesWithinOthers(unittest.TestCase):
    """Launch QA round 2, V-102: painted by kind alone (paving, deck, green, pool), the
    villa's pool deck was under its back garden and its car park under the front
    yard, and the garden's name sat half behind the pool."""

    @classmethod
    def setUpClass(cls):
        cls.model = villa(LAUNCH_SITE)
        for room in cls.model["floors"]["home"]["rooms"]:
            room["rect"][1] += 5          # the house stands between the garden and the front yard
        cls.ws, cls.rev = approved(cls.model)
        p = project(cls.rev, 0)
        cls.draft = D.level_drafting(cls.rev.model, 0, p["primitives"], p["source_map"])
        cls.features = cls.draft["site"]["features"]
        cls.by_id = {f["id"]: f for f in cls.features}

    def test_what_lies_within_another_is_painted_after_it(self):
        self.assertEqual([f["id"] for f in self.features],
                         ["front_yard", "garden_back", "carport_1", "pool_deck", "pool_1"])
        self.assertEqual([f["kind"] for f in self.features], ["paving", "green", "paving", "deck", "pool"])
        ops = D.plan_ops(self.draft, D.Paper(D.sheet_for(self.rev.model)))
        fills = [op["site_id"] for op in ops["site"] if op["op"] == "fill"]
        self.assertEqual(fills, ["front_yard", "garden_back", "carport_1", "pool_deck", "pool_1"],
                         "the sheet fills them in that order")
        print("PASS: the deck is painted after its garden and the car park after its yard, the pool last")

    def test_surfaces_side_by_side_keep_the_order_of_their_kinds(self):
        side_by_side = [{"kind": "green", "rect": [0, 0, 5, 5]}, {"kind": "deck", "rect": [5, 0, 5, 5]},
                        {"kind": "pool", "rect": [6, 1, 2, 2]}, {"kind": "paving", "rect": [10, 0, 5, 5]},
                        # Half on the paving, half off it: not within it.
                        {"kind": "paving", "rect": [13, 2, 4, 2]}]
        order = D._site_paint_order(side_by_side)
        self.assertEqual([side_by_side.index(f) for f in order], [3, 4, 1, 0, 2])
        self.assertEqual(D._site_paint_order([]), [])
        print("PASS: surfaces that do not lie within another keep paving, deck, green, pool")

    def test_a_name_stands_clear_of_what_is_painted_over_its_surface(self):
        garden, deck, pool = self.by_id["garden_back"], self.by_id["pool_deck"], self.by_id["pool_1"]
        gx, gz = garden["label_at"]
        half = garden["label_fit_w_m"] / 2
        self.assertEqual(garden["label"], "الحديقة الخلفية")
        self.assertTrue(gx + half <= deck["rect"][0] + 1e-6 or gx - half >= deck["rect"][0] + deck["rect"][2] - 1e-6
                        or not deck["rect"][1] < gz < deck["rect"][1] + deck["rect"][3],
                        "the garden's name is beside the deck, not under it: %r" % garden["label_at"])
        self.assertTrue(0 < gx < 18 and 0 < gz < 9.6, "and still on the garden")
        dx, dz = deck["label_at"]
        px, pz, pw, pd = pool["rect"]
        self.assertFalse(px < dx < px + pw and pz < dz < pz + pd, "the deck's name is beside the pool")
        self.assertEqual(pool["label"], "المسبح 6 × 3 م")
        self.assertEqual(pool["label_at"], [12.5, 4.0], "the pool's name stays at its centre")
        self.assertEqual(self.by_id["carport_1"]["parking_label"], "موقفان")
        self.assertEqual(self.by_id["front_yard"]["label"], "", "paving carries no name on the sheet")
        print("PASS: the garden's name is beside the deck, the deck's beside the pool, the pool's at its centre")

    def test_a_band_beside_one_cover_moves_off_another(self):
        # The centre is under A; the widest band beside A has its centre under B.
        band = D._site_label_band([0, 0, 20, 10], [(8, 3, 12, 7), (13, 2, 19, 8)])
        cx, cz = (band[0] + band[2]) / 2, (band[1] + band[3]) / 2
        for cover in [(8, 3, 12, 7), (13, 2, 19, 8)]:
            self.assertFalse(cover[0] < cx < cover[2] and cover[1] < cz < cover[3], (band, cover))
        self.assertEqual(D._site_label_band([0, 0, 20, 10], []), [0, 0, 20, 10])
        self.assertEqual(D._site_label_band([0, 0, 20, 10], [(0, 0, 3, 3)]), [0, 0, 20, 10], "a cover off the centre moves nothing")
        print("PASS: a name's band is narrowed again while another surface covers its centre")

    def test_the_sheets_are_written_with_the_site_in_that_order(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp)
            cad = export_approved_cad(self.ws, self.rev.id, 0, out / "ground.svg")
            pdf = export_approved_pdf(self.ws, self.rev.id, out / "plans.pdf")
            svg = (out / "ground.svg").read_text(encoding="utf-8")
            from pypdf import PdfReader
            ground = PdfReader(out / "plans.pdf").pages[0].get_contents().get_data()
        at = [svg.index('data-site-id="%s"' % i) for i in ["front_yard", "garden_back", "carport_1", "pool_deck", "pool_1"]]
        self.assertEqual(at, sorted(at), "the SVG paints them in that order")
        row = pdf["pages"][0]["drafting"]
        self.assertEqual(row["drafting_hash"], cad["drafting"]["drafting_hash"], "one drafting, both formats")
        self.assertEqual({k: v for k, v in row["counts"].items() if k.startswith("site_")},
                         {"site_pools": 1, "site_gardens": 1, "site_decks": 1, "site_paving": 2, "site_gates": 1})
        self.assertEqual(row["skipped"], [])
        for text in ("المسبح 6 × 3 م", "الحديقة الخلفية", "سطح المسبح", "موقفان"):
            self.assertIn(("\ufeff" + text).encode("utf-16-be").hex().upper().encode(), ground, text)
        print("PASS: the SVG and the PDF are written with the site in nesting order, every name on the sheet")


class PoolWithinACourtyardRoom(unittest.TestCase):
    """Live 2026-12-05 (the owner's courtyard villa): the pool lies in the courtyard room
    and shares its centre, so «مسبح 9 × 5.7 م» was written over the room's own
    «S24 · 110.56 m2». The pool's name moves to the nearest clear place inside the pool;
    a name that crosses no room label stays exactly where it was."""

    @staticmethod
    def sheet(pool_rect):
        model = villa({"w": 20, "d": 25,
                       "garden": [{"id": "pool_1", "kind": "pool", "name": "مسبح", "rect": pool_rect}]})
        model["floors"]["home"]["rooms"][0].update(name="الفناء", role="terrace", open_to_sky=True)
        draft = draft_of(model)
        paper = D.Paper(D.sheet_for(model))
        ops = D.plan_ops(draft, paper)
        rooms = [D._text_box(t, paper) for op in ops["rooms"] for t in op["texts"]]
        drawn = [t for t in ops["site_texts"] if t.get("role") == "site_pool"]
        # The same site drawn with no room labels to avoid: the name at its own centre.
        alone = {"site": [], "site_texts": []}
        D._site_ops(draft["site"], paper, alone)
        centred = [t for t in alone["site_texts"] if t.get("role") == "site_pool"]
        return paper, rooms, drawn, centred

    def test_the_pool_name_moves_off_the_courtyard_label(self):
        # The courtyard is the 8 x 8 m room at (4, 6): its centre (8, 10) is the pool's too.
        paper, rooms, drawn, centred = self.sheet([5.5, 8.5, 5, 3])
        self.assertEqual([t["text"] for t in drawn], ["مسبح 5 × 3 م"])
        self.assertTrue(any(D._overlaps(D._text_box(centred[0], paper), box) for box in rooms),
                        "at its centre the pool's name crosses the courtyard's label (the live defect)")
        box = D._text_box(drawn[0], paper)
        self.assertFalse(any(D._overlaps(box, room) for room in rooms), "the drawn name crosses no room label")
        (ax, ay), (bx, by) = paper.to_paper((5.5, 8.5)), paper.to_paper((10.5, 11.5))
        self.assertTrue(min(ax, bx) <= box[0] and box[2] <= max(ax, bx) and min(ay, by) <= box[1] and box[3] <= max(ay, by),
                        "and it is still written on the pool: %r" % (box,))
        self.assertEqual((drawn[0]["size"], drawn[0]["layer"], drawn[0]["optional"]),
                         (centred[0]["size"], "A-SITE-IDEN", True), "same height, layer and optional rule")
        print("PASS: a pool in a courtyard room has its name beside the room's label, still on the pool")

    def test_a_name_that_crosses_no_room_label_is_not_moved(self):
        # A pool in the back garden, clear of the house (rooms end at 14 m).
        paper, rooms, drawn, centred = self.sheet([5.5, 17, 5, 3])
        self.assertFalse(any(D._overlaps(D._text_box(centred[0], paper), box) for box in rooms))
        self.assertEqual(drawn, centred, "the sheet's text is the same op, at the same place")
        print("PASS: a pool beside the house keeps its name at its centre")


class SiteInTheIfcReceipt(unittest.TestCase):
    """Review 2026-11-30 (#11): the IFC said what it leaves out only for a site written
    as site.features; the owner's villa (garden / paths / gates) lost its pool, two
    gardens, a path and two gates from the IFC without a word."""

    def ifc_losses(self, site):
        from tools.acs_plan_ifc_export import export_approved_ifc
        ws, rev = approved(villa(site))
        with tempfile.TemporaryDirectory() as temp:
            receipt = export_approved_ifc(ws, rev.id, Path(temp) / "a.ifc")
        self.assertEqual(receipt["losses"], receipt["ifc_manifest"]["losses"])
        return [loss for loss in receipt["losses"] if str(loss.get("kind", "")).startswith("site_")]

    def test_every_form_of_the_site_is_counted_kind_by_kind(self):
        losses = self.ifc_losses(OWNER_SITE)
        self.assertEqual({l["kind"]: l["count"] for l in losses},
                         {"site_pool": 1, "site_green": 2, "site_paving": 1, "site_gate": 2})
        self.assertTrue(all(l["type"] == "UNSUPPORTED_ENTITY" and l["severity"] == "WARNING" for l in losses))
        by_kind = {l["kind"]: l for l in losses}
        self.assertEqual(by_kind["site_pool"]["message"], "1 site pool is not exported to IFC (the plan sheets show the site)")
        self.assertEqual(by_kind["site_gate"]["message_ar"],
                         "لا يحمل ملف IFC من عناصر الموقع: بوابتان. الموقع مرسوم في المخططات.")
        self.assertIn("مسبح واحد", by_kind["site_pool"]["message_ar"])
        self.assertIn("مساحتان خضراوان", by_kind["site_green"]["message_ar"])
        print("PASS: the owner's garden/paths/gates site is listed in the IFC losses kind by kind, in Arabic too")

    def test_features_are_counted_the_same_way_and_a_bare_plot_says_nothing(self):
        features = {"w": 20, "d": 25, "features": [
            {"id": "pool_1", "role": "pool", "name": "pool", "rect": [9.6, 21.4, 5, 3]},
            {"id": "g", "role": "gate", "name": "gate", "edge": "N", "x": 9, "width": 1.2}]}
        self.assertEqual({l["kind"]: l["count"] for l in self.ifc_losses(features)}, {"site_pool": 1, "site_gate": 1})
        self.assertEqual(self.ifc_losses({"w": 20, "d": 25}), [])
        print("PASS: site.features counts the same way; a plot with nothing on it adds no site loss")


class RampSlopeAgainstItsGeometry(unittest.TestCase):
    """Review 52: «ميل 1:12» was printed on a ramp drawn 1.5 m long for a 0.6 m rise (1:2.5),
    and the 3D and the IFC carried the same words over that geometry."""

    @staticmethod
    def site(run, slope="1:12", direction="E"):
        return {"w": 20, "d": 25, "ground_level_m": -0.6, "features": [
            {"id": "ramp_entry", "kind": "ramp", "name": "منحدر المدخل", "rect": [1, 1, run, 1.2],
             "direction": direction, "from": -0.6, "to": 0.0, "slope": slope}]}

    def test_the_measured_slope_is_printed_and_the_owner_is_told(self):
        import acs_site_features as SITE
        [ramp] = SITE.site_plan(self.site(1.5))
        self.assertEqual((ramp["slope"], ramp["slope_stated"]), ("1:2.5", "1:12"))
        [note] = SITE.slope_notes(self.site(1.5))
        self.assertEqual((note["code"], note["severity"]), ("SITE_RAMP_SLOPE_MISMATCH", "advisory"))
        for words in ("«منحدر المدخل»", "الميل المكتوب 1:12", "طوله 1.5 م وارتفاعه 0.6 م", "أي ميل 1:2.5",
                      "لا يمنع ذلك الاعتماد"):
            self.assertIn(words, note["message"])
        draft = draft_of(villa(self.site(1.5)))
        [entry] = [f for f in draft["site"]["features"] if f["kind"] == "ramp"]
        self.assertEqual((entry["slope"], entry["label"]), ("1:2.5", "منحدر المدخل، ميل مقاس 1:2.5"))
        ws = PlanLockWorkspace(verified)
        rev = ws.propose(villa(self.site(1.5)), brief="ramp", requirements=[], expected_head=None, note="ramp slope")
        review = ws.review(rev.id)
        self.assertIn("SITE_RAMP_SLOPE_MISMATCH", [a["code"] for a in review.get("advisories", [])])
        self.assertNotIn("SITE_RAMP_SLOPE_MISMATCH", [i["code"] for i in review["issues"]], "told, never blocking")

    def test_a_ramp_drawn_at_its_written_slope_keeps_its_words(self):
        import acs_site_features as SITE
        # 7.2 m for 0.6 m is 1:12; 7 m (1:11.7) is within the tolerance; with no
        # direction the run is unknown and the words stand.
        for run, direction in ((7.2, "E"), (7.0, "E"), (1.5, None)):
            with self.subTest(run=run, direction=direction):
                site = self.site(run, direction=direction)
                [ramp] = SITE.site_plan(site)
                self.assertEqual(ramp["slope"], "1:12")
                self.assertNotIn("slope_stated", ramp)
                self.assertEqual(SITE.slope_notes(site), [])
        [entry] = [f for f in draft_of(villa(self.site(7.2)))["site"]["features"] if f["kind"] == "ramp"]
        self.assertEqual(entry["label"], "منحدر المدخل، ميل 1:12")
        # No written slope: the measured one, as before.
        site = self.site(1.5)
        site["features"][0].pop("slope")
        self.assertEqual(SITE.site_plan(site)[0]["slope"], "1:2.5")
        self.assertEqual(SITE.slope_notes(site), [])


if __name__ == "__main__":
    unittest.main(verbosity=1)
