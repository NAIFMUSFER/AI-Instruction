"""What the ACS Designer's report.md may say: the facts of the final building.json.

Live QA 2026-11-29 (E-6): a warehouse's report.md disagreed with the building.json
and PDF it was delivered with. It said one stair where the drawings have
«الدرج (أ)» and «الدرج (ب)», listed rooms that do not exist, gave room depths of
4.60 m (drawn 4.90) and a 1.8 m corridor (drawn 1.5). The report had been
written from an earlier iteration and the session reached its cost limit before
the grader saw the last one. This module keeps the two in step:

  facts(building)            rooms per floor with their sizes, the stair and
                             lift counts and the corridor widths, read from
                             building.json alone.
  facts_markdown(building)   the same as the Arabic section report.md carries,
                             generated from the final building.json.
  mismatches(report, building)  each statement of report.md that contradicts
                             building.json: a room it names that does not exist,
                             a stair or lift count, a room's size or area, a
                             corridor width or a room depth that is not drawn.
                             Conservative: a statement it cannot tie to the
                             building (a code minimum, a rack aisle, a group of
                             rooms) is not judged.
  check(outputs_dir)         the designer's check (one entry of checks.json):
                             the mismatches, and report.md or a drawing older
                             than building.json.

ACS runs mismatches() itself when it imports a design and says what it found at
the top of the report and in the workspace. Standard library only.
"""
from __future__ import annotations

import json
import os
import re
import sys
import unicodedata

STAIR_ROLES = frozenset({"stairs", "stair", "staircase", "stairwell", "fire_stair", "escape_stair"})
LIFT_ROLES = frozenset({"elevator", "lift", "service_elevator", "freight_elevator", "service_lift"})
CORRIDOR_ROLES = frozenset({"corridor", "hallway", "passage"})
SIZE_TOLERANCE_M = 0.06
AREA_TOLERANCE = (0.5, 0.03)            # m², share of the area: the larger applies
MAX_MISMATCHES = 30


# ── building.json ────────────────────────────────────────────────────────────
def _number(value):
    return value if type(value) in (int, float) and value == value and abs(value) != float("inf") else None


def _rooms(floor):
    rooms = floor.get("rooms") if isinstance(floor, dict) else None
    return [r for r in rooms if isinstance(r, dict)] if isinstance(rooms, list) else []


def _size(room):
    rect = room.get("rect")
    if isinstance(rect, list) and len(rect) == 4 and all(_number(v) is not None for v in rect):
        return float(rect[2]), float(rect[3])
    return None


def _role(room):
    return str(room.get("role") or "").strip().lower()


# Owner decision 2026-12-01: a room's size is its clear size between the inside
# faces of its walls (acs_room_dimensions, which the sheets use). This copy keeps
# the module standard-library only for the designer's sandbox, with the sheets'
# rules (acs_geometry_contract.wall_edges, acs_plan_drafting._envelope_pieces):
# each wall centred on its room edge at wall_t; an open plan's outline is walled;
# an edge is walled when walls stand over at least half of it. A parity test
# holds it to acs_room_dimensions.clear_sizes.
EDGES = ("N", "S", "E", "W")
INDUSTRIAL = ("warehouse", "industrial", "factory", "logistics")
ADMIN_ROLES = ("office", "admin", "it", "staff", "maintenance", "meeting")
TOL = 0.0025
OPEN_AIR_WORDS = frozenset({
    "porch", "terrace", "balcony", "veranda", "verandah", "patio", "deck", "courtyard", "garden",
    "yard", "lawn", "pool", "parking", "carport", "driveway", "ramp", "canopy", "shade", "pergola",
    "roof", "void", "atrium", "mezzanine", "apron", "outdoor", "outside", "external", "exterior",
    "walkway", "path", "plaza", "setback", "playground", "court"})
OPEN_AIR_EXACT = frozenset({"open_air", "truck_court", "loading_yard", "site", "street", "sidewalk"})
INDOOR_COURTS = frozenset({"food_court", "court_room", "courtroom", "basketball_court", "sports_court"})


def _open_air(room):
    role = str(room.get("role") or "").strip().lower().replace("-", "_").replace(" ", "_")
    if role in INDOOR_COURTS:
        return False
    return role in OPEN_AIR_EXACT or bool(set(w for w in role.split("_") if w) & OPEN_AIR_WORDS)


