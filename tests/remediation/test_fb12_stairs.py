"""Readiness FB-12 (stairs): D1-20, D1-22, D1-28, D1-30 and the landing part of D1-62.

- The main stair's width and landings are measured against clause 12-1-5 (2) of the
  residential requirements (0.9 m for one dwelling, 1.2 m for a stair several
  dwellings share, every landing at least the stair width). The values await the
  engineer's comparison with the Saudi text (D1-21), so the rule's row in
  acs_life_safety.RULES marks them unverified and the finding is a planning note that
  says so; verified, it blocks.
- The 0.85 m floor landing that blocks stays ACS's own drawing floor, below both values.
- A stair whose floor landing ACS draws at opposite ends on two storeys it joins
  cannot be walked and blocks; on the owner's drawing and on an approved version it is
  told. The free stair-door repair slides the odd storey's door to the other end.
- A stair room a few centimetres short is widened by moving the one wall between it
  and the room beside it on every storey of its core (acs_self_heal step stair_room),
  recorded in meta.repairs.
- Headroom, handrails, guards and lighting are listed plainly as not checked.

Synthetic Arabic lines only. Offline; no provider call.

Run: ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_fb12_stairs.py
"""
from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import acs_drafting_standards as STD  # noqa: E402
import acs_life_safety as L  # noqa: E402
import acs_plan_drafting as D  # noqa: E402
import acs_residential_generation as G  # noqa: E402
import acs_self_heal as SH  # noqa: E402
import acs_type_scopes as TS  # noqa: E402
from acs_plan_bridge import existing_geometry_verifier  # noqa: E402
from acs_plan_review import PlanWorkspace  # noqa: E402
from acs_residential_access import approved_context, dwelling_context  # noqa: E402

NAMES = ("الدور الأرضي", "الدور الأول", "الدور الثاني")


def door(edge, offset, width=0.9, did="d"):
    return {"id": did, "edge": edge, "offset": offset, "width": width, "height": 2.1}


def block(kind="residential apartments", span=2.1, upper_door=None, storeys=2, stair=None, unit=None):
    """A hall west of a stair room 4.0 m long (west to east) and ``span`` deep, a sitting
    room north of it and a kitchen south, on ``storeys`` storeys of two layouts. The
    stair door is on the hall's side, on the floor landing's end wall."""
    rooms = [
        {"id": "hall", "name": "البهو", "role": "lobby", "rect": [0.0, 0.0, 4.0, 8.0],
         "doors": [door("W", 4.0, 1.2, "front"), door("E", 4.05, 0.9, "h_st"), door("E", 1.5, 0.9, "h_n"),
                   door("E", 3.0 + span + 1.45, 0.9, "h_s")], "windows": []},
        {"id": "stair", "name": "الدرج", "role": "stairs", "rect": [4.0, 3.0, 4.0, span], "core_id": "core",
         "doors": [door("W", 1.05, 0.9, "st")], "windows": []},
        {"id": "north", "name": "غرفة الجلوس", "role": "living", "rect": [4.0, 0.0, 4.0, 3.0],
         "doors": [door("W", 1.5, 0.9, "n")], "windows": [{"id": "wn", "edge": "N", "offset": 2.0, "width": 1.2}]},
        {"id": "south", "name": "المطبخ", "role": "kitchen", "rect": [4.0, 3.0 + span, 4.0, 8.0 - 3.0 - span],
         "doors": [door("W", 1.45, 0.9, "s")], "windows": [{"id": "ws", "edge": "S", "offset": 2.0, "width": 1.2}]},
    ]
    if stair is not None:
        rooms[1]["stair"] = stair
    if unit is not None:
        for room in rooms:
            room["unit_id"] = unit
    upper = copy.deepcopy(rooms)
    upper[0]["doors"] = [d for d in upper[0]["doors"] if d["id"] != "front"]
    if upper_door is not None:
        upper[1]["doors"] = [upper_door]
    return {"meta": {"type": kind}, "wall_t": 0.2, "wall_h": 3.0, "floor_height": 3.2, "site": {"w": 20, "d": 20},
            "levels": [{"id": "L%d" % i, "index": i, "name": NAMES[i], "template": "level_0" if i == 0 else "level_1"}
                       for i in range(storeys)],
            "floors": {"level_0": {"rooms": rooms}, "level_1": {"rooms": upper}}}


