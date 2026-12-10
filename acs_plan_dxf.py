"""The owner's own plan as a DXF file (owner 2026-11-30: «صوره ... او ملف بيدي أف او غيره»).

An owner who has the drawing in AutoCAD can upload the DXF itself instead of a
photo or a PDF of it. This module is the only place that opens such a file:

  check  -> the bytes are a text or binary DXF of a version ezdxf reads (R12 to
            2018), at most 5 MB, not a DWG; ezdxf.recover parses it in memory.
            Nothing in the file is executed: no external reference, image,
            font path or script it names is opened (ImagePolicy.RECT, and the
            document has no directory to resolve paths against).
  bound  -> the drawable entities, counted with the content of every block
            reference, stay under MAX_ENTITIES, and drawing stops at
            RENDER_SECONDS: a hostile file is refused, never drawn for minutes.
  views  -> model space drawn once into a recording; floors laid side by side
            (separated by empty space) become parts the owner picks like PDF
            pages: page 1 is the whole drawing, pages 2.. each part.
  units  -> $INSUNITS when it is a length unit and gives a building-sized
            drawing; else the unit the written dimensions imply; else an
            assumption from the drawing's size, always said as one.
  render -> the chosen view as a black-on-white PNG at the vision read's 2576 px
            long side (filled hatches light grey, text kept, Arabic shaped
            and right to left).
  rooms  -> the closed outline (a closed polyline, else the walls drawn
            around it) of every room name written in the view, in metres in
            the read's frame: the read takes each room's size and place from
            the file, never from the picture (live QA 2026-11-30, N-2).

The caller (acs_plan_sources) stores the original DXF and the PNG; the PNG is
what the plan read sees, with the file's rooms as data (each room it returns
takes the file's rectangle), and the designer gets both with the DXF named as
the authority for dimensions. Owner-facing messages are Arabic; DWG is refused with
the steps to export DXF or PDF from AutoCAD (no open DWG converter ships in the
Debian/Ubuntu archives this image is built from; see the PR of 2026-11-30).
"""
from __future__ import annotations

import io
import math
import re
import time
from pathlib import Path

MEDIA = "image/vnd.dxf"
MAX_BYTES = 5 * 1024 * 1024            # the plan bucket's object limit
MAX_ENTITIES = 150_000                 # drawable entities, block content counted per reference
RENDER_SECONDS = 25.0                  # the CPU pool gives a task 45 s
MAX_PARTS = 8
LONG_SIDE = 2576                       # acs_upload_security.VISION_MAX_SIDE
MARGIN = 0.03                          # white border around the drawing, per side
SUPERSAMPLE = 2
FONT_DIR = Path(__file__).resolve().parent / "assets" / "fonts"

VERSIONS = {"AC1009": "R12", "AC1012": "R13", "AC1014": "R14", "AC1015": "2000", "AC1018": "2004",
            "AC1021": "2007", "AC1024": "2010", "AC1027": "2013", "AC1032": "2018"}
# $INSUNITS codes that are lengths a building is drawn in, and their metre factor.
INSUNITS = {1: "in", 2: "ft", 4: "mm", 5: "cm", 6: "m", 14: "dm"}
TO_M = {"mm": 0.001, "cm": 0.01, "dm": 0.1, "m": 1.0, "in": 0.0254, "ft": 0.3048}
OWNER_UNITS = ("mm", "cm", "m", "in", "ft")          # what the owner may choose when the file is silent
UNIT_AR = {"mm": "المليمتر", "cm": "السنتيمتر", "dm": "الديسيمتر", "m": "المتر", "in": "البوصة", "ft": "القدم"}
UNIT_EN = {"mm": "millimetres", "cm": "centimetres", "dm": "decimetres", "m": "metres", "in": "inches", "ft": "feet"}
PLAUSIBLE_M = (2.0, 1000.0)            # a drawing's longest part, in metres, for a stated unit
TYPICAL_M = (8.0, 150.0)               # ... and for an assumed one

FILL_KINDS = frozenset({"HATCH", "MPOLYGON"})
SKIP_KINDS = frozenset({"WIPEOUT"})
TEXT_KINDS = ("TEXT", "MTEXT", "ATTRIB")

# AutoCAD's own words (it has no Arabic interface), so the owner finds them on screen.
EXPORT_STEPS = ("في أوتوكاد افتح الملف ثم: «Save As» (حفظ باسم) ← من «Files of type» اختر «AutoCAD 2018 DXF (*.dxf)» "
                "← «Save». أو اطبعه PDF: «Plot» (طباعة) ← في «Printer/plotter» اختر «DWG To PDF.pc3» ← «OK». "
                "ثم ارفع الملف الناتج.")
DWG_MESSAGE = "ملفات DWG لا نفتحها مباشرة. " + EXPORT_STEPS


def _rejected(code, message_ar, detail=""):
    import acs_upload_security as U
    return U.UploadRejected(code, message_ar, detail)


def is_dwg(data):
    """A DWG starts with its version string (AC1012 ... AC1032), a DXF never does."""
    head = bytes(data[:6])
    return len(head) == 6 and head[:4] == b"AC10" and head[4:6].isdigit()


def _acadver(data):
    head = bytes(data[:65536]).decode("latin-1")
    found = re.search(r"\$ACADVER\s*\r?\n\s*1\s*\r?\n\s*(\S+)", head)
    return found.group(1).strip() if found else None


def load(data):
    """The parsed document, or UploadRejected with what the owner can do."""
    if not isinstance(data, (bytes, bytearray, memoryview)) or not data:
        raise _rejected("DXF_MALFORMED", "الملف فارغ. اختر ملف DXF صالحًا ثم ارفعه.", "empty dxf")
    data = bytes(data)
    if is_dwg(data):
        raise _rejected("DWG_NOT_SUPPORTED", DWG_MESSAGE, "dwg payload")
    if len(data) > MAX_BYTES:
        raise _rejected("DXF_TOO_LARGE", "ملف DXF أكبر من 5 ميغابايت. احذف منه الطبقات غير اللازمة (الأثاث، التشجير، "
                        "التهشير) واحفظه من جديد، أو اطبعه PDF، ثم ارفعه.", "dxf bytes %d" % len(data))
    import acs_upload_security as U
    binary = data.startswith(b"AutoCAD Binary DXF")
    if not binary and U.sniff(data) != "dxf":
        raise _rejected("DXF_MALFORMED", "الملف لا يبدو ملف DXF. صدّره من برنامج الرسم بصيغة DXF ثم ارفعه.",
                        "not a dxf")
    if not binary:
        U.validate_dxf_bytes(data)       # sections present and closed
        if not data.rstrip(b" \t\r\n\x00\x1a").endswith(b"EOF"):
            raise _rejected("DXF_MALFORMED", "ملف DXF ناقص: لم يكتمل حفظه أو رفعه. احفظه من البرنامج من جديد بصيغة DXF "
                            "ثم ارفعه.", "no EOF marker")
    version = None if binary else _acadver(data)
    if version is not None and version not in VERSIONS:
        raise _rejected("DXF_VERSION_UNSUPPORTED", "نسخة ملف DXF هذه غير مدعومة. " + EXPORT_STEPS, "acadver %r" % version[:16])
    import ezdxf
    from ezdxf import recover
    try:
        if binary:
            from ezdxf.document import Drawing
            from ezdxf.lldxf.tagger import binary_tags_loader
            doc = Drawing.load(binary_tags_loader(data, errors="surrogateescape"))
            doc.audit()
        else:
            doc, _auditor = recover.read(io.BytesIO(data))
    except Exception as exc:              # any parser failure is the file's, never a 500
        raise _rejected("DXF_MALFORMED", "تعذّر قراءة ملف DXF؛ يبدو تالفًا أو غير مكتمل. احفظه من البرنامج من جديد "
                        "بصيغة DXF ثم ارفعه.", "parse failed: %s" % type(exc).__name__) from None
    if doc.dxfversion not in VERSIONS:
        raise _rejected("DXF_VERSION_UNSUPPORTED", "نسخة ملف DXF هذه غير مدعومة. " + EXPORT_STEPS,
                        "dxfversion %r" % str(doc.dxfversion)[:16])
    del ezdxf
    return doc


