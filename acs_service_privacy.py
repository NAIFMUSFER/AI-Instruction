"""Explicit service screening in a flat ground-floor draft.

Sample plan segments, not views through windows or a 3D visibility guarantee.
Only bridge a small seam between two named screens. Do not design another
wall, close a route or count planting, a fence or a label as an opaque screen.
"""
from copy import deepcopy
import math
import re

from acs_brief_check import plain
from acs_geometry_contract import open_air
from acs_plot_rules import wall_half
from acs_site_features import _rect, measured_site_form, plot_size

_SERVICE = re.compile(r"خدمات|خدمه|حاويات|نفايات|مخلفات|\b(?:services?|utilities|bins?|refuse|waste)\b")
_HIDE = re.compile(r"محجوب|حجب|مخفي|اخفاء|\bاستر\b|ساتر|سواتر|مستور|\b(?:hide|hidden|screen(?:s|ed|ing)?)\b")
_SEAT = re.compile(r"جلس(?:ات|ه)|طعام خارجي|\b(?:seating|sitting|patio|outdoor dining)\b")
_DENY = re.compile(r"\b(?:و?لا|ب?دون|غير|الغي|الغاء|ما ابي|ما ابغي|no|not|without|never|remove|don't)\b")
_NO_EDIT = re.compile(r"لا\s+ت(?:حرك|نقل|عدل|غير|غلق|سد|مدد)|دون\s+(?:تعديل|تغيير)|كما\s+ه[يو]|"
                      r"\b(?:do not|don't|never)\s+(?:change|edit|move|extend|close|modify)\b")
_LOCK = re.compile(r"ثابت|طول|مقاس|عرض|فتحه|فجوه|مفتوح|اترك|تعد[يل]|تغير|تغيير|حافظ|متر|\d|"
                   r"\b(?:gap|opening|length|fixed|preserve|keep|lock|open)\b")
_SEAT_KINDS = ("deck", "patio", "terrace", "seating", "paving", "pergola", "gazebo", "outdoor_dining")
_UTILITIES = re.compile(r"خدمات|حاويات|نفايات|معدات|مستودع.{0,50}حديق|"
                        r"\b(?:utility|services|service room|waste|refuse|bins?|equipment|plant room|garden store)\b")
_POROUS = re.compile(r"شفاف|زجاج|مفرغ|مثقب|شرائح|مشربي|شبك|glass|transparent|slat|perforat|lattice|mesh|openwork")
_ERRORS = (KeyError, IndexError, ValueError, TypeError, AttributeError, ArithmeticError, RecursionError)


def _intent(brief):
    if not isinstance(brief, str) or len(brief) > 32768:
        return False, True
    wanted = fixed = False
    for phrase in re.split(r"[\n.؛;!?؟]", plain(brief)):
        fixed |= bool(_NO_EDIT.search(phrase))
        if not _HIDE.search(phrase):
            continue
        if _DENY.search(phrase) and not _NO_EDIT.search(phrase):
            if _SERVICE.search(phrase):
                return False, True
            fixed = True
        fixed |= bool(_LOCK.search(phrase))
        if len(phrase) <= 240 and _SERVICE.search(phrase) and _SEAT.search(phrase):
            wanted = True
    return wanted, fixed


def _height(item):
    form = measured_site_form(item)
    labels = [item.get(k, "") for k in ("name", "material", "style")]
    if (not form or form["site_form"] != "screen" or form["height_m"] < 1.8
            or item.get("opaque") is False or item.get("opacity", 1) != 1
            or any(item.get(k) for k in ("transparent", "openings", "gaps", "doors", "windows",
                                         "rotation", "angle", "elevation", "base", "y"))
            or any(not isinstance(label, str) or _POROUS.search(plain(label)) for label in labels)):
        return None
    return form["height_m"]


def _bounded(model):
    """Cap work even on direct calls outside the admission path, including deepcopy."""
    nodes, chars = 40000, 500000
    stack = [(model, 0)]
    while stack:
        item, depth = stack.pop()
        if depth > 32:
            return False
        if isinstance(item, (dict, list)):
            nodes -= len(item)
            if nodes < 0:
                return False
            children = item.values() if isinstance(item, dict) else item
            stack.extend((child, depth+1) for child in children)
        elif isinstance(item, str):
            chars -= len(item)
            if chars < 0:
                return False
        elif type(item) in (float, int):
            if not math.isfinite(item):
                return False
        elif item is not None and type(item) is not bool:
            return False
    return True


