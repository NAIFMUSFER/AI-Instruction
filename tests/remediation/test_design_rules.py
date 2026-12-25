"""Audit of 25 Dec 2026: one list of room words, and the designers told the numbers the review holds.

The designers were asked for rooms called «meeting» and «prayer_hall» while the review's tables
knew «meeting_room» and «prayer_room»: an office was told it had no prayer room beside the one it
had, and the people of its meeting rooms were not counted. And the sizes, exits and people counts
a design is reviewed by never reached the designer who drew it.

Here: a room is read under every word its use goes by (acs_geometry_contract.SAME_ROOM) by the
packs, the store's check, the drawings and the import; the text both design services are sent
(acs_design_rules) names every word a check compares, from the checks' own source, and the
numbers the checks hold, from the checks' own constants.

Synthetic buildings and short synthetic briefs only; no network and no paid call.
Run: ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_design_rules.py
"""
from __future__ import annotations

import ast
import copy
import importlib
import os
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
os.environ.setdefault("ACS_ENV", "test")

import acs_agent_designer as D  # noqa: E402
import acs_design_rules as R  # noqa: E402
import acs_dwelling_zoning as DZ  # noqa: E402
import acs_geometry_contract as GC  # noqa: E402
import acs_life_safety as LS  # noqa: E402
import acs_openai_design as OD  # noqa: E402
import acs_programs as P  # noqa: E402
import acs_residential_access as RA  # noqa: E402
import acs_type_review as TR  # noqa: E402
import acs_typology_common as C  # noqa: E402
import role_words as RW  # noqa: E402
import typology_fixtures as F  # noqa: E402
import warehouse_planning as WP  # noqa: E402

PACKS = ("office", "retail", "school", "mosque", "hotel")
OLD = {"meeting_room": "meeting", "prayer_room": "prayer_hall", "guest_room": "hotel_room"}


def pack(name):
    return importlib.import_module("acs_typology_" + name)


def renamed(building, words=OLD):
    """``building`` with its rooms under the words the designers were asked for."""
    building = copy.deepcopy(building)
    for floor in building["floors"].values():
        for room in floor["rooms"]:
            room["role"] = words.get(room["role"], room["role"])
    return building


def codes(found):
    return sorted((f["code"], f["severity"], f.get("room") or "") for half in found for f in half)


