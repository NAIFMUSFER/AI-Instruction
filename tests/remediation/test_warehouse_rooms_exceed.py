#!/usr/bin/env python3
"""FB-07 (D3-16): a warehouse whose confirmed rooms are larger than the building is refused
for free, before any paid step, with the rooms named.

Before, the quick path sent the layout request (paid), then warehouse_soft_area_fit refused
with an English INFEASIBLE_HARD_PROGRAM, and the job showed «تعذّر إكمال التوليد.» with no
reason. Now warehouse_requirements_preflight sees the sum of the confirmed «أقل مساحة
للاستخدام» rows (the largest per use, as fit_soft_area holds them) above the building target,
generate_plan_candidate raises WAREHOUSE_ROOMS_EXCEED_BUILDING before the provider is called,
and the message names each room, their total, the building area and what to change. ACS does
not shrink a confirmed room by itself (owner rule: never drop a stated requirement silently).

Run: ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_warehouse_rooms_exceed.py
"""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "remediation"))

import acs_plan_bridge  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402
from warehouse_program_feasibility import hard_room_minima, warehouse_requirements_preflight  # noqa: E402

BRIEF = "مستودع لوجستي على أرض 50 × 100 م، مساحة المبنى 2000 م²."


def rows(target=2000, rooms=(("storage", 1500), ("receiving", 400), ("office", 200)), site=True):
    out = [{"metric": "building_target_area_m2", "expected": target}]
    if site:
        out += [{"metric": "site_width_m", "expected": 50}, {"metric": "site_depth_m", "expected": 100},
                {"metric": "level_count", "expected": 1}]
    out += [{"metric": "min_space_area_by_role_m2", "role": role, "expected": area} for role, area in rooms]
    return out


class Preflight(unittest.TestCase):
    def test_rooms_over_the_building_are_refused_with_their_numbers(self):
        result = warehouse_requirements_preflight(rows())
        self.assertEqual(result["status"], "INFEASIBLE_HARD_PROGRAM")
        self.assertFalse(result["may_generate_layout"])
        self.assertEqual(result["building_target_m2"], 2000)
        self.assertAlmostEqual(result["hard_indoor_area_m2"], 2100)
        self.assertEqual(sorted(result["rooms"]), [("office", 200.0), ("receiving", 400.0), ("storage", 1500.0)])

    def test_checked_without_the_site_too(self):
        # The rooms against the building need no site: the job refused this after paying before.
        self.assertEqual(warehouse_requirements_preflight(rows(site=False))["status"], "INFEASIBLE_HARD_PROGRAM")

    def test_rooms_that_fit_exactly_pass(self):
        result = warehouse_requirements_preflight(rows(rooms=(("storage", 1400), ("receiving", 400), ("office", 200))))
        self.assertEqual(result["status"], "FEASIBLE_FOR_LAYOUT_PREFLIGHT")
        self.assertTrue(result["may_generate_layout"])

    def test_one_use_counts_once_at_its_largest(self):
        # fit_soft_area holds the largest minimum of a use, not their sum.
        two = rows(rooms=(("storage", 1500), ("Storage", 1000), ("office", 200)))
        self.assertEqual(sorted(hard_room_minima(two)), [("office", 200.0), ("storage", 1500.0)])
        self.assertTrue(warehouse_requirements_preflight(two)["may_generate_layout"])

    def test_no_target_or_no_rooms_is_not_refused(self):
        self.assertTrue(warehouse_requirements_preflight(rows(target=None, site=False))["may_generate_layout"])
        self.assertTrue(warehouse_requirements_preflight(rows(rooms=()))["may_generate_layout"])
        bad = rows(rooms=(("storage", True), ("", 5000), ("office", float("nan"))))
        self.assertTrue(warehouse_requirements_preflight(bad)["may_generate_layout"])


class QuickPath(unittest.TestCase):
    def test_refused_before_any_provider_call_with_the_rooms_named(self):
        with patch.object(acs_plan_bridge, "generate_candidate",
                          side_effect=AssertionError("a paid request was sent")) as sent:
            with self.assertRaises(PlanError) as caught:
                S.generate_plan_candidate(BRIEF, rows(), {"id": "A"}, 12, building_type="warehouse")
        self.assertEqual(sent.call_count, 0)
        self.assertEqual(caught.exception.code, "WAREHOUSE_ROOMS_EXCEED_BUILDING")
        text = str(caught.exception)
        for words in ("مخزن 1500 م²", "منطقة الاستلام 400 م²", "مكتب 200 م²", "2100 م²", "2000 م²",
                      "قلّل مساحة غرفة", "لم يُرسل أي طلب مدفوع"):
            self.assertIn(words, text)
        self.assertNotRegex(text.replace("ACS", ""), r"[A-Za-z]{3,}", "the owner reads Arabic, not role ids")

    def test_owner_words_for_a_use_are_kept(self):
        message = S.rooms_exceed_message({"rooms": [("غرفة تبريد", 300.5), ("cold_x", 2)],
                                          "hard_indoor_area_m2": 302.5, "building_target_m2": 300})
        self.assertIn("غرفة تبريد 300.5 م²", message)
        self.assertIn("«cold_x» 2 م²", message)


class JobText(unittest.TestCase):
    def test_every_warehouse_refusal_has_arabic_words(self):
        for code in ("WAREHOUSE_ROOMS_EXCEED_BUILDING", "INFEASIBLE_HARD_PROGRAM",
                     "WAREHOUSE_BUILDABLE_ENVELOPE_NOT_VERIFIED", "WAREHOUSE_BUILDING_TARGET_INFEASIBLE"):
            text = S.geometry_failure_message(code)
            self.assertTrue(text and "؀" <= text[0] <= "ۿ", code)
            self.assertNotIn("تعذّر إكمال التوليد", text)


class PageParity(unittest.TestCase):
    def test_the_page_refuses_the_same_rooms_at_step_one(self):
        script = (
            "import {warehouseRequirementsPreflight as p} from './public/app/core/brief-program.mjs';"
            "const cases=JSON.parse(process.argv[1]);"
            "console.log(JSON.stringify(cases.map(c=>{const r=p(c);return [r.status,r.hard_indoor_area_m2??null];})));")
        cases = [rows(), rows(site=False), rows(rooms=(("storage", 1400), ("receiving", 400), ("office", 200))),
                 rows(rooms=(("storage", 1500), ("Storage", 1000), ("office", 200))), rows(rooms=())]
        out = subprocess.run(["node", "--input-type=module", "-e", script, json.dumps(cases)], cwd=ROOT,
                             capture_output=True, text=True, check=True, env={**os.environ, "NODE_NO_WARNINGS": "1"})
        page = json.loads(out.stdout)
        for case, (status, hard) in zip(cases, page):
            server = warehouse_requirements_preflight(case)
            self.assertEqual(status, server["status"])
            if hard is not None:
                self.assertAlmostEqual(hard, server["hard_indoor_area_m2"])


if __name__ == "__main__":
    unittest.main()
