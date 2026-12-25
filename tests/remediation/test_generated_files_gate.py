"""Every generated browser file is held to the script that writes it.

Two generators sat outside the hand-kept lists (audit 2026-12-25, tools2#1 and tools3#0):
a change to the source of the architectural layer, or a hand edit of its output, passed
every check. tools/regenerate_blocks.py now runs each script without a ``--check`` of its
own and compares; CI must run the others with ``--check``. Offline, on a copy of the tree.
"""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class GeneratedFiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.dir.cleanup)
        cls.root = Path(cls.dir.name)
        for folder in ("tools", "public"):
            shutil.copytree(ROOT / folder, cls.root / folder,
                            ignore=shutil.ignore_patterns("vendor", "__pycache__", "assets", "demo", "examples"))
        for spec in ROOT.glob("acs_*"):
            shutil.copy(spec, cls.root)

    def gate(self):
        ran = subprocess.run([sys.executable, str(self.root / "tools/regenerate_blocks.py")],
                             capture_output=True, text=True)
        return ran.returncode, ran.stdout + ran.stderr

    def edit(self, name, extra):
        path = self.root / name
        before = path.read_text(encoding="utf-8")
        self.addCleanup(path.write_text, before, encoding="utf-8")
        path.write_text(extra(before), encoding="utf-8")

    def test_the_committed_files_are_what_their_generators_write(self):
        code, out = self.gate()
        self.assertEqual(code, 0, out)

    def test_a_source_changed_without_its_output_is_refused(self):
        output = self.root / "public/app/generated/arch-detail-bridge.js"
        self.addCleanup(output.write_bytes, output.read_bytes())
        self.edit("tools/_archdetail_bridge_block.js", lambda t: t + "\n/* one more line */\n")
        code, out = self.gate()
        self.assertEqual(code, 1, out)
        self.assertIn("arch-detail-bridge.js", out)

    def test_a_hand_edit_inside_an_output_is_refused(self):
        self.edit("public/app/generated/arch-detail-bridge.js",
                  lambda t: t.replace("(module scope) ===== */\n", "(module scope) ===== */\n/* by hand */\n", 1))
        code, out = self.gate()
        self.assertEqual(code, 1, out)
        self.assertIn("arch-detail-bridge.js", out)

    def test_every_other_build_script_is_checked_by_ci(self):
        ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        for script in sorted((ROOT / "tools").glob("build_*.py")):
            if "--check" in script.read_text(encoding="utf-8"):
                with self.subTest(script=script.name):
                    self.assertRegex(ci, r"python3? tools/%s --check" % re.escape(script.name))


if __name__ == "__main__":
    unittest.main(verbosity=2)
