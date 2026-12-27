"""Audit 2026-12-09 P1 items PDPL-04, PDPL-05 and SLC-03.

PDPL-04: a member downloads a copy of their own data (/v1/auth/projects, action
"export"): the account, then each project they own a page of versions at a time.
Projects another account shared are named with the role only. No network: the
gateway's calls to Supabase are answered here, and the database's own row rules
(RLS) are the database tests' business.

PDPL-05: a design started from the description alone says where the description goes.
SLC-03: the first download of a design's files asks the member to say they are a concept.
"""
from __future__ import annotations

import io
import re
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import acs_auth_gateway as G  # noqa: E402

UID = "11111111-1111-4111-8111-111111111111"
OTHER = "22222222-2222-4222-8222-222222222222"
P = "55555555-5555-4555-8555-555555555555"
Q = "77777777-7777-4777-8777-777777777777"
S = "99999999-9999-4999-8999-999999999999"
USER = {"id": UID, "email": "member@example.test", "phone": "", "created_at": "2026-12-01T00:00:00Z",
        "last_sign_in_at": "2026-12-09T00:00:00Z", "email_confirmed_at": "2026-12-01T00:01:00Z",
        "user_metadata": {"name": "عضو"}, "app_metadata": {"provider": "email", "role_hint": "x"},
        "identities": [{"provider": "email"}, {"provider": "google"}], "aud": "authenticated"}
WORKSPACE_UI = (ROOT / "public/app/ui/connected-workspace.mjs").read_text(encoding="utf-8")
PRIVACY = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", (ROOT / "public/privacy.html").read_text(encoding="utf-8")))


def project(pid, owner=UID, name="فيلا"):
    return {"id": pid, "name": name, "owner_id": owner, "created_at": "2026-12-02T00:00:00Z",
            "updated_at": "2026-12-03T00:00:00Z", "head_revision_id": "r2", "baseline_revision_id": "r1"}


class Upstream:
    """Answers the gateway's reads in order of meaning and records them."""

    def __init__(self, versions=10, fail=None, owned=True):
        self.calls, self.versions, self.fail, self.owned = [], versions, fail, owned

    def __call__(self, method, path, payload=None, token=None, prefer=None, limit=G._MAX_UPSTREAM):
        self.calls.append((method, path, limit))
        assert token == "session" and method == "GET"
        if self.fail and self.fail in path:
            return 503, {"message": "down"}
        if path == "/auth/v1/user":
            return 200, USER
        if path.startswith("/rest/v1/acs_projects?select=") and "&owner_id=eq." + UID + "&order=" in path:
            return 200, [project(P), project(Q, name="مستودع")]
        if path.startswith("/rest/v1/acs_projects?select=id,name&id=in.("):
            return 200, [{"id": S, "name": "مشروع زميل"}]
        if path.startswith("/rest/v1/acs_projects?select=") and "&id=eq." in path:
            return 200, [project(P)] if self.owned else []
        if path.startswith("/rest/v1/acs_project_members?select=project_id,role,created_at&user_id=eq." + UID):
            return 200, [{"project_id": P, "role": "owner", "created_at": "a"},
                         {"project_id": S, "role": "editor", "created_at": "b"}]
        if path.startswith("/rest/v1/acs_plan_revisions?"):
            offset = int(re.search(r"&offset=(\d+)", path).group(1))
            size = int(re.search(r"&limit=(\d+)", path).group(1))
            return 200, [{"revision_id": "r%d" % n, "revision_number": n, "revision_json": {"n": n}}
                         for n in range(offset + 1, min(self.versions, offset + size) + 1)]
        if path.startswith("/rest/v1/acs_project_members?select=user_id,role,created_at&project_id=eq." + P):
            return 200, [{"user_id": UID, "role": "owner", "created_at": "a"},
                         {"user_id": OTHER, "role": "viewer", "created_at": "c"}]
        for table in ("acs_plan_approvals", "acs_plan_sources", "acs_workspace_jobs", "acs_photoreal_renders"):
            if path.startswith("/rest/v1/" + table + "?"):
                assert "&project_id=eq." + P in path, path
                return 200, [{"table": table}]
        raise AssertionError("unexpected call %s" % path)

    def paths(self):
        return [path for _, path, _ in self.calls]


def call(upstream, body):
    with patch.object(G, "_request", side_effect=upstream):
        return G._projects("session", body)


