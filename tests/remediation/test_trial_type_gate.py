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
from types import SimpleNamespace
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


def hospital_model():
    return json.loads((FIXTURES / "healthcare" / "hospital_compliant.json").read_text(encoding="utf-8"))


def residence_model():
    """A plan that names no type and shows none: the clinic's walls, its type taken off
    and every room a bedroom (its clinical rooms would make it a clinic: room_type)."""
    model = clinic_model()
    model["meta"].pop("type", None)
    model["meta"].pop("building_type", None)
    for floor in model["floors"].values():
        for n, room in enumerate(floor["rooms"], 1):
            room["name"], room["role"] = "غرفة نوم %d" % n, "bedroom"
    return model


# Review B1: a clinic or a hospital named in words the type reader does not weigh
# (the reviewer's table), with the type each resolves to.
VOCABULARY = (
    ("أبغى مستوصف من دورين فيه استقبال وصيدلية وست غرف كشف.", "clinic"),
    ("مستشفي صغير من دورين فيه طوارئ", "hospital"),
    ("عياده اسنان صغيره فيها استقبال وانتظار", "clinic"),
    ("أبغى عيادتين أسنان صغيرتين", "clinic"),
    ("مركز صحي أولي من دور واحد فيه استقبال وغرف كشف وصيدلية", "clinic"),
    ("مركز رعاية صحية أولية", "clinic"),
    ("مركز غسيل كلى", "clinic"),
    ("مركز أشعة ومختبر", "clinic"),
    ("Medical center with 6 consultation rooms", "clinic"),
)
# Review S2: a hospital named as a place is not a hospital request.
NEAR_A_HOSPITAL = ("سكن للأطباء من ثلاثة أدوار قرب المستشفى", "مبنى سكن ممرضات من أربعة أدوار تابع لمستشفى")
# The review's «checked and found correct» list stays as it was: not refused.
STILL_OPEN = ("فيلا فيها عيادة منزلية صغيرة", "مدرسة ابتدائية فيها عيادة مدرسية", "مدرسة ابتدائية فيها مركز صحي وملعب",
              "فندق من ستة أدوار فيه عيادة صغيرة", "عمارة سكنية من أربعة أدوار، في الأرضي عيادات",
              "مبنى تجاري فيه محلات وعيادات", "مستودع أدوية ومستلزمات طبية", "صيدلية كبيرة", "دار رعاية مسنين")
# An open «نوع المبنى: …» line (the designer's answer line, or one pasted) over hospital words.
TYPE_LINE_OVER_A_HOSPITAL = "مستشفى عام ٥٠ سرير فيه طوارئ وعمليات\nنوع المبنى: فيلا"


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


