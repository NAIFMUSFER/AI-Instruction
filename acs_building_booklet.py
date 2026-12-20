"""Compose a review booklet from one authorised, immutable designer result.

The caller selects plans, report and view files from the same designer job.
Rendered photos are stored separately, so each must also carry a matching
revision. This module reads no URLs or user paths and schedules no generation.
"""
from __future__ import annotations

from io import BytesIO
from itertools import islice
import re

_MIB = 1024 * 1024
_GREEN = ".07 .28 .23"
_INK = ".09 .18 .16"
_MUTED = ".29 .39 .36"
_PALE = ".91 .95 .93"
_WHITE = "1 1 1"
_GOLD = ".71 .52 .28"
_TITLE = "كتيّب البناء"
_VIEWS = {
    "front": "الواجهة الأمامية", "rear": "الواجهة الخلفية",
    "pool": "الفناء الجانبي", "aerial": "منظور علوي",
    "living": "صالة المعيشة", "entrance": "المدخل",
    "kitchen": "المطبخ", "majlis": "المجلس", "boys": "غرفة الأبناء",
    "master": "غرفة النوم الرئيسية",
}


def _jpeg(data):
    """Discard metadata, flatten transparency, and bound decoded memory."""
    from PIL import Image, ImageOps

    try:
        with Image.open(BytesIO(data), formats=("PNG", "JPEG", "WEBP")) as source:
            if source.width * source.height > 10_000_000 or getattr(source, "is_animated", False):
                return None
            source.thumbnail((1800, 1800), Image.Resampling.LANCZOS)
            ImageOps.exif_transpose(source, in_place=True)
            image = source
            if image.has_transparency_data:
                rgba = image.convert("RGBA")
                image = Image.new("RGB", rgba.size, "white")
                image.paste(rgba, mask=rgba.getchannel("A"))
            out = BytesIO()
            if image.mode != "RGB":
                image = image.convert("RGB")
            image.save(out, "JPEG", quality=88)
            return image.width, image.height, out.getvalue()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None


def _images(revision, previews, photos):
    remaining = 32 * _MIB
    images = []
    for is_photo, items in ((True, photos), (False, previews)):
        group = "تصوّر تخيّلي" if is_photo else "منظور المجسّم"
        for item in islice(items, 6):
            if is_photo and len(item) == 3:
                ref, name, raw = item
                if ref != revision:
                    continue
            elif not is_photo and len(item) == 2:
                name, raw = item
            else:
                continue
            if not isinstance(raw, bytes) or not 0 < len(raw) <= min(8 * _MIB, remaining):
                continue
            remaining -= len(raw)
            encoded = _jpeg(raw)
            if encoded:
                key = str(name).lower().removeprefix("view_").removesuffix(".png")
                caption = group + ("  ·  " + _VIEWS[key] if key in _VIEWS else "")
                images.append((caption, *encoded))
    return images