def _outside(edge, fixed, rect):
    """The span of ``rect`` along a room edge when it covers that edge's outside."""
    ox, oz, ow, od = rect
    lo, hi, o0, o1 = (oz, oz + od, ox, ox + ow) if edge in ("N", "S") else (ox, ox + ow, oz, oz + od)
    if edge in ("S", "E"):
        covers = lo <= fixed + TOL and hi > fixed + TOL
    else:
        covers = lo < fixed - TOL and hi >= fixed - TOL
    return (o0, o1) if covers else None


def _subtract(u0, u1, blocks):
    out, cursor = [], u0
    for b0, b1 in sorted(blocks):
        if b1 <= cursor + TOL:
            continue
        if b0 > cursor + TOL:
            out.append((cursor, min(b0, u1)))
        cursor = max(cursor, b1)
        if cursor >= u1 - TOL:
            break
    if cursor < u1 - TOL:
        out.append((cursor, u1))
    return [(a, b) for a, b in out if b - a > TOL]


def _wall_edges(room, industrial):
    value = room.get("walls")
    if isinstance(value, list):
        return tuple(e for e in value if e in EDGES)
    if value in ("none", "line") or (not value and industrial and room.get("role") and room["role"] not in ADMIN_ROLES):
        return ()
    return EDGES


def _line(edge, rect):
    x, z, w, d = rect
    return {"N": ("x", z, x, x + w), "S": ("x", z + d, x, x + w),
            "W": ("z", x, z, z + d), "E": ("z", x + w, z, z + d)}[edge]


def clear_sizes(building, rooms):
    """{id(room): (clear w, clear d)} for the rooms of one floor."""
    wall_t = _number(building.get("wall_t"))
    t = float(wall_t) if wall_t and wall_t > 0 else 0.15
    meta = building.get("meta") if isinstance(building.get("meta"), dict) else {}
    industrial = str(meta.get("type", "residential")).lower() in INDUSTRIAL
    walls = {}
    sized = [r for r in rooms if _size(r)]
    for room in sized:
        for edge in _wall_edges(room, industrial):
            axis, fixed, u0, u1 = _line(edge, room["rect"])
            walls.setdefault((axis, round(fixed, 3)), []).append((u0, u1))
    inside = [r for r in sized if not _open_air(r)]
    for room in inside:                   # the outline of an open plan is a wall
        if isinstance(room.get("walls"), list):
            continue
        for edge in EDGES:
            axis, fixed, u0, u1 = _line(edge, room["rect"])
            blocks = [span for other in inside if other is not room
                      for span in [_outside(edge, fixed, other["rect"])]
                      if span is not None and span[1] > u0 + TOL and span[0] < u1 - TOL]
            walls.setdefault((axis, round(fixed, 3)), []).extend(_subtract(u0, u1, blocks))
    out = {}
    for room in sized:
        reduce = {}
        for edge in EDGES:
            axis, fixed, u0, u1 = _line(edge, room["rect"])
            covered, cursor = 0.0, u0
            for a, b in sorted(walls.get((axis, round(fixed, 3)), ())):
                a = max(a, cursor)
                if min(b, u1) > a:
                    covered += min(b, u1) - a
                    cursor = min(b, u1)
            reduce[edge] = t / 2 if u1 > u0 and covered / (u1 - u0) >= 0.5 else 0.0
        w, d = _size(room)
        out[id(room)] = (max(0.0, w - reduce["W"] - reduce["E"]), max(0.0, d - reduce["N"] - reduce["S"]))
    return out


def levels(building):
    """[(level name, template, rooms)] for every occupied level, lowest first."""
    floors = building.get("floors") if isinstance(building.get("floors"), dict) else {}
    listed = [l for l in building.get("levels") or [] if isinstance(l, dict) and l.get("kind") != "roof"]
    if not listed:
        listed = [{"id": key, "name": key, "template": key} for key in floors]
    out = []
    for level in sorted(listed, key=lambda l: _number(l.get("index")) if _number(l.get("index")) is not None else 0):
        template = level.get("template") if level.get("template") in floors else level.get("id")
        if template in floors:
            out.append((str(level.get("name") or level.get("id") or template), template, _rooms(floors[template])))
    return out