def a_member():
    """The project is the caller's: whose it is comes before a word of his is read (audit 25-12)."""
    return patch.object(WORK.SERVICE, "workspace", return_value=SimpleNamespace(head=None))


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

    def test_the_quick_start_asks_what_the_page_asks(self):
        # Points tie the chalets with their hall; the name he gave first settles it. The page asked nothing,
        # and the server refused the start with a question he had never seen.
        out = {"brief": "شاليهات بمسبح وقاعة مناسبات ومواقف للسيارات"}
        reading = TS.tie_reading(out["brief"])
        self.assertEqual(reading["score"], reading["runner_up_score"], "the points still tie")
        S._building_type(out)
        for brief in ("مجمع مكاتب لشركة تدير عيادات أسنان", "أبغى فيلا وعيادة على أرض 20 × 30 م"):
            with self.subTest(brief), self.assertRaises(PlanError) as caught:
                S._building_type({"brief": brief})
            self.assertEqual(caught.exception.code, "TYPE_CHOICE_NEEDED")
            self.assertIn("«عيادة» غير متاح", str(caught.exception))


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
                    with a_member(), \
                            patch.object(middleware, "_admit", side_effect=AssertionError("a job was admitted")) as admit:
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

    def test_brief_reading_honours_the_chosen_type_as_generation_does(self):
        # Review S2: the reader page sends the project's chosen type (brief-reader.mjs);
        # an open type he chose is his building, a closed one is refused, as generation_command.
        def outcome(call):
            try:
                call()
            except PlanError as exc:
                return exc.code
            return None
        for brief, _ in list(CLOSED.values()) + [(b, None) for b in NEAR_A_HOSPITAL]:
            for chosen in ("villa", "apartment", "clinic", "hospital", "VILLA"):
                with self.subTest(brief, chosen=chosen):
                    read_as = outcome(lambda: BRIEF.read_command(dict(read(brief), building_type=chosen)))
                    generated_as = outcome(lambda: S.generation_command(generate(brief, building_type=chosen)))
                    self.assertEqual(read_as == "TRIAL_TYPE_CLOSED", generated_as == "TRIAL_TYPE_CLOSED")
                    self.assertEqual(read_as == "TRIAL_TYPE_CLOSED", chosen.lower() in ("clinic", "hospital"))
        self.assertEqual(BRIEF.read_command(dict(read(CLOSED["clinic"][0]), building_type="VILLA"))["building_type"],
                         "villa")
        for wrong in ("castle", 7, ""):
            with self.subTest(wrong=wrong):
                self.assertEqual(outcome(lambda: BRIEF.read_command(dict(read(CLOSED["clinic"][0]),
                                                                          building_type=wrong))),
                                 "INVALID_BUILDING_TYPE")
        print("PASS: the brief reading takes the chosen type as generation does: an open one is his building")

    def test_the_designer_start_and_its_confirmation(self):
        for type_id, (brief, words) in CLOSED.items():
            with self.subTest(type_id):
                self.refused(lambda: DW.design_command(design(brief)), words)
                self.refused(lambda: DW.held_rows(held(brief)), words)
                store = Store()
                middleware = WORK.WorkspaceMiddleware(None)
                with a_member(), patch.object(WORK.DESIGNER, "enabled", return_value=True), \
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

    def test_an_edit_of_a_residence_near_a_hospital_is_not_refused(self):
        # Review S2: a saved plan that names no type of its own and shows none (a
        # residence: residence_model) whose brief names a hospital as a place. Its AI
        # edit is read as every save reads it, and goes ahead.
        for brief in NEAR_A_HOSPITAL:
            with self.subTest(brief):
                temp, st = sqlite_store()
                with temp:
                    save_head(st, residence_model(), brief)
                    self.assertIsNone(S.refuse_closed_head(S.workspace(st, PROJECT, ACTOR)))
        print("PASS: an AI edit of a residence near a hospital is not refused as a hospital")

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
    def upload(self, brief, **extra):
        return generate(brief, source_id=SOURCE, source_mode="preserve", **extra)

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
            # The owner chose an open type; the drawing read is a clinic, and its own type wins.
            message = self.refused(lambda: S.generate_and_save(
                st, PROJECT, ACTOR, self.upload("اقرأ مخططي المرفوع كما هو", building_type="villa"), runner=runner))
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
                command = dict(self.upload("اقرأ مخططي المرفوع", building_type="villa"), expected_head=head)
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


class TheClosedVocabulary(ProviderCount):
    """Review B1: the closure reads the closed vocabulary (building_words.other_use, the
    programs' strong words and trial_closed.words, with ة/ه and the dual), on every start."""
    def test_each_word_of_the_review_is_refused_on_every_start(self):
        for brief, type_id in VOCABULARY:
            with self.subTest(brief):
                found = TS.closed_request(brief)
                self.assertEqual(found and found["type"], type_id)
                self.assertTrue(found["words"], "the owner's own words are quoted")
                self.refused(lambda: S.generation_command(generate(brief)), found["words"])
                self.refused(lambda: DW.design_command(design(brief)), found["words"])
                self.refused(lambda: DW.held_rows(held(brief)), found["words"])
                if len(brief.strip()) >= 20:
                    self.refused(lambda: BRIEF.read_command(read(brief)), found["words"])
                temp, st = sqlite_store()
                with temp:
                    runner = Runner()
                    self.refused(lambda: S.generate_and_save(st, PROJECT, ACTOR, generate(brief), runner=runner))
                    self.assertEqual(runner.calls, [], "no paid generation")
        print("PASS: «مستوصف», «مستشفي», «عياده», «عيادتين», «مركز صحي», «مركز رعاية صحية», «مركز غسيل كلى», "
              "«مركز أشعة» and \"medical center\" are refused before any paid call")

    def test_a_hospital_named_as_a_place_is_not_a_hospital_request(self):
        for brief in NEAR_A_HOSPITAL:
            with self.subTest(brief):
                self.assertIsNone(TS.closed_request(brief))
                self.assertIsNone(TS.closed_request(brief + "\nنوع المشروع: سكني"))
                for call in (lambda: S.generation_command(generate(brief)), lambda: BRIEF.read_command(read(brief)),
                             lambda: DW.design_command(design(brief))):
                    try:
                        call()
                    except PlanError as exc:
                        self.assertNotEqual(exc.code, "TRIAL_TYPE_CLOSED", str(exc))
        self.assertEqual(TS.closed_request("نبي مستشفى قرب البحر من ثلاثة أدوار")["type"], "hospital",
                         "a hospital he asks for is still one")
        print("PASS: «سكن للأطباء قرب المستشفى» and «سكن ممرضات تابع لمستشفى» are not refused")

    def test_what_was_right_before_stays_right(self):
        for brief in STILL_OPEN:
            with self.subTest(brief):
                self.assertIsNone(TS.closed_request(brief))
        print("PASS: a home or school clinic, a hotel's clinic, clinics on a ground floor, a medicine store, "
              "a pharmacy and a care home are not refused")

    def test_the_message_says_how_to_choose_another_type_and_never_repeats_the_type_word(self):
        message = TS.closed_request("مستشفى")["message"]
        self.assertTrue(message.startswith("طلبت تصميم مستشفى، وهذا النوع"), message)
        self.assertTrue(message.endswith("وإن كنت تقصد نوعًا آخر فاختر نوع المبنى فوق الوصف ثم أعد الطلب."), message)
        self.assertEqual(TS.closed_note({"type": "villa", "runner_up": "clinic"}),
                         "نوع «عيادة» غير متاح في الفترة التجريبية بعد.")
        print("PASS: the refusal ends with how to choose another type; «مستشفى» is not said twice")

    def test_a_tie_offers_only_the_open_type(self):
        question = TS.closed_tie("أبغى فيلا وعيادة على أرض 20 × 30 م")
        self.assertEqual(question, "هل تقصد «فيلا» أم نوعًا آخر؟ نوع «عيادة» غير متاح في الفترة التجريبية بعد.")
        with self.assertRaises(PlanError) as caught:
            S.generation_command(generate("أبغى فيلا وعيادة على أرض 20 × 30 م"))
        self.assertEqual(str(caught.exception), question + " اختر نوع المبنى فوق الوصف ثم أعد الطلب.")
        print("PASS: a tie asks about the open type and says the closed one")


