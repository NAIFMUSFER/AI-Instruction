"""Readiness FB-01 (D1-15, D1-32, D1-89): the interim life-safety gate.

Owner decision: until a licensed office confirms the Saudi values, the escape
findings stop acceptance («الاعتماد») on every path: too few stairs (EXIT_COUNT),
stairs too close together (EXIT_SEPARATION), and a warehouse's escape distance and
missing exits (WAREHOUSE_EGRESS_DISTANCE, WAREHOUSE_NO_PERSONNEL_EXIT,
WAREHOUSE_HALL_NO_EXIT). The plan is still saved and shown as a draft
«غير قابل للاعتماد»: a generation is never thrown away or turned into a failed job
by them. The message names the rule in plain Arabic and says its threshold is an
assumption. A version approved before keeps its approval. D1-89: a plan read from
the owner's file is held to the same blocking set as a generated one.

The buildings: a five-storey block of flats over one stair, and a 150 x 150 m
warehouse of one hall (with one staff door, and with none). Each goes through
quick generation, the AI designer's admission, an uploaded drawing and an AI edit
of the saved draft, then the approval command.

No network and no paid call: the job runner and the provider entry are fakes.
Run: ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_interim_exit_gate.py
"""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))
os.environ.setdefault("ACS_ENV", "test")

import acs_agent_designer as AD  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
import acs_plan_sources as SRC  # noqa: E402
import acs_type_review as TR  # noqa: E402
import acs_understand as U  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_bridge import existing_geometry_verifier  # noqa: E402
from acs_plan_lock_binding import PlanLockWorkspace  # noqa: E402
from acs_plan_persisted_commands import execute_persisted_plan_command  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402
from test_chat_edit_launch import provider  # noqa: E402
from test_trial_type_gate import ACTOR, JOB, PROJECT, SOURCE, Runner, generate, picture, source_row  # noqa: E402

CORPUS = HERE / "fixtures" / "study_182" / "models.json"
# Written for this test.
FLATS_BRIEF = "عمارة سكنية من خمسة أدوار فيها درج واحد ومصعد، وفي كل دور شقتان."
HALL_BRIEF = "مستودع من صالة واحدة 150 × 150 م بارتفاع 8 م، وستة أبواب تحميل على الواجهة الشمالية."
UPLOAD_BRIEF = "اقرأ مخططي المرفوع كما هو"
RULES = {
    "EXIT_COUNT": "كل دور سكني من الدور الرابع فما فوق يلزمه درجان منفصلان للهروب",
    "WAREHOUSE_EGRESS_DISTANCE": "يلزم ألا يزيد مسار الهروب من أبعد نقطة في المستودع إلى أقرب مخرج على 76 م",
    "WAREHOUSE_NO_PERSONNEL_EXIT": "يلزم المستودع باب للأفراد يُخرج منه إلى الخارج",
}
ASSUMPTION = "الحد المستخدم في هذه القاعدة افتراض تخطيطي حتى يؤكد مكتب هندسي مرخّص القيمة السعودية المعتمدة."
# A rule with no number (review N1): its holding approval is the assumption.
ASSUMPTION_RULE = "اعتبار هذه الملاحظة مانعة للاعتماد افتراض مؤقت حتى يؤكد مكتب هندسي مرخّص الاشتراط السعودي المعتمد."
NO_THRESHOLD = {"WAREHOUSE_NO_PERSONNEL_EXIT", "WAREHOUSE_HALL_NO_EXIT"}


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


def program(model):
    """(brief, requirements) that confirm the plan's own programme (its room area),
    so that nothing but its own checks can hold it."""
    occupied = [level for level in model["levels"] if level.get("kind") != "roof"]
    area = sum(r["rect"][2] * r["rect"][3] for level in occupied for r in model["floors"][level["template"]]["rooms"])
    return ("Synthetic total canonical room area %s square metres." % area,
            [{"id": "area", "metric": "building_target_area_m2", "expected": area, "source": "requested",
              "evidence": str(area)}])


CASES = (("flats", five_storey_flats, FLATS_BRIEF, "EXIT_COUNT"),
         ("hall", one_hall_warehouse, HALL_BRIEF, "WAREHOUSE_EGRESS_DISTANCE"),
         ("hall without a door", lambda: one_hall_warehouse(False), HALL_BRIEF, "WAREHOUSE_NO_PERSONNEL_EXIT"))
