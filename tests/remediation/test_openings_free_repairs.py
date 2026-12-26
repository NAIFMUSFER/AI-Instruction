"""Openings a reply got wrong in ways a rule can read are put right for free (G-103).

Live, 2026-12-04, «إطلاق2-شقق-ج» (quick generation, job 1a4ee46b): every room had its
openings, 37 findings were left, the corrective requests ran out and the plan was
discarded after 12 requests. A paid resume ended the same way. What the checkpoint held:

- the upper storey's reply had written every north door on «S» and every south door on
  «N», so no room of the storey was reached from the stair (22 findings);
- the lift, the 25th room of each storey, had been asked alone and came back with no
  door, though the stair held its half of their doorway (2 findings, 2 «no door»);
- doors of the ground flat drawn in one room only (9 findings);
- a bathroom with two doors 3 cm apart on one wall and none onto its corridor (2, and
  one note that names no room and so sends every request of the building again).

None of it needed a request: the same plan, read by the rules below, has no finding.
"""
import copy
import json
import math
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "remediation"))
import acs_residential_access as A  # noqa: E402
import acs_plot_rules as P  # noqa: E402
import acs_residential_generation as G  # noqa: E402
import acs_understand as U  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402
from test_plot_rules import program  # noqa: E402
from test_workspace_recovery import apartment_fixture  # noqa: E402

ROWS = (ROOT / "tests/remediation/fixtures/launch_round2/job_1a4ee46b_openings.rows").read_text(encoding="utf-8")
GROUND, UPPER = "residential_2_ground", "residential_2"


def live():
    """The plan of job 1a4ee46b as its checkpoint held it."""
    floors = {GROUND: {"rooms": []}, UPPER: {"rooms": []}}
    for line in ROWS.splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        template, rid, role, unit, core, rect, doors, windows = line.split("|")
        room = {"id": rid, "name": rid, "role": role, "rect": [float(v) for v in rect.split()],
                "walls": ["N", "S", "E", "W"], "doors": [], "windows": [], "points": []}
        if unit:
            room["unit_id"] = unit
        if core:
            room["core_id"] = core
        for text in filter(None, doors.split(";")):
            edge, offset, width, height, material = text.split(",")
            room["doors"].append({"edge": edge, "offset": float(offset), "width": float(width),
                                  "height": float(height), "material": material})
        for text in filter(None, windows.split(";")):
            edge, offset, width, height, sill = text.split(",")
            room["windows"].append({"edge": edge, "offset": float(offset), "width": float(width),
                                    "height": float(height), "sill": float(sill)})
        floors[template]["rooms"].append(room)
    return {"site": {"w": 20, "d": 25}, "floor_height": 3.2, "wall_h": 3.0, "wall_t": 0.2,
            "levels": [{"id": "L0", "name": "L0", "index": 0, "template": GROUND},
                       {"id": "L1", "name": "L1", "index": 1, "template": UPPER},
                       {"id": "L2", "name": "L2", "index": 2, "template": UPPER}],
            "floors": floors, "meta": {}}


def plot():
    """The plot of the live job: 20 × 25 m, the street on the south, no parking on the plot."""
    return S.plot_rules({"plot": {"streets": ["S"], "parking": {"placement": "none"}}, "brief": "عمارة سكنية",
                         "requirements": program(beds=3, baths=3, majlis=0), "option": "A", "program": None})


def as_planned():
    """The plot rules the live job was planned and checked with (before live QA
    2026-12-10, H1): the buildable envelope on the walls' centrelines, no outer-face
    box. A version or checkpoint keeps the rules it was made with."""
    rules = dict(plot())
    rules["envelope"] = rules.pop("envelope_faces")
    rules.pop("envelope_wall_t")
    return rules


def room(model, template, rid):
    return next(r for r in model["floors"][template]["rooms"] if r["id"] == template + "_" + rid)


def hard(found):
    """FB-14 (D1-31): the live flats' bedrooms behind a bathroom or another bedroom go to the
    review; these tests are about rooms the doors do not reach at all."""
    return [i for i in found if not (i.get("via_room") or i.get("via_wet"))]


def cut(model):
    return {(i["room_ref"][0], i["room_ref"][1]) for i in hard(A.issues(model)) if i.get("room_ref")}


def reread(model):
    return {template: [G._reread_sides(rooms, floor["rooms"]) for _, rooms in G.detail_groups(floor["rooms"])]
            for template, floor in model["floors"].items()}


