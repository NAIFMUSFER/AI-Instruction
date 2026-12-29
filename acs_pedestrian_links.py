"""Complete requested short, straight at-grade approaches in new site drafts.

Existing paths are the only sources.  A spur ends at one destination, never
joins unrelated path systems, and cannot become a source for a second spur.
Widths and reach are conservative editing limits, not an accessibility test.
"""
from copy import deepcopy
from math import sqrt
import re

from acs_brief_check import plain
from acs_geometry_contract import open_air, open_passage, wall_edges
from acs_plot_rules import wall_half
from acs_service_path import EPS, _collision, _frozen, _PATH, _SERVICE, _SIZE
from acs_site_features import _rect, plot_size
from acs_spatial_intent import _NEG, _OPTION


_WALK = re.compile(r"ممر|ممشي|مسار|رصيف|رصف|\b(?:paths?|footpaths?|walkways?|sidewalks?|pedestrian)\b")
_ROAD = re.compile(r"سيار|مركب|مواقف|موقف|مناور|توريد|صيان|شحن|drive|vehicle|parking|\bcar\b|truck|road")
_PUBLIC = re.compile(r"ضيوف|ضياف|مجلس|دخول|مدخل|استقبال|guest|entry|entrance|arrival|welcome|majlis")
_PRIVATE = re.compile(r"خاص|نوم|جناح|غرفه|private|bedroom|suite")
_SHARED = re.compile(r"ضيوف|ضيف|ضياف|مجلس|زوار|مشترك|مشاع|استقبال|بوابه|\b(?:ال)?عام\b"
                     r"|guest|visitor|shared|common|public|majlis|reception|gate")
_BED_ROLES = {"bedroom", "master_bedroom"}
_WISHES = {
    "all": r"(?:جميع|كل|كافه) (?:ال)?(?:مناطق|مبان|اقسام)|all (?:areas|buildings|zones)",
    "welcome": r"حديقه (?:ال)?(?:استقبال|مدخل)|(?:entry|welcome|entrance) garden",
    "sleep": r"نوم|اجنحه|جناح|bedroom|sleeping|suite",
    "change": r"تبديل|مغاسل المسبح|دوره مياه المسبح|حمام المسبح|changing|pool (?:bath|wc|toilet)",
    "court": r"ملعب|court|sports field",
    "play": r"العاب|لعب الاطفال|playground|play area",
    "orchard": r"حديقه زراعيه|بستان|مزرعه|orchard|farm|vegetable garden",
    "fruit": r"(?:ال)?اشجار (?:ال)?(?:مثمره|فاكهه|فواكه)|fruit[ -]trees?(?: garden)?",
    "seat": r"جلسه|جلسات|جلوس|تراس|seating|terrace|patio|fire ?pit",
}
_TERRACES = {"terrace", "deck", "patio", "seating"}
_PREFIX = "pedestrian_spur_"


def _requests(text):
    if not text or _SIZE.search(text):
        return set()
    requested = set()
    for c in re.split(r"[،,؛;.\n]", text):
        walk = _WALK.search(c)
        if not walk:
            continue
        # A visual screen or an outdoor-only route can qualify a positive request.
        c = re.split(r"وحاجز بصري|دون المرور داخل|without entering", c)[0]
        if _SERVICE.search(c) or _ROAD.search(c):
            continue
        if (_NEG.search(c) or _OPTION.search(c) or
                re.search(r"عرض|مقاس|ثابت|محدد|درج|منحدر|ابق |احتفظ|\d|\b(no|not|keep|if|or|optional|fixed|width|ramp|stairs|without)\b", c)):
            return set()
        # An earlier noun in a list need not be the destination of a later path.
        if not re.search(r"ربط|رتبط|وصول|متصل|يصل|تصل|connect|link|access", c):
            c = c[walk.start():]
        requested.update(k for k, pattern in _WISHES.items() if re.search(pattern, c))
    if "all" in requested:
        requested.update(k for k, pattern in _WISHES.items() if re.search(pattern, text))
    clauses = re.split(r"[؛;.\n]", text)
    if "fruit" in requested and any(
            re.search(_WISHES["fruit"], c) and
            (_OPTION.search(c) or _NEG.search(c) or re.search(r"\b(?:no|not|without|optional)\b", c))
            for c in clauses):
        requested.discard("fruit")
    private = False
    for c in clauses:
        if re.search(r"(?:جلسه|تراس).{0,18}خاص|private (?:terrace|patio)", c):
            if _OPTION.search(c) or _NEG.search(c) or re.search(r"\d|ثابت|ابق |احتفظ|مقاس|\b(?:no|keep|not|optional|fixed)\b", c):
                private = False
                break
            private |= bool(re.search(r"امام|عند|باب|door", c))
    if private and "sleep" in requested:
        requested.add("private")
    return requested


