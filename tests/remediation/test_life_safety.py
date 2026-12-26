"""acs_life_safety: the exit checks the designer's sandbox lacked (audit
2026-11-29, ENG-01/02). Synthetic buildings in the ACS schema, plus the pilot
villa fixture; no network."""
from __future__ import annotations

import copy
import re
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import acs_life_safety as L  # noqa: E402
import acs_type_review as TR  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402


def door(edge, offset=0.5, to="corridor", width=1.0, **kw):
    return dict({"edge": edge, "offset": offset, "width": width, "to": to}, **kw)


def building(kind, storeys, rooms, floor_height=3.2):
    return {"meta": {"type": kind}, "floor_height": floor_height, "site": {"w": 40, "d": 30},
            "levels": [{"id": "L%d" % i, "index": i, "template": "typ"} for i in range(storeys)]
                      + [{"id": "R", "index": storeys, "template": "roof", "kind": "roof"}],
            "floors": {"typ": {"rooms": rooms}, "roof": {"rooms": []}}}


STAIR = {"id": "stair_1", "role": "stairs", "rect": [10, 10, 2.8, 5.6], "doors": [door("E", 4.0)]}
FLATS = [{"id": "flat_%d" % i, "role": "living", "rect": [0 + 8 * i, 0, 8, 10], "doors": [door("S")]} for i in range(4)]