class ThePlansOwnTypeIsTheLastCheck(ProviderCount):
    """Review B1: every admission, designer or quick, upload or brief, checks the saved
    plan's own type last (a designer job already running at deploy time included)."""
    def admit(self, brief, building, **resume):
        import acs_agent_designer as AD
        temp, st = sqlite_store()
        with temp:
            row = {"id": JOB, "expected_head": None, "resume_command": dict({"brief": brief, "action": "design"}, **resume)}
            message = self.refused(lambda: DW.admit(st, PROJECT, ACTOR, row, AD.normalise_building(building)))
            self.assertIsNone(S.workspace(st, PROJECT, ACTOR).head, "nothing saved")
        return message

    def test_a_design_of_a_brief_driven_clinic_or_hospital_is_not_saved(self):
        for brief, building, name in (("أبغى مستوصف من دورين فيه استقبال وصيدلية وست غرف كشف.", clinic_model(), "عيادة"),
                                      ("مستشفي صغير من دورين فيه طوارئ", hospital_model(), "مستشفى"),
                                      ("مركز صحي أولي من دور واحد فيه استقبال وغرف كشف وصيدلية", clinic_model(), "عيادة"),
                                      ("أبغى فيلا من دورين على أرض 20 × 30 م", hospital_model(), "مستشفى")):
            with self.subTest(brief):
                message = self.admit(brief, building)
                self.assertIn("وجدنا أن المخطط لمبنى " + name, message)
        print("PASS: a design returned as a clinic or a hospital is not saved, whatever its brief said")

    def test_an_open_type_line_over_hospital_words_is_held_by_the_designs_own_type(self):
        self.assertIsNone(TS.closed_request(TYPE_LINE_OVER_A_HOSPITAL), "the owner's answer line decides the request")
        DW.design_command(design(TYPE_LINE_OVER_A_HOSPITAL))            # accepted: the line is his choice
        self.admit(TYPE_LINE_OVER_A_HOSPITAL, hospital_model())
        print("PASS: «نوع المبنى: فيلا» over hospital words: the design returned as a hospital is not saved")

    def test_a_plan_that_names_its_type_in_words_is_held_to_it(self):
        for words, type_id in (("polyclinic", "clinic"), ("medical_center", "clinic"), ("مستوصف", "clinic"),
                               ("Hospital", "hospital"), ("villa", None), ("مبنى سكن قرب المستشفى", None)):
            with self.subTest(words):
                self.assertEqual(TS.closed_plan({"meta": {"type": words}}, "", "villa"), type_id)
        self.assertEqual(TS.closed_plan({"meta": {}}, "أبغى مستوصف من دورين فيه استقبال"), "clinic",
                         "a plan that names no type is held to his words")
        self.assertIsNone(TS.closed_plan({"meta": {}}, "أبغى مستوصف من دورين فيه استقبال", "apartment"))
        print("PASS: the plan's own type comes first; a plan with none is held to the owner's choice, else his words")

    def test_a_quick_result_of_a_closed_type_is_not_saved(self):
        temp, st = sqlite_store()
        with temp:
            runner = Runner(clinic_model())
            message = self.refused(lambda: S.generate_and_save(
                st, PROJECT, ACTOR, generate("أبغى عمارة سكنية من ثلاثة أدوار", building_type="apartment"),
                runner=runner))
            self.assertEqual(len(runner.calls), 1, "the generation ran (a job from before the closure)")
            self.assertIn("وجدنا أن المخطط لمبنى عيادة", message)
            self.assertIsNone(S.workspace(st, PROJECT, ACTOR).head, "nothing saved")
        print("PASS: a quick result whose own type is closed is not saved")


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


