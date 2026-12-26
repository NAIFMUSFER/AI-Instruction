"""What approval now waits for (engineering review 2026-12-01, #2, #7 and #10).

#2  A design the independent grader rejected, or did not finish, was approvable:
    the warning was a line of its assumptions. Approval now needs the owner's
    acknowledgement, checked by the server: «أعتمد رغم رفض المراجع الآلي» with the
    reasons listed, or «لم يكتمل التحقق الآلي».
#7  A bedroom, living room or majlis with no exterior window, and a habitable room
    narrower than 2.10 m, block until the owner accepts that room; a kitchen or
    dining room without a window is a note.
#10 A designer door written on one room only is registered on the room behind it
    at import; the access check runs for every building, through its doors as drawn.
"""
import base64
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import acs_agent_designer as D  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
import acs_residential_access as A  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_geometry_contract import ADMIN_ROLES, INDUSTRIAL_TYPES  # noqa: E402
from acs_plan_bridge import admit_bound_chat_edit_candidate, existing_geometry_verifier  # noqa: E402
from acs_plan_persisted_commands import execute_persisted_plan_command  # noqa: E402
from acs_plan_review import PlanError, PlanWorkspace  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402
from designer_fake_api import VILLA  # noqa: E402

PROJECT = "11111111-1111-4111-8111-111111111111"
ACTOR = "22222222-2222-4222-8222-222222222222"
JOB = "33333333-3333-4333-8333-333333333333"
FIXTURES = HERE / "fixtures" / "brief_check"
PILOT_BRIEF = "فيلا دورين وملحق علوي"


class Store:
    def __init__(self):
        self.temp = tempfile.TemporaryDirectory()
        db = SQLitePlanStore(Path(self.temp.name) / "p.sqlite3")
        db.create_project(PROJECT, owner_id=ACTOR)
        self.store = SQLitePlanStoreAdapter(db)

    def admit(self, building, brief=PILOT_BRIEF):
        row = {"id": JOB, "expected_head": None, "resume_command": {"brief": brief, "action": "design"}}
        return DW.admit(self.store, PROJECT, ACTOR, row, building)

    def approve(self, rid, **extra):
        return execute_persisted_plan_command(self.store, PROJECT, dict(
            {"action": "approve", "expected_head": rid, "confirmed": True, "acknowledge_concept_only": True}, **extra),
            actor_id=ACTOR, verifier=S.existing_geometry_verifier)


def pilot(why=None, outcomes=()):
    """The pilot villa as the designer import saves it, with the grader's verdict."""
    building = D.normalise_building(json.loads(VILLA))
    if why is not None:
        building["meta"]["assumptions"] = [DW.UNCONFIRMED[why]] + building["meta"].get("assumptions", [])
        building["meta"][DW.GRADER_KEY] = DW.grader_verdict(why, outcomes)
    return building


