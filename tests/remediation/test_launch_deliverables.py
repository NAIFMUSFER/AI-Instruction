"""Launch test round 1 (2026-12-02): the approved model and its deliverables.

On the saved live revisions (tests/remediation/fixtures/launch_round1, read by
read-only SQL): the clinic V1 plan_f2844bd9f28b4a729d0bb5e08f3099d4 and the warehouse
V1 plan_3c5535ea0d834b5aa92d29cbb83d08cb (V3 plan_14e140435ed3457ea000c4c6b8e81ab2 is
the same hall with five docks).

* C-2: the clinic's ramp and steps (site.features kind "ramp"/"steps") fell to the
  site reader's green fallback: the glTF named them SITE|green|…, the PDF/SVG hatched
  them as planting, the IFC had no ramp or stair and the 3D stood on no plinth.
* C-3: the outside door the designer named «مخرج الطوارئ» was a plain door on every
  sheet.
* W-1: the review plan on screen drew no loading doors (state openings had none).
* W-4: only the top storey got the automatic roof, so the 11.8 m hall beside the
  two-storey office had none.

Independent readers: ifcopenshell for the IFC, ezdxf for the DXF, the SVG as XML,
the PDF page content as its UTF-16 text runs, the glTF as its own JSON and buffer.
No provider is called and nothing is written to any database.
"""
import base64
import copy
import json
import struct
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "remediation"))

import acs_roof  # noqa: E402
import acs_site_features as SITE  # noqa: E402
import acs_workspace_service as WS  # noqa: E402
from acs_plan_bridge import existing_geometry_verifier  # noqa: E402
from acs_plan_lock_binding import PlanLockWorkspace  # noqa: E402
from tools.acs_plan_cad_export import export_approved_cad  # noqa: E402
from tools.acs_plan_handoff import compile_approved_baseline  # noqa: E402
from tools.acs_plan_ifc_export import export_approved_ifc, verify_ifc_export  # noqa: E402
from tools.acs_plan_pdf_export import export_approved_pdf  # noqa: E402

FIXTURES = ROOT / "tests" / "remediation" / "fixtures" / "launch_round1"
SVG = "{http://www.w3.org/2000/svg}"
EXIT = "مخرج طوارئ"


def saved(name):
    model = json.loads((FIXTURES / (name + ".json")).read_text(encoding="utf-8"))
    model.pop("_source", None)
    return model


def approved(model):
    ws = PlanLockWorkspace(existing_geometry_verifier)
    width = float(model["site"]["w"])
    rev = ws.propose(model, brief="launch fixture %g" % width,
                     requirements=[{"id": "w", "metric": "site_width_m", "expected": width,
                                    "source": "requested", "evidence": "%g" % width}],
                     expected_head=None, note="launch test fixture; no provider call")
    ws.approve(rev.id, expected_head=rev.id, actor_label="launch-test", confirmed=True,
               acknowledge_concept_only=True)
    return ws, rev


def exports(model, folder):
    ws, rev = approved(model)
    out = Path(folder)
    receipts = {"svg": export_approved_cad(ws, rev.id, 0, out / "L0.svg"),
                "dxf": export_approved_cad(ws, rev.id, 0, out / "L0.dxf"),
                "pdf": export_approved_pdf(ws, rev.id, out / "plans.pdf"),
                "ifc": export_approved_ifc(ws, rev.id, out / "a.ifc"),
                "gltf": compile_approved_baseline(ws, rev.id, out / "a.gltf")}
    return rev, receipts


def gltf_nodes(path):
    """{node name: vertices [(x, y, z)]} from the glTF's own buffer."""
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    data = base64.b64decode(doc["buffers"][0]["uri"].split(",", 1)[1])
    out = {}
    for node in doc["nodes"]:
        accessor = doc["accessors"][doc["meshes"][node["mesh"]]["primitives"][0]["attributes"]["POSITION"]]
        view = doc["bufferViews"][accessor["bufferView"]]
        start = view["byteOffset"] + accessor.get("byteOffset", 0)
        out[node["name"]] = [struct.unpack_from("<3f", data, start + 12 * i) for i in range(accessor["count"])]
    return out, doc


