"""«أعد استيراد التصميم»: a saved ACS Designer run imported again with the current importer.

Owner 2026-12-01: «بيتي» (6e7b8b48) was approved while the importer of the time
dropped its four loading docks (R01/R02/S01/S02, written by position); #289
fixed the importer. The design's building.json is kept in our own Storage
(acs-design-files), so it is imported again from there, as its run imported it,
and saved as a new version on the current head: no session, no paid call. The
owner's later edits are listed before he confirms and named in the new version.

Offline: the revision store is SQLite, the jobs table is the PostgREST stand-in
of test_workspace_job_lifecycle, the bucket is the in-memory one of
test_designer_files_storage, and every Managed Agents entry point raises. The
fixture is modelled on «بيتي»: its trimmed live head (fixtures/brief_check/
baiti_warehouse.json) as the designer would have written it, the docks by x/z at
the places its site plan drew them (fixtures/designer/baiti_warehouse.building).
"""
import asyncio
import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import acs_agent_designer as D  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
import acs_workspace_http as H  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_persisted_commands import execute_persisted_plan_command  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402
from designer_fake_api import VILLA  # noqa: E402
from test_designer_files_storage import Bucket  # noqa: E402
from test_workspace_job_lifecycle import ACTOR, PROJECT, JobsTable, authorize, call  # noqa: E402

JOB = "55555555-5555-4555-8555-555555555555"
SID = "sesn_0000000001"
FILE = "file_bld0000001"
PREFIX = PROJECT + "/" + JOB + "/"
VIEWER = "77777777-7777-4777-8777-777777777777"
BAITI = (HERE / "fixtures" / "designer" / "baiti_warehouse.building").read_bytes()
BRIEF = json.loads((HERE / "fixtures" / "brief_check" / "baiti_warehouse.json").read_text(encoding="utf-8"))["brief"]
TOILET_EDIT = "تعديل أبعاد وموضع دورات المياه"
DOCKS = [("R01", "S", 4.0), ("R02", "S", 10.0), ("S01", "S", 3.0), ("S02", "S", 10.0)]


class Jobs(JobsTable):
    """The jobs table, with this account's latest saved design (DW.latest_design)."""

    def _request(self, method, path, payload=None, **kwargs):
        if method == "GET" and "state=eq.SUCCEEDED" in path and "checkpoint->>kind=eq.designer" in path:
            project = path.split("project_id=eq.", 1)[1].split("&", 1)[0]
            actor = path.split("created_by=eq.", 1)[1].split("&", 1)[0]
            found = [r for r in self.rows.values() if r.get("project_id") == project and r.get("created_by") == actor
                     and r.get("state") == "SUCCEEDED" and (r.get("checkpoint") or {}).get("kind") == "designer"
                     and (r.get("checkpoint") or {}).get("session_id")]
            found.sort(key=lambda r: r.get("created_at", ""), reverse=True)
            return [copy.deepcopy(r) for r in found][:1]
        return super()._request(method, path, payload, **kwargs)


class Store(SQLitePlanStoreAdapter):
    """The member's store: revisions in SQLite, the jobs table beside them."""

    def __init__(self, db):
        super().__init__(db)
        self.jobs = Jobs()

    def _request(self, *args, **kwargs):
        return self.jobs._request(*args, **kwargs)


def dock_places(model):
    return [(d["id"], d["edge"], d["offset"]) for f in model["floors"].values() for r in f["rooms"]
            for d in r.get("docks") or []]