def _core_count(building, roles):
    seen = set()
    floors = building.get("floors") if isinstance(building.get("floors"), dict) else {}
    for floor in floors.values():
        for room in _rooms(floor):
            if _role(room) in roles:
                size = room.get("rect")
                key = room.get("core_id") if isinstance(room.get("core_id"), str) and room["core_id"] else \
                    tuple(round(float(v), 2) for v in size) if _size(room) else id(room)
                seen.add(key)
    return len(seen)


def facts(building):
    """{"levels": [{"name", "template", "rooms": [{"name", "role", "w", "d", "area",
    "axis_w", "axis_d", "axis_area"}]}], "stairs", "lifts", "corridor_widths",
    "dimensions", "aisles"} from building.json. w × d and area are clear, between
    the wall faces; axis_* the room's rectangle on the wall centrelines."""
    if not isinstance(building, dict):
        building = {}
    out_levels, corridors, dimensions, aisles = [], set(), set(), set()
    axis_corridors = set()
    for name, template, rooms in levels(building):
        listed = []
        clear = clear_sizes(building, rooms)
        for room in rooms:
            size = _size(room)
            aw, ad = size if size else (None, None)
            w, d = clear[id(room)] if size else (None, None)
            listed.append({"name": str(room.get("name") or room.get("id") or ""), "role": _role(room),
                           "w": round(w, 3) if size else None, "d": round(d, 3) if size else None,
                           "area": round(w * d, 2) if size else None,
                           "axis_w": aw, "axis_d": ad, "axis_area": round(aw * ad, 2) if size else None})
            if size:
                dimensions.update((round(w, 2), round(d, 2), round(aw, 2), round(ad, 2)))
                if _role(room) in CORRIDOR_ROLES:
                    corridors.add(round(min(w, d), 2))
                    axis_corridors.add(round(min(aw, ad), 2))
            for rack in room.get("racks") or []:
                if isinstance(rack, dict) and _number(rack.get("aisle")):
                    aisles.add(round(float(rack["aisle"]), 2))
            for lane in room.get("lanes") or []:
                if isinstance(lane, dict) and _number(lane.get("w")) and _number(lane.get("d")):
                    aisles.add(round(min(float(lane["w"]), float(lane["d"])), 2))
        out_levels.append({"name": name, "template": template, "rooms": listed})
    return {"levels": out_levels, "stairs": _core_count(building, STAIR_ROLES),
            "lifts": _core_count(building, LIFT_ROLES), "corridor_widths": sorted(corridors),
            "corridor_axis_widths": sorted(axis_corridors),
            "dimensions": sorted(dimensions), "aisles": sorted(aisles)}


def _m(value):
    return "%.2f" % value


def facts_markdown(building):
    """The facts section of report.md, in Arabic, from the final building.json."""
    found = facts(building)
    lines = ["## حقائق التصميم (من ملف المبنى النهائي building.json)", "",
             "عدد الأدوار: %d · عدد الأدراج: %d · عدد المصاعد: %d"
             % (len(found["levels"]), found["stairs"], found["lifts"])]
    if found["corridor_widths"]:
        lines.append("عرض الممرات الصافي: " + "، ".join(_m(w) + " م" for w in found["corridor_widths"]))
    lines.append("الأبعاد والمساحات صافية بين الأوجه الداخلية للجدران.")
    drawn = {}
    for level in found["levels"]:
        lines += ["", "### " + level["name"], ""]
        if level["template"] in drawn:
            lines.append("مثل %s." % drawn[level["template"]])
            continue
        drawn[level["template"]] = level["name"]
        lines += ["| الفراغ | الأبعاد الصافية (م) | المساحة الصافية (م²) |", "|---|---|---|"]
        total = 0.0
        for room in level["rooms"]:
            name = room["name"].replace("|", "/")
            if room["area"] is None:
                lines.append("| %s | - | - |" % name)
                continue
            total += room["area"]
            lines.append("| %s | %s × %s | %s |" % (name, _m(room["w"]), _m(room["d"]), _m(room["area"])))
        lines.append("| المجموع | | %s |" % _m(total))
    return "\n".join(lines) + "\n"