class RoomGroups(unittest.TestCase):
    def test_no_room_is_asked_alone(self):
        rooms = list(range(25))
        self.assertEqual([(offset, len(group)) for offset, group in G.detail_groups(rooms)], [(0, 13), (13, 12)])
        self.assertEqual([(o, len(g)) for o, g in G.detail_groups(list(range(49)))], [(0, 17), (17, 17), (34, 15)])

    def test_a_storey_of_up_to_24_rooms_is_one_request_as_before(self):
        for count in (1, 12, 24):
            self.assertEqual([(o, len(g)) for o, g in G.detail_groups(list(range(count)))], [(0, count)])
        self.assertEqual([(o, len(g)) for o, g in G.detail_groups(list(range(48)))], [(0, 24), (24, 24)])
        self.assertEqual(G.detail_groups([]), [])

    def test_the_requests_stay_as_few_as_24_rooms_each_allow(self):
        for count in range(1, 300):
            groups = G.detail_groups(list(range(count)))
            self.assertEqual(len(groups), math.ceil(count / 24), count)
            self.assertLessEqual(max(len(g) for _, g in groups), 24, count)
            self.assertEqual([r for _, g in groups for r in g], list(range(count)))
        model = live()
        self.assertEqual(G._detail_calls(model), 4)


class TheLivePlan(unittest.TestCase):
    def test_as_saved_it_left_35_findings(self):
        # 37 before 25 December 2026, when flats asked the two halves of a door to meet to the
        # last bit; one door drawn a few centimetres apart is read as one in every building.
        found = hard(A.detail_issues(live()))
        self.assertEqual(len(found), 35)
        self.assertEqual(len([i for i in found if i.get("room_ref", [None])[0] == UPPER]), 24)
        self.assertIn((GROUND, GROUND + "_elevator"), cut(live()))
        self.assertIn((UPPER, UPPER + "_elevator"), cut(live()))

    def test_read_by_the_free_rules_it_has_none(self):
        model = live()
        reread(model)
        G._match_doors(model)
        self.assertEqual(G._single_doors(model), 1)
        self.assertEqual(G._twin_doors(model, None), 6)
        self.assertTrue(G._reach_doors(model, None, None))
        self.assertEqual(hard(A.detail_issues(model)), [])
        # Nothing more to do on a plan whose rooms are all reached.
        again = copy.deepcopy(model)
        self.assertEqual((G._single_doors(again), G._twin_doors(again, None), G._reach_doors(again, None, None)),
                         (0, 0, False))
        self.assertEqual(again, model)


