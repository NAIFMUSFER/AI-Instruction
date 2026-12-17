"""Audit DP-05: one status answer that found no session failed a paid designer run.

A 404 can be the provider's own passing state, for example just after a deploy or
while an account changes. The run now fails only after MISSING_POLLS reads in a
row found no session (about a minute of polls). One read that finds it starts
the count again. FB-23: such a run ends DESIGNER_SESSION_GONE, said plainly,
and is not one of the account's designs (the session is ours to keep).

Offline: the Managed Agents API is designer_fake_api, the revision store SQLite.
"""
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
from acs_plan_store import SQLitePlanStore  # noqa: E402
from designer_fake_api import DesignerAPI  # noqa: E402
from test_failures_visible import JOB, SID, Store, at  # noqa: E402
from test_workspace_job_lifecycle import ACTOR, PROJECT  # noqa: E402


class MissingSession(unittest.TestCase):
    def setUp(self):
        DW._LAST.clear()
        DW._MISSING.clear()
        self.addCleanup(DW._MISSING.clear)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        db = SQLitePlanStore(Path(self.tmp.name) / "p.sqlite3")
        db.create_project(PROJECT, owner_id=ACTOR)
        self.store = Store(db)
        self.api = DesignerAPI()
        self.api.sessions[SID] = {"id": SID, "status": "running", "usage": {},
                                  "metadata": {"acs": D.PRODUCT_TAG, "project": PROJECT, "job": JOB}}
        p = patch.object(DW, "mirror_later", lambda store, project_id, row, client=None: None)
        p.start()
        self.addCleanup(p.stop)

    def poll(self, missing):
        DW._LAST.clear()
        row = {"id": JOB, "state": "RUNNING", "expected_head": None, "created_at": at(20),
               "checkpoint": {"kind": "designer", "session_id": SID},
               "resume_command": {"action": "design", "brief": "فيلا من دورين"}}
        if not missing:
            return DW.advance(self.store, PROJECT, ACTOR, row, client=self.api.client())
        with patch.object(D, "status", side_effect=D.DesignerError("DESIGNER_SESSION_NOT_FOUND", 404)):
            return DW.advance(self.store, PROJECT, ACTOR, row, client=self.api.client())

    def test_a_session_missing_for_a_moment_leaves_the_run_going(self):
        self.assertEqual(DW.MISSING_POLLS, 4)
        for _ in range(DW.MISSING_POLLS - 1):
            self.assertEqual(self.poll(missing=True)["state"], "RUNNING")
        self.assertEqual(self.poll(missing=False)["state"], "RUNNING", "found again")
        self.assertNotIn(JOB, DW._MISSING, "the count starts again")
        for _ in range(DW.MISSING_POLLS - 1):
            self.assertEqual(self.poll(missing=True)["state"], "RUNNING")

    def test_a_session_missing_for_four_reads_in_a_row_fails_the_job(self):
        for _ in range(DW.MISSING_POLLS - 1):
            self.poll(missing=True)
        failed = self.poll(missing=True)
        self.assertEqual((failed["state"], failed["error_code"]), ("FAILED", DW.SESSION_GONE))
        self.assertFalse(DW.counts_as_design(failed), "not one of the account's designs")
        self.assertIn("لم يُحتسب عليك", DW.failure_message(failed["error_code"]))
        self.assertNotIn(JOB, DW._MISSING)


if __name__ == "__main__":
    unittest.main()