class OneListOfRoomWords(unittest.TestCase):
    def test_a_room_is_read_under_every_word_its_use_goes_by(self):
        for word in ("meeting", "meeting_room", "Conference Room", "boardroom"):
            self.assertEqual(GC.read_role(word, {"meeting_room", "office"}), "meeting_room", word)
        self.assertEqual(GC.read_role("prayer_hall", {"prayer_room"}), "prayer_room", "an office's")
        self.assertEqual(GC.read_role("prayer_room", {"prayer_hall", "women_prayer_hall"}), "prayer_hall", "a mosque's")
        self.assertEqual(GC.read_role("hotel_room", {"guest_room", "suite"}), "guest_room")
        self.assertEqual(GC.read_role("archive", {"office"}), "archive", "a word of no group stays itself")
        self.assertIn("musalla", GC.every_word({"prayer_room", "office"}))
        words = [w for group in GC.SAME_ROOM for w in group]
        self.assertEqual(len(words), len(set(words)), "a word names one room")

    def test_the_packs_say_the_same_of_a_building_under_either_word(self):
        for name in ("office", "hotel", "school"):
            with self.subTest(pack=name):
                module, building = pack(name), getattr(F, name)()
                self.assertEqual(codes(module.check(renamed(building), {})), codes(module.check(building, {})))

    def test_an_office_is_not_told_it_lacks_the_prayer_room_it_has(self):
        office = renamed(F.office())
        self.assertTrue([r for f in office["floors"].values() for r in f["rooms"] if r["role"] == "prayer_hall"])
        found = TR.review(office, "مبنى مكاتب")
        self.assertNotIn("OFFICE_NO_PRAYER_ROOM", [f["code"] for f in found["blocking"] + found["advisory"]])
        bare = renamed(F.office(), {"prayer_room": "storage"})
        self.assertIn("OFFICE_NO_PRAYER_ROOM", [f["code"] for f in TR.review(bare, "مبنى مكاتب")["advisory"]])

    def test_its_people_are_counted_under_either_word(self):
        loads = pack("office").LOADS
        for new, old in OLD.items():
            if new not in loads:
                continue
            rooms = [{"id": "a", "role": new, "rect": [0, 0, 10, 8]}]
            other = C.read_roles({"floors": {"f": {"rooms": [dict(rooms[0], role=old)]}}}, set(loads))
            self.assertEqual(C.occupant_load(other["floors"]["f"]["rooms"], loads), C.occupant_load(rooms, loads))
        school = pack("school").LOADS
        for word, like in (("open_office", "office"), ("meeting_room", "waiting_room")):
            a, b = ([{"id": "a", "role": w, "rect": [0, 0, 10, 8]}] for w in (word, like))
            self.assertEqual(C.occupant_load(a, school), C.occupant_load(b, school), word)
            self.assertGreater(C.occupant_load(a, school), 0)

    def test_a_room_read_under_another_word_keeps_its_clear_size(self):
        building = {"meta": {"type": "office"}, "wall_t": 0.2, "wall_h": 3.2,
                    "levels": [{"index": 0, "template": "g"}],
                    "floors": {"g": {"rooms": [{"id": "m", "name": "اجتماعات", "role": "meeting", "rect": [0, 0, 6, 4],
                                                "doors": [], "windows": [], "walls": "full"}]}}}
        with C.measured_clear(building):
            room = C.read_roles(building, {"meeting_room"})["floors"]["g"]["rooms"][0]
            self.assertEqual(room["role"], "meeting_room")
            self.assertLess(C.min_side(room), 4)
        self.assertEqual(building["floors"]["g"]["rooms"][0]["role"], "meeting", "the saved plan keeps its word")

    def test_a_flat_above_the_shops_keeps_its_own_rooms(self):
        """A family's prayer corner is not a public prayer room counted at 0.65 m2 a person."""
        building = {"floors": {"f": {"rooms": [
            {"id": "a", "role": "prayer", "rect": [0, 0, 3, 3], "unit_id": "flat_1"},
            {"id": "b", "role": "prayer", "rect": [3, 0, 3, 3]}]}}}
        known = pack("retail").KNOWN_ROLES
        self.assertEqual([r["role"] for r in C.read_roles(building, known, flats=False)["floors"]["f"]["rooms"]],
                         ["prayer", "prayer_room"])

    def test_what_stops_a_plan_only_by_a_newly_read_word_is_told(self):
        """A one-storey office with one outside door: 200 m2 of offices and a 60 m2 meeting room."""
        def office(word):
            rooms = [("work", "open_office", [0, 0, 20, 8]), ("meet", word, [0, 8, 10, 6]),
                     ("lobby", "lobby", [10, 8, 10, 6])]
            return {"meta": {"type": "office"}, "wall_t": 0.2, "wall_h": 3.2, "site": {"w": 30, "d": 30},
                    "levels": [{"index": 0, "template": "g"}],
                    "floors": {"g": {"rooms": [
                        {"id": i, "name": i, "role": r, "rect": rect, "windows": [],
                         "doors": [{"id": "d", "edge": "S", "offset": 5, "width": 1.0}] if i == "lobby" else []}
                        for i, r, rect in rooms]}}}
        def short(word):
            found = TR.review(office(word), "مبنى مكاتب")
            return [(half, f["message"]) for half in ("blocking", "advisory") for f in found[half]
                    if f["code"] == "EGRESS_EXITS_SHORT"]
        self.assertEqual([half for half, _ in short("meeting_room")], ["blocking"], "read as before: it blocks as before")
        self.assertEqual([half for half, _ in short("meeting")], ["advisory"], "newly counted: told, and still approvable")
        self.assertEqual(short("meeting")[0][1], short("meeting_room")[0][1], "the same people are counted")

    def test_no_other_module_keeps_its_own_list(self):
        """The groups live in acs_geometry_contract: a review, drawing or import module that lists two
        words of one room beside each other keeps a copy that will differ one day."""
        # A home's own rooms are acs_residential_access's; many older lists name a toilet's words.
        allowed = {"acs_geometry_contract.py", "acs_residential_access.py"}
        pairs = [set(g) for g in GC.SAME_ROOM if "toilet" not in g]
        copies = []
        for path in sorted(ROOT.glob("*.py")):
            if path.name in allowed:
                continue
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, (ast.Set, ast.Tuple, ast.List)):
                    words = {e.value for e in node.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)}
                    copies += [(path.name, node.lineno, sorted(words & g)) for g in pairs if len(words & g) > 1]
        self.assertEqual(copies, [], "use acs_geometry_contract.every_word or read_role")



