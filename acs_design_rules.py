"""What the review of this kind of building measures, said to the designer who draws it.

The audit of 25 Dec 2026: the review counts people, sizes, exits and docks by its own tables,
and the designer who draws the building was never told them, nor the words the tables know. A
design came back with notes its designer could have avoided.

``text(brief, chosen)`` is the block both design services are sent (acs_agent_designer._task and
acs_openai_design.request), before the owner's brief: the exact meta.type, the room words the
checks of that type read (``roles``), and the numbers they hold. Every number comes from the
check's own constant or table, never typed here, so the two cannot part. The words are the
packs' tables and, for the checks that keep none, the lists below;
tests/remediation/test_design_rules.py collects the words each check compares from its source
and fails when none of a group is told.

The type is the one the design is then checked as (acs_programs.checked_type), so a car workshop
is told the general exit rules it is reviewed by and not a factory's. Standard library and ACS's
check modules only; nothing here reaches the customer.
"""
from __future__ import annotations

import functools
import math
import re

HOMES = frozenset({"residential", "villa", "apartment"})
CORE = ("corridor", "lobby", "entrance", "stairs", "elevator", "shaft")
OUTSIDE = ("porch", "balcony", "terrace", "courtyard", "garden", "parking", "pool", "roof_deck")

# Rooms of a home, one word for each use, as acs_dwelling_zoning and acs_residential_access read them.
HOME_ROLES = ("majlis", "dining", "living", "kitchen", "pantry", "bedroom", "maid_room", "driver_room", "guard_room",
              "office", "bathroom", "guest_wc", "toilet", "basin_room", "dressing", "laundry", "storage",
              "mechanical", "electrical")
# Rooms of a home the checks tell apart by their Arabic name: the role stays the one before it.
HOME_NAMES = (("bedroom", "غرفة نوم رئيسية"), ("bedroom", "غرفة نوم الضيوف"), ("majlis", "مجلس نساء"),
              ("dining", "مقلط"), ("lobby", "مدخل الضيوف"))
# Rooms and zones of a store or a factory (warehouse_planning, acs_plan_integrity).
INDUSTRIAL_ROLES = ("storage", "picking", "packing", "staging", "receiving", "shipping", "crossdock", "qc",
                    "production", "assembly", "workshop", "maintenance", "cold_storage", "freezer", "charging",
                    "office", "open_office", "staff_room", "meeting_room", "reception", "prayer_room", "toilet",
                    "canteen", "guard_room", "electrical", "mechanical", "pump", "it", "truck_court",
                    "loading_apron")
# Rooms of a public building that has no table of its own (a restaurant, a hall, a bank, a car workshop).
PUBLIC_ROLES = ("hall", "showroom", "shop", "restaurant", "cafe", "classroom", "waiting_room", "multipurpose",
                "prayer_room", "meeting_room", "reception", "office", "open_office", "staff_room", "workshop",
                "kitchen", "bedroom", "bathroom", "toilet", "storage", "mechanical", "electrical", "guard_room")
# Words a pack's checks compare beside its tables: the yard a school's pupils are given, the WCs and
# open spaces every pack leaves out of its people counts.
PACK_ROLES = {
    "office": ("toilet",),
    "retail": ("majlis", "dining", "bathroom", "maid_room", "toilet"),
    "school": ("playground", "entrance"),
    "mosque": ("sahn", "elevator", "lobby"),
    "hotel": ("entrance", "toilet"),
    "healthcare": ("lobby", "shaft"),
}


def _m(value):
    """A least size as the text writes it, never under what the check holds: 1.118 -> 1.12, 16.0 -> 16."""
    return "%g" % (math.ceil(value * 100 - 1e-6) / 100)


def _most(value):
    """A greatest size, never over what the check holds: 60.96 -> 60.9."""
    return "%g" % (math.floor(value * 10 + 1e-6) / 10)


def _each(value):
    """The floor one person is counted at: 9.290304 -> 9.3."""
    return "%g" % round(value, 1 if value >= 2 else 2)