def turned(ground_offset=4.15, upper_offset=0.85, kind="villa"):
    """A stair room 3.0 m wide (west to east) and 5.0 m long (north to south), its door on
    the long west side into the hall, with the hall's matching door: near the south end
    on the ground floor and near the north end on the first, as the readiness case."""
    def storey(offset, front):
        hall_doors = [door("E", 3.0 + offset, 0.9, "h_st"), door("E", 1.5, 0.9, "h_n"), door("E", 9.0, 0.9, "h_s")]
        if front:
            hall_doors.append(door("W", 5.0, 1.2, "front"))
        return [
            {"id": "hall", "name": "الصالة", "role": "living", "rect": [0.0, 0.0, 4.0, 11.0], "doors": hall_doors,
             "windows": [{"id": "hw", "edge": "W", "offset": 2.0, "width": 1.2}]},
            {"id": "stair", "name": "الدرج", "role": "stairs", "rect": [4.0, 3.0, 3.0, 5.0], "core_id": "core",
             "doors": [door("W", offset, 0.9, "st")], "windows": []},
            {"id": "north", "name": "غرفة الجلوس", "role": "living", "rect": [4.0, 0.0, 3.0, 3.0],
             "doors": [door("W", 1.5, 0.9, "n")], "windows": [{"id": "wn", "edge": "N", "offset": 1.5, "width": 1.2}]},
            {"id": "south", "name": "المطبخ", "role": "kitchen", "rect": [4.0, 8.0, 3.0, 3.0],
             "doors": [door("W", 1.0, 0.9, "s")], "windows": [{"id": "ws", "edge": "S", "offset": 1.5, "width": 1.2}]},
        ]
    return {"meta": {"type": kind}, "wall_t": 0.2, "wall_h": 3.0, "floor_height": 3.2, "site": {"w": 20, "d": 20},
            "levels": [{"id": "L0", "index": 0, "name": NAMES[0], "template": "ground"},
                       {"id": "L1", "index": 1, "name": NAMES[1], "template": "upper"}],
            "floors": {"ground": {"rooms": storey(ground_offset, True)}, "upper": {"rooms": storey(upper_offset, False)}}}


def codes(found):
    return [i["code"] for i in found]


def review(model, brief):
    ws = PlanWorkspace(existing_geometry_verifier)
    rev = ws.propose(model, brief=brief, requirements=[], expected_head=None, note="t")
    return ws.review(rev.id)


class TheRuleSource(unittest.TestCase):
    def test_the_clause_values_are_unverified_with_their_intended_source(self):
        rows = STD.MAIN_STAIR_WIDTH_MIN_M
        self.assertEqual((rows["villa"]["value"], rows["shared"]["value"]), (0.9, 1.2))
        for row in rows.values():
            self.assertEqual((row["source"], row["clause"]), ("MOMAH2024", "12-1-5 (2)"))
        self.assertIn("MOMAH2024", STD.SOURCES)
        # The verdict is the rule's row in acs_life_safety.RULES (FB-10's table): cited,
        # unverified and held (ACS's extraction, not the official file), so advisory.
        rule = L.RULES["STAIR_MAIN_WIDTH"]
        self.assertIs(rule["verified"], False, "awaits the engineer's comparison (D1-21)")
        self.assertIn("12-1-5 (2)", rule["source"])
        self.assertTrue(rule["held"])
        self.assertFalse(L.blocks("STAIR_MAIN_WIDTH"))
        self.assertEqual(L.note_ar("STAIR_MAIN_WIDTH"), L.PLANNING_AR)
        self.assertTrue(L.blocks("STAIR_FLIGHT_DISCONTINUOUS"), "a stair that cannot be walked blocks")
        self.assertEqual(L.note_ar("STAIR_FLIGHT_DISCONTINUOUS"), "", "a drawing fact: no value to confirm")

    def test_the_floor_landing_that_blocks_is_below_both_values(self):
        # ACS's own drawing floor never refuses a landing the clause accepts.
        self.assertEqual(L.FLOOR_LANDING_MIN_M, 0.85)
        self.assertLess(L.FLOOR_LANDING_MIN_M, min(r["value"] for r in STD.MAIN_STAIR_WIDTH_MIN_M.values()))


