"""Readiness FB-13 (lifts and voids): D1-27, D1-29, and the lead A14-12 (D1-102).

- A lift the brief names reaches the planner with ACS's planning size (2.0 x 2.2 m on
  wall centrelines, said as a planning size) and where its door goes, as the assumed
  lift of a building of four storeys already did; the manifest's lift zones carry the
  size too.
- A void inside the building that is not a rectangle (the owner's failed apartment: a
  3.96 m2 L-shaped pocket) is cut into rectangles along the rooms' edges and each piece
  is joined to a neighbour, in one free change.
- A lift door into the stair room of a stair several dwellings share, or of a building
  that is not a dwelling, is a planning note (unverified rule); a lift door onto the
  flight is the blocking door finding, which now names the lift.
- The free stair-door repair tries other walls: a lift's door moves to a wall of the
  lift on the lobby; another door moves to a wall the stair room shares with a corridor.
- A14-12: the repair moved nothing in the readiness toy because its doors were drawn
  in one room only; with the matching door it moves.

Synthetic Arabic lines only. Offline; providers are faked.

Run: ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_fb13_lifts_voids.py
"""
from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import acs_apartment_quality as Q  # noqa: E402
import acs_drafting_standards as STD  # noqa: E402
import acs_life_safety as L  # noqa: E402
import acs_plan_voids as PV  # noqa: E402
import acs_residential_generation as G  # noqa: E402
import acs_self_heal as SH  # noqa: E402
import acs_understand as U  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_integrity import interior_voids  # noqa: E402
from acs_residential_manifest import manifest  # noqa: E402


def door(edge, offset, width=0.9, did="d"):
    return {"id": did, "edge": edge, "offset": offset, "width": width, "height": 2.1}


def req(rid, metric, expected, role=None):
    row = {"id": rid, "metric": metric, "expected": expected, "confirmed": True, "source": "inferred"}
    if role:
        row["role"] = role
    return row


def rows(levels=3, units=6, per_level=2):
    out = [req("w", "site_width_m", 20), req("d", "site_depth_m", 25), req("l", "level_count", levels),
           req("u", "unit_count", units), req("pl", "unit_count_per_level", per_level)]
    for role, n in (("bedroom", 2), ("living", 1), ("kitchen", 1), ("bathroom", 2), ("majlis", 0)):
        out += [req("t-" + role, "room_count", n * units, role), req("u-" + role, "room_count_per_unit", n, role)]
    return out


def two_storeys(kind, ground, upper):
    return {"meta": {"type": kind}, "wall_t": 0.2, "wall_h": 3.0, "floor_height": 3.2, "site": {"w": 20, "d": 20},
            "levels": [{"id": "L0", "index": 0, "name": "الدور الأرضي", "template": "g"},
                       {"id": "L1", "index": 1, "name": "الدور الأول", "template": "u"}],
            "floors": {"g": {"rooms": ground}, "u": {"rooms": upper}}}


def core(kind="residential apartments", lift_offset=1.6, lift_width=0.9):
    """A lobby west of a stair room 4.0 m long (west to east) and 2.6 m deep, whose door
    is on its west end; a lift north of the stair room's west half opens into it, at
    ``lift_offset`` along the shared wall; a flat's living room south."""
    def storey(front):
        lobby = [door("E", 4.3, 0.9, "lb_st"), door("E", 6.8, 0.9, "lb_liv")]
        if front:
            lobby.append(door("W", 4.0, 1.2, "front"))
        return [
            {"id": "lobby", "name": "البهو", "role": "lobby", "rect": [0.0, 0.0, 4.0, 8.0], "doors": lobby, "windows": []},
            {"id": "stair", "name": "الدرج", "role": "stairs", "rect": [4.0, 3.0, 4.0, 2.6], "core_id": "core",
             "doors": [door("W", 1.3, 0.9, "st"), door("N", lift_offset, lift_width, "st_lift")], "windows": []},
            {"id": "lift", "name": "المصعد", "role": "elevator", "rect": [4.0, 0.0, 2.2, 3.0], "core_id": "lift_core",
             "doors": [door("S", lift_offset, lift_width, "lift_st")], "windows": []},
            {"id": "shaft", "name": "مجرى خدمات", "role": "shaft", "rect": [6.2, 0.0, 1.8, 3.0], "doors": [],
             "windows": []},
            {"id": "living", "name": "الصالة", "role": "living", "unit_id": "apartment_1",
             "rect": [4.0, 5.6, 4.0, 2.4], "doors": [door("W", 1.2, 0.9, "liv")],
             "windows": [{"id": "lw", "edge": "S", "offset": 2.0, "width": 1.2}]},
        ]
    return two_storeys(kind, storey(True), storey(False))