def no_provider(*args, **kwargs):
    raise AssertionError("a re-import never reaches the AI provider")


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = SQLitePlanStore(Path(temp.name) / "p.sqlite3")
        self.db.create_project(PROJECT, owner_id=ACTOR)
        self.store = Store(self.db)
        self.bucket = Bucket()
        # Every Managed Agents entry point raises: nothing here may call the provider.
        for p in (patch.object(DW, "object_request", self.bucket),
                  patch.object(D, "Client", no_provider), patch.object(D, "status", no_provider),
                  patch.object(D, "outputs", no_provider), patch.object(D, "download", no_provider),
                  patch.object(D, "start", no_provider), patch.object(D, "resume", no_provider)):
            p.start()
            self.addCleanup(p.stop)

    def ws(self):
        return S.workspace(self.store, PROJECT, ACTOR)

    def keep(self, raw, filename="building.json"):
        """The design's files as the mirror kept them: the file, then its manifest."""
        self.bucket.objects[PREFIX + FILE] = (raw, "application/json")
        manifest = [{"file_id": FILE, "filename": filename, "size": len(raw),
                     "sha256": hashlib.sha256(raw).hexdigest(), "media_type": "application/json"}]
        self.bucket.objects[PREFIX + "manifest.json"] = (json.dumps(manifest).encode(), "application/json")

    def baiti(self):
        """«بيتي» as it stands live: V1 the design imported by the importer that dropped
        its docks (the grader stopped at the budget), V2 the owner's toilet edit."""
        old = json.loads(BAITI)
        for room in old["floors"]["level_0"]["rooms"]:
            if "docks" in room:
                room["docks"] = []          # what the importer of 2026-11-30 left of R01/R02/S01/S02
        old = D.normalise_building(old)
        old["meta"]["assumptions"] = [DW.UNCONFIRMED["budget"]] + old["meta"]["assumptions"] + [
            "لم يحدّد المصمم موضع بعض العناصر أو أبعادها، أو لم تكن قيمها صالحة للمجسّم، فأُزيلت من هذه "
            "النسخة: أبواب التحميل 4."]
        row = {"id": JOB, "project_id": PROJECT, "created_by": ACTOR, "state": "SUCCEEDED", "expected_head": None,
               "resume_command": {"action": "design", "brief": BRIEF},
               "checkpoint": {"kind": "designer", "session_id": SID, "review": {"unconfirmed": "budget"}, "files": 22},
               "created_at": "2026-11-30T19:52:44+00:00"}
        row["revision_id"] = v1 = DW.admit(self.store, PROJECT, ACTOR, row, old)
        self.store.jobs.rows[JOB] = row
        self.keep(BAITI)
        ws = self.ws()
        model = copy.deepcopy(ws.get(v1).model)
        toilet = next(r for r in model["floors"]["level_0"]["rooms"] if r["id"] == "level_0_toilet_1")
        toilet["rect"] = [65.6, 53.5, 2, 4.2]
        edit = ws.propose(model, brief=ws.get(v1).brief, requirements=json.loads(ws.get(v1).requirements_json),
                          expected_head=v1, note=TOILET_EDIT)
        self.store.save_revision(PROJECT, actor_id=ACTOR, revision=edit, expected_head=v1)
        return v1, edit.id

    def reimport(self, **command):
        return DW.reimport(self.store, PROJECT, ACTOR, dict({"job_id": JOB}, **command))

    def refused(self, code, **command):
        before = [h["revision_id"] for h in self.ws().history()]
        with self.assertRaises(PlanError) as refused:
            self.reimport(**command)
        self.assertEqual(refused.exception.code, code)
        self.assertRegex(str(refused.exception), "[؀-ۿ]", "refused in Arabic")
        self.assertEqual([h["revision_id"] for h in self.ws().history()], before, "no version is saved")
        return str(refused.exception)


