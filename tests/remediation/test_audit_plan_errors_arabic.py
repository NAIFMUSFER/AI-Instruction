"""Audit P2d (BE-07): every refused plan command reaches a person in plain Arabic.

About 70 PlanError codes carried English-only messages written for engineers (for
example HISTORY_LIMIT, «Archive this workspace before adding revisions»). The plan
and workspace routes sent str(exc) as it was, so the page fell back to «تعذّر إكمال
العملية» with no reason, or showed English.

acs_plan_http.plan_error_message now keeps a message that is already Arabic, and
replaces an English one with its code's sentence (PLAN_ERROR_ARABIC) or a plain
fallback. The English detail goes to the server log with the code, never to the
page. This suite reads every PlanError raised with a literal English message in
the backend, so a new English code fails here until it has its sentence.
"""
import asyncio
import io
import json
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import acs_logging as LOGGING  # noqa: E402
import acs_plan_http as PLAN_HTTP  # noqa: E402
import acs_plan_review as REVIEW  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402

ARABIC = re.compile(r"[؀-ۿ]")
LATIN_WORD = re.compile(r"\b[A-Za-z]{4,}\b")


def english_codes():
    """Each code raised somewhere with a literal message that has no Arabic."""
    found = {}
    for path in sorted(ROOT.glob("acs_*.py")):
        text = path.read_text(encoding="utf-8")
        for m in re.finditer(r'PlanError\(\s*["\']([A-Z0-9_]+)["\']\s*,\s*(f?["\'])(.*?)\2', text, re.S):
            if not ARABIC.search(m.group(3)):
                found.setdefault(m.group(1), path.name)
    return found


def reply(exc, method="POST"):
    """The body _send_plan_error writes for exc, through the real ASGI send."""
    sent = []

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "method": method, "headers": [(b"x-request-id", b"req-be07")]}
    asyncio.run(PLAN_HTTP._send_plan_error(scope, send, exc))
    start, body = sent
    return start["status"], json.loads(body["body"].decode("utf-8"))


class PlanErrorsInArabic(unittest.TestCase):
    def test_every_english_code_in_the_backend_has_its_arabic_sentence(self):
        codes = english_codes()
        self.assertGreaterEqual(len(codes), 60, "the scan still finds the English plan errors")
        missing = sorted("%s (%s)" % (code, where) for code, where in codes.items()
                         if code not in PLAN_HTTP.PLAN_ERROR_ARABIC)
        self.assertEqual(missing, [], "add these codes to acs_plan_http.PLAN_ERROR_ARABIC")

    def test_each_sentence_is_plain_arabic(self):
        for code, text in list(PLAN_HTTP.PLAN_ERROR_ARABIC.items()) + [("fallback", PLAN_HTTP.PLAN_ERROR_FALLBACK)]:
            with self.subTest(code=code):
                self.assertRegex(text, ARABIC)
                self.assertTrue(text.endswith("."), text)
                # Only the file format a person picks by name (DXF) is written in Latin letters.
                self.assertEqual([w for w in LATIN_WORD.findall(text) if w != "DXF"], [], text)

    def test_the_revision_cap_in_the_sentence_is_the_engine_cap(self):
        self.assertIn("(%d نسخة)" % REVIEW.MAX_REVISIONS, PLAN_HTTP.PLAN_ERROR_ARABIC["HISTORY_LIMIT"])

    def test_an_english_refusal_is_sent_in_arabic_and_its_detail_is_logged(self):
        stream = io.StringIO()
        with patch.object(LOGGING.LOG, "_stream", stream):
            status, body = reply(PlanError("HISTORY_LIMIT", "Archive this workspace before adding revisions"))
        self.assertFalse(body["ok"])
        self.assertEqual(body["error"]["code"], "HISTORY_LIMIT")
        self.assertEqual(body["error"]["message"], PLAN_HTTP.PLAN_ERROR_ARABIC["HISTORY_LIMIT"])
        self.assertNotIn("Archive", json.dumps(body, ensure_ascii=False))
        lines = [json.loads(line) for line in stream.getvalue().splitlines() if line.strip()]
        detail = [line for line in lines if line.get("event") == "plan_error_detail"]
        self.assertEqual(len(detail), 1, lines)
        self.assertEqual(detail[0]["code"], "HISTORY_LIMIT")
        self.assertIn("Archive this workspace", detail[0]["detail"])
        self.assertEqual(detail[0]["request_id"], body["error"]["request_id"])

    def test_a_refused_command_keeps_one_line_and_it_carries_the_detail(self):
        # Audit BE-03 wants one line per refusal under the page's reference; the
        # English detail rides on that line, never on a second one.
        import test_audit_batch1 as BATCH1
        harness = type("Harness", (), {"PROJECT": BATCH1.PlanCommandRefusalsAreLogged.PROJECT})()
        got, payload, lines = BATCH1.PlanCommandRefusalsAreLogged._run(
            harness, PlanError("STALE_REVISION", "Approval must refer to the currently reviewed revision"))
        self.assertEqual(len(lines), 1, lines)
        self.assertEqual(lines[0]["event"], "plan_command_refused")
        self.assertIn("currently reviewed revision", lines[0]["detail"])
        self.assertEqual(payload["error"]["message"], PLAN_HTTP.PLAN_ERROR_ARABIC["STALE_REVISION"])
        got, payload, lines = BATCH1.PlanCommandRefusalsAreLogged._run(
            harness, PlanError("STALE_REVISION", "افتح آخر نسخة."))
        self.assertEqual(len(lines), 1, lines)
        self.assertNotIn("detail", lines[0])

    def test_an_arabic_refusal_is_sent_as_it_is_and_nothing_extra_is_logged(self):
        said = "افتح آخر نسخة قبل التوليد."
        stream = io.StringIO()
        with patch.object(LOGGING.LOG, "_stream", stream):
            _status, body = reply(PlanError("STALE_REVISION", said))
        self.assertEqual(body["error"]["message"], said)
        self.assertNotIn("plan_error_detail", stream.getvalue())

    def test_an_unknown_english_code_gets_the_plain_fallback(self):
        with patch.object(LOGGING.LOG, "_stream", io.StringIO()):
            _status, body = reply(PlanError("SOMETHING_NEW_AND_ENGLISH", "Engine detail nobody wrote a sentence for"))
        self.assertEqual(body["error"]["code"], "SOMETHING_NEW_AND_ENGLISH")
        self.assertEqual(body["error"]["message"], PLAN_HTTP.PLAN_ERROR_FALLBACK)

    def test_the_page_and_the_server_say_the_same_sentence_for_the_codes_both_know(self):
        source = (ROOT / "public/app/ui/connected-workspace.mjs").read_text(encoding="utf-8")
        block = re.search(r"const englishServerMessages=\{(.*?)\n\};", source, re.S)
        self.assertIsNotNone(block)
        page = dict(re.findall(r"^\s*([A-Z_]+):'([^']+)'", block.group(1), re.M))
        self.assertGreaterEqual(len(page), 4)
        for code, text in page.items():
            with self.subTest(code=code):
                self.assertEqual(PLAN_HTTP.PLAN_ERROR_ARABIC.get(code), text)

    def test_the_route_answers_a_wrong_method_in_arabic(self):
        self.assertRegex(PLAN_HTTP.PLAN_ERROR_ARABIC["PLAN_COMMAND_METHOD_NOT_ALLOWED"], ARABIC)
        source = (ROOT / "acs_plan_http.py").read_text(encoding="utf-8")
        self.assertNotIn("Plan-first command route accepts POST only", source)


if __name__ == "__main__":
    unittest.main()