# ── reading the report ───────────────────────────────────────────────────────
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٬", "01234567890123456789.,")
_MARKS = re.compile("[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u0640]")   # vowel marks, tatweel
_AR = "\u0621-\u064a\u0671-\u06d3"          # Arabic letters, not Arabic punctuation
_NUM = r"(\d+(?:\.\d+)?)"
_METRES = r"\s*(?:م|متر|متر\s*ا|m)(?![%s\d²])" % _AR


def plain(text):
    """Text compared as written: digits, letter variants and vowel marks unified."""
    text = unicodedata.normalize("NFKC", str(text)).translate(_DIGITS)
    text = _MARKS.sub("", text)
    text = re.sub("[أإآٱ]", "ا", text).replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    return text.lower()


def _name(text):
    return " ".join(re.sub(r"[^\w\s]|_", " ", plain(text)).split())


GENERIC = frozenset({"غرفه", "غرف", "منطقه", "مناطق", "فراغ", "فراغات", "ركن", "قسم", "مساحه", "مساحات",
                     "و", "في", "من", "مع", "الي", "رقم", "عدد", "room", "area", "space", "zone"})
# A row naming one of these words is about the plot, a floor or a total, not a room.
NOT_ROOMS = frozenset({"ارض", "قطعه", "موقع", "ارتداد", "ارتدادات", "تغطيه", "بناء", "مبني", "مبنيه", "اجمالي",
                       "اجماليه", "صافي", "صافيه", "كلي", "كليه", "مسطح", "مسطحات", "دور", "ادوار", "طابق",
                       "طوابق", "مجموع", "جمله", "total", "subtotal", "sum", "floor", "level", "site", "plot"})
_PREFIXES = ("وال", "بال", "فال", "كال", "لل", "ال")
_SUFFIXES = ("ات", "يه", "ين", "ون", "ه", "ي")


def _bare(token):
    for prefix in _PREFIXES:
        if token.startswith(prefix) and len(token) - len(prefix) >= 2:
            return token[len(prefix):]
    return token


def _stem(token):
    token = _bare(token)
    for suffix in _SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= 3:
            return token[:-len(suffix)]
    return token


def tokens(text):
    out = set()
    for token in _name(text).split():
        stem = _stem(token)
        if token in GENERIC or stem in GENERIC or token.isdigit() or len(stem) < 2:
            continue
        out.add(stem)
    return out


def _base(text):
    """A room name without its own numbering: «الدرج (أ)» -> «الدرج»."""
    words = _name(text).split()
    while words and (words[-1].isdigit() or len(words[-1]) == 1):
        words.pop()
    return " ".join(words)


def _cells(row):
    return [c.strip() for c in row.strip().strip("|").split("|")]


def _tables(text):
    block = []
    for line in text.splitlines() + [""]:
        if line.strip().startswith("|"):
            block.append(line.strip())
            continue
        if len(block) >= 2:
            yield block
        block = []


def _find(header, words):
    for i, cell in enumerate(header):
        cell = _name(cell)
        if any(w in cell for w in words):
            return i
    return None


_PAIR = re.compile(_NUM + r"\s*(?:م|m)?\s*[×xX\*]\s*" + _NUM)


def _first_number(cell):
    found = re.search(r"(?<![\d.])" + _NUM + r"(?![\d.])", plain(cell))
    return float(found.group(1)) if found else None


def _room_rows(report):
    """(name, {"dims": (a, b) | None, "area": a | None}) of every row of a room table."""
    for block in _tables(report):
        header = _cells(block[0])
        rows = block[2:] if re.fullmatch(r"[\s|:\-]+", block[1]) else block[1:]
        name_col = _find(header, ("فراغ", "غرفه", "غرف", "اسم", "بيان", "room", "space", "الاستخدام"))
        area_col = _find(header, ("مساح", "area", "م2", "m2"))
        dims_col = _find(header, ("ابعاد", "مقاس", "dimension", "size"))
        width_col = _find(header, ("عرض", "width"))
        depth_col = _find(header, ("عمق", "طول", "depth", "length"))
        if name_col is None or (area_col, dims_col, width_col, depth_col) == (None, None, None, None):
            continue
        for row in rows:
            cells = _cells(row)
            if len(cells) <= name_col or not _name(cells[name_col]):
                continue
            values = {"area": None, "dims": None}
            if area_col is not None and area_col < len(cells) and area_col != name_col:
                values["area"] = _first_number(cells[area_col])
            pair = None
            for i in ([dims_col] if dims_col is not None else []) + list(range(len(cells))):
                if i is not None and i < len(cells) and i != name_col:
                    found = _PAIR.search(plain(cells[i]))
                    if found:
                        pair = (float(found.group(1)), float(found.group(2)))
                        break
            if pair is None and width_col is not None and depth_col is not None \
                    and max(width_col, depth_col) < len(cells):
                w, d = _first_number(cells[width_col]), _first_number(cells[depth_col])
                pair = (w, d) if w and d else None
            values["dims"] = pair
            yield cells[name_col], values


