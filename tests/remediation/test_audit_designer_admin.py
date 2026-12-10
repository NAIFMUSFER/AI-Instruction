"""Audit SEC-AUTHZ-08: the designer admin routes keep a trace and slow a guesser.

_designer_guard answered 404 and logged nothing, so a run of wrong tokens and the
reads of customers' sessions (tag=designer) left no record. Every call now writes
one designer_admin_call line (route, tag, outcome, the caller's address as a keyed
hash; never the token, never the address), and an address that sent ten wrong
tokens is answered 404 for fifteen minutes without the token being compared, even
the right one. Every answer to a refused call is still a bare 404. Offline.
"""
from __future__ import annotations

import io
import json
import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import acs_agent_designer as D
import acs_rate_limit as RL
import acs_understand_api as API

TOKEN = "t" * 40
STATUS = "/admin/designer/sessions/sesn_b000000001"


class Guard(unittest.TestCase):
    def setUp(self):
        self.log = io.StringIO()
        for p in (patch.dict(os.environ, {"ACS_DESIGNER_ADMIN_TOKEN": TOKEN}),
                  patch.object(API, "_DESIGNER_FAILED", RL.MemoryBackend(max_keys=100)),
                  patch.object(API.LOG, "_stream", self.log),
                  patch.object(API, "_client_ip", lambda request: request.headers.get("x-test-ip", "10.0.0.1")),
                  patch.object(D, "status", lambda session_id, client=None, tag=D.PILOT_TAG, project_id=None:
                               {"session_id": session_id, "tag": tag})):
            p.start()
            self.addCleanup(p.stop)
        self.http = TestClient(API.app)

    def calls(self):
        return [json.loads(line) for line in self.log.getvalue().splitlines()
                if json.loads(line).get("event") == "designer_admin_call"]

    def test_a_read_of_a_customer_session_is_recorded_without_the_token(self):
        answer = self.http.get(STATUS + "?tag=designer", headers={"X-ACS-Admin-Token": TOKEN})
        self.assertEqual((answer.status_code, answer.json()["tag"]), (200, "designer"))
        (line,) = self.calls()
        self.assertEqual((line["outcome"], line["route"], line["tag"], line["level"]),
                         ("allowed", "/admin/designer/sessions/{session_id}", "designer", "info"))
        self.assertRegex(line["caller"], r"^[0-9a-f]{16}$")
        self.assertTrue(line["request_id"])
        text = self.log.getvalue()
        self.assertNotIn(TOKEN, text)
        self.assertNotIn("10.0.0.1", text)

    def test_a_wrong_token_is_a_bare_404_and_a_warning(self):
        answer = self.http.get(STATUS, headers={"X-ACS-Admin-Token": "w" * 40})
        self.assertEqual(answer.status_code, 404)
        self.assertNotIn("token", answer.text.lower())
        (line,) = self.calls()
        self.assertEqual((line["outcome"], line["level"], line["tag"]), ("refused", "warn", "designer-pilot"))
        self.assertNotIn("w" * 40, self.log.getvalue())

    def test_ten_wrong_tokens_close_the_address_for_a_while(self):
        for _ in range(API.DESIGNER_GUARD_FAILURES):
            self.assertEqual(self.http.get(STATUS, headers={"X-ACS-Admin-Token": "w" * 40}).status_code, 404)
        self.assertEqual(self.http.get(STATUS, headers={"X-ACS-Admin-Token": TOKEN}).status_code, 404,
                         "even the right token, until the window passes")
        self.assertEqual(self.calls()[-1]["outcome"], "throttled")
        other = {"X-ACS-Admin-Token": TOKEN, "x-test-ip": "10.0.0.2"}
        self.assertEqual(self.http.get(STATUS, headers=other).status_code, 200, "another address is not held")
        later = API.time.time() + API.DESIGNER_GUARD_WINDOW_S + 1
        with patch.object(API.time, "time", lambda: later):
            self.assertEqual(self.http.get(STATUS, headers={"X-ACS-Admin-Token": TOKEN}).status_code, 200)

    def test_one_call_is_one_line(self):
        for path in (STATUS, STATUS + "/files", STATUS + "/timeline"):
            self.http.get(path, headers={"X-ACS-Admin-Token": "w" * 40})
        self.assertEqual([c["route"] for c in self.calls()],
                         ["/admin/designer/sessions/{session_id}", "/admin/designer/sessions/{session_id}/files",
                          "/admin/designer/sessions/{session_id}/timeline"])

    def test_the_right_token_still_counts_nothing(self):
        for _ in range(API.DESIGNER_GUARD_FAILURES + 2):
            self.assertEqual(self.http.get(STATUS, headers={"X-ACS-Admin-Token": TOKEN}).status_code, 200)


if __name__ == "__main__":
    unittest.main(verbosity=2)
