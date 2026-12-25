"""One rule for whether a design used one of the account's designs: what he received.

Audit UXD-09: the failure card never said whether the attempt was one of the account's
designs; the job view carries ``counted``. Audit 25 Dec 2026: the rule was a list of the
failures that do not count, so every other one did, and two of them closed the account
with nothing received. Now a run counts while it runs and when it saved its version, and
no failure code can use a design by being new.

    ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_audit_design_counted.py
"""
from __future__ import annotations

import ast
import glob
import os
import re
import unittest

import acs_agent_designer as D
import acs_designer_workspace as DW
import acs_workspace_http as HTTP
from acs_plan_review import PlanError


def design_row(state="FAILED", error_code="DESIGNER_FAILED", session_id="sesn_1", **checkpoint):
    return {"id": "job-1", "state": state, "error_code": error_code,
            "checkpoint": dict({"kind": DW.KIND, "session_id": session_id}, **checkpoint)}


class _Rows:
    """designs_counted's store: answers its one query with the given rows."""

    def __init__(self, rows):
        self.rows = rows

    def _request(self, method, path, *args, **kwargs):
        assert method == "GET" and "acs_workspace_jobs" in path, path
        failed = "&state=eq.FAILED" in path
        return [dict(r, provider_failure=r["checkpoint"].get("provider_failure"), session_id=r["checkpoint"]["session_id"])
                for r in self.rows if r["checkpoint"].get("session_id") and (not failed or r["state"] == "FAILED")]


class DesignCounted(unittest.TestCase):
    def test_a_run_counts_while_it_runs_and_when_it_saved_its_version(self):
        self.assertTrue(DW.counts_as_design(design_row(state="RUNNING", error_code=None)))
        self.assertTrue(DW.counts_as_design(design_row(state="SUCCEEDED", error_code=None)))

    def test_no_failure_of_ours_counts_whatever_its_code(self):
        """Every string a run can end with, read from the source, and one nobody wrote yet."""
        codes = {"A_CODE_ADDED_TOMORROW", "STORE_UNAVAILABLE", "PROVIDER_OUTCOME_UNKNOWN", "SERVER_RESTART", None}
        root = os.path.dirname(os.path.abspath(DW.__file__))
        for path in ("acs_designer_workspace.py", "acs_openai_design.py", "acs_agent_designer.py"):
            with open(os.path.join(root, path), encoding="utf-8") as handle:
                codes |= {n.value for n in ast.walk(ast.parse(handle.read())) if isinstance(n, ast.Constant)
                          and isinstance(n.value, str) and re.fullmatch(r"[A-Z]{3,}(_[A-Z0-9]+)+", n.value)}
        self.assertGreater(len(codes), 40)
        counted = {code for code in codes if DW.counts_as_design(design_row(error_code=code))}
        self.assertEqual(counted, {"TRIAL_TYPE_CLOSED", "STALE_REVISION"},
                         "only a finished design that the member's own act keeps out")
        self.assertEqual(counted, set(DW.trial_admission()["count_failed"]), "the database is sent the same")

    def test_the_database_uses_the_same_ends_by_itself(self):
        """The newest definition of the database's own rule, used when a project is deleted."""
        root = os.path.dirname(os.path.abspath(DW.__file__))
        newest = ""
        for path in sorted(glob.glob(os.path.join(root, "supabase/migrations/*.sql"))):
            with open(path, encoding="utf-8") as handle:
                sql = handle.read()
            newest = sql if "function acs_private.acs_trial_slot(" in sql else newest
        default = re.search(r"policy->'count_failed', '(\[[^']*\])'::jsonb", newest)
        self.assertIsNotNone(default, "the rule is by what was received")
        self.assertEqual(ast.literal_eval(default.group(1)), sorted(DW.COUNTED_ENDS))
        self.assertNotIn("policy->'skip_errors'", newest)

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
        rows = [design_row(), design_row(session_id=None), design_row(error_code="TRIAL_TYPE_CLOSED"),
                design_row(error_code=sorted(D.PROVIDER_FAILURES)[0]),
                design_row(error_code="DESIGNER_FAILED", provider_failure=sorted(D.PROVIDER_FAILURES)[0]),
                design_row(state="SUCCEEDED", error_code=None)]
        self.assertEqual(DW.designs_counted(_Rows(rows), "actor-1"), 2)
        self.assertEqual(sum(1 for r in rows if DW.counts_as_design(r)), 2)

    def test_a_design_that_never_comes_out_is_stopped_after_three_paid_tries(self):
        """Not counted is not without end: each was paid for, so a fourth of the day is refused."""
        def refused(*ends):
            try:
                DW.refuse_unsaved_again(_Rows([design_row(error_code=code, **more) for code, more in ends]), "actor-1")
            except PlanError as exc:
                return exc.code
        cut, bad = (DW.REPLY_CUT, {}), ("DESIGNER_OUTPUT_INVALID", {})
        self.assertIsNone(refused(cut, bad))
        self.assertEqual(refused(cut, cut, cut), DW.TOO_LARGE, "the building is too large: said as that")
        self.assertEqual(refused(cut, bad, bad), "DESIGNER_TRIES_A_DAY")
        busy, stopped = ("DESIGNER_PROVIDER_BUSY", {}), ("DESIGNER_FAILED", {"provider_failure": "DESIGNER_PROVIDER_CREDIT"})
        ours = [busy, stopped, ("SERVER_RESTART", {}), ("DESIGNER_SESSION_GONE", {}), ("DESIGNER_START_FAILED", {})]
        self.assertIsNone(refused(cut, bad, *ours), "a stop of the service or of our server never holds him back")
        ours = [(code, {}) for code in ("STORE_UNAVAILABLE", "DESIGNER_FAILED", "PROVIDER_OUTCOME_UNKNOWN")]
        self.assertIsNone(refused(cut, bad, *ours), "nor a fault of ours, or an answer nobody saw: no word of his is at fault")
        words = DW.message("DESIGNER_TRIES_A_DAY")
        for part in ("ولم يُحتسب عليك", "وصفك محفوظ", "بعد 24 ساعة", "مراحل"):
            self.assertIn(part, words)

    def test_the_job_view_carries_it_for_a_design_only(self):
        view = HTTP._job_view(design_row())["job"]
        self.assertEqual(view["kind"], "design")
        self.assertIs(view["counted"], False)
        self.assertIs(HTTP._job_view(design_row(error_code="TRIAL_TYPE_CLOSED"))["job"]["counted"], True)
        self.assertIs(HTTP._job_view(design_row(error_code=sorted(D.PROVIDER_FAILURES)[0]))["job"]["counted"], False)
        self.assertIs(HTTP._job_view(design_row(session_id=None))["job"]["counted"], False)
        quick = {"id": "job-2", "state": "FAILED", "error_code": "ACS_UPSTREAM_TIMEOUT",
                 "checkpoint": {}, "resume_command": {"action": "generate"}}
        self.assertNotIn("counted", HTTP._job_view(quick)["job"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