_REQUIREMENT = ("ادني", "الحد", "لا يقل", "لا تقل", "يجب", "يلزم", "مطلوب", "يشترط", "اشتراط", "الكود",
                "على الاقل", "علي الاقل", "كحد", "متطلب", "minimum", "at least")


_CLAUSE = re.compile(r"[\n؛;،,]|\.(?=\s|$)")


def _clause(text, start, end):
    """The clause holding text[start:end]: a statement is judged in its own clause."""
    begin = max([m.end() for m in _CLAUSE.finditer(text, 0, start)] or [0])
    after = _CLAUSE.search(text, end)
    return text[begin:after.start() if after else len(text)]


def _requirement(text, start, end):
    return any(w in _clause(text, start, end) for w in _REQUIREMENT)


_WORD_NUMBERS = {"واحد": 1, "وحيد": 1, "اثنان": 2, "اثنين": 2, "ثلاث": 3, "ثلاثه": 3, "اربع": 4, "اربعه": 4,
                 "خمس": 5, "خمسه": 5}


def _counts(text, singular, dual, plural, zero=None):
    """Counts the report states for one kind of core: [(count, start, end)]."""
    one, two, many = "|".join(singular), "|".join(dual), "|".join(plural)
    patterns = (
        (r"(?<![%s])(?:ال)?(?:%s)\s+(?:ال)?(واحد|وحيد)(?![%s])" % (_AR, one, _AR), None),
        (r"(?<![%s])(?:ال)?(?:%s)(?![%s])" % (_AR, two, _AR), 2),
        (r"(?<![\d.])(\d{1,2})\s*(?:%s|%s)(?![%s])" % (one, many, _AR), None),
        (r"(?:ال)?(?:%s)\s*[:=]?\s*(\d{1,2})(?![\d.])" % many, None),
        (r"(?<![%s])(ثلاث|ثلاثه|اربع|اربعه|خمس|خمسه)\s+(?:ال)?(?:%s)(?![%s])" % (_AR, many, _AR), None),
    ) + (((zero, 0),) if zero else ())
    found = []
    for pattern, fixed in patterns:
        for match in re.finditer(pattern, text):
            if _requirement(text, match.start(), match.end()):
                continue
            value = fixed if fixed is not None else match.group(1)
            value = _WORD_NUMBERS.get(value, value) if isinstance(value, str) and not value.isdigit() else int(value)
            found.append((value, match.start(), match.end()))
    return found


# Word stems that tie a depth to rooms, and those that tie it to something else.
_ROOM_WORDS = frozenset({"غرف", "مكتب", "مكاتب", "فراغ"})
_NOT_A_ROOM = frozenset({"رف", "رفوف", "ارتداد", "ارتدادات", "مسبح", "حوض", "اساس", "اساسات", "قاعد", "ترب",
                         "حفر", "رصيف", "ارصف", "سقف", "بلاط", "جدار", "جدر", "باب", "ابواب", "نافذ", "نوافذ",
                         "شباك", "خزان", "درج", "شوك", "رافع", "تحميل", "مشا"})


def _stems(text):
    return {_stem(t) for t in _name(text).split()}


def _near(values, stated):
    return min(values, key=lambda v: abs(v - stated)) if values else None


