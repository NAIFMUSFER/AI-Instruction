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

    def test_project_tester_is_a_self_lookup_not_a_client_flag(self):
        store = H.STORE.SupabasePlanStore("https://db.example.test", "public", "token", actor_id=ACTOR)
        with patch.object(store, "uses_server_writes", return_value=True), patch.object(store, "_request") as call:
            call.return_value = True
            for action in ("design", "generate", "read_brief", "resume"):
                self.assertFalse(H._is_tester_edit(store, ACTOR, action))
            call.assert_not_called()
            self.assertTrue(H._is_tester_edit(store, ACTOR, "chat_edit"))
            self.assertEqual(call.call_args.args, ("POST", "/rest/v1/rpc/acs_project_tester", {}))
            for invalid in (None, "true", 1, [True], {"tester": True}, False):
                call.return_value = invalid
                self.assertFalse(H._is_tester_edit(store, ACTOR, "chat_edit"))
            call.side_effect = H.PlanError("STORE_UNAVAILABLE", "offline")
            self.assertFalse(H._is_tester_edit(store, ACTOR, "chat_edit"))
            with self.assertRaises(H.PlanError):
                store.is_project_tester("99999999-9999-4999-8999-999999999999")

    def test_project_tester_chat_keeps_platform_limit_and_design_trial(self):
        self.limiter.limits.update(edit_hour=1, global_day=3)
        self.assertIn("design_trial", H._designer_job_limits(self.table, ACTOR, None))
        def spend(edit):
            limits = H._job_limits(self.table, ACTOR, "edit", None, tester_edit=edit)
            self.assertEqual(limits["edit_day"], H.edit_day_limit())
            self.limiter.record_job("actor:" + ACTOR, "edit", limits, {"allowed": True})
        spend(True)
        spend(False)
        with self.assertRaises(H.E.AcsApiError):
            spend(False)
        spend(True)
        self.assertEqual(self.limiter.peek("edit_hour", "actor:" + ACTOR), 1)
        with self.assertRaises(H.E.AcsApiError):
            spend(True)

    def test_personal_exemption_is_a_typed_self_check_and_expires(self):
        store = H.STORE.SupabasePlanStore("https://db.example.test", "public", "token", actor_id=ACTOR)
        with patch.object(store, "uses_server_writes", return_value=True), patch.object(store, "_request") as rpc:
            for malformed in ("true", 1, None, [True], {"unlimited": True}):
                rpc.return_value = malformed
                self.assertFalse(store.is_unlimited_project_tester(ACTOR))
            rpc.side_effect = H.PlanError("STORE_UNAVAILABLE", "offline")
            self.assertFalse(store.is_unlimited_project_tester(ACTOR))
            rpc.side_effect = (True, False)
            with patch.object(H.STORE.time, "monotonic", side_effect=(100, 101, 106)):
                self.assertTrue(store.is_unlimited_project_tester(ACTOR))
                self.assertEqual(rpc.call_args.args, ("POST", "/rest/v1/rpc/acs_project_tester_unlimited", {}))
                self.assertTrue(store.is_unlimited_project_tester(ACTOR))
                with self.assertRaises(H.PlanError):
                    store.is_unlimited_project_tester("99999999-9999-4999-8999-999999999999")
                self.assertFalse(store.is_unlimited_project_tester(ACTOR))

    def test_unrestricted_pilot_never_uses_paying_account_exemption(self):
        self.table.is_unlimited_project_tester.return_value = True
        self.limiter.limits.update(gen_hour=1, gen_day=1, edit_hour=1, global_day=4)
        self.assertFalse(H.DESIGNER.unlimited(ACTOR))
        self.assertIsNone(H._edit_day_wait(self.table, ACTOR))
        for kind in ("gen", "edit", "edit", "gen"):
            limits = H._designer_job_limits(self.table, ACTOR, None) if kind == "gen" else H._job_limits(
                self.table, ACTOR, kind, None)
            self.assertNotIn("design_trial", limits)
            self.assertNotIn("edit_day", limits)
            self.assertEqual(limits["global_day"], 4)
            self.limiter.record_job("actor:" + ACTOR, kind, limits, {"allowed": True})
        for window in ("gen_hour", "gen_day", "edit_hour"):
            self.assertEqual(self.limiter.peek(window, "actor:" + ACTOR), 0)
        with self.assertRaises(H.E.AcsApiError):
            H._designer_job_limits(self.table, ACTOR, None)

    async def test_unrestricted_pilot_state_hides_trial_balance(self):
        self.table.is_unlimited_project_tester.return_value = True
        with patch.object(H.SERVICE, "view", return_value={"ok": True, "head": None}):
            status, state = await call(self.middleware, {"action": "state"})
        self.assertEqual(status, 200)
        self.assertTrue(state["designer_enabled"])
        self.assertTrue(state["designer_unlimited"])
        self.assertIsNone(state["designer_daily_limit"])
        self.assertNotIn("designer_remaining", state)
        self.table.design_trial_usage.assert_not_called()

    async def test_unrestricted_pilot_still_reserves_money_and_respects_global_denial(self):
        self.table.is_unlimited_project_tester.return_value = True
        self.table.start_job.return_value = {"rows": [], "decision": {
            "allowed": False, "scope": "global_day", "retry_after": 60}}
        with patch.object(H.DESIGNER, "designs_counted", return_value=100) as counter:
            status, response = await call(self.middleware, dict(
                action="design", brief="فيلا على أرض ٢٠ في ٢٥", confirmed=True, expected_head=None, job_id=JOB))
        self.assertEqual(status, 429)
        counter.assert_not_called()
        self.assertNotIn("design_trial", self.table.start_job.call_args.args[1])
        self.assertEqual(H.SPEND.MEMORY.rows[H.SPEND.hold_key("job", JOB)]["state"], "RELEASED")
        self.primary.assert_not_called()
        self.backup.assert_not_called()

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
                ended = lambda code: {"state": "FAILED", "error_code": code, "checkpoint": {"session_id": "sesn_1"}}
                self.assertEqual(policy["count_failed"], ["STALE_REVISION", "TRIAL_TYPE_CLOSED"])
                self.assertTrue(all(H.DESIGNER.counts_as_design(ended(code)) for code in policy["count_failed"]))
                self.assertFalse(any(H.DESIGNER.counts_as_design(ended(code)) for code in
                                     (*policy["skip_errors"], "DESIGNER_FAILED", "A_CODE_ADDED_TOMORROW", None)))


if __name__ == "__main__":
    unittest.main()