# The type the owner chooses before his drawing is read (FB-01 re-review: an upload needs one).
UPLOAD_TYPE = {"flats": "apartment", "hall": "warehouse", "hall without a door": "warehouse"}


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

    def assertHeldAsDraft(self, st, head, code, **approve_extra):
        """Saved and shown as a draft; the gate's finding names the rule and its
        assumption; approval is refused; the version stays a draft."""
        view = S.view(st, PROJECT, ACTOR)
        self.assertEqual(view["head"], head, "the plan is saved and is the version shown")
        self.assertEqual([h["state"] for h in view["history"] if h["revision_id"] == head], ["DRAFT"])
        self.assertTrue(view["review_packet"], "the draft's review is there to read")
        self.assertEqual(view["acceptance_gate"]["label_ar"], "غير قابل للاعتماد")
        self.assertIn("مسودةً يمكنك عرضها وتعديلها", view["acceptance_gate"]["line_ar"])
        self.assertIn(code, view["acceptance_gate"]["codes"])
        [item] = [f for f in view["review_findings"] if f.get("acceptance_gate") and f["code"] == code]
        self.assertTrue(item["message"].startswith("غير قابل للاعتماد: " + RULES[code]), item["message"])
        self.assertIn("افتراض", item["message"])
        self.assertTrue(item["message"].endswith(ASSUMPTION_RULE if code in NO_THRESHOLD else ASSUMPTION), item["message"])
        self.assertFalse(view["authority"]["can_approve_concept"])
        with self.assertRaises(PlanError) as refused:
            self.approve(st, head, **approve_extra)
        self.assertEqual(refused.exception.code, "PLAN_NOT_READY")
        after = S.view(st, PROJECT, ACTOR)
        self.assertEqual(after["head"], head)
        self.assertEqual([h["state"] for h in after["history"]], ["DRAFT"] * len(after["history"]))
        self.assertIsNone(after["baseline"], "nothing approved")


class EveryPathKeepsTheDraftAndRefusesApproval(Gate):
    def test_quick_generation(self):
        for name, build, brief, code in CASES:
            with self.subTest(name):
                st = self.store(name)
                runner = Runner(build())
                # FB-15: reviewed before it ends, the quick generation ends «needs repair»,
                # never a success: the draft saved, the gate's finding in its list.
                with self.assertRaises(S.PlanNeedsRepair) as needs:
                    S.generate_and_save(st, PROJECT, ACTOR, generate(brief), runner=runner)
                head = needs.exception.revision_id
                self.assertIn(code, {b["code"] for b in needs.exception.blocking})
                self.assertEqual(len(runner.calls), 1, "one generation, saved, not retried or discarded")
                self.assertHeldAsDraft(st, head, code)
        print("PASS: quick generation saves the draft, ends «needs repair»; its approval is refused")

    def test_the_ai_designer(self):
        for name, build, brief, code in CASES:
            with self.subTest(name):
                st = self.store(name)
                row = {"id": JOB, "expected_head": None, "resume_command": {"brief": brief}}
                head = DW.admit(st, PROJECT, ACTOR, row, AD.normalise_building(build()))
                self.assertHeldAsDraft(st, head, code)
        print("PASS: the AI designer's design is saved as a draft; its approval is refused")

    def test_an_uploaded_drawing(self):
        for name, build, _brief, code in CASES:
            with self.subTest(name):
                st = self.store(name)
                with patch.object(SRC, "read_source", return_value=(source_row(), picture())), \
                        patch.object(SRC, "prior_reading", return_value=None):
                    head = S.generate_and_save(st, PROJECT, ACTOR,
                                               generate(UPLOAD_BRIEF, source_id=SOURCE, source_mode="preserve",
                                                        building_type=UPLOAD_TYPE[name]),
                                               runner=Runner(build()))
                self.assertHeldAsDraft(st, head, code, acknowledge_transcription=True)
        print("PASS: an uploaded drawing is saved as a draft; its approval is refused")

    def test_an_ai_edit_of_the_draft(self):
        import acs_generation_job as JOBS

        def rename(building):
            for floor in building["floors"].values():
                for room in floor["rooms"]:
                    if room.get("id") == "hall":
                        room["name"] = "صالة التخزين"
        st = self.store("edit")
        # FB-15: the held quick draft ends «needs repair»; the edit starts from it.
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
        self.assertHeldAsDraft(st, head, "WAREHOUSE_EGRESS_DISTANCE")
        print("PASS: an AI edit of a held draft is saved; its approval is refused too")


