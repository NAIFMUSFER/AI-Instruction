"""A plan read from an owner's image, made consistent before it is checked.

Live 2026-11-30: the owner's one-storey villa (a coloured plan: furniture, trees,
parking, Arabic labels, written sizes such as «مجلس 7.60 × 5.50») was read twice
(jobs dc90f06e and b8c7ee18) and both failed PLAN_SOURCE_GEOMETRY_INCOMPLETE:
«لم تُحفظ نسخة جديدة». The read itself is never kept (no checkpoint, no
revision, only the code in the log), so the cause was reproduced from a reading
of that plan (tests/remediation/test_plan_read_repair.py): the review admits no
overlap at all (acs_plan_review.EPS = 1e-7 m), and a vision read of ~25 rooms
gives every shared wall twice, a few centimetres apart; an L-shaped corridor or
bedroom comes back as its bounding box over its neighbours; the garden and the
parking come back as rooms over the paths around them. One re-read fixes some
and moves others, so the read failed every time on this kind of plan, the most
common one a Saudi owner uploads.

This module is deterministic, makes no provider call, and says every change it
makes in the floor's notes (meta.assumptions, «<floor>: …»):

* :func:`lift_site` moves what is outside the building (garden, trees, lawn,
  parking, outdoor walkway) from the ground floor's rooms to ``site.garden``,
  and drops a setback strip (the plot margin, not a surface). A room with an
  indoor role stays a room whatever its name says;
* only when the review would refuse the read (a read it admits is kept exactly
  as read): :func:`written_scale` takes one factor for the floor when the sizes
  written on the drawing (``dims``, the drawing's own text) agree on it;
  :func:`align_walls` makes each wall read twice (overlapping by up to
  OVERLAP_TOL, or apart by up to TOL) one wall, by a least-squares fit in which
  a written size weighs a hundred times a place estimated from the picture; no
  wall moves more than SHIFT_MAX and no new overlap is made (a room whose
  written size does not fit what is drawn keeps its read, said);
  :func:`clamp_to_site` ends a room read up to TOL past the plot line at it; and
  :func:`cut_boxes` cuts a corridor read as one box over its neighbours, or a
  room read as a box around another (an L around its bathroom), to its largest
  rectangle, and marks the room (``acs_read_shape``) so the review blocks its
  approval until the owner sets it in the room editor (review 2026-11-30, #2);
* :func:`settle` runs only when the last allowed read still fails: every
  remaining overlap is cut back on the room that yields (a corridor, else the
  room holding the other, else the larger, else the one read later), a room past
  the plot line is cut at it, and the read is kept as a draft the owner corrects
  in the room editor, each cut named, instead of «لم تُحفظ نسخة جديدة». Only a
  reading that even this cannot make consistent (the same room read twice)
  fails.
"""
from __future__ import annotations

import math
import re

from acs_api_errors import ar_count

TOL = 0.30           # m: one wall read twice (wall thickness and reading error) is within this
MIN_FACE = 0.30      # m: two rooms face each other along at least this much wall
CONTAINED = 0.85     # share of the smaller room inside the larger: the larger is drawn as a bounding box
WRITTEN_SPREAD = 0.04    # the written sizes agree on one scale within this share
WRITTEN_MIN_ROOMS = 3
WRITTEN_MAX = 0.35       # a scale further than this from 1 is not a misread, it is another drawing
LEAST = 0.5          # m: no room narrower than this is kept by a cut

SIDES = ("N", "S", "E", "W")

_AR_FOLD = str.maketrans("أإآٱىة", "اااايه")


def _norm(text):
    if not isinstance(text, str):
        return ""
    return re.sub(r"[ً-ٰٟـ]", "", text.strip().lower()).translate(_AR_FOLD)


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _rect(room):
    r = room.get("rect") if isinstance(room, dict) else None
    if isinstance(r, list) and len(r) == 4 and all(_num(v) for v in r) and r[2] > 0 and r[3] > 0:
        return [float(v) for v in r]
    return None


def _m(v):
    return ("%.2f" % v).rstrip("0").rstrip(".")


def _name(room):
    for key in ("name", "id"):
        if isinstance(room.get(key), str) and room[key].strip():
            return room[key].strip()[:60]
    return "فراغ"


def _size(r):
    return "%s × %s م" % (_m(r[2]), _m(r[3]))


# ── outside the building ────────────────────────────────────────────────────
_PARKING = re.compile(r"(?<![a-z])(?:parking|car[\s_-]*park|carport|driveway)|موقف|مواقف|مظله\s+سيار")
_PATH = re.compile(r"(?<![a-z])(?:walkway|footpath|outdoor[\s_-]*path|paving)(?![a-z])|ممشي|ممشى|ممر\s+خارجي|رصيف|بلاط\s+خارجي")
_SETBACK = re.compile(r"(?<![a-z])setback|ارتداد")
_GREEN = re.compile(r"(?<![a-z])(?:garden|landscap\w*|lawn|trees?|planting|plants?|green[\s_-]*area|yard|backyard)(?![a-z])|"
                    r"حديقه|حدائق|اشجار|شجر|نخيل|مسطح(?:ات)?\s+(?:ال)?خضر|عشب|نجيل|زراع|تشجير|حوش|فناء\s+خارجي|ساحه\s+خارجيه")
