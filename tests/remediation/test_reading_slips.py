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
- B11, a deed's four sides: «شمالاً ٢٥ م، جنوباً ٢٤٫٥ م، شرقاً ٣٥ م، غرباً ٣٥ م» and «الشمال
  والجنوب 35 م، الشرق 11.12 م، الغرب 12.5 م» are read, all four lengths kept. Opposite sides
  equal within 0.05 m are the plot; otherwise the plot row is the shorter north/south side by
  the shorter east/west side and says «الأرض ليست مستطيلة؛ سنستخدم مستطيلًا داخلها بمساحة … م²
  من … م². افترضنا الزوايا قائمة.» (the deed's area when typed), and so does «أرض شبه منحرف».
  The owner confirms it where he confirms what ACS read: the designer's confirmation lists it,
  and the page's form offers the plot as an inference to confirm with the same words
  (deedSides reads alike). The brief reader's site keeps the four lengths (sides_m) and its
  card says the same (test_brief_reader_ui.mjs holds the page's card checks equal).
- the plot said aloud: «على أرض 20 في 30»، «على أرض مقاسها 20 في 30»، «قطعة أرض 18 في 25» are
  the plot, as «أرض 20×30» is, and a pair that ends its sentence («على أرض 20×30.») is read
  too; «على أرض واسعة، مجلس 5 في 7» (a room) and «أرض 600 م في 3 أدوار» (floors) are no plot.
  The page reads them alike, and asks for the unit of a pair without one.
- the plot typed in the step ١ fields is the one the brief says (live 2026-12-11: «مكتب … على
  أرض 25 في 30» was confirmed and held as 20 × 25 m, the fields the project kept from its
  last plan, and the brief's plot was dropped without a word): either order, in the pair's
  own unit, or for a pair said with no unit in metres or in feet; one side alone must be a
  side of the plot as it is read (a side in feet alone asks for both). Anything else is
  refused on the designer's path (held_rows, design_command) and the quick one
  (generation_command), and the page refuses it the same way before either starts.
"""
import json
from pathlib import Path
import shutil
import subprocess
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


class StoreysNamedApart(unittest.TestCase):
    def test_a_count_is_read_as_he_said_it_beside_a_storey_named_apart(self):
        """«عمارة 3 أدوار فوق شقق وتحت محلات» is three storeys. No rule of words tells it from three
        storeys over the shops, so none is added to a count (tried and taken back on 26 Dec 2026)."""
        cases = json.loads((Path(__file__).parent / "fixtures/brief_check/storeys_over.json").read_text(encoding="utf-8"))
        for brief, n, *_ in cases["briefs"]:
            self.assertEqual([r["expected"] for r in rows(brief, "level_count")], [n] if n else [], brief)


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

    def test_each_of_them_names_every_room(self):
        # Final audit 2026-12-11 (M-1): «غرفتي نوم، كل واحدة نحو 3.5 × 4» sized both bedrooms.
        self.assertEqual(sizes("شقة فيها غرفتي نوم، كل واحدة نحو 3.5 × 4 م، ومطبخ"), [("bedroom", [3.5, 4.0], 2)])
        self.assertEqual(sizes("وثلاث غرف نوم، كل منها 4 × 4 م"), [("bedroom", [4.0, 4.0], 3)])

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

    def test_parking_said_other_ways(self):
        # Readiness A09-08: words between «مواقف» and its count, and the singular after
        # a count of eleven or more, were read as no parking row at all.
        said = {"مواقف أمامية لـ 8 سيارات": (8, "مواقف أمامية لـ 8 سيارات"),
                "مواقف قدام تكفي 10 سيارات": (10, "مواقف قدام تكفي 10 سيارات"),
                "القبو مواقف لـ 30 سيارة": (30, "مواقف لـ 30 سيارة"),
                "المواقف ١٢ موقف قدام المعارض": (12, "١٢ موقف"),
                "المواقف داخل الأرض 60 موقفًا": (60, "60 موقفًا"),
                "القبو لا يقل عن 20 موقفًا": (20, "20 موقفًا")}
        for brief, row in said.items():
            self.assertEqual(facts(brief, "stated_parking_count"), [row], brief)
        for brief in ("مستودع فيه 4 موقف للشاحنات", "مواقف الشاحنات لـ 6 سيارات", "بدون 20 موقفا",
                      "مستودع 20 موقف انتظار", "عرض الموقف 2.5 م"):
            self.assertEqual(facts(brief, "stated_parking_count"), [], brief)

    def test_one_parking_place_in_words(self):
        # The line a parking box of one is sent as (core/typed-lines.mjs), and one place for each flat, which is not a total.
        for brief in ("فيلا دورين. موقف واحد للسيارات.", "فيلا: وموقف لسيارة واحدة", "فيلا: حديقة وموقف سيارة واحد"):
            self.assertEqual([n for n, _ in facts(brief, "stated_parking_count")], [1], brief)
        for brief in ("فيلا بدون موقف واحد للسيارات", "عمارة: لكل شقة موقف واحد للسيارات", "عمارة: موقف واحد للسيارات لكل شقة",
                      "كل فيلا لها موقف واحد للسيارات", "مستودع: موقف واحد للشاحنات"):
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


NOTICE = "الأرض ليست مستطيلة؛ سنستخدم مستطيلًا داخلها بمساحة %s م² من %s م². افترضنا الزوايا قائمة."
DEEDS = [
    "فيلا على أرض شمالاً ٢٥ م، جنوباً ٢٤٫٥ م، شرقاً ٣٥ م، غرباً ٣٥ م",
    "فيلا عظم دورين على أرض شبه منحرف: الشمال والجنوب 35 م، الشرق 11.12 م، الغرب 12.5 م، على شارع شرقي 20 م.",
    "أرض شمالا 25 متر، جنوبا 25.03 متر، شرقا 35 متر، غربا 35 متر ومساحتها 875 م²",
    "استراحة على أرض بمساحة الصك 860 م²: حد شمالي 25 م، حد جنوبي 24 م، حد شرقي 35 م، حد غربي 36 م",
    "ارتدادات: شمالا 2 م، جنوبا 2 م، شرقا 1.5 م، غربا 1.5 م",
    "فيلا، الشارع الشمالي 20 م، والجنوب 15 م",
    "أرض حدودها: شمالاً 20 م، جنوباً 20.5 م، شرقاً 30 م، غرباً 31 م",   # 20.25 × 30.5 = 617.625: a half up on both
]


def node(script, payload):
    path = shutil.which("node")
    assert path is not None, "node runs the page's own reader"
    out = subprocess.run([path, "--input-type=module", "-e", script], input=json.dumps(payload).encode(),
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=HERE.parents[1], timeout=120)
    assert out.returncode == 0, out.stderr.decode()
    return json.loads(out.stdout)


def plot_row(brief):
    [row] = rows(brief, "stated_plot_m")
    return row


class DeedSides(unittest.TestCase):
    def test_sides_that_differ_are_the_rectangle_inside_said_as_assumed(self):
        row = plot_row(DEEDS[0])
        self.assertEqual((row["sides"], row["deed_m"], row["expected"]),
                         ([24.5, 35.0], {"N": 25.0, "S": 24.5, "E": 35.0, "W": 35.0}, 857.5))
        self.assertEqual(row["shown"], NOTICE % ("857.5", "نحو 866.25"))
        self.assertEqual(row["evidence"], "شمالاً ٢٥ م، جنوباً ٢٤٫٥ م، شرقاً ٣٥ م، غرباً ٣٥ م")
        self.assertTrue(row["not_rectangle"])
        # «شبه منحرف» and the street's width beside the sides («على شارع شرقي 20 م»).
        row = plot_row(DEEDS[1])
        self.assertEqual((row["sides"], row["deed_m"]), ([35.0, 11.12], {"N": 35.0, "S": 35.0, "E": 11.12, "W": 12.5}))
        self.assertEqual(row["shown"], NOTICE % ("389.2", "نحو 413.35"))
        self.assertIn(("polygon", "plot"), [(r["expected"], r.get("kind")) for r in rows(DEEDS[1], B.SHAPE_METRIC)])
        # The deed's area, typed, is the plot's in the notice.
        self.assertEqual(plot_row(DEEDS[3])["shown"], NOTICE % ("840", "860"))

    def test_opposite_sides_within_5_cm_are_the_plot(self):
        row = plot_row(DEEDS[2])
        self.assertEqual((row["sides"], row["shown"], row.get("not_rectangle")), ([25.0, 35.0], "25 × 35 م", None))
        self.assertEqual(row["deed_m"], {"N": 25.0, "S": 25.03, "E": 35.0, "W": 35.0})

    def test_setbacks_and_streets_are_no_deed(self):
        self.assertEqual(rows(DEEDS[4], "stated_plot_m"), [])
        self.assertEqual([r["expected"] for r in rows(DEEDS[4], "stated_setback_m")], [2.0, 2.0, 1.5, 1.5])
        self.assertIsNone(B.deed_sides(DEEDS[5]))

    def test_a_trapezoid_given_as_a_pair(self):
        row = plot_row("فيلا على أرض شبه منحرف 20 × 30 م")
        self.assertEqual((row["sides"], row["shown"]),
                         ([20.0, 30.0], "الأرض ليست مستطيلة؛ سنستخدم مستطيلًا داخلها بمساحة 600 م². افترضنا الزوايا قائمة."))

    def test_the_page_reads_the_deed_alike_and_asks_to_confirm_it(self):
        server = []
        for brief in DEEDS:
            found = B.deed_sides(brief)
            if found:
                found.pop("span")
            server.append(found)
        page = node("import fs from 'node:fs';import {deedSides,analyzeBrief} from './public/app/core/brief-program.mjs';"
                    "const b=JSON.parse(fs.readFileSync(0,'utf8'));process.stdout.write(JSON.stringify(b.map(x=>{"
                    "const a=analyzeBrief(x);return {deed:deedSides(x),site:a.candidates.filter(c=>/^site_/.test(c.metric))"
                    ".map(c=>[c.metric,c.expected,c.source,c.evidence]),questions:a.questions};})));", DEEDS)
        self.assertEqual([p["deed"] for p in page], json.loads(json.dumps(server)))
        first = page[0]
        self.assertEqual([c[:3] for c in first["site"]], [["site_width_m", 24.5, "inferred"], ["site_depth_m", 35, "inferred"]])
        self.assertIn(NOTICE % ("857.5", "نحو 866.25") + " أكّد عرض الأرض وعمقها قبل المتابعة.", first["questions"])
        self.assertEqual([c[:3] for c in page[2]["site"]], [["site_width_m", 25, "requested"], ["site_depth_m", 35, "requested"]])
        self.assertEqual(page[2]["questions"], [])
        # «شبه منحرف» asks even with equal opposite sides (a parallelogram is no rectangle).
        self.assertTrue(all(c[2] == "inferred" for c in page[1]["site"]))
        self.assertEqual((server[6]["area_m2"], page[6]["deed"]["area_m2"]), (617.63, 617.63))

    def test_the_designer_confirmation_lists_it(self):
        import acs_designer_workspace as DW
        shown = [r for r in DW.held_rows({"action": "design_rows", "brief": DEEDS[0]}) if r["label"] == "أبعاد الأرض"]
        self.assertEqual(shown, [{"label": "أبعاد الأرض", "shown": NOTICE % ("857.5", "نحو 866.25")}])

    def test_the_brief_reader_keeps_the_four_sides(self):
        import acs_brief_reader as BR
        self.assertIn('"sides_m"', BR.SYSTEM)
        fitted, changes = BR.normalize_reply({"schema": BR.SCHEMA, "site": {"width_m": 24.5, "depth_m": 35,
                                              "sides_m": {"N": 25, "E": 35, "S": 24.5, "W": 35}}, "levels": []})
        self.assertEqual((fitted["site"]["sides_m"], changes), ({"N": 25, "E": 35, "S": 24.5, "W": 35}, []))


ALOUD = [
    ("فيلا دورين على أرض 20 في 30 فيها 4 غرف نوم.", [20.0, 30.0], "20 × 30 م"),
    ("فيلا دورين على أرض 20 م في 30 م فيها 4 غرف نوم.", [20.0, 30.0], "20 × 30 م"),
    ("فيلا على أرض مقاسها 20 في 30.", [20.0, 30.0], "20 × 30 م"),
    ("فيلا على أرض بأبعاد 20 في 30 م.", [20.0, 30.0], "20 × 30 م"),
    ("فيلا على قطعة أرض 18 في 25.", [18.0, 25.0], "18 × 25 م"),
    ("فيلا على أرض 60 في 80 قدم.", [18.29, 24.38], "60 × 80 قدم = 18.29 × 24.38 م"),
    ("عمارة على أرض 20 في 30 والمبنى 15×20 م.", [20.0, 30.0], "20 × 30 م"),
    # A pair that ends the sentence, in either form.
    ("فيلا على أرض 20×30.", [20.0, 30.0], "20 × 30 م"),
    ("فيلا على أرض 20.5×30.5.", [20.5, 30.5], "20.5 × 30.5 م"),
]
NOT_PLOT = ["فيلا دورين على أرض واسعة، مجلس رجال 5 في 7 م.", "عمارة على أرض 600 م في 3 أدوار.",
            "عمارة على أرض 600 في 3 أدوار."]


class PlotSaidAloud(unittest.TestCase):
    """«على أرض 20 في 30» is how a plot is said (live check 2026-12-10: the paid confirmation
    of «مكتب … على أرض 25 في 30» listed no plot, and the review held none). The server reads
    it as the visitor's reader does; the member page reads it with its unit and asks for the
    unit without one, as it does for «أرض 20×30»."""

    def test_the_server_reads_it(self):
        for brief, sides, shown in ALOUD:
            row = plot_row(brief)
            self.assertEqual((row["sides"], row["shown"]), (sides, shown), brief)

    def test_what_is_not_the_plot(self):
        for brief in NOT_PLOT:
            self.assertEqual(rows(brief, "stated_plot_m"), [], brief)

    def test_the_designer_confirmation_lists_it(self):
        import acs_designer_workspace as DW
        brief = "مكتب إداري من دورين على أرض 25 في 30، فيه 14 مكتبًا و3 قاعات اجتماعات ومصلى."
        shown = [r for r in DW.held_rows({"action": "design_rows", "brief": brief}) if r["label"] == "أبعاد الأرض"]
        self.assertEqual(shown, [{"label": "أبعاد الأرض", "shown": "25 × 30 م"}])

    def test_the_page_reads_it_alike(self):
        briefs = ["فيلا دورين على أرض 20 في 30 م فيها 4 غرف نوم.", "فيلا دورين على أرض 20م في 30م.",
                  "فيلا على أرض مقاسها 20 في 30 م.", "فيلا دورين على أرض 20 في 30 فيها 4 غرف نوم.",
                  "فيلا على أرض ٢٠×٢٥."] + NOT_PLOT
        page = node("import fs from 'node:fs';import {analyzeBrief} from './public/app/core/brief-program.mjs';"
                    "const b=JSON.parse(fs.readFileSync(0,'utf8'));process.stdout.write(JSON.stringify(b.map(x=>{"
                    "const a=analyzeBrief(x);return {site:a.candidates.filter(c=>/^site_/.test(c.metric))"
                    ".map(c=>[c.metric,c.expected]),questions:a.questions.filter(q=>q.includes('أبعاد الموقع'))};})));", briefs)
        for p in page[:3]:
            self.assertEqual((p["site"], p["questions"]), ([["site_width_m", 20], ["site_depth_m", 30]], []))
        # No unit: the page asks for it, quoting the words.
        self.assertEqual((page[3]["site"], page[3]["questions"]),
                         ([], ["أكّد وحدة أبعاد الموقع «أرض 20 في 30» وترتيب العرض والعمق، ثم أدخل القيم بالمتر في الحقول."]))
        self.assertEqual(len(page[4]["questions"]), 1)     # «أرض ٢٠×٢٥.» at the sentence's end
        for p, brief in zip(page[5:], NOT_PLOT):
            self.assertEqual((p["site"], p["questions"]), ([], []), brief)



OFFICE = "مكتب إداري من دورين على أرض 25 في 30، فيه 14 مكتبًا و3 قاعات اجتماعات ومصلى."
CLASH = ("تعارض بين الوصف والحقول في أبعاد الأرض: الوصف يذكر «أرض 25 في 30» والحقول "
         "عرض الأرض 20 م وعمق الأرض 25 م. صحّح أحدهما قبل %s.")
# (brief, width, depth, refused?) the server and the page answer alike.
TYPED = [
    (OFFICE, 20, 25, True), (OFFICE, 25, 30, False), (OFFICE, 30, 25, False),
    (OFFICE, 7.62, 9.14, False),                                   # no unit: feet is an answer
    (OFFICE, 25, None, False), (OFFICE, 30, None, False),         # one side of the brief's leaves its plot read
    (OFFICE, 20, None, True),                                      # a side the brief does not say
    (OFFICE, 7.62, None, True),                                    # a side in feet alone: both are asked
    ("فيلا على أرض 60 في 80 قدم.", 18.29, 24.38, False), ("فيلا على أرض 60 في 80 قدم.", 60, 80, True),
    ("فيلا على أرض 20 × 30 م.", 20, 25, True), ("فيلا على أرض 20 × 30 م.", 30, 20, False),
    ("فيلا على أرض مقاسها 20 في 30 م.", 20, 30, False),
    ("فيلا دورين على أرض واسعة، مجلس رجال 5 في 7 م.", 20, 25, False),     # no plot said
    ("عمارة على أرض 600 م في 3 أدوار.", 20, 25, False),
    ("مسبح محوره موازٍ لعمق الأرض، وسطح الماء ٣ × ٧ م.", 20, 25, False),      # the water, not the plot
]


def site_rows(width, depth):
    out = [{"id": "stated-site_width_m", "metric": "site_width_m", "expected": width, "source": "requested",
            "confirmed": True}]
    if depth is not None:
        out.append({"id": "stated-site_depth_m", "metric": "site_depth_m", "expected": depth, "source": "requested",
                    "confirmed": True})
    return out


def with_fields(brief, width, depth):
    """The brief and rows the page sends for typed fields (brief-program.mjs buildStatedProgram)."""
    rows, text = [], brief
    for metric, label, value in (("site_width_m", "عرض الأرض (م)", width), ("site_depth_m", "عمق الأرض (م)", depth)):
        if value is None:
            continue
        evidence = "%s: %s" % (label, value)
        text += "\n" + evidence
        rows.append({"id": "stated-" + metric, "metric": metric, "expected": value, "source": "requested",
                     "confirmed": True, "source_id": "brief:form", "evidence": evidence,
                     "source_span": {"start": len(text) - len(evidence), "end": len(text)}})
    return text, rows


class PlotTypedAgainstTheBrief(unittest.TestCase):
    """Live 2026-12-11: the step ١ fields' plot was held and the brief's dropped, unsaid."""

    def test_the_server_refuses_a_plot_unlike_the_briefs(self):
        for brief, width, depth, refused in TYPED:
            said = B.plot_conflict(brief, site_rows(width, depth))
            self.assertEqual(said is not None, refused, (brief, width, depth, said))
        self.assertEqual(B.plot_conflict(OFFICE, site_rows(20, 25)), CLASH % "البدء")
        self.assertEqual(B.plot_conflict(OFFICE, site_rows(7.62, None)),
                         "الوصف يذكر أبعاد الأرض «أرض 25 في 30» وفي الحقول عرض الأرض 7.62 م وحده. "
                         "اكتب العرض والعمق كليهما بالمتر قبل البدء.")
        # A deed's sides are the plot too.
        deed = "فيلا على أرض حدودها: شمالاً 25 م، جنوباً 25 م، شرقاً 35 م، غرباً 35 م."
        self.assertIsNone(B.plot_conflict(deed, site_rows(35, 25)))
        self.assertIsNotNone(B.plot_conflict(deed, site_rows(20, 30)))
        self.assertIsNone(B.plot_conflict(OFFICE, []))

    def test_the_plot_pair_stays_in_the_plots_clause(self):
        # CI on #451: the owner's brief («… موازٍ لعمق الأرض، وسطح الماء ٣ × ٧ م») was read
        # as a 3 × 7 plot and refused against its own 20 × 25 fields.
        owner = (HERE / "fixtures" / "brief_reader" / "owner_brief.txt").read_text(encoding="utf-8")
        self.assertIsNone(B.brief_plot(owner))
        self.assertIsNone(B.plot_conflict(owner, site_rows(20, 25)))
        self.assertIsNone(B.brief_plot("عرض الأرض 25 م وعمق الأرض 30 م، والمبنى 20×25 م."))
        self.assertIsNone(B.brief_plot("فيلا على أرض مستطيلة والمبنى 18 × 25 م."))
        # A size word after the comma keeps the pair the plot's.
        corner = "فيلا على أرض زاوية مساحتها 720 م²، بأبعاد 24 × 30 م."
        self.assertEqual(B.brief_plot(corner)["sides"], [24.0, 30.0])
        self.assertIsNotNone(B.plot_conflict(corner, site_rows(20, 25)))
        self.assertEqual(B.brief_plot("فيلا على أرضين مدموجة مقاسها 20 × 42 م.")["sides"], [20.0, 42.0])

    def test_one_side_of_the_briefs_own_words_leaves_its_plot_read(self):
        import acs_agent_designer as D
        brief = "عمارة سكنية من 4 أدوار، عرض الأرض 20 م، على أرض 20 × 30 م."
        start = brief.index("عرض الأرض 20 م")
        row = {"id": "stated-site_width_m", "metric": "site_width_m", "expected": 20, "source": "requested",
               "source_id": "brief:text", "evidence": "عرض الأرض 20 م", "confirmed": True,
               "source_span": {"start": start, "end": start + len("عرض الأرض 20 م")}}
        self.assertIsNone(B.plot_conflict(brief, [row]))
        held = D.requirements_for(None, [row], brief)
        self.assertEqual([(r["metric"], r.get("sides", r.get("expected"))) for r in held
                          if r["metric"] in ("site_width_m", "stated_plot_m")],
                         [("site_width_m", 20), ("stated_plot_m", [20.0, 30.0])])

    def test_the_designer_confirmation_and_start_refuse_it(self):
        import acs_designer_workspace as DW
        from acs_plan_projection import PlanError
        brief, rows = with_fields(OFFICE, 20, 25)
        with self.assertRaises(PlanError) as caught:
            DW.held_rows({"action": "design_rows", "brief": brief, "requirements": rows})
        self.assertEqual((caught.exception.code, str(caught.exception)), ("BRIEF_FIELDS_CONFLICT", CLASH % "البدء"))
        with self.assertRaises(PlanError) as caught:
            DW.design_command({"action": "design", "job_id": "11111111-1111-4111-8111-111111111111", "brief": brief,
                               "expected_head": None, "confirmed": True, "requirements": rows})
        self.assertEqual(caught.exception.code, "BRIEF_FIELDS_CONFLICT")
        # The brief's own plot typed in either order is held as typed.
        brief, rows = with_fields(OFFICE, 30, 25)
        shown = {r["label"]: r["shown"] for r in DW.held_rows({"action": "design_rows", "brief": brief,
                                                                 "requirements": rows})}
        self.assertEqual((shown.get("عرض الأرض"), shown.get("عمق الأرض")), ("30 م", "25 م"))

    def test_the_quick_generation_refuses_it(self):
        import acs_workspace_service as S
        from acs_plan_projection import PlanError
        brief = "فيلا دورين على أرض 25 في 30 فيها 4 غرف نوم."
        level = {"id": "stated-level_count", "metric": "level_count", "expected": 2, "source": "requested",
                 "confirmed": True}

        def command(width, depth, **extra):
            return dict({"action": "generate", "job_id": "77777777-7777-4777-8777-777777777777", "brief": brief,
                         "requirements": site_rows(width, depth) + [dict(level)], "expected_head": None,
                         "option": "A", "confirmed": True, "max_provider_calls": 3}, **extra)
        with self.assertRaises(PlanError) as caught:
            S.generation_command(command(20, 25))
        self.assertEqual(caught.exception.code, "BRIEF_FIELDS_CONFLICT")
        self.assertIn("«أرض 25 في 30»", str(caught.exception))
        self.assertEqual(S.generation_command(command(25, 30))["brief"], brief)
        # A job already started is resumed as it was checked then.
        self.assertEqual(S.generation_command(command(20, 25), kept=True)["brief"], brief)

    def test_the_page_refuses_it_alike(self):
        page = node("import fs from 'node:fs';import {buildStatedProgram,buildBriefProgram} from "
                    "'./public/app/core/brief-program.mjs';const cases=JSON.parse(fs.readFileSync(0,'utf8'));"
                    "const run=f=>{try{f();return null;}catch(e){return e.message;}};"
                    "process.stdout.write(JSON.stringify(cases.map(([b,w,d])=>[run(()=>buildStatedProgram({brief:b,"
                    "width:w??'',depth:d??'',levels:''})),run(()=>buildBriefProgram({brief:b,type:'residential',"
                    "width:w??'',depth:d??'',levels:/3 أدوار/.test(b)?3:2}))])));", [[b, w, d] for b, w, d, _ in TYPED])
        for (brief, width, depth, refused), (designer, quick) in zip(TYPED, page):
            self.assertEqual(designer is not None, refused, (brief, width, depth, designer))
            # The quick path needs both sides whatever the brief says, and holds «أرض 20 × 30 م»
            # in the order it reads it (its form shows the pair as read, to confirm).
            if depth is not None and not (brief.startswith("فيلا على أرض 20 × 30") and width == 30):
                self.assertEqual(quick is not None, refused, (brief, width, depth, quick))
        self.assertEqual(page[0], [CLASH % "التصميم", CLASH % "التوليد"])


if __name__ == "__main__":
    unittest.main()