class GraderVerdict(unittest.TestCase):
    def setUp(self):
        self.held = Store()
        self.addCleanup(self.held.temp.cleanup)

    def test_a_rejected_design_needs_the_owners_acknowledgement_with_the_reasons(self):
        explanation = "Criterion 1: PASS\nCriterion 6: FAIL - bedroom 2 has no exterior window\n3. FAIL: sizes"
        rid = self.held.admit(pilot("rejected", [{"result": "failed", "explanation": explanation}]))
        view = S.view(self.held.store, PROJECT, ACTOR)
        self.assertTrue(view["authority"]["can_approve_concept"], view["review_findings"])
        self.assertEqual(view["authority"]["grader"]["verdict"], "rejected")
        self.assertEqual(view["authority"]["grader"]["reasons"],
                         [DW.RUBRIC_AR[6], DW.RUBRIC_AR[3]])
        for extra in ({}, {"acknowledge_grader_unfinished": True}, {"acknowledge_grader_rejected": "yes"}):
            with self.subTest(extra=extra):
                with self.assertRaises(PlanError) as refused:
                    self.held.approve(rid, **extra)
                self.assertEqual(refused.exception.code, "GRADER_REJECTION_ACKNOWLEDGEMENT_REQUIRED")
                self.assertIn(DW.RUBRIC_AR[6], str(refused.exception))
                self.assertIn("«أعتمد رغم رفض المراجع الآلي»", str(refused.exception))
        self.assertEqual(S.workspace(self.held.store, PROJECT, ACTOR).history()[-1]["state"], "DRAFT")
        approved = self.held.approve(rid, acknowledge_grader_rejected=True)
        self.assertEqual(approved["approval"]["grader_acknowledged"], "rejected")
        self.assertEqual(S.workspace(self.held.store, PROJECT, ACTOR).history()[-1]["state"], "APPROVED")

    def test_an_unfinished_check_needs_its_own_acknowledgement(self):
        rid = self.held.admit(pilot("budget"))
        self.assertEqual(S.view(self.held.store, PROJECT, ACTOR)["authority"]["grader"],
                         {"verdict": "unfinished", "why": "budget", "reasons": [DW.UNCONFIRMED["budget"]]})
        for extra in ({}, {"acknowledge_grader_rejected": True}):
            with self.assertRaises(PlanError) as refused:
                self.held.approve(rid, **extra)
            self.assertEqual(refused.exception.code, "GRADER_UNFINISHED_ACKNOWLEDGEMENT_REQUIRED")
            self.assertIn("«لم يكتمل التحقق الآلي»", str(refused.exception))
        self.assertEqual(self.held.approve(rid, acknowledge_grader_unfinished=True)["approval"]["grader_acknowledged"],
                         "unfinished")

    def test_a_design_the_grader_confirmed_needs_nothing_more(self):
        rid = self.held.admit(pilot())
        self.assertNotIn("grader", S.view(self.held.store, PROJECT, ACTOR)["authority"])
        self.assertNotIn("grader_acknowledged", self.held.approve(rid)["approval"])

    def test_a_design_saved_before_the_verdict_was_kept_is_read_from_its_assumptions(self):
        # The five designs of the review: four stopped at the budget, «Naifن» rejected.
        for why, verdict in (("budget", "unfinished"), ("stopped", "unfinished"), ("provider", "unfinished"),
                             ("rejected", "rejected"), ("max_iterations", "rejected")):
            legacy = {"meta": {"assumptions": [DW.UNCONFIRMED[why], "ارتفاع الدور 3.2 م"]}}
            self.assertEqual(DW.grader_state(legacy)["verdict"], verdict, why)
        self.assertIsNone(DW.grader_state({"meta": {"assumptions": ["ارتفاع الدور 3.2 م"]}}))

    def test_a_chat_edit_keeps_the_verdict(self):
        before = pilot("rejected")
        candidate = copy.deepcopy(before)
        candidate["meta"].pop(DW.GRADER_KEY)
        candidate["meta"]["assumptions"] = []
        self.assertEqual(DW.carry_grader(before, candidate)["meta"][DW.GRADER_KEY]["verdict"], "rejected")
        forged = copy.deepcopy(pilot())
        forged["meta"][DW.GRADER_KEY] = {"verdict": "rejected"}
        self.assertNotIn(DW.GRADER_KEY, DW.carry_grader(pilot(), forged)["meta"], "only the design's own verdict")


def villa_two_bedrooms():
    """A one-storey villa: an entrance hall, a living room, two bedrooms on its north wall."""
    def room(rid, role, name, rect, doors=(), windows=()):
        return {"id": rid, "role": role, "name": name, "rect": rect, "walls": ["N", "S", "E", "W"],
                "doors": [dict(d, height=2.1, material="wood") for d in doors],
                "windows": [dict(w, sill=0.9, height=1.4) for w in windows]}
    rooms = [
        room("hall", "entrance", "المدخل", [0, 4, 8, 2], doors=[{"edge": "N", "offset": 2, "width": 0.9},
                                                               {"edge": "N", "offset": 6, "width": 0.9},
                                                               {"edge": "S", "offset": 4, "width": 1.0},
                                                               {"edge": "W", "offset": 1, "width": 1.0}]),
        room("bed_1", "bedroom", "غرفة نوم 1", [0, 0, 4, 4], doors=[{"edge": "S", "offset": 2, "width": 0.9}],
             windows=[{"edge": "N", "offset": 2, "width": 1.2}]),
        room("bed_2", "bedroom", "غرفة نوم 2", [4, 0, 4, 4], doors=[{"edge": "S", "offset": 2, "width": 0.9}],
             windows=[{"edge": "N", "offset": 2, "width": 1.2}]),
        room("living", "living", "الصالة", [0, 6, 8, 4], doors=[{"edge": "N", "offset": 4, "width": 1.0}],
             windows=[{"edge": "S", "offset": 4, "width": 2.0}]),
    ]
    return {"site": {"w": 14, "d": 14}, "wall_t": 0.2, "wall_h": 3.0, "floor_height": 3.2,
            "levels": [{"id": "L0", "index": 0, "template": "g"}], "floors": {"g": {"rooms": rooms}},
            "meta": {"type": "villa"}}


