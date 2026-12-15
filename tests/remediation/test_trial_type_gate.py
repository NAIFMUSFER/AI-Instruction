"""Readiness FB-01 (D1-14): clinics and hospitals are closed during the trial.

Owner decision: a type whose engineering checks are not complete is closed on every
path (the signed-in chips, the designer, quick generation, brief reading, uploads
and imports, examples, AI edits of a saved plan), refused on the server by the type
the request RESOLVES to (acs_type_scopes.closed_request), not by a word: a villa
with a home clinic, or a school with a school clinic, is not refused. The refusal
comes before any job row, quota or paid call, and names the owner's request in his
own words. A plan whose type only the reading of his uploaded file can tell is held
to that type when it is admitted: the reading may run, nothing paid follows it, and
nothing is saved.

No network and no paid call: the provider entry (acs_understand.call_llm), the job
runner, the designer's start and the chat edit are fakes that count their calls.
Run: ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_trial_type_gate.py
"""
from __future__ import annotations

import asyncio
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

import acs_brief_reader as BRIEF  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
import acs_plan_sources as SRC  # noqa: E402
import acs_programs as P  # noqa: E402
import acs_ready_examples as READY  # noqa: E402
import acs_type_scopes as TS  # noqa: E402
import acs_understand as U  # noqa: E402
import acs_workspace_http as WORK  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402

PROJECT = "11111111-1111-4111-8111-111111111111"
ACTOR = "22222222-2222-4222-8222-222222222222"
JOB = "33333333-3333-4333-8333-333333333333"
SOURCE = "44444444-4444-4444-8444-444444444444"
FIXTURES = HERE / "fixtures"

# Written for this test, in the way an owner types a request.
CLINIC = "أبغى عيادة أسنان صغيرة في حي النرجس، فيها استقبال وانتظار وثلاث غرف كشف."
HOSPITAL = "نبي مستشفى خاص من ثلاثة أدوار فيه طوارئ وغرف مرضى وغرفتا عمليات."
# The owner's words the message quotes: the clause that names the type, cut to
# about sixty characters (acs_programs.json "trial_closed".words_max).
CLOSED = {"clinic": (CLINIC, "أبغى عيادة أسنان صغيرة في حي النرجس"),
          "hospital": (HOSPITAL, "نبي مستشفى خاص من ثلاثة أدوار فيه طوارئ")}
# A clinic inside another building is not a clinic building: never refused.
HOME_CLINIC = "أبغى فيلا من دورين فيها عيادة منزلية صغيرة ومجلس رجال وأربع غرف نوم."
SCHOOL_CLINIC = "مدرسة ابتدائية من دورين فيها عيادة مدرسية ومكتبة واثنا عشر فصلًا."
NOT_CLOSED = {"villa": HOME_CLINIC, "school": SCHOOL_CLINIC}
TRIAL = "غير متاح في الفترة التجريبية بعد لأن فحوصه الهندسية لم تكتمل"


def clinic_model():
    return json.loads((FIXTURES / "healthcare" / "clinic_compliant.json").read_text(encoding="utf-8"))


def generate(brief, **extra):
    return dict({"action": "generate", "job_id": JOB, "brief": brief,
                 "requirements": [{"id": "width", "metric": "site_width_m", "expected": 20, "source": "requested",
                                   "evidence": "20", "confirmed": True}],
                 "expected_head": None, "option": "A", "confirmed": True, "max_provider_calls": 3}, **extra)


def read(brief):
    return {"action": "read_brief", "job_id": JOB, "brief": brief, "confirmed": True, "max_provider_calls": 1}


def held(brief):
    return {"action": "design_rows", "brief": brief}


def design(brief, **extra):
    return dict({"action": "design", "job_id": JOB, "brief": brief, "expected_head": None, "confirmed": True},
                **extra)


class Runner:
    """The job runner the paid generation goes through: it counts every call."""
    def __init__(self, building=None):
        self.building, self.calls = building, []

    def run(self, target, kwargs, **controls):
        self.calls.append(target)
        if self.building is None:
            raise AssertionError("a paid generation was started")
        return {"building": copy.deepcopy(self.building), "provider_calls": 1}


class Store:
    """A store that records every request: a refused start writes and reads nothing."""
    def __init__(self):
        self.requests = []

    def _request(self, method, path, payload=None, **kwargs):
        self.requests.append((method, path))
        return []

    def _signed_rpc(self, *args):
        self.requests.append(("RPC",) + args[:1])
        return {}


