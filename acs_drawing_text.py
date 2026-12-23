"""Arabic text in the ACS Designer's drawings: shaped, right to left, checked.

Live QA 2026-11-29 (E-7): a designer warehouse's plans.pdf and PNG plans drew
«غرفة مضخات الحريق» as «قيرحلا تاخضم ةفرغ». matplotlib draws a string's
characters left to right as given and does not join Arabic letters, so a label
passed as typed comes out reversed and with its letters apart. The clinic drawn
the same day was right: the result depended on whether the agent remembered to
shape its labels. This module, mounted read-only in the designer's sandbox with
ACS's checks, makes it deterministic:

  install()            once per drawing script, before any figure. Every
                       matplotlib text (ax.text, annotate, titles, tables,
                       legends, tick labels) is shaped with arabic_reshaper and
                       put in visual order with python-bidi when it is set (the
                       pipeline of acs_pdf_text, ACS's own PDF exports), and is
                       drawn in DejaVu Sans, which holds the joined letter forms.
                       PDF text is embedded as TrueType (pdf.fonttype 42) so it
                       stays readable as text, and every PNG is stamped with the
                       number of Arabic labels it carries.
  ar(text)             the same shaping for one string, for text drawn some
                       other way. Idempotent: text already shaped is kept.
  check_outputs(dir)   reads plans.pdf's text and every PNG's stamp, and lists
                       each reversed or disconnected Arabic label as blocking
                       (the designer's rubric requires none). ACS itself runs
                       pdf_report() on plans.pdf when it imports a design.

Text is always passed as typed (logical order). DXF text is left as typed: that
is how a CAD file stores text. Standard library at import (the sandbox and the
server import it alone); arabic_reshaper, python-bidi, matplotlib, pypdf and
Pillow load when used.
"""
from __future__ import annotations

import io
import json
import os
import re
import sys
import unicodedata

VERSION = 1
STAMP_KEY = "ACS-Arabic-Text"
FONT_FAMILY = "DejaVu Sans"
PDF_MAX_PAGES = 200
PDF_MAX_BYTES = 40 * 1024 * 1024
TATWEEL = "\u0640"               # the joining stroke: joins on both sides
JOINING = ("initial", "medial")      # a form that joins the next letter (in reading order)
JOINED = ("final", "medial")         # a form that joins the previous letter


# ── letters and their forms ──────────────────────────────────────────────────
def _arabic_block(cp):
    return 0x0600 <= cp <= 0x06FF or 0x0750 <= cp <= 0x077F or 0x08A0 <= cp <= 0x08FF


def presentation(ch):
    """An Arabic presentation form: a letter already shaped for its position."""
    cp = ord(ch)
    return 0xFB50 <= cp <= 0xFDFF or 0xFE70 <= cp <= 0xFEFC


def _kind(ch):
    """'letter', 'form', 'mark', 'tatweel' or None (not Arabic)."""
    cp = ord(ch)
    if ch == TATWEEL:
        return "tatweel"
    if _arabic_block(cp):
        category = unicodedata.category(ch)
        if category == "Lo":
            return "letter"
        if category == "Mn":
            return "mark"
        return None
    if presentation(ch):
        parts = unicodedata.decomposition(ch).split()[1:]
        base = [chr(int(p, 16)) for p in parts]
        if base and all(b == " " or b == TATWEEL or unicodedata.category(b) == "Mn" for b in base):
            return "mark"                    # a vowel sign's own presentation form
        return "form"
    return None


def _form(ch):
    """The position a shaped letter is drawn for: isolated, initial, medial, final."""
    if ch == TATWEEL:
        return "medial"
    tag = (unicodedata.decomposition(ch).split() or [""])[0]
    return {"<initial>": "initial", "<medial>": "medial", "<final>": "final"}.get(tag, "isolated")


def has_arabic(text):
    return isinstance(text, str) and any(_kind(c) in ("letter", "form") for c in text)


def runs(text):
    """The Arabic words of a string, each as written (letters, marks, tatweel)."""
    out, current = [], []
    for ch in text if isinstance(text, str) else "":
        if _kind(ch) is not None:
            current.append(ch)
        elif current:
            out.append("".join(current))
            current = []
    if current:
        out.append("".join(current))
    return out


def _joins_rightly(forms):
    """True when forms, in reading order, join as shaped text must."""
    previous = False
    for form in forms:
        if (form in JOINED) != previous:
            return False
        previous = form in JOINING
    return not previous


