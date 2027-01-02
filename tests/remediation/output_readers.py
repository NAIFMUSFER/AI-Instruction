"""Read the plain facts of a building back out of each file the product makes from it.

One reader for one kind of file. None imports a module of the product: a reader that asked
the code under test what it had meant to write would agree with it by definition. Each
returns ``{(fact, place): value}`` in one vocabulary, metres, x to the east and z to the
south of the plot's north-west corner, storeys counted from the lowest (0, 1, 2 ...).

=================  ==========================  =========================================
fact               place                       value
=================  ==========================  =========================================
storeys, plot      None                        number; (width, depth)
storey, level      storey                      its name; the height of its floor
rooms, words       storey                      sorted room names; the sorted words in them
size, area         (storey, room name)         clear (width, depth); net area
sizes, areas       storey                      the same, sorted, where the file lists no name beside them
built area         storey                      to the outside face of the walls
stairs, lifts      storey                      flights that start there; lift shafts
doors, windows     storey                      [("x" or "z" the wall runs, centre along it, the wall, width)]
ways               storey                      the same for every way through a wall: doors, and gaps with no leaf
stalls outside/in  None                        counted car stalls
stalls in by one   None                        car-sized rectangles drawn inside the building
stalls drawn       None                        stalls with their own lines
gates              None                        the same, on the boundary
site               None                        sorted names of the surfaces on the land
pool, green ...    None                        [rectangle] of each surface on the land
wall               None                        [rectangle] of each run of the boundary wall
column, rack ...   storey                      [rectangle] of each thing standing in a room
=================  ==========================  =========================================
"""
import html
import json
import math
import re
import struct
import unicodedata
import zipfile
from base64 import b64decode
from collections import defaultdict

NUM = r"(-?\d+(?:\.\d+)?)"
ITEMS = ("column", "stall", "rack", "lane", "station", "furniture")


def clean(text):
    return " ".join(re.sub("[\u200e\u200f\u202a-\u202e\u2066-\u2069]", "", str(text)).split())


def rooms_facts(out, storey, rooms):
    """``rooms``: [(name, (w, d) or None, area or None)] of one storey."""
    out[("rooms", storey)] = sorted(name for name, _, _ in rooms)
    out[("words", storey)] = sorted(word for name, _, _ in rooms for word in name.split())
    out[("sizes", storey)] = sorted(size for _, size, _ in rooms if size)
    out[("areas", storey)] = sorted(area for _, _, area in rooms if area is not None)
    for name, size, area in rooms:
        if size:
            out[("size", (storey, name))] = size
        if area is not None:
            out[("area", (storey, name))] = area


# ── geometry shared by the drawings ─────────────────────────────────────────
def car_sized(box):
    """A rectangle a car stands in: 2.2 to 4 m by 4.5 to 6.5 m, whichever way it lies."""
    short, long = sorted((box[2] - box[0], box[3] - box[1]))
    return 2.2 <= short <= 4 and 4.5 <= long <= 6.5


def near(a, b, tol=0.02):
    return math.dist(a, b) <= tol


def openings(lines, arcs):
    """Doors from what a drawing shows of them: a quarter circle and the line of its open
    leaf give the hinge, and so the closed side; two leaves that meet are one door. A door
    with no swing (a loading door) is a line across its opening."""
    leaves, used = [], set()
    for ends in arcs:
        for k, (a, b) in enumerate(lines):
            hit = next(((hinge, ends[1 - e]) for hinge, tip in ((a, b), (b, a)) for e in (0, 1)
                        if near(tip, ends[e]) and abs(math.dist(hinge, ends[1 - e]) - math.dist(a, b)) < 0.02), None)
            if hit:
                leaves.append(hit)
                used.add(k)
                break
        else:
            raise AssertionError("a door's swing with no leaf at %r" % (ends,))
    spans = []
    while leaves:
        hinge, shut = leaves.pop()
        twin = next((l for l in leaves if near(l[1], shut) and not near(l[0], hinge)), None)
        if twin:
            leaves.remove(twin)
        spans.append((hinge, twin[0] if twin else shut))
    left = [pair for k, pair in enumerate(lines) if k not in used]
    slid = sliding(left)
    spans += [ends for _, ends in slid]
    drawn = {k for panels, _ in slid for k in panels}
    spans += [pair for k, pair in enumerate(left) if k not in drawn and math.dist(*pair) > 0.6]
    return sorted(middle(a, b) for a, b in spans)