def side_door_villa(mate=True):
    """A stair room 4.0 m long (west to east) and 2.6 m deep. On the ground floor its only
    door is on the long south side, past the floor landing, into a corridor that runs
    beside the flights only; on the first floor its door is on the east end into the east
    corridor. ``mate`` False draws the ground door in the stair room only (the A14 toy)."""
    def storey(ground):
        lobby = [door("E", 1.5, 0.9, "lb_n"), door("E", 6.8, 0.9, "lb_c")]
        if ground:
            lobby.append(door("W", 4.0, 1.2, "front"))
        corr = [door("W", 1.2, 0.9, "c_lb")] + ([door("N", 2.2, 0.9, "c_st")] if ground and mate else [])
        east = [door("W", 1.5, 0.9, "e_n"), door("W", 6.8, 0.9, "e_store")] + ([] if ground else [door("W", 4.3, 0.9, "e_st")])
        return [
            {"id": "lobby", "name": "المدخل", "role": "entrance", "rect": [0.0, 0.0, 4.0, 8.0], "doors": lobby,
             "windows": [{"id": "lw", "edge": "W", "offset": 2.0, "width": 1.2}]},
            {"id": "north", "name": "الصالة", "role": "living", "rect": [4.0, 0.0, 4.0, 3.0],
             "doors": [door("W", 1.5, 0.9, "n_lb"), door("E", 1.5, 0.9, "n_e")],
             "windows": [{"id": "nw", "edge": "N", "offset": 2.0, "width": 1.2}]},
            {"id": "stair", "name": "الدرج", "role": "stairs", "rect": [4.0, 3.0, 4.0, 2.6], "core_id": "core",
             "doors": [door("S", 2.2, 0.9, "st")] if ground else [door("E", 1.3, 0.9, "st")], "windows": []},
            {"id": "corr", "name": "الممر", "role": "corridor", "rect": [4.0, 5.6, 2.8, 2.4], "doors": corr, "windows": []},
            {"id": "store", "name": "مخزن", "role": "storage", "rect": [6.8, 5.6, 1.2, 2.4],
             "doors": [door("E", 1.2, 0.8, "s_e")], "windows": []},
            {"id": "east", "name": "الممر الشرقي", "role": "corridor", "rect": [8.0, 0.0, 2.0, 8.0], "doors": east,
             "windows": [{"id": "ew", "edge": "E", "offset": 3.0, "width": 1.0}]},
        ]
    return two_storeys("villa", storey(True), storey(False))