def _ground(model):
    if not isinstance(model, dict) or not _bounded(model):
        return
    levels = model.get("levels")
    site = model.get("site")
    floors = model.get("floors")
    if (not isinstance(levels, list) or len(levels) > 32 or not all(isinstance(v, dict) for v in levels)
            or not isinstance(floors, dict) or not isinstance(site, dict) or not plot_size(site)):
        return
    ground = [v for v in levels if v.get("kind") != "roof"]
    if len(ground) != 1 or ground[0].get("index") != 0 or not isinstance(ground[0].get("template"), str):
        return
    floor = floors.get(ground[0]["template"])
    rooms = floor.get("rooms") if isinstance(floor, dict) else None
    features = site.get("features", [])
    if (not isinstance(rooms, list) or len(rooms) > 256 or not isinstance(features, list) or len(features) > 200
            or not all(isinstance(v, dict) for v in rooms + features)):
        return
    for item in rooms + features:
        for key in ("name", "role", "kind", "style", "material", "type", "use"):
            text = item.get(key)
            if text is not None and (not isinstance(text, str) or len(text) > 512):
                return
    return ground[0], floor, rooms, features


def _samples(rect, steps, circular=False):
    # Sample inside the occupied zone, not directly on a wall centreline.
    x, z, w, d = rect
    inset = min(.10, w / 4, d / 4)
    for i in range(steps + 1):
        for j in range(steps + 1):
            if circular and (2*i/steps-1)**2 + (2*j/steps-1)**2 > 1:
                continue
            yield (x + inset + (w-2*inset)*i/steps, z + inset + (d-2*inset)*j/steps)


def _hits(a, b, rect):
    """Clip a segment to the two axis intervals. A single corner touch is inconclusive."""
    low, high = 0., 1.
    for i in (0, 1):
        delta = b[i] - a[i]
        start = rect[i] - a[i]
        end = start + rect[i + 2]
        if abs(delta) < 1e-9:
            if not start < 0 < end:
                return False
        else:
            t0, t1 = start / delta, end / delta
            low, high = max(low, min(t0, t1)), min(high, max(t0, t1))
            if high - low < 1e-9:
                return False
    return True


def _check(rooms, features):
    seats, targets, screens, other = {}, [], [], []
    for entry in features:
        if _height(entry):
            screens.append(entry["rect"])
        if entry.get("kind") in _SEAT_KINDS and _rect(entry.get("rect")):
            name = plain(entry.get("name"))
            if (_SEAT.search(name) or entry["kind"] == "seating") and not re.search(r"خاص|private|ممر|مسار|path", name):
                seats[tuple(entry["rect"])] = entry
    for room in rooms:
        rect = _rect(room.get("rect"))
        if not rect:
            return None
        name = plain(room.get("name"))
        if open_air(room):
            if _SEAT.search(name) and not re.search(r"خاص|private|ممر|مسار|path", name):
                seats.setdefault(tuple(rect), room)
        elif _UTILITIES.search(name) or room.get("role") in ("electrical", "utility", "service_room", "plant_room"):
            targets.append(rect)
        else:
            other.append(rect)
    pairs = len(seats)*len(targets)
    if not 0 < pairs <= 64 or pairs*25*9*(len(screens)+len(other)) > 400000 or len(screens) > 32:
        return None
    for seat, item in seats.items():
        for target in targets:
            for a in _samples(seat, 4, item.get("shape") == "circle"):
                for b in _samples(target, 2):
                    if not any(_hits(a, b, s) for s in screens) and not any(_hits(a, b, r) for r in other):
                        return True
    return False


def findings(model, brief):
    if not _intent(brief)[0]:
        return []
    try:
        ground = _ground(model)
        leak = _check(*ground[2:]) if ground else None
    except _ERRORS:
        leak = None
    if leak is False:
        return []
    message = ("قد يرى الجالس في الجلسات الخارجية غرف الخدمات، فالساتر المرسوم لا يحجبها كلها عنه. راجع موضع الساتر وطوله مع إبقاء ممر الصيانة سالكًا."
               if leak else "لم نستطع التحقق من حجب الخدمات عن الجلسات الخارجية. راجع في الرسم موضع الجلسات ومبنى الخدمات والساتر.")
    return [dict(code="SERVICE_PRIVACY", severity="advisory", message=message)]


def _join(a, b):
    """Extend the long axis up to the other screen's face, with full contact."""
    axis = int(a[3] > a[2])
    cross = 1-axis
    if a[axis+2] < 3*a[cross+2] or a[cross+2] > .4:
        return
    if a[cross] < b[cross]-1e-6 or a[cross]+a[cross+2] > b[cross]+b[cross+2]+1e-6:
        return
    start = b[axis]+b[axis+2]
    end = a[axis]+a[axis+2]
    gap = round(max(a[axis]-start, b[axis]-end), 6)
    if not .001 < gap <= .30:
        return
    joined = list(a)
    if a[axis] > start:
        joined[axis] = round(start, 6)
    joined[axis+2] = round(a[axis+2]+gap, 6)
    return joined


def _near(a, b, margin):
    return all(max(a[i], b[i]) < min(a[i]+a[i+2], b[i]+b[i+2])+margin for i in (0, 1))