class AccountCopy(unittest.TestCase):
    def test_the_account_its_projects_and_shared_ones_by_name_and_role(self):
        status, body = call(Upstream(), {"action": "export"})
        self.assertEqual(status, 200)
        self.assertEqual(body["format"], "acs.data-export/1")
        self.assertEqual(body["account"], {"id": UID, "email": "member@example.test", "phone": "",
                                           "created_at": "2026-12-01T00:00:00Z", "last_sign_in_at": "2026-12-09T00:00:00Z",
                                           "email_confirmed_at": "2026-12-01T00:01:00Z", "profile": {"name": "عضو"},
                                           "sign_in_methods": ["email", "google"]})
        self.assertEqual([(p["id"], p["state"]) for p in body["projects"]], [(P, "DRAFT"), (Q, "DRAFT")])
        self.assertTrue(all("owner_id" not in p for p in body["projects"]), "the owner's id stays on the server")
        self.assertEqual(body["shared_with_me"], [{"id": S, "name": "مشروع زميل", "role": "editor", "since": "b"}],
                         "a project another account owns is named with the role, nothing of what is in it")

    def test_a_read_that_fails_refuses_the_copy_rather_than_hand_over_part_of_it(self):
        for broken in ("acs_project_members", "id=in.("):
            status, body = call(Upstream(fail=broken), {"action": "export"})
            self.assertEqual((status, body["error"]["code"]), (503, "EXPORT_UNAVAILABLE"), broken)
            self.assertIn("لم يتغير شيء", body["error"]["message"])


class ProjectCopy(unittest.TestCase):
    def test_versions_come_a_page_at_a_time_with_the_rest_on_the_first(self):
        up = Upstream(versions=10)
        status, first = call(up, {"action": "export", "project_id": P})
        self.assertEqual(status, 200)
        self.assertEqual([v["revision_number"] for v in first["versions"]], list(range(1, 9)))
        self.assertEqual(first["next_offset"], 8)
        self.assertEqual((first["project"]["id"], first["project"]["head_revision_id"]), (P, "r2"))
        for part in ("approvals", "uploads", "jobs", "pictures"):
            self.assertEqual(len(first[part]), 1, part)
        self.assertEqual(first["members"], [{"role": "owner", "since": "a", "you": True},
                                            {"role": "viewer", "since": "c", "you": False}],
                         "who else may open it, by role; their account ids are theirs")
        versions_read = [c for c in up.calls if "acs_plan_revisions" in c[1]]
        self.assertEqual(versions_read[0][2], G.EXPORT_UPSTREAM_MAX, "saved plans are read with the larger cap")
        self.assertTrue(all(c[2] == G._MAX_UPSTREAM for c in up.calls if "acs_plan_revisions" not in c[1]))
        self.assertIn("revision_json", versions_read[0][1])

        up = Upstream(versions=10)
        status, second = call(up, {"action": "export", "project_id": P, "offset": 8})
        self.assertEqual([v["revision_number"] for v in second["versions"]], [9, 10])
        self.assertIsNone(second["next_offset"])
        self.assertNotIn("approvals", second, "the rest of the project comes once")
        self.assertFalse(any("acs_plan_approvals" in p for p in up.paths()))

    def test_a_project_it_does_not_own_is_refused_before_anything_is_read(self):
        up = Upstream(owned=False)
        status, body = call(up, {"action": "export", "project_id": S})
        self.assertEqual((status, body["error"]["code"]), (404, "EXPORT_NOT_OWNED"))
        self.assertEqual(body["error"]["message"], G.EXPORT_NOT_OWNED)
        self.assertFalse(any("acs_plan_revisions" in p for p in up.paths()))
        owned_read = [p for p in up.paths() if p.startswith("/rest/v1/acs_projects?")][0]
        self.assertIn("&id=eq." + S + "&owner_id=eq." + UID, owned_read)

    def test_bad_ids_and_offsets_are_refused(self):
        for body in ({"project_id": "x"}, {"project_id": P, "offset": -8}, {"project_id": P, "offset": 3},
                     {"project_id": P, "offset": True}, {"project_id": P, "offset": "8"}, {"project_id": P, "offset": 800000}):
            with self.assertRaises(ValueError, msg=body):
                call(Upstream(), {"action": "export", **body})

    def test_a_failed_part_refuses_the_page(self):
        for broken in ("acs_plan_revisions", "acs_photoreal_renders", "project_id=eq." + P + "&limit"):
            status, body = call(Upstream(fail=broken), {"action": "export", "project_id": P})
            self.assertEqual((status, body["error"]["code"]), (503, "EXPORT_UNAVAILABLE"), broken)


