"""Write the showcase sheet and the landing's plan picture, in Arabic only.

public/showcase/villa-plan.svg is the full A1 sheet of the showcase villa, drawn by the
product's sheet code; the landing opens it from «فتح اللوحة كاملة». The small plan
picture on the landing (public/showcase/villa-plan-preview.svg) is the same drawing
cropped to the ground plan. Launch round 3 (L3-20) read in that picture «Level 0 floor
plan · 1:100», «S7 · 14.31 m2» and a bare «S27»: a visitor's picture speaks Arabic.
Launch round 4 read the same English in the full sheet the link opens: its tab title «ACS
plan V1 — level 0», the title-block lines «Level 0 floor plan», «A-101 · 1 / 2», «Scale
1:100 at A1 · 1 unit = 1 m», the working hashes and «CONCEPT PLAN - NOT FOR CONSTRUCTION».

arabic_sheet() writes the sheet with every word of it in Arabic: a room's net area as
«14.31 م²», a room's number as «27», the scale as «المقياس 1:100», the scale bar as «5 م»,
north as «ش», the area unit as «(م²)»; the English title-block lines, each beside the Arabic
line that says the same, and the working hashes are left out; the tab title and the
descriptions a screen reader reads are Arabic. Only the brand «ACS» and the paper size «A1»
keep their letters. A text set right to left keeps its place: its anchor is turned with it.
Running it again on its own output changes nothing, so a sheet drawn afresh by the product
is brought back to Arabic by the same command. generate() then crops it to the picture.

    python tools/build_showcase_plan_preview.py           # rewrite the sheet and the picture
    python tools/build_showcase_plan_preview.py --check   # fail when either differs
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
SHEET_DESCRIPTION = ("لوحة مخطط معماري مفاهيمي بمقياس 1:100 على ورق A1 من النموذج المعتمد: "
                     "الجدران بسماكتها المعتمدة والأبواب والنوافذ والدرج وسلاسل الأبعاد بالمتر ومساحة كل غرفة "
                     "بالمتر المربع، والموقع حول المبنى من مسبح وحدائق وأسطح خشبية وممرات وبوابات. اتجاه فتح الأبواب "
                     "وجهة المفصلات افتراض رسم، ولا تُرسم شبكة المحاور الإنشائية ولا الأعمدة ولا التمديدات. ليست للتنفيذ.")
NUM = r"\d+(?:\.\d+)?"
# Title-block lines that only repeat an Arabic line beside them, or carry the sheet's code
# or its working hashes.
DROPPED = (
    re.compile(r"^Level \d+ floor plan$"),
    re.compile(r"^A-\d+ · \d+ / \d+$"),
    re.compile(r"^Scale .*$"),
    re.compile(r"^Dimensions in metres; areas in m2$"),
    re.compile(r"^(?:Revision|Model|Drafting) .*$"),
    re.compile(r"^CONCEPT PLAN - .*$"),
)


def _rtl(attrs):
    """A text set right to left. The sheet anchors a left-to-right text by its end or its
    start; right to left, those are the other side, so the anchor is turned with it and
    the text stays where the sheet put it."""
    if "direction=" in attrs:
        return attrs
    turned = {"start": "end", "end": "start"}
    attrs = re.sub(r'text-anchor="(start|end)"', lambda m: 'text-anchor="%s"' % turned[m.group(1)], attrs)
    return attrs + ' direction="rtl"'


def _arabic(attrs, body):
    """One <text> element of the sheet, in Arabic, or None when it is left out."""
    if re.fullmatch(r"S\d+", body):
        # A room's number: the area table's row, and on the plan the room that has no
        # room for its name.
        return attrs, body[1:]
    area = re.fullmatch(r"S\d+ · (%s) m2" % NUM, body)
    if area:
        return _rtl(attrs), area.group(1) + " م²"
    if re.fullmatch(r"%s m2" % NUM, body):
        return _rtl(attrs), body[:-3] + " م²"
    scale = re.fullmatch(r"Level \d+ floor plan · (1:\d+)", body)
    if scale:
        return _rtl(attrs), "المقياس " + scale.group(1)
    if re.fullmatch(r"%s m" % NUM, body):
        return _rtl(attrs), body[:-2] + " م"
    if body == "N":
        return _rtl(attrs), "ش"
    if any(rule.match(body) for rule in DROPPED):
        return None
    return attrs, body.replace("(m2)", "(م²)")


def _texts(svg, rewrite):
    def text(match):
        made = rewrite(match.group(1), match.group(2))
        return "" if made is None else "<text%s>%s</text>" % made
    return re.sub(r"<text\b([^>]*)>([^<]*)</text>", text, svg)


def _room_description(match):
    net, axis_w, axis_d, axis_area, clear_w, clear_d = (match.group(k) for k in ("net", "aw", "ad", "aa", "cw", "cd"))
    return ("<desc>صافي %s × %s م · المساحة الصافية %s م² · على محاور الجدران %s × %s م (%s م²)</desc>"
            % (clear_w, clear_d, net, axis_w, axis_d, axis_area))


def _rules(css):
    """The sheet's own stylesheet as [(specificity, order, (tag, classes), declarations)]. Only
    what the product's sheet code writes is read: a type selector («text»), one class or several
    joined («.A-SITE-PAVE.site-area»); anything else stops the tool rather than be dropped."""
    rules = []
    for order, (selector, body) in enumerate(re.findall(r"([^{}]+)\{([^{}]*)\}", css)):
        selector = selector.strip()
        match = re.fullmatch(r"([a-z]+)?((?:\.[A-Za-z0-9_-]+)*)", selector)
        if not match or not selector:
            raise SystemExit("The showcase sheet has a style rule this tool cannot write as attributes: " + selector)
        tag, classes = match.group(1), [c for c in match.group(2).split(".") if c]
        declarations = [tuple(part.strip() for part in item.split(":", 1)) for item in body.split(";") if item.strip()]
        rules.append(((len(classes), 1 if tag else 0), order, (tag, set(classes)), declarations))
    return sorted(rules, key=lambda rule: (rule[0], rule[1]))


def _attribute_value(value):
    # One CSS pixel is one user unit: «0.6px» is the attribute «0.6».
    return re.sub(r"^(%s)px$" % NUM, r"\1", value.strip())


def presentation_attributes(svg):
    """The sheet styled by attributes alone. The site's policy (style-src 'self') refuses the
    sheet's own <style> and every style="…" when the sheet is opened on the site, so «فتح اللوحة
    كاملة» showed every fill black (manager audit, FM-4). Each element gets, as presentation
    attributes, what its stylesheet rules and its style="…" gave it, in the cascade's order
    (specificity, then order; style="…" last), in place of an attribute of the same name: a rule
    outranks a presentation attribute, so the drawing is the same. Running it on its own output
    changes nothing."""
    block = re.search(r"<style\b[^>]*>(.*?)</style>", svg, re.S)
    rules = _rules(block.group(1)) if block else []
    if block:
        svg = svg[:block.start()] + svg[block.end():]
    # The one font of every text is said once, on the sheet itself, which the texts inherit
    # (nothing between sets another): written on each of 246 texts it made the landing's
    # picture 40 KB larger for a phone to load.
    fonts = {value for _, _, (tag, classes), declarations in rules for name, value in declarations if name == "font-family"}
    font_rules_on_text = all(tag == "text" and not classes for _, _, (tag, classes), declarations in rules
                             if any(name == "font-family" for name, _ in declarations))
    hoist = next(iter(fonts)) if len(fonts) == 1 and font_rules_on_text and "font-family" not in svg else None

    def element(match):
        tag, attrs, close = match.group(1), match.group(2) or "", match.group(3)
        classes = set((re.search(r'\bclass="([^"]*)"', attrs) or [None, ""])[1].split())
        values = {}
        for _, _, (rule_tag, rule_classes), declarations in rules:
            if (rule_tag is None or rule_tag == tag) and rule_classes <= classes:
                values.update(declarations)
        inline = re.search(r'\sstyle="([^"]*)"', attrs)
        if inline:
            values.update(tuple(part.strip() for part in item.split(":", 1)) for item in inline.group(1).split(";") if item.strip())
            attrs = attrs[:inline.start()] + attrs[inline.end():]
        if hoist:
            values.pop("font-family", None)
            if tag == "svg":
                values["font-family"] = hoist
        if not values:
            return match.group(0) if not inline else "<%s%s%s>" % (tag, attrs, close)
        for name, value in values.items():
            attrs = re.sub(r'\s%s="[^"]*"' % re.escape(name), "", attrs)
        trail = re.search(r"\s*$", attrs).group(0)
        attrs = attrs[:len(attrs) - len(trail)] + "".join(' %s="%s"' % (n, _attribute_value(v)) for n, v in values.items()) + trail
        return "<%s%s%s>" % (tag, attrs, close)

    return re.sub(r"<([a-z][A-Za-z0-9:-]*)(\s[^<>]*?)?(/?)>", element, svg)


def arabic_sheet(svg):
    """The full sheet with every word of it in Arabic (see the top of this file), styled by
    attributes alone (presentation_attributes)."""
    svg = presentation_attributes(svg)
    # Re-verify 2026-12-09 (N7): the landing opens this file on its own, and at 841 × 594 mm a
    # phone showed a third of it. It now fits the window (its viewBox is still the A1 sheet in
    # millimetres, and its title block still says A1 at 1:100); a phone zooms in to read it.
    svg = re.sub(r'^(<svg\b[^>]*?) width="[^"]*" height="[^"]*"', r'\g<1> width="100%" height="100%"', svg, count=1)
    svg = re.sub(r'(<title id="plan-title">)[^<]*(</title>)', r"\g<1>%s\g<2>" % TITLE, svg, count=1)
    svg = re.sub(r'(<desc id="plan-description">)[^<]*(</desc>)', r"\g<1>%s\g<2>" % SHEET_DESCRIPTION, svg, count=1)
    svg = re.sub(r"<desc>S\d+ · axis rectangle (?P<aw>{n}) × (?P<ad>{n}) m \((?P<aa>{n}) m2\) · clear (?P<cw>{n}) × "
                 r"(?P<cd>{n}) m · net area (?P<net>{n}) m2</desc>".format(n=NUM), _room_description, svg)
    return _texts(svg, _arabic)


def _picture(attrs, body):
    """One <text> of the Arabic sheet on the cropped picture, or None when it is left out."""
    layer = (re.search(r'data-layer="([^"]+)"', attrs) or [None, ""])[1]
    if layer == "A-FLOR-IDEN" and re.fullmatch(r"\d+", body):
        # A room number alone stands for a name the room has no room for; the picture has
        # no area table to look it up in, so it is left out.
        return None
    return attrs, body.replace("ACS · ", "").replace(" على ورق A1", "")


def generate(sheet=None):
    svg = arabic_sheet(SHEET.read_text(encoding="utf-8") if sheet is None else sheet)
    x, y, w, h = CROP
    svg = re.sub(r'width="[^"]*" height="[^"]*" viewBox="[^"]*"',
                 'width="%d" height="%d" viewBox="%d %d %d %d"' % (w, h, x, y, w, h), svg, count=1)
    svg = re.sub(r'(<desc id="plan-description">)[^<]*(</desc>)', r"\g<1>%s\g<2>" % DESCRIPTION, svg, count=1)
    svg = re.sub(r"<metadata>.*?</metadata>", "", svg, flags=re.S)
    return _texts(svg, _picture)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    current = SHEET.read_text(encoding="utf-8")
    sheet = arabic_sheet(current)
    picture = generate(sheet)
    if args.check:
        if sheet != current:
            raise SystemExit("The showcase sheet has English in it; run tools/build_showcase_plan_preview.py")
        if picture != TARGET.read_text(encoding="utf-8"):
            raise SystemExit("The landing's plan picture differs from the showcase sheet; run tools/build_showcase_plan_preview.py")
    else:
        SHEET.write_text(sheet, encoding="utf-8")
        TARGET.write_text(picture, encoding="utf-8")