_SHOPS, _OFFICES = frozenset({"retail", "commercial"}), "مكاتب"
# A use named as part of another: «مع مستودع», «فيه مسجد», «ومحل», «و3 أرصفة تحميل».
_JOINED = re.compile(r"(?:^|\s)(?:و(?:ال)?|و?(?:مع|معه|معها|فيه|فيها|به|بها|يضم|تضم|يشمل|تشمل|يحتوي|تحتوي|علي)\s+(?:ال)?)"
                     r"(?:[\d٠-٩]+\s+)?$")


@functools.lru_cache(maxsize=1)
def _names():
    """What names a building in the owner's words: the strong words of the programs with their
    guards, as read_type weighs them, and the whole words of building_words.other_use and
    design_words (acs_programs.json), all in folded letters."""
    import acs_programs as P
    more = P.REGISTRY["design_words"]
    words = dict(P.BUILDING_WORDS["other_use"], **more["words"])
    # Two of a thing are the thing: عيادتين (word_stems), and محلين, دكانان («محلين تحت وفوقهم شقق»).
    whole = [(w, pid, re.compile(P.fold(P.words_pattern(["(?P<word>%s%s)" % (
        P.word_stems([w], dual=True)[0], "" if " " in w or w.endswith("ة") else "(?:ين|ان)?")]))))
             for w, pid in words.items()]
    strong = [(P.fold(w.lower()), pid, {k: [P.fold(x) for x in v] for k, v in (program.get("guards") or {}).get(w, {}).items()})
              for pid, program in P.PROGRAMS.items() for w in program.get("strong", [])]
    return whole, strong, re.compile(r"(?:^|\s)(?:ال)?(?:" + "|".join(P.fold(w) for w in more["ground"]) + r")\s+$")


def _named(text):
    """[(start, end, program id, word)] of the buildings ``text`` (folded, lower case) names,
    in its order: the longest name at a place («معرض سيارات», not «معرض»), and no name ruled out
    («بدون محلات»), of a place beside («مقابل المدرسة») or of the land («أرض سكنية»)."""
    import acs_programs as P
    import acs_residential_access as RA
    whole, strong, ground = _names()
    found = [(m.start("word"), m.end("word"), pid, P.fold(word)) for word, pid, pattern in whole
             for m in pattern.finditer(text)]
    for word, pid, guard in strong:
        at = P._found(text, word, guard)
        while at >= 0:
            found.append((at, at + len(word.rstrip()), pid, word))
            at = P._found(text, word, guard, at + 1)
    beside, ruled_out, out = re.compile(P.place_before() or "(?!)"), RA._ruled_out(), []
    for start, end, pid, word in sorted(found):
        if any(s <= start and end <= e and e - s > end - start for s, e, _, _ in found):
            continue
        token = max(text.rfind(c, 0, start) for c in " \n\t،,.:؛()/") + 1
        before = text[max(0, token - 40):token]
        # Room descriptions and adjectives can also match the whole-word list.
        # Scope a pantry to its own use, not a separate industrial building.
        component = ((pid == "warehouse" and word.strip() == "مستودع" and
                      re.match(r"\s+ل?ادوات (?:الحديقه|التنظيف)(?!\w)", text[end:]))
                     or (pid == "warehouse" and word.strip() == "مخزن" and
                         re.match(r"\s+(?:ال)?مواد (?:ال)?غذاي?ئيه (?:ملاصق|مجاور|بجانب|بجوار) (?:ل?ل|ال)مطبخ", text[end:]))
                     or (pid == "retail" and word == "محل" and
                         re.match(r"ي(?:ه|ين)?(?!\w)", text[end:]) and text[token:start].endswith("ال")
                         and re.search(r"(?:حجر|خشب|طراز|رخام|تصميم|طابع|تراث|معمار)\s+$", before)))
        if component or beside.search(before) or ruled_out.search(before) or (word.startswith("سكني") and ground.search(before)):
            out.append((start, end, None, word))
        else:
            out.append((start, end, pid, word))
    return out