def expanded_count(doc, limit=MAX_ENTITIES):
    """Drawable entities in model space, each block reference counted with its
    block's content (and its array). Stops counting past ``limit``."""
    sizes, active = {}, set()

    def block_size(name):
        if name in sizes:
            return sizes[name]
        if name in active or len(active) > 32:      # a block that holds itself, or nesting past AutoCAD's own
            return 0
        block = doc.blocks.get(name)
        if block is None:
            return 0
        active.add(name)
        total = 0
        for entity in block:
            total += entity_size(entity)
            if total > limit:
                break
        active.discard(name)
        sizes[name] = total
        return total

    def entity_size(entity):
        kind = entity.dxftype()
        if kind == "INSERT":
            d = entity.dxf
            copies = max(1, int(d.get("row_count", 1) or 1)) * max(1, int(d.get("column_count", 1) or 1))
            return 1 + copies * block_size(d.name) + len(entity.attribs)
        if kind == "DIMENSION":
            name = entity.dxf.get("geometry")
            return 1 + (block_size(name) if name else 8)
        return 1

    total = 0
    for entity in doc.modelspace():
        total += entity_size(entity)
        if total > limit:
            return total
    return total


class _Deadline(Exception):
    pass


def _recorder_class():
    from ezdxf.addons.drawing.recorder import Recorder

    class TaggedRecorder(Recorder):
        """Records like ezdxf's Recorder, and tags each record with the kind of
        entity that drew it (a hatch fill is drawn grey, text and lines black)."""

        def __init__(self, deadline):
            super().__init__()
            self.kinds, self.deadline, self.calls = [], deadline, 0

        def enter_entity(self, entity, properties):
            self.kinds.append(entity.dxftype())
            self.calls += 1
            if self.calls % 256 == 0 and time.monotonic() > self.deadline:
                raise _Deadline()

        def exit_entity(self, entity):
            if self.kinds:
                self.kinds.pop()

        def store(self, record, properties):
            super().store(record, properties)
            record.acs_kind = self.kinds[-1] if self.kinds else ""
            record.acs_width = properties.lineweight

    return TaggedRecorder


def _fonts():
    """Text needs a TrueType font; the slim image has none but the repository's DejaVu Sans."""
    from ezdxf.fonts import fonts
    if not fonts.font_manager.has_font("DejaVuSans.ttf") and FONT_DIR.is_dir():
        fonts.font_manager.build([str(FONT_DIR)], support_dirs=False)


def _shaped_text():
    """ezdxf's text engine, with Arabic shaped first (live QA 2026-11-30, N-3).

    ezdxf draws a string's characters left to right as stored and does not join
    Arabic letters, so «الدور الأرضي» was drawn «يضرألا رودلا» in the preview the
    owner and the read see. A DXF stores text as typed; here every Arabic string
    is shaped and put in drawing order (acs_drawing_text.ar, the pipeline of the
    designer's drawings and of ACS's PDF exports) before it is measured or drawn,
    in DejaVu Sans, which holds the joined forms. Other text is drawn as before."""
    from ezdxf.addons.drawing.unified_text_renderer import UnifiedTextRenderer
    from ezdxf.fonts import fonts
    import acs_drawing_text as T
    arabic_face = fonts.FontFace(filename="DejaVuSans.ttf", family="DejaVu Sans")

    class ShapedText(UnifiedTextRenderer):
        @staticmethod
        def _shaped(text, font_face):
            return (T.ar(text), arabic_face) if T.has_arabic(text) else (text, font_face)

        def get_text_path(self, text, font_face, cap_height=1.0):
            return super().get_text_path(*self._shaped(text, font_face), cap_height)

        def get_text_glyph_paths(self, text, font_face, cap_height=1.0):
            return super().get_text_glyph_paths(*self._shaped(text, font_face), cap_height)

        def get_text_line_width(self, text, font_face, cap_height=1.0):
            return super().get_text_line_width(*self._shaped(text, font_face), cap_height)

    return ShapedText()


# The preview's lettering, stamped on the part it draws (cad_view "text"). A
# preview saved before the Arabic was shaped (#270) has no stamp and draws
# «الدور الأرضي» as «يضرألا رودلا»: it is drawn again from the stored file when
# it is served (acs_plan_sources.preview_of), never shown as saved (A4-5).
PREVIEW_TEXT = "ar-shaped"


def stale_preview(row) -> bool:
    """True for a saved DXF part whose preview was drawn before Arabic was shaped."""
    view = row.get("cad_view") if isinstance(row, dict) else None
    return row.get("media_type") == MEDIA and isinstance(view, dict) and view.get("text") != PREVIEW_TEXT


def record(doc, seconds=RENDER_SECONDS):
    """Model space drawn once into tagged records; layers as the file sets them
    (if that shows nothing, every layer)."""
    from ezdxf.addons import acadctb
    from ezdxf.addons.drawing import Frontend, RenderContext
    from ezdxf.addons.drawing.config import (BackgroundPolicy, ColorPolicy, Configuration, ImagePolicy,
                                             ProxyGraphicPolicy)
    _fonts()
    config = Configuration(color_policy=ColorPolicy.BLACK, background_policy=BackgroundPolicy.WHITE,
                           image_policy=ImagePolicy.RECT, proxy_graphic_policy=ProxyGraphicPolicy.SHOW,
                           hatching_timeout=2.0, infinite_line_length=1.0)
    deadline = time.monotonic() + seconds
    Tagged = _recorder_class()
    shaped = _shaped_text()
    for every_layer in (False, True):
        # An explicit plot style table: without it ezdxf opens the .ctb file the
        # DXF's layout names, a path an uploaded file must never choose.
        ctx = RenderContext(doc, ctb=acadctb.new_ctb())
        if every_layer:
            def show(layers):
                for layer in layers:
                    layer.is_visible = True
            ctx.set_layer_properties_override(show)
        recorder = Tagged(deadline)
        frontend = Frontend(ctx, recorder, config=config)
        frontend.pipeline.text_engine = shaped        # Arabic joined and right to left
        try:
            frontend.draw_layout(doc.modelspace(), finalize=True)
        except _Deadline:
            raise _rejected("DXF_TOO_COMPLEX", "رسم هذا الملف أخذ وقتًا أطول من المسموح لكثرة تفاصيله. احذف منه الطبقات "
                            "غير اللازمة (الأثاث، التشجير، التهشير)، أو اطبعه PDF، ثم ارفعه.", "render deadline") from None
        records = [r for r in recorder.records if getattr(r, "acs_kind", "") not in SKIP_KINDS]
        boxes = []
        for r in records:
            box = r.bbox()
            if box.has_data and all(math.isfinite(v) for v in (box.extmin.x, box.extmin.y, box.extmax.x, box.extmax.y)):
                boxes.append((r, (box.extmin.x, box.extmin.y, box.extmax.x, box.extmax.y)))
        if boxes:
            return boxes
    raise _rejected("DXF_EMPTY", "لا يظهر في مساحة الرسم (Model) شيء نرسمه. افتح الملف في أوتوكاد وتأكد أن المخطط في "
                    "Model وليس في لوحة Layout فقط، أو اطبعه PDF ثم ارفعه.", "no drawable content")


