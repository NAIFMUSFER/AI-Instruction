"""Readiness FB-10 (D1-15, D1-32, D1-64; values D1-21): the exit rules that block.

Replaces FB-01's interim acceptance gate. acs_life_safety.RULES names each exit
rule's value and the clause it comes from: a rule the repository cites to the
IBC 2015 (the base code of SBC 201-2018) blocks approval, and its note says the
value is not yet matched with the Saudi text; a value that is not cited, or that
depends on what a plan does not state, is checked and told as ACS's planning
note. Setting a row's "verified" is the one change that makes it block.

- Too few stairs (EXIT_COUNT) and stairs too close (EXIT_SEPARATION) block on
  every path: quick generation, the AI designer, an uploaded drawing and an AI
  edit. The plan is still saved and shown as a draft.
- A warehouse's exits follow the hall's people and the walk to the nearest:
  none, too few, or a walk past the limit blocks; quick generation places them.
- The dead-end corridors are measured on every type and stay advisory.
- The quick generator plans a second stair from four storeys, and the AI
  designer is asked for one.
- A version approved before keeps its approval; a re-review may show notes.

Synthetic buildings and short synthetic lines only. No network and no paid call:
the job runner and the provider entry are fakes.
Run: ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_exit_rules_block.py
"""
from __future__ import annotations

import copy
import importlib
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
os.environ.setdefault("ACS_ENV", "test")

import acs_agent_designer as AD  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
import acs_floor_program as F  # noqa: E402
import acs_geometry_contract as GC  # noqa: E402
import acs_life_safety as LS  # noqa: E402
import acs_plan_sources as SRC  # noqa: E402
import acs_plot_rules as P  # noqa: E402
import acs_residential_access as A  # noqa: E402
import acs_type_review as TR  # noqa: E402
import acs_typology_common as T  # noqa: E402
import acs_understand as U  # noqa: E402
import acs_workspace_service as S  # noqa: E402
import warehouse_planning as WP  # noqa: E402
from acs_plan_bridge import existing_geometry_verifier  # noqa: E402
from acs_plan_lock_binding import PlanLockWorkspace  # noqa: E402
from acs_plan_persisted_commands import execute_persisted_plan_command  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402
from acs_residential_manifest import manifest  # noqa: E402
from test_chat_edit_launch import provider  # noqa: E402
import review_plans as RP  # noqa: E402
import typology_fixtures as TF  # noqa: E402
from test_trial_type_gate import ACTOR, JOB, PROJECT, SOURCE, Runner, generate, picture, source_row  # noqa: E402

CORPUS = HERE / "fixtures" / "study_182" / "models.json"
# Written for this test.
FLATS_BRIEF = "عمارة سكنية من خمسة أدوار فيها درج واحد ومصعد، وفي كل دور شقتان."
HALL_BRIEF = "مستودع من صالة واحدة 150 × 150 م بارتفاع 8 م، وستة أبواب تحميل على الواجهة الشمالية."
UPLOAD_BRIEF = "اقرأ مخططي المرفوع كما هو"
OFFICE_BRIEF = "مبنى مكاتب من ثلاثة أدوار وممر في الوسط."


def corpus(case):
    rows = json.loads(CORPUS.read_text(encoding="utf-8"))["models"]
    return copy.deepcopy(next(r["model"] for r in rows if r["case"] == case))


def five_storey_flats():
    """The study corpus's three-storey block of flats (one stair; approvable as it
    is), raised to five storeys by repeating its typical floor."""
    model = corpus("apartments-11")
    levels = [level for level in model["levels"] if level.get("kind") != "roof"]
    top = levels[-1]
    for index in range(len(levels), 5):
        level = {k: v for k, v in top.items() if k != "elevation"}
        level["index"] = index
        if "id" in level:
            level["id"] = "L%d" % index
        levels.append(level)
    model["levels"] = levels
    return model


def one_hall_warehouse(staff_door=True):
    doors = [{"id": "staff_door", "edge": "W", "offset": 6.5, "width": 1.0, "height": 2.1,
              "material": "steel"}] if staff_door else []
    return {"meta": {"type": "warehouse"}, "site": {"w": 154, "d": 154}, "wall_t": 0.2, "wall_h": 8.0,
            "floor_height": 8.2, "levels": [{"id": "L0", "index": 0, "name": "الدور الأرضي", "template": "ground"}],
            "floors": {"ground": {"rooms": [{
                "id": "hall", "name": "صالة المستودع", "role": "storage", "rect": [2, 2, 150, 150],
                "doors": doors, "windows": [],
                "docks": [{"id": "docks_n", "edge": "N", "offset": 5.0, "width": 3.0, "height": 3.0,
                           "count": 6, "pitch": 9.0}]}]}}}


def door(edge, offset, width=1.0):
    return {"edge": edge, "offset": offset, "width": width, "height": 2.1}


def corridor_floor(unit=None, kind="office"):
    """One 40 x 20 m storey: a 2 m corridor along it with rooms either side, a stair at its
    west end and one in the middle; its east 18.5 m runs on past both, with doors onto it."""
    def r(rid, role, rect, **extra):
        out = {"id": rid, "name": rid, "role": role, "rect": rect, "doors": [], "windows": []}
        if unit and role not in ("stairs", "corridor"):
            out["unit_id"] = unit
        return dict(out, **extra)
    north = [r("room_n%d" % i, kind, [10 * i, 0, 10, 8]) for i in range(4)]
    return [r("corridor", "corridor", [0, 8, 40, 2],
              doors=[door("N", 5), door("N", 15), door("N", 25), door("N", 35),
                     door("S", 1.5), door("S", 11), door("S", 21.5), door("S", 30)]),
            r("stair_1", "stairs", [0, 10, 3, 6]), r("room_s1", kind, [3, 10, 17, 10]),
            r("stair_2", "stairs", [20, 10, 3, 6]), r("room_s2", kind, [23, 10, 17, 10])] + north


def corridor_building(kind, storeys, unit=None, room_role="office"):
    return {"meta": {"type": kind}, "site": {"w": 40, "d": 20}, "floor_height": 3.2, "wall_t": 0.2,
            "levels": [{"id": "L%d" % i, "index": i, "template": "typ"} for i in range(storeys)],
            "floors": {"typ": {"rooms": corridor_floor(unit, room_role)}}}


def program(model):
    """(brief, requirements) that confirm the plan's own programme (its room area),
    so that nothing but its own checks can hold it."""
    occupied = [level for level in model["levels"] if level.get("kind") != "roof"]
    area = sum(r["rect"][2] * r["rect"][3] for level in occupied for r in model["floors"][level["template"]]["rooms"])
    return ("Synthetic total canonical room area %s square metres." % area,
            [{"id": "area", "metric": "building_target_area_m2", "expected": area, "source": "requested",
              "evidence": str(area)}])


def req(rid, metric, expected, role=None):
    row = {"id": rid, "metric": metric, "expected": expected, "confirmed": True, "source": "inferred"}
    if role:
        row["role"] = role
    return row


def flat_rows(levels, units, per_level=2):
    out = [req("w", "site_width_m", 20), req("d", "site_depth_m", 25), req("l", "level_count", levels),
           req("u", "unit_count", units), req("pl", "unit_count_per_level", per_level)]
    for role, n in (("bedroom", 2), ("living", 1), ("kitchen", 1), ("bathroom", 2), ("majlis", 0)):
        out += [req("t-" + role, "room_count", n * units, role), req("u-" + role, "room_count_per_unit", n, role)]
    return out


# (name, plan, brief, the blocking codes it must show)
CASES = (("flats", five_storey_flats, FLATS_BRIEF, {"EXIT_COUNT"}),
         ("hall", one_hall_warehouse, HALL_BRIEF, {"WAREHOUSE_EXITS_SHORT", "WAREHOUSE_EGRESS_DISTANCE"}),
         ("hall without a door", lambda: one_hall_warehouse(False), HALL_BRIEF, {"WAREHOUSE_NO_PERSONNEL_EXIT"}))
# The type the owner chooses before his drawing is read (an upload needs one).
UPLOAD_TYPE = {"flats": "apartment", "hall": "warehouse", "hall without a door": "warehouse"}


class TheRuleTable(unittest.TestCase):
    def test_each_rule_names_its_value_and_source_and_whether_it_blocks(self):
        for code, row in LS.RULES.items():
            with self.subTest(code=code):
                self.assertTrue(row["value"])
                self.assertTrue(row.get("source") or row.get("intended_source"))
                self.assertIs(row["verified"], False, "no value is confirmed against the Saudi text yet (D1-21)")
                self.assertEqual(bool(row.get("source")), row["cited"], "a cited rule names its clause")
        blocking = {code for code in LS.RULES if LS.blocks(code)}
        self.assertEqual(blocking, {"EXIT_COUNT", "EXIT_SEPARATION", "WAREHOUSE_EGRESS_DISTANCE",
                                    "WAREHOUSE_EXITS_SHORT", "WAREHOUSE_NO_PERSONNEL_EXIT",
                                    "STAIR_FLIGHT_DISCONTINUOUS"})
        # FB-12/13's rules in the same table: the stair width and a lift into the stair
        # room are cited but held; a stair that cannot be walked is a drawing fact.
        self.assertFalse(LS.blocks("STAIR_MAIN_WIDTH") or LS.blocks("LIFT_OPENS_INTO_STAIR"))
        self.assertEqual({code for code in LS.RULES if LS.RULES[code].get("fact")}, {"STAIR_FLIGHT_DISCONTINUOUS"})
        self.assertFalse(LS.blocks("EGRESS_DEAD_END"), "cited, but held: it depends on sprinklers and use")
        self.assertFalse(LS.blocks("WAREHOUSE_HALL_NO_EXIT"), "not cited")
        print("PASS: every exit rule names its value and source; cited ones block")

    def test_the_type_rule_file_follows_the_table(self):
        self.assertLessEqual({"EXIT_COUNT", "EXIT_SEPARATION"}, set(TR.SPEC["blocking"]))
        self.assertIn("EGRESS_DEAD_END", TR.SPEC["advisory"])
        self.assertEqual(TR.SPEC["blocking_withheld"], {}, "the stale reason (a reference block not in the product) is gone")
        for key in ("interim_gate", "interim_gate_note"):
            self.assertNotIn(key, TR.SPEC, "FB-01's interim gate is replaced")
        for code in TR.SHOWN & set(LS.RULES):
            self.assertEqual(code in TR.BLOCKING, LS.blocks(code), code)
            self.assertEqual(code in TR.SPEC["blocking"], LS.blocks(code), "the file says what the table says: " + code)
        self.assertFalse(hasattr(TR, "GATE_CODES") or hasattr(TR, "gate_item"))
        print("PASS: acs_type_review.json agrees with acs_life_safety.RULES")

    def test_each_note_says_where_the_value_comes_from_in_plain_arabic(self):
        self.assertEqual(LS.note_ar("EXIT_COUNT"), LS.CITED_AR)
        self.assertEqual(LS.note_ar("EGRESS_DEAD_END"), LS.PLANNING_AR)
        self.assertEqual(LS.note_ar("STAIR_FIT"), "", "a rule outside the table says nothing more")
        self.assertIn("ليست بندًا فيه", LS.PLANNING_AR, "never that the Saudi code requires it")
        self.assertIn("ملاحظة تخطيطية من ACS", LS.PLANNING_AR)
        self.assertIn("لم يراجعها مكتب هندسي مرخّص", LS.CITED_AR)
        for text in (LS.CITED_AR, LS.PLANNING_AR, LS.SECOND_STAIR_NOTE, LS.SECOND_STAIR_PROMPT.split("role=")[0]):
            self.assertNotRegex(text.replace("ACS", ""), r"[A-Za-z]{3,}", text)
        print("PASS: a blocking rule cites the code it comes from; an advisory one is ACS's planning note")

    def test_one_change_makes_an_advisory_rule_block(self):
        model = corridor_building("office", 3)
        self.assertEqual([(f["code"], f["blocking"]) for f in LS.dead_ends(model)], [("EGRESS_DEAD_END", False)])
        verified = dict(LS.RULES["EGRESS_DEAD_END"], verified=True)
        try:
            with patch.dict(LS.RULES, {"EGRESS_DEAD_END": verified}):
                self.assertTrue(LS.blocks("EGRESS_DEAD_END"))
                self.assertEqual(LS.note_ar("EGRESS_DEAD_END"), "")
                self.assertEqual([f["blocking"] for f in LS.dead_ends(model)], [True])
                importlib.reload(TR)
                self.assertIn("EGRESS_DEAD_END", TR.BLOCKING)
                found = TR.review(model, OFFICE_BRIEF)
                self.assertIn("EGRESS_DEAD_END", [f["code"] for f in found["blocking"]])
        finally:
            importlib.reload(TR)
        self.assertNotIn("EGRESS_DEAD_END", TR.BLOCKING)
        print("PASS: verified: true is the one change that makes an advisory exit rule block")