class TheMainStairWidth(unittest.TestCase):
    def width_notes(self, model, **kw):
        blocking, notes = L.stair_review(model, **kw)
        return [i for i in blocking if i["code"] == "STAIR_MAIN_WIDTH"], \
            [i for i in notes if i["code"] == "STAIR_MAIN_WIDTH"]

    def test_a_shared_stair_under_the_planning_value_is_a_plain_note(self):
        # 2.4 m clear: the drafting draws two 0.914 m flights (the code width) and a 0.85 m floor landing.
        blocking, notes = self.width_notes(block(span=2.6))
        self.assertEqual(blocking, [])
        [note] = notes
        self.assertEqual((note["severity"], note["served"]), ("advisory", "shared"))
        for words in ("درج يخدم أكثر من مسكن", "عرض القلبة 0.91 م", "بسطة الدور عند أول الدرج 0.85 م", "1.20 م",
                      "ولا تقل كل بسطة عن عرض القلبة", L.PLANNING_AR):
            self.assertIn(words, note["message"])
        self.assertNotIn("يشترط", note["message"])
        self.assertNotRegex(note["message"], r"[A-Z_]{4,}", "no internal code on screen")

    def test_a_villa_landing_shorter_than_its_flight_is_told(self):
        _, [note] = self.width_notes(block(kind="villa", span=2.6))
        self.assertEqual(note["served"], "villa")
        self.assertIn("درج يخدم مسكنًا واحدًا", note["message"])
        self.assertIn("بسطة الدور عند أول الدرج 0.85 م", note["message"])
        self.assertIn("0.90 م", note["message"])
        self.assertNotIn("مسكنًا واحدًا): عرض القلبة", note["message"], "a 0.92 m flight is above the villa value")

    def test_who_the_stair_serves(self):
        self.assertEqual(L.stair_served(block(kind="villa"), {}), "villa")
        self.assertEqual(L.stair_served(block(kind="apartment"), {}), "shared")
        self.assertEqual(L.stair_served(block(kind="office"), {}), None)
        inside = block(kind="residential", unit="flat_1")
        self.assertEqual(L.stair_served(inside, inside["floors"]["level_0"]["rooms"][1]), "villa")
        two = block(kind="residential")
        two["floors"]["level_0"]["rooms"][2]["unit_id"] = "flat_1"
        two["floors"]["level_0"]["rooms"][3]["unit_id"] = "flat_2"
        self.assertEqual(L.stair_served(two, two["floors"]["level_0"]["rooms"][1]), "shared")
        plain = block(kind="residential")
        with dwelling_context("فيلا من دورين للعائلة", []):
            self.assertEqual(L.stair_served(plain, {}), "villa")
        with dwelling_context("عمارة سكنية من دورين فيها شقتان في كل دور", []):
            self.assertEqual(L.stair_served(plain, {}), "shared")
        # The building's own type names the villa; the customer need not write the word (26 December 2026).
        for brief in ("سكن خاص دورين لعائلة واحدة", "أرض 20 في 25، دورين، مجلس وصالة ومطبخ وأربع غرف نوم"):
            with dwelling_context(brief, []):
                self.assertEqual(L.stair_served(block(kind="villa"), {}), "villa")
                self.assertEqual(L.stair_served(block(kind="apartment"), {}), "shared")

    def test_a_building_of_another_use_is_not_told(self):
        self.assertEqual(self.width_notes(block(kind="office")), ([], []))

    def test_verified_it_blocks_and_an_approved_version_is_told(self):
        verified = dict(L.RULES["STAIR_MAIN_WIDTH"], verified=True)
        model = block(span=2.6)
        with mock.patch.dict(L.RULES, {"STAIR_MAIN_WIDTH": verified}):
            [found], [] = self.width_notes(model)
            self.assertEqual(found["severity"], "error")
            self.assertNotIn(L.PLANNING_AR, found["message"])
            self.assertIn("الحد الأدنى", found["message"])
            with approved_context(True):
                self.assertEqual(len(self.width_notes(model)[1]), 1)
            self.assertEqual(len(self.width_notes(model, transcription=True)[1]), 1)

    def test_the_review_shows_it_and_it_does_not_hold_approval(self):
        result = review(block(span=2.6), "عمارة سكنية من دورين")
        self.assertIn("STAIR_MAIN_WIDTH", codes(result["advisories"]))
        self.assertNotIn("STAIR_MAIN_WIDTH", codes(result["issues"]))


