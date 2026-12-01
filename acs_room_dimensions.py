"""Room sizes: clear internal dimensions by default (owner decision 2026-12-01).

The owner, 2026-12-01: «Please use clear internal dimensions by default
throughout ACS. If I specify a kitchen as 5.75 × 5.50 m, I expect those exact
dimensions between the finished inside faces of the walls. Use wall centrelines
only when explicitly requested, and label them clearly. If the requested clear
size cannot fit within the building footprint, show me the proposed size and
ask for approval before reducing it.»

Before this, a written size meant different things in different flows: his
villa (9a8c6ede, approved V1) took «مطبخ 5.75 × 5.50» as wall centrelines
(clear 5.55 × 5.30), other flows added 0.20 m, and the sheets wrote the
centreline size (engineering review 2026-11-30, systemic issue 5). One
convention, here, for every flow:

* A size the owner states is CLEAR, between the finished inside faces of the
  walls, unless he says it is measured on the wall centrelines («محوري», «من محور
  الجدار», «من منتصف الجدار», centreline, axis): :func:`basis_of`,
  :func:`size_basis`.
* The canonical model keeps each room as its wall-centreline rectangle
  (``rect``) and builds every wall centred on its edges at the model's
  thickness (``wall_t``; the drawings, the IFC and the 3D all build it).
  :func:`clear_room_size` measures the clear size between the faces ACS draws:
  half a wall off every walled edge (an edge is walled as the sheets decide it,
  acs_plan_drafting), an open edge is not reduced. Finishes are not modelled,
  so the drawn face is the finished face. The model states one thickness for
  every wall; a caller that knows more passes ``thickness`` ({"exterior",
  "interior", "finish"}). :func:`centreline_size` and :func:`rect_for_clear`
  turn a stated clear size into the rectangle the geometry needs.
* Labels: :func:`size_label` gives «5.75 × 5.50» for a clear size and
  «محوري 5.75 × 5.50» for a centreline one.
* What the owner stated is kept with the version (``meta.acs_room_sizes``,
  server-derived, never taken from a provider): each row the room, the size,
  its basis, where it was said, and a size the designer proposes when the
  stated one cannot fit. :func:`review_findings` measures every row against the
  version's geometry (±0.05 m): a size not kept is a «مقاس مقترح» that blocks
  approval until the owner accepts it (:func:`accept`) or edits the room. A
  version stored before this decision keeps its geometry; its stated sizes are
  read from its brief and a size it no longer meets is a note, with
  :func:`enlarge` offered to make a new version at the stated clear sizes.

Deterministic, no provider call, no I/O.
"""
from __future__ import annotations

import copy
import math
import re

CLEAR = "clear"
CENTRELINE = "centreline"
BASES = (CLEAR, CENTRELINE)
META_KEY = "acs_room_sizes"
SCHEMA = "acs.room-sizes/1"
TOLERANCE_M = 0.05          # a stated size is kept when every side is within this (the owner's ±0.05 m)
APPROX_AREA = 0.15          # «نحو 3 × 4»: kept within this share of its area (acs_floor_program's approx tolerance)
EDGES = ("N", "S", "E", "W")
MAX_ROWS = 256
DEFAULT_WALL_T = 0.15       # the drafting's own fallback when a model states no thickness
SOURCES = ("brief", "designer", "plan", "chat", "program", "review")
SOURCE_AR = {"brief": "من وصفك", "designer": "قرأه المصمم من طلبك", "plan": "مكتوب على مخططك",
             "chat": "من طلب التعديل", "program": "من بطاقة البرنامج", "review": "قرارك في المراجعة"}

# ── the convention: clear unless the owner says centreline ─────────────────────
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫", "01234567890123456789.")
_FOLD = str.maketrans("أإآٱىة", "اااايه")
_MARKS = re.compile(r"[ً-ٰٟـ]")
# Explicit centreline wording, matched on folded text (no marks, ا/ي/ه folded).
_CENTRE = re.compile(
    r"محوري|محوريه|محوريا|محاور\s+(?:ال)?جدر|محور\s+(?:ال)?جدا?ر|من\s+(?:ال)?محور|علي\s+(?:ال)?محاور|"
    r"منتصف\s+(?:ال)?جدا?ر|من\s+(?:ال)?منتصف|وسط\s+(?:ال)?جدا?ر|"
    r"cent(?:re|er)[\s-]?lines?|\baxis\b|\baxes\b|\baxial\b|\bc/c\b|cent(?:re|er)\s+to\s+cent(?:re|er)")
_NEGATION = re.compile(r"(?:ليس|ليست|غير|لا|بدل|بدلا\s+من|not|non|instead\s+of)\s*(?:\S+\s+)?$")
_SIZES_WORD = re.compile(r"مقاس|مقاسات|ابعاد|الابعاد|اطوال|sizes?|dimensions?|measurements?")
_ALL_WORD = re.compile(r"كل|جميع|كافه|all|every|each")
_CLAUSE = re.compile(r"[\n؛;،,]|\.(?=\s|$)")


def plain(text):
    """Text without vowel marks or tatweel, in Western digits («٥٫٧٥» -> 5.75)."""
    return _MARKS.sub("", text).translate(_DIGITS) if isinstance(text, str) else ""


def fold(text):
    """:func:`plain` text compared as written: one alef, ي/ى and ه/ة alike. Folding
    keeps every position of :func:`plain`, so a match in one is a place in the other."""
    return plain(text).translate(_FOLD).lower()


def _centre_said(text):
    """True when ``text`` (folded) names centreline measurement, not negated."""
    for found in _CENTRE.finditer(text):
        if not _NEGATION.search(text[max(0, found.start() - 24):found.start()]):
            return True
    return False


def basis_of(text):
    """CENTRELINE when the text says its sizes are on the wall centrelines, else CLEAR."""
    return CENTRELINE if _centre_said(fold(text)) else CLEAR


def _clauses(text):
    start = 0
    for found in _CLAUSE.finditer(text):
        yield start, found.start()
        start = found.end()
    yield start, len(text)


def declared_basis(text):
    """The basis a brief declares for all its sizes («جميع المقاسات محورية»), else CLEAR."""
    folded = fold(text)
    for a, b in _clauses(folded):
        clause = folded[a:b]
        if _SIZES_WORD.search(clause) and _ALL_WORD.search(clause) and _centre_said(clause):
            return CENTRELINE
    return CLEAR


