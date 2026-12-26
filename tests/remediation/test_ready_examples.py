"""Ready examples open free (owner 2026-12-09).

«المشاريع الأمثلة تأخذ تصميم جديد واستخدام الذكاء برصيد، والمفروض تكون جاهزة».
An example with a ready design (public.acs_ready_examples, ACS's own content)
opens it as V1 of an empty project: no provider request, no job row, so the
trial's designs are not touched, and the same admission gates as any save.

Offline: the revision store is SQLite; the ready-examples table is a stand-in
for PostgREST's read of it. The ready design is the villa the pilot designed
on 2026-11-28 (tests/remediation/fixtures/designer/villa_pilot.building).
"""
import asyncio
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
import acs_plan_http as P  # noqa: E402
import acs_ready_examples as R  # noqa: E402
from acs_edit_preview import draft_model  # noqa: E402
import acs_workspace_http as H  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402
from designer_fake_api import VILLA  # noqa: E402
from test_connected_workspace import model  # noqa: E402
from test_workspace_job_lifecycle import ACTOR, PROJECT, Allow, authorize, call  # noqa: E402

BRIEF = "فيلا دورين على أرض ٢٠×٣٠ بمجلس رجال ومطبخ مغلق."


def rows():
    villa = D.normalise_building(json.loads(VILLA))
    overlapping = model("residential")
    overlapping["floors"]["ground"]["rooms"][1]["rect"] = [2, 0, 8, 8]
    return {
        "villa": {"id": "villa", "label": "فيلا دورين", "brief": BRIEF, "requirements": [], "model": villa},
        "overlap": {"id": "overlap", "label": "غرف متداخلة", "brief": "x", "requirements": [], "model": overlapping},
        "broken": {"id": "broken", "label": "ناقص", "brief": "x", "requirements": [], "model": {"meta": {}}},
        "nobrief": {"id": "nobrief", "label": "بلا وصف", "brief": " ", "requirements": [], "model": villa},
    }


class Store(SQLitePlanStoreAdapter):
    """The member's store: SQLite revisions, PostgREST stand-ins for the tables read."""

    def __init__(self, db, examples):
        super().__init__(db)
        self.examples, self.requests, self.fail_reads, self.jobs, self.stale = examples, [], False, [], 0

    def _request(self, method, path, payload=None, **kwargs):
        self.requests.append((method, path))
        if path.startswith(R.TABLE):
            assert method == "GET", "the server only reads the ready examples"
            if self.fail_reads:
                raise PlanError("STORE_UNAVAILABLE", "Supabase plan store is unavailable")
            if "id=eq." in path:
                wanted = path.split("id=eq.", 1)[1].split("&", 1)[0]
                return [copy.deepcopy(self.examples[wanted])] if wanted in self.examples else []
            return [{"id": r["id"], "label": r["label"]} for r in sorted(self.examples.values(), key=lambda r: r["id"])]
        if path == "/rest/v1/rpc/acs_release_stale_job":        # the database knows a job past every deadline
            released, self.stale = self.stale, 0
            if released:
                self.jobs = []
            return released
        if path.startswith("/rest/v1/acs_workspace_jobs"):
            if method != "GET":
                raise AssertionError("opening an example writes no job: " + method)
            return [copy.deepcopy(j) for j in self.jobs]
        raise AssertionError(path)


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        db = SQLitePlanStore(Path(self.tmp.name) / "p.sqlite3")
        db.create_project(PROJECT, owner_id=ACTOR)
        self.store = Store(db, rows())