# What each kind of building is reviewed by, beside its own pack: the modules whose source names the words.
HOME = ("acs_dwelling_zoning", "acs_residential_access", "acs_life_safety")
STORE = ("warehouse_planning", "acs_life_safety", "acs_plan_integrity")
KINDS = {"villa": HOME, "apartment": HOME, "residential": HOME,
         "warehouse": STORE, "factory": STORE, "industrial": STORE, "logistics": STORE,
         "restaurant": ("acs_life_safety",), "event_hall": ("acs_life_safety",), "auto_workshop": ("acs_life_safety",),
         **{name: ("acs_typology_" + name, "acs_typology_common", "acs_life_safety") for name in PACKS},
         "hospital": ("acs_healthcare_program", "acs_life_safety")}
# Compared by the same checks and no room: the words of a building's type, of a wall and of a flight,
# and the names an opened plan may give the part of a storey that has no floor.
NOT_ROOMS = (LS.RESIDENTIAL | LS.SINGLE_DWELLING_WORDS | LS._MANY_DWELLING_WORDS | RA._OTHER_USE_TYPES
             | {"glass", "both", "up", "down", "none"} | {"open_to_below", "double_height", "void", "atrium"})
BRIEFS = {"villa": "فيلا سكنية من دورين", "apartment": "عمارة شقق من أربعة أدوار", "office": "مبنى مكاتب من أربعة أدوار",
          "retail": "مركز تجاري من دور واحد", "school": "مدرسة بنات من دورين فيها 12 فصل", "mosque": "مسجد في الرياض",
          "hotel": "فندق من خمسة أدوار", "warehouse": "مستودع مع أربعة أرصفة تحميل", "factory": "مصنع تغليف",
          "auto_workshop": "ورشة سيارات", "restaurant": "مطعم من دور واحد"}


def told_words(kind):
    """The words the designer of this kind is told, with the uses a home's checks read from a room's name."""
    told = set(R.roles(kind))
    if R.family(kind) == "home":
        for role, name in R.HOME_NAMES:
            room = {"id": "r", "role": role, "name": name}
            told |= {word for word, read in (("master_bedroom", DZ.is_master), ("women_majlis", DZ.is_women_majlis),
                                             ("muqallat", DZ.is_muqallat)) if read(room)}
            if DZ.is_circulation(room) and DZ.is_guest_named(room):
                told.add("guest_lobby")
    return told


def not_told(kind, told):
    """What a check of ``kind`` compares or counts and the designer is not told."""
    out = []
    for name in KINDS[kind]:
        module = importlib.import_module(name)
        out += [(name, line, sorted(group)) for line, group in RW.compared(module)
                if not group & told and not group <= NOT_ROOMS]
        if name.startswith("acs_typology_") and name != "acs_typology_common":
            out += [(name, "tables", [word]) for word in RW.tables(module) - told]
    return out


