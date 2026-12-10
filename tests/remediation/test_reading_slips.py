"""Reading slips the 182-brief study corpus found (study corpus PR #437, 2026-12-10).

The corpus (tests/remediation/fixtures/study_182) marked what the brief reader got
wrong as «UNPLANNED»; each slip fixed here is held by the corpus too, and these
cases keep the reading in plain view:

- an area that is not one room's («فيلا دورين بمسطح 362 م²»، «مستشفى عام 48,640 م²»،
  «فيلا مساحتها 850 م²»، «سطح أخضر 3,680 م²»، «34 وحدة من 26 إلى 44 م²») is a row of
  its own (stated_other_area_m2), told back as not checked yet and never compared
  with a room that happens to share a word with it; a plot's area stays the plot's
  and a room's area in the list stays the room's.
- the floor count is read where the brief says it in other words: «برج سكني 46 دور»
  (eleven and up take the singular), «أرضي و7 أدوار» (eight), «أرضي ودور ثانٍ» (two),
  «دورين عيادات ودور مكاتب» (three), «المبنى 14.4 × 13.4 م ودورين», a decimal before
  «دور واحد»; a double-height room («بارتفاع دورين»), a step («كل ثلاث أدوار») and
  floors added above others («ودورين علويين») are not the building's floors.
  brief-program.mjs reads them alike (test_saudi_words_parity.mjs).
- a size goes to the room it is said with: «حمام عائلي 3.5 × 2.5 م» and «4 حمامات كل حمام
  2.5 × 2.5 م» are bathrooms; «صالة عائلية ودرج 4.1 × 3.4 م» is the stair's size, not the
  living room's, and «مطبخ وطاولة خدمة وغسيل 2.2 × 1.8 م» the laundry's; who a room seats
  («لـ8 أشخاص») is no size; «مسبح (استراحة صغيرة) مقاسها 10.4 × 8.3 م» is the building's.
  The page reads them alike (test_saudi_words_parity.mjs).
- a town house («تاون هاوس») is one dwelling, «4 تاون هاوس» and «دوبلكس وحدتين» several,
  and a resort («منتجع») holds no dwelling, as a hotel does not; plot-rules.mjs (briefSays)
  reads the house words alike (test_villa_program_ui.mjs).
- a count the brief says is read: «و6 دورات مياه بالمجموع» (6, not 7 with the guests' WC
  added), «الأرضي … و3 غرف نوم، والأول 3 غرف نوم» (6), «بأربع غرف نوم» (4), and «وصالتين»
  or «و3 غرف نوم» is no longer taken for the count of a size said for the next room. The
  page's totals are held alike by test_brief_counts.py.
- the other facts said in other words: «وموقفين» (two car places), «ومواقف لـ120 سيارة» and
  «لـ3,500 سيارة»; «ومصليات» a prayer room and «درج ومصاعد» a lift, while «بدون المصعد» and
  «بدل الدرج والمصاعد» ask for none; «في كل دور شقتين متماثلتين» (two flats a floor, as the
  page reads it); «على أرضين مدموجة مقاسها 20 × 42 م» (the plot); «ومدخل رئيسي واحد من
  الجنوب» (the page reads it alike, test_entrance_side.py).
"""
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import acs_brief_check as B  # noqa: E402
from acs_requirement_metrics import BRIEF_CHECKED, METRICS  # noqa: E402
import acs_programs  # noqa: E402
from acs_residential_access import APARTMENTS, NON_DWELLING, SINGLE_DWELLING, dwelling_kind  # noqa: E402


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


def levels(brief):
    return [(r["expected"], r["evidence"]) for r in rows(brief, "level_count")]


