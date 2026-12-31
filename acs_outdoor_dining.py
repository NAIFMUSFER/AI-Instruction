"""Reconcile outdoor dining with the kitchen view on fresh, single-level drafts.

Only resolve a plain, unoccupied kitchen garden drawn over a dining terrace.
Preserve its planted area and a view, and never move the terrace, heat source,
openings or fixed plantings. Dimensions here bound search, not code compliance.
"""

import math
import re
from copy import deepcopy

from acs_brief_check import plain
from acs_orchard import _HEAT, _gap, _geometry, _within
from acs_self_heal import stamp
from acs_service_privacy import _bounded

_REQUEST = re.compile(
    r"طاول[هة].{0,22}خارجي.{0,20}قريب.{0,26}مطبخ.{0,15}شوا|"
    r"outdoor dining table.{0,20}(?:close|near).{0,24}kitchen.{0,20}(?:grill|barbecue)"
)
_GARDEN = re.compile(r"حديقه.{0,16}(?:مطبخ|اعشاب)|(?:kitchen|herb) garden")
_NO = re.compile(
    r"دون|لا |ما ابي|ما نبي|الغ|ليس|بدون|ثابت|حافظ|ابق |محدد|مقاس|موقع|مكان|اترك|ابعاد|لاصق|جنب|شمال|جنوب|شرق|غرب|"
    r"\d|\b(?:no|not|without|leave|keep|never|fixed|don't|locked|position|preserve|existing)\b"
)
_EPS = 1e-6


def _requested(text):
    if not isinstance(text, str) or len(text) > 32768:
        return False
    found = 0
    for line in re.split(r"[.؛;!؟?\n]", plain(text)):
        if _GARDEN.search(line) or re.search(
            r"(?:لا |دون |عدم |احتفظ |فقط |واحده|ثابت|حديقت|مقاس|تقسيم|only|single|keep|split|fixed|move|dimension).{0,24}(?:زراع|حديق|garden|planting)|(?:حديقه|garden).{0,18}(?:واحده|فقط|ثابته|only|fixed)",
            line,
        ):
            return False
        if re.search(r"لا (?:تحرك|تنقل|تعدل|تغير)|\b(?:do not|don't|never) (?:move|change)", line):
            return False
        if _REQUEST.search(line):
            if _NO.search(line):
                return False
            found += 1
        elif re.search(
            r"طاول.{0,20}خارج|الطاوله|كرسي|كراسي|جلسه الطعام|outdoor table|chairs?|terrace|patio", line
        ) and _NO.search(line):
            return False
    return found == 1


def _over(a, b):
    return all(min(a[k] + a[k + 2], b[k] + b[k + 2]) > max(a[k], b[k]) + _EPS for k in (0, 1))


def _strip(kitchen, win, apron=False):
    side, offset, width = win["edge"], win["offset"], win["width"]
    normal = int(side in ("N", "S"))
    axis = 1 - normal
    if (
        side not in ("E", "W", "N", "S")
        or not 0.4 <= width <= 4
        or not width / 2 <= offset <= kitchen[axis + 2] - width / 2
    ):
        return
    strip = [0.0, 0.0, 0.4, 0.4]
    span = width + 0.5 if apron else max(0.75, width * 0.8)
    strip[axis] = kitchen[axis] + offset - span / 2
    strip[axis + 2] = span
    strip[normal] = kitchen[normal] + (kitchen[normal + 2] + 0.25 if side in ("E", "S") else -0.65)
    return [round(v, 5) for v in strip]


