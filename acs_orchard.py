"""Group fruit and vegetable planting in fresh, explicitly mixed gardens.

The footprint includes a tree's drawn crown. Use whole rectangles, never a
partial overlap or a label change. Distances here are drafting limits in m,
not horticultural, accessibility or fire-safety certifications.
"""
from copy import deepcopy
from itertools import islice
import math
import re

from acs_brief_check import plain
from acs_geometry_contract import open_air
from acs_plot_rules import wall_half
from acs_site_features import _rect, plot_size


_GARDEN = re.compile(r"حديقه|بستان|مزرعه|\b(?:garden|orchard|farm)\b")
_BEDS = re.compile(r"احواض|حوض|\b(?:planters?|beds?)\b")
_VEG = re.compile(r"خضر(?:وات|اوات|ه)?\b|خضار|\b(?:veggie|vegetable|crop)s?\b")
_OTHER_BEDS = re.compile(r"ورد|ازها?ر|زينه|اسماك|سمك|مياه|سباح|\b(?:flowers?|roses?|ornamental|fish|pool)\b")
_FRUIT = re.compile(r"مثمر|فواكه|فاكهه|ليمون|رمان|برتقال|مانجو|تفاح|\bتين\b|\b(?:fruit|lemon|apple|orange|fig|mango|pomegranate)s?\b")
_ALL = re.compile(r"\b(?:كل|جميع|كافه|معا|حوضين|حوضان|ثلاثه|ثلاث|اربعه|all|both|every|two|three|four|together)\b")
_FIXED = re.compile(
    r"\d|\bو?بلا\b|ما ?(?:ابي|ابغي|نبي|نبغي)|\b(?:don|doesn|wouldn)['’]t\b|ثابت|ثبت|مقاس|ابعاد|موقع|موضع|محدد"
    r"|احتفظ|ابق |منفصل|مستقل|خارج|بعيد|محاذ|بجوار|بجانب|قرب|اتجاه"
    r"|شمال|جنوب|شرق|غرب|احداث|دون|الغ|ممنوع|من غير|مكان|عند |خلف |امام|يمين|يسار|متوازي|مقابل|ملاصق"
    r"|\b(?:no|not|without|never|optional|if|or|keep|preserve|fixed|lock|existing|instead|separate|outside|"
    r"by|near|beside|next to|behind|between|at|along|north|south|east|west|move|rotate|position)\b")
_PLANTS = {"tree", "fruit_tree", "planter", "raised_bed", "vegetable_bed"}
_GARDENS = {"garden", "farm", "orchard"}
_BARRIERS = {"path", "walkway", "footpath", "walk", "paving", "paved_path", "driveway", "road",
             "wall", "screen", "fence", "pool_fence", "gate", "pool", "pool_door"}
_HEAT = {"fire", "fire_pit", "firepit", "fireplace", "grill", "bbq", "barbecue", "oven"}
_EPS = 1e-6


def _requested(text):
    from acs_spatial_intent import _NEG, _OPTION
    request = False
    for c in re.split(r"[؛;.!؟?\n]", plain(text)):
        fruit, bed = _FRUIT.search(c), _BEDS.search(c)
        garden = _GARDEN.search(c)
        tree = re.search(r"اشجار|شجره|\btrees?\b", c)
        if not (fruit or bed or garden or tree):
            continue
        if (tree or bed) and _NEG.search(c):
            return False
        together = (garden and fruit and bed and re.search(
            r"فيها|بها|بداخلها|ضمن|تضم|تحتوي|مع |في (?:ال)?(?:حديقه|بستان)|\b(?:with|in|inside|containing|includes?)\b", c))
        if fruit or (bed and _VEG.search(c)) or together or re.search(
                r"لا (?:تنقل|تحرك|تغير)|احتفظ|ثابت|موقع|مقاس|ابعاد|\d|\b(?:keep|preserve|fixed|move|lock)\b", c):
            if _NEG.search(c) or _OPTION.search(c) or _FIXED.search(c):
                return False
        if together:
            if request or len(c) > 240 or len(_GARDEN.findall(c)) != 1 or _OTHER_BEDS.search(c):
                return False
            request = True
    return request


def _within(a, b):
    return all(b[k]-_EPS <= a[k] and a[k]+a[k+2] <= b[k]+b[k+2]+_EPS for k in (0, 1))


