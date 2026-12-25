"""Outdoor features belong to the plot, never to rooms: a deterministic admission net.

Live QA 2026-11-29, two cases of one bug:
  * quick-generator villa, chat «أضف مسبحًا بمقاس ٦ × ٣ م وعمق ١.٤ م، وحديقة
    خضراء، في الفناء الخلفي»: the model added a ROOM «الفناء الخلفي» (17 × 5.5 m,
    walls "none") holding a pool object, palms and a planter;
  * ACS Designer villa, chat «أضف مسبح في الحديقة الخلفية، تقريبًا ٤ × ٨ م، مع
    ممشى حوله»: the model added a ROOM «حديقة خلفية - مسبح وممشى» (6.4 × 10.4 m,
    id level_0_pool_yard_1) holding a pool object, with no door to the house.
The plan draws pools and gardens only from ``model.site`` (siteFeatures() in
public/app/ui/connected-workspace.mjs), so nothing was drawn, and the fake rooms
(outside the buildable envelope, not connected to the entrance) blocked approval.

The prompts now say where these go: site.garden / site.paths / site.gates, each
rect [x, z, w, d] in plot metres, the frame of room rects. :func:`lift_outdoor`
corrects a candidate that still gets it wrong, before admission: every chat edit
(acs_plan_bridge, whatever made the version) and every generated, read or
designer building (acs_workspace_service._admit_generated). It makes no provider
call, discloses each move once in ``meta.assumptions``, and is conservative:
whatever it cannot place exactly stays as it was.

Scope
  * residential candidates only: meta.type missing, or naming a villa, house,
    dwelling, apartment or residential building. Schools count their playground
    rooms and warehouses their yards; other typologies are never touched;
  * the ground storey only: the template of the lowest non-roof level above grade, and only
    when no other level shares that template;
  * the site has a positive w and d, and its garden / paths, when present, are
    lists.

Rule 1, pool objects. An item of a ground-storey room's ``objects`` is a pool
when its kind names one («مسبح», pool, swimming_pool), or its name starts with
«مسبح» / «المسبح» / «حوض سباحة» / «بركة سباحة» / "pool" and its kind is empty or
generic; and its kind and name say nothing of a deck (deck, terrace, سطح, تراس:
the test siteFeatures makes before the pool test, so «سطح المسبح» is a deck),
of indoors (indoor, covered, enclosed, داخلي, مغطى, مغلق) or of an accessory
(ladder, light, pump, chair, «سلم», «إضاءة», «مضخة» ...). A room whose own role,
id or name says indoors, or a walled room named for the pool (an indoor pool
hall such as «صالة المسبح»), keeps its pool.

The object's x/z is its centre measured from the room rect's north-west corner,
the room centre when absent (acs_compiler.build_objects), so its plot rect is
[rx + x - w/2, rz + z - d/2, w, d], w and d swapped at 90 and 270 degrees. It
moves only with a positive w and d, a rotation that is a multiple of 90 degrees,
a count of 1 and a rect inside the site. It becomes
{id, name, kind: "pool", rect, depth_m?} in site.garden (depth_m from its
depth_m, else depth, when a positive number) and leaves the room.

Rule 2, outdoor rooms. A ground-storey room becomes site features when
  (a) its walls are exactly "none" and its role, id or name means a back yard,
      garden, lawn, play area or pool yard: backyard, back/rear yard, pool yard,
      garden, lawn, playground, play area, «فناء خلفي», «حوش خلفي», «حديقة»,
      «مسطح أخضر», «عشب», «ساحة/منطقة لعب|ألعاب»; or it is the pool itself, below; or
  (b) its objects are only pools, pool decks, paths and plants, with at least
      one pool, and it has walls "none" or no opening to another room of its
      storey (no door of its own or of a neighbour on a shared wall, no open
      side on a shared wall); and it is not named as a hall or a room (hall,
      room, «صالة», «قاعة», «غرفة»);
and in both cases
  * its role names no room of the house (living, dining, playroom, corridor ...:
    _names_a_room): an open sitting area whose name mentions the garden stays in
    the house, and any other role leaves the name to say what the space is;
  * nothing in its role, id or name says it is something else: an internal
    courtyard (courtyard, court, atrium, patio, inner, internal, sahn, «داخلي»,
    «صحن», «منور»), a roof, terrace, balcony or covered porch («سطح», «تراس»,
    «شرفة», «بلكونة», «مظلة», «مغطى»), parking (parking, garage, carport, «موقف»,
    «كراج»), a store or a bathroom (store, shed, bath, wc, «مخزن», «حمام»);
  * rooms of its storey do not stand on all four of its sides (that is an
    internal courtyard whatever its name);
  * its rect lies inside the site and every pool, pool-deck or path object in it
    can be placed with Rule 1's geometry.
A room that is the pool itself (its role or name starts with pool / «مسبح» /
«حوض سباحة» and says nothing of a yard, deck, walk, indoors or an accessory) and
holds no pool object becomes one pool entry with its own rect, its name and its
stated depth (depth_m, depth, its pool's depth_m / depth, else the deep end
depth_deep_m), never a green garden: live 2026-12-12, a written edit on the
«فيلا بمسبح» example turned the open-air room «المسبح» (id level_0_garden_pool)
into a garden by the «garden» in its id.
Its pool objects become pool entries, its pool-deck objects {kind: "deck"}
entries and its path objects site.paths entries. With exactly one pool, a room
that is the pool plus a margin of at most SURROUND_MAX_M on every side is the
walk around the pool: its rect becomes one site.paths entry under the pool (or
nothing more when it is the pool itself). Otherwise its rect becomes a green
{id, name, kind: "garden", rect} entry, and when its role, id or name asks for a
walk (ممشى, ممر, walk, path) around its one pool and no path object draws it, a
paving ring WALKWAY_M wide around the pool, inside the room, is added and its
width disclosed as an assumption. Plants (trees, palms, planters, grass ...) are
dropped because the green surface stands for them; any other object or
furniture item is dropped and named in the disclosure, which also counts its
electrical points. Its doors and windows go with it. Walled rooms that open to
the house, parking rooms the review counts and internal courtyards stay exactly
as they were.

Entry ids are new (pool_1, garden_1, pool_deck_1, path_1 ...), and names are
kept only when the page would still read the entry as the same kind.
"""
from __future__ import annotations

