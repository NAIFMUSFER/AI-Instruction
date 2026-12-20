"""Personal trial policy on both design providers. No network or worker threads."""
import unittest
from unittest.mock import Mock, patch

import acs_designer_workspace as DW
import acs_openai_design as OD
from acs_plan_review import PlanError
from acs_supabase_plan_store import SupabasePlanStore


ACTOR = "11111111-1111-4111-8111-111111111111"
OTHER = "22222222-2222-4222-8222-222222222222"


class PilotStore(SupabasePlanStore):
    granted = True

    def is_unlimited_project_tester(self, actor_id):
        self._assert_actor(actor_id)
        return self.granted


class PilotDesignerStart(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict("os.environ", ACS_DESIGNER_USER_IDS="*", ACS_DESIGNER_PER_ACCOUNT="2"))
        self.enterContext(patch.object(DW.SPEND, "comparison_accounts", return_value={}))
        self.store = PilotStore("https://pilot.invalid", "fixture", "fixture", actor_id=ACTOR,
                                transport=Mock(side_effect=AssertionError("unexpected network")))
        self.row = {"id": "33333333-3333-4333-8333-333333333333", "project_id": OTHER,
                    "created_by": ACTOR, "resume_command": {"brief": "فيلا", "action": "design"},
                    "checkpoint": {"session_id": "oai_example"}}
        self.launch = self.enterContext(patch.object(OD, "_launch"))
        self.enterContext(patch.object(OD, "request", return_value={}))
        self.update = self.enterContext(patch.object(OD, "_update"))
        self.used = self.enterContext(patch.object(DW, "designs_counted", return_value=2))
        self.release = Mock()

    def test_verified_pilot_opens_after_two_without_spending_privileges(self):
        OD.start(self.store, self.row, None, release_worker=self.release)
        self.launch.assert_called_once()
        self.used.assert_not_called()
        self.release.assert_not_called()
        self.assertFalse(DW.unlimited(ACTOR))
        self.assertFalse(DW.SPEND.team(ACTOR))

    def test_only_explicit_grant_for_authenticated_subject_is_accepted(self):
        self.assertFalse(DW.design_trial_exempt(Mock(), ACTOR))
        with self.assertRaises(PlanError):
            DW.design_trial_exempt(self.store, OTHER)
        for value in (False, None, 1, "true"):
            self.store.granted = value
            with self.subTest(value=value), self.assertRaises(PlanError) as caught:
                OD.start(self.store, self.row, None, release_worker=self.release)
            self.assertEqual(caught.exception.code, "DESIGNER_ACCOUNT_DAILY_LIMIT")
        self.assertEqual(self.release.call_count, 4)
        self.launch.assert_not_called()
        self.update.assert_not_called()

    def test_fallback_rechecks_pilot_instead_of_trusting_job_data(self):
        for grant, limit in ((True, None), (False, 2)):
            self.store.granted = grant
            with patch.object(DW, "begin", return_value={"session_id": "backup"}) as begin:
                OD._handoff(self.store, self.row, "provider_busy", None)
                begin.assert_called_once()
                self.assertEqual(begin.call_args.kwargs["actor_id"], ACTOR)
                self.assertEqual(begin.call_args.kwargs["per_account"], limit)

    def test_preexisting_operator_exemption_needs_no_store(self):
        with patch.dict("os.environ", ACS_DESIGNER_USER_IDS=ACTOR):
            self.assertTrue(DW.design_trial_exempt(None, ACTOR))
            self.assertTrue(DW.SPEND.team(ACTOR))


if __name__ == "__main__":
    unittest.main()