# ── views: the whole drawing and the floors laid side by side in it ──────────
def _union(boxes):
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


SHEET_GAP_MIN = 0.005       # a band between parts is at least this share of the whole drawing


def _cuts(order, axis, band, extent):
    """[(index, width)]: the empty bands along ``axis`` between the items of
    ``order`` (sorted by their start) that part the drawing. A band parts it
    when it is wider than ``band`` of the whole, or of the wider of the two
    parts it lies between: sheets laid side by side (ACS's own DXF of every
    level, review 27) stand a few metres apart, a small share of a long row of
    sheets but plain beside each sheet. A band narrower than SHEET_GAP_MIN of
    the whole never parts it (scattered small items are not sheets)."""
    gaps, reach = [], order[0][1][axis + 2]
    for i in range(1, len(order)):
        start = order[i][1][axis]
        if start - reach > SHEET_GAP_MIN * extent:
            gaps.append((i, start - reach, reach))
        reach = max(reach, order[i][1][axis + 2])
    end = reach
    while gaps:
        # Each part's extent: from its first item's start to the reach before the next band.
        starts = [order[0][1][axis]] + [order[i][1][axis] for i, _, _ in gaps]
        ends = [r for _, _, r in gaps] + [end]
        kept = [g for k, g in enumerate(gaps)
                if g[1] > band * extent or g[1] > band * max(ends[k] - starts[k], ends[k + 1] - starts[k + 1])]
        if len(kept) == len(gaps):
            break
        gaps = kept
    return [(i, g) for i, g, _ in gaps]


def _split(items, depth=0):
    """XY-cut: split at every empty band wider than 4 % of the group (or of the
    parts on each side of it, _cuts) along the axis with the widest band;
    recurse in each piece. At the top, a sheet
    frame (it encloses everything) and a thin line across three quarters of
    the sheet (a grid line) do not close a band: they would join every floor.
    A floor's own outline is neither, so one floor is never cut apart."""
    if depth >= 4 or len(items) < 2:
        return [items]
    x0, y0, x1, y1 = _union([b for _, b in items])
    size = (x1 - x0, y1 - y0)

    def bridge(box, axis):
        along, other = box[axis + 2] - box[axis], box[3 - axis] - box[1 - axis]
        frame = along >= 0.95 * size[axis] and other >= 0.95 * size[1 - axis]
        return frame or along > 0.75 * size[axis] and other <= 0.03 * size[1 - axis]

    best = None
    for axis, extent in ((0, size[0]), (1, size[1])):
        if extent <= 0:
            continue
        pool = items if depth else [it for it in items if not bridge(it[1], axis)]
        if len(pool) < 2:
            continue
        # A band found only by setting a long line or an outline aside must be
        # wide: floors on one sheet stand metres apart, a corridor inside one is narrow.
        band = 0.04 if len(pool) == len(items) else 0.08
        order = sorted(pool, key=lambda it: it[1][axis])
        cuts = _cuts(order, axis, band, extent)
        if cuts and (best is None or max(g for _, g in cuts) / extent > best[0]):
            best = (max(g for _, g in cuts) / extent, order, [i for i, _ in cuts])
    if best is None:
        return [items]
    _, order, at = best
    pieces, start = [], 0
    for i in at + [len(order)]:
        pieces.extend(_split(order[start:i], depth + 1))
        start = i
    return pieces


def views(boxes):
    """[whole, part 1, part 2, ...] as rectangles in drawing units; one view
    when the drawing has a single part. A small stray far from the drawing
    (a stray point, a forgotten note kilometres away) is left out of both."""
    groups = [g for g in _split(boxes) if g]
    if len(groups) < 2:
        return [_union([b for _, b in boxes])]
    stats = []
    for group in groups:
        rect = _union([b for _, b in group])
        stats.append({"rect": rect, "items": group, "count": len(group),
                      "area": max(0.0, (rect[2] - rect[0]) * (rect[3] - rect[1]))})
    big_area = max(s["area"] for s in stats) or 1.0
    big_count = max(s["count"] for s in stats)
    major = [s for s in stats if s["area"] >= 0.1 * big_area and s["count"] >= 0.03 * big_count]
    major = sorted(major, key=lambda s: -s["area"])[:MAX_PARTS]
    near = _union([m["rect"] for m in major])
    reach = 0.5 * max(near[2] - near[0], near[3] - near[1], 1e-9)

    def centre_in(rect, box, pad):
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        return rect[0] - pad <= cx <= rect[2] + pad and rect[1] - pad <= cy <= rect[3] + pad

    stray = set()
    for s in stats:
        if s not in major and s["count"] <= max(3, 0.02 * len(boxes)) and s["area"] <= 0.05 * big_area \
                and not centre_in(near, s["rect"], reach):
            stray.update(id(it) for it in s["items"])
    whole = _union([b for it in boxes if id(it) not in stray for b in (it[1],)])
    sheet = max(1e-12, (whole[2] - whole[0]) * (whole[3] - whole[1]))
    if len(major) < 2 or min(s["area"] for s in major) < 0.04 * sheet:
        return [whole]          # one floor (a label and a line set apart inside it are not floors)
    # A title, a north arrow or a note close to a floor belongs to it.
    for s in stats:
        if s in major:
            continue
        for m in major:
            r = m["rect"]
            if centre_in(r, s["rect"], 0.15 * max(r[2] - r[0], r[3] - r[1])):
                m["rect"] = _union([m["rect"], s["rect"]])
                break
    rects = [m["rect"] for m in major]
    spread_x = max((r[0] + r[2]) / 2 for r in rects) - min((r[0] + r[2]) / 2 for r in rects)
    spread_y = max((r[1] + r[3]) / 2 for r in rects) - min((r[1] + r[3]) / 2 for r in rects)
    rects.sort(key=(lambda r: r[0] + r[2]) if spread_x >= spread_y else (lambda r: -(r[1] + r[3])))
    return [whole] + rects


# ── units ────────────────────────────────────────────────────────────────────
def _plausible(meters, band):
    return band[0] <= meters <= band[1]


def _units_from_dimensions(doc, cap=500):
    """The unit the written dimension texts imply: «5.20» on a 5200-unit
    dimension means millimetres shown in metres."""
    votes = {}
    for count, dim in enumerate(doc.modelspace().query("DIMENSION")):
        if count >= cap:
            break
        text = (dim.dxf.get("text", "") or "").replace("<>", "").strip()
        found = re.search(r"\d+(?:[.,]\d+)?", text)
        if not found:
            continue
        try:
            shown, measured = float(found.group(0).replace(",", ".")), float(dim.get_measurement())
        except Exception:
            continue
        if shown <= 0 or not math.isfinite(measured) or measured <= 0:
            continue
        ratio = math.log10(shown / measured)
        unit = {-3: "mm", -2: "cm", 2: "m", 3: "m"}.get(round(ratio)) if abs(ratio - round(ratio)) < 0.05 else None
        if unit:
            votes[unit] = votes.get(unit, 0) + 1
    if not votes:
        return None
    unit, n = max(votes.items(), key=lambda kv: kv[1])
    return unit if n >= 2 and n >= 2 * sum(votes.values()) / 3 else None