def quality(model, accepted=frozenset(), transcription=False):
    blocking, notes = A.room_quality(model, accepted, transcription)
    return {(i["code"], i["room_ref"][1]) for i in blocking}, {(i["code"], i["room_ref"][1]) for i in notes}


class Rooms(unittest.TestCase):
    def test_a_bedroom_needs_a_window_on_an_outside_wall(self):
        model = villa_two_bedrooms()
        self.assertEqual(quality(model), (set(), set()))
        bed = model["floors"]["g"]["rooms"][2]
        bed["windows"] = []
        self.assertEqual(quality(model)[0], {("ROOM_NO_EXTERIOR_WINDOW", "bed_2")})
        bed["windows"] = [{"edge": "W", "offset": 2, "width": 1.2, "sill": 0.9, "height": 1.4}]   # onto bedroom 1
        self.assertEqual(quality(model)[0], {("ROOM_NO_EXTERIOR_WINDOW", "bed_2")})
        bed["windows"] = [{"edge": "E", "offset": 2, "width": 1.2, "sill": 0.9, "height": 1.4}]   # outside
        self.assertEqual(quality(model), (set(), set()))

    def test_a_window_onto_an_open_courtyard_looks_outdoors(self):
        model = villa_two_bedrooms()
        rooms = model["floors"]["g"]["rooms"]
        rooms[2]["windows"] = [{"edge": "E", "offset": 2, "width": 1.2, "sill": 0.9, "height": 1.4}]
        rooms.append({"id": "court", "role": "courtyard", "name": "الفناء", "rect": [8, 0, 4, 4],
                      "walls": ["N", "S", "E", "W"], "doors": [], "windows": []})
        self.assertEqual(quality(model)[0], set())
        rooms[-1]["role"] = "storage"
        self.assertEqual(quality(model)[0], {("ROOM_NO_EXTERIOR_WINDOW", "bed_2")})

    def test_kitchens_and_dining_rooms_without_one_are_notes(self):
        model = villa_two_bedrooms()
        model["floors"]["g"]["rooms"][3].update(role="kitchen", name="المطبخ", windows=[])
        self.assertEqual(quality(model), (set(), {("ROOM_NO_EXTERIOR_WINDOW", "living")}))

    def test_a_habitable_room_narrower_than_2_10_blocks(self):
        model = villa_two_bedrooms()
        model["floors"]["g"]["rooms"].append({"id": "maid", "role": "maid_room", "name": "غرفة خادمة",
                                              "rect": [8, 4, 3.65, 1.95], "walls": ["N", "S", "E", "W"],
                                              "doors": [], "windows": [{"edge": "E", "offset": 1, "width": 0.8}]})
        blocking, _ = A.room_quality(model)
        narrow = [i for i in blocking if i["code"] == "ROOM_TOO_NARROW"]
        self.assertEqual([i["room_ref"] for i in narrow], [["g", "maid"]])
        # Launch QA round 2 (P-101): «أقصر أضلاعه 2 م» of a room the plan and its PDF state
        # 3.35 × 1.80. The note states the side between the walls' faces, as they do.
        # B13: and the area, against the Saudi minimum it is below, with its source.
        self.assertIn("أقصر أضلاعه الصافية 1.75 م ومساحته الصافية 6.04 م²، أقل من الحد الأدنى لغرفة العاملة"
                      " المنزلية (عرض 2.1 م ومساحة 6.5 م²) في اشتراطات المباني السكنية، البند 4-1-5",
                      narrow[0]["message"])
        self.assertNotIn("1.95", narrow[0]["message"], "never the wall-centreline side, unnamed")
        self.assertEqual(narrow[0]["accept"], "أقبل غرفة ضيقة")
        # A room whose walls cannot be measured: its centreline side, named so.
        with patch("acs_room_dimensions.clear_room_size", side_effect=ValueError("walls")):
            text = next(i for i in A.room_quality(model)[0] if i["code"] == "ROOM_TOO_NARROW")["message"]
        self.assertIn("أقصر أضلاعه على محاور الجدران 1.95 م", text)

    def test_the_width_compared_with_the_minimum_is_the_clear_one(self):
        """Review 70: 2.1 m is a clear minimum, but the rule compared the centreline
        rectangle; a bedroom 2.29 m on its centrelines, 2.09 m between its wall faces,
        passed. The clear side is compared (the walls are 0.2 m: 0.2 m less)."""
        def with_maid(width, role="maid_room"):
            model = villa_two_bedrooms()
            model["floors"]["g"]["rooms"].append({"id": "maid", "role": role, "name": "غرفة خادمة",
                                                  "rect": [8, 4, 3.65, width], "walls": ["N", "S", "E", "W"],
                                                  "doors": [], "windows": [{"edge": "E", "offset": 1, "width": 0.8}]})
            return model
        for width, narrow in ((2.29, True), (2.2, True), (2.31, False), (2.5, False)):
            blocking, _ = A.room_quality(with_maid(width))
            found = [i for i in blocking if i["code"] == "ROOM_TOO_NARROW"]
            self.assertEqual(bool(found), narrow, width)
            if narrow:
                self.assertIn("أقصر أضلاعه الصافية %g م، أقل من الحد الأدنى لغرفة العاملة المنزلية (عرض 2.1 م)"
                              " في اشتراطات المباني السكنية، البند 4-1-5" % round(width - 0.2, 2),
                              found[0]["message"])
        # A service room's note (narrow_rooms) is measured the same way: a kitchen 1.75 m
        # on its centrelines is 1.55 m clear, under its 1.8 m (B13; 1.6 m before).
        kitchen = with_maid(1.75, "kitchen")
        notes = [i for i in A.narrow_rooms(kitchen) if i["room_ref"] == ["g", "maid"]]
        self.assertEqual(len(notes), 1)
        self.assertIn("أقصر أضلاعه الصافية 1.55 م، أقل من الحد الأدنى للمطبخ (عرض 1.8 م) في اشتراطات المباني"
                      " السكنية، البند 4-1-5", notes[0]["message"])
        self.assertEqual(A.narrow_rooms(with_maid(2.0, "kitchen")), [])
        # Walls that cannot be read: the centreline side, as before.
        with patch("acs_room_dimensions.clear_room_size", side_effect=ValueError("walls")):
            self.assertFalse([i for i in A.room_quality(with_maid(2.29))[0] if i["code"] == "ROOM_TOO_NARROW"])
        # The designer's sandbox has no acs_room_dimensions: its own check reads the same clear side.
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            for name, data in D.check_bundle():
                (Path(tmp) / name).write_bytes(data)
            (Path(tmp) / "building.json").write_text(json.dumps(with_maid(2.29)), encoding="utf-8")
            code = ("import json, acs_residential_access as A; b = json.load(open('building.json'));"
                    "print(json.dumps([i['message'] for i in A.room_quality(b)[0] if i['code'] == 'ROOM_TOO_NARROW']))")
            run = subprocess.run([sys.executable, "-I", "-c", "import sys; sys.path.insert(0, %r); " % tmp + code],
                                 capture_output=True, text=True, cwd=tmp)
            self.assertEqual(run.returncode, 0, run.stderr[-800:])
            self.assertEqual(len(json.loads(run.stdout)), 1, run.stdout)
            self.assertIn("أقصر أضلاعه الصافية 2.09 م", json.loads(run.stdout)[0])

    def test_the_owners_acceptance_and_his_own_drawing_are_notes(self):
        model = villa_two_bedrooms()
        model["floors"]["g"]["rooms"][2]["windows"] = []
        self.assertEqual(quality(model, {("ROOM_NO_EXTERIOR_WINDOW", "g", "bed_2")}),
                         (set(), {("ROOM_NO_EXTERIOR_WINDOW", "bed_2")}))
        self.assertEqual(quality(model, transcription=True), (set(), {("ROOM_NO_EXTERIOR_WINDOW", "bed_2")}))
        self.assertEqual(quality({"levels": [{"index": 0, "template": "g"}], "floors": {"g": {"rooms": [
            {"id": "office", "role": "office", "rect": [0, 0, 4, 1.5]}]}}}), (set(), set()),
            "a building nobody lives in is not read")

    def test_the_owner_accepts_one_room_in_the_review_and_it_travels_with_later_versions(self):
        held = Store()
        self.addCleanup(held.temp.cleanup)
        model = villa_two_bedrooms()
        model["floors"]["g"]["rooms"][2]["windows"] = []
        # The plan's own type names a villa (26 December 2026), and a villa is asked for a bathroom.
        model["floors"]["g"]["rooms"][0]["doors"].append({"edge": "E", "offset": 1, "width": 0.9, "height": 2.1, "material": "wood"})
        model["floors"]["g"]["rooms"].append({"id": "bath", "role": "bathroom", "name": "حمام", "rect": [8, 4, 3, 2], "walls": ["N", "S", "E", "W"],
                                              "doors": [{"edge": "W", "offset": 1, "width": 0.9, "height": 2.1, "material": "wood"}],
                                              "windows": [{"edge": "E", "offset": 1, "width": 0.6, "sill": 1.5, "height": 0.6}]})
        rid = held.admit(model, "مبنى سكني من دور واحد")
        view = S.view(held.store, PROJECT, ACTOR)
        finding = next(f for f in view["review_findings"] if f["code"] == "ROOM_NO_EXTERIOR_WINDOW")
        self.assertEqual((finding["room_ref"], finding["accept_room"]), (["g", "bed_2"], "أقبل غرفة بلا نافذة"))
        self.assertFalse(view["authority"]["can_approve_concept"])
        command = {"action": "accept_room_finding", "expected_head": rid, "room_ref": ["g", "bed_2"],
                   "code": "ROOM_NO_EXTERIOR_WINDOW"}
        with self.assertRaises(PlanError) as unconfirmed:
            S.accept_room_finding(held.store, PROJECT, ACTOR, command)
        self.assertEqual(unconfirmed.exception.code, "EXPLICIT_CONFIRMATION_REQUIRED")
        with self.assertRaises(PlanError) as wrong:
            S.accept_room_finding(held.store, PROJECT, ACTOR, dict(command, room_ref=["g", "bed_1"], confirmed=True))
        self.assertEqual(wrong.exception.code, "ROOM_FINDING_NOT_FOUND")
        head = S.accept_room_finding(held.store, PROJECT, ACTOR, dict(command, confirmed=True))["head"]
        ws = S.workspace(held.store, PROJECT, ACTOR)
        self.assertIn("قرار المالك في المراجعة: أقبل غرفة بلا نافذة: «غرفة نوم 2»", ws.get(head).brief)
        self.assertEqual(ws.get(head).model_hash, ws.get(rid).model_hash, "the design is unchanged")
        review = ws.review(head)
        self.assertTrue(review["can_approve"], review["issues"])
        self.assertIn(("ROOM_NO_EXTERIOR_WINDOW", ("g", "bed_2")),
                      {(a["code"], tuple(a["room_ref"])) for a in review["advisories"] if a.get("room_ref")})
        # A later version (here a room lock) carries the decision with its requirements.
        locked = ws.set_room_lock(("g", "bed_1"), locked=True, expected_head=head)
        self.assertTrue(ws.review(locked.id)["can_approve"])