def size_basis(text, start=None, end=None):
    """The basis of one size written in ``text`` at [start, end) (positions in
    :func:`plain` text): its own clause says centreline, else the brief declares
    all its sizes centreline, else CLEAR. Without a position: the whole text."""
    if start is None:
        return basis_of(text)
    folded = fold(text)
    for a, b in _clauses(folded):
        if a <= start <= b:
            if _centre_said(folded[a:b]):
                return CENTRELINE
            break
    return declared_basis(text)


# ── labels ─────────────────────────────────────────────────────────────────────
def fmt(value):
    """Metres to two decimals («5.50»), as the sheets write lengths."""
    return "%.2f" % (float(value) + 0.0)


def size_label(w, d, basis=CLEAR):
    """«5.75 × 5.50» for a clear size; «محوري 5.75 × 5.50» for a centreline one."""
    text = "%s × %s" % (fmt(w), fmt(d))
    return ("محوري " + text) if basis == CENTRELINE else text


def said_label(w, d, basis=CLEAR):
    """The size with its basis in words: «5.75 × 5.50 صافيًا» / «محوري 5.75 × 5.50»."""
    return size_label(w, d, basis) if basis == CENTRELINE else size_label(w, d) + " صافيًا"


# ── the math ───────────────────────────────────────────────────────────────────
def _num(value):
    return type(value) in (int, float) and math.isfinite(value)


def thicknesses(model, thickness=None):
    """{"exterior", "interior", "finish"} in metres. The model states one wall
    thickness (``wall_t``) for every wall, inside and out, and no finish; a
    caller that knows more overrides any of them with ``thickness``."""
    t = float(model["wall_t"]) if isinstance(model, dict) and _num(model.get("wall_t")) and model["wall_t"] > 0 \
        else DEFAULT_WALL_T
    out = {"exterior": t, "interior": t, "finish": 0.0}
    for key, value in (thickness or {}).items():
        if key in out and _num(value) and value >= 0:
            out[key] = float(value)
    return out


def _face(kind, t):
    """Distance from a wall's centreline to its finished inside face."""
    if kind is None:
        return 0.0
    return t[kind] / 2.0 + t["finish"]


def clear_from_rect(w, d, walls, thickness):
    """(clear w, clear d) of a w × d centreline rectangle. ``walls`` maps each
    edge to "exterior", "interior" or None (open); ``thickness`` as
    :func:`thicknesses` (a number is one thickness for every wall)."""
    t = thickness if isinstance(thickness, dict) else {"exterior": float(thickness),
                                                       "interior": float(thickness), "finish": 0.0}
    cw = w - _face(walls.get("W"), t) - _face(walls.get("E"), t)
    cd = d - _face(walls.get("N"), t) - _face(walls.get("S"), t)
    return max(0.0, cw), max(0.0, cd)


def centreline_size(clear_w, clear_d, walls=None, thickness=0.2):
    """The centreline rectangle's (w, d) for a clear size: the inverse of
    :func:`clear_from_rect`. ``walls`` defaults to a room walled on all four
    sides by interior walls."""
    walls = walls if walls is not None else {e: "interior" for e in EDGES}
    t = thickness if isinstance(thickness, dict) else {"exterior": float(thickness),
                                                       "interior": float(thickness), "finish": 0.0}
    return (clear_w + _face(walls.get("W"), t) + _face(walls.get("E"), t),
            clear_d + _face(walls.get("N"), t) + _face(walls.get("S"), t))


def rect_for_clear(x, z, clear_w, clear_d, model=None, walls=None, thickness=None):
    """[x, z, w, d]: the centreline rectangle whose clear size is clear_w × clear_d,
    its north-west corner kept at (x, z)."""
    w, d = centreline_size(clear_w, clear_d, walls, thicknesses(model, thickness))
    return [round(x, 6), round(z, 6), round(w, 6), round(d, 6)]


def _templates(model):
    """[(template, level)] of the model's floors, each template once (its first level)."""
    seen, out = set(), []
    for level in model.get("levels") or []:
        template = level.get("template") if isinstance(level, dict) else None
        if isinstance(template, str) and template not in seen and template in (model.get("floors") or {}):
            seen.add(template)
            out.append((template, level))
    return out


def floor_walls(model, template, level=None):
    """{room id: {edge: "exterior" | "interior" | None}} of one floor template,
    walled as the sheets wall it (acs_plan_drafting: declared walls, the
    envelope of an open plan, an edge at least half covered is walled)."""
    import acs_plan_drafting as DRAFT
    rooms = [r for r in (model.get("floors") or {}).get(template, {}).get("rooms") or []
             if isinstance(r, dict) and isinstance(r.get("rect"), list) and len(r["rect"]) == 4]
    level = level if isinstance(level, dict) else {"template": template}
    snap = DRAFT._Snap()
    pieces = DRAFT._wall_pieces(model, rooms, snap)
    by_line = {}
    for run in DRAFT._merge_runs(pieces + DRAFT._envelope_pieces(model, level, rooms, pieces, snap)):
        by_line.setdefault((run[1], round(run[2], 3)), []).append(run)
    lines = {}
    for room in rooms:
        for edge in EDGES:
            axis, fixed, u0, u1 = DRAFT._edge_line(edge, room["rect"])
            lines.setdefault((axis, round(fixed, 3)), []).append((id(room), u0, u1))
    out = {}
    for room in rooms:
        walls = {}
        for edge in EDGES:
            axis, fixed, u0, u1 = DRAFT._edge_line(edge, room["rect"])
            fixed = snap(DRAFT._fixed_dim(axis), fixed)
            if DRAFT._coverage_fraction(by_line.get((axis, round(fixed, 3)), ()), axis, fixed, u0, u1) < 0.5:
                walls[edge] = None
                continue
            shared = any(other != id(room) and min(a1, u1) - max(a0, u0) > 0.01
                         for other, a0, a1 in lines.get((axis, round(fixed, 3)), ()))
            walls[edge] = "interior" if shared else "exterior"
        out.setdefault(room.get("id"), walls)
    return out


def clear_sizes(model, thickness=None):
    """{(template, room id): (clear w, clear d)} for every room of every floor."""
    t = thicknesses(model, thickness)
    out = {}
    for template, level in _templates(model):
        try:
            walls = floor_walls(model, template, level)
        except Exception:                    # malformed walls: the review refuses them; no size here
            continue
        for room in model["floors"][template].get("rooms") or []:
            if isinstance(room, dict) and room.get("id") in walls and (template, room["id"]) not in out:
                out[(template, room["id"])] = clear_from_rect(float(room["rect"][2]), float(room["rect"][3]),
                                                              walls[room["id"]], t)
    return out