def units(doc, longest):
    """{code, source, insunits}: source is "file", "dimensions", "assumed" or None
    (unknown). ``longest`` is the longest side of the largest part, in drawing units."""
    code = doc.header.get("$INSUNITS", 0)
    stated = INSUNITS.get(code) if type(code) is int else None
    out = {"code": None, "source": None, "insunits": code if type(code) is int else None}
    if stated and _plausible(longest * TO_M[stated], PLAUSIBLE_M):
        return dict(out, code=stated, source="file")
    if stated:
        out["stated"] = stated                       # said, but a building is not that size
    implied = _units_from_dimensions(doc)
    if implied and _plausible(longest * TO_M[implied], PLAUSIBLE_M):
        return dict(out, code=implied, source="dimensions")
    for band, order in ((TYPICAL_M, ("mm", "cm", "m")), (PLAUSIBLE_M, ("m", "mm", "cm"))):
        for unit in order:
            if _plausible(longest * TO_M[unit], band):
                return dict(out, code=unit, source="assumed")
    return out


def size_text(width_m, depth_m):
    return "%.1f × %.1f م" % (width_m, depth_m)


def units_note(unit_info, size_du):
    """What the owner reads under the preview: the unit, and whether the file said it."""
    code, source = unit_info.get("code"), unit_info.get("source")
    size = size_text(size_du[0] * TO_M[code], size_du[1] * TO_M[code]) if code else None
    if source == "file":
        return "وحدة الرسم مذكورة في الملف: %s. مقاس هذا الرسم %s." % (UNIT_AR[code], size)
    if source == "dimensions":
        return "الملف لا يذكر وحدة الرسم؛ استنتجنا من الأبعاد المكتوبة عليه أنها %s. مقاس هذا الرسم %s." % (UNIT_AR[code], size)
    said = ""
    if unit_info.get("stated"):
        said = " (يذكر %s، لكن المقاس بها لا يناسب مبنى)" % UNIT_AR[unit_info["stated"]]
    if source == "assumed":
        return ("الملف لا يذكر وحدة رسم مناسبة%s؛ افترضنا أنها %s لأن مقاس الرسم يصبح بها %s. إن كانت غير ذلك فاختر الوحدة "
                "الصحيحة." % (said, UNIT_AR[code], size))
    return "لم نستطع معرفة وحدة الرسم من الملف%s. اختر الوحدة، أو اختر طريقة أخرى لضبط المقياس." % said


# ── drawing ──────────────────────────────────────────────────────────────────
def _image_rect(rect):
    """The rectangle the image covers: the view plus a white margin, never zero-sized."""
    x0, y0, x1, y1 = rect
    side = max(x1 - x0, y1 - y0, 1e-9)
    w, h = max(x1 - x0, side * 0.02), max(y1 - y0, side * 0.02)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    pad = MARGIN * max(w, h)
    return (cx - w / 2 - pad, cy - h / 2 - pad, cx + w / 2 + pad, cy + h / 2 + pad)


def render(boxes, rect, long_side=LONG_SIDE):
    """(PNG bytes, image rectangle in drawing units, (width, height) in px)."""
    import numpy as np
    from PIL import Image, ImageChops, ImageDraw
    from ezdxf.addons.drawing.recorder import FilledPathsRecord, PathRecord, PointsRecord, SolidLinesRecord
    ix0, iy0, ix1, iy1 = image = _image_rect(rect)
    scale = long_side / max(ix1 - ix0, iy1 - iy0)
    width, height = max(1, round((ix1 - ix0) * scale)), max(1, round((iy1 - iy0) * scale))
    ss = SUPERSAMPLE
    canvas = Image.new("L", (width * ss, height * ss), 255)
    draw = ImageDraw.Draw(canvas)
    k = scale * ss

    def px(points):
        a = np.asarray(points, dtype=float).reshape(-1, 2)
        return [(float(x), float(y)) for x, y in zip((a[:, 0] - ix0) * k, (iy1 - a[:, 1]) * k)]

    def line_width(record):
        lw = getattr(record, "acs_width", 0.25) or 0.25
        return ss * (1 + (lw >= 0.4) + (lw >= 0.7))

    def polygons(paths, flat):
        out = []
        for path in paths:
            for sub in (path.sub_paths() if path.has_sub_paths else [path]):
                pts = px([(v.x, v.y) for v in sub.flattening(flat)])
                if len(pts) >= 3:
                    out.append(pts)
        return out

    def fill(polys, shade):
        if len(polys) == 1:
            draw.polygon(polys[0], fill=shade)
            return
        xs = [p[0] for poly in polys for p in poly]
        ys = [p[1] for poly in polys for p in poly]
        bx0, by0 = max(0, int(min(xs))), max(0, int(min(ys)))
        bx1, by1 = min(canvas.width, int(max(xs)) + 2), min(canvas.height, int(max(ys)) + 2)
        if bx1 <= bx0 or by1 <= by0:
            return
        if len(polys) > 64 and (bx1 - bx0) * (by1 - by0) > 4_000_000:
            for poly in polys:                      # too costly to fill even-odd: fill each outline
                draw.polygon(poly, fill=shade)
            return
        mask = Image.new("1", (bx1 - bx0, by1 - by0), 0)
        for poly in polys:                          # even-odd: a letter's counter stays open
            piece = Image.new("1", mask.size, 0)
            ImageDraw.Draw(piece).polygon([(x - bx0, y - by0) for x, y in poly], fill=1)
            mask = ImageChops.logical_xor(mask, piece)
        canvas.paste(shade, (bx0, by0, bx1, by1), mask)

    flat = 0.5 / k                                  # half a pixel, in drawing units
    margin = 0.05 * max(ix1 - ix0, iy1 - iy0)
    visible = [(r, b) for r, b in boxes
               if b[2] >= ix0 - margin and b[0] <= ix1 + margin and b[3] >= iy0 - margin and b[1] <= iy1 + margin]
    # Hatch fills first (light grey), hatch pattern lines next, then lines and text in black.
    for passes in ("fill", "pattern", "ink"):
        for record, _ in visible:
            hatch = getattr(record, "acs_kind", "") in FILL_KINDS
            if passes != "ink" and not hatch or passes == "ink" and hatch:
                continue
            if isinstance(record, FilledPathsRecord):
                if passes != "pattern":
                    fill(polygons(record.paths, flat), 215 if hatch else 0)
            elif passes == "fill":
                continue
            elif isinstance(record, PathRecord):
                pts = px([(v.x, v.y) for v in record.path.flattening(flat)])
                if len(pts) >= 2:
                    draw.line(pts, fill=150 if hatch else 0, width=line_width(record))
            elif isinstance(record, SolidLinesRecord):
                pts = px(record.lines.np_vertices())
                shade, w = (150 if hatch else 0), line_width(record)
                for i in range(0, len(pts) - 1, 2):
                    draw.line([pts[i], pts[i + 1]], fill=shade, width=w)
            elif isinstance(record, PointsRecord):
                pts = px(record.points.np_vertices())
                if len(pts) > 2:
                    draw.polygon(pts, fill=150 if hatch else 0)
                elif len(pts) == 2:
                    draw.line(pts, fill=150 if hatch else 0, width=line_width(record))
                elif pts:
                    x, y = pts[0]
                    draw.ellipse((x - ss, y - ss, x + ss, y + ss), fill=0)
    if ss > 1:
        canvas = canvas.reduce(ss)
    out = io.BytesIO()
    canvas.save(out, "PNG", optimize=True)
    return out.getvalue(), image, (canvas.width, canvas.height)