_INDOOR = re.compile(r"(?<![a-z])(?:indoor|inner|internal|atrium|court(?:yard)?)(?![a-z])|داخلي|صحن|منور")
_GENERIC_ROLES = {"", "other", "space", "area", "open", "open_space", "site", "unknown"}
_OUTDOOR_ROLES = {"garden", "landscape", "lawn", "yard", "backyard", "outdoor", "exterior", "external", "parking",
                  "carport", "driveway", "setback", "walkway", "path", "paving", "trees", "planting", "green"}


def _outdoor_kind(room):
    """'garden' | 'parking' | 'path' | 'setback' for a read room that is outside the
    building, else None. A courtyard inside the house stays a room."""
    role = _norm(room.get("role"))
    text = " ".join(_norm(room.get(k)) for k in ("role", "name", "id") if isinstance(room.get(k), str))
    if not text or _INDOOR.search(text):
        return None
    if role not in _OUTDOOR_ROLES and role not in _GENERIC_ROLES:
        return None                       # an indoor role (a bedroom «مطلة على الحديقة»): a room
    if _SETBACK.search(text):
        return "setback"
    if _PARKING.search(text):
        return "parking"
    if _PATH.search(text) or role in ("walkway", "path", "paving"):
        return "path"
    if _GREEN.search(text) or role in _OUTDOOR_ROLES:
        return "garden"
    return None


KIND_AR = {"garden": "مسطح أخضر", "parking": "مواقف", "path": "ممشى"}


def lift_site(building, rooms, notes):
    """Outdoor items read as rooms of the ground floor move to site.garden."""
    site = building.get("site")
    if not isinstance(site, dict) or not (_num(site.get("w")) and _num(site.get("d"))):
        return
    garden = site.get("garden")
    if garden is not None and not isinstance(garden, list):
        return
    w, d = float(site["w"]), float(site["d"])
    moved, dropped, kept = [], [], []
    for room in rooms:
        kind = _outdoor_kind(room) if isinstance(room, dict) else None
        r = _rect(room) if kind else None
        if r is None:
            kept.append(room)
            continue
        if kind == "setback":
            dropped.append(_name(room))
            continue
        x0, z0 = max(0.0, r[0]), max(0.0, r[1])
        x1, z1 = min(w, r[0] + r[2]), min(d, r[1] + r[3])
        if x1 - x0 < LEAST or z1 - z0 < LEAST:
            dropped.append(_name(room))
            continue
        if garden is None:
            site["garden"] = garden = []
        garden.append({"id": "%s_read_%d" % (kind, len(garden) + 1), "name": _name(room), "kind": kind,
                       "rect": [round(x0, 3), round(z0, 3), round(x1 - x0, 3), round(z1 - z0, 3)]})
        moved.append("«%s» (%s)" % (_name(room), KIND_AR[kind]))
    rooms[:] = kept
    if moved:
        notes.append(("%s عنصر في الموقع خارج المبنى وليس غرفة، فنُقل إلى عناصر الموقع ولا يُحسب في مساحة الغرف."
                      if len(moved) == 1 else
                      "%s عناصر في الموقع خارج المبنى وليست غرفًا، فنُقلت إلى عناصر الموقع ولا تُحسب في مساحة الغرف.")
                     % "، ".join(moved[:12]))
    if dropped:
        notes.append("%s هامش الأرض (ارتداد) أو خارجها، فلم تُرسم غرفًا." % "، ".join("«%s»" % n for n in dropped[:12]))


# ── openings follow their wall ──────────────────────────────────────────────
def _move_openings(room, old, new):
    """Doors and windows stay where they are drawn when a wall end moves: offsets
    are measured from the room's west end (N/S) or north end (W/E)."""
    for key in ("doors", "windows"):
        items = room.get(key)
        if not isinstance(items, list):
            continue
        out = []
        for item in items:
            if isinstance(item, dict) and item.get("edge") in SIDES and _num(item.get("offset")):
                along = 0 if item["edge"] in ("N", "S") else 1
                offset = item["offset"] - (new[along] - old[along])
                item = dict(item, offset=round(float(offset), 3))
            out.append(item)
        room[key] = out


def _same(a, b):
    return a is not None and b is not None and all(abs(u - v) <= 1e-6 for u, v in zip(a, b))


def _set(room, new):
    old = _rect(room)
    new = [round(float(v), 3) for v in new]
    if old is not None and old != new:
        _move_openings(room, old, new)
    room["rect"] = new


