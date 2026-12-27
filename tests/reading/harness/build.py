# -*- coding: utf-8 -*-
"""From one text's labelled facts, a synthetic building in ACS's own model shape that MEETS every fact.

    build(record) -> (model, notes)      raises CannotBuild(reason) and never leaves a fact out in silence
    unmet(model, record) -> [(fact, why)]   the harness's OWN measure of the facts on the drawn model (it reads no
                                            description and calls no reader of ACS); a building with one is not counted

How it is drawn: every storey is one corridor with a front and a back band of rooms on it, each room with its
door on the corridor and an outside wall for its window. Stairs and lifts stand at the same place on every
storey. A flat is a block on a band: its entrance, its inner strip (bathrooms, stores), its own hall, its rooms
along the outside wall. Outdoor things are packed on the free land. Rooms are named and flats carry unit_id
(«apartment_1») as ACS's generators write them. A size is clear between finished faces: the rectangle is the
size plus one wall (0.2 m). What the facts leave open is chosen here and is an assumption of the harness.

Run alone it builds every text of the files given and prints which it could not, by name:
    python3 build.py texts.jsonl ...
"""
import json
import math
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from roles import DAY, FORM, ROOMS, SITE   # noqa: E402
from typology_fixtures import connect, finish   # noqa: E402  (tests/remediation, the repository's own)
import acs_typology_common as C   # noqa: E402

T = 0.2                       # wall thickness
DWELL = {"villa", "duplex", "rest_house", "farm_house", "townhouse"}
FLATS = {"apartment_building", "furnished_flats", "two_flat_floor", "villa_flats"}
META = {"villa": "villa", "duplex": "villa", "rest_house": "istiraha", "farm_house": "villa", "townhouse": "villa", "istiraha": "istiraha",
        "apartments": "apartment", "apartment_building": "apartment", "furnished_flats": "apartment", "two_flat_floor": "apartment",
        "villa_flats": "apartment", "compound": "residential", "hotel": "hotel", "resort": "resort", "warehouse": "warehouse",
        "cold_store": "cold_store", "factory": "factory", "workshop": "auto_workshop", "office": "office", "shop": "retail",
        "mall": "retail", "restaurant": "restaurant", "cafe": "restaurant", "school": "school", "nursery": "school",
        "mosque": "mosque", "clinic": "clinic", "event_hall": "event_hall", "petrol_station": "commercial"}
BED = {"bedroom", "master_bedroom", "room"}
BATH = {"bathroom", "wc", "master_bathroom", "ensuite_bathroom", "maid_bathroom", "driver_bathroom"}
MAJLIS = {"majlis", "majlis_men", "majlis_women", "shared_majlis", "diwaniya"}
SMALL = {"apartments": "apartment_building", "istiraha": "rest_house"}
SHAFTS = {"lift", "service_lift"}
UNITS = {"chalet", "vip_chalet", "villa", "townhouse", "section", "studio", "suite"}
HOME = BED | BATH | MAJLIS | {"kitchen", "living", "dining", "laundry", "maid_room", "store", "dressing", "pantry"}
AR_STOREY = ["الأرضي", "الأول", "الثاني", "الثالث", "الرابع", "الخامس", "السادس", "السابع", "الثامن", "التاسع", "العاشر"]


# Facts the text states and its label leaves out, or states and the label calls unclear while a building that holds
# them is still one building: found by reading each stop by hand, and added here so that the building is truly right.
# Every one is printed by harm.py beside the counts, for the writers of the labels to judge.
AMEND = {
    "home-084": ([{"kind": "element", "role": "washbasin_area", "state": "asked", "quote": "ومعها مغاسل"}], "the label leaves out the washbasins"),
    "work-046": ([{"kind": "rooms", "role": "pharmacy", "scope": "building", "value": 1, "quote": "صيدلية"}], "the building is the pharmacy itself: its selling room is drawn under that name"),
    "work-090": ([{"kind": "rooms", "role": "lab", "scope": "building", "value": 1, "quote": "مختبر تحاليل"}], "the building is the laboratory itself: its main room is drawn under that name"),
    "work-001": ([{"kind": "storeys", "value": 2, "quote": "مكاتب صغيره دورين"}, {"kind": "rooms", "role": "office", "scope": "storey:1", "value": 1, "quote": "مكاتب صغيره دورين"}],
                 "unclear in the label: an office wing of two storeys makes a model of two storeys"),
    "work-009": ([{"kind": "storeys", "value": 3, "quote": "جناح مكاتب من ثلاثة أدوار"}], "unclear in the label: an office wing of three storeys makes a model of three storeys"),
    "flats-025": ([{"kind": "storeys", "value": 5, "quote": "اربع ادوار متكررة والارضي مواقف"}], "unclear in the label: four repeated storeys over a ground storey of parking are drawn as five"),
}


class CannotBuild(Exception):
    """A fact (named) that this harness cannot draw."""


def family(role):
    """Roles that the labels and ACS both take as one kind when they count."""
    if role in BED:
        return "bedroom"
    if role in BATH:
        return "bathroom"
    return role


class Room:
    halls = 1.0                   # the scale of the large halls whose size nobody stated

    def __init__(self, role, w=None, d=None, area=None, name=None, unit=None):
        if role not in ROOMS:
            raise CannotBuild("no drawing for the role «%s»" % role)
        self.role, self.acs = role, ROOMS[role][0]
        self.name = name or ROOMS[role][1]
        self.where = ROOMS[role][4]
        self.sized = bool(w and d)
        self.w, self.d = (w, d) if self.sized else (ROOMS[role][2], ROOMS[role][3])
        self.area, self.unit = area, unit
        self.mate = None          # the room whose door is its only way in (an ensuite)
        self.core = None
        self.exact = None         # a strip filled to the wall: (along, away) as it is
        self.fixed = False        # a hall as wide as its docks need
        self.docks = 0
        self.rid = None

    def clear(self, s, depth=None):
        """(along the corridor, away from it), clear, at the scale ``s`` of the free sizes."""
        if self.exact:
            return self.exact
        if self.sized:
            return min(self.w, self.d), max(self.w, self.d)
        w, d = self.w, self.d
        if self.where == "hall" and not self.fixed:
            w, d = max(4.0, w * Room.halls), max(4.0, d * Room.halls)
        elif self.where != "hall":
            w, d = max(w * s, min(w, 1.5)), max(d * s, min(d, 1.8))
            if self.role in ("bedroom", "room", "master_bedroom", "living", "majlis", "majlis_men", "majlis_women"):
                w, d = max(w, 3.0), max(d, 3.3)
        if self.area:
            r = min(d, math.sqrt(self.area) * 1.3) if self.where != "hall" else self.d if self.docks else math.sqrt(self.area * 0.65)
            w, d = self.area / r, r
            if w < 0.55 * d:
                w = d = math.sqrt(self.area)
        return w, d


def named(f, i=0, **kw):
    """The room a fact asks for, under his own word where the label's role is wider than it."""
    role, quote = f["role"], f.get("quote") or ""
    room = Room(role, **kw)
    if role == "kitchen" and "خارجي" in quote and ("داخلي" not in quote or i % 2):
        room.acs, room.name = "outdoor_kitchen", "مطبخ خارجي"
    if role == "workshop" and "محل" in quote:
        room.acs, room.name = "shop", "محل"
    return room


def _value(f):
    for key in ("value", "min", "max"):
        if f.get(key) is not None:
            return f[key]
    return None


def _level(scope):
    if scope == "basement":
        return -1
    if scope == "annex":
        return "annex"
    m = re.match(r"storey:(-?\d+)$", scope or "")
    return int(m.group(1)) if m else None


GROUND_ANNEX = re.compile(r"ملحق\s*(?:ارضي|أرضي|خارجي|بالحوش|بره|برا|للعمال|منفصل)|ملاحق\s*(?:ارضي|أرضي|خارجي)")


