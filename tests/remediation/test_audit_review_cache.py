"""Audit SC-05: a project's state reviews its revision once, and keeps it.

One state request used to review the same revision three times (view,
_view_result and the review packet), and every later open of the project did it
all again, ~40 ms each for a designer building on the starter plan's half CPU.
The report is now kept per process under the revision's bound content hash and
its parent's model hash. These tests hold that the kept report is the one a
fresh review gives, that an edit is reviewed afresh, that a failed verifier is
not kept, and that approval and other commands never read the cache.

Offline: the revision store is SQLite; no provider is called.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests" / "remediation")]

import acs_agent_designer as D  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_lock_binding import PlanLockWorkspace  # noqa: E402
from test_brief_requirements import ACTOR, JOB, PROJECT, fixture, store  # noqa: E402


def same(a, b) -> bool:
    return json.dumps(a, sort_keys=True, ensure_ascii=False) == json.dumps(b, sort_keys=True, ensure_ascii=False)


class ReviewCache(unittest.TestCase):
    def setUp(self):
        S._review_cache.clear()
        self.addCleanup(S._review_cache.clear)
        self.temp, self.store = store()
        self.addCleanup(self.temp.cleanup)
        data = fixture("cold_store")
        row = {"id": JOB, "expected_head": None, "resume_command": {"brief": data["brief"], "action": "design"}}
        self.rid = DW.admit(self.store, PROJECT, ACTOR, row, D.normalise_building(copy.deepcopy(data["model"])))
        self.reviews = []
        real = PlanLockWorkspace.review

        def counted(ws, revision_id):
            self.reviews.append(revision_id)
            return real(ws, revision_id)
        p = patch.object(PlanLockWorkspace, "review", counted)
        p.start()
        self.addCleanup(p.stop)

    def plain_view(self):
        with patch.object(S, "cached_reviews", lambda ws: ws):
            return S.view(self.store, PROJECT, ACTOR)

    def test_one_open_reviews_its_revision_once(self):
        S.view(self.store, PROJECT, ACTOR)
        self.assertEqual(self.reviews, [self.rid])

    def test_the_view_is_the_one_a_fresh_review_gives(self):
        plain = self.plain_view()
        self.assertEqual(len(self.reviews), 3, "the view as it was: three reviews")
        del self.reviews[:]
        first, again = S.view(self.store, PROJECT, ACTOR), S.view(self.store, PROJECT, ACTOR)
        self.assertEqual(self.reviews, [self.rid], "the second open reads the kept report")
        self.assertTrue(same(plain, first) and same(first, again))
        # What it misses rests on his words: asked about, each with its key, and nothing else stops it.
        self.assertTrue(first["authority"]["can_approve_concept"])
        self.assertEqual(len(first["differences"]), 5, "the cold store's differences still show")

    def test_an_edit_is_reviewed_afresh(self):
        before = S.view(self.store, PROJECT, ACTOR)
        rows = json.loads(S.workspace(self.store, PROJECT, ACTOR).get(self.rid).requirements_json)
        cooled = next(r for r in rows if r["metric"] == "stated_room_area_m2" and r["expected"] == 650)
        self.assertIn(cooled["id"], {f["requirement_id"] for f in before["review_findings"]})
        head = S.accept_design_value(self.store, PROJECT, ACTOR, {
            "action": "accept_design_value", "expected_head": self.rid,
            "requirement_id": cooled["id"], "confirmed": True})["head"]
        del self.reviews[:]
        after = S.view(self.store, PROJECT, ACTOR)
        self.assertEqual(after["revision_id"], head)
        self.assertIn(head, self.reviews)
        self.assertNotIn(cooled["id"], {f["requirement_id"] for f in after["review_findings"]})
        older = S.view(self.store, PROJECT, ACTOR, revision_id=self.rid)
        self.assertTrue(same(older["review_findings"], before["review_findings"]))

    def test_a_failed_verifier_is_not_kept(self):
        def broken(model):
            raise RuntimeError("verifier down")
        with patch.object(S, "existing_geometry_verifier", broken):
            down = S.view(self.store, PROJECT, ACTOR)
        self.assertIn("VERIFICATION_UNAVAILABLE", {f["code"] for f in down["review_findings"]})
        self.assertEqual(len(S._review_cache), 0)
        del self.reviews[:]
        up = S.view(self.store, PROJECT, ACTOR)
        self.assertEqual(self.reviews, [self.rid], "the next open reviews again")
        self.assertNotIn("VERIFICATION_UNAVAILABLE", {f["code"] for f in up["review_findings"]})

    def test_another_verifier_reads_no_kept_report(self):
        S.view(self.store, PROJECT, ACTOR)
        real = S.existing_geometry_verifier
        with patch.object(S, "existing_geometry_verifier", lambda model: real(model)):
            del self.reviews[:]
            S.view(self.store, PROJECT, ACTOR)
        self.assertEqual(self.reviews, [self.rid])

    def test_each_caller_gets_its_own_copy(self):
        ws = S.cached_reviews(S.workspace(self.store, PROJECT, ACTOR))
        first = ws.review(self.rid)
        first["issues"].clear()
        first["can_approve"] = False
        again = S.cached_reviews(S.workspace(self.store, PROJECT, ACTOR)).review(self.rid)
        self.assertTrue(again["issues"])
        self.assertTrue(again["can_approve"])

    def test_the_cache_is_bounded(self):
        S._review_cache[("older", "x", None, None, None)] = {"issues": []}
        S._review_cache[("old", "y", None, None, None)] = {"issues": []}
        with patch.object(S, "REVIEW_CACHE_MAX", 1):
            S.view(self.store, PROJECT, ACTOR)
        self.assertEqual([k[0] for k in S._review_cache], [self.rid], "the oldest reports leave first")

    def test_commands_and_approval_review_for_themselves(self):
        ws = S.workspace(self.store, PROJECT, ACTOR)
        self.assertNotIn("review", vars(ws), "only a state view reads the cache")
        S.view(self.store, PROJECT, ACTOR)
        del self.reviews[:]
        ws.review(self.rid)
        self.assertEqual(self.reviews, [self.rid])


if __name__ == "__main__":
    unittest.main()
