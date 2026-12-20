"""Account-trial admission at the HTTP boundary. Every provider is a stand-in."""
from datetime import datetime, timezone
import os
import unittest
from unittest.mock import Mock, patch

import acs_openai as OA
import acs_openai_design as OD
import acs_workspace_http as H
from test_workspace_job_lifecycle import ACTOR, JOB, Harness, call


class Trial(Harness):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(os.environ, dict(
            ACS_DESIGNER_USER_IDS="*", ACS_DESIGNER_PER_ACCOUNT="1",
            ACS_DESIGNER_LIMIT_SINCE="2026-12-09")))
        self.enterContext(patch.object(H.SPEND, "_OVERRIDE", H.SPEND.MEMORY))
        self.enterContext(patch.object(H.SPEND, "comparison_accounts", return_value={}))
        self.enterContext(patch.object(H.LIB, "enabled", return_value=False))
        self.enterContext(patch.object(OA, "enabled", return_value=True))
        self.release = Mock()
        self.enterContext(patch.object(OD, "reserve_worker", return_value=self.release))
        self.primary = self.enterContext(patch.object(OD, "start"))
        self.backup = self.enterContext(patch.object(H.DESIGNER, "begin"))
        self.limiter = H.RL.RateLimiter(backend=H.RL.MemoryBackend(),
            limits={"gen_hour": 8, "gen_day": 25, "edit_hour": 30, "global_day": 400})
        self.local = self.table
        self.table = Mock(spec=H.STORE.SupabasePlanStore)
        self.table._request = self.local._request
        self.table.uses_server_writes.return_value = True
        self.table.design_trial_usage.return_value = None

    async def refused(self, scope, code):
        self.table.start_job.return_value = {"rows": [], "decision": {"allowed": False, "scope": scope}}
        status, response = await call(self.middleware, dict(
            action="design", brief="فيلا على أرض ٢٠ في ٢٥", confirmed=True, expected_head=None, job_id=JOB))
        self.assertEqual(response["error"]["code"], code)
        self.table.start_job.assert_called_once()
        row, limits = self.table.start_job.call_args.args
        self.assertNotIn("design_trial", row["checkpoint"])
        self.assertNotIn("design_trial", row["resume_command"])
        self.assertEqual(limits["design_trial"], H.DESIGNER.trial_admission())
        self.assertEqual(self.limiter.peek("gen_hour", "actor:" + ACTOR), 0)
        self.assertEqual(H.SPEND.MEMORY.rows[H.SPEND.hold_key("job", JOB)]["state"], "RELEASED")
        self.assertFalse(self.local.rows)
        self.release.assert_called_once_with()
        self.primary.assert_not_called()
        self.backup.assert_not_called()
        return status, response["error"]

    async def test_pending_slot_is_retryable_without_spending(self):
        status, err = await self.refused("design_pending", "GENERATION_BUSY")
        self.assertEqual(status, 503)
        self.assertTrue(err["retryable"])

    async def test_occupied_slot_uses_the_existing_trial_message(self):
        status, err = await self.refused("design_trial", "DESIGNER_ACCOUNT_DAILY_LIMIT")
        self.assertEqual(status, 409)
        self.assertEqual(err["message"], H.DESIGNER.account_limit_message())

    async def test_unknown_scope_still_fails_closed(self):
        await self.refused("unknown", "STORE_UNAVAILABLE")

    def test_only_limited_designers_send_the_policy(self):
        self.assertNotIn("design_trial", H._job_limits(self.table, ACTOR, "gen", None))
        with patch.dict(os.environ, {"ACS_DESIGNER_USER_IDS": ACTOR}):
            self.assertNotIn("design_trial", H._designer_job_limits(self.table, ACTOR, None))
        self.assertIn("design_trial", H._designer_job_limits(self.table, ACTOR, None))
        self.table.uses_server_writes.return_value = False
        with patch.object(H.RL, "default_limiter", return_value=Mock(check=lambda *a, **kw: {"allowed": True})):
            self.assertIsNone(H._designer_job_limits(self.table, ACTOR, None))
            self.assertIsNone(H._designer_job_limits(self.local, ACTOR, None))

    def test_fixed_and_rolling_policy_match_the_read_side(self):
        now = datetime(2026, 12, 20, 3, 2, 1, tzinfo=timezone.utc)
        for setting, since in (("24h", "2026-12-19T03:02:01Z"),
                               ("2026-12-09T03:00:00+03:00", "2026-12-09T00:00:00Z")):
            with patch.dict(os.environ, {"ACS_DESIGNER_LIMIT_SINCE": setting}):
                policy = H.DESIGNER.trial_admission(now)
                self.assertEqual((policy["limit"], policy["since"]), (1, since))
                store = Mock()
                store._request.return_value = []
                self.assertEqual(H.DESIGNER.designs_counted(store, ACTOR, now), 0)
                self.assertIn("created_at=gte." + since, store._request.call_args.args[1])
                for code in policy["skip_errors"]:
                    self.assertTrue(H.DESIGNER._provider_stopped({"error_code": code}))
                for code in policy["skip_failures"]:
                    self.assertTrue(H.DESIGNER._provider_stopped({"checkpoint": {"provider_failure": code}}))
                self.assertNotIn(H.DESIGNER.CLOSED_TYPE, policy["skip_errors"])


if __name__ == "__main__":
    unittest.main()
