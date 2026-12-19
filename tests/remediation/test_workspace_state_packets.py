"""Cached view projections are immutable, scoped and never grant authority."""
import concurrent.futures
import unittest
from unittest.mock import patch

import acs_workspace_service as S
import test_audit_review_cache as fixture
from tools import acs_plan_review_packet as packet

ACTOR = fixture.ACTOR
PROJECT = fixture.PROJECT
MEMBER = "33333333-3333-4333-8333-333333333333"


class StatePackets(unittest.TestCase):
    def setUp(self):
        fixture.ReviewCache.setUp(self)
        self.enterContext(patch.object(S, "_packet_cache", S.OrderedDict()))
        self.build = self.enterContext(patch.object(packet, "build_review_packet", wraps=packet.build_review_packet))

    def open(self, actor=ACTOR):
        return S.view(self.store, PROJECT, actor)

    def test_snapshot_access_remains_mandatory_and_packets_are_scoped_to_actor(self):
        first = self.open()
        packet_value = dict(first["review_packet"])
        first["review_packet"]["payload_json"] = "damaged"
        first["history"].clear()
        first["authority"]["can_approve_concept"] = True
        again = self.open()
        self.assertEqual(again["review_packet"], packet_value)
        self.assertTrue(again["history"])
        self.assertFalse(again["authority"]["can_approve_concept"])
        self.assertEqual(self.build.call_count, 1)
        with self.assertRaises(S.PlanError) as refused:
            self.open(MEMBER)
        self.assertIn("ACCESS_DENIED", refused.exception.code)
        self.store._store.grant_role(PROJECT, by_actor_id=ACTOR, actor_id=MEMBER, role="editor")
        self.assertEqual(self.open(MEMBER)["review_packet"], packet_value)
        self.assertEqual(self.build.call_count, 2)
        self.store._store.grant_role(PROJECT, by_actor_id=ACTOR, actor_id=MEMBER, role="viewer")
        with self.assertRaises(S.PlanError) as denied:
            self.open(MEMBER)
        self.assertIn("ACCESS_DENIED", denied.exception.code)

    def test_no_cache_for_failed_verification_and_a_change_of_verifier_rebuilds(self):
        initial = self.open()
        def down(_model):
            raise RuntimeError("verifier unavailable")
        with patch.object(S, "existing_geometry_verifier", down):
            for _ in range(2):
                result = self.open()
                self.assertIn("VERIFICATION_UNAVAILABLE", {f["code"] for f in result["review_findings"]})
        self.assertEqual(len(S._packet_cache), 1)
        self.assertEqual(self.build.call_count, 3)
        real = S.existing_geometry_verifier
        with patch.object(S, "existing_geometry_verifier", lambda model: real(model)):
            self.assertEqual(self.open()["review_packet"], initial["review_packet"])
        self.assertEqual(self.build.call_count, 4)

    def test_concurrent_tabs_share_only_the_projection(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
            results = list(executor.map(self.open, [ACTOR] * 4))
        self.assertEqual(self.build.call_count, 1)
        self.assertEqual(len({id(r["review_packet"]) for r in results}), 4)
        self.assertTrue(all(r == results[0] for r in results))

    def test_memory_and_entry_limits_are_both_enforced(self):
        with patch.object(S, "PACKET_CACHE_BYTES", 1):
            self.open()
        self.assertEqual(len(S._packet_cache), 0)
        self.store._store.grant_role(PROJECT, by_actor_id=ACTOR, actor_id=MEMBER, role="editor")
        with patch.object(S, "PACKET_CACHE_MAX", 1):
            for actor in (ACTOR, MEMBER, ACTOR):
                self.open(actor)
                self.assertEqual(len(S._packet_cache), 1)
        self.assertEqual(self.build.call_count, 4)


if __name__ == "__main__":
    unittest.main()
