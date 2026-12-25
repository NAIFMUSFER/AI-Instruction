"""What each output of a plan holds, in lines a person can read (not a test file).

A hash says that a sheet or a model changed; these lines say what. For each output: how many
of each thing it holds, the space they take and their mean place, so a mirrored row of
furniture, a missing fence or a storey at the wrong height is one changed line. Used by
test_shape_byte_identity.py, which keeps one text file per building beside its hashes.
"""
from collections import defaultdict
import difflib
import io
import json
import math
import re
import unicodedata


def _n(value):
    """Two decimals; half a centimetre goes up, whatever the last bit says (Python 3.11 and 3.12 differ in it)."""
    return "%.2f" % (round(float(value) + 1e-7, 2) + 0.0)


def _place(points):
    """«x 0.00..18.20 y …, mean 9.10 …» of points of the same length."""
    axes = list(zip(*points))
    box = " ".join("%s %s..%s" % (name, _n(min(axis)), _n(max(axis))) for name, axis in zip("xyz", axes))
    return box + " | mean " + " ".join(_n(math.fsum(axis) / len(axis)) for axis in axes)


def _groups(rows):
    """One line per name: how many points and where. ``rows``: (name, point)."""
    held = defaultdict(list)
    for name, point in rows:
        held[name].append(point)
    return ["%s × %d | %s" % (name, len(points), _place(points)) for name, points in sorted(held.items())]


def review(report):
    lines = ["can approve: %s" % report.get("can_approve")]
    for kind in ("issues", "advisories"):
        seen = defaultdict(int)
        for note in report.get(kind) or []:
            seen[str(note.get("code"))] += 1
        lines += ["%s %s × %d" % (kind, code, count) for code, count in sorted(seen.items())]
    return lines


def svg(text):
    lines = []
    for i, sheet in enumerate(re.split(r'(?=<[a-z]+[^>]*class="acs-sheet")', text)[1:]):
        shapes = defaultdict(int)
        for tag in re.findall(r"<(line|path|polygon|polyline|rect|circle|text)\b", sheet):
            shapes[tag] += 1
        lines.append("sheet %d: %s" % (i + 1, " · ".join("%s %d" % item for item in sorted(shapes.items()))))
        lines += ["sheet %d says: %s" % (i + 1, words) for words in dict.fromkeys(
            re.findall(r"<text[^>]*>([^<]*(?:م²|مخطط)[^<]*)", sheet))]
    return lines


def dxf(text):
    """The drawing space, then each block it places (one floor of the kit is one block)."""
    import ezdxf
    doc = ezdxf.read(io.StringIO(text))
    placed = dict.fromkeys(e.dxf.name for e in doc.modelspace() if e.dxftype() == "INSERT")
    rows = []
    for name, entities in [("", doc.modelspace())] + [(name + " ", doc.blocks[name]) for name in placed]:
        for entity in entities:
            d = entity.dxf
            if entity.dxftype() == "LWPOLYLINE":
                points = [p[:2] for p in entity.get_points()]
            else:
                points = [tuple(d.get(key))[:2] for key in ("start", "end", "center", "insert") if d.hasattr(key)]
            rows += [("%s%s %s" % (name, d.layer, entity.dxftype()), point) for point in points]
    return _groups(rows)


def pdf(data):
    return ["page %s" % box.decode() for box in re.findall(rb"/MediaBox \[([^\]]*)\]", data)]


def ifc(text):
    """Every placed thing by its type: its place in the building (moves only, no turns) and,
    since a column's place is stated in its shape, the points its shape is drawn from."""
    rows = dict(re.findall(r"(?m)^#(\d+)=(\w+\(.*\));", text))

    def refs(line):
        return re.findall(r"#(\d+)", line)

    def at(number):
        line = rows.get(number, "")
        if not line.startswith("IFCLOCALPLACEMENT"):
            return (0.0, 0.0, 0.0)
        parent, axes = re.match(r"IFCLOCALPLACEMENT\((#\d+|\$),#(\d+)", line).groups()
        here = [float(v) for v in re.search(r"\(\(([^)]*)\)", rows[refs(rows[axes])[0]]).group(1).split(",")]
        base = at(parent[1:]) if parent != "$" else (0.0, 0.0, 0.0)
        return tuple(a + b for a, b in zip(base, here + [0.0] * (3 - len(here))))

    def shape(number, seen):
        for r in refs(rows.get(number, "")):
            if r not in seen:
                seen.add(r)
                point = re.match(r"IFCCARTESIANPOINT\(\(([^)]*)\)", rows.get(r, ""))
                place = tuple(map(float, point.group(1).split(","))) if point else ()
                if any(place):
                    yield (place + (0.0,))[:3]
                yield from shape(r, seen)

    placed = []
    for line in rows.values():
        kind = line.split("(", 1)[0]
        place = [r for r in refs(line) if rows.get(r, "").startswith("IFCLOCALPLACEMENT")]
        if place and kind != "IFCLOCALPLACEMENT":
            placed.append((kind, at(place[0])))
            for r in refs(line):
                if rows.get(r, "").startswith("IFCPRODUCTDEFINITIONSHAPE"):
                    placed += [(kind + " shape", point) for point in shape(r, set())]
    return _groups(placed)


