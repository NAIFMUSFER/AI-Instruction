"""Deleting a project or the account through /v1/auth/projects (audit 2026-11-29,
DB-01). The database authorises (tests/remediation/test_project_delete_postgres.py);
these check the order the server keeps: free the files, delete them through
Storage, each from its own bucket (plan files, and the designer's deliverables
kept since DB-02), then delete the project, and stop at the first refusal. No
network."""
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
Q = "77777777-7777-4777-8777-777777777777"


class Upstream:
    """Answers the gateway's calls in order of meaning, and records them."""

    def __init__(self, busy=(), storage_status=200, names=None, remaining=None, design_status=200,
                 blockers=(), blockers_status=200, account_status=200):
        self.calls, self.busy, self.storage_status = [], set(busy), storage_status
        self.names, self.design_status = names, design_status
        self.blockers, self.blockers_status, self.account_status = list(blockers), blockers_status, account_status
        self.remaining = [{"id": Q, "name": "Q", "created_at": "2026-11-29T00:00:00Z"}] if remaining is None else remaining

    def __call__(self, method, path, payload=None, token=None, prefer=None):
        self.calls.append((method, path, payload))
        assert token == "session"
        if path == "/auth/v1/user":
            return 200, {"id": UID, "email": "owner@example.test"}
        if path == "/rest/v1/rpc/acs_project_delete_prepare":
            project = payload["p_project"]
            if project in self.busy:
                return 400, {"code": "P0001", "message": "ACS_PROJECT_BUSY"}
            return 200, self.names if self.names is not None else [project + "/s1/original", project + "/s1/preview"]
        if path == "/storage/v1/object/acs-plan-sources":
            return self.storage_status, [] if self.storage_status < 400 else {"error": "x"}
        if path == "/storage/v1/object/acs-design-files":
            return self.design_status, [] if self.design_status < 400 else {"error": "x"}
        if path == "/rest/v1/rpc/acs_delete_project":
            return 200, {"deleted": payload["p_project"], "revisions": 2}
        if method == "GET" and path.startswith("/rest/v1/acs_projects?select=id&owner_id=eq." + UID):
            return 200, [{"id": P}, {"id": Q}]
        if method == "GET" and path.startswith("/rest/v1/acs_project_members?"):
            return 200, [{"user_id": UID, "role": "owner", "project": {"owner_id": UID, **row}}
                         for row in self.remaining]
        if method == "GET" and path.startswith("/rest/v1/acs_projects?"):
            return 200, self.remaining
        if method == "POST" and path == "/rest/v1/acs_projects":
            return 201, [{"id": "new", "name": payload["name"], "created_at": "now"}]
        if path == "/rest/v1/rpc/acs_account_delete_blockers":
            return self.blockers_status, self.blockers if self.blockers_status < 400 else {"message": "x"}
        if path == "/rest/v1/rpc/acs_delete_my_account":
            if self.account_status >= 400:
                return self.account_status, {"code": "23503", "message": "update or delete on table \"users\" violates"}
            return 200, {"deleted": UID}
        raise AssertionError("unexpected call %s %s" % (method, path))

    def paths(self):
        return [path for _, path, _ in self.calls]


def call(upstream, body):
    with patch.object(G, "_request", side_effect=upstream):
        return G._projects("session", body)