class Exits(unittest.TestCase):
    def test_a_fourth_residential_storey_needs_a_second_stair(self):
        """apt4 (pilot): four storeys of flats served by one stair."""
        found = L.check(building("residential", 4, FLATS + [STAIR]))
        self.assertEqual([(f["code"], f["level"]) for f in found], [("EXIT_COUNT", "L3")])
        self.assertIn("درجين منفصلين", found[0]["ar"])
        self.assertEqual(L.check(building("residential", 3, FLATS + [STAIR])), [], "three storeys may have one stair")

    def test_two_stairs_must_be_a_third_of_the_diagonal_apart(self):
        """owner5 (pilot): both stairs in one core, 10.8 m apart on a 38.8 m diagonal."""
        near = dict(STAIR, id="stair_2", rect=[10, 17, 2.8, 5.6], doors=[door("E", 1.0)])
        far = dict(STAIR, id="stair_2", rect=[28, 17, 2.8, 5.6], doors=[door("W", 1.0)])
        wide = FLATS + [{"id": "wing", "role": "living", "rect": [0, 20, 34, 10], "doors": [door("N")]}]
        found = L.check(building("residential", 5, wide + [STAIR, near]))
        self.assertEqual({f["code"] for f in found}, {"EXIT_SEPARATION"})
        self.assertIn("ثلث قطر الدور", found[0]["ar"])
        self.assertEqual(L.check(building("residential", 5, wide + [STAIR, far])), [])

    def test_a_doors_offset_is_its_centre_as_every_other_reader_takes_it(self):
        """Round 5 (2026-12-07): _door_points added half the door's width to its
        offset, so the stairs' doors were measured half a door from where the
        compiler, the sheets and acs_validate put them."""
        room = {"rect": [2, 3, 4, 5], "doors": [door("N", 1.5), door("S", 1.0), door("W", 2.0), door("E", 0.5)]}
        self.assertEqual(L._door_points(room), [(3.5, 3), (3.0, 8), (2, 5.0), (6, 3.5)])
        one = dict(STAIR, doors=[door("N", 1.4)])                          # its door's centre at (11.4, 10)
        two = dict(STAIR, id="stair_2", rect=[10, 17, 2.8, 5.6], doors=[door("W", 1.0)])   # at (10, 18)
        wide = FLATS + [{"id": "wing", "role": "living", "rect": [0, 20, 34, 10], "doors": [door("N")]}]
        found = L.check(building("residential", 5, wide + [one, two]))
        self.assertEqual({f["code"] for f in found}, {"EXIT_SEPARATION"})
        self.assertIn("8.1 م بين بابيهما", found[0]["ar"], "hypot(1.4, 8.0), not hypot(1.9, 8.5)")

    def test_a_stair_room_must_hold_its_stair(self):
        small = dict(STAIR, rect=[10, 10, 2.6, 1.6])   # the probe that acs_validate let through
        found = L.check(building("residential", 2, FLATS + [small]))
        self.assertEqual([f["code"] for f in found], ["STAIR_FIT", "STAIR_FIT"])

    def test_the_building_type_is_read_word_by_word(self):
        """Review 2026-12-01 #4: «warehouse» contains «house», so a warehouse was checked
        against the dwelling stair limits (0.196 / 0.254 / 0.914) instead of 0.178 / 0.279 / 1.118."""
        for kind, dwelling in (("warehouse", False), ("Warehouse", False), ("clinic", False), ("polyclinic", False),
                               ("apartment", True), ("apartment_building", True), ("villa", True),
                               ("residential", True), ("guest_house", True), ("townhouse", True),
                               ("فيلا", True), ("مستودع", False), ("", False)):
            with self.subTest(kind=kind):
                self.assertEqual(L._residential({"meta": {"type": kind}}), dwelling)
        # A 2.4 m wide stair room (2.2 m clear) holds two 0.914 m dwelling flights, not two 1.118 m ones.
        stair = dict(STAIR, rect=[10, 10, 2.4, 5.6])
        self.assertEqual(L.check(building("villa", 2, FLATS + [stair])), [])
        self.assertEqual([f["code"] for f in L.check(building("warehouse", 2, FLATS + [stair]))
                          if f["code"] == "STAIR_FIT"], ["STAIR_FIT"] * 2)

    def test_stair_rooms_are_measured_clear_of_their_walls_and_a_fitted_flight_is_told(self):
        """Review 2026-12-01 #6: the stair room was measured on its wall centrelines (less a
        0.1 m well), so a room one wall too narrow passed; a stated flight drawn narrower to fit
        its room was silent."""
        # 2.1 m between centrelines is 1.9 m clear: two 0.914 m flights and a 0.1 m well need 1.928 m.
        narrow = dict(STAIR, rect=[10, 10, 2.1, 5.6])
        self.assertEqual([f["code"] for f in L.check(building("villa", 2, FLATS + [narrow]))], ["STAIR_FIT"] * 2)
        b = building("villa", 2, FLATS + [narrow]); b["wall_t"] = 0.1
        self.assertEqual(L.check(b), [], "with 0.1 m walls it is 2.0 m clear")
        stated = dict(STAIR, rect=[10, 10, 2.4, 5.6], stair={"flight_w": 1.15})   # 971d30a9: 2.30 m in 2.20 m
        found = L.check(building("villa", 2, FLATS + [stated]))
        self.assertEqual([(f["code"], f["blocking"]) for f in found], [("STAIR_FLIGHT_FITTED", False)] * 2)
        self.assertIn("بعرض 1.10 م", found[0]["ar"])
        notes = L.stair_advisories(building("villa", 2, FLATS + [stated]))
        self.assertEqual([(n["code"], n["severity"], n["room_ref"]) for n in notes],
                         [("STAIR_FLIGHT_FITTED", "advisory", ["typ", "stair_1"])], "once for its core")
        self.assertEqual(TR.ways_out(building("villa", 2, FLATS + [stated]))[0], [], "never one of the import's safety warnings")

    def test_a_crowded_room_needs_two_exits_not_a_door_to_its_store(self):
        """office (pilot): a 148 m2 showroom with one glass door out and two doors
        into its store and WC."""
        showroom = {"id": "showroom_1", "role": "showroom", "rect": [0, 0, 8.4, 17.6],
                    "doors": [door("N", to="outside", kind="glass"), door("S", 3.2, to="", pair="store_1/st1_d"),
                              door("S", 7.4, to="", pair="wc_1/wc1_d")]}
        store = {"id": "store_1", "role": "storage", "rect": [0, 17.6, 4, 3], "doors": []}
        wc = {"id": "wc_1", "role": "toilet", "rect": [4, 17.6, 4, 3], "doors": []}
        stairs = [dict(STAIR, rect=[20, 0, 2.8, 5.6]), dict(STAIR, id="stair_2", rect=[20, 20, 2.8, 5.6])]
        found = L.check(building("office", 1, [showroom, store, wc] + stairs))
        self.assertEqual([(f["code"], f["room"]) for f in found], [("ROOM_EXITS", "showroom_1")])
        showroom["doors"][1] = door("S", 3.2, to="corridor")
        self.assertEqual(L.check(building("office", 1, [showroom, store, wc] + stairs)), [])

    def test_a_workshop_is_not_a_shop(self):
        """«workshop» holds the word «shop»: a 200 m2 workshop with one door was counted as a sales
        floor full of people and stopped the plan (audit of 25 Dec 2026)."""
        room = {"id": "work_1", "role": "workshop", "rect": [0, 0, 20, 10], "doors": [door("N", to="outside")]}
        for role, codes in (("workshop", []), ("auto_workshop", []), ("shop", ["ROOM_EXITS"]), ("coffee_shop", ["ROOM_EXITS"])):
            with self.subTest(role=role):
                found = L.check(building("industrial", 1, [dict(room, role=role)]))
                self.assertEqual([f["code"] for f in found if f["code"] == "ROOM_EXITS"], codes)

    def test_parking_is_one_and_a_half_stalls_per_flat(self):
        self.assertEqual((L.apartment_parking(12), L.apartment_parking(20), L.apartment_parking(1)), (18, 30, 2))

    def test_the_pilot_villa_passes(self):
        villa = json.loads((ROOT / "tests" / "remediation" / "fixtures" / "designer" / "villa_pilot.building").read_bytes())
        self.assertEqual(L.check(villa), [])
        self.assertEqual(L.check(None), [])