class Gate(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def store(self, name):
        db = SQLitePlanStore(Path(self.temp.name) / (name.replace(" ", "_") + ".sqlite3"))
        db.create_project(PROJECT, owner_id=ACTOR)
        return SQLitePlanStoreAdapter(db)

    def approve(self, st, head, **extra):
        return execute_persisted_plan_command(
            st, PROJECT, dict({"action": "approve", "expected_head": head, "confirmed": True,
                               "acknowledge_concept_only": True}, **extra),
            actor_id=ACTOR, verifier=S.existing_geometry_verifier)

    def assertHeldAsDraft(self, st, head, codes, **approve_extra):
        """Saved and shown as a draft; each exit finding blocks and ends with where its
        rule comes from; approval is refused; the version stays a draft."""
        view = S.view(st, PROJECT, ACTOR)
        self.assertEqual(view["head"], head, "the plan is saved and is the version shown")
        self.assertEqual([h["state"] for h in view["history"] if h["revision_id"] == head], ["DRAFT"])
        self.assertTrue(view["review_packet"], "the draft's review is there to read")
        self.assertNotIn("acceptance_gate", view, "FB-01's interim gate is replaced")
        blocking = {f["code"]: f for f in view["review_findings"] if f.get("severity") != "advisory"}
        self.assertLessEqual(codes, set(blocking), sorted(blocking))
        for code in codes:
            self.assertTrue(blocking[code]["message"].endswith(LS.CITED_AR), blocking[code]["message"])
            self.assertNotRegex(blocking[code]["message"], r"[A-Za-z]{3,}", "plain Arabic, no code names")
        self.assertFalse(view["authority"]["can_approve_concept"])
        with self.assertRaises(PlanError) as refused:
            self.approve(st, head, **approve_extra)
        self.assertEqual(refused.exception.code, "PLAN_NOT_READY")
        after = S.view(st, PROJECT, ACTOR)
        self.assertEqual(after["head"], head)
        self.assertEqual([h["state"] for h in after["history"]], ["DRAFT"] * len(after["history"]))
        self.assertIsNone(after["baseline"], "nothing approved")


class EveryPathBlocksTheSameExits(Gate):
    def test_quick_generation(self):
        for name, build, brief, codes in CASES:
            with self.subTest(name):
                st = self.store(name)
                runner = Runner(build())
                # Reviewed before it ends, the quick generation ends «needs repair»: the
                # draft saved, the exit finding in its list.
                with self.assertRaises(S.PlanNeedsRepair) as needs:
                    S.generate_and_save(st, PROJECT, ACTOR, generate(brief), runner=runner)
                head = needs.exception.revision_id
                self.assertLessEqual(codes, {b["code"] for b in needs.exception.blocking})
                self.assertEqual(len(runner.calls), 1, "one generation, saved, not retried or discarded")
                self.assertHeldAsDraft(st, head, codes)
        print("PASS: quick generation saves the draft and its exit findings block approval")

    def test_the_ai_designer(self):
        for name, build, brief, codes in CASES:
            with self.subTest(name):
                st = self.store(name)
                row = {"id": JOB, "expected_head": None, "resume_command": {"brief": brief}}
                head = DW.admit(st, PROJECT, ACTOR, row, AD.normalise_building(build()))
                self.assertHeldAsDraft(st, head, codes)
        print("PASS: the AI designer's design is saved as a draft and its exit findings block")

    def test_an_uploaded_drawing(self):
        for name, build, _brief, codes in CASES:
            with self.subTest(name):
                st = self.store(name)
                with patch.object(SRC, "read_source", return_value=(source_row(), picture())), \
                        patch.object(SRC, "prior_reading", return_value=None):
                    head = S.generate_and_save(st, PROJECT, ACTOR,
                                               generate(UPLOAD_BRIEF, source_id=SOURCE, source_mode="preserve",
                                                        building_type=UPLOAD_TYPE[name]),
                                               runner=Runner(build()))
                self.assertHeldAsDraft(st, head, codes, acknowledge_transcription=True)
        print("PASS: an uploaded drawing is held to the same exit rules")

    def test_an_ai_edit_of_the_draft(self):
        import acs_generation_job as JOBS

        def rename(building):
            for floor in building["floors"].values():
                for room in floor["rooms"]:
                    if room.get("id") == "hall":
                        room["name"] = "صالة التخزين"
        st = self.store("edit")
        with self.assertRaises(S.PlanNeedsRepair) as needs:
            S.generate_and_save(st, PROJECT, ACTOR, generate(HALL_BRIEF), runner=Runner(one_hall_warehouse()))
        first = needs.exception.revision_id
        with patch("acs_generation_job.default_runner", return_value=JOBS.JobRunner(executor="thread")), \
                patch.object(U, "call_llm", side_effect=provider(rename)):
            head = S.chat_and_save(st, PROJECT, ACTOR, {
                "action": "chat_edit", "job_id": JOB, "expected_head": first, "confirmed": True,
                "max_provider_calls": 3, "notes": [{"text": "سمّ الصالة صالة التخزين"}]})
        self.assertNotEqual(head, first, "the edit is saved as a new version")
        self.assertEqual(len(S.view(st, PROJECT, ACTOR)["history"]), 2)
        self.assertHeldAsDraft(st, head, {"WAREHOUSE_EGRESS_DISTANCE"})
        print("PASS: an AI edit of a held draft is saved; its exit findings block too")


class OnlyTheExitRulesHoldThesePlans(Gate):
    def test_the_exit_finding_is_the_only_thing_that_holds_each_plan(self):
        for name, build, _brief, codes in CASES:
            with self.subTest(name):
                model = build()
                text, requirements = program(model)
                ws = PlanLockWorkspace(existing_geometry_verifier)
                rev = ws.propose(copy.deepcopy(model), brief=text, requirements=requirements,
                                 expected_head=None, note="t")
                review = ws.review(rev.id)
                self.assertFalse(review["can_approve"])
                self.assertEqual({i["code"] for i in review["issues"]} - codes, set(), review["issues"])
                with patch.dict(LS.RULES, {code: dict(LS.RULES[code], held="for this test") for code in LS.RULES}), \
                        patch.object(TR, "BLOCKING", TR.BLOCKING - set(LS.RULES)):
                    rev = ws.propose(copy.deepcopy(model), brief=text, requirements=requirements,
                                     expected_head=rev.id, note="t2")
                    self.assertTrue(ws.review(rev.id)["can_approve"], ws.review(rev.id)["issues"])
        print("PASS: the exit finding alone holds each plan")

    def test_a_version_approved_before_keeps_its_approval(self):
        """A version approved before FB-10 is not judged again by it; a re-review
        tells the rule as a note."""
        model = five_storey_flats()
        text, requirements = program(model)
        ws = PlanLockWorkspace(existing_geometry_verifier)
        with patch.object(TR, "BLOCKING", TR.BLOCKING - {"EXIT_COUNT"}):
            rev = ws.propose(model, brief=text, requirements=requirements, expected_head=None, note="t")
            ws.approve(rev.id, expected_head=rev.id, actor_label="before FB-10", confirmed=True,
                       acknowledge_concept_only=True)
        review = ws.review(rev.id)
        self.assertTrue(review["can_approve"], review["issues"])
        self.assertIn("EXIT_COUNT", [a["code"] for a in review["advisories"]], "told, never blocking")
        # A new draft of the same plan is held.
        rev2 = ws.propose(copy.deepcopy(model), brief=text, requirements=requirements, expected_head=rev.id, note="t2")
        self.assertIn("EXIT_COUNT", [i["code"] for i in ws.review(rev2.id)["issues"]])
        print("PASS: a version approved before keeps its approval; a new draft is held")

    def test_one_villa_or_house_may_keep_one_stair(self):
        """IBC 2015 1006.3.2 item 4 (R-3): the second stair is for a building of flats."""
        flats = corridor_building("residential", 4, unit="apartment_1", room_role="bedroom")
        for floor in flats["floors"].values():
            floor["rooms"] = [r for r in floor["rooms"] if r["id"] != "stair_2"]
        self.assertEqual([f["code"] for f in LS.check(flats) if f["code"] == "EXIT_COUNT"], ["EXIT_COUNT"])
        villa = copy.deepcopy(flats)
        villa["meta"]["type"] = "villa"
        self.assertNotIn("EXIT_COUNT", [f["code"] for f in LS.check(villa)])
        villa["floors"]["typ"]["rooms"][-1]["unit_id"] = "apartment_2"
        self.assertIn("EXIT_COUNT", [f["code"] for f in LS.check(villa)], "two flats on a storey: a building of flats")
        print("PASS: one villa keeps one stair; a building of flats needs two from the fourth storey")


def shop_hall(*doors, size=(14, 12), front=None, walls="none", gate=None, kind="retail", role="shop"):
    """One hall and a WC behind it; ``front``: an open space of that role before its north doors."""
    hall = RP.room("hall", role, [4, 5, *size], *doors, RP.door("S", 1.5), name="المعرض", windows=[RP.window("N", 7, 2)])
    rooms = [hall, RP.room("wc", "toilet", [4, 5 + size[1], 3, 2], RP.door("N", 1.5), name="دورة مياه")]
    if front:
        rooms.append(RP.room("front", front, [4, 2, size[0], 3], *([gate] if gate else []), name="أمام المعرض", walls=walls))
    return RP.building([(0, "ground", rooms)], kind=kind, site=(30, 30))


def exits_told(model, code, key="issues"):
    return [n["message"] for n in RP.review(model)[key] if n["code"] == code]


class WhereTheExitRulesMeet(unittest.TestCase):
    """26 Dec 2026: the exits were counted by three readers of a door and two of a storey."""
    NORTH = RP.door("N", 3), RP.door("N", 11)

    def test_a_door_onto_an_open_space_people_leave_by_is_a_door_outside(self):
        for front, walls in [(f, "none") for f in ("porch", "terrace", "canopy", "sidewalk", "plaza", "yard", "garden", "parking")] + [
                (f, []) for f in ("arcade", "forecourt", "portico")]:
            with self.subTest(front=front):
                self.assertTrue(RP.review(shop_hall(*self.NORTH, front=front, walls=walls))["can_approve"])
        gate = RP.door("N", 7, 1.4)
        for front in ("courtyard", "sahn"):
            for way_out, told in ((gate, False), (None, True)):       # a court with no gate leads nobody out
                with self.subTest(front=front, gate=bool(way_out)):
                    model = shop_hall(*self.NORTH, front=front, walls="full", gate=way_out)
                    self.assertEqual(bool(exits_told(model, "ROOM_EXITS")), told)

    def test_a_space_outside_drawn_closed_before_a_door_is_named(self):
        """26 Dec 2026: a showroom with two doors was told it has one, and not that the canopy before the other
        one lists no walls and is therefore drawn closed."""
        for front, name in (("canopy", "المظلة"), ("portico", "الرواق"), ("forecourt", "الساحة الأمامية"), ("driveway", "ممر السيارات")):
            for doors, words in (((RP.door("N", 3), RP.door("E", 3)), ("وفيها باب واحد منهما", "افتح جانبًا من «%s» على الخارج، أو أضف بابًا ثانيًا" % name)),
                                 (self.NORTH, ("افتح جانبًا من «%s» على الخارج، أو أضف بابين" % name,)),
                                 (self.NORTH[:1], ("إلى ممر، ولا يُحسب", ". أضف بابين متباعدين"))):
                with self.subTest(front=front, doors=len(doors)):
                    model = shop_hall(*doors, front=front)
                    space = model["floors"]["ground"]["rooms"][-1]
                    del space["walls"]
                    space["name"] = name
                    told, = exits_told(model, "ROOM_EXITS")
                    for word in (*words, "«المعرض» في الدور الأرضي", "لا يُحسب باب يفتح على «%s» لأن المساحة هناك مرسومة مغلقة" % name):
                        self.assertIn(word, told)
        told, = exits_told(shop_hall(RP.door("N", 3)), "ROOM_EXITS")
        self.assertNotIn("مرسومة مغلقة", told)

    def test_nobody_leaves_a_hall_by_a_portico_the_sheets_draw_closed(self):
        """26 Dec 2026: a showroom, a classroom or a wedding hall whose only two doors open into a portico or an
        arcade with walls «none» was approved: the sheets draw the building's outline round these roles, so nobody
        walks out of one. A list of walls is drawn as it is written, and one door elsewhere is still one."""
        for front, name in (("portico", "الرواق"), ("arcade", "الرواق الجانبي"), ("forecourt", "الساحة الأمامية"),
                            ("colonnade", "رواق الأعمدة"), ("loggia", "اللوجيا")):
            for kind, role in (("retail", "showroom"), ("school", "classroom"), ("hall", "hall"), ("mosque", "prayer_hall")):
                for walls, shut in (("none", True), (None, True), ([], False), (["E", "W"], False)):
                    for to in (None, "outside"):
                        with self.subTest(front=front, kind=kind, walls=walls, to=to):
                            doors = [dict(d, **({"to": to} if to else {})) for d in self.NORTH]
                            model = shop_hall(*doors, front=front, walls=walls, kind=kind, role=role)
                            model["floors"]["ground"]["rooms"][-1]["name"] = name
                            told = exits_told(model, "ROOM_EXITS")
                            self.assertEqual(len(told), int(shut))
                            for word in ("«المعرض» في الدور الأرضي", "لا يُحسب باب يفتح على «%s» لأن المساحة هناك مرسومة مغلقة" % name,
                                         "افتح جانبًا من «%s» على الخارج، أو أضف بابين متباعدين" % name) if shut else ():
                                self.assertIn(word, told[0])

    def test_a_space_outside_is_told_as_the_sheets_draw_it(self):
        """26 Dec 2026: a canopy with a gate drawn in its wall was told «بلا فتحة», and so was a terrace upstairs with
        no wall at all, and a portico whose door goes on into the lobby. The verdict stays."""
        closed, gate = "مرسومة مغلقة", "لأن المساحة هناك تُعدّ مسقوفة وحولها جدران، فلا تُحسب بوابتها مخرجًا للقاعة"
        for front, name in (("canopy", "المظلة"), ("portico", "الرواق"), ("parking", "المواقف")):
            for case, way, words, never in (
                    ("no gate", None, (closed, "افتح جانبًا من «%s» على الخارج" % name), (gate,)),
                    ("a gate", RP.door("N", 7, 1.2), (gate, "يفتح على «%s» لأن" % name, "أضف بابين متباعدين على جدار خارجي للقاعة"), (closed, "افتح جانبًا")),
                    ("a gate for cars", RP.door("N", 7, 4, kind="roller"), (gate,), (closed,)),
                    ("a slit", RP.door("N", 7, .4), ("أضف بابين متباعدين",), (closed, gate, "لا يُحسب باب يفتح"))):
                with self.subTest(front=front, case=case):
                    model = shop_hall(*self.NORTH, front=front, walls="full", gate=way)
                    model["floors"]["ground"]["rooms"][-1]["name"] = name
                    told, = exits_told(model, "ROOM_EXITS")
                    for word in words:
                        self.assertIn(word, told)
                    for word in never:
                        self.assertNotIn(word, told)
        model = shop_hall(*self.NORTH, front="portico", walls="full", gate=RP.door("E", 1.5))
        model["floors"]["ground"]["rooms"].append(RP.room("lob", "lobby", [18, 2, 5, 8], RP.door("E", 4), name="البهو"))
        told, = exits_told(model, "ROOM_EXITS")
        self.assertNotIn(closed, told)
        stair = lambda x, side: RP.room("s%d" % x, "stairs", [x, 20, 3.2, 7], RP.door(side, 1.2), name="الدرج", core_id="c%d" % x)
        cores = [stair(8, "N"), stair(20, "S")]
        for walls in ([], ["E", "W"], "none", "full"):
            with self.subTest(upstairs=walls):
                shop = shop_hall(*self.NORTH, size=(24, 15))["floors"]["ground"]["rooms"]
                hall = RP.room("up", "shop", [4, 5, 24, 15], *self.NORTH, name="المعرض العلوي", windows=[RP.window("W", 4)])
                deck = RP.room("deck", "terrace", [4, 2, 24, 3], name="التراس", walls=walls)
                model = RP.building([(0, "ground", shop + cores), (1, "upper", [hall, deck] + copy.deepcopy(cores))],
                                    kind="retail", site=(36, 36))
                told = [m for m in exits_told(model, "ROOM_EXITS") if "المعرض العلوي" in m]
                self.assertTrue(told)
                self.assertFalse([m for m in told if closed in m or gate in m or "التراس" in m], told)

    def test_doors_for_cars_and_hatches_are_no_exits(self):
        roller = lambda offset: RP.door("N", offset, 4, kind="roller")
        for doors, blocked in ((self.NORTH, False), ((roller(3), roller(11)), True),
                               ((RP.door("N", 3), RP.door("N", 11, .4)), True),
                               ((RP.door("N", 3, 3), RP.door("N", 11, 3)), False)):    # an open shop front is walked through
            with self.subTest(doors=doors):
                told = exits_told(shop_hall(*doors), "ROOM_EXITS")
                self.assertEqual(bool(told), blocked)
                self.assertTrue(all("لا يُحسب باب السيارات ولا فتحة أضيق من نصف متر" in m for m in told), told)
        # In Arabic as in English and in any of the four places a door is named; a door as wide as a person's is
        # his whatever stands beside it, and a hall may be called after the cars it shows.
        both = lambda width, **said: shop_hall(RP.door("N", 3, width, **said), RP.door("N", 11, width, **said))
        for width, said, blocked in (
                (4, {"label": "roller shutter"}, True), (4, {"type": "Garage door"}, True), (4, {"name": "باب كراج"}, True),
                (4, {"name": "الشتر الكهربائي"}, True), (4, {"name": "بوابة سيارات"}, True), (4, {"name": "مدخل السيارات"}, True),
                (4, {"name": "باب دخول الشاحنات"}, True), (4, {"name": "باب التحميل"}, True), (2.6, {"name": "Garage door"}, True),
                (1, {"name": "Personnel door beside loading dock"}, False), (1, {"name": "Staff door next to garage"}, False),
                (1, {"kind": "personnel", "name": "loading bay personnel door"}, False), (1.2, {"name": "باب يؤدي إلى الكراج"}, False),
                (2.4, {"kind": "exit", "name": "مخرج الأفراد بجانب باب التحميل"}, False),
                (3, {"name": "باب معرض السيارات"}, False), (3, {"name": "المدخل المشترك"}, False), (3, {"name": "باب سحاب زجاجي"}, False)):
            with self.subTest(width=width, said=said):
                self.assertEqual(bool(exits_told(both(width, **said), "ROOM_EXITS")), blocked)
                self.assertEqual(any(A.vehicle_door(dict(said, width=width), k) for k in (False, True)), blocked or width >= A.VEHICLE_DOOR_MIN_W)
        self.assertIs(A.VEHICLE_DOOR_WORDS, GC.VEHICLE_DOOR_WORDS, "one list, beside the words of a door's leaf")
        rooms = shop_hall(roller(3), RP.door("N", 11))["floors"]["ground"]["rooms"]
        self.assertEqual([d["offset"] for _, d in WP.personnel_exits_of(rooms)], [11], "the warehouse counts by the same rule")

    def test_a_door_in_a_cut_corner_or_a_bay_is_a_way_out(self):
        """The independent check of 26 Dec 2026: a corner shop entered by the door of its cut corner was
        told it has no door outside, though the same review lets its customers in by it."""
        def shop(*doors, size=(7, 6), bay=False, **said):
            leaf = dict({"id": "d", "offset": 1.1, "width": 1.0, "height": 2.1}, **said)
            model = shop_hall(*doors, size=size, role="shop")
            hall = model["floors"]["ground"]["rooms"][0]
            hall["windows"] = [RP.window("W", 3, 2)]
            if bay:
                hall["bays"] = [{"id": "b", "edge": "N", "kind": "polygon3", "offset": size[0] / 2, "width": 3, "depth": 1,
                                  "doors": [dict(leaf, facet=1, offset=.8)]}]
            else:
                hall["chamfers"] = [{"id": "c", "corner": "NE", "size": 1.6, "doors": [leaf]}]
            return model
        rooms = lambda model: model["floors"]["ground"]["rooms"]
        for case in ({}, {"bay": True}):
            with self.subTest(case=case):
                (room, door), = A.exit_doors(rooms(shop(**case)))
                self.assertEqual((room["id"], door["width"]), ("hall", 1.0))
                self.assertEqual(exits_told(shop(**case), "EGRESS_EXITS_SHORT"), [])
                self.assertEqual(len(WP.personnel_exits_of(rooms(shop(**case)))), 1)
                self.assertIsNotNone(WP.exit_travel(rooms(shop(**case))))
        x, z = T.exits(rooms(shop()), True)[0][1]           # where it stands, in the middle of the cut
        self.assertTrue(abs(x - 10.2) < .1 and abs(z - 5.8) < .1, (x, z))
        for said, bay in (({"width": .4}, False), ({"width": 2.2, "name": "باب كراج"}, False), ({"kind": "roller"}, True)):
            with self.subTest(said=said):
                self.assertEqual(A.exit_doors(rooms(shop(bay=bay, **said))), [], "the same rules as a door of a wall")
        big = lambda *doors: shop(*doors, size=(20, 15))
        for doors, codes in (((RP.door("W", 12),), []), ((RP.door("N", 17),), ["EGRESS_EXITS_SHORT"]), ((), ["EGRESS_EXITS_SHORT", "ROOM_EXITS"])):
            with self.subTest(doors=doors):
                self.assertEqual(sorted(set(RP.codes(RP.review(big(*doors)))) & {"EGRESS_EXITS_SHORT", "ROOM_EXITS"}), codes)
        cut = shop()
        rooms(cut)[0]["chamfers"][0]["residual"] = "solid"
        self.assertEqual(A.exit_doors(rooms(cut)), [], "a cut whose corner is built up opens on nothing")

    def test_a_hall_with_two_far_doors_has_two_exits(self):
        for offsets, blocked in (((3, 15), False), ((3, 6), True)):
            with self.subTest(offsets=offsets):
                hall = shop_hall(*(RP.door("N", at) for at in offsets), size=(20, 15), role="showroom")
                self.assertEqual("EGRESS_EXITS_SHORT" in RP.codes(RP.review(hall)), blocked)

    def test_the_storeys_are_counted_from_the_street(self):
        for kind, role in (("school", "classroom"), ("clinic", "waiting"), ("office", "open_office"), ("retail", "shop")):
            one = shop_hall(RP.door("N", 2), size=(8, 8), kind=kind, role=role)
            one["levels"][0].update(index=1, id="L1", elevation=0)
            with self.subTest(kind=kind, storey="the only one, numbered 1"):
                self.assertTrue(RP.review(one)["can_approve"])
                one["floors"]["ground"]["rooms"].pop()               # its toilet: a street storey may share the next one's
                self.assertNotIn("OFFICE_STOREY_WITHOUT_TOILETS", RP.codes(RP.review(one), "advisories") if kind == "office" else [])
            floor = RP.building([(1, "first", [
                RP.room("hall", role, [0, 0, 8, 8], RP.door("S", 2), name="القاعة", windows=[RP.window("N", 4, 2)]),
                RP.room("way", "corridor", [0, 8, 8, 2], RP.door("S", 1.5), name="الممر", windows=[RP.window("W", 1)]),
                RP.room("stair", "stairs", [0, 10, 3, 6], name="الدرج", core_id="s1")])], kind=kind)
            with self.subTest(kind=kind, storey="an upper floor handed in alone"):
                told = exits_told(floor, "EGRESS_EXITS_SHORT")
                self.assertFalse(any("المرصودة 0" in m for m in told), told)     # its stair is drawn
                self.assertEqual([s[0] for s in LS._storeys(floor)], [1])
        plan = json.loads((HERE / "fixtures/plan_reads/d_upper_floor.json").read_text(encoding="utf-8"))["read"]
        self.assertEqual([s[0] for s in LS._storeys(plan)], [1])

    def one_floor(self, kind, role, *more, out=(), stairs=2, **level):
        """One storey numbered 1: a hall, its corridor, a toilet and one or two stairs; ``more`` rooms
        stand outside it and ``out`` are the hall's own doors to them."""
        hall = RP.room("hall", role, [0, 0, 12, 10], RP.door("S", 2), RP.door("S", 10), *out, name="القاعة", windows=[RP.window("W", 4, 2)])
        way = RP.room("way", "corridor", [0, 10, 12, 2], *(RP.door("N", at) for at in (2, 10)), RP.door("S", 1.5), RP.door("S", 4.5),
                      *([RP.door("S", 10.5)] if stairs > 1 else []), name="الممر", windows=[RP.window("W", 1)])
        core = [RP.room("st%d" % n, "stairs", [9 * n, 12, 3, 6], RP.door("N", 1.5), name="الدرج %d" % (n + 1), core_id="s%d" % n)
                for n in range(stairs)]
        model = RP.building([(1, "plan", [hall, way, *core, RP.room("wc", "toilet", [3, 12, 3, 3], RP.door("N", 1.5), name="دورة مياه"), *more])],
                            kind=kind, site=(30, 30))
        for key, value in dict({"name": "الدور الأول", "elevation": 3.2}, **level).items():
            if value is None:
                model["levels"][0].pop(key)
            else:
                model["levels"][0][key] = value
        return model

    def test_a_balcony_upstairs_is_no_way_in_from_the_street(self):
        """The independent check of 26 Dec 2026: a balcony's door made an upper floor handed in alone the
        storey people leave by: a shop floor of 31 people with one stair was approvable, and a school floor
        with two stairs was told to open a door to the street."""
        balcony = lambda role="balcony", walls=None: RP.room(
            "out", role, [12, 2, 3, 6], RP.door("W", 3), name="شرفة", walls=walls or ["N", "E", "S"])
        counted = lambda model: [s[0] for s in LS._storeys(model)]
        said = ({}, {"elevation": None}, {"name": None}, {"name": None, "elevation": None, "id": None})
        for space in (balcony(), balcony("terrace", "none"), balcony("balcony", "full"), balcony("deck", "none"), balcony("roof_garden", "none")):
            for level in said:
                with self.subTest(space=space["role"], walls=space["walls"], level=level):
                    self.assertEqual(counted(self.one_floor("office", "open_office", copy.deepcopy(space), out=[RP.door("E", 5)], **level)), [1])
        for kind, role, one_stair in (("retail", "shop", True), ("school", "classroom", True), ("hotel", "restaurant", True), ("office", "open_office", False)):
            for stairs in (1, 2):
                with self.subTest(kind=kind, stairs=stairs):
                    told = exits_told(self.one_floor(kind, role, balcony(), out=[RP.door("E", 5)], stairs=stairs), "EGRESS_EXITS_SHORT")
                    self.assertEqual(bool(told), one_stair and stairs == 1, told)
                    self.assertFalse(any("بابًا خارجيًا" in m for m in told), "nobody opens a door to the street upstairs")
        plan = json.loads((HERE / "fixtures/plan_reads/d_upper_floor.json").read_text(encoding="utf-8"))["read"]
        rooms = plan["floors"]["first"]["rooms"]
        rooms[2]["doors"] = [RP.door("E", 3)]
        rooms.append(RP.room("out", "balcony", [16.5, 12, 1.5, 7], RP.door("W", 3), name="شرفة", walls=["N", "E", "S"]))
        self.assertEqual(counted(plan), [1])

    def test_a_storey_s_own_name_and_height_say_where_it_stands(self):
        straight = RP.door("E", 5)              # a door onto the open air: the street's or, upstairs, a fall
        counted = lambda model: LS._storeys(model)[0][0]
        for level, at in (({"name": None, "elevation": None, "id": None}, 0), ({"name": "الدور الأرضي", "elevation": None}, 0),
                          ({"name": "Ground floor", "elevation": 3.2}, 0), ({"name": "الدور الأول", "elevation": 0}, 0),
                          ({"name": None, "elevation": .6}, 0), ({}, 1), ({"name": None}, 1), ({"elevation": None}, 0),
                          ({"name": "الطابق العلوي", "elevation": None}, 1), ({"name": "First floor", "elevation": None}, 0),
                          ({"name": "الدور الثاني", "elevation": None}, 1),
                          ({"name": None, "elevation": None, "id": None, "index": 2}, 2)):
            with self.subTest(level=level):
                self.assertEqual(counted(self.one_floor("office", "open_office", out=[straight], **level)), at)
        for front, at in (("porch", 0), ("yard", 0), ("balcony", 1)):
            for name in (None, "الدور الأول"):
                with self.subTest(front=front, name=name):
                    out = RP.room("out", front, [12, 0, 3, 10], RP.door("W", 5), name="أمام القاعة", walls="none")
                    self.assertEqual(counted(self.one_floor("retail", "shop", out, out=[straight], name=name, elevation=None, id=None)), at)
        only = shop_hall(RP.door("N", 3), size=(7, 6))        # a shop of one storey a file calls «الدور الأول», with no height
        only["levels"][0].update(index=1, name="الدور الأول")
        only["levels"][0].pop("elevation", None)
        self.assertEqual((A.street_storey(only), exits_told(only, "EGRESS_EXITS_SHORT")), (1, []))

    def test_a_building_numbered_from_one_is_counted_from_its_ground_floor(self):
        model = corridor_building("office", 2)
        for n, level in enumerate(model["levels"]):
            level.update(index=n + 1, id="L%d" % (n + 1), name=("الدور الأرضي", "الدور الأول")[n])
        self.assertEqual([s[0] for s in LS._storeys(model)], [0, 1], "it has no door to the street yet")
        for room in model["floors"]["typ"]["rooms"]:
            if room["role"] == "stairs":
                room["role"] = "storage"
        note, = [f["ar"] for f in LS.check(model) if f["code"] == "EXIT_COUNT"]
        self.assertTrue(note.startswith("الدور الأول "), note)

    def test_an_upper_floor_alone_is_told_the_ground_floor_is_missing(self):
        for level in ({}, {"name": None}):
            model = self.one_floor("office", "open_office", **level)
            report = RP.review(model)
            note, = [n for n in report["issues"] if n["code"] == "NO_EXTERIOR_DOOR"]
            with self.subTest(level=level):
                self.assertFalse(report["can_approve"])
                for words in ("الدور الأول", "الدور الأرضي غير موجود", "أضف مخطط الدور الأرضي"):
                    self.assertIn(words, note["message"])
                self.assertNotIn("أضف باب المدخل", note["message"])
                self.assertEqual(note["room_ref"][0], "plan")
        # A storey that says nothing of where it stands is asked both ways.
        note, = exits_told(self.one_floor("office", "open_office", name=None, elevation=None, id=None), "NO_EXTERIOR_DOOR")
        for words in ("أضف باب المدخل في جدار", "وإن كان الدور الأول دورًا علويًا، فأضف مخطط الدور الأرضي"):
            self.assertIn(words, note)

    def basement(self, kind, role, size=(10, 5), stairs=True, index=-1):
        ground = [RP.room("lobby", "lobby", [5, 0, 4, 5], RP.door("N", 2, 1.4), RP.door("W", 2.5), RP.door("S", 1.5), name="البهو"),
                  RP.room("main", role, [0, 0, 5, 10], RP.door("E", 2.5), name="القاعة", windows=[RP.window("W", 4)]),
                  RP.room("stair_g", "stairs", [5, 5, 3, 6], RP.door("N", 1.5), name="الدرج", core_id="s1")]
        below = [RP.room("store", "storage" if size == (10, 5) else role, [0, 0, *size], RP.door("S", 6.5), name="غرفة القبو")]
        if stairs:
            below.append(RP.room("stair_b", "stairs", [5, size[1], 3, 6], RP.door("N", 1.5), name="الدرج", core_id="s1"))
        model = RP.with_basement(RP.building([(0, "ground", ground)], kind=kind, site=(40, 40)), *below)
        if index == -2:
            model["floors"]["deep"] = copy.deepcopy(model["floors"]["basement"])
            model["levels"].insert(0, {"id": "B2", "index": -2, "template": "deep", "elevation": -6.4, "height": 3.2, "name": "القبو الثاني"})
        return model

    def test_a_basement_of_few_people_may_keep_one_stair_and_is_told_so(self):
        for kind, role in (("office", "open_office"), ("retail", "shop"), ("school", "classroom")):
            with self.subTest(kind=kind):
                self.assertEqual(exits_told(self.basement(kind, role), "EGRESS_EXITS_SHORT"), [])
                note, = exits_told(self.basement(kind, role), "EGRESS_EXITS_SHORT", "advisories")
                for words in ("القبو، الإشغال التقديري 3 أشخاص", "نفترض", "49 شخصًا", "حتى يؤكد مهندس مرخّص"):
                    self.assertIn(words, note)
                self.assertTrue(exits_told(self.basement(kind, role, stairs=False), "EGRESS_EXITS_SHORT"), "a way up is needed")
                self.assertTrue(exits_told(self.basement(kind, role, size=(24, 24)), "EGRESS_EXITS_SHORT"), "many people")
                deep, = exits_told(self.basement(kind, role, index=-2), "EGRESS_EXITS_SHORT")
                self.assertTrue(deep.startswith("القبو الثاني"), deep)

    def test_a_crowded_hall_in_a_basement_needs_its_second_way_out(self):
        """26 Dec 2026: the doors of a crowded room were counted on the storeys at the street and over it only, so a
        hall of 168 m² with one door passed in a basement, and on a storey the customer said is under the street."""
        for index in (-1, -2):
            model = self.basement("commercial", "hall", size=(12, 14), index=index)
            template = model["levels"][0]["template"]
            told = lambda: [f for f in LS.check(model) if f["code"] == "ROOM_EXITS" and f["level"] == model["levels"][0]["id"]]
            with self.subTest(index=index):
                note, = told()
                self.assertTrue(note["blocking"])
                self.assertIn("«غرفة القبو» في " + model["levels"][0]["name"], note["ar"])
                self.assertFalse(RP.review(model)["can_approve"])
                hall = next(r for r in model["floors"][template]["rooms"] if r["id"] == "store")
                hall["doors"].append(RP.door("W", 12))
                self.assertEqual(told(), [], "a second door is what it asks for")
        self.assertEqual([f for f in LS.check(self.basement("office", "open_office")) if f["code"] == "ROOM_EXITS"], [], "few people")

    def test_a_stair_that_stops_above_the_street_is_named(self):
        model = corridor_building("office", 3)
        model["floors"]["ground"] = {"rooms": corridor_floor()}
        model["levels"][0]["template"] = "ground"
        told = lambda: [f["ar"] for f in LS.check(model) if f["code"] == "EXIT_STAIR_STOPS"]
        self.assertEqual(told(), [])
        stair = next(r for r in model["floors"]["ground"]["rooms"] if r["id"] == "stair_2")
        stair.update(role="storage")
        note, = told()
        self.assertIn("الدرج «stair_2» يبدأ من الدور الأول ولا ينزل إلى الدور الأرضي", note)
        self.assertNotIn("EXIT_STAIR_STOPS", [f["code"] for f in TR.review(model)["blocking"]])
        self.assertIn("EXIT_STAIR_STOPS", [f["code"] for f in TR.review(model)["advisory"]])
        stair.update(role="stairs", rect=[20.1, 10, 3, 6], core_id="other")        # drawn a little off: the same stair
        self.assertEqual(told(), [])

    def test_a_note_names_its_storeys_and_what_to_do(self):
        tall = five_storey_flats()
        for code, model, words in (
                ("EXIT_COUNT", tall, ("الدور الثالث والدور الرابع", "درج واحد", "أضف درجًا ثانيًا")),
                ("EXIT_COUNT", self.no_way_up(), ("الدور الأول بلا درج", "أضف درجًا ينزل إلى الدور الأرضي")),
                ("ROOM_EXITS", shop_hall(RP.door("N", 3)), ("«المعرض» في الدور الأرضي", "أضف بابًا ثانيًا"))):
            with self.subTest(code=code):
                note, = [m for m in (n["message"] for n in TR.review(model)["blocking"] if n["code"] == code)]
                for word in words:
                    self.assertIn(word, note)

    def shops_under_flats(self, storeys, own=False):
        """typology_fixtures.mixed_use: shops and ``storeys - 1`` storeys of two flats on one stair;
        ``own``: each storey of flats drawn by itself."""
        model = TF.mixed_use()
        flats = model["floors"].pop("flats")
        model["levels"] = [{"index": i, "name": T.floor_name(i), "template": "ground" if not i else "f%d" % i if own else "f"}
                           for i in range(storeys)]
        model["floors"].update({level["template"]: copy.deepcopy(flats) for level in model["levels"][1:]})
        return model

    def test_flats_above_shops_keep_the_rule_of_flats_alone(self):
        """26 Dec 2026: shops under three storeys of flats on one stair were approved, and refused once
        the same drawing was called flats: the shops' rule counted the storeys over the street's."""
        for storeys, blocked in ((3, False), (4, True), (5, True)):
            for own in (False, True):
                model = self.shops_under_flats(storeys, own)
                with self.subTest(storeys=storeys, own=own):
                    self.assertEqual(bool(exits_told(model, "EGRESS_EXITS_SHORT")), blocked)
                    self.assertEqual(bool(exits_told(dict(model, meta={"type": "apartment"}), "EXIT_COUNT")), blocked)
        self.assertEqual([LS.exits_needed(at, 10, True) for at in range(5)], [1, 1, 1, 2, 2])
        rule = importlib.import_module("acs_typology_retail").EGRESS["exits"]
        flats = [{"role": "bedroom", "unit_id": unit, "rect": [0, 0, 3, 3]} for unit in "ABCD"]
        self.assertEqual([rule(flats, 10, at) for at in range(5)], [LS.exits_needed(at, 10, True) for at in range(5)])

    def test_the_storeys_that_are_short_are_named_with_the_reason(self):
        """26 Dec 2026: «الدور الأول، 15 شخصًا، الحد الأدنى 2» was said of five storeys drawn once, of which
        only the upper two are short, and for their height."""
        note, = exits_told(self.shops_under_flats(5), "EGRESS_EXITS_SHORT")
        for words in ("الدور الثالث والدور الرابع، ", "السبب ارتفاع الدور: كل دور من الدور الثالث فما فوق يحتاج درجين منفصلين",
                      "عدد أدراج الهروب المرصودة 1", "وفّر أدراج هروب مستقلة"):
            self.assertIn(words, note)
        self.assertNotIn("الدور الأول", note)
        self.assertEqual([m.split("،")[0] for m in exits_told(self.shops_under_flats(5, own=True), "EGRESS_EXITS_SHORT")],
                         ["الدور الثالث", "الدور الرابع"])
        crowd = exits_told(shop_hall(RP.door("N", 3), size=(20, 15), role="showroom"), "EGRESS_EXITS_SHORT")
        self.assertTrue(crowd and all("السبب" not in m and "يكفي" not in m for m in crowd), "its people say why")
        five = TF.mixed_use()
        five["floors"]["flats"]["rooms"] = [dict(RP.room("u%d" % i, "living", [2 + 4 * i, 2, 4, 6], name="صالة"), unit_id="U%d" % i)
                                            for i in range(5)] + [RP.room("stairs", "stairs", [12, 8, 3, 6], name="الدرج", core_id="core")]
        self.assertIn("فيه 5 شقق، ودرج واحد يكفي 4 شقق في الدور على الأكثر", exits_told(five, "EGRESS_EXITS_SHORT")[0])

    def test_a_storey_drawn_like_the_street_s_is_left_by_its_stairs(self):
        """One drawing used on the ground and above was judged by its street doors on every storey."""
        rooms = lambda *stairs: [RP.room("hall", "open_office", [0, 0, 20, 8], RP.door("N", 2), RP.door("N", 17), name="القاعة"),
                                 *(RP.room("s%d" % at, "stairs", [at, 8, 3, 6], RP.door("N", 1.5), name="الدرج", core_id="c%d" % at)
                                   for at in stairs)]
        for stairs, short in (((0,), True), ((0, 17), False)):
            model = RP.building([(at, "one", rooms(*stairs)) for at in range(3)], kind="office", site=(40, 40))
            with self.subTest(stairs=len(stairs)):
                told = exits_told(model, "EGRESS_EXITS_SHORT")
                self.assertEqual(bool(told), short)
                self.assertTrue(all(m.startswith("الدور الثاني، ") for m in told), told)

    def no_way_up(self):
        model = RP.house()
        model["floors"]["upper"]["rooms"] = [r for r in model["floors"]["upper"]["rooms"] if r["role"] != "stairs"]
        return model

    def test_a_hall_is_not_given_a_second_head_count(self):
        report = RP.review(shop_hall(RP.door("N", 3), size=(20, 15), role="showroom"))
        counted = {n["code"]: re.findall(r"\d+(?= شخص)", n["message"]) for n in report["issues"]}
        self.assertEqual(counted, {"EGRESS_EXITS_SHORT": ["55"], "ROOM_EXITS": ["49"]})


    def test_a_storey_just_over_the_limit_is_not_told_the_limit(self):
        """The independent check of 26 Dec 2026: 457 to 463 m² were told «49 people, and more than 49 need two stairs»."""
        for depth, count in ((22.7, []), (22.85, ["50"]), (23.1, ["50"]), (23.3, ["51"]), (28, ["61"])):
            with self.subTest(area=20 * depth):
                rooms = [RP.room("hall", "office", [0, 0, 20, depth], name="مكتب"), RP.room("st", "stairs", [20, 0, 3, 6], name="الدرج", core_id="s")]
                model = RP.building([(0, "g", copy.deepcopy(rooms)), (1, "f", rooms)], kind="office", site=(40, 40))
                notes = [f["ar"] for f in LS.check(model) if f["code"] == "EXIT_COUNT"]
                self.assertEqual([re.search(r"(\d+) شخصًا \(", n).group(1) for n in notes], count)


class Warehouses(unittest.TestCase):
    def test_exits_follow_the_halls_people(self):
        self.assertEqual([WP.exits_required(n) for n in (1, 49, 50, 500, 501, 1000, 1001)], [1, 1, 2, 2, 3, 3, 4])
        hall = one_hall_warehouse()["floors"]["ground"]["rooms"]
        self.assertEqual(WP.occupant_load(hall), 484, "150 x 150 m of storage at 46.5 m2 a person")
        print("PASS: the exits a hall needs follow its people (46.5 m2 a person in storage)")

    def test_a_production_hall_is_counted_as_people_at_work_not_as_a_store(self):
        """Audit of 25 Dec 2026: 1,200 m2 of production with one exit was approvable without a word.
        The figure is the same table's, not yet confirmed: told, and never a new block."""
        def factory(side, role="production"):
            plan = one_hall_warehouse()
            plan["meta"]["type"] = "factory"
            plan["floors"]["ground"]["rooms"][0].update(role=role, rect=[2, 2, side, side])
            return plan
        def short(plan):
            return next((f for f in WP.blocking_findings(plan) if f["code"] == "WAREHOUSE_EXITS_SHORT"), None)
        hall = factory(35)
        self.assertEqual(WP.occupant_load(hall["floors"]["ground"]["rooms"]), 132)
        note = short(hall)
        self.assertEqual(note["severity"], "advisory")
        for words in ("132 شخصًا", "صالات الإنتاج", "فيلزمه مخرجان على الأقل"):
            self.assertIn(words, note["message"])
        self.assertIsNone(short(factory(35, "storage")), "a store of that size keeps one exit")
        self.assertIsNone(short(factory(20)), "forty-three people leave by one door")
        big = short(factory(50))
        self.assertEqual(big["severity"], "error", "short even counted as a store: it blocked before and still does")
        for word in ("meeting", "meeting_room"):
            self.assertEqual(WP.occupant_load(factory(10, word)["floors"]["ground"]["rooms"]), 11, word)

    def test_the_people_of_an_open_office_are_counted_under_every_word_for_an_office(self):
        """A 600 m2 office beside a store with one exit: 70 people whichever word the designer used
        for the office. Only the words counted before block; the others are told."""
        def plan(role, kind):
            model = one_hall_warehouse()
            model["meta"]["type"] = kind
            store = model["floors"]["ground"]["rooms"][0]
            store.update(role="storage", rect=[2, 2, 30, 8])
            model["floors"]["ground"]["rooms"].append(
                {"id": "work", "name": "المكاتب", "role": role, "rect": [2, 10, 30, 20], "walls": "full"})
            return model
        for kind in ("factory", "warehouse"):
            for role, severity in (("office", "error"), ("meeting", "error"), ("open_office", "advisory"),
                                   ("staff_room", "advisory"), ("meeting_room", "advisory"), ("boardroom", "advisory")):
                with self.subTest(kind=kind, role=role):
                    model = plan(role, kind)
                    self.assertEqual(WP.occupant_load(model["floors"]["ground"]["rooms"]), 70)
                    note = next(f for f in WP.blocking_findings(model) if f["code"] == "WAREHOUSE_EXITS_SHORT")
                    self.assertEqual(note["severity"], severity)
                    self.assertEqual("فلا يمنع الاعتماد" in note["message"], severity == "advisory")

    def store_beside_a_yard(self, *gate, kind="warehouse", role="courtyard", docks=True, size=(18, 14), street=(), **yard):
        """A hall whose doors for people open onto the yard north of it, and those of ``street`` onto the street."""
        hall = RP.room("hall", {"office": "office", "factory": "production"}.get(kind, "storage"), [6, 12, *size],
                       RP.door("N", 3), RP.door("N", 14), *street, name="الصالة", windows=[RP.window("W", 4)])
        if docks and kind != "office":
            hall["docks"] = [{"id": "d", "edge": "S", "offset": 3.0, "width": 3.0, "height": 3.0, "count": 1}]
        own = RP.room("yard", role, [6, 4, 18, 8], *gate, name="الحوش الأمامي", **yard)
        return RP.building([(0, "ground", [hall, own])], kind=kind, site=(36, 50))

    def test_a_door_onto_a_yard_walled_all_round_is_no_way_out(self):
        """26 Dec 2026: with loading docks, a store whose every door opened onto a yard with no gate was approved,
        while an office in that yard was refused. The yard was dropped before the doors were read."""
        def exits(model):
            return [f for f in WP.blocking_findings(model) if f["code"] == "WAREHOUSE_NO_PERSONNEL_EXIT"]
        shut = {"no gate": {}, "a terrace": {"role": "terrace"}, "a truck court": {"role": "truck_court"},
                "a car park": {"role": "parking"}}
        for kind in ("warehouse", "factory", "cold_store"):
            for docks in (True, False):
                for case, more in shut.items():
                    with self.subTest(kind=kind, docks=docks, case=case):
                        model = self.store_beside_a_yard(kind=kind, docks=docks, **more)
                        report = RP.review(model)
                        self.assertFalse(report["can_approve"])
                        note, = [i for i in report["issues"] if i["code"] in ("WAREHOUSE_NO_PERSONNEL_EXIT", "NO_EXTERIOR_DOOR",
                                                                              "RESIDENTIAL_ACCESS_DISCONNECTED")]
                        self.assertEqual((note["code"], note["room_ref"]), ("WAREHOUSE_NO_PERSONNEL_EXIT", ["ground", "yard"]))
                        for words in ("في الدور الأرضي", "مساحة مغلقة بلا بوابة: «الحوش الأمامي»",
                                      "افتح بوابة في جدار «الحوش الأمامي» الشمالي الخارجي"):
                            self.assertIn(words, note["message"])
                for case, model in (
                        ("a gate for people", self.store_beside_a_yard(RP.door("N", 9, 1.2), kind=kind, docks=docks)),
                        ("a gate for trucks", self.store_beside_a_yard(RP.door("N", 9, 4.0), kind=kind, docks=docks)),
                        ("a car park with a gate", self.store_beside_a_yard(RP.door("N", 9, 4.0), kind=kind, docks=docks, role="parking")),
                        ("an open side", self.store_beside_a_yard(kind=kind, docks=docks, walls=["E", "W", "S"])),
                        ("no wall", self.store_beside_a_yard(kind=kind, docks=docks, walls=[])),
                        ("a door on the street", self.store_beside_a_yard(kind=kind, docks=docks, street=[RP.door("W", 9)]))):
                    with self.subTest(kind=kind, docks=docks, case=case):
                        self.assertEqual(exits(model), [])
                        travel, _ = WP.egress_measure(model["floors"]["ground"]["rooms"])
                        self.assertIsNotNone(travel, "the walk to that exit is measured")
        self.assertIn("NO_EXTERIOR_DOOR", RP.codes(RP.review(self.store_beside_a_yard(kind="office"))), "as an office")

    def test_a_yard_s_gate_is_no_truck_door_of_the_warehouse(self):
        """26 Dec 2026: with the gate in the plot's wall read as the yard's, a store with a receiving zone and
        no loading door was approved for it. The gate lets a truck onto the land, not into the building."""
        gate = RP.door("N", 9, 6, kind="roller", height=4)
        def told(*own, site=False, truck=False):
            model = self.store_beside_a_yard(*own, role="courtyard", docks=False, walls="full",
                                             street=(RP.door("S", 9, 4, kind="roller", height=4),) if truck else (RP.door("S", 9),))
            hall, yard = model["floors"]["ground"]["rooms"]
            hall["role"], yard["rect"] = "receiving", [6, .2, 18, 11.8]
            if site:
                model["site"].update(boundary_wall=True, features=[
                    {"kind": "gate", "id": "g", "name": "البوابة", "edge": "N", "span": [12, 18], "rect": [12, 0, 6, .2]}])
            return [(f["code"], f["severity"]) for f in WP.blocking_findings(model) if f["code"] == "WAREHOUSE_NO_LOADING_DOORS"]
        for case, found in (("no gate", told()), ("in the plot's wall", told(site=True)), ("the yard's own", told(gate))):
            self.assertEqual(found, [("WAREHOUSE_NO_LOADING_DOORS", "error")], case)
        self.assertEqual(told(gate, truck=True), [], "a truck door of the hall is one")

    def test_a_truck_door_onto_a_yard_with_its_own_gate_is_one(self):
        """26 Dec 2026: a hall whose roller door opens onto a walled truck park, a canopy or a porch that a truck
        enters by its gate was refused, «لا يوجد في المستودع أي باب تحميل»; the gate alone is still none."""
        gate, truck = RP.door("N", 9, 6, kind="roller", height=4), RP.door("N", 9, 4, kind="roller", height=4)
        def told(*own, role="parking", hall=(), site=False, hall_walls="full", walls="full", kind="warehouse"):
            model = self.store_beside_a_yard(*own, role=role, kind=kind, docks=False, walls=walls, street=(RP.door("S", 9),))
            store, yard = model["floors"]["ground"]["rooms"]
            store.update(role="receiving", walls=hall_walls)
            store["doors"] = [d for d in store["doors"] if d["edge"] != "N"] + [dict(d) for d in hall]
            yard["rect"] = [6, .2, 18, 11.8]
            if site:
                model["site"].update(boundary_wall=True, features=[
                    {"kind": "gate", "id": "g", "name": "البوابة", "edge": "N", "span": [12, 18], "rect": [12, 0, 6, .2]}])
            return [f["severity"] for f in WP.blocking_findings(model) if f["code"] == "WAREHOUSE_NO_LOADING_DOORS"]
        written = dict(truck, edge="S")                       # the same door, in the yard's own list
        for role in ("parking", "truck_parking", "canopy", "porch", "courtyard", "truck_court"):
            for kind in ("warehouse", "factory"):
                with self.subTest(role=role, kind=kind):
                    at = dict(role=role, kind=kind)
                    self.assertEqual(told(gate, hall=[truck], **at), [], "the yard's own gate")
                    if role not in ("canopy", "porch"):       # the plot's wall is a yard's, not that of a roofed space
                        self.assertEqual(told(hall=[truck], site=True, **at), [], "a gate in the plot's wall")
                    self.assertEqual(told(gate, written, **at), [], "the door written in the yard")
                    self.assertEqual(told(gate, written, hall_walls=None, **at), [], "into a zone with no walls stated")
                    self.assertEqual(told(hall=[truck], walls=["E", "W", "S"], **at), [], "a yard open to the street")
                    self.assertEqual(told(hall_walls=["E", "W", "S"], walls="none", **at), [], "a hall open to the yard")
                    self.assertEqual(told(gate, **at), ["error"], "the gate alone")
                    self.assertEqual(told(site=True, **at), ["error"], "the plot's gate alone")
                    self.assertEqual(told(hall=[truck], **at), ["error"], "a yard with no gate")
                    self.assertEqual(told(gate, hall=[RP.door("N", 9)], **at), ["error"], "a door for people")
                    for sides in (["E", "W"], ["E"], ["W"], ["N", "E", "W"], [], "none"):
                        for hall in ("none", None):
                            # The sheets draw the outline of a hall that lists no walls between it and the yard.
                            self.assertEqual(told(walls=sides, hall_walls=hall, **at), ["error"], "a hall with no list of walls")
                            self.assertEqual(told(written, walls=sides, hall_walls=hall, **at), [] if sides != ["N", "E", "W"] else ["error"],
                                             "its truck door written in the yard")

    def test_a_truck_reaches_a_yard_only_over_an_open_side_or_by_a_gate_it_fits(self):
        """26 Dec 2026: a yard walled on three sides with a 1.2 m gate for people counted as open to trucks, so
        a warehouse whose hall lies open to it was approved with no way in for one."""
        wide, narrow = RP.door("N", 9, WP.VEHICLE_DOOR_MIN_W), RP.door("N", 9, 1.2)
        def told(*own, role="parking", kind="warehouse", hall=(), walls=("N", "E", "W"), open_hall=True, beside=()):
            model = self.store_beside_a_yard(*own, role=role, kind=kind, docks=False, walls=list(walls), street=(RP.door("S", 9),))
            store, yard = model["floors"]["ground"]["rooms"]
            store.update(role="receiving", walls=["E", "W", "S"] if open_hall else "full")
            store["doors"] = [d for d in store["doors"] if d["edge"] != "N"] + [dict(d) for d in hall]
            yard["rect"] = [6, .2, 18, 11.8]
            model["floors"]["ground"]["rooms"] += beside
            return [f["severity"] for f in WP.blocking_findings(model) if f["code"] == "WAREHOUSE_NO_LOADING_DOORS"]
        def garden(z):                                        # behind the yard's west side, z m of it left open
            return RP.room("garden", "garden", [2, z, 4, 12 - z], walls="full", name="الحديقة")
        for role in ("parking", "truck_court", "yard", "canopy", "porch", "portico"):
            for kind in ("warehouse", "cold_store", "factory"):
                with self.subTest(role=role, kind=kind):
                    at = dict(role=role, kind=kind)
                    self.assertEqual(told(narrow, **at), ["error"], "a gate for people alone")
                    self.assertEqual(told(wide, **at), [], "a gate a truck fits")
                    self.assertEqual(told(wide, open_hall=False, **at), ["error"], "and a hall closed behind it")
                    self.assertEqual(told(walls="EW", **at), [], "open to the street")
                    self.assertEqual(told(walls="NE", beside=[garden(1.2)], **at), ["error"], "one metre left open")
                    self.assertEqual(told(walls="NE", beside=[garden(3.2)], **at), [], "three metres left open")
                    truck = dict(hall=[RP.door("N", 9, 4, kind="roller", height=4)], open_hall=False)
                    self.assertEqual(told(narrow, **truck, **at), [], "a truck door behind the narrow gate, as before")

    def test_a_truck_door_written_in_a_portico_leads_into_the_hall(self):
        """26 Dec 2026: the door written in the record of a canopy counted, in that of a portico, an arcade, a
        colonnade or a forecourt it did not: two lists said which roles are outside."""
        written = RP.door("S", 9, 4, kind="roller", height=4)
        for role in ("canopy", "portico", "arcade", "colonnade", "forecourt"):
            for kind in ("warehouse", "cold_store", "factory"):
                for walls in ([], ["E", "W"]):
                    for hall_walls in ("full", None):
                        with self.subTest(role=role, kind=kind, walls=walls, hall=hall_walls):
                            model = self.store_beside_a_yard(written, role=role, kind=kind, docks=False, walls=walls,
                                                             street=(RP.door("S", 9),))
                            store = model["floors"]["ground"]["rooms"][0]
                            store.update(role="receiving", walls=hall_walls)
                            store["doors"] = [d for d in store["doors"] if d["edge"] != "N"]
                            self.assertNotIn("WAREHOUSE_NO_LOADING_DOORS", [f["code"] for f in WP.blocking_findings(model)])

    def test_nobody_leaves_by_a_portico_the_sheets_draw_closed(self):
        """26 Dec 2026: the sheets draw the outline round a portico that lists no walls; a store whose only door
        for people opens under it was approved. With its walls listed it is open where the list says."""
        for role in ("portico", "arcade", "colonnade", "forecourt", "canopy"):
            for walls, shut in ((None, role != "canopy"), ("none", role != "canopy"), ([], False), (["E", "W"], False), ("full", True)):
                with self.subTest(role=role, walls=walls):
                    model = self.store_beside_a_yard(role=role, walls=walls)
                    before = copy.deepcopy(model)
                    told = [f["code"] for f in WP.blocking_findings(model) if f["code"] == "WAREHOUSE_NO_PERSONNEL_EXIT"]
                    self.assertEqual(told, ["WAREHOUSE_NO_PERSONNEL_EXIT"] if shut else [])
                    self.assertEqual(model, before, "the review changes no plan")
                    for note in WP.blocking_findings(model) if shut else ():
                        if note["code"] == "WAREHOUSE_NO_PERSONNEL_EXIT":
                            self.assertIn("مساحة مغلقة بلا بوابة: «", note["message"])

    def test_a_roofed_space_with_a_gate_is_not_told_it_has_none(self):
        """26 Dec 2026: the sheets drew a gate of 6 m in the portico, and the note said «بلا بوابة». Its gate is no
        exit of the hall, for the space is roofed and has a wall on every side: that is what the note says now."""
        for role in ("portico", "forecourt"):
            for walls in ("full", None):
                for case, gate, said in (("6 m", RP.door("N", 9, 6, kind="gate"), True), ("2.7 m", RP.door("N", 9, 2.7, kind="gate"), True),
                                         ("a roller", RP.door("N", 9, 2.5, kind="roller"), True), ("none", None, False)):
                    for street, code in (((), "WAREHOUSE_NO_PERSONNEL_EXIT"), ((RP.door("W", 9),), "WAREHOUSE_EXITS_SHORT")):
                        with self.subTest(role=role, walls=walls, gate=case, code=code):
                            model = self.store_beside_a_yard(*([gate] if gate else []), role=role, walls=walls, street=list(street),
                                                             size=(60, 45) if street else (18, 14))
                            model["site"] = {"w": 80, "d": 80}
                            note, = [f["message"] for f in WP.blocking_findings(model) if f["code"] == code]
                            self.assertEqual("مساحة تُعدّ مسقوفة وحولها جدران، فلا تُحسب بوابتها مخرجًا للصالة: «الحوش الأمامي»" in note, said, note)
                            self.assertEqual("بلا بوابة" in note, not said, note)
                            self.assertRegex(note, "أضف (بابًا|مخارج) للأفراد على (جدار خارجي|الجدران الخارجية) ?للصالة")

    def test_a_door_under_a_canopy_that_states_no_walls_is_a_way_out(self):
        """26 Dec 2026: a warehouse whose only door for people, or for trucks, opens under a canopy or a porch was
        refused: the canopy states no "walls", as the designer leaves it, and was read as a closed room."""
        truck, codes = RP.door("N", 9, 4, kind="roller", height=4), ("WAREHOUSE_NO_PERSONNEL_EXIT", "WAREHOUSE_NO_LOADING_DOORS")
        for kind in ("warehouse", "factory"):
            for role in ("canopy", "porch", "entrance_canopy", "entrance_porch", "guard_canopy", "loading_canopy"):
                for doors, code in (([RP.door("N", 3)], codes[0]), ([truck, RP.door("S", 9)], codes[1])):
                    for walls in ("absent", None, "none", [], "full"):
                        with self.subTest(kind=kind, role=role, code=code, walls=walls):
                            model = self.store_beside_a_yard(kind=kind, role=role, docks=code == codes[0], walls=walls)
                            hall, canopy = model["floors"]["ground"]["rooms"]
                            hall.update(role="receiving", doors=copy.deepcopy(doors))
                            if walls == "absent":
                                del canopy["walls"]
                            before = copy.deepcopy(model)
                            told = [f["code"] for f in WP.blocking_findings(model) if f["code"] in codes]
                            self.assertEqual(told, [code] if walls == "full" else [])
                            self.assertEqual(model, before, "the review changes no plan")

    def test_a_gate_in_the_plot_s_wall_is_the_gate_of_the_yard_behind_it(self):
        """26 Dec 2026: the designer is told to draw each gate in site.features, on the plot's edge. A warehouse,
        a shop and a home with their yard behind that gate were told «بلا بوابة» and refused."""
        def gate(start=8.0, end=12.0, edge="N", depth=24, **more):
            rect = {"N": [start, 0, end - start, .2], "S": [start, depth - .2, end - start, .2]}[edge]
            return dict({"kind": "gate", "id": "g", "name": "البوابة", "edge": edge, "span": [start, end], "rect": rect}, **more)

        def plan(kind, *gates, z=.2, wall=True, key="features", **yard):
            if kind == "villa":
                model = RP.house()
                for floor in model["floors"].values():
                    for room in floor["rooms"]:
                        room["rect"][0] += 4
                        room["rect"][1] += 6
                yard = dict({"name": "الحوش الأمامي"}, **yard)
                model["floors"]["ground"]["rooms"].append(RP.room("yard", "courtyard", [4, z, 12, 6 - z], **yard))
                model["site"] = {"w": 24, "d": 24}
            else:
                hall = RP.room("hall", {"retail": "shop"}.get(kind, "storage"), [4, 6, 18, 14], RP.door("N", 3), RP.door("N", 14),
                               name="الصالة", windows=[RP.window("W", 4)])
                own = RP.room("yard", "courtyard", [4, z, 18, 6 - z], name="الحوش الأمامي", **yard)
                model = RP.building([(0, "ground", [hall, own])], kind=kind, site=(30, 24))
            if wall is not None:
                model["site"]["boundary_wall"] = wall
            if wall:
                model["site"]["boundary_wall_h"] = 2.4
            if gates:
                model["site"][key] = [dict(g) for g in gates]
            return model

        def shut(model):
            before = copy.deepcopy(model)
            told = [i for i in RP.review(model)["issues"] if i["code"] in ("WAREHOUSE_NO_PERSONNEL_EXIT", "NO_EXTERIOR_DOOR", "EXIT_COUNT")]
            self.assertEqual(model, before, "the review changes no plan")
            return [i["code"] for i in told]
        for kind in ("warehouse", "factory", "retail", "villa"):
            for case, model in (
                    ("in the wall", plan(kind, gate())), ("no wall all round", plan(kind, gate(), wall=False)),
                    ("a wall not stated", plan(kind, gate(), wall=None)), ("in site.gates", plan(kind, gate(), key="gates")),
                    ("a yard at the edge", plan(kind, gate(), z=0, wall=False)),
                    ("a hand's breadth behind the wall", plan(kind, gate(), z=.5)),
                    ("for people", plan(kind, gate(8, 9.2))), ("half before the yard", plan(kind, gate(2, 5.2)))):
                with self.subTest(kind=kind, case=case):
                    self.assertEqual(shut(model), [])
            for case, model in (
                    ("no gate", plan(kind)), ("on another side", plan(kind, gate(edge="S"))),
                    ("beside the yard", plan(kind, gate(23, 23.9))), ("a slit", plan(kind, gate(8, 8.4))),
                    ("a wall of its own behind an alley", plan(kind, gate(), z=1.5)),
                    ("two places", plan(kind, gate(span=[14, 16])))):
                with self.subTest(kind=kind, case=case):
                    self.assertEqual(len(shut(model)), 1)
        # A warehouse draws no wall round a yard that states none, so nobody is shut in it.
        for kind, told in (("warehouse", 0), ("villa", 1)):
            model = plan(kind, wall=False)
            next(r for r in model["floors"]["ground"]["rooms"] if r["id"] == "yard").pop("walls", None)
            self.assertEqual(len(shut(model)), told, kind)
        # The gate is the ground's: a terrace over it has none.
        model = plan("villa", gate())
        upper = model["floors"]["upper"]["rooms"]
        self.assertIs(A.yards_drawn(model, "upper", upper), upper)

    def test_a_closed_yard_with_no_outside_wall_asks_for_a_door_not_a_gate(self):
        def side(rid, rect, *doors):
            return RP.room(rid, "storage", rect, *doors, name="مخزن " + rid)
        rooms = [side("a", [0, 0, 20, 6], RP.door("S", 10), RP.door("W", 5)), side("b", [0, 14, 20, 6], RP.door("N", 10), RP.door("W", 5)),
                 side("c", [0, 6, 6, 8], RP.door("N", 3), RP.door("E", 4)), side("d", [14, 6, 6, 8], RP.door("N", 3), RP.door("W", 4)),
                 RP.room("well", "courtyard", [6, 6, 8, 8], name="المنور")]
        rooms[0]["docks"] = [{"id": "d", "edge": "N", "offset": 3.0, "width": 3.0, "height": 3.0, "count": 1}]
        for room in rooms[:2]:
            room["doors"] = [d for d in room["doors"] if d["edge"] != "W"]
        model = RP.building([(0, "ground", rooms)], kind="warehouse", site=(30, 30))
        note, = [f for f in WP.blocking_findings(model) if f["code"] == "WAREHOUSE_NO_PERSONNEL_EXIT"]
        self.assertIn("مساحة مغلقة بلا بوابة: «المنور». أضف بابًا للأفراد على جدار خارجي", note["message"])
        self.assertNotIn("افتح بوابة", note["message"])

    def test_a_hall_with_one_way_out_and_one_into_a_closed_yard_is_told_why_it_is_short(self):
        def short(*gate):
            model = self.store_beside_a_yard(*gate, size=(60, 45), street=[RP.door("W", 9)])
            model["site"] = {"w": 80, "d": 80}
            return next((f for f in WP.blocking_findings(model) if f["code"] == "WAREHOUSE_EXITS_SHORT"), None)
        note = short()
        self.assertEqual(note["severity"], "error")
        for words in ("فيلزمه مخرجان على الأقل", "ولا يُعدّ مخرجًا باب يفتح على مساحة مغلقة بلا بوابة: «الحوش الأمامي»؛ افتح بوابة"):
            self.assertIn(words, note["message"])
        self.assertIsNone(short(RP.door("N", 9, 1.2)))

    def test_quick_generation_places_enough_exits_and_the_review_passes_them(self):
        for staff in (True, False):
            with self.subTest(staff_door=staff):
                out, notes = WP.place_openings(one_hall_warehouse(staff))
                rooms = out["floors"]["ground"]["rooms"]
                exits = WP.personnel_exits_of(rooms)
                self.assertGreaterEqual(len(exits), WP.exits_required(WP.occupant_load(rooms)))
                travel, _ = WP.egress_measure(rooms)
                self.assertLessEqual(travel[0], WP.EGRESS_TRAVEL_ONE_STOREY_M)
                self.assertFalse([f for f in WP.blocking_findings(out, HALL_BRIEF, [])
                                  if f["severity"] == "error" and f["topic"] == "egress"])
                self.assertTrue(any("بعدد يتبع مساحة الصالة ومسافة الهروب" in n for n in notes), notes)
                self.assertEqual(WP.place_openings(out), (out, []), "deterministic and idempotent")
        print("PASS: quick generation places as many exits as the hall's people and walk need")

    def test_the_walk_blocks_above_its_limit(self):
        hall = one_hall_warehouse()
        found = {f["code"]: f for f in WP.blocking_findings(hall, HALL_BRIEF, [])}
        self.assertEqual(found["WAREHOUSE_EGRESS_DISTANCE"]["severity"], "error")
        self.assertIn("والحد 122 م", found["WAREHOUSE_EGRESS_DISTANCE"]["message"], "one storey with 8 m walls")
        low = one_hall_warehouse()
        low["wall_h"] = 6.0
        self.assertIn("والحد 76 م", {f["code"]: f for f in WP.blocking_findings(low, HALL_BRIEF, [])}
                      ["WAREHOUSE_EGRESS_DISTANCE"]["message"])
        self.assertEqual(found["WAREHOUSE_EXITS_SHORT"]["severity"], "error")
        self.assertIn("ويتسع لنحو 484 شخصًا", found["WAREHOUSE_EXITS_SHORT"]["message"])
        self.assertIn("فيلزمه مخرجان على الأقل", found["WAREHOUSE_EXITS_SHORT"]["message"])
        self.assertNotIn("WAREHOUSE_EGRESS_DISTANCE", [n["code"] for n in WP.check(hall, [])],
                         "a finding of the review, no longer a planning note")
        print("PASS: a walk past 76 m (122 m on one tall storey) blocks")


class DeadEnds(unittest.TestCase):
    def test_measured_on_every_type_above_the_ground_and_advisory(self):
        cases = (("office", OFFICE_BRIEF, corridor_building("office", 3), "الدور الأول"),
                 ("school", "مدرسة من ثلاثة أدوار", corridor_building("school", 3, room_role="classroom"),
                  "الدور الأول"),
                 ("flats", "عمارة سكنية من خمسة أدوار",
                  corridor_building("residential", 5, unit="apartment_1", room_role="bedroom"), "الدور الثالث"))
        for name, brief, model, storey in cases:
            with self.subTest(name):
                [item] = LS.dead_ends(model)
                self.assertFalse(item["blocking"])
                self.assertIn("«corridor» في %s ممر مسدود الطرف: يمتد نحو 18.5 م" % storey, item["ar"])
                result = TR.review(model, brief)
                [shown] = [f for f in result["advisory"] if f["code"] == "EGRESS_DEAD_END"]
                self.assertTrue(shown["message"].endswith(LS.PLANNING_AR), shown["message"])
                self.assertNotIn("EGRESS_DEAD_END", [f["code"] for f in result["blocking"]])
                self.assertIn("type_dead_ends", result["checks"], "its row reads checked")
        print("PASS: the dead-end corridors are measured on every type, advisory")

    def test_a_warehouses_upper_office_storey_is_measured_too(self):
        office = corridor_building("office", 2)
        model = one_hall_warehouse()
        model["levels"].append({"id": "L1", "index": 1, "template": "offices"})
        model["floors"]["offices"] = office["floors"]["typ"]
        ran, found, _ = TR.findings(model, HALL_BRIEF)
        self.assertIn("dead_ends", ran)
        self.assertIn("EGRESS_DEAD_END", [f["code"] for f in found])
        print("PASS: a warehouse's office storey has its dead ends measured")

    def test_what_is_not_measured_reads_not_checked(self):
        one = corridor_building("office", 1)
        self.assertEqual(LS.dead_ends(one), [], "the ground storey's ways out are its outside doors")
        self.assertNotIn("type_dead_ends", TR.review(one, "مبنى مكاتب من دور واحد")["checks"])
        unmarked = corridor_building("residential", 5, room_role="bedroom")
        self.assertEqual(LS.dead_ends(unmarked), [], "flats not marked: no common corridor to tell apart")
        self.assertFalse(LS.dead_ends_measured(unmarked))
        flat_corridor = corridor_building("residential", 5, unit="apartment_1", room_role="bedroom")
        for room in flat_corridor["floors"]["typ"]["rooms"]:
            room["unit_id"] = "apartment_1"
        self.assertEqual(LS.dead_ends(flat_corridor), [], "a flat's own corridor is never one (plan B7)")
        three = corridor_building("residential", 3, unit="apartment_1", room_role="bedroom")
        self.assertEqual(LS.dead_ends(three), [], "a storey with one exit has no dead end to measure")
        print("PASS: a storey with nothing to measure says so")

    def test_the_old_measures_are_gone(self):
        self.assertNotIn("PLOT_DEAD_END_CORRIDOR", (ROOT / "acs_plot_rules.py").read_text(encoding="utf-8"))
        self.assertNotIn("PLOT_DEAD_END_CORRIDOR", (ROOT / "public/app/core/plot-rules.mjs").read_text(encoding="utf-8"))
        self.assertIn("EGRESS_DEAD_END", TR.REPLACED, "the packs' own count stays in shadow")
        self.assertNotRegex((ROOT / "acs_life_safety.py").read_text(encoding="utf-8"),
                            r"(?m)^\s*(?:import|from)\s+acs_typology_", "the sandbox copy keeps to the standard library")
        print("PASS: the plot rules' and packs' dead-end measures are replaced")


class Generation(unittest.TestCase):
    def test_the_manifest_plans_a_second_stair_from_four_storeys(self):
        brief = "عمارة سكنية من ٤ أدوار"
        four = manifest(brief, flat_rows(4, 8))
        stairs = sorted({z["core_id"] for z in four["zones"] if z["role"] == "stairs"})
        self.assertEqual(stairs, ["stairs_core", "stairs_core_2"])
        self.assertIn(LS.SECOND_STAIR_NOTE, four["envelope"]["meta"]["assumptions"])
        three = manifest("عمارة سكنية من ٣ أدوار", flat_rows(3, 6))
        self.assertEqual(sorted({z["core_id"] for z in three["zones"] if z["role"] == "stairs"}), ["stairs_core"])
        self.assertNotIn(LS.SECOND_STAIR_NOTE, three["envelope"]["meta"]["assumptions"])
        rules = P.resolve({"streets": [], "setbacks_m": {}, "parking": {"placement": "pilotis"},
                           "landing_entries": False}, brief, flat_rows(4, 6), "A")
        plotted = manifest(brief, flat_rows(4, 6), rules)
        by_template = {}
        for z in plotted["zones"]:
            if z["role"] == "stairs":
                by_template.setdefault(z["template"], set()).add(z["core_id"])
        self.assertTrue(by_template)
        self.assertTrue(all(cores == {"stairs_core", "stairs_core_2"} for cores in by_template.values()), by_template)
        self.assertIn(LS.SECOND_STAIR_NOTE, plotted["envelope"]["meta"]["assumptions"])
        print("PASS: the quick generator's zones carry a second stair from four storeys")

    def test_a_confirmed_floor_program_of_four_storeys_gets_its_second_stair(self):
        import acs_brief_reader as B
        fixtures = HERE / "fixtures" / "brief_reader"
        prog = json.loads((fixtures / "owner_program.json").read_text(encoding="utf-8"))
        prog["levels"].append(copy.deepcopy(prog["levels"][-1]))
        prog = B.validate_program(prog)
        brief = (fixtures / "owner_brief.txt").read_text(encoding="utf-8")
        rows = [{"id": m, "metric": m, "expected": v, "confirmed": True, "source": "inferred",
                 "evidence": m + ": " + str(v)}
                for m, v in (("site_width_m", 20), ("site_depth_m", 25), ("level_count", len(prog["levels"])),
                             ("building_width_m", 13), ("building_depth_m", 16))] + F.requirement_rows(prog)
        m = F.manifest(prog, brief, rows)
        self.assertIsNotNone(m)
        second = [z for z in m["zones"] if z.get("core_id") == "stairs_core_2"]
        self.assertEqual(len(second), len({l["template"] for l in m["envelope"]["levels"]}))
        planned = {r["id"] for _, rooms, _ in m["results"] for r in rooms}
        self.assertFalse(planned & {z["id"] for z in second}, "the planner places it, away from the first")
        self.assertIn(LS.SECOND_STAIR_NOTE, m["envelope"]["meta"]["assumptions"])
        print("PASS: a confirmed floor program of four storeys gets a second stair zone")

    def test_the_planner_prompt_asks_for_it(self):
        seen = []

        def stop(text, **kw):
            seen.append(text)
            raise RuntimeError("stop")
        for levels, asked in ((4, True), (3, False)):
            seen.clear()
            brief = "عمارة سكنية من %d أدوار فيها قبو" % levels   # «قبو»: no manifest, the full outline
            with patch.object(U, "call_llm", side_effect=stop), self.assertRaises(Exception):
                S.generate_plan_candidate(brief, flat_rows(levels, 2 * levels), "A", 8)
            self.assertEqual(LS.SECOND_STAIR_PROMPT in seen[0], asked, levels)
        self.assertEqual([LS.second_stair_needed(n) for n in (1, 3, 4, 6, "4", None)],
                         [False, False, True, True, False, False])
        # With FB-13's named lift: both lines, the lift beside the first stair.
        import acs_apartment_quality as Q
        seen.clear()
        with patch.object(U, "call_llm", side_effect=stop), self.assertRaises(Exception):
            S.generate_plan_candidate("عمارة سكنية من 5 أدوار فيها قبو ومصعد", flat_rows(5, 10), "A", 8)
        self.assertIn(LS.SECOND_STAIR_PROMPT, seen[0])
        self.assertIn(Q.LIFT_NAMED_PROMPT, seen[0])
        self.assertIn("بجوار الدرج الأول", LS.SECOND_STAIR_PROMPT)
        print("PASS: the quick generator's prompt asks for a second stair from four storeys, and keeps a named lift")

    def test_the_ai_designer_is_asked_for_it(self):
        text = re.sub(r"\s+", " ", (ROOT / "acs_agent_designer.py").read_text(encoding="utf-8"))
        self.assertIn("a building of flats, alone or above shops, of four storeys or more (the street storey counted) needs a second, "
                      "separate stair", text)
        self.assertIn("each with its own core_id and the same rect on every floor from the ground up", text)
        self.assertIn("no point is more than 76 m walk from the nearest", text)
        self.assertIn("blocking_findings(b, brief, requirements)", text)
        import acs_apartment_quality as Q
        self.assertIn("about %.1f x %.1f m on wall centrelines unless the brief gives its size" % Q.LIFT_TARGET_M, text,
                      "the lift's planning size, as FB-13 gives the quick generator")
        print("PASS: the AI designer's instruction asks for the second stair, the lift's size and the warehouse exits")


if __name__ == "__main__":
    unittest.main(verbosity=2)