# ── FB-01 re-review ──────────────────────────────────────────────────────────
UPLOAD_TYPE = P.REGISTRY["trial_closed"]["upload_type_ar"]


def upload_design(brief="", **extra):
    return design(brief, source_id=SOURCE, source_mode="preserve", source_read={"scale": {"kind": "extent"}}, **extra)


def villa_with_a_doctors_room():
    """A residence with one «غرفة طبيب» (and a home clinic): one clinical kind, not a clinic."""
    model = residence_model()
    rooms = model["floors"]["ground"]["rooms"]
    rooms[0]["name"], rooms[0]["role"] = "غرفة طبيب", "office"
    rooms[1]["name"], rooms[1]["role"] = "عيادة منزلية", "office"
    return model


class AnUploadNamesItsTypeFirst(ProviderCount):
    """Re-review (new, high): an uploaded clinic plan was saved and approvable when
    nothing named its type. Any upload-mode start needs the owner's type first (free);
    building.json, else program.json, else the plan's rooms are read at admission."""
    def code(self, call):
        try:
            call()
        except PlanError as exc:
            return exc.code, str(exc)
        return None, ""

    def test_an_upload_start_without_a_type_is_refused_free_before_any_row_or_paid_call(self):
        quick = generate(TS.closed_request("") or "اقرأ مخططي المرفوع كما هو", source_id=SOURCE, source_mode="preserve")
        self.assertEqual(self.code(lambda: S.generation_command(quick)), ("UPLOAD_TYPE_NEEDED", UPLOAD_TYPE))
        self.assertEqual(self.code(lambda: DW.design_command(upload_design())), ("UPLOAD_TYPE_NEEDED", UPLOAD_TYPE))
        self.assertIn("لم يُرسل أي طلب إلى الذكاء الاصطناعي", UPLOAD_TYPE)
        temp, st = sqlite_store()
        with temp, patch.object(SRC, "read_source", side_effect=AssertionError("the file was read")):
            runner = Runner(clinic_model())
            self.assertEqual(self.code(lambda: S.generate_and_save(st, PROJECT, ACTOR, quick, runner=runner))[0],
                             "UPLOAD_TYPE_NEEDED")
            self.assertEqual(runner.calls, [], "no reading")
            self.assertIsNone(S.workspace(st, PROJECT, ACTOR).head)
        for start in ("quick", "design"):
            with self.subTest(start):
                store, middleware = Store(), WORK.WorkspaceMiddleware(None)
                with a_member(), \
                        patch.object(middleware, "_admit", side_effect=AssertionError("a job was admitted")), \
                        patch.object(WORK.DESIGNER, "enabled", return_value=True), \
                        patch.object(WORK.DESIGNER, "begin", side_effect=AssertionError("a design began")):
                    call = (lambda: asyncio.run(middleware._start({}, store, PROJECT, ACTOR, quick))) if start == "quick" \
                        else (lambda: asyncio.run(middleware._start_design(store, PROJECT, ACTOR, upload_design())))
                    self.assertEqual(self.code(call)[0], "UPLOAD_TYPE_NEEDED")
                self.assertEqual(store.requests, [], "no job row, no quota, no read")
        # A resumed job and a kept version were accepted when they started: not asked again.
        self.assertNotEqual(self.code(lambda: S.generation_command(dict(quick, resume_job_id=JOB)))[0], "UPLOAD_TYPE_NEEDED")
        self.assertNotEqual(self.code(lambda: S.generation_command(quick, kept=True))[0], "UPLOAD_TYPE_NEEDED")
        print("PASS: an upload start with no type chosen is refused free, before any row, reading or design")

    def test_the_chosen_type_of_an_upload_is_checked_like_any_choice(self):
        for chosen in ("clinic", "hospital", "Clinic"):
            with self.subTest(chosen):
                self.refused(lambda: S.generation_command(generate("اقرأ مخططي", source_id=SOURCE, source_mode="preserve",
                                                                   building_type=chosen)))
                self.refused(lambda: DW.design_command(upload_design(building_type=chosen)))
        self.assertEqual(self.code(lambda: DW.design_command(upload_design(building_type="castle")))[0],
                         "INVALID_BUILDING_TYPE")
        out = DW.design_command(upload_design(building_type="VILLA"))
        self.assertEqual((out["building_type"], out["brief"]), ("villa", DW.PLAN_BRIEF))
        self.assertEqual(S.generation_command(generate("اقرأ مخططي", source_id=SOURCE, source_mode="preserve",
                                                       building_type="mosque"))["building_type"], "mosque")
        print("PASS: a closed type chosen for an upload is refused; an open one is taken")

    def test_the_reviewers_uploaded_clinic_is_refused_before_saving_whatever_its_label(self):
        import acs_agent_designer as AD
        for label in ("clinic", "healthcare", "health_center", "medical", "outpatient", "dispensary", None):
            with self.subTest(label):
                model = clinic_model()
                model["meta"].pop("building_type", None)
                if label is None:
                    model["meta"].pop("type", None)
                else:
                    model["meta"]["type"] = label
                raw = json.dumps(model, ensure_ascii=False).encode("utf-8")
                self.assertEqual(self.code(lambda: DW.parsed_building(raw))[0], "TRIAL_TYPE_CLOSED")
                for chosen in ("villa", None):
                    temp, st = sqlite_store()
                    with temp:
                        resume = {"brief": DW.PLAN_BRIEF, "action": "design", "source_id": SOURCE}
                        if chosen:
                            resume["building_type"] = chosen
                        row = {"id": JOB, "expected_head": None, "resume_command": resume}
                        self.refused(lambda: DW.admit(st, PROJECT, ACTOR, row, AD.normalise_building(model)))
                        self.assertIsNone(S.workspace(st, PROJECT, ACTOR).head, "nothing saved")
        print("PASS: an uploaded clinic is refused before it is saved, with any label or none")

    def test_a_villa_with_a_doctors_room_is_saved(self):
        import acs_agent_designer as AD
        model = villa_with_a_doctors_room()
        self.assertIsNone(TS.room_type(model), "one «غرفة طبيب» and a home clinic are not a clinic")
        building = DW.parsed_building(json.dumps(model, ensure_ascii=False).encode("utf-8"))
        for chosen in ("villa", None):
            with self.subTest(chosen):
                temp, st = sqlite_store()
                with temp:
                    resume = {"brief": DW.PLAN_BRIEF, "action": "design", "source_id": SOURCE}
                    if chosen:
                        resume["building_type"] = chosen
                    row = {"id": JOB, "expected_head": None, "resume_command": resume}
                    revision = DW.admit(st, PROJECT, ACTOR, row, AD.normalise_building(copy.deepcopy(building)))
                    self.assertEqual(S.workspace(st, PROJECT, ACTOR).head, revision, "saved")
        print("PASS: a villa with one doctor's room is saved")

    def test_a_paid_design_keeps_the_type_he_chose_at_its_saving(self):
        """27 December 2026: offices, chosen as offices, for a company that runs dental clinics. The start
        took his choice; the saving read the words again and refused the finished, paid design as a clinic.
        Without a choice the words name offices too, so they close nothing; a clinic alone still does."""
        import acs_agent_designer as AD
        words = "مجمع مكاتب من 3 أدوار لشركة تدير عيادات أسنان."
        self.assertEqual(DW.design_command(design(words, building_type="office"))["building_type"], "office")
        for chosen, saved, said in (("office", True, words), (None, True, words), (None, False, "مستوصف من 3 أدوار.")):
            with self.subTest(chosen=chosen, said=said):
                temp, st = sqlite_store()
                with temp:
                    resume = {"brief": said, "action": "design", **({"building_type": chosen} if chosen else {})}
                    row = {"id": JOB, "expected_head": None, "resume_command": resume}
                    admit = lambda: DW.admit(st, PROJECT, ACTOR, row, AD.normalise_building(residence_model()))
                    if not saved:       # no choice and no type on the plan: his words decide, as before
                        self.refused(admit)
                        continue
                    revision = admit()
                    ws = S.workspace(st, PROJECT, ACTOR)
                    self.assertEqual(ws.head, revision, "saved")
                    self.assertEqual(TS.plan_type(ws.get(revision).model), chosen, "the plan says his choice")
                    self.assertIsNone(S.refuse_closed_head(ws), "and his next written edit is not refused either")
        temp, st = sqlite_store()
        with temp:                      # a clinic drawn under «مكاتب» is still a clinic
            row = {"id": JOB, "expected_head": None,
                   "resume_command": {"brief": words, "action": "design", "building_type": "office"}}
            self.refused(lambda: DW.admit(st, PROJECT, ACTOR, row, AD.normalise_building(clinic_model())))
        print("PASS: a paid design is saved under the type its owner chose")

    def test_program_json_names_the_type_when_building_json_does_not(self):
        raw = json.dumps(residence_model(), ensure_ascii=False).encode("utf-8")
        for program, closed in (({"building_type": "عيادة أسنان"}, True),
                                ({"building_type": {"value": "مستوصف", "basis": "stated"}}, True),
                                ({"building": {"type": "polyclinic"}}, True),
                                ({"type": "health_center"}, True),
                                ({"building_type": "فيلا"}, False), ({"building_type": "nursing_home"}, False),
                                ({}, False), (None, False)):
            with self.subTest(program):
                body = None if program is None else json.dumps(program, ensure_ascii=False).encode("utf-8")
                code = self.code(lambda: DW.parsed_building(raw, body))[0]
                self.assertEqual(code == "TRIAL_TYPE_CLOSED", closed, code)
        # building.json's own open type wins over program.json's words.
        typed = residence_model()
        typed["meta"]["type"] = "villa"
        self.assertIsNone(self.code(lambda: DW.parsed_building(json.dumps(typed).encode("utf-8"),
                                                               json.dumps({"building_type": "clinic"}).encode()))[0])
        # The run's newest program.json is read with its building.json; a missing or unreadable one is no type.
        files = [{"filename": "program.json", "file_id": "p1", "size_bytes": 40},
                 {"filename": "building.json", "file_id": "b1", "size_bytes": len(raw)},
                 {"filename": "program.json", "file_id": "p2", "size_bytes": 40}]
        bodies = {"b1": raw, "p1": json.dumps({"building_type": "villa"}).encode(),
                  "p2": json.dumps({"building_type": "مستشفى"}, ensure_ascii=False).encode("utf-8")}
        with patch.object(DW.D, "outputs", return_value=files), \
                patch.object(DW.D, "download", side_effect=lambda s, fid, c, **k: ({}, bodies[fid])):
            self.assertEqual(self.code(lambda: DW._building("s", PROJECT, None))[0], "TRIAL_TYPE_CLOSED")
        with patch.object(DW.D, "outputs", return_value=files[:2]), \
                patch.object(DW.D, "download", side_effect=lambda s, fid, c, **k: ({}, bodies[fid])):
            self.assertIsInstance(DW._building("s", PROJECT, None), dict, "program.json says villa")
        with patch.object(DW.D, "outputs", return_value=files[1:2] + [dict(files[2], size_bytes=10 ** 7)]), \
                patch.object(DW.D, "download", side_effect=lambda s, fid, c, **k: ({}, bodies[fid])):
            self.assertIsInstance(DW._building("s", PROJECT, None), dict, "a program.json too large is not read")
        print("PASS: program.json's type counts when building.json names none")

    def test_health_labels_and_clinical_rooms_name_a_closed_plan(self):
        for label in ("health_center", "healthcare", "medical", "outpatient", "dispensary", "primary_care",
                      "medical office", "medical_office"):
            with self.subTest(label):
                self.assertEqual(TS.plan_closed({"meta": {"type": label}}), "clinic")
                self.assertEqual(TS.closed_plan({"meta": {"type": label}}, "", "villa"), "clinic")
        self.assertEqual(TS.plan_closed({"meta": {"type": "day_surgery"}}), "hospital")
        self.assertIsNone(TS.plan_closed({"meta": {"type": "nursing_home"}}), "a nursing home is not closed")

        def rooms(*names):
            return {"meta": {}, "floors": {"ground": {"rooms": [{"id": "r%d" % i, "name": n} for i, n in enumerate(names)]}}}
        self.assertEqual(TS.room_type(rooms("غرفة كشف 1", "قسم الطوارئ", "مجلس")), "clinic")
        self.assertEqual(TS.room_type(rooms("غرفة الكشف", "الأشعة")), "clinic")
        self.assertEqual(TS.room_type(rooms("جناح التنويم", "غرفة كشف")), "hospital")
        self.assertEqual(TS.room_type(rooms("غرفة عمليات", "مختبر طبي")), "hospital")
        self.assertEqual(TS.room_type({"floors": {"g": {"rooms": [{"role": "exam_room"}, {"role": "x_ray"}]}}}), "clinic")
        for one in (rooms("غرفة طبيب", "مجلس", "غرفة نوم"), rooms("عيادة منزلية", "غرفة طبيب"),
                    rooms("عيادة مدرسية", "غرفة ممرضة", "فصل 1"), rooms("مخرج طوارئ", "سلم طوارئ", "غرفة عيادة"),
                    rooms("مختبر علوم", "عيادة"), rooms("موقف مكشوف", "عيادة")):
            with self.subTest(one=[r["name"] for r in one["floors"]["ground"]["rooms"]]):
                self.assertIsNone(TS.room_type(one))
        # A plan of an open type whose rooms are a clinic's is a clinic.
        self.assertEqual(TS.closed_plan(dict(rooms("غرفة كشف", "غرفة علاج", "استقبال"), meta={"type": "office"})),
                         "clinic")
        print("PASS: health labels and two or more clinical room kinds make a plan a clinic or a hospital")