def _name(obj):
    return plain(obj.get("name") or obj.get("label") or "")


def _path(f):
    name = _name(f)
    return (f["kind"] in _PATH and (f["kind"] != "paving" or _WALK.search(name))
            and min(f["rect"][2:]) >= .9
            and not (_ROAD.search(name) or _SERVICE.search(name))
            and not str(f.get("id")).startswith(_PREFIX))


def _private_entries(paths, features, rooms):
    """A named bedroom landing is for that door only. Never open it to general circulation."""
    def words(label):
        return tuple(w.removeprefix("ال") for w in label.split())

    def dedicated(path):
        x, z, w, d = path["rect"]
        margin = [x-.02, z-.02, w+.04, d+.04]
        for f in features:
            if f is path or not _collision(f["rect"], margin):
                continue
            if _collision(f["rect"], path["rect"]) or f["kind"] in ("gate", "parking", "driveway", "road"):
                return False
            if f["kind"] in _PATH and (not _path(f) or _PUBLIC.search(_name(f)) or _SHARED.search(_name(f))):
                return False
        return True

    bedrooms = [(room, words(_name(room))) for room in rooms if room.get("role") in _BED_ROLES]
    entries = {}
    for p in paths:
        name = _name(p).strip()
        match = re.fullmatch(r"(?:ال)?مدخل (?:خاص )?(.+)|(?:private )?(?:entry|entrance) to (?:the )?(.+)"
                             r"|(?:private )?(.+) (?:entry|entrance)", name)
        if not match or _SHARED.search(name):
            continue
        target = words(next(group for group in match.groups() if group))
        # Require a room-specific qualifier. "Bedroom entrance" is ambiguous.
        if (not set(target).intersection(("جناح", "نوم", "suite", "bedroom"))
                or not set(target).difference(("جناح", "غرفه", "نوم", "خاص", "suite", "bedroom", "private"))):
            continue
        owners = [r for r, key in bedrooms if key[-len(target):] == target]
        if len(owners) != 1 or _SHARED.search(_name(owners[0])) or not dedicated(p):
            continue
        entries.setdefault(id(owners[0]), []).append(p)
    return {room: paths[0] for room, paths in entries.items() if len(paths) == 1}


def _private_floor(t, features):
    """A low, furnished seating area can be a patio. A seat itself cannot."""
    if t["kind"] != "seating":
        return True
    heights = [t[k] for k in ("h", "height", "height_m") if k in t]
    if (not heights or not all(type(h) in (int, float) and 0 <= h <= .1 and h == heights[0] for h in heights)
            or not re.search(_WISHES["seat"], _name(t))
            or re.search(r"مقعد|كرسي|كنبه|اريكه|bench|chair|sofa|couch", _name(t))):
        return False
    x, z, w, d = t["rect"]
    return any(f["kind"] in ("sofa", "chair", "armchair", "bench")
               and x <= a and z <= b and a+c <= x+w+EPS and b+e <= z+d+EPS
               for f in features for a, b, c, e in [f["rect"]])


def _destination(f):
    kind, name = f["kind"], _name(f)
    if _SERVICE.search(name) or _ROAD.search(name):
        return
    if kind == "garden" and re.search(r"استقبال|مدخل|welcome|entry|entrance", name):
        return "welcome"
    if kind in ("farm", "orchard") or (kind == "garden" and re.search(_WISHES["orchard"], name)):
        return "orchard"
    if kind == "garden" and re.fullmatch(r"(?:(?:ال)?(?:حديقه|منطقه) )?(?:" + _WISHES["fruit"] + ")", name):
        return "fruit"
    if kind in ("sports_court", "court", "sport_court"):
        return "court"
    if kind in ("playground", "play_area"):
        return "play"
    if kind in _TERRACES and not _PUBLIC.search(name):
        if re.search(r"خاص|private", name):
            return "private"
        if re.search(_WISHES["seat"], name):
            return "seat"


