"""What the plot holds outside the building: pools, gardens, decks, paving, gates.

Owner 2026-11-29: «أضف مسبح» saved a pool in the villa's site. The ground-floor
plan in the page drew it, but the approved 3D model and the PDF/SVG/DXF sheets
did not. This is the one Python reading of the site, the twin of
public/app/core/site-reading.mjs, kept rule for rule so the page, the
3D compiler (acs_compiler) and the drawing sheets (acs_plan_drafting) agree.

Designers write site.garden / paths / gates, or site.features ({id, name, role,
rect: [x, z, w, d], depth}). A rect is in plot metres, x west to east and z north
to south, like a room rect. Read only: nothing here changes the model. Stdlib
only, so the ``python -S`` export gates keep working.
"""
from __future__ import annotations

import math
import re

from acs_api_errors import ar_count

_GATE = re.compile(r"gate|بوابة")
_DECK = re.compile(r"deck|terrace|patio|(?:^|[^م])سطح|تراس")   # «سطح المسبح» is the deck, not the pool
_POOL = re.compile(r"pool|مسبح|سباح")
# The words of a car park, and those of a parking place that is not a car's: the trucks', a
# forklift's, a charger, the lane or driveway between the stalls. One pair for the site and
# for the rooms, read by the review, the sheets, the report and the page.
PARKING_WORDS = re.compile(r"park|carport|garage|stall|موقف|مواقف|كراج|جراج")
OTHER_WHEELS = re.compile(r"شاحن|truck|lorry|رافع|forklift|charg|شحن|انتظار")
NOT_CAR_WORDS = re.compile(OTHER_WHEELS.pattern + r"|aisle|drive|lane")
# A raised place at a door (porch, platform, landing) and a court are paved, not planted.
_PAVING = re.compile(r"apron|path|paving|walk|ممر|ممشى|رص[يو]?ف|بلا?ط|(?:^|[^a-z])courts?(?![a-z])|"
                     r"drop[ _-]?off|playground|driveway|porch|platform|landing|بسطة|مصطبة|" + PARKING_WORDS.pattern)
# «مدخل السيارات» is the paved way in, or the gate itself when it has an edge and no rectangle.
_WAY_IN = re.compile(r"مدخل\s+(?:ال)?سيار")
# Paved industrial surfaces are neither planting nor car parking.
_PAVED_ACCESS = re.compile(r"^(?:(?:truck|vehicle|traffic|drive|car|service|fire|loading)[ _-]?lanes?|(?:loading[ _-]?)?docks?|رصيف (?:ال)?تحميل)$")
# An apron is the paved apron before a door, and an industrial building's yard is a
# paved working yard, not a garden (architect's audit 2026-12-23: a factory's loading
# apron and rear yard were drawn as planting). Another building's yard is not assumed paved.
_YARD = re.compile(r"yard|ساحة|فناء|حوش")
# Structures and furniture do not describe the surface underneath them. A
# separate deck or parking record at these coordinates keeps its own finish.
_NON_SURFACE = re.compile(r"canopy|pergola|awning|screen|barrier|seating|مظلة|حاجز|حاجب|جلسة")
# Explicit object types only. An adjacent pool, garden or parking place in the
# item's name or id is not another surface. A "pool door" is a door, but a
# "door landing" remains a landing. Keep in sync with core/site-reading.mjs.
_OBJECT = re.compile(r"(?:^|[ _-])(?:door|wall|fence|chair|armchair|sofa|bench(?:es)?|table|counter|sink|shower|grill|lamp|light|"
                     r"light[ _-]?pole|goal|line|slide|swing|fire[ _-]?pit|lounger|umbrella)s?$|^dining$|"
                     r"^(?:ال)?(?:باب|جدار|سور|سياج|كرسي|مقعد|أريكة|كنبة|طاولة|منضدة|مغسلة|دش|شواية|مصباح|إنارة|عمود إنارة|مرمى|زحليقة|أرجوحة)"
                     r"(?:$|[ _-]+(?:ال)?(?:مسبح|حديقة|تراس|مواقف|مدخل)(?:$|[ _-]))")
# A sign is named after what it stands beside («لوحة رصيف 1»): it is a sign, not a dock.
_SIGN = re.compile(r"(?:^|[^a-z])sign(?:s|age|boards?|posts?)?(?![a-z])|لافت|(?:^|\s)(?:ال)?لوح(?:ة|ات)(?!\s+(?:ال)?(?:كهرب|توزيع|تحكم))")
PARKING_BAY_KEYS = ("bays", "stalls", "spaces", "count")   # a stated number of bays in one surface
# Launch test 2026-12-02 (C-2): the clinic's «منحدر ذوي الإعاقة» (kind "ramp") and
# «درجات المدخل» (kind "steps") fell to the green fallback, so the approved 3D, the
# glTF and the sheets drew them as planting. A ramp or steps is read as itself: first
# from the item's own kind or role (a «ممر المشاة إلى المنحدر» of kind paving stays
# paving), then from its id or name when nothing else names it.
_RAMP = re.compile(r"ramp|منحدر")
_STEPS = re.compile(r"step|stair|درج")
_LEAD = re.compile(r"\s*(?:ال)?(منحدر|درج)")
# G-65: a fountain or a water tank on the site fell to the green fallback and was drawn
# as planting. ACS does not draw either yet: such an item, unless its own kind or role
# says it is a garden, is left undrawn and told (undrawn_notes), never planted silently.
_UNDRAWN = re.compile(r"fountain|tank|cistern|نافور|نوافير|خزان")
# The words of planting, once for the server, the page (GARDEN in core/site-reading.mjs) and the
# reader of a plan's picture (acs_plan_read_repair): «نخيل» and «مسطح أخضر» were on one list only.
GARDEN_WORDS = (r"(?:^|[^r])garden(?!er)|lawn|grass|planting|landscap|softscape|shrub|hedge|greenery|green[ _-]*(?:area|space|zone|belt|strip)|"
                r"(?:^|[^a-z])(?:bush(?:es)?|palms?|trees?)(?![a-z])|(?:^|[^a-z])plants?(?![a-z]|[ _-]*room)|"
                r"حديق|حدائق|عشب|نجيل|زرع|زراع|نبات|شجر|[أا]شجار|شجير|نخي?ل|(?:مسطح|مساح|منا?طق|[أا]رض)\S*\s+(?:ال)?[أا]?خضر")
_GARDEN_OWN = re.compile(GARDEN_WORDS + r"|green(?!house)|planter|(?:^|[^s])tree|حوض(?!\s*سباح)|تشجير")
# What a design names a place on its land by when no word above names it (25 Dec 2026): the pitch was drawn
# as grass until then, the entrance, the asphalt and the play area as lawn, and for some hours nothing was.
# The place itself decides, not what stands beside it («مدخل الملعب» is the way in): _place reads the first
# of these words of an Arabic name and the last of an English one.
_PITCH = re.compile(r"(?:ال)?ملعب|(?:ال)?ملاعب|(?:^|[^a-z])pitch(?:es)?(?![a-z])|football|soccer|sports?[ _-]*(?:field|ground)")
_HARD_COURT = re.compile(r"سلة|سله|تنس|طائرة|طائره|بادل|[اأإ]سكواش|[أا]طفال|basket|tennis|volley|padel|squash")   # played on a hard floor
_PAVED_PLACE = re.compile(r"مدخل|مداخل|entrances?|entry|[أإا]?سفلت|خرسان|[أإا]?نترلوك|(?:^|\s)(?:ال)?(?:طريق|طرق|شارع)(?!\S)|[أا]لعاب|تحميل|تنزيل|"
                          r"asphalt|concrete|interlock|pav(?:er|ement)|(?:^|[^a-z])(?:roads?|roadway|street)(?![a-z])|"
                          r"(?:^|[^a-z])play(?![a-z])|loading|unloading|forecourt")
_KNOWN_BY_NAME = re.compile(_PITCH.pattern + r"|[أا]لعاب|playground|play[ _-]*area")   # paved by a word above, named all the same
UNDRAWN = "undrawn"
OUTLINE = "area"       # an item ACS has no form for: drawn as its boundary and its own name, and told
OWN_KEYS = ("kind", "role", "type", "use")     # where an item says what it is, before its id and name

SURFACE_KINDS = ("pool", "green", "deck", "paving")
ACCESS_KINDS = ("ramp", "steps")   # a way up from the ground to a floor or landing
DIRECTIONS = ("N", "S", "E", "W")
STEP_RISER_DEFAULT_M = 0.15        # when steps state no usable risers or riser_m
LEVEL_RANGE_M = (-3.0, 3.0)        # a stated from / to level outside this is not used
POOL_DEPTH_DEFAULT_M = 1.5       # when the site gives no usable depth_m / depth
POOL_DEPTH_RANGE_M = (0.3, 5.0)  # a stated depth outside this is not used
GATE_WIDTH_DEFAULT_M = 1.0       # as the page draws a gate without a width
SLOPE_TOLERANCE = 0.05           # a stated ramp slope within 5% of its drawn run per rise stands