class SidesReadTheOtherWay(unittest.TestCase):
    def test_the_upper_reply_is_reread_and_the_ground_reply_is_not(self):
        model = live()
        before = copy.deepcopy(model)
        self.assertEqual(reread(model), {GROUND: [[], []], UPPER: [[("N", "S")], [("N", "S")]]})
        self.assertEqual(model["floors"][GROUND], before["floors"][GROUND])
        # The flat's corridor now opens onto its entrance hall, the landing onto the stair.
        self.assertTrue(A.shared(room(model, UPPER, "apartment_1_corridor_1"), room(model, UPPER, "apartment_1_entrance"), True))
        self.assertTrue(A.shared(room(model, UPPER, "landing"), room(model, UPPER, "stairs"), True))
        self.assertTrue(A.shared(room(model, UPPER, "apartment_2_kitchen_1"), room(model, UPPER, "apartment_2_living_1"), True))
        self.assertEqual(cut(model) - {(UPPER, UPPER + "_elevator"), (UPPER, UPPER + "_apartment_1_living_1")},
                         {c for c in cut(model) if c[0] == GROUND})

    def test_windows_move_with_the_doors_and_no_offset_changes(self):
        model = live()
        before = copy.deepcopy(model)
        reread(model)
        bathroom, was = room(model, UPPER, "apartment_1_bathroom_2"), room(before, UPPER, "apartment_1_bathroom_2")
        self.assertEqual((was["windows"][0]["edge"], bathroom["windows"][0]["edge"]), ("S", "N"))
        for now, then in zip(model["floors"][UPPER]["rooms"], before["floors"][UPPER]["rooms"]):
            for kind in ("doors", "windows"):
                self.assertEqual([dict(o, edge=None) for o in now[kind]], [dict(o, edge=None) for o in then[kind]])
                self.assertEqual([o["edge"] for o in now[kind]],
                                 [{"N": "S", "S": "N"}.get(o["edge"], o["edge"]) for o in then[kind]])

    def test_one_doorway_that_meets_as_written_keeps_the_reply_as_it_is(self):
        model = live()
        corridor, hall = room(model, UPPER, "apartment_1_corridor_1"), room(model, UPPER, "apartment_1_entrance")
        next(d for d in corridor["doors"] if d["edge"] == "N")["edge"] = "S"
        next(d for d in hall["doors"] if d["edge"] == "S")["edge"] = "N"
        self.assertTrue(A.shared(corridor, hall, True))
        before = copy.deepcopy(model)
        # Each reply is judged by its own doorways: the two rooms are in the first one.
        self.assertEqual(reread(model)[UPPER], [[], [("N", "S")]])
        first = len(G.detail_groups(model["floors"][UPPER]["rooms"])[0][1])
        self.assertEqual(model["floors"][UPPER]["rooms"][:first], before["floors"][UPPER]["rooms"][:first])

    def test_a_single_doorway_gained_is_not_enough(self):
        rooms = [{"id": "a", "role": "bedroom", "rect": [0, 0, 4, 4], "doors": [dict(DOOR, edge="N", offset=2)], "windows": []},
                 {"id": "b", "role": "corridor", "rect": [0, 4, 4, 2], "doors": [dict(DOOR, edge="S", offset=2)], "windows": []}]
        before = copy.deepcopy(rooms)
        self.assertEqual(G._reread_sides(rooms, rooms), [])
        self.assertEqual(rooms, before)

    def test_the_openings_stage_rereads_each_reply(self):
        # The live openings come back as they did: four requests, no corrective one, no finding.
        drawn = live()
        plan = copy.deepcopy(drawn)
        for floor in plan["floors"].values():
            for item in floor["rooms"]:
                for key in ("doors", "windows", "points"):
                    item.pop(key)
        answers = {r["id"]: r for f in drawn["floors"].values() for r in f["rooms"]}
        asked = []

        def provider(text, **kw):
            context = json.loads(text)
            asked.append((context["target_template"], len(context["requested_ids"]), "findings_to_correct" in context))
            return json.dumps({"rooms": [{"id": i, **{k: answers[i][k] for k in ("doors", "windows", "points")}}
                                         for i in context["requested_ids"]]}, ensure_ascii=False)

        with patch.object(U, "call_llm", side_effect=provider):
            out = G.detail(plan, "عمارة", {"used": 0, "limit": 12}, requirements=[])
        self.assertEqual(asked, [(GROUND, 13, False), (GROUND, 12, False), (UPPER, 13, False), (UPPER, 12, False)])
        self.assertEqual(hard(A.detail_issues(out)), [])
        self.assertTrue(any("بلا مدخل" in line for line in out["meta"]["assumptions"]))


    def test_a_resume_of_the_live_checkpoint_asks_for_nothing(self):
        # The checkpoint as it was saved: openings on every room, the requests named by
        # groups of 24 («…:0», «…:24»). The resume cures it with no request at all.
        model = live()
        old = [t + ":" + str(i) for t in (GROUND, UPPER) for i in (0, 24)]
        saved = []
        with patch.object(U, "call_llm") as paid, patch.object(G, "emit", side_effect=lambda *a, **k: saved.append(a[1])):
            out = G.detail(model, "عمارة", {"used": 12, "limit": 20}, done=old, requirements=[], plot=as_planned())
        self.assertEqual(paid.call_count, 0)
        self.assertEqual(hard(A.detail_issues(out)), [])
        self.assertEqual(P.opening_findings(out, as_planned()), [])
        # H1: its flats' outer walls stand on the 2 m side lines, so under today's rules
        # (measured to the wall's outer face) their side windows are 1.9 m from the neighbour.
        close = {i["code"] for i in P.opening_findings(out, plot())}
        self.assertEqual(close, {"PLOT_WINDOW_TOO_CLOSE"})
        self.assertEqual(saved[-1]["done"], sorted(t + ":" + str(i) for t in (GROUND, UPPER) for i in (0, 13)))

    def test_a_storey_half_asked_before_the_change_is_asked_for_the_rest(self):
        # Only the first old request of the upper storey was done: its second group is asked.
        drawn = live()
        reread(drawn)
        answers = {r["id"]: r for r in drawn["floors"][UPPER]["rooms"]}
        model = live()
        asked = []

        def provider(text, **kw):
            context = json.loads(text)
            asked.append((context["target_template"], context["requested_ids"][0]))
            return json.dumps({"rooms": [{"id": i, **{k: answers[i][k] for k in ("doors", "windows", "points")}}
                                         for i in context["requested_ids"]]}, ensure_ascii=False)

        with patch.object(U, "call_llm", side_effect=provider):
            out = G.detail(model, "عمارة", {"used": 0, "limit": 12},
                           done=[GROUND + ":0", GROUND + ":24", UPPER + ":0"], requirements=[])
        self.assertEqual(asked, [(UPPER, UPPER + "_apartment_2_bedroom_2")])
        self.assertEqual(hard(A.detail_issues(out)), [])