import copy
import math
import re

EPS = 0.01            # metres: the page's on-plot tolerance (drawSiteFeatures)
ANGLE_EPS = 1e-6
SURROUND_MAX_M = 2.0  # a room this close around its one pool is the walk around it, not a garden
WALKWAY_M = 1.2       # assumption, disclosed: a walk asked for around a pool, width not given

GENERIC_KINDS = frozenset({"", "box", "object", "other", "custom", "generic", "feature", "water",
                           "water_feature", "outdoor", "site", "landscape"})

# The page's own kind tests (siteFeatures in connected-workspace.mjs), on the raw text.
_PAGE_GATE = re.compile(r"gate|بوابة")
_PAGE_DECK = re.compile(r"deck|terrace|سطح|تراس")
_PAGE_POOL = re.compile(r"pool|مسبح")
_PAGE_PAVING = re.compile(r"path|paving|walk|ممر|park|موقف")

# Read on normalised text: lower case, no tashkeel or tatweel, ا for أ/إ/آ, ه for ة, ي for ى.
_AR = "ء-ي"
_RESIDENTIAL = re.compile(r"(?<![a-z])(?:residential|villa|house|home|dwelling|apartments?|flats?)(?![a-z])|"
                          r"سكن|فيلا|منزل|بيت|شقه|شقق|عماره")   # never «warehouse»
