"""Basic life-safety checks on an ACS building (standard library only).

Audit 2026-11-29 (ENG-01/02): the designer's sandbox had no exit check, and
sample designs that «passed every ACS check» had one stair at four storeys,
two stairs 10.8 m apart on a 38.8 m floor diagonal, and a 148 m2 showroom with
one door. These checks catch those defects. They are a floor, not a code review:
an accredited engineer still checks every design against SBC 201/801.

Rules (IBC 2015 as adopted by SBC 201; values in metres):
- Exits per storey (1006.3.2): a residential storey above the third (the fourth
  storey above grade and higher), and any non-residential storey above grade
  with more than 49 occupants (business 9.3 m2 per person gross), needs two
  stairs. Basements and roofs are not counted as storeys above grade.
- Exit separation (1007.1.1): two stairs' doors at least 1/3 of the storey's
  diagonal apart (sprinklered building assumed; 1/2 without sprinklers).
- Stair fit: the stair room holds a U-stair for the floor height (risers at
  most 196 mm residential / 178 mm other, treads at least 254 / 279 mm, flights
  at least 0.914 / 1.118 m wide, one intermediate landing).
- Room exits (1006.2.1): a non-residential room with more than 49 occupants
  (assembly or retail roles at 2.79 m2 per person net) needs two doors.

check(building) -> list of {"code", "level", "room", "blocking", "ar"}.
"""
from __future__ import annotations

import math

STAIR_ROLES = ("stairs", "stair")
NOT_OCCUPIED = ("stairs", "stair", "elevator", "lift", "shaft", "roof_deck", "void", "duct")
CROWD_ROLES = ("showroom", "shop", "retail", "hall", "assembly", "majlis_hall", "waiting", "prayer",
               "mosque", "classroom", "restaurant", "cafe", "auditorium", "multipurpose")
RESIDENTIAL = ("residential", "villa", "apartment", "apartments", "house")
SPRINKLER_FRACTION = 1.0 / 3.0


def _rect(room):
    r = room.get("rect") if isinstance(room, dict) else None
    if isinstance(r, (list, tuple)) and len(r) == 4 and all(isinstance(v, (int, float)) for v in r):
        return [float(v) for v in r]
    return None


def _door_points(room):
    rect = _rect(room)
    if rect is None:
        return []
    x, z, w, d = rect
    out = []
    for door in room.get("doors") or []:
        if not isinstance(door, dict):
            continue
        c = float(door.get("offset", 0) or 0) + float(door.get("width", 0.9) or 0.9) / 2
        p = {"N": (x + c, z), "S": (x + c, z + d), "W": (x, z + c), "E": (x + w, z + c)}.get(door.get("edge"))
        if p:
            out.append(p)
    if not out:      # a stair room without a declared door: its centre stands in
        out.append((x + w / 2, z + d / 2))
    return out


EXIT_TO = ("corridor", "lobby", "stair", "hall", "entrance", "foyer", "circulation", "outside")


def _exit_doors(room, roles):
    """Doors that lead out (outside, a corridor, lobby or stair), not into a
    store room or a WC: a showroom's three doors were one exit (audit ENG-02)."""
    count = 0
    for door in room.get("doors") or []:
        if not isinstance(door, dict) or door.get("kind") == "window":
            continue
        target = str(door.get("to") or "")
        if not target and isinstance(door.get("pair"), str):
            target = roles.get(door["pair"].split("/", 1)[0], "")
        else:
            target = roles.get(target, target)
        if any(k in target for k in EXIT_TO):
            count += 1
    return count


def _residential(building):
    kind = str(((building.get("meta") or {}).get("type")) or building.get("type") or "").lower()
    return any(k in kind for k in RESIDENTIAL)


def _storeys(building):
    """Occupied storeys above grade, in order, with their rooms."""
    floors = building.get("floors") or {}
    out = []
    for level in building.get("levels") or []:
        if not isinstance(level, dict) or level.get("kind") in ("roof", "basement"):
            continue
        index = level.get("index")
        if not isinstance(index, int) or index < 0:
            continue
        rooms = (floors.get(level.get("template")) or {}).get("rooms") or []
        out.append((index, level.get("id") or level.get("template"), [r for r in rooms if _rect(r)]))
    return sorted(out, key=lambda s: s[0])