def _span(r, i):
    return r[i], r[i] + r[i+2]


def _strip(i, a, b, start, width):
    low, length = min(a, b), abs(b-a)
    v = [start, low, width, length] if i else [low, start, length, width]
    return [round(value, 6) for value in v]


def _touch(a, b):
    """Full-width contact across a common edge, not a corner."""
    for i in (0, 1):
        la, ha = _span(a, i)
        lb, hb = _span(b, i)
        if min(ha, hb)-max(la, lb) < -EPS:
            return False
    return max(min(a[i]+a[i+2], b[i]+b[i+2]) - max(a[i], b[i]) for i in (0, 1)) >= .9-EPS


def _separate(features, sources):
    """Butting a spur against a service or guest path also joins the networks."""
    allowed = {id(f) for f in sources}
    blocked = _PATH | {"driveway", "road", "parking", "pool", "pool_door"}
    return [[x-.02, z-.02, w+.04, d+.04] for f in features
            if f["kind"] in blocked and id(f) not in allowed for x, z, w, d in [f["rect"]]]


def _options(target, paths, solids, door=None):
    """Enumerate visible normal projections with a clear landing at both ends."""
    r = target["rect"]
    circle = target.get("shape") == "circle"
    for path in paths:
        p = path["rect"]
        for i, sign in ([(door[0], door[1])] if door else [(0, -1), (0, 1), (1, -1), (1, 1)]):
            j = 1-i
            face = _span(r, i)[sign > 0]
            edge = _span(p, i)[sign < 0]
            distance = (edge-face)*sign
            if not -EPS <= distance <= 2.5:
                continue
            a, b = _span(r, j)
            low, high = _span(p, j)
            if door:
                starts, width = [door[2]], door[3]
            else:
                width = .9
                left, right = max(a, low), min(b, high)-width
                if right < left-EPS:
                    continue
                # Prefer centre, then the edges, then gaps just beside obstructions.
                mid = (left+right)/2
                starts = [mid, left, right]
                gaps = {start for v in solids if v is not r and v is not p
                        for start in (v[j]-width-.02, v[j]+v[j+2]+.02) if left < start < right}
                starts.extend(sorted(gaps, key=lambda value: (abs(value-mid), value))[:16])
            for start in starts:
                if start < low-EPS or start+width > high+EPS:
                    continue
                end = face
                if circle:
                    radius = r[i+2]/2
                    offset = max(abs(start-(a+b)/2), abs(start+width-(a+b)/2))
                    if offset >= radius:
                        continue
                    # Reach the actual arc across the full strip, not its bounding box.
                    end -= sign*(radius-sqrt(radius**2-offset**2)+.03)
                # 2.5 m of open ground, plus up to half a metre at a curved edge.
                if abs(edge-end) > (3 if circle else 2.5):
                    continue
                inset = .1 if target.get("kind") in ("garden", "farm", "orchard") else .4
                check = _strip(i, end-(0 if door else inset)*sign, edge+.6*sign, start, width)
                if any(_collision(check, obstacle) for obstacle in solids if obstacle is not r and obstacle is not p):
                    continue
                yield abs(edge-end), _strip(i, end, edge, start, width), path
                break


def _door(room, solid, solids):
    if open_air(room) or len(room.get("doors", [])) > 12:
        return
    ports = []
    for d in room.get("doors", []):
        e = d["edge"]
        if _frozen(d) or e not in wall_edges(room) or open_passage(d) or not .8 <= d["width"] <= 1.5:
            continue
        i, sign = int(e in ("N", "S")), 1 if e in ("S", "E") else -1
        width = max(.9, d["width"])
        a, b = _span(room["rect"], 1-i)
        start = a + d["offset"] - width/2
        face = _span(solid, i)[sign > 0]
        test = _strip(i, face, face+.6*sign, start, width)
        if (a <= start <= b-width and
                not any(_collision(test, v) for v in solids if v is not solid)):
            ports.append((i, sign, start, width))
    if len(ports) == 1:
        return ports[0]


