"""The landing's plan picture speaks Arabic (launch round 3, L3-20).

The visitor's landing shows public/showcase/villa-plan-preview.svg, the ground plan of the
showcase villa. The round-3 tester read in it «Level 0 floor plan · 1:100», «S7 · 14.31 m2»
and a bare «S27». The picture is written from the full sheet by
tools/build_showcase_plan_preview.py; these checks hold it to that sheet, word for word in
Arabic, with every room's net area kept.

    python3 tests/remediation/test_showcase_plan_preview.py
"""
import importlib.util
import re
import unittest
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
        areas = re.findall(r">S\d+ · (\d+(?:\.\d+)?) m2<", self.sheet)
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
        self.assertTrue("NOT FOR CONSTRUCTION" in self.sheet, "the full sheet itself is not changed")
        print("PASS: the picture is the full sheet's ground plan, written by the tool")


if __name__ == "__main__":
    unittest.main(verbosity=2)