def clear_room_size(room, model, rooms=None, thickness=None):
    """(clear w, clear d) of one room of ``model``: between the finished inside
    faces of its walls, from the model's wall thicknesses. ``rooms``: the room's
    floor, when the caller has it (else the template holding the room)."""
    template = None
    for name, floor in (model.get("floors") or {}).items():
        listed = floor.get("rooms") if isinstance(floor, dict) else None
        if rooms is not None and listed is not rooms:
            continue
        if isinstance(listed, list) and any(r is room for r in listed):
            template = name
            break
    if template is None:
        for name, floor in (model.get("floors") or {}).items():
            if any(isinstance(r, dict) and r.get("id") == room.get("id") for r in floor.get("rooms") or []):
                template = name
                break
    if template is None:
        raise KeyError("room is not in the model")
    level = next((lv for t, lv in _templates(model) if t == template), None)
    walls = floor_walls(model, template, level).get(room.get("id")) or {e: "interior" for e in EDGES}
    return clear_from_rect(float(room["rect"][2]), float(room["rect"][3]), walls, thicknesses(model, thickness))


def matches(stated, built, tol=TOLERANCE_M):
    """True when a built (w, d) keeps a stated one within ``tol`` on every side, either way round."""
    a, b = stated
    w, d = built
    return (abs(a - w) <= tol + 1e-9 and abs(b - d) <= tol + 1e-9) or \
           (abs(a - d) <= tol + 1e-9 and abs(b - w) <= tol + 1e-9)


def oriented(stated, built):
    """``built`` in the order of ``stated`` (an owner writes width or depth first)."""
    a, b = stated
    w, d = built
    return (w, d) if abs(a - w) + abs(b - d) <= abs(a - d) + abs(b - w) + 1e-9 else (d, w)


# ── what the owner stated ──────────────────────────────────────────────────────
_NUMBER = r"(\d{1,3}(?:\.\d{1,3})?)"
_PAIR = re.compile(r"(?<![\d.])" + _NUMBER + r"\s*(?:م|متر|m)?\s*(?:[×xX*✕]|في|by)\s*" + _NUMBER + r"(?![\d.])")
_AREA_AFTER = re.compile(r"^\s*(?:م\s*2|م²|m2|m²|متر\s+مربع|سم|cm)")
_APPROX = re.compile(r"نحو|حوالي|تقريبا|بحدود|approx|about|around|roughly|~|≈")
_MINIMUM = re.compile(r"لا\s+(?:يقل|تقل)|علي\s+الاقل|كحد\s+ادني|at\s+least|minimum")
_EACH = re.compile(r"لكل|كل\s+(?:واحد|غرف|منه)|each|apiece")
# A pair beside these words is not a room: the plot, the building, an opening,
# something outside, a parking stall.
_NOT_ROOM = frozenset({
    "ارض", "قطعه", "موقع", "مبني", "بناء", "فيلا", "عماره", "مسطح", "كتله", "باب", "ابواب", "نافذه", "نوافذ",
    "شباك", "فتحه", "موقف", "مواقف", "كراج", "جراج", "حديقه", "مسبح", "حوش", "فناء", "ارتداد", "ارتدادات",
    "ممشي", "سور", "بوابه", "plot", "site", "land", "lot", "building", "villa", "door", "window", "parking",
    "garage", "garden", "pool", "yard", "court", "courtyard", "setback", "fence", "gate"})
_LEADING = re.compile(r"^(?:\s|مع|و|ثم|and|with|then|plus|[-–:])+(?=\S)")
_COUNT = {"غرفتا": 2, "غرفتان": 2, "غرفتين": 2, "اثنتان": 2, "اثنتين": 2, "اثنان": 2, "اثنين": 2, "two": 2,
          "ثلاث": 3, "ثلاثه": 3, "three": 3, "اربع": 4, "اربعه": 4, "four": 4}
_STOP = {"غرفه", "غرفتا", "غرفتان", "غرفتين", "غرف", "مع", "لكل", "كل", "و", "في", "من", "علي", "الي", "او",
         "بمقاس", "مقاس", "بمقاسات", "مقاسات", "مقاسها", "بابعاد", "ابعاد", "ابعادها", "بمساحه", "مساحه",
         "نحو", "حوالي", "تقريبا", "بحدود", "عرض", "طول", "عمق", "صافي", "صافيه", "صافيا", "داخلي", "داخليه",
         "محوري", "محوريه", "محوريا", "دور", "ارضي", "اول", "ثاني", "ثالث", "علوي", "اضافيه", "اضافي",
         "واحده", "واحد", "اثنتان", "اثنتين", "اثنان", "اثنين", "ثلاث", "ثلاثه", "اربع", "اربعه", "تكون", "يكون",
         "room", "rooms", "a", "an", "the", "of", "with", "and", "each", "at", "size", "sized", "approx", "about",
         "around", "m", "x", "by", "is", "are", "two", "three", "four", "clear", "net", "internal"}
_CUT = re.compile(r"\s(?:مع|بها|فيها|يحتوي|تحتوي|بحمام|with|including)\s")
# A stated name's word, and the room roles it names (when no room is named like it).
ROLE_WORDS = {"مطبخ": "kitchen", "kitchen": "kitchen", "مجلس": "majlis", "majlis": "majlis",
              "صاله": "living", "معيشه": "living", "جلوس": "living", "living": "living", "طعام": "dining",
              "سفره": "dining", "dining": "dining", "نوم": "bedroom", "bedroom": "bedroom", "ماستر": "bedroom",
              "master": "bedroom", "حمام": "bathroom", "bathroom": "bathroom", "غسيل": "laundry",
              "laundry": "laundry", "مستودع": "storage", "مخزن": "storage", "storage": "storage",
              "خادمه": "maid_room", "سائق": "driver_room", "ملابس": "dressing", "مكتب": "office",
              "office": "office", "مدخل": "entrance", "مغاسل": "washroom"}


def _words(text):
    """Folded words of a name, «ال» and a joined «و» off, digits dropped."""
    out = []
    for word in re.findall(r"[^\W\d_]+", fold(text)):
        if word.startswith("وال") and len(word) > 4:
            word = word[3:]
        elif word.startswith("ال") and len(word) > 3:
            word = word[2:]
        elif word.startswith("و") and len(word) > 3 and word[1:] in ROLE_WORDS:
            word = word[1:]
        out.append(word)
    return out