def _gap(a, b):
    return math.hypot(*(max(0, a[k]-b[k]-b[k+2], b[k]-a[k]-a[k+2]) for k in (0, 1)))


def _cover(a, b, margin=0.):
    start = [min(a[k], b[k]-margin) for k in (0, 1)]
    return [round(q, 6) for q in start + [max(a[k]+a[k+2], b[k]+b[k+2]+margin)-start[k] for k in (0, 1)]]


def _axis(k, host, span, centre, plants):
    lo, hi = host[k]+.15, host[k]+host[k+2]-span-.15
    values = {lo, hi, (lo+hi)/2, centre-span/2}
    for p in plants:
        values.update((p[k]-span-.4, p[k]+p[k+2]+.4))
    return sorted({round(v, 6) for v in values})


def _fits(rows, host_index, moving, buildings, land, rotate=False):
    host, src = rows[host_index]["rect"], rows[moving]["rect"]
    plants, obstacles, barriers, heat = [], list(buildings), list(buildings), []
    for i, f in enumerate(rows):
        if i in (host_index, moving):
            continue
        r, kind = f["rect"], f["kind"]
        if kind in _PLANTS and _within(r, host):
            plants.append(r)
        else:
            obstacles.append(r)
        if kind in _BARRIERS:
            barriers.append(r)
        if kind in _HEAT:
            heat.append(r)
    if len(plants) > 12 or not _within(host, land):
        return
    centre = [src[k]+src[k+2]/2 for k in (0, 1)]
    sizes = [src[2:]]
    if rotate and src[2] != src[3]:
        sizes.append(src[2:][::-1])
    for w, d in sizes:
        for x in _axis(0, host, w, centre[0], plants):
            for z in _axis(1, host, d, centre[1], plants):
                target = [x, z, w, d]
                travel = math.hypot(x+w/2-centre[0], z+d/2-centre[1])
                if travel > (7 if rotate else 3) or any(_gap(target, p) < .4-_EPS for p in plants):
                    continue
                extent = _cover(host, target, .15)
                growth = extent[2]*extent[3] - host[2]*host[3]
                # Extend at most one edge. Do not swallow a walkway, a seating
                # area or unrelated planting in the newly enclosed ground.
                if (sum(abs(a-b) > _EPS for a, b in zip(extent[2:], host[2:])) > 1
                        or max(extent[k]-host[k] for k in (2, 3)) > 1.5+_EPS
                        or growth > host[2]*host[3]*.5+_EPS or not _within(extent, land)
                        or any(_gap(extent, r) < .05-_EPS for r in obstacles)
                        or any(_gap(target, h) < max(3, 0 if rotate else _gap(src, h))-_EPS for h in heat)):
                    continue
                sweep = _cover(src, target)
                if any(_gap(sweep, b) <= _EPS for b in barriers):
                    continue
                yield growth, travel, moving, target, extent


def _geometry(model, site):
    from acs_layout_repair import _protected
    features = site["features"]
    size = plot_size(site)
    if (not isinstance(features, list) or not 0 < len(features) <= 200 or not size
            or not isinstance(model.get("meta", {}), dict)
            or len(model["levels"]) > 32 or any(site.get(k) for k in (
                "objects", "obstacles", "walls", "barriers", "ramps", "paths", "garden", "gardens",
                "pools", "gates", "shrubs", "utilities", "points", "trees",
                "polygon", "outline", "buildings", "setbacks"))
            or any(not _rect(f["rect"]) or f.get("polygon") or not _within(f["rect"], [0, 0, *size])
                   for f in features)):
        return
    meta = model.get("meta") or {}
    levels = [l for l in model["levels"] if l.get("kind") != "roof"]
    if len(levels) != 1 or levels[0].get("index", 0) != 0:
        return
    floor = model["floors"][levels[0]["template"]]
    rooms = floor["rooms"]
    if (len(rooms) > 200 or meta.get("acs_plan_source") or not isinstance(meta.get("repairs", []), list) or
            any(_protected(x) for x in (model, meta, site, levels[0], floor, *rooms, *features))):
        return
    buildings = []
    for room in rooms:
        if not _rect(room["rect"]) or room.get("bays") or room.get("chamfers") or room.get("polygon"):
            return
        x, z, w, d = room["rect"]
        h = 0 if open_air(room) else wall_half(model, room)
        buildings.append([x-h, z-h, w+2*h, d+2*h])
    width, depth = plot_size(site)
    setbacks = site.get("setbacks_m", {})
    if set(setbacks) - set("WENS"):
        return
    west, east, north, south = (setbacks.get(side, 0) for side in "WENS")
    if any(isinstance(n, bool) or not math.isfinite(n) or n < 0 for n in (west, east, north, south)):
        return
    land = [west, north, width-west-east, depth-north-south]
    return rooms, buildings, land


