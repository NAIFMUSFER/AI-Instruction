"""A confirmed room count the plan misses, and the WCs a warehouse holds.

FE-2 (engineer review 2026-12-08): a warehouse brief confirmed «دورات المياه: 2».
The generated plan drew two WCs, «دورة مياه 1» and «دورة مياه 2», with role
'staff': the industrial room vocabulary the generator is given has no WC role
(acs_understand.SCHEMA_INDUSTRIAL). The review counted rooms by their role alone,
found no 'bathroom', and blocked with REQUIREMENT_MISMATCH and no words at all.

Now:
- a room whose role names no kind of its own ('', 'other'... and, for WCs, 'staff')
  counts as the kind its own name says, as the brief check counts it
  (acs_brief_check.in_family); a 'staff' room of any other name stays uncounted;
- every REQUIREMENT_MISMATCH says what was asked and what the plan holds.

Offline: no network, no paid calls.
Run: PYTHONPATH=. python3 tests/remediation/test_requirement_mismatch_words.py
"""
import copy
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

import acs_brief_check as BC  # noqa: E402
from acs_plan_review import _program  # noqa: E402
import acs_workspace_service as WS  # noqa: E402

BRIEF = "مستودع فيه مكتب ومصلى وغرفة حارس ودورتا مياه"


def room(rid, role, name, rect):
    return {"id": rid, "role": role, "name": name, "rect": rect}


def warehouse():
    """The QA warehouse's ground floor (wh-state.json, room ids and names as drawn)."""
    return {
        "meta": {"type": "warehouse", "units": "m"},
        "site": {"w": 60.0, "d": 70.0}, "floor_height": 8.0, "wall_h": 7.5, "wall_t": 0.2,
        "levels": [{"id": "L0", "index": 0, "template": "ground", "elevation": 0.0}],
        "floors": {"ground": {"name": "الدور الأرضي", "rooms": [
            room("storage_hall", "storage", "صالة التخزين", [0.0, 0.0, 40.0, 37.5]),
            room("truck_docks", "crossdock", "أرصفة الشاحنات", [40.0, 0.0, 16.0, 16.0]),
            room("office", "office", "مكتب", [0.0, 37.5, 6.0, 5.0]),
            room("prayer_room", "staff", "مصلى", [6.0, 37.5, 8.0, 6.5]),
            room("bathroom_1", "staff", "دورة مياه 1", [14.0, 53.5, 4.0, 6.5]),
            room("bathroom_2", "staff", "دورة مياه 2", [18.0, 53.5, 4.0, 6.5]),
            room("guard_room", "staff", "غرفة الحارس", [22.0, 53.5, 4.0, 6.5]),
        ]}},
    }


def count_row(role, expected, rid="brief-5", **extra):
    return dict({"id": rid, "metric": "room_count", "role": role, "expected": expected,
                 "source": "inferred", "confirmed": True,
                 "evidence": "دورات المياه (bathroom): %d" % expected}, **extra)


class TheWarehouseWCs(unittest.TestCase):
    def test_the_two_staff_wcs_are_the_two_wcs_asked_for(self):
        self.assertEqual(_program(warehouse(), BRIEF, [count_row("bathroom", 2)]), [])
        print("PASS: «دورة مياه 1/2» drawn as role 'staff' are the brief's two WCs")

    def test_a_third_wc_asked_for_is_told_in_words(self):
        issues = _program(warehouse(), BRIEF, [count_row("bathroom", 3)])
        self.assertEqual([(i["code"], i["requirement_id"]) for i in issues], [("REQUIREMENT_MISMATCH", "brief-5")])
        self.assertEqual(issues[0]["message"],
                         "عدد الحمامات ودورات المياه: المتطلب المؤكد 3، وفي التصميم 2.")
        print("PASS: one WC short reads «المتطلب المؤكد 3، وفي التصميم 2»")

    def test_a_staff_room_of_another_name_is_not_a_wc(self):
        model = warehouse()
        rooms = model["floors"]["ground"]["rooms"]
        rooms[:] = [r for r in rooms if r["id"] != "bathroom_2"]
        issues = _program(model, BRIEF, [count_row("bathroom", 2)])
        self.assertEqual(issues[0]["message"], "عدد الحمامات ودورات المياه: المتطلب المؤكد 2، وفي التصميم 1.")
        self.assertFalse(BC.in_family(next(r for r in rooms if r["id"] == "guard_room"), "bathroom"))
        self.assertFalse(BC.in_family(room("x", "staff", "مكتب المشرف", [0, 0, 3, 3]), "office"),
                         "only a WC is read from a 'staff' room's name")
        self.assertEqual(_program(model, BRIEF, [count_row("office", 1, rid="o")]), [])
        print("PASS: the guard room and a 'staff' office stay what their role says")

    def test_a_role_of_its_own_still_decides(self):
        model = warehouse()
        model["floors"]["ground"]["rooms"].append(room("corridor_wc", "corridor", "ممر دورات المياه", [26.0, 53.5, 4.0, 2.0]))
        self.assertEqual(_program(model, BRIEF, [count_row("bathroom", 2)]), [])
        print("PASS: «ممر دورات المياه» is a corridor, not a third WC")

    def test_a_nameless_room_named_as_two_kinds_counts_as_neither(self):
        model = warehouse()
        model["floors"]["ground"]["rooms"].append(room("mixed", "other", "حمام غرفة النوم", [26.0, 53.5, 3.0, 2.0]))
        self.assertEqual(_program(model, BRIEF, [count_row("bathroom", 2)]), [])
        model["floors"]["ground"]["rooms"].append(room("plain", "other", "حمام", [29.0, 53.5, 2.0, 2.0]))
        issues = _program(model, BRIEF, [count_row("bathroom", 2)])
        self.assertEqual(issues[0]["message"], "عدد الحمامات ودورات المياه: المتطلب المؤكد 2، وفي التصميم 3.")
        print("PASS: a room with no role of its own counts by its name, once")

    def test_the_count_follows_every_storey_of_a_shared_template(self):
        model = warehouse()
        model["levels"].append({"id": "L1", "index": 1, "template": "ground", "elevation": 8.0})
        self.assertEqual(_program(model, BRIEF, [count_row("bathroom", 4)]), [])
        scoped = _program(model, BRIEF, [count_row("bathroom", 2, template="ground")])
        self.assertEqual(scoped[0]["message"],
                         "عدد الحمامات ودورات المياه في «الدور الأرضي»: المتطلب المؤكد 2، وفي التصميم 4.")
        print("PASS: two storeys of one template hold four WCs")


