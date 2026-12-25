"""Regression checks for the F-53 CI integration and measurement failures."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    'doc_claims', ROOT / 'tools/check_doc_claims.py')
claims = importlib.util.module_from_spec(spec)
spec.loader.exec_module(claims)


class Measurements(unittest.TestCase):
    def measure_script(self, source):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, 'suite.py').write_text(source)
            with mock.patch.object(claims, 'ROOT', tmp):
                return claims.measure('suite.py')

    def test_script_summary_is_measured(self):
        self.assertEqual(self.measure_script("print('3 passed, 0 failed')\n"),
                         (3, None))

    def test_unittest_runs_without_pytest(self):
        source = ('import unittest\n'
                  'class T(unittest.TestCase):\n'
                  '    def test_one(self): self.assertEqual(1 + 1, 2)\n'
                  'unittest.main()\n')
        self.assertEqual(self.measure_script(source), (1, None))

    def test_failed_suite_cannot_supply_a_passing_count(self):
        count, error = self.measure_script(
            "print('3 passed, 1 failed')\nraise SystemExit(1)\n")
        self.assertIsNone(count)
        self.assertIn('exited 1', error)

    def test_missing_browser_cannot_be_misreported_as_count_drift(self):
        count, error = self.measure_script(
            "print('20 passed, 0 failed')\n"
            "print('NOT VERIFIED — EXTERNAL ENVIRONMENT REQUIRED')\n"
            "raise SystemExit(1)\n")
        self.assertIsNone(count)
        self.assertIn('exited 1', error)

    def test_partial_live_summary_cannot_supply_a_documented_count(self):
        count, error = self.measure_script(
            "print('PANEL ENTRY: 14 passed, 0 failed  (الطبقة الحيّة: NOT VERIFIED — EXTERNAL ENVIRONMENT REQUIRED)')\n")
        self.assertIsNone(count)
        self.assertIn('SKIP:', error)

    def test_unparseable_success_is_not_a_measurement(self):
        count, error = self.measure_script("print('started')\n")
        self.assertIsNone(count)
        self.assertIsNotNone(error)

    def test_unavailable_measurement_fails_the_gate(self):
        with mock.patch.object(claims, 'discover', return_value=[
                ('KNOWN-ISSUES.md', 'tests/suite.py', 3, (0, 1))]), \
                mock.patch.object(claims, 'check_state', return_value=(True, 'ok')), \
                mock.patch.object(claims, 'measure', return_value=(None, 'failed')), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(claims.main([]), 1)

    def test_skipped_measurement_fails_the_gate(self):
        with mock.patch.object(claims, 'discover', return_value=[
                ('KNOWN-ISSUES.md', 'tests/suite.py', 3, (0, 1))]), \
                mock.patch.object(claims, 'check_state', return_value=(True, 'ok')), \
                mock.patch.object(claims, 'measure', return_value=(None, 'SKIP: browser')), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(claims.main([]), 1)

    def test_fixing_a_valid_count_cannot_hide_an_unavailable_measurement(self):
        for unavailable in ('failed browser', 'SKIP: browser'):
            with self.subTest(unavailable=unavailable), tempfile.TemporaryDirectory() as tmp:
                doc = Path(tmp, 'KNOWN-ISSUES.md')
                doc.write_text('tests/suite.py (3 assertions)\n')
                # --fix writes the exact span discover() returned, so the
                # mocked claim carries the real offset of its number.
                at = doc.read_text().index('3 assertions')
                with mock.patch.object(claims, 'ROOT', tmp), \
                        mock.patch.object(claims, 'discover', return_value=[
                            ('KNOWN-ISSUES.md', 'tests/suite.py', 3, (at, at + 1)),
                            ('KNOWN-ISSUES.md', 'tests/browser.js', 2, (1, 2))]), \
                        mock.patch.object(claims, 'check_state', return_value=(True, 'ok')), \
                        mock.patch.object(claims, 'measure', side_effect=[
                            (4, None), (None, unavailable)]), \
                        contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(claims.main(['--fix']), 1)
                self.assertIn('(4 assertions)', doc.read_text())


class FixWritesOnlyDiscoveredSpans(unittest.TestCase):
    """Review 82: --fix rewrote every match of a suite path, including the
    historical claims discover() deliberately skips."""

    DOC = ('# Demo\n'
           'History: `tests/demo/test_x.py` had 9 assertions as of F-27.\n'
           '\n'
           'Current: `tests/demo/test_x.py` — 1 assertions.\n'
           '\n'
           'Again: `tests/demo/test_x.py` — 1 assertions, and more prose.\n')

    def run_fix(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, 'tests/demo').mkdir(parents=True)
            Path(tmp, 'tests/demo/test_x.py').write_text(
                "print('2 passed, 0 failed')\n")
            doc = Path(tmp, 'DOC.md')
            doc.write_text(text, encoding='utf-8')
            real_discover = claims.discover
            found = real_discover(tmp)
            out = io.StringIO()
            with mock.patch.object(claims, 'ROOT', tmp), \
                    mock.patch.object(claims, 'discover',
                                      lambda: real_discover(tmp)), \
                    mock.patch.object(claims, 'check_state',
                                      return_value=(True, 'ok')), \
                    contextlib.redirect_stdout(out):
                code = claims.main(['--fix'])
            return code, found, doc.read_text(encoding='utf-8'), out.getvalue()

    def test_historical_claim_is_skipped_by_discover(self):
        _code, found, _after, _out = self.run_fix(self.DOC)
        self.assertEqual([(s, n) for _d, s, n, _sp in found],
                         [('tests/demo/test_x.py', 1),
                          ('tests/demo/test_x.py', 1)])

    def test_fix_updates_current_claims_and_keeps_the_historical_one(self):
        code, _found, after, out = self.run_fix(self.DOC)
        self.assertEqual(code, 0, out)
        self.assertIn('had 9 assertions as of F-27', after)
        self.assertIn('Current: `tests/demo/test_x.py` — 2 assertions.', after)
        self.assertIn('Again: `tests/demo/test_x.py` — 2 assertions, and more',
                      after)
        self.assertEqual(after.replace('— 2 assertions', '— 1 assertions'),
                         self.DOC)

    def test_fix_refuses_a_span_that_no_longer_holds_the_claimed_number(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = Path(tmp, 'KNOWN-ISSUES.md')
            doc.write_text('tests/suite.py (3 assertions)\n')
            with mock.patch.object(claims, 'ROOT', tmp), \
                    mock.patch.object(claims, 'discover', return_value=[
                        ('KNOWN-ISSUES.md', 'tests/suite.py', 3, (0, 1))]), \
                    mock.patch.object(claims, 'check_state',
                                      return_value=(True, 'ok')), \
                    mock.patch.object(claims, 'measure', return_value=(4, None)), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(claims.main(['--fix']), 1)
            self.assertEqual(doc.read_text(), 'tests/suite.py (3 assertions)\n')


class RepairDocs(unittest.TestCase):
    """README, CLAUDE.md, the runbook and the status page name files a repairer opens."""

    def test_every_file_they_name_exists(self):
        self.assertEqual(claims.missing_files(), [])

    def test_a_name_that_is_gone_is_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'tools').mkdir()
            Path(tmp, 'acs_here.py').write_text('')
            Path(tmp, 'README.md').write_text(
                '`acs_here.py` `acs_gone.py` `tools/gone.py` `tools/*.py` `some words/here`\n'
                '[map](docs/gone.md) [site](https://example.com/x)\n')
            self.assertEqual(claims.missing_files(tmp),
                             [('README.md', name) for name in
                              ('acs_gone.py', 'tools/gone.py', 'tools/*.py', 'docs/gone.md')])

    def test_the_versions_and_crawler_rules_they_quote_are_the_ones_in_use(self):
        self.assertEqual(claims.stale_quotes(), [])

    def test_a_quote_that_is_no_longer_true_is_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'public').mkdir()
            Path(tmp, 'public/robots.txt').write_text('# was: Disallow: /\nUser-agent: *\nAllow: /\n')
            Path(tmp, 'package-lock.json').write_text(json.dumps({'packages': {
                '': {'name': 'x'}, 'node_modules/three': {'version': '0.160.0'},
                'node_modules/pdfjs-dist': {'version': '4.10.38'}}}))
            Path(tmp, 'README.md').write_text(
                '`three@0.160.0` `pdfjs-dist@4.0.379` `es-module-shims@1.8.2` `a@example.com`\n'
                '`robots.txt` says `Disallow: /`, then `Allow: /`.\n')
            self.assertEqual(claims.stale_quotes(tmp),
                             [('README.md', 'pdfjs-dist@4.0.379', '4.10.38'),
                              ('README.md', 'es-module-shims@1.8.2', None),
                              ('README.md', 'Disallow: /', None)])
        with mock.patch.object(claims, 'stale_quotes', return_value=[('README.md', 'gone@1.0.0', None)]), \
                mock.patch.object(claims, 'missing_files', return_value=[]), \
                contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(claims.main([]), 1)
        self.assertIn('gone@1.0.0', said.getvalue())

    def test_the_module_readme_leaves_to_the_browser_is_not_in_the_server_image(self):
        self.assertNotIn('acs_authoring.py', (ROOT / 'Dockerfile').read_text(encoding='utf-8'))

    def test_the_state_block_is_checked_when_no_count_is_written_anywhere(self):
        with mock.patch.object(claims, 'discover', return_value=[]), \
                mock.patch.object(claims, 'missing_files', return_value=[]), \
                mock.patch.object(claims, 'stale_quotes', return_value=[]), \
                mock.patch.object(claims, 'check_state', return_value=(False, 'stale')), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(claims.main([]), 1)


class RunnerIntegration(unittest.TestCase):
    def invoke(self, check, target_exit=0, guard_exit=0):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'tools').mkdir()
            (root / 'tools/check_doc_claims.py').write_text(
                "print('DOCUMENTATION_GUARD_RAN')\nraise SystemExit(%d)\n" % guard_exit)
            target = root / 'target.py'
            target.write_text('raise SystemExit(%d)\n' % target_exit)
            cmd = ['bash', str(ROOT / 'tools/ci_run.sh'), '--runner', sys.executable]
            if check:
                cmd.append('--check-doc-claims')
            cmd.append(str(target))
            return subprocess.run(cmd, cwd=tmp, capture_output=True, text=True,
                                  timeout=10)

    def test_plain_runner_preserves_target_only_success(self):
        result = self.invoke(False, guard_exit=1)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn('DOCUMENTATION_GUARD_RAN', result.stdout)

    def test_explicit_guard_runs_once_after_successful_targets(self):
        result = self.invoke(True)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(result.stdout.count('DOCUMENTATION_GUARD_RAN'), 1)

    def test_explicit_guard_failure_blocks_success(self):
        result = self.invoke(True, guard_exit=1)
        self.assertEqual(result.returncode, 1, result.stdout)

    def test_target_failure_is_preserved_before_guard(self):
        result = self.invoke(True, target_exit=3)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertNotIn('DOCUMENTATION_GUARD_RAN', result.stdout)


if __name__ == '__main__':
    unittest.main(verbosity=2)