def sliding(lines):
    """Sliding doors, a lift's among them: two thin panels, one behind the other, that lap in
    the middle of the opening. [(the lines that draw them, the opening's two ends)]"""
    panels, k = [], 0
    while k + 4 <= len(lines):
        four = lines[k:k + 4]
        if all(near(four[i][1], four[(i + 1) % 4][0], 0.002) for i in range(4)):
            x0, z0, x1, z1 = bounds([p for pair in four for p in pair])
            if min(x1 - x0, z1 - z0) < 0.1:
                panels.append((range(k, k + 4), (x0, z0, x1, z1)))
                k += 4
                continue
        k += 1
    out = []
    for (one, a), (two, b) in zip(panels, panels[1:]):
        along = 0 if a[2] - a[0] > a[3] - a[1] else 1
        face = max(a[1 - along], b[1 - along])                    # the line the two panels share
        if (b[2 + along] - b[along] > b[3 - along] - b[1 - along] and abs(a[3 - along] - b[1 - along]) < 0.005
                and a[along] < b[along] < a[2 + along] < b[2 + along]):
            ends = [[0.0, 0.0], [0.0, 0.0]]
            for end, at in zip(ends, (a[along], b[2 + along])):
                end[along], end[1 - along] = at, face
            out.append(([*one, *two], tuple(map(tuple, ends))))
    return out


def ways(lines, arcs, overhead, walls):
    """The doors, and what the approved sheets draw dashed across a gap in a wall (a door
    that goes up, a passage with no leaf). A stair's far flight is dashed too: it does not
    end at the wall on both sides."""
    jambs = [p for pair in walls for p in pair]
    return sorted(openings(lines, arcs) + panes([pair for pair in overhead if all(any(near(p, j) for j in jambs) for p in pair)]))


def middle(a, b):
    """An opening from its two ends: (the way its wall runs, its middle along it, the wall, its width)."""
    along = 0 if abs(a[0] - b[0]) > abs(a[1] - b[1]) else 1
    return ("xz"[along], round((a[along] + b[along]) / 2, 3), round((a[1 - along] + b[1 - along]) / 2, 3), round(math.dist(a, b), 3))


def panes(lines):
    """Windows from their parallel lines: lines over one span, a wall's thickness apart."""
    groups = []
    for a, b in lines:
        if math.dist(a, b) < 0.25:
            continue            # the jamb of a window
        a, b = sorted((a, b))
        for group in groups:
            c, d = group[0]
            if max(math.dist(a, c), math.dist(b, d)) < 0.4 and abs(math.dist(a, c) - math.dist(b, d)) < 0.02:
                group.append((a, b))
                break
        else:
            groups.append([(a, b)])
    mean = lambda points: tuple(sum(v) / len(points) for v in zip(*points))
    return sorted(middle(mean([a for a, _ in g]), mean([b for _, b in g])) for g in groups)


def span(a, b, c, d):
    """The same from the rectangle an opening covers on the plan."""
    return middle((a, (b + d) / 2), (c, (b + d) / 2)) if c - a > d - b else middle(((a + c) / 2, b), ((a + c) / 2, d))


def rectangles(lines):
    """The rectangles drawn as four lines each, in the order they were drawn."""
    return sorted(bounds([p for pair in lines[k:k + 4] for p in pair]) for k in range(0, len(lines), 4))


def bounds(points):
    xs, zs = [p[0] for p in points], [p[1] for p in points]
    return tuple(round(v, 3) for v in (min(xs), min(zs), max(xs), max(zs)))


def within(a, b):
    """Whether the rectangle a lies inside the rectangle b."""
    return b[0] <= a[0] and b[1] <= a[1] and a[2] <= b[2] and a[3] <= b[3]


def sheet_title(lines):
    """The storey a sheet names in its title, or None."""
    return next((l.replace("مخطط ", "", 1) for l in lines if l.startswith("مخطط ") and "مفاهيمي" not in l), None)


def gate_openings(lines):
    return sorted(middle(a, b) for a, b in lines if math.dist(a, b) > 0.5)