class LevelCounts(unittest.TestCase):
    def test_the_floor_count_said_in_other_words(self):
        for brief, want in (("برج سكني 46 دور", [(46, "46 دور")]),
                            ("عمارة 18 دور فيها 4 شقق في كل دور", [(18, "18 دور")]),
                            ("مبنى من 12 طابق", [(12, "12 طابق")]),
                            ("عمارة سكنية أرضي و7 أدوار", [(8, "أرضي و7 أدوار")]),
                            ("فيلا أرضي ودور ثاني", [(2, "أرضي ودور ثاني")]),
                            ("مجمع طبي دورين عيادات ودور مكاتب", [(3, "دورين عيادات ودور مكاتب")]),
                            ("المبنى 14.4 × 13.4 م ودورين", [(2, "ودورين")]),
                            ("مكتب 7.3 × 7.3 م، دور واحد. فيه غرفة", [(1, "دور واحد")]),
                            ("مبنى 3 أدوار غير الأرضي", [(4, "3 أدوار غير الأرضي")]),
                            ("مكتبة حي 233 م²، أرضي وأول: المكتبة في الأرضي", [(2, "أرضي وأول")])):
            self.assertEqual(levels(brief), want, brief)

    def test_the_opening_names_the_buildings_floors(self):
        self.assertEqual(levels("برج سكني 46 دور، وفيلا معلقة من 3 أدوار في الأعلى"), [(46, "46 دور")])
        self.assertEqual(levels("عمارة 4 أدوار فيها شقة تمتد على دورين"), [(4, "4 أدوار")])

    def test_what_is_not_the_buildings_floors(self):
        self.assertEqual(levels("فيلا دورين فيها صالة بارتفاع دورين"), [(2, "دورين")])
        for brief in ("برج مكاتب فيه حديقة معلقة كل ثلاث أدوار",
                      "مركز تجاري أرضي ودورين علويين",
                      "فندق 3.5 دور",
                      "مدرسة: الفصول من الثاني إلى الرابع، والإدارة في الأرضي"):
            self.assertEqual(levels(brief), [], brief)

    def test_the_row_holds_to_its_own_words(self):
        # A saved row is read again from its own words (evidence) before it is checked.
        for brief, n in (("برج سكني 46 دور", 46), ("عمارة سكنية أرضي و7 أدوار", 8),
                         ("مجمع طبي دورين عيادات ودور مكاتب", 3), ("فيلا أرضي ودور ثاني", 2)):
            row = rows(brief, "level_count")[0]
            self.assertEqual(B.evidence_values(row), {n}, brief)
            self.assertEqual(B.held_to_its_words(row), row, brief)


def sizes(brief):
    return [(r["family"], r["sides"], r["count"]) for r in rows(brief, "stated_room_size_m")]


class RoomSizes(unittest.TestCase):
    def test_a_bathroom_said_hammam(self):
        self.assertEqual(sizes("استراحة: وحمام عائلي 3.5 × 2.5 م، وغرفة نوم 5 × 3 م"),
                         [("bathroom", [3.5, 2.5], 1), ("bedroom", [5.0, 3.0], 1)])
        self.assertEqual(sizes("غرفة نوم ماستر 5 × 4.5 م وحمامها 2.2 × 2 م"),
                         [("bedroom", [5.0, 4.5], 1), ("bathroom", [2.2, 2.0], 1)])
        [row] = rows("استراحة: و4 حمامات كل حمام 2.5 × 2.5 م", "stated_room_size_m")
        self.assertEqual((row["family"], row["count"], row["shown"]),
                         ("bathroom", 4, "2.5 × 2.5 م صافٍ بين الوجوه الداخلية للجدران، لكل غرفة من 4"))
        # «حمام سباحة» is a pool.
        self.assertEqual(sizes("استراحة فيها حمام سباحة 8 × 4 م"), [])
        self.assertEqual([r["sides"] for r in rows("استراحة فيها حمام سباحة 8 × 4 م", "stated_pool_size_m")], [[8.0, 4.0]])

    def test_a_size_goes_to_the_room_said_with_it(self):
        self.assertEqual(sizes("فيلا: وصالة عائلية ودرج 4.1 × 3.4 م وممر 6.4 × 1.5 م"), [])
        self.assertEqual(sizes("فيلا: ومطبخ وطاولة خدمة وغسيل 2.2 × 1.8 م ومستودع 1.8 × 4.7 م"),
                         [("laundry", [2.2, 1.8], 1), ("store", [1.8, 4.7], 1)])
        self.assertEqual(sizes("استراحة: وحمام مشترك فيه ركن غسيل 3.5 × 2.2 م"), [("bathroom", [3.5, 2.2], 1)])

    def test_who_a_room_seats_is_no_size(self):
        self.assertEqual(sizes("استراحة: وصالة معيشة وطعام لـ8 أشخاص 8 × 5 م، ومطبخ"), [("living", [8.0, 5.0], 1)])

    def test_the_buildings_size_is_no_rooms(self):
        brief = "مجلس بغرفة نوم ومسبح (استراحة صغيرة) مقاسها 10.4 × 8.3 م: ومسبح 5.55 × 2.7 م"
        self.assertEqual([r["sides"] for r in rows(brief, "stated_pool_size_m")], [[5.55, 2.7]])
        self.assertEqual(sizes(brief), [])


