"""Review fixes for engine paths no shipped screen reaches yet (latent or
console-only), each checked on the Python side; the JS twins are checked in the
phase suites named beside each case.

Offline: no network, no paid calls.
Run: python3 tests/remediation/test_review_latent_engine.py
"""
from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import acs_distance as DIST  # noqa: E402
import acs_egress as EG  # noqa: E402
import acs_navigation as NAV  # noqa: E402
import acs_relations as REL  # noqa: E402
import acs_rules as RU  # noqa: E402

# The small office the phase-2 rule suite uses (tests/phase2/test_rules.js LONG).
LONG = {"meta": {"type": "office"}, "site": {"w": 60, "d": 20}, "wall_h": 3, "wall_t": 0.2,
        "floor_height": 3.2, "levels": [{"index": 0, "template": "g"}],
        "floors": {"g": {"rooms": [
            {"id": "r1", "rect": [0, 0, 4, 4], "doors": [{"edge": "E", "offset": 2, "width": 0.9}]},
            {"id": "hall", "rect": [4, 0, 24, 4], "doors": [{"edge": "W", "offset": 2, "width": 0.9},
                                                            {"edge": "E", "offset": 2, "width": 0.9}]},
            {"id": "r2", "rect": [28, 0, 4, 4], "doors": [{"edge": "W", "offset": 2, "width": 0.9}]}]}}}


def subject(b, sid):
    rels = REL.build_relationships(b, "bld_0")
    return RU.resolve_subject(b, rels, sid, "bld_0", nav=NAV, egress=EG, distance=DIST)


class RuleInputUnit(unittest.TestCase):
    """Review 55 (JS twin: tests/phase2/test_rules.js §30)."""

    def _door(self, width):
        b = copy.deepcopy(LONG)
        b["floors"]["g"]["rooms"][0]["doors"][0]["clear_width_m"] = width
        return subject(b, "DOOR:bld_0.g.r1.door_0")

    def test_declared_unit_does_not_relabel_the_value(self):
        rs, rule = RU.rule_by_id("TEST_ONLY.NUMERIC_MIN_001", None)
        rule = copy.deepcopy(rule)
        rule["inputs"][0]["unit"] = "mm"
        res = RU.evaluate_rule(rule, self._door(0.95), {"evaluated_at": "T0"}, None, None)
        self.assertEqual(res["status"], "PASS", res.get("reason"))
        self.assertEqual((res["actual"]["display_value"], res["actual"]["display_unit"]), (950, "mm"))
        self.assertEqual(res["inputs"]["door.clear_width"]["unit"], "m")

    def test_shipped_rule_unchanged(self):
        rs, rule = RU.rule_by_id("TEST_ONLY.NUMERIC_MIN_001", None)
        res = RU.evaluate_rule(rule, self._door(0.85), {"evaluated_at": "T0"}, rs, None)
        self.assertEqual(res["status"], "FAIL")


if __name__ == "__main__":
    unittest.main(verbosity=1)