def pdf_has(path, text, page=0):
    from pypdf import PdfReader
    content = PdfReader(str(path)).pages[page].get_contents().get_data()
    return ("﻿" + text).encode("utf-16-be").hex().upper().encode() in content


class ClinicRampAndSteps(unittest.TestCase):
    """C-2: the ramp and steps stay ramp and steps, on the 0.45 m plinth they climb."""

    @classmethod
    def setUpClass(cls):
        cls.model = acs_roof.with_default_roof(saved("clinic_v1"))[0]
        cls.temp = tempfile.TemporaryDirectory()
        cls.rev, cls.receipts = exports(cls.model, cls.temp.name)
        cls.out = Path(cls.temp.name)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_the_site_reader_names_them(self):
        kinds = {f["id"]: f["kind"] for f in SITE.site_plan(self.model["site"])}
        self.assertEqual({k: kinds[k] for k in ("ramp_entry", "ramp_waste", "steps_entry", "steps_exit")},
                         {"ramp_entry": "ramp", "ramp_waste": "ramp", "steps_entry": "steps", "steps_exit": "steps"})
        # Named after a ramp but of kind paving: still paving.
        self.assertEqual((kinds["path_ramp"], kinds["landing_ramp"], kinds["green_front"]), ("paving", "paving", "green"))
        ramp = next(f for f in SITE.site_plan(self.model["site"]) if f["id"] == "ramp_entry")
        self.assertEqual((ramp["from_m"], ramp["to_m"], ramp["direction"], ramp["slope"]), (-0.45, 0.0, "E", "1:12"))
        # The page's own reader agrees (the shipped siteFeatures, as test_site_features_3d runs it).
        from test_site_features_3d import JS_READER
        js = subprocess.run(["node", "--input-type=module", "-e", JS_READER], cwd=ROOT, capture_output=True, text=True,
                            input=json.dumps([[self.model["site"], False]], ensure_ascii=False), timeout=60)
        self.assertEqual(js.returncode, 0, js.stderr[-2000:])
        self.assertEqual(json.loads(js.stdout)[0], SITE.site_features(self.model["site"]))
        print("PASS C-2: the clinic's ramps and steps are read as ramps and steps, in Python and in the page")

    def test_gltf_draws_a_ramp_steps_and_a_plinth_not_planting(self):
        nodes, doc = gltf_nodes(self.out / "a.gltf")
        names = list(nodes)
        self.assertFalse([n for n in names if n.startswith("SITE|green|") and ("ramp" in n or "steps" in n)],
                         "no ramp or steps is tagged as planting")
        self.assertEqual([n for n in names if n.startswith("SITE|green|")], ["SITE|green|green_front|0"])
        ramp = nodes["SITE|ramp|ramp_entry|0"]
        top = [v for v in ramp if abs(v[1]) < 1e-4]
        self.assertTrue(top and all(abs(v[0] - 7.45) < 1e-4 for v in top), "the ramp reaches +0.00 at its east end")
        self.assertAlmostEqual(min(v[1] for v in ramp), -0.45, places=4)
        self.assertAlmostEqual(max(v[1] for v in ramp if abs(v[0] - 2.05) < 1e-4), -0.45, places=4)
        steps = sorted(n for n in names if n.startswith("SITE|steps|steps_entry|"))
        self.assertEqual(len(steps), 3)
        self.assertEqual([round(max(v[1] for v in nodes[n]), 3) for n in steps], [-0.3, -0.15, 0.0])
        ground = nodes["SITE|GROUND|plane|0"]
        self.assertAlmostEqual(max(v[1] for v in ground), -0.45, places=4)
        plinth = [n for n in names if n.startswith("FLOOR|F0|slab|plinth_")]
        self.assertTrue(plinth, "the ground floor stands on a plinth")
        self.assertAlmostEqual(min(min(v[1] for v in nodes[n]) for n in plinth), -0.45, places=4)
        self.assertAlmostEqual(max(v[1] for v in nodes["SITE|paving|landing_entry|0"]), 0.0, places=4)
        extras = {n["name"]: n.get("extras", {}).get("acs_site_feature") for n in doc["nodes"]}
        self.assertEqual(extras["SITE|ramp|ramp_entry|0"]["kind"], "ramp")
        print("PASS C-2: the glTF has the ramp climbing to +0.00, three steps, the landing at +0.00 and the plinth on −0.45")

    def test_sheets_draw_ramp_and_steps(self):
        svg = ET.fromstring((self.out / "L0.svg").read_text(encoding="utf-8"))
        drawn = {g.get("data-site-id"): g.get("data-site-feature") for g in svg.iter(SVG + "g") if g.get("data-site-id")}
        self.assertEqual({k: drawn[k] for k in ("ramp_entry", "ramp_waste", "steps_entry", "steps_exit", "green_front")},
                         {"ramp_entry": "ramp", "ramp_waste": "ramp", "steps_entry": "steps", "steps_exit": "steps",
                          "green_front": "green"})
        areas = [p.get("class") for g in svg.iter(SVG + "g") if g.get("data-site-id") == "ramp_entry"
                 for p in g.iter(SVG + "path")]
        self.assertEqual(areas, ["A-SITE-RAMP site-area"], "the ramp's own tone, not the planting hatch")
        counts = self.receipts["svg"]["drafting"]["counts"]
        self.assertEqual((counts["site_ramps"], counts["site_steps"], counts["site_gardens"]), (2, 2, 1))
        self.assertIn("A-SITE-RAMP", self.receipts["svg"]["drafting"]["site_layers"])
        self.assertIn("A-SITE-STRS", self.receipts["svg"]["drafting"]["site_layers"])
        import ezdxf
        dxf = ezdxf.readfile(str(self.out / "L0.dxf"))
        layers = {e.dxf.layer for e in dxf.modelspace()}
        self.assertTrue({"A-SITE-RAMP", "A-SITE-STRS"} <= layers, sorted(l for l in layers if "SITE" in l))
        self.assertTrue(pdf_has(self.out / "plans.pdf", "منحدر ذوي الإعاقة، ميل 1:12"), "the PDF names the ramp and its slope")
        self.assertTrue(pdf_has(self.out / "plans.pdf", "درجات المدخل، 3 قوائم"))
        print("PASS C-2: SVG, DXF and PDF draw the ramps and steps on their own layers, named with slope and risers")

    def test_access_labels_leave_the_horizontal_and_vertical_dimension_figures_legible(self):
        import acs_plan_drafting as D
        from acs_plan_projection import project
        p = project(self.rev, 0)
        draft = D.level_drafting(self.rev.model, 0, p["primitives"], p["source_map"])
        paper = D.Paper(D.sheet_for(self.rev.model))
        ops = D.plan_ops(draft, paper)
        dims = D._dim_text_boxes(ops["dims"], paper)
        access = [t for t in ops["site_texts"] if t["role"] in ("site_ramp", "site_steps")]
        self.assertEqual(len(access), 3)
        self.assertEqual({t["rotate"] for t in access}, {0, 90})
        self.assertTrue({"0.60", "7.25"} <= {op["text"] for op in ops["dims"]})
        for t in access:
            self.assertFalse(any(D._overlaps(D._text_box(t, paper), d, 0.3) for d in dims), t["text"])
        for i, box in enumerate(dims):
            self.assertFalse(any(D._overlaps(box, other, 0.3) for other in dims[:i]))

    def test_ifc_carries_the_ramps_and_steps(self):
        import ifcopenshell
        import ifcopenshell.geom
        f = ifcopenshell.open(str(self.out / "a.ifc"))
        ramps = {r.Name: r for r in f.by_type("IfcRamp")}
        stairs = {s.Name: s for s in f.by_type("IfcStair")}
        self.assertEqual(sorted(ramps), sorted(["منحدر ذوي الإعاقة", "منحدر عربة النفايات"]))
        self.assertTrue({"درجات المدخل", "درجات مخرج الطوارئ"} <= set(stairs))
        settings = ifcopenshell.geom.settings()
        settings.set("use-world-coords", True)
        shape = ifcopenshell.geom.create_shape(settings, ramps["منحدر ذوي الإعاقة"])
        verts = [shape.geometry.verts[i:i + 3] for i in range(0, len(shape.geometry.verts), 3)]
        self.assertAlmostEqual(min(v[2] for v in verts), -0.45, places=3)
        self.assertTrue(all(abs(v[0] - 7.45) < 1e-3 for v in verts if abs(v[2]) < 1e-3), "it climbs east to +0.00")
        for element in list(ramps.values()) + [stairs["درجات المدخل"]]:
            storey = element.ContainedInStructure[0].RelatingStructure
            self.assertEqual(storey.Name, "الدور الأرضي")
        self.assertEqual(self.receipts["ifc"]["ifc_elements"]["ramp_count"], 2)
        self.assertTrue(verify_ifc_export(self.out / "a.ifc")["ok"])
        print("PASS C-2: the IFC carries two IfcRamp and the two flights of steps as IfcStair on the ground storey")

    def test_a_ground_floor_above_the_site_does_not_lift_its_ramps_twice(self):
        """The site states its heights itself: with the ground floor at +0.45 the ramp still
        starts on the ground and ends where it is stated to, as the 3D draws it."""
        import ifcopenshell
        import ifcopenshell.geom
        model = saved("clinic_v1")
        model["levels"][0]["elevation"] = 0.45
        settings = ifcopenshell.geom.settings()
        settings.set("use-world-coords", True)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.ifc"
            ws, rev = approved(model)
            export_approved_ifc(ws, rev.id, path)
            f = ifcopenshell.open(str(path))
            self.assertEqual([round(s.Elevation, 3) for s in f.by_type("IfcBuildingStorey")][0], 0.45)
            for element in [*f.by_type("IfcRamp"), *(s for s in f.by_type("IfcStair") if s.Name.startswith("درجات"))]:
                heights = ifcopenshell.geom.create_shape(settings, element).geometry.verts[2::3]
                self.assertAlmostEqual(min(heights), -0.45, places=3, msg=element.Name)
                self.assertAlmostEqual(max(heights), 0.0, places=3, msg=element.Name)

    def test_the_emergency_exit_is_labelled_on_every_sheet(self):
        svg = ET.fromstring((self.out / "L0.svg").read_text(encoding="utf-8"))
        labels = [t for t in svg.iter(SVG + "text") if (t.text or "") == EXIT]
        self.assertEqual(len(labels), 1, "the one outside door named «مخرج الطوارئ»")
        import ezdxf
        dxf = ezdxf.readfile(str(self.out / "L0.dxf"))
        texts = [e for e in dxf.modelspace() if e.dxftype() == "TEXT" and e.dxf.text == EXIT]
        self.assertEqual(len(texts), 1)
        # Outside the corridor's east wall (x 16 m on the plan, CAD x = plan x).
        self.assertGreater(texts[0].dxf.insert[0], 16.0)
        self.assertTrue(pdf_has(self.out / "plans.pdf", EXIT))
        print("PASS C-3: «مخرج طوارئ» stands outside the clinic's exit door in the SVG, DXF and PDF")


