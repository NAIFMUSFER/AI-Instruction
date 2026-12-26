"""FE-1 (QA 2026-12-08): the stair ACS draws in a stair room, against the code.

An approved apartment's stair room (3.40 x 2.40 m clear, 18 risers, 0.28 m treads,
1.15 m flights as its designer stated) held flights and a half landing that left a
0.01 m floor landing, and its door opened onto the treads; a second audit's 1.80 x
2.80 m room was drawn with 0.85 m flights and 0.244 m treads. Both reviewed with
the stair as a note «لا تمنع الاعتماد». acs_life_safety.stair_review now holds them
like the other exit findings, naming the room and the length it lacks. Synthetic
buildings in the ACS schema; no network.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import acs_drafting_standards as STD  # noqa: E402
import acs_life_safety as L  # noqa: E402
import acs_plan_drafting as D  # noqa: E402
import acs_report_facts as R  # noqa: E402
import acs_stairs  # noqa: E402
from acs_plan_bridge import existing_geometry_verifier  # noqa: E402
from acs_plan_review import PlanWorkspace  # noqa: E402


def door(edge, offset, width=1.0, did="d"):
    return {"id": did, "edge": edge, "offset": offset, "width": width, "height": 2.1}


def flats(stair_rect, stair_doors, stair=None, storeys=3, kind="residential apartments", transcribed=False):
    """A block of ``storeys`` floors: a lobby north of the stair room and two flats."""
    x, z, w, d = stair_rect
    rooms = [
        {"id": "lobby", "name": "البهو", "role": "lobby", "rect": [x, 0.0, w, z],
         "walls": ["N", "S", "E", "W"], "doors": [door("N", w / 2, 1.2, "front")], "windows": []},
        {"id": "stair", "name": "الدرج", "role": "stairs", "rect": list(stair_rect), "core_id": "core",
         "walls": ["N", "S", "E", "W"], "doors": stair_doors, "windows": []},
        {"id": "flat_w", "name": "شقة غربية", "role": "living", "rect": [0.0, 0.0, x, z + d],
         "walls": ["N", "S", "E", "W"], "doors": [door("E", 1.0, 1.0, "fw")], "windows": []},
        {"id": "flat_e", "name": "شقة شرقية", "role": "living", "rect": [x + w, 0.0, 6.0, z + d],
         "walls": ["N", "S", "E", "W"], "doors": [door("W", 1.0, 1.0, "fe")], "windows": []},
    ]
    if stair is not None:
        rooms[1]["stair"] = stair
    building = {"meta": {"type": kind}, "wall_t": 0.2, "wall_h": 3.0, "floor_height": 3.2,
                "site": {"w": 40, "d": 40},
                "levels": [{"id": "L%d" % i, "index": i, "name": STD_NAMES[i],
                            "template": "level_0" if i == 0 else "level_1"} for i in range(storeys)],
                "floors": {"level_0": {"rooms": rooms}, "level_1": {"rooms": copy.deepcopy(rooms)}}}
    if storeys == 1:
        del building["floors"]["level_1"]
    if transcribed:
        building["meta"]["acs_plan_source"] = {"mode": "preserve"}
    return building


STD_NAMES = ("الدور الأرضي", "الدور الأول", "الدور الثاني")
# The QA apartment's stair room: 3.6 x 2.6 m on its wall axes, its door on the
# north (long) side 0.4-1.4 m from the west wall, the designer's own stair.
FE1_RECT = [8.2, 9.5, 3.6, 2.6]
FE1_STAIR = {"run": "EW", "landing_d": 1.1, "risers": 18, "tread": 0.28, "flight_w": 1.15}


def fe1(**kw):
    return flats(FE1_RECT, [door("N", 0.9)], FE1_STAIR, **kw)


class TheQAStair(unittest.TestCase):
    def test_no_floor_landing_is_named_with_the_length_it_lacks(self):
        blocking, notes = L.stair_review(fe1())
        short = [i for i in blocking if i["code"] == "STAIR_ROOM_SHORT"]
        self.assertEqual(len(short), 1, "one finding for the core, not one per storey")
        item = short[0]
        self.assertEqual((item["severity"], item["room_ref"]), ("error", ["level_0", "stair"]))
        for words in ("«الدرج» في الدور الأرضي", "صافيها 3.40×2.40 م", "بسطة الدور عند أول الدرج 0.01 م",
                      "الحد الأدنى 0.85 م", "طولها 4.24 م بدل 3.40 م (0.84 م أخرى)"):
            self.assertIn(words, item["message"])
        self.assertNotRegex(item["message"], r"[A-Z_]{4,}", "no internal code on screen")

    def test_the_door_onto_the_treads_is_its_own_finding(self):
        blocking, _ = L.stair_review(fe1())
        doors = [i for i in blocking if i["code"] == "STAIR_DOOR_ON_FLIGHT"]
        # The ground floor's flight rises from its door; the typical floor's (level_1,
        # shared by the first and second floors) too: once per plan.
        self.assertEqual([i["room_ref"] for i in doors], [["level_0", "stair"], ["level_1", "stair"]])
        self.assertIn("باب «الدرج» في الدور الأرضي يفتح على درجات القلبة", doors[0]["message"])

    def test_the_review_holds_it(self):
        model = fe1()
        ws = PlanWorkspace(existing_geometry_verifier)
        rev = ws.propose(model, brief="عمارة سكنية من ٣ أدوار", requirements=[], expected_head=None, note="t")
        review = ws.review(rev.id)
        found = [(i["code"], i["severity"]) for i in review["issues"] if i["code"].startswith("STAIR_")]
        self.assertEqual(found, [("STAIR_ROOM_SHORT", "error"), ("STAIR_DOOR_ON_FLIGHT", "error"),
                                 ("STAIR_DOOR_ON_FLIGHT", "error")])
        self.assertFalse(review["can_approve"])

    def test_a_room_long_enough_with_the_door_on_its_landing_passes(self):
        # 4.24 m clear, as the finding asks, and the door on the floor landing's end wall.
        model = flats([8.2, 9.5, 4.44, 2.6], [door("W", 1.3)], FE1_STAIR)
        blocking, _ = L.stair_review(model)
        self.assertEqual(blocking, [])
        [(_, _, item, _)] = [row for row in D.drawn_room_stairs(model)][:1]
        self.assertGreaterEqual(item["frame"]["a0"], 0.85 - 0.0025)

    def test_the_owner_drawing_keeps_the_size_finding_and_tells_the_door(self):
        blocking, notes = L.stair_review(fe1(transcribed=True), transcription=True)
        self.assertEqual([i["code"] for i in blocking], ["STAIR_ROOM_SHORT"])
        told = [i for i in notes if i["code"] == "STAIR_DOOR_ON_FLIGHT"]
        self.assertEqual(len(told), 2)
        self.assertTrue(all(i["severity"] == "advisory" and i["message"].startswith("تنبيه درج: ") for i in told))


class TheSecondAuditStair(unittest.TestCase):
    """1.80 x 2.80 m clear, the only stair of three storeys: drawn with 0.85 m
    flights and 0.244 m treads, below the dwelling minimum (0.914 / 0.254)."""

    def model(self, storeys=3):
        return flats([8.0, 9.5, 2.0, 3.0], [door("N", 1.0)], storeys=storeys)

    def test_every_shortfall_and_the_clear_size_it_needs(self):
        [item] = L.stair_review(self.model())[0]
        self.assertEqual(item["code"], "STAIR_ROOM_SHORT")
        for words in ("صافيها 2.80×1.80 م", "عمق الدرجة 0.24 م والحد الأدنى 0.25 م",
                      "عرض القلبة 0.85 م والحد الأدنى 0.91 م", "بسطة الدور عند أول الدرج 0.00 م",
                      "طولها 3.80 م بدل 2.80 م (1.00 م أخرى)", "عرضها 1.93 م بدل 1.80 م (0.13 م أخرى)"):
            self.assertIn(words, item["message"])

    def test_the_room_note_is_not_said_twice(self):
        _, notes = L.stair_review(self.model())
        self.assertEqual([n for n in notes if n["code"] in ("STAIR_FIT", "STAIR_FLIGHT_FITTED")], [])
        self.assertIn("STAIR_FIT", [f["code"] for f in L.check(self.model())], "the room check still finds it")

    def test_a_stair_no_other_storey_continues_stays_a_note(self):
        blocking, notes = L.stair_review(self.model(storeys=1))
        self.assertEqual(blocking, [])
        # The same measurement a stair that joins two storeys gets, told and not held.
        self.assertEqual([(n["code"], n["severity"]) for n in notes], [("STAIR_ROOM_SHORT", "advisory")])
        self.assertIn("بسطة الدور عند أول الدرج 0.00 م", notes[0]["message"])


class TheDrawnStair(unittest.TestCase):
    def test_the_code_stair_where_the_comfortable_one_leaves_no_floor_landing(self):
        # 4.30 x 2.50 m clear: 19 comfortable risers (9 treads of 0.285 m) left 0.43 m of
        # floor; the code stair's 17 risers (8 of 0.254 m) leave 1.12 m.
        model = flats([8.0, 9.5, 4.5, 2.7], [door("W", 1.35)])
        item = D.drawn_room_stairs(model)[0][2]
        self.assertEqual((item["risers_total"], item["tread_m"]), (17, 0.254))
        self.assertGreaterEqual(item["frame"]["a0"], 0.85)
        self.assertEqual({(f["risers"], f["tread_m"]) for f in R.stair_figures(model)}, {(17, 0.254)},
                         "the report's figures are the sheets' own")
        self.assertEqual(L.stair_review(model)[0], [])

    def test_the_comfortable_stair_where_it_leaves_its_floor_landing(self):
        # ACS's own 2.6 x 5.0 m stair room: a villa's comfortable steps; a block of flats'
        # shared stair takes the common stair's, whose shorter run leaves the full 1.15 m.
        for kind, row, flight in (("villa", "dwelling", 1.11), ("residential apartments", "general", 1.15)):
            model = flats([8.0, 9.5, 2.6, 5.0], [door("N", 1.3)], kind=kind)
            item = D.drawn_room_stairs(model)[0][2]
            self.assertEqual(item["risers_total"], STD.comfortable_stair(3.2, row)[0], kind)
            self.assertAlmostEqual(item["flight_width_m"], flight, delta=0.006, msg=kind)
            self.assertEqual(L.stair_review(model)[0], [])

    def test_unstated_flights_are_drawn_narrower_never_below_the_code_width(self):
        # A 4 x 4 m core (3.8 m clear each way): 1.85 m flights and their half landing
        # left 0.25 m of floor. ACS's own code-minimum stair fits it with 0.914 m
        # flights (acs_stairs._default_profiles); the sheets now draw that.
        model = flats([8.0, 9.5, 4.0, 4.0], [door("W", 2.0)])
        item = D.drawn_room_stairs(model)[0][2]
        self.assertGreaterEqual(item["flight_width_m"], STD.STAIR["dwelling"]["width_min_m"]["value"])
        self.assertLess(item["flight_width_m"], 1.0)
        self.assertGreaterEqual(item["frame"]["a0"], 0.85 - 0.0025)
        self.assertEqual(item["fitted"], [], "an unstated flight is the drafting's choice, not a fit")
        self.assertEqual(L.stair_review(model)[0], [])
        # A stated flight is drawn as stated.
        stated = flats([8.0, 9.5, 4.0, 4.0], [door("W", 2.0)], {"flight_w": 1.6})
        self.assertEqual(D.drawn_room_stairs(stated)[0][2]["flight_width_m"], 1.6)
        self.assertEqual([i["code"] for i in L.stair_review(stated)[0]], ["STAIR_ROOM_SHORT"])

    def test_a_door_on_the_far_wall_opens_onto_the_half_landing(self):
        model = flats([8.0, 9.5, 2.6, 5.0], [door("N", 1.3), door("S", 1.3, 0.9, "back")])
        [item] = L.stair_review(model)[0][:1]
        self.assertEqual(item["code"], "STAIR_DOOR_ON_FLIGHT")
        self.assertIn("يفتح على بسطة منتصف الدرج", item["message"])

    def test_a_flight_narrowed_but_still_legal_stays_a_note(self):
        # A stated 1.15 m flight in 2.2 m clear is drawn 1.10 m wide: above 0.914.
        model = flats([8.0, 9.5, 2.4, 5.6], [door("N", 1.2)], {"flight_w": 1.15})
        blocking, notes = L.stair_review(model)
        self.assertEqual(blocking, [])
        # FB-12: a block of flats' common stair is also told it is under the 1.2 m
        # planning value for a stair several dwellings share (a note, unverified).
        self.assertEqual([n["code"] for n in notes], ["STAIR_FLIGHT_FITTED", "STAIR_MAIN_WIDTH"])
        self.assertEqual({n["severity"] for n in notes}, {"advisory"})


def core_pair(stair_door=None, storeys=2):
    """The floor program's core (acs_floor_layout): a 2.6 x 5 m stair room with its
    2 x 2.8 m landing beside it, on every storey, and their doorway."""
    import acs_floor_layout as FL
    floors = {}
    for i in range(storeys):
        hub = {"id": "hub", "role": "lobby", "name": "بسطة الدرج", "rect": [6.6, 3.0, 2.0, 2.8],
               "walls": ["N", "S", "E", "W"], "doors": [], "windows": []}
        stair = {"id": "stairs", "role": "stairs", "name": "الدرج", "rect": [4.0, 3.0, 2.6, 5.0],
                 "core_id": "stairs_core", "walls": ["N", "S", "E", "W"], "doors": [], "windows": []}
        if stair_door is None:
            FL._doors(hub, stair)
        else:      # both halves of the doorway at ``stair_door`` along the shared wall
            hub["doors"].append(dict(door("W", stair_door, 0.9, "hub_d")))
            stair["doors"].append(dict(door("E", stair_door, 0.9, "stair_d")))
        floors["level_%d" % i] = {"rooms": [hub, stair]}
    return {"meta": {"type": "residential apartments"}, "wall_t": 0.2, "wall_h": 3.0, "floor_height": 3.2,
            "site": {"w": 20, "d": 20}, "floors": floors,
            "levels": [{"id": "L%d" % i, "index": i, "name": STD_NAMES[i], "template": "level_%d" % i}
                       for i in range(storeys)]}


class ACSOwnStairDoors(unittest.TestCase):
    """What ACS draws itself keeps the stair door on the floor landing, so its own
    plans are not held by the finding above."""

    def test_the_door_centred_on_the_landing_wall_was_onto_the_flight(self):
        # The old doorway: the middle of the 2.8 m wall the stair shares with its landing.
        blocking, _ = L.stair_review(core_pair(stair_door=1.4))
        self.assertEqual([(i["code"], i["room_ref"]) for i in blocking],
                         [("STAIR_DOOR_ON_FLIGHT", ["level_1", "stairs"])])
        self.assertIn("الدور الأول يفتح على درجات القلبة", blocking[0]["message"])

    def test_the_floor_layout_puts_the_doorway_at_the_landing_end(self):
        model = core_pair(storeys=3)
        stair = model["floors"]["level_0"]["rooms"][1]
        hub = model["floors"]["level_0"]["rooms"][0]
        self.assertEqual([(d["edge"], d["offset"]) for d in stair["doors"]], [("E", 0.65)])
        self.assertEqual([(d["edge"], d["offset"]) for d in hub["doors"]], [("W", 0.65)])
        self.assertEqual(L.stair_review(model)[0], [])

    def test_generation_slides_a_stair_door_onto_its_landing_for_free(self):
        import acs_residential_generation as G
        model = core_pair(stair_door=1.4)
        self.assertEqual(G._stair_landing_doors(model, None, None), 1)
        for template in ("level_0", "level_1"):
            hub, stair = model["floors"][template]["rooms"]
            # Both halves of the doorway, one centre; only the storey held moved.
            self.assertEqual(hub["doors"][0]["offset"], stair["doors"][0]["offset"])
        self.assertEqual(model["floors"]["level_0"]["rooms"][1]["doors"][0]["offset"], 1.4)
        moved = model["floors"]["level_1"]["rooms"][1]["doors"][0]["offset"]
        self.assertLess(moved, 1.4)
        self.assertEqual(L.stair_review(model)[0], [])
        self.assertEqual(model["meta"]["assumptions"],
                         ["حُرّك باب «الدرج» على جداره نفسه ليفتح على بسطة الدور لا على درجات القلبة؛ راجع موقعه."])

    def test_no_room_on_the_wall_leaves_the_door_and_the_finding(self):
        import acs_residential_generation as G
        model = core_pair(stair_door=1.4)
        for room in model["floors"]["level_1"]["rooms"]:   # an opening holds the landing end
            room["windows"].append({"id": "w", "edge": "W" if room["id"] == "hub" else "E", "offset": 0.5,
                                    "width": 0.9, "height": 1.0, "sill": 1.0})
        before = copy.deepcopy(model)
        self.assertEqual(G._stair_landing_doors(model, None, None), 0)
        self.assertEqual(model, before)
        self.assertEqual([i["code"] for i in L.stair_review(model)[0]], ["STAIR_DOOR_ON_FLIGHT"])


def blocking_codes(model, brief="مخطط", requirements=()):
    ws = PlanWorkspace(existing_geometry_verifier)
    rev = ws.propose(model, brief=brief, requirements=list(requirements), expected_head=None, note="t")
    return [(i["code"], i.get("room_ref")) for i in ws.review(rev.id)["issues"] if i.get("severity") != "advisory"]


class TheFreeDoorStep(unittest.TestCase):
    """FE-1 follow-up: «انقل باب الدرج إلى البسطة» on any saved version
    (acs_residential_generation.land_stair_doors, the version action's step)."""
    LIVE = json.loads((ROOT / "tests/remediation/fixtures/floor_program/owner_v1_live.json").read_text(encoding="utf-8"))
    DRAFT3 = json.loads((ROOT / "tests/remediation/fixtures/launch/owner_villa_draft3.layout").read_text(encoding="utf-8"))

    def test_the_owners_live_villa_is_cleared_with_nothing_new(self):
        from acs_residential_generation import land_stair_doors
        live = self.LIVE
        model = copy.deepcopy(live["model"])
        held = [c for c in blocking_codes(model, live["brief"], live["requirements"]) if c[0] != "STAIR_DOOR_ON_FLIGHT"]
        self.assertEqual([c for c in blocking_codes(model, live["brief"], live["requirements"])
                          if c[0] == "STAIR_DOOR_ON_FLIGHT"],
                         [("STAIR_DOOR_ON_FLIGHT", [t, t + "_stairs"]) for t in ("level_1", "level_2")])
        out, notes = land_stair_doors(model, live["requirements"], live["brief"], disclose=False)
        self.assertEqual(model, live["model"], "the version given is never changed")
        self.assertEqual(notes, ["انتقل باب «الدرج» في " + floor + " 0.1 م على جداره نفسه، ومعه باب «بسطة الدرج» "
                                 "المقابل، ليفتح على بسطة الدور لا على درجات القلبة. لم يتغير مقاس أي غرفة."
                                 for floor in ("الدور الأول", "الدور الثاني")])
        self.assertEqual(blocking_codes(out, live["brief"], live["requirements"]), held,
                         "both door findings gone, the rest as it was")
        for template in ("level_1", "level_2"):
            new = {r["id"]: r for r in out["floors"][template]["rooms"]}
            old = {r["id"]: r for r in model["floors"][template]["rooms"]}
            self.assertEqual({k: v["rect"] for k, v in new.items()}, {k: v["rect"] for k, v in old.items()},
                             "no room moves or changes size")
            self.assertEqual(sorted(k for k in new if new[k] != old[k]), [template + "_landing", template + "_stairs"],
                             "the stair and the landing across, nothing else")
        self.assertNotIn(notes[0], (out.get("meta") or {}).get("assumptions") or [], "disclose=False writes nothing")
        print("PASS: the owner's live villa: both stair doors slide onto their landing, free, nothing new")

    def test_draft3s_room_stays_short_and_its_upper_door_is_on_the_landing(self):
        """The 2.8 x 3.8 m clear stair room at a 3.6 m storey needs 4.05 m to hold its
        floor landing. The code-width flights leave 0.60 m of it (full-width ones left
        0.16 m, and the upper door opened onto a flight): that door is on the floor
        landing now, the step has nothing to change and the size finding stays."""
        from acs_residential_generation import land_stair_doors
        draft = self.DRAFT3
        model = copy.deepcopy(draft["model"])
        out, notes = land_stair_doors(model, draft["requirements"], draft["brief"], disclose=False)
        self.assertIs(out, model)
        self.assertEqual(notes, [])
        self.assertAlmostEqual(D.drawn_room_stairs(model)[0][2]["frame"]["a0"], 0.6, delta=0.005)
        stairs = [c for c in blocking_codes(model, draft["brief"], draft["requirements"]) if c[0].startswith("STAIR_")]
        self.assertEqual(stairs, [("STAIR_ROOM_SHORT", ["ground", "stairs_ground"])])
        print("PASS: draft 3: the size finding stays, and no door opens onto a flight")

    def test_a_locked_stair_room_and_the_owners_own_drawing_are_never_changed(self):
        from acs_residential_generation import land_stair_doors
        model = core_pair(stair_door=1.4)
        self.assertEqual(land_stair_doors(model, locked=[["level_1", "stairs"]], disclose=False), (model, []))
        self.assertEqual(land_stair_doors(model, locked=[["level_1", "hub"]], disclose=False), (model, []))
        out, notes = land_stair_doors(model, disclose=True)
        self.assertEqual(len(notes), 1)
        self.assertEqual(out["meta"]["assumptions"], notes)
        self.assertEqual(L.stair_review(out)[0], [])
        drawn = copy.deepcopy(model)
        drawn["meta"]["acs_plan_source"] = {"mode": "preserve"}
        self.assertEqual(land_stair_doors(drawn, disclose=False), (drawn, []),
                         "read from the owner's file: his doors, and the finding is a note there")
        print("PASS: a locked room and a plan read from the owner's file keep their doors")

    def test_the_action_reaches_the_server(self):
        import acs_plan_commands as C
        self.assertIn("stair_door_version", C._OPTIONAL_TYPOLOGY_COMPARISON_ACTIONS)
        http = (ROOT / "acs_workspace_http.py").read_text(encoding="utf-8")
        self.assertIn('elif action == "stair_door_version":', http)
        self.assertIn("SERVICE.stair_door_version", http)
        # A new generation runs the same step before its one paid corrective call.
        gen = (ROOT / "acs_residential_generation.py").read_text(encoding="utf-8")
        body = gen[gen.index("def detail(building, brief, budget"):]
        self.assertLess(body.index("if _stair_landing_doors(building, plot, dwelling):"),
                        body.index("ask(template, offset, rooms, findings+extra)"))
        print("PASS: the action reaches the server; a new generation moves the door before any paid call")


class ShutStair(unittest.TestCase):
    """26 December 2026: a storey whose second stair had no door was approved without a word."""

    def told(self, template, *shut):
        plan = json.loads((ROOT / "tests/remediation/fixtures/brief_check/cold_store.json").read_text(encoding="utf-8"))["model"]
        for room in plan["floors"][template]["rooms"]:
            if room["id"] in shut:
                room["doors"] = []
        storeys = [l for l in plan["levels"] if l.get("kind") != "roof"]
        ws = PlanWorkspace(existing_geometry_verifier)
        said = ws.review(ws.propose(plan, brief="مستودع مبرد", expected_head=None, note="x", requirements=[
            {"id": "storeys", "metric": "level_count", "source": "inferred", "confirmed": True, "expected": len(storeys)}]).id)
        return said["can_approve"], [n for n in said["advisories"] if n["code"] == "STAIR_SHUT"]

    def test_a_second_stair_without_a_door_is_told_and_never_blocks(self):
        self.assertEqual(self.told("level_1"), (True, []))
        can, notes = self.told("level_1", "stair_a")
        self.assertTrue(can)
        self.assertEqual([n["room_ref"] for n in notes], [["level_1", "stair_a"]])
        for words in ("«الدرج (أ)»", "الدور الأول", "أضف بابًا"):
            self.assertIn(words, notes[0]["message"])

    def test_what_the_access_check_blocks_is_not_told_twice(self):
        for template, shut in (("level_1", ("stair_a", "stair_b")), ("level_0", ("stair_a",))):
            self.assertEqual(self.told(template, *shut), (False, []), (template, shut))


class OneMinimum(unittest.TestCase):
    def test_the_floor_landing_is_acs_own_code_minimum_everywhere(self):
        self.assertEqual(L.FLOOR_LANDING_MIN_M, acs_stairs.CODE_MIN_ENTRY_M)
        self.assertEqual(D.STAIR_ROOM_FLOOR_LANDING_M, acs_stairs.CODE_MIN_ENTRY_M)
        self.assertEqual(R.STAIR_FLOOR_LANDING_M, acs_stairs.CODE_MIN_ENTRY_M)
        self.assertEqual(L.DRAFT_TOL_M, D.TOL)
        self.assertEqual(R.STAIR_WIDTH_M, {k: STD.STAIR[k]["width_min_m"]["value"] for k in ("dwelling", "general")})

    def test_the_page_titles_every_stair_finding(self):
        source = (ROOT / "public/app/core/residential-program.mjs").read_text(encoding="utf-8")
        names = dict(re.findall(r"^\s*([A-Z_]+): '([^']+)'", source, re.M))
        for code in ("STAIR_ROOM_SHORT", "STAIR_DOOR_ON_FLIGHT", "STAIR_FIT", "STAIR_FLIGHT_FITTED",
                     "STAIR_FLIGHT_DISCONTINUOUS", "STAIR_MAIN_WIDTH", "STAIR_SHUT"):
            self.assertTrue(re.search(r"[؀-ۿ]", names.get(code, "")), code)


if __name__ == "__main__":
    unittest.main()
