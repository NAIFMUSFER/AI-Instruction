"""Audit SSC-03: the dependency audit also runs on a schedule, not only on a change.

The weekly workflow must run the same pip-audit and npm audit commands as the
required CI job, tell the owner through an issue, fail its run when the audit
does not pass, and never run on a pull request (it audits main, not a diff).
"""
from pathlib import Path
import re
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]
WEEKLY = ROOT / ".github" / "workflows" / "dependency-audit-weekly.yml"
CI = ROOT / ".github" / "workflows" / "ci.yml"
COMMANDS = ("pip-audit -r requirements.txt", "npm audit --package-lock-only")


class WeeklyDependencyAudit(unittest.TestCase):
    def setUp(self):
        self.text = WEEKLY.read_text(encoding="utf-8")
        self.flow = yaml.safe_load(self.text)
        self.on = self.flow.get("on", self.flow.get(True))

    def test_it_runs_every_week_and_never_on_a_pull_request(self):
        [entry] = self.on["schedule"]
        minute, hour, day, month, weekday = entry["cron"].split()
        self.assertEqual((day, month), ("*", "*"))
        self.assertRegex(weekday, r"^[0-6]$", "one run a week")
        self.assertIn("workflow_dispatch", self.on)
        self.assertNotIn("pull_request", self.on)
        self.assertNotIn("push", self.on)

    def test_it_runs_the_same_audit_as_the_required_ci_job(self):
        ci = CI.read_text(encoding="utf-8")
        for command in COMMANDS:
            self.assertIn(command, ci, "the CI job still runs " + command)
            self.assertIn(command, self.text)

    def test_a_failed_audit_reaches_the_owner_and_fails_the_run(self):
        self.assertEqual(self.flow["permissions"], {"contents": "read", "issues": "write"})
        steps = self.flow["jobs"]["audit"]["steps"]
        audit = next(s for s in steps if s.get("id") == "audit")
        # Each command's own exit code is read, not the exit code of tee.
        self.assertEqual(len(re.findall(r"PIPESTATUS\[0\]", audit["run"])), 2)
        issue = next(s for s in steps if "gh issue create" in s.get("run", ""))
        self.assertEqual(issue.get("if"), "always()")
        self.assertIn("acs-dependency", issue["run"])
        self.assertIn("gh issue close", issue["run"], "a clean run closes the issue")
        last = steps[-1]
        self.assertEqual(last["run"].strip(), "exit 1")
        self.assertEqual(last["if"], "steps.audit.outputs.failed != '0'")


if __name__ == "__main__":
    unittest.main()
