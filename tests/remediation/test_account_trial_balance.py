"""The UI receives the subject's remaining count without private project data."""
import asyncio
import http.client
import json
import os
import threading
import unittest
from unittest.mock import Mock, patch

import acs_design_finisher as FIN
import acs_workspace_http as H
from test_workspace_job_lifecycle import ACTOR, OTHER, Harness, call

KEY = "synthetic-" * 5
ORIGIN = "https://synthetic.invalid"
TESTER_RPC = ORIGIN + "/rest/v1/rpc/acs_project_tester_unlimited"


def member(transport):
    return H.STORE.SupabasePlanStore(ORIGIN, "public", "synthetic", actor_id=ACTOR, transport=transport)


class Balance(Harness):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(os.environ, dict(
            ACS_DESIGNER_USER_IDS="*", ACS_DESIGNER_PER_ACCOUNT="3", ACS_SPEND_LEDGER_KEY=KEY,
            ACS_DESIGNER_LIMIT_SINCE="2026-12-09")))
        self.enterContext(patch.object(H.SPEND, "comparison_accounts", return_value={}))

    async def test_state_returns_remaining_and_pending_only_after_project_read(self):
        calls = []
        def api(**request):
            if request["method"] == "GET":
                return 200, b"[]"
            calls.append(request)
            if request["url"] == TESTER_RPC:
                return 200, b"false"
            return 200, b'{"used":1,"pending":1}'

        self.table = member(api)
        with patch.object(H.SERVICE, "view", side_effect=H.PlanError("PROJECT_ACCESS_DENIED", "test")):
            self.assertEqual((await call(self.middleware, {"action": "state"}))[0], 403)
        self.assertFalse(calls)
        with patch.object(H.SERVICE, "view", return_value={"ok": True, "head": None}):
            status, state = await call(self.middleware, {"action": "state"})
        self.assertEqual(status, 200)
        self.assertEqual((state["designer_remaining"], state["designer_pending"]), (1, 1))
        self.assertNotIn(KEY, str(state))
        self.assertFalse(state["designer_unlimited"])
        access, request = calls
        self.assertEqual(access["url"], TESTER_RPC)
        self.assertEqual(json.loads(access["body"]), {})
        self.assertEqual(access["timeout"], H.STORE.TRIAL_PREVIEW_TIMEOUT_S)
        self.assertEqual(access["headers"]["Authorization"], "Bearer synthetic")
        self.assertNotIn(KEY, str(access["headers"]))
        self.assertEqual(request["url"], ORIGIN + "/rest/v1/rpc/acs_server_design_usage")
        self.assertEqual(json.loads(request["body"]), {"p_key": KEY, "p_trial": H.DESIGNER.trial_admission()})
        self.assertEqual(request["timeout"], H.STORE.TRIAL_PREVIEW_TIMEOUT_S)
        self.assertEqual(request["headers"]["Authorization"], "Bearer synthetic")
        self.assertNotIn(KEY, str(request["headers"]))
        self.assertEqual(H.DESIGNER.designs_counted(self.table, ACTOR), 1)  # own pending row is not yet used
        with self.assertRaises(H.PlanError):
            H.DESIGNER.designs_counted(self.table, OTHER)
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[-1]["url"], request["url"])

    async def test_omits_totals_for_unlimited_and_disabled_accounts(self):
        api = Mock()
        store = member(api)
        for enabled, limit in ((True, None), (False, 3)):
            self.assertEqual(await H._trial_balance(store, ACTOR, enabled, limit), {})
        api.assert_not_called()

    async def test_malformed_usage_never_advertises_extra_credit(self):
        for body in ({"used": True, "pending": 0}, {"used": -1, "pending": 0},
                     {"used": 0, "pending": 1, "project_id": OTHER}, {"used": 0}):
            store = member(lambda **kw: (200, json.dumps(body).encode()))
            self.assertEqual(await H._trial_balance(store, ACTOR, True, 3), {"designer_remaining": None})
            with self.assertRaises(H.PlanError):
                H.DESIGNER.designs_counted(store, ACTOR)

    async def test_only_uninstalled_rpc_uses_legacy_member_reads(self):
        requests = []
        def api(**request):
            requests.append(request["method"])
            return (404, b'{"code":"PGRST202"}') if request["method"] == "POST" else (
                200, b'[{"state":"SUCCEEDED","session_id":"sesn_1"}]')
        store = member(api)
        self.assertEqual(await H._trial_balance(store, ACTOR, True, 3), {})
        self.assertEqual(H.DESIGNER.designs_counted(store, ACTOR), 1)
        self.assertEqual(requests, ["POST", "POST", "GET"])
        for code in (403, 404, 500):
            unavailable = Mock(return_value=(code, b"{}"))
            with self.assertRaises(H.PlanError):
                H.DESIGNER.designs_counted(member(unavailable), ACTOR)
            self.assertEqual(unavailable.call_count, 1)

    async def test_optional_balance_cannot_hold_workspace_open(self):
        release = threading.Event()
        def slow(**request):
            release.wait(5)
            return 200, b'{"used":0,"pending":0}'
        try:
            with patch.object(H.STORE, "TRIAL_PREVIEW_TIMEOUT_S", 0.02):
                result = await asyncio.wait_for(H._trial_balance(member(slow), ACTOR, True, 3), 2)
            self.assertEqual(result, {"designer_remaining": None})
        finally:
            release.set()

    async def test_truncated_balance_keeps_workspace_open_and_refuses_paid_precheck(self):
        requests = []
        def api(**request):
            if request["method"] == "GET":
                return 200, b"[]"
            requests.append(request["url"])
            raise http.client.IncompleteRead(b'{"used":0,"pending":0}')
        self.table = member(api)
        with patch.object(H.SERVICE, "view", return_value={"ok": True, "head": None}):
            status, state = await call(self.middleware, {"action": "state"})
        self.assertEqual(status, 200)
        self.assertFalse(state["designer_unlimited"])
        self.assertEqual(state["designer_daily_limit"], 3)
        self.assertIsNone(state["designer_remaining"])
        self.assertNotIn("designer_pending", state)
        with self.assertRaises(H.PlanError) as error:
            H.DESIGNER.designs_counted(self.table, ACTOR)
        self.assertEqual(error.exception.code, "STORE_UNAVAILABLE")
        self.assertEqual(requests, [TESTER_RPC] + [ORIGIN + "/rest/v1/rpc/acs_server_design_usage"] * 2)


