"""Only the verified server image can exclude the missing ImageMath component."""
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.pillow_scope import eligible, reviewed_locks

WORKFLOWS = ROOT / ".github" / "workflows"
AUDIT = yaml.safe_load((WORKFLOWS / "ci.yml").read_text())["jobs"]["dependency-audit"]
SCAN = next(s for s in AUDIT["steps"] if s.get("name", "").startswith("CVE scan"))
NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)
PIN = "pillow==13.0.0"
CVE = "CVE-2026-137940"


class ImageScope(unittest.TestCase):
    def setUp(self):
        self.item = dict(id="GHSA-rr9w-vmjp-9cg9", aliases=[CVE], fixed_in=[], withdrawn=None)
        self.release = dict(info=dict(name="pillow", version="13.0.0"), vulnerabilities=[self.item])

    def test_only_the_reviewed_pin_until_expiry(self):
        self.assertTrue(eligible(NOW, PIN, self.release))
        for pins in ("", "pillow==12.3.0", PIN + "\n" + PIN):
            self.assertFalse(eligible(NOW, pins, self.release))
        expiry = datetime(2027, 1, 15, tzinfo=timezone.utc)
        self.assertFalse(eligible(expiry, PIN, self.release))

    def test_new_release_or_advisory_change_disables_exception(self):
        for name, version in (("pillow", "13.1.0"), ("other", "13.0.0")):
            self.assertFalse(eligible(NOW, PIN, dict(self.release, info=dict(name=name, version=version))))
        for changes in (dict(fixed_in=["13.1.0"]), dict(aliases=[]), dict(id="other"), dict(withdrawn="today")):
            release = dict(self.release, vulnerabilities=[dict(self.item, **changes)])
            self.assertFalse(eligible(NOW, PIN, release))

    def test_incomplete_or_conflicting_advisories_keep_the_full_scan(self):
        for items in (None, [], [None], [{}], [dict(self.item, aliases=CVE)], [self.item, self.item],
                      [dict(self.item, id="other", fixed_in=["13.1.0"]), self.item],
                      [{k: v for k, v in self.item.items() if k != "withdrawn"}]):
            self.assertFalse(eligible(NOW, PIN, dict(self.release, vulnerabilities=items)))

    def test_both_lock_copies_and_direct_dependency_must_agree(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("requirements.in", "requirements.txt", "requirements.lock"):
                (root / name).write_text(PIN)
            self.assertTrue(eligible(NOW, reviewed_locks(root), self.release))
            for name in ("requirements.in", "requirements.txt", "requirements.lock"):
                (root / name).write_text("pillow==13.1.0")
                self.assertFalse(eligible(NOW, reviewed_locks(root), self.release))
                (root / name).write_text(PIN)

    def test_only_successful_image_job_can_supply_evidence(self):
        self.assertEqual(AUDIT["needs"], "docker-build")
        self.assertIn("needs.docker-build.result == 'success'", SCAN["env"]["IMAGE_PILLOW"])
        self.assertIn("needs.docker-build.outputs.pillow_without_imagemath", SCAN["env"]["IMAGE_PILLOW"])
        self.assertNotIn("--ignore-vuln", (WORKFLOWS / "dependency-audit-weekly.yml").read_text())

    def test_shipped_scan_arguments_and_exit_codes(self):
        # Stand-ins for pip installation, the PyPI eligibility check and both scanners.
        harness = """
mkdir logs
python() { if [[ "$1" == tools/pillow_scope.py ]]; then return "$scope_rc"; fi; }
pip-audit() { echo "scan $*"; return "$audit_rc"; }
npm() { return "$npm_rc"; }
"""
        for image, scope_rc, audit_rc, npm_rc in (
            ("", 0, 1, 0), ("13.1.0", 0, 1, 0), ("13.0.0", 1, 1, 0),
            ("13.0.0", 0, 0, 0), ("13.0.0", 0, 1, 0), ("13.0.0", 0, 2, 0), ("13.0.0", 0, 0, 1),
        ):
            with self.subTest(image=image, scope=scope_rc, pip=audit_rc, npm=npm_rc), tempfile.TemporaryDirectory() as tmp:
                run = subprocess.run(["bash", "-c", harness + SCAN["run"]], cwd=tmp,
                                     env=dict(IMAGE_PILLOW=image, scope_rc=str(scope_rc),
                                              audit_rc=str(audit_rc), npm_rc=str(npm_rc)),
                                     capture_output=True, text=True)
                args = "scan -r requirements.txt --strict"
                if image == "13.0.0" and scope_rc == 0:
                    args += " --ignore-vuln " + CVE
                self.assertIn(args, run.stdout.splitlines(), run.stderr)
                self.assertEqual(run.returncode, audit_rc or npm_rc, run.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