class EveryMismatchHasWords(unittest.TestCase):
    def test_other_metrics_say_what_was_asked(self):
        model = warehouse()
        cases = (
            ({"metric": "level_count", "expected": 2}, "عدد الأدوار: المتطلب المؤكد 2، وفي التصميم 1."),
            ({"metric": "room_count", "role": "kitchen", "expected": 1},
             "عدد المطابخ: المتطلب المؤكد 1، وفي التصميم 0."),
            ({"metric": "room_count", "role": "crossdock", "expected": 2},
             "عدد فراغات الاستخدام «أرصفة الشاحنات»: المتطلب المؤكد 2، وفي التصميم 1."),
            ({"metric": "room_count", "role": "qc", "expected": 1},
             "عدد فراغات الاستخدام من النوع المطلوب: المتطلب المؤكد 1، وفي التصميم 0."),
            ({"metric": "min_space_area_by_role_m2", "role": "office", "expected": 40},
             "أقل مساحة للاستخدام «المكتب»: المتطلب المؤكد 40 م² على الأقل، وفي التصميم 30 م²."),
            ({"metric": "room_count", "expected": 9, "source": "requested", "evidence": "مستودع"},
             "عدد فراغات الاستخدام: طلبتَ 9، وفي التصميم 7."),
        )
        for extra, words in cases:
            row = dict({"id": "r", "source": "inferred", "confirmed": True, "evidence": "x"}, **extra)
            with self.subTest(row=row):
                issues = [i for i in _program(model, BRIEF, [row]) if i["code"] == "REQUIREMENT_MISMATCH"]
                self.assertEqual([i.get("message") for i in issues], [words])
        print("PASS: a missed floor count, room count or area says both numbers, never a role id")

    def test_the_review_keeps_the_remedy_for_a_plot_or_floor_count(self):
        row = {"id": "levels", "metric": "level_count", "expected": 2, "source": "requested"}
        remedy = WS.mismatch_message(warehouse(), row, "REQUIREMENT_MISMATCH")
        self.assertIn("صحّح التصميم أو غيّر طلبك", remedy)
        issues = [{"code": "REQUIREMENT_MISMATCH", "requirement_id": "levels", "message": "عدد الأدوار"},
                  {"code": "REQUIREMENT_MISMATCH", "requirement_id": "rooms", "message": "عدد الغرف"},
                  {"code": "OTHER", "message": "ملاحظة"}]
        findings = WS._finding_rows(warehouse(), issues, {"levels": row})
        self.assertEqual([f["message"] for f in findings], [remedy, "عدد الغرف", "ملاحظة"])

    def test_beside_a_west_street_the_message_names_the_side_that_differs(self):
        # «عرض الأرض» is the side along the street: 50 m north to south here, and 80 m deep.
        model = warehouse()
        model["site"] = {"w": 75.0, "d": 50.0, "streets": ["W"]}
        width, depth = ({"id": m, "metric": m, "expected": v, "source": "requested"}
                        for m, v in (("site_width_m", 50), ("site_depth_m", 80)))
        self.assertEqual(WS.designed_value(model, "site_width_m", width), 50)
        self.assertIn("طلبتَ 80 م، وفي التصميم 75 م", WS.mismatch_message(model, depth, "REQUIREMENT_MISMATCH"))

    def test_a_job_card_decodes_the_revision_once_and_keeps_all_findings(self):
        class Revision:
            requirements_json = "[]"
            brief = BRIEF
            reads = 0

            @property
            def model(self):
                self.reads += 1
                return warehouse()

        revision = Revision()
        issues = [{"code": "OTHER", "message": "ملاحظة %d" % i} for i in range(20)]
        report = {"issues": issues + [issues[0]]}
        self.assertEqual(WS.blocking_list(revision, report, every=True), issues)
        self.assertEqual(revision.reads, 1)
        self.assertEqual(WS.blocking_list(revision, report), WS.shown_blocking(issues))
        self.assertEqual(revision.reads, 2)


if __name__ == "__main__":
    unittest.main(verbosity=1)