# ── the plan itself ─────────────────────────────────────────────────────────
def read_plan(model):
    """What the saved plan states, read without the product's rules."""
    out, levels = {}, sorted(model["levels"], key=lambda level: level["index"])
    site = model["site"]
    out[("storeys", None)], out[("plot", None)] = len(levels), (site["w"], site["d"])
    floors = [model["floors"][level["template"]]["rooms"] for level in levels]
    stair = lambda room: "stair" in room["role"]
    over = lambda a, b: min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]) > .5 and min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]) > .5
    for i, (level, rooms) in enumerate(zip(levels, floors)):
        if level.get("name"):                # a storey the plan leaves unnamed is named by the product
            out[("storey", i)] = level["name"]
        out[("level", i)] = level.get("elevation", level["index"] * model.get("floor_height", 0))
        names = [clean(r["name"]) for r in rooms]
        assert len(set(names)) == len(names), "a test building names each room of a storey once: %s" % names
        out[("rooms", i)], out[("words", i)] = sorted(names), sorted(w for n in names for w in n.split())
        above = floors[i + 1] if i + 1 < len(floors) else []
        out[("stairs", i)] = sum(stair(r) and any(stair(u) and over(r["rect"], u["rect"]) for u in above) for r in rooms)
        out[("lifts", i)] = sum(bool(re.search("lift|elevator", r["role"])) for r in rooms)
        for fact, groups in (("doors", ("doors", "docks")), ("ways", ("doors", "docks")), ("windows", ("windows",))):
            found = []
            for room in rooms:
                x, z, w, d = room["rect"]
                for o in (o for g in groups for o in room.get(g) or []):
                    for k in range(o.get("count", 1)):          # a row of loading doors
                        along = o["offset"] + k * o.get("pitch", 0)
                        at = {"N": ("x", x + along, z), "S": ("x", x + along, z + d), "W": ("z", z + along, x), "E": ("z", z + along, x + w)}[o["edge"]]
                        if fact == "doors" and o.get("leaf") is False:
                            continue
                        if not any(at[0] == f[0] and near(at[1:], f[1:3]) for f in found):         # both rooms list it
                            found.append((*at, o["width"]))
            out[(fact, i)] = sorted(found)
        things = {kind: [] for kind in (*ITEMS, "other")}
        for room in rooms:
            x, z = room["rect"][:2]
            for group in ("objects", "furniture"):             # their middle is stated, or their rectangle
                for o in room.get(group) or []:
                    kind = "furniture" if group == "furniture" else {"column": "column", "parking": "stall"}.get(o["kind"], "other")
                    a, b, w, d = o.get("rect") or (o["x"] - o["w"] / 2, o["z"] - o["d"] / 2, o["w"], o["d"])
                    for k in range(o.get("count", 1)):
                        e, f = x + a + k * o.get("pitch", 0) * (o.get("dir") == "x"), z + b + k * o.get("pitch", 0) * (o.get("dir") == "z")
                        things[kind].append((e, f, e + w, f + d))
            for kind, group in (("rack", "racks"), ("lane", "lanes"), ("station", "stations")):   # their north-west corner is stated
                for o in room.get(group) or []:
                    for k in range(o.get("count", 1)):
                        a = x + o["x"] + (k * o.get("pitch", 0) if o["dir"] == "x" else 0)
                        b = z + o["z"] + (k * o.get("pitch", 0) if o["dir"] == "z" else 0)
                        things[kind].append((a, b, a + o["w"], b + o["d"]))
        for kind, rects in things.items():
            out[(kind, i)] = sorted(rects)
        out[("things", i)] = sorted(r for kind, rects in things.items() if kind != "lane" for r in rects)
    one_by_one = sum(len(out[("stall", i)]) for i in range(len(floors)))
    out[("stalls in by one", None)] = one_by_one
    if one_by_one:                           # a plan that only states a number of them, or an area, is not counted here
        out[("stalls in", None)] = one_by_one + sum(len(r.get("stalls") or []) for rooms in floors for r in rooms
                                                    if isinstance(r.get("stalls"), list))
    features = site.get("features") or []
    out[("site", None)] = sorted(f["name"] for f in features if f["kind"] != "gate")
    for kind in ("pool", "green"):
        out[(kind, None)] = sorted((f["rect"][0], f["rect"][1], f["rect"][0] + f["rect"][2], f["rect"][1] + f["rect"][3])
                                   for f in features if f["kind"] == kind)
    edge = {"N": ("x", 0), "S": ("x", site["d"]), "W": ("z", 0), "E": ("z", site["w"])}
    out[("stalls drawn", None)] = sum(len(f.get("stalls") or []) for f in features)
    out[("gates", None)] = sorted((edge[f["edge"]][0], f["x"], edge[f["edge"]][1], f["width"]) for f in features if f["kind"] == "gate")
    return out


# ── words ───────────────────────────────────────────────────────────────────
def read_report(text):
    """report.md: the counts, the area table and one table for each storey."""
    out, text = {}, clean_lines(text)
    count = re.search(r"عدد الأدوار: (\d+) · عدد الأدراج: (\d+) · عدد المصاعد: (\d+)", "\n".join(text))
    out[("storeys", None)], out[("stair shafts", None)], out[("lift shafts", None)] = map(int, count.groups())
    section, names, rows, tables, summary = None, [], [], {}, {}
    for line in text:
        if line.startswith("### "):
            section, rows = line[4:], []
            if section != "ملخص المساحات":
                names.append(section)
                tables[section] = rows
        elif line.startswith("مثل ") and section:
            tables[section] = tables[line[4:].rstrip(".")]
        elif line.startswith("|") and section:
            cells = [c.strip() for c in line.strip("|").split("|")]
            if section == "ملخص المساحات":
                summary[cells[0]] = cells[-1]
            elif cells[0] not in ("الفراغ", "---", "المجموع"):
                size = re.match(NUM + " × " + NUM, cells[1])
                rows.append((cells[0], size and (float(size[1]), float(size[2])), float(re.findall(NUM, cells[2])[-1]) if re.search(r"\d", cells[2]) else None))
    for i, name in enumerate(names):
        out[("storey", i)] = name
        rooms_facts(out, i, tables[name])
        built = summary.get("المساحة المبنية في " + name)
        if built:
            out[("built area", i)] = float(re.match(NUM, built)[1])
    out[("plot", None)] = tuple(map(float, re.search(NUM + " × " + NUM, summary["مساحة الأرض"]).groups()))
    for fact, row in (("stalls outside", "المواقف على الأرض"), ("stalls in", "المواقف داخل المبنى")):
        out[(fact, None)] = leading_count(summary.get(row))
    return out