def _changes(model, site, features, brief):
    bounds = _geometry(model, site)
    if not bounds:
        return
    _, buildings, land = bounds
    rows = [f.copy() for f in features]
    meta = model.get("meta") or {}
    features = [(i, f["kind"], plain(f.get("name"))) for i, f in enumerate(rows)]
    gardens = [i for i, k, _ in features if k in _GARDENS]
    beds = [i for i, k, n in features if k == "vegetable_bed" or k in ("planter", "raised_bed") and _VEG.search(n)]
    fruit = [i for i, k, n in features if k == "fruit_tree" or k == "tree" and _FRUIT.search(n)]
    if not (gardens and 0 < len(beds) <= 8 and 0 < len(fruit) <= 4):
        return
    rects = [f["rect"] for f in rows]
    containers = {p: [g for g in gardens if _within(rects[p], rects[g])] for p in beds + fruit}
    crops = {g for b in beds for g in containers[b]}
    if len(crops) != 1 or any(len(containers[b]) != 1 for b in beds):
        return
    host = next(iter(crops))
    others = {g for t in fruit for g in containers[t] if g != host}
    if any(len(containers[t]) > 1 for t in fruit) or len(others) > 1:
        return
    if others:
        # Two named plots already planted. Keep the trees in their orchard,
        # and keep at least one bed in the original vegetable plot.
        orchard = next(iter(others))
        if (len(beds) < 2 or not all(containers[t] == [orchard] for t in fruit)
                or any(_ALL.search(c) and _BEDS.search(c) for c in re.split(r"[؛;.!؟?\n]", plain(brief)))
                or not (rows[orchard]["kind"] == "orchard" or re.search(r"بستان|orchard", features[orchard][2]))
                or _gap(rects[host], rects[orchard]) > 3.5):
            return
        host = orchard
        fit = min((fit for b in beds for fit in _fits(rows, host, b, buildings, land, rotate=True)), default=None)
        if not fit:
            return
        _, _, b, target, extent = fit
        rows[b]["rect"], rows[host]["rect"] = target, extent
    else:
        outside = [t for t in fruit if not containers[t]]
        if not outside or any(_gap(rects[t], rects[host]) > 1.5 for t in outside):
            return
        for t in outside:
            fit = min(_fits(rows, host, t, buildings, land), default=None)
            if not fit:
                return
            _, _, _, rows[t]["rect"], rows[host]["rect"] = fit
    pinned = {r["feature_id"] for r in meta.get("outdoor_sizes", [])}
    for i in [*crops, host, *beds, *fruit]:
        f = rows[i]
        if (not isinstance(f.get("id"), str) or not f["id"].strip() or f["id"] in pinned
                or sum(other.get("id") == f["id"] for other in rows) != 1
                or any(k in f for k in ("width", "length", "span", "size", "x", "z", "w", "d",
                                          "edge", "rotation", "orientation", "angle", "callout", "dimensions"))
                or f.get("shape") not in (None, "rect", "rectangle", "circle")
                or (f.get("shape") == "circle" and i not in fruit)):
            return
    final = rows[host]["rect"]
    expanded = [abs(final[k]-rects[host][k]) for k in (2, 3)]
    if (rects[host][2]*rects[host][3]*1.5+_EPS < final[2]*final[3]
            or min(expanded) > _EPS or max(expanded) > 1.5+_EPS
            or not all(_within(rows[t]["rect"], final) for t in fruit)):
        return
    return rows