_POOL_HEAD_EN = re.compile(r"^(?:the\s+)?(?:swimming[\s_-]*)?pool(?![a-z])")
_POOL_HEAD_AR = re.compile(r"^(?:ال)?مسبح(?![" + _AR + r"])|^(?:ال)?(?:حوض|بركه)\s+(?:ال)?سباحه")
_POOL_WORD = re.compile(r"pool|مسبح|سباحه")
_DECK = re.compile(r"deck|terrace|سطح|تراس")
_INDOOR = re.compile(r"indoor|covered|enclosed|داخلي|مغطي|مغلق")
_ACCESSORY = re.compile(r"ladder|light|lamp|pump|filter|chair|lounger|umbrella|fence|cover|heater|shower|"
                        r"stair|step|slide|equipment|room|house|toilet|bath|wc|"
                        r"سلم|درج|اضاءه|انار|مضخ|فلتر|كرسي|كراسي|مظله|سياج|غطاء|سخان|دش|غرفه|حمام|معدات")
_PATH = re.compile(r"path|paving|walkway|ممر|ممشي|بلاط|رصيف")
_WALK = re.compile(r"walk|path|ممشي|ممر")
_PLANT = re.compile(r"(?<![a-z])(?:tree|palm|plant(?:er)?|shrub|bush|hedge|flower|grass|lawn|turf)(?:e?s)?(?![a-z])|"
                    r"شجر|نخل|نبات|شجير|زهر|ورد|عشب|نجيل")
_YARD = re.compile(r"back[\s_-]*yard|rear[\s_-]*yard|pool[\s_-]*yard|garden|lawn|playground|play[\s_-]*area|"
                   r"فناء\s+(?:ال)?خلفي|حوش\s+(?:ال)?خلفي|حديقه|مسطح(?:ات)?\s+(?:ال)?خضر|عشب|"
                   r"(?:ساحه|منطقه)\s+(?:ال)?(?:لعب|العاب)")
_NOT_YARD = re.compile(r"court|atrium|patio|inner|internal|sahn|roof|terrace|balcony|porch|canopy|covered|"
                       r"park|garage|carport|store|storage|shed|bath|toilet|wc|"
                       r"داخلي|صحن|منور|سطح|تراس|شرف|بلكون|مظله|مغطي|موقف|مواقف|كراج|جراج|مخزن|مستودع|حمام")
_HALL = re.compile(r"hall|room|صاله|قاعه|غرفه")
_SIDES = ("N", "S", "E", "W")
# A level below grade: the zoning check's basement test (acs_dwelling_zoning.level_kind), restated.
BELOW_GRADE_M = -1.0
_BASEMENT = re.compile(r"قبو|سرداب|بدروم|بدرون|basement|cellar|underground|تحت\s+(?:مستوي\s+)?(?:ال)?ارض")