def _clear(model, screens, others, rooms):
    size = plot_size(model["site"])
    for rect in screens:
        if any(rect[i] < .5 or rect[i]+rect[i+2] > size[i]-.5 for i in (0, 1)):
            return False
        for item in others:
            if not _rect(item.get("rect")) or item.get("angle") or item.get("rotation"):
                return False
            margin = 1.5 if re.search("door|gate|باب|بواب", plain(item.get("kind"))) else .05
            if _near(rect, item["rect"], margin):
                return False
        for room in rooms:
            if not _rect(room.get("rect")) or room.get("bays") or room.get("chamfers"):
                return False
            wall = 0 if open_air(room) else wall_half(model, room)
            if _near(rect, room["rect"], wall+.05):
                return False
            # Reserve the whole frontage on any wall with a door. Do not
            # depend on assumptions about the hinge or the swing direction.
            for door in room.get("doors") or []:
                if not isinstance(door, dict) or door.get("edge") not in ("N", "S", "E", "W"):
                    return False
                width = door.get("width", 1)
                if type(width) not in (float, int) or not 0 < width <= 5:
                    return False
                edge = door["edge"]
                side = int(edge in ("N", "S"))
                front = list(room["rect"])
                if edge in ("E", "S"):
                    front[side] += front[side+2]
                else:
                    front[side] -= max(1.2, width)
                front[side+2] = max(1.2, width)
                if _near(rect, front, wall+.05):
                    return False
    return True


def repair(model, brief):
    try:
        return _repair(model, brief)
    except _ERRORS:
        return model


def _repair(model, brief):
    wanted, fixed = _intent(brief)
    ground = _ground(model) if wanted and not fixed else None
    if not ground:
        return model
    level, floor, rooms, features = ground
    site, meta = model["site"], model.get("meta", {})
    from acs_layout_repair import _protected
    from acs_self_heal import stamp
    if (not isinstance(meta, dict) or meta.get("acs_plan_source")
            or any(_protected(x) or x.get("locked_features") for x in [model, meta, level, floor, site, *rooms])
            or any(site.get(k) for k in ("paths", "garden", "gates", "objects", "obstacles", "walls",
                                          "barriers", "ramps", "slopes", "steps"))):
        return model
    # A legacy wall is an outline in the renderer. Only a measured pair
    # explicitly named as service screens can become drawn solids.
    pair = []
    for i, feature in enumerate(features):
        name = plain(feature.get("name"))
        if feature.get("kind") not in ("screen", "privacy_screen", "wall") or not _SERVICE.search(name):
            continue
        if feature["kind"] == "wall" and not re.search("ساتر|حاجب|screen", name):
            return model
        if (_protected(feature) or not isinstance(feature.get("id"), str) or not feature["id"].strip()
                or not _height(dict(feature, kind="screen"))
                or set(feature) - {"id", "name", "kind", "rect", "shape", "material", "h", "height", "height_m"}):
            return model
        pair.append(i)
    if len(pair) != 2:
        return model
    sizes = meta.get("outdoor_sizes", [])
    if not isinstance(sizes, list):
        return model
    for i in pair:
        key = features[i]["id"]
        if (sum(f.get("id") == key for f in features) != 1 or any(
                not isinstance(row, dict) or row.get("feature_id") == key for row in sizes)):
            return model
    shown = list(features)
    for i in pair:
        if features[i]["kind"] == "wall":
            shown[i] = dict(features[i], kind="screen")
    if _height(shown[pair[0]]) != _height(shown[pair[1]]) or _check(rooms, shown) is not True:
        return model
    for i, j in (pair, pair[::-1]):
        joined = _join(shown[i]["rect"], shown[j]["rect"])
        if not joined or not _clear(model, [joined, shown[j]["rect"]],
                                    [f for n, f in enumerate(features) if n not in pair], rooms):
            continue
        proposed = list(shown)
        proposed[i] = dict(shown[i], rect=joined)
        if _check(rooms, proposed) is not False:
            continue
        result = deepcopy(model)
        rows = []
        extension_cm = round(100*sum(joined[k]-shown[i]["rect"][k] for k in (2, 3)), 2)
        for n in pair:
            if proposed[n] != features[n]:
                result["site"]["features"][n] = deepcopy(proposed[n])
                rows.append(dict(step="service_privacy", kind="changed", status="applied",
                                 rule="حجب الخدمات عن الجلسات الخارجية", room=features[n]["name"],
                                 before=list(features[n]["rect"]), after=list(proposed[n]["rect"]),
                                 from_kind=features[n]["kind"], to_kind=proposed[n]["kind"],
                                 text=(f"مُدّ ساتر الخدمات {extension_cm:g} سم حتى التقى بالساتر المجاور، فلم تبق بينهما فجوة يُرى منها." if n == i
                                       else "صار ساتر الخدمات يظهر في الرسم والمجسّم بالارتفاع المكتوب له.")))
        return stamp(result, rows)
    return model