def sqlite_store():
    temp = tempfile.TemporaryDirectory()
    db = SQLitePlanStore(Path(temp.name) / "plans.sqlite3")
    db.create_project(PROJECT, owner_id=ACTOR)
    return temp, SQLitePlanStoreAdapter(db)


def save_head(st, building, brief):
    """A version saved before the trial closed its type (no admission gate)."""
    ws = S.workspace(st, PROJECT, ACTOR)
    revision = ws.propose(building, brief=brief, requirements=[], expected_head=None, note="V1")
    st.save_revision(PROJECT, actor_id=ACTOR, revision=revision, expected_head=None)
    return revision.id


class ProviderCount(unittest.TestCase):
    """Every test runs with the provider entry counting its calls; none may happen."""
    def setUp(self):
        self.provider_calls = []
        patcher = patch.object(U, "call_llm", side_effect=lambda *a, **k: self.provider_calls.append(1) or "{}")
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        self.assertEqual(self.provider_calls, [], "no paid provider call")

    def refused(self, call, words=None):
        with self.assertRaises(PlanError) as caught:
            call()
        self.assertEqual(caught.exception.code, "TRIAL_TYPE_CLOSED", str(caught.exception))
        message = str(caught.exception)
        self.assertIn(TRIAL, message)
        if words:
            self.assertIn(words, message, "the message names the owner's request in his words")
        return message


class TheResolvedTypeDecides(ProviderCount):
    def test_a_clinic_and_a_hospital_are_read_as_closed_with_the_owners_words(self):
        for type_id, (brief, words) in CLOSED.items():
            with self.subTest(type_id):
                found = TS.closed_request(brief)
                self.assertEqual(found["type"], type_id)
                self.assertIn(words, found["message"])
                self.assertTrue(found["message"].startswith("طلبت تصميم " + TS.type_name(type_id) + " («"))
        print("PASS: a clinic and a hospital resolve to closed types, said in the owner's words")

    def test_a_clinic_inside_another_building_is_not_refused(self):
        for type_id, brief in NOT_CLOSED.items():
            with self.subTest(type_id):
                self.assertEqual(P.read_type(brief)["type"], type_id)
                self.assertTrue(P.read_type(brief)["confident"])
                self.assertIsNone(TS.closed_request(brief))
                self.assertEqual(TS.closed_tie(brief), "")
        print("PASS: «فيلا فيها عيادة منزلية» and «مدرسة فيها عيادة مدرسية» are not refused")

    def test_the_owners_choice_wins_over_his_words(self):
        self.assertEqual(TS.closed_request("أبغى مبنى من دورين على أرض 20 × 30 م", "clinic")["type"], "clinic")
        self.assertIsNone(TS.closed_request(CLINIC, "villa"), "an open type he chose is his building")
        self.assertIsNone(TS.closed_request(CLINIC + "\nنوع المبنى: فيلا"), "the designer's answer line")
        print("PASS: the owner's own choice of type decides")

    def test_words_tied_with_an_open_type_are_asked_not_refused(self):
        brief = "أبغى فيلا وعيادة على أرض 20 × 30 م"
        self.assertIsNone(TS.closed_request(brief))
        question = TS.closed_tie(brief)
        self.assertIn("هل تقصد", question)
        self.assertIn("«عيادة» غير متاح في الفترة التجريبية بعد.", question)
        with self.assertRaises(PlanError) as caught:
            DW.design_command(design(brief))
        self.assertEqual(caught.exception.code, "TYPE_CHOICE_NEEDED")
        with self.assertRaises(PlanError) as caught:
            S.generation_command(generate(brief))
        self.assertEqual(caught.exception.code, "TYPE_CHOICE_NEEDED")
        self.assertIn("«عيادة» غير متاح", str(caught.exception))
        print("PASS: words that tie a closed type with an open one are asked about")