def l_void():
    """One storey whose rooms leave a 3.96 m2 L-shaped pocket: 1.2 x 1.8 m north of the
    hall and 1.8 x 1.0 m north of the dining room."""
    rooms = [
        {"id": "living", "name": "الصالة", "role": "living", "rect": [0.0, 0.0, 10.0, 4.0],
         "doors": [door("N", 5.0, 1.2, "front"), door("S", 1.0, 0.9, "lv_c"), door("S", 8.5, 0.9, "lv_b")],
         "windows": [{"id": "lw", "edge": "N", "offset": 2.0, "width": 1.5}]},
        {"id": "corr", "name": "الممر", "role": "corridor", "rect": [0.0, 4.0, 2.0, 4.0],
         "doors": [door("N", 1.0, 0.9, "c_lv"), door("E", 2.9, 0.9, "c_h")], "windows": []},
        {"id": "hall", "name": "الموزع", "role": "hall", "rect": [2.0, 5.8, 1.2, 2.2],
         "doors": [door("W", 1.1, 0.9, "h_c"), door("E", 1.1, 0.9, "h_d")], "windows": []},
        {"id": "dining", "name": "غرفة الطعام", "role": "dining", "rect": [3.2, 5.0, 1.8, 3.0],
         "doors": [door("W", 1.9, 0.9, "d_h"), door("E", 1.5, 0.9, "d_b")],
         "windows": [{"id": "dw", "edge": "S", "offset": 0.9, "width": 1.0}]},
        {"id": "bath", "name": "الحمام", "role": "bathroom", "rect": [5.0, 4.0, 2.0, 4.0],
         "doors": [door("W", 2.5, 0.9, "b_d")], "windows": [{"id": "bw", "edge": "S", "offset": 1.0, "width": 0.6}]},
        {"id": "bed", "name": "غرفة النوم", "role": "bedroom", "rect": [7.0, 4.0, 3.0, 4.0],
         "doors": [door("N", 1.5, 0.9, "bd_lv")], "windows": [{"id": "bdw", "edge": "S", "offset": 1.5, "width": 1.2}]},
    ]
    return {"meta": {"type": "villa"}, "wall_t": 0.2, "wall_h": 3.0, "floor_height": 3.2, "site": {"w": 20, "d": 20},
            "levels": [{"id": "L0", "index": 0, "name": "الدور الأرضي", "template": "g"}],
            "floors": {"g": {"rooms": rooms}}}


def codes(found):
    return [i["code"] for i in found]


def by_id(model, template, rid):
    return next(r for r in model["floors"][template]["rooms"] if r["id"] == rid)


class TheLiftSizeReachesThePlanner(unittest.TestCase):
    BRIEF = "عمارة سكنية من ٣ أدوار فيها قبو"     # «قبو»: the full outline, where the prompt is read

    def first_prompt(self, brief, requirements):
        seen = []

        def provider(text, **kw):
            seen.append(text)
            raise RuntimeError("stop")
        with patch.object(U, "call_llm", side_effect=provider), self.assertRaises(Exception):
            S.generate_plan_candidate(brief, requirements, "A", 8)
        return seen[0]

    def test_a_named_lift_gets_the_planning_size_and_its_door(self):
        text = self.first_prompt(self.BRIEF + " مع مصعد", rows())
        self.assertIn(Q.LIFT_NAMED_PROMPT, text)
        self.assertNotIn(Q.LIFT_PROMPT, text, "named, not assumed")
        self.assertIn("2.0 × 2.2 م", Q.LIFT_NAMED_PROMPT)
        self.assertIn("مقاس تخطيطي من ACS", Q.LIFT_NAMED_PROMPT, "said as a planning size, never a rule")
        self.assertIn("لا داخل غرفة الدرج", Q.LIFT_NAMED_PROMPT)

    def test_no_lift_named_or_a_lift_ruled_out_gets_none(self):
        for brief in (self.BRIEF, self.BRIEF + " بدون مصعد"):
            text = self.first_prompt(brief, rows())
            self.assertNotIn(Q.LIFT_NAMED_PROMPT, text, brief)
            self.assertNotIn(Q.LIFT_PROMPT, text, brief)

    def test_the_assumed_lift_keeps_its_line_with_the_door(self):
        text = self.first_prompt("عمارة سكنية من ٤ أدوار فيها قبو", rows(levels=4, units=8))
        self.assertIn(Q.LIFT_PROMPT, text)
        self.assertNotIn(Q.LIFT_NAMED_PROMPT, text)
        self.assertIn(Q.LIFT_DOOR_PROMPT, Q.LIFT_PROMPT)

    def openings_system(self, model):
        seen = []

        def provider(text, **kw):
            seen.append(kw.get("system_override") or "")
            raise RuntimeError("stop")
        bare = copy.deepcopy(model)
        for floor in bare["floors"].values():
            for room in floor["rooms"]:
                room["doors"], room["windows"] = [], []
        with patch.object(U, "call_llm", side_effect=provider), self.assertRaises(Exception):
            G.detail(bare, "عمارة سكنية", {"used": 0, "limit": 8}, requirements=[])
        return seen[0]

    def test_the_openings_call_is_told_where_the_lift_door_goes(self):
        self.assertIn(G.LIFT_OPENINGS, self.openings_system(core()))
        self.assertNotIn(G.LIFT_OPENINGS, self.openings_system(side_door_villa()), "only with a lift and a stair")
        self.assertIn("never into the stair room", G.LIFT_OPENINGS)

    def test_the_manifest_lift_zones_carry_the_size(self):
        named = manifest("عمارة سكنية من ٣ أدوار مع مصعد", rows())
        assumed = manifest("عمارة سكنية من ٤ أدوار", rows(levels=4, units=8))
        for plan in (named, assumed):
            lifts = [z for z in plan["zones"] if z["role"] == "elevator"]
            self.assertTrue(lifts)
            self.assertTrue(all(z["target_m"] == [2.0, 2.2] for z in lifts))
        self.assertEqual(list(Q.LIFT_TARGET_M), [2.0, 2.2])