class Baiti(Base):
    def test_the_stored_building_brings_back_the_docks_the_old_import_dropped(self):
        v1, v2 = self.baiti()
        ws = self.ws()
        self.assertEqual(dock_places(ws.get(v2).model), [], "the version live today has no loading door")
        self.assertIn("WAREHOUSE_NO_LOADING_DOORS", {i["code"] for i in ws.review(v2)["issues"]})
        # The preview: the import it starts from and the owner's later edit, nothing saved.
        plan = self.reimport(preview=True)["reimport"]
        self.assertEqual((plan["job_id"], plan["version"], plan["head"]), (JOB, 1, v2))
        self.assertEqual(plan["later_edits"], [{"revision_id": v2, "version": 2, "label": "V2 «" + TOILET_EDIT + "»"}])
        self.assertEqual(len(self.ws().history()), 2)
        # Confirmed without the later edit: refused, the edit named.
        said = self.refused("LATER_EDITS_CONFIRMATION_REQUIRED", confirmed=True, expected_head=v2)
        self.assertTrue(said.startswith("ستُفقد هذه التعديلات اللاحقة: V2 «" + TOILET_EDIT + "»."), said)
        self.refused("LATER_EDITS_CONFIRMATION_REQUIRED", confirmed=True, expected_head=v2, later_edits=[v1])
        # Confirmed with it: a new version on the head, the docks given by position on their walls.
        view = self.reimport(confirmed=True, expected_head=v2, later_edits=[v2])
        ws = self.ws()
        v3 = view["head"]
        self.assertEqual([h["revision_id"] for h in ws.history()][:2], [v1, v2], "the earlier versions are kept")
        self.assertEqual(ws.history()[-1]["note"], "تصميم ACS Designer · إعادة استيراد · reimport:" + JOB)
        model = ws.get(v3).model
        self.assertEqual(dock_places(model), DOCKS)
        self.assertNotIn(D.DOCKS_IMPORT_KEY, model["meta"], "every dock placed")
        guides = [f["id"] for f in model["site"]["features"] if f.get("kind") in ("dock_guide", "dock_sign")]
        self.assertEqual(len(guides), 12, "the docks exist: their guide lines and signs stay")
        issues = {i["code"] for i in ws.review(v3)["issues"]}
        self.assertNotIn("WAREHOUSE_NO_LOADING_DOORS", issues)
        self.assertNotIn("WAREHOUSE_DOCKS_FEWER_THAN_STATED", issues)
        # The owner's edit is named first in the new version, so he can redo it by a written edit.
        notes = view["planning_assumptions"]
        self.assertEqual(notes[0], DW.LATER_EDITS_LEAD + "V2 «" + TOILET_EDIT + "». أعد ما تريده منها بالتعديل "
                                   "بالكتابة؛ النسخ السابقة باقية في سجل النسخ.")
        self.assertEqual(view["later_edits"], plan["later_edits"])
        toilet = next(r for r in model["floors"]["level_0"]["rooms"] if r["id"] == "level_0_toilet_1")
        self.assertEqual(toilet["rect"], [65.6, 53.5, 2, 4.5], "the design as the designer wrote it")
        # As the run imported it: its brief, the brief's own numbers, and the grader's verdict.
        self.assertEqual(ws.get(v3).brief, BRIEF)
        rows = json.loads(ws.get(v3).requirements_json)
        self.assertTrue(rows and all(r["source"] == "requested" for r in rows), "no row taken from the design")
        self.assertEqual(model["meta"][DW.GRADER_KEY]["verdict"], DW.GRADER_UNFINISHED)
        self.assertIn(DW.UNCONFIRMED["budget"], notes)
        # Its review applies: nothing else blocks it, and approval waits for the grader's acknowledgement.
        self.assertTrue(ws.review(v3)["can_approve"], ws.review(v3)["issues"])
        approve = {"action": "approve", "expected_head": v3, "confirmed": True, "acknowledge_concept_only": True}
        with self.assertRaises(PlanError) as unacknowledged:
            execute_persisted_plan_command(self.store, PROJECT, approve, actor_id=ACTOR,
                                           verifier=S.existing_geometry_verifier)
        self.assertEqual(unacknowledged.exception.code, "GRADER_UNFINISHED_ACKNOWLEDGEMENT_REQUIRED")
        execute_persisted_plan_command(self.store, PROJECT, dict(approve, acknowledge_grader_unfinished=True),
                                       actor_id=ACTOR, verifier=S.existing_geometry_verifier)
        self.assertEqual(self.ws().history()[-1]["state"], "APPROVED")

    def test_a_second_press_saves_nothing_when_the_result_is_the_same(self):
        _, v2 = self.baiti()
        v3 = self.reimport(confirmed=True, expected_head=v2, later_edits=[v2])["head"]
        self.assertEqual(self.reimport(preview=True)["reimport"]["later_edits"], [], "the re-import is the import now")
        again = self.reimport(confirmed=True, expected_head=v3, later_edits=[])
        self.assertEqual(again, {"ok": True, "unchanged": True, "head": v3, "message": DW.REIMPORT_UNCHANGED})
        self.assertTrue(again["message"].startswith("لا تغيير"))
        self.assertEqual(len(self.ws().history()), 3)
        # An edit after the re-import is the one listed next time, and it makes a new version.
        ws = self.ws()
        model = copy.deepcopy(ws.get(v3).model)
        next(r for r in model["floors"]["level_0"]["rooms"] if r["id"] == "level_0_office_1")["name"] = "مكتب المدير"
        edit = ws.propose(model, brief=ws.get(v3).brief, requirements=json.loads(ws.get(v3).requirements_json),
                          expected_head=v3, note="إعادة تسمية المكتب")
        self.store.save_revision(PROJECT, actor_id=ACTOR, revision=edit, expected_head=v3)
        later = self.reimport(preview=True)["reimport"]["later_edits"]
        self.assertEqual([e["label"] for e in later], ["V4 «إعادة تسمية المكتب»"])
        v5 = self.reimport(confirmed=True, expected_head=edit.id, later_edits=[edit.id])["head"]
        self.assertEqual(self.ws().get(v5).model["meta"]["assumptions"][0].count("V4"), 1)
        self.assertNotIn("V2", self.ws().get(v5).model["meta"]["assumptions"][0], "only the edits since the last import")

    def test_the_latest_design_is_found_when_the_page_names_none(self):
        _, v2 = self.baiti()
        plan = DW.reimport(self.store, PROJECT, ACTOR, {"preview": True})["reimport"]
        self.assertEqual((plan["job_id"], plan["head"]), (JOB, v2))

    def test_an_approved_import_reimported_unchanged_says_so(self):
        """The pilot villa, imported and approved: the current importer gives the same version."""
        row = {"id": JOB, "project_id": PROJECT, "created_by": ACTOR, "state": "SUCCEEDED", "expected_head": None,
               "resume_command": {"action": "design", "brief": "فيلا دورين وملحق علوي"},
               "checkpoint": {"kind": "designer", "session_id": SID}, "created_at": "2026-11-30T19:52:44+00:00"}
        row["revision_id"] = v1 = DW.admit(self.store, PROJECT, ACTOR, row, D.normalise_building(json.loads(VILLA)))
        self.store.jobs.rows[JOB] = row
        self.keep(VILLA)
        execute_persisted_plan_command(self.store, PROJECT, {"action": "approve", "expected_head": v1, "confirmed": True,
                                                             "acknowledge_concept_only": True},
                                       actor_id=ACTOR, verifier=S.existing_geometry_verifier)
        self.assertEqual(self.reimport(preview=True)["reimport"]["later_edits"], [])
        result = self.reimport(confirmed=True, expected_head=v1)
        self.assertEqual((result.get("unchanged"), result["head"]), (True, v1))
        self.assertEqual(len(self.ws().history()), 1)


