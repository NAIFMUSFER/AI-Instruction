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
            long side (filled hatches light grey, text kept).

The caller (acs_plan_sources) stores the original DXF and the PNG; the PNG is
what the plan read sees, and the designer gets both with the DXF named as the
authority for dimensions. Owner-facing messages are Arabic; DWG is refused with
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
        raise _rejected("DXF_TOO_LARGE", "ملف DXF أكبر من 5 ميجابايت. احذف منه الطبقات غير اللازمة (الأثاث، التشجير، "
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
        try:
            Frontend(ctx, recorder, config=config).draw_layout(doc.modelspace(), finalize=True)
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


def _split(items, depth=0):
    """XY-cut: split at every empty band wider than 4 % of the group along the
    axis with the widest band; recurse in each piece. At the top, a sheet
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
        cuts, reach = [], order[0][1][axis + 2]
        for i in range(1, len(order)):
            start = order[i][1][axis]
            if start - reach > band * extent:
                cuts.append((i, start - reach))
            reach = max(reach, order[i][1][axis + 2])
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
    view = {"v": 1, "version": doc.dxfversion, "label": labels[page - 1],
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