# ── what the upload path calls ───────────────────────────────────────────────
def _round(values, digits=3):
    return [round(float(v), digits) for v in values]


def inspect(data, page=1, unit=None):
    """The views of a DXF and the chosen one drawn:
    {"png", "cad_view", "page_count", "views": [{page, label, size_du}], "units", "note"}.
    ``unit`` is the owner's own answer when the file does not state one."""
    doc = load(data)
    if expanded_count(doc) > MAX_ENTITIES:
        raise _rejected("DXF_TOO_COMPLEX", "الرسم كثير التفاصيل (أكثر من %d ألف عنصر بعد فك الكتل). احذف منه الطبقات غير "
                        "اللازمة (الأثاث، التشجير، التهشير)، أو اطبعه PDF، ثم ارفعه." % (MAX_ENTITIES // 1000),
                        "too many entities")
    boxes = record(doc)
    rects = views(boxes)
    if type(page) is not int or not 1 <= page <= len(rects):
        raise _rejected("DXF_PAGE_INVALID", "اختر جزءًا موجودًا من الرسم.", "page %r of %d" % (page, len(rects)))
    parts = rects[1:] or rects
    largest = max(parts, key=lambda r: (r[2] - r[0]) * (r[3] - r[1]))
    info = units(doc, max(largest[2] - largest[0], largest[3] - largest[1]))
    if unit is not None:
        if unit not in OWNER_UNITS:
            raise _rejected("DXF_UNITS_INVALID", "اختر وحدة الرسم من القائمة.", "unit %r" % unit)
        if info["source"] not in ("file", "dimensions"):
            info = dict(info, code=unit, source="owner")
    labels = ["الرسم كاملًا"] + ["الجزء %d من %d" % (i, len(rects) - 1) for i in range(1, len(rects))]
    rect = rects[page - 1]
    png, image, pixels = render(boxes, rect)
    size_du = (rect[2] - rect[0], rect[3] - rect[1])
    note = units_note(info, size_du) if info["source"] != "owner" else \
        "وحدة الرسم كما اخترتها: %s. مقاس هذا الرسم %s." % (UNIT_AR[unit], size_text(size_du[0] * TO_M[unit], size_du[1] * TO_M[unit]))
    view = {"v": 1, "version": doc.dxfversion, "label": labels[page - 1], "text": PREVIEW_TEXT,
            "units": dict({"code": info["code"], "source": info["source"]},
                          **{k: info[k] for k in ("insunits", "stated") if info.get(k) is not None}),
            "rect": _round(rect), "image": _round(image), "px": list(pixels), "note": note}
    return {"png": png, "cad_view": view, "page_count": len(rects), "units": view["units"], "note": note,
            "views": [{"page": i + 1, "label": labels[i], "size_du": _round((r[2] - r[0], r[3] - r[1]))}
                      for i, r in enumerate(rects)]}


def unit_of(view, owner_unit=None):
    """(unit code, source) of a saved view, with the owner's answer when the file was silent."""
    info = (view or {}).get("units") or {}
    if info.get("source") in ("file", "dimensions"):
        return info["code"], info["source"]
    if owner_unit in OWNER_UNITS:
        return owner_unit, "owner"
    return info.get("code"), info.get("source")


def scale_text(view, owner_unit=None):
    """The read's scale line for one drawn view (Arabic, data for the model)."""
    code, source = unit_of(view, owner_unit)
    if not code or not isinstance(view, dict) or len(view.get("image") or ()) != 4 or len(view.get("px") or ()) != 2:
        return ""
    ix0, iy0, ix1, iy1 = view["image"]
    width_m, depth_m = (ix1 - ix0) * TO_M[code], (iy1 - iy0) * TO_M[code]
    per100 = 100 * width_m / max(1, view["px"][0])
    said = {"file": "مذكورة في الملف", "dimensions": "مستنتجة من الأبعاد المكتوبة", "owner": "كما حددها المستخدم",
            "assumed": "مفترضة من مقاس الرسم"}.get(source, "")
    return ("هذه الصورة رسمتها ACS من ملف DXF الذي رفعه المستخدم، بمقياس معروف: عرض الصورة كاملة %.2f م وارتفاعها %.2f م "
            "(وحدة الرسم %s، %s)؛ كل 100 بكسل = %.3f م. اجعل site وأبعاد كل غرفة بهذا المقياس، وقدّم الأبعاد المكتوبة "
            "على الرسم إن ظهرت." % (width_m, depth_m, UNIT_AR[code], said, per100))


def _plain(text):
    text = re.sub(r"\\U\+([0-9A-Fa-f]{4})", lambda m: chr(int(m.group(1), 16)), text)
    return " ".join(text.split())


# ── rooms: the outlines the file itself draws (live QA 2026-11-30, N-2) ──────
# The read used to estimate every size from the drawn PNG: a 4 × 5 m bathroom
# came back 3 × 4.8 m from a file that states it to the millimetre. Here the
# closed outline around each room name is taken from the file's geometry.
ROOM_LAYERS = re.compile(r"wall|room|space|area|mur|wand|muro|جدار|حائط|حوائط|غرف|فراغ", re.I)
NOT_ROOM_LAYERS = re.compile(r"text|anno|dim|hatch|patt|furn|equip|fixt|plumb|elec|light|grid|axis|tree|plant|"
                             r"title|frame|sheet|door|wind|glaz|نص|أبعاد|ابعاد|أثاث|اثاث|محاور|تهشير|باب|ابواب|أبواب|نواف",
                             re.I)
UNIT_WORDS = re.compile(r"(?i)\b(?:m2|m²|sqm|sq\.?\s*m|mm|cm|m)\b|م²|م2|\bم\b")
ROOM_MIN_M = 0.5            # a room's shorter side; a smaller closed shape is a fixture or a symbol
ROOM_TOL_M = 0.01           # drawn lines this close are the same line
RAY_STEP_M = 0.25           # parallel rays, so a door opening on one does not hide the wall
RAY_STEPS = 4               # on each side of the name: 1 m either way, wider than a door (review 27)
EDGE_COVERED = 0.6          # share of each side of a room that the file draws as a line
MAX_SEGMENTS = 60_000
MAX_LABELS = 200
ROOMS_SECONDS = 10.0        # a room left unfound keeps the read's estimate, and is said


# A level written in a room («منسوب +1.20 م», «FFL +0.15», «EL. 3.20»): a note on
# the floor, never the room's name (review 27). A signed or decimal number follows
# the word, so «Level 2 Lobby» stays a name.
LEVEL_NOTE = re.compile(r"(?i)^\s*(?:ال)?(?:منسوب|مستوى|level|lvl|elev(?:ation)?\.?|el\.?|f\.?f\.?l\.?|s\.?s\.?l\.?)"
                        r"\s*[:=]?\s*(?:[±+\-−]\s*\d|\d+[.,٫]\d)")


def room_name(text):
    """A text that names a space (at least two letters once units are set
    aside), or None: «12.00», «20 م²» and «+1.20» are not names."""
    text = _plain(text or "")
    letters = sum(1 for c in UNIT_WORDS.sub(" ", text) if c.isalpha())
    return text if letters >= 2 and len(text) <= 60 else None


def level_note(name):
    """True for a text that gives a floor level, not a room's name."""
    return bool(LEVEL_NOTE.match(name or ""))


def _hidden_layers(doc):
    hidden = set()
    for layer in doc.layers:
        try:
            if layer.is_off() or layer.is_frozen():
                hidden.add(layer.dxf.name.lower())
        except Exception:
            continue
    return hidden


def _labels(doc, rect):
    """[(x, y, name, height)]: texts that name a space inside ``rect``, each at
    the point the drafter placed it (a left-aligned text's start, a centred
    one's centre), in world coordinates."""
    from ezdxf.enums import TextEntityAlignment as A
    x0, y0, x1, y1 = rect
    out, hidden = [], _hidden_layers(doc)

    def add(entity, text, point, height):
        name = room_name(text)
        if str(entity.dxf.get("layer", "0")).lower() in hidden:
            return
        if name and x0 <= point[0] <= x1 and y0 <= point[1] <= y1 and len(out) < MAX_LABELS:
            out.append((float(point[0]), float(point[1]), name, float(height or 0)))

    def placed(entity):
        align, p1, p2 = entity.get_placement()
        if p2 is None or align == A.LEFT:
            point = p1
        elif align in (A.ALIGNED, A.FIT):
            point = (p1 + p2) / 2
        else:
            point = p2
        return entity.ocs().to_wcs(point)
    msp = doc.modelspace()
    for entity in msp.query("TEXT MTEXT"):
        try:
            if entity.dxftype() == "MTEXT":
                add(entity, entity.plain_text(), entity.dxf.insert, entity.dxf.get("char_height", 0))
            else:
                add(entity, entity.dxf.get("text", ""), placed(entity), entity.dxf.get("height", 0))
        except Exception:
            continue
    for insert in msp.query("INSERT"):
        for attrib in insert.attribs:            # a room tag block's name attribute
            try:
                add(attrib, attrib.dxf.get("text", ""), placed(attrib), attrib.dxf.get("height", 0))
            except Exception:
                continue
    return out


def _polyline(entity):
    """(points, bulges, closed) of a 2D polyline in world coordinates, or None."""
    kind = entity.dxftype()
    if kind == "LWPOLYLINE":
        rows = list(entity.get_points("xyb"))
        ocs, z = entity.ocs(), entity.dxf.get("elevation", 0.0)
        return [ocs.to_wcs((x, y, z)) for x, y, _ in rows], [b for _, _, b in rows], entity.closed
    if kind == "POLYLINE" and (entity.is_2d_polyline or entity.is_3d_polyline):
        points = list(entity.points_in_wcs())
        return points, [v.dxf.get("bulge", 0.0) for v in entity.vertices], entity.is_closed
    return None


def _corners(points, tol):
    """The corners of a closed outline: repeated points and points along a side dropped."""
    out = []
    for p in points:
        if not out or abs(p[0] - out[-1][0]) > tol or abs(p[1] - out[-1][1]) > tol:
            out.append((float(p[0]), float(p[1])))
    if len(out) > 1 and abs(out[0][0] - out[-1][0]) <= tol and abs(out[0][1] - out[-1][1]) <= tol:
        out.pop()
    changed = True
    while changed and len(out) > 3:
        changed = False
        for i in range(len(out)):
            a, b, c = out[i - 1], out[i], out[(i + 1) % len(out)]
            if abs((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])) <= tol * (
                    abs(c[0] - a[0]) + abs(c[1] - a[1]) + tol):
                out.pop(i)
                changed = True
                break
    return out