def _key(name):
    """The words that name a room in a stated name («غرفتا نوم» -> ["نوم"]; «ماستر
    مع ملابس وحمام» -> ["ماستر"]; «مع ملابس» -> ["ملابس"])."""
    head = _CUT.split(" " + _LEADING.sub("", fold(name).strip()) + " ")[0]
    return [w for w in _words(head) if w not in _STOP and len(w) > 1][-3:]


def _not_room(name):
    return any(w in _NOT_ROOM or (w[:1] in ("ب", "ل") and w[1:] in _NOT_ROOM) for w in _words(name))


def stated_sizes(text, source="brief"):
    """Every room size ``text`` states: [{name, key, size: [w, d], basis, approx,
    count, each, evidence, span}]. A pair that is the plot, the building, an
    opening, something outside or a minimum is not a room size."""
    if not isinstance(text, str) or not text.strip():
        return []
    base, folded = plain(text), fold(text)     # one position each: matched in one, quoted from the other
    out = []
    for a, b in _clauses(folded):
        clause, cursor = folded[a:b], 0
        for found in _PAIR.finditer(clause):
            before = clause[cursor:found.start()]
            cursor = found.end()
            if ":" in before:
                before = before.rsplit(":", 1)[1]
            if _AREA_AFTER.match(clause[found.end():]) or _not_room(before) or _MINIMUM.search(clause):
                continue
            w, d = float(found.group(1)), float(found.group(2))
            key = _key(before)
            if not (0.5 <= w <= 60 and 0.5 <= d <= 60) or not key:
                continue
            count = next((n for word, n in _COUNT.items() if re.search(r"(?<!\w)" + word + r"(?!\w)", before)), None)
            digits = re.search(r"(?<![\d.])([2-9])\s+[^\W\d_]", before)
            if count is None and digits:
                count = int(digits.group(1))
            start, end = a + found.start(), a + found.end()
            named = base[start - len(before):start].strip(" -–:،,")
            out.append({"name": named[:60], "key": key, "size": [w, d], "basis": size_basis(text, start, end),
                        "approx": bool(_APPROX.search(clause)), "count": count,
                        "each": bool(_EACH.search(clause)), "source": source,
                        "evidence": base[start - len(before):end].strip(" -–:،,")[:120], "span": [start, end]})
    return out


def _room_words(room):
    return [w for w in _words(room.get("name") if isinstance(room.get("name"), str) else "") if len(w) > 1]


def _named(key, room):
    words = _room_words(room)
    return all(any(w.startswith(k) or (len(w) > 2 and k.startswith(w)) for w in words) for k in key)


def _occupied_rooms(model):
    """[(template, room)] of every occupied floor (no roof), each template once."""
    out = []
    for template, level in _templates(model):
        if level.get("kind") == "roof":
            continue
        for room in model["floors"][template].get("rooms") or []:
            if isinstance(room, dict) and isinstance(room.get("id"), str):
                out.append((template, room))
    return out


def match_rooms(model, stated, taken=None, sizes=None):
    """Rows for the stated sizes, each matched to the room(s) it names: a room
    named with its words first (the most specific statement first), else the
    rooms of the role its word names. A statement for two rooms («غرفتا نوم»)
    or each room («لكل غرفة») takes that many; one room otherwise, the nearest
    in size. ``taken``: (template, room id) pairs already stated."""
    sizes = clear_sizes(model) if sizes is None else sizes
    rooms = _occupied_rooms(model)
    taken = set(taken or ())
    for item in stated:
        named = [(t, r) for t, r in rooms if _named(item["key"], r)]
        if not named:
            roles = {ROLE_WORDS[k] for k in item["key"] if k in ROLE_WORDS}
            named = [(t, r) for t, r in rooms if len(roles) == 1 and str(r.get("role") or "").lower() in roles]
        item["_candidates"] = named
    rows = []
    for item in sorted(stated, key=lambda i: (len(i["_candidates"]), -len(i["key"]))):
        free = [(t, r) for t, r in item.pop("_candidates") if (t, r["id"]) not in taken]
        want = item["size"][0] * item["size"][1]
        free.sort(key=lambda tr: abs(_area(sizes.get((tr[0], tr[1]["id"]))) - want))
        count = len(free) if item["each"] and not item["count"] else (item["count"] or 1)
        for template, room in free[:count]:
            taken.add((template, room["id"]))
            rows.append(_row(item, template, room))
    return rows


def _area(size):
    return size[0] * size[1] if size else 0.0


def _row(item, template, room):
    return {"room": [template, room["id"]], "name": str(room.get("name") or room["id"])[:60],
            "stated_m": [round(float(item["size"][0]), 3), round(float(item["size"][1]), 3)],
            "basis": item["basis"] if item.get("basis") in BASES else CLEAR, "approx": bool(item.get("approx")),
            "source": item.get("source") if item.get("source") in SOURCES else "brief",
            "evidence": str(item.get("evidence") or "")[:160]}


def _program_rows(model, program, taken, sizes):
    """Rows for the sized rooms of a confirmed step-01 program (acs_brief_reader),
    paired floor by floor as acs_floor_program pairs them."""
    if not isinstance(program, dict):
        return []
    import acs_floor_program as FP
    rows = []
    levels = [(t, lv) for t, lv in _templates(model) if lv.get("kind") != "roof"]
    for i, level_program in enumerate(program.get("levels") or []):
        if i >= len(levels):
            break
        template = levels[i][0]
        rooms = [r for r in model["floors"][template].get("rooms") or [] if isinstance(r, dict)]
        for target, room in FP.size_matches(level_program, rooms):
            if (template, room.get("id")) in taken:
                continue
            taken.add((template, room.get("id")))
            rows.append(_row({"size": [target["w"], target["d"]], "basis": target.get("basis", CLEAR),
                              "approx": target["approx"], "source": "program",
                              "evidence": "%s %s" % (target.get("name") or "", size_label(target["w"], target["d"]))},
                             template, room))
    return rows


