"""Audit BR-10 (re-verification 2026-12-09): what each design cost.

The owner's page showed only the provider's totals (day and month spend, an
average per design). No cost was kept per job, account or project, so a design
that cost four times the others could not be found. Now:

- a designer job keeps its session's cost (cents) in its checkpoint when the run
  ends, saved or failed; the page's job listing never selects it;
- the admin designer section lists each design of the month with its cost, and
  the accounts by what their designs cost, from the sessions' own metadata (no
  database read). Ids are cut to 8 characters; the owner's and QA's accounts are
  marked, as the cap leaves them out.

Offline: the Managed Agents API is designer_fake_api or an httpx MockTransport.
No network, no key, nothing paid.
"""
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import acs_admin as A  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
import acs_workspace_http as H  # noqa: E402
from test_admin_page import NOW, OTHER, OWNER, session, sessions_api  # noqa: E402
from test_audit_designer_poll import Run  # noqa: E402
from test_failures_visible import SID  # noqa: E402


class JobKeepsItsCost(Run):
    def test_a_saved_design_keeps_what_its_session_cost(self):
        self.api.finish(SID, building=json.dumps(self.small()).encode("utf-8"))
        self.api.sessions[SID]["usage"] = {"list_cost": {"amount": "734", "currency": "USD"}}
        saved = self.poll()
        self.assertEqual(saved["state"], "SUCCEEDED", saved.get("error_code"))
        self.assertEqual(saved["checkpoint"]["cost_cents"], 734)
        self.assertEqual(self.store.patches[-1]["checkpoint"]["cost_cents"], 734, "written with the job's end")

    def test_a_run_that_ended_unsaved_keeps_it_too(self):
        self.api.finish(SID, building=json.dumps(self.small()).encode("utf-8"))
        self.api.sessions[SID]["usage"] = {"list_cost": {"amount": "1210", "currency": "USD"}}
        stale = DW.STALE_RUN_S // 60 + 5
        from acs_agent_designer import DesignerError
        with patch.object(DW, "_building", side_effect=DesignerError("DESIGNER_UPSTREAM_500", 502)):
            failed = self.poll(minutes=stale)
        self.assertEqual(failed["state"], "FAILED")
        self.assertEqual(self.store.patches[-1]["checkpoint"]["cost_cents"], 1210)

    def test_a_session_without_usage_says_zero(self):
        self.api.finish(SID, building=json.dumps(self.small()).encode("utf-8"))
        saved = self.poll()
        self.assertEqual(saved["checkpoint"]["cost_cents"], 0)

    def test_the_pages_job_listing_never_selects_it(self):
        self.assertNotIn("cost", H.LAST_JOB_FIELDS, "the cost stays on the server")


ACTOR_A = "aaaaaaaa-1111-4111-8111-111111111111"
PROJECT_A = "bbbbbbbb-2222-4222-8222-222222222222"


def costed(sid, actor, created, status, spent, project=None, **kw):
    s = session(sid, actor, created, status, spent, **kw)
    if project:
        s["metadata"]["project"] = project
    return s


