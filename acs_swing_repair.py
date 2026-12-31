"""Consider a new draft's default interior swing only where a drawn leaf hits an item.

No opening moves. Both records of a shared opening must agree. Local free-space
tests are drafting heuristics, not a determination of code or accessibility.
"""
from collections import Counter
from copy import deepcopy
import re

import acs_designer_draw as draw
import acs_storey_geometry as SG
from acs_layout_repair import (_approach, _blocks_line, _clear_routes, _footprints, _overlap,
                               _protected, _scan, analyze_layout)
from acs_room_shape import has_shape
from acs_storey_names import said_name

# Only ordinary ancillary rooms opening back into an occupied room, never circulation.
_SMALL = {"closet", "storage", "store", "dressing", "wardrobe", "pantry", "laundry", "bathroom", "wc",
          "toilet", "ensuite"}
_INTO = {"bedroom", "living", "living_room", "family", "dining", "office", "kitchen", "study"}
_DIRECTION = re.compile(
    r"مفصل|اتجاه فتح|اتجاه (?:الباب|الأبواب|الابواب)|جهة فتح|يفتح|تفتح|فتح الباب|فتح باب|فتح الأبواب|"
    r"فتح الابواب|للداخل|للخارج|سحاب|(?:أبق|ابق|احتفظ|ممنوع التعديل).{0,35}(?:باب|أبواب|ابواب)|"
    r"لا تغير.*(?:باب|أبواب|ابواب)|door.{0,40}(?:opens?|swings?|inward|outward|direction|left|right)|"
    r"hinge|swing|open.{0,20}door|(?:preserve|keep|lock|inward|outward|left.hand|right.hand).{0,30}door", re.I)
_SPECIAL = re.compile(r"exit|escape|fire|emergency|entry|entrance|main|stair|lift|external|outside|egress|outdoor|outer|"
                      r"طوار|مخرج|مدخل|رئيسي|حريق|خارجي|درج|مصعد|هروب|مفصل|يفتح", re.I)


def _ordinary(door):
    return (door.get("id") and not _protected(door) and not SG.is_emergency_exit(door)
            and not any(k in door for k in ("hinge", "handing", "direction", "swing", "opens_into",
                                           "fire_rating", "exit", "emergency", "exterior", "leaf", SG.SAME_DOOR))
            and all(str(door.get(k) or "").lower() in ("", "door", "single", "hinged", "interior")
                    for k in ("kind", "type"))
            and not any(_SPECIAL.search(str(door.get(k) or "")) for k in ("name", "label", "id")))


def _unique(items, ident):
    matches = [i for i in items if i.get("id") == ident]
    return matches[0] if len(matches) == 1 else None


def _band(o, side, thickness, depth, extra=0):
    """Rectangle along the opening from the inner wall face into the chosen room."""
    a, width = o["a"] - extra, o["w"] + 2*extra
    start = o["fixed"] + side * thickness/2 - (depth if side < 0 else 0)
    return (a, start, width, depth) if o["axis"] == "x" else (start, a, depth, width)


def _free_span(o, band, boxes):
    """Longest unobstructed straight strip through the old side of the opening."""
    i = 0 if o["axis"] == "x" else 1
    spans = sorted((b[i], b[i] + b[i + 2]) for b in boxes if _overlap(band, b))
    best, start = 0., o["a"]
    for a, b in spans:
        best, start = max(best, a - start), max(start, b)
    return max(best, o["b"] - start)


def _candidate(floor, o, originals):
    s = o["swing"]
    if (not s or s["basis"] != "DRAFTING_DEFAULT" or s["style"] != "single" or s["outward"] is not None
            or not .75 <= o["w"] <= 1.2 or not all(_ordinary(d) for _, _, d in s["records"])):
        return None
    sides = SG.rooms_beside(floor.rooms, o["axis"], o["fixed"], o["a"], o["b"])
    if len(sides) != 2:
        return None
    old, new = sides[s["side"]], sides[-s["side"]]
    if (old.get("role") not in _SMALL or new.get("role") not in _INTO or old.get("unit_id") != new.get("unit_id")
            or s["into"] != old.get("id") or len({r.get("id") for r, _, _ in s["records"]}) != len(s["records"])):
        return None
    if any(r not in (old, new) for r, _, _ in s["records"]):
        return None
    t = floor.d.t
    # Draw deduplicates two records at almost the same centre. A discrepant
    # twin must not be mistaken for a door listed on only one side.
    pair = [_unique(originals, r["id"]) for r in (old, new)]
    if not all(pair):
        return None
    shared = [p for p in SG.door_swings(pair, False, t, floor.index)
              if p["axis"] == o["axis"] and abs(p["fixed"] - o["fixed"]) < draw.TOL
              and min(p["b"], o["b"]) - max(p["a"], o["a"]) > draw.TOL]
    if len(shared) != 1 or len(shared[0]["records"]) != len(s["records"]):
        return None
    for side, room in sides.items():
        if (not room.get("id") or _protected(room) or has_shape(room) or SG.stair_room(room)
                or SG._rank(room, False, floor.index) <= 0 or "floor_level" in room
                or any(room.get(k) for k in ("equipment", "docks", "stations", "lanes", "racks", "columns", "core_id"))
                or any(not isinstance(p, dict) or p.get("type") == "column" for p in room.get("points") or [])
                or any(_overlap(room["rect"], r["rect"], -draw.TOL) for r in floor.rooms if r is not room)):
            return None
        items, complete = _footprints(floor, room)
        if not complete:
            return None
        boxes = [box for _, _, box in items]
        receiving = room is new
        band = _band(o, side, t, o["w"] + .05 if receiving else .8, .04 if receiving else 0)
        x, z, w, d = room["rect"]
        bx, bz, bw, bd = band
        if min(bx-x, bz-z, x+w-bx-bw, z+d-bz-bd) < t/2 - draw.TOL:
            return None
        if not receiving:
            clear = _free_span(o, band, boxes)
            if clear + draw.TOL < max(.75, .8 * o["w"]):
                return None
            continue
        # Reserve the whole leaf square plus margin. No new walk obstruction
        # or overlap with even a sliding panel, passage or another door's sweep.
        others = [p for p in floor.openings if p is not o and _overlap(room["rect"], _approach(p, t, {}), .05)]
        if (any(_overlap(band, b) for b in boxes)
                or any(_overlap(band, _approach(p, t, {})) or draw.crosses_swing(band, p, t) for p in others)
                or any(_blocks_line(band, line) for line in _clear_routes(room, others, boxes))):
            return None
    return new, round(clear, 3)