def _designer_rows(model, brief, taken):
    """Rows the ACS Designer stated in building.json (meta.room_sizes): the room,
    the size the brief or the drawing states for it, the words it came from, and
    a size it proposes (with why) when the stated one cannot fit. The basis is
    the brief's (where the words are in it), never the designer's claim."""
    meta = model.get("meta") if isinstance(model.get("meta"), dict) else {}
    listed = meta.get("room_sizes")
    rows = []
    if not isinstance(listed, list):
        return rows
    by_id = {}
    for template, room in _occupied_rooms(model):
        by_id.setdefault(room["id"], (template, room))
    folded = fold(brief)
    for item in listed[:MAX_ROWS]:
        if not isinstance(item, dict) or item.get("room_id") not in by_id:
            continue
        stated = item.get("stated")
        if not (isinstance(stated, list) and len(stated) == 2 and all(_num(v) and 0.5 <= v <= 60 for v in stated)):
            continue
        template, room = by_id[item["room_id"]]
        if (template, room["id"]) in taken:
            continue
        quote = item.get("quote") if isinstance(item.get("quote"), str) else ""
        at = folded.find(fold(quote).strip()) if quote.strip() else -1
        basis = item.get("basis") if item.get("basis") in BASES else CLEAR
        source = "designer"
        if at >= 0:
            basis, source = size_basis(brief, at, at + len(quote.strip())), "brief"
        row = _row({"size": stated, "basis": basis, "approx": False, "source": source,
                    "evidence": quote.strip() or size_label(*stated)}, template, room)
        proposed = item.get("proposed")
        if isinstance(proposed, list) and len(proposed) == 2 and all(_num(v) and 0.3 <= v <= 60 for v in proposed):
            row["proposed_m"] = [round(float(v), 3) for v in proposed]
            reason = item.get("reason") if isinstance(item.get("reason"), str) else ""
            row["reason"] = re.sub(r"\s+", " ", reason).strip()[:240] or None
        taken.add((template, room["id"]))
        rows.append(row)
    return rows


def _numbered(rows):
    for index, row in enumerate(rows[:MAX_ROWS], 1):
        row["id"] = "size_%d" % index
    return rows[:MAX_ROWS]


def _block(model):
    meta = model.get("meta") if isinstance(model, dict) and isinstance(model.get("meta"), dict) else None
    block = meta.get(META_KEY) if meta is not None else None
    if not (isinstance(block, dict) and block.get("schema") == SCHEMA and isinstance(block.get("rows"), list)):
        return None
    return block


def recorded(model):
    """{(template, room id): row} of a version that records its stated sizes
    (made on or after 2026-12-01), else None (stored before the decision)."""
    block = _block(model)
    if block is None:
        return None
    return {tuple(r["room"]): r for r in block["rows"] if isinstance(r, dict) and _valid_row(r)}


def stated_rows(model, brief, program=None, plan_rows=()):
    """Every size the owner stated, matched to its room: the designer's own rows
    first, then the confirmed program's, the plan's written sizes, then the brief."""
    stated = stated_sizes(brief or "")
    listed = (model.get("meta") or {}).get("room_sizes") if isinstance(model.get("meta"), dict) else None
    if not (stated or plan_rows or isinstance(program, dict) or isinstance(listed, list)):
        return []                        # nothing stated: nothing to measure
    taken = set()
    sizes = clear_sizes(model)
    rows = _designer_rows(model, brief or "", taken)
    rows += _program_rows(model, program, taken, sizes)
    for row in plan_rows:
        ref = tuple(row.get("room") or ())
        if ref not in taken:
            taken.add(ref)
            rows.append({k: v for k, v in row.items() if k not in ("accepted_m", "id")})
    rows += match_rooms(model, stated, taken, sizes)
    return _numbered(rows)


def stamp(building, brief, program=None):
    """Record what the owner stated with a new version (meta.acs_room_sizes),
    server-derived: a plan read's written sizes are kept (never an acceptance),
    anything else in the key is replaced. The designer's meta.room_sizes is read
    into it and removed. Returns the rows."""
    meta = building.setdefault("meta", {}) if isinstance(building, dict) else None
    if not isinstance(meta, dict):
        return []
    prior = meta.pop(META_KEY, None)
    plan_rows = [r for r in (prior.get("rows") if isinstance(prior, dict) and prior.get("schema") == SCHEMA
                             and isinstance(prior.get("rows"), list) else [])
                 if isinstance(r, dict) and r.get("source") == "plan" and _valid_row(r)]
    try:
        rows = stated_rows(building, brief, program, plan_rows)
    except Exception:                    # a model the review refuses: nothing to measure yet
        rows = []
    meta.pop("room_sizes", None)
    if rows:
        meta[META_KEY] = {"schema": SCHEMA, "default_basis": CLEAR, "rows": rows}
    return rows


def _valid_row(row):
    ref, stated = row.get("room"), row.get("stated_m")
    return (isinstance(ref, list) and len(ref) == 2 and all(isinstance(v, str) for v in ref)
            and isinstance(stated, list) and len(stated) == 2 and all(_num(v) and v > 0 for v in stated)
            and row.get("basis") in BASES)


def written_rows(building):
    """Rows for the sizes written on an uploaded drawing (a plan read's ``dims``,
    clear unless the read marks them ``dims_basis: centreline``), kept in
    meta.acs_room_sizes as source "plan" (a re-read writes them afresh)."""
    rows = []
    for template, floor in (building.get("floors") or {}).items():
        for room in (floor.get("rooms") if isinstance(floor, dict) else None) or []:
            dims = room.get("dims") if isinstance(room, dict) else None
            if isinstance(dims, str):
                found = re.findall(r"\d+(?:\.\d+)?", plain(dims))
                dims = [float(v) for v in found[:2]] if len(found) >= 2 else None
            if not (isinstance(room.get("id"), str) and isinstance(dims, list) and len(dims) == 2
                    and all(_num(v) and 0.5 <= v <= 60 for v in dims)):
                continue
            basis = CENTRELINE if room.get("dims_basis") == CENTRELINE else CLEAR
            rows.append(_row({"size": dims, "basis": basis, "approx": False, "source": "plan",
                              "evidence": "مكتوب على المخطط: " + size_label(*dims, basis=basis)}, template, room))
    meta = building.setdefault("meta", {})
    meta.pop(META_KEY, None)
    if rows:
        meta[META_KEY] = {"schema": SCHEMA, "default_basis": CLEAR, "rows": _numbered(rows)}
    return rows