class DeleteProject(unittest.TestCase):
    def test_files_go_through_storage_before_the_project(self):
        up = Upstream()
        status, body = call(up, {"action": "delete", "project_id": P})
        self.assertEqual((status, [p["id"] for p in body["projects"]]), (200, [Q]))
        self.assertEqual(up.paths()[1:4], ["/rest/v1/rpc/acs_project_delete_prepare", "/storage/v1/object/acs-plan-sources",
                                           "/rest/v1/rpc/acs_delete_project"])
        self.assertEqual(up.calls[2], ("DELETE", "/storage/v1/object/acs-plan-sources",
                                       {"prefixes": [P + "/s1/original", P + "/s1/preview"]}))

    def test_the_last_project_is_replaced_by_an_empty_one(self):
        up = Upstream(remaining=[])
        status, body = call(up, {"action": "delete", "project_id": P})
        self.assertEqual((status, body["projects"][0]["name"]), (200, "مشروعي"))
        self.assertEqual(up.calls[-1][2], {"owner_id": UID, "name": "مشروعي"}, "owned by the verified user")

    def test_newer_shares_cannot_trigger_a_spurious_replacement(self):
        members = [{"user_id": UID, "role": "editor",
                    "project": {"id": f"aaaaaaaa-aaaa-4aaa-8aaa-{i:012d}", "owner_id": P}}
                   for i in range(200)]
        responses = [(200, {"id": UID}), (200, members), (200, [{"id": Q, "owner_id": UID}])]
        with patch.object(G, "_delete_project_rows", return_value=None), \
                patch.object(G, "_request", side_effect=responses) as request:
            status, body = G._projects("session", {"action": "delete", "project_id": P})
        self.assertEqual(status, 200)
        self.assertEqual(len(body["projects"]), 200)
        self.assertEqual(body["projects"][0]["id"], Q)
        self.assertIn("&owner_id=eq." + UID + "&order=created_at.desc&limit=1", request.call_args.args[1])
        self.assertTrue(all(call.args[0] == "GET" for call in request.call_args_list))

    def test_failed_owner_lookup_never_triggers_a_replacement(self):
        for reply in [(503, {}), (200, None), (200, [{"id": Q, "owner_id": P}])]:
            with self.subTest(reply=reply), patch.object(G, "_delete_project_rows", return_value=None), \
                    patch.object(G, "_request", side_effect=[(200, {"id": UID}), (200, []), reply]) as request:
                status, _ = G._projects("session", {"action": "delete", "project_id": P})
                self.assertGreaterEqual(status, 500)
                self.assertTrue(all(call.args[0] == "GET" for call in request.call_args_list))

    def test_a_refusal_stops_before_anything_is_deleted(self):
        up = Upstream(busy={P})
        status, body = call(up, {"action": "delete", "project_id": P})
        self.assertEqual((status, body["error"]["code"]), (409, "PROJECT_BUSY"))
        self.assertIn("لم يُحذف شيء", body["error"]["message"])
        self.assertNotIn("/storage/v1/object/acs-plan-sources", up.paths())

    def test_a_storage_failure_keeps_the_project(self):
        up = Upstream(storage_status=500)
        status, body = call(up, {"action": "delete", "project_id": P})
        self.assertEqual((status, body["error"]["code"]), (503, "PROJECT_FILES_REMAIN"))
        self.assertNotIn("/rest/v1/rpc/acs_delete_project", up.paths())

    def test_files_of_another_project_are_never_sent_to_storage(self):
        up = Upstream(names=[Q + "/s1/original"])
        self.assertEqual(call(up, {"action": "delete", "project_id": P})[0], 502)
        self.assertNotIn("/storage/v1/object/acs-plan-sources", up.paths())

    def test_each_stored_object_is_deleted_from_its_own_bucket(self):
        # Audit DB-02: the designer's deliverables, listed with their bucket.
        names = [P + "/s1/original", "acs-design-files:" + P + "/j1/file_model0001", "acs-design-files:" + P + "/j1/manifest.json"]
        up = Upstream(names=names)
        status, body = call(up, {"action": "delete", "project_id": P})
        self.assertEqual((status, [p["id"] for p in body["projects"]]), (200, [Q]))
        self.assertEqual(up.calls[2:5], [
            ("DELETE", "/storage/v1/object/acs-plan-sources", {"prefixes": [P + "/s1/original"]}),
            ("DELETE", "/storage/v1/object/acs-design-files", {"prefixes": [P + "/j1/file_model0001", P + "/j1/manifest.json"]}),
            ("POST", "/rest/v1/rpc/acs_delete_project", {"p_project": P})])

    def test_a_project_with_only_designer_files_sends_nothing_to_the_plan_bucket(self):
        up = Upstream(names=["acs-design-files:" + P + "/j1/manifest.json"])
        self.assertEqual(call(up, {"action": "delete", "project_id": P})[0], 200)
        self.assertNotIn("/storage/v1/object/acs-plan-sources", up.paths())
        self.assertIn("/storage/v1/object/acs-design-files", up.paths())

    def test_a_designer_file_that_cannot_be_deleted_keeps_the_project(self):
        up = Upstream(names=[P + "/s1/original", "acs-design-files:" + P + "/j1/manifest.json"], design_status=500)
        status, body = call(up, {"action": "delete", "project_id": P})
        self.assertEqual((status, body["error"]["code"]), (503, "PROJECT_FILES_REMAIN"))
        self.assertNotIn("/rest/v1/rpc/acs_delete_project", up.paths())

    def test_designer_files_of_another_project_or_bucket_are_never_sent_to_storage(self):
        for names in (["acs-design-files:" + Q + "/j1/manifest.json"], ["other-bucket:" + P + "/j1/manifest.json"],
                      [P + "/s1/original", "acs-design-files:" + Q + "/j1/manifest.json"], [P + "/s1/original", 7]):
            with self.subTest(names=names):
                up = Upstream(names=names)
                self.assertEqual(call(up, {"action": "delete", "project_id": P})[0], 502)
                self.assertFalse([p for p in up.paths() if p.startswith("/storage/")], "nothing deleted before the whole list is checked")

    def test_drawings_left_at_the_ai_provider_are_deleted_before_the_project(self):
        """Review 2026-11-30 (#3): the drawings a design run could not delete when it
        ended are deleted at the provider first; the project stays while any is left."""
        names = [P + "/s1/original", "provider-file:file_left00000001"]
        import acs_agent_designer as DESIGNER
        for result, kept in (((["file_left00000001"], []), False), (([], ["file_left00000001"]), True)):
            with self.subTest(kept=kept), patch.object(DESIGNER, "delete_files", return_value=result) as deleting:
                up = Upstream(names=names)
                status, body = call(up, {"action": "delete", "project_id": P})
                deleting.assert_called_once_with(["file_left00000001"])
                if kept:
                    self.assertEqual(body["error"]["code"], "PROJECT_PROVIDER_FILES_REMAIN")
                    self.assertFalse([p for p in up.paths() if p.startswith("/storage/") or "acs_delete_project" in p])
                else:
                    self.assertEqual(status, 200)
                    self.assertEqual([c[2] for c in up.calls if c[1] == "/storage/v1/object/acs-plan-sources"],
                                     [{"prefixes": [P + "/s1/original"]}], "a provider id is never sent to Storage")
        with patch.object(DESIGNER, "delete_files", side_effect=DESIGNER.DesignerError("DESIGNER_NOT_CONFIGURED", 503)):
            status, body = call(Upstream(names=names), {"action": "delete", "project_id": P})
        self.assertEqual(status, 200, "with no provider key nothing can delete them: they expire on their own")
        status, body = call(Upstream(names=["provider-file:../" + Q]), {"action": "delete", "project_id": P})
        self.assertEqual(status, 502, "only a provider file id is accepted")

    def test_a_malformed_project_id_is_refused(self):
        for bad in ("not-a-uuid", "AAAAAAAA-AAAA-4AAA-8AAA-AAAAAAAAAAAA", None, P + "/x"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                call(Upstream(), {"action": "delete", "project_id": bad})


class DeleteAccount(unittest.TestCase):
    def test_account_activity_is_retryable_without_private_project_details(self):
        for step, reason in (("acs_account_delete_blockers", "ACS_ACCOUNT_JOB_RUNNING"),
                             ("acs_delete_my_account", "ACS_ACCOUNT_BUSY"),
                             ("acs_delete_my_account", "ACS_ACCOUNT_JOB_RUNNING")):
            with self.subTest(step=step, reason=reason):
                up = Upstream()
                def request(method, path, **kwargs):
                    if path.endswith("/" + step):
                        return 400, {"message": reason, "detail": P}
                    return up(method, path, **kwargs)
                status, body = call(request, {"action": "delete_account", "confirm": "delete-my-account"})
                self.assertEqual(status, 409)
                self.assertNotIn(P, str(body))
                if reason == "ACS_ACCOUNT_JOB_RUNNING":
                    self.assertIn("3 ساعات", body["error"]["message"])
                if step == "acs_account_delete_blockers":
                    self.assertFalse(any("delete" in path for path in up.paths()))
                else:
                    self.assertEqual(body["projects_deleted"], 2)
                    self.assertIn("حُذفت مشاريعك (2)", body["error"]["message"])

    def test_project_busy_after_storage_reports_partial_file_deletion(self):
        up = Upstream()
        def request(method, path, **kwargs):
            if path.endswith("/acs_delete_project"):
                return 400, {"message": "ACS_PROJECT_BUSY"}
            return up(method, path, **kwargs)
        status, body = call(request, {"action": "delete", "project_id": P})
        self.assertEqual((status, body["error"]["code"]), (409, "PROJECT_BUSY"))
        self.assertNotIn("لم يُحذف شيء", body["error"]["message"])
        self.assertIn("بعض ملفاته", body["error"]["message"])
        def second_project(method, path, **kwargs):
            if path.endswith("/acs_delete_project") and kwargs["payload"]["p_project"] == Q:
                return 400, {"message": "ACS_PROJECT_BUSY"}
            return up(method, path, **kwargs)
        status, body = call(second_project, {"action": "delete_account", "confirm": "delete-my-account"})
        self.assertEqual((status, body["projects_deleted"]), (409, 1))
        self.assertIn("بعض ملفات", body["error"]["message"])

    def test_each_owned_project_goes_first_then_the_account(self):
        up = Upstream()
        status, body = call(up, {"action": "delete_account", "confirm": "delete-my-account"})
        self.assertEqual((status, body), (200, {"ok": True, "account_deleted": True, "projects_deleted": 2}))
        deleted = [payload["p_project"] for _, path, payload in up.calls if path == "/rest/v1/rpc/acs_delete_project"]
        self.assertEqual(deleted, [P, Q])
        self.assertEqual(up.paths()[-1], "/rest/v1/rpc/acs_delete_my_account")

    def test_the_account_stays_when_a_project_cannot_go(self):
        up = Upstream(busy={Q})
        status, body = call(up, {"action": "delete_account", "confirm": "delete-my-account"})
        self.assertEqual((status, body["error"]["code"]), (409, "PROJECT_BUSY"))
        self.assertNotIn("/rest/v1/rpc/acs_delete_my_account", up.paths())

    def test_a_project_refused_after_another_was_deleted_says_what_went_and_what_is_left(self):
        """Review 31: the second project was busy after the first was deleted, and the
        owner read «لم يُحذف شيء»."""
        up = Upstream(busy={Q})
        status, body = call(up, {"action": "delete_account", "confirm": "delete-my-account"})
        self.assertEqual([p["p_project"] for _, path, p in up.calls if path == "/rest/v1/rpc/acs_delete_project"], [P])
        self.assertEqual((status, body["error"]["code"]), (409, "PROJECT_BUSY"), "the reason is kept")
        self.assertEqual((body["account_deleted"], body["projects_deleted"], body["projects_left"]), (False, 1, 1))
        message = body["error"]["message"]
        self.assertNotIn("لم يُحذف شيء", message, "never that nothing was deleted")
        self.assertIn("حُذف بعض مشاريعك (1 من 2)", message)
        self.assertIn("لم يُحذف الباقي (1) ولا الحساب نفسه", message)
        self.assertIn("تصميم أو توليد جارٍ", message)
        self.assertIn("احذف الحساب مرة أخرى", message, "deleting the account again resumes")
        # Any other refusal of a later project says the same of what went before it.
        first_ok = Upstream()
        first_ok.storage_calls = 0
        original = first_ok.__call__

        def storage_fails_second(method, path, payload=None, token=None, prefer=None):
            if path == "/storage/v1/object/acs-plan-sources":
                first_ok.storage_calls += 1
                if first_ok.storage_calls > 1:
                    first_ok.calls.append((method, path, payload))
                    return 500, {"error": "x"}
            return original(method, path, payload=payload, token=token, prefer=prefer)
        with patch.object(G, "_request", storage_fails_second):
            status, body = G._projects("session", {"action": "delete_account", "confirm": "delete-my-account"})
        self.assertEqual((status, body["error"]["code"]), (503, "PROJECT_FILES_REMAIN"))
        self.assertEqual((body["projects_deleted"], body["projects_left"]), (1, 1))
        self.assertTrue(body["error"]["message"].endswith(G.ACCOUNT_PARTLY_RETRY), body["error"]["message"])
        self.assertNotIn("لم يُحذف شيء", body["error"]["message"])

    def test_the_first_project_refused_still_says_nothing_was_deleted(self):
        up = Upstream(busy={P})
        status, body = call(up, {"action": "delete_account", "confirm": "delete-my-account"})
        self.assertEqual((status, body["error"]["code"]), (409, "PROJECT_BUSY"))
        self.assertIn("لم يُحذف شيء", body["error"]["message"], "true: nothing was deleted")
        self.assertNotIn("projects_deleted", body)
        self.assertNotIn("/rest/v1/rpc/acs_delete_project", up.paths())

    def test_what_would_hold_the_account_is_asked_before_any_project_is_deleted(self):
        """Review 2026-11-30 (#14): a render in someone else's project failed the
        account's deletion (23503) after its own projects were already gone."""
        up = Upstream()
        call(up, {"action": "delete_account", "confirm": "delete-my-account"})
        self.assertLess(up.paths().index("/rest/v1/rpc/acs_account_delete_blockers"),
                        up.paths().index("/rest/v1/rpc/acs_project_delete_prepare"))
        for upstream, code in ((Upstream(blockers=["acs_photoreal_renders"]), "ACCOUNT_HAS_DEPENDENCIES"),
                               (Upstream(blockers_status=404), "PROJECT_DELETE_FAILED")):
            with self.subTest(code=code):
                status, body = call(upstream, {"action": "delete_account", "confirm": "delete-my-account"})
                self.assertEqual(body["error"]["code"], code)
                self.assertIn("لم يُحذف", body["error"]["message"])
                self.assertFalse([p for p in upstream.paths() if "delete_prepare" in p or "delete_project" in p
                                  or "delete_my_account" in p], "nothing is deleted")

    def test_an_account_that_fails_after_its_projects_says_they_were_deleted(self):
        up = Upstream(account_status=409)
        status, body = call(up, {"action": "delete_account", "confirm": "delete-my-account"})
        self.assertEqual((body["error"]["code"], body["projects_deleted"]), ("ACCOUNT_DELETE_INCOMPLETE", 2))
        self.assertIn("حُذفت مشاريعك (2)", body["error"]["message"])
        self.assertNotIn("لم يُحذف", body["error"]["message"], "never that nothing was deleted")

    def test_it_needs_its_confirmation(self):
        for body in ({"action": "delete_account"}, {"action": "delete_account", "confirm": "yes"}):
            with self.subTest(body=body), self.assertRaises(ValueError):
                call(Upstream(), body)


if __name__ == "__main__":
    unittest.main(verbosity=2)