def _outline(doc, rect, tol, blocks=False):
    """(horizontal [(y, x0, x1)], vertical [(x, y0, y1)], closed rectangles
    [(x0, y0, x1, y1)]): the straight, axis-parallel lines of walls and room
    outlines near ``rect``. Wall and room layers when the file has them; else
    every layer but text, dimensions, furniture, doors and the like. Layers
    the file turns off are left out. ``blocks`` also opens block references
    (a plan saved as one block)."""
    hidden = _hidden_layers(doc)
    x0, y0, x1, y1 = rect
    pad = 0.05 * max(x1 - x0, y1 - y0)
    found = {True: ([], [], []), False: ([], [], [])}      # preferred layer -> (h, v, rects)
    count = 0
    if blocks:
        from ezdxf.disassemble import recursive_decompose
        entities = recursive_decompose(doc.modelspace())
    else:
        entities = doc.modelspace()
    for entity in entities:
        count += 1
        if count > MAX_ENTITIES:
            break
        kind = entity.dxftype()
        if kind not in ("LINE", "LWPOLYLINE", "POLYLINE"):
            continue
        layer = str(entity.dxf.get("layer", "0"))
        if layer.lower() in hidden:
            continue
        preferred = bool(ROOM_LAYERS.search(layer))
        if not preferred and NOT_ROOM_LAYERS.search(layer):
            continue
        h, v, rects = found[preferred]
        try:
            if kind == "LINE":
                parts, closed_rect = [(entity.dxf.start, entity.dxf.end)], None
            else:
                got = _polyline(entity)
                if got is None:
                    continue
                points, bulges, closed = got
                if len(points) < 2:
                    continue
                if not closed and len(points) > 3 and abs(points[0][0] - points[-1][0]) <= tol \
                        and abs(points[0][1] - points[-1][1]) <= tol:
                    closed = True
                n = len(points)
                parts = [(points[i], points[(i + 1) % n]) for i in range(n if closed else n - 1)
                         if not (bulges[i] and abs(bulges[i]) > 1e-9)]
                closed_rect = None
                if closed and not any(b and abs(b) > 1e-9 for b in bulges):
                    corners = _corners(points, tol)
                    if len(corners) == 4 and all(
                            abs(corners[i][0] - corners[i - 1][0]) <= tol or abs(corners[i][1] - corners[i - 1][1]) <= tol
                            for i in range(4)):
                        xs, ys = [c[0] for c in corners], [c[1] for c in corners]
                        closed_rect = (min(xs), min(ys), max(xs), max(ys))
        except Exception:
            continue
        for a, b in parts:
            ax, ay, bx, by = float(a[0]), float(a[1]), float(b[0]), float(b[1])
            if not all(math.isfinite(t) for t in (ax, ay, bx, by)):
                continue
            if max(ax, bx) < x0 - pad or min(ax, bx) > x1 + pad or max(ay, by) < y0 - pad or min(ay, by) > y1 + pad:
                continue
            if abs(ay - by) <= tol and abs(ax - bx) > tol:
                h.append(((ay + by) / 2, min(ax, bx), max(ax, bx)))
            elif abs(ax - bx) <= tol and abs(ay - by) > tol:
                v.append(((ax + bx) / 2, min(ay, by), max(ay, by)))
        if closed_rect is not None:
            rects.append(closed_rect)
        if len(h) + len(v) > MAX_SEGMENTS:
            break
    return found[True] if any(found[True]) else found[False]