def _num(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _norm(value) -> str:
    if not isinstance(value, str):
        return ""
    text = re.sub(r"[ً-ْـ]", "", value.strip().lower())
    return (text.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
            .replace("ة", "ه").replace("ى", "ي"))


def _tag(item, keys=("kind", "role", "id", "name")) -> str:
    return " ".join(_norm(item.get(k)) for k in keys if isinstance(item.get(k), str))


def page_kind(item) -> str:
    """What siteFeatures() calls a site.garden item: gate, deck, pool, paving or green."""
    tag = " ".join(v for v in (item.get("kind"), item.get("role"), item.get("id"), item.get("name"))
                   if isinstance(v, str)).lower()
    if _PAGE_GATE.search(tag) and item.get("edge"):
        return "gate"
    if _PAGE_DECK.search(tag):
        return "deck"
    if _PAGE_POOL.search(tag):
        return "pool"
    if _PAGE_PAVING.search(tag):
        return "paving"
    return "green"


def _pool_head(text: str) -> bool:
    return bool(_POOL_HEAD_EN.match(text) or _POOL_HEAD_AR.match(text))


def is_pool_object(obj) -> bool:
    """Rule 1's test: the object is a swimming pool (not its deck, an indoor pool or an accessory)."""
    if not isinstance(obj, dict):
        return False
    kind, name = _norm(obj.get("kind")), _norm(obj.get("name"))
    both = kind + " " + name
    if _DECK.search(both) or _INDOOR.search(both) or _ACCESSORY.search(both):
        return False
    return _pool_head(kind) or (_pool_head(name) and kind in GENERIC_KINDS)


def _object_class(obj) -> str:
    """pool, deck (a pool deck), path, plant or other: what a converted room does with it."""
    if not isinstance(obj, dict):
        return "other"
    if is_pool_object(obj):
        return "pool"
    both = _tag(obj, ("kind", "name"))
    if _DECK.search(both) and _POOL_WORD.search(both) and not _INDOOR.search(both):
        return "deck"
    if _PATH.search(both):
        return "path"
    if _PLANT.search(both):
        return "plant"
    return "other"


def _rect(value):
    if isinstance(value, list) and len(value) == 4 and all(_num(v) for v in value) and value[2] > 0 and value[3] > 0:
        return [float(v) for v in value]
    return None


def _round(value: float) -> float:
    out = round(float(value), 3)
    return 0.0 if out == 0 else out


def _inside(rect, site) -> bool:
    x, z, w, d = rect
    return x >= -EPS and z >= -EPS and x + w <= site[0] + EPS and z + d <= site[1] + EPS


def footprint(obj, room_rect, site):
    """The plot rect of a room object, or None when it cannot be placed exactly."""
    w, d = obj.get("w"), obj.get("d")
    if not (_num(w) and _num(d) and w > 0 and d > 0):
        return None
    count = obj.get("count")
    if count is not None and not (_num(count) and count in (0, 1)):
        return None   # the compiler repeats count > 1 along pitch; one site entry cannot say that
    rot = obj.get("rot")
    if rot is not None and not _num(rot):
        return None
    turn = float(rot or 0.0) % 180.0
    if abs(turn - 90.0) <= ANGLE_EPS:
        w, d = d, w
    elif not (turn <= ANGLE_EPS or 180.0 - turn <= ANGLE_EPS):
        return None
    rx, rz, rw, rd = room_rect
    x, z = obj.get("x"), obj.get("z")
    if (x is not None and not _num(x)) or (z is not None and not _num(z)):
        return None
    cx = rx + (float(x) if x is not None else rw / 2.0)
    cz = rz + (float(z) if z is not None else rd / 2.0)
    rect = [_round(cx - w / 2.0), _round(cz - d / 2.0), float(w), float(d)]
    return rect if _inside(rect, site) else None


def _depth(item):
    for key in ("depth_m", "depth"):
        value = item.get(key)
        if _num(value) and value > 0:
            return float(value)
    return None


def _residential(building) -> bool:
    meta = building.get("meta") if isinstance(building.get("meta"), dict) else {}
    kind = meta.get("type")
    if kind is None:
        return True
    return isinstance(kind, str) and (not kind.strip() or bool(_RESIDENTIAL.search(_norm(kind))))


def _basement(level) -> bool:
    """A level below grade: kind "basement", a negative index, an elevation of BELOW_GRADE_M
    or lower, an id such as "b1", or a basement word in its id, name, kind or template."""
    index, elevation = level.get("index"), level.get("elevation")
    words = _norm(" ".join(str(level.get(k) or "") for k in ("id", "name", "kind", "template")))
    return bool(str(level.get("kind") or "").lower() == "basement"
                or (type(index) is int and index < 0)
                or (_num(elevation) and elevation <= BELOW_GRADE_M)
                or re.match(r"b\d", str(level.get("id") or "").lower())
                or _BASEMENT.search(words))


def ground_template(building):
    """The lowest non-roof level's template above grade, when no other level shares it.

    A basement is never the garden floor: a pool in its gym stays indoors
    (review 67)."""
    levels = building.get("levels")
    floors = building.get("floors")
    if not isinstance(levels, list) or not isinstance(floors, dict):
        return None
    storeys = [(i, level) for i, level in enumerate(levels) if isinstance(level, dict)
               and level.get("kind") != "roof" and isinstance(level.get("template"), str)
               and not _basement(level)]
    if not storeys:
        return None

    def order(entry):
        i, level = entry
        index, elevation = level.get("index"), level.get("elevation")
        return (index if type(index) is int else math.inf,
                elevation if _num(elevation) else math.inf, i)

    template = min(storeys, key=order)[1]["template"]
    shared = sum(1 for level in levels if isinstance(level, dict) and level.get("template") == template)
    floor = floors.get(template)
    if shared != 1 or not isinstance(floor, dict) or not isinstance(floor.get("rooms"), list):
        return None
    return template


def _surrounded(rect, others) -> bool:
    """Rooms stand on all four sides of rect (overlapping its span): an internal courtyard."""
    x, z, w, d = rect
    sides = set()
    for ox, oz, ow, od in others:
        if min(x + w, ox + ow) - max(x, ox) > EPS:
            if oz + od <= z + EPS:
                sides.add("N")
            if oz >= z + d - EPS:
                sides.add("S")
        if min(z + d, oz + od) - max(z, oz) > EPS:
            if ox + ow <= x + EPS:
                sides.add("W")
            if ox >= x + w - EPS:
                sides.add("E")
    return len(sides) == 4


def _door_points(room, rect):
    x, z, w, d = rect
    out = []
    for door in room.get("doors") if isinstance(room.get("doors"), list) else []:
        if not isinstance(door, dict) or not _num(door.get("offset")):
            continue
        at = float(door["offset"])
        point = {"N": (x + at, z), "S": (x + at, z + d), "W": (x, z + at), "E": (x + w, z + at)}.get(door.get("edge"))
        if point is not None:
            out.append(point)
    return out


def _on_boundary(point, rect) -> bool:
    px, pz = point
    x, z, w, d = rect
    along_x = x - EPS <= px <= x + w + EPS and (abs(pz - z) <= EPS or abs(pz - (z + d)) <= EPS)
    along_z = z - EPS <= pz <= z + d + EPS and (abs(px - x) <= EPS or abs(px - (x + w)) <= EPS)
    return along_x or along_z


def _shares(rect, side, other) -> bool:
    x, z, w, d = rect
    ox, oz, ow, od = other
    if side in ("N", "S"):
        line = z if side == "N" else z + d
        touch = abs((oz + od if side == "N" else oz) - line) <= EPS
        return touch and min(x + w, ox + ow) - max(x, ox) > EPS
    line = x if side == "W" else x + w
    touch = abs((ox + ow if side == "W" else ox) - line) <= EPS
    return touch and min(z + d, oz + od) - max(z, oz) > EPS


def opens_to_storey(room, rect, siblings) -> bool:
    """A door (its own or a neighbour's) or an open side on a wall shared with another room."""
    for point in _door_points(room, rect):
        if any(_on_boundary(point, other) for _, other in siblings):
            return True
    for other_room, other in siblings:
        if any(_on_boundary(point, rect) for point in _door_points(other_room, other)):
            return True
    walls = room.get("walls")
    if walls == "none" or isinstance(walls, list):
        open_sides = _SIDES if walls == "none" else [s for s in _SIDES if s not in walls]
        if any(_shares(rect, side, other) for side in open_sides for _, other in siblings):
            return True
    return False


def _names_a_room(room) -> bool:
    """The role is a room of the house, whatever garden its name looks at: an open living or
    dining area, a playroom, a corridor. Any other role leaves the name to say what it is."""
    from acs_floor_program import COUNTED_ROLES
    from acs_geometry_contract import open_air, role_words
    from acs_reach_door import HALLS
    from acs_residential_access import OWN_ENTRY_ROLES, WET_PASS_ROLES
    role, words = role_words(room)
    rooms = OWN_ENTRY_ROLES | WET_PASS_ROLES | set(COUNTED_ROLES) | set(HALLS) | {'multipurpose'}
    return not open_air(room) and bool(role in rooms or words & rooms or _HALL.search(role))


def outdoor_room(room, rect, siblings) -> bool:
    """Rule 2's room test (whether its objects can be placed is checked by the caller)."""
    if not isinstance(room, dict):
        return False
    tag = _tag(room, ("role", "id", "name"))
    if _NOT_YARD.search(tag) or _INDOOR.search(tag) or _surrounded(rect, [r for _, r in siblings]):
        return False
    if _names_a_room(room):
        return False
    open_air = room.get("walls") == "none"
    if open_air and (_YARD.search(tag) or pool_itself(room)):
        return True
    if _HALL.search(tag):
        return False
    objects = room.get("objects") if isinstance(room.get("objects"), list) else []
    classes = [_object_class(obj) for obj in objects]
    pool_only = "pool" in classes and all(c in ("pool", "deck", "path", "plant") for c in classes)
    return pool_only and (open_air or not opens_to_storey(room, rect, siblings))


def pool_itself(room) -> bool:
    """A room that IS the pool (role «pool», name «المسبح»), not a yard, deck or walk around one.

    Live 2026-12-12 (the «فيلا بمسبح» ready example, a written edit): the open-air
    room «المسبح» (role pool, id level_0_garden_pool, 13 × 4 m, no pool object)
    matched Rule 2(a) by the «garden» in its id and became a green garden.
    """
    if not isinstance(room, dict):
        return False
    role, name = _norm(room.get("role")), _norm(room.get("name"))
    words = role + " " + name
    if _DECK.search(words) or _INDOOR.search(words) or _ACCESSORY.search(words) or _YARD.search(words) \
            or _WALK.search(words):
        return False
    return _pool_head(role) or _pool_head(name)


def _room_pool_depth(room):
    """The depth a pool room states: depth_m / depth, else its pool's, else its deep end."""
    pool = room.get("pool") if isinstance(room.get("pool"), dict) else {}
    for value in (_depth(room), _depth(pool), pool.get("depth_deep_m")):
        if _num(value) and value > 0:
            return float(value)
    return None


def indoor_pool_room(room) -> bool:
    """A room that keeps its pool: it says indoors, or it has walls and is named for the pool («صالة المسبح»)."""
    tag = _tag(room, ("role", "id", "name"))
    return bool(_INDOOR.search(tag) or (room.get("walls") != "none" and _POOL_WORD.search(tag)))


def _fmt(value) -> str:
    return ("%.2f" % value).rstrip("0").rstrip(".")


def _name(value) -> str:
    return value.strip()[:60] if isinstance(value, str) else ""


def _dropped_label(item) -> str:
    if not isinstance(item, dict):
        return "عنصر"
    return _name(item.get("name")) or _name(item.get("kind")) or "عنصر"


class _Site:
    """The site lists being extended, with fresh ids and the page's kind check."""

    def __init__(self, site):
        self.site = site
        self.ids = set()
        for key in ("garden", "paths", "features", "gates"):
            for item in site.get(key) if isinstance(site.get(key), list) else []:
                if isinstance(item, dict) and isinstance(item.get("id"), str):
                    self.ids.add(item["id"])

    def _id(self, base):
        n = 1
        while "%s_%d" % (base, n) in self.ids:
            n += 1
        self.ids.add("%s_%d" % (base, n))
        return "%s_%d" % (base, n)

    def add(self, kind, rect, source, fallback_name):
        rect = [_round(v) for v in rect]
        if kind == "path":
            self.site.setdefault("paths", []).append({"id": self._id("path"), "rect": rect})
            return
        base, entry_kind, page = {"pool": ("pool", "pool", "pool"), "deck": ("pool_deck", "deck", "deck"),
                                  "green": ("garden", "garden", "green")}[kind]
        entry = {"id": self._id(base), "name": fallback_name, "kind": entry_kind, "rect": rect}
        name = _name(source.get("name"))
        if name and page_kind(dict(entry, name=name)) == page:
            entry["name"] = name
        if kind == "pool" and _depth(source) is not None:
            entry["depth_m"] = _depth(source)
        self.site.setdefault("garden", []).append(entry)


_LABEL = {"pool": "المسبح", "deck": "سطح المسبح", "path": "الممر"}
_FALLBACK = {"pool": "مسبح", "deck": "سطح المسبح", "path": ""}
_BECAME = {"green": "حديقة", "walk": "ممشى حول المسبح", "pool": "المسبح"}


def _size(rect) -> str:
    return _fmt(rect[2]) + " × " + _fmt(rect[3]) + " م"


def _note_moved(kind, rect):
    return "نُقل " + _LABEL[kind] + " المضاف (" + _size(rect) + ") إلى عناصر الموقع ليظهر في المخطط والمجسّم."


def _note_room(room, rect, became, plants, others):
    name = _name(room.get("name")) or _name(room.get("id"))
    text = ("حُوِّل «" + name + "» (" + _size(rect) + ")، وهو فراغ خارجي رُسم غرفةً، إلى " + _BECAME[became]
            + " ضمن عناصر الموقع ليظهر في المخطط والمجسّم ولا يُعامل غرفةً.")
    if plants:
        text += " وأُزيلت النباتات المرسومة داخله لأن الحديقة تُرسم مسطحًا أخضر."
    points = room.get("points") if isinstance(room.get("points"), list) else []
    if points:
        others = others + ["نقاط الكهرباء والإنارة (" + str(len(points)) + ")"]
    if others:
        more = len(others) - 8
        text += (" ولم يُنقل منه ما لا يرسمه الموقع: " + "، ".join("«" + n + "»" for n in others[:8])
                 + (" و" + str(more) + " غيرها" if more > 0 else "") + ".")
    return text


def _note_pool_room(room, rect, others):
    name = _name(room.get("name")) or _name(room.get("id"))
    text = ("نُقل «" + name + "» (" + _size(rect) + ")، وقد رُسم غرفةً مكشوفة، إلى عناصر الموقع مسبحًا"
            + " بالمقاس والمكان نفسيهما ليظهر في المخطط والمجسّم ولا يُعامل غرفةً.")
    points = room.get("points") if isinstance(room.get("points"), list) else []
    if points:
        others = others + ["نقاط الكهرباء والإنارة (" + str(len(points)) + ")"]
    if others:
        more = len(others) - 8
        text += (" ولم يُنقل منه ما لا يرسمه الموقع: " + "، ".join("«" + n + "»" for n in others[:8])
                 + (" و" + str(more) + " غيرها" if more > 0 else "") + ".")
    return text


def _note_ring(room):
    name = _name(room.get("name")) or _name(room.get("id"))
    return ("افتراض: ممشى حول المسبح بعرض " + _fmt(WALKWAY_M) + " م داخل «" + name
            + "» لأن عرضه غير محدد؛ عدّله إن لزم.")


def _ring(pool, room_rect):
    """The pool rect grown by WALKWAY_M on each side, cut to the room."""
    x, z, w, d = pool
    rx, rz, rw, rd = room_rect
    x0, z0 = max(rx, x - WALKWAY_M), max(rz, z - WALKWAY_M)
    x1, z1 = min(rx + rw, x + w + WALKWAY_M), min(rz + rd, z + d + WALKWAY_M)
    return [x0, z0, x1 - x0, z1 - z0]


def _convert_room(room, rect, plot, target, notes) -> bool:
    """Rule 2's conversion: False (and nothing written) when an object cannot be placed."""
    objects = room.get("objects") if isinstance(room.get("objects"), list) else []
    moves, plants, dropped = [], [], []
    for obj in objects:
        kind = _object_class(obj)
        if kind in ("pool", "deck", "path"):
            spot = footprint(obj, rect, plot)
            if spot is None:
                return False
            moves.append((kind, spot, obj))
        elif kind == "plant":
            plants.append(_dropped_label(obj))
        else:
            dropped.append(_dropped_label(obj))
    furniture = room.get("furniture") if isinstance(room.get("furniture"), list) else []
    dropped += [_dropped_label(item) for item in furniture]
    pools = [spot for kind, spot, _ in moves if kind == "pool"]
    if not pools and pool_itself(room):
        # The room is the pool: its own rect is the pool, never a garden. Plants and other
        # items have no green surface to stand for them here, so each is named as a drop.
        source = {"name": room.get("name")}
        depth = _room_pool_depth(room)
        if depth is not None:
            source["depth_m"] = depth
        target.add("pool", rect, source, _FALLBACK["pool"])
        notes.append(_note_pool_room(room, rect, plants + dropped))
        for kind, spot, obj in moves:
            target.add(kind, spot, obj, _FALLBACK[kind])
            notes.append(_note_moved(kind, spot))
        return True
    became, ring = "green", None
    if len(pools) == 1:
        px, pz, pw, pd = pools[0]
        margins = (px - rect[0], pz - rect[1], rect[0] + rect[2] - px - pw, rect[1] + rect[3] - pz - pd)
        if min(margins) >= -EPS and max(margins) <= SURROUND_MAX_M + EPS:
            became = "pool" if max(margins) <= EPS else "walk"
        elif (_WALK.search(_tag(room, ("role", "id", "name")))
              and not any(kind == "path" for kind, _, _ in moves)):
            ring = _ring(pools[0], rect)
    if became == "green":
        target.add("green", rect, room, "حديقة")
    else:
        # No green surface stands for the plants here: they are named like any other drop.
        dropped, plants = plants + dropped, []
        if became == "walk":
            target.add("path", rect, room, "")
    notes.append(_note_room(room, rect, became, plants, dropped))
    if ring is not None:
        target.add("path", ring, room, "")
        notes.append(_note_ring(room))
    for kind, spot, obj in moves:
        target.add(kind, spot, obj, _FALLBACK[kind])
        notes.append(_note_moved(kind, spot))
    return True


def lift_outdoor(building):
    """Move outdoor features a candidate drew as rooms or room objects into its site.

    Returns the same object when nothing qualifies, otherwise a corrected deep
    copy with one Arabic note per move appended to meta.assumptions.
    """
    if not isinstance(building, dict) or not _residential(building):
        return building
    site = building.get("site")
    if not isinstance(site, dict) or not (_num(site.get("w")) and _num(site.get("d"))
                                          and site["w"] > 0 and site["d"] > 0):
        return building
    if any(key in site and not isinstance(site[key], list) for key in ("garden", "paths")):
        return building
    template = ground_template(building)
    if template is None:
        return building
    out = copy.deepcopy(building)
    plot = (float(site["w"]), float(site["d"]))
    rooms = out["floors"][template]["rooms"]
    target = _Site(out["site"])
    notes, kept = [], []
    rects = [(_rect(r.get("rect")) if isinstance(r, dict) else None) for r in rooms]
    for index, room in enumerate(rooms):
        rect = rects[index]
        if not isinstance(room, dict) or rect is None:
            kept.append(room)
            continue
        siblings = [(rooms[j], r) for j, r in enumerate(rects) if j != index and r is not None]
        if (_inside(rect, plot) and outdoor_room(room, rect, siblings)
                and _convert_room(room, rect, plot, target, notes)):
            continue   # the room leaves the floor
        objects = room.get("objects") if isinstance(room.get("objects"), list) else []
        if objects and not indoor_pool_room(room):
            remaining = []
            for obj in objects:
                spot = footprint(obj, rect, plot) if is_pool_object(obj) else None
                if spot is None:
                    remaining.append(obj)
                    continue
                target.add("pool", spot, obj, _FALLBACK["pool"])
                notes.append(_note_moved("pool", spot))
            if len(remaining) != len(objects):
                room["objects"] = remaining
        kept.append(room)
    if not notes:
        return building
    out["floors"][template]["rooms"] = kept
    meta = out.get("meta")
    if not isinstance(meta, dict):
        out["meta"] = meta = {}
    assumptions = meta.get("assumptions")
    if not isinstance(assumptions, list):
        meta["assumptions"] = assumptions = []
    for note in notes:
        if note not in assumptions:
            assumptions.append(note)
    return out