DOOR = {"width": 0.9, "height": 2.1, "material": "wood"}


class OneOfTwoDoors(unittest.TestCase):
    def test_the_copy_goes_and_the_bedrooms_doorway_stays(self):
        model = live()
        bathroom = room(model, GROUND, "apartment_1_bathroom_1")
        self.assertEqual([(d["edge"], d["offset"], d["width"]) for d in bathroom["doors"]],
                         [("W", 2.35, 0.8), ("W", 2.38, 0.9)])
        self.assertEqual(G._single_doors(model), 1)
        self.assertEqual([(d["edge"], d["offset"], d["width"]) for d in bathroom["doors"]], [("W", 2.38, 0.9)])
        self.assertTrue(A.shared(bathroom, room(model, GROUND, "apartment_1_bedroom_1"), True))
        self.assertFalse(any("متراكبتان" in i["message"] for i in A.detail_issues(model)))

    def test_two_doors_with_no_door_across_are_left_to_the_corrective_call(self):
        model = live()
        room(model, GROUND, "apartment_1_bedroom_1")["doors"] = []
        before = copy.deepcopy(model)
        self.assertEqual(G._single_doors(model), 0)
        self.assertEqual(model, before)


class TheOtherHalf(unittest.TestCase):
    def test_the_lift_gets_the_stairs_door_on_both_storeys(self):
        model = live()
        reread(model)
        self.assertEqual(G._twin_doors(model, None), 6)
        for template in (GROUND, UPPER):
            lift, stair = room(model, template, "elevator"), room(model, template, "stairs")
            self.assertEqual([d["edge"] for d in lift["doors"]], ["S"])
            self.assertTrue(A.shared(lift, stair, True))
            self.assertNotIn((template, template + "_elevator"), cut(model))

    def test_both_halves_stand_at_one_centre(self):
        model = live()
        reread(model)
        G._twin_doors(model, None)
        bedroom, corridor = room(model, GROUND, "apartment_1_bedroom_3"), room(model, GROUND, "apartment_1_corridor_1")
        own = next(d for d in bedroom["doors"] if d["edge"] == "E")
        twin = next(d for d in corridor["doors"] if d["edge"] == "W" and abs(corridor["rect"][1] + d["offset"] - 7.7) < 1e-6)
        self.assertEqual(bedroom["rect"][1] + own["offset"], corridor["rect"][1] + twin["offset"])
        self.assertEqual({k: twin[k] for k in DOOR}, {k: own[k] for k in DOOR})

    def test_a_door_between_two_rooms_already_reached_gets_no_twin(self):
        # The ground corridor's stray door at 15.9 m lies on the stair's wall; both are reached.
        model = live()
        reread(model)
        G._twin_doors(model, None)
        self.assertEqual([d["edge"] for d in room(model, GROUND, "stairs")["doors"]], ["S", "N"])

    def test_a_plan_whose_rooms_are_all_reached_is_not_touched(self):
        model, rows = apartment_fixture()
        self.assertEqual(cut(model), set())
        hall = next(r for f in model["floors"].values() for r in f["rooms"] if r.get("doors"))
        hall["doors"].append(dict(DOOR, edge=hall["doors"][0]["edge"], offset=hall["doors"][0]["offset"]))
        before = copy.deepcopy(model)
        self.assertEqual(G._twin_doors(model, None), 0)
        self.assertEqual(model, before)