def one_sided(industrial=False):
    """Two rooms behind a hall; each door is written on the hall's side only."""
    def room(rid, role, rect, walls=None, doors=()):
        out = {"id": rid, "role": role, "name": rid, "rect": rect, "doors": list(doors), "windows": []}
        if walls is not None:
            out["walls"] = walls
        return out
    door = lambda i, edge, offset: {"id": i, "edge": edge, "offset": offset, "width": 0.9, "height": 2.1,
                                    "material": "wood"}
    hall = room("hall", "lobby", [0, 3, 9, 2], ["N", "S", "E", "W"],
                [door("street", "S", 4.5), door("to_a", "N", 1.5), door("to_b", "N", 4.4)])
    rooms = [hall, room("office_a", "office", [0, 0, 3, 3], ["N", "S", "E", "W"]),
             room("store_b", "storage", [3, 0, 3, 3], ["N", "S", "E", "W"]),
             room("zone", "staging", [6, 0, 3, 3])]
    return {"site": {"w": 20, "d": 20}, "wall_t": 0.2, "wall_h": 3, "floor_height": 3.2,
            "levels": [{"id": "L0", "index": 0, "template": "g"}], "floors": {"g": {"rooms": rooms}},
            "meta": {"type": "warehouse" if industrial else "office"}}


