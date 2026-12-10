"""Audit TC-03 (re-verification 2026-12-09): every test file runs somewhere.

57 test files were named in no workflow, so CI never ran them. Two of them had
gone stale unseen (the phase 4 model regression against a mesh baseline older
than the one-piece-per-rectangle slab, and the frame-rate harness writing over
its committed record), and the real-Chromium half of the WebGL diagnostics sat
in a job with no browser.

This guard reads every workflow and fails when a file named
tests/**/test_*.py|js|mjs|cjs is neither named there (a path, a glob such as
tests/remediation/test_audit_*.py, or a bare name the phase 3 browser runner
resolves under tests/phase3/) nor listed in tests/RETIRED.txt with a reason.
Comments in a workflow do not count as running a file. It also fails when a
workflow names a test file that does not exist. Offline, no network.
"""
import fnmatch
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"
RETIRED = ROOT / "tests" / "RETIRED.txt"
EXTS = (".py", ".js", ".mjs", ".cjs")
TOKEN = re.compile(r"[\w$./*?{}\[\]-]+")
TEST_PATH = re.compile(r"/test_[^/]*\.(py|js|mjs|cjs)$")
BARE = re.compile(r"test_[\w*?]+\.(py|js|mjs|cjs)$")
GLOB_CHARS = set("*?[")


def strip_comments(text):
    """Drop YAML and shell comments: a # at the start of a line or after a space."""
    return "".join(re.sub(r"(^|\s)#.*$", r"\1", ln) for ln in text.splitlines(True))


def named_in(texts):
    """Test paths and globs the workflow texts name, relative to the repository."""
    named = set()
    for text in texts:
        for tok in TOKEN.findall(strip_comments(text)):
            tok = tok.replace("$PWD/", "").replace("${PWD}/", "")
            if "tests/" in tok:
                tok = tok[tok.index("tests/"):]
                if TEST_PATH.search(tok):
                    named.add(tok)
            elif BARE.match(tok):
                # tests/phase3/lib/run_browser.js resolves a bare name under tests/phase3/.
                named.add("tests/phase3/" + tok)
    return named


def test_files(root):
    return sorted(
        p.relative_to(root).as_posix()
        for p in (root / "tests").rglob("test_*")
        if p.is_file() and p.suffix in EXTS
    )


def retired(text):
    """{path: reason} from RETIRED.txt; a line without a reason is kept with ''."""
    out = {}
    for ln in text.splitlines():
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        parts = re.split(r"\s+(?:—|--|-)\s+", ln, maxsplit=1)
        out[parts[0].strip()] = parts[1].strip() if len(parts) > 1 else ""
    return out


def unrun(files, named, retired_paths):
    return [f for f in files
            if f not in retired_paths and not any(fnmatch.fnmatchcase(f, n) for n in named)]


class EveryTestRuns(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.texts = [p.read_text(encoding="utf-8") for p in sorted(WORKFLOWS.glob("*.yml"))]
        cls.named = named_in(cls.texts)
        cls.files = test_files(ROOT)
        cls.retired = retired(RETIRED.read_text(encoding="utf-8"))

    def test_the_tree_and_the_workflows_were_read(self):
        self.assertGreater(len(self.texts), 1)
        self.assertGreater(len(self.files), 400)
        self.assertIn("tests/phase4/test_model_regression.js", self.files)

    def test_every_test_file_is_run_by_a_workflow_or_retired_with_a_reason(self):
        missing = unrun(self.files, self.named, set(self.retired))
        self.assertEqual(missing, [], "\n".join(
            ["Test files no workflow runs. Add each to a job in .github/workflows/ci.yml,"
             " or list it in tests/RETIRED.txt with the reason:"] + missing))

    def test_every_retired_file_exists_and_says_why(self):
        for path, reason in self.retired.items():
            with self.subTest(path=path):
                self.assertTrue((ROOT / path).is_file(), path + " is not a file")
                self.assertGreaterEqual(len(reason), 10, path + " has no reason")

    def test_a_retired_file_is_not_also_run(self):
        both = [p for p in self.retired if any(fnmatch.fnmatchcase(p, n) for n in self.named)]
        self.assertEqual(both, [])

    def test_every_test_path_a_workflow_names_exists(self):
        absent = sorted(n for n in self.named
                        if not GLOB_CHARS & set(n) and not (ROOT / n).is_file())
        self.assertEqual(absent, [], "workflows name test files that do not exist")

    def test_every_glob_a_workflow_names_matches_a_file(self):
        for g in sorted(n for n in self.named if GLOB_CHARS & set(n)):
            with self.subTest(glob=g):
                self.assertTrue(any(fnmatch.fnmatchcase(f, g) for f in self.files), g)

    def test_the_57_files_of_the_audit_now_run(self):
        for path in ("tests/phase1/test_gate.js", "tests/phase4/test_browser_parity.js",
                     "tests/phase6/test_responsive.js", "tests/remediation/test_performance.js",
                     "tests/remediation/test_plan_read_retry.py",
                     "tests/remediation/test_landing_first_paint.cjs"):
            with self.subTest(path=path):
                self.assertTrue(any(fnmatch.fnmatchcase(path, n) for n in self.named))


class TheMatcherItself(unittest.TestCase):
    """The guard must see what it is meant to see, on made-up workflows."""

    FILES = ["tests/phase3/test_visual.js", "tests/phase2/test_a.js",
             "tests/remediation/test_x.py", "tests/remediation/test_y.cjs"]

    def test_a_file_named_nowhere_is_reported(self):
        named = named_in(["run: node tests/lib/run.js tests/phase2/test_*.js test_visual.js"])
        self.assertEqual(unrun(self.FILES, named, set()),
                         ["tests/remediation/test_x.py", "tests/remediation/test_y.cjs"])

    def test_a_file_named_only_in_a_comment_does_not_count(self):
        named = named_in(["  # tests/remediation/test_x.py used to run here\n"
                          "  run: echo hi  # tests/remediation/test_y.cjs too\n"])
        self.assertEqual(unrun(self.FILES[2:], named, set()), self.FILES[2:])

    def test_pwd_paths_and_retired_files_count(self):
        named = named_in(['  "$PWD/tests/remediation/test_x.py" \\\n'])
        self.assertEqual(unrun(self.FILES[2:], named, {"tests/remediation/test_y.cjs"}), [])

    def test_retired_lines_keep_their_reason(self):
        r = retired("# note\n\ntests/a/test_b.js — needs a GPU we do not have\n"
                    "tests/a/test_c.py\n")
        self.assertEqual(r, {"tests/a/test_b.js": "needs a GPU we do not have",
                             "tests/a/test_c.py": ""})


if __name__ == "__main__":
    unittest.main(verbosity=2)
