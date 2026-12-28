"""Small offline regressions for the published-revision wait; no network."""
import importlib.util
import contextlib
import io
import json
import re
import os
import shutil
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("published", ROOT / "tests/deploy/wait_published_revision.py")
published = importlib.util.module_from_spec(spec)
spec.loader.exec_module(published)
spec = importlib.util.spec_from_file_location("walkthrough", ROOT / "tests/deploy/walkthrough_paths.py")
walkthrough = importlib.util.module_from_spec(spec)
spec.loader.exec_module(walkthrough)
EXPECTED = "a" * 40
spec = importlib.util.spec_from_file_location("live", ROOT / "tests/production/verify_live.py")
live = importlib.util.module_from_spec(spec)
spec.loader.exec_module(live)


class ServedModuleImportTests(unittest.TestCase):
    def test_asset_contract_reads_target_deployment_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            deployed = Path(directory)
            (deployed / 'public/app').mkdir(parents=True)
            (deployed / 'tools').mkdir()
            shutil.copy(ROOT / 'tools/app_source.py', deployed / 'tools/app_source.py')
            (deployed / 'public/index.html').write_text('<html></html>')
            (deployed / 'public/app/main.js').write_text("import './deployed-only.mjs';")
            (deployed / 'public/app/deployed-only.mjs').write_text('export const active = true;')
            result = subprocess.run([sys.executable, '-c',
                "import json, runpy; print(json.dumps(runpy.run_path('tests/production/verify_live.py')['critical_assets']()[3]))"],
                cwd=ROOT, env={**os.environ, 'ACS_PUBLISHED_SOURCE_ROOT': directory},
                check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(result.stdout), ['/app/main.js', '/app/deployed-only.mjs'])

    def verdict(self, missing_prefix=False, missing_vendor=False):
        shell = (ROOT / 'public/index.html').read_text()
        if missing_prefix:
            shell = shell.replace('"three/addons/":', '"wrong/addons/":')
        def http(url, **kwargs):
            asset = url.removeprefix('https://frontend.invalid')
            if missing_vendor and asset.endswith('/loaders/GLTFLoader.js'):
                return live.Resp(404, text='missing', raw=b'missing')
            source = ROOT / 'public' / asset.lstrip('/')
            text = source.read_text() if source.is_file() else "const REVISION = '160';\n" + ' ' * 100
            return live.Resp(200, text=text, raw=text.encode())
        state = {'frontend_root': live.Resp(200, text=shell, raw=shell.encode())}
        result = live.Results()
        with mock.patch.object(live, 'http', side_effect=http), contextlib.redirect_stdout(io.StringIO()):
            live.group_b(result, 'https://frontend.invalid', 'https://backend.invalid', 1, state)
        return next(row['status'] for row in result.rows if row['id'] == 'B6')

    def test_served_module_imports_work_with_shell_only_import_map(self):
        self.assertEqual(self.verdict(), 'PASS')

    def test_missing_served_prefix_fails_even_when_repository_map_is_valid(self):
        self.assertEqual(self.verdict(missing_prefix=True), 'FAIL')

    def test_missing_imported_vendor_file_fails(self):
        self.assertEqual(self.verdict(missing_vendor=True), 'FAIL')



