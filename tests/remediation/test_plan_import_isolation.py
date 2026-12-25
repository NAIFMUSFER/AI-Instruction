"""The plan, export and session modules import with the standard library alone.

They answer reviews and edits in a process that must not carry the paid generator, the
compiler or the drawing library: each module is imported in a fresh interpreter without
site-packages (python -S) and must not have pulled one of them in. Eight workflows used
to say this one by one, each behind its own list of paths. Offline.
"""
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
HEAVY = ("acs_understand", "acs_compiler", "acs_bim", "ezdxf")
MODULES = (
    "acs_plan_review", "acs_plan_integrity", "acs_plan_bridge", "acs_plan_commands",
    "acs_plan_persisted_commands", "acs_plan_projection", "acs_plan_scorecard", "acs_plan_options",
    "acs_plan_semantic_locks", "acs_plan_semantic_diff", "acs_plan_lock_binding", "acs_plan_store",
    "acs_plan_store_reload", "acs_plan_session", "acs_plan_chat_orchestration", "acs_plan_http",
    "tools.acs_plan_handoff", "tools.acs_plan_ifc_export", "tools.acs_plan_pdf_export",
    "tools.acs_plan_svg_export",
)


class ImportIsolation(unittest.TestCase):
    def test_each_module_loads_without_the_generator_the_compiler_or_a_drawing_library(self):
        code = ("import importlib,sys; importlib.import_module(sys.argv[1]);"
                "print(' '.join(m for m in %r if m in sys.modules))" % (HEAVY,))
        for name in MODULES:
            with self.subTest(module=name):
                run = subprocess.run([sys.executable, "-S", "-c", code, name], cwd=ROOT,
                                     capture_output=True, text=True, timeout=60)
                self.assertEqual(run.returncode, 0, run.stderr[-600:])
                self.assertEqual(run.stdout.strip(), "", name + " pulls these in")


if __name__ == "__main__":
    unittest.main(verbosity=2)
