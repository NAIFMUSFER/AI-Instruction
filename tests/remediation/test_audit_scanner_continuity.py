"""Exercise both real audit steps with fake scanners and the Actions Bash flags."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import yaml

ROOT = Path(__file__).resolve().parents[2] / ".github" / "workflows"


def script(weekly):
    name = "dependency-audit-weekly.yml" if weekly else "ci.yml"
    job = "audit" if weekly else "dependency-audit"
    steps = yaml.safe_load((ROOT / name).read_text())["jobs"][job]["steps"]
    return next(x["run"] for x in steps if x.get("id") == "audit" or x.get("name", "").startswith("CVE scan"))


STUBS = r"""
mkdir -p logs
python() { return "$INSTALL_STATUS"; }
pip-audit() { echo python >> invoked; echo PY_RESULT; return "$PY_STATUS"; }
npm() { echo node >> invoked; echo JS_RESULT; return "$JS_STATUS"; }
"""


class ScannerContinuity(unittest.TestCase):
    def verify(self, weekly, py=0, js=0, install=0):
        code = script(weekly)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output = root / "step.out"
            env = dict(PATH=os.environ["PATH"], GITHUB_OUTPUT=str(output),
                       INSTALL_STATUS=str(install), PY_STATUS=str(py), JS_STATUS=str(js))
            run = subprocess.run(["bash", "--noprofile", "--norc", "-e", "-o", "pipefail",
                                  "-c", STUBS + code], cwd=root, env=env,
                                 capture_output=True, text=True, timeout=10)
            if install:
                self.assertEqual(run.returncode, install)
                self.assertEqual((root / "invoked").read_text().splitlines(), ["node"])
                self.assertIn("JS_RESULT", (root / "logs/dependency-audit.log").read_text())
                self.assertFalse(output.exists())
                return
            self.assertEqual((root / "invoked").read_text().splitlines(), ["python", "node"])
            log = (root / "logs/dependency-audit.log").read_text()
            self.assertIn("PY_RESULT", log)
            self.assertIn("JS_RESULT", log)
            if weekly:
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertIn("failed=" + str(int(bool(py or js))), output.read_text().splitlines())
            else:
                self.assertEqual(run.returncode, py or js, run.stderr)

    def test_weekly(self):
        for py, js in ((0, 0), (1, 0), (0, 1), (2, 1), (1, 2)):
            with self.subTest(py=py, js=js):
                self.verify(True, py, js)

    def test_required(self):
        for py, js in ((0, 0), (1, 0), (0, 1), (2, 1), (1, 2)):
            with self.subTest(py=py, js=js):
                self.verify(False, py, js)

    def test_setup_errors_never_pass(self):
        for weekly in (True, False):
            with self.subTest(weekly=weekly):
                self.verify(weekly, install=1)
                self.verify(weekly, install=2, js=1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