def _terrace(t, solid, door, path, solids, sizes):
    """Retile a short private landing without overlapping or losing paved area."""
    measures = ("width", "length", "size", "x", "z", "w", "d", "width_m", "depth_m", "span")
    if not _PRIVATE.search(_name(path)) or any(
            f.get("id") in sizes or f.get("shape", "rect") != "rect" or any(k in f for k in measures)
            for f in (path, t)):
        return
    i, sign, start, width = door
    j, r = 1-i, t["rect"]
    face = _span(solid, i)[sign > 0]
    if not -EPS <= sign*(_span(r, i)[sign < 0]-face) <= .15:
        return
    a, b = _span(r, j)
    if not (b <= start or a >= start+width):
        return
    landing = path["rect"]
    left, right = _span(landing, i)
    if not (0 <= r[i]-left <= .12+EPS and 0 <= right-r[i]-r[i+2] <= .12+EPS):
        return
    lo, hi = _span(landing, j)
    if b <= start:
        near, seam = b, min(hi-width, start+width/2)
        if not -EPS <= lo-b <= .6 or seam < start or seam < lo:
            return
        paving = _strip(j, seam, hi, left, right-left)
    else:
        near, seam = a, max(lo+width, start+width/2)
        if not -EPS <= a-hi <= .6 or seam > start+width or seam > hi:
            return
        paving = _strip(j, lo, seam, left, right-left)
    if abs(seam-near) > min(1.5, r[j+2]*.75) or r[i+2] < .9:
        return
    additions = [_strip(j, near, seam, left, right-left), _strip(i, left, r[i], a, b-a),
                 _strip(i, r[i]+r[i+2], right, a, b-a)]
    if any(_collision(add, v) for v in solids if v is not landing and v is not r for add in additions):
        return
    return _strip(j, min(seam, a), max(seam, b), left, right-left), paving