def run_problem(run):
    """How a word drawn left to right as ``run`` reads: None when it reads
    right, 'unshaped' (its letters drawn apart, as typed: «قيرحلا» for
    «الحريق»), 'reversed' (joined, but in typing order) or 'broken'."""
    letters = [c for c in run if _kind(c) in ("letter", "form", "tatweel")]
    if sum(1 for c in letters if c != TATWEEL) < 2:
        return None
    if any(_kind(c) == "letter" for c in letters):
        return "unshaped"
    forms = [_form(c) for c in letters]
    if _joins_rightly(forms[::-1]):
        return None
    return "reversed" if _joins_rightly(forms) else "broken"


def _unshape(text):
    return "".join(unicodedata.normalize("NFKC", c) if presentation(c) else c for c in text)


def as_read(run, problem=None):
    """The word as a reader should see it (logical order, plain letters)."""
    problem = problem if problem is not None else run_problem(run)
    if problem == "unshaped":
        return run
    if problem == "reversed":
        return _unshape(run)
    return _unshape(run[::-1])


def problems(text):
    """[(problem, word as it should read)] for a string drawn left to right."""
    found = []
    for run in runs(text):
        problem = run_problem(run)
        if problem:
            found.append((problem, as_read(run, problem)))
    return found


# ── shaping ──────────────────────────────────────────────────────────────────
_RESHAPER = []


def _reshape(text):
    if not _RESHAPER:
        import arabic_reshaper
        # The configuration of acs_pdf_text: keep vowel marks, place them right.
        _RESHAPER.append(arabic_reshaper.ArabicReshaper(configuration={
            "delete_harakat": False, "shift_harakat_position": True}))
    from bidi.algorithm import get_display
    return get_display(_RESHAPER[0].reshape(text))


def _shape_line(line):
    if not has_arabic(line):
        return line
    if any(presentation(c) for c in line):
        if not any(_kind(c) == "letter" for c in line) and not problems(line):
            return line                       # already shaped and in drawing order
        line = _unshape(line)                 # shaped in typing order: back to the letters
    return _reshape(line)


def ar(text):
    """``text`` as matplotlib must draw it: Arabic joined and right to left.
    Text without Arabic, and text already shaped, are returned unchanged."""
    if text is None:
        return text
    value = text if isinstance(text, str) else str(text)
    if not has_arabic(value):
        return value
    return "\n".join(_shape_line(line) for line in value.split("\n"))


# ── matplotlib ───────────────────────────────────────────────────────────────
def _matplotlib():
    """(matplotlib, matplotlib.figure, matplotlib.text). Only the sandbox draws:
    the server reads drawings and never needs matplotlib."""
    try:
        import matplotlib
        from matplotlib import figure, text
    except ImportError as exc:
        raise RuntimeError("matplotlib is not installed: pip install it at the version the designer's "
                           "environment pins (acs_agent_designer.ENV_PIP)") from exc
    return matplotlib, figure, text


def _format(fname, kwargs):
    fmt = kwargs.get("format")
    if isinstance(fmt, str) and fmt:
        return fmt.lower()
    if isinstance(fname, (str, os.PathLike)):
        suffix = os.path.splitext(os.fspath(fname))[1].lstrip(".").lower()
        if suffix:
            return suffix
    if type(fname).__name__ == "PdfPages":
        return "pdf"
    return str(_matplotlib()[0].rcParams.get("savefig.format") or "png").lower()


def stamp(figure):
    """The PNG stamp: how many Arabic labels the figure draws, and how many of
    them would still read wrong once shaped (always 0 unless text was drawn
    in some way ACS cannot fix)."""
    labels = wrong = 0
    for text in figure.findobj(match=_matplotlib()[2].Text):
        value = text.get_text() if text.get_visible() else ""
        if has_arabic(value):
            labels += 1
            wrong += bool(problems(ar(value)))
    return json.dumps({"v": VERSION, "labels": labels, "problems": wrong}, separators=(",", ":"))