class OneStairThroughTheStoreys(unittest.TestCase):
    def test_floor_landings_at_opposite_ends_block(self):
        model = turned()
        ends = [(lv["index"], item["frame"]["end"]) for lv, _, item, _ in D.drawn_room_stairs(model)]
        self.assertEqual(ends, [(0, "S"), (1, "N")])
        blocking, _ = L.stair_review(model)
        [found] = [i for i in blocking if i["code"] == "STAIR_FLIGHT_DISCONTINUOUS"]
        self.assertEqual((found["severity"], found["room_ref"], found["storeys"]), ("error", ["upper", "stair"], [0, 1]))
        for words in ("الدرج لا يتصل بين الدور الأرضي والدور الأول", "عند طرفها الجنوبي في الدور الأرضي",
                      "عند طرفها الشمالي في الدور الأول", "اجعل باب غرفة الدرج في الدورين عند الطرف نفسه"):
            self.assertIn(words, found["message"])
        self.assertFalse(review(model, "فيلا من دورين للعائلة")["can_approve"])

    def test_the_same_end_on_every_storey_passes(self):
        self.assertNotIn("STAIR_FLIGHT_DISCONTINUOUS", codes(L.stair_review(turned(4.15, 4.15))[0]))
        self.assertNotIn("STAIR_FLIGHT_DISCONTINUOUS", codes(L.stair_review(block(storeys=2))[0]))

    def test_on_the_owners_drawing_and_an_approved_version_it_is_told(self):
        model = turned()
        model["meta"]["acs_plan_source"] = {"mode": "preserve"}
        blocking, notes = L.stair_review(model, transcription=True)
        self.assertNotIn("STAIR_FLIGHT_DISCONTINUOUS", codes(blocking))
        [note] = [i for i in notes if i["code"] == "STAIR_FLIGHT_DISCONTINUOUS"]
        self.assertTrue(note["message"].startswith("تنبيه درج: "))
        with approved_context(True):
            blocking, notes = L.stair_review(turned())
        self.assertNotIn("STAIR_FLIGHT_DISCONTINUOUS", codes(blocking))
        self.assertIn("STAIR_FLIGHT_DISCONTINUOUS", codes(notes))

    def test_the_free_door_repair_slides_the_odd_storeys_door(self):
        model = turned()
        before = copy.deepcopy(model)
        healed, notes = G.land_stair_doors(model, [], "فيلا من دورين للعائلة")
        self.assertEqual(model, before, "the model given is never changed")
        self.assertEqual(codes(L.stair_review(healed)[0]), [])
        [note] = notes
        self.assertIn("فتتصل القلبات", note)
        self.assertIn("لم يتغير مقاس أي غرفة", note)
        ground = [r["doors"] for r in healed["floors"]["ground"]["rooms"] if r["id"] == "stair"]
        self.assertEqual(ground, [r["doors"] for r in model["floors"]["ground"]["rooms"] if r["id"] == "stair"])
        _, _, rows, _ = SH.heal(model, [], "فيلا من دورين للعائلة")
        self.assertTrue(any(r["step"] == "stair_door" and r["status"] == "applied" for r in rows))