class OpenExample(Fixture):
    def test_the_list_holds_only_well_formed_rows_and_an_unreadable_one_is_empty(self):
        self.store.examples["Bad-Id"] = {"id": "Bad-Id", "label": "x"}
        self.store.examples["blank"] = {"id": "blank", "label": "  "}
        self.assertEqual([e["id"] for e in R.listed(self.store)], ["broken", "nobrief", "overlap", "villa"])
        self.store.fail_reads = True
        self.assertEqual(R.listed(self.store), [], "the examples then fill the description as before")

    def test_an_empty_project_gets_the_ready_design_as_v1_with_its_own_brief(self):
        rid = R.open_example(self.store, PROJECT, ACTOR, "villa")
        view = S.view(self.store, PROJECT, ACTOR)
        self.assertEqual(view["head"], rid)
        self.assertEqual(view["brief"], BRIEF, "the review checks the design against the example's own words")
        self.assertEqual([h["note"] for h in view["history"]], [R.NOTE + " · «فيلا دورين»"])
        meta = S.workspace(self.store, PROJECT, ACTOR).get(rid).model["meta"]
        self.assertEqual(meta[R.META_KEY], {"id": "villa", "label": "فيلا دورين"})
        villa = D.normalise_building(json.loads(VILLA))
        saved = S.workspace(self.store, PROJECT, ACTOR).get(rid).model
        self.assertEqual(saved["floors"], villa["floors"], "the design is saved as it was approved")
        self.assertFalse([r for r in self.store.requests if "acs_workspace_jobs" in r[1]],
                         "no job is written or read: the trial's designs are not touched")

    def test_a_project_with_a_version_is_refused_and_keeps_it(self):
        first = R.open_example(self.store, PROJECT, ACTOR, "villa")
        with self.assertRaises(PlanError) as caught:
            R.open_example(self.store, PROJECT, ACTOR, "villa")
        self.assertEqual(caught.exception.code, "EXAMPLE_PROJECT_NOT_EMPTY")
        self.assertIn("لم يتغيّر شيء", str(caught.exception))
        view = S.view(self.store, PROJECT, ACTOR)
        self.assertEqual((view["head"], len(view["history"])), (first, 1))

    def test_an_example_the_checks_do_not_admit_is_not_ready_and_nothing_is_saved(self):
        for example in ("overlap", "broken", "nobrief", "missing", "Bad-Id", None, 7, "a" * 41):
            with self.subTest(example=example):
                with self.assertRaises(PlanError) as caught:
                    R.open_example(self.store, PROJECT, ACTOR, example)
                self.assertEqual(caught.exception.code, "EXAMPLE_NOT_READY")
                self.assertIn("تصميمه من وصفه", str(caught.exception))
                self.assertIsNone(S.view(self.store, PROJECT, ACTOR)["head"])

    def test_an_unreadable_table_says_so_and_changes_nothing(self):
        self.store.fail_reads = True
        with self.assertRaises(PlanError) as caught:
            R.open_example(self.store, PROJECT, ACTOR, "villa")
        self.assertEqual(caught.exception.code, "STORE_UNAVAILABLE")
        self.assertIsNone(S.view(self.store, PROJECT, ACTOR)["head"])

    def test_the_id_reaches_the_query_only_when_it_is_a_plain_name(self):
        for example in ("villa&select=model", "villa,id.eq.x", "../villa"):
            with self.assertRaises(PlanError):
                R.open_example(self.store, PROJECT, ACTOR, example)
        self.assertFalse([p for _, p in self.store.requests if "id=eq." in p])

    def test_the_ready_design_is_shown_in_3d_before_its_approval_from_its_own_model(self):
        # Seen live on 24 Dec 2026: the card promised a model at once, the design opened on its 2D plan.
        rid = R.open_example(self.store, PROJECT, ACTOR, "villa")
        saved = S.workspace(self.store, PROJECT, ACTOR).get(rid)
        shown = draft_model(self.store, PROJECT, ACTOR, rid)
        self.assertEqual(shown.pop("gltf")["extras"]["acs_plan_draft"],
                         {"revision_id": rid, "model_hash": saved.model_hash}, "drawn by the server, as its approval will be")
        self.assertEqual(shown, {"revision_id": rid, "model_hash": saved.model_hash, "building": saved.model,
                                 "changed_level": None})
        row = S.view(self.store, PROJECT, ACTOR)["history"][0]
        self.assertEqual((row["state"], row["parent_id"], row["note"].startswith(R.NOTE)), ("DRAFT", None, True),
                         "what the page knows a ready design by (ui/design-status.mjs readyDraft)")

    def test_every_draft_is_shown_from_its_own_saved_model_to_its_member_alone(self):
        rid = R.open_example(self.store, PROJECT, ACTOR, "villa")
        ws = S.workspace(self.store, PROJECT, ACTOR)
        changed = copy.deepcopy(ws.get(rid).model)
        level = changed["levels"][0]
        room = changed["floors"][level["template"]]["rooms"][0]
        room["name"] = "مجلس الضيوف"
        edit = ws.propose(changed, brief=BRIEF, requirements=[], expected_head=rid, note="تعديل بالكتابة")
        self.store.save_revision(PROJECT, actor_id=ACTOR, revision=edit, expected_head=rid)
        shown = draft_model(self.store, PROJECT, ACTOR, edit.id)
        self.assertEqual(shown["building"], S.workspace(self.store, PROJECT, ACTOR).get(edit.id).model)
        shared = [l["index"] for l in changed["levels"] if l["template"] == level["template"]]
        self.assertEqual(shown["changed_level"], shared[0] if len(shared) == 1 else None)
        self.assertNotIn("acs_emptied_rooms", shown["building"]["meta"])
        for revision_id, code in (("missing", "REVISION_NOT_FOUND"), (None, "INVALID_PLAN_COMMAND"),
                                  ("", "INVALID_PLAN_COMMAND"), (7, "INVALID_PLAN_COMMAND")):
            with self.subTest(revision_id=revision_id), self.assertRaises(PlanError) as caught:
                draft_model(self.store, PROJECT, ACTOR, revision_id)
            self.assertEqual(caught.exception.code, code)
        with self.assertRaises(PlanError):
            draft_model(self.store, PROJECT, "00000000-0000-4000-8000-0000000000ff", rid)

    def test_an_edit_of_a_ready_design_has_its_3d_preview_too(self):
        rid = R.open_example(self.store, PROJECT, ACTOR, "villa")
        ws = S.workspace(self.store, PROJECT, ACTOR)
        changed = copy.deepcopy(ws.get(rid).model)
        changed["meta"]["name"] = "فيلا معدلة"
        edit = ws.propose(changed, brief=BRIEF, requirements=[], expected_head=rid, note="كبّر المجلس")
        self.store.save_revision(PROJECT, actor_id=ACTOR, revision=edit, expected_head=rid)
        self.assertEqual(S.view(self.store, PROJECT, ACTOR)["edit_preview"]["revision_id"], edit.id)

    def test_errors_have_their_http_statuses(self):
        self.assertEqual(P._error_status("EXAMPLE_NOT_READY"), 404)
        self.assertEqual(P._error_status("EXAMPLE_PROJECT_NOT_EMPTY"), 409)


