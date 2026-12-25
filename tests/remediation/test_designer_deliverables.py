"""The ACS Designer's deliverables: Arabic drawn right, the report in step, a section.

Live QA 2026-11-29 on the warehouse a designer session delivered:
  E-7  plans.pdf and the PNG plans drew «غرفة مضخات الحريق» as «قيرحلا تاخضم ةفرغ»;
  E-6  report.md described an earlier iteration (one stair, rooms that do not
       exist, depths of 4.60 m drawn 4.90, a 1.8 m corridor drawn 1.5);
  E-12 no designer set held a section drawing.
Offline: the PDFs and PNGs under fixtures/designer/drawing_text were drawn with
the sandbox's pinned matplotlib 3.10.7 (shaped.* with acs_drawing_text.install(),
raw_type3.* as matplotlib draws text by default, the live failure, and
reshaped_only.pdf joined but never reordered). No provider call.
"""
from __future__ import annotations

import copy
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import acs_agent_designer as D  # noqa: E402
import acs_drawing_text as T  # noqa: E402
import acs_report_facts as R  # noqa: E402
import httpx  # noqa: E402
from test_agent_designer import FakeAPI, KEY  # noqa: E402

FIXTURES = HERE / "fixtures" / "designer" / "drawing_text"
# Where the drawings are meant to be checked (CI job «1 · Python contracts»
# installs the sandbox's matplotlib and sets it), a missing matplotlib fails
# instead of skipping (review 2026-11-30 #26).
MATPLOTLIB_REQUIRED = os.environ.get("ACS_REQUIRE_MATPLOTLIB") == "1"
VILLA = json.loads((HERE / "fixtures" / "designer" / "villa_pilot.building").read_text(encoding="utf-8"))
LIVE = "غرفة مضخات الحريق"


def warehouse():
    """The live warehouse's shape: two stairs, a 1.5 m corridor, rooms 4.90 m deep."""
    return {"meta": {"type": "warehouse"}, "site": {"w": 60, "d": 40},
            "levels": [{"id": "L0", "index": 0, "name": "الدور الأرضي", "template": "level_0"},
                       {"id": "L1", "index": 1, "name": "الدور الأول", "template": "level_1"}],
            "floors": {
                "level_0": {"rooms": [
                    {"id": "store", "name": "منطقة التخزين", "role": "storage", "rect": [0, 0, 40, 30],
                     "racks": [{"id": "r1", "aisle": 3.4}]},
                    {"id": "pump", "name": LIVE, "role": "plant", "rect": [40, 0, 5, 4.9]},
                    {"id": "office", "name": "مكتب المشرف", "role": "office", "rect": [45, 0, 4, 4.9]},
                    {"id": "c0", "name": "ممر", "role": "corridor", "rect": [40, 4.9, 20, 1.5]},
                    {"id": "sa", "name": "الدرج (أ)", "role": "stairs", "rect": [40, 6.4, 3, 6]},
                    {"id": "sb", "name": "الدرج (ب)", "role": "stairs", "rect": [57, 6.4, 3, 6]},
                    {"id": "wc", "name": "دورة مياه", "role": "bathroom", "rect": [49, 0, 2.5, 2.5]}]},
                "level_1": {"rooms": [
                    {"id": "sa1", "name": "الدرج (أ)", "role": "stairs", "rect": [40, 6.4, 3, 6]},
                    {"id": "sb1", "name": "الدرج (ب)", "role": "stairs", "rect": [57, 6.4, 3, 6]},
                    {"id": "adm", "name": "المكاتب الإدارية", "role": "office", "rect": [43, 0, 10, 4.9]},
                    {"id": "c1", "name": "ممر", "role": "corridor", "rect": [40, 4.9, 20, 1.5]}]}}}


# The live warehouse's report, as QA read it beside its drawings.
STALE_REPORT = """تصميم مبدئي للدراسة
# تقرير التصميم
المستودع من دورين، ويخدمه درج واحد يصل الدورين، ولا يوجد مصعد.
الغرف الإدارية بعمق 4.60 م، ويربطها ممر بعرض 1.8 م.

| الفراغ | الأبعاد (م) | المساحة (م²) |
|---|---|---|
| منطقة التخزين | 40.00 × 30.00 | 1200.00 |
| غرفة مضخات الحريق | 5.00 × 4.60 | 23.00 |
| غرفة الشحن والتغليف | 6.00 × 4.60 | 27.60 |
| المكاتب الإدارية | 10.00 × 4.90 | 49.00 |
| المجموع | | 1299.60 |
"""


