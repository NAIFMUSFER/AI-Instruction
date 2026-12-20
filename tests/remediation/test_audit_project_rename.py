"""Audit UXAD-09: an owner renames a project through /v1/auth/projects.

The database lets an owner change the name column only (grant update (name) on
public.acs_projects, policy acs_projects_update_owner). These check what the gateway
sends and says; no network."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import acs_auth_gateway as G  # noqa: E402

UID = "11111111-1111-4111-8111-111111111111"
P = "55555555-5555-4555-8555-555555555555"


class Upstream:
    def __init__(self, patch_status=200, patched=None):
        self.calls, self.patch_status = [], patch_status
        self.patched = patched

    def __call__(self, method, path, payload=None, token=None, prefer=None):
        self.calls.append((method, path, payload, prefer))
        assert token == "session"
        if path == "/auth/v1/user":
            return 200, {"id": UID, "email": "owner@example.test"}
        if method == "PATCH" and path.startswith("/rest/v1/acs_projects?"):
            if self.patch_status >= 400:
                return self.patch_status, {"message": "permission denied for table acs_projects"}
            rows = [{"id": P, "name": payload["name"], "owner_id": UID}] if self.patched is None else self.patched
            return 200, rows
        if method == "GET" and path.startswith("/rest/v1/acs_projects?"):
            return 200, [{"id": P, "name": "فيلا العائلة", "owner_id": UID, "created_at": "2026-12-09T00:00:00Z"}]
        if method == "GET" and path.startswith("/rest/v1/acs_project_members?"):
            return 200, [{"user_id": UID, "role": "owner",
                          "project": {"id": P, "name": "فيلا العائلة", "owner_id": UID,
                                      "created_at": "2026-12-09T00:00:00Z"}}]
        raise AssertionError("unexpected call %s %s" % (method, path))


def call(upstream, body):
    with patch.object(G, "_request", side_effect=upstream):
        return G._projects("session", body)


class RenameProject(unittest.TestCase):
    def test_the_owner_renames_and_gets_the_list(self):
        up = Upstream()
        status, body = call(up, {"action": "rename", "project_id": P, "name": "  فيلا العائلة  "})
        self.assertEqual(status, 200)
        self.assertEqual([p["name"] for p in body["projects"]], ["فيلا العائلة"])
        method, path, payload, prefer = up.calls[1]
        self.assertEqual((method, payload, prefer), ("PATCH", {"name": "فيلا العائلة"}, "return=representation"))
        self.assertIn("id=eq." + P, path)
        self.assertIn("owner_id=eq." + UID, path, "only the verified owner's row")

    def test_only_the_name_is_sent(self):
        up = Upstream()
        call(up, {"action": "rename", "project_id": P, "name": "ب", "owner_id": "x", "head_revision_id": "y"})
        self.assertEqual(up.calls[1][2], {"name": "ب"})

    def test_an_empty_or_long_name_is_refused_in_arabic_before_any_write(self):
        for name in ("", "   ", "x" * 201, None, 7):
            with self.subTest(name=name):
                up = Upstream()
                status, body = call(up, {"action": "rename", "project_id": P, "name": name})
                self.assertEqual((status, body["error"]["code"]), (400, "PROJECT_NAME_REQUIRED"))
                self.assertIn("اسم", body["error"]["message"])
                self.assertFalse([c for c in up.calls if c[0] == "PATCH"])

    def test_a_bad_project_id_is_refused(self):
        with self.assertRaises(ValueError):
            call(Upstream(), {"action": "rename", "project_id": "not-a-uuid", "name": "أ"})

    def test_a_project_the_account_does_not_own_is_refused_plainly(self):
        status, body = call(Upstream(patched=[]), {"action": "rename", "project_id": P, "name": "أ"})
        self.assertEqual((status, body["error"]["code"]), (404, "PROJECT_RENAME_NOT_OWNER"))
        self.assertIn("مالكه", body["error"]["message"].replace("ُ", "").replace("َ", ""))

    def test_a_database_failure_keeps_the_name_and_says_so(self):
        status, body = call(Upstream(patch_status=500), {"action": "rename", "project_id": P, "name": "أ"})
        self.assertEqual((status, body["error"]["code"]), (503, "PROJECT_RENAME_FAILED"))
        self.assertIn("بقي الاسم كما هو", body["error"]["message"])
        self.assertNotIn("permission", str(body))
        status, body = call(Upstream(patch_status=401), {"action": "rename", "project_id": P, "name": "أ"})
        self.assertEqual((status, body["error"]["code"]), (401, "AUTH_REQUIRED"))


if __name__ == "__main__":
    unittest.main()
