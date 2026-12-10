"""Reading slips the 182-brief study corpus found (study corpus PR #437, 2026-12-10).

The corpus (tests/remediation/fixtures/study_182) marked what the brief reader got
wrong as «UNPLANNED»; each slip fixed here is held by the corpus too, and these
cases keep the reading in plain view:

- an area that is not one room's («فيلا دورين بمسطح 362 م²»، «مستشفى عام 48,640 م²»،
  «فيلا مساحتها 850 م²»، «سطح أخضر 3,680 م²»، «34 وحدة من 26 إلى 44 م²») is a row of
  its own (stated_other_area_m2), told back as not checked yet and never compared
  with a room that happens to share a word with it; a plot's area stays the plot's
  and a room's area in the list stays the room's.
"""
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import acs_brief_check as B  # noqa: E402
from acs_requirement_metrics import BRIEF_CHECKED, METRICS  # noqa: E402


def rows(brief, metric):
    return [r for r in B.extract(brief) if r["metric"] == metric]


def told(brief):
    return [(r["of"], r["expected"], r["label"]) for r in rows(brief, B.OTHER_AREA)]


class OtherAreas(unittest.TestCase):
    def test_the_metric_is_registered_and_never_blocks(self):
        self.assertIn(B.OTHER_AREA, B.METRICS)
        self.assertIn(B.OTHER_AREA, BRIEF_CHECKED)
        self.assertEqual(METRICS[B.OTHER_AREA]["measurement"], "not_checked_yet")
        self.assertNotIn(B.OTHER_AREA, B.ACCEPTABLE)

    def test_the_building_floor_area(self):
        for brief, value in (("فيلا دورين بمسطح 362 م² فيها مجلس ضيوف 5 × 6 م", 362),
                             ("فيلا دورين وملحق سطح، مسطحات البناء 382 م²: مجلس ضيوف 5.9 × 4.5 م", 382),
                             ("فيلا على أرض 350 م² ومسطح البناء 469 م²: مدخل واسع", 469),
                             ("مبنى حكومي على أرض 3,500 م² ومسطح بناء حوالي 4,800 م²: قبو و3 أدوار", 4800)):
            self.assertEqual(told(brief), [("building", value, "مسطح البناء")], brief)
            self.assertEqual(rows(brief, "stated_room_area_m2"), [], brief)

    def test_the_whole_projects_area_in_the_opening(self):
        for brief, value in (("مستشفى عام 48,640 م² فيه 411 سرير", 48640),
                             ("فيلا مساحتها 850 م² على محور وسطي", 850),
                             ("تشطيب مكتب شركة إنتاج في الرياض 301 م² من ثلاث وحدات", 301),
                             ("روضة أطفال 15 فصل لحوالي 450 طفل بمساحة 7,003 م²: ثلاث أفنية", 7003),
                             ("شقق مخدومة للإيجار، حوالي 5 أدوار ومساحة حوالي 1,100 م²: 34 وحدة", 1100),
                             ("فندق في المدينة المنورة فيه 108 غرفة على مساحة 1,195 م²، وبهو", 1195),
                             ("مصانع جاهزة: 72 مصنع على حوالي 88,000 م²، كل وحدة فيها صالة إنتاج", 88000)):
            self.assertEqual(told(brief), [("whole", value, "المساحة الإجمالية")], brief)
            self.assertEqual(rows(brief, "stated_room_area_m2"), [], brief)

    def test_a_planted_surface_and_a_range(self):
        self.assertEqual(told("مصنع: صالة إنتاج، وسطح أخضر 3,680 م²، وواجهة"),
                         [("surface", 3680, "مساحة «سطح أخضر»")])
        row = rows("شقق: 34 وحدة من 26 إلى 44 م²، ومكتب خدمات", B.OTHER_AREA)[0]
        self.assertEqual((row["of"], row["low"], row["expected"], row["label"]), ("range", 26, 44, "مساحة «34 وحدة»"))
        self.assertEqual(row["shown"], "من 26 إلى 44 م² — غير مفحوصة بعد")

    def test_a_plot_and_a_rooms_area_stay_as_they_were(self):
        self.assertEqual(told("فيلا دور واحد على أرض 400 م² فيها مجلسين"), [])
        self.assertEqual(rows("فيلا دور واحد على أرض 400 م² فيها مجلسين", "stated_room_area_m2"), [])
        brief = "ورشة سيارات 12.2 × 18.3 م: صالة ورشة 154 م² ومخزن قطع 74 م² ومكتب"
        self.assertEqual(told(brief), [])
        self.assertEqual(sorted(r["expected"] for r in rows(brief, "stated_room_area_m2")), [74, 154])
        # In the opening, what the building holds is a room: «فيها مجلس 30 م²».
        self.assertEqual(told("فيلا دورين فيها مجلس 30 م² وصالة"), [])
        self.assertEqual([r["expected"] for r in rows("فيلا دورين فيها مجلس 30 م² وصالة", "stated_room_area_m2")], [30])
        # A total said per floor is not a building's area; it is left as before.
        self.assertEqual(told("فيلا 200 م² لكل دور"), [])

    def test_the_review_tells_it_without_blocking(self):
        brief = "مستشفى عام 48,640 م²"
        model = {"site": {"w": 20, "d": 20}, "levels": [{"id": "L0", "index": 0, "template": "g"}],
                 "floors": {"g": {"rooms": [{"id": "r", "name": "مستشفى عام", "role": "office", "rect": [1, 1, 5, 5]}]}}}
        blocking, advisory = B.check(model, B.extract(brief), brief)
        self.assertEqual(blocking, [])
        notes = [a["message"] for a in advisory if a["code"] == "BRIEF_NOT_COMPARED"]
        self.assertEqual(notes, ["المساحة الإجمالية: ذكرتَ 48640 م²، ولم يحدد الوصف أهي مساحة الأرض أم مسطح البناء، "
                                 "ولا يقارنها ACS بالتصميم بعد؛ راجعها مع المصمم. هذه ملاحظة لا تمنع الاعتماد."])


if __name__ == "__main__":
    unittest.main()
