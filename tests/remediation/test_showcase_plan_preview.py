"""The landing's plan picture and the full sheet it opens speak Arabic (launch rounds 3 and 4).

The visitor's landing shows public/showcase/villa-plan-preview.svg, the ground plan of the
showcase villa. The round-3 tester read in it «Level 0 floor plan · 1:100», «S7 · 14.31 m2»
and a bare «S27». Round 4 read the same English in the full sheet «فتح اللوحة كاملة» opens
(public/showcase/villa-plan.svg): the tab title «ACS plan V1 — level 0», the title-block
lines «Level 0 floor plan», «A-101 · 1 / 2», «Scale 1:100 at A1 · 1 unit = 1 m», the working
hashes and «CONCEPT PLAN - NOT FOR CONSTRUCTION». Both are written by
tools/build_showcase_plan_preview.py; these checks hold the sheet to Arabic, with every
room's net area kept, and the picture to that sheet, word for word.

    python3 tests/remediation/test_showcase_plan_preview.py
"""
import importlib.util
import re
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("showcase_preview", ROOT / "tools/build_showcase_plan_preview.py")
TOOL = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(TOOL)
PREVIEW = ROOT / "public/showcase/villa-plan-preview.svg"
SHEET = ROOT / "public/showcase/villa-plan.svg"


def words(svg):
    return [(tag, body) for tag in ("text", "title", "desc")
            for body in re.findall(r"<%s\b[^>]*>([^<]*)</%s>" % (tag, tag), svg)]


class LandingPlanPicture(unittest.TestCase):
    def setUp(self):
        self.preview = PREVIEW.read_text(encoding="utf-8")
        self.sheet = SHEET.read_text(encoding="utf-8")

    def test_no_latin_word_in_the_picture(self):
        latin = [(tag, body) for tag, body in words(self.preview) if re.search(r"[A-Za-z]", body)]
        self.assertEqual(latin, [], "the landing's plan picture has English or codes in it")
        self.assertNotIn("<metadata", self.preview)
        print("PASS: every word of the landing's plan picture is Arabic")

    def test_every_room_keeps_its_net_area(self):
        areas = re.findall(r'data-layer="A-AREA-IDEN"[^>]*>(\d+(?:\.\d+)?) م²<', self.sheet)
        self.assertGreater(len(areas), 15)
        for area in areas:
            self.assertTrue(">%s م²<" % area in self.preview, "the room of %s m2 has no «%s م²» on the picture" % (area, area))
        for words_ in (">المقياس 1:100<", ">5 م<", "مخطط الدور الأرضي"):
            self.assertTrue(words_ in self.preview, "the picture has no %s" % words_)
        print("PASS: every room's net area is on the picture in square metres, with its scale")

    def test_the_picture_is_the_sheet_cropped_to_the_ground_plan(self):
        self.assertTrue(TOOL.generate(self.sheet) == self.preview,
                        "the picture is not what tools/build_showcase_plan_preview.py writes from the sheet")
        self.assertIn('viewBox="236 64 296 458"', self.preview.split(">", 1)[0])
        self.assertTrue(TOOL.arabic_sheet(self.sheet) == self.sheet, "the full sheet is what the tool writes")
        print("PASS: the picture is the full sheet's ground plan, written by the tool")

    def test_the_full_sheet_speaks_arabic(self):
        # Every word a visitor reads on the sheet, its tab title and what a screen reader
        # reads: Arabic, the brand «ACS» and the paper size «A1» alone keeping their letters.
        latin = [(tag, body) for tag, body in words(self.sheet)
                 if re.search(r"[A-Za-z]", re.sub(r"\b(?:ACS|A1)\b", "", body))]
        self.assertEqual(latin, [], "the full sheet has English or codes in it")
        title = re.search(r'<title id="plan-title">([^<]*)</title>', self.sheet).group(1)
        self.assertEqual(title, "مخطط الدور الأرضي — فيلا سكنية بفناء داخلي ومسبح")
        for line in ("مخطط الدور الأرضي", "المقياس 1:100 على ورق A1", "المقياس 1:100", "5 م", "ش", "(م²)",
                     "ليست للتنفيذ · الامتثال النظامي والإنشائي غير متحقق"):
            self.assertIn(">%s<" % line if not line.startswith("(") else line, self.sheet, "the sheet has no %s" % line)
        # Every room's net area, from its own description, is in the area table, with its number.
        rooms = re.findall(r"<desc>صافي [^<]* · المساحة الصافية (\d+(?:\.\d+)?) م² · [^<]*</desc>", self.sheet)
        self.assertEqual(len(rooms), 27, "every room has an Arabic description")
        cells = re.findall(r'x="779"[^>]*>(\d+(?:\.\d+)?) م²<', self.sheet)
        self.assertEqual(sorted(cells), sorted(rooms), "the area table lists every room's net area")
        numbers = re.findall(r'x="827"[^>]*>(\d+)</text>', self.sheet)
        self.assertEqual(numbers, [str(n) for n in range(1, 28)], "the table numbers its rooms 1 to 27")
        print("PASS: every word of the full sheet is Arabic, with every room's net area in its table")

    def test_the_full_sheet_is_a_drawing_that_sets_arabic_right_to_left(self):
        root = ET.fromstring(self.sheet)
        self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
        # The A1 sheet in millimetres, fitted to the window it is opened in (re-verify 2026-12-09,
        # N7: at 841 × 594 mm a phone showed a third of it).
        self.assertEqual((root.get("width"), root.get("height"), root.get("viewBox")), ("100%", "100%", "0 0 841 594"))
        self.assertEqual((root.get("data-acs-paper"), root.get("data-acs-scale")), ("A1", "1:100"))
        # The page's CSP (style-src 'self') blocks a <style> block and style= attributes when the
        # sheet is opened on its own, so its look is carried by presentation attributes only.
        self.assertEqual(list(root.iter("{http://www.w3.org/2000/svg}style")), [], "no <style> block")
        self.assertNotRegex(self.sheet, r"\sstyle\s*=", "no style= attribute")
        self.assertRegex(root.get("font-family") or "", r"^'Noto Naskh Arabic','Noto Sans Arabic',")
        texts = list(root.iter("{http://www.w3.org/2000/svg}text"))
        arabic = [t for t in texts if re.search(r"[\u0600-\u06FF]", t.text or "")]
        self.assertGreater(len(arabic), 100)
        self.assertEqual([t.text for t in arabic if t.get("direction") != "rtl"], [],
                         "an Arabic line not set right to left")
        # A cell of the area table set right to left keeps its column: anchored by its right
        # edge like the column's Arabic heading «الصافية».
        heading = next(t for t in texts if t.text == "الصافية")
        cell = next(t for t in texts if t.text == "3.15 م²" and t.get("x") == heading.get("x"))
        self.assertEqual((cell.get("direction"), cell.get("text-anchor")), ("rtl", heading.get("text-anchor")))
        self.assertIn("<metadata>", self.sheet, "the sheet keeps its drafting record")
        print("PASS: the full sheet is a valid drawing that sets its Arabic right to left in its place")


if __name__ == "__main__":
    unittest.main(verbosity=2)