def _building(brief, chosen=None):
    """(program id or None, sure): what the design of this brief is to be, and whether the brief
    can mean nothing else. The owner's own choice first; else his words. A building named with a
    second use is never ordered as one of them for certain, and shops under flats or beside offices
    are a building whose shops are reviewed (audit of 25 Dec 2026, second check)."""
    import acs_programs as P
    import acs_residential_access as RA
    choice = P.chosen_type(chosen, brief)
    if choice:
        return P.checked_type(choice), True
    text = P.owner_words(brief).lower()
    folded = P.fold(text)                                  # the same length: a place in one is its place in the other
    named = _named(folded)
    for start, end, pid, _ in named:
        if pid is None:                                    # ruled out, or a neighbour: not read as his building
            text = text[:start] + " " * (end - start) + text[end:]
    named = [n for n in named if n[2]]
    read = P.read_type(text)
    kind, first = read["type"] if read["score"] else None, named[0][0] if named else 0
    if not named:
        return (P.checked_type(kind) if kind else None), read["confident"]
    sure = read["confident"]
    if kind in HOMES:                                      # a store named beside a house is its store room,
        named = [n for n in named if P.PROGRAMS[n[2]].get("domain") != "industrial"] or named
        sure = sure and named[0][0] == first               # but one named before it can be a building of its own
    ids = {pid for _, _, pid, _ in named}
    # The building's own name is the first; the reading stands unless it only names a part of that one.
    own = kind if any(n[:3] == (*named[0][:2], kind) for n in named) else named[0][2]
    if own not in HOMES and all(_JOINED.search(folded[:start]) for start, _, pid, _ in named if pid == kind):
        kind = own
    lived = any("سكني" in word for _, _, _, word in named)
    house = kind == "villa" or (kind == "residential" and not lived)
    flats, block = lived or RA._said(RA._FLAT, folded), "apartment" in ids
    shops, offices = bool(_SHOPS & ids), "office" in ids
    if "mixed_use" in ids or (shops and not house and own in HOMES | _SHOPS and (flats or (block and not offices))):
        kind = "mixed_use"
    elif shops and offices and own in _SHOPS | {"apartment", "office"}:
        kind = "commercial"
    elif block and offices and not flats:
        kind = "office"
    parts = {P.family(pid) for _, _, pid, word in named if word != _OFFICES or kind in HOMES}
    return P.checked_type(kind), bool(sure and kind == read["type"] and parts <= {P.family(kind)})


def kind_of(brief, chosen=None):
    """The program id a design of this brief is checked as, or None when nothing names its use."""
    return _building(brief, chosen)[0]


def family(kind):
    """'home', 'store', the name of the type's pack, or 'public': whose numbers the review holds."""
    import acs_programs as P
    import acs_type_review as TR
    if kind in HOMES:
        return "home"
    packs = TR.SPEC["packs"]
    if kind and (packs.get(kind) or packs.get(P.treated_as(kind))):
        return packs.get(kind) or packs[P.treated_as(kind)]
    if kind:
        import warehouse_planning as WP
        if WP.is_warehouse({"meta": {"type": kind}}):
            return "store"
    return "public"


def _pack(name):
    import acs_type_review as TR
    return __import__(TR.SPEC["pack_modules"][name])


def _with_homes(kind):
    """True for a building with a pack of its own whose flats the review also holds as homes: a mixed one."""
    import acs_type_review as TR
    return kind not in HOMES and kind in TR.SPEC["dwelling_types"]


