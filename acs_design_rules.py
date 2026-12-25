"""What the review of this kind of building measures, said to the designer who draws it.

The audit of 25 Dec 2026: the review counts people, sizes, exits and docks by its own tables,
and the designer who draws the building was never told them, nor the words the tables know. A
design came back with notes its designer could have avoided.

``text(brief)`` is the block both design services are sent (acs_agent_designer._task and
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

import math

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


def _read(brief):
    import acs_programs as P
    return P.read_type(P.owner_words(brief))


def kind_of(brief):
    """The program id a design of this brief is checked as, or None when nothing names its use."""
    import acs_programs as P
    read = _read(brief)
    return P.checked_type(read["type"]) if read["score"] else None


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
        words = tuple(pack.ROOM_TABLE) + tuple(pack.LOADS) + PACK_ROLES[group]
    return tuple(dict.fromkeys(words + CORE + OUTSIDE))


def _words(said, words):
    """The words not yet said."""
    return ", ".join(w for w in words if w not in said)


def _home(kind):
    import acs_drafting_standards as DS
    import acs_dwelling_zoning as Z
    import acs_residential_access as RA
    stairs = DS.MAIN_STAIR_WIDTH_MIN_M
    sizes, said = {}, set()
    for row in RA._MINIMUM_TABLE["rooms"]:      # acs_room_minimums.json, as the review reads it
        area, width = row.get("min_area_m2"), row["min_width_m"]
        name = next(w for w in ("guest_wc", *row["roles"]) if w in row["roles"])
        sizes.setdefault((_m(area) + "/" if area else "-/") + _m(width), []).append(name)
        said.add(name)
    return ("Least size, m2/width: " + "; ".join(", ".join(names) + " " + size for size, names in sizes.items())
            + ".\nOther roles: " + _words(said, roles(kind))
            + ".\nTold apart by name: " + ", ".join("%s «%s»" % pair for pair in HOME_NAMES)
            + ".\nThe guest WC is within %s m of the majlis door; a flat's corridor over %s m is noted. The main stair "
              "is clear at least %s m, %s m when flats share it.\n"
            % (_most(Z.GUEST_WC_MAX_M), _most(Z.CORRIDOR_MAX_M), _m(stairs["villa"]["value"]), _m(stairs["shared"]["value"])))


def _people(loads):
    """«9.3 m2 in office, reception; ...» from a table of people counts."""
    groups = {}
    for name, (area, _) in loads.items():
        groups.setdefault(_each(area), []).append(name)
    return "; ".join("%s m2 in %s" % (area, ", ".join(names)) for area, names in groups.items())


def _steps(width):
    """A corridor's width for the people it serves, read from the check's own rule."""
    out, last = [], None
    for load in range(1, 1001):
        if width(load) != last:
            last = width(load)
            out.append(_m(last) + " m" + (" from %d people" % load if load > 1 else ""))
    return ", ".join(out)


def _one_exit(limits):
    """The people one exit may serve, storey by storey (acs_typology_common.required_exits)."""
    names = ("on the ground floor", "on the first floor", "on a storey above it")
    return ", ".join("%d %s" % (limits[i], names[i]) for i in sorted(limits) if limits[i]) + " and nobody higher"


def _own_numbers(name, pack):
    """The numbers one pack holds beside its room table."""
    if name == "office":
        return ("Workplaces stand within %s m of a window; plan %s m2 of open office a desk.\n"
                % (_most(pack.DAYLIGHT_DEPTH_M), _m(pack.WORKSPACE_M2)))
    if name == "retail":
        return ("Shop front on the street at least %s m, showroom %s m; one stall per %s m2 of shops. Flats above "
                "have their own residential_lobby, stairs and lift, apart from the shops.\n"
                % (_m(pack.SHOP_FRONTAGE_M), _m(pack.SHOWROOM_FRONTAGE_M), _m(pack.PARKING_PER_M2)))
    if name == "school":
        return ("A class is %d pupils unless the brief says so, %s m2 each. The pupils' yard is a room with role "
                "courtyard or playground, %s m2 a pupil.\n"
                % (pack.CLASS_SIZE, _m(pack.CLASSROOM_M2), _m(pack.YARD_M2)))
    if name == "mosque":
        return ("A worshipper takes %s m2 of prayer hall, at least %s m high; one wudu place per %d.\n"
                % (_m(pack.ROW_M2), _m(pack.HALL_MIN_HEIGHT_M), pack.WUDU_PER))
    if name == "hotel":
        return ("A guest room with its bathroom has at least %s m2, a suite %s.\n"
                % (_m(pack.ROOM_DEFAULT_M2), _m(pack.SUITE_MIN_M2)))
    return ""


def _table(name, kind, brief):
    pack = _pack(name)
    sizes = {}
    for role, row in pack.ROOM_TABLE.items():
        if row["min_area_m2"]:
            sizes.setdefault("%s/%s" % (_m(row["min_area_m2"]), _m(row["min_width_m"])), []).append(
                role + ("*" if row["exterior"] == "required" else ""))
    said = {w.strip("*") for names in sizes.values() for w in names}
    limits = pack.EGRESS
    import acs_type_review as TR
    counted = pack.program_text(TR.pack_options(name, brief, TR.city_of({}, brief)))
    return ("Least size, m2/width (* on an outside wall): "
            + "; ".join(", ".join(names) + " " + size for size, names in sizes.items())
            + ".\nOther roles: " + _words(said, roles(kind)) + ".\n" + _own_numbers(name, pack)
            + "People are counted one per " + _people(pack.LOADS) + ". One exit serves at most "
            + _one_exit(limits["single_exit"]) + "; more people need two separate exits, over 500 three, over 1000 "
            "four. Walk to an exit at most %s m, %s without sprinklers. Corridors are clear %s.\n"
            % (_most(limits["travel_m"][1]), _most(limits["travel_m"][0]), _steps(limits["corridor_m"]))
            + (counted.strip() + "\n" if counted.strip() else ""))


def _healthcare(kind):
    import acs_healthcare_program as HC
    return (HC.role_minimums_text(kind).strip() + "\nOther roles: "
            + _words(set(HC.TYPOLOGY_ROLES[kind]), roles(kind)) + ".\n")


def _warehouse(kind):
    import warehouse_planning as WP
    return (
        "Roles: " + ", ".join(roles(kind)) + ".\n"
        "Docks stand on the outside wall of receiving, shipping or crossdock, facing the truck court: door %s x %s m, "
        "centres %s m apart (never under %s). Staging %s m deep behind them. Truck court %s m deep before the docks "
        "(two articulated trucks of %s m plus a margin of %s m); a brief that names only rigid trucks of %s m needs "
        "%s m. Clear height at least %s m. Aisles at least %s m for reach trucks, %s for counterbalanced forklifts, "
        "%s for very narrow aisle trucks; rack tops %s m below the sprinklers, %s with ESFR.\n"
        "People are counted one per %s m2 in offices (office, open_office, staff_room, meeting_room, reception) and "
        "production (production, assembly, workshop), one per %s m2 in the rest.\n"
        % tuple(_m(v) for v in (
            WP.DOCK_DOOR_W, WP.DOCK_DOOR_H, WP.DOCK_PITCH, WP.DOCK_PITCH_MIN, WP.STAGING_DEPTH_MIN,
            WP.TRUCK_COURT_MIN, WP.ARTICULATED_TRUCK_M, WP.COURT_MARGIN_M, WP.RIGID_TRUCK_M,
            2 * WP.RIGID_TRUCK_M + WP.COURT_MARGIN_M, WP.CLEAR_HEIGHT_MIN, WP.PALLET_AISLE_MIN,
            WP.COUNTERBALANCE_AISLE_MIN, WP.VNA_AISLE_MIN, WP.SPRINKLER_CLEARANCE, WP.ESFR_CLEARANCE,
            WP.PRODUCTION_M2_PER_PERSON, WP.STORAGE_M2_PER_PERSON)))


def _public(kind):
    import acs_life_safety as LS
    told = roles(kind)
    return (
        "Roles: " + ", ".join(told) + ".\n"
        "A storey counts one person per %s m2: over %d people it needs two separate exits. A room where people gather "
        "(%s) counts one per %s m2: over %d people it needs two doors out, to the outside or to a corridor.\n"
        % (_each(LS.PERSON_M2), LS.SINGLE_EXIT_MAX, ", ".join(w for w in told if LS.gathers(w)),
           LS.CROWD_PERSON_M2, LS.SINGLE_EXIT_MAX))


def text(brief):
    """The block for ``brief``: English, compact, ending with a line break."""
    kind = kind_of(brief)
    group = family(kind)
    head = "## What ACS measures\nSizes are clear, inside the finished walls. "
    if kind:
        head += 'meta.type is %s"%s"%s. ' % (("exactly ", kind, "") if _read(brief)["confident"]
                                             else ("", kind, " unless the brief means another use"))
    head += "Use these role words.\n"
    body = (_home(kind) if group == "home" else _warehouse(kind) if group == "store" else _public(kind)
            if group == "public" else _healthcare(kind) if group == "healthcare" else _table(group, kind, brief))
    return head + body