def install():
    """Shape every matplotlib text from now on; see the module docstring."""
    matplotlib, mfigure, mtext = _matplotlib()
    matplotlib.rcParams["pdf.fonttype"] = 42
    matplotlib.rcParams["ps.fonttype"] = 42
    sans = [f for f in matplotlib.rcParams["font.sans-serif"] if f != FONT_FAMILY]
    matplotlib.rcParams["font.sans-serif"] = [FONT_FAMILY] + sans
    if getattr(mtext.Text, "_acs_arabic", False):
        return
    set_text, draw, savefig = mtext.Text.set_text, mtext.Text.draw, mfigure.Figure.savefig

    def shaped_set_text(self, s):
        return set_text(self, ar(s) if s is not None else s)

    def shaped_draw(self, renderer, *args, **kwargs):
        value = self.get_text()
        if not has_arabic(value):
            return draw(self, renderer, *args, **kwargs)
        # Text set before install() is shaped here; Arabic is always drawn in a
        # font that holds the joined forms, whatever family the script chose.
        props, before = self._fontproperties, self._text
        arabic = props.copy()
        arabic.set_family(FONT_FAMILY)
        self._fontproperties, self._text = arabic, ar(value)
        try:
            return draw(self, renderer, *args, **kwargs)
        finally:
            self._fontproperties, self._text = props, before

    def stamped_savefig(self, fname, *args, **kwargs):
        matplotlib.rcParams["pdf.fonttype"] = 42      # PDF text stays readable as text
        if _format(fname, kwargs) == "png":
            metadata = dict(kwargs.get("metadata") or {})
            metadata[STAMP_KEY] = stamp(self)
            kwargs["metadata"] = metadata
        return savefig(self, fname, *args, **kwargs)

    mtext.Text.set_text, mtext.Text.draw, mfigure.Figure.savefig = shaped_set_text, shaped_draw, stamped_savefig
    mtext.Text._acs_arabic = True


# ── reading a PDF's text as drawn ────────────────────────────────────────────
_HEX = re.compile(r"<([0-9A-Fa-f]+)>")


def _utf16(hexes):
    raw = bytes.fromhex(hexes if len(hexes) % 2 == 0 else "0" + hexes)
    return raw.decode("utf-16-be", "replace")


def tounicode(data):
    """A ToUnicode CMap (bytes) as {code: text}."""
    text = data.decode("latin-1") if isinstance(data, (bytes, bytearray)) else str(data)
    out = {}
    for block in re.finditer(r"beginbfchar(.*?)endbfchar", text, re.S):
        pairs = _HEX.findall(block.group(1))
        for src, dst in zip(pairs[0::2], pairs[1::2]):
            out[int(src, 16)] = _utf16(dst)
    for block in re.finditer(r"beginbfrange(.*?)endbfrange", text, re.S):
        for lo, hi, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(\[[^\]]*\]|<[0-9A-Fa-f]+>)",
                                      block.group(1)):
            lo, hi = int(lo, 16), int(hi, 16)
            if not 0 <= hi - lo <= 0xFFFF:
                continue
            if dst.startswith("["):
                for i, value in enumerate(_HEX.findall(dst)[: hi - lo + 1]):
                    out[lo + i] = _utf16(value)
            else:
                start, width = int(dst[1:-1], 16), len(dst) - 2
                for i in range(hi - lo + 1):
                    out[lo + i] = _utf16("%0*X" % (width, start + i))
        if len(out) > 200_000:
            break
    return out


def _raw(value):
    if isinstance(value, bytes):
        return bytes(value)
    for name in ("original_bytes", "get_original_bytes"):
        found = getattr(value, name, None)
        if found is not None:
            return bytes(found() if callable(found) else found)
    return str(value).encode("latin-1", "replace")


def _decoder(font):
    """bytes -> text for one PDF font, through its ToUnicode map."""
    font = font.get_object() if hasattr(font, "get_object") else font
    two = str(font.get("/Subtype")) == "/Type0"
    cmap = {}
    if "/ToUnicode" in font:
        try:
            cmap = tounicode(font["/ToUnicode"].get_object().get_data())
        except Exception:
            cmap = {}

    def decode(raw):
        if two:
            codes = [int.from_bytes(raw[i:i + 2], "big") for i in range(0, len(raw) - 1, 2)]
            return "".join(cmap.get(c, chr(c) if c < 0xD800 or c > 0xDFFF else "") for c in codes)
        return "".join(cmap.get(b, chr(b)) for b in raw)
    return decode


# matplotlib's default PDF text (pdf.fonttype 3) draws each character beyond the
# font's first 256 as a glyph XObject named <font>-<glyph>, e.g. F3-DejaVuSans-uni0627:
# the live E-7 plans. Their order in the page is the drawing order.
_GLYPH = re.compile(r"-(uni[0-9A-Fa-f]{4,6}|u[0-9A-Fa-f]{4,6}|\.notdef)$")
MISSING = "\ufffd"          # a glyph the font does not have (an empty box)


def _glyph(name):
    found = _GLYPH.search(str(name))
    if not found:
        return None
    glyph = found.group(1)
    if glyph == ".notdef":
        return MISSING
    code = int(glyph[3:] if glyph.startswith("uni") else glyph[1:], 16)
    return chr(code) if code < 0x110000 and not 0xD800 <= code <= 0xDFFF else None