def roles(kind):
    """Every room word the designer of this kind is told, once each, in the order they are told."""
    group = family(kind)
    if group == "home":
        words = HOME_ROLES
    elif group == "store":
        words = INDUSTRIAL_ROLES
    elif group == "public":
        words = PUBLIC_ROLES
    elif group == "healthcare":
        import acs_healthcare_program as HC
        words = tuple(sorted(HC.TYPOLOGY_ROLES[kind])) + PACK_ROLES[group]
    else:
        pack = _pack(group)
        words = tuple(pack.ROOM_TABLE) + tuple(pack.LOADS) + PACK_ROLES[group] + (HOME_ROLES if _with_homes(kind) else ())
    return tuple(dict.fromkeys(words + CORE + OUTSIDE))


def _words(said, words):
    """The words not yet said."""
    return ", ".join(w for w in words if w not in said)


def _home_sizes():
    """{role: (area or None, width)} of the rooms people live in (acs_room_minimums.json, as the review reads it)."""
    import acs_residential_access as RA
    return {role: (row.get("min_area_m2"), row["min_width_m"]) for row in RA._MINIMUM_TABLE["rooms"] for role in row["roles"]}


def _sizes(rows):
    """(«majlis, dining 11.2/2.8; ...», the words said) from {word: (area or None, width)}."""
    groups = {}
    for word, (area, width) in rows.items():
        groups.setdefault((_m(area) + "/" if area else "-/") + _m(width), []).append(word)
    return "; ".join(", ".join(words) + " " + size for size, words in groups.items()), {w.strip("*") for w in rows}


def _storeys(brief):
    """The storeys the brief asks for, a basement counted; 0 where it gives no number."""
    import acs_brief_check as BC
    import acs_plot_rules as PR
    import acs_storey_names as SN
    told = [r.get("expected") for r in BC.extract(brief) if r.get("metric") == "level_count"] if isinstance(brief, str) else []
    below = bool(told and SN.BASEMENT_ASKED.search(brief) and not PR.basement_ruled_out(brief))
    return int(told[0]) + below if told else 0


# «مستودع دور واحد وفوقه مكاتب»، «فيلا دور واحد ودرج للسطح»: a stair leads up from the one storey he counts.
_ABOVE = re.compile(r"علوي|(?<![ء-ي])و?فوق(?:ه|ها)(?![ء-ي])|(?<![ء-ي])[وب]?(?:ال)?درج(?![ء-ي])")


def _width(pack, role):
    """The least clear width the pack's room table holds ``role`` to, or 0."""
    return (pack.ROOM_TABLE.get(role) or {}).get("min_width_m") or 0


def _crowded_stair(width):
    """What egress_findings asks of a stair many share (acs_typology_common.stair_room_width; 26 Dec 2026:
    a school's stairs drawn at the 2.40 m told were noted at 3.18 m). ``width``: the width told before it."""
    import acs_typology_common as C
    wide = next(n for n in range(50, 1000) if C.stair_room_width(n) > width)
    each = C.stair_room_width(wide + 1000) - C.stair_room_width(wide + 999)
    return (" From %d people a stair (its storey's people shared among its stairs) the room is wider: %.4f m a person "
            "plus 0.1 m, %.2f m for 200." % (wide, each, math.ceil(C.stair_room_width(200) * 100 - 1e-9) / 100))


def _stair(brief, served, width=0.0, crowds=False):
    """The stair room the review passes, by the stair it is measured as (acs_life_safety.stair_size). Left
    out of a building of one storey alone: a brief that gives no number, or puts a mezzanine or rooms over
    its one storey or a stair in it, is told, for the review measures every stair room drawn."""
    import acs_dwelling_zoning as Z
    import acs_life_safety as LS
    if _storeys(brief) == 1 and not any(Z.asks_for(brief, words) for words in (Z._MEZZANINE, Z._ANNEX, Z._ORDINAL, _ABOVE)):
        return ""
    heights = (3.6, 4.0, 4.5) if served == "general" else (3.2, 3.6, 4.0)
    more = (" A stair inside one home may have flights and landings of %s m." % _m(LS.stair_size(3.2, "villa")[2])
            if served == "shared" else _crowded_stair(max(width, LS.stair_size(heights[0], served)[1])) if crowds else "")
    return LS.stair_room_text(heights, served, width) + more + "\n"