# ── written sizes ───────────────────────────────────────────────────────────
def _dims(room, r, close=0.5, wall=0.0):
    """The written size of a room as the rectangle on its wall centrelines (along
    x, along z), matched to the read rectangle's orientation, or None. A written
    size is clear between the wall faces (owner 2026-12-01, acs_room_dimensions)
    unless the read marks it centreline (``dims_basis``): ``wall`` (the wall
    thickness) is added to it. ``close``: how far (as a share) the read size may
    be from it and still be the same room's size."""
    dims = room.get("dims")
    if isinstance(dims, str):
        found = re.findall(r"\d+(?:[.,٫]\d+)?", dims.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")))
        dims = [float(v.replace(",", ".").replace("٫", ".")) for v in found[:2]] if len(found) >= 2 else None
    if not (isinstance(dims, list) and len(dims) == 2 and all(_num(v) and 0.5 <= v <= 80 for v in dims)):
        return None
    def fits(a, b):
        return 1 - close <= a / r[2] <= 1 / (1 - close) and 1 - close <= b / r[3] <= 1 / (1 - close)
    extra = 0.0 if room.get("dims_basis") == "centreline" else wall
    a, b = float(dims[0]) + extra, float(dims[1]) + extra
    if fits(a, b):
        return a, b                       # as asked: width along x, then depth
    if fits(b, a):
        return b, a                       # written the other way round
    return None                           # not this room's size: a label read beside it, or a box around more


def written_scale(rooms, site, notes, wall=0.0):
    """One factor for the whole floor when the sizes written on the drawing agree
    on it (the read measured the picture at the wrong scale)."""
    sized = [(room, r, _dims(room, r, wall=wall)) for room in rooms for r in [_rect(room)] if r is not None]
    sized = [(room, r, dims) for room, r, dims in sized if dims is not None]
    if len(sized) < WRITTEN_MIN_ROOMS:
        return
    ratios = sorted(v for _, r, (a, b) in sized for v in (a / r[2], b / r[3]))
    factor = ratios[len(ratios) // 2]
    spread = sorted(abs(v - factor) for v in ratios)[len(ratios) // 2]
    if spread > WRITTEN_SPREAD or not 0.02 < abs(factor - 1) <= WRITTEN_MAX:
        return
    scaled = [[v * factor for v in r] for r in (_rect(room) for room in rooms) if r is not None]
    if isinstance(site, dict) and _num(site.get("w")) and _num(site.get("d")) and \
            not all(r[0] + r[2] <= site["w"] + TOL and r[1] + r[3] <= site["d"] + TOL for r in scaled):
        return
    for room in rooms:
        r = _rect(room)
        if r is None:
            continue
        room["rect"] = [round(v * factor, 3) for v in r]
        for key in ("doors", "windows"):
            for item in room.get(key) if isinstance(room.get(key), list) else []:
                if isinstance(item, dict) and _num(item.get("offset")):
                    item["offset"] = round(item["offset"] * factor, 3)
    notes.append("ضبطنا مقياس القراءة كلها بنسبة %s لتطابق الأبعاد المكتوبة على الرسم (%s بأبعاد مكتوبة)."
                 % (("%.3f" % factor).rstrip("0").rstrip("."),
                    ar_count(len(sized), "غرفة واحدة", "غرفتان", "غرف", "غرفة")))


# ── shared walls ────────────────────────────────────────────────────────────
OVERLAP_TOL = 0.80   # m: two facing walls read overlapping by up to this are one wall (an overlap is never real)
SHIFT_MAX = 1.20     # m: no wall moves further than this to make the floor consistent
WRITTEN_WEIGHT = 100.0


def _overlap(a0, a1, b0, b1):
    return min(a1, b1) - max(a0, b0)


def _pairs(rects, axis, gap_tol, overlap_tol):
    """(p, q) of rooms whose walls face across ``axis`` (p before q): q's near wall
    read up to ``gap_tol`` after p's far wall, or up to ``overlap_tol`` before it,
    along a shared stretch of wall; two rooms overlapping at a corner face on the
    axis of the smaller overlap."""
    lo, size, plo, psize = (0, 2, 1, 3) if axis == 0 else (1, 3, 0, 2)
    out = []
    ids = sorted(rects)
    for n, i in enumerate(ids):
        for j in ids[n + 1:]:
            a, b = rects[i], rects[j]
            along = _overlap(a[lo], a[lo] + a[size], b[lo], b[lo] + b[size])
            across = _overlap(a[plo], a[plo] + a[psize], b[plo], b[plo] + b[psize])
            face = min(MIN_FACE, 0.5 * min(a[psize], b[psize]))
            corner = along > 1e-6 and across > 1e-6 and along <= across
            p, q = (i, j) if a[lo] + a[size] / 2 <= b[lo] + b[size] / 2 else (j, i)
            rp, rq = rects[p], rects[q]
            seam = rq[lo] - (rp[lo] + rp[size])          # > 0 a gap, < 0 an overlap
            if not (-overlap_tol <= seam <= gap_tol) or seam <= -0.5 * min(rp[size], rq[size]):
                continue
            if across >= face or corner:
                out.append((p, q, seam))
    return out


def _overlapping(rects):
    """Pairs (i, j), i < j, of rectangles that overlap."""
    out, ids = set(), sorted(rects)
    for n, i in enumerate(ids):
        a = rects[i]
        for j in ids[n + 1:]:
            b = rects[j]
            if _overlap(a[0], a[0] + a[2], b[0], b[0] + b[2]) > 1e-7 and _overlap(a[1], a[1] + a[3], b[1], b[1] + b[3]) > 1e-7:
                out.add((i, j))
    return out


def _solve(n, rows):
    """Least squares over ``n`` unknowns: rows of ({index: coefficient}, target, weight)."""
    import numpy as np
    a = np.zeros((len(rows), n))
    y = np.zeros(len(rows))
    for k, (coef, target, weight) in enumerate(rows):
        root = math.sqrt(weight)
        for i, c in coef.items():
            a[k, i] += c * root
        y[k] = target * root
    return [float(v) for v in np.linalg.lstsq(a, y, rcond=None)[0]]


def align_walls(rooms, notes, gap_tol=TOL, overlap_tol=OVERLAP_TOL, wall=0.0):
    """Each wall read twice becomes one wall, on both axes, where the rooms'
    sizes (written on the drawing when given, else as read) and their read
    places agree best: a least-squares fit in which a written size weighs a
    hundred times a place estimated from the picture. Nothing moves further than
    SHIFT_MAX; a floor that would need more is left as read."""
    rects = {i: _rect(room) for i, room in enumerate(rooms) if isinstance(room, dict)}
    rects = {i: r for i, r in rects.items() if r is not None}
    if len(rects) < 2:
        return
    written = {i: _dims(rooms[i], r, close=0.25, wall=wall) for i, r in rects.items()}
    said = {i: (v[0] - (0.0 if rooms[i].get("dims_basis") == "centreline" else wall),
                v[1] - (0.0 if rooms[i].get("dims_basis") == "centreline" else wall))
            for i, v in written.items() if v}
    result = {i: list(r) for i, r in rects.items()}
    moved, shift_max, kept_read = set(), 0.0, set()
    for axis in (0, 1):
        lo, size = (0, 2) if axis == 0 else (1, 3)
        parent = {}

        def find(k):
            parent.setdefault(k, k)
            while parent[k] != k:
                parent[k] = parent[parent[k]]
                k = parent[k]
            return k
        members = {}
        for p, q, _ in sorted(_pairs(rects, axis, gap_tol, overlap_tol), key=lambda t: abs(t[2])):
            a, b = find((p, 1)), find((q, 0))
            if a == b:
                continue
            joined = members.get(a, {(p, 1)}) | members.get(b, {(q, 0)})
            if len({k[0] for k in joined}) != len(joined):
                continue                  # both walls of one room in one wall: not a shared wall
            parent[a] = b
            members[b] = joined
            members.pop(a, None)
        if not members:
            continue
        index = {}
        for i in rects:
            for end in (0, 1):
                root = find((i, end))
                index.setdefault(root, len(index))
        # A written size that would move a wall further than SHIFT_MAX is not this
        # box's size (a hall read with its room): the read size is kept for it; a
        # room that still has to move that far is held where it was read.
        relaxed, pinned, trial = set(), set(), None
        for _ in range(2 * len(rects) + 1):
            rows = []
            for i, r in rects.items():
                start, span = r[lo], r[size]
                use = written[i] and i not in relaxed
                w0, w1 = index[find((i, 0))], index[find((i, 1))]
                rows.append(({w1: 1.0, w0: -1.0}, written[i][axis] if use else span, WRITTEN_WEIGHT if use else 4.0))
                hold = 1000.0 if i in pinned else 1.0
                rows.append(({w0: 1.0}, start, hold))
                rows.append(({w1: 1.0}, start + span, hold))
            try:
                solved = _solve(len(index), rows)
            except Exception:             # numpy missing or singular: keep the read
                trial = None
                break
            trial, bad = {}, []
            for i, r in rects.items():
                a = round(solved[index[find((i, 0))]], 3)
                b = round(solved[index[find((i, 1))]], 3)
                if b - a < LEAST or abs(a - r[lo]) > SHIFT_MAX or abs(b - (r[lo] + r[size])) > SHIFT_MAX:
                    bad.append(i)
                trial[i] = (a, round(b - a, 3))
            # Never an overlap the read did not have (two rooms that touch only at a
            # corner do not face each other): the rooms that made it keep their read.
            after = {i: [trial[i][0], r[1], trial[i][1], r[3]] if axis == 0 else [r[0], trial[i][0], r[2], trial[i][1]]
                     for i, r in result.items()}
            for i, j in _overlapping(after) - _overlapping(result):
                bad.extend(k for k in (i, j) if k not in bad)
            if not bad:
                break
            for i in bad:
                (relaxed if written[i] and i not in relaxed else pinned).add(i)
            trial = None
        if trial is None:
            continue
        kept_read.update(i for i in relaxed if written[i])
        for i, (a, span) in trial.items():
            if abs(a - result[i][lo]) > 1e-3 or abs(span - result[i][size]) > 1e-3:
                shift_max = max(shift_max, abs(a - result[i][lo]), abs(a + span - result[i][lo] - result[i][size]))
                result[i][lo], result[i][size] = a, span
                moved.add(i)
    for i in moved:
        _set(rooms[i], result[i])
    if kept_read:
        notes.append("لم نأخذ المقاس المكتوب لهذه الغرف لأن ما رُسم حولها في الصورة لا يتسع له دون تحريك جدرانها "
                     "أكثر من %s م أو تداخلها مع جيرانها، فبقي المقروء؛ راجعها مقابل الأصل: %s."
                     % (_m(SHIFT_MAX), "، ".join("«%s» (المكتوب %s × %s م)" % (_name(rooms[i]), _m(said[i][0]), _m(said[i][1]))
                                                for i in sorted(kept_read)[:12])))
    if moved:
        notes.append("جعلنا كل جدار مشترك قُرئ مرتين (متداخلًا حتى %s م أو بفجوة حتى %s م) جدارًا واحدًا، مع إبقاء "
                     "الأبعاد المكتوبة على الرسم ما أمكن: تغيّر موضع أو مقاس %s، وأكبر تحريك لجدار %s م."
                     % (_m(overlap_tol), _m(gap_tol),
                        ar_count(len(moved), "غرفة واحدة", "غرفتين", "غرف", "غرفة"), _m(shift_max)))


def clamp_to_site(rooms, site, notes, tol=TOL):
    """A room read up to ``tol`` past the plot line ends at it."""
    if not (isinstance(site, dict) and _num(site.get("w")) and _num(site.get("d"))):
        return
    w, d = float(site["w"]), float(site["d"])
    moved = []
    for room in rooms:
        r = _rect(room)
        if r is None:
            continue
        x0, z0, x1, z1 = r[0], r[1], r[0] + r[2], r[1] + r[3]
        if x0 < 0 and x0 >= -tol:
            x0 = 0.0
        if z0 < 0 and z0 >= -tol:
            z0 = 0.0
        if w < x1 <= w + tol:
            x1 = w
        if d < z1 <= d + tol:
            z1 = d
        if not _same([x0, z0, x1 - x0, z1 - z0], r) and x1 - x0 >= LEAST and z1 - z0 >= LEAST:
            _set(room, [x0, z0, x1 - x0, z1 - z0])
            moved.append(_name(room))
    if moved:
        notes.append("انتهت عند حد الأرض غرفٌ قُرئت متجاوزة له بما لا يزيد على %s م: %s."
                     % (_m(tol), "، ".join("«%s»" % n for n in moved[:12])))


# What this module can mend; any other finding (a missing height, a bad level) is the review's.
GEOMETRY_CODES = frozenset({"ROOM_OVERLAP", "OUTSIDE_SITE", "ADDITIONAL_ISSUES_OMITTED"})


def consistent(building, level, cad=False):
    """The read's own rooms made consistent without guessing: site items out of
    the rooms (ground floor); then, only when the review would refuse the read
    (a read it admits is kept exactly as read), the written sizes, shared walls,
    the plot line and the rooms read as boxes. Each change is said in
    meta.assumptions under the floor's name. A DXF part keeps the file's
    rectangles (acs_plan_sources.snap_to_file): only site items move."""
    from acs_plan_review import _geometry
    notes = []
    for template, floor in _floors(building):
        if level == 0:
            lift_site(building, floor["rooms"], notes)
    try:
        admitted = not any(i.get("code") in GEOMETRY_CODES for i in _geometry(building)[0])
    except Exception:                     # a shape the review itself refuses: left to it
        admitted = True
    # A written size is clear between the wall faces; the rectangles are on the centrelines.
    wall = float(building["wall_t"]) if _num(building.get("wall_t")) and 0 < building["wall_t"] < 1 else 0.2
    for template, floor in _floors(building):
        rooms = floor["rooms"]
        if not cad and not admitted:
            written_scale(rooms, building.get("site"), notes, wall=wall)
            align_walls(rooms, notes, wall=wall)
            clamp_to_site(rooms, building.get("site"), notes)
            cut_boxes(rooms, notes)
    _disclose(building, level, notes)
    return notes


# ── the last read: a draft the owner corrects ───────────────────────────────
_CIRCULATION = re.compile(r"(?<![a-z])(?:corridor|hall(?:way)?|lobby|entrance|entry|foyer|circulation|passage|"
                          r"distribution|vestibule)(?![a-z])|ممر|موزع|مدخل|بهو|ردهه|دهليز|توزيع")


def _circulation(room):
    return bool(_CIRCULATION.search(" ".join(_norm(room.get(k)) for k in ("role", "name") if isinstance(room.get(k), str))))


def _trim(rect, block):
    """``rect`` cut back to its largest part outside ``block`` (None when no part
    of at least LEAST each way is left)."""
    x, z, w, d = rect
    bx, bz, bw, bd = block
    if _overlap(x, x + w, bx, bx + bw) <= 1e-6 or _overlap(z, z + d, bz, bz + bd) <= 1e-6:
        return rect
    parts = [[x, z, bx - x, d], [bx + bw, z, x + w - bx - bw, d], [x, z, w, bz - z], [x, bz + bd, w, z + d - bz - bd]]
    parts = [p for p in parts if p[2] >= LEAST and p[3] >= LEAST]
    return max(parts, key=lambda p: (p[2] * p[3], -p[0], -p[1])) if parts else None


def _yields(a, b, ra, rb, ia, ib):
    """Which of two overlapping rooms is cut back: a corridor (its read is a
    bounding box), else the room that holds the other (an L drawn as its box),
    else the larger, else the one read later."""
    ca, cb = _circulation(a), _circulation(b)
    if ca != cb:
        return 0 if ca else 1
    area_a, area_b = ra[2] * ra[3], rb[2] * rb[3]
    inter = max(0.0, _overlap(ra[0], ra[0] + ra[2], rb[0], rb[0] + rb[2])) * \
        max(0.0, _overlap(ra[1], ra[1] + ra[3], rb[1], rb[1] + rb[3]))
    if inter >= CONTAINED * min(area_a, area_b) and abs(area_a - area_b) > 1e-6:
        return 0 if area_a > area_b else 1
    if abs(area_a - area_b) > 1e-6:
        return 0 if area_a > area_b else 1
    return 0 if ia > ib else 1


def _box_pair(a, b, ra, rb):
    """An overlap that says which room is drawn as a bounding box: a corridor or
    hall over a room, or one room (nearly) inside the other."""
    if _circulation(a) != _circulation(b):
        return True
    inter = max(0.0, _overlap(ra[0], ra[0] + ra[2], rb[0], rb[0] + rb[2])) * \
        max(0.0, _overlap(ra[1], ra[1] + ra[3], rb[1], rb[1] + rb[3]))
    return inter >= CONTAINED * min(ra[2] * ra[3], rb[2] * rb[3])


def _cut_overlaps(rooms, cut, boxes_only):
    """Cut each overlap back on the room that yields (_yields) to its largest
    rectangle, the largest overlap first. ``boxes_only``: only the overlaps that
    say which room is a box (_box_pair); the others stay for a re-read. Returns
    False when an overlap cannot be cut (no part of either room would be left)."""
    skip = set()
    for _ in range(4 * len(rooms) * len(rooms) + 4):
        worst = None
        for i, a in enumerate(rooms):
            ra = _rect(a)
            for j in range(i + 1, len(rooms)):
                rb = _rect(rooms[j])
                ox = _overlap(ra[0], ra[0] + ra[2], rb[0], rb[0] + rb[2])
                oz = _overlap(ra[1], ra[1] + ra[3], rb[1], rb[1] + rb[3])
                if ox > 1e-7 and oz > 1e-7 and (i, j) not in skip and (worst is None or ox * oz > worst[0]) \
                        and (not boxes_only or _box_pair(a, rooms[j], ra, rb)):
                    worst = (ox * oz, i, j)
        if worst is None:
            return True
        _, i, j = worst
        pair = (rooms[i], rooms[j])
        first = _yields(rooms[i], rooms[j], _rect(rooms[i]), _rect(rooms[j]), i, j)
        for k in (first, 1 - first):
            room, other = pair[k], pair[1 - k]
            left = _trim(_rect(room), _rect(other))
            if left is not None:
                cut.setdefault(id(room), (room, _rect(room), []))[2].append(_name(other))
                _set(room, left)
                break
        else:
            if not boxes_only:
                return False
            skip.add((i, j))
    return False


def _openings_on_walls(rooms):
    """Doors and windows left on a part that was cut away are taken out, counted."""
    dropped = 0
    for room in rooms:
        r = _rect(room)
        for key in ("doors", "windows"):
            items = room.get(key)
            if not isinstance(items, list) or r is None:
                continue
            kept = []
            for item in items:
                span = r[2] if isinstance(item, dict) and item.get("edge") in ("N", "S") else r[3]
                width = item.get("width") if isinstance(item, dict) else None
                if isinstance(item, dict) and _num(item.get("offset")) and _num(width) and \
                        (item["offset"] - width / 2 < -0.05 or item["offset"] + width / 2 > span + 0.05):
                    dropped += 1
                    continue
                kept.append(item)
            room[key] = kept
    return dropped


def _cut_notes(cut, dropped):
    notes = []
    for room, before, against in cut.values():
        others = list(dict.fromkeys(n for n in against if n))
        why = []
        if others:
            why.append("تداخلت قراءتها مع %s تداخلًا لا يفسّره جدار مشترك (غالبًا شكلها في الرسم غير مستطيل)"
                       % "، ".join("«%s»" % n for n in others[:6]))
        if None in against:
            why.append("قُرئت متجاوزة حد الأرض")
        notes.append("«%s» %s، فأبقينا جزءها المستطيل الأكبر: من %s إلى %s. صحّحها في محرر الغرف مقابل الأصل."
                     % (_name(room), " و".join(why), _size(before), _size(_rect(room))))
    if dropped:
        notes.append("تُركت %d من الفتحات كانت على الأجزاء المقصوصة؛ أضفها بالتعديل إن كانت في ملفك." % dropped)
    return notes


def cut_boxes(rooms, notes):
    """A corridor or hall read as one box over its neighbours, or a room read as a
    box around another (an L-shaped room around its bathroom), keeps its largest
    rectangle: that overlap says which room is the box, so no re-read is spent on it.
    The part cut away is not silently dropped: the room is marked (mark_cut) and the
    review blocks approval until the owner sets it in the room editor."""
    if any(_rect(r) is None for r in rooms):
        return
    cut = {}
    _cut_overlaps(rooms, cut, boxes_only=True)
    if cut:
        notes.extend(_cut_notes(cut, _openings_on_walls(rooms)))
        for room, before, _ in cut.values():
            mark_cut(room, before, rooms)


# ── a room whose drawn shape is not its rectangle (review 2026-11-30, #2) ───
# An L-shaped living room (24.75 m²) was saved as its bounding box (33 m²) and
# could be approved: the reader's outline was dropped and nothing said so. The
# model has one rectangle per room, so such a room keeps a rectangle and carries
# acs_read_shape: the review blocks approval on it (SPACE_SHAPE_UNRESOLVED) until
# the owner sets its rectangle in the room editor (acs_plan_integrity.room_edit
# drops the mark) or changes it by chat. The draft is still saved for review.
SHAPE_KEY = "acs_read_shape"
SHAPE_CODE = "SPACE_SHAPE_UNRESOLVED"
SHAPE_TOL = 0.03          # share of the drawn area by which a room's rectangle may differ
SHAPE_POINTS = 64


def outline(value):
    """A drawn room outline [[x, z], ...] (3 to SHAPE_POINTS points, metres), or None."""
    if not isinstance(value, list) or not 3 <= len(value) <= SHAPE_POINTS:
        return None
    points = []
    for p in value:
        if not (isinstance(p, (list, tuple)) and len(p) == 2 and _num(p[0]) and _num(p[1])):
            return None
        points.append([round(float(p[0]), 3), round(float(p[1]), 3)])
    return points


def polygon_area(points):
    """Area of a simple polygon (shoelace), or None when it has none."""
    if not points:
        return None
    twice = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))
    area = abs(twice) / 2.0
    return area if area > 1e-6 else None


def read_shape(room):
    """The mark for a room the reader drew with an outline its rectangle does not
    match (by more than SHAPE_TOL of the drawn area), or None."""
    rect = _rect(room)
    points = outline(room.get("polygon") if room.get("polygon") is not None else room.get("outline"))
    area = polygon_area(points)
    if rect is None or area is None or abs(rect[2] * rect[3] - area) <= SHAPE_TOL * area:
        return None
    return {"reason": "NOT_RECTANGULAR", "area_m2": round(area, 2), "read_rect": [round(v, 3) for v in rect],
            "outline": points}


def mark_cut(room, before, rooms=()):
    """Mark a room cut back to its largest rectangle: the part cut away is the
    owner's to place (approval waits for it). ``lost_m2``: the box as read, less
    what is kept and what the other rooms hold of it. Keeps an outline already marked."""
    shape = dict(room[SHAPE_KEY]) if isinstance(room.get(SHAPE_KEY), dict) else {"reason": "CUT"}
    shape.setdefault("read_rect", [round(float(v), 3) for v in before])
    kept = _rect(room)
    if kept is not None:
        # Each side's overlap is clamped at 0: a room clear of the box holds none
        # of it, even where two negative spans would multiply to a positive area.
        held = sum(max(0.0, _overlap(before[0], before[0] + before[2], r[0], r[0] + r[2]))
                   * max(0.0, _overlap(before[1], before[1] + before[3], r[1], r[1] + r[3]))
                   for r in (_rect(o) for o in rooms if o is not room) if r is not None)
        lost = before[2] * before[3] - kept[2] * kept[3] - held
        if lost > 0.01:
            shape["lost_m2"] = round(lost, 2)
    room[SHAPE_KEY] = shape


def shape_note(room):
    """The owner's note on a marked room (the read's notes and the review)."""
    shape = room.get(SHAPE_KEY)
    rect = _rect(room)
    if not isinstance(shape, dict) or rect is None:
        return None
    read = shape.get("read_rect") if isinstance(shape.get("read_rect"), list) and len(shape["read_rect"]) == 4 \
        and all(_num(v) for v in shape["read_rect"]) else None
    kept = "%s (%s م²)" % (_size(rect), _m(rect[2] * rect[3]))
    if _num(shape.get("area_m2")):
        text = "«%s» شكلها في المخطط الأصلي غير مستطيل: مساحتها المرسومة %s م²، والمستطيل المحفوظ لها %s" % (
            _name(room), _m(shape["area_m2"]), kept)
    else:
        text = "«%s» قُرئت مستطيلًا %s يتداخل مع جيرانها (غالبًا شكلها في الرسم غير مستطيل)، فحُفظ منها %s" % (
            _name(room), _size(read) if read else "أكبر", kept)
        if _num(shape.get("lost_m2")):
            text += " ولم يُنقل الباقي (%s م²)" % _m(shape["lost_m2"])
    return text + ". لا تُعتمد النسخة حتى تحدّد مستطيلها في محرر الغرف أو تعدّلها بالمحادثة."


def shape_findings(model):
    """Blocking review findings: one per room marked acs_read_shape, on every level
    it stands on. A transcription keeps them blocking: the drawn area is not saved."""
    out = []
    floors = model.get("floors") if isinstance(model, dict) else None
    for template, floor in (floors.items() if isinstance(floors, dict) else ()):
        rooms = floor.get("rooms") if isinstance(floor, dict) else None
        for room in rooms if isinstance(rooms, list) else ():
            if not isinstance(room, dict) or not isinstance(room.get(SHAPE_KEY), dict):
                continue
            text = shape_note(room)
            if text:
                out.append({"code": SHAPE_CODE, "severity": "error", "room_ref": [template, room.get("id")],
                            "message": "[%s/%s] %s" % (template, room.get("id"), text)})
            if len(out) >= 32:
                return out
    return out


def settle(building, level):
    """The last allowed read, still inconsistent, kept as a draft: each overlap no
    shared wall explains is cut back on the room drawn as a box, each room past
    the plot line cut at it, each cut named for the owner to correct in the room
    editor. Returns the notes, or None when the reading cannot be made consistent
    (a room left with no part, a floor with no room)."""
    notes, cut, dropped = [], {}, 0
    site = building.get("site")
    w, d = (float(site["w"]), float(site["d"])) if isinstance(site, dict) and _num(site.get("w")) and _num(site.get("d")) else (None, None)
    for template, floor in _floors(building):
        rooms = floor["rooms"]
        if any(_rect(r) is None for r in rooms) or not rooms:
            return None
        if w is not None:
            for room in rooms:
                r = _rect(room)
                x0, z0 = max(0.0, r[0]), max(0.0, r[1])
                x1, z1 = min(w, r[0] + r[2]), min(d, r[1] + r[3])
                if x1 - x0 < LEAST or z1 - z0 < LEAST:
                    return None
                if not _same([x0, z0, x1 - x0, z1 - z0], r):
                    cut.setdefault(id(room), (room, r, []))[2].append(None)
                    _set(room, [x0, z0, x1 - x0, z1 - z0])
        if not _cut_overlaps(rooms, cut, boxes_only=False):
            return None
        dropped += _openings_on_walls(rooms)
        for room, before, _ in cut.values():
            if any(room is r for r in rooms):
                mark_cut(room, before, rooms)
    notes = _cut_notes(cut, dropped)
    if cut:
        notes.insert(0, "هذه القراءة مسودة تحتاج تصحيحك: بقي فيها بعد إعادة القراءة تداخل لا يفسّره جدار مشترك، "
                        "فحفظناها مقصوصة بدل ألا تُحفظ نسخة.")
    _disclose(building, level, notes)
    return notes


# ── shared ──────────────────────────────────────────────────────────────────
FLOOR_NAMES = ("الدور الأرضي", "الدور الأول", "الدور الثاني", "الدور الثالث", "الدور الرابع", "الدور الخامس")


def _floors(building):
    floors = building.get("floors")
    for template, floor in (floors.items() if isinstance(floors, dict) else ()):
        if isinstance(floor, dict) and isinstance(floor.get("rooms"), list):
            yield template, floor


def _disclose(building, level, notes):
    if not notes:
        return
    meta = building.get("meta")
    if not isinstance(meta, dict):
        building["meta"] = meta = {}
    said = meta.get("assumptions")
    if not isinstance(said, list):
        meta["assumptions"] = said = []
    where = (FLOOR_NAMES[level] if 0 <= level < len(FLOOR_NAMES) else "الدور %d" % level) + ": "
    for text in notes:
        if where + text not in said:
            said.append(where + text)