def _stair_fits(rect, floor_height, residential):
    rmax, tmin, wmin = (0.196, 0.254, 0.914) if residential else (0.178, 0.279, 1.118)
    length, width = max(rect[2], rect[3]), min(rect[2], rect[3])
    risers = math.ceil(floor_height / rmax)
    flight = (width - 0.1) / 2
    treads = math.ceil((risers - 1) / 2)
    return flight >= wmin - 1e-6 and length >= treads * tmin + flight - 1e-6


def check(building, sprinklered=True):
    if not isinstance(building, dict):
        return []
    residential = _residential(building)
    floor_height = float(building.get("floor_height") or 3.2)
    fraction = SPRINKLER_FRACTION if sprinklered else 0.5
    findings = []

    def add(code, level, room, blocking, ar):
        findings.append({"code": code, "level": level, "room": room, "blocking": blocking, "ar": ar})

    for index, level_id, rooms in _storeys(building):
        stairs = [r for r in rooms if r.get("role") in STAIR_ROLES]
        occupied = [r for r in rooms if r.get("role") not in NOT_OCCUPIED]
        area = sum(_rect(r)[2] * _rect(r)[3] for r in occupied)
        above_grade = index >= 1
        if above_grade:
            if residential:
                need = 2 if index >= 3 else 1          # the 4th storey above grade and higher
                why = "دور سكني فوق الثالث"
            else:
                need = 2 if area / 9.3 > 49 else 1
                why = "دور يتجاوز ٤٩ شخصًا (%.0f م² ÷ ٩٫٣)" % area
            if len(stairs) < need:
                add("EXIT_COUNT", level_id, None, True,
                    "%s يحتاج مخرجين (درجين منفصلين) وفيه %d فقط." % (why, len(stairs)))
        if len(stairs) >= 2:
            xs = [p for r in occupied for p in (_rect(r)[0], _rect(r)[0] + _rect(r)[2])]
            zs = [p for r in occupied for p in (_rect(r)[1], _rect(r)[1] + _rect(r)[3])]
            if xs and zs:
                diagonal = math.hypot(max(xs) - min(xs), max(zs) - min(zs))
                best = max(min(math.dist(a, b) for a in _door_points(s1) for b in _door_points(s2))
                           for i, s1 in enumerate(stairs) for s2 in stairs[i + 1:])
                if best < fraction * diagonal - 1e-6:
                    add("EXIT_SEPARATION", level_id, None, True,
                        "الدرجان متقاربان: %.1f م بين بابيهما، والمطلوب %.1f م على الأقل (ثلث قطر الدور %.1f م، بافتراض مرشات)."
                        % (best, fraction * diagonal, diagonal))
        for stair in stairs:
            if not _stair_fits(_rect(stair), floor_height, residential):
                add("STAIR_FIT", level_id, stair.get("id"), True,
                    "غرفة الدرج %s (%.1f×%.1f م) لا تتسع لدرج بقلبتين لارتفاع دور %.2f م."
                    % (stair.get("id"), _rect(stair)[2], _rect(stair)[3], floor_height))
        if not residential:
            roles = {r.get("id"): str(r.get("role") or "") for r in rooms}
            for room in occupied:
                role = str(room.get("role") or "")
                if not any(k in role for k in CROWD_ROLES):
                    continue
                people = _rect(room)[2] * _rect(room)[3] / 2.79
                if people > 49 and _exit_doors(room, roles) < 2:
                    add("ROOM_EXITS", level_id, room.get("id"), True,
                        "%s تتسع لنحو %d شخصًا وتحتاج بابين، وفيها باب واحد." % (room.get("id"), int(people)))
    return findings


def apartment_parking(units):
    """Stalls MOMAH requires for apartments (اشتراطات المباني السكنية 2024): 1.5 per flat."""
    return math.ceil(1.5 * max(0, int(units)))


def summary_ar(findings):
    return ["تنبيه سلامة: " + f["ar"] for f in findings if f.get("blocking")]
