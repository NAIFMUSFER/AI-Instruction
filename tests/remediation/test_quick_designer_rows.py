"""FB-06 (D1-03): the quick path holds the brief's numbers as the designer's path does.

Before, the same villa brief held eleven rows on the designer's path
(acs_agent_designer.requirements_for) and only the majlis size on the quick path
(acs_workspace_service.stated_rows): «مسبح 8 × 4 م»، «غرفة نوم رئيسية بمساحة 24 م²»،
«ومواقف لسيارتين»، «وغرفة خادمة»، a warehouse's «بارتفاع صافٍ 10 م» and «4 أبواب تحميل» were
read and never checked, so a quick plan without them passed the review. Owner rule: the same
checks on every path. A value the page sends for the same thing (a room count by role, the
dock count, the plot's size, setbacks or parking count) is the owner's latest word and is
kept alone; a plan read from a file and a confirmed floor program are drawn as they are.

Run: ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_quick_designer_rows.py
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "remediation"))

import acs_agent_designer as D  # noqa: E402
import acs_brief_check as BC  # noqa: E402
import acs_workspace_service as S  # noqa: E402

VILLA = ("فيلا من دورين على أرض 20 × 30 م. مجلس رجال 5.75 × 5.50 م، وغرفة نوم رئيسية بمساحة 24 م²، "
         "وأربع غرف نوم وثلاثة حمامات وغرفة خادمة. مسبح 8 × 4 م، ومواقف لسيارتين، والارتداد الأمامي 6 م.")
WAREHOUSE = "مستودع على أرض 50 × 80 م بارتفاع صافٍ 10 م و4 أبواب تحميل، ومكتب 5 × 4 م."
APARTMENTS = ("عمارة سكنية ثلاثة أدوار على أرض 20 × 25 م، شقتان في كل دور، كل شقة: صالة 5 × 4 م، "
              "ثلاث غرف نوم. درج مشترك ومصعد، ومواقف لست سيارات.")
# Held another way on the quick path: the storey count is the levels field's (level_count,
# with its cap in cap_rows), never a second row read beside it.
ELSEWHERE = {"level_count"}


def key(row):
    return row.get("metric"), row.get("key") or row.get("family") or row.get("label"), row.get("expected")


def quick(brief, requirements=(), **extra):
    return S.stated_rows(dict({"brief": brief, "requirements": list(requirements)}, **extra))


class EveryDesignerRowIsHeld(unittest.TestCase):
    def test_the_quick_path_holds_each_row_the_designer_holds(self):
        for brief in (VILLA, WAREHOUSE, APARTMENTS):
            with self.subTest(brief=brief[:30]):
                held = {key(r) for r in quick(brief)}
                for row in D.requirements_for(None, (), brief):
                    if row["metric"] in ELSEWHERE:
                        continue
                    self.assertIn(key(row), held, "the quick path drops «%s» (%s)" % (row.get("shown"), row["metric"]))
        print("PASS: every row the designer's path holds is held on the quick path")

    def test_the_rows_named_in_the_finding(self):
        rows = {(r["metric"], r.get("key") or r.get("family")): r for r in quick(VILLA)}
        self.assertEqual(rows[("stated_pool_size_m", None)]["sides"], [8.0, 4.0])
        self.assertEqual(rows[("stated_parking_count", None)]["expected"], 2)
        self.assertIn(("stated_space_present", "maid_room"), rows)
        self.assertTrue(any(m == "stated_room_area_m2" for m, _ in rows))
        rows = {r["metric"]: r for r in quick(WAREHOUSE)}
        self.assertEqual(rows["stated_clear_height_m"]["expected"], 10.0)
        self.assertEqual(rows["stated_dock_count"]["expected"], 4)
        print("PASS: pool size, parking count, maid room, room area, clear height and docks are rows")


class WhatThePageSendsIsKept(unittest.TestCase):
    def test_a_page_value_is_not_doubled(self):
        page = [{"id": "villa-room_count-bedroom", "metric": "room_count", "role": "bedroom", "expected": 5,
                 "source": "inferred", "confirmed": True},
                {"id": "villa-room_count-bathroom", "metric": "room_count", "role": "bathroom", "expected": 3,
                 "source": "inferred", "confirmed": True}]
        plot = {"streets": ["S"], "setbacks_m": {"S": 6}, "parking": {"placement": "front_setback", "count": 3}}
        metrics = [(r["metric"], r.get("family")) for r in quick(VILLA, page, plot=plot)]
        for absent in (("stated_room_count", "bedroom"), ("stated_room_count", "bathroom"),
                       ("stated_parking_count", None), ("stated_setback_m", None), ("stated_plot_m", None)):
            self.assertNotIn(absent, metrics, "the page's own value is kept alone")
        self.assertIn(("stated_pool_size_m", None), metrics)
        docks = [{"id": "brief-dock_count", "metric": "dock_count", "expected": 6, "source": "requested", "confirmed": True}]
        self.assertNotIn("stated_dock_count", [r["metric"] for r in quick(WAREHOUSE, docks)])
        print("PASS: a room count, the plot, its setbacks and parking, and the docks the page sends are not doubled")

    def test_a_read_plan_and_a_confirmed_program_are_drawn_as_they_are(self):
        for extra in ({"source_id": "plan:read"}, {"program": {"levels": []}}):
            with self.subTest(extra=extra):
                rows = quick(VILLA, **extra)
                self.assertFalse([r for r in rows if r["metric"] in S.DESIGNER_METRICS])
        print("PASS: a plan read from a file and a confirmed floor program get none of them")

    def test_ids_the_page_used_are_not_taken_twice(self):
        page = [{"id": "brief-pool-size", "metric": "unit_count", "expected": 1, "source": "inferred", "confirmed": True}]
        ids = [r["id"] for r in quick(VILLA, page)]
        self.assertEqual(len(ids), len(set(ids)))
        print("PASS: every row keeps its own id")


class TheReviewHoldsThem(unittest.TestCase):
    def test_a_quick_plan_without_the_stated_pool_and_parking_is_blocked(self):
        import acs_residential_layout as RL
        import test_residential_layout_fallback as TF
        brief = "عمارة دورين، كل دور شقتين. جهة الشارع: جنوب"
        building = RL.propose(brief, TF.program())
        said = brief + "\nمسبح 8 × 4 م، ومواقف لثلاث سيارات"
        before, _ = BC.check(building, TF.program(), said)
        self.assertEqual(before, [], "the page's rows alone held neither")
        blocking, _ = BC.check(building, quick(said, TF.program()), said)
        text = " ".join(i.get("message") or "" for i in blocking)
        self.assertIn("المسبح: طلبتَ 8 × 4 م", text)
        self.assertIn("المواقف: طلبتَ 3", text)
        print("PASS: the review blocks a quick plan that leaves out the stated pool and parking, in his words")


if __name__ == "__main__":
    unittest.main()