class TheGateIsSeparateFromTheChecks(Gate):
    def test_the_finding_is_the_only_thing_that_holds_these_plans(self):
        """With the gate off, each plan is approvable: the gate alone holds it."""
        for name, build, _brief, code in CASES:
            with self.subTest(name):
                model = build()
                text, requirements = program(model)
                for gate in (TR.GATE_CODES, frozenset()):
                    ws = PlanLockWorkspace(existing_geometry_verifier)
                    with patch.object(TR, "GATE_CODES", gate):
                        rev = ws.propose(copy.deepcopy(model), brief=text, requirements=requirements,
                                         expected_head=None, note="t")
                        review = ws.review(rev.id)
                    if gate:
                        self.assertFalse(review["can_approve"])
                        self.assertEqual([i["code"] for i in review["issues"] if not i.get("acceptance_gate")], [])
                    else:
                        self.assertTrue(review["can_approve"], review["issues"])
        print("PASS: the escape finding alone holds each plan")

    def test_the_rules_named_in_the_gate_are_the_owners_list(self):
        self.assertEqual(TR.GATE_CODES, frozenset({"EXIT_COUNT", "EXIT_SEPARATION", "WAREHOUSE_EGRESS_DISTANCE",
                                                   "WAREHOUSE_NO_PERSONNEL_EXIT", "WAREHOUSE_HALL_NO_EXIT"}))
        for code in TR.GATE_CODES:
            item = TR.gate_item({"code": code, "message": "في المخطط.", "severity": "error"})
            self.assertTrue(item["acceptance_gate"])
            self.assertIn("افتراض", item["message"])
            self.assertTrue(item["message"].startswith("غير قابل للاعتماد: "))
            self.assertNotRegex(item["message"], r"[A-Za-z]{3,}", "plain Arabic, no code names")
        print("PASS: the gate holds the owner's five escape findings, each with its assumption")

    def test_a_rule_with_no_number_says_its_holding_is_the_assumption(self):
        """Review N1: «الحد المستخدم…» only after a rule with a threshold."""
        cases = (("EXIT_COUNT", "دور فوق الأرضي بلا درج يصل إليه، ويحتاج درجًا واحدًا على الأقل.", "كل دور فوق الأرضي يلزمه درج", ASSUMPTION_RULE),
                 ("EXIT_COUNT", "دور سكني فوق الثالث يحتاج مخرجين (درجين منفصلين) وفيه 1 فقط.", "من الدور الرابع فما فوق", ASSUMPTION),
                 ("EXIT_COUNT", "دور يتجاوز 49 شخصًا (600 م² ÷ 9.3) يحتاج مخرجين (درجين منفصلين) وفيه 1 فقط.", "يتجاوز عدد شاغليه 49 شخصًا", ASSUMPTION),
                 ("EXIT_SEPARATION", "البابان متقاربان.", "ثلث قطر الدور", ASSUMPTION),
                 ("WAREHOUSE_EGRESS_DISTANCE", "مسار الهروب 80 م.", "أقرب مخرج على", ASSUMPTION),
                 ("WAREHOUSE_NO_PERSONNEL_EXIT", "لا باب للأفراد.", "باب للأفراد", ASSUMPTION_RULE),
                 ("WAREHOUSE_HALL_NO_EXIT", "الصالة بلا مخرج.", "مخرج للأفراد على جدارها", ASSUMPTION_RULE))
        for code, message, rule, assumption in cases:
            with self.subTest(code=code, message=message):
                text = TR.gate_item({"code": code, "message": message, "severity": "error"})["message"]
                self.assertIn(rule, text)
                self.assertTrue(text.endswith(assumption), text)
                self.assertIn("افتراض", text)
        print("PASS: a rule with no number says its holding approval is the assumption; a threshold says the threshold")

    def test_a_version_approved_before_keeps_its_approval(self):
        """A version approved before the gate existed is not re-reviewed by it (D1-99
        is the owner's choice)."""
        model = five_storey_flats()
        text, requirements = program(model)
        ws = PlanLockWorkspace(existing_geometry_verifier)
        with patch.object(TR, "GATE_CODES", frozenset()):
            rev = ws.propose(model, brief=text, requirements=requirements, expected_head=None, note="t")
            ws.approve(rev.id, expected_head=rev.id, actor_label="before FB-01", confirmed=True,
                       acknowledge_concept_only=True)
        review = ws.review(rev.id)
        self.assertTrue(review["can_approve"], review["issues"])
        self.assertNotIn("acceptance_gate", review)
        self.assertIn("EXIT_COUNT", [a["code"] for a in review["advisories"]], "still told, as before")
        print("PASS: a version approved before keeps its approval")


class AnUploadedPlanIsHeldToTheSameBlockingSet(Gate):
    def test_an_uploaded_school_with_too_few_exits_cannot_be_approved(self):
        """D1-89: the reading of the owner's file no longer turns the type rules'
        blocking findings into advisories (study corpus education-04: a school
        whose classrooms have too few exits)."""
        st = self.store("school")
        with patch.object(SRC, "read_source", return_value=(source_row(), picture())), \
                patch.object(SRC, "prior_reading", return_value=None):
            head = S.generate_and_save(st, PROJECT, ACTOR,
                                       generate(UPLOAD_BRIEF, source_id=SOURCE, source_mode="preserve",
                                                building_type="school"),
                                       runner=Runner(corpus("education-04")))
        view = S.view(st, PROJECT, ACTOR)
        self.assertEqual(view["head"], head, "saved")
        self.assertIn("EGRESS_EXITS_SHORT", [f["code"] for f in view["review_findings"]
                                             if f.get("severity") != "advisory"])
        with self.assertRaises(PlanError) as refused:
            self.approve(st, head, acknowledge_transcription=True)
        self.assertEqual(refused.exception.code, "PLAN_NOT_READY")
        drawn = TR.review(corpus("education-04"), UPLOAD_BRIEF, transcription=True)
        self.assertIn("EGRESS_EXITS_SHORT", [f["code"] for f in drawn["blocking"]])
        print("PASS: an uploaded plan with a blocking type finding cannot be approved")


if __name__ == "__main__":
    unittest.main(verbosity=2)