def _plot(brief, kind):
    """The row of setbacks, cover and cars the review measures a home by, and the stair it serves.
    The row is acs_plot_rules.dwelling's with the review's own reading of the type (as_drawn_type), so
    «فيلا ثلاث شقق» or the form's line «سكني / عمارة / فيلا» is told the row it is reviewed by."""
    import acs_plot_rules as PR
    import acs_residential_access as RA
    home = PR.dwelling(brief, PR.as_drawn_type(kind, brief, []))
    villa = home != PR.APARTMENTS
    d = PR.DEFAULTS[PR.VILLA if villa else home]
    tall = "" if d["neighbor_tall_m"] == d["neighbor_m"] else " (%s m above five storeys)" % _m(d["neighbor_tall_m"])
    cars = ("%d on a plot up to %s m2, %d above" % (PR.villa_cars(0), _m(PR.VILLA_ONE_CAR_M2), PR.villa_cars(1e9))
            + (", one more for each other unit" if home == PR.VILLA_UNITS else "")
            if villa else "%s a flat" % _m(d["parking_per_unit"]))
    said = RA.dwelling_kind({"meta": {"type": kind or "residential"}, "levels": [], "floors": {}}, brief)
    upper = "first floor" if villa else "first and typical floors"
    return ("Saudi residential planning assumptions (MoMAH 2024). Ground floor up to %s%% of the plot, "
            "%s up to %s%%. Leave residual space at the rear. Where the brief gives no setback, the outer "
            "walls keep 1/%d of the street's width: at least %s m from the main street%s, %s m from another; %s m%s from a "
            "neighbour; and %s m at the front until the cars are drawn inside the plot: %s.\n"
            % (_m(d["coverage"] * 100), upper, _m(d["coverage_upper"] * 100), PR.STREET_PART, _m(d["front_min_m"]),
               " (%s m from one of %s m or more)" % (_m(d["front_wide_m"]), _m(PR.WIDE_STREET_M)) if villa else "",
               _m(d["street_min_m"]), _m(d["neighbor_m"]), tall, _m(PR.STALL_D), cars)
            + ("" if villa else "Round required stalls up. For four or more dwellings provide accessible routes.\n")
            + _stair(brief, "villa" if villa and said == RA.SINGLE_DWELLING else "shared"))


def _dwelling():
    """The rules one home keeps, whatever stands under it."""
    import acs_dwelling_zoning as Z
    return ("Told apart by name: " + ", ".join("%s «%s»" % pair for pair in HOME_NAMES)
            + ".\nThe guest WC is within %s m of the majlis door; a flat's corridor over %s m is noted.\n"
            % (_most(Z.GUEST_WC_MAX_M), _most(Z.CORRIDOR_MAX_M)))


def _home(kind, brief):
    import acs_plot_rules as PR
    import acs_residential_access as RA
    held = _home_sizes()
    if PR.dwelling(brief, PR.as_drawn_type(kind, brief, [])) != PR.APARTMENTS:
        held["bedroom"] = (RA.VILLA_BEDROOM_MIN_M2, held["bedroom"][1])      # under it the villa's review notes a bedroom as small
    names = [next(w for w in ("guest_wc", *row["roles"]) if w in row["roles"]) for row in RA._MINIMUM_TABLE["rooms"]]
    line, said = _sizes({name: held[name] for name in names})
    return "Least size, m2/width: " + line + ".\nOther roles: " + _words(said, roles(kind)) + ".\n" + _dwelling() + _plot(brief, kind)


def _people(loads):
    """«9.3 m2 in office, reception; ...» from a table of people counts."""
    groups = {}
    for name, (area, _) in loads.items():
        groups.setdefault(_each(area), []).append(name)
    return "; ".join("%s m2 in %s" % (area, ", ".join(names)) for area, names in groups.items())