class ArabicText(unittest.TestCase):
    def test_the_live_label_reads_wrong_and_shaping_reads_right(self):
        self.assertEqual(T.problems("قيرحلا تاخضم ةفرغ"),
                         [("unshaped", "قيرحلا"), ("unshaped", "تاخضم"), ("unshaped", "ةفرغ")])
        import arabic_reshaper
        joined_only = arabic_reshaper.reshape(LIVE)
        self.assertEqual([p for p, _ in T.problems(joined_only)], ["reversed"] * 3)
        shaped = T.ar(LIVE)
        self.assertEqual(T.problems(shaped), [])
        self.assertTrue(all(T.presentation(c) or c == " " for c in shaped), "every letter joined")
        self.assertEqual(T.ar(shaped), shaped, "shaping twice changes nothing")
        self.assertEqual(T.ar(joined_only), shaped, "text joined but not reordered is repaired")

    def test_numbers_latin_and_lines_keep_their_order(self):
        shaped = T.ar("مكتب المشرف 19.60 م²\nL0 الدور الأرضي")
        first, second = shaped.split("\n")
        self.assertIn("19.60", first)
        self.assertTrue(second.startswith("L0 "), second)
        self.assertEqual(T.problems(shaped), [])
        for value in ("", "1:100", "N", None, 12.5):
            self.assertEqual(T.ar(value), value if value is None else str(value))

    def test_the_pdfs_as_drawn(self):
        shaped = T.pdf_report(FIXTURES / "shaped.pdf")
        self.assertEqual((shaped["problems"], shaped["missing"]), ([], 0))
        for word in ("غرفة", "مضخات", "الحريق", "الدرج", "مكتب", "المشرف", "مقطع"):
            self.assertIn(word, shaped["words"])
        live = T.pdf_report((FIXTURES / "raw_type3.pdf").read_bytes())
        self.assertEqual({p["problem"] for p in live["problems"]}, {"unshaped"}, "the live failure is found")
        self.assertIn(LIVE, [T.example(p["word"], [LIVE, "الدرج (أ)"]) for p in live["problems"]])
        joined = T.pdf_report(FIXTURES / "reshaped_only.pdf")
        self.assertEqual({p["word"] for p in joined["problems"] if p["problem"] == "reversed"},
                         {"غرفة", "مضخات", "الحريق", "الدرج", "مكتب", "المشرف"})

    def test_a_room_name_is_read_within_its_own_label(self):
        """Review 38: a room name was found when its words stood anywhere in the file,
        so the labels «غرفة كبيرة» and «صالة نوم» drew «غرفة نوم»."""
        labels = [[1, ["كبيرة", "غرفة"]], [1, ["نوم", "صالة"]]]
        for name, drawn in (("غرفة نوم", False), ("صالة كبيرة", False), ("غرفة كبيرة", True), ("صالة نوم", True)):
            self.assertEqual(T.name_drawn(name, labels), drawn, name)
        # A name wrapped onto two lines, each drawn right to left, is drawn; split over pages it is not.
        self.assertTrue(T.name_drawn(LIVE, [[1, ["مضخات", "غرفة"]], [1, ["الحريق"]], [1, ["م"]]]))
        self.assertFalse(T.name_drawn(LIVE, [[1, ["مضخات", "غرفة"]], [2, ["الحريق"]]]))
        self.assertFalse(T.name_drawn(LIVE, [[1, ["مضخات", "غرفة"]], [1, ["كبيرة"]], [1, ["الحريق"]]]))
        shaped = T.pdf_report(FIXTURES / "shaped.pdf")
        self.assertEqual(shaped["labels"][0], [1, ["الحريق", "مضخات", "غرفة"]])
        for pdf in ("shaped.pdf", "raw_type3.pdf", "reshaped_only.pdf"):
            labels = T.pdf_report(FIXTURES / pdf)["labels"]
            for name in (LIVE, "الدرج (أ)", "مكتب المشرف", "مقطع أ-أ"):
                self.assertTrue(T.name_drawn(name, labels), (pdf, name))
            self.assertFalse(T.name_drawn("غرفة الحريق", labels), pdf)
        with tempfile.TemporaryDirectory() as tmp:
            result = T.check_outputs(self.outputs(tmp, "shaped.pdf", {"plan_L0.png": "shaped.png",
                                                                      "section_1.png": "shaped.png"},
                                                  names=(LIVE, "مكتب المشرف", "غرفة الحريق")))
        self.assertEqual(result["advisory"], ["room names not found as written in plans.pdf: غرفة الحريق"])

    def test_a_png_carries_the_stamp_only_when_drawn_after_install(self):
        self.assertEqual(T._png_stamp(FIXTURES / "shaped.png"), {"v": 1, "labels": 3, "problems": 0})
        self.assertIsNone(T._png_stamp(FIXTURES / "raw_type3.png"))

    def outputs(self, tmp, pdf, pngs, names=(LIVE,)):
        out = Path(tmp)
        (out / "renders").mkdir()
        (out / "plans.pdf").write_bytes((FIXTURES / pdf).read_bytes())
        for target, source in pngs.items():
            (out / "renders" / target).write_bytes((FIXTURES / source).read_bytes())
        building = {"floors": {"level_0": {"rooms": [{"name": n} for n in names]}}}
        (out / "building.json").write_text(json.dumps(building, ensure_ascii=False), encoding="utf-8")
        return str(out)

    def test_the_designers_check_passes_shaped_drawings_with_a_section(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = T.check_outputs(self.outputs(tmp, "shaped.pdf", {"plan_L0.png": "shaped.png",
                                                                      "section_1.png": "shaped.png"}))
        self.assertEqual(result["blocking"], [])
        self.assertEqual((result["module"], result["function"]), ("acs_drawing_text", "check_outputs"))

    def test_the_designers_check_blocks_the_live_drawings_and_a_missing_section(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = T.check_outputs(self.outputs(tmp, "raw_type3.pdf", {"plan_L0.png": "raw_type3.png"}))
        text = "\n".join(result["blocking"])
        self.assertIn("«%s» is letters drawn apart and reversed" % LIVE, text)
        self.assertIn("renders/plan_L0.png was saved without acs_drawing_text.install()", text)
        self.assertIn("renders/section_<n>.png is missing", text)

    def test_the_designers_check_reads_as_the_sandbox_runs_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            outputs = self.outputs(tmp, "reshaped_only.pdf", {"plan_L0.png": "shaped.png", "section_1.png": "shaped.png"})
            run = subprocess.run([sys.executable, "-I", str(ROOT / "acs_drawing_text.py"), outputs],
                                 capture_output=True, text=True, cwd=tmp)
        self.assertEqual(run.returncode, 1, run.stderr[-800:])
        self.assertIn("joined but reversed", json.loads(run.stdout)["blocking"][0])

    @unittest.skipUnless(MATPLOTLIB_REQUIRED or importlib.util.find_spec("matplotlib"), "matplotlib is not "
                         "installed here (the sandbox installs it); the fixtures above were drawn with its pinned version")
    def test_install_shapes_every_label_however_it_is_drawn(self):
        if MATPLOTLIB_REQUIRED:
            pin = next(p for p in D.ENV_PIP if p.startswith("matplotlib=="))
            self.assertIsNotNone(importlib.util.find_spec("matplotlib"),
                                 "ACS_REQUIRE_MATPLOTLIB=1 and matplotlib is missing: pip install " + pin)
            self.assertEqual("matplotlib==" + importlib.metadata.version("matplotlib"), pin,
                             "the drawings are checked with the sandbox's own matplotlib")
        script = r"""
import sys
sys.path.insert(0, %(root)r)
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
fig = plt.figure(figsize=(4, 2))
early = fig.text(0.1, 0.8, %(live)r)              # set before install(): shaped when drawn
import acs_drawing_text
acs_drawing_text.install()
fig.text(0.1, 0.5, "الدرج (أ)", family="serif")  # a font without Arabic: drawn in DejaVu Sans
fig.suptitle("مقطع أ-أ")
matplotlib.rcParams["pdf.fonttype"] = 3            # undone at save: text stays readable
fig.savefig(%(pdf)r)
fig.savefig(%(png)r, dpi=30)
"""
        with tempfile.TemporaryDirectory() as tmp:
            pdf, png = os.path.join(tmp, "p.pdf"), os.path.join(tmp, "p.png")
            run = subprocess.run([sys.executable, "-c", script % {"root": str(ROOT), "live": LIVE, "pdf": pdf,
                                                                    "png": png}], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr[-1500:])
            report = T.pdf_report(pdf)
            self.assertEqual((report["problems"], report["missing"]), ([], 0))
            self.assertTrue(T.name_drawn(LIVE, report["words"]))
            self.assertEqual(T._png_stamp(png), {"v": 1, "labels": 3, "problems": 0})


class ReportFacts(unittest.TestCase):
    # Owner decision 2026-12-01: report.md's sizes are clear, between the inside faces of the
    # walls (acs_room_dimensions; this fixture states no wall_t, so the walls are the sheets'
    # 0.15 m). These assertions pinned the centreline rectangles before: the 1.5 m corridor
    # rectangle is 1.35 m clear, the 5.00 × 4.90 pump room 4.92 × 4.83 (walled by the
    # office and the plan's outline). The rectangles stay in the facts as axis_w/axis_d.
    def test_the_facts_are_read_from_building_json(self):
        found = R.facts(warehouse())
        self.assertEqual((found["stairs"], found["lifts"], found["corridor_widths"]), (2, 0, [1.35]))
        self.assertEqual(found["corridor_axis_widths"], [1.5])
        pump = next(r for r in found["levels"][0]["rooms"] if r["name"] == LIVE)
        self.assertEqual((pump["axis_w"], pump["axis_d"]), (5, 4.9))
        villa = R.facts(D.normalise_building(copy.deepcopy(VILLA)))
        self.assertEqual((villa["stairs"], villa["lifts"], len(villa["levels"])), (1, 1, 3))

    def test_a_report_carrying_the_generated_facts_agrees(self):
        for building in (warehouse(), D.normalise_building(copy.deepcopy(VILLA))):
            report = "%s\n\n%s" % (D.STAMP_AR, R.facts_markdown(building))
            self.assertEqual(R.mismatches(report, building), [])

    def test_a_centreline_size_in_the_report_is_still_the_buildings(self):
        report = "| الفراغ | الأبعاد (م) |\n|---|---|\n| %s | محوري 5.00 × 4.90 |\n" % LIVE
        self.assertEqual(R.mismatches(report, warehouse()), [])

    def test_the_facts_measure_as_the_sheets_do(self):
        import json as _json
        import acs_room_dimensions as RD
        villa = _json.loads((ROOT / "tests/remediation/fixtures/geometry/owner_villa_plan.json").read_text(encoding="utf-8"))
        for building in (warehouse(), villa, D.normalise_building(copy.deepcopy(VILLA))):
            sizes = RD.clear_sizes(building)
            for level in R.facts(building)["levels"]:
                rooms = building["floors"][level["template"]]["rooms"]
                for room, fact in zip(rooms, level["rooms"]):
                    w, d = sizes[(level["template"], room["id"])]
                    self.assertAlmostEqual(fact["w"], w, places=3, msg=room["id"])
                    self.assertAlmostEqual(fact["d"], d, places=3, msg=room["id"])

    def test_garden_depth_is_not_a_room_depth(self):
        building = warehouse()
        building["floors"]["level_0"]["rooms"][0]["name"] = "الصالة العائلية المطلة على الحديقة"
        report = "تقصير العمق لتوفير حديقة خلفية بعمق ٦ م."
        self.assertEqual(R.mismatches(report, building), [])
        for subject in ("غرفة مطلة على الحديقة", "الصالة العائلية", "غرف الحديقة الخلفية"):
            with self.subTest(subject=subject):
                issues = R.mismatches(report + " " + subject + " بعمق 6.10 م.", building)
                self.assertEqual([(i["kind"], i["stated"]) for i in issues], [("depth", "6.10")])

    def test_a_count_of_the_guests_lifts_is_not_a_count_of_every_lift(self):
        building = {"levels": [{"index": 0, "name": "الأرضي", "template": "g"}], "floors": {"g": {"rooms": [
            {"id": "l%d" % i, "name": "مصعد %d" % i, "role": "elevator", "core_id": "l%d" % i, "rect": [3 * i, 0, 2, 2]}
            for i in range(4)]}}}
        lifts = lambda text: [i["stated"] for i in R.mismatches(text, building) if i["kind"] == "lift_count"]
        for said in ("مصعدان للنزلاء ومصعد خدمة ومصعد سيارات.", "في البهو مصعدان ضيوف.", "في المبنى 4 مصاعد."):
            self.assertEqual(lifts(said), [], said)
        for said, count in (("في المبنى مصعدان.", 2), ("5 مصاعد للنزلاء.", 5), ("عدد المصاعد: 3", 3)):
            self.assertEqual(lifts(said), [count], said)

    def test_the_live_stale_report_is_caught_point_by_point(self):
        found = {(m["kind"], str(m["stated"]), str(m["actual"])) for m in R.mismatches(STALE_REPORT, warehouse())}
        self.assertEqual(found, {
            ("stair_count", "1", "2"),
            ("unknown_room", "غرفة الشحن والتغليف", "None"),
            ("room_size", "5.00 × 4.60", "4.92 × 4.83"),
            ("corridor_width", "1.80", "1.35"),
            ("depth", "4.60", "4.75"),
        })
        said = [R.describe(m) for m in R.mismatches(STALE_REPORT, warehouse())]
        self.assertIn("عدد الأدراج في التقرير 1، وفي التصميم المحفوظ 2.", said)
        self.assertIn("يذكر التقرير «غرفة الشحن والتغليف»، ولا يوجد فراغ بهذا الاسم في التصميم المحفوظ.", said)

    def test_what_it_cannot_tie_to_the_building_is_not_judged(self):
        report = """الحد الأدنى لعرض الممر 1.2 م وفق الكود، ومصعد واحد على الأقل غير مطلوب.
ممرات الرفوف بعرض 3.4 م. عمق الرف 1.1 م. ارتداد بعمق 3 م.

| البيان | المساحة |
|---|---|
| مساحة الأرض | 2400 |
| المساحة المبنية | 1314 |

| الفراغ | المساحة (م²) |
|---|---|
| دورات المياه | 6.25 |
| الإدارة | 49 |
| المجموع | 55.25 |
"""
        self.assertEqual(R.mismatches(report, warehouse()), [])

    def test_the_report_opens_with_one_table_of_the_areas(self):
        """25 Dec 2026: a customer asked for the area of each flat and one table of the areas."""
        def flat(unit, x, w):
            return [{"id": unit + "_b", "name": "غرفة نوم", "role": "bedroom", "unit_id": unit, "rect": [x, 0, w, 4]},
                    {"id": unit + "_k", "name": "مطبخ", "role": "kitchen", "unit_id": unit, "rect": [x, 4, w, 4]}]
        rooms = flat("A", 0, 5) + flat("B", 5, 6)
        building = {"wall_t": 0.2, "site": {"w": 20, "d": 25, "features": [{"kind": "parking", "bays": 3, "rect": [1, 18, 7.5, 5.5]},
                                                              {"kind": "parking", "rect": [9, 18, 2.5, 5.5]}]},
                    "levels": [{"index": 0, "template": "g", "name": "الأرضي"}, {"index": 1, "template": "t", "name": "الأول"},
                               {"index": 2, "template": "t", "name": "الثاني"}],
                    "floors": {"g": {"rooms": rooms + [{"id": "p", "name": "فناء", "role": "courtyard", "rect": [11, 0, 5, 8]}]},
                               "t": {"rooms": rooms}}}
        self.assertEqual(R.summary_rows(building), [
            ("مساحة الأرض", "500.00 م² (20.00 × 25.00 م)"),
            ("المساحة المبنية في الدور الأرضي", "91.84 م²، أي 18% من الأرض"),      # 11.2 × 8.2, the court left out
            ("المساحة المبنية في الدور الأول", "91.84 م²"), ("المساحة المبنية في الدور الثاني", "91.84 م²"),
            ("المساحة المبنية في كل الأدوار", "275.52 م²"), ("عدد الشقق", "6"),
            ("المساحة الصافية لكل شقة في الدور الأرضي", "36.48 م²، 44.08 م²"),       # 4.8 × 3.8 twice, 5.8 × 3.8 twice
            ("المساحة الصافية لكل شقة في الدور الأول", "36.48 م²، 44.08 م²"),
            ("المساحة الصافية لكل شقة في الدور الثاني", "36.48 م²، 44.08 م²"), ("المواقف على الأرض", "4")])
        report = R.facts_markdown(building)
        self.assertLess(report.index("ملخص المساحات"), report.index("| غرفة نوم"))
        self.assertEqual(R.mismatches(report, building), [], "ACS's own table is not a statement to correct")
        # A villa: no count of flats, and a plot that was not stated is not invented.
        home = {"levels": building["levels"][:1], "floors": {"g": {"rooms": [dict(r, unit_id="villa") for r in rooms]}}}
        self.assertEqual([row[0] for row in R.summary_rows(home)], ["المساحة المبنية في الدور الأرضي"])
        self.assertEqual(R.summary_rows({}), [])

    def test_a_row_is_its_own_floors_room(self):
        """Review 86: rows were matched by base name across the building, so the
        kitchens of two floors, or two numbered bedrooms, swapped in the report passed."""
        def room(name, role, x, w, d):
            return {"id": "%s%d" % (role, x), "name": name, "role": role, "rect": [x, 0, w, d]}
        building = {"levels": [{"index": 0, "template": "g", "name": "الأرضي"},
                               {"index": 1, "template": "u", "name": "الأول"},
                               {"index": 2, "template": "u", "name": "الثاني"}],
                    "floors": {"g": {"rooms": [room("المطبخ", "kitchen", 0, 4, 4), room("صالة", "living", 4, 6, 6),
                                               room("غرفة نوم 1", "bedroom", 10, 4, 4),
                                               room("غرفة نوم 2", "bedroom", 14, 6, 5)]},
                               "u": {"rooms": [room("المطبخ", "kitchen", 0, 6, 6), room("مجلس", "living", 6, 4, 4)]}}}
        honest = R.facts_markdown(building)
        self.assertEqual(R.mismatches(honest, building), [])
        lines = honest.splitlines()
        kitchens = [i for i, line in enumerate(lines) if line.startswith("| المطبخ")]
        lines[kitchens[0]], lines[kitchens[1]] = lines[kitchens[1]], lines[kitchens[0]]
        found = R.mismatches("\n".join(lines), building)
        self.assertEqual([(m["kind"], m["stated"], m["actual"], m["room"]) for m in found],
                         [("room_size", "5.85 × 5.85", "3.85 × 3.85", "المطبخ (الدور الأرضي)"),
                          ("room_size", "3.85 × 3.85", "5.85 × 5.85", "المطبخ (الدور الأول)")])
        self.assertEqual(R.describe(found[0]),
                         "أبعاد «المطبخ (الدور الأرضي)» في التقرير 5.85 × 5.85 م، وفي التصميم المحفوظ 3.85 × 3.85 م.")
        # Two numbered bedrooms of one floor, their sizes swapped.
        lines = honest.splitlines()
        beds = [i for i, line in enumerate(lines) if line.startswith("| غرفة نوم")]
        a, b = lines[beds[0]].split("|"), lines[beds[1]].split("|")
        a[2:4], b[2:4] = b[2:4], a[2:4]
        lines[beds[0]], lines[beds[1]] = "|".join(a), "|".join(b)
        self.assertEqual([(m["kind"], m["room"]) for m in R.mismatches("\n".join(lines), building)],
                         [("room_size", "غرفة نوم 1"), ("room_size", "غرفة نوم 2")])
        # A room listed under a floor that does not have it, and the floor a table's own column names.
        table = "| الفراغ | الأبعاد (م) |\n|---|---|\n| المطبخ | 5.85 × 5.85 |\n"
        found = R.mismatches("## الدور الأرضي\n\n### المطبخ والمعيشة\n\n" + table.replace("المطبخ", "مجلس")
                             .replace("5.85 × 5.85", "3.85 × 3.85"), building)
        self.assertEqual([(m["kind"], m["stated"], m["actual"]) for m in found], [("room_floor", "الدور الأرضي", "الدور الأول، الدور الثاني")])
        self.assertEqual(R.describe(found[0]), "يذكر التقرير «مجلس» في «الدور الأرضي»، وهذا الفراغ في التصميم المحفوظ في «الدور الأول، الدور الثاني».")
        by_column = "| الدور | الفراغ | الأبعاد (م) |\n|---|---|---|\n| الدور %s | المطبخ | 5.85 × 5.85 |\n"
        self.assertEqual(R.mismatches(by_column % "الثاني", building), [], "the second floor repeats the first")
        self.assertEqual([m["kind"] for m in R.mismatches(by_column % "الأرضي", building)], ["room_size"])
        # A table under no floor's heading is judged against the whole building, as before.
        self.assertEqual(R.mismatches("## ملخص الفراغات\n\n" + table, building), [])
        self.assertEqual(R.mismatches("## الأرضي\n\n## ملخص الفراغات\n\n" + table, building), [],
                         "a heading of the same depth closes the floor's section")

    def outputs(self, tmp, report, building=None):
        out = Path(tmp)
        (out / "renders").mkdir()
        (out / "building.json").write_text(json.dumps(building or warehouse(), ensure_ascii=False), encoding="utf-8")
        for name in ("plans.pdf", "renders/plan_L0.png"):
            (out / name).write_bytes(b"x")
        (out / "report.md").write_text(report, encoding="utf-8")
        return str(out)

    def test_the_designers_check_wants_the_facts_and_nothing_older_than_the_building(self):
        with tempfile.TemporaryDirectory() as tmp:
            outputs = self.outputs(tmp, R.facts_markdown(warehouse()))
            self.assertEqual(R.check(outputs)["blocking"], [])
            later = time.time() + 5
            os.utime(os.path.join(outputs, "building.json"), (later, later))   # building.json changed last
            blocking = R.check(outputs)["blocking"]
        self.assertEqual(sorted(b.split(" ")[0] for b in blocking), ["plans.pdf", "renders/plan_L0.png", "report.md"])
        with tempfile.TemporaryDirectory() as tmp:
            blocking = R.check(self.outputs(tmp, STALE_REPORT))["blocking"]
        self.assertIn("عدد الأدراج في التقرير 1، وفي التصميم المحفوظ 2.", blocking)
        self.assertTrue(any("lacks the facts section" in b for b in blocking))

    def test_the_ministry_is_named_in_arabic(self):
        """Live 2026-12-07: the owner's report cited «MOMAH 2024 §4-2-4 (6)»."""
        import acs_agent_designer as D
        self.assertIn("«اشتراطات المباني السكنية، وزارة البلديات والإسكان (2024)», never «MOMAH»", D.SYSTEM)
        line = "\n- المطلوب 9 مواقف (1.5 موقف لكل شقة × 6 شقق، %s 2024 §4-2-4 (6)).\n"
        for word, found in (("MOMAH", True), ("MoMAH", True), ("وزارة البلديات والإسكان", False)):
            with tempfile.TemporaryDirectory() as tmp:
                blocking = R.check(self.outputs(tmp, R.facts_markdown(warehouse()) + line % word))["blocking"]
            with self.subTest(word=word):
                self.assertEqual(blocking, ["report.md names the ministry «MOMAH»: the owner reads Arabic, write "
                                            "«وزارة البلديات والإسكان»"] if found else [])

    def test_the_facts_section_is_printed_as_the_sandbox_runs_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "building.json"
            path.write_text(json.dumps(warehouse(), ensure_ascii=False), encoding="utf-8")
            run = subprocess.run([sys.executable, "-I", str(ROOT / "acs_report_facts.py"), "--markdown", str(path)],
                                 capture_output=True, text=True, cwd=tmp)
        self.assertEqual(run.returncode, 0, run.stderr[-800:])
        self.assertEqual(run.stdout, R.facts_markdown(warehouse()))
        self.assertIn("عدد الأدوار: 2 · عدد الأدراج: 2 · عدد المصاعد: 0", run.stdout)
        self.assertIn("| %s | 4.92 × 4.83 | 23.76 |" % LIVE, run.stdout)
        self.assertIn("| الفراغ | الأبعاد الصافية (م) | المساحة الصافية (م²) |", run.stdout)
        self.assertIn("الأبعاد والمساحات صافية بين الأوجه الداخلية للجدران.", run.stdout)


def flats(stair=None, floor_height=3.2, stair_rect=(7.5, 16.6, 2.6, 5.4)):
    """Round 5's ثبات-1 core: three storeys of two flats, one stair room on each, 0.2 m walls."""
    def floor(n):
        room = {"id": "stair", "name": "الدرج", "role": "stairs", "rect": list(stair_rect), "core_id": "core_1",
                "doors": [{"edge": "N", "offset": 1.3, "width": 1.0}]}
        if stair:
            room["stair"] = dict(stair)
        return {"rooms": [room,
                          {"id": "flat_%d" % n, "name": "صالة الشقة", "role": "living", "rect": [2, 3, 8.5, 13.6]},
                          {"id": "lobby_%d" % n, "name": "بهو الدرج", "role": "lobby", "rect": [7.5, 15.1, 4.8, 1.5]}]}
    return {"meta": {"type": "residential apartments"}, "site": {"w": 20, "d": 25}, "floor_height": floor_height,
            "wall_h": 3.0, "wall_t": 0.2,
            "levels": [{"id": "L%d" % i, "index": i, "name": name, "template": "level_%d" % i}
                       for i, name in enumerate(("الدور الأرضي", "الدور الأول", "الدور الثاني"))],
            "floors": {"level_%d" % i: floor(i) for i in range(3)}}


# The ثبات-1 report's stair (2026-12-06), beside ACS's 19 risers of 0.168 m.
STAIR_CLAIM = "| acs_drafting_standards | الدرج 18 قائمة بارتفاع 0.178 م ونائمة 0.28 م ضمن القيم العامة |"


class TheStairAsACSDrawsIt(unittest.TestCase):
    """Round 5 (2026-12-07): the designer's report said 18 risers of 17.8 cm; ACS's sheets
    draw 19 of 16.8 cm from the same building.json, which states no risers."""

    def test_the_facts_say_the_stair_the_sheets_draw(self):
        [figure] = R.stair_figures(flats())
        self.assertEqual({k: figure[k] for k in ("risers", "riser_m", "tread_m", "rise_m")},
                         {"risers": 19, "riser_m": 0.1684, "tread_m": 0.285, "rise_m": 3.2})
        self.assertEqual(figure["levels"], ["الدور الأرضي", "الدور الأول", "الدور الثاني"])
        text = R.facts_markdown(flats())
        self.assertIn("الدرج كما ترسمه ACS: 19 قائمة بارتفاع 16.8 سم ونائمة 28.5 سم لارتفاع 3.20 م.", text)
        self.assertEqual(R.mismatches(text, flats()), [], "the facts agree with themselves")

    def test_a_report_stating_other_risers_is_caught(self):
        found = R.mismatches(STAIR_CLAIM, flats())
        self.assertEqual([(m["kind"], m["stated"], m["actual"]) for m in found],
                         [("stair_risers", 18, "19"), ("stair_riser", "17.8", "16.8")])
        self.assertEqual([R.describe(m) for m in found],
                         ["عدد قوائم الدرج في التقرير 18، وفي التصميم المحفوظ 19.",
                          "ارتفاع قائمة الدرج في التقرير 17.8 سم، وفي التصميم المحفوظ 16.8 سم."])
        for said in ("الدرج 19 قائمة بارتفاع 16.8 سم ونائمة 28.5 سم.", "ارتفاع القائمة 0.168 م.",
                     "ارتفاع القائمة لا يزيد عن 19.6 سم، والحد الأدنى للنائمة 25.4 سم.",
                     "قائمة الغرف في الجدول أدناه."):
            self.assertEqual(R.mismatches(said, flats()), [], said)
        # The designer who wants 18 risers states them, and ACS draws 18.
        stated = flats(stair={"risers": 18})
        [figure] = R.stair_figures(stated)
        self.assertEqual((figure["risers"], figure["riser_m"]), (18, 0.1778))
        self.assertEqual(R.mismatches(STAIR_CLAIM, stated), [])

    def test_the_figures_are_the_sheets_own(self):
        import acs_plan_drafting as DR
        sys.path.insert(0, str(HERE))
        import test_dwelling_zoning as Z
        tight = flats(stair_rect=(7.5, 16.6, 2.4, 3.6))            # too short for 19 comfortable risers
        buildings = {"flats": flats(), "stated": flats(stair={"risers": 18, "tread_m": 0.27}),
                     "tight": tight, "storey 3.5": flats(floor_height=3.5), "warehouse": warehouse(),
                     "villa": D.normalise_building(copy.deepcopy(VILLA)),
                     "split levels": Z.owner_building()}
        for name, building in buildings.items():
            with self.subTest(building=name):
                model = D.normalise_building(copy.deepcopy(building))
                drawn = set()
                for level in model["levels"]:
                    if not isinstance(level.get("index"), int):
                        continue
                    for stair in DR.level_drafting(model, level["index"], [], [])["stairs"]:
                        if stair.get("basis") == "STAIR_ROOM" and not stair.get("arrival"):
                            drawn.add((stair["risers_total"], round(stair["riser_m"], 4), round(stair["tread_m"], 4)))
                said = {(f["risers"], f["riser_m"], f["tread_m"]) for f in R.stair_figures(model)}
                self.assertTrue(drawn, "the sheets draw a stair")
                self.assertEqual(said, drawn)
        self.assertNotEqual(R.stair_figures(tight)[0]["riser_m"], 0.1684, "the code risers where 19 do not fit")


class TheDesignerIsHeldToThem(unittest.TestCase):
    def test_the_helpers_go_into_the_sandbox_and_the_prompt_requires_them(self):
        for name in ("acs_drawing_text.py", "acs_report_facts.py"):
            self.assertIn(name, D.CHECK_FILES)
            self.assertIn(name[:-3], D.CHECKS_README)
        self.assertIn("import acs_drawing_text; acs_drawing_text.install()", D.SYSTEM)
        self.assertIn("never reverse it or call arabic-reshaper or python-bidi", D.SYSTEM)
        self.assertIn("acs_report_facts.py --markdown", D.SYSTEM)
        self.assertIn("whenever building.json changes, draw every", D.SYSTEM)
        self.assertIn("renders/section_1.png", D.SYSTEM)
        self.assertNotIn("pip install ezdxf", D.SYSTEM, "the environment installs the pinned packages")

    def test_the_rubric_rejects_reversed_arabic_a_stale_report_and_no_section(self):
        self.assertIn("«قيرحلا تاخضم ةفرغ» for «غرفة مضخات الحريق»", D.RUBRIC)
        self.assertIn("acs_drawing_text.py\n   /mnt/session/outputs` reports no blocking finding", D.RUBRIC)
        self.assertIn("at least one\n   renders/section_<n>.png", D.RUBRIC)
        self.assertIn("9. At least one building section is drawn from building.json", D.RUBRIC)
        self.assertIn("names no room building.json does not\n   have", D.RUBRIC)
        numbers = re.findall(r"^(\d+)\. ", D._rubric({"mode": "preserve"}), re.M)
        self.assertEqual(numbers, [str(n) for n in range(1, 16)], "criteria numbered in order")

    def test_the_environment_installs_the_pinned_packages(self):
        pins = dict(p.split("==") for p in D.ENV_PIP)
        self.assertTrue(all(re.fullmatch(r"[A-Za-z0-9_.-]+==[0-9][0-9A-Za-z.]*", p) for p in D.ENV_PIP))
        for name in ("matplotlib", "arabic-reshaper", "python-bidi", "pypdf", "pillow", "ezdxf", "shapely",
                     "trimesh", "numpy"):
            self.assertIn(name, pins)
        server = dict(re.findall(r"^([A-Za-z0-9_.-]+)==([^\s#]+)", (ROOT / "requirements.in").read_text(), re.M))
        server = {k.lower(): v for k, v in server.items()}
        for name, version in pins.items():
            if name.lower() in server:
                self.assertEqual(version, server[name.lower()], "the sandbox and the server agree on " + name)
        config = D.environment_config()
        self.assertEqual(config["packages"], {"pip": list(D.ENV_PIP)})
        self.assertEqual(config["networking"], {"type": "limited", "allow_package_managers": True})

    def test_a_changed_environment_is_a_new_one_and_an_unchanged_one_is_reused(self):
        old = {"id": "env_old0000001", "name": D.ENV_NAME}
        api = FakeAPI(environments=[old])
        env_id = D.ensure_environment(api.client())
        [created] = api.posted("/v1/environments")
        self.assertNotEqual(env_id, old["id"], "the old configuration is left to running sessions")
        self.assertEqual(created["name"], D.environment_name())
        self.assertTrue(created["name"].startswith(D.ENV_NAME + "-"))
        self.assertEqual(created["config"], D.environment_config())
        self.assertEqual(D.ensure_environment(api.client()), env_id)
        self.assertEqual(len(api.posted("/v1/environments")), 1, "created once")

    def test_a_refused_packages_field_falls_back_to_an_environment_the_task_installs_itself(self):
        """The environment's packages field is new: if the API refuses that
        configuration, every design would fail to start. The same environment
        without it is used instead, and the task installs the same pins."""
        api = FakeAPI()
        inner = api.__call__

        def refuse_packages(request):
            body = json.loads(request.content) if request.content else {}
            if request.url.path == "/v1/environments" and request.method == "POST" and "packages" in body.get("config", {}):
                return httpx.Response(400, json={"error": {"type": "invalid_request_error", "message": "config.packages: unknown"}})
            return inner(request)
        api.__call__ = refuse_packages
        client = D.Client(KEY, transport=httpx.MockTransport(refuse_packages))
        env_id = D.ensure_environment(client)
        created = [json.loads(r.content) for r in api.sent if r.url.path == "/v1/environments" and r.method == "POST"]
        self.assertEqual([c["name"] for c in created], [D.environment_name(False)], "the fallback is the one created")
        self.assertEqual(created[0]["config"], D.environment_config(False))
        self.assertNotIn("packages", created[0]["config"])
        self.assertTrue(env_id)
        self.assertIn("pip install the whole pinned set exactly as listed", D.CHECKS_README)
        # An account refusal is not a configuration refusal: it stops the start as before.
        def no_credit(request):
            if request.url.path == "/v1/environments" and request.method == "POST":
                return httpx.Response(400, json={"error": {"type": "invalid_request_error",
                                                           "message": "Your credit balance is too low to access the Anthropic API."}})
            return inner(request)
        with self.assertRaises(D.DesignerError) as refused:
            D.ensure_environment(D.Client(KEY, transport=httpx.MockTransport(no_credit)))
        self.assertEqual(refused.exception.code, "DESIGNER_PROVIDER_CREDIT")


if __name__ == "__main__":
    unittest.main(verbosity=2)