class TheLiftAndTheStairRoom(unittest.TestCase):
    def test_a_lift_door_onto_the_flight_blocks_and_names_the_lift(self):
        blocking, _ = L.stair_review(core())
        # Upstairs the same door opens over the well of the flight below (audit 25 Dec 2026).
        found, above = [i for i in blocking if i["code"] == "STAIR_DOOR_ON_FLIGHT"]
        self.assertEqual((found["room_ref"], found["lift_ref"]), (["g", "stair"], ["g", "lift"]))
        self.assertEqual((above["room_ref"], above["lift_ref"]), (["u", "stair"], ["u", "lift"]))
        self.assertIn("في الدور الأول على فراغ الدرج فوق الدور الذي تحته", above["message"])
        self.assertIn("باب المصعد «المصعد» يفتح داخل «الدرج» في الدور الأرضي على درجات القلبة", found["message"])
        self.assertIn("افتح المصعد على بهو الدور أو الممر المشترك", found["message"])

    def test_a_lift_into_a_shared_stair_room_is_a_planning_note(self):
        # On the floor landing: no door finding, but the shared stair room is no lift lobby.
        blocking, notes = L.stair_review(core(lift_offset=0.5, lift_width=0.8))
        self.assertNotIn("STAIR_DOOR_ON_FLIGHT", codes(blocking))
        found = [i for i in notes if i["code"] == "LIFT_OPENS_INTO_STAIR"]
        self.assertEqual([i["room_ref"] for i in found], [["g", "stair"], ["u", "stair"]], "each storey")
        self.assertTrue(all(i["severity"] == "advisory" and i["verified"] is False for i in found))
        self.assertEqual(found[0]["lift_refs"], [["g", "lift"]])
        self.assertIn("والدرج يخدم أكثر من مسكن", found[0]["message"])
        self.assertIn(L.PLANNING_AR, found[0]["message"])

    def test_a_villas_own_stair_is_outside_the_rule_and_another_use_is_inside(self):
        villa = core(kind="villa", lift_offset=0.5, lift_width=0.8)
        for floor in villa["floors"].values():
            for room in floor["rooms"]:
                room.pop("unit_id", None)
        self.assertNotIn("LIFT_OPENS_INTO_STAIR", codes(L.stair_review(villa)[1]))
        office = L.stair_review(core(kind="office", lift_offset=0.5, lift_width=0.8))[1]
        self.assertIn("والدرج مخرج مبنى غير سكني", next(i["message"] for i in office if i["code"] == "LIFT_OPENS_INTO_STAIR"))

    def test_a_lift_door_drawn_on_the_lift_only_is_seen(self):
        model = core(lift_offset=0.5, lift_width=0.8)
        by_id(model, "g", "stair")["doors"] = [door("W", 1.3, 0.9, "st")]
        notes = L.stair_review(model)[1]
        self.assertIn(["g", "stair"], [i["room_ref"] for i in notes if i["code"] == "LIFT_OPENS_INTO_STAIR"])

    def test_the_rule_is_unverified_with_its_intended_source_and_verified_it_blocks(self):
        rule = STD.LIFT_DOOR_INTO_STAIR
        self.assertEqual((rule["source"], rule["clause"]), ("IBC2015", "1023.4"))
        self.assertIn("SBC 201", rule["intended"])
        # The verdict is the rule's row in acs_life_safety.RULES (FB-10's table).
        row = L.RULES["LIFT_OPENS_INTO_STAIR"]
        self.assertEqual((row["verified"], bool(row["held"])), (False, True))
        self.assertIn("1023.4", row["source"])
        self.assertIn("SBC 201", row["intended_source"])
        self.assertEqual(L.note_ar("LIFT_OPENS_INTO_STAIR"), L.PLANNING_AR)
        with patch.dict(L.RULES, {"LIFT_OPENS_INTO_STAIR": dict(row, verified=True)}):
            blocking, notes = L.stair_review(core(lift_offset=0.5, lift_width=0.8))
            self.assertIn("LIFT_OPENS_INTO_STAIR", codes(blocking))
            self.assertNotIn(L.PLANNING_AR, next(i for i in blocking if i["code"] == "LIFT_OPENS_INTO_STAIR")["message"])
            self.assertNotIn("LIFT_OPENS_INTO_STAIR", codes(L.stair_review(core(lift_offset=0.5, lift_width=0.8),
                                                                           transcription=True)[0]))

    def test_the_page_names_the_code(self):
        source = (ROOT / "public/app/core/residential-program.mjs").read_text(encoding="utf-8")
        self.assertIn("LIFT_OPENS_INTO_STAIR:", source)