def _steps(width, least=0.0):
    """A corridor's width for the people it serves, read from the check's own rule; ``least``: its
    room's own width in the pack's table, which holds from the first person."""
    out, last = [], None
    for load in range(1, 1001):
        if max(width(load), least) != last:
            last = max(width(load), least)
            out.append(_m(last) + " m" + (" from %d people" % load if load > 1 else ""))
    return ", ".join(out)


def _one_exit(limits):
    """The people one exit may serve, storey by storey (acs_typology_common.required_exits)."""
    names = ("on the ground floor", "on the first floor", "on a storey above it")
    return ", ".join("%d %s" % (limits[i], names[i]) for i in sorted(limits) if limits[i]) + " and nobody higher"


def _below(limit):
    """The basement one stair may serve (acs_typology_common.egress_findings), and the stair that is no exit
    (acs_life_safety EXIT_STAIR_STOPS)."""
    return ("The first basement may keep one stair for up to %d people, an assumption until a licensed engineer "
            "confirms it; any other basement needs two. An exit stair goes down to the street storey: one that stops "
            "above it is no exit.\n" % limit)


def _own_numbers(name, pack, options):
    """The numbers one pack holds beside its room table."""
    if name == "office":
        return ("Workplaces stand within %s m of a window; plan %s m2 of open office a desk.\n"
                % (_most(pack.DAYLIGHT_DEPTH_M), _m(pack.WORKSPACE_M2)))
    if name == "retail":
        return ("At least one room is a shop or a showroom. Shop front on the street at least %s m, showroom %s m; one "
                "stall per %s m2 of shops. Storeys above the shops have their own residential_lobby on the street, "
                "stairs and lift, reached without crossing a shop; no shop on a storey of flats or above one.\n"
                % (_m(pack.SHOP_FRONTAGE_M), _m(pack.SHOWROOM_FRONTAGE_M), _m(pack.PARKING_PER_M2)))
    if name == "school":
        return ("A class is %d pupils%s, %s m2 each. The pupils' yard is a room with role courtyard or playground, "
                "%s m2 a pupil. A corridor on a storey of %d people or more is usually %s m wide; a narrower one is noted.\n"
                % (options.get("class_size") or pack.CLASS_SIZE, "" if options.get("class_size") else
                   ", as the brief gives no number", _m(pack.CLASSROOM_M2), _m(pack.YARD_M2), pack.CORRIDOR_CROWD,
                   _m(pack.CORRIDOR_USUAL_M)))
    if name == "mosque":
        return ("A worshipper takes %s m2 of prayer hall, at least %s m high; one wudu place per %d.\n"
                % (_m(pack.ROW_M2), _m(pack.HALL_MIN_HEIGHT_M), pack.WUDU_PER))
    if name == "hotel":
        return ("A guest room with its bathroom has at least %s m2, a suite %s. The guests' corridor is %s m wide.\n"
                % (_m(pack.ROOM_DEFAULT_M2), _m(pack.SUITE_MIN_M2), _m(pack.GUEST_CORRIDOR_M)))
    return ""


def _gather(kind):
    """The way out of a room people gather in: one count for every building that is not a home
    (acs_life_safety ROOM_EXITS), apart from the count of the storey it stands on."""
    import acs_life_safety as LS
    from acs_residential_access import PASSAGE_MIN_M
    return ("Room by room: where people gather (%s) one person per %s m2 is counted; over %d people (%d m2) the room "
            "needs two doors out, to the outside or to a corridor. A door for cars or an opening under %s m is no exit.\n"
            % (", ".join(w for w in roles(kind) if LS.gathers(w, family(kind) == "store")), LS.CROWD_PERSON_M2, LS.SINGLE_EXIT_MAX,
               int(LS.SINGLE_EXIT_MAX * LS.CROWD_PERSON_M2), _m(PASSAGE_MIN_M)))


def _flat_exits(pack):
    """The flats one stair may serve and the highest storey it may, read from the pack's own rule."""
    def one(flats, top):
        return pack.EGRESS["exits"]([{"role": "bedroom", "unit_id": str(i)} for i in range(flats)], 0, top) == 1
    return max(n for n in range(1, 50) if one(n, 1)), max(t for t in range(1, 50) if one(1, t))


