"""Offline unlimited tester image/album checks. No calls leave the stubs."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE)]

import acs_photoreal as P
import test_photoreal as T
import test_photoreal_album_video as A
from acs_supabase_plan_store import SupabasePlanStore


class Single(T.Base):
    def test_only_verified_supabase_subject(self):
        client = Mock(spec=SupabasePlanStore)
        client.is_unlimited_project_tester.return_value = "yes"
        self.assertFalse(P._unlimited_photos(client, T.ACTOR))
        client.is_unlimited_project_tester.return_value = True
        self.assertTrue(P._unlimited_photos(client, T.ACTOR))
        client.is_unlimited_project_tester.assert_called_with(T.ACTOR)
        self.store.is_unlimited_project_tester = lambda actor: True
        self.assertFalse(P._unlimited_photos(self.store, T.ACTOR))

    @patch.object(P, "_unlimited_photos", return_value=True)
    def test_quota_removed_but_spend_recorded(self, verified):
        with patch.dict("os.environ", {"ACS_PHOTOREAL_PER_ACCOUNT_DAILY": "0"}):
            self.start()
            listed = P.handle(self.store, T.PROJECT, T.ACTOR, {"action": "list"})
        self.assertTrue(listed["unlimited"])
        self.assertIsNone(listed["remaining"])
        self.assertIsNone(listed["albums_remaining"])
        self.assertIsNone(self.store.begun[-1]["p_limit"])
        self.assertEqual(self.store.begun[-1]["p_cap_usd"], P.daily_cap_usd())
        self.assertAlmostEqual(P.LEDGER.spend(), P.image_price())

    @patch.object(P, "_unlimited_photos", return_value=True)
    def test_database_and_process_caps_still_apply(self, verified):
        P.LEDGER.add("other", T.ACTOR, P.daily_cap_usd(), False)
        self.refused("PHOTOREAL_DAILY_CAP_REACHED")
        P.LEDGER.clear()
        self.store.extra_spend = P.daily_cap_usd()
        self.refused("PHOTOREAL_DAILY_CAP_REACHED", render_id=T.OTHER)
        self.assertEqual(self.fal.calls, [])


class Album(A.Base):
    @patch.object(P, "_unlimited_photos", return_value=True)
    def test_album_holds_six_views_despite_no_personal_limit(self, verified):
        with patch.dict("os.environ", {"ACS_PHOTOREAL_ALBUMS_PER_ACCOUNT_DAILY": "0"}):
            self.assertEqual(self.view(0)["album"]["state"], "RUNNING")
        self.assertIsNone(self.store.begun[-1]["p_limit"])
        self.assertEqual(self.store.begun[-1]["p_cap_usd"], P.daily_cap_usd())
        self.assertAlmostEqual(P.LEDGER.spend(), P.album_price())


if __name__ == "__main__":
    unittest.main()