class EveryServerPathRefuses(ProviderCount):
    def test_quick_generation_resume_and_a_kept_version(self):
        for type_id, (brief, words) in CLOSED.items():
            with self.subTest(type_id):
                temp, st = sqlite_store()
                with temp:
                    runner = Runner()
                    self.refused(lambda: S.generate_and_save(st, PROJECT, ACTOR, generate(brief), runner=runner),
                                 words)
                    self.assertEqual(runner.calls, [], "the fake provider was never called")
                    self.assertIsNone(S.workspace(st, PROJECT, ACTOR).head, "nothing saved")
                self.refused(lambda: S.job_command(generate(brief, resume_job_id=JOB)), words)
                self.refused(lambda: S.generation_command(generate(brief), kept=True), words)
                self.refused(lambda: S.generation_command(generate("أبغى مبنى من دورين", building_type=type_id)))
        print("PASS: quick generation, a resumed job and a kept version refuse a clinic and a hospital")

    def test_the_http_starts_refuse_before_any_row_or_quota(self):
        for type_id, (brief, words) in CLOSED.items():
            for command in (generate(brief), read(brief)):
                with self.subTest(type_id, action=command["action"]):
                    store = Store()
                    middleware = WORK.WorkspaceMiddleware(None)
                    with patch.object(middleware, "_admit", side_effect=AssertionError("a job was admitted")) as admit:
                        self.refused(lambda: asyncio.run(middleware._start({}, store, PROJECT, ACTOR, command)),
                                     words)
                    self.assertEqual(store.requests, [], "no job row, no quota, no read")
                    self.assertEqual(admit.call_count, 0)
        print("PASS: the workspace's generate and brief-reading starts refuse before any row or quota")

    def test_brief_reading(self):
        for type_id, (brief, words) in CLOSED.items():
            with self.subTest(type_id):
                self.refused(lambda: BRIEF.read_command(read(brief)), words)
        print("PASS: the paid brief reading refuses a clinic and a hospital")

    def test_the_designer_start_and_its_confirmation(self):
        for type_id, (brief, words) in CLOSED.items():
            with self.subTest(type_id):
                self.refused(lambda: DW.design_command(design(brief)), words)
                self.refused(lambda: DW.held_rows(held(brief)), words)
                store = Store()
                middleware = WORK.WorkspaceMiddleware(None)
                with patch.object(WORK.DESIGNER, "enabled", return_value=True), \
                        patch.object(WORK.DESIGNER, "begin", side_effect=AssertionError("a design began")) as begin:
                    self.refused(lambda: asyncio.run(middleware._start_design(store, PROJECT, ACTOR, design(brief))),
                                 words)
                self.assertEqual(begin.call_count, 0, "the designer was never started")
                self.assertEqual(store.requests, [])
        print("PASS: the AI designer's start and its confirmation refuse a clinic and a hospital")

    def test_an_ai_edit_of_a_saved_clinic(self):
        temp, st = sqlite_store()
        with temp:
            save_head(st, clinic_model(), "مجمع عيادات من دور واحد")
            ws = S.workspace(st, PROJECT, ACTOR)
            command = {"action": "chat_edit", "job_id": JOB, "expected_head": ws.head, "confirmed": True,
                       "max_provider_calls": 2, "notes": [{"text": "وسّع الانتظار"}]}
            import acs_plan_chat_orchestration as CHAT
            with patch.object(CHAT, "execute_isolated_persisted_chat_edit",
                              side_effect=AssertionError("a paid edit started")) as edit:
                message = self.refused(lambda: S.chat_and_save(st, PROJECT, ACTOR, command))
                middleware = WORK.WorkspaceMiddleware(None)
                with patch.object(WORK, "_read_job", return_value=None), \
                        patch.object(middleware, "_admit", side_effect=AssertionError("a job was admitted")):
                    self.refused(lambda: asyncio.run(middleware._start({}, st, PROJECT, ACTOR, command)))
            self.assertEqual(edit.call_count, 0)
            self.assertIn("طلبت تعديل مخطط عيادة", message)
            self.assertEqual(len(S.workspace(st, PROJECT, ACTOR).history()), 1, "the saved version stays")
        print("PASS: an AI edit of a saved clinic is refused before the paid edit")

    def test_an_example_of_a_closed_type_is_not_opened(self):
        row = {"id": "clinic", "label": "مجمع عيادات", "brief": "مجمع عيادات من دور واحد", "requirements": [],
               "model": clinic_model()}
        temp, st = sqlite_store()
        with temp, patch.object(READY, "_load", return_value=row):
            message = self.refused(lambda: READY.open_example(st, PROJECT, ACTOR, "clinic"))
            self.assertIn("طلبت فتح مثال عيادة", message)
            self.assertIsNone(S.workspace(st, PROJECT, ACTOR).head)
        print("PASS: an example of a clinic is not opened")


def source_row():
    return {"id": SOURCE, "project_id": PROJECT, "created_by": ACTOR, "name": "plan.png", "media_type": "image/png",
            "byte_size": 10, "sha256": "a" * 64, "page": 1, "page_count": 1, "preview_sha256": "b" * 64,
            "preview_media_type": "image/png"}


def picture():
    import io
    from PIL import Image
    out = io.BytesIO()
    Image.new("RGB", (16, 16), "white").save(out, format="PNG")
    return out.getvalue()


