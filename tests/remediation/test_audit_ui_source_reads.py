"""Audit TC-06 (re-verification 2026-12-09): no new test reads the UI's source text.

Tests that read a module under public/app/ui/ as text and cut functions out of it
break whenever the code moves, and pass when the shipped function is never run.
The pure helpers they leaned on most are now in modules the tests import
(public/app/ui/design-status.mjs). The tests that still read UI source are listed
in tests/ui_source_readers.txt. This gate fails when a test that is not listed
reads UI source, when a listed test no longer does (take it off the list), and
when the list grows past its first record, so the number only goes down. A new
test imports what it checks, or drives the page in a browser. Offline.
"""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
LIST = ROOT / "tests" / "ui_source_readers.txt"
FIRST_RECORD = 81
EXTS = (".py", ".js", ".mjs", ".cjs")
READ = re.compile(r"readFileSync|readFile\(|read_text|\bopen\(")
UI_PATH = re.compile(r"app/ui/[\w./-]+\.(?:mjs|js)\b")
IMPORTED = re.compile(r"""\b(?:from|import)\s*\(?\s*['"][^'"\n]*app/ui/[^'"\n]*['"]""")


def reads_ui_source(text):
    """A test reads UI source when it both reads files and names a module under app/ui/ other
    than to import it: one that imports the page's function and reads a fixture is the way asked for."""
    return bool(READ.search(text) and UI_PATH.search(IMPORTED.sub("", text)))


def readers(root=ROOT):
    out = set()
    for p in (root / "tests").rglob("test_*"):
        if p.suffix in EXTS and reads_ui_source(p.read_text(encoding="utf-8", errors="replace")):
            out.add(p.relative_to(root).as_posix())
    return out


def listed(text):
    return {ln.strip() for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")}


class NoNewSourceReaders(unittest.TestCase):
    def setUp(self):
        self.now = readers()
        self.list = listed(LIST.read_text(encoding="utf-8"))

    def test_every_test_that_reads_ui_source_is_listed(self):
        self.assertEqual(sorted(self.now - self.list), [],
                         "import the function from its module instead of reading the page's source text")

    def test_every_listed_test_still_reads_it(self):
        self.assertEqual(sorted(self.list - self.now), [], "take these off tests/ui_source_readers.txt")

    def test_the_list_only_shrinks(self):
        self.assertLessEqual(len(self.list), FIRST_RECORD)

    def test_the_moved_helpers_are_imported_not_read(self):
        for rel in ("tests/remediation/test_design_status.mjs",):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("from '../../public/app/ui/design-status.mjs'", text)
            self.assertFalse(reads_ui_source(text), rel)


class TheDetectorItself(unittest.TestCase):
    def test_a_read_and_a_ui_path_together_count(self):
        self.assertTrue(reads_ui_source("const s=fs.readFileSync('public/app/ui/connected-workspace.mjs','utf8')"))
        self.assertTrue(reads_ui_source("src = (ROOT / 'public/app/ui/plan-upload.mjs').read_text()"))

    def test_an_import_alone_does_not(self):
        self.assertFalse(reads_ui_source("import {x} from '../../public/app/ui/design-status.mjs';"))
        self.assertFalse(reads_ui_source("const raw=fs.readFileSync('fixtures/villa.json');"))
        self.assertFalse(reads_ui_source("import {x} from '../../public/app/ui/a.mjs';fs.readFileSync(0,'utf8')"))
        self.assertFalse(reads_ui_source("await import('/app/ui/a.mjs');const p=fs.readFileSync('plan.json')"))
        self.assertTrue(reads_ui_source("import {x} from '../app/ui/a.mjs';fs.readFileSync('../app/ui/b.mjs')"))

    def test_comments_in_the_list_are_ignored(self):
        self.assertEqual(listed("# why\n\ntests/a/test_b.mjs\n  # note\n"), {"tests/a/test_b.mjs"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