class PublishedWorkflowTests(unittest.TestCase):
    workflow = (ROOT / ".github/workflows/delivery-published.yml").read_text()

    def test_monitor_changes_prove_the_base_and_wait_for_ci_on_main(self):
        triggers = self.workflow.split("permissions:", 1)[0]
        match = re.search(r"^  pull_request:\n((?:    .*\n)+)", triggers, re.MULTILINE)
        self.assertIsNotNone(match)
        self.assertIn("branches: [main]", match[1])
        self.assertIn("tests/deploy/verify_public_guest.js", match[1])
        self.assertIn("tests/remediation/test_public_guest_monitor.cjs", match[1])
        self.assertIn("tests/production/**", match[1])
        self.assertNotIn("\n  push:", triggers)
        self.assertIn("workflows: [CI]", triggers)
        self.assertIn("github.event.workflow_run.event == 'push'", self.workflow)
        self.assertIn("github.event.workflow_run.head_sha == github.sha", self.workflow)
        self.assertNotIn("pull_request_target", self.workflow)
        self.assertIn("node tests/remediation/test_public_guest_monitor.cjs", self.workflow)

    def test_base_and_candidate_identity_are_separate(self):
        self.assertIn("ACS_VERIFY_EXPECT_SHA: ${{ github.event.pull_request.base.sha || github.event.workflow_run.head_sha || github.sha }}", self.workflow)
        self.assertIn("ACS_VERIFIER_SHA: ${{ github.event.pull_request.head.sha || github.event.workflow_run.head_sha || github.sha }}", self.workflow)
        self.assertIn("ref: ${{ env.ACS_VERIFIER_SHA }}", self.workflow)
        self.assertIn('test "$(git rev-parse HEAD)" = "$ACS_VERIFIER_SHA"', self.workflow)
        self.assertIn("github.event.pull_request.head.repo.full_name == github.repository", self.workflow)
        self.assertIn("github.event.workflow_run.head_repository.full_name == github.repository", self.workflow)
        self.assertIn("github.event.workflow_run.conclusion == 'success'", self.workflow)
        self.assertIn("contents: read", self.workflow)
        self.assertIn("persist-credentials: false", self.workflow)

    def test_receipts_have_distinct_labels_and_fixed_destinations(self):
        self.assertNotIn("early-production", self.workflow)
        for label in ("monitor-on-base", "post-ci-production"):
            self.assertIn(label, self.workflow)
        self.assertIn("name: ${{ env.ACS_RELEASE_SCOPE }}-${{ env.ACS_VERIFY_EXPECT_SHA }}-${{ github.run_id }}", self.workflow)
        self.assertIn("ACS_VERIFY_FRONTEND: https://acscube.com", self.workflow)
        self.assertIn("ACS_VERIFY_BACKEND: https://acs-engine.onrender.com", self.workflow)
        self.assertIn("public-journey-scope.json", self.workflow)
        self.assertNotIn("workflow_dispatch", self.workflow)
        self.assertNotIn("continue-on-error", self.workflow)

    def test_live_checks_visit_the_sites_primary_address(self):
        # The owner's domain is the address people use; the Netlify address serves
        # the same deploy. Every probe of the live site, and every script default,
        # names the primary address.
        primary = "https://acscube.com"
        workflows = ROOT / ".github/workflows"
        self.assertIn("      SITE: " + primary + "\n", (workflows / "uptime-alert.yml").read_text())
        self.assertIn("      ACS_FRONTEND_URL: " + primary + "/\n", (workflows / "production-verify.yml").read_text())
        self.assertEqual(live.DEFAULT_FRONTEND, primary)
        with mock.patch.dict(os.environ), mock.patch.object(published, "wait", return_value=0) as wait, \
                mock.patch.object(sys, "argv", ["wait_published_revision.py"]):
            os.environ.pop("ACS_VERIFY_FRONTEND", None)   # the workflow sets it for its own steps
            self.assertEqual(published.main(), 0)
        self.assertEqual(wait.call_args.args[0], primary)
        self.assertIn("const DEFAULT_FRONTEND = '" + primary + "';",
                      (ROOT / "tests/production/verify_live_browser.js").read_text())
        self.assertIn('os.environ.get("ACS_FRONTEND_ORIGIN", "' + primary + '")',
                      (ROOT / "tests/deploy/verify_backend_live.py").read_text())

    def test_a_failed_check_after_ci_on_main_reaches_the_owner(self):
        """Audit TC-02: the post-merge check failed silently. Its failure opens one
        acs-deploy-check issue (or comments on the open one); a later pass closes it.
        Read as text: the published lane's Python has no YAML package."""
        jobs = self.workflow[self.workflow.index("\njobs:\n"):]
        start = jobs.index("\n  report-published-check:\n")
        check, report = jobs[:start], jobs[start:]
        self.assertNotRegex(report[1:], r"\n  [a-z][a-z-]*:\n", "the reporting job is the last one")
        self.assertIn("\n    needs: [published-public-journey, published-walkthrough]\n", report)
        condition = report.split("\n    if: >-\n", 1)[1].split("\n    runs-on:", 1)[0]
        for needle in ("always()", "github.event_name == 'workflow_run'",
                       "needs.published-public-journey.result == 'failure'",
                       "needs.published-public-journey.result == 'success'"):
            self.assertIn(needle, condition)
        self.assertIn("!cancelled()", condition, "a cancelled run alerts nobody")
        self.assertIn("needs.published-walkthrough.result == 'failure'", report)
        self.assertIn("\n    permissions:\n      contents: read\n      issues: write\n    env:", report)
        self.assertRegex(self.workflow, r"\npermissions:\n  contents: read\n  actions: read\n\n",
                         "only the reporting job may write issues")
        self.assertNotIn("issues: write", self.workflow.replace(report, ""))
        self.assertNotIn("\n    permissions:", check)
        self.assertNotIn("uses:", report, "no third-party action holds the token")
        for needle in ("--label acs-deploy-check", 'gh issue comment "$open"', 'gh issue close "$open"',
                       'if [ "$RESULT" = "failure" ]'):
            self.assertIn(needle, report)
        self.assertNotIn("acs-alert", report, "the uptime check closes acs-alert issues on its own")

    def test_superseded_release_cannot_write_an_issue(self):
        script = self.workflow.split("name: Open, update or close", 1)[1].split("run: |", 1)[1]
        stub = 'gh() { if [[ "$1" == api ]]; then echo "$HEAD"; else echo wrote; fi; }\n'
        for current, code in ((EXPECTED, 0), ("invalid", 1)):
            result = subprocess.run(["bash", "-ec", stub + script], capture_output=True, text=True,
                                    env=dict(GH_REPO="o/r", HEAD=current, CHECKED_SHA="b" * 40))
            self.assertEqual(result.returncode, code)
            self.assertNotIn("wrote", result.stdout)

    def test_walkthrough_is_on_candidate_assets_for_pr_and_verified_assets_after_ci(self):
        text = walkthrough.WORKFLOW.read_text()
        self.assertNotIn("\n  push:", text)
        self.assertIn("\n  workflow_call:", text)
        self.assertIn("github.event.workflow_run.head_sha == github.sha", text)
        self.assertIn("ACS_APARTMENT_LIVE: ${{ github.event_name == 'workflow_run' && '1' || '0' }}", text)
        self.assertIn("steps.published.outcome == 'success'", text)
        self.assertIn("uses: ./.github/workflows/public-apartment-journey.yml", self.workflow)
        self.assertIn("needs.published-public-journey.outputs.walkthrough != 'false'", self.workflow)

    def test_unchanged_assets_only_skip_on_complete_comparison(self):
        base = "b" * 40
        history = {"workflow_runs": [{"id": 4, "head_sha": "c" * 40}, {"id": 2, "head_sha": base}]}
        def check(files, status="ahead"):
            query = mock.Mock(side_effect=[history, {"files": files, "status": status}])
            result = walkthrough.needed(EXPECTED, 3, query)
            self.assertIn(f"compare/{base}...{EXPECTED}", query.call_args.args[0])
            return result
        docs = [{"filename": "docs/RUNBOOK.md", "status": "modified"}]
        self.assertFalse(check(docs))
        self.assertTrue(check(docs * 300))
        self.assertTrue(check([]))
        self.assertTrue(check(docs, "diverged"))
        self.assertTrue(check([{"filename": "docs/page", "status": "renamed",
                                "previous_filename": "public/app/main.js"}]))
        for path in ("public/app/main.js", "tools/netlify-build.sh", "requirements.lock"):
            self.assertTrue(check([{"filename": path, "status": "modified"}]))
        self.assertTrue(walkthrough.needed(EXPECTED, 1, lambda _: history))