class WarehouseDocksExitsAndRoof(unittest.TestCase):
    def test_the_review_plan_gets_the_loading_doors(self):
        rows = [r for r in WS.plan_openings(saved("warehouse_v1")) if r["kind"] == "docks"]
        self.assertEqual([[round(v, 3) for v in r["line"]] for r in rows],
                         [[28.6, 46.2, 31.6, 46.2], [32.6, 46.2, 35.6, 46.2], [36.6, 46.2, 39.6, 46.2],
                          [40.6, 46.2, 43.6, 46.2]])
        v3 = saved("warehouse_v1")
        v3["floors"]["level_0"]["rooms"][0]["docks"][0]["count"] = 5
        self.assertEqual(len([r for r in WS.plan_openings(v3) if r["kind"] == "docks"]), 5, "V3's five docks")
        print("PASS W-1: the review plan's openings carry the warehouse's dock doors, one line per door")

    def test_exits_are_flagged_for_the_plan(self):
        exits = [r for r in WS.plan_openings(saved("clinic_v1")) if r.get("exit")]
        self.assertEqual([(r["room_id"], r["outward"]) for r in exits], [("level_0_corridor_clinics", 1)])
        warehouse = [r for r in WS.plan_openings(saved("warehouse_v1")) if r.get("exit")]
        self.assertEqual(len(warehouse), 7, "six hall exits and the office corridor's")
        print("PASS C-3: the review plan's openings flag the outside emergency exits and their outward side")

    def test_the_hall_gets_its_own_roof(self):
        model, report, why = acs_roof.with_default_roof(saved("warehouse_v1"))
        self.assertIsNone(why)
        roofs = {l["template"]: l for l in model["levels"] if l.get("kind") == "roof"}
        hall = [t for t, l in roofs.items() if any(r["roof_provenance"]["source_room_id"] == "level_0_warehouse_1"
                                                   for r in model["floors"][t]["rooms"])]
        self.assertEqual(len(hall), 1)
        self.assertAlmostEqual(roofs[hall[0]]["elevation"], 11.95, places=6)
        self.assertEqual(report["elevation_m"], 8.0, "the office keeps its roof at its storey height")
        self.assertEqual([(l["index"], l["elevation"]) for l in model["levels"]], [(0, 0), (1, 4), (2, 3.15), (3, 4.0), (4, 8.0), (5, 11.95)],
                         "every roof follows every storey, lowest first")
        covered = {r["roof_provenance"]["source_room_id"] for t in roofs for r in model["floors"][t]["rooms"]}
        self.assertNotIn("level_0_lobby_1", covered, "a room under the office storey is not roofed again")
        # The rooms outside the office storey that end below its floor (the 3 m guard house, the
        # 3.8 m service rooms) have roofs of their own, the service rooms' level with that floor; they stood open to the sky before.
        self.assertTrue({"level_0_guard_1", "level_0_pump_1", "level_0_ablution_1"} <= covered)
        # The stored V1 (its automatic roof over the office only) gets the hall roof on its next edit.
        stored = copy.deepcopy(model)
        stored["levels"] = [l for l in stored["levels"] if l.get("template") in ("level_0", "level_1", "roof")]
        stored["floors"] = {k: v for k, v in stored["floors"].items() if k in ("level_0", "level_1", "roof")}
        carried = acs_roof.carry_auto_roof(stored, copy.deepcopy(stored))
        self.assertEqual([l["elevation"] for l in carried["levels"] if l.get("kind") == "roof"], [3.15, 4.0, 8.0, 11.95])
        print("PASS W-4: the hall is roofed at +11.95 on its 11.8 m walls, after the office roof; an edit carries it")

    def test_the_js_twin_roofs_the_hall_the_same(self):
        from test_guest_roof_parity import node
        cases = [{"id": "warehouse", "op": "default", "args": [saved("warehouse_v1")]}]
        js = node({"cases": cases})[0]
        self.assertEqual(js["outcome"], "return", js)
        py = acs_roof.with_default_roof(saved("warehouse_v1"))
        # JSON numbers compared as numbers (the page writes 38 where Python writes 38.0).
        same = lambda value: json.loads(json.dumps(value, ensure_ascii=False), parse_int=float)
        self.assertEqual(same(js["value"][0]), same(py[0]))
        self.assertEqual(same(js["value"][1]), same(py[1]))
        self.assertEqual(len(py[1]["lower_roofs"]), 3)
        print("PASS W-4: the page's roof twin roofs the hall exactly as the server does")

    def test_every_deliverable_has_the_hall_roof(self):
        model = acs_roof.with_default_roof(saved("warehouse_v1"))[0]
        hall = next(l for l in model["levels"] if l.get("kind") == "roof" and abs(l["elevation"] - 11.95) < 1e-6)
        with tempfile.TemporaryDirectory() as temp:
            rev, receipts = exports(model, temp)
            nodes, doc = gltf_nodes(Path(temp) / "a.gltf")
            fkey = "F%d" % hall["index"]
            slab = [n for n in nodes if n.startswith("FLOOR|%s|slab|" % fkey)]
            self.assertTrue(slab, "the glTF has the hall's roof slab")
            ys = [v[1] for n in slab for v in nodes[n]]
            xs = [v[0] for n in slab for v in nodes[n]]
            self.assertAlmostEqual(max(ys), 11.95, places=4)
            self.assertLessEqual(min(xs), 6.0 + 1e-4)
            self.assertTrue([n for n in nodes if n.startswith("WALL|%s|roof_level_0_warehouse_1|" % fkey)],
                            "and its parapet")
            levels = doc["scenes"][0]["extras"]["acs_levels"]
            self.assertIn({"index": hall["index"], "kind": "roof", "template": hall["template"], "elevation_m": 11.95}, levels)
            refs = receipts["ifc"]["roof_reference_metadata"]
            self.assertIn("bld_0.flr_%d.%s.roof_level_0_warehouse_1" % (hall["index"], hall["template"]),
                          [r["canonical_id"] for r in refs], "the IFC's roof reference over the hall")
            from pypdf import PdfReader
            self.assertEqual(len(PdfReader(str(Path(temp) / "plans.pdf")).pages), 6,
                             "two storeys and a sheet per roof: guard house, service rooms, office, hall")
            pdf_pages = receipts["pdf"]["pages"]
            self.assertIn(hall["index"], [p["level_index"] for p in pdf_pages])
        print("PASS W-4: the hall's roof is in the glTF (slab and parapet at +11.95), the IFC roof reference and the PDF")

    def test_roof_sheets_are_titled_plainly_and_numbered(self):
        """Launch round 4: a warehouse PDF had three sheets titled «مخطط السطح (غير مشغول)».
        «(غير مشغول)» is jargon for the owner: a roof sheet is «مخطط السطح». The roofs are
        separate (acs_roof: one roof level per height, here the guard house's at +3.15, the
        service rooms' at +4.00, the office's at +8.00 and the hall's at +11.95), so each keeps its sheet, numbered lowest first."""
        import acs_plan_drafting as D
        from acs_plan_projection import project
        model = acs_roof.with_default_roof(saved("warehouse_v1"))[0]
        ws, rev = approved(model)
        sheet = D.sheet_for(rev.model)
        titles = {}
        for level in rev.model["levels"]:
            p = project(rev, level["index"])
            d = D.level_drafting(rev.model, level["index"], p["primitives"], p["source_map"])
            texts = [op["text"] for op in D.sheet_ops(d, sheet, D.Paper(sheet), model=rev.model, page_number=1,
                                                      page_count=1, title_en="Level", revision_id=rev.id,
                                                      model_hash="m", provenance_hash="p", schedule=False)
                     if op["op"] == "text"]
            self.assertFalse([t for t in texts if "غير مشغول" in t], "no «غير مشغول» on a sheet")
            titles[level["index"]] = [t for t in texts if t.startswith("مخطط ") and t != "مخطط معماري مفاهيمي من النموذج المعتمد"]
        self.assertEqual(titles, {0: ["مخطط الدور الأرضي"] * 2, 1: ["مخطط الدور الأول (المكتب الإداري)"] * 2,
                                  **{2 + i: ["مخطط السطح " + "١٢٣٤"[i]] * 2 for i in range(4)}},
                         "under the drawing and in the title block")
        one_roof = [{"index": 0}, {"index": 1}, {"index": 2, "kind": "roof"}]
        self.assertEqual(D.level_title_ar(one_roof[2], 2, one_roof), "مخطط السطح", "a single roof is not numbered")
        self.assertEqual(D.level_title_ar({"kind": "roof"}, 2), "مخطط السطح")
        print("PASS round 4: roof sheets read «مخطط السطح», numbered lowest first")


if __name__ == "__main__":
    unittest.main(verbosity=1)
