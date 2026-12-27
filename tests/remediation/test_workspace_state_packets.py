"""Cached view projections are immutable, scoped and never grant authority."""
import concurrent.futures
import copy
import unittest
from unittest.mock import patch

import acs_room_dimensions as RD
import acs_workspace_service as S
import test_audit_review_cache as fixture
from acs_plan_persisted_commands import execute_persisted_plan_command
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
        # What this plan misses was read in the description: asked about, not refused. The approval
        # itself takes a key for each line, and what a caller writes into his copy is nobody's.
        self.assertTrue(first["authority"]["can_approve_concept"])
        self.assertTrue(first["differences"])
        with self.assertRaises(S.PlanError) as unmet:
            execute_persisted_plan_command(self.store, PROJECT, {
                "action": "approve", "expected_head": S.workspace(self.store, PROJECT, ACTOR).head, "confirmed": True,
                "acknowledge_concept_only": True}, actor_id=ACTOR, verifier=S.existing_geometry_verifier)
        self.assertEqual(unmet.exception.code, "UNMET_ACKNOWLEDGEMENT_REQUIRED")
        lines = copy.deepcopy(first["differences"])
        first["differences"].clear()
        first["authority"]["can_approve_concept"] = False
        again = self.open()
        self.assertEqual(again["review_packet"], packet_value)
        self.assertTrue(again["history"])
        self.assertTrue(again["authority"]["can_approve_concept"])
        self.assertEqual(again["differences"], lines)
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
        self.assertEqual(self.reviews, [self.rid])
        self.assertEqual(len({id(r["room_sizes"]) for r in results}), 4)
        self.assertEqual(len({id(r["review_packet"]) for r in results}), 4)
        self.assertTrue(all(r == results[0] for r in results))

    def test_cached_sizes_are_detached_and_actor_scoped(self):
        with patch.object(RD, "view", wraps=RD.view) as measure:
            opened = self.open()
            expected = copy.deepcopy(opened["room_sizes"])
            self.assertTrue(expected["clear"])
            opened["room_sizes"]["clear"].clear()
            self.assertEqual(self.open()["room_sizes"], expected)
            self.assertEqual(measure.call_count, 1)
            self.store._store.grant_role(PROJECT, by_actor_id=ACTOR, actor_id=MEMBER, role="editor")
            self.assertEqual(self.open(MEMBER)["room_sizes"], expected)
            self.assertEqual(measure.call_count, 2)

    def test_warm_entries_do_not_take_cold_build_locks(self):
        expected = self.open()
        # Simulate an occupied stripe. A warm entry should use neither lock.
        with patch.object(S, "_packet_builders", (None,)), patch.object(S, "_review_builders", (None,)):
            self.assertEqual(self.open(), expected)

    def test_optional_measurement_failure_is_retried(self):
        with patch.object(RD, "view", side_effect=RuntimeError("temporary error")):
            self.assertIsNone(self.open()["room_sizes"])
        with patch.object(RD, "view", return_value={"clear": {}}):
            self.assertEqual(self.open()["room_sizes"], {"clear": {}})
        self.assertEqual(len(S._packet_cache), 0)
        self.assertTrue(self.open()["room_sizes"]["clear"])

    def test_size_bytes_are_billed_against_the_packet_limit(self):
        view = RD.view
        with patch.object(RD, "view", side_effect=lambda model: dict(view(model), metadata="x" * 500000)), \
                patch.object(S, "PACKET_CACHE_BYTES", 500000):
            self.assertLess(len(self.open()["review_packet"]["payload_json"]), 100000)
        self.assertEqual(len(S._packet_cache), 0)

    def test_read_only_wall_pass_compares_complete_inputs_and_expires(self):
        model = {"floors": {"g": {"rooms": [{"id": "r", "rect": [0, 0, 4, 5]}]}}}
        with patch.object(RD, "_classify_walls", wraps=RD._classify_walls) as classify:
            with RD.read_only_wall_pass():
                walls = RD.floor_walls(model, "g")
                expected = copy.deepcopy(walls)
                walls["r"].clear()
                self.assertEqual(RD.floor_walls(copy.deepcopy(model), "g"), expected)
                self.assertEqual(classify.call_count, 1)
                RD.floor_walls(model, "g", {"template": "g"})
                model["floors"]["g"]["rooms"][0]["rect"][2] += 2
                RD.floor_walls(model, "g")
                self.assertEqual(classify.call_count, 3)
            RD.floor_walls(model, "g")
            self.assertEqual(classify.call_count, 4)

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