class TheDoorRepairTriesOtherWalls(unittest.TestCase):
    def test_a_lifts_door_moves_to_the_lobby(self):
        model = core()
        before = copy.deepcopy(model)
        healed, notes = G.land_stair_doors(model, [], "عمارة سكنية من دورين فيها مصعد")
        self.assertEqual(model, before, "the model given is never changed")
        self.assertEqual(len(notes), 2, "one for each storey")
        for template, storey, note in zip("gu", ("الدور الأرضي", "الدور الأول"), notes):
            self.assertIn("نُقل باب «المصعد» في " + storey + " من غرفة «الدرج» إلى جدار المصعد الغربي ليفتح على «البهو»", note)
            self.assertEqual([(d["id"], d["edge"]) for d in by_id(healed, template, "stair")["doors"]], [("st", "W")])
            self.assertEqual([(d["id"], d["edge"], d["offset"]) for d in by_id(healed, template, "lift")["doors"]],
                             [("lift_st", "W", 1.5)])
            self.assertIn(("E", 1.5), [(d["edge"], d["offset"]) for d in by_id(healed, template, "lobby")["doors"]])
        self.assertNotIn("STAIR_DOOR_ON_FLIGHT", codes(L.stair_review(healed)[0]))

    def test_a_stair_door_beside_the_flights_moves_to_the_end_wall(self):
        model = side_door_villa()
        self.assertEqual(codes(L.stair_review(model)[0]), ["STAIR_DOOR_ON_FLIGHT"])
        healed, notes = G.land_stair_doors(model, [], "فيلا من دورين")
        [note] = notes
        self.assertIn("نُقل باب «الدرج» في الدور الأرضي إلى جدار الغرفة الشرقي ليفتح من «الممر الشرقي» على بسطة الدور",
                      note)
        self.assertIn("ومعه باب «الممر» المقابل", note)
        self.assertEqual([(d["id"], d["edge"], d["offset"]) for d in by_id(healed, "g", "stair")["doors"]],
                         [("st", "E", 1.3)], "the first storey's door is at the same end")
        self.assertEqual([d["id"] for d in by_id(healed, "g", "corr")["doors"]], ["c_lb"])
        self.assertIn(("W", 4.3), [(d["edge"], d["offset"]) for d in by_id(healed, "g", "east")["doors"]])
        self.assertEqual(codes(L.stair_review(healed)[0]), [])

    def test_the_free_repairs_record_it(self):
        _, notes, rows_, _ = SH.heal(side_door_villa(), [], "فيلا من دورين")
        self.assertTrue(any(r["step"] == "stair_door" and r["status"] == "applied" for r in rows_))
        self.assertTrue(any("إلى جدار الغرفة الشرقي" in n for n in notes))

    def test_a14_12_a_door_drawn_in_one_room_only_moves_nothing(self):
        # The readiness toy drew each doorway in one room: such a door joins nothing
        # (acs_residential_access.shared), so there is no doorway to move. With the
        # matching door (above) the repair moves it.
        healed, notes = G.land_stair_doors(side_door_villa(mate=False), [], "فيلا من دورين")
        self.assertEqual(notes, [])