def dwelling(brief):
    """The server's reading before any room is drawn (as test_study_corpus.dwelling_of)."""
    return dwelling_kind({"meta": {"type": acs_programs.detect_type(brief)}, "floors": {}, "levels": []}, brief, [])


class Dwellings(unittest.TestCase):
    def test_a_town_house_is_one_dwelling(self):
        for brief in ("تاون هاوس على أرض 200 م² بمسطح 249 م²: مطبخ وصالة و3 غرف نوم",
                      "تاون هاوس 3 أدوار وسطح على أرض 200 م²", "تاونهاوس 250 م² واجهته شمالية"):
            self.assertEqual(dwelling(brief), SINGLE_DWELLING, brief)

    def test_several_dwellings(self):
        for brief in ("4 تاون هاوس متلاصقة، كل وحدة 7.6 × 9.4 م من 3 أدوار",
                      "دوبلكس وحدتين متعاكستين على أرض ضيقة، عرض المبنى 11.6 م وعمقه 15.5 م، دورين: كل وحدة فيها "
                      "مكتب منزلي قدام جنب المدخل ونص حمام، ومطبخ بجزيرة وصالة مفتوحة، و3 غرف نوم فوق"):
            self.assertEqual(dwelling(brief), APARTMENTS, brief)

    def test_a_resort_holds_no_dwelling(self):
        for brief in ("منتجع خيام صحراوي في العلا فيه 47 جناح خيمة", "منتجع صحراوي في العلا فيه 96 جناح على شكل خيمة"):
            self.assertEqual(dwelling(brief), NON_DWELLING, brief)
        # A villa or an apartment building stays as it was.
        self.assertEqual(dwelling("فيلا دورين على أرض 20 × 30 م"), SINGLE_DWELLING)
        self.assertEqual(dwelling("عمارة سكنية 4 أدوار في كل دور شقتين"), APARTMENTS)


def counts(brief):
    return [(r["family"], r["expected"], r.get("bound")) for r in rows(brief, "stated_room_count")]


class RoomCounts(unittest.TestCase):
    def test_a_count_said_whole(self):
        self.assertEqual(counts("فيلا: ودورة مياه ضيوف 1.8 × 1.8 م و3 غرف نوم وصالة عائلية ودرج 4.1 × 3.4 م، "
                                "و6 دورات مياه بالمجموع، وتأسيس مصعد"),
                         [("bedroom", 3, None), ("bathroom", 6, None)])
        self.assertEqual(counts("فيلا: غرفة خادمة بحمام وغرفة سائق بحمام وغسيل، و5 حمامات بالمجموع، وحديقة"),
                         [("bathroom", 5, None)])

    def test_bedrooms_of_each_floor_add_up(self):
        brief = ("فيلا عظم دورين. الأرضي مجلسين رجال ومطبخين و3 غرف نوم ودورتين مياه، "
                 "والأول 3 غرف نوم ودورتين مياه.")
        [row] = [r for r in rows(brief, "stated_room_count") if r["family"] == "bedroom"]
        self.assertEqual((row["expected"], row["evidence"]), (6, "و3 غرف نوم ودورتين مياه، والأول 3 غرف نوم"))

    def test_a_count_beside_a_size_of_another_room(self):
        self.assertIn(("living", 2, None), counts("فيلا: ومجلس ثاني وصالة طعام وصالتين ومطبخ وطاولة خدمة وغسيل 2.2 × 1.8 م"))
        # The size said with the count is still its rooms' (unchanged).
        self.assertEqual(counts("فيلا: و3 غرف نوم 4 × 4 م"), [])