class _Walls:
    """Ray casts and coverage over the axis-parallel lines of one view."""

    def __init__(self, h, v, tol, openings=()):
        import numpy as np
        self.np, self.tol = np, tol
        self.h = np.asarray(h, dtype=float).reshape(-1, 3)
        self.v = np.asarray(v, dtype=float).reshape(-1, 3)
        # The window (and sliding door) symbols in the walls (x0, y0, x1, y1): a side
        # they lie on is drawn where they are (review 27: a door and a window on one
        # side left under 60 % of it drawn, and the room grew to a line beyond it).
        self.openings = np.asarray(openings, dtype=float).reshape(-1, 4)

    def _hits(self, lines, along, across):
        """Coordinates of the lines crossing the ray at ``across`` on both sides of ``along``."""
        np, tol = self.np, self.tol
        crossing = lines[(lines[:, 1] <= across + tol) & (lines[:, 2] >= across - tol), 0]
        low, high = crossing[crossing < along - tol], crossing[crossing > along + tol]
        return (float(low.max()) if low.size else None), (float(high.min()) if high.size else None)

    def covered(self, lines, at, lo, hi):
        """Share of the side at ``at`` from ``lo`` to ``hi`` that is drawn, by
        lines or by the door and window symbols on it."""
        np, tol = self.np, self.tol
        rows = lines[np.abs(lines[:, 0] - at) <= tol][:, 1:].tolist()
        across = 1 if lines is self.h else 0           # a side along x lies at a y, and the other way
        boxes = self.openings
        on = boxes[(boxes[:, across] - tol <= at) & (at <= boxes[:, across + 2] + tol)]
        rows += on[:, [1 - across, 3 - across]].tolist()
        spans = sorted((max(a, lo), min(b, hi)) for a, b in rows if min(b, hi) > max(a, lo))
        total, end = 0.0, lo
        for a, b in spans:
            if b > end:
                total += b - max(a, end)
                end = b
        return total / max(hi - lo, 1e-12)

    def crossed(self, left, bottom, right, top):
        """A drawn line runs across most of the rectangle: it is two rooms, not one."""
        np, tol = self.np, self.tol
        for lines, lo, hi, a, b in ((self.v, left, right, bottom, top), (self.h, bottom, top, left, right)):
            inside = lines[(lines[:, 0] > lo + tol) & (lines[:, 0] < hi - tol)]
            if inside.size:
                span = np.minimum(inside[:, 2], b) - np.maximum(inside[:, 1], a)
                if (span >= EDGE_COVERED * (b - a)).any():
                    return True
        return False

    def enclosing(self, x, y, step, least):
        """The smallest rectangle of drawn walls around (x, y), each side drawn
        for most of its length (a door opening may break it), with no wall
        across it; None when the point is not enclosed that way."""
        sides = {"left": [], "right": [], "bottom": [], "top": []}
        for offset in [0.0] + [sign * n * step for n in range(1, RAY_STEPS + 1) for sign in (1, -1)]:
            left, right = self._hits(self.v, x, y + offset)
            bottom, top = self._hits(self.h, y, x + offset)
            for key, value in (("left", left), ("right", right), ("bottom", bottom), ("top", top)):
                if value is not None and all(abs(value - seen) > self.tol for seen in sides[key]):
                    sides[key].append(value)
        if not all(sides.values()):
            return None
        options = sorted(((r - l) * (t - b), l, b, r, t) for l in sides["left"] for r in sides["right"]
                         for b in sides["bottom"] for t in sides["top"] if r - l >= least and t - b >= least)
        for _, l, b, r, t in options[:64]:
            if (self.covered(self.v, l, b, t) >= EDGE_COVERED and self.covered(self.v, r, b, t) >= EDGE_COVERED
                    and self.covered(self.h, b, l, r) >= EDGE_COVERED and self.covered(self.h, t, l, r) >= EDGE_COVERED
                    and not self.crossed(l, b, r, t)):
                return (l, b, r, t)
        return None


def _inside(rect, x, y, tol):
    return rect[0] + tol < x < rect[2] - tol and rect[1] + tol < y < rect[3] - tol


def _holds(outer, inner, tol):
    return outer != inner and outer[0] - tol <= inner[0] and outer[1] - tol <= inner[1] \
        and inner[2] <= outer[2] + tol and inner[3] <= outer[3] + tol


def _overlap(a, b, tol):
    return min(a[2], b[2]) - max(a[0], b[0]) > tol and min(a[3], b[3]) - max(a[1], b[1]) > tol


def _find_rooms(labels, h, v, closed, tol, least, deadline, openings=()):
    """{rect: [labels]} of the rooms around the labels: the smallest closed
    outline holding the label, else the walls around it (``openings``: the
    window symbols drawn in them). An outline that holds
    another room (the floor's own outline, a sheet frame) is not a room. Past
    ``deadline`` (time.monotonic) the labels left get no room: their sizes stay
    the read's estimates, and the read says so."""
    import numpy as np
    walls = _Walls(h, v, tol, openings)
    step = RAY_STEP_M * least / ROOM_MIN_M
    sized = sorted({r for r in closed if r[2] - r[0] >= least and r[3] - r[1] >= least},
                   key=lambda r: (r[2] - r[0]) * (r[3] - r[1]))
    boxes = np.asarray(sized, dtype=float).reshape(-1, 4)
    whole = {}

    def one_room(rect):
        # A closed outline with a wall drawn across it (a floor outline divided by lines) is not one room.
        if rect not in whole:
            whole[rect] = not walls.crossed(*rect)
        return whole[rect]
    first = {}
    for i, (x, y, _, _) in enumerate(labels):
        if time.monotonic() > deadline:
            break
        inside = np.nonzero((boxes[:, 0] + tol < x) & (x < boxes[:, 2] - tol)
                            & (boxes[:, 1] + tol < y) & (y < boxes[:, 3] - tol))[0]
        first[i] = next((sized[k] for k in inside[:32] if one_room(sized[k])), None)
    taken = {r for r in first.values() if r}
    rooms = {}
    for i, (x, y, _, _) in enumerate(labels):
        if i not in first or time.monotonic() > deadline:
            break
        rect = first[i]
        if rect is not None and any(_holds(rect, other, tol) for other in taken):
            rect = None
        if rect is None:
            rect = walls.enclosing(x, y, step, least)
        if rect is not None:
            rooms.setdefault(rect, []).append(labels[i])
    # Rooms do not overlap: of two that do, the smaller is kept.
    kept = []
    for rect in sorted(rooms, key=lambda r: (r[2] - r[0]) * (r[3] - r[1])):
        if not any(_overlap(rect, other, tol) for other in kept):
            kept.append(rect)
    return {rect: rooms[rect] for rect in kept}


# ── doors and windows: the symbols the file draws (live QA 2026-11-30, A4-6) ──
# The read placed doors and windows from the picture: the QA villa's ground floor
# came back with none and its first floor with four of each, although the file
# draws one door line on each floor and no window. A file that draws its doors
# (a door layer, or door blocks) says where every door is; the same for windows.
DOOR_LAYERS = re.compile(r"door|باب|أبواب|ابواب|porte|t[üu]r\b|puerta", re.I)
WINDOW_LAYERS = re.compile(r"wind|glaz|نافذ|نواف|شباك|شبابيك|fen[eê]tre|fenster|ventana", re.I)
OPENING_KINDS = ("LINE", "ARC", "LWPOLYLINE", "POLYLINE", "INSERT", "CIRCLE", "ELLIPSE", "SPLINE")
MAX_OPENING_PIECES = 2000
OPENING_JOIN_M = 0.05       # pieces of one symbol (a leaf and its swing) touch
OPENING_WALL_T_M = 0.35     # the lines of one window lie within a wall's thickness (acs_plan_sources.OPENING_THIN_M)


def _opening_kind(entity):
    names = [str(entity.dxf.get("layer", "0"))]
    if entity.dxftype() == "INSERT":
        names.append(str(entity.dxf.get("name", "")))
    for name in names:
        if DOOR_LAYERS.search(name):
            return "doors"
        if WINDOW_LAYERS.search(name):
            return "windows"
    return None


def _in_one_wall(a, b, thin):
    """Two thin pieces side by side along the same stretch, both within one wall's
    thickness: the parallel lines of one window (review 27 read each as a window)."""
    for along in (0, 1):
        across = 1 - along
        if max(a[across + 2], b[across + 2]) - min(a[across], b[across]) > thin:
            continue
        shared = min(a[along + 2], b[along + 2]) - max(a[along], b[along])
        if shared >= 0.5 * min(a[along + 2] - a[along], b[along + 2] - b[along]) and shared > 0:
            return True
    return False