def clean_lines(text):
    return [clean(line) for line in text.splitlines()]


def leading_count(words):
    found = re.match(r"(\d+)", words or "")
    return int(found[1]) if found else 0


def read_judge(text):
    """What the reviewing service is told of the building."""
    out, storey, rooms, site = {}, 0, None, []
    lines = clean_lines(text)
    whole = "\n".join(lines)
    out[("storeys", None)] = int(re.search(r"عدد الأدوار: (\d+)", whole)[1])
    out[("plot", None)] = tuple(map(float, re.search("الأرض: " + NUM + " × " + NUM, whole).groups()))
    for line in lines:
        if line.startswith("## "):
            title = re.sub(r" \(.*\)$", "", line[3:])
            here = [] if title == "الموقع" else title.split("، ")
            rooms = None if title == "الموقع" else []
            for name in here:
                out[("storey", storey)] = name
                out[("table", storey)] = rooms
                storey += 1
        elif line.startswith("- ") and rooms is not None:
            size = re.search(NUM + " × " + NUM + r" م \(" + NUM + " م²", line)
            rooms.append((line[2:].split(" · ")[0], (float(size[1]), float(size[2])), float(size[3])))
        elif line.startswith("- "):
            if " · gate" not in line:
                site.append(line[2:].split(" · ")[0])
    for i in range(storey):
        rooms_facts(out, i, out.pop(("table", i)))
    out[("site", None)] = sorted(site)
    for fact, row in (("stalls outside", "عدد المواقف على الأرض: "), ("stalls in", "عدد المواقف داخل المبنى: ")):
        out[(fact, None)] = leading_count(next((line[len(row):] for line in lines if line.startswith(row)), ""))
    return out