class AdminDesignCosts(unittest.TestCase):
    def setUp(self):
        A.clear_cache()
        self.addCleanup(A.clear_cache)

    def section(self, sessions):
        with patch.dict(os.environ, {"ACS_DESIGNER_USER_IDS": "*," + OWNER}):
            return A.designer_section(NOW, client=sessions_api(sessions))

    def test_each_design_of_the_month_with_its_cost_newest_first(self):
        out = self.section([
            costed("sesn_b00000001", ACTOR_A, "2026-12-03T10:00:00Z", "idle", 640, project=PROJECT_A),
            costed("sesn_b00000002", ACTOR_A, "2026-12-07T11:00:00Z", "running", 120, project=PROJECT_A),
            costed("sesn_b00000003", OWNER, "2026-12-05T12:00:00Z", "idle", 900),
            costed("sesn_b00000004", OTHER, "2026-12-06T09:00:00Z", "terminated", 2400, outcome=None),
            costed("sesn_b00000005", OTHER, "2026-11-28T09:00:00Z", "idle", 700),
        ])
        designs = out["designs"]
        self.assertEqual(designs["total"], 4, "last month's design is not this month's")
        self.assertEqual([r["created_at"] for r in designs["rows"]],
                         ["2026-12-07T11:00:00", "2026-12-06T09:00:00", "2026-12-05T12:00:00", "2026-12-03T10:00:00"])
        first = designs["rows"][0]
        self.assertEqual(first, {"created_at": "2026-12-07T11:00:00", "account": "aaaaaaaa", "project": "bbbbbbbb",
                                 "state": "running", "cost_cents": 120, "excluded": False})
        self.assertEqual(designs["rows"][1]["state"], "unconfirmed", "ended without the grader's verdict")
        self.assertEqual(designs["rows"][3]["state"], "ended")
        self.assertTrue(designs["rows"][2]["excluded"], "the owner's design is marked")
        # The accounts by what their designs cost, most first.
        self.assertEqual([(a["account"], a["designs"], a["spent_cents"]) for a in designs["accounts"]],
                         [(OTHER[:8], 1, 2400), (OWNER[:8], 1, 900), ("aaaaaaaa", 2, 760)])
        self.assertEqual(designs["accounts_total"], 3)
        self.assertEqual(sum(r["cost_cents"] for r in designs["rows"]), out["month"]["spent_cents"],
                         "the rows add up to the month's spend")

    def test_ids_that_are_not_uuids_are_not_shown(self):
        out = self.section([costed("sesn_b00000006", "<b>x</b>", "2026-12-07T10:00:00Z", "idle", 50,
                                   project="../../etc")])
        row = out["designs"]["rows"][0]
        self.assertIsNone(row["account"])
        self.assertIsNone(row["project"])

    def test_the_lists_are_bounded_and_say_how_many_there_are(self):
        many = [costed("sesn_c%08d" % i, "%08x-1111-4111-8111-111111111111" % i,
                       "2026-12-0%dT%02d:%02d:00Z" % (1 + i // 600, (i // 60) % 10, i % 60), "idle", i)
                for i in range(A.DESIGN_ROWS + 10)]
        designs = self.section(many)["designs"]
        self.assertEqual(len(designs["rows"]), A.DESIGN_ROWS)
        self.assertEqual(designs["total"], A.DESIGN_ROWS + 10)
        self.assertEqual(len(designs["accounts"]), A.ACCOUNT_ROWS)
        self.assertEqual(designs["accounts_total"], A.DESIGN_ROWS + 10)

    def test_a_list_that_cannot_be_read_shows_no_designs(self):
        import httpx
        import acs_agent_designer as D
        from test_admin_page import GEN_KEY

        def refuse(request):
            return httpx.Response(401, json={"error": {"type": "authentication_error", "message": "x"}})
        out = A.designer_section(NOW, client=D.Client(key=GEN_KEY, transport=httpx.MockTransport(refuse)))
        self.assertIsNone(out["designs"])


class AdminPage(unittest.TestCase):
    def setUp(self):
        self.module = (ROOT / "public/admin/admin.mjs").read_text(encoding="utf-8")

    def test_the_designer_section_shows_the_tables_as_text(self):
        self.assertIn("nodes.push(designCosts(d.designs));", self.module)
        part = self.module[self.module.index("function designCosts"):]
        part = part[:part.index("\n}\n")]
        self.assertNotIn("innerHTML", part)
        for words in ("تكلفة كل تصميم هذا الشهر", "الحسابات حسب تكلفة تصاميمها هذا الشهر", "(مستثنى)"):
            self.assertIn(words, self.module)
        self.assertIn('["الوقت", "الحساب", "المشروع", "الحالة", "التكلفة"]', part)


if __name__ == "__main__":
    unittest.main(verbosity=2)