class TheReReviewsWords(ProviderCount):
    """Re-review: missed spellings and names are refused; the reviewer's false
    refusals are accepted or asked, never refused; the tie question reads the same
    place-blanked text as the refusal."""
    # Written for this test (the re-review's spellings and names in an owner's words), with the type.
    MISSED = (("عيادت أسنان من دور واحد", "clinic"), ("أبغى مستشفا خاص من دورين", "hospital"),
              ("نبي مسشفى صغير", "hospital"), ("مستشفة أهلية من ثلاثة أدوار", "hospital"),
              ("ابي مستشفئ عام", "hospital"), ("مستوسف من دورين فيه صيدلية", "clinic"),
              ("مجمع طبى فيه عيادات", "clinic"), ("مركز صحى من دور واحد", "clinic"),
              ("A Hospitl of 40 beds", "hospital"), ("a health center with four exam rooms", "clinic"),
              ("Healthcare Center of two floors", "clinic"), ("مركز طب أسنان من دورين", "clinic"),
              ("مركز أسنان صغير", "clinic"), ("أبغى مبنى طبي فيه غرف كشف وأشعة", "clinic"),
              ("مستوصف تابع لوزارة الصحة", "clinic"), ("مستشفى تابع للجامعة", "hospital"),
              ("مبنى للعيادات الخارجية من دورين", "clinic"), ("مستشفى قريب من البحر", "hospital"))
    # The re-review's false refusals, old (refused on c056c6f9) and new, as it listed them.
    FALSE_REFUSALS = ("سكن عمال من ثلاثة أدوار قرب المستشفى.", "سكن للأطباء من ثلاثة أدوار قرب المستشفى.",
                      "مبنى سكن ممرضات من أربعة أدوار تابع لمستشفى.", "دار ضيافة قرب مستشفى الولادة.",
                      "مكاتب إدارية تابعة لمستشفى خاص.", "مركز صحي رياضي فيه صالة حديد ومسبح وغرف تبديل.",
                      "مبنى إسكان الموظفين التابع للمستشفى.", "سكن الأطباء المجاور للمستشفى من ثلاثة أدوار.",
                      "سكن عزاب أمام المستشفى.", "مطبخ مركزي يورّد الوجبات للمستشفيات.",
                      "مغسلة ملابس صناعية تخدم المستشفيات والفنادق.", "نادي رياضي ومركز لياقة صحي للسيدات.",
                      "مركز صحي للياقة البدنية للرجال.")
    # A hospital named as a place: the tie question reads the place-blanked text too, so nothing is asked.
    PLACES = ("مسجد بجانب المستشفى العام.", "مطعم وكوفي بجوار المستشفى.", "فيلا قريبة من مستشفى الحبيب.",
              "مبنى سكني خلف المستشفى.", "شقق مفروشة عند المستشفى.", "فيلا على شارع المستشفى في حي الملز.",
              "أبغى عمارة في حي المستشفى من ثلاثة أدوار.", "فيلا في حي الملقا، أقرب مستشفى على بعد 2 كم.")
    # A mall holding a «مركز طبي» unit. Refused while «مول» was not read (no open type was
    # sure); since FB-38 reads «مول» as a mall, its words name an open type and a closed one
    # equally, so it is asked like the hotel with a clinic: every paid path asks, the
    # question says the clinic is not open in the trial, and nothing is designed unasked.
    MALL = "مول تجاري من ثلاثة أدوار فيه مركز طبي ضمن المحلات وسوبر ماركت ومطاعم."

    def outcomes(self, brief):
        # FB-08: the designer asks first about a brief that states nothing (BRIEF_NEEDS_DETAILS);
        # its paths get one stated storey count, as an answer to that question would add.
        said = brief + "\nعدد الأدوار: 2"
        level = {"requirements": [{"id": "stated-level_count", "metric": "level_count", "expected": 2,
                                   "source": "requested", "source_id": "brief:form", "evidence": "عدد الأدوار: 2",
                                   "source_span": {"start": len(brief) + 1, "end": len(said)}, "confirmed": True}]}
        out = {}
        for name, call in (("quick", lambda: S.generation_command(generate(brief))),
                           ("design", lambda: DW.design_command(design(said, **level))),
                           ("read", lambda: BRIEF.read_command(read(brief + "." * max(0, 20 - len(brief))))),
                           ("held", lambda: DW.held_rows(dict(held(said), **level)))):
            try:
                call()
                out[name] = "ok"
            except PlanError as exc:
                out[name] = exc.code
        return out

    def test_missed_spellings_and_names_are_refused_on_every_path(self):
        for brief, type_id in self.MISSED:
            with self.subTest(brief):
                self.assertEqual((TS.closed_request(brief) or {}).get("type"), type_id)
                self.assertEqual(set(self.outcomes(brief).values()), {"TRIAL_TYPE_CLOSED"})
        print("PASS: the re-review's spellings, typos and names are refused on every path")

    @staticmethod
    def drawn_quick(brief):
        """FB-38 (D1-46): the quick generator draws homes and warehouses only, so a
        brief of another open type (a mosque beside the hospital, admin offices of a
        hospital) is refused there as not drawn, never as closed. Its type is read
        with the hospital named as a place blanked, as the closure reads it."""
        return bool(P.quick_route(S.brief_type({"brief": brief})))

    def test_the_false_refusals_are_accepted_or_asked(self):
        for brief in self.FALSE_REFUSALS + self.PLACES:
            with self.subTest(brief):
                self.assertIsNone(TS.closed_request(brief))
                for path, code in self.outcomes(brief).items():
                    allowed = ("ok", "TYPE_CHOICE_NEEDED")
                    if path == "quick" and not self.drawn_quick(brief):
                        allowed = ("QUICK_TYPE_NOT_DRAWN", "TYPE_CHOICE_NEEDED")
                    self.assertIn(code, allowed, path)
        for brief in ("سكن عمال من ثلاثة أدوار قرب المستشفى.", "دار ضيافة قرب مستشفى الولادة.",
                      "مبنى سكن ممرضات من أربعة أدوار تابع لمستشفى."):
            self.assertTrue(self.drawn_quick(brief), "a home near a hospital is a home: the quick generator draws it")
        self.assertEqual(S.brief_type({"brief": "مكاتب إدارية تابعة لمستشفى خاص."}), "office")
        for brief in self.PLACES:
            with self.subTest(brief):
                self.assertEqual(TS.closed_tie(brief), "", "the tie reads the place-blanked text")
                outcomes = self.outcomes(brief)
                if not self.drawn_quick(brief):
                    self.assertEqual(outcomes.pop("quick"), "QUICK_TYPE_NOT_DRAWN")
                self.assertEqual(set(outcomes.values()), {"ok"}, "a place is no type: nothing is asked")
        mall = self.outcomes(self.MALL)
        self.assertEqual({k: v for k, v in mall.items() if k != "read"},
                         {"quick": "TYPE_CHOICE_NEEDED", "design": "TYPE_CHOICE_NEEDED", "held": "TYPE_CHOICE_NEEDED"},
                         "the mall is asked on every paid path, never designed unasked")
        self.assertIn(mall["read"], ("ok", "TYPE_CHOICE_NEEDED"))
        self.assertIn("«عيادة» غير متاح في الفترة التجريبية", TS.closed_tie(self.MALL), "the clinic is said, not offered")
        print("PASS: the re-review's false refusals are accepted or asked; a place asks nothing")

    def test_folding_keeps_the_owners_words_as_he_wrote_them(self):
        self.assertEqual(P.fold("مستشفى إسعاف أهلية آمنة"), "مستشفي اسعاف اهليه امنه")
        found = TS.closed_request("أبغى مجمع طبى من ثلاثة أدوار، فيه صيدلية")
        self.assertEqual(found["words"], "أبغى مجمع طبى من ثلاثة أدوار", "quoted as written, not folded")
        print("PASS: the folded reading quotes the owner's words as he wrote them")


if __name__ == "__main__":
    unittest.main(verbosity=2)