class Program:
    """What the facts ask for, storey by storey, with the harness's own choices for what they leave open."""

    def __init__(self, rec, storeys=None, small=False):
        self.rec, self.facts, self.notes = rec, rec["facts"], []
        self.type = SMALL.get(rec["type"], rec["type"])
        self.ruled = {f.get("role") for f in self.facts if f["kind"] == "element" and f.get("state") == "ruled_out"}
        self.ruled |= {f["role"] for f in self.facts if f["kind"] == "rooms" and _value(f) == 0}
        self.small = small
        self.levels = {}          # level key -> [Room]
        self.units = {}           # level key -> [unit id]
        self.site_items = []      # (role, w, d, side)
        self.lifts, self.extra_stairs = 0, 0
        self._storeys(storeys)
        self._flats()
        self._rooms()
        self._elements()
        self._sizes()
        self._defaults()

    def of(self, kind):
        return [f for f in self.facts if f["kind"] == kind]

    # ── storeys ──
    def _storeys(self, wanted):
        said = [f["value"] for f in self.of("storeys")]
        if len(set(said)) > 1:
            raise CannotBuild("two storey counts in the labels: %s" % said)
        top = max([l for f in self.facts for l in [_level(f.get("scope"))] if isinstance(l, int)] +
                  [int(f["storey"]) for f in self.facts if isinstance(f.get("storey"), int)] + [0])
        per = [f["value"] for f in self.of("flats") if f.get("scope") == "floor"]
        total = [f["value"] for f in self.of("flats") if f.get("scope") == "building"]
        if said:
            self.S, self.free = said[0], False
            if top >= self.S:
                raise CannotBuild("the labels name storey %d in a building of %d storeys" % (top, self.S))
        else:
            self.free = True
            least = top + 1
            if per and total:
                least = max(least, math.ceil(total[0] / per[0]))
            self.S = max(least, wanted or 1)
        base = self.of("basement")
        self.basements = max([int(f.get("value") or 1) for f in base if f.get("state") == "asked"] + [0])
        if not self.basements and any(_level(f.get("scope")) == -1 for f in self.facts):
            self.basements = 1
        annex = [f for f in self.of("annex") if f.get("state") == "asked"]
        self.annex = None
        if annex or any(f.get("scope") == "annex" for f in self.facts):
            words = " ".join(f["quote"] for f in annex)
            where = words + " " + self.rec["text"]
            self.annex = "ground" if GROUND_ANNEX.search(where) else "roof"
        self.mezzanine = any(f["kind"] == "element" and f.get("role") == "mezzanine" and f.get("state") == "asked" for f in self.facts)
        for key in self.keys():
            self.levels[key] = []

    def keys(self):
        """The levels from the lowest up: -2, -1, 0, 'mezz', 1 …, 'annex'."""
        out = list(range(-self.basements, 0)) + [0]
        if self.mezzanine:
            out.append("mezz")
        out += list(range(1, self.S))
        if self.annex == "roof":
            out.append("annex")
        return out

    def _put(self, level, room):
        if level == "annex" and self.annex == "ground":
            room.name = "%s (الملحق الخارجي)" % room.name
            level = 0
        if level not in self.levels:
            raise CannotBuild("the labels put a room on a level that is not there: %s" % level)
        self.levels[level].append(room)
        return room

    # ── flats ──
    def _flats(self):
        at = {}
        ground_taken = any(_level(f.get("scope")) == 0 and f["kind"] in ("rooms",) and f.get("role") in
                           ("shop", "pharmacy", "restaurant", "cafe", "reception", "grocery", "lobby", "office", "store") for f in self.facts) or \
            bool(re.search(r"(?:الارضي|الأرضي|تحت)\s*(?::|=)?\s*(?:مواقف|محلات|معارض|استقبال)", self.rec["text"]))
        exact = {_level(f["scope"]): f for f in self.of("flats") if _level(f.get("scope")) is not None}
        for level, f in exact.items():
            at[level] = f["value"]
        for f in self.of("flats"):
            if f["scope"] == "floor":
                for level in range(1 if ground_taken and self.S > 1 else 0, self.S):
                    at.setdefault(level, f["value"])
        total = [f["value"] for f in self.of("flats") if f["scope"] == "building"]
        floor_said = any(f["scope"] == "floor" for f in self.of("flats"))
        if total:
            have = sum(at.values())
            floor = [f["value"] for f in self.of("flats") if f["scope"] == "floor"]
            if have and have != total[0]:
                # the same number on fewer storeys: from the top down
                if floor and not exact and total[0] % floor[0] == 0 and total[0] // floor[0] <= self.S:
                    n = total[0] // floor[0]
                    at = {level: floor[0] for level in range(self.S - n, self.S)}
                else:
                    raise CannotBuild("the labels' flats per storey (%d) and in all (%d) do not agree" % (have, total[0]))
            elif not have:
                levels = [l for l in range(1 if (ground_taken or self.type == "villa_flats") and self.S > 1 else 0, self.S)]
                if self.type in DWELL and total[0] == 1 and self.S > 1:
                    levels = [self.S - 1]
                if total[0] < len(levels):
                    levels = levels[-total[0]:]
                for i in range(total[0]):
                    level = levels[i * len(levels) // total[0]]
                    at[level] = at.get(level, 0) + 1
        for f in self.facts:                    # «first- and second-floor flats» with no number of them: two on each
            if "floor flat" in str(f.get("flat") or ""):
                for level in [n for w, n in (("first", 1), ("second", 2), ("third", 3), ("fourth", 4)) if w in f["flat"]]:
                    at.setdefault(level if level < self.S else self.S - 1, 2)
        self.unit_role, self.row = None, False
        per_flat = any(f.get("scope") == "flat" for f in self.facts if f["kind"] in ("rooms", "room_size", "room_area", "element", "parking"))
        if not at and (per_flat or self.type == "compound"):
            blocks = [f for f in self.of("rooms") if f["role"] in ("apartment_building", "block", "villa_plot")]
            if blocks:
                raise CannotBuild("«%s»: several buildings on one land; ACS's model holds one building" % blocks[0]["quote"])
            whole = [f for f in self.of("rooms") if f["role"] in UNITS and _value(f)]
            if len(whole) > 1:
                raise CannotBuild("units of more than one kind on one land: ACS's model holds one building")
            if whole:
                self.unit_role = whole[0]["role"]
                level = _level(whole[0].get("scope"))
                if level is not None:
                    at[level] = _value(whole[0])
                else:
                    self.row = self.unit_role not in ("studio", "suite")
                    for l in range(self.S if self.row else 1):
                        at[l] = _value(whole[0])
            elif self.type not in FLATS:
                raise CannotBuild("rooms said of each unit, and no number of units in the labels")
            else:
                for level in range(1 if ground_taken and self.S > 1 else 0, self.S):
                    at[level] = 2
        if not at and self.type in ("apartment_building", "furnished_flats", "two_flat_floor") and not any(
                f["role"] in BED | {"guest_room", "studio", "suite"} and f.get("scope") != "flat" for f in self.of("rooms")):
            each = next((float(_value(f)) for f in self.of("room_area") if f["role"] == "flat"), None)
            whole = next((float(_value(f) or f["area"]) for f in self.of("building") if not f.get("w")), None)
            for level in range(1 if ground_taken and self.S > 1 else 0, self.S):
                at[level] = max(1, int(whole / (each * 1.3))) if each and whole else 2       # flats with no number of them
        if len({f["role"] for f in self.of("rooms") if f["role"] in ("villa", "townhouse")}) and (total or any(f.get("role") in ("main_hotel", "guest_room") for f in self.facts)):
            raise CannotBuild("homes and another building on one land: ACS's model holds one building")
        if self.type in ("townhouse", "duplex", "villa") and total and not exact and not floor_said and total[0] > 1 or self.type == "townhouse" and self.S > 1 and total:
            self.row = True                      # homes side by side, each on all its storeys
            at = {level: total[0] for level in range(self.S)}
        if self.row and self.of("building"):
            raise CannotBuild("«%s»: the size of each home, not of a building that holds them all; the label does not say which" % self.of("building")[0]["quote"])
        n = 0
        for level in self.keys():
            count = at.get(level, 0)
            self.units[level] = []
            if self.row and isinstance(level, int):
                self.units[level] = ["apartment_%d" % (i + 1) for i in range(int(count))]
                continue
            for _ in range(int(count)):
                n += 1
                self.units[level].append("apartment_%d" % n)
        self.unit_no = {u: i for level in self.units for i, u in enumerate(self.units[level])}
        self.all_units = [(level, u) for level in self.keys() for u in self.units[level] if not (self.row and level)]

    def _which(self, f):
        """The units a fact scoped to a flat speaks of (``flat``: «A», «first», «two of the three» …)."""
        tag = str(f.get("flat") or "")
        if not tag:
            return self.all_units
        if "floor flat" in tag:
            names = {"first": 1, "second": 2, "third": 3, "fourth": 4}
            levels = [n for w, n in names.items() if w in tag]
            top = max(levels)
            if top >= self.S:           # «الدور الثالث» of three storeys is the last one
                levels = [l - 1 for l in levels]
            return [(l, u) for l, u in self.all_units if l in levels]
        if "two of the three" in tag:
            return [(l, u) for l, u in self.all_units if self.unit_no[u] < 2]
        if tag in ("third", "3"):
            return [(l, u) for l, u in self.all_units if self.unit_no[u] == 2]
        first = tag in ("A", "1", "first", "father", "right", "mother", "big chalet")
        return [(l, u) for l, u in self.all_units if self.unit_no[u] == (0 if first else 1)]

    # ── rooms ──
    def _rooms(self):
        rooms = self.of("rooms")
        text = self.rec["text"]
        def put(level, f, n, unit=None):
            for i in range(int(n)):
                self._put(level, named(f, i, unit=unit))
        def place(f):                   # bedrooms «منها» masters are one count
            return f["role"], f.get("scope", "building")
        beds_in = re.search(r"منه[اأ]|منهم|من ضمن|بينها|كل وحده ماستر|كل وحدة ماستر|كلها ماستر|احداها|إحداها|وحده منها|واحده منها", text)
        first = [f for f in rooms if _level(f.get("scope")) is not None or f.get("scope") in ("flat", "floor")]
        for f in first:
            n, scope = _value(f), f["scope"]
            if f["role"] in ("bedroom",) and beds_in:
                n -= sum(_value(g) for g in rooms if g["role"] == "master_bedroom" and g["scope"] == scope)
            if f["role"] in ("bathroom",):
                n -= 0
            if scope == "flat":
                own = {_level(g.get("scope")) for g in rooms if family(g["role"]) == family(f["role"]) and _level(g.get("scope")) is not None}
                for level, unit in self._which(f):
                    if level in own and not self.row:       # that storey's own count is said
                        continue
                    for i in range(int(n)):
                        self._put(self._row_level(f["role"], i) if self.row else level, named(f, i, unit=unit))
            elif scope == "floor":
                for level in range(self.S):
                    put(level, f, n)
            else:
                level = _level(scope)
                units = self.units.get(level) or []
                if units and (self.row or f["role"] in HOME and self.type != "hotel"):
                    for i in range(int(n) * (len(units) if self.row else 1)):
                        self._put(level, Room(f["role"], unit=units[i % len(units)]))
                else:
                    put(level, f, n)
        for f in [f for f in rooms if f not in first]:
            n = _value(f)
            role = f["role"]
            if role == self.unit_role and (self.row or role not in ("studio", "suite")):
                continue                        # the units themselves: each one's entrance hall carries the name
            if role == self.unit_role:
                for level, unit in self.all_units:
                    self._put(level, Room(role, unit=unit))
                continue
            if role in ("one_bedroom_flat", "two_bedroom_flat"):
                free = [(l, u) for l, u in self.all_units if not any(r.unit == u and r.role in BED for r in self.levels[l])]
                if len(free) < n:
                    raise CannotBuild("«%s» asks %d and only %d flats are free" % (f["quote"], n, len(free)))
                for level, unit in free[:int(n)]:
                    for _ in range(1 if role == "one_bedroom_flat" else 2):
                        self._put(level, Room("bedroom", unit=unit))
                continue
            if role in ("apartment_building", "block", "villa_plot"):
                raise CannotBuild("«%s»: several buildings on one land; ACS's model holds one building" % f["quote"])
            if role in ("flat", "apartment_building", "block", "villa_plot"):
                self.notes.append("«%s»: %s counted on the plan as rooms of that name" % (f["quote"], role))
            if role == "bedroom" and beds_in:
                n -= sum(_value(g) for g in rooms if g["role"] == "master_bedroom" and g["scope"] == "building")
            have = [r for level in self.keys() for r in self.levels[level] if r.role == role]
            n -= len(have)
            if n < 0:
                raise CannotBuild("«%s» asks %d in all and the other labels already place %d" % (f["quote"], _value(f), len(have)))
            free = self._free_levels(role)
            if self.all_units and role in BED | BATH | {"kitchen", "living"} and n:
                units = self.all_units
                for i in range(int(n)):
                    level, unit = units[i % len(units)]
                    self._put(level, Room(role, unit=unit))
                continue
            for i in range(int(n)):
                self._put(free[i % len(free)] if role in ("guest_room", "bathroom", "wc", "office", "classroom", "suite", "lab", "clinic_room") else free[
                    min(len(free) - 1, i // max(1, math.ceil(n / len(free))))], named(f, i))

    def _row_level(self, role, i):
        """Where the i-th room of a kind stands in a home of its own on several storeys."""
        if self.S == 1 or role in DAY and family(role) != "bathroom":
            return 0
        if family(role) == "bathroom":
            return 0 if i == 1 or self.S == 1 else 1 + i % (self.S - 1)
        return 1 + i % (self.S - 1)

    def _free_levels(self, role):
        """The storeys a count of the whole building may be put on: none whose own count is labelled."""
        fixed = {_level(f.get("scope")) for f in self.of("rooms") if family(f["role"]) == family(role)}
        levels = [l for l in range(self.S) if l not in fixed] or [l for l in range(self.S)]
        if role in DAY or ROOMS.get(role, "     ")[4] == "hall":
            return levels[:1]
        if role in ("guest_room", "suite") and self.S > 1:
            return [l for l in levels if l] or levels
        if role in BED and self.S > 1 and self.type in DWELL:
            return [l for l in levels if l] or levels
        if role in BATH and self.S > 1:
            return levels[::-1]
        return levels

    # ── things asked for in words ──
    def _elements(self):
        for f in self.of("element"):
            if f.get("state") != "asked":
                continue
            role, n, scope = f["role"], int(_value(f) or 1), f.get("scope")
            if role in SHAFTS:
                self.lifts += n
                continue
            if role == "stair_extra" or role == "external_stair":
                self.extra_stairs += n
                continue
            if role in ("mezzanine",):
                continue
            if role in ("roof_terrace",):
                self.site_or_roof = True
                self.roof_terrace = f
                continue
            if role in ("balcony",):
                self.balconies = f
                continue
            if role == "boundary_wall":
                continue                        # drawn with the land
            if role == "dumbwaiter":            # a small lift for the food: on the kitchen's storey and on the one above
                for l in range(min(2, self.S)):
                    self._put(l, Room(role))
                continue
            if role in FORM and role not in ROOMS:
                self.notes.append("«%s» (%s): nothing in ACS measures it; not drawn, noted" % (f["quote"], role))
                continue
            if role in FORM and role == "ensuite_bathroom":
                self.ensuite = True
                continue
            if role in ("mosque", "central_stair"):
                if role == "mosque" and not self._has("prayer"):
                    self._put(0, Room("prayer"))
                self.notes.append("«%s» (%s)" % (f["quote"], "drawn as the prayer room" if role == "mosque" else "the stair of the storey"))
                continue
            if role in SITE and scope not in ("flat",):
                for _ in range(min(n, 40)):
                    self.site_items.append([role, None, None, f])
                continue
            if role in SITE:                     # one for each flat, on the land
                for _ in self.all_units:
                    self.site_items.append([role, None, None, f])
                continue
            if role not in ROOMS:
                raise CannotBuild("no drawing for the element «%s» (%s)" % (f["quote"], role))
            if scope == "flat":
                for level, unit in self._which(f):
                    if not any(r.role == role and r.unit == unit for r in self.levels[level]):
                        for _ in range(n):
                            self._put(level, Room(role, unit=unit))
                continue
            have = [r for level in self.keys() for r in self.levels[level] if r.role == role]
            level = _level(scope) if _level(scope) is not None else self._free_levels(role)[0]
            for _ in range(max(0, n - len(have))):
                self._put(level, Room(role))

    # ── sizes and areas ──
    def _sizes(self):
        for kind in ("room_size", "room_area"):
            facts = self.of(kind)
            for f in facts:
                role, scope = f["role"], f.get("scope", "building")
                w, d = f.get("w"), f.get("d")
                area = f.get("value") or (f["min"] * 1.02 if f.get("min") else None) or (f["max"] * 0.95 if f.get("max") else None)
                if role in SITE:
                    items = [i for i in self.site_items if i[0] == role]
                    if not items:
                        items = [[role, None, None, f]]
                        self.site_items += items
                    for item in items[:int(f.get("count") or len(items))]:
                        if kind == "room_size":
                            item[1], item[2] = w, d
                        else:
                            item[1], item[2] = round(math.sqrt(area), 2), round(area / round(math.sqrt(area), 2), 2)
                    continue
                if role == "corridor" and w and not d:
                    self.corridor_w = float(w)
                    continue
                if kind == "room_size" and not (w and d):
                    raise CannotBuild("«%s»: one side only of the room is labelled" % f["quote"])
                if role in ("flat", "apartment_building", "villa_plot", "block") and scope != "building" or role in ("flat", self.unit_role) and self.all_units and role != "suite":
                    if kind == "room_area":
                        self.flat_area = getattr(self, "flat_area", {})
                        for _, u in self._which(f):
                            self.flat_area[u] = area
                        continue
                level = _level(scope)
                pool = [r for l in self.keys() if level is None or l == level for r in self.levels[l] if r.role == role and not r.sized and not r.area
                        and (scope != "flat" or r.unit)]
                if f.get("flat"):
                    units = {u for _, u in self._which(f)}
                    pool = [r for r in pool if r.unit in units]
                    want = [(l, u) for l, u in self._which(f) if not any(r.unit == u for r in pool)]
                elif scope == "flat":
                    want = [(l, u) for l, u in self.all_units if not any(r.unit == u for r in pool)]
                else:
                    want = []
                many = [g for g in facts if g["role"] == role and g.get("scope", "building") == scope]
                count = int(f.get("count") or (len(pool) if len(many) == 1 else 1) or 1)
                if scope == "flat":
                    count = len(pool) if len(many) == 1 else len(pool)
                    for l, u in want:
                        pool.append(self._put(l, Room(role, unit=u)))
                    count = max(count, len(pool)) if len(many) == 1 else 1
                while len(pool) < count:
                    if any(g["kind"] == "rooms" and g["role"] == role and g.get("bound", "exact") == "exact" and "min" not in g for g in self.facts):
                        raise CannotBuild("«%s» sizes %d rooms and the labels count fewer" % (f["quote"], count))
                    pool.append(self._put(level if level is not None else self._free_levels(role)[0], Room(role)))
                for r in pool[:count]:
                    if kind == "room_size":
                        r.sized, r.w, r.d = True, float(w), float(d)
                    else:
                        r.area = float(area)

    # ── what the facts leave open ──
    def _has(self, *roles):
        return any(r.role in roles for rooms in self.levels.values() for r in rooms) or any(i[0] in roles for i in self.site_items)

    def _asked(self, *roles):
        """The labels count this family in the whole building, on a storey or in a flat."""
        fams = {family(r) for r in roles}
        return any(f["kind"] == "rooms" and family(f["role"]) in fams for f in self.facts)

    def _add(self, level, role, unit=None, name=None):
        if role in self.ruled:
            return None
        self.notes.append("assumed: %s" % role)
        return self._put(level, Room(role, unit=unit, name=name))

    def _defaults(self):
        t = self.type
        for level, unit in self.all_units:
            own = [r for l in self.levels if self.row or l == level for r in self.levels[l] if r.unit == unit]
            fams = {family(r.role) for r in own}
            if "bedroom" not in fams and not {"studio", "suite"} & fams:
                up = 1 if self.row and self.S > 1 else level
                self._add(up, "bedroom", unit)
                if not self._asked("bedroom") and t != "resort" and not self.small:
                    self._add(up, "bedroom", unit)
            if "living" not in fams and not (self._asked("living") and not any(f.get("scope") == "flat" for f in self.of("rooms") if f["role"] == "living")):
                if not any(r.role in MAJLIS or r.role in ("studio", "suite") for r in own):
                    self._add(level, "living", unit)
            if not fams & {"kitchen", "open_kitchen"} and "kitchen" not in self.ruled and not self._scoped_total("kitchen"):
                self._add(level, "kitchen", unit)
            if "bathroom" not in fams and not self._scoped_total("bathroom"):
                for l in (range(min(self.S, 2)) if self.row else (level,)):
                    self._add(l, "bathroom", unit)
            if self.row:
                for l in range(self.S):
                    if not any(r.unit == unit for r in self.levels[l]):
                        r = self._plain(4.0, 4.0, "غرفة متعددة الاستخدام")
                        r.unit = unit
                        self.levels[l].append(r)
        if t in DWELL and not self.row or t == "villa_flats":
            home = [l for l in self.keys() if not self.units.get(l)]
            storeys = [l for l in range(self.S) if l in home]
            has = lambda *roles: any(r.role in roles and not r.unit for rooms in self.levels.values() for r in rooms) or any(i[0] in roles for i in self.site_items)
            asked = lambda role: any(f["kind"] == "rooms" and family(f["role"]) == family(role) and f.get("scope") != "flat" for f in self.facts)
            if storeys:
                g = storeys[0]
                if not has("kitchen", "open_kitchen") and "kitchen" not in self.ruled:
                    self._add(g, "kitchen")
                if not has("living") and not asked("living"):
                    self._add(g, "living")
                if not asked("bedroom") and not has("bedroom", "master_bedroom", "room"):
                    for _ in range(2 if self.small else 3):
                        self._add(storeys[-1], "bedroom")
                fixed = {_level(f.get("scope")) for f in self.of("rooms") if family(f["role"]) == "bathroom" and _level(f.get("scope")) is not None}
                counted = any(f.get("scope", "building") == "building" and f["role"] in ("bathroom", "wc") for f in self.of("rooms"))
                if not counted:
                    for l in storeys:
                        own = [r for r in self.levels[l] if family(r.role) == "bathroom"]
                        beds = [r for r in self.levels[l] if family(r.role) == "bedroom"]
                        if l in fixed or own:
                            continue
                        if beds or self.levels[l]:
                            self._add(l, "bathroom" if beds else "wc")
                        for _ in range(max(0, math.ceil(len(beds) / 2) - 1)):
                            self._add(l, "bathroom")
        self._others(t)
        n = sum(int(_value(f)) for f in self.of("docks"))
        if n:
            hall = next((r for r in self.levels[0] if r.where == "hall"), None)
            if hall is None:
                hall = self._plain(16.0, 10.0, "منطقة الاستلام")
                hall.role, hall.acs, hall.where, hall.sized = "receiving", "receiving", "hall", False
                self.levels[0].append(hall)
            if hall is not None and not hall.sized:
                hall.docks, wide = n, n * 4.5 + 1.0
                if hall.area:
                    hall.w, hall.d = wide, hall.area / wide
                else:
                    hall.fixed, hall.w = True, max(hall.w * Room.halls, wide)
                    hall.d = max(8.0, hall.d * Room.halls)
        for l in range(-self.basements, 0):
            if not self.levels[l]:
                cars = max([int(_value(f)) * (len(self.all_units) if f["scope"] == "flat" and self.all_units else 1) for f in self.of("parking")] + [0])
                if l == -1 and cars and self.cars_below():
                    pairs = min(range(1, 9), key=lambda k: abs(2.5 * math.ceil(cars / (2 * k)) - 17.0 * k))
                    self.levels[l].append(self._plain(2.5 * math.ceil(cars / (2 * pairs)) + 0.5, 17.0 * pairs + 0.4, "مواقف السيارات"))
                else:
                    self.levels[l].append(self._plain(6.0, 5.0, "مساحة خدمات القبو"))
        if self.annex == "roof" and not self.levels["annex"] and not self.units.get("annex"):
            r = Room("bedroom", name="غرفة متعددة الاستخدام")
            r.acs, r.role = "multipurpose", "multipurpose"
            self.levels["annex"].append(r)
        if self.mezzanine:
            r = self._plain(8.0, 6.0, "مساحة الميزانين")
            self.levels["mezz"].append(r)
        for l in range(self.S):
            if not self.levels[l] and not self.units.get(l) and not self._parks_here(l):
                self.levels[l].append(self._plain(5.0, 5.0, "مساحة متعددة الاستخدام"))

    def cars_below(self):
        return bool(self.basements and any(re.search(r"قبو|بدروم|سرداب|تحت الارض|تحت الأرض", f["quote"]) for f in self.of("parking") + self.of("basement"))
                    and re.search(r"(?:قبو|بدروم|سرداب)\S*\s+(?:\S+\s+){0,3}(?:ل?ل?مواقف|ل?ل?سيارات|ل?ل?موقف|كراج)|(?:مواقف|سيارات|سيارة|موقف|كراج)\s+(?:\S+\s+){0,3}\S*(?:قبو|بدروم|سرداب)", self.rec["text"]))

    def _parks_here(self, l):
        return False

    @staticmethod
    def _plain(w, d, name):
        r = Room("service_room", name=name)
        r.acs, r.role, r.w, r.d, r.where, r.sized = "service", "filler", w, d, "room", w * d > 100
        return r

    def _scoped_total(self, role):
        return any(f["kind"] == "rooms" and family(f["role"]) == family(role) and f.get("scope", "building") in ("building", "floor") for f in self.facts)

    def _others(self, t):
        """A plain, whole programme for a building that is no home."""
        def need(role, n=1, level=0):
            if not self._has(role) and not self._asked(role):
                for _ in range(n):
                    self._add(level, role)
        def wcs():
            if self.small or self._asked("bathroom") or self._has("wc", "bathroom") or {"wc", "bathroom"} & self.ruled:
                return
            for l in range(self.S):
                if self.units.get(l):
                    continue
                for name, acs in (("دورة مياه الرجال", "toilet_male"), ("دورة مياه النساء", "toilet_female")):
                    r = self._add(l, "wc", name=name)
                    if r:
                        r.acs = acs
        if t in ("warehouse",) and not self._has("storage_hall", "cold_room", "freezer_room", "hall"):
            need("storage_hall", self._several_halls())
        if t == "cold_store" and not self._has("cold_room", "freezer_room", "storage_hall"):
            need("cold_room", 2)
        if t == "factory" and not self._has("production_hall", "production_shed", "filling_hall", "sorting_hall"):
            need("production_hall")
        if t == "workshop" and not self._has("workshop"):
            need("workshop")
        if t == "office" and not self._has("office", "open_office", "manager_office"):
            for l in range(self.S):
                for _ in range(3):
                    self._add(l, "office")
        if t in ("school", "nursery") and not self._asked("classroom") and not self._has("infant_room", "playroom", "study_room"):
            need("classroom", 4)
        if t == "mosque" and not any(r.role == "prayer" for r in self.levels[0]):
            r = self._add(0, "hall", name="قاعة الصلاة")
            if r:
                r.role, r.acs, r.w, r.d = "prayer_hall", "prayer_hall", 14.0, 12.0
                if re.search(r"مصلى|المصلي", self.rec["text"]):
                    r.name = "المصلى"
        if t == "hotel" and not self._has("guest_room", "suite", "single_room", "double_room", "room", "studio") and not self.all_units:
            for l in range(1 if self.S > 1 else 0, self.S):
                for _ in range(6):
                    self._add(l, "guest_room")
        if t in ("restaurant", "cafe"):
            if not self._has("dining", "cafe", "restaurant", "family_section", "food_court") and not {"dining", "seating"} & self.ruled:
                r = self._add(0, "restaurant", name="صالة الطعام")
            need("kitchen")
        if t == "event_hall" and not self._has("hall", "wedding_hall"):
            need("hall")
        if t in ("shop", "mall") and not self._has("shop", "showroom", "hypermarket", "store", "workshop"):
            need("shop")
        if t == "petrol_station" and not self._has("shop", "cafe", "grocery"):
            need("shop")
        if t not in DWELL and t not in FLATS and t not in ("compound", "resort"):
            wcs()

    def _several_halls(self):
        m = [f for f in self.of("rooms") if f["role"] in ("warehouse",)]
        return int(_value(m[0])) if m else 1


# ── the drawing ─────────────────────────────────────────────────────────────
class Unfit(Exception):
    pass


def core_size(height, dwelling):
    import acs_life_safety as LS
    length, width = LS.stair_size(height, "villa" if dwelling else "general")[:2]
    return round(width + 0.15, 2), round(length + 0.35, 2)


class Way:
    """One way to lay the same rooms: the harness tries them from the plainest on, until the building meets
    every fact and the review of a neutral description finds nothing wrong with it."""

    def __init__(self, scale=1.0, end=False, spine=False, cores=2, slim=False, together=False, small=False, halls=1.0, single=False):
        self.scale, self.end, self.spine, self.cores, self.slim, self.together, self.small, self.halls = scale, end, spine, cores, slim, together, small, halls
        self.single = single                    # one band of rooms only, for a narrow building
        self.cost = 3.0 * single + (1.0 - scale) * 12 + 0.3 * end + 2.2 * spine + 2.5 * (cores == 1) + 1.5 * slim + 0.7 * together + 2.6 * small + (1.0 - halls) * 4


def ways_to_try():
    import itertools
    out = [Way(*v) for v in itertools.product((1.0, 0.92, 0.85, 0.78, 0.7), (False, True), (False, True), (2, 1), (False, True), (False, True), (False, True), (1.0, 0.7, 0.45))] + [
        Way(s, True, False, c, m, False, k, 1.0, True) for s in (1.0, 0.85, 0.7) for c in (2, 1) for m in (False, True) for k in (False, True)]
    return sorted(out, key=lambda w: w.cost)


WAYS = ways_to_try()


def s_small(drawing):
    return drawing.way.scale < 0.8 or drawing.way.small


class Drawing:
    """One layout in local metres: u along the corridor, v away from the front (front band v < 0)."""

    def __init__(self, prog, way, envelope=None, target=None):
        self.p, self.way, self.s, self.end, self.env, self.target = prog, way, way.scale, way.end, envelope, target
        self.rooms = {}           # level -> [dict]
        self.homes = prog.type in DWELL and len(prog.all_units) <= 1
        self.cw = (1.5 if self.homes else 1.3 if way.scale < 0.8 else 2.0) + T
        if getattr(prog, "corridor_w", None):
            self.cw = prog.corridor_w + T
        self.heights()
        self.lay()

    # ── heights ──
    def heights(self):
        p = self.p
        base = 3.4 if p.type in DWELL | FLATS else 3.8
        slab = 0.4
        self.H, self.wall = {k: base for k in p.keys()}, {}
        self.two_heights = set()
        self.room_wall = {}                     # role -> its own clear height, where one room has another than its storey
        said = sorted(p.of("height"), key=lambda f: (f.get("storey") is not None, -float(f["value"])))
        for f in said:
            what, v, at = f.get("what"), float(f["value"]), f.get("storey")
            keys = [at] if isinstance(at, int) and at in self.H else ([-1] if at == "basement" else [k for k in p.keys() if isinstance(k, int) and k >= 0])
            if isinstance(at, str) and at.startswith("storey:"):
                keys = [int(at.split(":")[1])]
            for k in keys:
                if what == "clear" and at is not None and k in self.wall and self.wall.get(("said", k)) and v < self.wall[k]:
                    one = next((g for g in said if g is not f and g.get("storey") == at and float(g["value"]) > v), None)
                    if one is not None:         # «مجلس الرجال أربعة ونصف وباقي الدور ثلاثة ونصف»: the taller is one room's
                        for role in MAJLIS | {"living", "hall", "production_hall", "storage_hall"}:
                            self.room_wall[role] = float(one["value"])
                        self.two_heights.add(k)
                        self.H[k] = max(self.H[k], float(one["value"]) + slab)
                        self.wall[k] = v
                    continue
                if what == "clear":
                    self.H[k], self.wall[k] = v + slab, v
                    self.wall[("said", k)] = at is not None
                else:
                    self.H[k] = v
        for k in self.H:
            self.wall.setdefault(k, round(self.H[k] - slab, 2))

    # ── one flat ──
    def flat(self, unit, rooms, W=None, D=None):
        s = self.s
        outer = [r for r in rooms if r.where != "svc"]
        inner = [r for r in rooms if r.where == "svc"]
        guests = next((r for r in outer if r.role in MAJLIS), None)
        table = next((r for r in outer if r.role == "dining"), None)
        if guests and table:
            outer.remove(table)
            outer.insert(outer.index(guests) + 1, table)
        if s < 0.9:                             # the kitchen moves to the inner strip
            inner = [r for r in outer if r.role == "kitchen" and not r.sized and not r.area] + inner
            outer = [r for r in outer if r not in inner]
        if not outer:
            outer, inner = inner[:1], inner[1:]
        entry_w = 1.6 + T
        od = max(r.clear(s)[1] for r in outer) + T
        sd = max([r.clear(s)[1] for r in inner] + [1.8]) + T
        hall = 1.2 + T
        ow = sum(r.clear(s)[0] + T for r in outer)
        iw = sum(r.clear(s)[0] + T for r in inner) + entry_w
        need_w, need_d = max(ow, iw), sd + hall + od
        area = getattr(self.p, "flat_area", {}).get(unit)
        if area and not W:
            W = max(need_w, area / (need_d - T) + T)
            if (need_w - T) * (need_d - T) > area * 1.03:
                raise Unfit("a flat of %.0f m² cannot hold its rooms here" % area)
        W, D = max(need_w, W or 0), max(need_d, D or 0)
        out = []
        extra = W - iw
        named = self.p.unit_role if self.p.unit_role not in ("studio", "suite") else None
        out.append(dict(role=ROOMS[named][0] if named else "entrance", name=ROOMS[named][1] if named else "مدخل الشقة", label=named or "entrance", rect=[0, 0, entry_w + extra, sd], unit=unit, to=["corridor", "hall"], key="entry"))
        u = entry_w + extra
        for r in inner:
            w = r.clear(s)[0] + T
            out.append(dict(room=r, rect=[u, 0, w, sd], unit=unit, to=["hall"]))
            u += w
        out.append(dict(role="corridor", name="ممر الشقة", rect=[0, sd, W, hall], unit=unit, to=[], key="hall"))
        free = [r for r in outer if not r.sized and not r.area]
        slack = W - ow
        u = 0.0
        deep = D - sd - hall
        for r in outer:
            w, d = r.clear(s)
            if r in free:
                w, d = w + slack / len(free), deep - T
            out.append(dict(room=r, rect=[u, sd + hall, w + T, (deep if r in free else d + T)], unit=unit, to=["hall"]))
            if r is table and guests:
                out[-1]["to"].append(out[-2])
            u += w + T
        return W, D, out

    # ── one storey ──
    def lay(self):
        p, s = self.p, self.s
        many = [k for k in p.keys() if k != "annex" or p.annex == "roof"]
        joined = len(many) > 1
        self.cores = []
        H = max(self.H.values())
        sw, sl = core_size(H, self.homes)
        if self.way.slim:
            sw, sl = sl, sw
        if joined:
            n = 1 if self.homes else self.way.cores
            for i in range(n + p.extra_stairs):
                name = "الدرج" if i == 0 else "الدرج الثاني" if i < n else "درج الخدمة"
                self.cores.append(dict(role="stairs", name=name, w=sw + T, d=sl + T, core="core_%d" % (i + 1), far=i % 2 == 1, kind="stair"))
        elif p.extra_stairs:
            p.notes.append("a second stair is asked for in a one-storey building")
            self.cores.append(dict(role="stairs", name="الدرج", w=sw + T, d=sl + T, core="core_1", far=False, kind="stair"))
        for i in range(p.lifts):
            self.cores.append(dict(role="elevator", name="مصعد" if p.lifts == 1 else "مصعد %d" % (i + 1), w=1.9 + T, d=2.0 + T, core="lift_%d" % (i + 1),
                                   far=False, kind="lift"))
        self.spine = None
        if self.way.spine:
            loose = [r for r in p.levels[0] if not r.unit and not r.sized and not r.mate]
            order = ["prayer_hall", "prayer", "restaurant", "dining", "cafe", "shop", "production_hall", "storage_hall", "workshop", "food_court", "showroom",
                     "hall", "wedding_hall", "open_office", "living", "reception", "waiting", "classroom", "kitchen", "majlis", "filler"]
            loose = sorted([r for r in loose if r.role in order], key=lambda r: order.index(r.role))
            if not loose or getattr(p, "corridor_w", None):
                raise Unfit("no room that the others could open onto")
            self.spine = loose[0]
        near = [c for c in self.cores if not c["far"]]
        far = [c for c in self.cores if c["far"]]
        plan = {}
        for level in many:
            plan[level] = self.bands(level, near, far)
        self.e0 = 2.6 if self.end and not self.spine else 0.0                      # the way in at the corridor's end
        need = {k: max(v["fw"], v["bw"]) + self.e0 for k, v in plan.items()}
        fd = {k: v["fd"] for k, v in plan.items()}
        bd = {k: v["bd"] for k, v in plan.items()}
        L = max(need.values())
        self.front, self.back = max(fd.values()), max(bd.values())
        if self.way.single:
            self.front = 0.0
        if self.spine:
            w, d = self.spine.clear(s)
            if self.front <= 1.01 and self.spine_front_free(plan):
                self.front = 0.0
            if not any(v["b"] for v in plan.values()) and not self.cores:
                self.back = 0.0
            if self.env:
                self.cw = self.env[1] - T - self.front - self.back
                L = max(L, self.env[0] - T)
            elif self.target:
                L = max(L, math.sqrt(self.target) * 0.9)
                self.cw = self.target / (L + T) - T - self.front - self.back
            elif self.spine.area:
                L = max(L, math.sqrt(self.spine.area) + T)
                self.cw = self.spine.area / (L - T) + T
            else:
                L = max(L, max(w, d) + T)
                self.cw = min(w, d) + T
            if self.cw < 2.2 + T:
                raise Unfit("the main room would be %.1f m deep" % (self.cw - T))
        if self.env:                                            # the outer size of the building is stated
            along, deep = self.env[0] - T, self.env[1] - T
            if L > along + 1e-6 or self.front + self.back + self.cw > deep + 1e-6:
                raise Unfit("the building's stated size cannot hold its rooms")
            more = deep - self.front - self.back - self.cw
            more = max(0.0, more)
            hall_front = any(r.where == "hall" and not r.sized for it in plan[0]["f"] for r in it.get("rooms", []))
            hall_back = any(r.where == "hall" and not r.sized for it in plan[0]["b"] for r in it.get("rooms", []))
            if self.way.single:
                self.back += more
            elif hall_front == hall_back:
                self.front, self.back = self.front + more / 2, self.back + more / 2
            elif hall_front:
                self.front += more
            else:
                self.back += more
            L = along
        elif self.target:                                       # the footprint's area is stated
            deep = self.front + self.back + self.cw
            along = self.target / (deep + T) - T if not self.spine else L
            if along < L - 1e-6:
                raise Unfit("a footprint of %.0f m² cannot hold its rooms" % self.target)
            L = along
        upper = any(isinstance(k, int) and k > 0 or k in ("mezz", "annex") for k in many)
        fill = bool(self.env or self.target) or upper           # an upper room rests on one below it
        self.L = L
        for level in many:
            if self.spine:
                need[level] = L
            own = fill and level != "annex" and not (isinstance(level, int) and level < 0)
            self.rooms[level] = self.draw(level, plan[level], L if own or far else need[level], near, far, own)

    @staticmethod
    def spine_front_free(plan):
        return not any(v["f"] for v in plan.values())

    def items(self, level):
        """What hangs on the corridor of a storey: flats, rooms, a bedroom with its own bathroom."""
        p = self.p
        rooms, out = p.levels[level], []
        for unit in p.units.get(level, []):
            own = [r for r in rooms if r.unit == unit]
            W, D, _ = self.flat(unit, own)
            out.append(dict(kind="flat", unit=unit, rooms=own, w=W, d=D))
        loose = [r for r in rooms if not r.unit and r is not self.spine]
        baths = [r for r in loose if r.role in ("bathroom", "master_bathroom", "ensuite_bathroom")]
        beds = [r for r in loose if r.role in ("bedroom", "master_bedroom", "room", "guest_room", "suite")]
        beds.sort(key=lambda r: r.role != "master_bedroom")
        each = bool(re.search(r"(?:كل|لكل)\s+(?:غرفه|غرفة|وحده|وحدة)\S*(?:\s+\S+){0,3}\s*\S*حمام|بحمامها|بحماماتها|حمامها", p.rec["text"]))
        private = [b for b in baths if b.role != "bathroom"]
        spare = [b for b in baths if b.role == "bathroom"]
        pairs = {}
        for bed in beds:
            if private and bed.role in ("master_bedroom", "guest_room", "suite", "bedroom"):
                pairs[bed] = private.pop(0)
            elif spare and (len(spare) > 1 and bed.role == "master_bedroom" or each and len(spare) >= 1 and len(baths) >= len(beds)):
                pairs[bed] = spare.pop()
        done = set()
        dining = [r for r in loose if r.role == "dining"]
        for r in loose:
            if r in done:
                continue
            if r in pairs:
                bath = pairs[r]
                bath.mate = r
                done |= {r, bath}
                out.append(dict(kind="suite", rooms=[r, bath]))
            elif r in pairs.values():
                continue
            elif r.role in MAJLIS and dining and p.type in DWELL | {"villa_flats"}:
                d = dining.pop(0)
                third = next((m for m in loose if m.role in MAJLIS and m is not r and m not in done), None) if p.type == "villa_flats" else None
                done |= {r, d, third}
                out.append(dict(kind="pair", rooms=[r, d] + ([third] if third else [])))
            elif r.role == "dining" and any(m.role in MAJLIS for m in loose) and r in dining and p.type in DWELL | {"villa_flats"}:
                continue
            else:
                done.add(r)
                out.append(dict(kind="room", rooms=[r]))
        for d in dining:
            if d not in done:
                done.add(d)
                out.append(dict(kind="room", rooms=[d]))
        for it in out:
            if it["kind"] != "flat":
                it["w"] = sum(r.clear(self.s)[0] + T for r in it["rooms"])
                it["d"] = max(r.clear(self.s)[1] + T for r in it["rooms"])
        return out

    def bands(self, level, near, far):
        p = self.p
        items = self.items(level)
        f, b = [], []
        fw = 0.0
        bw = sum(c["w"] for c in near)
        fard = sum(c["w"] for c in far)
        self.entry_w = (2.0 if self.homes or s_small(self) else 3.6) + T
        if level == 0 and not self.end and not self.spine:
            fw += self.entry_w
        dock = [i for i in items if any(r.where == "hall" for r in i["rooms"])] if p.of("docks") else []
        day = lambda it: any(r.role in DAY for r in it["rooms"])
        order = sorted(items, key=lambda it: (-(it in dock), -it["w"]))
        for it in order:
            if it in dock and it is dock[0]:
                side = self.dock_band
                (f if side == "f" else b).append(it)
                if side == "f":
                    fw += it["w"]
                else:
                    bw += it["w"]
                continue
            if self.spine and not self.end or self.way.single:
                b.append(it); bw += it["w"]       # its street side stays free for the way in
                continue
            if self.way.together and any(r.where == "hall" for r in it["rooms"]):
                b.append(it); bw += it["w"]
                continue
            if fw <= bw + fard:
                f.append(it); fw += it["w"]
            else:
                b.append(it); bw += it["w"]
        f.sort(key=lambda it: not day(it))
        depth = lambda band, least: max([it["d"] for it in band] + [least])
        return dict(f=f, b=b, fw=fw, bw=bw + fard, fd=depth(f, 1.0 if self.spine or self.end or level != 0 else 3.0 + T), bd=depth(b, max([c["d"] for c in near + far] + [1.0])))

    dock_band = "b"

    def draw(self, level, plan, L, near, far, fill):
        p, s, out = self.p, self.s, []
        cw = self.cw
        e0 = self.e0
        corridor = dict(role="corridor", name="الممر", rect=[e0, 0, L - e0, cw], to=[], key="corridor", outside=[])
        if self.spine and level == 0:
            corridor = dict(room=self.spine, rect=[e0, 0, L, cw], to=[], key="corridor", outside=[("L" if self.end else "F", 1.2 if cw < 4 else 1.6, True)])
        out.append(corridor)
        fdepth, bdepth = self.front, self.back
        def place(rec, side, u, w, d):
            rec["rect"] = [u, cw, w, d] if side == "b" else [u, -d, w, d]
            rec["side"] = side
            out.append(rec)
        u = e0
        for c in near:
            place(dict(role=c["role"], name=c["name"], core=c["core"], to=["corridor"], key=c["core"]), "b", u, c["w"], c["d"])
            u += c["w"]
        bu = u
        u = L
        for c in far:
            u -= c["w"]
            place(dict(role=c["role"], name=c["name"], core=c["core"], to=["corridor"], key=c["core"]), "b", u, c["w"], c["d"])
        bend = u
        fu = e0
        if level == 0 and not self.spine:
            role, name = ("entrance", "المدخل") if self.homes else ("lobby", "بهو المدخل")
            if self.end:
                out.append(dict(role=role, name=name, rect=[0, 0, e0, cw], to=["corridor"], key="entrance", outside=[("L", 1.1, True)]))
            else:
                place(dict(role=role, name=name, to=["corridor"], key="entrance", outside=[("F", 1.2 if self.homes else 1.6, True)]), "f", 0.0, self.entry_w,
                      min(fdepth, 3.2 + T) if not fill else fdepth)
                fu = self.entry_w
        for side, items, start, stop in (("f", plan["f"], fu, L), ("b", plan["b"], bu, bend)):
            used = sum(it["w"] for it in items)
            room_for = stop - start - used
            depth = fdepth if side == "f" else bdepth
            loose = [r for it in items if it["kind"] != "flat" for r in it["rooms"] if not r.sized and not r.area]
            flats = [it for it in items if it["kind"] == "flat"]
            halls = [r for r in loose if r.where == "hall"]
            stretch = {}
            if fill and room_for > 1e-6 and depth > 0.5:
                target = halls or [r for r in loose if r.where != "svc"] or loose
                if p.type in DWELL | {"villa_flats"} and any(r.role in BED for r in target) and room_for / len(target) > 2.5:
                    target = [r for r in target if r.role not in BED]       # no bedroom as wide as a hall
                if target or flats:
                    each = room_for / (len(target) or len(flats))
                    for r in target:
                        stretch[r] = each
                    if not target:
                        for it in flats:
                            it["w"] += each
                elif room_for >= 1.2:
                    r = Program._plain(3.0, 3.0, "خدمات المبنى")
                    r.exact = (room_for - T, depth - T)
                    items = items + [dict(kind="room", rooms=[r], w=room_for, d=depth)]
                    stretch[r] = 0
                    loose.append(r)
                else:
                    raise Unfit("a strip too narrow to fill")
            u = start
            for it in items:
                if it["kind"] == "flat":
                    W, D, recs = self.flat(it["unit"], it["rooms"], it["w"], depth if fill else it["d"])
                    for rec in recs:
                        x, y, w, d = rec["rect"]
                        rec["rect"] = [u + x, cw + y, w, d] if side == "b" else [u + x, -(y + d), w, d]
                        rec["side"] = side
                        rec["key"] = "%s_%s" % (it["unit"], rec["key"]) if rec.get("key") else None
                        rec["to"] = [t if t == "corridor" or isinstance(t, dict) else "%s_%s" % (it["unit"], t) for t in rec["to"]]
                        out.append(rec)
                    u += W
                    continue
                for r in it["rooms"]:
                    w, d = r.clear(s, None)
                    if r in stretch:
                        w += stretch[r]
                    if fill and not r.sized and not r.area:
                        d = depth - T
                        if r.role in BED and p.type in DWELL | {"villa_flats"}:       # no bedroom of more than 28 m²: the storey steps back there
                            d = min(d, max(3.3, 28.0 / w)) if w < 8 else d
                    rec = dict(room=r, to=["corridor"])
                    place(rec, side, u, w + T, d + T)
                    u += w + T
                if it["kind"] == "suite":
                    out[-1]["to"] = [out[-2]]
                if it["kind"] == "pair":
                    for k in range(1, len(it["rooms"])):
                        out[-k]["to"] = ["corridor", out[-k - 1]]
        return out

    def bbox(self):
        """The footprint of the enclosed rooms of every storey: [u0, v0, u1, v1] on wall centrelines."""
        rects = [r["rect"] for rooms in self.rooms.values() for r in rooms]
        return (min(r[0] for r in rects), min(r[1] for r in rects), max(r[0] + r[2] for r in rects), max(r[1] + r[3] for r in rects))


# local (u, v) -> world, for the side the front or the corridor's end faces
def turner(side, end, box):
    u0, v0, u1, v1 = box
    if not end:
        if side == "S":
            return lambda r: [r[0] - u0, v1 - r[1] - r[3], r[2], r[3]], {"F": "S", "B": "N", "L": "W", "R": "E"}, (u1 - u0, v1 - v0)
        if side == "N":
            return lambda r: [r[0] - u0, r[1] - v0, r[2], r[3]], {"F": "N", "B": "S", "L": "W", "R": "E"}, (u1 - u0, v1 - v0)
        if side == "E":
            return lambda r: [v1 - r[1] - r[3], r[0] - u0, r[3], r[2]], {"F": "E", "B": "W", "L": "N", "R": "S"}, (v1 - v0, u1 - u0)
        return lambda r: [r[1] - v0, r[0] - u0, r[3], r[2]], {"F": "W", "B": "E", "L": "N", "R": "S"}, (v1 - v0, u1 - u0)
    if side == "S":
        return lambda r: [r[1] - v0, u1 - r[0] - r[2], r[3], r[2]], {"F": "W", "B": "E", "L": "S", "R": "N"}, (v1 - v0, u1 - u0)
    if side == "N":
        return lambda r: [r[1] - v0, r[0] - u0, r[3], r[2]], {"F": "W", "B": "E", "L": "N", "R": "S"}, (v1 - v0, u1 - u0)
    if side == "E":
        return lambda r: [u1 - r[0] - r[2], r[1] - v0, r[2], r[3]], {"F": "N", "B": "S", "L": "E", "R": "W"}, (u1 - u0, v1 - v0)
    return lambda r: [r[0] - u0, r[1] - v0, r[2], r[3]], {"F": "N", "B": "S", "L": "W", "R": "E"}, (u1 - u0, v1 - v0)


def snapped(r):
    """The rectangle on a millimetre grid by its edges, so neighbours share the same wall line."""
    x0, z0, x1, z1 = (round(v + 1e-7, 3) for v in (r[0], r[1], r[0] + r[2], r[1] + r[3]))
    return [x0, z0, round(x1 - x0, 3), round(z1 - z0, 3)]


OPP = {"N": "S", "S": "N", "E": "W", "W": "E"}


def door(r, side, at, width, material="glass", **extra):
    _, origin, _ = C.edge(r, side)
    r["doors"].append(dict({"id": "%s_d%d" % (r["id"], len(r["doors"]) + 1), "edge": side, "offset": round(at - origin, 3), "width": width,
                            "height": 2.1, "material": material}, **extra))


def outside(rooms, r, side, width, main=False, at=None):
    runs = C.exterior_runs(r, list(rooms.values()), side)
    if not runs:
        raise Unfit("no outside wall for the door of %s" % r["name"])
    lo, hi = max(runs, key=lambda t: t[1] - t[0])
    if hi - lo < width + 0.1:
        width = round(hi - lo - 0.2, 2)
    centre = (lo + hi) / 2 if at is None else lo + (hi - lo) * at
    door(r, side, centre, width, "metal" if not main else "glass", **({"main": True, "entrance": True} if main else {}))


def storey_name(key, p):
    if key == "annex":
        return "الملحق العلوي"
    if key == "mezz":
        return "الميزانين"
    if key < 0:
        return "القبو" if p.basements == 1 else "القبو %d" % -key
    return "الدور " + AR_STOREY[key] if key < len(AR_STOREY) else "الدور %d" % key


def _free(rect, taken, W, D):
    x, z, w, d = rect
    if x < -1e-9 or z < -1e-9 or x + w > W + 1e-9 or z + d > D + 1e-9:
        return False
    return all(x + w <= a + 1e-9 or a + c <= x + 1e-9 or z + d <= b + 1e-9 or b + e <= z + 1e-9 for a, b, c, e in taken)


def pack(w, d, taken, W, D, prefer=None):
    """The first free place on the land for a w × d thing: against ``prefer`` when it can. The places tried are the
    corners made by the land and by what already stands on it."""
    best = None
    for a, b in ((w, d), (d, w)) if abs(w - d) > 1e-9 else ((w, d),):
        xs = sorted({0.0, round(W - a, 3)} | {round(t[0] + t[2], 3) for t in taken} | {round(t[0] - a, 3) for t in taken})
        zs = sorted({0.0, round(D - b, 3)} | {round(t[1] + t[3], 3) for t in taken} | {round(t[1] - b, 3) for t in taken})
        for z in zs:
            if z < 0 or z + b > D + 1e-9:
                continue
            for x in xs:
                if x < 0 or x + a > W + 1e-9:
                    continue
                away = {"S": D - z - b, "N": z, "E": W - x - a, "W": x}.get(prefer, 0)
                key = (round(away, 2), z, x)
                if (best is None or key < best[0]) and _free((x, z, a, b), taken, W, D):
                    best = (key, [x, z, a, b])
    return best[1] if best else None


def sides_of(p):
    streets = [f for f in p.of("street") if f.get("side")]
    entrance = [f["side"] for f in p.of("entrance") if f.get("side")]
    return streets, entrance


def candidates(rec, seconds=20.0, reasons=None):
    """The buildings that meet every fact, from the plainest way of drawing on."""
    reasons = [] if reasons is None else reasons
    Room.halls = 1.0
    first = Program(rec)
    many = first.S > 1 or not first.free or first.basements or first.annex or first.mezzanine
    todo = []
    for extra in range(0, 4 if first.free else 1):
        for way in WAYS:
            if (way.cores == 1 or way.slim) and not (many or extra):
                continue
            if way.together and not any(ROOMS[r.role][4] == "hall" for rs in first.levels.values() for r in rs if r.role in ROOMS):
                continue
            todo.append((way.cost + 3.0 * extra + (5.0 if way.spine and first.type in DWELL and first.S > 1 else 0.0), extra, way))
    todo.sort(key=lambda t: t[0])
    t0, dead = time.time(), set()
    for cost, extra, way in todo:
        if time.time() - t0 > seconds:
            reasons.append("no more ways tried after %d s" % seconds)
            return
        Room.halls = way.halls
        try:
            p = Program(rec, storeys=first.S + extra if first.free else None, small=way.small)
            model = assemble(p, way)
        except Unfit as exc:
            if str(exc) not in reasons:
                reasons.append(str(exc))
            continue
        left = unmet(model, rec)
        if left:
            why = "; ".join("«%s»: %s" % (f["quote"], w) for f, w in left)
            if why not in reasons:
                reasons.append(why)
            continue
        same = json.dumps(plain(model), sort_keys=True)
        if same in dead:
            continue
        dead.add(same)
        yield model, p.notes


def build(rec, good=None, most=6, seconds=20.0):
    """(model, notes) meeting every fact, or CannotBuild. ``good(model)`` counts what a review that knows nothing of
    his text finds wrong with the building: the first with nothing wrong is taken, else the one with the least."""
    reasons, best = [], None
    for n, (model, notes) in enumerate(candidates(rec, seconds, reasons)):
        if good is None:
            return model, notes
        wrong = good(plain(model))
        if best is None or wrong < best[0]:
            best = (wrong, model, notes)
        if not wrong or n + 1 >= most:
            break
    if best is None:
        raise CannotBuild(" / ".join(sorted(reasons, key=lambda r: "«" not in r)[:3]))
    return best[1], best[2]


def assemble(p, way):
    streets, entrance = sides_of(p)
    dockside = next((f["side"] for f in p.of("docks") if f.get("side")), None)
    front = entrance[0] if entrance else streets[0]["side"] if streets else None
    if front is None:
        front = OPP[dockside] if dockside in OPP else "S"
    buildings = p.of("building")
    envelope = next(((float(f["w"]), float(f["d"])) for f in buildings if f.get("w") and f.get("d")), None)
    target, p.limit = None, None
    for f in buildings:
        if f.get("w"):
            continue
        v = float(_value(f) or f.get("area"))
        bound = f.get("bound") or ("max" if f.get("max") else "min" if f.get("min") else "exact")
        if bound == "max":
            p.limit = v
        else:
            target = v * (1.02 if bound == "min" else 1.0)
    last = None
    options = [envelope, envelope[::-1]] if envelope else [None]
    plot = p.of("plot")
    for env in options:
        face = turner(front, way.end, (0, 0, 1, 1))[1]
        Drawing.dock_band = "f" if dockside and dockside == face["F"] else "b"
        if env:                                    # env is (width west-east, depth north-south): along the corridor first
            along = env if (front in "NS") != way.end else env[::-1]
        try:
            d = Drawing(p, way, along if env else None, target)
            box = d.bbox()
            turn, face, size = turner(front, way.end, box)
            if p.limit and (size[0] + T) * (size[1] + T) > p.limit:
                raise Unfit("a footprint of %.0f m², over the %.0f m² he allows" % ((size[0] + T) * (size[1] + T), p.limit))
            return finishup(p, d, turn, face, size, front, streets, plot, dockside)
        except Unfit as exc:
            last = exc
    raise last


def finishup(p, d, turn, face, size, front, streets, plot, dockside):
    levels, floors, z0 = [], {}, 0.0
    fw, fd = size[0] + T, size[1] + T                 # outer faces
    # ── the land ──
    need = {"N": 0.0, "S": 0.0, "E": 0.0, "W": 0.0}
    street_sides = [f["side"] for f in streets] or [front]
    main_street = street_sides[0]
    for f in p.of("setback"):
        side, v = f["side"], float(f["value"])
        where = {"front": [main_street], "back": [OPP[main_street]], "all": list("NSEW"),
                 "sides": [s for s in "NSEW" if s not in (main_street, OPP[main_street])]}.get(side, [side])
        for s in where:
            if s in need:
                need[s] = max(need[s], v)
    stated = [f for f in plot if f.get("w") and f.get("d")]
    area = next((float(f["area"]) for f in plot if f.get("area") and not f.get("w")), None)
    stalls = 0
    in_base = False
    for f in p.of("parking"):
        n = int(_value(f))
        stalls = max(stalls, n * len(p.all_units) if f["scope"] == "flat" and p.all_units else n)
        in_base = p.cars_below()
    items = list(p.site_items)
    if stated:
        w, dd = float(stated[0]["w"]), float(stated[0]["d"])
        shapes = [(w, dd), (dd, w)] if not [f for f in streets if f.get("side")] else [(w, dd) if main_street in "NS" else (dd, w)]
        if [f for f in streets if f.get("side")]:
            shapes.append(shapes[0][::-1])
    elif area:
        shapes = []
        k = max(8.0, fw + need["E"] + need["W"])
        while k <= area / 6:
            shapes.append((round(k, 2), round(area / round(k, 2), 3)))
            k += 1.0 if area < 3000 else 5.0
        shapes.sort(key=lambda s: abs(s[0] - s[1]))
    else:
        shapes = []
        for more in (3, 6, 10, 16, 24, 40, 70):
            lot = {s: max(need[s], (more if s != main_street else max(more, 6.5)) if s in (main_street, OPP[main_street]) else max(2.0, more / 2)) for s in "NSEW"}
            shapes.append((round(fw + lot["E"] + lot["W"], 1), round(fd + lot["N"] + lot["S"], 1)))
    placed = None
    why = "the building (%.1f × %.1f m) does not fit the land with its setbacks" % (fw, fd)
    for W, D in shapes:
        for wish in (3.0, 2.0, 1.0, 0.0):
            for front_first in (max(need[main_street], 6.0 if stalls or wish >= 3 else wish), max(need[main_street], wish)):
                least = {s: max(need[s], wish if s != main_street else front_first) for s in "NSEW"}
                if fw + least["E"] + least["W"] > W + 1e-6 or fd + least["N"] + least["S"] > D + 1e-6:
                    continue
                spare_x, spare_z = W - fw - least["E"] - least["W"], D - fd - least["N"] - least["S"]
                x0 = {"W": least["W"], "E": W - least["E"] - fw}.get(main_street, least["W"] + (spare_x / 2 if not items and not stalls else 0))
                zz = {"N": least["N"], "S": D - least["S"] - fd}.get(main_street, least["N"])
                got = outdoor(p, W, D, x0, zz, fw, fd, items, 0 if in_base else stalls, main_street, front)
                if got is not None:
                    placed = (W, D, x0, zz, got)
                    break
                why = "the land has no room left for what is asked outside (%s%s)" % (
                    ", ".join(sorted({i[0] for i in items})), " and %d car stalls" % stalls if stalls and not in_base else "")
            if placed:
                break
        if placed:
            break
    if not placed:
        raise Unfit(why)
    W, D, x0, zz, features = placed
    move = lambda r: [r[0] + x0 + T / 2, r[1] + zz + T / 2, r[2], r[3]]
    # ── the storeys ──
    model_h = d.H.get(1, d.H[0])
    elevation = {}
    up = 0.0
    for key in [k for k in p.keys() if not (isinstance(k, int) and k < 0)]:
        elevation[key] = round(up, 3)
        up += d.H[key]
    down = 0.0
    for key in range(-1, -p.basements - 1, -1):
        down -= d.H[key]
        elevation[key] = round(down, 3)
    wall_h = d.wall.get(1, d.wall[0])
    index = 0
    for key in p.keys():
        template = {"annex": "annex", "mezz": "mezzanine"}.get(key, "basement_%d" % -key if isinstance(key, int) and key < 0 else "floor_%s" % key)
        rooms, by_key, recs = {}, {}, d.rooms[key]
        numbers, seen = {}, {}
        for rec in recs:
            name = rec["room"].name if rec.get("room") else rec["name"]
            numbers[(name)] = numbers.get(name, 0) + 1
        for rec in recs:
            r = rec.get("room")
            role, name = (r.acs, r.name) if r else (rec["role"], rec["name"])
            seen[name] = seen.get(name, 0) + 1
            if numbers[name] > 1 or role in ("guest_room", "shop", "classroom"):
                if role in ("guest_room",) and isinstance(key, int):
                    name = "%s %d%02d" % (name, max(key, 0), seen[r.name])
                else:
                    name = "%s %d" % (name, seen[r.name if r else rec["name"]])
            rid = "%s_%s_%d" % (template, re.sub(r"\W", "", role), len(rooms) + 1)
            out = {"id": rid, "name": name, "role": role, "rect": snapped(move(turn(rec["rect"]))), "walls": ["N", "S", "E", "W"],
                   "doors": [], "windows": [], "points": []}
            if rec.get("unit"):
                out["unit_id"] = rec["unit"]
            if rec.get("core"):
                out["core_id"] = rec["core"]
            high = d.room_wall.get(r.role) if r and key in d.two_heights else None
            if high or abs(d.wall[key] - wall_h) > 1e-6:
                out["wall_h"] = high or d.wall[key]
            rooms[rid] = out
            rec["out"] = out
            out["_label"] = r.role if r else rec.get("label") or rec.get("key") or role
            if rec.get("label") in UNITS and p.row and key != 0:
                out["_label"], out["role"], out["name"] = "entrance", "entrance", "مدخل الوحدة %s" % seen[rec["name"]]
            if rec.get("key"):
                by_key[rec["key"]] = rid
        for rec in recs:
            big = rec.get("room") and rec["room"].role in ("prayer", "women_prayer", "restaurant", "dining", "waiting", "classroom", "cafeteria", "meeting", "hall", "gym")
            if big and "corridor" in rec["to"] and rec["out"]["rect"][2] * rec["out"]["rect"][3] > 45:
                a, b = rec["out"], rooms[by_key["corridor"]]
                side, lo, hi = max(C.contact(a, b), key=lambda t: t[2] - t[1])
                if hi - lo > 5.0:                       # a room for more than 49 people has two ways out
                    for at in (lo + 0.9, hi - 0.9):
                        connect(rooms, a["id"], b["id"], 1.0, at=round(at, 3))
                    rec["to"] = [t for t in rec["to"] if t != "corridor"]
            for to in rec["to"]:
                other = to["out"]["id"] if isinstance(to, dict) else by_key[to]
                width = 1.0 if not d.homes or rec.get("core") else 0.9
                try:
                    connect(rooms, rec["out"]["id"], other, width)
                except ValueError:
                    connect(rooms, rec["out"]["id"], other, 0.8)
        if key == 0:
            ways(p, d, recs, rooms, by_key, face, turn, dockside)
        if key == -1 and in_base:
            carpark(p, d, recs, rooms, stalls)
        windows(rooms, key)
        floors[template] = {"rooms": [dict(r) for r in rooms.values()]}
        level = {"index": index, "name": storey_name(key, p), "template": template, "elevation": elevation[key]}
        if isinstance(key, int) and key < 0:
            level["index"], level["kind"] = key, "basement"
        else:
            index += 1
        if key == "mezz":
            level["kind"] = "mezzanine"
        if key == "annex":
            level["kind"] = "roof_annex"
        levels.append(level)
    site = {"w": round(W, 3), "d": round(D, 3), "streets": street_sides, "features": features}
    widths = {f["side"]: float(f["width"]) for f in streets if f.get("width")}
    loose = [f for f in p.of("street") if f.get("width") and not f.get("side")]
    if widths:
        site["street_widths_m"] = widths
        site["street_width_m"] = widths.get(main_street, list(widths.values())[0])
    elif loose:
        site["street_width_m"] = float(loose[0]["width"])
    wall = next((f for f in p.of("element") if f.get("role") == "boundary_wall" and f.get("state") == "asked"), None)
    if wall:                                    # the land's own wall, with a gate on the street
        run = W if main_street in "NS" else D
        said = re.search(r"سور\s*([\d٠-٩]+(?:[.,٫][\d٠-٩]+)?)\s*م", wall.get("quote") or "")
        site["boundary_wall"], site["boundary_wall_h"] = True, float(said.group(1).replace("٫", ".").replace(",", ".")) if said else 2.5
        features.append({"id": "gate_car", "kind": "gate", "name": "بوابة السيارات", "edge": main_street, "x": round(run / 2, 2), "width": 5.0, "_role": "gate"})
        features.append({"id": "gate_walk", "kind": "gate", "name": "بوابة المشاة", "edge": main_street, "x": round(run / 2 + 5.0, 2), "width": 1.5, "_role": "gate"})
    model = {"meta": {"name": "مبنى الاختبار", "type": META[p.rec["type"]], "north": "-Z", "_row": p.row}, "site": site, "floor_height": round(model_h, 3), "wall_h": round(wall_h, 3),
             "wall_t": T, "levels": levels, "floors": floors}
    return model


def outer_side(rec, rooms, face):
    """The side a room off the corridor looks out on; the main room itself: its longest free wall that has no door yet."""
    if rec.get("side"):
        return face["F" if rec["side"] == "f" else "B"]
    taken = {x["edge"] for x in rec["out"]["doors"]}
    best = []
    for side in [face[k] for k in "BLRF"]:
        runs = C.exterior_runs(rec["out"], list(rooms.values()), side) if side not in taken else []
        if runs and max(b - a for a, b in runs) >= 2.0:
            best.append((-max(b - a for a, b in runs), side))
    return min(best)[1] if best else None


def ways(p, d, recs, rooms, by_key, face, turn, dockside):
    """The ways in and out of the ground storey: the main door, the stair's and the halls' own, the docks."""
    for rec in recs:
        for side, width, main in rec.get("outside", []):
            outside(rooms, rec["out"], face[side], width, main)
    if not d.homes:
        corridor = rooms[by_key["corridor"]]
        for side in ("L", "R"):
            if d.end and side == "L":
                continue
            try:
                outside(rooms, corridor, face[side], 1.0)
            except Unfit:
                pass
    for side in [f["side"] for f in p.of("entrance") if f.get("side")][1:]:        # a second entrance he names
        hosts = [rec for rec in recs if not rec.get("unit") and not rec.get("core")]
        hosts.sort(key=lambda rec: (rec.get("key") != "corridor", rec.get("room") is not None and rec["room"].where != "hall"))
        for rec in hosts:
            runs = C.exterior_runs(rec["out"], list(rooms.values()), side)
            if runs and max(b - a for a, b in runs) >= 1.4:
                rec["out"]["doors"] = [x for x in rec["out"]["doors"] if x["edge"] != side or x.get("main")]
                outside(rooms, rec["out"], side, 1.2, True)
                break
        else:
            raise Unfit("no outside wall for the entrance on %s" % side)
    halls = [rec for rec in recs if rec.get("room") and rec["room"].where == "hall" or rec.get("room") and rec["room"].role in ("shop", "restaurant", "cafe", "wash_bay", "car_wash", "car_lift_bay")]
    for rec in halls:
        side = outer_side(rec, rooms, face)
        if not side:
            continue
        rect = rec["out"]["rect"]
        run = rect[2] if side in "NS" else rect[3]
        docks_here = p.of("docks") and rec is halls[0]
        for at in ((0.06, 0.94) if run >= 14 else (0.2, 0.8) if run >= 9 else (0.5,)):
            if not docks_here:
                outside(rooms, rec["out"], side, 1.0 if rec["room"].where == "hall" else 1.4, at=at)
        if docks_here:                          # its wall is the docks': people leave by its other free walls
            for other in "NSEW":
                runs = C.exterior_runs(rec["out"], list(rooms.values()), other) if other != side and other != dockside else []
                if runs and max(b - a for a, b in runs) >= 3.0:
                    outside(rooms, rec["out"], other, 1.0, at=0.5)
    n = sum(int(_value(f)) for f in p.of("docks"))
    if n:
        host = next((rec for rec in halls if rec["room"].where == "hall"), None) or max(
            (rec for rec in recs if rec.get("room")), key=lambda rec: rec["out"]["rect"][2] * rec["out"]["rect"][3])
        side = outer_side(host, rooms, face) or face["B"]
        rect = host["out"]["rect"]
        if dockside and dockside != side:
            free = C.exterior_runs(host["out"], list(rooms.values()), dockside)
            if not free or max(b - a for a, b in free) < 4.0:
                raise Unfit("the hall has no outside wall on the docks' side")
            side = dockside
        run = rect[2] if side in "NS" else rect[3]
        pitch = 4.5
        if n * pitch > run + 1e-6:
            pitch = 3.8
            if n * pitch > run + 1e-6:
                raise Unfit("the hall's wall is too short for %d docks" % n)
        first = (run - (n - 1) * pitch) / 2
        host["out"]["docks"] = [{"id": "dock_%d" % (i + 1), "edge": side, "offset": round(first + i * pitch, 3), "width": 3.0, "height": 3.6, "count": 1,
                                 "name": "رصيف تحميل %d" % (i + 1)} for i in range(n)]


def carpark(p, d, recs, rooms, stalls):
    """The basement's plain room as the car park: its stalls drawn one by one."""
    rec = next((r for r in recs if r.get("room") and r["room"].role in ("filler", "parking")), None)
    if rec is None:
        raise Unfit("no room for the cars in the basement")
    out = rec["out"]
    out["name"], out["role"], out["_label"] = "مواقف السيارات", "parking", "parking"
    x, z, w, dd = out["rect"]
    spots = []
    zz, row = 0.2, 0
    if w < dd and int((w - 0.3) / 2.5) * 2 * int((dd - 0.3) / 17.0) < stalls:
        w, dd = dd, w                       # the room was turned with the building: its rows run the other way
        out["_turned"] = True
    while zz + 5.5 <= dd - 0.1 and len(spots) < stalls:
        xx = 0.2
        while xx + 2.5 <= w - 0.1 and len(spots) < stalls:
            spots.append((round(xx, 2), round(zz, 2)))
            xx += 2.5
        row += 1
        zz += 11.5 if row % 2 else 5.5
    if len(spots) < stalls:
        raise Unfit("the basement holds %d cars, not %d" % (len(spots), stalls))
    out["objects"] = [{"id": "stall_%d" % (i + 1), "role": "parking", "name": "موقف %d" % (i + 1), **({"x": b, "z": a, "w": 5.5, "d": 2.5} if out.pop("_turned", None) or turned else {"x": a, "z": b, "w": 2.5, "d": 5.5})}
                      for i, (a, b) in enumerate(spots) for turned in [w == out["rect"][3] and w != out["rect"][2]]]


def windows(rooms, key):
    if isinstance(key, int) and key < 0:
        finish(rooms, window_roles=set())
        return
    no = {"stairs", "elevator", "corridor", "bathroom", "toilet", "toilet_male", "toilet_female", "accessible_toilet", "cold_room", "freezer_room", "server",
          "storage_hall", "lobby", "entrance"}
    finish(rooms, skip_windows={rid for rid, r in rooms.items() if r["role"] in no or r.get("docks")})


def outdoor(p, W, D, x0, zz, fw, fd, items, stalls, street, front):
    """The land's features, or None when it cannot hold them."""
    taken = [(x0, zz, fw, fd)]
    lane = 1.4
    cx, cz = x0 + fw / 2, zz + fd / 2
    features = []
    back = OPP[street]
    for role, w, d, f in items:
        kind, name, dw, dd = SITE[role]
        w, d = float(w or dw), float(d or dd)
        side = f.get("side") if f.get("side") in OPP else back
        if re.search(r"امامي|أمامي|قدام", f["quote"]):
            side = street
        at = None
        free_size = role not in ("pool", "football_pitch") and not (f["kind"] == "room_size")
        for shrink in ((1.0, 0.75, 0.5) if free_size else (1.0,)):
            at = pack(round(w * shrink, 2), round(d * shrink, 2), taken, W, D, side)
            if at:
                break
        if not at:
            return None
        taken.append(tuple(at))
        n = sum(1 for g in features if g["_role"] == role) + 1
        many = sum(1 for i in items if i[0] == role) > 1
        features.append({"id": "%s_%d" % (role, n), "kind": kind, "name": "%s %d" % (name, n) if many else name, "rect": at, "_role": role})
    left = stalls
    while left > 0:
        got = None
        for row in range(min(left, 24 if stalls > 80 else 12), 0, -1):
            at = pack(round(2.5 * row, 2), 5.5, taken, W, D, street)
            if at:
                got = (row, at)
                break
        if not got:
            return None
        row, at = got
        taken.append(tuple(at))
        x, z, w, d = at
        across = w >= d or row == 1 and abs(w - 2.5) < 1e-6
        cars = [[round(x + 2.5 * i, 2), z, 2.5, 5.5] if abs(d - 5.5) < 1e-6 and abs(w - 2.5 * row) < 1e-6 else [x, round(z + 2.5 * i, 2), 5.5, 2.5] for i in range(row)]
        features.append({"id": "parking_%d" % (len(features) + 1), "kind": "parking", "name": "مواقف سيارات", "rect": at, "bays": row, "stalls": cars, "_role": "parking"})
        left -= row
    return features


# ── the harness's own measure of the facts ──────────────────────────────────
def unmet(model, rec):
    """[(fact, why)] for each labelled fact the drawn model does not meet, counted on the labels the harness gave
    its rooms (``_label``), never on a reading of the text."""
    out = []
    lv = model["levels"]
    above = [l for l in lv if l.get("kind") not in ("basement", "mezzanine", "roof_annex")]
    where = {"basement": [l for l in lv if l.get("kind") == "basement"], "annex": [l for l in lv if l.get("kind") == "roof_annex"]}
    def rooms(scope):
        n = _level(scope)
        if scope == "annex" and not where["annex"]:
            return [r for r in model["floors"][above[0]["template"]]["rooms"] if "الملحق الخارجي" in r["name"]]
        ls = where[scope] if scope in where else [above[n]] if isinstance(n, int) and 0 <= n < len(above) else lv
        return [r for l in ls for r in model["floors"][l["template"]]["rooms"]]
    label = lambda r: r.get("_label")
    clear = lambda r: (r["rect"][2] - T, r["rect"][3] - T)
    features = model["site"].get("features") or []
    units = sorted({r["unit_id"] for r in rooms(None) if r.get("unit_id")})
    text = rec["text"]
    inside = re.search(r"منه[اأ]|منهم|من ضمن|بينها|كل وحده ماستر|كل وحدة ماستر|كلها ماستر|احداها|إحداها|وحده منها|واحده منها", text)
    def fits(n, f):
        if f.get("min") is not None and n < f["min"] - 1e-6:
            return False
        if f.get("max") is not None and n > f["max"] + 1e-6:
            return False
        if f.get("value") is None:
            return True
        b = f.get("bound", "exact")
        return n >= f["value"] - 1e-6 if b == "min" else n <= f["value"] + 1e-6 if b == "max" else abs(n - f["value"]) < 1e-6
    for f in rec["facts"]:
        k, why = f["kind"], None
        if k == "storeys" and len(above) != f["value"]:
            why = "%d storeys drawn" % len(above)
        elif k == "basement":
            n = len(where["basement"])
            if (f["state"] == "ruled_out") == bool(n) or f.get("value") and n != f["value"]:
                why = "%d basements drawn" % n
        elif k == "annex":
            n = bool(where["annex"]) or any("الملحق الخارجي" in r["name"] for r in rooms(None))
            if (f["state"] == "ruled_out") == n and not (f["state"] == "asked" and GROUND_ANNEX.search(f["quote"] + " " + text)):
                why = "annex drawn: %s" % n
        elif k == "plot":
            w, d = model["site"]["w"], model["site"]["d"]
            if f.get("w") and f.get("d"):
                if sorted((round(w, 2), round(d, 2))) != sorted((float(f["w"]), float(f["d"]))):
                    why = "land %s × %s" % (w, d)
            elif f.get("area") and abs(w * d - f["area"]) > 0.01 * f["area"]:
                why = "land %.0f m²" % (w * d)
        elif k in ("street", "entrance") and f.get("side"):
            if k == "street" and f["side"] not in model["site"]["streets"]:
                why = "no street there"
            if k == "entrance" and not any(x.get("main") and x["edge"] == f["side"] for r in rooms("storey:0") for x in r["doors"]):
                why = "the main door is elsewhere"
        elif k == "building":
            x0, z0, x1, z1 = footprint(model)
            if f.get("w") and f.get("d"):
                if max(abs(a - b) for a, b in zip(sorted((x1 - x0, z1 - z0)), sorted((float(f["w"]), float(f["d"]))))) > 0.06:
                    why = "building %.2f × %.2f" % (x1 - x0, z1 - z0)
            else:
                a, want = (x1 - x0) * (z1 - z0), float(_value(f) or f["area"])
                bound = f.get("bound") or ("max" if f.get("max") else "min" if f.get("min") else "exact")
                if a > want * 1.001 if bound == "max" else a < want * 0.999 if bound == "min" else abs(a - want) > 0.03 * want:
                    why = "footprint %.0f m²" % a
        elif k == "setback":
            x0, z0, x1, z1 = footprint(model)
            open_ = {"W": x0, "N": z0, "E": model["site"]["w"] - x1, "S": model["site"]["d"] - z1}
            m = model["site"]["streets"][0]
            for s in {"front": [m], "back": [OPP[m]], "all": list("NSEW"), "sides": [s for s in "NSEW" if s not in (m, OPP[m])]}.get(f["side"], [f["side"]]):
                if open_.get(s, 99) < f["value"] - 0.01:
                    why = "%.2f m on %s" % (open_[s], s)
        elif k == "rooms":
            def count(rs):
                n = sum(1 for r in rs if label(r) == f["role"])
                if f["role"] == "bedroom" and inside:
                    n += sum(1 for r in rs if label(r) == "master_bedroom")
                return n
            if f["scope"] == "flat":
                own = {_level(g["scope"]) for g in rec["facts"] if g["kind"] == "rooms" and family(g["role"]) == family(f["role"]) and _level(g.get("scope")) is not None}
                skip = {r.get("unit_id") for l in own if isinstance(l, int) and 0 <= l < len(above) for r in rooms("storey:%d" % l)} if not model["meta"].get("_row") else set()
                ns = [count([r for r in rooms(None) if r.get("unit_id") == u]) for u in units if u not in skip]
                if not ns or (not all(fits(n, f) for n in ns) if not f.get("flat") else not any(fits(n, f) for n in ns)):
                    why = "in the flats: %s" % ns
            elif f["scope"] == "floor":
                ns = [count(model["floors"][l["template"]]["rooms"]) for l in above]
                if not all(fits(n, f) for n in ns):
                    why = "on the storeys: %s" % ns
            elif model["meta"].get("_row") and _level(f["scope"]) is not None:
                ns = [count([r for r in rooms(f["scope"]) if r.get("unit_id") == u]) for u in units]
                if not all(fits(n, f) for n in ns):
                    why = "in the units: %s" % ns
            elif f["role"] in ("one_bedroom_flat", "two_bedroom_flat"):
                beds = [sum(1 for r in rooms(None) if r.get("unit_id") == u and label(r) in BED) for u in units]
                n = beds.count(1 if f["role"] == "one_bedroom_flat" else 2)
                if not fits(n, f):
                    why = "%d such flats" % n
            else:
                n = count(rooms(f["scope"]))
                if not fits(n, f):
                    why = "%d drawn" % n
        elif k == "flats":
            per = [len({r["unit_id"] for r in model["floors"][l["template"]]["rooms"] if r.get("unit_id")}) for l in above]
            n = _level(f["scope"])
            if f["scope"] == "building" and not fits(len(units), f):
                why = "%d flats" % len(units)
            named = {_level(g["scope"]) for g in rec["facts"] if g["kind"] == "flats"}
            if f["scope"] == "floor" and not all(fits(x, f) for i, x in enumerate(per) if x and i not in named):
                why = "flats on the storeys %s" % per
            if isinstance(n, int) and not fits(per[n], f):
                why = "%d flats there" % per[n]
        elif k == "parking":
            n = sum(len(x.get("stalls") or []) for x in features) + sum(1 for r in rooms(None) for o in r.get("objects") or [] if o.get("role") == "parking")
            want = _value(f) * (len(units) or 1) if f["scope"] == "flat" else _value(f)
            if n < want:
                why = "%d stalls" % n
        elif k == "docks":
            got = [x for r in rooms(None) for x in r.get("docks") or []]
            if len(got) != _value(f) or f.get("side") and any(x["edge"] != f["side"] for x in got):
                why = "%d docks" % len(got)
        elif k == "room_size":
            pool = [r for r in rooms(f.get("scope")) if label(r) == f["role"]]
            sizes = [clear(r) for r in pool] + [(x["rect"][2], x["rect"][3]) for x in features if x.get("_role") == f["role"]]
            if f.get("w") and not f.get("d"):
                sizes = [(min(s), f["w"]) for s in sizes]
                f = dict(f, d=f["w"])
            good = [s for s in sizes if f.get("w") and f.get("d") and max(abs(a - b) for a, b in zip(sorted(s), sorted((float(f["w"]), float(f["d"]))))) < 0.011]
            if len(good) < (f.get("count") or 1):
                why = "sizes %s" % [tuple(round(v, 2) for v in s) for s in sizes][:4]
        elif k == "room_area" and f["role"] not in ("flat",):
            pool = [clear(r)[0] * clear(r)[1] for r in rooms(f.get("scope")) if label(r) == f["role"]] + [
                x["rect"][2] * x["rect"][3] for x in features if x.get("_role") == f["role"]]
            if f["role"] in UNITS and units:            # a home's own ground on the plan, inside its outer walls
                pool = []
                for u in units:
                    own = [r["rect"] for r in rooms("storey:0") if r.get("unit_id") == u]
                    if own:
                        pool.append((max(r[0] + r[2] for r in own) - min(r[0] for r in own) - T) * (max(r[1] + r[3] for r in own) - min(r[1] for r in own) - T))
            ok = [a for a in pool if (f.get("value") is None or abs(a - f["value"]) <= 0.02 * f["value"] or f.get("bound") == "min" and a >= f["value"] or f.get("bound") == "max" and a <= f["value"])
                  and (f.get("min") is None or a >= f["min"] - 0.01) and (f.get("max") is None or a <= f["max"] + 0.01)]
            if not ok:
                why = "areas %s" % [round(a, 1) for a in pool][:4]
        elif k == "element":
            role = f["role"]
            n = sum(1 for r in rooms(None) if label(r) == role) + sum(1 for x in features if x.get("_role") == role)
            if role in SHAFTS:
                n = len({r.get("core_id") for r in rooms(None) if r["role"] == "elevator"})
            if role in ("mezzanine",):
                n = sum(1 for l in lv if l.get("kind") == "mezzanine")
            if f["state"] == "ruled_out" and n:
                why = "%d drawn" % n
            if f["state"] == "asked" and n < (f.get("value") or 1) and (role in ROOMS or role in SITE or role in SHAFTS) and role not in FORM and min(n, 40) < (f.get("value") or 1):
                why = "%d drawn" % n
        elif k == "height":
            at = f.get("storey")
            named = {g.get("storey") for g in rec["facts"] if g["kind"] == "height" and g.get("storey") is not None}
            if isinstance(at, str) and at.startswith("storey:"):
                at = int(at.split(":")[1])
            ls = [above[at]] if isinstance(at, int) and at < len(above) else where["basement"] if at == "basement" else [l for i, l in enumerate(above) if i not in named]
            for l in ls:
                hs = [r.get("wall_h", model["wall_h"]) for r in model["floors"][l["template"]]["rooms"]]
                if f.get("what") == "clear" and min(abs(h - f["value"]) for h in hs) > 0.01:
                    why = "clear %s" % sorted(set(hs))
            if f.get("what") == "floor" and len(lv) > 1:
                i = above.index(ls[0]) if ls and ls[0] in above else None
                if i is not None and i + 1 < len(above) and abs(above[i + 1]["elevation"] - above[i]["elevation"] - f["value"]) > 0.01:
                    why = "floor to floor %.2f" % (above[i + 1]["elevation"] - above[i]["elevation"])
        elif k not in ("unclear", "street", "entrance", "storeys", "room_area", "room_size", "docks", "flats", "parking", "rooms", "setback", "building", "plot", "annex", "basement", "element", "height"):
            why = "a kind of fact this harness does not draw (%s)" % k
        if why:
            out.append((f, why))
    return out


def footprint(model):
    rects = [r["rect"] for f in model["floors"].values() for r in f["rooms"]]
    return (min(r[0] for r in rects) - T / 2, min(r[1] for r in rects) - T / 2, max(r[0] + r[2] for r in rects) + T / 2, max(r[1] + r[3] for r in rects) + T / 2)


def plain(model):
    """The model as ACS is given it: without the harness's own marks."""
    model = json.loads(json.dumps(model, ensure_ascii=False))
    model["meta"].pop("_row", None)
    for f in model["floors"].values():
        for r in f["rooms"]:
            r.pop("_label", None)
    for x in model["site"].get("features") or []:
        x.pop("_role", None)
    return model


def read(paths):
    for path in paths:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    rec = json.loads(line)
                    if rec["id"] in AMEND:
                        rec["facts"] = rec["facts"] + AMEND[rec["id"]][0]
                    yield rec


if __name__ == "__main__":
    good, bad = 0, []
    for rec in read(sys.argv[1:]):
        try:
            build(rec)
            good += 1
        except CannotBuild as exc:
            bad.append((rec["id"], str(exc)))
    print("built and meeting every labelled fact: %d" % good)
    print("not built: %d" % len(bad))
    for rid, why in bad:
        print("  %s: %s" % (rid, why[:300]))
