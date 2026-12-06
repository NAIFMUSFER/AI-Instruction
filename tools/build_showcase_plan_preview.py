"""Write the landing's plan picture from the showcase sheet, in Arabic only.

public/showcase/villa-plan.svg is the full A1 sheet of the showcase villa, drawn by the
product's sheet code; the landing opens it from «فتح اللوحة كاملة». The small plan
picture on the landing (public/showcase/villa-plan-preview.svg) is the same drawing
cropped to the ground plan. Launch round 3 (L3-20) read in that picture «Level 0 floor
plan · 1:100», «S7 · 14.31 m2» and a bare «S27»: a visitor's picture speaks Arabic. This
writes the picture from the sheet with every word of it in Arabic: a room's net area as
«14.31 م²», the scale as «المقياس 1:100», the scale bar as «5 م»; a bare room number,
the sheet's English title-block lines and its working hashes are left out. The full sheet
is not changed.

    python tools/build_showcase_plan_preview.py           # rewrite the picture
    python tools/build_showcase_plan_preview.py --check   # fail when it differs
"""
import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHEET = ROOT / "public/showcase/villa-plan.svg"
TARGET = ROOT / "public/showcase/villa-plan-preview.svg"
# The ground plan on the A1 sheet, in sheet millimetres (one SVG unit = 1 mm).
CROP = (236, 64, 296, 458)
TITLE = "مخطط الدور الأرضي — فيلا سكنية بفناء داخلي ومسبح"
DESCRIPTION = ("مخطط معماري مفاهيمي بمقياس 1:100 من النموذج المعتمد: الجدران والأبواب والنوافذ والدرج "
               "والموقع حول المبنى، ومساحة كل غرفة صافية بين أوجه الجدران بالمتر المربع. ليس للتنفيذ.")
NUM = r"\d+(?:\.\d+)?"
# Title-block lines that only repeat an Arabic line beside them, or carry working hashes.
DROPPED = (
    re.compile(r"^Level \d+ floor plan$"),
    re.compile(r"^A-\d+ · \d+ / \d+$"),
    re.compile(r"^Scale .*$"),
    re.compile(r"^Dimensions in metres; areas in m2$"),
    re.compile(r"^(?:Revision|Model|Drafting) .*$"),
    re.compile(r"^CONCEPT PLAN - .*$"),
)


def _text(attrs, body):
    """One <text> element of the sheet, in Arabic, or None when it is left out."""
    layer = (re.search(r'data-layer="([^"]+)"', attrs) or [None, ""])[1]
    rtl = attrs if "direction=" in attrs else attrs + ' direction="rtl"'
    if re.fullmatch(r"S\d+", body):
        # A room number alone: on the plan it stands for a name the room has no room for,
        # and it is left out (the room keeps its Arabic name as its title); in the area
        # table it is the row's number.
        return None if layer == "A-FLOR-IDEN" else (attrs, body[1:])
    area = re.fullmatch(r"S\d+ · (%s) m2" % NUM, body)
    if area:
        return rtl, area.group(1) + " م²"
    if re.fullmatch(r"%s m2" % NUM, body):
        return rtl, body[:-3] + " م²"
    if re.fullmatch(r"Level \d+ floor plan · (1:\d+)", body):
        return rtl, "المقياس " + body.rsplit(" ", 1)[1]
    if re.fullmatch(r"%s m" % NUM, body):
        return rtl, body[:-2] + " م"
    if body == "N":
        return attrs, "ش"
    if any(rule.match(body) for rule in DROPPED):
        return None
    body = body.replace("(m2)", "(م²)").replace("ACS · ", "").replace(" على ورق A1", "")
    return attrs, body


def _room_description(match):
    net, axis_w, axis_d, axis_area, clear_w, clear_d = (match.group(k) for k in ("net", "aw", "ad", "aa", "cw", "cd"))
    return ("<desc>صافي %s × %s م · المساحة الصافية %s م² · على محاور الجدران %s × %s م (%s م²)</desc>"
            % (clear_w, clear_d, net, axis_w, axis_d, axis_area))


def generate(sheet=None):
    svg = SHEET.read_text(encoding="utf-8") if sheet is None else sheet
    x, y, w, h = CROP
    svg = re.sub(r'width="[^"]*" height="[^"]*" viewBox="[^"]*"',
                 'width="%d" height="%d" viewBox="%d %d %d %d"' % (w, h, x, y, w, h), svg, count=1)
    svg = re.sub(r'(<title id="plan-title">)[^<]*(</title>)', r"\g<1>%s\g<2>" % TITLE, svg, count=1)
    svg = re.sub(r'(<desc id="plan-description">)[^<]*(</desc>)', r"\g<1>%s\g<2>" % DESCRIPTION, svg, count=1)
    svg = re.sub(r"<metadata>.*?</metadata>", "", svg, flags=re.S)
    svg = re.sub(r"<desc>S\d+ · axis rectangle (?P<aw>{n}) × (?P<ad>{n}) m \((?P<aa>{n}) m2\) · clear (?P<cw>{n}) × "
                 r"(?P<cd>{n}) m · net area (?P<net>{n}) m2</desc>".format(n=NUM), _room_description, svg)

    def text(match):
        made = _text(match.group(1), match.group(2))
        return "" if made is None else "<text%s>%s</text>" % made
    return re.sub(r"<text\b([^>]*)>([^<]*)</text>", text, svg)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    updated = generate()
    if args.check:
        if updated != TARGET.read_text(encoding="utf-8"):
            raise SystemExit("The landing's plan picture differs from the showcase sheet; run tools/build_showcase_plan_preview.py")
    else:
        TARGET.write_text(updated, encoding="utf-8")