class PublishedRevisionTests(unittest.TestCase):
    def test_stamped_identity_and_verified_backend_required(self):
        source = (ROOT / "public/app/boot/build-info.js").read_text()
        with self.assertRaises(ValueError):
            published.revision("frontend", source)
        self.assertEqual(published.revision("frontend", source.replace("__ACS_GIT_SHA__", EXPECTED)), EXPECTED)
        for data in ({}, {"git_sha": EXPECTED}, {"git_sha": "short", "provenance_verified": True}):
            with self.assertRaises(ValueError):
                published.revision("backend", json.dumps(data))
        self.assertEqual(published.revision("backend", json.dumps({"git_sha": EXPECTED, "provenance_verified": True})), EXPECTED)

    def run_wait(self, probe, expected=EXPECTED):
        now = [0]
        def pause(seconds):
            now[0] += seconds
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp, "evidence.json")
            code = published.wait("https://frontend.invalid", "https://backend.invalid", expected, 30, output,
                                  probe=probe, clock=lambda: now[0], pause=pause)
            return code, json.loads(output.read_text())

    def test_stale_deployment_can_recover_only_when_both_identities_match(self):
        calls = []
        def probe(kind, url, expected, timeout):
            calls.append((kind, url, timeout))
            return {"status": "MATCH" if kind == "frontend" or len(calls) > 2 else "MISMATCH", "git_sha": expected}
        code, result = self.run_wait(probe)
        self.assertEqual(code, 0)
        self.assertEqual(result["verdict"], "PASS")
        self.assertEqual(len(result["attempts"]), 2)
        self.assertTrue(all(timeout <= 15 for _, _, timeout in calls))
        self.assertTrue(all(url.endswith(("build-info.js", "/version")) for _, url, _ in calls))

    def test_missing_malformed_and_mismatched_deployments_fail_with_evidence(self):
        for status in ("UNAVAILABLE", "INVALID", "MISMATCH"):
            with self.subTest(status=status):
                code, result = self.run_wait(lambda *args: {"status": status})
                self.assertEqual(code, 1)
                self.assertEqual(result["verdict"], "FAIL")
                self.assertEqual(len(result["attempts"]), 2)
                self.assertIn("WITHIN_BOUND", result["reason"])

    def test_unknown_expected_identity_fails_before_any_network_work(self):
        def forbidden(*args):
            self.fail("invalid expected SHA must not probe")
        code, result = self.run_wait(forbidden, "unknown")
        self.assertEqual(code, 1)
        self.assertEqual(result["attempts"], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