def mismatches(report, building):
    """Each statement of ``report`` (report.md text) that building.json does not
    bear out: [{"kind", "stated", "actual", "room"}], at most MAX_MISMATCHES."""
    if not isinstance(report, str) or not isinstance(building, dict):
        return []
    found = facts(building)
    rooms = [r for level in found["levels"] for r in level["rooms"]]
    known = [r["name"] for r in rooms] + [l["name"] for l in found["levels"]]
    site = building.get("site") if isinstance(building.get("site"), dict) else {}
    for feature in site.get("features") or []:
        if isinstance(feature, dict):
            known += [str(feature.get(k)) for k in ("name", "kind", "type") if feature.get(k)]
    known_tokens = [(_name(n), tokens(n)) for n in known]
    out, flagged = [], set()

    def add(item):
        key = (item["kind"], str(item.get("room")), str(item.get("stated")))
        if key not in flagged and len(out) < MAX_MISMATCHES:
            flagged.add(key)
            out.append(item)

    for name, values in _room_rows(report):
        norm, mine = _name(name), tokens(name)
        if not mine or {_bare(t) for t in norm.split()} & NOT_ROOMS:
            continue
        if not any(norm == n or (len(norm) > 2 and norm in n) or (len(n) > 2 and n in norm) or (mine & t)
                   for n, t in known_tokens):
            add({"kind": "unknown_room", "stated": name.strip(), "actual": None, "room": name.strip()})
            continue
        same = [r for r in rooms if r["area"] is not None and _base(r["name"]) == _base(name)]
        if not same:
            continue
        pair = values["dims"]
        # A size is clear, or a centreline one where the report says so: either is the building's.
        if pair and not any(abs(pair[0] - a) <= SIZE_TOLERANCE_M and abs(pair[1] - b) <= SIZE_TOLERANCE_M
                            for r in same for a, b in ((r["w"], r["d"]), (r["d"], r["w"]),
                                                       (r["axis_w"], r["axis_d"]), (r["axis_d"], r["axis_w"]))):
            near = min(same, key=lambda r: min(abs(pair[0] - r["w"]) + abs(pair[1] - r["d"]),
                                               abs(pair[0] - r["d"]) + abs(pair[1] - r["w"])))
            add({"kind": "room_size", "stated": "%s × %s" % (_m(pair[0]), _m(pair[1])),
                 "actual": "%s × %s" % (_m(near["w"]), _m(near["d"])), "room": near["name"]})
            continue
        area = values["area"]
        if area and not any(abs(area - a) <= max(AREA_TOLERANCE[0], AREA_TOLERANCE[1] * a)
                            for r in same for a in (r["area"], r["axis_area"])):
            near = min(same, key=lambda r: abs(area - r["area"]))
            add({"kind": "room_area", "stated": _m(area), "actual": _m(near["area"]), "room": near["name"]})

    text = plain(report).replace("|", " ")
    for kind, actual, words in (
            ("stair_count", found["stairs"], (("درج", "سلم"), ("درجان", "درجين", "سلمان", "سلمين"),
                                              ("ادراج", "سلالم"), None)),
            ("lift_count", found["lifts"], (("مصعد",), ("مصعدان", "مصعدين"), ("مصاعد",),
                                            r"(?:لا يوجد|بدون|دون|بلا)\s+(?:ال)?مصعد(?![%s])" % _AR))):
        for value, start, end in _counts(text, *words):
            if value != actual:
                add({"kind": kind, "stated": value, "actual": actual, "room": None})
                break
    if found["corridor_widths"]:
        allowed = found["corridor_widths"] + found["corridor_axis_widths"] + found["aisles"]
        for pattern in (r"(?:ال)?(?:ممرات|ممر)((?:\s+[^\s\d]+){0,3}?)\s+(?:بعرض|عرضه|عرضها|عرض)\s*[:=]?\s*" + _NUM
                        + _METRES,
                        r"عرض\s+(?:ال)?(?:ممرات|ممر)((?:\s+[^\s\d]+){0,3}?)\s*[:=]?\s*" + _NUM + _METRES):
            for match in re.finditer(pattern, text):
                if _requirement(text, match.start(), match.end()) or _stems(match.group(1)) & _NOT_A_ROOM:
                    continue
                stated = float(match.group(2))
                if all(abs(stated - w) > SIZE_TOLERANCE_M for w in allowed):
                    add({"kind": "corridor_width", "stated": _m(stated),
                         "actual": "، ".join(_m(w) for w in found["corridor_widths"]), "room": None})
    names = set().union(*(tokens(r["name"]) for r in rooms)) if rooms else set()
    for match in re.finditer(r"(?:بعمق|عمقها|عمقه|عمق)\s*[:=]?\s*" + _NUM + _METRES, text):
        clause = _clause(text, match.start(), match.end())
        before = clause[:max(0, clause.find(match.group(0)))]
        if _requirement(text, match.start(), match.end()) or _stems(before) & _NOT_A_ROOM:
            continue
        if not (_stems(before) & _ROOM_WORDS or tokens(before) & names):
            continue
        stated = float(match.group(1))
        if found["dimensions"] and all(abs(stated - v) > SIZE_TOLERANCE_M for v in found["dimensions"]):
            add({"kind": "depth", "stated": _m(stated), "actual": _m(_near(found["dimensions"], stated)),
                 "room": None})
    return out