class NonRectangularVoids(unittest.TestCase):
    BRIEF = "فيلا من دور واحد"

    def test_the_l_shaped_pocket_is_found_and_cut_along_the_rooms(self):
        model = l_void()
        [void] = interior_voids(model)
        self.assertEqual(void["area_m2"], 3.96)
        self.assertEqual(PV._voids(model), [], "not a rectangle")
        [(template, box, cuts)] = PV._shaped_voids(model)
        self.assertEqual((template, box), ("g", (2.0, 4.0, 3.0, 1.8)))
        self.assertIn([(2.0, 4.0, 1.2, 1.8), (3.2, 4.0, 1.8, 1.0)], cuts)

    def test_it_is_joined_to_its_neighbours_for_free(self):
        model = l_void()
        before = copy.deepcopy(model)
        closed, notes = PV.close_voids(model, [], self.BRIEF)
        self.assertEqual(model, before)
        [note] = notes
        self.assertIn("فراغ داخلي غير مستطيل مساحته 3.96 م²", note)
        self.assertIn("1.2 × 1.8 م ضُمّ إلى «الموزع» فصار 1.2 × 4 م", note)
        self.assertIn("1.8 × 1 م ضُمّ إلى «غرفة الطعام» فصار 1.8 × 4 م", note)
        self.assertEqual(by_id(closed, "g", "hall")["rect"], [2.0, 4.0, 1.2, 4.0])
        self.assertEqual(by_id(closed, "g", "dining")["rect"], [3.2, 4.0, 1.8, 4.0])
        self.assertEqual(interior_voids(closed), [])
        self.assertNotIn("PLAN_INTERIOR_VOID", PV._blocking(closed, self.BRIEF, []))
        # The doors on the walls that grew keep their place on the plan.
        self.assertEqual([(d["edge"], d["offset"]) for d in by_id(closed, "g", "hall")["doors"]],
                         [("W", 2.9), ("E", 2.9)])

    def test_a_stated_room_is_never_grown_and_a_store_closes_the_piece(self):
        model = l_void()
        closed, notes = PV.close_voids(model, [], self.BRIEF, locked=[("g", "dining")])
        [note] = notes
        self.assertIn("3 × 1 م صار «مخزن» بابه من «الممر»", note)
        self.assertIn("1.2 × 0.8 م ضُمّ إلى «الموزع» فصار 1.2 × 3 م", note)
        self.assertEqual(by_id(closed, "g", "dining")["rect"], [3.2, 5.0, 1.8, 3.0])
        self.assertEqual(interior_voids(closed), [])

    def test_an_opening_onto_it_leaves_it_to_the_owner(self):
        model = l_void()
        by_id(model, "g", "living")["doors"].append(door("S", 4.0, 0.9, "lv_void"))
        self.assertEqual(PV.close_voids(model, [], self.BRIEF)[1], [])

    def test_the_free_repairs_record_it(self):
        _, notes, rows_, _ = SH.heal(l_void(), [], self.BRIEF)
        self.assertTrue(any(r["step"] == "void" and r["status"] == "applied" for r in rows_))


if __name__ == "__main__":
    unittest.main(verbosity=2)