class Cleanup(unittest.TestCase):
    def test_only_day_mode_prunes_with_a_server_key_and_no_caller_supplied_cutoff(self):
        api = Mock(return_value=(200, b'{"ok":true}'))
        store = FIN.FinisherStore(ORIGIN, "public", KEY, transport=api)
        for setting in ("", "2026-12-09", "invalid"):
            with patch.dict(os.environ, {"ACS_DESIGNER_LIMIT_SINCE": setting}):
                store.prune_trial()
        api.assert_not_called()
        with patch.dict(os.environ, {"ACS_DESIGNER_LIMIT_SINCE": "24h"}):
            store.prune_trial()
        request = api.call_args.kwargs
        self.assertEqual(request["url"], ORIGIN + "/rest/v1/rpc/acs_finisher_prune_trial")
        self.assertEqual(json.loads(request["body"]), {"p_key": KEY})
        self.assertNotIn("Authorization", request["headers"])

    def test_missing_cleanup_rpc_does_not_stop_existing_finisher(self):
        api = Mock(return_value=(404, b'{"code":"PGRST202"}'))
        store = FIN.FinisherStore(ORIGIN, "public", KEY, transport=api)
        with patch.dict(os.environ, {"ACS_DESIGNER_LIMIT_SINCE": "24h"}), \
                patch.object(store, "release_stale", return_value=0), \
                patch.object(store, "designs", return_value=[]) as listed:
            self.assertEqual(FIN.finish_once(store), {})
        listed.assert_called_once_with()
        api.assert_called_once()


if __name__ == "__main__":
    unittest.main()