class Http(Fixture):
    def setUp(self):
        super().setUp()
        self.middleware = H.WorkspaceMiddleware(None)
        for p in (patch.object(H.AUTH, "authorize_asgi", authorize),
                  patch.object(H.SESSION, "authenticated_supabase_plan_store", lambda scope: self.store),
                  patch.object(H.RL, "default_limiter", lambda: Allow())):
            p.start()
            self.addCleanup(p.stop)

    def post(self, body):
        return asyncio.run(call(self.middleware, body))

    def test_the_workspace_lists_and_opens_an_example_with_no_provider_or_job(self):
        status, body = self.post({"action": "ready_examples"})
        self.assertEqual(status, 200, body)
        self.assertIn({"id": "villa", "label": "فيلا دورين"}, body["examples"])
        with patch.object(H, "_start_job", side_effect=AssertionError("no job"), create=True):
            status, body = self.post({"action": "open_example", "example_id": "villa"})
        self.assertEqual(status, 200, body)
        self.assertIsNotNone(body["head"])
        self.assertEqual(body["brief"], BRIEF)
        for action in ("draft_model", "example_model"):   # the second: a page opened before 24 Dec 2026
            status, shown = self.post({"action": action, "revision_id": body["head"]})
            self.assertEqual((status, shown["revision_id"]), (200, body["head"]), shown.get("error"))
            self.assertTrue(shown["building"]["floors"])
        status, body = self.post({"action": "open_example", "example_id": "villa"})
        self.assertEqual((status, body["error"]["code"]), (409, "EXAMPLE_PROJECT_NOT_EMPTY"))
        status, body = self.post({"action": "open_example", "example_id": "villa", "extra": 1})
        self.assertEqual(status, 400, "a command with other fields is refused")

    def test_a_running_job_keeps_the_project_for_itself(self):
        self.store.jobs = [{"id": "00000000-0000-4000-8000-000000000001", "state": "RUNNING", "checkpoint": {},
                            "created_at": "2026-12-09T10:00:00+00:00"}]
        status, body = self.post({"action": "open_example", "example_id": "villa"})
        self.assertEqual((status, body["error"]["code"]), (409, "GENERATION_IN_PROGRESS"))
        self.assertIsNone(S.view(self.store, PROJECT, ACTOR)["head"])
        # A job a crashed server left behind is ended first, as every other start ends it
        # (audit 25 Dec 2026, lead service1+1: the example stayed refused).
        self.store.stale = 1
        status, body = self.post({"action": "open_example", "example_id": "villa"})
        self.assertEqual(status, 200, body)

    def test_an_example_not_ready_is_404(self):
        status, body = self.post({"action": "open_example", "example_id": "overlap"})
        self.assertEqual((status, body["error"]["code"]), (404, "EXAMPLE_NOT_READY"))


class Migration(unittest.TestCase):
    """The table is read by any signed-in account and written by nobody through the API."""

    def test_rls_reads_only(self):
        sql = (HERE.parents[1] / "supabase/migrations/20261209150000_acs_ready_examples.sql").read_text(encoding="utf-8")
        self.assertIn("enable row level security", sql)
        self.assertIn("revoke all on public.acs_ready_examples from anon, authenticated", sql)
        self.assertIn("grant select on public.acs_ready_examples to authenticated", sql)
        self.assertNotRegex(sql.lower(), r"grant (insert|update|delete|all)")
        self.assertNotRegex(sql.lower(), r"for (insert|update|delete|all)")


if __name__ == "__main__":
    unittest.main()