def repair(model, brief):
    """Return a disclosed copy only for an unambiguous, bounded planting fix."""
    from acs_self_heal import stamp
    try:
        if not isinstance(brief, str) or len(brief) > 64000 or not _requested(brief):
            return model
        site = model["site"]
        features = site["features"]
        rows = _changes(model, site, features, brief)
        if not rows:
            return model
        result, log = deepcopy(model), []
        for a, b, out in zip(features, rows, result["site"]["features"]):
            if a["rect"] == b["rect"]:
                continue
            out["rect"] = b["rect"]
            label = a.get("name") or "عنصر زراعي"
            action = "وسّعت حدود" if a["kind"] in _GARDENS else "نقلت"
            rotated = " ودوّرته ربع دورة" if a["kind"] in _PLANTS and a["rect"][2:] != b["rect"][2:] else ""
            caution = ""
            if a["kind"] in _PLANTS:
                gaps = [_gap(b["rect"], r["rect"]) for r in rows if r["kind"] in _HEAT]
                if gaps:
                    caution = f" يبعد أقرب مصدر حرارة مرسوم {min(gaps):.2f} م عن الحافة. يلزم التحقق من الخلوص."
            log.append(dict(step="planting", kind="shifted", status="applied", item=a["id"], room=label,
                            rule="جمع أحواض الخضروات والأشجار المثمرة", before=a["rect"][:], after=b["rect"][:],
                            text=f"{action} «{label}»{rotated} لجمع الخضروات والأشجار المثمرة في حديقة واحدة.{caution}"))
        return stamp(result, log) if log else model
    except (KeyError, IndexError, ValueError, TypeError, AttributeError, ArithmeticError):
        return model


_SHRUB = re.compile(r"(?<!ت)شجير|سياج (?:نباتي|اخضر)|سور (?:نباتي|اخضر)|shrub|hedge|(?<![a-z])bush(?:es)?(?![a-z])")
_EDGE = re.compile(r"(?:علي|حول|عند|بمحاذاه|بجانب|بطول|ب) (?:ال)?(?:اطراف|حدود (?:ال)?ارض|محيط (?:ال)?ارض|سور (?:ال)?ارض)"
                   r"|\b(?:along|on|at|around) (?:the )?(?:(?:plot|property|site) )?(?:edges?|perimeter|boundary)\b")


def _perimeter_requested(brief):
    from acs_spatial_intent import _NEG, _OPTION
    found = False
    for c in re.split(r"[؛;.!؟?\n]", plain(brief)):
        if found and re.search(r"الغ(?:ها|يها| ذلك)|احذفها|تراجعت|ما ?(?:ابي|ابغي|نبي|نبغي)ها|لا اريدها"
                               r"|\b(?:cancel|remove|omit|forget|skip) (?:it|them|that)|never mind", c):
            return False
        if not _SHRUB.search(c):
            if re.search(r"زراع|تشجير|نبات|planting|vegetation", c) and (
                    _NEG.search(c) or _ALL.search(c) and _FIXED.search(c)
                    or re.search(r"احتفظ|لا تغير|دون|بدون|الغ|ممنوع|فقط|\b(?:cancel|no|not|never|omit|without|only|keep)\b", c)):
                return False
            continue
        edge = _EDGE.search(c)
        shrub = re.search(r"شجيرات|\b(?:shrubs|bushes)\b", c)
        if (found or not edge or not shrub or len(c) > 220 or abs(edge.start()-shrub.start()) > 55
                or _NEG.search(c) or _OPTION.search(c) or _FIXED.search(_EDGE.sub("", c))
                or _ALL.search(c) or re.search(r"\b(?:cancel|remove|omit|change|only|except|single|few|five|six|seven|eight|nine|ten)\b"
                                               r"|بدل|فقط|الا |احذف|عدد|صف|متر|خمس|ست |سبع|ثمان|تسع|عشر|سياج|سور اخضر", c)):
            return False
        found = True
    return found