class TheDesignerIsTold(unittest.TestCase):
    """acs_design_rules.text: the words and the numbers of the review, in the request itself."""

    def test_every_word_a_check_compares_is_told(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                self.assertEqual(not_told(kind, told_words(kind) | {"other"}), [])
                text = R.text(BRIEFS[kind]) if kind in BRIEFS else ""
                for word in R.roles(kind) if text else ():
                    self.assertRegex(text, r"(?<![a-z_])%s(?![a-z_])" % word)

    def test_a_word_left_out_is_caught(self):
        """The test above can fail, for every kind of building."""
        for kind, words in (("school", {"courtyard", "playground", "yard"}), ("villa", {"majlis", "women_majlis"}), ("villa", {"kitchen"}),
                            ("warehouse", {"qc"}), ("warehouse", {"picking", "shipping"}), ("factory", {"production",
                            "assembly", "workshop"}), ("office", {"open_office"}), ("hotel", {"guest_room"}),
                            ("restaurant", {"elevator"})):
            with self.subTest(kind=kind, words=words):
                self.assertTrue(not_told(kind, (told_words(kind) | {"other"}) - words))

    def test_the_pupils_yard_is_told_as_the_room_the_check_counts(self):
        text = R.text(BRIEFS["school"])
        self.assertIn("courtyard or playground", text)
        self.assertIn("فناء 900 م²", text)              # 12 classes of 30, 2.5 m2 a pupil
        school = pack("school")
        building = F.school()
        for floor in building["floors"].values():
            floor["rooms"] = [r for r in floor["rooms"] if r["role"] not in ("courtyard", "playground")]
        told = {role: [c for c in codes(school.check(dict(building, floors={
            **building["floors"], "yard": {"rooms": [{"id": "y", "name": "فناء", "role": role, "rect": [0, 200, 20, 5],
                                                      "doors": [], "windows": []}]}},
            levels=building["levels"] + [{"id": "Y", "index": 0, "name": "فناء", "template": "yard"}]), {}))
            if c[0] == "SCHOOL_YARD_SMALL"] for role in ("courtyard", "playground")}
        self.assertTrue(all(told.values()), told)

    def test_the_sizes_told_are_never_under_the_tables(self):
        for name in PACKS:
            text = R.text(BRIEFS[name])
            sizes = dict()
            for part in text.split("Least size", 1)[1].split(": ", 1)[1].split(".\nOther roles")[0].split("; "):
                names, size = part.rsplit(" ", 1)
                for word in names.split(", "):
                    sizes[word.strip("*")] = [float(v) for v in size.split("/")] + [word.endswith("*")]
            for role, row in pack(name).ROOM_TABLE.items():
                if not row["min_area_m2"]:
                    continue
                area, width, outside = sizes[role]
                with self.subTest(pack=name, role=role):
                    self.assertTrue(0 <= area - row["min_area_m2"] < 0.011)
                    self.assertTrue(0 <= width - row["min_width_m"] < 0.011)
                    self.assertEqual(outside, row["exterior"] == "required")

    def test_a_home_is_told_the_least_sizes_of_its_rooms(self):
        text = R.text(BRIEFS["villa"])
        for row in RA._MINIMUM_TABLE["rooms"]:
            size = "%s/%g" % ("%g" % row["min_area_m2"] if row["min_area_m2"] else "-", row["min_width_m"])
            self.assertTrue(any(re.search(r"\b%s\b[^;]* %s[;.]" % (role, re.escape(size)), text) for role in row["roles"]),
                            row["key"])

    def test_the_rooms_of_a_home_known_by_name_are_read(self):
        told = told_words("villa")
        self.assertLessEqual({"master_bedroom", "women_majlis", "muqallat", "guest_lobby"}, told)

    def test_the_exits_and_the_walk_are_the_packs_own(self):
        for name in PACKS:
            text, limits = R.text(BRIEFS[name]), pack(name).EGRESS
            with self.subTest(pack=name):
                self.assertIn("%d on the ground floor" % limits["single_exit"][0], text)
                self.assertEqual("on the first floor" in text, bool(limits["single_exit"][1]))
                sprinkled, dry = (float(v) for v in re.search(r"at most ([\d.]+) m, ([\d.]+) without", text).groups())
                self.assertTrue(0 <= limits["travel_m"][1] - sprinkled < 0.11 and 0 <= limits["travel_m"][0] - dry < 0.11)
                for load in (1, 49, 50, 99, 100, 700):
                    told = [float(w) for w, least in re.findall(r"([\d.]+) m(?: from (\d+) people)?",
                            text.split("Corridors are clear ", 1)[1].split("\n")[0]) if load >= int(least or 1)][-1]
                    self.assertTrue(0 <= told - limits["corridor_m"](load) < 0.011, (load, told))

    def test_every_room_people_are_counted_in_is_told_with_its_count(self):
        for name in PACKS:
            said = R.text(BRIEFS[name]).split("People are counted one per ", 1)[1].split(". One exit")[0]
            groups = {word: float(part.split(" m2 in ")[0]) for part in said.split("; ")
                      for word in part.split(" m2 in ")[1].split(", ")}
            self.assertEqual({k: round(v[0], 1 if v[0] >= 2 else 2) for k, v in pack(name).LOADS.items()}, groups)

    def test_a_store_is_told_the_rooms_counted_as_offices_and_production(self):
        text = R.text(BRIEFS["factory"])
        said = text.split("People are counted one per ", 1)[1]
        self.assertTrue(said.startswith("9.3 m2 in offices"))
        for role in re.findall(r"[a-z_]+", " ".join(re.findall(r"\(([^)]*)\)", said))):
            room = {"id": "r", "name": "", "role": role, "rect": [0, 0, 31, 30]}
            self.assertEqual(WP.occupant_load([room]), 100, role)
        self.assertEqual(WP.occupant_load([{"id": "r", "name": "", "role": "storage", "rect": [0, 0, 31, 30]}]), 20)

    def test_the_truck_court_is_two_trucks_and_a_margin(self):
        text = R.text(BRIEFS["warehouse"])
        court, truck, margin, small, least = (float(v) for v in re.search(
            r"Truck court ([\d.]+) m deep before the docks \(two articulated trucks of ([\d.]+) m plus a margin of "
            r"([\d.]+) m\); a brief that names only rigid trucks of ([\d.]+) m needs ([\d.]+) m", text).groups())
        self.assertEqual((court, truck, margin, small),
                         (WP.TRUCK_COURT_MIN, WP.ARTICULATED_TRUCK_M, WP.COURT_MARGIN_M, WP.RIGID_TRUCK_M))
        self.assertEqual((court, least), (2 * truck + margin, 2 * small + margin))

    def test_a_car_workshop_is_told_the_rules_it_is_reviewed_by(self):
        text = R.text(BRIEFS["auto_workshop"])
        self.assertIn('meta.type is exactly "auto_workshop"', text)
        self.assertFalse(WP.is_warehouse({"meta": {"type": "auto_workshop"}}))
        self.assertNotIn("offices and production", text)
        self.assertNotRegex(text, r"\bassembly\b")        # a hall of people there, not a line of work
        self.assertIn("workshop", R.roles("auto_workshop"))
        gathering = re.search(r"where people gather \(([^)]*)\)", text).group(1).split(", ")
        self.assertTrue(gathering and all(LS.gathers(word) for word in gathering))
        self.assertNotIn("workshop", gathering)

    def test_the_type_told_is_the_one_the_design_is_checked_as(self):
        for kind, brief in BRIEFS.items():
            with self.subTest(kind=kind):
                self.assertEqual(R.kind_of(brief), kind)
                self.assertIn('meta.type is exactly "%s"' % kind, R.text(brief))
                self.assertEqual(P.checked_type(kind), kind)
        self.assertEqual(R.kind_of("مخزن تبريد"), "warehouse")       # a cold store is checked as a store
        self.assertNotIn("exactly", R.text("مبنى فيه مطعم وفندق"))      # two uses: the brief decides
        self.assertNotIn("meta.type", R.text("نادي رياضي"))            # no use ACS knows: none is made up

    def test_both_design_services_are_sent_it_before_the_brief(self):
        for brief in BRIEFS.values():
            block = R.text(brief)
            for sent in (D._task(brief), str(OD.request(brief))):
                sent = sent.replace("\\n", "\n")
                self.assertIn(block.split("\n")[1], sent)
                self.assertLess(sent.index(block.split("\n")[1]), sent.index("<brief>"))
        # The smallest allowance a villa is asked with still holds it (test_openai_design).
        self.assertGreaterEqual(OD.request("أريد فيلا من دورين على أرض ٢٠ × ٢٥", max_cents=57)["max_output_tokens"], 8192)


if __name__ == "__main__":
    unittest.main(verbosity=2)