def gltf(data):
    """The meshes by the first two parts of their node's name: their middles, and how many corners in all."""
    if data[:4] == b"glTF":
        length = int.from_bytes(data[12:16], "little")
        data = data[20:20 + length]
    document = json.loads(data)
    middles, corners = [], defaultdict(int)
    for node in document["nodes"]:
        if "mesh" not in node:
            continue
        name = " ".join(str(node.get("name") or "?").split("|")[:2])
        moved = node.get("translation") or (0.0, 0.0, 0.0)
        for primitive in document["meshes"][node["mesh"]]["primitives"]:
            box = document["accessors"][primitive["attributes"]["POSITION"]]
            middles.append((name, tuple((a + b) / 2 + d for a, b, d in zip(box["min"], box["max"], moved))))
            corners[name] += box["count"]
    return _groups(middles) + ["corners: " + " · ".join("%s %d" % item for item in sorted(corners.items()))]


def _readable(title):
    """A sheet's title as it is read: the kit writes Arabic letter shapes in drawing order."""
    if any("\ufb50" <= letter <= "\ufeff" for letter in title):
        title = unicodedata.normalize("NFKC", title[::-1])
    return title.replace("\n", " ")


def door_leaf(line):
    """«door leaf at 120.10 88.00 | opens up | shuts left» of the quarter circle a leaf's end
    draws on its sheet, from open to shut; None for any other line."""
    if len(line) < 8:
        return None
    opened, middle, shut = (tuple(line[i][:2]) for i in (0, len(line) // 2, -1))
    half = [(b - a) / 2 for a, b in zip(opened, shut)]
    radius = math.sqrt(2) * math.hypot(*half)
    for turn in (1, -1):
        hinge = (opened[0] + half[0] - turn * half[1], opened[1] + half[1] + turn * half[0])
        if radius and all(abs(math.dist(hinge, point[:2]) - radius) < 0.01 * radius for point in line):
            def side(end):
                x, y = end[0] - hinge[0], end[1] - hinge[1]
                return ("right" if x > 0 else "left") if abs(x) > abs(y) else ("up" if y > 0 else "down")
            return "door leaf at %s %s | opens %s | shuts %s" % (_n(hinge[0]), _n(hinge[1]), side(opened), side(shut))
    return None


def figure(rows):
    """One drawn sheet of the kit, from test_shape_byte_identity.figure_print's rows. Each door's
    leaf has its own line: one hung on the wrong side moves a sheet's mean by a hair."""
    texts = [row for row in rows if row[0] == "T"]
    title = max(texts, key=lambda row: (row[3], row[1]))[1] if texts else ""
    points = [("texts", tuple(row[2][:2])) for row in texts]
    for name, key, held in (("lines", "L", 1), ("shapes", "P", 2)):
        points += [(name, tuple(p[:2])) for row in rows if row[0] == key
                   for p in row[held] if all(map(math.isfinite, p[:2]))]
    leaves = sorted(filter(None, (door_leaf(row[1]) for row in rows if row[0] == "L")))
    return ["sheet «%s»" % _readable(title)] + ["  " + line for line in _groups(points) + leaves]


def heading(lines, number):
    """Where line ``number`` of a building's text stands: its output, and its sheet when it has one."""
    above = lines[:number + 1]
    output = next((line[3:] for line in reversed(above) if line.startswith("== ")), "")
    sheet = next((line for line in reversed(above) if not line.startswith("  ")), "") if lines[number].startswith("  ") else ""
    return " · ".join(filter(None, (output, sheet)))


def differences(name, want, now):
    """The lines of two texts of one building that are not the same, each group under its heading."""
    want, now, out, under = want.splitlines(), now.splitlines(), [], None
    for change, a, b, c, d in difflib.SequenceMatcher(None, want, now, autojunk=False).get_opcodes():
        if change == "equal":
            continue
        here = heading(now, c) if d > c else heading(want, a)
        if here != under:
            out.append("@@ " + here)
            under = here
        out += ["-" + line for line in want[a:b]] + ["+" + line for line in now[c:d]]
    return ["--- %s (- recorded, + now)" % name] + out if out else []


def view(title, eye, target):
    """An outside view: where the eye stands and what it looks at."""
    return "view «%s» | from %s | to %s" % (title, " ".join(map(_n, eye)), " ".join(map(_n, target)))
