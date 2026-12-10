"""Audit UXD-09: a failed design says whether it used one of the trial's designs.

The failure card never said whether the attempt was one of the account's designs.
The job view now carries ``counted``, worked out the way designs_counted counts
a design: a session was opened, and the provider did not stop it.

    ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_audit_design_counted.py
"""
from __future__ import annotations

import unittest

import acs_agent_designer as D
import acs_designer_workspace as DW
import acs_workspace_http as HTTP


def design_row(state="FAILED", error_code="DESIGNER_FAILED", session_id="sesn_1", **checkpoint):
    return {"id": "job-1", "state": state, "error_code": error_code,
            "checkpoint": dict({"kind": DW.KIND, "session_id": session_id}, **checkpoint)}


class _Rows:
    """designs_counted's store: answers its one query with the given rows."""

    def __init__(self, rows):
        self.rows = rows

    def _request(self, method, path, *args, **kwargs):
        assert method == "GET" and "acs_workspace_jobs" in path, path
        return [dict(r, provider_failure=r["checkpoint"].get("provider_failure"))
                for r in self.rows if r["checkpoint"].get("session_id")]


class DesignCounted(unittest.TestCase):
    def test_a_run_with_a_session_is_counted(self):
        self.assertTrue(DW.counts_as_design(design_row()))
        self.assertTrue(DW.counts_as_design(design_row(state="SUCCEEDED", error_code=None)))

    def test_a_run_that_never_opened_a_session_is_not(self):
        self.assertFalse(DW.counts_as_design(design_row(session_id=None)))
        self.assertFalse(DW.counts_as_design(design_row(session_id="")))
        self.assertFalse(DW.counts_as_design({"id": "x", "checkpoint": None}))
        self.assertFalse(DW.counts_as_design(None))

    def test_a_run_the_provider_stopped_is_not(self):
        for code in sorted(D.PROVIDER_FAILURES):
            with self.subTest(code=code):
                self.assertFalse(DW.counts_as_design(design_row(error_code=code)))
                self.assertFalse(DW.counts_as_design(design_row(error_code="DESIGNER_FAILED", provider_failure=code)))

    def test_it_agrees_with_designs_counted(self):
        rows = [design_row(), design_row(session_id=None),
                design_row(error_code=sorted(D.PROVIDER_FAILURES)[0]),
                design_row(error_code="DESIGNER_FAILED", provider_failure=sorted(D.PROVIDER_FAILURES)[0]),
                design_row(state="SUCCEEDED", error_code=None)]
        self.assertEqual(DW.designs_counted(_Rows(rows), "actor-1"),
                         sum(1 for r in rows if DW.counts_as_design(r)))

    def test_the_job_view_carries_it_for_a_design_only(self):
        view = HTTP._job_view(design_row())["job"]
        self.assertEqual(view["kind"], "design")
        self.assertIs(view["counted"], True)
        self.assertIs(HTTP._job_view(design_row(error_code=sorted(D.PROVIDER_FAILURES)[0]))["job"]["counted"], False)
        self.assertIs(HTTP._job_view(design_row(session_id=None))["job"]["counted"], False)
        quick = {"id": "job-2", "state": "FAILED", "error_code": "ACS_UPSTREAM_TIMEOUT",
                 "checkpoint": {}, "resume_command": {"action": "generate"}}
        self.assertNotIn("counted", HTTP._job_view(quick)["job"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