def _signature(floor, skip):
    """A local change must not make ACS redirect a neighbouring door."""
    return [(p["axis"], p["fixed"], p["a"], p["b"], p["style"], draw.door_leaves(p))
            for p in floor.openings if (p["room"].get("id"), p["item"].get("id")) != skip]


def _review(model):
    from acs_validate import review_building
    issues, _, notes = review_building(deepcopy(model))
    return Counter(map(str, issues)), Counter(map(str, notes))


def _attempt(model, template, floor, o, new, clear, hits):
    trial = deepcopy(model)
    for room, _, door in o["swing"]["records"]:
        original = _unique(trial["floors"][template]["rooms"], room["id"])
        record = _unique(original["doors"], door["id"]) if original else None
        if (not record or not _ordinary(record)
                or any(door.get(k) != record.get(k) for k in ("offset", "width", "w", "height", "edge"))
                or not SG.state_default_side(record, new["id"])):
            return None
    design = draw.Design(deepcopy(trial))
    changed = design.floor({"template": template, "index": floor.index})
    ref = o["room"]["id"], o["item"]["id"]
    revised = [p for p in changed.openings if (p["room"].get("id"), p["item"].get("id")) == ref]
    if (changed.skipped or len(revised) != 1 or revised[0]["swing"]["into"] != new["id"]
            or _signature(floor, ref) != _signature(changed, ref)):
        return None
    remaining = analyze_layout(trial)
    if len(remaining) >= len(hits) or any(h not in hits for h in remaining):
        return None
    if any(after - before for before, after in zip(_review(model), _review(trial))):
        return None
    old = next(r for r in floor.rooms if r.get("id") == o["swing"]["into"])
    move = dict(template=template, level=floor.index, room=ref[0], door=ref[1],
                before=o["swing"]["into"], after=new["id"], free_span_m=clear,
                text=("صار باب «%s» يُفتح نحو «%s»، فلا يصطدم بالأثاث. موضعه وعرضه كما هما، ويبقى للمرور أمام "
                      "الأثاث %.2f م." % (said_name(old), said_name(new), clear)))
    return trial, move, remaining


def repair_swings(building, brief="", *, is_new=False):
    """Explicitly opt in only during new draft generation, after furniture repair."""
    model = deepcopy(building)
    moves = []
    scans = list(_scan(model))
    hits = [h for *_, group in scans for h in group]
    before = len(hits)
    meta = model.get("meta") or {}
    levels = model.get("levels") or []
    frozen = {l.get("template") or l.get("id") for l in levels if _protected(l)}
    counts = Counter(l.get("template") or l.get("id") for l in levels)
    eligible = (is_new is True and not _protected(model) and not _protected(meta) and not meta.get("acs_plan_source")
                and meta.get("acs_item_anchor") == "centre" and not _DIRECTION.search(brief or ""))
    tried = set()
    while eligible and hits and len(tried) < 12:
        accepted = None
        for template, floor, _, _, _, group in scans:
            if (floor.skipped or floor.d.industrial or template in frozen or counts[template] > 1
                    or _protected(model["floors"][template])):
                continue
            refs = {(h["door_room"], h["door"]) for h in group}
            for o in floor.openings:
                ref = o["room"].get("id"), o["item"].get("id")
                key = (template, *ref)
                if ref not in refs or key in tried or o["kind"] != "door" or len(tried) >= 12:
                    continue
                tried.add(key)
                candidate = _candidate(floor, o, model["floors"][template]["rooms"])
                if candidate:
                    accepted = _attempt(model, template, floor, o, *candidate, hits)
                    if accepted:
                        break
            if accepted:
                break
        if not accepted:
            break
        model, move, hits = accepted
        moves.append(move)
        scans = list(_scan(model))
    return dict(building=model, moves=moves, before=before, after=len(hits), remaining=hits)