def carry_written(read, templates, merged, template):
    """A floor read's written-size rows into the merged plan, under its new template name."""
    block = _block(read)
    rows = [dict(r, room=[template, r["room"][1]]) for r in (block["rows"] if block else [])
            if isinstance(r, dict) and _valid_row(r) and r["room"][0] in templates and r.get("source") == "plan"]
    if not rows:
        return
    meta = merged.setdefault("meta", {})
    prior = meta[META_KEY]["rows"] if _block(merged) else []
    meta[META_KEY] = {"schema": SCHEMA, "default_basis": CLEAR, "rows": _numbered(prior + rows)}


def record(candidate, text, source="chat"):
    """A chat edit's own sizes («وسّع المجلس إلى 5 × 6 م»): rows for the rooms they
    name, replacing that room's earlier row (the newest word wins)."""
    stated = stated_sizes(text, source)
    if not stated:
        return []
    try:
        found = match_rooms(candidate, stated)
    except Exception:
        return []
    if not found:
        return []
    meta = candidate.setdefault("meta", {})
    block = meta.get(META_KEY) if _block(candidate) else {"schema": SCHEMA, "default_basis": CLEAR, "rows": []}
    refs = {tuple(r["room"]) for r in found}
    rows = [r for r in block["rows"] if isinstance(r, dict) and tuple(r.get("room") or ()) not in refs] + found
    block["rows"] = _numbered(rows)
    meta[META_KEY] = block
    return found


def carry(before, candidate):
    """A provider's candidate keeps the version's stated sizes as they were; it
    never writes them, and never an acceptance (acs_plot_rules.carry's rule)."""
    meta = candidate.get("meta") if isinstance(candidate, dict) else None
    if isinstance(meta, dict):
        meta.pop(META_KEY, None)
    block = _block(before)
    if block is not None and isinstance(candidate, dict):
        candidate.setdefault("meta", {})
        if isinstance(candidate["meta"], dict):
            candidate["meta"][META_KEY] = copy.deepcopy(block)
    return candidate


def without_record(value):
    """``value`` (a model or its non-floor part) without meta.acs_room_sizes, for
    a comparison that must not see the owner's size decisions (a room lock)."""
    meta = value.get("meta") if isinstance(value, dict) else None
    if not (isinstance(meta, dict) and META_KEY in meta):
        return value
    return dict(value, meta={k: v for k, v in meta.items() if k != META_KEY})


# ── the review ─────────────────────────────────────────────────────────────────
def _measure(rows, model):
    """Each row with the room's built size in its own basis (None: the room is gone)."""
    if not rows:
        return []
    sizes = clear_sizes(model)
    rects = {}
    for template, room in _occupied_rooms(model):
        rects.setdefault((template, room["id"]), (float(room["rect"][2]), float(room["rect"][3])))
    out = []
    for row in rows:
        if not isinstance(row, dict) or not _valid_row(row):
            continue
        ref = tuple(row["room"])
        built = rects.get(ref) if row["basis"] == CENTRELINE else sizes.get(ref)
        out.append((row, None if built is None else oriented(row["stated_m"], built)))
    return out


def status(row, built):
    """"met", "accepted", "missing" or "proposed" (needs the owner). An
    approximate size («نحو») is met within APPROX_AREA of its area."""
    if built is None:
        return "missing"
    goal = row["stated_m"][0] * row["stated_m"][1]
    if matches(row["stated_m"], built) or (row.get("approx") and abs(built[0] * built[1] - goal) <= APPROX_AREA * goal):
        return "met"
    accepted = row.get("accepted_m")
    if isinstance(accepted, list) and len(accepted) == 2 and all(_num(v) for v in accepted) and \
            matches(accepted, built):
        return "accepted"
    return "proposed"


def _said(row):
    who = "طلبتَ" if row.get("source") in ("brief", "chat", "program", "designer", "review") else "المكتوب على مخططك"
    return "%s %s" % (who, said_label(row["stated_m"][0], row["stated_m"][1], row["basis"]))


def message(row, built, state):
    """The owner's sentence for one row."""
    name = "«%s»" % row.get("name")
    have = said_label(built[0], built[1], row["basis"]) if built else ""
    if state == "missing":
        return "%s: %s، والغرفة لم تعد في هذه النسخة." % (name, _said(row))
    if state == "proposed":
        why = (" (السبب: %s)" % row["reason"]) if row.get("reason") else ""
        smaller = built[0] * built[1] < row["stated_m"][0] * row["stated_m"][1]
        return ("مقاس مقترح لـ%s: %s؛ المقترح %s%s. %s. وافق على المقاس المقترح أو عدّل الغرفة قبل الاعتماد."
                % (name, _said(row), have, why, "أصغر مما طلبت" if smaller else "يختلف عما طلبت"))
    return "%s: %s؛ المنفّذ %s." % (name, _said(row), have)


def review_findings(model, brief="", transcription=False):
    """(blocking, advisory) findings on the sizes the owner stated.

    A version that records its stated sizes (meta.acs_room_sizes) is held to
    them: a size not kept within ±0.05 m is a «مقاس مقترح» that blocks approval
    until the owner accepts it or edits the room (a read of his own drawing is
    shown, never blocking). A version stored before 2026-12-01 records none: the
    sizes its brief states are measured as clear sizes and a mismatch is a note
    (ROOM_SIZE_CLEAR_NOTE), with a new version at the stated sizes offered."""
    block = _block(model)
    legacy = block is None
    rows = stated_rows(model, brief) if legacy else block["rows"]
    blocking, advisory = [], []
    for row, built in _measure(rows, model):
        state = status(row, built)
        if state == "met":
            continue
        item = {"room_ref": list(row["room"]), "size_row": row.get("id"), "message": message(row, built, state)}
        if state == "accepted":
            advisory.append(dict(item, code="ROOM_SIZE_ACCEPTED", severity="advisory",
                                 message="%s اعتمدتَ هذا المقاس في المراجعة." % message(row, built, "kept")))
        elif legacy:
            advisory.append(dict(item, code="ROOM_SIZE_CLEAR_NOTE", severity="advisory",
                                 message=message(row, built, "kept" if built else state)
                                 + " يمكنك إنشاء نسخة جديدة بالمقاسات الصافية المطلوبة."))
        elif state == "missing" or transcription:
            advisory.append(dict(item, code="ROOM_SIZE_NOT_KEPT", severity="advisory"))
        else:
            blocking.append(dict(item, code="ROOM_SIZE_PROPOSED", severity="error"))
    return blocking[:128], advisory[:128]