def _js_finite(v) -> bool:
    """Number.isFinite: a real number, never a bool or a numeric string."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _js_truthy(v) -> bool:
    if v is None or v is False:
        return False
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v == v and v != 0
    if isinstance(v, str):
        return v != ""
    return True   # true, and any object or array, even empty


def _js_text(v) -> str:
    """typeof v==='string' ? v.slice(0,60) : '' (60 UTF-16 units, as the page counts)."""
    if not isinstance(v, str):
        return ""
    units = v.encode("utf-16-le", "surrogatepass")
    return units[:120].decode("utf-16-le", "surrogatepass") if len(units) > 120 else v


def _rect(r):
    if (isinstance(r, list) and len(r) == 4 and all(_js_finite(v) for v in r)
            and r[2] > 0 and r[3] > 0):
        return r
    return None


_SITE_FORMS = {
    "canopy": "canopy", "مظلة": "canopy",
    "screen": "screen", "privacy_screen": "screen", "ساتر": "screen", "ساتر الخصوصية": "screen",
    "fence": "fence", "pool_fence": "fence", "playground_fence": "fence", "play_area_fence": "fence",
    "سياج": "fence", "سياج المسبح": "fence", "حاجز المسبح": "fence",
    "pool_door": "leaf", "playground_door": "leaf", "play_area_door": "leaf", "باب المسبح": "leaf",
}


_CLEAR_GLASS = re.compile(
    r"(?:clear|transparent) (?:(?:tempered|toughened|laminated) )?(?:safety )?glass"
    r"|زجاج (?:(?:[اأ]مان|آمن|مقسى|مصفح) )?شفاف")


def _clear_glass(item):
    """Read complete, affirmative material labels only. Match site-reading.mjs."""
    if ("material" not in item or any(item.get(k, False) is not False for k in ("opaque", "tinted", "frosted"))
            or any(item.get(k, True) is not True for k in ("transparent", "clear_glass"))
            or any(k in item for k in ("opacity", "tint", "polygon", "points"))):
        return False
    return all(isinstance(v, str) and _CLEAR_GLASS.fullmatch(" ".join(v.lower().split()))
               for v in (item[k] for k in ("material", "mat") if k in item))


def measured_site_form(item):
    """A typed rectangular screen, fence, closed leaf or canopy. Height is never inferred."""
    word = next((item[k].strip().lower() for k in OWN_KEYS
                 if isinstance(item.get(k), str) and item[k].strip()), "")
    kind = _SITE_FORMS.get(word)
    if not kind or not _rect(item.get("rect")) or item.get("shape") not in (None, "rect", "rectangle"):
        return None
    values = [item[k] for k in ("h", "height", "height_m") if k in item]
    if not values or not all(_js_finite(h) and 0 < h <= 6 and h == values[0] for h in values):
        return None
    result = {"site_form": kind, "height_m": values[0]}
    if (kind == "fence" or word in ("pool_door", "باب المسبح")) and _clear_glass(item):
        result["clear_glass"] = True
    return result


def _kind(item: dict, fallback: str, measured=False, industrial=False) -> str:
    # A path can lead to a pool, a deck or a gate. Its destination is not
    # what it is. Use the first recognised declaration before ids or captions.
    if not fallback and measured_site_form(item):
        return OUTLINE
    edge = _js_truthy(item.get("edge"))
    way_in = fallback if edge and not _js_truthy(item.get("rect")) else "paving"
    for key in OWN_KEYS:
        value = item.get(key)
        if not isinstance(value, str):
            continue
        own = value.lower()
        if _OBJECT.search(own.strip()):
            return OUTLINE if not fallback else UNDRAWN
        if _GATE.search(own) and (edge or (measured and _rect(item.get("rect")))):
            return "gate"
        if _RAMP.search(own):
            return "ramp"
        if _STEPS.search(own):
            return "steps"
        if _UNDRAWN.search(own) or _SIGN.search(own) or (_NON_SURFACE.search(own) and not _states_stalls(item)):
            return UNDRAWN
        if _DECK.search(own):
            return "deck"
        if _PAVING.search(own) or _PAVED_ACCESS.search(own.strip()):
            return "paving"
        if _WAY_IN.search(own):
            return way_in
        if _GARDEN_OWN.search(own):
            return "green"
        if industrial and _YARD.search(own):
            return "paving"
        if _POOL.search(own):
            return "pool"
    tag = " ".join(v for v in (item.get("id"), item.get("name")) if isinstance(v, str)).lower()
    if _GATE.search(tag) and edge:
        return "gate"
    if _DECK.search(tag):
        return "deck"
    if _SIGN.search(tag) or (_NON_SURFACE.search(tag) and not _states_stalls(item)):
        return UNDRAWN
    # «منحدر الرصيف» and «درج الممر» are a ramp and steps, whatever they lead to.
    lead = _LEAD.match(item["name"]) if isinstance(item.get("name"), str) else None
    if lead:
        return "ramp" if lead[1] == "منحدر" else "steps"
    if _PAVING.search(tag):
        return "paving"
    if _WAY_IN.search(tag):
        return way_in
    if _POOL.search(tag):
        return "pool"
    if _RAMP.search(tag):
        return "ramp"
    if _STEPS.search(tag):
        return "steps"
    if _UNDRAWN.search(tag):
        return UNDRAWN
    if _GARDEN_OWN.search(tag):
        return "green"
    if _YARD.search(tag):
        return "paving" if industrial else "green"
    if any(isinstance(item.get(key), str) and _YARD.search(item[key].lower()) for key in OWN_KEYS):
        return "green"
    return fallback


def _place(item) -> str:
    """What a site item is when none of the words of _kind names it: a pitch is grass (a court or a
    children's playground is paved), an entrance, a road, asphalt, a play or a loading area is paved.
    Anything else that says what it is becomes OUTLINE: its boundary and its own name, told in the review
    (undrawn_notes), never a lawn (until 25 Dec 2026 an electrical room was green on the plan and in the
    approved files) and never left out. One with no word at all is the ground beside the building."""
    said = [item[key].lower() for key in OWN_KEYS + ("name", "id") if isinstance(item.get(key), str) and item[key].strip()]
    for words in said:
        words = re.split(r"[ _-](?:of|to|for|near|beside|at)[ _-]", words)[0]   # «entrance of the pitch» is the entrance
        found = [(m.start(), kind) for kind, pattern in (("green", _PITCH), ("paving", _PAVED_PLACE)) for m in pattern.finditer(words)]
        if found:
            kind = (min if re.search(r"[\u0600-\u06ff]", words) else max)(found)[1]
            return "paving" if any(_HARD_COURT.search(other) for other in said) else kind
    return OUTLINE if any(isinstance(item.get(key), str) and item[key].strip() for key in OWN_KEYS + ("name",)) else "green"


def said_name(item) -> str:
    """What the design calls a site item: its name, else its own kind when that is an Arabic word, else ""."""
    name = _js_text(item.get("name")).strip() if isinstance(item, dict) else ""
    return name or next((_js_text(item[key]).strip() for key in OWN_KEYS if isinstance(item, dict)
                         and isinstance(item.get(key), str) and re.search(r"[\u0600-\u06ff]", item[key])), "")


def is_sign(item) -> bool:
    """A signboard of the site, by any of its words."""
    return any(isinstance(item.get(key), str) and _SIGN.search(item[key].lower()) for key in OWN_KEYS + ("id", "name"))


def is_industrial(model) -> bool:
    """The building types whose yard is a working yard (acs_geometry_contract.INDUSTRIAL_TYPES)."""
    from acs_geometry_contract import INDUSTRIAL_TYPES
    meta = model.get("meta") if isinstance(model, dict) and isinstance(model.get("meta"), dict) else {}
    return str(meta.get("type") or "").strip().lower() in INDUSTRIAL_TYPES


def _stall_list(item):
    """The stalls an item lists (``stalls``, or ``stall_rects`` beside their number)."""
    return next((item[k] for k in ("stalls", "stall_rects") if isinstance(item.get(k), list) and item[k]), [])


def _states_stalls(item) -> bool:
    """True when the item lists its stalls or states their number."""
    return bool(_stall_list(item)) or any(_js_finite(item.get(k)) and item[k] > 0 for k in PARKING_BAY_KEYS)


def _parking_reference(item, key=""):
    """A canopy above parked cars or a walk to them is not a stall itself.
    Preserve any explicit stall geometry or stated bay count for review."""
    own = next((item[k].strip().lower() for k in OWN_KEYS
                if isinstance(item.get(k), str) and item[k].strip()), "")
    if key.lower() == "gates" or _kind(item, "", True) in (OUTLINE, "gate"):
        return True  # A parking gate is an opening, not a bay; neither is a light pole.
    if _PAVED_ACCESS.search(own):
        return True  # Never label a traffic lane as a bay (also excluded by NOT_CAR_WORDS).
    if _states_stalls(item):
        return False
    name = item["name"] if isinstance(item.get("name"), str) else ""
    declares_parking = any(isinstance(item.get(k), str) and PARKING_WORDS.search(item[k].lower()) for k in OWN_KEYS)
    # A planting strip named after the parking screen it carries has no
    # implied bay. Keep measured stalls, explicit parking and mixed labels.
    if (_GARDEN_OWN.search(own) and not declares_parking and re.fullmatch(
            r"(?:ال)?(?:حاجز|ساتر|سياج|سور|جدار)(?: (?:ال)?(?:نباتي|بصري))?\s+(?:ال|لل)?(?:موقف(?:ين)?|مواقف|كراج|جراج)|"
            r"parking(?: lot)? (?:privacy )?(?:barrier|screen|fence|hedge|wall)", name.strip().lower())):
        return True
    # A paved pedestrian connection to parking does not add bays. Preserve
    # explicit lots, combined uses and the stated stalls handled above.
    if own == "paving" and not declares_parking:
        tag = " ".join(v for v in (item.get("id"), name) if isinstance(v, str)).lower()
        # Parking may also be the destination of a road or the first
        # word in a route label. Do not count the route as a stall.
        route = (name.strip() or _js_text(item.get("id"))).lower().translate(_FOLD)
        if (re.match(r"(?:(?:ال)?(?:طريق|مسار|وصلة|رابط|ربط)|(?:ال)?ساحة (?:ال)?مناورة)(?:\s|$)|"
                     r"(?:(?:parking|garage)(?:[ _-]+lot)?[ _-]+)?(?:(?:access|pedestrian)[ _-]+)?"
                     r"(?:roads?|routes?|paths?|footpaths?|walk(?:way)?s?|links?|connectors?|access|approach)(?:[ _-]|$)", route)):
            # In "between the entrance and parking", parking is the other
            # endpoint. "Access and parking" still describes a combined use.
            if (not re.search(r"و(?:ال)?(?:موقف|مواقف|كراج|جراج)|and\s+(?:parking|garage)", route)
                    or re.search(r"(?:^|\s)بين\s+[^،,؛.]{1,48}\s+وال(?:موقف(?:ين)?|مواقف|كراج|جراج)$|"
                                 r"\bbetween\s+[^,;.]{1,48}\s+and\s+(?:parking|garage)$", route)):
                return True
        if (re.search(r"مشا[ةه]|(?:^|[^a-z])(?:footpaths?|walkways?|pedestrians?|paths?)(?![a-z])", tag)
                and not re.search(r"^\s*(?:(?:ال)?(?:موقف|مواقف|جراج|كراج)|parking|carport|garage|stall)|و(?:ال)?(?:موقف|مواقف)|and\s+parking", name, re.I)):
            return True
    return bool(_NON_SURFACE.search(own) or re.search(r"path|walk|pedestrian|ممر|ممشى", own)
                or re.match(r"\s*(?:ال)?(?:ممر|ممشى|مدخل)(?!.*و(?:موقف|مواقف))", name))


def _gate(item, size=None) -> dict:
    """A gate as the plan draws it: its side, the centre along it and its width, stated or read
    from its rectangle or span on the edge of a plot of ``size``."""
    gate = {"kind": "gate", "name": _js_text(item.get("name")) if isinstance(item, dict) else ""}
    if isinstance(item, dict):
        for key in ("edge", "x", "width"):
            if key in item:
                gate[key] = item[key]
        if size and not _js_finite(item.get("x")):
            edge, at, width = _gate_measure(item, size)
            if at is not None and width is not None:
                limit = size[0] if edge in ("N", "S") else size[1]
                if at - width / 2 >= -1e-6 and at + width / 2 <= limit + 1e-6:
                    gate.update({"edge": edge, "x": round(at, 6), "width": round(width, 6)})
    return gate


def is_site_fixture(feature, industrial=False) -> bool:
    """A declared object, not a location inferred from its caption."""
    return _kind(feature, "", True, industrial) == OUTLINE


def surface_kind(feature, industrial=False) -> str:
    """What the approved files read a site feature as (site_features): pool, green, deck, paving,
    ramp, steps, gate or UNDRAWN; OUTLINE for a word nobody knows. One with no word is planting."""
    return _kind(feature, "", True, industrial) or _place(feature)


def _measured_site(site):
    """An explicit open/closed decision enables measured site exports.
    Older plans may store a presentation height alone, never an approved perimeter.
    """
    return isinstance(site, dict) and isinstance(site.get("boundary_wall"), bool)


def _items(site, *, industrial=False) -> list:
    """[(record, source item)] in the page's order; record is what siteFeatures returns."""
    out = []
    if not isinstance(site, dict):
        return out

    def listed(key):
        value = site.get(key)
        return value if isinstance(value, list) else []

    size = plot_size(site)
    for f in listed("garden"):
        if isinstance(f, dict) and _rect(f.get("rect")):
            out.append(({"kind": _kind(f, "green", True, industrial), "name": _js_text(f.get("name")), "rect": list(f["rect"])}, f))
    for f in listed("paths"):
        if isinstance(f, dict) and _rect(f.get("rect")):
            out.append(({"kind": "paving", "name": "", "rect": list(f["rect"])}, f))
    for f in listed("features"):
        if not isinstance(f, dict):
            continue
        kind = _kind(f, "", True, industrial)
        # Only an untyped edge marker may stand for a legacy gate. A path
        # or a canopy with no rectangle cannot cut a hole in the perimeter.
        if kind == "gate" or (not kind and not _js_truthy(f.get("rect")) and _js_truthy(f.get("edge"))):
            out.append((_gate(f, size), f))
        elif _rect(f.get("rect")):
            read = kind or _place(f)
            record = {"kind": read, "name": _js_text(f.get("name")), "rect": list(f["rect"])}
            if read == OUTLINE:
                record.update(measured_site_form(f) or {})
            if read == OUTLINE or read == "paving" and (not kind or _KNOWN_BY_NAME.search(record["name"].lower())):
                record["name"] = said_name(f)
                record["named"] = True       # its name is what tells it from a path, so it is written on it
            out.append((record, f))
    for g in listed("gates"):
        if isinstance(g, (dict, list)):
            out.append((_gate(g, size), g))
    return out


def site_features(site, industrial=False) -> list:
    """Python twin of siteFeatures(site, industrial) in public/app/core/site-reading.mjs.

    Kinds are pool / green / deck / paving / ramp / steps / gate / area (OUTLINE). The deck test comes
    before the pool test, so «سطح المسبح» (the pool deck) is a deck, not a second pool.
    A recognised kind, role or type has priority over descriptive words in an id or name.
    Malformed items (a bad rect, a non-object) are skipped; nothing is invented. A
    fountain or a tank is not drawn (undrawn_notes tells the owner); an item nobody knows is OUTLINE.
    ``industrial``: the building is one (is_industrial), so its yard is paved.
    """
    return [record for record, _ in _items(site, industrial=industrial) if record["kind"] != UNDRAWN]


_SIDE_WORDS = {"NORTH": "N", "SOUTH": "S", "EAST": "E", "WEST": "W", **{side: side for side in DIRECTIONS}}


def _side(value):
    """N, S, E or W of a stated side: «S», «south», «S (15 m)»; None for anything else."""
    word = re.match(r"\s*([A-Za-z]+)", value) if isinstance(value, str) else None
    return _SIDE_WORDS.get(word[1].upper()) if word else None


def _street_items(site) -> list:
    """[(side, the item that states it)] of the streets a site records, first stated first."""
    out, site = [], site if isinstance(site, dict) else {}
    for key in ("streets", "street_sides", "street", "street_side"):
        value = site.get(key)
        for item in value if isinstance(value, list) else [value]:
            side = _side((item.get("side") or item.get("edge")) if isinstance(item, dict) else item)
            if side and side not in [known for known, _ in out]:
                out.append((side, item))
    return out


def street_sides(site) -> list:
    """The sides of the plot a street runs along, ["N", ...], the front one first. A designer
    writes them as letters, as {side, width} or as one street: until 25 Dec 2026 each reader took
    some of these, and a street on the drawings was «غير محددة في التصميم» in the review."""
    return [side for side, _ in _street_items(site)]


def record_neighbor_lots(model, brief):
    """Carry a stated parcel boundary to a new plan. Silence is not a land use."""
    from acs_brief_check import plain
    from acs_layout_repair import _protected
    from acs_self_heal import stamp
    site, meta = model.get("site"), model.get("meta") or {}
    if (not isinstance(site, dict) or not isinstance(meta, dict) or not plot_size(site)
            or not isinstance(brief, str) or meta.get("acs_plan_source")
            or any(k in site for k in ("neighbors", "neighbours", "adjacent", "polygon", "boundaries"))
            or any(_protected(o) for o in (model, site, meta))):
        return model
    fronts = street_sides(site)
    if len(fronts) != 1:
        return model
    # One unambiguous street followed by an explicit statement about the rest.
    # Ignore fragments under a negative, multiple frontages or a revised edge.
    text = plain(brief)
    faces = dict(شمال="N", جنوب="S", شرق="E", غرب="W")
    roads = re.findall(r"(?:ال)?شارع(?:\s+من)?(?:\s+(?:جهه|ناحيه))?\s+(?:ال)?(شمال|جنوب|شرق|غرب)", text)
    match = re.search(r"(?:^|[.;؛\n])\s*(?:ال)?شارع(?:\s+من)?(?:\s+(?:جهه|ناحيه))?\s+"
                      r"(?:ال)?(شمال|جنوب|شرق|غرب)(?:يه|ي|ا)?\s*[،,]?\s*و?(?:بقيه|باقي|سائر)\s+"
                      r"(?:الجهات|الحدود|الواجهات|الاضلاع)\s+(?:(?:مجاوره|ملاصقه)\s+ل)?"
                      r"(?:اراض(?:ي)?(?: اخري| مجاوره)?|جيران)(?=\s*(?:[.؛;\n]|$))", text)
    if (not match or len(roads) != 1 or faces[match[1]] != fronts[0]
            or re.search(r"شارع(?:ان|ين)|شوارع|تقاطع شارع|شارع اخر|شارع اضافي|ليس جار|الغاء الجوار", text)
            or re.search(r"\b(?:ال)?(?:جار|جيران)\b|ارض مجاور|اراض مجاور|بقيه الجهات|باقي الجهات|شارع (?:من جهه|في جهه)",
                         text[match.end():])):
        return model
    neighbors = {side: "أرض مجاورة" for side in "NESW" if side != fronts[0]}
    updated = dict(model, site=dict(site, neighbors=neighbors),
                   meta=dict(meta, repairs=list(meta.get("repairs") or [])))
    return stamp(updated, [dict(step="site", kind="added", status="applied", rule="حدود الجوار",
                                text="وُضعت تسمية أرض مجاورة على الجهات الأخرى كما ورد في الوصف.")])


def street_width(site, side):
    """The stated width of the street on one side in metres, or None: its own
    (street_widths_m, or beside its side), else the front street's street_width_m, which
    without street_widths_m stands for every street of the site."""
    def number(value):
        return float(value) if _js_finite(value) and value > 0 else None

    site = site if isinstance(site, dict) else {}
    each = site.get("street_widths_m") if isinstance(site.get("street_widths_m"), dict) else None
    items = dict(_street_items(site))
    if each and number(each.get(side)):
        return number(each[side])
    item = items.get(side)
    if isinstance(item, dict) and (number(item.get("width_m")) or number(item.get("width"))):
        return number(item.get("width_m")) or number(item.get("width"))
    if each is not None and list(items)[:1] != [side]:
        return None
    return number(site.get("street_width_m")) or number(site.get("street_width"))


def plot_size(site):
    """(w, d) of the plot in metres, or None when the site gives no usable size."""
    try:
        w = float(site.get("w") or 0.0)
        d = float(site.get("d") or 0.0)
    except (AttributeError, TypeError, ValueError):
        return None
    return (w, d) if (w > 0 and d > 0 and math.isfinite(w) and math.isfinite(d)) else None


def _level(value):
    """A stated level (metres, the ground floor's finished floor = 0) or None."""
    if _js_finite(value) and LEVEL_RANGE_M[0] <= value <= LEVEL_RANGE_M[1]:
        return float(value)
    return None


def ground_level(site):
    """The natural ground the site states (``ground_level_m``, at or below the floor), or None.

    The clinic states −0.45: its floor stands on a 0.45 m plinth that its ramp and
    steps climb (launch test 2026-12-02, C-2)."""
    value = site.get("ground_level_m") if isinstance(site, dict) else None
    level = _level(value)
    return level if level is not None and level <= 0 else None


DEFAULT_GROUND_TOP = -0.1   # the approved 3D's ground top when the site states none (acs_compiler)
# Material and surface height above the ground. The compiler and IFC marking
# exporter must agree on the surface that carries the parking paint.
SITE_SURFACES = {"paving": ("paving", 0.02), "deck": ("deck_wood", 0.03), "green": ("grass", 0.04)}
STALL_PAINT_H_M = 0.006


def ground_top(site):
    """The top of the plot's ground in the approved 3D and the IFC: the natural ground
    the site states when it lies at or below DEFAULT_GROUND_TOP, else that default."""
    stated = ground_level(site)
    return stated if stated is not None and stated <= DEFAULT_GROUND_TOP else DEFAULT_GROUND_TOP


_SLOPE = re.compile(r"^\s*1\s*:\s*(\d+(?:\.\d+)?)\s*$")


def _access(entry, source, site):
    """The levels and way up of a ramp or steps: from_m (low end), to_m (high end),
    direction (N/S/E/W: the way it climbs, from ``from`` to ``to``), and for steps
    the risers, for a ramp its slope as written («1:12»).

    A written slope its drawn run and rise do not give (beyond SLOPE_TOLERANCE)
    is not printed over the geometry (review 52): the ramp carries the measured
    slope, and ``slope_stated`` the words, for the sheets to say so and the review
    to tell the owner (slope_notes)."""
    low = next((v for v in (_level(source.get(k)) for k in ("from", "from_m")) if v is not None), None)
    high = next((v for v in (_level(source.get(k)) for k in ("to", "to_m")) if v is not None), None)
    if low is None:
        low = ground_level(site)
    if high is None:
        high = 0.0
    direction = source.get("direction")
    direction = direction.upper() if isinstance(direction, str) and direction.upper() in DIRECTIONS else None
    if low is not None and low > high:       # written top-down: the climb is the other way
        low, high = high, low
        direction = {"N": "S", "S": "N", "E": "W", "W": "E"}.get(direction)
    entry.update({"from_m": low, "to_m": high, "direction": direction})
    rise = (high - low) if low is not None else None
    if entry["kind"] == "steps":
        risers = source.get("risers")
        if type(risers) is int and 1 <= risers <= 40:
            entry["risers"] = risers
        elif rise is not None and rise > 0:
            entry["risers"] = max(1, int(round(rise / STEP_RISER_DEFAULT_M)))
        else:
            entry["risers"] = None
    else:
        stated = source.get("slope")
        match = _SLOPE.match(stated) if isinstance(stated, str) else None
        run = None
        if direction is not None:
            run = entry["rect"][3] if direction in ("N", "S") else entry["rect"][2]
        measured = run / rise if rise and rise > 0 and run else None
        if match and float(match.group(1)) > 0:
            entry["slope"] = "1:%s" % match.group(1)
            stated = float(match.group(1))
            if measured is not None and abs(measured - stated) > SLOPE_TOLERANCE * stated:
                entry["slope_stated"] = entry["slope"]
                entry["slope"] = "1:%g" % round(measured, 1)
        elif rise and rise > 0 and run:
            entry["slope"] = "1:%g" % round(run / rise, 1)
        else:
            entry["slope"] = None
    return entry


def slope_notes(site) -> list:
    """Review notes, one per ramp whose written slope its drawn run and rise do
    not give (review 52): told, never blocking, as the back-yard note is."""
    out = []
    for f in survey(site)[0] if isinstance(site, dict) else []:
        if f["kind"] != "ramp" or not f.get("slope_stated"):
            continue
        run = f["rect"][3] if f["direction"] in ("N", "S") else f["rect"][2]
        out.append({"code": "SITE_RAMP_SLOPE_MISMATCH", "severity": "advisory",
                    "message": "«%s»: الميل المكتوب %s لا يطابق أبعاده المرسومة (طوله %s م وارتفاعه %s م، أي ميل %s)، "
                               "فكُتب في المخطط والمجسّم الميل المقاس. لا يمنع ذلك الاعتماد؛ عدّل طول المنحدر "
                               "أو ارتفاعه إن كان الميل المكتوب هو المقصود."
                               % (f["name"] or "منحدر", f["slope_stated"], "%g" % round(run, 2),
                                  "%g" % round(f["to_m"] - f["from_m"], 2), f["slope"])})
    return out


def undrawn_notes(site) -> list:
    """Review notes, one per site item ACS does not draw yet (a fountain, a water tank,
    G-65) or draws as its outline and name only, and one for all its signs, which are named
    «R01», «S02» …: told in plain Arabic, never blocking, never drawn as a garden instead."""
    if not isinstance(site, dict):
        return []
    out, signs = [], []
    for record, item in _items(site):
        if record["kind"] == UNDRAWN and is_sign(item):
            signs.append(record["name"])
        elif record["kind"] == UNDRAWN:
            out.append({"code": "SITE_ITEM_NOT_DRAWN", "severity": "advisory",
                        "message": "«%s» في الموقع لم يُرسم بعد: يرسم ACS حاليًا في الموقع المسابح والمساحات الخضراء "
                                   "والأسطح والممرات والمنحدرات والدرج والبوابات فقط. لا يمنع ذلك الاعتماد."
                                   % (said_name(item) or "عنصر")})
        elif record["kind"] == OUTLINE and record.get("site_form"):
            size = plot_size(site)
            x, z, w, d = record["rect"]
            if not size or min(x, z, size[0]-x-w, size[1]-z-d) < -.01:
                out.append({"code": "SITE_ITEM_NOT_DRAWN", "severity": "advisory",
                            "message": "تعذّر وضع «%s» ضمن حدود الأرض." % (record["name"] or "حاجز")})
        elif record["kind"] == OUTLINE:
            out.append({"code": "SITE_ITEM_OUTLINE_ONLY", "severity": "advisory",
                        "message": "«%s» في الموقع مرسوم بحدوده واسمه فقط، لأن ACS لا يرسم هذا النوع من العناصر بشكله بعد. "
                                   "لا يمنع ذلك الاعتماد." % (record["name"] or "عنصر")})
    if not signs:
        return out[:16]
    names = ["«%s»" % name for name in signs if name.strip()]
    said = ": " + "، ".join(names[:12]) + (" وغيرها" if len(names) > 12 else "") if names else ""
    return out[:15] + [{"code": "SITE_ITEM_NOT_DRAWN", "severity": "advisory",
                        "message": "لوحات الموقع لا تُرسم بعد، وعددها هنا %d%s. لا يمنع ذلك الاعتماد." % (len(signs), said)}]


def _gate_measure(source, size):
    """Resolve an unambiguous gate to side, centre along that side, and opening width.
    The designer may provide redundant representations. Never let a conflicting
    rectangle, span or centre carve a spurious opening in a perimeter.
    """
    if not isinstance(source, dict):
        return None, None, None
    edge = source.get("edge")
    if isinstance(edge, str):
        edge = {"NORTH": "N", "EAST": "E", "SOUTH": "S", "WEST": "W"}.get(edge.upper(), edge.upper())
    rect = _rect(source.get("rect"))
    if rect:
        x, z, w, d = rect
        # Same contact tolerance as the designer's site sheet, in plot metres.
        sides = [s for s, gap in zip("NSWE", (z, z+d-size[1], x, x+w-size[0])) if abs(gap) <= .35]
        if not edge and len(sides) == 1:
            edge = sides[0]
        if edge not in sides:
            return None, None, None
    if edge not in DIRECTIONS:
        return None, None, None
    stated = source.get("span")
    width = source.get("width", source.get("width_m"))
    centres = [source[k] for k in ("x", "z", "offset", "center", "centre") if _js_finite(source.get(k))]
    centre = centres[0] if centres else None
    if centres and max(centres)-min(centres) > .001:
        return None, None, None
    if _js_finite(width) and _js_finite(source.get("width_m")) and abs(width-source["width_m"]) > .001:
        return None, None, None
    spans = []
    if stated is not None:
        if not isinstance(stated, list) or len(stated) != 2 or not all(map(_js_finite, stated)):
            return None, None, None
        spans.append(sorted(stated))
    if rect:
        spans.append((x, x+w) if edge in ("N", "S") else (z, z+d))
    if width is not None and (not _js_finite(width) or width <= 0):
        return None, None, None
    if not spans:
        return edge, centre, width
    a, b = spans[0]
    if (b <= a or any(max(abs(c-a), abs(d-b)) > .001 for c, d in spans[1:])
            or (width is not None and abs(width-(b-a)) > .001)
            or (centre is not None and abs(centre-(a+b)/2) > .001)):
        return None, None, None
    return edge, (a+b)/2, b-a


def survey(site, ids=False, industrial=False):
    """One pass over the site: (surfaces to draw, gates to draw, items not drawn).

    ``ids``: each gate also carries ``source_id`` (its own id, as text), for a
    consumer that names what it draws (the 3D); the sheets' gates stay as they are.
    ``industrial``: is_industrial of the building, whose yard is then paved."""
    items = _items(site, industrial=industrial)
    size = plot_size(site)
    if size is None:
        return [], [], [{"kind": record["kind"], "id": _js_text(source.get("id")) if isinstance(source, dict) else "",
                         "name": record["name"], "reason": "NO_PLOT_SIZE"} for record, source in items]
    w, d = size
    plan, gates, not_drawn, used = [], [], [], set()
    for index, (record, source) in enumerate(items):
        kind = record["kind"]
        raw = source.get("id") if isinstance(source, dict) else None
        if kind == "gate":
            measured_wall = _measured_site(site)
            if measured_wall:
                edge, at, width = _gate_measure(source, size)
            else:
                # Preserve the original centre/width marker convention of legacy sheets.
                edge, at, width = record.get("edge"), record.get("x"), record.get("width")
            if edge not in DIRECTIONS or not _js_finite(at) or (measured_wall and width is None):
                not_drawn.append({"kind": kind, "id": _js_text(raw), "name": record["name"], "reason": "GATE_NOT_PLACED"})
                continue
            width = float(width) if _js_finite(width) and width > 0 else GATE_WIDTH_DEFAULT_M
            span = w if edge in ("N", "S") else d
            u0, u1 = max(0.0, at - width / 2.0), min(span, at + width / 2.0)
            if u1 - u0 <= 1e-6 or (measured_wall and u1-u0 < width-1e-6):
                not_drawn.append({"kind": kind, "id": _js_text(raw), "name": record["name"], "reason": "OUTSIDE_PLOT"})
                continue
            a, b = {"N": ([u0, 0.0], [u1, 0.0]), "S": ([u0, d], [u1, d]),
                    "W": ([0.0, u0], [0.0, u1]), "E": ([w, u0], [w, u1])}[edge]
            gates.append({"name": record["name"], "edge": edge, "a": a, "b": b, "width": round(u1 - u0, 6)})
            if ids:
                gates[-1]["source_id"] = _js_text(raw)
            continue
        if kind == UNDRAWN:
            not_drawn.append({"kind": kind, "id": _js_text(raw), "name": record["name"], "reason": "NOT_DRAWN_YET"})
            continue
        if kind not in SURFACE_KINDS and kind not in ACCESS_KINDS and kind != OUTLINE:
            continue
        x, z, rw, rd = (float(v) for v in record["rect"])
        if not (x >= -0.01 and z >= -0.01 and x + rw <= w + 0.01 and z + rd <= d + 0.01):
            not_drawn.append({"kind": kind, "id": _js_text(raw), "name": record["name"], "reason": "OUTSIDE_PLOT"})
            continue
        node_id = re.sub(r"[^\w.-]", "_", raw)[:60] if isinstance(raw, str) else ""
        if not node_id:
            node_id = "%s_%d" % (kind, index)
        if node_id in used:
            node_id = "%s_%d" % (node_id, index)
        used.add(node_id)
        entry = {"kind": kind, "id": node_id, "source_id": _js_text(raw), "name": record["name"],
                 "rect": [x, z, rw, rd]}
        if record.get("named"):
            entry["named"] = True
        if record.get("site_form"):
            entry.update(site_form=record["site_form"], height_m=record["height_m"])
            if record.get("clear_glass"):
                entry["clear_glass"] = True
        cars = _car_surface(source, "") if kind == "paving" and isinstance(source, dict) else None
        if cars:
            entry["parking"] = True
            count = stall_count(cars)
            if count["undivided"]:
                entry["undivided"] = True
            elif 2 <= count["drawn"] <= 200:
                entry["bays"] = count["drawn"]
        if kind in ACCESS_KINDS:
            _access(entry, source if isinstance(source, dict) else {}, site)
        elif isinstance(source, dict):
            # A landing or path the site states at a level of its own (the clinic's
            # landings stand at the floor, +0.00, on its −0.45 ground).
            level = next((v for v in (_level(source.get(k)) for k in ("elev", "level")) if v is not None), None)
            if level is not None:
                entry["level_m"] = level
        if kind == "pool":
            entry["depth"] = POOL_DEPTH_DEFAULT_M
            for key in ("depth_m", "depth"):
                value = source.get(key)
                if _js_finite(value) and POOL_DEPTH_RANGE_M[0] <= value <= POOL_DEPTH_RANGE_M[1]:
                    entry["depth"] = float(value)
                    break
        plan.append(entry)
    return plan, gates, not_drawn


def site_plan(site, industrial=False) -> list:
    """The site surfaces to draw: pools, greens, decks, paving, ramps and steps on the plot.

    Same reading and the same on-plot test as the ground-floor plan in the page
    (drawSiteFeatures). Gates are lines on the boundary, see :func:`site_gates`.
    Each entry: kind, id (safe inside a node name), source_id, name,
    rect [x, z, w, d], and for a pool its depth (depth_m, else depth, else the
    stated default when neither is a sane number).
    """
    return survey(site, industrial=industrial)[0]


def site_gates(site) -> list:
    """Gates on the plot line: [{name, edge, a: [x, z], b: [x, z], width}].

    As the page draws them: a gate sits on edge N/S/E/W of the plot, centred at x
    (metres along that edge) with its width (1 m when none is given). A gate with
    no edge, or whose position is not a number, is not drawn; one that runs past
    a corner is cut at the corner.
    """
    return survey(site)[1]


def gate_spans(site) -> list:
    """[(edge, from, to, name)] of the gates whose place on the plot line is stated, in metres along
    the edge, measured as access_layout measures them for the review: from a rect or a span, or from a
    centre (GATE_WIDTH_DEFAULT_M wide where no width is given, on a site with no stated wall)."""
    size, out = plot_size(site), []
    for record, source in _items(site) if size else []:
        edge, at, width = _gate_measure(source, size) if record["kind"] == "gate" else (None, None, None)
        if edge is None or at is None or width is None and _measured_site(site):
            continue
        half, limit = (GATE_WIDTH_DEFAULT_M if width is None else width) / 2, size[0] if edge in ("N", "S") else size[1]
        if at - half >= -1e-6 and at + half <= limit + 1e-6:
            out.append((edge, max(at - half, 0.0), min(at + half, limit), record["name"]))
    return out


# ── car parking (launch QA 2026-12-02, V-1) ───────────────────────────────────
# The villa «إطلاق-فيلا» drew «موقف مظلل لسيارتين» as a site feature (kind paving,
# a canopy and two stalls [x, z, w, d] of 3.0 x 5.4): the review said no parking
# was drawn and blocked approval for good (it read stalls as objects only), and
# the plan drew an unlabelled grey box. One reading of what a car parks on and one
# count of it, for the review, the sheets, the report, the 3D, the IFC and the page
# (siteParking() in core/site-reading.mjs, its twin rule for rule): until 25 Dec 2026
# five counts disagreed, and a truck bay or a driveway was numbered as a car stall.
_FOLD = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ـ": None})
STALL_TOL_M = 0.05                 # a stall this much short of the size is that size


def _words(item: dict, key: str) -> str:
    """The item's own words and its list's name, lower case, one alef."""
    parts = [item.get(k) for k in (*OWN_KEYS, "name", "id")] + [key]
    return " ".join(v for v in parts if isinstance(v, str)).lower().translate(_FOLD)


def _stall_rect(stall):
    """A stall as [x, z, w, d], written as that list or as an object with a rect."""
    return _rect(stall.get("rect")) if isinstance(stall, dict) else _rect(stall)


def _car_surface(item: dict, key: str):
    """{name, rect, stalls: [[x, z, w, d], ...], bays} when ``item`` is where cars park, else
    None: its words say car parking (not trucks, forklifts, charging, a driveway or the walk
    between the stalls) and it has a usable rect or stall. ``stalls`` are the stalls drawn in
    it; ``bays`` the number it states (bays, stalls, spaces or count), else None."""
    tag = _words(item, key)
    if not PARKING_WORDS.search(tag) or NOT_CAR_WORDS.search(tag) or _parking_reference(item, key):
        return None
    rect = _rect(item.get("rect"))
    stalls = [list(r) for r in (_stall_rect(s) for s in _stall_list(item)) if r]
    if rect is None and not stalls:
        return None
    bays = next((int(item[k]) for k in PARKING_BAY_KEYS if _js_finite(item.get(k)) and item[k] > 0
                 and float(item[k]).is_integer()), None)      # Number.isInteger(v) && v > 0
    return {"name": _js_text(item.get("name")), "rect": list(rect) if rect else None, "stalls": stalls, "bays": bays}


def _car_room(room):
    """_car_surface of a room of the building. The stalls drawn in it one by one count before any
    number it states and before its size: a design draws a basement's cars as objects of the kind
    «parking» (w, d; ``count`` of them ``pitch`` apart, or ``bays`` side by side in one), as the
    3D and the designer's sheets do. A truck hall has none, whatever stands in it."""
    from acs_plot_rules import STALL_SIDE_MIN_M
    place, stalls = _words(room, ""), []
    for item in (i for key in ("objects", "furniture") if isinstance(room.get(key), list) for i in room[key]):
        if not isinstance(item, dict) or OTHER_WHEELS.search(place) or NOT_CAR_WORDS.search(_words(item, "")):
            continue
        own = " ".join(item[k] for k in OWN_KEYS if isinstance(item.get(k), str)).lower().translate(_FOLD)
        # «stall» alone is a car's place in a car park only (a market has its stalls too).
        car = PARKING_WORDS.search(own) and PARKING_WORDS.search((own + " " + place).replace("stall", ""))
        size = (_rect(item.get("rect")) or [0, 0, item.get("w"), item.get("d")])[2:]
        if not car or _NON_SURFACE.search(own) or not all(_js_finite(v) for v in size) or min(size) < STALL_SIDE_MIN_M:
            continue                                    # a sign, a wheel stop or a painted line is no stall
        (w, d), stated = size, item.get("bays")
        n = int(stated) if _js_finite(stated) and stated >= 1 else stall_count({"stalls": [], "bays": None, "rect": [0, 0, w, d]})["drawn"]
        copies = min(int(item["count"]), 200) if _js_finite(item.get("count")) and item["count"] >= 1 else 1
        cuts = [[0, 0, w / n, d], [0, 0, w, d / n]] if n else []
        stalls += [cut for cut in sorted(cuts, key=lambda cut: -_fit(cut)[0])[:1] for _ in range(n * copies)]
    if not stalls:
        return _car_surface(room, "")
    rect = _rect(room["rect"])                          # one row: the floor holds the cars, however it is painted
    return {"name": _js_text(room.get("name")), "rect": list(rect) if _fit(rect)[1] < 2 else None, "stalls": stalls, "bays": None}


def parking(site) -> list:
    """The car parking surfaces of the site (_car_surface): an item of any list of ``site``
    (features, garden, paths, parking ...) whose words, or its list's name, say so."""
    out = []
    for key, value in site.items() if isinstance(site, dict) else ():
        if isinstance(value, list) and isinstance(key, str):
            out += [found for item in value if isinstance(item, dict) for found in [_car_surface(item, key)] if found]
    return out


def _fit(rect):
    """(stalls, rows): how many stalls of the size a car needs the rectangle holds, laid the better way."""
    from acs_plot_rules import STALL_D, STALL_W
    w, d = rect[2] + STALL_TOL_M, rect[3] + STALL_TOL_M
    ways = [(math.floor(a / STALL_W) * math.floor(b / STALL_D), math.floor(b / STALL_D)) for a, b in ((w, d), (d, w))]
    return max(ways, key=lambda way: (way[0], -way[1]))


def stall_count(surface) -> dict:
    """{drawn, usable, short, undivided, holds} of one parking surface: the stalls drawn in it, else
    the number it states, else those of the one row its size is. ``usable``: those of the size a
    car needs (acs_plot_rules.STALL_W x STALL_D); ``short``: the sizes of the others. Stall
    lines drawn inside a paved surface count by the surface when it holds them at that size:
    the lines mark the bays, the paving is what a car uses (V-1: two 3.0 x 5.4 bays in a
    6.2 x 5.6 carport). ``undivided``: a car park of several rows with no stall drawn or stated
    has no stall that any output may count; ``holds`` is the most its area could take, with no
    way left to drive, for the reviews that ask whether a number is possible at all."""
    from acs_plot_rules import STALL_W
    stalls, rect, bays = surface["stalls"], surface["rect"], surface["bays"]
    if stalls:
        usable = max(sum(min(1, _fit(stall)[0]) for stall in stalls), min(len(stalls), _fit(rect)[0]) if rect else 0)
        return {"drawn": len(stalls), "usable": usable, "undivided": False, "holds": 0,
                "short": [tuple(sorted(s[2:])) for s in stalls if not _fit(s)[0]] if usable < len(stalls) else []}
    room, rows = _fit(rect)
    if not bays and rows > 1:
        return {"drawn": 0, "usable": 0, "undivided": True, "holds": room, "short": []}
    # Two stall widths whichever way it is read is a place for two cars, though short for them.
    drawn = bays or max(1, room, math.floor((min(rect[2:]) + STALL_TOL_M) / STALL_W))
    return {"drawn": drawn, "usable": min(room, drawn), "undivided": False, "holds": 0,
            "short": [tuple(sorted(rect[2:]))] if room < drawn else []}


def _side_by_side(a, b):
    """Whether two rectangles meet along a side, not at a corner only."""
    apart = [max(a[i], b[i]) - min(a[i] + a[i + 2], b[i] + b[i + 2]) for i in (0, 1)]
    return max(apart) <= STALL_TOL_M and min(apart) < -STALL_TOL_M


def car_stalls(model, indoors=None) -> dict:
    """{drawn, usable, short, undivided_m2, holds, places} of a building's car stalls, on its land and
    in its rooms (``indoors`` True or False: only those inside it, or only the others). A car park
    not divided into stalls adds none to ``drawn``: its area is ``undivided_m2`` (stall_count).
    A part of an open car park with no stall drawn or stated in it is counted with the larger part it
    lies against, no wall between them: beside a car park not divided it is no row of its own.
    ``places``: [(storey, "" on the land; the surface's name; its stalls; its undivided area)]."""
    import acs_geometry_contract as GC
    from acs_storey_names import storey_name
    model = model if isinstance(model, dict) else {}
    found = [(False, "", surface, None) for surface in parking(model.get("site"))]
    floors = model["floors"] if isinstance(model.get("floors"), dict) else {}
    levels = [l for l in model["levels"] if isinstance(l, dict)] if isinstance(model.get("levels"), list) else []
    for level in levels:
        template = level.get("template") if level.get("kind") != "roof" else None
        floor = floors.get(template) if isinstance(template, str) else None
        above = GC.rooms_above(model, level) if isinstance(floor, dict) else []
        for room in (floor.get("rooms") if isinstance(floor, dict) else None) or []:
            surface = _car_room(room) if isinstance(room, dict) and _rect(room.get("rect")) else None
            if surface:
                found.append((not GC.exterior_space(room, level.get("index"), above), storey_name(level, levels), surface,
                              template if room.get("walls") in ("none", []) else None))
    halls = [(floor, surface["rect"]) for _, _, surface, floor in found if floor and stall_count(surface)["undivided"]]
    out = {"drawn": 0, "usable": 0, "short": [], "undivided_m2": 0.0, "holds": 0, "places": []}
    for inside, storey, surface, floor in found:
        if indoors is not None and inside is not indoors:
            continue
        count, rect = stall_count(surface), surface["rect"]
        if not (surface["stalls"] or surface["bays"]) and any(
                on == floor and hall[2] * hall[3] > rect[2] * rect[3] and _side_by_side(hall, rect) for on, hall in halls):
            count = dict(count, drawn=0, usable=0, short=[], undivided=True, holds=count["usable"] + count["holds"])
        area = surface["rect"][2] * surface["rect"][3] if count["undivided"] else 0.0
        for key in ("drawn", "usable", "short", "holds"):
            out[key] += count[key]
        out["undivided_m2"] += area
        out["places"].append((storey, surface["name"], count["drawn"], area))
    return out


def _m2(area):
    return ("%.2f" % area).rstrip("0").rstrip(".") + " م²"


def stalls_said(count) -> str:
    """A count of car_stalls as a table cell: «6»، «4، ومساحة وقوف 120 م² غير مقسمة إلى مواقف», "" for none."""
    area = "مساحة وقوف %s غير مقسمة إلى مواقف" % _m2(count["undivided_m2"]) if count["undivided_m2"] else ""
    return "، و".join(part for part in (str(count["drawn"]) if count["drawn"] else "", area) if part)


STALL_FIX = " صحّح التصميم أو غيّر طلبك قبل الاعتماد."       # as every mismatch of the brief check ends


def stalls_against(wanted, found):
    """(state, words) of the number of car stalls the owner stated against ``found`` (car_stalls),
    one answer for every check of the review. «ok»: that many are drawn. «short»: fewer are, and
    nothing else drawn could hold the rest. «undrawn»: a car park not divided into stalls may hold
    the rest; its area is an assumption, told as one and never said to be stalls."""
    if found["usable"] >= wanted:
        return "ok", ""
    here = {}
    for storey, _, drawn, _ in found["places"]:
        if drawn:
            here[storey] = here.get(storey, 0) + drawn
    where = " و".join("%d %s" % (n, "في " + storey if storey else "على الأرض") for storey, n in here.items())
    has = ("%d" % found["drawn"] if not any(here) else where if len(here) == 1 else "%d (%s)" % (found["drawn"], where))
    parks = [(storey, name, area) for storey, name, _, area in found["places"] if area]
    area = " و".join("%s%s%s" % (_m2(a), " في «%s»" % name.strip()[:60] if name.strip() else "",
                                 " (%s)" % (storey or "على الأرض")) for storey, name, a in parks[:3])
    if found["usable"] + found["holds"] >= wanted:
        return "undrawn", ("المواقف: طلبتَ %d، %s. في التصميم مساحة وقوف غير مقسمة إلى مواقف: %s. يفترض ACS من مساحتها "
                           "وحدها أنها تتسع %s، ولم يحسب ممر القيادة. اطلب رسم كل موقف في مكانه للتأكد من العدد." % (
                               wanted, "والمرسوم منها " + has if found["drawn"] else "ولا يظهر منها موقف مرسوم", area,
                               "للباقي" if found["drawn"] else "لها"))
    rest = " ومساحة الوقوف غير المقسمة %s لا تتسع %s." % (area, "للباقي" if found["drawn"] else "لها") if parks else ""
    if not found["drawn"]:
        return "short", "المواقف: طلبتَ %d، ولا توجد مواقف مرسومة في التصميم.%s" % (wanted, rest)
    if not found["short"]:
        return "short", "المواقف: طلبتَ %d، وفي التصميم %s.%s" % (wanted, has, rest)
    from acs_plot_rules import STALL_D, STALL_W
    size = lambda w, d: "%s × %s م" % tuple(("%.2f" % v).rstrip("0").rstrip(".") for v in (w, d))
    return "short", ("المواقف: طلبتَ %d، وفي التصميم %s يصلح منها %d؛ أقل مقاس للموقف %s، والمرسوم %s.%s" % (
        wanted, has + ("،" if any(here) else " مرسومة"), found["usable"], size(STALL_W, STALL_D),
        "، ".join(sorted({size(w, d) for w, d in found["short"]})), rest))


def site_not_drawn(site) -> list:
    """Site items the reader found but cannot place: [{kind, id, name, reason}].

    OUTSIDE_PLOT (a surface or gate off the plot), GATE_NOT_PLACED (no N/S/E/W
    edge or no numeric position) or NO_PLOT_SIZE. Drawings disclose these rather
    than dropping them silently.
    """
    return survey(site)[2]


# The designer draws a wall 20 cm inside the plot. Thickness here is disclosed
# as an assumption, never a customer measurement or a municipal requirement.
BOUNDARY_T_M = .2
ACCESS_TOLERANCE_M = .001


def _overlap(a, b):
    return all(min(a[i]+a[i+2], b[i]+b[i+2])-max(a[i], b[i]) > ACCESS_TOLERANCE_M for i in (0, 1))


def _stall_boxes(surface):
    """The measured stalls of a parking surface: those drawn in it, or itself when it is one."""
    return surface["stalls"] or ([surface["rect"]] if surface["rect"] and surface["bays"] == 1 else [])


def _measured_stalls(site, size, walls=()):
    """([rect], [problem codes]): the stalls that stand on the plot, in their surface and clear of each other."""
    stalls, faults = [], []
    for row in parking(site):
        boxes = _stall_boxes(row)
        if row["bays"] and len(boxes) != row["bays"]:
            faults.append("STALL_NOT_MEASURED")
        for box in boxes:
            if len(stalls) >= 200:
                faults.append("STALL_LIMIT")
                break
            lot = row["rect"] or [0., 0., *size]
            if any(box[i] < max(0., lot[i])-.000001 or
                   box[i]+box[i+2] > min(size[i], lot[i]+lot[i+2])+.000001 for i in (0,1)):
                faults.append("STALL_OUTSIDE")
            elif any(_overlap(box, other) for other in [*stalls, *(wall["rect"] for wall in walls)]):
                faults.append("STALL_OVERLAP")
            else:
                stalls.append(box)
    return stalls, faults


def drawn_stalls(site) -> list:
    """The stall lines of the sheets, the 3D and the IFC: access_layout's, and on a plan whose
    boundary wall was never decided the stalls it measures, when every one of them stands clear."""
    layout, size = access_layout(site), plot_size(site)
    if layout or not size:
        return layout.get("stalls", [])
    stalls, faults = _measured_stalls(site, size)
    return [] if set(faults) - {"STALL_NOT_MEASURED"} else stalls


def access_layout(site, *, review=False):
    """One derived, read-only geometry for the review, drawings and compiler.
    Only measured stalls and gate openings count. A count is not a set of coordinates.
    """
    if not review and not _measured_site(site):
        return {}
    size = plot_size(site)
    if not size:
        return {}
    w, d = size
    t = BOUNDARY_T_M
    height = site.get("boundary_wall_h")
    declared = site.get("boundary_wall")
    requested = declared is True
    problems, walls, gates = [], [], []
    by_side = {side: [] for side in DIRECTIONS}
    def problem(code):
        if code not in problems:
            problems.append(code)
    for record, source in _items(site):
        if record["kind"] != "gate":
            continue
        side, at, width = _gate_measure(source, size)
        if side is None or at is None or width is None:
            problem("GATE_NOT_MEASURED")
            continue
        start, end = at-width/2, at+width/2
        horizontal = side in ("N","S")
        limit = w if horizontal else d
        if start < -1e-6 or end > limit+1e-6 or width < .001:
            problem("GATE_OUTSIDE")
            continue
        tag = _words(source, "")
        use = ("pedestrian" if re.search("pedestrian|walk|مشاة|افراد|راجل", tag) else
               "car" if re.search("car|vehicle|سيار|مركب", tag) else "unknown")
        gates.append({"id": _js_text(source.get("id")), "edge": side, "use": use,
                      "x": at, "width": width, "name": record["name"]})
        by_side[side].append((start, end))
    for side in DIRECTIONS:
        cuts = sorted(by_side[side])
        if any(left[1] >= right[0] for left, right in zip(cuts, cuts[1:])):
            problem("GATE_OVERLAP")
        if requested and any(a < t-1e-6 or b > (w if side in ("N","S") else d)-t+1e-6 for a, b in cuts):
            problem("GATE_CORNER")
    if requested:
        if not _js_finite(height) or not 0 < height <= 6:
            problem("BOUNDARY_HEIGHT")
        if not gates:
            problem("BOUNDARY_NO_GATE")
        if min(size) <= 2*t:
            problem("BOUNDARY_TOO_SMALL")
        if not problems:
            for side in DIRECTIONS:
                horizontal = side in ("N", "S")
                # The N/S runs own the four corners, avoiding doubled solids.
                at, limit = (0., w) if horizontal else (t, d-t)
                for a, b in sorted(by_side[side])+[(limit, limit)]:
                    if a > at:
                        rect = ([at, 0. if side == "N" else d-t, a-at, t] if horizontal else
                                [0. if side == "W" else w-t, at, t, a-at])
                        walls.append({"edge": side, "rect": rect})
                    at = b
    stalls, faults = _measured_stalls(site, size, walls)
    for code in faults:
        problem(code)
    if not (requested or declared is False or gates or problems or stalls):
        return {}
    return {"walls": walls, "height_m": height if walls else None, "thickness_m": t if walls else None,
            "gates": gates, "stalls": stalls, "problems": problems}


def stall_paint(stall, ground, plan):
    """Base elevation and four disjoint paint strips inside a measured stall.

    Use the highest enclosing surface, including an explicit +0.00 landing
    over lower ground. Paint thickness is a drawing convention.
    """
    x, z, w, d = stall
    t = min(.075, w / 4, d / 4)
    base = ground
    for surface in plan:
        if surface["kind"] not in SITE_SURFACES:
            continue
        a, b, width, depth = surface["rect"]
        if a <= x and b <= z and a + width >= x + w - 1e-6 and b + depth >= z + d - 1e-6:
            base = max(base, ground + SITE_SURFACES[surface["kind"]][1], surface.get("level_m", ground))
    return base, ((x, z, w, t), (x, z + d - t, w, t),
                  (x, z + t, t, d - 2*t), (x + w - t, z + t, t, d - 2*t))


_ACCESS_NOTES = {
    "GATE_NOT_MEASURED": "حدّد ضلع كل بوابة ومركزها وعرضها، أو مستطيلها على الحد. طابق القياسات عند تكرارها.",
    "GATE_OUTSIDE": "عرض البوابة يتخطى حد الأرض أو لا يكفي لرسم الفتحة.",
    "GATE_OVERLAP": "تتداخل فتحتان على ضلع واحد أو تتلامسان. افصل بينهما.",
    "GATE_CORNER": "تتقاطع فتحة البوابة مع ركن السور.",
    "BOUNDARY_HEIGHT": "يلزم ارتفاع سور بالمتر ضمن مدى الرسم حتى ٦ م.",
    "BOUNDARY_NO_GATE": "يلزم تحديد موقع فتحة في السور وعرضها للوصول إلى الأرض.",
    "BOUNDARY_TOO_SMALL": "لا تتسع الأرض للسور المرسوم.",
    "STALL_NOT_MEASURED": "حدّد مستطيل كل موقف بالمتر. العدد وحده لا يحدد مواقع السيارات.",
    "STALL_OUTSIDE": "يخرج أحد المواقف عن الأرض أو عن المساحة المخصصة للوقوف.",
    "STALL_OVERLAP": "يتداخل موقف مع موقف آخر أو مع السور.",
    "STALL_LIMIT": "تجاوز عدد المواقف حد الرسم. راجع توزيعها قبل الاعتماد.",
}


def _gate_conflict_words(gates):
    """Locate the first conflict already reported by access_layout on a requested wall.
    Use the measured spans so gates with missing or repeated names remain distinguishable.
    """
    def metres(value):
        return ("%.3f" % max(0., value)).rstrip("0").rstrip(".")

    for side, label in (("N", "الشمالي"), ("S", "الجنوبي"), ("E", "الشرقي"), ("W", "الغربي")):
        spans = sorted((g["x"] - g["width"]/2, g["x"] + g["width"]/2) for g in gates if g["edge"] == side)
        for (a, b), (c, d) in zip(spans, spans[1:]):
            if b < c:
                continue
            start = "الغربي" if side in ("N", "S") else "الشمالي"
            return (f"تعذّر رسم السور بالقياسات الحالية. على الضلع {label} تتلامس فتحتان أو تتداخلان. "
                    f"الأولى من {metres(a)} إلى {metres(b)} م والثانية من {metres(c)} إلى {metres(d)} م "
                    f"بالقياس من الطرف {start}. اترك جزءًا من السور بينهما مع الحفاظ على عرض كل مدخل.")
    return _ACCESS_NOTES["GATE_OVERLAP"]


# Match only a height attached to the site boundary. The quantity in «سور و٣
# مواقف», a warehouse clear height, or the width of a gate is not wall height.
# Keep this vocabulary in sync with the optional brief-decisions questions.
_WITHOUT = r"(?:بدون|بلا|دون|من غير|لا اريد|مابي|مابغى|ما\s*(?:ابي|ابغى|نبي))"
_BOUNDARY = r"(?:سور|سياج)ا?(?![ء-ي])"
_LOCAL_RAIL = re.compile(
    rf"{_BOUNDARY}(?=\s+(?:(?:حول|على|عند)\s+)?(?:ال|لل|ل)?(?:مسبح|سطح|درج|شرف[ةه]|سلم|بلكون[ةه])\b)")
_BOUNDARY_PLACE = r"(?:\s+(?:ال)?خارجي)?(?:\s+(?:على حدود|حول|محيط)\s+(?:ال)?ارض)?"
_PARTIAL_SIDES = (r"(?:(?:من|على)\s+)?(?:(?:3|ثلاث[ةه]?)\s+(?:جهات|اضلاع)|جهتين|جهتان|ضلعين|ضلعان"
                  r"|جه[ةه] واحد[ةه]|ضلع واحد|(?:ال)?(?:جانبين|جوانب)(?: والخلف)? فقط)")
_NO_PARTIAL = re.compile(rf"(?:^|\W)و?{_WITHOUT}\s+(?:ال)?{_BOUNDARY}\s+(?:ال)?جزئيا?\b")
_PARTIAL = re.compile(
    rf"(?:^|\W)و?ب?(?:ال)?{_BOUNDARY}{_BOUNDARY_PLACE}\s+(?:(?:ال)?جزئيا?|{_PARTIAL_SIDES})\b"
    rf"|(?:^|\W)و?{_WITHOUT}\s+(?:ال)?{_BOUNDARY}\s+(?:ال)?(?:امامي|خلفي|جانبي)\b"
    r"|\b(?:partial (?:boundary wall|fence)|(?:no|without a) front (?:boundary wall|fence))\b")
_HEIGHT_SUBJECT = rf"{_BOUNDARY}{_BOUNDARY_PLACE}(?:\s+(?:(?:ال)?جزئيا?|{_PARTIAL_SIDES}|كاملا?))?"
_HEIGHT = re.compile(
    rf"(?:^|\W)(?:و?ب?(?:ال)?{_HEIGHT_SUBJECT}\s*(?:ب?ارتفاع(?:ه)?\s*)?"
    rf"|و?ارتفاع\s+(?:ال)?{_HEIGHT_SUBJECT}\s*"
    r"|(?:boundary wall|fence)\s+(?:height\s*)?)"
    r"[:=]?\s*(\d{1,4}(?:[.،,]\d+)?)\s*(متر|مترا|امتار|م|m|سم|cm|مم|mm)\b"
)
# Early versions of the “height in metres” card stored just the number.
# A bare number elsewhere in the brief carries no implicit unit.
_HEIGHT_ANSWER = re.compile(r"^ارتفاع السور:[ \t]*(\d{1,3}(?:[.،,]\d+)?)[ \t]*\.[ \t]*$", re.M)
_GATE_ANSWER = re.compile(
    r"^(?:عدد )?بوابات (?:ال)?(مشاة|سيارات)[ \t]*[:=][ \t]*(\d{1,4})[ \t]*\.?[ \t]*$", re.M)


def _boundary_heights(text):
    def metres(value, unit):
        factor = 100 if unit in ("سم", "cm") else 1000 if unit in ("مم", "mm") else 1
        return float(value.replace("،", ".").replace(",", ".")) / factor

    return ([metres(number, unit) for number, unit in _HEIGHT.findall(text)] +
            [metres(number, "م") for number in _HEIGHT_ANSWER.findall(text)])


def _brief_text(brief):
    text = re.sub(r"[ً-ْ]", "", str(brief or "").lower().translate(_FOLD))
    return text.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩٫۰۱۲۳۴۵۶۷۸۹", "0123456789.0123456789"))


def _boundary_text(text):
    # «ما أبي سور جزئي» does not forbid a full enclosure. A rail around
    # the swimming pool, roof or stairs describes only that feature.
    return _NO_PARTIAL.sub(" ", _LOCAL_RAIL.sub("", re.sub(r"[ \t]+", " ", text)))


def partial_boundary(brief):
    """A wall on selected sides cannot be represented by boundary_wall=True."""
    return bool(_PARTIAL.search(_boundary_text(_brief_text(brief))))


# The lines the page writes for its own questions about the land («بوابات السيارات: بدون بوابة سيارات.»):
# he pressed or typed the answer, so it holds; the same words in his sentences are asked about.
_ANSWERED = re.compile(r"^(?:حدود الارض|ارتفاع السور|(?:عدد )?بوابات (?:ال)?(?:مشا[ةه]|سيارات))[ \t]*[:=]")


def _answered(text, match):
    """Does ``match`` stand in a line the page wrote for its own question?"""
    return bool(match) and bool(_ANSWERED.match(text[text.rfind("\n", 0, match.end()-1)+1:]))


def access_findings(site, brief, advisory_only=False, model=None):
    """Check explicit brief clauses against measurable geometry, never municipal rules."""
    layout = access_layout(site, review=True)
    text = _brief_text(brief)
    boundary_text = _boundary_text(text)
    partial = _PARTIAL.search(boundary_text)
    negative = not partial and re.search(
        rf"(?:^|\W)و?{_WITHOUT}\s+(?:(?:ال)?{_BOUNDARY}|احاطة\b)"
        r"|(?:^|\W)(?:ال)?ارض مفتوح[ةه](?=\s*(?:[،,.؛]|$))"
        r"|\b(?:no|without(?: a)?)\s+(?:fence|boundary wall)\b", boundary_text)
    heights = _boundary_heights(boundary_text)
    # A relative distance («متر جهة السور») does not request a new wall.
    wanted = re.search(
        rf"(?:^|[^ء-ي])و?(?:(?:(?:مع|اريد|ابي|ابغى|اضف|ضع|انشاء|بناء)\s+(?:ال)?|ب){_BOUNDARY}"
        rf"|{_BOUNDARY}(?=\s*(?:على حدود|حول|محيط|خارجي|كامل|بارتفاع|الارض|ارض|مع بوابات|وبواب|[،,.]|$)))",
        boundary_text)
    positive = not (partial or negative) and (heights or wanted)
    findings = []

    def add(code, message, block=True, **told):
        """``told``: what was read in his sentences and what the site has, for the findings that rest
        on such a reading: he is asked about them (acs_brief_check.ask). The others hold."""
        found = {"code": "SITE_"+code, "message": message,
                 "severity": "error" if block and not advisory_only else "advisory"}
        if told and found["severity"] == "error":
            from acs_brief_check import ask
            found["ask"] = ask(**told)
        findings.append(found)

    declared = isinstance(site, dict) and site.get("boundary_wall") is True
    if partial:
        if declared:
            add("BOUNDARY_PARTIAL_FULL", "طلبت سورًا جزئيًا. السور المرسوم يحيط بالأرض من الجهات الأربع. راجع الحدود قبل الاعتماد.",
                **({} if _answered(boundary_text, partial) else {
                    "understood": "سور جزئي", "drawn": "سور حول الأرض كلها", "tick": "أقبل السور حول الأرض كلها"}))
        else:
            add("BOUNDARY_PARTIAL_PENDING", "لم يُرسم السور الجزئي. راجع الأضلاع المطلوبة وفتحاتها مع المصمّم.", False)
    elif negative and declared:
        add("BOUNDARY_UNWANTED", "طلبت أرضًا بدون سور، والنسخة تتضمن سورًا. احذف السور أو صحّح الوصف.",
            **({} if _answered(boundary_text, negative) else {
                "understood": "أرض بلا سور", "drawn": "سور حول الأرض", "tick": "وجود السور يناسبني", "own": True, "held_out": True}))
    elif positive:
        typed = [h for line in boundary_text.splitlines() if _ANSWERED.match(line) for h in _boundary_heights(line)]
        if not declared:
            add("BOUNDARY_MISSING", "طلبت سورًا للأرض. حدّد ارتفاع السور ومواضع البوابات وعروضها في المخطط.",
                **({} if typed or _answered(boundary_text, wanted) else {
                    "understood": "سور حول الأرض", "drawn": "لا سور", "tick": "أقبل التصميم بلا سور"}))
        elif layout.get("height_m") and any(abs(layout["height_m"]-h) > ACCESS_TOLERANCE_M for h in heights):
            off = [h for h in dict.fromkeys(heights) if abs(layout["height_m"]-h) > ACCESS_TOLERANCE_M]
            metres = lambda h: ("%.2f" % h).rstrip("0").rstrip(".") + " م"
            told = {} if set(off) & set(typed) else {
                "understood": "سور ارتفاعه " + " و".join(metres(h) for h in off), "drawn": metres(layout["height_m"]),
                "tick": "أقبل ارتفاع السور %s بدل %s" % (metres(layout["height_m"]), metres(off[0]))}
            add("BOUNDARY_MISMATCH", "ارتفاع السور المرسوم يختلف عن الارتفاع المطلوب في الوصف.", **told)
    if declared and not layout:
        add("PLOT_SIZE_MISSING", "حدّد أبعاد الأرض بالمتر للتحقق من السور والبوابات.")
    for problem in layout.get("problems", []):
        note = _gate_conflict_words(layout["gates"]) if declared and problem == "GATE_OVERLAP" else _ACCESS_NOTES[problem]
        add(problem, note, bool(declared or positive))
    if declared and model and layout:
        floor = next((level.get("template") for level in model.get("levels", []) if level.get("index") == 0), None)
        rooms = model.get("floors", {}).get(floor, {}).get("rooms", [])
        occupied = [_rect(room.get("rect")) for room in rooms if room.get("walls") not in ("none", [])]
        if any(_overlap(rect, wall["rect"]) for rect in occupied if rect for wall in layout["walls"]):
            add("BOUNDARY_ROOM", "يمر السور داخل مساحة مبنية في الدور الأرضي. راجع حدود المبنى وموضع السور.")
        if any(_overlap(rect, stall) for rect in occupied if rect for stall in layout["stalls"]):
            add("STALL_ROOM", "يتداخل موقف خارجي مع مساحة مبنية في الدور الأرضي. راجع مواضع المواقف.")
    if layout.get("walls"):
        add("BOUNDARY_ASSUMPTION", "سُمك السور المفترض ٢٠ سم داخل حدود الأرض. تظهر فتحات البوابات بعروضها دون ضلف.", False)
    def check_gates(label, count, explicit=True, typed=False):
        use = "pedestrian" if label in ("مشاة", "مشاه") else "car"
        n = sum(g["use"] == use for g in layout.get("gates", []))
        if n != count and (explicit or not n):
            whose = " للمشاة" if use == "pedestrian" else " للسيارات"
            gates = ar_count(count, "بوابة واحدة", "بوابتان", "بوابات", "بوابة") if count and explicit else "بوابات"
            told = {} if typed else {
                "understood": ("" if count else "بلا ") + gates + whose, "drawn": str(n) if n else "لا يوجد",
                "tick": ("أقبل %d بدل %d" % (n, count) if n and count else "أقبل التصميم بلا بوابات" + whose if count
                         else "وجود بوابات%s يناسبني" % whose), "own": not count, "held_out": not count}
            add("GATES_"+use.upper(), "عدد فتحات بوابات %s المحددة بالقياس %d، والمطلوب %d." % (label, n, count), **told)

    # Read a numeric answer before removing its heading. A heading is not
    # itself a request for a gate (e.g. «بوابات السيارات: بدون بوابة سيارات.»).
    for label, number in _GATE_ANSWER.findall(text):
        check_gates(label, int(number), typed=True)
    clauses = re.sub(r"(?m)^(?:عدد )?بوابات (?:ال)?(?:مشاة|سيارات)[ \t]*[:=][ \t]*", "\0", text)
    for match in re.finditer(r"(?:^|\W)و?ب?(?:(\d{1,4})\s*)?(بوابتين|بوابتان|بوابات|بواب[ةه])\s+(?:لل|ال|ل)?(مشا[ةه]|سيارات|سيار[ةه]|مركبات)\b", clauses):
        count = int(match[1]) if match[1] else (2 if match[2] in ("بوابتين", "بوابتان") else 1)
        before = clauses[max(0, match.start()-35):match.start()].rstrip()
        if re.search(_WITHOUT + "$", before):
            count = 0
        elif (not match[1] and match[2] in ("بوابة", "بوابه") and
              re.search(r"(?:قريب[ةه]? من|بالقرب من|بجوار|بجانب|مقابل)$", before)):
            add("GATE_PROXIMITY", "ذُكر موضع بالنسبة إلى بوابة. لم يُتحقق من المسافة إلى المدخل.", False)
            continue
        check_gates(match[3], count, match[2] != "بوابات" or bool(match[1]) or not count,
                    typed=clauses[clauses.rfind("\n", 0, match.end()-1)+1:].startswith("\0"))
    parking_count = re.search(r"(?:^|\W)[وب]?(?:(\d{1,3})\s*مواقف|موقفين|موقفان)\b(?!\s+ل?(?:ال)?شاحن)", text)
    if parking_count:
        count = int(parking_count[1] or "2")
        # The stalls the brief check counts, on the land and in the building, less those that
        # stand on one another or off the land (named above). Their size is the brief check's note.
        found = car_stalls(model if model else {"site": site})
        refused = sum(len(_stall_boxes(row)) for row in parking(site)) - len(layout.get("stalls", [])) if layout else 0
        n = found["drawn"] - refused
        # The residential projection can draw the individual bays from the
        # stamped front setback. Use those rectangles only if there is no
        # physical parking layout or wall to contradict them. Never substitute
        # the general capacity estimate, or double-count two representations.
        if not n and not (positive or declared or layout.get("problems")) and model and not parking(site):
            import acs_plot_rules as plots
            meta = model.get("meta")
            rules = plots.usable(meta.get(plots.META_KEY)) if isinstance(meta, dict) else None
            if rules and plot_size(site) and all(
                    abs(a-b) < 1e-6 for a, b in zip(plot_size(site), (rules["land"]["w"], rules["land"]["d"]))):
                n = len(plots.requested_stalls(model, rules))
        places = found["places"] if not refused else [("", "", n - sum(p[2] for p in found["places"] if p[0]), 0.0)] + [
            p for p in found["places"] if p[0]]
        state, words = stalls_against(count, dict(found, drawn=n, usable=n, short=[], places=places))
        if state != "ok":
            from acs_brief_check import stalls_told
            add("STALL_COUNT", words + (STALL_FIX if state == "short" else ""), state == "short",
                **stalls_told(count, dict(found, drawn=n, usable=n)))
        elif n > count:            # more than he asked for is his to keep or to remove, never a fault
            add("STALL_COUNT", "المواقف: طلبتَ %d، وفي التصميم %d. احذف الزائد إن لم تكن تريده." % (count, n), False)
    return findings
