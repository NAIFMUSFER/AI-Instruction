"""Audits SSC-07 and SSC-08 (re-verification 2026-12-10): what CI and the image are built from.

SSC-07: the Dockerfile took `python:3.11-slim`, a tag that moves, and ran
`chown -R acs:acs /app`, so the service could rewrite its own code. The base is
now pinned by digest, the code stays root's, and the runtime user owns only the
folder it writes to under /app (the opt-in raw dumps). The docker job of ci.yml
proves the same inside the built image, as the image's user.

SSC-08: three workflows had no `permissions` block (the token got the
repository's default), and pip-audit was installed at whatever version was
newest. Every workflow now limits its token, and pip-audit is pinned.

Offline: reads the Dockerfile and the workflow files, and imports acs_understand
for the raw-dump folder's name.
"""
from pathlib import Path
import re
import sys
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import acs_understand  # noqa: E402

DOCKERFILE = (ROOT / "Dockerfile").read_text(encoding="utf-8")
WORKFLOWS = sorted(p for p in (ROOT / ".github" / "workflows").iterdir()
                   if p.suffix in {".yml", ".yaml"})
DIGEST = re.compile(r"^FROM\s+\S+@sha256:[0-9a-f]{64}(\s+AS\s+\S+)?\s*$", re.M | re.I)


def instructions(text):
    """Dockerfile instructions with their continuation lines joined, comments dropped."""
    joined = re.sub(r"\\\n", " ", "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#")))
    return [l.strip() for l in joined.splitlines() if l.strip()]


def from_lines(text):
    return [l for l in instructions(text) if l.upper().startswith("FROM ")]


def hands_code_to_user(text):
    """True when a RUN gives the runtime user all of /app (the SSC-07 defect)."""
    return any(re.search(r"\bchown\s+(-R|--recursive)\s+\S+\s+/app/?(\s|$|&|;)", l)
               for l in instructions(text) if l.upper().startswith("RUN "))


class BaseImage(unittest.TestCase):
    def test_every_base_image_is_pinned_by_digest(self):
        froms = from_lines(DOCKERFILE)
        self.assertTrue(froms, "the Dockerfile has a FROM")
        for line in froms:
            self.assertRegex(line + "\n", DIGEST, line)

    def test_the_old_floating_tag_would_be_refused(self):
        self.assertNotRegex("FROM python:3.11-slim\n", DIGEST)
        self.assertNotRegex("FROM python:3.11-slim@sha256:abc\n", DIGEST)


class CodeOwnership(unittest.TestCase):
    def setUp(self):
        self.steps = instructions(DOCKERFILE)
        users = [i for i, l in enumerate(self.steps) if l.upper().startswith("USER ")]
        self.assertTrue(users, "the image runs as a named user")
        self.user_at = users[-1]
        self.assertEqual(self.steps[self.user_at], "USER acs")

    def test_the_runtime_user_is_not_given_the_code(self):
        self.assertFalse(hands_code_to_user(DOCKERFILE))
        self.assertTrue(hands_code_to_user("RUN useradd acs && chown -R acs:acs /app\n"),
                        "the check sees the line SSC-07 found")

    def test_the_raw_dump_folder_is_the_users_and_only_it(self):
        folder = acs_understand.RAW_DUMP_DIR_DEFAULT
        self.assertFalse(Path(folder).is_absolute(), "the service writes it under its working folder")
        self.assertIn("WORKDIR /app", self.steps)
        made = [i for i, l in enumerate(self.steps)
                if re.search(r"install -d -o acs -g acs -m 0700 /app/%s(\s|$)" % re.escape(folder), l)]
        self.assertTrue(made and made[0] < self.user_at, "created as root, owned by acs, before USER acs")
        chowns = [l for l in self.steps if re.search(r"\bchown\b", l)]
        self.assertEqual(chowns, [], "nothing else under /app changes owner")

    def test_the_bytecode_is_compiled_while_building(self):
        compiled = [i for i, l in enumerate(self.steps) if "python -m compileall" in l and "/app" in l]
        self.assertTrue(compiled and compiled[0] < self.user_at)

    def test_the_built_image_is_checked_as_its_user(self):
        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        for name in ("the runtime user cannot change the code", "the runtime user writes temporary files",
                     "the opt-in raw dump is still written under /app", "the runtime user is not root"):
            self.assertIn(name, ci)


class WorkflowTokens(unittest.TestCase):
    def test_external_github_actions_and_reusable_workflows_use_full_commits(self):
        seen = 0
        for path in WORKFLOWS:
            jobs = yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"]
            for job_id, job in jobs.items():
                for item in (job, *job.get("steps", [])):
                    ref = item.get("uses")
                    if not ref or ref.startswith(("./", "docker://")):
                        continue
                    with self.subTest(workflow=path.name, job=job_id, ref=ref):
                        self.assertRegex(ref, r"^[^@\s]+@[0-9a-f]{40}\Z")
                    seen += 1
        self.assertGreater(seen, 0)

    def test_every_workflow_limits_its_token(self):
        for path in WORKFLOWS:
            with self.subTest(workflow=path.name):
                flow = yaml.safe_load(path.read_text(encoding="utf-8"))
                jobs = flow.get("jobs") or {}
                self.assertTrue("permissions" in flow or all("permissions" in j for j in jobs.values()),
                                path.name + " has no permissions block")

    def test_pip_audit_is_installed_at_an_exact_version(self):
        seen = 0
        for path in WORKFLOWS:
            for line in path.read_text(encoding="utf-8").splitlines():
                if re.search(r"pip install\b", line) and "pip-audit" in line:
                    seen += 1
                    with self.subTest(workflow=path.name, line=line.strip()):
                        self.assertRegex(line, r"pip-audit==\d+\.\d+\.\d+(\s|$)")
        self.assertGreaterEqual(seen, 2, "ci.yml and the weekly audit install it")


if __name__ == "__main__":
    unittest.main(verbosity=2)