def view(model, brief=""):
    """What the page shows: {"clear": {"template/room": [w, d, net area]},
    "rows": [{id, room, name, stated, basis, built, status, message}],
    "can_enlarge": a version at the stated sizes can be offered}."""
    clear = {"%s/%s" % key: [round(w, 3), round(d, 3), round(w * d, 3)] for key, (w, d) in clear_sizes(model).items()}
    block = _block(model)
    rows = stated_rows(model, brief) if block is None else block["rows"]
    shown = []
    for row, built in _measure(rows, model):
        state = status(row, built)
        shown.append({"id": row.get("id"), "room": row["room"], "name": row.get("name"),
                      "stated_m": row["stated_m"], "basis": row["basis"], "source": row.get("source"),
                      "built_m": [round(v, 3) for v in built] if built else None, "status": state,
                      "label": size_label(*(built or row["stated_m"]), basis=row["basis"]),
                      "message": message(row, built, state if state != "met" else "kept")})
    return {"clear": clear, "rows": shown[:MAX_ROWS], "legacy": block is None,
            "can_enlarge": any(r["status"] == "proposed" for r in shown)}


def accept(model, row_ids=None):
    """A copy of the model in which the owner accepts the built size of each
    proposed row (all of them when ``row_ids`` is None): (model, accepted rows)."""
    out = copy.deepcopy(model)
    block = _block(out)
    if block is None:
        return out, []
    measured = dict((id(r), b) for r, b in _measure(block["rows"], out))
    accepted = []
    for row in block["rows"]:
        built = measured.get(id(row))
        if built is None or (row_ids is not None and row.get("id") not in row_ids):
            continue
        if status(row, built) == "proposed":
            row["accepted_m"] = [round(built[0], 3), round(built[1], 3)]
            accepted.append(row)
    return out, accepted


def accept_room(model, template, room_id):
    """After the owner sets a room's size himself (the room editor), its row is
    his decision: the size it now has is accepted. Returns the row or None."""
    block = _block(model)
    if block is None:
        return None
    for row, built in _measure(block["rows"], model):
        if tuple(row["room"]) == (template, room_id) and built is not None:
            if matches(row["stated_m"], built):
                row.pop("accepted_m", None)
            else:
                row["accepted_m"] = [round(built[0], 3), round(built[1], 3)]
            return row
    return None


# ── a new version at the stated clear sizes (no provider call) ────────────────
STRETCH_MAX_COORDS = 600
STRETCH_STEPS = (1.0, 0.75, 0.5, 0.25)


def _envelope(model):
    """(x0, z0, x1, z1) the building may occupy: the plot rules' envelope, else
    the plot less its stated setbacks, else the building's own outline."""
    meta = model.get("meta") if isinstance(model.get("meta"), dict) else {}
    rules = meta.get("acs_plot_rules")
    env = rules.get("envelope") if isinstance(rules, dict) else None
    if isinstance(env, list) and len(env) == 4 and all(_num(v) for v in env):
        return env[0], env[1], env[0] + env[2], env[1] + env[3]
    site = model.get("site") if isinstance(model.get("site"), dict) else {}
    sb = site.get("setbacks_m")
    if _num(site.get("w")) and _num(site.get("d")) and isinstance(sb, dict) and \
            all(_num(sb.get(k)) and sb[k] >= 0 for k in ("N", "E", "S", "W")):
        return sb["W"], sb["N"], site["w"] - sb["E"], site["d"] - sb["S"]
    return None


def _solve(coords, fixed, total):
    """Shifts P_k of sorted coordinates with every gap growing or kept
    (P_k <= P_k+1), each fixed span [a, b] growing by exactly g
    (P_b - P_a = g), and the whole by at most ``total``: difference
    constraints, solved by Bellman-Ford. None when infeasible."""
    n = len(coords)
    edges = [(k + 1, k, 0.0) for k in range(n - 1)]          # P_k - P_k+1 <= 0
    for a, b, g in fixed:
        edges += [(a, b, g), (b, a, -g)]                       # P_b - P_a <= g, P_a - P_b <= -g
    edges.append((0, n - 1, total))                            # P_n-1 - P_0 <= total
    dist = [0.0] * n
    for _ in range(n + 1):
        changed = False
        for u, v, w in edges:
            if dist[u] + w < dist[v] - 1e-9:
                dist[v] = dist[u] + w
                changed = True
        if not changed:
            return [d - dist[0] for d in dist]
    return None                                                # still shortening: a negative cycle


def _mapping(coords, shifts, offset):
    def f(value):
        if value <= coords[0]:
            return value + shifts[0] + offset
        if value >= coords[-1]:
            return value + shifts[-1] + offset
        for k in range(len(coords) - 1):
            a, b = coords[k], coords[k + 1]
            if a <= value <= b:
                if b - a <= 1e-12:
                    return a + shifts[k] + offset
                share = (value - a) / (b - a)
                return a + shifts[k] + offset + share * (b + shifts[k + 1] - a - shifts[k])
        return value + offset
    return f


def _axis_plan(model, rows_by_ref, axis, env, fixed_refs):
    """(f, step) for one axis: the coordinate map that grows each stated room to
    its stated clear size (or ``step`` of the way), or (None, 0)."""
    lo, size = (0, 2) if axis == "x" else (1, 3)
    rooms = [(t, r) for t, lv in _templates(model) for r in model["floors"][t].get("rooms") or []
             if isinstance(r, dict) and isinstance(r.get("rect"), list)]
    values = sorted({round(float(r["rect"][lo]), 6) for _, r in rooms} |
                    {round(float(r["rect"][lo]) + float(r["rect"][size]), 6) for _, r in rooms})
    if len(values) < 2 or len(values) > STRETCH_MAX_COORDS:
        return None, 0.0
    index = {v: k for k, v in enumerate(values)}
    room_lo = min(values)
    room_hi = max(values)
    total = max(0.0, (env[2 if axis == "x" else 3] - room_hi) + (room_lo - env[0 if axis == "x" else 1])) \
        if env else 0.0
    for step in STRETCH_STEPS:
        fixed, seen = [], set()
        for template, room in rooms:
            a = index[round(float(room["rect"][lo]), 6)]
            b = index[round(float(room["rect"][lo]) + float(room["rect"][size]), 6)]
            key = (template, room["id"])
            if key in rows_by_ref:
                grow = rows_by_ref[key][axis] * step
            elif key in fixed_refs:
                grow = 0.0
            else:
                continue
            if (a, b, round(grow, 6)) not in seen:
                seen.add((a, b, round(grow, 6)))
                fixed.append((a, b, grow))
        shifts = _solve(values, fixed, total)
        if shifts is not None:
            # Grown past the far limit: the whole moves back, never past the near one (total).
            end = values[-1] + shifts[-1]
            limit = env[2 if axis == "x" else 3] if env else values[-1]
            offset = min(0.0, max(limit, values[-1]) - end)
            return _mapping(values, shifts, offset), step
    return None, 0.0