def _table(name, kind, brief):
    import acs_type_review as TR
    pack, options = _pack(name), TR.pack_options(name, brief, TR.city_of({}, brief))
    homes, rows = _home_sizes(), {}
    for role, row in pack.ROOM_TABLE.items():
        area, width = homes.pop(role, (0, 0))                 # two checks hold it: the larger is told
        least = pack.class_floor(options) if (name, role) == ("school", "classroom") else row["min_area_m2"]
        if row["min_area_m2"]:
            rows[role + ("*" if row["exterior"] == "required" else "")] = max(least, area or 0), max(row["min_width_m"], width)
    line, said = _sizes(rows)
    flats = ""
    if _with_homes(kind):
        more, words = _sizes({role: size for role, size in homes.items() if role in HOME_ROLES})
        said |= words
        line += "; " + more
        flats = ("Every flat above the shops has its own unit_id, a kitchen and a bathroom; one stair serves up to %d "
                 "flats a storey, up to storey %d above the ground; any higher storey of flats needs two. " % _flat_exits(pack)
                 + _dwelling())
    limits = pack.EGRESS
    hall, service = (_width(pack, role) for role in ("corridor", "service_corridor"))
    counted = pack.program_text(options).strip()
    return ("Least size, m2/width (* on an outside wall): " + line
            + ".\nOther roles: " + _words(said, roles(kind)) + ".\n" + _own_numbers(name, pack, options) + flats
            + "Storey by storey, people are counted one per " + _people(pack.LOADS) + ". One exit "
            + ("of any other storey " if flats else "") + "serves at most "
            + _one_exit(limits["single_exit"]) + "; more people need two separate exits, over 500 three, over 1000 "
            "four. Two far doors of one hall are two exits. Walk to an exit at most %s m, %s without sprinklers. "
            "%sCorridors are clear %s.\n"
            % (_most(limits["travel_m"][1]), _most(limits["travel_m"][0]),
               "A service_corridor is %s m wide. " % _m(service) if service else "", _steps(limits["corridor_m"], hall))
            + _below(limits["single_exit"][0]) + _gather(kind)
            + _stair(brief, "general", _width(pack, "stairs"), True)
            + (counted + "\n" if counted else ""))


def _healthcare(kind, brief):
    import acs_healthcare_program as HC
    return (HC.role_minimums_text(kind).strip() + "\nOther roles: "
            + _words(set(HC.TYPOLOGY_ROLES[kind]), roles(kind)) + ".\n" + _gather(kind) + _stair(brief, "general"))


def _warehouse(kind, brief):
    import warehouse_planning as WP
    return (
        "Roles: " + ", ".join(roles(kind)) + ".\n"
        "Docks stand on the outside wall of receiving, shipping or crossdock, facing the truck court: door %s x %s m, "
        "centres %s m apart (never under %s). Staging %s m deep behind them. Truck court %s m deep before the docks "
        "(two articulated trucks of %s m plus a margin of %s m); a brief that names only rigid trucks of %s m needs "
        "%s m. Clear height at least %s m. Aisles at least %s m for reach trucks, %s for counterbalanced forklifts, "
        "%s for very narrow aisle trucks; rack tops %s m below the sprinklers, %s with ESFR.\n"
        "If separate pedestrian and forklift routes are requested, draw their actual lanes inside each served zone "
        "with local north-west x,z offsets and positive w,d. Connect them to the intended doors. Check for breaks, "
        "rack obstructions and crossings. Mark unverified stretches for review. Wall height alone does not prove clear height.\n"
        "People are counted one per %s m2 in offices (office, open_office, staff_room, meeting_room, reception) and "
        "production (production, assembly, workshop), one per %s m2 in the rest.\n"
        % tuple(_m(v) for v in (
            WP.DOCK_DOOR_W, WP.DOCK_DOOR_H, WP.DOCK_PITCH, WP.DOCK_PITCH_MIN, WP.STAGING_DEPTH_MIN,
            WP.TRUCK_COURT_MIN, WP.ARTICULATED_TRUCK_M, WP.COURT_MARGIN_M, WP.RIGID_TRUCK_M,
            2 * WP.RIGID_TRUCK_M + WP.COURT_MARGIN_M, WP.CLEAR_HEIGHT_MIN, WP.PALLET_AISLE_MIN,
            WP.COUNTERBALANCE_AISLE_MIN, WP.VNA_AISLE_MIN, WP.SPRINKLER_CLEARANCE, WP.ESFR_CLEARANCE,
            WP.PRODUCTION_M2_PER_PERSON, WP.STORAGE_M2_PER_PERSON))) + _gather(kind) + _stair(brief, "general")