class _Layout:
    """A4 supplements in PDF points. Original plan sheets keep their own size."""

    def __init__(self, images, sheets):
        from acs_pdf_text import PdfUnicodeFont

        self.font = PdfUnicodeFont()
        self.images = images
        self.sheets = sheets
        self.streams = []
        self.resources = []

    def clean(self, line):
        line = re.sub(r"\b(?:openai|anthropic|claude|gpt)(?:[-.][\w.]+)*\b", "المصمم", line, flags=re.I)
        return " ".join("".join(c if ord(c) in self.font.cmap else " " for c in line).split())

    def text(self, s, y, size=12, color=_INK, *, right=553, width=511, left=None):
        x = left if left is not None else right - min(width, self.font.shape(s)[2] * size)
        self.streams[-1].append(f"{color} rg\n" + self.font.command(s, x, y, size, max_width=width))

    def rect(self, x, y, w, h, color):
        self.streams[-1].append(f"{color} rg {x} {y} {w} {h} re f")

    def image(self, i, y, height, x0=42, width=511):
        _, w, h, _ = self.images[i]
        scale = min(width / w, height / h)
        x = x0 + (width - w * scale) / 2
        base = y + (height - h * scale) / 2
        self.streams[-1].append(
            f"q {w*scale:.3f} 0 0 {h*scale:.3f} {x:.3f} {base:.3f} cm /Img{i} Do Q")
        self.resources[-1].append(i)

    def page(self, header):
        if len(self.streams) >= 80:
            raise ValueError("BOOKLET_REPORT_TOO_LONG")
        self.streams.append([])
        self.resources.append([])
        number = len(self.streams) + (self.sheets if len(self.streams) > 1 else 0)
        self.rect(42, 775, 511, 1, _PALE)
        self.text("ACS Cube", 792, 16, _GREEN, left=42)
        self.text(header, 792, 13, _GREEN, width=360)
        self.rect(42, 56, 511, 1, _PALE)
        self.text(f"{number:02}", 34, 11, _GREEN, left=42)
        self.text("دراسة مبدئية للمراجعة الهندسية قبل الترخيص والتنفيذ", 34, 10, _MUTED)
        self.y = 744

    def cover(self, title, report):
        self.page("استوديو البناء")
        self.text(_TITLE, 707, 40, _GREEN)
        self.text(title, 664, 22, _INK)
        self.rect(42, 301, 511, 325, _PALE)
        if len(self.images) > 1 and self.images[0][1] < self.images[0][2]:
            # A portrait and a wider view make better use of a landscape cover slot.
            self.image(0, 301, 325, 405, 148)
            self.image(1, 301, 325, 42, 355)
            self.text(self.images[0][0], 281, 10, _MUTED, width=148)
            self.text(self.images[1][0], 281, 10, _MUTED, right=397, width=355)
        elif self.images:
            self.image(0, 301, 325)
            self.text(self.images[0][0], 281, 10, _MUTED)
        else:
            self.rect(42, 301, 511, 325, _GREEN)
            self.text("ACS", 447, 94, _WHITE, left=69)
            self.text("Cube", 377, 57, _WHITE, left=74)
            self.rect(76, 562, 62, 4, _GOLD)
        self.text("محتويات الكتيّب", 238, 18, _GREEN)
        rows = [
            (f"المخططات الأصلية  ·  عدد اللوحات {self.sheets}", 2),
            (f"صور التصميم  ·  {len(self.images)}" if self.images else "لا توجد صور متاحة لهذه النسخة",
             self.sheets + 2 if self.images else None),
            ("تقرير التصميم" if report else "لا يوجد تقرير نصي متاح لهذه النسخة",
             self.sheets + 2 + (len(self.images) + 1) // 2 if report else None),
        ]
        for i, (label, start) in enumerate(rows):
            y = 201 - 33 * i
            self.rect(42, y - 10, 511, .8, _PALE)
            self.text(label, y, 13, _INK if start else _MUTED)
            if start:
                self.text(f"{start:02}", y, 12, _GREEN, left=42)
        self.text("تصوّر مبدئي يحتاج إلى مراجعة مهندس مختص، ولا يصلح للتنفيذ مباشرة.", 87, 12, _GREEN)

    def gallery(self):
        for i, (caption, *_) in enumerate(self.images):
            if i % 2 == 0:
                self.page("صور التصميم")
                self.text("الصور توضيحية وقد تختلف عن المخططات. اعتمد على اللوحات عند مراجعة الأبعاد.", 745, 11, _MUTED)
            base = 425 if i % 2 == 0 else 94
            self.rect(42, base, 511, 290, ".966 .97 .966")
            self.image(i, base, 290)
            self.text(caption, base - 21, 12, _GREEN)
            self.text(f"{i+1:02}", base - 21, 11, _MUTED, left=42)

    def lines(self, s, size):
        # Measure per word to keep shaping work linear on long reports.
        line = []
        width = 0
        space = self.font.shape(" ")[2] * size
        for token in s.split():
            for j in range(0, len(token), 54):
                word = token[j:j+54]
                length = self.font.shape(word)[2] * size
                if line and width + space + length > 506:
                    yield " ".join(line)
                    line, width = [], 0
                width += (space if line else 0) + length
                line.append(word)
        if line:
            yield " ".join(line)

    def ensure(self, height):
        if self.y - height < 60:
            self.page("تقرير التصميم")

    def table_row(self, row, header=False):
        self.rect(42, self.y - 8, 511, 24, _GREEN if header else _PALE)
        for cell, right, width in zip(row, (543, 330, 185), (193, 125, 133)):
            self.text(cell, self.y, 11, _WHITE if header else _INK, right=right, width=width)
        self.y -= 26

    def report(self, report):
        self.page("تقرير التصميم")
        header = None
        for raw in report.splitlines():
            line = self.clean(raw.replace("**", "").replace("`", ""))
            if not line:
                continue
            if line.startswith("|") and line.endswith("|"):
                row = [c.strip() for c in line[1:-1].split("|")]
                if all(re.fullmatch(r":?-+:?", c) for c in row):
                    continue
                if len(row) == 3 and max(map(len, row)) <= 34:
                    if header is None:
                        self.ensure(56)
                        self.table_row(row, True)
                        header = row
                    else:
                        if self.y - 26 < 60:
                            self.page("تقرير التصميم")
                            self.table_row(header, True)
                        self.table_row(row)
                    continue
            if header is not None:
                self.y -= 15
            header = None
            if line in ("---", "***"):
                self.rect(42, self.y + 3, 511, 1, _PALE)
                self.y -= 19
                continue
            heading = line.startswith("#")
            if heading:
                line = line.lstrip("# ").strip()
                self.ensure(87)
            elif line.startswith(("- ", "* ")):
                line = "• " + line[2:]
            size = 16 if heading else 12
            for part in self.lines(line, size):
                self.ensure(size + 7)
                self.text(part, self.y, size, _GREEN if heading else _INK)
                self.y -= size + 7
            self.y -= 7

    def pdf(self):
        from tools.acs_plan_pdf_export import _build_pdf

        return _build_pdf(
            ["\n".join(stream).encode("ascii") for stream in self.streams],
            unicode_font=self.font, page_sizes_mm=[(210, 297)] * len(self.streams),
            title=_TITLE, revision_id="", model_hash="", requirements_hash="",
            provenance_hash="", page_manifest_hash="")


def _add_images(writer, images):
    from pypdf.generic import NameObject as Name, NumberObject, StreamObject

    refs = []
    for _, w, h, data in images:
        obj = StreamObject()
        obj.set_data(data)
        obj.update({
            Name("/Type"): Name("/XObject"), Name("/Subtype"): Name("/Image"),
            Name("/ColorSpace"): Name("/DeviceRGB"), Name("/Filter"): Name("/DCTDecode"),
            Name("/BitsPerComponent"): NumberObject(8),
            Name("/Width"): NumberObject(w), Name("/Height"): NumberObject(h),
        })
        refs.append(writer._add_object(obj))
    return refs


def compose(*, revision_id: str, title: str, plans_pdf: bytes, report: str | bytes | None = None,
            previews=(), photos=()) -> bytes:
    """Return a single PDF. Previews are (name, data), photos (revision, name, data)."""
    from acs_upload_security import validate_pdf
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import DictionaryObject, NameObject

    if not isinstance(revision_id, str) or not revision_id.strip() or len(revision_id) > 256:
        raise ValueError("BOOKLET_REVISION_REQUIRED")
    if isinstance(report, bytes):
        report = report.decode("utf-8-sig", errors="replace")
    report = (report or "").strip()
    if len(report) > 60_000:
        raise ValueError("BOOKLET_REPORT_TOO_LONG")
    try:
        sheets = validate_pdf(plans_pdf)["pages"]
        plans = PdfReader(BytesIO(plans_pdf))
        if not sheets or len(plans.pages) != sheets:
            raise ValueError()
    except Exception as exc:
        raise ValueError("BOOKLET_INVALID_PLANS") from exc

    layout = _Layout(_images(revision_id, previews, photos), sheets)
    title = layout.clean(str(title or "")[:144]) or "مشروع معماري"
    layout.cover(title, report)
    layout.gallery()
    if report:
        layout.report(report)
    supplements = PdfReader(BytesIO(layout.pdf()))
    writer = PdfWriter()
    refs = _add_images(writer, layout.images)
    for i, sheet in enumerate(supplements.pages):
        added = writer.add_page(sheet)
        if layout.resources[i]:
            added["/Resources"][NameObject("/XObject")] = DictionaryObject({
                NameObject(f"/Img{j}"): refs[j] for j in layout.resources[i]})
        if i == 0:
            for plan in plans.pages:
                writer.add_page(plan, excluded_keys=("/Annots", "/AA", "/Metadata", "/PieceInfo", "/PresSteps"))
    writer.add_outline_item(_TITLE, 0)
    writer.add_outline_item("المخططات", 1)
    if refs:
        writer.add_outline_item("صور التصميم", sheets + 1)
    if report:
        writer.add_outline_item("تقرير التصميم", sheets + 1 + (len(refs) + 1) // 2)
    writer.add_metadata({"/Title": _TITLE + " · " + title, "/Author": "ACS Cube",
                         "/Subject": "revision=" + revision_id})
    result = BytesIO()
    writer.write(result)
    return result.getvalue()