# ── the approved drawings ───────────────────────────────────────────────────
def svg_path(d, metres):
    """(segments, arcs as their two ends) of a path of M, L and A."""
    lines, arcs, at = [], [], None
    for command, values in re.findall(r"([MLAZ])([^MLAZ]*)", d):
        v = [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", values)]
        if command == "Z":
            continue
        to = metres(v[-2], v[-1])
        if command != "M":
            (arcs if command == "A" else lines).append((at, to))
        at = to
    return lines, arcs


def read_svg(text):
    out = {(fact, None): [] for fact in ("pool", "green", "wall", "gates")}
    scale = float(re.search(r'data-acs-scale="1:(\d+)"', text)[1]) / 1000            # paper millimetres to metres
    sheets = re.split(r'(?=<g class="acs-sheet")', text)[1:]
    sheets.sort(key=lambda sheet: int(re.search(r'data-level-index="(-?\d+)"', sheet)[1]))
    out[("storeys", None)] = len(sheets)
    for i, sheet in enumerate(sheets):
        x0, y0, w, h = map(float, re.search(r'class="C-PROP" x="%s" y="%s" width="%s" height="%s"' % (NUM, NUM, NUM, NUM), sheet).groups())
        metres = lambda x, y: (round((x - x0) * scale, 4), round((y - y0) * scale, 4))
        out[("plot", None)] = (round(w * scale, 3), round(h * scale, 3))
        drawn = defaultdict(lambda: ([], []))
        for layer, d in re.findall(r'<path class="([A-Z-]+)[^"]*" d="([^"]*)"', sheet):
            for have, more in zip(drawn[layer], svg_path(d, metres)):
                have += more
        words = [clean(html.unescape(re.sub(r"<[^>]+>", "", m))) for m in re.findall(r"<text[^>]*>(.*?)</text>", sheet, re.S)]
        out[("storey", i)] = clean(html.unescape(re.search(r"<title>(.*?)</title>", sheet)[1])).replace("مخطط ", "", 1)
        rooms = []
        for body in re.findall(r'<g data-source-id="[^"]*" data-room-number="[^"]*">(.*?)</g>', sheet, re.S):
            name, said = (clean(html.unescape(re.search(r"<%s>(.*?)</%s>" % (tag, tag), body, re.S)[1])) for tag in ("title", "desc"))
            size = re.search("المقاس الصافي " + NUM + " × " + NUM, said)
            area = re.search("المساحة الصافية " + NUM, said)
            if area:
                rooms.append((name, size and (float(size[1]), float(size[2])), float(area[1])))
        rooms_facts(out, i, rooms)
        out[("built area", i)] = after(words, "مساحة المسقط حتى الوجه الخارجي للجدران")
        out[("ways", i)] = ways(drawn["A-DOOR"][0], drawn["A-DOOR-SWNG"][1], drawn["A-FLOR-OVHD"][0], drawn["A-WALL"][0])
        out[("windows", i)] = panes(drawn["A-GLAZ"][0])
        out[("lifts", i)] = len(drawn["A-FLOR-EVTR"][0]) // 2
        out[("stairs", i)] = words.count("صعود")
        site = re.findall(r'<g data-site-feature="([^"]*)" data-site-id="[^"]*"><title>(.*?)</title>(.*?)</g>', sheet, re.S)
        if site or drawn["A-SITE-WALL"][0]:
            for kind in ("pool", "green"):
                out[(kind, None)] = sorted(bounds([p for d in re.findall(r' d="([^"]*)"', body) for pair in svg_path(d, metres)[0] for p in pair])
                                           for k, _, body in site if k == kind)
            out[("wall", None)] = rectangles(drawn["A-SITE-WALL"][0])
            out[("gates", None)] = gate_openings(drawn["A-SITE-GATE"][0])
        out[("stalls drawn", None)] = max(out.get(("stalls drawn", None), 0), len(drawn["A-SITE-PARK"][0]) // 4)
    return out


def after(words, title):
    """The number written beside a title: in the same line, or in the next one."""
    k = next(k for k, line in enumerate(words) if line.startswith(title))
    return float(re.search(NUM + r"(?= م²|$)", (words[k][len(title):] or words[k + 1]).replace("م²", "").strip())[1])


def dxf_line(e, dx=0.0, dy=0.0):
    return tuple((round(float(p.x) - dx, 4), round(dy - float(p.y), 4)) for p in (e.dxf.start, e.dxf.end))


def dxf_arc(e, dx=0.0, dy=0.0):
    return tuple((float(e.dxf.center.x) - dx + e.dxf.radius * math.cos(math.radians(a)),
                  dy - float(e.dxf.center.y) - e.dxf.radius * math.sin(math.radians(a))) for a in (e.dxf.start_angle, e.dxf.end_angle))


def read_dxf(path):
    """The approved set: the sheets stand side by side, each on its own layers."""
    import ezdxf
    sets = defaultdict(lambda: defaultdict(list))
    for e in ezdxf.readfile(path).modelspace():
        layer = re.match(r"([LB])(\d+)-(.*)", e.dxf.layer)
        if layer:
            sets[int(layer[2]) * (-1 if layer[1] == "B" else 1)][layer[3]].append(e)
    out = {("storeys", None): len(sets), **{(fact, None): [] for fact in ("pool", "green", "wall", "gates")}}
    for i, (_, layers) in enumerate(sorted(sets.items())):
        plot = [p for e in layers["C-PROP"] for p in (e.dxf.start, e.dxf.end)]
        dx, dy = min(p.x for p in plot), max(p.y for p in plot)
        out[("plot", None)] = (round(max(p.x for p in plot) - dx, 3), round(dy - min(p.y for p in plot), 3))
        lines = lambda layer: [dxf_line(e, dx, dy) for e in layers.get(layer, []) if e.dxftype() == "LINE"]
        texts = lambda layer: [clean(e.dxf.text) for e in layers.get(layer, []) if e.dxftype() == "TEXT"]
        out[("storey", i)] = sheet_title(texts("A-ANNO-TEXT"))
        out[("words", i)] = sorted(w for t in texts("A-FLOR-IDEN") for w in t.split())
        out[("stairs", i)] = texts("A-FLOR-STRS").count("صعود")
        out[("lifts", i)] = len(lines("A-FLOR-EVTR")) // 2
        arcs = [dxf_arc(e, dx, dy) for e in layers.get("A-DOOR-SWNG", []) if e.dxftype() == "ARC"]
        out[("ways", i)] = ways(lines("A-DOOR"), arcs, lines("A-FLOR-OVHD"), lines("A-WALL"))
        out[("windows", i)] = panes(lines("A-GLAZ"))
        if texts("A-SITE-IDEN") or lines("A-SITE-WALL"):
            for kind, layer in (("pool", "A-SITE-POOL"), ("green", "A-SITE-PLNT")):
                out[(kind, None)] = rectangles(lines(layer))
            out[("wall", None)] = rectangles(lines("A-SITE-WALL"))
            out[("gates", None)] = gate_openings(lines("A-SITE-GATE"))
        out[("stalls drawn", None)] = max(out.get(("stalls drawn", None), 0), len(lines("A-SITE-PARK")) // 4)
    return out


def read_pdf(path):
    """The approved set's words, page by page (its lines are the SVG's)."""
    from pypdf import PdfReader
    pages = [clean_lines(unicodedata.normalize("NFKC", page.extract_text())) for page in PdfReader(path).pages]
    out = {("storeys", None): len(pages)}
    for i, lines in enumerate(pages):
        out[("storey", i)] = sheet_title(lines)
        rows = [re.match(r"S([0-9].*?)2 م" + NUM + "2 م" + NUM + "$", l) for l in lines]
        rows = [row for row in rows if row]                     # «S1 101 غرفة»: the rows are numbered in order
        assert all(row[1].startswith(str(k)) for k, row in enumerate(rows, 1)), rows
        out[("words", i)] = sorted(w for k, row in enumerate(rows, 1) for w in row[1][len(str(k)):].split())
        out[("areas", i)] = sorted(float(row[2]) for row in rows)
        built = next(l for l in lines if l.startswith("مساحة المسقط حتى الوجه الخارجي للجدران"))
        out[("built area", i)] = float(re.search(NUM + "$", built)[1])
    return out


# ── the building file (IFC) ─────────────────────────────────────────────────
class Step:
    """Enough of a STEP file to follow one: entities by number, their arguments, their places."""

    def __init__(self, text):
        self.rows, self.kinds = {}, defaultdict(list)
        for number, kind, args in re.findall(r"^#(\d+)=(IFC\w+)\((.*)\);$", text, re.M):
            self.rows[int(number)] = (kind, self.split(args))
            self.kinds[kind].append(int(number))

    @staticmethod
    def split(args):
        parts, depth, quoted, start = [], 0, False, 0
        for k, c in enumerate(args + ","):
            if c == "'":
                quoted = not quoted
            elif not quoted:
                depth += (c == "(") - (c == ")")
                if c == "," and depth == 0:
                    parts.append(args[start:k])
                    start = k + 1
        return parts

    def of(self, ref):
        return self.rows[int(ref.strip("#"))][1]

    @staticmethod
    def refs(value):
        return [int(n) for n in re.findall(r"#(\d+)", value)]

    @staticmethod
    def text(value):
        return clean(re.sub(r"\\X2\\([0-9A-F]+)\\X0\\", lambda m: bytes.fromhex(m[1]).decode("utf-16-be"), value.strip("'")))

    @staticmethod
    def numbers(value):
        return [float(n) for n in re.findall(r"-?\d+(?:\.\d*)?(?:[eE][-+]?\d+)?", value)]

    def place(self, ref):
        """((x, y, z), direction of its own x axis) of a local placement in the building."""
        parent, relative = self.of(ref)
        (px, py, pz), (ux, uy) = ((0, 0, 0), (1, 0)) if parent == "$" else self.place(parent)
        point, _, along = self.of(relative)
        x, y, z = self.numbers(self.of(point)[0])
        vx, vy = (1, 0) if along == "$" else self.numbers(self.of(along)[0])[:2]
        return (px + ux * x - uy * y, py + uy * x + ux * y, pz + z), (ux * vx - uy * vy, uy * vx + ux * vy)


def read_ifc(text):
    f, out = Step(text), {}
    storeys = sorted(f.kinds["IFCBUILDINGSTOREY"], key=lambda n: f.numbers(f.rows[n][1][9])[0])
    out[("storeys", None)] = len(storeys)
    inside, sets = {}, defaultdict(dict)
    for n in f.kinds["IFCRELAGGREGATES"] + f.kinds["IFCRELCONTAINEDINSPATIALSTRUCTURE"]:
        args = f.rows[n][1]
        whole, parts = (args[4], args[5]) if f.rows[n][0] == "IFCRELAGGREGATES" else (args[5], args[4])
        for part in f.refs(parts):
            inside[part] = int(whole.strip("#"))
    for n in f.kinds["IFCRELDEFINESBYPROPERTIES"]:
        args = f.rows[n][1]
        for owner in f.refs(args[4]):
            row = f.of(args[5])
            for p in f.refs(row[-1]):
                kind, value = f.rows[p]
                sets[owner][f.text(row[2]) + "." + f.text(value[0])] = value[3 if kind == "IFCQUANTITYAREA" else 2]
    for i, n in enumerate(storeys):
        args, mine = f.rows[n][1], lambda kind: [k for k in f.kinds[kind] if inside.get(k) == n]
        out[("storey", i)], out[("level", i)] = f.text(args[2]), f.numbers(args[9])[0]
        number = lambda k, name: f.numbers(sets[k][name])[-1] if name in sets[k] else None
        rooms = [(f.text(f.rows[k][1][2]), (number(k, "ACS_SpaceSize.ClearWidth"), number(k, "ACS_SpaceSize.ClearDepth")),
                  number(k, "Qto_SpaceBaseQuantities.NetFloorArea")) for k in mine("IFCSPACE")]
        rooms_facts(out, i, [(name, size if all(size) else None, area) for name, size, area in rooms])
        out[("stairs", i)] = len(mine("IFCSTAIR"))
        for fact, kind in (("doors", "IFCDOOR"), ("windows", "IFCWINDOW")):
            found = []
            for k in mine(kind):
                row = f.rows[k][1]
                (x, y, _), (ux, uy) = f.place(row[5])
                width = f.numbers(row[9])[0]
                found.append(middle((x, -y), (x + ux * width, -(y + uy * width))))
            out[(fact, i)] = sorted(found)
        out[("column", i)] = sorted(f_box(f, k) for k in mine("IFCCOLUMN"))
    out[("wall", None)] = sorted(f_box(f, k) for k in f.kinds["IFCWALL"] if f.rows[k][1][4] == "'BOUNDARY_WALL'")
    proxies = [f.text(f.rows[k][1][2]) for k in f.kinds["IFCBUILDINGELEMENTPROXY"]]
    out[("stalls drawn", None)] = sum(name.startswith("خطوط موقف") for name in proxies)
    return out


def f_box(f, k):
    """The rectangle an element's own solid covers on the plan."""
    row = f.rows[k][1]
    (x, y, _), (ux, uy) = f.place(row[5])
    points = []
    for solid in (s for r in f.refs(f.of(row[6])[2]) for s in f.refs(f.rows[r][1][3])):
        profile, position = f.rows[solid][1][:2]
        (ox, oy, _), _ = solid_place(f, position)
        kind, args = f.rows[int(profile.strip("#"))]
        assert kind == "IFCRECTANGLEPROFILEDEF", kind
        cx, cy = f.numbers(f.of(f.of(args[2])[0])[0]) if args[2] != "$" else (0, 0)
        w, d = f.numbers(args[3])[0], f.numbers(args[4])[0]
        for a in (cx - w / 2, cx + w / 2):
            for b in (cy - d / 2, cy + d / 2):
                a1, b1 = a + ox, b + oy
                points.append((x + ux * a1 - uy * b1, -(y + uy * a1 + ux * b1)))
    return bounds(points)


def solid_place(f, ref):
    return ((0, 0, 0), (1, 0)) if ref == "$" else ((*f.numbers(f.of(f.of(ref)[0])[0]), 0)[:3], (1, 0))


# ── the 3D files ────────────────────────────────────────────────────────────
def gltf_document(raw):
    if raw[:4] != b"glTF":
        doc = json.loads(raw)
        return doc, [b64decode(b["uri"].split(",", 1)[1]) for b in doc["buffers"]]
    size = struct.unpack("<I", raw[12:16])[0]
    return json.loads(raw[20:20 + size]), [raw[28 + size:]]


def vertices(doc, blobs, primitive):
    a = doc["accessors"][primitive["attributes"]["POSITION"]]
    view = doc["bufferViews"][a["bufferView"]]
    start, step = view.get("byteOffset", 0) + a.get("byteOffset", 0), view.get("byteStride") or 12
    return [struct.unpack_from("<3f", blobs[view["buffer"]], start + k * step) for k in range(a["count"])]


def solid(points):
    return tuple(tuple(round(pick(v), 3) for v in zip(*points)) for pick in (min, max))


def read_gltf(raw):
    doc, blobs = gltf_document(raw)
    solids = defaultdict(list)
    for node in doc["nodes"]:
        if "mesh" in node:
            assert not node.get("rotation") and not node.get("matrix"), "a turned node: teach the reader to turn it"
            s, t = node.get("scale", [1, 1, 1]), node.get("translation", [0, 0, 0])
            solids[node["name"]].append(solid([[v * a + b for v, a, b in zip(p, s, t)]
                                               for part in doc["meshes"][node["mesh"]]["primitives"] for p in vertices(doc, blobs, part)]))
    levels = sorted((doc["scenes"][0]["extras"]["acs_levels"]), key=lambda level: level["index"])
    out = named_solids(solids, [level["index"] for level in levels])
    out.update({("level", i): level["elevation_m"] for i, level in enumerate(levels)})
    marks = [(node.get("extras") or {}).get("acs_site_feature") or {} for node in doc["nodes"]]
    out[("stalls drawn", None)] = len({m["id"] for m in marks if m.get("kind") == "parking_stall"})
    return out


def read_obj(path, indexes):
    """The same model as OBJ; the file states no list of its storeys, so ``indexes`` are given."""
    with zipfile.ZipFile(path) as pack:
        text = pack.read("model.obj").decode()
    solids = defaultdict(list)
    for part in re.split(r"^o ", text, flags=re.M)[1:]:
        points = [tuple(map(float, l.split()[1:4])) for l in part.splitlines() if l.startswith("v ")]
        solids[part.splitlines()[0]].append(solid(points))
    return named_solids(solids, indexes)


def named_solids(solids, indexes):
    """Facts of the approved 3D from its named solids («DOOR|F0|room|0»)."""
    out = {("storeys", None): len(indexes)}
    flat = lambda box: (box[0][0], box[0][2], box[1][0], box[1][2])
    find = lambda pattern: sorted({flat(b) for name, boxes in solids.items() if re.fullmatch(pattern, name) for b in boxes})
    for i, index in enumerate(indexes):
        for fact, word in (("doors", "DOOR"), ("windows", "WINDOW")):
            out[(fact, i)] = sorted(span(*box) for box in find(r"%s\|F%d\|.*" % (word, index)))
        out[("stairs", i)] = len({name.split("|")[2] for name in solids if re.match(r"OBJ\|F%d\|.*(flight_a|f1_t01)" % index, name)})
        for kind, pattern in (("column", r"OBJ\|F%d\|.*\|column\d+"), ("rack", r"FURN\|F%d\|.*\|rack\d+r\d+L0"), ("lane", r"SAFETY\|F%d\|.*\|lane\d+"),
                              ("station", r"FURN\|F%d\|.*\|st\d+_\d+"), ("furniture", r"FURN\|F%d\|office\|.*")):
            out[(kind, i)] = find(pattern % index)
        painted = defaultdict(list)          # a stall is four painted lines, one node or four («Parking0», «Parking0_2»)
        for name, boxes in solids.items():
            if line := re.fullmatch(r"(OBJ\|F%d\|.*\|Parking\d+)(?:_\d+)?" % index, name):
                painted[line[1]] += map(flat, boxes)
        out[("stall", i)] = sorted(tuple(pick(v) for pick, v in zip((min, min, max, max), zip(*lines))) for lines in painted.values())
    out[("pool", None)] = find(r"SITE\|pool\|.*\|floor")
    out[("green", None)] = find(r"SITE\|green\|.*")
    out[("wall", None)] = find(r"SITE\|boundary_wall\|.*")
    out[("gates", None)] = sorted(span(*box) for box in find(r"SITE\|gate\|.*"))
    return out


# ── the designer's own files ────────────────────────────────────────────────
def read_kit_dxf(path):
    import ezdxf
    blocks = {b.name: b for b in ezdxf.readfile(path).blocks}
    code = lambda name: int(name[7:]) * (-1 if name[6] == "B" else 1)
    floors = sorted((n for n in blocks if re.fullmatch(r"FLOOR_[LB]\d+", n)), key=code)
    out = {("storeys", None): len(floors)}
    pick = lambda name, layer, kind: [e for e in blocks[name] if e.dxf.layer == layer and e.dxftype() == kind]
    words = lambda name, layer: [clean(e.dxf.text) for e in pick(name, layer, "TEXT")]
    boxes = lambda name, layer: sorted(bounds([(float(p[0]), -float(p[1])) for p in e.get_points()]) for e in pick(name, layer, "LWPOLYLINE"))
    lines = lambda name, layer: [dxf_line(e) for e in pick(name, layer, "LINE")]
    for i, name in enumerate(floors):
        title = next(t for t in words(name, "A-ANNO-TEXT") if "منسوب" in t)
        out[("storey", i)] = title.split(" - ")[0]
        out[("level", i)] = float(re.search(r"منسوب [±+]?" + NUM, title)[1])
        said, sizes = words(name, "A-AREA-IDEN"), [t for t in words(name, "A-ANNO-DIMS") if re.fullmatch(NUM + " × " + NUM, t)]
        rooms_facts(out, i, [(room, tuple(map(float, size.split(" × "))), float(re.match(NUM, area)[1]))
                             for room, area, size in zip(said[::2], said[1::2], sizes, strict=True)])
        out[("stairs", i)] = words(name, "A-STAIR").count("صعود")
        out[("doors", i)] = openings(lines(name, "A-DOOR"), [dxf_arc(e) for e in pick(name, "A-DOOR", "ARC")])
        out[("windows", i)] = panes(lines(name, "A-GLAZ"))
        out[("things", i)] = sorted(boxes(name, "A-EQPM") + boxes(name, "A-FURN") + boxes(name, "A-COLS"))
    out[("stalls in by one", None)] = sum(car_sized(box) for name in floors for box in boxes(name, "A-EQPM") + boxes(name, "A-FURN"))
    out[("site", None)] = sorted(words("SITE", "A-SITE") + words("SITE", "A-SITE-PARKING"))
    plot = boxes("SITE", "A-SITE")
    out[("plot", None)] = max(b[2:] for b in plot)
    out[("wall", None)] = boxes("SITE", "A-SITE-WALL")
    out[("gates", None)] = gate_openings(lines("SITE", "A-SITE-GATE"))
    return out


def read_kit_glb(raw):
    """One mesh for each storey and material, made of boxes of 24 vertices each."""
    doc, blobs = gltf_document(raw)
    out, solids = {}, {}
    for node in doc["nodes"]:
        if "mesh" in node:
            points = [p for part in doc["meshes"][node["mesh"]]["primitives"] for p in vertices(doc, blobs, part)]
            assert len(points) % 24 == 0, node["name"]
            solids[node["name"]] = [solid(points[k:k + 24]) for k in range(0, len(points), 24)]
    code = lambda name: int(name[1:]) * (-1 if name[0] == "B" else 1)
    floors = sorted({name.split("_")[0] for name in solids if re.match(r"[LB]\d+_", name)}, key=code)
    out[("storeys", None)] = len(floors)
    flat = lambda box: (box[0][0], box[0][2], box[1][0], box[1][2])
    for i, name in enumerate(floors):
        part = lambda word: solids.get("%s_%s" % (name, word), [])
        out[("level", i)] = max(box[1][1] for box in part("slab"))
        out[("windows", i)] = sorted(span(*flat(box)) for box in part("glass") + part("facade_glass"))
        things = [flat(box) for box in part("rack") + part("furn") + part("column")]                       # a desk is its top and its legs
        out[("things", i)] = sorted(a for a in things if not any(b != a and within(a, b) for b in things))
    return out