class AWayIn(unittest.TestCase):
    def ready(self):
        model = live()
        reread(model)
        G._single_doors(model)
        G._twin_doors(model, None)
        return model

    def test_the_bathroom_is_opened_onto_its_flats_corridor(self):
        model = self.ready()
        bathroom, corridor = room(model, GROUND, "apartment_1_bathroom_1"), room(model, GROUND, "apartment_1_corridor_1")
        self.assertEqual(cut(model), {(GROUND, bathroom["id"]), (GROUND, GROUND + "_apartment_1_bedroom_1")})
        self.assertTrue(G._reach_doors(model, None, None))
        door = bathroom["doors"][-1]
        twin = corridor["doors"][-1]
        self.assertEqual((door["edge"], door["width"], twin["edge"], twin["width"]), ("E", 0.8, "W", 0.8))
        # The middle of the wall the two share (9.5 to 14.2 m), in both rooms.
        self.assertAlmostEqual(bathroom["rect"][1] + door["offset"], 11.85, places=6)
        self.assertEqual(bathroom["rect"][1] + door["offset"], corridor["rect"][1] + twin["offset"])
        self.assertEqual(cut(model), set())
        self.assertEqual(model["meta"]["assumptions"],
                         ["أُضيف باب إلى «" + bathroom["name"][:40] + "» من «" + corridor["name"][:40]
                          + "» لأن الفتحات المقترحة تركتها بلا مدخل؛ راجع موقعه."])

    def test_a_room_that_touches_no_circulation_is_left_to_the_layout(self):
        # The master bedroom touches its bathroom and two bedrooms only: no free door.
        model = self.ready()
        G._reach_doors(model, None, None)
        bedroom, bathroom = room(model, GROUND, "apartment_1_bedroom_1"), room(model, GROUND, "apartment_1_bathroom_1")
        bedroom["doors"] = []
        bathroom["doors"] = [d for d in bathroom["doors"] if d["edge"] != "W"]
        before = copy.deepcopy(model)
        self.assertFalse(G._reach_doors(model, None, None))
        self.assertEqual(model, before)
        self.assertEqual(cut(model), {(GROUND, bedroom["id"])})

    def test_a_flat_no_room_of_which_is_reached_gets_its_door_on_the_landing(self):
        model = self.ready()
        G._reach_doors(model, None, None)
        hall, landing = room(model, UPPER, "apartment_1_entrance"), room(model, UPPER, "landing")
        hall["doors"] = [d for d in hall["doors"] if d["edge"] != "E"]
        landing["doors"] = [d for d in landing["doors"] if d["edge"] != "W"]
        self.assertEqual(len([c for c in cut(model) if "_apartment_1_" in c[1]]), 11)
        self.assertTrue(G._reach_doors(model, None, None))
        self.assertEqual((hall["doors"][-1]["edge"], hall["doors"][-1]["width"]), ("E", 1.0))
        self.assertTrue(A.shared(hall, landing, True))
        self.assertEqual(cut(model), set())

    def test_a_bathroom_whose_corridor_wall_is_taken_opens_onto_a_reached_bedroom(self):
        model = self.ready()
        bathroom = room(model, GROUND, "apartment_1_bathroom_1")
        bathroom["windows"] = [{"edge": "E", "offset": 2.35, "width": 4.4, "height": 1.0, "sill": 1.2}]
        self.assertTrue(G._reach_doors(model, None, None))
        self.assertEqual((bathroom["doors"][-1]["edge"], bathroom["doors"][-1]["width"]), ("N", 0.8))
        self.assertTrue(A.shared(bathroom, room(model, GROUND, "apartment_1_bedroom_3"), True))
        self.assertEqual(cut(model), set())

    def test_a_wall_with_no_clear_place_gets_no_door(self):
        # Openings fill the bathroom's walls to the corridor and to the bedroom north of it.
        model = self.ready()
        bathroom = room(model, GROUND, "apartment_1_bathroom_1")
        bathroom["windows"] = [{"edge": "E", "offset": 2.35, "width": 4.4, "height": 1.0, "sill": 1.2},
                               {"edge": "N", "offset": 0.75, "width": 1.3, "height": 1.0, "sill": 1.2}]
        before = copy.deepcopy(model)
        self.assertFalse(G._reach_doors(model, None, None))
        self.assertEqual(model, before)

    def test_one_dwelling_is_left_as_it_is(self):
        model = self.ready()
        before = copy.deepcopy(model)
        self.assertFalse(G._reach_doors(model, None, A.SINGLE_DWELLING))
        self.assertEqual(model, before)