def enlarge(model, brief="", grow=True):
    """A copy of ``model`` grown to the sizes the owner stated, where they fit:
    (model, rows, notes). Each stated room grows to its stated clear size; rooms
    with no stated size may grow but never shrink; stairs and lifts and every
    room already at its size keep their size; the building stays inside its
    plot rules (or the plot less its setbacks, else its own outline). An axis
    that cannot take the full growth takes ¾, ½ or ¼ of it, else none; whatever
    is still short is a «مقاس مقترح» the owner approves. The rows go with the
    copy (meta.acs_room_sizes) so its review holds it to them. ``grow=False``:
    nothing moves, every size not kept is proposed as built."""
    grow_rooms = grow
    out = copy.deepcopy(model)
    block = _block(out)
    rows = [dict(r) for r in (block["rows"] if block is not None else stated_rows(out, brief))]
    for row in rows:
        row.pop("accepted_m", None)
    measured = _measure(rows, out)
    t = thicknesses(out)
    sizes = clear_sizes(out)
    rects = {(tp, r["id"]): r["rect"] for tp, r in _occupied_rooms(out)}
    growth, fixed_refs = {}, set()
    for row, built in measured:
        ref = tuple(row["room"])
        rect = rects.get(ref)
        if built is None or rect is None or status(row, built) == "met":
            fixed_refs.add(ref)
            continue
        # The built size along x and z: clear for a clear row, the rectangle for a centreline one.
        have = sizes[ref] if row["basis"] == CLEAR else (float(rect[2]), float(rect[3]))
        a, b = row["stated_m"]
        want = (a, b) if abs(a - have[0]) + abs(b - have[1]) <= abs(a - have[1]) + abs(b - have[0]) + 1e-9 else (b, a)
        growth[ref] = {"x": max(0.0, want[0] - have[0]), "z": max(0.0, want[1] - have[1])}
    for template, room in _occupied_rooms(out):
        if str(room.get("role") or "").lower() in ("stairs", "stair", "elevator", "lift") or room.get("core_id"):
            fixed_refs.add((template, room["id"]))
    env = _envelope(out)
    notes = []
    maps = {}
    for axis in ("x", "z"):
        f, step = (None, 0.0)
        if grow_rooms and any(g[axis] > 1e-6 for g in growth.values()):
            f, step = _axis_plan(out, growth, axis, env, fixed_refs)
        maps[axis] = f
        word = "العروض" if axis == "x" else "الأعماق"
        if f is None and any(g[axis] > 1e-6 for g in growth.values()):
            notes.append("لم يتسع المبنى داخل حدوده المسموحة لزيادة %s المطلوبة، فبقيت كما هي ونقترحها لاعتمادك." % word)
        elif f is not None and step < 1.0:
            notes.append("اتسع المبنى لـ%d٪ فقط من الزيادة المطلوبة في %s؛ الباقي مقاس مقترح لاعتمادك." % (round(step * 100), word))
    fx = maps["x"] or (lambda v: v)
    fz = maps["z"] or (lambda v: v)
    if maps["x"] or maps["z"]:
        _apply(out, fx, fz)
    meta = out.setdefault("meta", {})
    meta.pop(META_KEY, None)
    if rows:
        meta[META_KEY] = {"schema": SCHEMA, "default_basis": CLEAR, "rows": _numbered(rows)}
    final = _measure(rows, out)
    still = [(r, b) for r, b in final if status(r, b) == "proposed"]
    for row, built in still:
        row["proposed_m"] = [round(v, 3) for v in built] if built else None
        row["reason"] = "لا يتسع المبنى داخل الارتدادات لأكثر من ذلك دون تصغير غرف أخرى"
    if not (maps["x"] or maps["z"]) and not still:
        notes.append("كل المقاسات المطلوبة محققة.")
    return out, rows, notes + ["المسافات بين الجدران صافية؛ جدران الغرف %s م." % fmt(t["interior"])]


def _apply(model, fx, fz):
    """Every room, opening and site item moved by the coordinate maps."""
    for template, floor in (model.get("floors") or {}).items():
        for room in floor.get("rooms") or []:
            if not isinstance(room, dict) or not isinstance(room.get("rect"), list):
                continue
            x, z, w, d = (float(v) for v in room["rect"])
            nx0, nx1, nz0, nz1 = fx(x), fx(x + w), fz(z), fz(z + d)
            for key in ("doors", "windows", "docks"):
                for item in room.get(key) or []:
                    if not isinstance(item, dict) or not _num(item.get("offset")):
                        continue
                    if item.get("edge") in ("N", "S"):
                        item["offset"] = round(fx(x + item["offset"]) - nx0, 4)
                    elif item.get("edge") in ("E", "W"):
                        item["offset"] = round(fz(z + item["offset"]) - nz0, 4)
            room["rect"] = [round(nx0, 4), round(nz0, 4), round(nx1 - nx0, 4), round(nz1 - nz0, 4)]
    site = model.get("site") if isinstance(model.get("site"), dict) else None
    if site is None or not (_num(site.get("w")) and _num(site.get("d"))):
        return
    for key in ("features", "garden", "paths"):
        for item in site.get(key) or []:
            rect = item.get("rect") if isinstance(item, dict) else None
            if not (isinstance(rect, list) and len(rect) == 4 and all(_num(v) for v in rect)):
                continue
            x0 = min(max(fx(rect[0]), 0.0), site["w"])
            x1 = min(max(fx(rect[0] + rect[2]), 0.0), site["w"])
            z0 = min(max(fz(rect[1]), 0.0), site["d"])
            z1 = min(max(fz(rect[1] + rect[3]), 0.0), site["d"])
            if x1 - x0 > 0.05 and z1 - z0 > 0.05:
                item["rect"] = [round(x0, 4), round(z0, 4), round(x1 - x0, 4), round(z1 - z0, 4)]
