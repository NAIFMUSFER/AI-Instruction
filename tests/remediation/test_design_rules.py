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
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
os.environ.setdefault("ACS_ENV", "test")

import acs_agent_designer as D  # noqa: E402
import acs_design_rules as R  # noqa: E402
import acs_drafting_standards as DS  # noqa: E402
import acs_dwelling_zoning as DZ  # noqa: E402
import acs_geometry_contract as GC  # noqa: E402
import acs_life_safety as LS  # noqa: E402
import acs_openai_design as OD  # noqa: E402
import acs_plot_rules as PR  # noqa: E402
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


class SaudiCatalogue(unittest.TestCase):
    def test_available_catalogue_is_not_parcel_clearance(self):
        import acs_design_research as refs
        from unittest.mock import patch
        from urllib.parse import urlparse
        hosts = {urlparse(item["url"]).hostname for item in refs.CATALOG}
        self.assertEqual(hosts, {"momah.gov.sa", "architsaudi.dasc.gov.sa"})
        self.assertEqual({item["jurisdiction"] for item in refs.CATALOG}, {"Saudi Arabia"})
        with patch.object(refs, "_CACHE", {}), patch.object(refs, "_fetch", lambda s: dict(s, status="retrieved")):
            for kind in ("residential", "warehouse"):
                page = refs.research("الرياض", kind)
                self.assertFalse(page["numeric_rules_applied"])
                self.assertEqual(page["local_rules_status"], "NOT_VERIFIED")
                ids = {s["id"] for s in page["sources"]}
                self.assertTrue({"sa-architecture", "sa-urban-maps"}.issubset(ids))
                self.assertEqual("sa-residential" in ids, kind == "residential")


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
KINDS = {"mixed_use": ("acs_typology_retail", "acs_typology_common", *HOME),
         "villa": HOME, "apartment": HOME, "residential": HOME,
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
          "auto_workshop": "ورشة سيارات", "restaurant": "مطعم من دور واحد",
          "mixed_use": "مبنى متعدد الاستخدامات من أربعة أدوار"}
# What each brief means and how firmly it is told (audit of 25 Dec 2026, second check): the words
# name one building, or two, or one ACS's type reader does not weigh.
ONE, OPEN = "exactly", "unless the brief means another use"
MEANT = (
    ("مصنع بلاستيك 50 في 80 متر مع خط انتاج ومستودع خامات و3 ارصفة تحميل", "factory", OPEN),
    ("مصنع أغذية 40×60 فيه صالة إنتاج ومخازن تبريد ومستودع تعبئة", "factory", OPEN),
    ("مصنع أثاث مع مستودع للخشب ومكاتب إدارية ومعرض", "factory", OPEN),
    ("ورشة نجارة 15×20 مع مستودع أخشاب", "factory", OPEN),
    ("هايبرماركت 60×80 مع مستودع وثلاجات وأرصفة تحميل", "retail", OPEN),
    ("سوبرماركت 25 × 40 م مع مستودع خلفي", "retail", OPEN),
    ("محطة وقود مع محل تموينات ومسجد", "retail", OPEN),
    ("مركز لوجستي مع مكاتب", "logistics", OPEN),
    ("مستودع 3000 متر مع مكاتب إدارية دورين وسكن عمال", "warehouse", ONE),
    ("مستودع مقابل مصنع الألبان", "warehouse", ONE),
    ("محل تجاري 10 في 20 متر", "retail", OPEN),
    ("محلات تجارية عدد 5 مع دورات مياه", "commercial", OPEN),
    ("بقالة 6 في 10", "retail", OPEN),
    ("دكان ٥ في ٨ مع حمام ومطبخ صغير", "retail", OPEN),
    ("عمارة تجارية دورين: معارض تحت ومكاتب فوق", "commercial", OPEN),
    ("مبنى مكاتب 5 أدوار مع محلات بالأرضي", "commercial", OPEN),
    ("عمارة سكنية تجارية: محلات بالدور الأرضي وشقق فوقها ثلاثة أدوار", "mixed_use", OPEN),
    ("عمارة 4 أدوار، الأرضي معارض تجارية والباقي شقق سكنية", "mixed_use", OPEN),
    ("عمارة ٣ أدوار مع محلات بالأرضي", "mixed_use", OPEN),
    ("محل تجاري وفوقه شقتين", "mixed_use", OPEN),
    ("عمارة محلين تحت وفوقهم شقق", "mixed_use", OPEN),
    ("عمارة فيها محلان وثلاث شقق", "mixed_use", OPEN),
    ("عمارة: محلين تحت وفوقهم مكاتب", "commercial", OPEN),
    ("دكانين 5 في 10", "retail", OPEN),
    ("عمارة 5 أدوار كلها مكاتب", "office", OPEN),
    ("عمارة سكنية 4 أدوار بدون محلات", "apartment", ONE),
    ("عمارة 4 أدوار مع مسجد صغير", "apartment", OPEN),
    ("فيلا دورين مع ملحق خارجي ومستودع صغير وغرفة سائق", "villa", ONE),
    ("مستودع وشقق فوقه", "apartment", OPEN),
    ("فيلا دورين مع محل", "villa", OPEN),
    ("عندي محل وأبغى أبني فيلا دورين", "villa", OPEN),
    ("محل في منطقة سكنية 6×10", "retail", OPEN),
    ("مدرسة أهلية فيها مسجد ومقصف", "school", OPEN),
    ("أرض 20 في 30 بجوار مسجد", None, None),
)