def _replant(garden, kitchen, patio, others, buildings, doors, land):
    # Search near the kitchen, in decimetre widths, at corners of available
    # bays. The second bed retains the area left over after the window strip.
    free = [r["rect"] for r in others]
    heat = [r["rect"] for r in others if r["kind"] in _HEAT]
    if any(_over(garden, rect) for rect in free + buildings):
        return
    free.extend([patio, *doors])
    obstacles = [
        (x - 0.13999, z - 0.13999, x + w + 0.13999, z + d + 0.13999) for x, z, w, d in buildings + free
    ]

    def fits(r):
        x, z, w, d = r
        return (
            _within(r, land)
            and not any(x < c and x + w > a and z < e and z + d > b for a, b, c, e in obstacles)
            and all(_gap(r, q) >= 3.0 - _EPS for q in heat)
        )

    area = garden[2] * garden[3]
    kr = kitchen["rect"]
    if not 2 <= area <= 30 or len(kitchen.get("windows", [])) > 4:
        return
    margin = 0.2
    options = []
    for win in kitchen.get("windows", []):
        strip = _strip(kr, win)
        if not strip or not fits(strip):
            continue
        rest = area - strip[2] * strip[3]
        if rest < 1:
            continue
        # Test edges in the kitchen's immediate vicinity only. Do not fill an
        # unmarked, narrow passage between a door and the other side of a bay.
        bounds = []
        for axis in range(2):
            spans = [(f[axis], f[axis] + f[axis + 2]) for f in free + buildings]
            lo, hi = kr[axis] - 5, kr[axis] + kr[axis + 2] + 5
            left = sorted({round(b + margin, 5) for a, b in spans if lo <= b <= hi})
            right = sorted({round(a - margin, 5) for a, b in spans if lo <= a <= hi})
            bounds.append((left[:3] + left[-3:], right[:3] + right[-3:]))
        for w in range(10, min(61, math.floor(rest * 10) + 1)):
            width, depth = w / 10, math.ceil(rest * 10000 / (w / 10) - 1e-6) / 10000
            if depth > 6.5 or max(width, depth) > 4 * min(width, depth):
                continue
            xs, zs = [a + [b0 - dim for b0 in b] for (a, b), dim in zip(bounds, (width, depth))]
            for x in xs:
                for z in zs:
                    r = [round(x, 5), round(z, 5), width, depth]
                    if _gap(r, kr) > 4 or _over(r, kr) or _gap(r, strip) < 0.2 or not fits(r):
                        continue
                    distance = math.hypot(
                        *(r[k] - garden[k] + (r[k + 2] - garden[k + 2]) / 2 for k in (0, 1))
                    )
                    if distance <= 12:
                        options.append((distance + _gap(r, kr), strip, r))
        if options:
            return min(options)[1:]