def pdf_strings(source, max_pages=PDF_MAX_PAGES):
    """[(page number, text as drawn left to right)]: each show-text operation,
    and each sequence of glyph XObjects (pdf.fonttype 3)."""
    from pypdf import PdfReader
    from pypdf.generic import ContentStream
    if isinstance(source, (bytes, bytearray)):
        if len(source) > PDF_MAX_BYTES:
            raise ValueError("PDF too large to read")
        source = io.BytesIO(bytes(source))
    reader = PdfReader(source)
    out = []
    for number, page in enumerate(reader.pages, 1):
        if number > max_pages:
            break
        resources = page.get("/Resources")
        resources = resources.get_object() if resources is not None else {}
        fonts = resources.get("/Font") if hasattr(resources, "get") else None
        fonts = fonts.get_object() if fonts is not None else {}
        decoders, current, glyphs = {}, None, []
        content = page.get_contents()
        if content is None:
            continue

        def flush():
            if glyphs:
                out.append((number, "".join(glyphs)))
                glyphs.clear()
        for operands, operator in ContentStream(content, reader).operations:
            if operator == b"Do" and operands:
                glyph = _glyph(operands[0])
                if glyph is not None:
                    glyphs.append(glyph)
                    continue
                flush()
                continue
            if operator in (b"q", b"Q", b"cm"):
                continue                       # the glyph XObjects' own placement
            flush()
            if operator == b"Tf" and operands:
                name = str(operands[0])
                if name not in decoders and name in fonts:
                    decoders[name] = _decoder(fonts[name])
                current = decoders.get(name)
                continue
            if operator in (b"Tj", b"'", b'"') and operands:
                parts = [operands[-1]]
            elif operator == b"TJ" and operands:
                parts = [p for p in operands[0] if not isinstance(p, (int, float))]
            else:
                continue
            raw = b"".join(_raw(p) for p in parts)
            text = current(raw) if current else raw.decode("latin-1", "replace")
            if text.strip():
                out.append((number, text))
        flush()
    return out


def pdf_report(source):
    """What ACS needs to know of a PDF's Arabic: {"arabic_words", "problems":
    [{"page", "problem", "word"}], "missing": glyphs drawn as empty boxes,
    "words": [every Arabic word as it reads], "labels": [[page, [its words]]
    for each drawn string holding Arabic, in drawing order]}."""
    found, words, labels, count, missing = [], [], [], 0, 0
    for page, text in pdf_strings(source):
        missing += text.count(MISSING)
        label = []
        for run in runs(text):
            if sum(1 for c in run if _kind(c) in ("letter", "form")) == 0:
                continue
            count += 1
            problem = run_problem(run)
            word = as_read(run, problem)
            words.append(word)
            label.append(word)
            if problem:
                found.append({"page": page, "problem": problem, "word": word[:60]})
        if label:
            labels.append([page, label])
    return {"arabic_words": count, "problems": found, "missing": missing, "words": words, "labels": labels}


# ── the designer's check (one entry of checks.json) ──────────────────────────
PROBLEM_EN = {"unshaped": "letters drawn apart and reversed", "reversed": "joined but reversed",
              "broken": "letters joined wrongly"}


def _room_names(outputs):
    try:
        with open(os.path.join(outputs, "building.json"), encoding="utf-8") as handle:
            building = json.load(handle)
    except (OSError, ValueError):
        return []
    names = []
    floors = building.get("floors") if isinstance(building, dict) else None
    for floor in (floors if isinstance(floors, dict) else {}).values():
        for room in (floor.get("rooms") if isinstance(floor, dict) else None) or []:
            if isinstance(room, dict) and has_arabic(room.get("name")):
                names.append(room["name"])
    return names


def _png_stamp(path):
    from PIL import Image
    with Image.open(path, formats=("PNG",)) as image:
        info = dict(getattr(image, "text", None) or {})
        info.update({k: v for k, v in image.info.items() if isinstance(v, str)})
    raw = info.get(STAMP_KEY)
    try:
        value = json.loads(raw) if raw else None
    except ValueError:
        value = None
    return value if isinstance(value, dict) else None


def _plain(text):
    return re.sub("[\u064b-\u065f\u0670\u0640\\s]", "", unicodedata.normalize("NFKC", text))


