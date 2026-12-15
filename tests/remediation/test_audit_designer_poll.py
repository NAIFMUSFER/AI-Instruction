"""Audit P2 (re-verification 2026-12-09): a designer run's end, read like every other path.

V-01: advance() caught only PlanError around reading building.json. A DesignerError
from listing or downloading the run's files (a 5xx, a list that did not finish)
went up out of every poll, so the job stayed «جارٍ» for good. Now a later poll
reads them again, and past the stale age the job fails with its paid files kept.

DP-02: «same checks for every path». The quick generator's reply that states its
own review, approval or plan-file receipt is refused; the designer's building.json
passed them through to the saved version. They are dropped, the design is saved
and reviewed like any other.

Offline: the Managed Agents API is designer_fake_api, the revision store SQLite.
No network, no key, nothing paid.
"""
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
import acs_type_scopes as TS  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_bridge import _SERVER_DERIVED_BUILDING_FIELDS  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from designer_fake_api import DesignerAPI  # noqa: E402
from test_failures_visible import JOB, SID, Store, at, hospital  # noqa: E402
from test_workspace_job_lifecycle import ACTOR, PROJECT  # noqa: E402


class Run(unittest.TestCase):
    def setUp(self):
        DW._LAST.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        db = SQLitePlanStore(Path(self.tmp.name) / "p.sqlite3")
        db.create_project(PROJECT, owner_id=ACTOR)
        self.store = Store(db)
        self.api = DesignerAPI()
        self.api.sessions[SID] = {"id": SID, "status": "running", "usage": {},
                                  "metadata": {"acs": D.PRODUCT_TAG, "project": PROJECT, "job": JOB}}
        self.kept = []
        p = patch.object(DW, "mirror_later", lambda store, project_id, row, client=None: self.kept.append(row))
        p.start()
        self.addCleanup(p.stop)
        # FB-01: hospitals are closed during the trial at every save (the closure:
        # test_trial_type_gate.py, test_failures_visible.py). small() is the small ward
        # block of test_failures_visible, so the closure is lifted for these polls.
        lifted = patch.object(TS, "closed_types", frozenset)
        lifted.start()
        self.addCleanup(lifted.stop)

    def row(self, minutes=40):
        return {"id": JOB, "state": "RUNNING", "expected_head": None, "created_at": at(minutes),
                "checkpoint": {"kind": "designer", "session_id": SID},
                "resume_command": {"action": "design", "brief": "فيلا من دورين"}}

    def poll(self, minutes=40):
        DW._LAST.clear()
        return DW.advance(self.store, PROJECT, ACTOR, self.row(minutes), client=self.api.client())

    def small(self, **extra):
        building = hospital(floors=1, cols=2, rows=2, beds=1)
        building.update(extra)
        return building


class UnreadFiles(Run):
    def test_files_that_cannot_be_read_now_leave_the_job_to_the_next_poll(self):
        self.api.finish(SID, building=json.dumps(self.small()).encode("utf-8"))
        with patch.object(DW, "_building", side_effect=D.DesignerError("DESIGNER_LIST_INCOMPLETE", 503)):
            waiting = self.poll()
        self.assertEqual(waiting["state"], "RUNNING", "a list that did not finish is read again, not raised")
        self.assertEqual(self.store.patches, [], "nothing is written for it")
        saved = self.poll()
        self.assertEqual(saved["state"], "SUCCEEDED", saved.get("error_code"))

    def test_files_still_unread_past_the_stale_age_fail_the_job_with_its_files_kept(self):
        self.api.finish(SID, building=json.dumps(self.small()).encode("utf-8"))
        stale = DW.STALE_RUN_S // 60 + 5
        with patch.object(DW, "_building", side_effect=D.DesignerError("DESIGNER_UPSTREAM_500", 502)):
            failed = self.poll(minutes=stale)
        self.assertEqual((failed["state"], failed["error_code"]), ("FAILED", "DESIGNER_FAILED"))
        self.assertEqual(self.store.patches[-1]["state"], "FAILED")
        self.assertEqual(self.kept, [failed], "the paid files are copied to our storage")
        self.assertIsNone(S.workspace(self.store, PROJECT, ACTOR).head)


class AuthorityFields(Run):
    def test_a_design_that_states_its_own_review_or_approval_is_saved_without_them(self):
        stated = {key: {"passed": True} for key in _SERVER_DERIVED_BUILDING_FIELDS}
        stated["engineer_approved"] = True
        stated["construction_approved"] = True
        building = self.small(**stated)
        building["meta"]["acs_plan_source"] = {"source_id": "x", "north": "E"}
        self.api.finish(SID, building=json.dumps(building).encode("utf-8"))
        saved = self.poll()
        self.assertEqual(saved["state"], "SUCCEEDED", saved.get("error_code"))
        ws = S.workspace(self.store, PROJECT, ACTOR)
        model = ws.get(ws.head).model
        for key in _SERVER_DERIVED_BUILDING_FIELDS:
            self.assertNotEqual(model.get(key), stated[key], key + " is ACS's, never the design's")
        self.assertNotIn("acs_plan_source", model.get("meta") or {}, "nor a plan-file receipt")

    def test_the_same_drop_applies_to_a_re_import_of_the_stored_file(self):
        raw = json.dumps(self.small(approval={"by": "agent"}, scorecard={"score": 100})).encode("utf-8")
        building = DW.parsed_building(raw)
        self.assertNotIn("approval", building)
        self.assertNotIn("scorecard", building)

    def test_the_designer_is_still_told_to_leave_them_out(self):
        for key in ("scorecard", "metrics", "validation", "review", "approval", "baseline", "authority"):
            self.assertIn(key, D.SYSTEM if hasattr(D, "SYSTEM") else Path(D.__file__).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