def _resolve(model):
    site = model["site"]
    rows = site["features"]
    geometry = _geometry(model, site)
    if not geometry or len(rows) >= 200:
        return
    rooms, buildings, land = geometry
    openings = sum(len(r.get(key, [])) for r in rooms for key in ("doors", "windows"))
    if openings > 128 or any(r.get("openings") or r.get("docks") for r in rooms):
        return
    if any(f.get("rotation") or f.get("angle") or f.get("polygon") for f in rows):
        return
    # Ambiguous multiple furnishing groups or destinations are left alone.
    (kitchen,) = [r for r in rooms if r.get("role") == "kitchen"]
    (grill,) = [r for r in rows if r["kind"] in ("grill", "barbecue", "bbq")]
    (table,) = [r for r in rows if r["kind"] == "dining"]
    (patio,) = [
        r for r in rows if r["kind"] in ("terrace", "deck", "patio") and _within(table["rect"], r["rect"])
    ]
    base = patio["rect"]
    chairs = [r for r in rows if r["kind"] == "chair" and _within(r["rect"], base)]
    (garden,) = [
        r
        for r in rows
        if r["kind"] == "garden" and _GARDEN.search(plain(r.get("name"))) and _over(base, r["rect"])
    ]
    group = [table] + chairs
    if (
        not 2 <= len(chairs) <= 12
        or set(garden) - {"kind", "id", "rect", "name"}
        or any(f.get("shape", "rect") not in ("rectangle", "rect") for f in group + [patio])
        or any(not r.get("id") for r in group + [garden])
        or len({r["id"] for r in rows}) != len(rows)
        or any(_gap(c["rect"], table["rect"]) > 0.6 for c in chairs)
        or any(_over(a["rect"], b["rect"]) for i, a in enumerate(group) for b in group[:i])
    ):
        return
    others = [
        f
        for f in rows
        if f not in group + [patio, garden] and not (f["kind"] == "canopy" and f["rect"] == base)
    ]
    if any(_over(base, f["rect"]) for f in others) or any(_over(base, b) for b in buildings):
        return
    delta = []
    for a in (0, 1):
        left = min(r["rect"][a] for r in group) - base[a]
        right = base[a] + base[a + 2] - max(r["rect"][a] + r["rect"][a + 2] for r in group)
        delta.append(round((right - left) / 2, 5) if min(left, right) < 0.6 else 0)
        if min(left + delta[a], right - delta[a]) < 0.6 - _EPS:
            return
    if not 0 < math.hypot(*delta) <= 0.75:
        return

    def shift(q):
        return [round(q[k] + delta[k], 5) for k in (0, 1)] + list(q[2:])

    if any(
        _gap(shift(table["rect"]), dest["rect"]) >= _gap(table["rect"], dest["rect"]) - _EPS
        for dest in (grill, kitchen)
    ):
        return
    if any(_gap(shift(c["rect"]), f["rect"]) < 3 for c in group for f in rows if f["kind"] in _HEAT):
        return
    # Reserve all door approaches. Decline an edit near another room's
    # window as its outlook may have depended on the original planting.
    doors = []
    for room in rooms:
        for layer in ("windows", "doors"):
            for p in room.get(layer, []):
                r = _strip(room["rect"], p, apron=True)
                if not r:
                    return
                if layer == "doors":
                    doors.append([r[0] - 1, r[1] - 1, r[2] + 2, r[3] + 2])
                elif room is not kitchen and _gap(r, garden["rect"]) <= 4:
                    return
    if any(_over(shift(f["rect"]), r) for f in group for r in doors):
        return
    beds = _replant(garden["rect"], kitchen, base, others, buildings, doors, land)
    if beds:
        return group, shift, garden, beds


def repair(model, brief):
    """Apply only as a single operation. Never leave a chair or planting out."""
    try:
        if not isinstance(model, dict) or not _requested(brief) or not _bounded(model):
            return model
        result = deepcopy(model)
        choice = _resolve(result)
        if not choice:
            return model
        group, shift, garden, (strip, remainder) = choice
        rows = result["site"]["features"]
        key = "kitchen_window_bed"
        if any(s["id"] == key for s in rows):
            return model
        extra = {"id": key, "name": "شريط زراعي عند نافذة المطبخ", "kind": "garden", "rect": strip}
        table = group[0]
        # One line for each thing done, not one for each chair: the planting, then the seating.
        log = [
            {
                "step": "outdoor_dining",
                "status": "applied",
                "kind": "shifted",
                "item": item["id"],
                "room": item["name"],
                "rule": "فصل الجلسة عن الزراعة",
                "before": item["rect"],
                "after": rect[:],
                "text": text,
            }
            for item, rect, text in (
                (
                    garden,
                    remainder,
                    "أُبعدت الزراعة عن جلسة الطعام الخارجية، وقُسمت مساحتها نفسها بين شريط عند نافذة المطبخ وحوض "
                    "قريب. راجع المسافات حولها في الموقع.",
                ),
                (
                    table,
                    shift(table["rect"]),
                    "نُقلت طاولة الطعام الخارجية مع كراسيها نحو المطبخ والشواء، ليتساوى الفراغ خلف الكراسي.",
                ),
            )
        ]
        garden["rect"] = remainder
        for item in group:
            item["rect"] = shift(item["rect"])
        rows.append(extra)
        return stamp(result, log)
    except (ValueError, KeyError, IndexError, TypeError, AttributeError, ArithmeticError, RecursionError):
        return model
