"""Audit SEC-06: an uploaded PDF that runs a script or a program, or carries a file
inside it, is refused; an ordinary drawing still passes.

validate_pdf accepted «%PDF-» anywhere in the first 1024 bytes and never looked
for actions or attachments, and the original is stored and handed back as it came.
The signature must now open the file (a byte-order mark or blank bytes before it
are allowed), and a document script, a script or program action (opening the file,
a page, a link, a form field, or chained after another action) or an embedded file
refuses the upload with PDF_ACTIVE_CONTENT and an Arabic reason. The opening view,
links to web pages and the app's own drawing sheets are not refused. Offline.
"""
from __future__ import annotations

import base64
import io
import unittest
from pathlib import Path

import pypdf
from pypdf.actions import JavaScript
from pypdf.annotations import Link
from pypdf.generic import ArrayObject, DictionaryObject, NameObject, TextStringObject

import acs_plan_sources as SOURCES
import acs_upload_security as U

ROOT = Path(__file__).resolve().parents[2]
N = NameObject


def written(build=None):
    writer = pypdf.PdfWriter()
    writer.add_blank_page(842, 595)
    if build:
        build(writer)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def by_hand(catalog_extra):
    """A one-page PDF written by hand, so a name can carry a #xx escape."""
    objects = [b"<< /Type /Catalog /Pages 2 0 R " + catalog_extra + b" >>",
               b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 842 595] >>"]
    out = bytearray(b"%PDF-1.7\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % at for at in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)


def js(code="app.alert(1)"):
    return DictionaryObject({N("/S"): N("/JavaScript"), N("/JS"): TextStringObject(code)})


def scripted_pdf():
    return written(lambda w: w.add_open_action(JavaScript("app.alert(1);")))


class Refused(unittest.TestCase):
    def assertRefused(self, data, code="PDF_ACTIVE_CONTENT"):
        with self.assertRaises(U.UploadRejected) as caught:
            U.validate_pdf(data)
        self.assertEqual(caught.exception.code, code, caught.exception.detail)
        self.assertNotIn("JavaScript", caught.exception.message_ar)
        return caught.exception

    def test_a_document_script(self):
        refused = self.assertRefused(scripted_pdf())
        self.assertIn("حفاظًا على أمان", refused.message_ar)

    def test_an_embedded_file(self):
        self.assertRefused(written(lambda w: w.add_attachment("run.bat", b"calc.exe")))

    def test_a_program_launched_on_opening(self):
        launch = DictionaryObject({N("/S"): N("/Launch"), N("/F"): TextStringObject("calc.exe")})
        self.assertRefused(written(lambda w: w._root_object.__setitem__(N("/OpenAction"), launch)))

    def test_a_script_chained_after_a_link(self):
        def build(w):
            first = DictionaryObject({N("/S"): N("/URI"), N("/URI"): TextStringObject("https://example.com"),
                                      N("/Next"): js()})
            w.pages[0][N("/AA")] = DictionaryObject({N("/O"): first})
        self.assertRefused(written(build))

    def test_a_link_that_runs_a_script(self):
        def build(w):
            annot = DictionaryObject({N("/Type"): N("/Annot"), N("/Subtype"): N("/Link"),
                                      N("/Rect"): ArrayObject([pypdf.generic.FloatObject(v) for v in (0, 0, 9, 9)]),
                                      N("/A"): js()})
            w.add_annotation(0, annot)
        self.assertRefused(written(build))

    def test_a_file_attachment_annotation(self):
        def build(w):
            annot = DictionaryObject({N("/Type"): N("/Annot"), N("/Subtype"): N("/FileAttachment"),
                                      N("/Rect"): ArrayObject([pypdf.generic.FloatObject(v) for v in (0, 0, 9, 9)])})
            w.add_annotation(0, annot)
        self.assertRefused(written(build))

    def test_a_form_field_script(self):
        def build(w):
            field = DictionaryObject({N("/FT"): N("/Tx"), N("/T"): TextStringObject("x"),
                                      N("/AA"): DictionaryObject({N("/K"): js()})})
            w._root_object[N("/AcroForm")] = DictionaryObject(
                {N("/Fields"): ArrayObject([w._add_object(field)])})
        self.assertRefused(written(build))

    def test_an_escaped_name_is_read_as_the_viewer_reads_it(self):
        self.assertRefused(by_hand(b"/OpenAction << /S /Java#53cript /JS (app.alert(1)) >>"))

    def test_something_else_first(self):
        page = b"<html><body><script>alert(1)</script></body></html>\n"
        self.assertRefused(page + written(), "PDF_BAD_SIGNATURE")

    def test_the_workspace_upload_says_why_in_arabic(self):
        refused = SOURCES.validate_upload({
            "action": "upload", "source_id": "11111111-1111-4111-8111-111111111111", "name": "plan.pdf",
            "media_type": "application/pdf", "page": 1,
            "data_base64": base64.b64encode(scripted_pdf()).decode()})
        self.assertEqual(refused["error"]["code"], "INVALID_PLAN_SOURCE")
        self.assertIn("برنامج يعمل عند فتحه", refused["error"]["message"])

class Accepted(unittest.TestCase):
    """Ordinary PDFs must still pass (the owner's drawings, the app's own sheets)."""

    def test_a_plain_pdf(self):
        self.assertEqual(U.validate_pdf(written())["pages"], 1)

    def test_an_opening_view_and_a_web_link(self):
        def build(w):
            w._root_object[N("/OpenAction")] = ArrayObject([w.pages[0].indirect_reference, N("/Fit")])
            w.add_annotation(0, Link(rect=(10, 10, 90, 30), url="https://example.com/plan"))
        self.assertEqual(U.validate_pdf(written(build))["pages"], 1)

    def test_blank_bytes_or_a_byte_order_mark_before_the_signature(self):
        for lead in (b"\r\n", b"\xef\xbb\xbf", b"\x00\x00 "):
            self.assertEqual(U.validate_pdf(lead + written())["pages"], 1, lead)

    def test_the_apps_own_sheets_and_arabic_drawings(self):
        for rel in ("docs/delivery/2026-11-23/geometry/approved-arabic.pdf",
                    "docs/delivery/2026-11-10/evidence/legacy-arabic.pdf",
                    "tests/phase9/outputs/villa_glazed_sheets.pdf",
                    "tests/phase9/outputs/clash_mep_sheets.pdf",
                    "tests/remediation/fixtures/designer/drawing_text/raw_type3.pdf"):
            self.assertGreaterEqual(U.validate_pdf((ROOT / rel).read_bytes())["pages"], 1, rel)

    def test_the_code_is_declared(self):
        self.assertIn("PDF_ACTIVE_CONTENT", U.SPEC["issue_codes"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