class ADoorOntoTheAir(unittest.TestCase):
    def ready(self):
        model = live()
        reread(model)
        G._single_doors(model)
        G._twin_doors(model, None)
        G._reach_doors(model, None, None)
        return model

    def void(self, model):
        return [i["room_ref"][1] for i in P.opening_findings(model, plot()) if i["code"] == "PLOT_UPPER_EXTERIOR_DOOR"]

    def test_the_upper_living_rooms_stray_door_goes_and_its_doorway_stays(self):
        # Its door to the kitchen was written 1.8 m along the wall, past the kitchen's corner.
        model = self.ready()
        living, kitchen = room(model, UPPER, "apartment_1_living_1"), room(model, UPPER, "apartment_1_kitchen_1")
        self.assertEqual([(d["edge"], d["offset"]) for d in living["doors"]], [("N", 1.7), ("N", 3.5)])
        self.assertEqual(self.void(model), [living["id"]])
        self.assertEqual(G._void_doors(model, plot(), None), 1)
        self.assertEqual([(d["edge"], d["offset"]) for d in living["doors"]], [("N", 3.5)])
        self.assertTrue(A.shared(living, kitchen, True))
        self.assertEqual(self.void(model), [])
        self.assertEqual(hard(A.detail_issues(model)), [])
        self.assertEqual(model["meta"]["assumptions"][-1],
                         "حُذف باب في دور علوي كان يفتح على الفراغ من «" + living["name"][:40] + "»؛ للغرفة مدخلها الآخر."
                         " وإن أردته مدخلًا من شارع فاطلب في تعديل مكتوب: «أضف بهو مدخل في الدور الأول بابه على الشارع».")
        self.assertEqual(G._void_doors(model, plot(), None), 0)

    def test_a_room_whose_only_door_it_is_keeps_it(self):
        model = self.ready()
        living, kitchen = room(model, UPPER, "apartment_1_living_1"), room(model, UPPER, "apartment_1_kitchen_1")
        living["doors"] = [d for d in living["doors"] if d["offset"] == 1.7]
        kitchen["doors"] = [d for d in kitchen["doors"] if d["edge"] != "S"]
        before = copy.deepcopy(model)
        self.assertEqual(G._void_doors(model, plot(), None), 0)
        self.assertEqual(model, before)
        self.assertEqual(self.void(model), [living["id"]])

    def test_without_plot_rules_the_door_goes_too(self):
        # The review stops every plan on such a door since 25 Dec 2026, plot rules or none.
        model = self.ready()
        self.assertEqual(G._void_doors(model, None, None), 1)
        self.assertEqual(self.void(model), [])


class ARoomOffItsPlaceBuysNoOpenings(unittest.TestCase):
    """25 Dec 2026: a stair off the storey below, or an upper room over nothing, asked for every
    room's openings a second time, and no door or window can move a room."""
    def asked(self, change):
        sys.path.insert(0, str(ROOT / "tools"))
        import review_plans as RP
        model = RP.flats()
        change(model, RP.rooms(model, "ground"), RP.rooms(model, "upper"))
        rooms = [r for f in model["floors"].values() for r in f["rooms"]]

        def reply(text, **_):
            wanted = json.loads(text)["requested_ids"]
            return json.dumps({"rooms": [{"id": r["id"], **{k: r.get(k) or [] for k in ("doors", "windows", "points")}}
                                         for r in copy.deepcopy(rooms) if r["id"] in wanted]})

        with patch.object(U, "call_llm", side_effect=reply) as paid:
            G.detail(model, "عمارة", {"used": 0, "limit": 12}, requirements=[], keep_unresolved=True)
        return paid.call_count, model

    def test_only_what_openings_can_cure_is_asked_again(self):
        from acs_validate import position_findings, validate_building
        first, _ = self.asked(lambda *_: None)
        for change, word in ((lambda m, ground, upper: upper["u_stair"].update(rect=[6.5, .5, 3, 5.5]), "ليس فوق موضعه"),
                             (lambda m, ground, upper: m["floors"]["ground"]["rooms"].remove(ground["g_b_kitchen"]), "معلّق")):
            calls, model = self.asked(change)
            told = position_findings(model)
            self.assertTrue(told and all(word in line for line in told), told)
            self.assertLessEqual(set(told), set(validate_building(model)[0]))
            self.assertEqual(calls, first)

    def test_what_openings_can_cure_is_still_asked_beside_it(self):
        first, _ = self.asked(lambda *_: None)
        def both(model, ground, upper):
            upper["u_stair"]["rect"] = [6.5, .5, 3, 5.5]
            door = upper["u_a_bed"]["doors"][0]
            upper["u_a_bed"]["windows"] = [{"edge": door["edge"], "offset": door["offset"], "width": 1.0, "height": 1.2, "sill": .9}]
        self.assertGreater(self.asked(both)[0], first)