class OnImport(unittest.TestCase):
    """The server checks the imported design itself and puts each defect at the
    head of its assumptions, which the owner reads in the review and report."""

    def test_defects_head_the_assumptions_and_a_clean_design_is_unchanged(self):
        b = building("residential", 4, FLATS + [STAIR])
        b["meta"]["assumptions"] = ["الأرض ٣٠×٢٥ م"]
        DW._life_safety_notes(b)
        self.assertTrue(b["meta"]["assumptions"][0].startswith("تنبيه سلامة: "))
        self.assertEqual(b["meta"]["assumptions"][-1], "الأرض ٣٠×٢٥ م")
        clean = building("residential", 3, FLATS + [STAIR])
        clean["meta"]["assumptions"] = ["x"]
        before = copy.deepcopy(clean)
        DW._life_safety_notes(clean)
        self.assertEqual(clean, before)

    def test_the_warning_counts_the_people_the_review_counts(self):
        """Audit of 25 Dec 2026: the head of the assumptions warned of a crowd (one person per 9.3 m2)
        on a storey of goods and in a factory's hall, in designs whose review counted fewer and
        approved them; a real shortage is still told, once, in the review's own words."""
        import typology_fixtures as F
        core = dict(STAIR, rect=[10, 10, 2.8, 6.6], stair={"floor_landing_end": "S"}, doors=[door("S", 1.4)])
        ground = [{"id": "hall", "role": "assembly", "name": "قاعة التجميع", "rect": [13, 0, 20, 30],
                   "doors": [door("E", 5, "outside")]}, core]

        def two(kind, upper):
            return {"meta": {"type": kind, "assumptions": ["x"]}, "floor_height": 4.0, "site": {"w": 40, "d": 40},
                    "levels": [{"id": "L%d" % i, "index": i, "template": t} for i, t in enumerate(("g", "u"))],
                    "floors": {"g": {"rooms": ground}, "u": {"rooms": [dict(upper, doors=[door("W", 11.5, "stair_1")]), core]}}}
        goods = {"id": "store_2", "role": "storage", "name": "مخزن علوي", "rect": [13, 0, 20, 30]}
        for kind in ("factory", "warehouse", "logistics"):
            plan = two(kind, goods)
            with self.subTest(kind=kind):
                self.assertEqual([f["code"] for f in L.check(plan) if f["blocking"]], [], "the check the designer runs agrees")
                DW._life_safety_notes(plan, "مبنى من دورين")
                self.assertEqual(plan["meta"]["assumptions"], ["x"])
                self.assertNotIn("EXIT_COUNT", str(TR.review(plan)))
        # Offices over a factory: 600 m2 and one stair. The review said nothing of them, and tells it now.
        told = [f for f in TR.review(two("factory", dict(goods, role="office")))["advisory"] if f["code"] == "EXIT_COUNT"]
        self.assertEqual(len(told), 1)
        for words in ("الدور الأول", "65 شخصًا", "درجين منفصلين", "بدرج واحد فقط"):
            self.assertIn(words, told[0]["message"])
        # Named by its own floor where the plan counts from its basement («الدور الأرضي» was told of the
        # first floor's people), and counted as a store where only the brief says it is one.
        low = two("warehouse", dict(goods, role="office"))
        for level, name in zip(low["levels"], ("الدور الأرضي", "الدور الأول")):
            level.update(index=level["index"] + 1, name=name)
        low["levels"].insert(0, {"id": "B1", "index": 0, "name": "القبو", "template": "b"})
        low["floors"]["b"] = {"rooms": [dict(goods, id="low", doors=[])]}
        told = [f["message"] for f in TR.review(low)["advisory"] if f["code"] == "EXIT_COUNT"]
        self.assertEqual([m.split(" بدرج")[0] for m in told], ["الدور الأول"])
        for role, notes in (("storage", []), ("office", ["الدور الأول: 65 شخصًا"])):
            plan = two("warehouse", dict(goods, role=role))
            del plan["meta"]["type"]
            found = [f["message"] for f in TR.review(plan, "مستودع بدورين")["advisory"] if f["code"] == "EXIT_COUNT"]
            self.assertEqual([m.split(" بدرج")[0] + ": " + re.search(r"\d+ شخصًا", m).group() for m in found], notes, role)
        # A stair room 3 cm short is widened for free on the way in: a warning written before that
        # stood beside the wider room. The review holds the ones no free step can widen.
        from test_design_correction import LIVABLE
        narrow = copy.deepcopy(LIVABLE)
        said = list(narrow["meta"].get("assumptions") or [])
        for floor in narrow["floors"].values():
            for r in floor["rooms"]:
                r["rect"][2] = 2.1 if r["role"] == "stairs" else r["rect"][2]
        self.assertEqual([f["code"] for f in TR.ways_out(narrow)[0]], ["STAIR_ROOM_SHORT"])
        DW._life_safety_notes(narrow)
        self.assertEqual(narrow["meta"].get("assumptions") or [], said)
        # A hotel's storeys of guest rooms keep their warning, in the review's words.
        hotel = F.hotel()
        for floor in hotel["floors"].values():
            floor["rooms"] = [r for r in floor["rooms"] if r["role"] != "stairs"] + [r for r in floor["rooms"] if r["role"] == "stairs"][:1]
        blocking = [f["message"] for f in TR.review(hotel)["blocking"]]
        self.assertTrue(blocking)
        DW._life_safety_notes(hotel)
        self.assertEqual(hotel["meta"]["assumptions"][:len(blocking)], ["تنبيه سلامة: " + m for m in blocking])

    def test_the_designer_gets_the_checks_and_the_rubric_requires_them(self):
        import acs_agent_designer as D
        self.assertIn("acs_life_safety.py", D.CHECK_FILES)
        self.assertIn("acs_plot_rules.py", D.CHECK_FILES)
        self.assertIn("acs_life_safety.check(building) returns no blocking finding", D.RUBRIC)
        self.assertIn("1.5 stalls per flat (MOMAH 2024", D.SYSTEM)
        self.assertIn("never label an assumed value as municipal practice", D.SYSTEM)


    def test_every_check_the_designer_gets_is_in_the_image(self):
        """The image copies its modules one by one: a check missing from it would
        break every designer start when the checks are uploaded."""
        import re
        import acs_agent_designer as D
        docker = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        copied = set(re.findall(r"[\w./-]+\.py", " ".join(l for l in docker.splitlines() if l.startswith("COPY"))))
        self.assertEqual([f for f in D.CHECK_FILES if f not in copied], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