class Refusals(Base):
    def test_files_not_stored_or_not_the_ones_listed_are_refused(self):
        _, v2 = self.baiti()
        good = self.bucket.objects.copy()
        del self.bucket.objects[PREFIX + "manifest.json"]
        self.assertIn("غير محفوظ في ملفاتنا", self.refused("DESIGNER_FILES_NOT_STORED", preview=True))
        self.keep(BAITI, filename="program.json")
        self.refused("DESIGNER_FILES_NOT_STORED", confirmed=True, expected_head=v2, later_edits=[v2])
        self.bucket.objects.clear()
        self.bucket.objects.update(good)
        self.bucket.objects[PREFIX + FILE] = (BAITI + b" ", "application/json")
        self.assertIn("تالف", self.refused("DESIGNER_FILES_CORRUPT", preview=True))
        self.keep(b'{"floors": [')
        self.refused("DESIGNER_FILES_CORRUPT", confirmed=True, expected_head=v2, later_edits=[v2])
        self.keep(b'{"levels": []}')
        self.refused("DESIGNER_FILES_CORRUPT", preview=True)
        self.bucket.objects[PREFIX + "manifest.json"] = (b"[{}]", "application/json")
        self.refused("DESIGNER_FILES_CORRUPT", preview=True)
        self.bucket.objects.clear()
        self.bucket.objects.update(good)
        del self.bucket.objects[PREFIX + FILE]
        self.refused("DESIGNER_FILES_NOT_STORED", preview=True)

    def test_a_project_without_a_saved_design_is_refused(self):
        with self.assertRaises(PlanError) as none:
            DW.reimport(self.store, PROJECT, ACTOR, {"preview": True})
        self.assertEqual(none.exception.code, "DESIGNER_REIMPORT_NONE")
        self.assertIn("لا يوجد في هذا المشروع تصميم كامل محفوظ", str(none.exception))
        self.baiti()
        row = self.store.jobs.rows[JOB]
        for changed in ({"state": "FAILED"}, {"checkpoint": dict(row["checkpoint"], session_id=None)},
                        {"checkpoint": dict(row["checkpoint"], kind="generate")}, {"revision_id": None}):
            with self.subTest(changed=changed):
                self.store.jobs.rows[JOB] = dict(row, **changed)
                self.refused("DESIGNER_REIMPORT_NONE", preview=True)
        self.store.jobs.rows[JOB] = row
        self.refused("DESIGNER_REIMPORT_NONE", job_id="66666666-6666-4666-8666-666666666666", preview=True)

    def test_unconfirmed_stale_busy_or_read_only_is_refused(self):
        v1, v2 = self.baiti()
        self.refused("EXPLICIT_CONFIRMATION_REQUIRED", expected_head=v2, later_edits=[v2])
        self.refused("STALE_REVISION", confirmed=True, expected_head=v1, later_edits=[v2])
        self.refused("STALE_REVISION", confirmed=True, later_edits=[v2])
        self.store.jobs.rows["88888888-8888-4888-8888-888888888888"] = {
            "id": "88888888-8888-4888-8888-888888888888", "project_id": PROJECT, "created_by": ACTOR,
            "state": "RUNNING", "checkpoint": {"kind": "designer", "session_id": None}}
        self.assertIn("جارٍ", self.refused("GENERATION_IN_PROGRESS", confirmed=True, expected_head=v2, later_edits=[v2]))
        del self.store.jobs.rows["88888888-8888-4888-8888-888888888888"]
        self.db.grant_role(PROJECT, by_actor_id=ACTOR, actor_id=VIEWER, role="viewer")
        with self.assertRaises(PlanError) as viewer:
            DW.reimport(self.store, PROJECT, VIEWER, {"job_id": JOB, "preview": True})
        self.assertEqual(viewer.exception.code, "PROJECT_ACCESS_DENIED")
        self.assertEqual(str(viewer.exception), "إعادة استيراد التصميم لمالك المشروع ومحرريه فقط.")

    def test_a_locked_room_the_reimport_would_change_is_refused_in_arabic(self):
        _, v2 = self.baiti()
        ws = self.ws()
        locked = ws.set_room_lock(("level_0", "level_0_toilet_1"), locked=True, expected_head=v2)
        self.store.save_revision(PROJECT, actor_id=ACTOR, revision=locked, expected_head=v2)
        said = self.refused("LOCK_VIOLATION", confirmed=True, expected_head=locked.id, later_edits=[v2, locked.id])
        self.assertIn("ألغِ الأقفال", said)