def describe(item):
    """One mismatch as the owner reads it, in Arabic."""
    kind, stated, actual, room = item["kind"], item.get("stated"), item.get("actual"), item.get("room")
    if kind == "unknown_room":
        return "يذكر التقرير «%s»، ولا يوجد فراغ بهذا الاسم في التصميم المحفوظ." % room
    if kind == "stair_count":
        return "عدد الأدراج في التقرير %s، وفي التصميم المحفوظ %s." % (stated, actual)
    if kind == "lift_count":
        return "عدد المصاعد في التقرير %s، وفي التصميم المحفوظ %s." % (stated, actual)
    if kind == "room_size":
        return "أبعاد «%s» في التقرير %s م، وفي التصميم المحفوظ %s م." % (room, stated, actual)
    if kind == "room_area":
        return "مساحة «%s» في التقرير %s م²، وفي التصميم المحفوظ %s م²." % (room, stated, actual)
    if kind == "corridor_width":
        return "عرض الممر في التقرير %s م، وعرض الممرات في التصميم المحفوظ %s م." % (stated, actual)
    if kind == "depth":
        return "يذكر التقرير عمقًا قدره %s م لا يوجد في التصميم المحفوظ (أقرب بُعد مرسوم %s م)." % (stated, actual)
    return "في التقرير ما لا يطابق التصميم المحفوظ."


# ── the designer's check (one entry of checks.json) ──────────────────────────
DELIVERABLES = ("report.md", "plans.pdf", "plans.dxf", "model.glb")


def check(outputs="/mnt/session/outputs"):
    """{"module", "function", "blocking", "advisory"}: report.md against the
    final building.json, and every deliverable drawn after its last change."""
    blocking = []
    building_path = os.path.join(outputs, "building.json")
    try:
        with open(building_path, encoding="utf-8") as handle:
            building = json.load(handle)
    except (OSError, ValueError) as exc:
        return {"module": "acs_report_facts", "function": "check", "advisory": [],
                "blocking": ["building.json cannot be read (%s)" % type(exc).__name__]}
    try:
        with open(os.path.join(outputs, "report.md"), encoding="utf-8") as handle:
            report = handle.read()
    except OSError:
        report = None
        blocking.append("report.md is missing")
    if report is not None:
        blocking += [describe(m) for m in mismatches(report, building)]
        if "حقائق التصميم" not in report:
            blocking.append("report.md lacks the facts section: paste the output of "
                            "`python3 acs_report_facts.py --markdown building.json` unchanged")
    changed = os.path.getmtime(building_path)
    renders = os.path.join(outputs, "renders")
    later = [n for n in DELIVERABLES if os.path.exists(os.path.join(outputs, n))]
    later += ["renders/" + n for n in sorted(os.listdir(renders)) if n.lower().endswith(".png")] \
        if os.path.isdir(renders) else []
    for name in later:
        if os.path.getmtime(os.path.join(outputs, name)) < changed:
            blocking.append("%s is older than the last change of building.json: draw or write it again from "
                            "the final building.json" % name)
    return {"module": "acs_report_facts", "function": "check", "blocking": blocking, "advisory": []}


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["--markdown"]:
        with open(args[1] if len(args) > 1 else "/mnt/session/outputs/building.json", encoding="utf-8") as f:
            sys.stdout.write(facts_markdown(json.load(f)))
        sys.exit(0)
    result = check(args[0] if args else "/mnt/session/outputs")
    print(json.dumps(result, ensure_ascii=False, indent=1))
    sys.exit(1 if result["blocking"] else 0)
