"""The dependency scan leaves no finding out, runs both scanners, and fails on either.

Until Pillow 13.1.0 (2 January 2027) one advisory was excluded for the server image. That
exclusion is gone: a new one would have to change this test and DEPENDENCY-POLICY.md.
"""
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"
AUDIT = yaml.safe_load((WORKFLOWS / "ci.yml").read_text())["jobs"]["dependency-audit"]
SCAN = next(s for s in AUDIT["steps"] if s.get("name", "").startswith("CVE scan"))


class DependencyScan(unittest.TestCase):
    def test_no_workflow_leaves_a_finding_out(self):
        for workflow in WORKFLOWS.glob("*.yml"):
            self.assertNotIn("--ignore-vuln", workflow.read_text(), workflow.name)
        self.assertNotIn("if", AUDIT)
        self.assertNotIn("continue-on-error", SCAN)

    def test_shipped_scan_arguments_and_exit_codes(self):
        # Stand-ins for pip installation and both scanners.
        harness = """
mkdir logs
python() { :; }
pip-audit() { echo "scan $*"; return "$audit_rc"; }
npm() { echo "npm $*"; return "$npm_rc"; }
"""
        for audit_rc, npm_rc in ((0, 0), (1, 0), (2, 0), (0, 1), (1, 1)):
            with self.subTest(pip=audit_rc, npm=npm_rc), tempfile.TemporaryDirectory() as tmp:
                run = subprocess.run(["bash", "-c", harness + SCAN["run"]], cwd=tmp,
                                     env=dict(audit_rc=str(audit_rc), npm_rc=str(npm_rc)),
                                     capture_output=True, text=True)
                said = run.stdout.splitlines()
                self.assertIn("scan -r requirements.txt --strict", said, run.stderr)
                self.assertIn("npm audit --package-lock-only", said, run.stderr)
                self.assertEqual(run.returncode, audit_rc or npm_rc, run.stderr)

    def test_server_and_designer_sandbox_pin_the_same_image_library(self):
        import sys
        sys.path.insert(0, str(ROOT))
        import acs_agent_designer as D
        pin = next(p for p in D.ENV_PIP if p.startswith("pillow=="))
        for name in ("requirements.in", "requirements.txt", "requirements.lock"):
            pins = [line.split()[0].lower() for line in (ROOT / name).read_text(encoding="utf-8").splitlines()
                    if line.lower().startswith("pillow")]
            self.assertEqual(pins, [pin], name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
