"""Audit TC-05: every DESIGNER_* code the backend raises has its Arabic words.

The journey test checks four refusals; nothing listed the rest. This test reads
every DESIGNER_* string in the backend modules and requires each one to be:
  - a member's refusal with an Arabic sentence (acs_designer_workspace.message,
    or the re-import refusals), or
  - an operator's code with Arabic words on the owner's admin page, or
  - a code that never reaches a member as its own words, named below with the
    path that turns it into one of the above.
A new code fails here until it is given its words or its path.

    ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_audit_designer_codes_arabic.py
"""
from __future__ import annotations

import ast
import re
import unittest
from pathlib import Path
from unittest.mock import patch

import acs_admin as ADMIN
import acs_agent_designer as D
import acs_designer_workspace as DW
from acs_plan_review import PlanError

ROOT = Path(__file__).resolve().parents[2]
CODE = re.compile(r"^DESIGNER_[A-Z][A-Z0-9_]*$")
ARABIC = re.compile(r"[؀-ۿ]")

# Codes a member never sees as their own words, and the path that words them.
ROUTED = {
    "DESIGNER_BUDGET_INVALID": "the session budget is the server's own, clamped (session_budget_cents)",
    "DESIGNER_PILOT_CAP_REACHED": "the owner's pilot routes only (tag designer-pilot, token-guarded)",
    "DESIGNER_SESSION_BUSY": "resume() of a pilot session, owner's routes only",
    "DESIGNER_SESSION_BUDGET_SPENT": "resume() of a pilot session, owner's routes only",
    "DESIGNER_SESSION_INVALID": "a session id read from our own job row; a poll keeps the job until it is stale",
    "DESIGNER_NOT_FOUND": "a 404 the workspace words as REVISION_NOT_FOUND «لا توجد ملفات تصميم لهذه المهمة»",
    "DESIGNER_UPSTREAM_UNREACHABLE": "at start: DESIGNER_START_FAILED; while polling: the job is read again",
    "DESIGNER_FILE_INVALID": "a file entry the copy skips (_Incomplete); the design's own files are listed",
    "DESIGNER_LIST_FAILED": "the admin page's own error, worded by acs_admin.DESIGNER_MESSAGES",
    "DESIGNER_LIST_INCOMPLETE": "at start: DESIGNER_DAILY_CAP_REACHED; on the admin page: its own words",
    "DESIGNER_UPSTREAM_400": "a session cap the provider refused as not above the spend (raise_paused): set "
                             "again from the spend read afresh; the member sees the design running or waiting",
}


def backend_codes():
    """Every DESIGNER_* string constant in the backend modules, by file."""
    found = {}
    for path in sorted(ROOT.glob("acs_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        # A prefix tested with .startswith() is not a code («DESIGNER_UPSTREAM_4»).
        prefixes = {id(arg) for node in ast.walk(tree)
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "startswith" for arg in node.args}
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and CODE.match(node.value) \
                    and id(node) not in prefixes:
                found.setdefault(node.value, set()).add(path.name)
    return found


def admin_words(code):
    for table in (getattr(ADMIN, name) for name in dir(ADMIN) if name.isupper()):
        if isinstance(table, dict) and isinstance(table.get(code), str):
            return table[code]
    return None


class EveryDesignerCodeHasWords(unittest.TestCase):
    def test_the_backend_raises_designer_codes(self):
        codes = backend_codes()
        self.assertGreaterEqual(len(codes), 25, sorted(codes))   # the scan reads the modules

    def test_every_code_has_arabic_words_or_a_named_path(self):
        missing = []
        for code, files in sorted(backend_codes().items()):
            words = DW.message(code) if code != "DESIGNER_ACCOUNT_DAILY_LIMIT" else DW.account_limit_message()
            words = words or DW.REIMPORT_ERRORS.get(code) or admin_words(code)
            if words is None and code in ROUTED:
                continue
            if not isinstance(words, str) or not ARABIC.search(words):
                missing.append((code, sorted(files)))
        self.assertEqual(missing, [], "give each code an Arabic sentence, or name its path in ROUTED")

    def test_routed_codes_still_exist(self):
        stale = sorted(set(ROUTED) - set(backend_codes()))
        self.assertEqual(stale, [], "a code no longer raised: remove it from ROUTED")

    def test_member_sentences_carry_no_english(self):
        for code, words in DW._ERRORS.items():
            if words is None:
                continue
            self.assertRegex(words, ARABIC, code)
            self.assertNotRegex(words, r"\b[A-Z]{3,}_[A-Z_]+\b", code + ": a code shown to the member")


class StartRefusalsSayWhatHappened(unittest.TestCase):
    """The designer's own checks at start reach the member in their own words."""

    def start_with(self, code):
        with patch.object(D, "start", side_effect=D.DesignerError(code)):
            with self.assertRaises(PlanError) as caught:
                DW.begin("11111111-1111-4111-8111-111111111111", "33333333-3333-4333-8333-333333333333",
                         "فيلا دورين", client=object())
        return caught.exception

    def test_an_empty_description_asks_for_one(self):
        refused = self.start_with("DESIGNER_BRIEF_REQUIRED")
        self.assertEqual(refused.code, "DESIGNER_BRIEF_REQUIRED")
        self.assertIn("اكتب وصف المشروع", str(refused))
        self.assertNotIn("من جهتنا", str(refused))

    def test_a_description_over_the_limit_names_the_limit(self):
        refused = self.start_with("DESIGNER_BRIEF_TOO_LONG")
        self.assertEqual(refused.code, "DESIGNER_BRIEF_TOO_LONG")
        self.assertIn(str(D.BRIEF_MAX_CHARS), str(refused))
        self.assertIn("اختصره", str(refused))

    def test_a_provider_status_code_is_ours_to_retry(self):
        # DESIGNER_UPSTREAM_<status> is built from the provider's HTTP status
        # (acs_agent_designer: "DESIGNER_UPSTREAM_%d"), so the scan cannot list it.
        for status in (400, 404, 500, 529):
            refused = self.start_with("DESIGNER_UPSTREAM_%d" % status)
            self.assertEqual(refused.code, "DESIGNER_START_FAILED")
            self.assertRegex(str(refused), ARABIC)

    def test_an_unreachable_provider_is_ours_to_retry(self):
        refused = self.start_with("DESIGNER_UPSTREAM_UNREACHABLE")
        self.assertEqual(refused.code, "DESIGNER_START_FAILED")
        self.assertIn("من جهتنا", str(refused))


if __name__ == "__main__":
    unittest.main()
