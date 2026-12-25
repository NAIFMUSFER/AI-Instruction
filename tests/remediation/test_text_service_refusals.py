"""A text service that refuses our key, our credit or our rate is seen by the owner.

The design, the reading or the written edit then goes to the other service, so no
customer sees a fault, and the owner's own page said «ok» while every villa went by the
slower and dearer way (checked 25 Dec 2026). Which refusal raises which alert is in
test_openai_design.py; here is where the owner meets it. Offline: the real transport over
a fake connection, the real /admin/health, and a real worker process.
"""
import functools
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import httpx

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(HERE)]
import acs_anthropic_text as AT
import acs_logging as LOGGING
import acs_openai as OA
import acs_openai_design as OD

QUOTA = {"error": {"type": "insufficient_quota", "code": "credit_balance_exhausted", "message": "private words"}}


def answering(status, body=None):
    """httpx.Client whose every request is refused with ``status``; no network."""
    wire = httpx.MockTransport(lambda request: httpx.Response(status, json=body or {}))
    return patch.object(httpx, "Client", functools.partial(httpx.Client, transport=wire))


def read_in_a_worker():
    """What a reading, a quick generation or a written edit does in its own process."""
    import types
    sys.modules["anthropic"] = types.ModuleType("anthropic")     # the other service's library, able to do nothing
    import acs_understand as U
    with answering(429, QUOTA), patch.object(OA, "key", return_value="fake"), \
            patch.object(OA, "enabled", return_value=True):
        return U._call_llm_impl("فيلا")


class Refused(unittest.TestCase):
    def setUp(self):
        for memory in (LOGGING._ALERTS, OA._FULL):
            memory.clear()
            self.addCleanup(memory.clear)

    def told(self):
        return [a["code"] for a in LOGGING.recent_alerts()]

    def ask(self, service, status, body=None, times=1):
        with answering(status, body), patch.object(service, "key", return_value="fake"):
            for _ in range(times):
                with self.assertRaises(OA.Unavailable):
                    service.respond({}, 5)

    def status(self):
        with patch.dict(os.environ, {"ACS_ENV": "production", "OPENAI_API_KEY": "fake", "ACS_TEXT_PROVIDER": ""}), \
                patch.object(AT, "key", return_value="fake"):
            return OD.services_status()

    def test_the_owners_status_says_which_service_refused_and_why(self):
        self.assertEqual(self.status(), {"ok": True, "openai": {"key": True, "in_use": True, "refused": None},
                                         "anthropic": {"key": True, "in_use": True, "refused": None}})
        for status, body, times, code in ((401, None, 1, "TEXT_SERVICE_REFUSED"), (402, None, 1, "TEXT_SERVICE_REFUSED"),
                                          (429, QUOTA, 1, "TEXT_SERVICE_REFUSED"),
                                          (429, None, OA.FULL_TIMES, "TEXT_SERVICE_FULL")):
            with self.subTest(status=status, code=code):
                LOGGING._ALERTS.clear()
                self.ask(OA, status, body, times)
                now = self.status()
                self.assertEqual((now["ok"], now["openai"]["refused"], now["anthropic"]["refused"]),
                                 (False, {"code": code, "minutes_ago": 0}, None))
        LOGGING._ALERTS.clear()
        self.ask(AT, 402)
        now = self.status()
        self.assertEqual((now["ok"], now["openai"]["refused"], now["anthropic"]["refused"]["code"]),
                         (False, None, "DESIGNER_PROVIDER_CREDIT"))

    def test_the_latest_refusal_is_the_one_shown(self):
        LOGGING.alert("DESIGNER_PROVIDER_CREDIT", now=LOGGING.time.time() - 3600)
        LOGGING.alert("ACS_UPSTREAM_AUTH")
        self.assertEqual(self.status()["anthropic"]["refused"], {"code": "ACS_UPSTREAM_AUTH", "minutes_ago": 0})

    def test_a_refusal_in_a_worker_nobody_listens_to_still_reaches_the_server(self):
        """The API's direct routes (/v1/understand) run a worker without reading its progress."""
        import acs_generation_job as JOBS
        with patch.dict(os.environ, {"ACS_ENV": "test", "ANTHROPIC_API_KEY": ""}):
            for listener in (None, lambda event: heard.append(event)):
                heard = []
                LOGGING._ALERTS.clear()
                with self.subTest(listener=bool(listener)), self.assertRaises(Exception):   # the other has no key here
                    JOBS.JobRunner(capacity=1, executor="process").run(
                        "test_text_service_refusals:read_in_a_worker", {}, timeout_s=60, on_progress=listener)
                if listener:
                    self.assertIn({"refused": {"provider": "openai", "status": 429, "kind": "insufficient_quota"}}, heard)
                    self.assertNotIn("TEXT_SERVICE_REFUSED", self.told(), "told once, by the one who listens")
                else:
                    self.assertIn("TEXT_SERVICE_REFUSED", self.told())

    def test_the_issue_and_the_runbook_say_what_each_alert_means(self):
        for name in (".github/workflows/uptime-alert.yml", "docs/RUNBOOK.md"):
            text = (ROOT / name).read_text(encoding="utf-8")
            for code in OA.ALERTS[OA.PROVIDER]:
                self.assertIn(code, text, name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