class Route(Base):
    def test_the_workspace_route_offers_previews_and_saves_it(self):
        _, v2 = self.baiti()
        middleware = H.WorkspaceMiddleware(None)
        with patch.object(H.AUTH, "authorize_asgi", authorize), \
                patch.object(H.SESSION, "authenticated_supabase_plan_store", lambda scope: self.store):
            status, files = asyncio.run(call(middleware, {"action": "designer_files", "job_id": JOB}))
            self.assertEqual((status, files["reimport"], [f["filename"] for f in files["files"]]),
                             (200, True, ["building.json"]), "a stored design is offered for re-import")
            status, plan = asyncio.run(call(middleware, {"action": "reimport_design", "job_id": JOB, "preview": True}))
            self.assertEqual((status, [e["revision_id"] for e in plan["reimport"]["later_edits"]]), (200, [v2]))
            status, refused = asyncio.run(call(middleware, {"action": "reimport_design", "job_id": JOB, "confirmed": True,
                                                            "expected_head": v2, "model": {}}))
            self.assertEqual((status, refused["error"]["code"]), (400, "CLIENT_AUTHORITY_FIELD"), "no model from the page")
            status, refused = asyncio.run(call(middleware, {"action": "reimport_design", "job_id": JOB, "preview": True,
                                                            "brief": "مستودع"}))
            self.assertEqual((status, refused["error"]["code"]), (400, "INVALID_PLAN_COMMAND"), "nor a brief")
            status, view = asyncio.run(call(middleware, {"action": "reimport_design", "job_id": JOB, "confirmed": True,
                                                         "expected_head": v2, "later_edits": [v2]}))
            self.assertEqual((status, len(view["history"]), view["head"]), (200, 3, view["revision_id"]))
            self.assertEqual(dock_places(self.ws().get(view["head"]).model), DOCKS)
            status, same = asyncio.run(call(middleware, {"action": "reimport_design", "job_id": JOB, "confirmed": True,
                                                         "expected_head": view["head"], "later_edits": []}))
            self.assertEqual((status, same["unchanged"]), (200, True))
        self.assertTrue(DW.reimport_ready(self.store, PROJECT, self.store.jobs.rows[JOB]))
        del self.bucket.objects[PREFIX + "manifest.json"]
        self.assertFalse(DW.reimport_ready(self.store, PROJECT, self.store.jobs.rows[JOB]),
                         "not offered before its files are kept (the provider lists them meanwhile)")
        self.assertFalse(DW.reimport_ready(self.store, PROJECT, dict(self.store.jobs.rows[JOB], state="FAILED")))


if __name__ == "__main__":
    unittest.main()