def _axes(rooms, views, size):
    # Reserve the entire opening projection to the plot edge, even if a
    # second wall might screen it, and the plan envelope of each view.
    for r in rooms:
        rect = r["rect"]
        for layer in ("doors", "windows", "openings"):
            for p in r.get(layer) or []:
                side, offset, width = p["edge"], p["offset"], p["width"]
                if side not in ("N", "S", "W", "E") or not math.isfinite(offset+width) or width <= 0:
                    raise ValueError("opening")
                outward = 0 if side in ("W", "E") else 1
                across = 1-outward
                start = rect[across]+offset-width/2
                box = [0., 0., 0., 0.]
                box[across], box[across+2] = start, width
                if side in ("W", "N"):
                    box[outward+2] = rect[outward]
                else:
                    box[outward] = rect[outward]+rect[outward+2]
                    box[outward+2] = size[outward]-box[outward]
                yield box
    for v in views:
        a, b = v["camera"], v["target"]
        if not all(math.isfinite(n) for n in (*a, *b)):
            raise ValueError("view")
        yield [min(a[0], b[0]), min(a[2], b[2]), abs(a[0]-b[0]), abs(a[2]-b[2])]


def _strips(rect, size):
    # A short, low strip inside existing green space, inset from the edge.
    for axis in (0, 1):
        cross = 1-axis
        free = rect[cross+2]-5
        if free < 0 or rect[axis+2] < 1.5:
            continue
        for end in (False, True):
            edge = rect[axis]+(rect[axis+2]-1.25 if end else .25)
            distance = size[axis]-edge-1 if end else edge
            if distance < .6 or distance > 2:
                continue
            steps = max(1, min(32, math.ceil(free/.35)))
            for n in range(steps+1):
                box = [0., 0., 1., 1.]
                box[axis] = round(edge, 2)
                box[cross] = round(rect[cross]+.25+free*n/steps, 2)
                box[cross+2] = 4.5
                yield box


def repair_perimeter(model, brief):
    """Add one shrub strip, never a hedge, a guessed count or new garden ground."""
    from acs_self_heal import stamp
    try:
        if not isinstance(brief, str) or len(brief) > 64000 or not _perimeter_requested(brief):
            return model
        site, meta = model["site"], model.get("meta") or {}
        bounds = _geometry(model, site)
        if not bounds or any(x.get(key) for x in (site, meta) for key in (
                "measured", "survey", "view_axes", "planting_schedule", "planting_count", "locked_features")):
            return model
        rows = site["features"]
        if len(rows) >= 200 or any(f.get("shrubs") or f.get("hedge") or _SHRUB.search(
                " ".join(plain(f.get(k)) for k in ("id", "kind", "name", "role", "type", "use", "label")))
                for f in rows):
            return model
        rooms, buildings, land = bounds
        size = plot_size(site)
        axes = list(islice(_axes(rooms, meta.get("views", []), size), 501))
        beds = [g for g in rows if g["kind"] == "garden"]
        if len(axes) > 500 or len(beds) > 24:
            return model
        # These are keep-clear buffers for candidate rejection only.
        clear = {k: 5. for k in _HEAT}
        clear.update({k: 1.5 for k in ("gate", "driveway", "tank", "utility", "pump", "generator", "pool")})
        fixed = {a["feature_id"] for a in meta.get("outdoor_sizes", [])}
        for g in beds:
            if (not g.get("id") or g["id"] in fixed or g.get("shape") not in (None, "rect", "rectangle")
                    or any(k in g for k in ("trees", "count", "width", "size", "callout", "measured"))
                    or re.search(r"لعب|لجلوس|جلس|زراعي|خضار|بستان|مسبح|نشاط|ملعب|play|court|orchard|vegetable|pool|seating",
                                 plain(g.get("name")))):
                continue
            for box in _strips(g["rect"], size):
                if (not _within(box, land) or min(box[0], box[1], size[0]-box[0]-box[2], size[1]-box[1]-box[3]) < .6
                        or any(_gap(box, r) < 1.5 for r in buildings)
                        or any(_gap(box, a) < .5 for a in axes)
                        or any(_gap(box, f["rect"]) < clear.get(f["kind"], .6) for f in rows if f is not g)):
                    continue
                item = dict(id="perimeter_shrubs", name="شجيرات طرفية", kind="shrub", rect=box)
                result = deepcopy(model)
                result["site"]["features"].append(item)
                return stamp(result, [dict(step="planting", kind="shifted", status="applied", item=item["id"],
                                           room=item["name"], rule="شجيرات على الأطراف", before=None, after=box[:],
                                           text="أضفت شريط شجيرات داخل الحديقة الطرفية بعيدًا عن الممرات. العدد توضيحي.")])
    except (KeyError, IndexError, ValueError, TypeError, AttributeError, ArithmeticError):
        pass
    return model