def _join(boxes, gap, thin=0.0):
    """Boxes that touch (within ``gap``) joined: one symbol drawn in pieces; so
    are thin pieces side by side within ``thin`` of each other (_in_one_wall)."""
    boxes = [list(b) for b in boxes]
    merged = True
    while merged:
        merged = False
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                a, b = boxes[i], boxes[j]
                if (min(a[2], b[2]) + gap >= max(a[0], b[0]) and min(a[3], b[3]) + gap >= max(a[1], b[1])
                        or thin > 0 and _in_one_wall(a, b, thin)):
                    boxes[i] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                    del boxes[j]
                    merged = True
                    break
            if merged:
                break
    return [tuple(b) for b in boxes]


def _openings(doc, rect, gap, thin=0.0):
    """({"doors": [boxes], "windows": [boxes]} drawn inside ``rect``, {"doors": bool,
    "windows": bool}: whether the file draws that kind anywhere). Boxes in world
    coordinates, each symbol's pieces joined (``thin``: a wall's thickness at most,
    _join)."""
    from ezdxf import bbox
    hidden = _hidden_layers(doc)
    x0, y0, x1, y1 = rect
    found, drawn, count = {"doors": [], "windows": []}, {"doors": False, "windows": False}, 0
    for entity in doc.modelspace():
        if entity.dxftype() not in OPENING_KINDS or str(entity.dxf.get("layer", "0")).lower() in hidden:
            continue
        kind = _opening_kind(entity)
        if kind is None:
            continue
        count += 1
        if count > MAX_OPENING_PIECES:
            break
        try:
            ext = bbox.extents([entity], fast=True)
        except Exception:
            continue
        if not ext.has_data:
            continue
        drawn[kind] = True
        box = (float(ext.extmin.x), float(ext.extmin.y), float(ext.extmax.x), float(ext.extmax.y))
        if x0 <= (box[0] + box[2]) / 2 <= x1 and y0 <= (box[1] + box[3]) / 2 <= y1:
            found[kind].append(box)
    return {k: _join(v[:400], gap, thin) for k, v in found.items()}, drawn


def view_rooms(data, view, owner_unit=None):
    """The rooms the DXF itself draws in one view, in metres in the read's frame
    (x from the left of the view's drawing, z from its top, as the read places
    rooms on that image): {"unit", "frame": [w, d] of the image in metres,
    "rooms": [{"name", "rect": [x, z, w, d]}], "names": the room names written
    in the view, "openings": {"doors"|"windows": [[x, z, w, d]]} the door and
    window symbols drawn in the view, "drawn": whether the file draws each kind
    at all}. A room is the closed outline (or the walls) around a name written
    inside it. None when the file or its unit cannot be read."""
    try:
        doc = load(data)
        x0, y0, x1, y1 = (float(v) for v in view["rect"])
        ix0, iy0, ix1, iy1 = (float(v) for v in view["image"])
    except Exception:
        return None
    code, _ = unit_of(view, owner_unit)
    if code not in TO_M:
        return None
    k = TO_M[code]
    tol, least = ROOM_TOL_M / k, ROOM_MIN_M / k
    labels = _labels(doc, (x0, y0, x1, y1))
    try:
        symbols, drawn = _openings(doc, (x0, y0, x1, y1), OPENING_JOIN_M / k, OPENING_WALL_T_M / k)
    except Exception:
        symbols, drawn = {"doors": [], "windows": []}, {"doors": False, "windows": False}
    # The symbols drawn within a wall's thickness (a window, a sliding door) are that wall where they
    # stand; a swing reaches into the room, and only the 60 % rule lets a side open for it.
    in_walls = [b for b in symbols["doors"] + symbols["windows"]
                if min(b[2] - b[0], b[3] - b[1]) <= OPENING_WALL_T_M / k]
    found, deadline = {}, time.monotonic() + ROOMS_SECONDS
    if labels:
        for blocks in (False, True):
            try:
                h, v, closed = _outline(doc, (x0, y0, x1, y1), tol, blocks)
                found = _find_rooms(labels, h, v, closed, tol, least, deadline, in_walls)
            except Exception:
                found = {}
            if found or time.monotonic() > deadline:
                break

    def metres(value):
        return round(value * k, 3)
    rooms = []
    for (l, b, r, t), named in found.items():
        # The name: the tallest text in the room, then the highest (a number or an area is not a name).
        # A level written in it is no name (review 27): a room found from its level alone is named by
        # another text inside it, or not given.
        named = [item for item in named if not level_note(item[2])] or [
            item for item in labels if not level_note(item[2]) and _inside((l, b, r, t), item[0], item[1], tol)]
        if not named:
            continue
        name = max(named, key=lambda item: (item[3], item[1]))[2]
        left, right, top, bottom = metres(l - ix0), metres(r - ix0), metres(iy1 - t), metres(iy1 - b)
        rooms.append({"name": name, "rect": [left, top, round(right - left, 3), round(bottom - top, 3)]})
    rooms.sort(key=lambda room: (room["rect"][1], room["rect"][0]))
    openings = {kind: sorted(([metres(l - ix0), metres(iy1 - t), metres(r - l), metres(t - b)]
                              for l, b, r, t in boxes), key=lambda o: (o[1], o[0]))
                for kind, boxes in symbols.items()}
    return {"unit": code, "frame": [metres(ix1 - ix0), metres(iy1 - iy0)], "rooms": rooms,
            "names": sorted({name for _, _, name, _ in labels if not level_note(name)}), "openings": openings,
            "drawn": drawn}


def view_text(data, view, owner_unit=None, limit=3000):
    """Room names and dimensions written inside one view, top to bottom, as data
    for the read (as acs_plan_sources.page_text does for a PDF page)."""
    try:
        doc = load(data)
        x0, y0, x1, y1 = (view or {})["rect"]
    except Exception:
        return ""
    code, source = unit_of(view, owner_unit)
    if source == "assumed":
        code = None                       # an unconfirmed guess is not written as metres
    found, seen = [], set()

    def keep(point, text):
        text = _plain(text)
        if text and x0 <= point[0] <= x1 and y0 <= point[1] <= y1 and text not in seen:
            seen.add(text)
            found.append((-point[1], point[0], text))

    try:
        msp = doc.modelspace()
        for entity in msp.query(" ".join(TEXT_KINDS)):
            if len(found) >= 400:
                break
            text = entity.plain_text() if entity.dxftype() == "MTEXT" else entity.dxf.get("text", "")
            keep(entity.dxf.insert, text)
        for insert in msp.query("INSERT"):
            for attrib in insert.attribs:
                keep(attrib.dxf.insert, attrib.dxf.get("text", ""))
        for dim in msp.query("DIMENSION"):
            if len(found) >= 600:
                break
            try:
                value = float(dim.get_measurement())
            except Exception:
                continue
            point = dim.dxf.get("text_midpoint") or dim.dxf.get("defpoint")
            if point is None or not math.isfinite(value):
                continue
            label = ("بعد %.2f م" % (value * TO_M[code])) if code else ("بعد %g بوحدة الرسم" % round(value, 3))
            keep(point, label)
    except Exception:
        return " ".join(t for _, _, t in sorted(found))[:limit]
    return " · ".join(t for _, _, t in sorted(found))[:limit]
