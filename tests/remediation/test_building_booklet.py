"""Offline contract for the composite designer review PDF."""
from io import BytesIO
from pathlib import Path
import sys
import unittest

from PIL import Image
from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject, StreamObject

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from acs_building_booklet import compose  # noqa: E402

REV = "rev-1"
VECTOR = b"0 0 1 RG 75 80 240 90 re S"


def plans():
    buffer = BytesIO()
    writer = PdfWriter()
    for w, h in ((850, 600), (590, 850)):
        page = writer.add_blank_page(width=w, height=h)
        contents = StreamObject()
        contents.set_data(VECTOR)
        page[NameObject("/Contents")] = writer._add_object(contents)
    writer.write(buffer)
    return buffer.getvalue()


def image(fmt, width):
    buffer = BytesIO()
    mode = "RGBA" if fmt == "PNG" else "RGB"
    Image.new(mode, (width, 120), "green").save(buffer, fmt)
    return buffer.getvalue()


def booklet(**kwargs):
    data = compose(revision_id=REV, title="فيلا الرياض", plans_pdf=plans(), **kwargs)
    return PdfReader(BytesIO(data), strict=True)


def logical(text):
    return ("\ufeff" + text).encode("utf-16be").hex().upper().encode("ascii")


class TestBuildingBooklet(unittest.TestCase):
    def test_same_revision_images_preserved_plans_and_arabic(self):
        report = "## ملخص\n| الفراغ | الأبعاد | المساحة |\n|---|---|---|\n| الصالة | 5 × 4 | 20 |"
        reader = booklet(
            report=report.encode(),
            previews=[("view_1.png", image("PNG", 190))],
            photos=[("older", "rear", image("JPEG", 211)),
                    (REV, "front", image("JPEG", 80)),
                    (REV, "living", b"invalid")])
        self.assertEqual(len(reader.pages), 5)
        self.assertIn("revision=" + REV, reader.metadata.subject)
        cover = reader.pages[0].get_contents().get_data()
        self.assertIn(logical("كتيّب البناء"), cover)
        self.assertIn(logical("فيلا الرياض"), cover)
        self.assertIn(logical("تصوّر مبدئي يحتاج إلى مراجعة مهندس مختص، ولا يصلح للتنفيذ مباشرة."), cover)
        for index, size in enumerate(((850, 600), (590, 850)), 1):
            page = reader.pages[index]
            self.assertEqual((page.mediabox.width, page.mediabox.height), size)
            self.assertEqual(page.get_contents().get_data(), VECTOR)
        gallery = reader.pages[3]["/Resources"]["/XObject"]
        self.assertEqual(sorted(v.get_object()["/Width"] for v in gallery.values()), [80, 190])
        self.assertTrue(all(v.get_object()["/Filter"] == "/DCTDecode" for v in gallery.values()))
        text = reader.pages[4].get_contents().get_data()
        self.assertIn(logical("ملخص"), text)
        self.assertIn(logical("الصالة"), text)
        self.assertNotIn(logical("---"), text)
        self.assertEqual([reader.get_destination_page_number(d) for d in reader.outline], [0, 1, 3, 4])

    def test_absent_and_empty_report(self):
        for args in ({}, {"report": b"  \n"}):
            with self.subTest(args=args):
                reader = booklet(**args)
                self.assertEqual(len(reader.pages), 3)
                cover = reader.pages[0].get_contents().get_data()
                self.assertIn(logical("لا يوجد تقرير نصي متاح لهذه النسخة"), cover)
                self.assertIn(logical("لا توجد صور متاحة لهذه النسخة"), cover)

    def test_reject_missing_revision_invalid_plan_and_oversize_report(self):
        with self.assertRaisesRegex(ValueError, "REVISION_REQUIRED"):
            compose(revision_id="", title="", plans_pdf=plans())
        with self.assertRaisesRegex(ValueError, "INVALID_PLANS"):
            compose(revision_id=REV, title="", plans_pdf=b"not PDF")
        with self.assertRaisesRegex(ValueError, "REPORT_TOO_LONG"):
            booklet(report="x" * 60001)

    def test_report_table_repeats_header_and_keeps_final_row(self):
        report = "| غرفة | الأبعاد | المساحة |\n" + "| صالة | 4 × 5 | 20 |\n" * 45
        reader = booklet(report=report + "| المجموع | | 900 |")
        self.assertEqual(len(reader.pages), 5)
        for n in (3, 4):
            self.assertIn(logical("الأبعاد"), reader.pages[n].get_contents().get_data())
        self.assertIn(logical("المجموع"), reader.pages[4].get_contents().get_data())


if __name__ == "__main__":
    unittest.main()