def facts(brief, metric):
    return [(r["expected"], r["evidence"]) if metric != "stated_space_present" else r["key"]
            for r in rows(brief, metric)]


class OtherFacts(unittest.TestCase):
    def test_parking(self):
        self.assertEqual(facts("تاون هاوس: 3 غرف نوم و3 حمامات وحديقة خلفية وموقفين.", "stated_parking_count"),
                         [(2, "وموقفين")])
        self.assertEqual(facts("مبنى إداري: ودرج ومصاعد، ومواقف لـ120 سيارة، وأرصفة", "stated_parking_count"),
                         [(120, "ومواقف لـ120 سيارة")])
        self.assertEqual(facts("مول: و7,000 م² مركز ترفيه، ومواقف لـ3,500 سيارة.", "stated_parking_count"),
                         [(3500, "ومواقف لـ3,500 سيارة")])
        for brief in ("مستودع: وموقفين للشاحنات", "فيلا بدون موقفين", "مبنى: ودورين مواقف"):
            self.assertEqual(facts(brief, "stated_parking_count"), [], brief)

    def test_prayer_rooms_and_lifts_said_in_the_plural(self):
        self.assertEqual(facts("مكاتب: ونادي رياضي ومصليات ودورات مياه", "stated_space_present"), ["prayer", "gym"])
        self.assertIn("elevator", facts("مكاتب: ولكل برج نواة فيها الدرج والمصاعد", "stated_space_present"))
        # «500 مصلي» is still who it holds, not a room.
        self.assertNotIn("prayer", facts("جامع يتسع 500 مصلي", "stated_space_present"))

    def test_a_lift_ruled_out_with_its_article_or_instead_of(self):
        for brief in ("فيلا دورين بدون المصعد", "مستشفى: منحدر يوصل لكل الأدوار بدل الدرج والمصاعد",
                      "فيلا بدون درج ومصعد", "عيادة بدلا من المصعد"):
            self.assertNotIn("elevator", facts(brief, "stated_space_present"), brief)
        self.assertIn("elevator", facts("فيلا دورين مع المصعد", "stated_space_present"))

    def test_flats_per_floor_said_floor_first(self):
        self.assertEqual(facts("عمارة شقق، في كل دور شقتين متماثلتين حول الدرج", "stated_units_per_level"),
                         [(2, "في كل دور شقتين")])
        self.assertEqual(facts("عمارة: كل دور فيه شقة واحدة", "stated_units_per_level"), [(1, "كل دور فيه شقة واحدة")])
        for brief in ("عمارة: في كل دور شقتين الى ثلاث", "عمارة: في كل دور علوي شقتين"):
            self.assertEqual(facts(brief, "stated_units_per_level"), [], brief)

    def test_two_plots_joined(self):
        [row] = rows("فيلا دور واحد على أرضين مدموجة مقاسها 20 × 42 م، زاوية على شارعين", "stated_plot_m")
        self.assertEqual(row["sides"], [20.0, 42.0])
        # «الأرضي» (the ground floor) is no plot.
        self.assertEqual(rows("فيلا: الأرضي مجلس 5 × 6 م", "stated_plot_m"), [])


if __name__ == "__main__":
    unittest.main()