class LocalWidening(unittest.TestCase):
    BRIEF = "عمارة سكنية من دورين"

    def test_the_three_centimetre_case_is_found(self):
        [short] = [i for i in L.stair_review(block())[0] if i["code"] == "STAIR_ROOM_SHORT"]
        self.assertEqual((short["clear_m"], short["need_m"]), ([3.8, 1.9], [3.796, 1.928]))

    def test_the_wall_beside_it_moves_on_every_storey(self):
        model = block()
        before = copy.deepcopy(model)
        healed, notes = G.widen_stair_rooms(model, [], self.BRIEF, disclose=False)
        self.assertEqual(model, before, "the model given is never changed")
        self.assertNotIn("STAIR_ROOM_SHORT", codes(L.stair_review(healed)[0]))
        for template in ("level_0", "level_1"):
            rooms = {r["id"]: r for r in healed["floors"][template]["rooms"]}
            self.assertEqual(rooms["stair"]["rect"], [4.0, 2.97, 4.0, 2.13])
            self.assertEqual(rooms["north"]["rect"], [4.0, 0.0, 4.0, 2.97])
            self.assertEqual(rooms["stair"]["doors"][0]["offset"], 1.08, "the door stays where it was")
            self.assertEqual(rooms["hall"], {r["id"]: r for r in model["floors"][template]["rooms"]}["hall"])
        [note] = notes
        for words in ("وُسّعت «الدرج» في الدور الأرضي والدور الأول 0.03 م", "بنقل جدارها الشمالي",
                      "على حساب «غرفة الجلوس»"):
            self.assertIn(words, note)

    def furnished(self, *pieces):
        """The block with a sofa against the wall that moves, on both storeys: the room across is
        the sitting room, x 4 to 8 and z 0 to 3; the stair stands south of it."""
        model = block()
        for floor in model["floors"].values():
            rooms = {r["id"]: r for r in floor["rooms"]}
            rooms["north"]["furniture"] = [dict(p) for p in pieces]
            rooms["north"]["points"] = [{"id": "sock", "type": "socket", "x": 1.0, "z": 2.95}]
            rooms["stair"]["points"] = [{"id": "lamp", "type": "light", "x": 2.0, "z": 1.05}]
        return model

    def test_what_stands_in_the_rooms_stays_out_of_the_wall_that_moved(self):
        """The stair room took 3 cm of the sitting room: the sofa was left inside the wall, and the
        stair's own light moved with its corner."""
        model = self.furnished({"kind": "sofa", "x": 2.0, "z": 2.45, "w": 2.0, "d": 0.9},
                               {"kind": "table", "x": 2.0, "z": 1.2, "w": 1.0, "d": 0.6})
        healed, notes = G.widen_stair_rooms(model, [], self.BRIEF, disclose=False)
        self.assertEqual(len(notes), 1)
        for floor in healed["floors"].values():
            rooms = {r["id"]: r for r in floor["rooms"]}
            sofa, table = rooms["north"]["furniture"]
            self.assertAlmostEqual(rooms["north"]["rect"][3] - sofa["z"] - 0.45, 0.10, places=6, msg="against the wall's face")
            self.assertEqual((table["x"], table["z"]), (2.0, 1.2), "what the wall does not reach stays")
            self.assertAlmostEqual(rooms["north"]["rect"][3] - rooms["north"]["points"][0]["z"], 0.05, places=6)
            stair = rooms["stair"]
            self.assertAlmostEqual(stair["rect"][1] + stair["points"][0]["z"], 4.05, places=6, msg="its place on the plan")

    def test_a_wall_stays_where_a_piece_has_no_room_to_go(self):
        """The sofa against that wall has the table at its front: the wall across moves instead,
        or none does."""
        tight = self.furnished({"kind": "sofa", "x": 2.0, "z": 2.45, "w": 2.0, "d": 0.9},
                               {"kind": "table", "x": 2.0, "z": 1.7, "w": 1.0, "d": 0.6})
        healed, notes = G.widen_stair_rooms(tight, [], self.BRIEF, disclose=False)
        self.assertEqual(len(notes), 1)
        self.assertIn("بنقل جدارها الجنوبي", notes[0])
        for template, floor in healed["floors"].items():
            old = {r["id"]: r for r in tight["floors"][template]["rooms"]}
            now = {r["id"]: r for r in floor["rooms"]}
            self.assertEqual(now["north"], old["north"])
        for floor in tight["floors"].values():
            south = next(r for r in floor["rooms"] if r["id"] == "south")
            south["objects"] = [{"kind": "counter", "x": 2.0, "z": 0.4, "w": 3.0, "d": 0.6},
                                {"kind": "island", "x": 2.0, "z": 1.0, "w": 1.6, "d": 0.6}]
        self.assertEqual(G.widen_stair_rooms(tight, [], self.BRIEF)[1], [], "no wall has room to move")

    def test_the_free_repairs_record_it(self):
        healed, notes, rows, _ = SH.heal(block(), [], self.BRIEF)
        widened = [r for r in rows if r["step"] == "stair_room"]
        self.assertTrue(widened)
        self.assertEqual({r["status"] for r in widened}, {"applied"})
        self.assertEqual(widened[0]["rule"], SH.RULES["stair_room"])
        self.assertEqual(widened[0]["finding"], "STAIR_ROOM_SHORT")
        self.assertIn("1.93 م", widened[0]["text"])
        stamped = SH.stamp(copy.deepcopy(healed), rows)
        self.assertEqual([r["step"] for r in SH.rows(stamped)], [r["step"] for r in rows])
        self.assertLess(SH.STEPS.index("stair_room"), SH.STEPS.index("stair_door"))

    def test_nothing_moves_when_it_should_not(self):
        locked = G.widen_stair_rooms(block(), [], self.BRIEF, locked=[("level_0", "stair")])
        self.assertEqual(locked[1], [])
        far = G.widen_stair_rooms(block(span=1.6), [], self.BRIEF)       # 0.53 m short: not local
        self.assertEqual(far[1], [])
        outside = block()
        for template in ("level_0", "level_1"):
            outside["floors"][template]["rooms"] = [r for r in outside["floors"][template]["rooms"]
                                                    if r["id"] not in ("north", "south")]
        self.assertEqual(G.widen_stair_rooms(outside, [], self.BRIEF)[1], [], "never into the outside")

    def test_on_the_owners_drawing_it_is_a_proposal(self):
        model = block()
        model["meta"]["acs_plan_source"] = {"mode": "preserve"}
        healed, _, rows, _ = SH.heal(model, [], self.BRIEF, hold=True)
        self.assertEqual(healed, model)
        self.assertIn("proposed", {r["status"] for r in rows if r["step"] == "stair_room"})


class NotCheckedIsListed(unittest.TestCase):
    def test_headroom_handrails_guards_and_lighting_read_not_checked(self):
        label = TS.SPEC["rows"]["stair_details"]["label_ar"]
        for words in ("الارتفاع الصافي", "الدرابزين", "حواجز فتحة الدرج", "الإنارة"):
            self.assertIn(words, label)
        for type_id in ("villa", "apartment", "office"):
            scope = TS.scope({"meta": {"type": type_id}}, "", sorted(TS.CHECK_CODES))
            status = {r["id"]: r["status"] for r in scope["rows"]}
            self.assertEqual(status["stair_details"], "NOT_CHECKED", type_id)


if __name__ == "__main__":
    unittest.main(verbosity=2)