def _repair(model, brief):
    wants = _requests(plain(brief))
    site, meta = model.get("site") or {}, model.get("meta") or {}
    features, size = site.get("features"), plot_size(site)
    if (not wants or not size or not isinstance(features, list) or not 0 < len(features) < 200
            or meta.get("acs_plan_source") or (meta.get("acs_roof") or {}).get("occupied_floor")
            or any(site.get(k) for k in ("objects", "obstacles", "walls", "barriers", "ramps", "paths",
                                         "garden", "gardens", "pools", "gates", "ground_level_m", "roads"))
            or any(_frozen(x) for x in (model, meta, site, *features)) or len(model["levels"]) > 32):
        return model
    levels = [v for v in model["levels"] if v.get("kind") != "roof" or v.get("occupied_floor")]
    if len(levels) != 1 or levels[0].get("index") != 0 or levels[0].get("elevation"):
        return model
    floor = model["floors"][levels[0]["template"]]
    rooms = floor["rooms"]
    if _frozen(floor) or _frozen(levels[0]) or not 0 < len(rooms) <= 256:
        return model
    buildings = []
    for room in rooms:
        if (_frozen(room) or not _rect(room["rect"]) or room.get("bays") or room.get("chamfers")
                or room.get("floor_offset_m") or room.get("floor_level")):
            return model
        x, z, w, d = room["rect"]
        h = 0 if open_air(room) else wall_half(model, room)
        buildings.append([x-h, z-h, w+2*h, d+2*h])
    for f in features:
        r = _rect(f["rect"])
        if (not r or min(r[0], r[1], size[0]-r[0]-r[2], size[1]-r[1]-r[3]) < -EPS
                or str(f.get("id")).startswith(_PREFIX)
                or f.get("kind") in ("ramp", "steps", "stairs")
                or any(f.get(k) for k in ("elev", "level", "elevation", "slope", "level_m", "rotation"))
                or f.get("shape", "rect") not in ("rect", "rectangle", "circle")
                or (f.get("shape") == "circle" and abs(r[2]-r[3]) > EPS)):
            return model
    paths = [f for f in features if _path(f) and f.get("shape") != "circle"]
    if not 0 < len(paths) <= 48:
        return model
    solids = buildings + [f["rect"] for f in features]
    family = [p for p in paths if not _PUBLIC.search(_name(p))]
    common = [p for p in family if not _PRIVATE.search(_name(p))]
    entries = _private_entries(paths, features, rooms) if "sleep" in wants else {}
    gates = [f for f in features if f["kind"] == "gate" and re.search("مشاه|pedestrian", _name(f))
             and not (_SERVICE.search(_name(f)) or _ROAD.search(_name(f)))]
    entry = [p for p in paths if len(gates) == 1 and _touch(p["rect"], gates[0]["rect"])
             and not _PRIVATE.search(_name(p))]
    sizes = {v["feature_id"] for v in meta.get("outdoor_sizes", [])}
    areas = [(n, f) for n, f in enumerate(features) if _destination(f) in wants]
    if len(areas) > 24:
        return model
    new, edits = [], {}
    for room, solid in zip(rooms, buildings):
        bed = room.get("role") in _BED_ROLES
        if bed:
            if not wants.intersection(("sleep", "private")):
                continue
        elif ("change" not in wants or not re.search(r"مسبح|pool", _name(room))
              or not re.search(r"تبديل|دوره مياه|حمام|changing|locker|wc|toilet|bath", _name(room))):
            continue
        port = _door(room, solid, buildings)
        if not port:
            continue
        sources = family if bed else common
        if bed and id(room) in entries:
            i, sign = port[:2]
            face = _span(solid, i)[sign > 0]
            # The entrance exception is local to this threshold, never a
            # general shortcut across open ground to a distant entry path.
            approach = entries[id(room)]
            if -EPS <= sign*(_span(approach["rect"], i)[sign < 0]-face) <= .6:
                sources = family + [approach]
        option = min(_options(dict(rect=solid), sources, solids + _separate(features, sources), port),
                     key=lambda v: v[0], default=None)
        if not option:
            continue
        distance, strip, path = option
        if distance > EPS:
            if not bed or "sleep" in wants:
                new.append((room, strip))
                solids.append(strip)
        elif bed:
            decks = [(n, f) for n, f in areas if _destination(f) == "private"]
            if len(decks) == 1 and _private_floor(decks[0][1], features):
                n, t = decks[0]
                pair = _terrace(t, solid, port, path, solids + _separate(features, sources), sizes)
                if pair and not edits:
                    edits[n], edits[features.index(path)] = pair
                    solids.append(pair[0])
    for n, f in areas:
        kind = _destination(f)
        sources = entry if kind == "welcome" else common
        if kind == "private" or any(_touch(p["rect"], f["rect"]) for p in paths):
            continue
        choice = min(_options(f, sources, solids + _separate(features, sources)), key=lambda v: v[0], default=None)
        if choice and choice[0] > EPS:
            new.append((f, choice[1]))
            solids.append(choice[1])
    if not (new or edits) or len(new) > 16 or len(new)+len(features) > 200:
        return model
    from acs_self_heal import stamp
    result, notes = deepcopy(model), []
    rows = result["site"]["features"]
    for n, after in edits.items():
        if after == rows[n]["rect"]:
            continue
        before, rows[n]["rect"] = rows[n]["rect"], after
        notes.append(dict(step="paving", kind="shifted", rule="وصول الجلسة الخاصة", status="applied",
                          before=before, after=after, room=rows[n].get("name"),
                          text="مدّ حافة الجلسة حتى عتبة الغرفة على الرصف القائم دون نقل الأثاث."))
    for n, (target, rect) in enumerate(new, 1):
        rows.append(dict(id=_PREFIX+str(n), kind="path", name="وصلة مشاة", rect=rect))
        notes.append(dict(step="paving", kind="added", rule="استمرارية ممر المشاة", status="applied",
                          before=None, after=rect, room=target.get("name") or target.get("id"),
                          text="وصل الممر القائم بالوجهة عبر مساحة خالية دون تحريك أي حاجز أو باب."))
    return stamp(result, notes)


def repair(model, brief):
    """Leave ambiguous, constrained, or unsupported site models alone."""
    if not isinstance(brief, str) or len(brief) > 64000:
        return model
    try:
        return _repair(model, brief)
    except (KeyError, IndexError, ValueError, TypeError, AttributeError, ArithmeticError):
        return model