class APlanIsNotDiscarded(unittest.TestCase):
    def flawed(self):
        """Every room with its openings, and a window laid over one bedroom door."""
        model = live()
        reread(model)
        G._single_doors(model)
        G._twin_doors(model, None)
        G._reach_doors(model, None, None)
        G._void_doors(model, None, None)
        bedroom = room(model, UPPER, "apartment_2_bedroom_3")
        door = bedroom["doors"][0]
        bedroom["windows"] = [{"edge": door["edge"], "offset": door["offset"], "width": 1.0, "height": 1.2, "sill": 0.9}]
        return model

    def done(self, model):
        return [t + ":" + str(o) for t, f in model["floors"].items() for o, _ in G.detail_groups(f["rooms"])]

    def test_a_corrective_reply_that_cannot_be_read_changes_nothing(self):
        model = self.flawed()
        before = copy.deepcopy(model["floors"])
        with patch.object(U, "call_llm", return_value='{"rooms": []}') as paid:
            kept = G.detail(model, "عمارة", {"used": 0, "limit": 12}, done=self.done(model), requirements=[],
                            keep_unresolved=True)
        self.assertEqual(paid.call_count, 1, "the first unreadable reply ends the correction")
        self.assertEqual(kept["floors"], before)

    def test_what_is_left_still_fails_the_stage_and_says_the_openings_are_drawn(self):
        model = self.flawed()
        with patch.object(U, "call_llm", return_value='{"rooms": []}'):
            with self.assertRaises(PlanError) as failed:
                G.detail(model, "عمارة", {"used": 0, "limit": 12}, done=self.done(model), requirements=[])
        self.assertEqual(failed.exception.code, "PLAN_DETAIL_INCOMPLETE")
        self.assertTrue(failed.exception.openings_drawn)

    def test_with_no_computed_plan_to_fall_back_on_the_drawn_plan_is_kept_as_a_draft(self):
        b, rows = apartment_fixture()
        def drawn_then_held(building, *args, **kwargs):
            # The openings stage writes into the plan it was given, then fails its last check.
            building.setdefault("meta", {}).setdefault("assumptions", []).append("فتحات مرسومة")
            failed = PlanError("PLAN_DETAIL_INCOMPLETE", "bad")
            failed.openings_drawn = True
            raise failed

        with patch("acs_residential_generation.detail", side_effect=drawn_then_held), \
                patch("acs_residential_layout.propose", return_value=None):
            result = S.generate_plan_candidate("عمارة بدرج ومصعد", rows, "A", 6, {"kind": "layout", "building": b},
                                               used_calls=2)
        self.assertEqual(result["stage"], "PLAN_DRAFT")
        self.assertEqual(result["provider_calls"], 2)
        self.assertNotIn("acs_layout_method", result["building"]["meta"])
        self.assertIn("فتحات مرسومة", result["building"]["meta"]["assumptions"])

    def test_a_plan_whose_rooms_are_not_all_opened_still_fails(self):
        b, rows = apartment_fixture()
        with patch("acs_residential_generation.detail", side_effect=PlanError("PLAN_DETAIL_INCOMPLETE", "bad")), \
                patch("acs_residential_layout.propose", return_value=None):
            with self.assertRaises(PlanError) as failed:
                S.generate_plan_candidate("عمارة بدرج ومصعد", rows, "A", 6, {"kind": "layout", "building": b},
                                          used_calls=2)
        self.assertEqual(failed.exception.code, "PLAN_DETAIL_INCOMPLETE")

    def test_a_computed_plan_that_fits_is_still_preferred(self):
        b, rows = apartment_fixture()
        drawn = PlanError("PLAN_DETAIL_INCOMPLETE", "bad")
        drawn.openings_drawn = True
        with patch("acs_residential_generation.detail", side_effect=drawn):
            result = S.generate_plan_candidate("عمارة بدرج ومصعد", rows, "A", 6, {"kind": "layout", "building": b},
                                               used_calls=2)
        self.assertEqual(result["building"]["meta"]["acs_layout_method"], "bounded_rectangular_fallback_v1")


if __name__ == "__main__":
    unittest.main()
