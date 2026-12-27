"""Audit TC-03 (re-verification 2026-12-09): every test file runs somewhere.

57 test files were named in no workflow, so CI never ran them. Two of them had
gone stale unseen (the phase 4 model regression against a mesh baseline older
than the one-piece-per-rectangle slab, and the frame-rate harness writing over
its committed record), and the real-Chromium half of the WebGL diagnostics sat
in a job with no browser.

This guard reads the commands of every workflow and fails when a file named
tests/**/test_*.py|js|mjs|cjs is neither named there (a path, a glob such as
tests/remediation/test_audit_*.py, or a bare name the phase 3 browser runner
resolves under tests/phase3/) nor listed in tests/RETIRED.txt with a reason.
Only a step's `run` counts: a comment, or the list of paths that starts a
workflow, runs nothing. It also fails when a workflow names a test file that
does not exist. Offline, no network.

Named somewhere was not enough (audit 2026-12-25). 78 files ran only in
workflows that start when a listed path changes, and those lists missed modules
the tests import, so most changes to the server never started them. A test now
has to run on every pull request: in ci.yml, or in a workflow without a path
filter. FILTERED names the two exceptions, browser suites only, and the filter
must hold every file those suites load.
"""
import fnmatch
from pathlib import Path
import re
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"
RETIRED = ROOT / "tests" / "RETIRED.txt"
EXTS = (".py", ".js", ".mjs", ".cjs")
TOKEN = re.compile(r"[\w$./*?{}\[\]-]+")
TEST_PATH = re.compile(r"/test_[^/]*\.(py|js|mjs|cjs)$")
BARE = re.compile(r"test_[\w*?]+\.(py|js|mjs|cjs)$")
GLOB_CHARS = set("*?[")
# Workflows that may keep a path filter, and the paths their suites open in the browser.
FILTERED = {
    # Eight browsers, up to an hour each, that open the visitor's page and call no server:
    # a change outside public/ cannot reach them.
    "public-apartment-journey.yml": ("public/index.html", "public/app/main.js"),
    # The monitor of the published site, tried when the monitor itself changes.
    "delivery-published.yml": (),
}
LOADED = re.compile(r"""(?:require\(|from\s+|import\()\s*['"](\.\.?/[^'"]+)['"]""")


def commands(workflow):
    """The text of every `run` step of a parsed workflow."""
    return "\n".join(step.get("run", "") for job in workflow["jobs"].values()
                     for step in job.get("steps", ()))


def pull_request_paths(workflow):
    """None when the workflow never runs on a pull request, [] when it always does, else its filter."""
    on = workflow.get("on", workflow.get(True))        # YAML 1.1 reads the key `on` as true
    if isinstance(on, str) or isinstance(on, list):
        return [] if "pull_request" in on else None
    if "pull_request" not in on:
        return None
    rule = on["pull_request"] or {}
    return list(rule.get("paths") or ()) + ["!" + p for p in rule.get("paths-ignore") or ()]


def loads(path, root, seen=None):
    """The repository files a Node suite requires, and theirs."""
    seen = set() if seen is None else seen
    if path in seen or not path.is_file():
        return seen
    seen.add(path)
    for name in LOADED.findall(path.read_text(encoding="utf-8")):
        loads((path.parent / name).resolve(), root, seen)
    return seen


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
        cls.workflows = {p.name: yaml.safe_load(p.read_text(encoding="utf-8"))
                         for p in sorted(WORKFLOWS.glob("*.yml"))}
        cls.texts = [commands(w) for w in cls.workflows.values()]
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

    def test_every_test_runs_on_every_pull_request(self):
        always = named_in(commands(w) for w in self.workflows.values()
                          if pull_request_paths(w) == [])
        filtered = named_in(commands(self.workflows[name]) for name in FILTERED)
        missing = [f for f in unrun(self.files, always, set(self.retired))
                   if not (f.endswith(".cjs") and not unrun([f], filtered, ()))]
        self.assertEqual(missing, [], "\n".join(
            ["Test files that only some pull requests run. Add each to a job in"
             " .github/workflows/ci.yml:"] + missing))

    def test_a_path_filter_is_kept_only_where_it_is_declared_and_holds_what_its_suites_load(self):
        self.assertEqual({n for n, w in self.workflows.items() if pull_request_paths(w)}, set(FILTERED))
        for name, opened in FILTERED.items():
            paths = pull_request_paths(self.workflows[name])
            suites = [ROOT / t for t in named_in([commands(self.workflows[name])]) if t.endswith(".cjs")]
            self.assertTrue(suites, name)
            reached = {f.relative_to(ROOT).as_posix() for s in suites for f in loads(s, ROOT)}
            for path in sorted(reached | set(opened) | {".github/workflows/" + name}):
                with self.subTest(workflow=name, path=path):
                    self.assertTrue(any(fnmatch.fnmatchcase(path, p) for p in paths))

    def test_every_job_of_ci_is_behind_the_required_check(self):
        jobs = self.workflows["ci.yml"]["jobs"]
        self.assertEqual(set(jobs) - {"ci-required", "test-logs"}, set(jobs["ci-required"]["needs"]))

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

    def test_a_suite_run_in_parts_runs_each_of_its_cases_once(self):
        """The signed-in page's suite takes ten minutes whole, so ci.yml runs its cases in four parts."""
        suite = (ROOT / "tests/remediation/test_member_page_state_browser.cjs").read_text("utf-8")
        cases = re.findall(r"^ \['([a-z-]+)','", suite[suite.index("\ncases("):], re.M)
        parts = re.findall(r"ACS_MEMBER_CASES=([a-z,-]+) ", (WORKFLOWS / "ci.yml").read_text("utf-8"))
        self.assertGreater(len(cases), 20)
        self.assertEqual(sorted(name for part in parts for name in part.split(",")), sorted(cases))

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