class UploadsAndImports(ProviderCount):
    def upload(self, brief):
        return generate(brief, source_id=SOURCE, source_mode="preserve")

    def test_an_upload_whose_words_name_a_clinic_is_refused_before_its_reading(self):
        for type_id, (brief, words) in CLOSED.items():
            with self.subTest(type_id):
                temp, st = sqlite_store()
                with temp, patch.object(SRC, "read_source", return_value=(source_row(), picture())):
                    runner = Runner()
                    self.refused(lambda: S.generate_and_save(st, PROJECT, ACTOR, self.upload(brief), runner=runner),
                                 words)
                    self.assertEqual(runner.calls, [], "no reading either")
        print("PASS: an upload whose words name a clinic or a hospital is refused before any reading")

    def test_a_drawing_read_as_a_clinic_is_not_saved_and_nothing_paid_follows(self):
        temp, st = sqlite_store()
        with temp, patch.object(SRC, "read_source", return_value=(source_row(), picture())), \
                patch.object(SRC, "prior_reading", return_value=None):
            runner = Runner(clinic_model())
            message = self.refused(lambda: S.generate_and_save(st, PROJECT, ACTOR, self.upload("اقرأ مخططي المرفوع كما هو"),
                                                               runner=runner))
            self.assertEqual(runner.calls, ["acs_plan_sources:candidate"], "the reading alone ran")
            self.assertIn("قرأنا مخططك المرفوع فوجدناه مخطط عيادة", message)
            self.assertIsNone(S.workspace(st, PROJECT, ACTOR).head, "nothing saved")
        # The failed job says it in plain Arabic, and offers no paid resume.
        job = WORK._job_view({"id": JOB, "state": "FAILED", "error_code": "TRIAL_TYPE_CLOSED",
                              "resume_command": self.upload("اقرأ مخططي")})["job"]
        self.assertIn(TRIAL, job["error_message"])
        self.assertFalse(job["can_resume"])
        self.assertIn(TRIAL, DW.failure_message("TRIAL_TYPE_CLOSED"))
        print("PASS: a drawing read as a clinic is not saved; the reading was the only call")

    def test_an_earlier_reading_of_a_clinic_is_not_reused_and_no_reading_follows(self):
        temp, st = sqlite_store()
        with temp:
            head = save_head(st, clinic_model(), "اقرأ مخططي المرفوع")
            prior = {"project_id": PROJECT, "job_id": JOB, "revision_id": head, "created_at": "2026-12-01T00:00:00Z",
                     "same_project": True}
            runner = Runner(clinic_model())
            with patch.object(SRC, "prior_reading", return_value=prior), \
                    patch.object(SRC, "source_receipt", return_value=None), \
                    patch.object(SRC, "read_source", return_value=(source_row(), picture())):
                command = dict(self.upload("اقرأ مخططي المرفوع"), expected_head=head)
                self.refused(lambda: S.generate_and_save(st, PROJECT, ACTOR, command, runner=runner))
            self.assertEqual(runner.calls, [], "the refusal of the earlier reading starts no paid reading")
            self.assertEqual(len(S.workspace(st, PROJECT, ACTOR).history()), 1)
        print("PASS: an earlier reading of a clinic is not saved again, and no paid reading follows")

    def test_a_design_drawn_from_an_uploaded_clinic_is_not_saved(self):
        import acs_agent_designer as AD
        temp, st = sqlite_store()
        with temp:
            row = {"id": JOB, "expected_head": None,
                   "resume_command": {"brief": DW.PLAN_BRIEF, "action": "design", "source_id": SOURCE}}
            self.refused(lambda: DW.admit(st, PROJECT, ACTOR, row, AD.normalise_building(clinic_model())))
            self.assertIsNone(S.workspace(st, PROJECT, ACTOR).head)
        print("PASS: a design drawn from an uploaded clinic is not saved")


class OpenTypesAreNotRefused(ProviderCount):
    def test_a_home_clinic_and_a_school_clinic_go_ahead_on_every_path(self):
        for type_id, brief in NOT_CLOSED.items():
            with self.subTest(type_id):
                for call in (lambda: S.generation_command(generate(brief, building_type=type_id)),
                             lambda: BRIEF.read_command(read(brief)),
                             lambda: DW.design_command(design(brief)),
                             lambda: DW.held_rows(held(brief))):
                    try:
                        call()
                    except PlanError as exc:
                        self.assertNotIn(exc.code, ("TRIAL_TYPE_CLOSED", "TYPE_CHOICE_NEEDED"), str(exc))
        print("PASS: a villa with a home clinic and a school with a school clinic are not refused")


if __name__ == "__main__":
    unittest.main(verbosity=2)