class Doors(unittest.TestCase):
    def test_the_access_check_runs_for_every_building_through_its_doors_as_drawn(self):
        model = one_sided()
        self.assertFalse(A.scoped(model))
        self.assertEqual(A.issues(model), [], "was skipped: no bedroom with a unit_id")
        drawn = {i["room_ref"][1] for i in A.issues_as_drawn(model)}
        self.assertEqual(drawn, {"zone"}, "the two rooms behind one-sided doors are reached; the zone has no door")
        model["floors"]["g"]["rooms"][0]["doors"].append({"id": "to_z", "edge": "N", "offset": 7.5, "width": 0.9,
                                                          "height": 2.1, "material": "wood"})
        self.assertEqual(A.issues_as_drawn(model), [])
        # The verifier blocks a room nothing reaches.
        model["floors"]["g"]["rooms"][0]["doors"] = [d for d in model["floors"]["g"]["rooms"][0]["doors"]
                                                     if d["id"] != "to_b"]
        evidence = existing_geometry_verifier(model)
        self.assertEqual(evidence["scopes"]["topology"], "FAIL")
        self.assertIn("[g/store_b]", " ".join(i["message"] for i in evidence["issues"]))

    def test_open_sky_is_neither_a_locked_room_nor_an_upper_floor_route(self):
        for role in ("courtyard", "light_well"):
            model = one_sided()
            rooms = model["floors"]["g"]["rooms"]
            rooms[3]["role"] = role
            self.assertEqual(A.issues_as_drawn(model), [])
            import copy
            upper = copy.deepcopy(rooms)
            model["levels"].append({"id": "L1", "index": 1, "template": "f"})
            model["floors"]["f"] = {"rooms": upper}
            upper[0]["role"] = "stairs"
            upper[2]["role"] = role
            upper[0]["doors"].append({"id": "z", "edge": "N", "offset": 7.5,
                                      "width": .9, "height": 2.1})
            upper[3]["role"] = "storage"
            upper[3]["doors"] = [{"id": "store", "edge": "W", "offset": 1.5,
                                  "width": .9, "height": 2.1}]
            self.assertEqual(A.issues_as_drawn(model), [])
            upper[0]["doors"].pop()
            self.assertEqual([i["room_ref"] for i in A.issues_as_drawn(model)], [["f", "zone"]])
            rooms[3]["role"] = "bedroom"
            self.assertIn(["g", "zone"], [i["room_ref"] for i in A.issues_as_drawn(model)])

    def test_a_twin_a_few_centimetres_off_still_passes(self):
        model = one_sided()
        rooms = model["floors"]["g"]["rooms"]
        rooms[1]["doors"] = [{"id": "a_side", "edge": "S", "offset": 1.45, "width": 0.9, "height": 2.1}]
        rooms[0]["doors"].append({"id": "to_z", "edge": "N", "offset": 7.5, "width": 0.9, "height": 2.1})
        self.assertEqual(A.issues_as_drawn(model), [])
        rooms[1]["doors"][0]["offset"] = 1.2                          # 30 cm off: two openings, no passage
        rooms[0]["doors"] = [d for d in rooms[0]["doors"] if d["id"] != "to_a"] + [
            {"id": "to_a", "edge": "N", "offset": 1.8, "width": 0.6, "height": 2.1}]
        self.assertIn("office_a", {i["room_ref"][1] for i in A.issues_as_drawn(model)})

    def test_one_wide_opening_onto_two_parts_of_an_open_hall_is_a_way_in(self):
        # Live 2026-12-24, a hotel's basement: a row of cars opened 12.6 m wide onto the aisle and
        # its extension, two spaces with no wall there, and was told it had no way in.
        model = one_sided()
        hall, a, b, zone = model["floors"]["g"]["rooms"]
        hall.update(rect=[0, 3, 6, 2], walls=["S", "W"],
                    doors=[{"id": "street", "edge": "S", "offset": 3, "width": 0.9, "height": 2.1}])
        rest = {"id": "rest", "role": "garage", "name": "rest", "rect": [6, 3, 3, 2], "walls": ["S", "E"], "doors": []}
        row = dict(a, rect=[0, 0, 9, 3], role="garage",
                   doors=[{"id": "wide", "edge": "S", "offset": 4.6, "width": 8.7, "height": 2.4, "kind": "opening"}])
        model["floors"]["g"]["rooms"] = [hall, rest, row]
        self.assertEqual(A.issues_as_drawn(model), [])
        self.assertTrue(A.shared(row, hall, True) and A.shared(rest, row, True))
        # Between two walls the doors must still meet, and a slit is no way in.
        hall["walls"] = rest["walls"] = ["N", "S", "E", "W"]
        self.assertFalse(A.shared(row, hall, True))
        hall["walls"] = ["S", "W"]
        row["doors"][0].update(offset=7.3, width=3.5)                 # only 0.45 m of it is on the hall
        self.assertFalse(A.shared(row, hall, True))

    def test_nobody_walks_to_a_pipe_shaft_or_through_one(self):
        # Live 2026-12-24: the shaft's inspection hatch was asked to be a way in on every storey.
        model = one_sided()
        rooms = model["floors"]["g"]["rooms"]
        rooms[3].update(role="shaft", walls=["N", "S", "E", "W"],
                        doors=[{"id": "hatch", "edge": "W", "offset": 1.5, "width": 0.45, "height": 2.1}])
        self.assertEqual(A.issues_as_drawn(model), [])
        rooms[3]["role"] = "storage"
        self.assertEqual([i["room_ref"] for i in A.issues_as_drawn(model)], [["g", "zone"]])
        # What only the shaft opens onto is still cut off.
        rooms[3].update(role="shaft", doors=[{"id": "s", "edge": "S", "offset": 1.5, "width": 0.9, "height": 2.1},
                                             {"id": "w", "edge": "W", "offset": 1.5, "width": 0.9, "height": 2.1}])
        rooms[0]["doors"] = [d for d in rooms[0]["doors"] if d["id"] != "to_b"] + [
            {"id": "to_z", "edge": "N", "offset": 7.5, "width": 0.9, "height": 2.1}]
        rooms[2]["doors"] = [{"id": "e", "edge": "E", "offset": 1.5, "width": 0.9, "height": 2.1}]
        self.assertEqual([i["room_ref"] for i in A.issues_as_drawn(model)], [["g", "store_b"]])

    def test_a_building_with_no_outside_door_is_told_that_once(self):
        """Not once for every room behind it (it was told nothing at all until 25 Dec 2026)."""
        model = one_sided()
        model["floors"]["g"]["rooms"][0]["doors"] = []
        self.assertEqual([i["code"] for i in A.issues_as_drawn(model)], ["NO_EXTERIOR_DOOR"])

    def test_the_import_registers_each_shared_door_on_both_rooms(self):
        model = one_sided(industrial=True)
        added = A.mirror_shared_doors(model)
        rooms = {r["id"]: r for r in model["floors"]["g"]["rooms"]}
        self.assertEqual(added, 2, "the open zone has no wall to take a door")
        twin = rooms["office_a"]["doors"][0]
        self.assertEqual((twin["id"], twin["edge"], twin["width"], twin["material"]), ("to_a_twin", "S", 0.9, "wood"))
        self.assertEqual(rooms["office_a"]["rect"][0] + twin["offset"], rooms["hall"]["rect"][0] + 1.5,
                         "the same centre, to the last bit")
        self.assertEqual(A.mirror_shared_doors(model), 0, "never twice")
        self.assertEqual(A.INDUSTRIAL_TYPES, INDUSTRIAL_TYPES)
        self.assertEqual(A.ADMIN_ROLES, ADMIN_ROLES)

    def test_a_designer_import_mirrors_and_the_3d_keeps_one_leaf(self):
        import acs_compiler as C
        raw = one_sided()
        building = D.normalise_building(copy.deepcopy(raw))
        rooms = {r["id"]: r for r in building["floors"]["g"]["rooms"]}
        self.assertEqual([d["id"] for d in rooms["store_b"]["doors"]], ["to_b_twin"])

        def leaves(model):
            with tempfile.TemporaryDirectory() as tmp:
                C.compile_building(model, str(Path(tmp) / "m.gltf"))
                nodes = json.loads((Path(tmp) / "m.gltf").read_text(encoding="utf-8"))["nodes"]
            return sorted(n["name"] for n in nodes if str(n.get("name", "")).startswith("DOOR|"))
        unmirrored = copy.deepcopy(building)
        for room in unmirrored["floors"]["g"]["rooms"]:
            room["doors"] = [d for d in room["doors"] if not d["id"].endswith("_twin")]
        # One leaf per opening: the street door and the two doors of the hall, twins or not.
        self.assertEqual(leaves(building), leaves(unmirrored))
        self.assertEqual(len(leaves(building)), 3)


if __name__ == "__main__":
    unittest.main()