def told_words(kind):
    """The words the designer of this kind is told, with the uses a home's checks read from a room's name."""
    told = set(R.roles(kind))
    if R.family(kind) == "home" or R._with_homes(kind):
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

    def told_sizes(self, text):
        """{role: [area, width, on an outside wall]} of the size line."""
        sizes = {}
        for part in text.split("Least size", 1)[1].split(": ", 1)[1].split(".\nOther roles")[0].split("; "):
            names, size = part.rsplit(" ", 1)
            for word in names.split(", "):
                self.assertNotIn(word.strip("*"), sizes, "one size a room")
                sizes[word.strip("*")] = [0 if v == "-" else float(v) for v in size.split("/")] + [word.endswith("*")]
        return sizes

    def test_the_sizes_told_are_never_under_the_tables(self):
        """Nor under the least size of a home's room, which the review holds in any building people sleep in:
        a flat above the shops was told a living room of 6.5 m2 and held to 11.2."""
        homes = {role: row for row in RA._MINIMUM_TABLE["rooms"] for role in row["roles"]}
        for name in (*PACKS, "mixed_use"):
            table, sizes = pack(TR.SPEC["packs"][name]).ROOM_TABLE, self.told_sizes(R.text(BRIEFS[name]))
            for role, row in table.items():
                if not row["min_area_m2"]:
                    continue
                area, width, outside = sizes[role]
                least = max(row["min_area_m2"], (homes.get(role) or {}).get("min_area_m2") or 0)
                if (name, role) == ("school", "classroom"):
                    least = 56                                  # the counted program's own figure, in whole metres
                with self.subTest(pack=name, role=role):
                    self.assertTrue(0 <= area - least < 0.011)
                    self.assertTrue(0 <= width - max(row["min_width_m"], (homes.get(role) or {}).get("min_width_m") or 0) < 0.011)
                    self.assertEqual(outside, row["exterior"] == "required")
        mixed = self.told_sizes(R.text(BRIEFS["mixed_use"]))
        for role in set(homes) & set(R.HOME_ROLES):
            self.assertGreaterEqual(mixed[role][0], homes[role]["min_area_m2"] or 0, role)

    def test_a_home_s_distances_and_stairs_are_the_review_s(self):
        for kind in ("villa", "apartment", "mixed_use"):
            told = [float(v) for v in re.search(
                r"The guest WC is within ([\d.]+) m of the majlis door; a flat's corridor over ([\d.]+) m is noted\.",
                R.text(BRIEFS[kind])).groups()]
            with self.subTest(kind=kind):
                self.assertEqual(told, [DZ.GUEST_WC_MAX_M, DZ.CORRIDOR_MAX_M])

    # The kinds of home in the owner's words, with and without the line the signed-in form adds.
    HOMES_SAID = ("فيلا من دورين", "بيت دورين كل دور شقة", "فيلا ثلاث شقق", "مجمع فلل ثلاث فلل", "عمارة سكنية من 4 أدوار",
                  "بناية سكنية", "وحدات سكنية ستة", "عمارة: فيلا للمالك وشقتين للإيجار", "سكن طلاب من 3 أدوار", "سكن عمال",
                  "أرض 20 في 25 أبغى تصميم")

    def reviewed(self, brief, width, levels=3, plan=None):
        """The plot rules the review itself measures a plan of this brief by, on streets ``width`` wide."""
        plan = plan or {"meta": {"type": R.kind_of(brief) or "residential"}, "levels": [], "floors": {},
                        "site": {"w": 20, "d": 25, "streets": ["N", "E"]}}
        rows, resolve = [{"metric": "level_count", "expected": levels}], PR.resolve
        wide = lambda plot, *more, **options: resolve(dict(plot, street_width_m=width, street_widths_m={"E": width}
                                                           if "E" in plot["streets"] else {}), *more, **options)
        with patch.object(PR, "check", return_value=([], [])) as check, patch.object(PR, "resolve", wide):
            PR.default_check(plan, brief, rows)
        return check.call_args.args[1]

    def test_a_home_is_told_the_row_of_the_land_it_is_reviewed_by(self):
        """Audit of 25 Dec 2026: no setback, cover, car or front line was told, and a first repair told
        «بناية سكنية» and «سكن طلاب» a villa's 1.5 m where the review holds 2 m."""
        for said in self.HOMES_SAID:
            for brief in (said, said + "\nنوع المشروع: سكني / عمارة / فيلا"):
                with self.subTest(brief=brief):
                    cover, upper, part, front, wide, other, side, tall, line, cars = re.search(
                        r"Ground floor up to ([\d.]+)% of the plot, first[^%]+?up to ([\d.]+)%\. Leave residual space at the rear\. Where the brief gives no "
                        r"setback, the outer walls keep 1/(\d+) of the street's width: at least ([\d.]+) m from the main "
                        r"street(?: \(([\d.]+) m from one of 30 m or more\))?, ([\d.]+) m from another; ([\d.]+) m"
                        r"(?: \(([\d.]+) m above five storeys\))? from a neighbour; and ([\d.]+) m at the front until the cars "
                        r"are drawn inside the plot: ([^\n]*)\.\n", R.text(brief)).groups()
                    for width in (10, 15, 20, 30, 40):
                        for levels in (2, 6):
                            rules = self.reviewed(brief, width, levels)
                            north = float(wide) if wide and width >= 30 else max(float(front), width / int(part))
                            self.assertEqual(rules["setbacks_m"], {
                                "N": north, "E": max(float(other), width / int(part)),
                                **dict.fromkeys("SW", float(tall if tall and levels > 5 else side))})
                    self.assertEqual(float(upper) / 100, PR.DEFAULTS[PR.APARTMENTS if rules["dwelling"] == PR.APARTMENTS else PR.VILLA]["coverage_upper"])
                    self.assertEqual((rules["max_coverage"], float(line)), (float(cover) / 100, PR.STALL_D))
                    self.assertEqual(cars, {
                        PR.VILLA: "1 on a plot up to 400 m2, 2 above", PR.APARTMENTS: "1.5 a flat",
                        PR.VILLA_UNITS: "1 on a plot up to 400 m2, 2 above, one more for each other unit"}[rules["dwelling"]])

    def test_the_front_line_told_moves_with_the_cars_the_review_counts(self):
        """A villa whose front wall stands 3 m back: measured there with its two cars drawn, and at 5.5 m without one."""
        brief = "فيلا من دورين على أرض 20 × 25"
        car = lambda i: {"id": "c%d" % i, "kind": "parking", "bays": 1, "name": "موقف", "rect": [2 + 3 * i, 0, 2.5, 5.5]}
        lines = []
        for cars in (0, 1, 2):
            plan = {"meta": {"type": "villa"}, "levels": [], "floors": {},
                    "site": {"w": 20, "d": 25, "streets": ["N"], "features": [car(i) for i in range(cars)]}}
            lines.append(self.reviewed(brief, 15, 2, plan)["envelope_faces"][1])
        self.assertEqual(lines, [5.5, 5.5, 3.0])

    def test_a_stair_room_drawn_at_the_told_size_passes(self):
        """The told 0.9 m flight was under the 0.914 m the review stops, and a public building of
        several storeys was told no length at all."""
        for brief in self.HOMES_SAID + (BRIEFS["office"], BRIEFS["hotel"], BRIEFS["mixed_use"], "مستودع من دورين", "مطعم من دورين"):
            text = R.text(brief)
            for told in re.findall(r"Stair room \(.*", text):
                flight, width, heights, landing = re.search(
                    r"two flights of ([\d.]+) m and a half landing\): clear width at least ([\d.]+) m and clear length at least "
                    r"(.*?) \(a ([\d.]+) m floor landing", told).groups()
                kind = R.kind_of(brief) or "residential"
                if kind == "residential" and "housing" in text and told != re.findall(r"Stair room \(.*", text)[-1]:
                    kind = "commercial"                     # the line a brief with no use named is told first
                for length, height in re.findall(r"([\d.]+) m for a ([\d.]+) m storey height", heights):
                    for less in (0, 0.06):
                        room = {"id": "stair", "name": "الدرج", "role": "stairs", "core_id": "s",
                                "rect": [0, 0, float(width) + 0.2, float(length) + 0.2 - less], "walls": list("NSEW"), "windows": [],
                                "doors": [{"id": "d", "edge": "N", "offset": 1.0, "width": 0.9, "height": 2.1}],
                                "stair": {"floor_landing_end": "N"}}
                        plan = {"meta": {"type": kind}, "floor_height": float(height), "wall_t": 0.2,
                                "levels": [{"id": "L%d" % i, "index": i, "template": "t%d" % i, "elevation": i * float(height)} for i in (0, 1)],
                                "floors": {"t%d" % i: {"rooms": [copy.deepcopy(room)]} for i in (0, 1)}}
                        with self.subTest(brief=brief, height=height, less=less), RA.dwelling_context(brief, []):
                            blocking, advisory = LS.stair_review(plan)
                            found = [f["code"] for f in blocking + advisory]
                            self.assertEqual(bool(found), bool(less), found)

    def test_a_building_of_one_storey_is_told_no_stair(self):
        for brief in ("فيلا دور واحد", "مكتب دور واحد", "فيلا دور واحد بدون قبو", "مستودع دور واحد", "مسجد دور واحد",
                      "مستودع دور واحد بدون ميزانين", "فيلا دور واحد بدون دور ثاني", "مدرسة دور واحد فيها مكتب القبول والتسجيل"):
            self.assertNotIn("Stair room", R.text(brief), brief)
        self.assertIn("Stair room", R.text("فيلا دور واحد وقبو"))

    def test_a_store_that_may_have_a_storey_above_is_told_its_stair(self):
        """The checker, 26 Dec 2026: the designer of «مستودع بدورين» was told no stair size, and the review
        stopped the 3 x 4.6 m stair room he drew. Told as every other building is, and with something over one storey."""
        for brief in ("مستودع بدورين", "مستودع مع مكاتب في الدور الأول", "مستودع 1000 م² وفوقه مكاتب في الدور الأول ودرج",
                      "مستودع", "مصنع من ثلاثة أدوار", "مستودع دور واحد مع ميزانين", "مستودع دور واحد وفوقه مكاتب",
                      "مكتب دور واحد مع ميزانين", "فيلا دور واحد ودرج للسطح"):
            self.assertIn("Stair room", R.text(brief), brief)

    def test_a_class_has_one_least_size(self):
        """«كل فصل 20 طالب»: the size line said 55.74 m2 beside a counted program of 38 m2."""
        school = pack("school")
        for brief, pupils in (("مدرسة 12 فصل، كل فصل 20 طالب", 20), ("مدرسة 12 فصل", school.CLASS_SIZE), ("مدرسة من دورين", school.CLASS_SIZE)):
            text = R.text(brief)
            area = self.told_sizes(text)["classroom"][0]
            with self.subTest(brief=brief):
                self.assertTrue(0 <= area - pupils * school.CLASSROOM_M2 < 1)
                self.assertIn("A class is %d pupils" % pupils, text)
                self.assertEqual([float(v) for v in re.findall(r"مساحة الفصل ([\d.]+) م²", text)], [area] * ("فصل" in brief))

    def test_a_home_is_told_the_least_sizes_of_its_rooms(self):
        """A villa's bedroom by the size its review notes: told 6.5 m2, one drawn so was then called small (26 Dec 2026)."""
        self.assertEqual(self.told_sizes(R.text(BRIEFS["villa"]))["bedroom"][0], RA.VILLA_BEDROOM_MIN_M2)
        text = R.text(BRIEFS["apartment"])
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
                self.assertIn("one stair for up to %d people, an assumption" % limits["single_exit"][0], text)
                sprinkled, dry = (float(v) for v in re.search(r"at most ([\d.]+) m, ([\d.]+) without", text).groups())
                self.assertTrue(0 <= limits["travel_m"][1] - sprinkled < 0.11 and 0 <= limits["travel_m"][0] - dry < 0.11)
                for load in (1, 49, 50, 99, 100, 700):
                    told = [float(w) for w, least in re.findall(r"([\d.]+) m(?: from (\d+) people)?",
                            text.split("Corridors are clear ", 1)[1].split("\n")[0]) if load >= int(least or 1)][-1]
                    # The corridor's own row of the pack's table holds beside its people (26 Dec 2026).
                    least = max(limits["corridor_m"](load), pack(name).ROOM_TABLE["corridor"]["min_width_m"])
                    self.assertTrue(0 <= told - least < 0.011, (load, told))

    def test_the_widths_the_review_notes_are_the_widths_told(self):
        """26 Dec 2026: a hotel's corridor and a school's stairs drawn as told came back with a note."""
        self.assertIn("The guests' corridor is %g m wide" % pack("hotel").GUEST_CORRIDOR_M, R.text(BRIEFS["hotel"]))
        self.assertIn("on a storey of %d people or more is usually %g m wide" % (pack("school").CORRIDOR_CROWD,
                                                                                pack("school").CORRIDOR_USUAL_M), R.text(BRIEFS["school"]))
        for name in PACKS:
            with self.subTest(pack=name):
                text = R.text({"mosque": "مسجد من دورين", "retail": "مركز تجاري من دورين"}.get(name, BRIEFS[name]))
                width = float(re.search(r"clear width at least ([\d.]+) m", text).group(1))
                many, each, plus, sample = (float(v) for v in re.search(
                    r"From (\d+) people a stair .*? wider: ([\d.]+) m a person plus ([\d.]+) m, ([\d.]+) m for 200", text).groups())
                self.assertLessEqual(C.stair_room_width(many - 1), width)
                self.assertGreater(C.stair_room_width(many), width)
                for people, stairs in ((200, 1), (400, 2), (900, 3)):
                    self.assertAlmostEqual(each * people / stairs + plus, C.stair_room_width(people, stairs), places=3)
                self.assertTrue(0 <= sample - C.stair_room_width(200) < 0.011)

    def test_a_school_s_stairs_drawn_as_told_are_not_noted(self):
        """The formula told is the one that notes: a storey of 400 people on two stairs."""
        def noted(width):
            rooms = [{"id": "h", "name": "قاعة", "role": "multipurpose_hall", "rect": [0, 0, 26, 10], "doors": [], "windows": []},
                     *({"id": s, "name": "درج", "role": "stairs", "rect": [x, 10, width, 9], "doors": [], "windows": []}
                       for s, x in (("a", 0), ("b", 20)))]
            building = {"meta": {"type": "school"}, "levels": [{"index": i, "template": t} for i, t in enumerate("gf")],
                        "floors": {t: {"rooms": rooms} for t in "gf"}}
            return "EGRESS_STAIR_NARROW" in [f["code"] for f in C.egress_findings(building, pack("school").LOADS, pack("school").EGRESS)]
        self.assertEqual((noted(2.4), noted(3.14)), (True, False))

    def test_a_public_building_is_told_the_basement_and_the_stair_that_is_no_exit(self):
        """26 Dec 2026: the review holds a small basement with one stair as an assumption; the designer said two."""
        for brief in ("مطعم 20 × 15 م من دورين مع قبو", "قاعة مناسبات من دورين"):
            text = R.text(brief)
            for said in ("The first basement may keep one stair for up to 49 people, an assumption",
                         "one that stops above it is no exit", "A door for cars or an opening under 0.5 m is no exit"):
                self.assertIn(said, text)

    def test_every_room_people_are_counted_in_is_told_with_its_count(self):
        for name in PACKS:
            said = R.text(BRIEFS[name]).split("Storey by storey, people are counted one per ", 1)[1].split(". One exit")[0]
            groups = {word: float(part.split(" m2 in ")[0]) for part in said.split("; ")
                      for word in part.split(" m2 in ")[1].split(", ")}
            self.assertEqual({k: round(v[0], 1 if v[0] >= 2 else 2) for k, v in pack(name).LOADS.items()}, groups)

    def test_a_store_is_told_the_rooms_counted_as_offices_and_production(self):
        text = R.text(BRIEFS["factory"])
        said = text.split("People are counted one per ", 1)[1].split("\n")[0]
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

    def test_every_number_told_for_a_store_is_the_checks_own(self):
        """In the order the block tells them: one read from another constant, or from memory, fails here."""
        store = R.text(BRIEFS["warehouse"])
        told = store.split("facing the truck court: ", 1)[1].split("\nRoom by room")[0]
        self.assertEqual([float(v) for v in re.findall(r"(?<![\w.])\d+(?:\.\d+)?", told)],
                         [WP.DOCK_DOOR_W, WP.DOCK_DOOR_H, WP.DOCK_PITCH, WP.DOCK_PITCH_MIN, WP.STAGING_DEPTH_MIN,
                          WP.TRUCK_COURT_MIN, WP.ARTICULATED_TRUCK_M, WP.COURT_MARGIN_M, WP.RIGID_TRUCK_M,
                          2 * WP.RIGID_TRUCK_M + WP.COURT_MARGIN_M, WP.CLEAR_HEIGHT_MIN, WP.PALLET_AISLE_MIN,
                          WP.COUNTERBALANCE_AISLE_MIN, WP.VNA_AISLE_MIN, WP.SPRINKLER_CLEARANCE, WP.ESFR_CLEARANCE,
                          WP.PRODUCTION_M2_PER_PERSON, WP.STORAGE_M2_PER_PERSON])

    def test_the_storey_count_of_a_building_without_a_pack_is_the_exit_rule_s(self):
        told = 0
        for kind, brief in BRIEFS.items():
            found = re.search(r"A storey counts one person per ([\d.]+) m2: over (\d+) people it needs two separate exits", R.text(brief))
            if found:
                told += 1
                self.assertEqual((float(found[1]), int(found[2])), (round(LS.PERSON_M2, 1), LS.SINGLE_EXIT_MAX), kind)
        self.assertTrue(told)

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

    def test_the_building_he_means_is_told_as_firmly_as_his_words_name_it(self):
        """Shops under flats and beside offices were ordered as «exactly "apartment"», a plastics factory and a
        hypermarket as «exactly "warehouse"», a fuel station as «exactly "mosque"», and a shop as nothing."""
        for brief, kind, said in MEANT:
            with self.subTest(brief=brief):
                text = R.text(brief)
                self.assertEqual(R.kind_of(brief), kind)
                self.assertEqual(re.findall(r'meta\.type is [^.]*', text),
                                 [] if kind is None else ['meta.type is exactly "%s"' % kind if said == ONE
                                                          else 'meta.type is "%s" %s' % (kind, OPEN)])

    def test_shops_under_flats_or_beside_offices_are_told_the_rules_of_shops(self):
        for brief, kind, _ in MEANT:
            if kind in ("retail", "commercial", "mixed_use"):
                self.assertIn("Shop front on the street at least 4 m", R.text(brief), brief)
        text = R.text("عمارة 4 أدوار، الأرضي معارض تجارية والباقي شقق سكنية")
        self.assertIn("The guest WC is within", text)            # and its flats, the rules of homes
        self.assertIn("any higher storey of flats needs two", text)
        self.assertIn("One exit of any other storey serves at most", text)
        flats, top = (int(v) for v in re.search(r"one stair serves up to (\d+) flats a storey, up to storey (\d+)", text).groups())
        exits = pack("retail").EGRESS["exits"]
        rooms = [{"role": "bedroom", "unit_id": str(i)} for i in range(flats + 1)]
        self.assertEqual([exits(rooms[:flats], 0, top), exits(rooms, 0, top), exits(rooms[:flats], 0, top + 1)], [1, 2, 2])

    def test_reading_facility_is_not_its_accessory_store(self):
        for brief in ("مكتبة عامة مع قاعة قراءة ومخزن", "مكتبة حي مع مكتب أمين المكتبة والمخزن",
                      "community library with a reading hall and storage"):
            self.assertEqual(P.read_type(brief)["type"], "library")
            self.assertEqual(R.kind_of(brief), "library")
            self.assertIn("public reading facility", R.text(brief))
            self.assertEqual(R.kind_of(brief, "office"), "office")
        for brief, kind in (("مدرسة فيها مكتبة ومخزن", "school"),
                            ("فيلا مع غرفة مكتبة خاصة", "villa"),
                            ("بيت فيه مكتبة وغرفة نوم", "residential"),
                            ("مستودع صناعي مع مكتب", "warehouse")):
            self.assertEqual(R.kind_of(brief), kind)
            self.assertEqual(P.read_type(brief)["type"], kind)

    def test_the_type_he_picked_is_told_whatever_his_words_name(self):
        """The page sends it as building_type, or adds its line to the words; 123 of 162 were told another type."""
        for picked, program in P.PROGRAMS.items():
            for brief in BRIEFS.values():
                line = brief + "\nنوع المبنى: " + program["name_ar"]
                head = 'meta.type is exactly "%s"' % P.checked_type(picked)
                for sent in (R.text(brief, picked), R.text(line)):
                    self.assertIn(head, sent, (picked, brief))
        for kind in ("factory", "school", "mixed_use"):
            block = R.text("مستودع 40 × 60 م", kind).split("\n")[1]
            self.assertIn('"%s"' % kind, block)
            for sent in (D._task("مستودع 40 × 60 م", chosen=kind), str(OD.request("مستودع 40 × 60 م", chosen=kind))):
                self.assertIn(block, sent.replace("\\n", "\n"))
        self.assertIn('exactly "warehouse"', R.text("مستودع 40 × 60 م", "no such type"))

    def test_the_way_out_of_a_room_is_told_by_the_count_that_stops_a_plan(self):
        """Shops were told one person per 5.6 m2 and stopped at one per 2.79 (acs_life_safety ROOM_EXITS): the
        rooms told are the rooms stopped, and the floor told is where they are."""
        def stopped(kind, role, area):
            room = {"id": "a", "name": "أ", "role": role, "rect": [0, 0, area / 8, 8],
                    "doors": [{"id": "d", "edge": "S", "offset": 1, "width": 1}]}
            building = {"meta": {"type": kind}, "levels": [{"index": 0, "template": "g"}], "floors": {"g": {"rooms": [room]}}}
            return "ROOM_EXITS" in [f["code"] for f in LS.check(building) if f["blocking"]]
        for kind, brief in BRIEFS.items():
            text = R.text(brief)
            with self.subTest(kind=kind):
                if R.family(kind) == "home":
                    self.assertNotIn("where people gather", text)
                    self.assertFalse(any(stopped(kind, role, 400) for role in R.roles(kind)))
                    continue
                said, count, people, floor = re.search(r"where people gather \(([^)]*)\) one person per ([\d.]+) m2 is "
                                                       r"counted; over (\d+) people \((\d+) m2\)", text).groups()
                self.assertEqual((float(count), int(people)), (LS.CROWD_PERSON_M2, LS.SINGLE_EXIT_MAX))
                self.assertEqual(set(said.split(", ")), {role for role in R.roles(kind) if stopped(kind, role, 400)})
                for role in said.split(", "):
                    self.assertFalse(stopped(kind, role, int(floor)), role)
                    self.assertTrue(stopped(kind, role, int(floor) + 1), role)

    def test_goods_and_a_factory_s_line_are_no_crowd(self):
        self.assertFalse(LS.gathers("shop_storage"))
        self.assertTrue(LS.gathers("shop") and LS.gathers("assembly") and LS.gathers("prayer_room", True))
        self.assertFalse(LS.gathers("assembly", True) or LS.gathers("production_hall", True))

    def test_both_design_services_are_sent_it_before_the_brief(self):
        for brief in BRIEFS.values():
            block = R.text(brief)
            for sent in (D._task(brief), str(OD.request(brief))):
                sent = sent.replace("\\n", "\n")
                self.assertIn(block.split("\n")[1], sent)
                self.assertLess(sent.index(block.split("\n")[1]), sent.index("<brief>"))
        # A hotel's storey needs its second stair from fewer people than the general sentence says:
        # the building's own number wins, in both services' instructions (audit of 25 Dec 2026).
        self.assertLess(pack("hotel").EGRESS["single_exit"][1], LS.SINGLE_EXIT_MAX)
        for rules in (D.system_prompt(True), D.system_prompt(), OD.request(BRIEFS["hotel"])["instructions"]):
            self.assertIn('more than %d people (or this building\'s own number in "What ACS measures") needs two exits'
                          % LS.SINGLE_EXIT_MAX, " ".join(rules.split()))
        # The smallest allowance a villa is asked with still holds it (test_openai_design).
        self.assertGreaterEqual(OD.request("أريد فيلا من دورين على أرض ٢٠ × ٢٥", max_cents=58)["max_output_tokens"], 8192)


if __name__ == "__main__":
    unittest.main(verbosity=2)