def name_drawn(name, words):
    """True when ``name`` is drawn as written.

    ``words`` is pdf_report's "labels": the name stands in one drawn string
    (its words in a row, either way round, or with the spaces lost: pdf.fonttype
    3), or makes up a run of strings on one page alone (a name wrapped onto
    lines, or drawn word by word). Review 38: the words of two other labels
    («غرفة كبيرة», «صالة نوم») no longer make «غرفة نوم». A flat word list
    (pdf_report's "words") is read as before, each word anywhere in the file."""
    target = [_plain(w) for w in runs(name)]
    if not all(isinstance(w, (list, tuple)) for w in words):
        seen = {_plain(w) for w in words}
        joined = "|".join(seen)
        return all(w in seen for w in target) or _plain(name) in joined
    if not target:
        return True
    whole = "".join(target)
    labels = [(entry[0], [_plain(w) for w in entry[1]]) for entry in words if len(entry) == 2]
    for i, (page, label) in enumerate(labels):
        if any(whole in w for w in label) or any(
                seq[k:k + len(target)] == target for seq in (label, label[::-1])
                for k in range(len(seq) - len(target) + 1)):
            return True
        run = [label]
        for other_page, other in labels[i + 1:i + len(target)]:
            if other_page != page:
                break
            run.append(other)
            if _makes_up(whole, run) or _makes_up(whole, run[::-1]):
                return True
    return False


def _makes_up(whole, strings):
    """True when ``strings``, in this order, each read either way round, spell ``whole``."""
    at = {0}
    for words in strings:
        ends = set()
        for start in at:
            for text in ("".join(words), "".join(reversed(words))):
                if text and whole.startswith(text, start):
                    ends.add(start + len(text))
        at = ends
        if not at:
            return False
    return len(whole) in at


def example(word, names=()):
    """A problem word as the owner knows it: the room name it belongs to when
    the drawing lost its spaces."""
    plain = _plain(word)
    for name in names:
        if plain and _plain(name) == plain:
            return name
    return word


def check_outputs(outputs="/mnt/session/outputs"):
    """The designer's check: {"module", "function", "blocking", "advisory"}."""
    blocking, advisory = [], []
    names = _room_names(outputs)
    pdf = os.path.join(outputs, "plans.pdf")
    if not os.path.exists(pdf):
        blocking.append("plans.pdf is missing")
    else:
        try:
            report = pdf_report(pdf)
        except Exception as exc:  # an unreadable PDF is a defect, not a crash
            report = None
            blocking.append("plans.pdf cannot be read as a PDF (%s)" % type(exc).__name__)
        if report is not None:
            if names and not report["arabic_words"]:
                blocking.append("plans.pdf holds no Arabic text readable as text: draw it after "
                                "acs_drawing_text.install() (TrueType text, pdf.fonttype 42)")
            for p in report["problems"][:40]:
                blocking.append("plans.pdf page %d: Arabic «%s» is %s; draw it after acs_drawing_text.install()"
                                % (p["page"], example(p["word"], names), PROBLEM_EN[p["problem"]]))
            if report["missing"]:
                blocking.append("plans.pdf draws %d character(s) as empty boxes (a font without them); draw "
                                "Arabic after acs_drawing_text.install()" % report["missing"])
            missing = sorted({n for n in names if not name_drawn(n, report["labels"])})
            if report["arabic_words"] and missing:
                advisory.append("room names not found as written in plans.pdf: " + "، ".join(missing[:30]))
    renders = os.path.join(outputs, "renders")
    pngs = sorted(f for f in (os.listdir(renders) if os.path.isdir(renders) else []) if f.lower().endswith(".png"))
    for name in pngs:
        try:
            mark = _png_stamp(os.path.join(renders, name))
        except Exception as exc:
            blocking.append("renders/%s cannot be read as a PNG (%s)" % (name, type(exc).__name__))
            continue
        if mark is None:
            blocking.append("renders/%s was saved without acs_drawing_text.install(): its Arabic text is not "
                            "known to be shaped" % name)
        elif mark.get("problems"):
            blocking.append("renders/%s: %s Arabic label(s) still read wrong" % (name, mark["problems"]))
        elif names and not mark.get("labels") and name.lower().startswith(("plan_", "section_")):
            blocking.append("renders/%s carries no Arabic label: name the rooms in Arabic" % name)
    if not any(n.lower().startswith("section_") for n in pngs):
        blocking.append("renders/section_<n>.png is missing: draw at least one building section")
    return {"module": "acs_drawing_text", "function": "check_outputs", "blocking": blocking, "advisory": advisory}


if __name__ == "__main__":
    result = check_outputs(sys.argv[1] if len(sys.argv) > 1 else "/mnt/session/outputs")
    print(json.dumps(result, ensure_ascii=False, indent=1))
    sys.exit(1 if result["blocking"] else 0)