def _public(kind, brief):
    import acs_life_safety as LS
    # A brief that names no use, or homes the type list has no word for («سكن طلاب», «سكن عمال»):
    # what is then drawn as housing is reviewed as housing.
    housing = "If it is housing: " + _plot(brief, None) if kind is None else ""
    return ("Roles: " + ", ".join(roles(kind)) + ".\n"
            "A storey counts one person per %s m2: over %d people it needs two separate exits.\n"
            % (_each(LS.PERSON_M2), LS.SINGLE_EXIT_MAX) + _below(LS.SINGLE_EXIT_MAX) + _gather(kind)
            + _stair(brief, "general") + housing)


def text(brief, chosen=None):
    """The block for ``brief``: English, compact, ending with a line break. ``chosen`` is the
    type the owner picked on the page (the command's building_type), which his words never change."""
    kind, sure = _building(brief, chosen)
    group = family(kind)
    head = "## What ACS measures\nSizes are clear, inside the finished walls. "
    if kind:
        head += 'meta.type is %s"%s"%s. ' % (("exactly ", kind, "") if sure
                                             else ("", kind, " unless the brief means another use"))
    head += "Use these role words.\n"
    body = (_home(kind, brief) if group == "home" else _warehouse(kind, brief) if group == "store" else _public(kind, brief)
            if group == "public" else _healthcare(kind, brief) if group == "healthcare" else _table(group, kind, brief))
    if kind == "library":
        body += ("\nDesign a public reading facility. Treat a librarian's office and a book store room "
                 "as support rooms. Keep aisles, doors and accessible approaches clear of shelves. "
                 "Use separate quiet and active areas when requested. State assumptions for seating "
                 "and any unverified acoustic separation.\n")
    from acs_spatial_intent import guidance
    links = guidance(brief)
    if links:
        body += ("\nSpatial checks from this description (the owner's full text takes precedence). "
                 "Plan buildings, shared walls, actual doors and routes before placing furniture. "
                 "Keep connected rooms in one block unless separation is requested. Model each private "
                 "bath inside its own suite. A shared wall alone is not an opening. Verify every route "
                 "and every hinged door arc against fixtures and movable furniture before delivery. "
                 "Disclose unresolved constraints, never assert compliance from names alone.\n" + links + "\n")
    from acs_brief_check import plain
    if re.search(r"ممر(?:ات)? خارجي|مسار المشاه|ممر مشاه|مسار الخدمه|ممر (?:ال)?خدمه|"
                 r"\b(?:outdoor (?:walk|path)|service (?:walk|path|access)|pedestrian route)", plain(brief or "")):
        body += ("\nFor requested outdoor links, trace each walk from its actual gate to the finished "
                 "door face or destination edge. Give paths measured rectangular footprints meeting over "
                 "a usable width. Do not rely on touching corners. Keep pedestrian, supply and vehicle "
                 "routes distinct where requested. Check planting, fixtures and gates for obstructions. "
                 "Check sightlines to service areas from seating before placing screens. Protect access "
                 "when screening. Do not add destinations, gates or screens absent from the brief.\n")
    return head + body