class UpstreamCap(unittest.TestCase):
    """_request reads at most ``limit`` bytes: 256 KB unless the caller asks for more."""

    def answer(self, size, **kwargs):
        class Response(io.BytesIO):
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False
        raw = b'"' + b"a" * (size - 2) + b'"'
        with patch.dict(G.os.environ, {"ACS_SUPABASE_URL": "https://db.invalid", "ACS_SUPABASE_ANON_KEY": "k",
                                       "SUPABASE_URL": "https://db.invalid", "SUPABASE_ANON_KEY": "k"}), \
             patch.object(G, "_base", return_value="https://db.invalid"), patch.object(G, "_key", return_value="k"), \
             patch.object(G.urllib.request, "urlopen", return_value=Response(raw)):
            return G._request("GET", "/rest/v1/x", token="t", **kwargs)

    def test_the_default_cap_is_unchanged_and_the_export_cap_is_larger(self):
        self.assertEqual(self.answer(G._MAX_UPSTREAM)[0], 200)
        self.assertEqual(self.answer(G._MAX_UPSTREAM + 1), (502, {"error": "AUTH_UPSTREAM_RESPONSE_TOO_LARGE"}))
        self.assertEqual(self.answer(G._MAX_UPSTREAM + 1, limit=G.EXPORT_UPSTREAM_MAX)[0], 200)
        self.assertEqual(G.EXPORT_UPSTREAM_MAX, 4 * 1024 * 1024)


class Page(unittest.TestCase):
    def test_the_settings_offer_the_copy_and_join_the_pages(self):
        self.assertIn('<button id="cwExportData" type="button">نزّل نسخة من بياناتي</button>', WORKSPACE_UI)
        handler = WORKSPACE_UI[WORKSPACE_UI.index("$('cwExportData').addEventListener"):]
        handler = handler[:handler.index("$('cwProject').addEventListener")]
        for needle in ("action:'export'", "project_id:p.id,offset", "offset=part.next_offset", "p.versions.push(...part.versions)",
                       "download(JSON.stringify(copy", "'application/json'", "freshSession()"):
            self.assertIn(needle, handler)
        self.assertIn("من «بياناتك: نسخة منها أو حذفها» في مساحة التصميم تنزّل ملفًا واحدًا فيه حسابك", PRIVACY,
                      "the privacy page tells where the copy and the deletion are")
        self.assertIn("فتُنزَّل من صفحة كل مشروع", PRIVACY, "and that the files themselves are not in the copy")

    def test_a_design_from_the_description_says_where_it_goes(self):
        notice = re.search(r"export const BRIEF_TO_PROVIDER='([^']+)';", WORKSPACE_UI).group(1)
        self.assertIn("خدمة ذكاء اصطناعي خارجية", notice)
        self.assertIn("خدمة بديلة تحتفظ بجلسة التصميم", notice)
        self.assertNotRegex(notice.lower(), "openai|anthropic|claude")
        self.assertIn("أما جلسة التصميم نفسها (وصفك وما يكتبه المصمم من ملفات) فتبقى عند Anthropic", PRIVACY,
                      "the privacy page says the same")
        self.assertIn("confirmPaid(designConfirmation(state,BRIEF_TO_PROVIDER),", WORKSPACE_UI)
        self.assertIn("confirmPaid(planUpload.named(source)+' '+designConfirmation(state,BRIEF_TO_PROVIDER,PLAN_TO_PROVIDER),", WORKSPACE_UI)

    def test_the_first_download_of_a_design_asks_once(self):
        files = WORKSPACE_UI[WORKSPACE_UI.index("function fileButtons("):]
        self.assertIn("const save=async f=>{if(!await conceptFiles(job)){status('لم يُنزَّل الملف.');return;}", files)
        gate = WORKSPACE_UI[WORKSPACE_UI.index("async function conceptFiles(job){"):WORKSPACE_UI.index("function fileButtons(")]
        self.assertIn("conceptSaid.has(job)", gate)
        self.assertIn("'ملفات تصميم مبدئي'", gate)
        self.assertIn("وليست مخططات تنفيذ ولا ترخيص", WORKSPACE_UI)


if __name__ == "__main__":
    unittest.main(verbosity=2)
