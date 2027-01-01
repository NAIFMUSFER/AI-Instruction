"""Everyday Saudi room words, the counts clients state, and reading slips (2026-12-10).

G-33 (plan B12): «مشب»، «مغاسل»، «مطبخ خارجي»، «نادي/جيم»، «سينما»، «ركن قهوة»، «منور» and
«مظلة سيارات» were not held: a design without them was approved in silence. Each is now
a named row the review keeps; «مقلطين» is two dining rooms; «مجلس رجال» and «مجلس نساء»
are two rows. A default size is shown as the assumption it is («4 × 5 م (افتراض —
عدّله)») and lives in one file, acs_room_words.json, never as a rule.

G-04 part A (plan B5): «15 فصلاً»، «80 غرفة فندقية»، «170 سريرًا و5 غرف عمليات»، «14 مكتبًا»،
«218 محلًا» and «يتسع 500 مصلٍ» were not held. Each count is a row the review keeps on
every path and says «المرسوم في التصميم 12 من 14؛ ينقص 2»; the designer's own role names
are counted (the roles in acs_room_words.json). Capacity is said, never computed: «السعة:
غير مفحوصة بعد» (no area-per-person rule is invented).

B9 (G-59, G-65, G-19, G-55, site words): «12x14 ft» was read as metres; «تأسيس مصعد» as a
lift fitted now and «مصعد مستقبلي» dropped; «ملاحق أرضية» stopped the floor count being
held; «خمسة ونص في أربعة» was not read; a fountain or a tank on the site was drawn as a
garden.

Two false readings (review, 2026-12-10): the list after a deduction word («مسطحات البناء
380 م² قبل خصم الجدران والدرج والمصعد والمناور») is what the area leaves out, not a light
well and a lift asked for; «الأرض قريبة من النادي الرياضي» places the plot, it asks for no gym.

The page reads the same rows (tests/remediation/test_saudi_words_parity.mjs).
Offline: no network, no paid calls.
Run: ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_audit_saudi_words_counts.py
"""
import json
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import acs_brief_check as BC  # noqa: E402
import acs_brief_reader as BR  # noqa: E402
import acs_floor_program as FP  # noqa: E402
import acs_site_features as SF  # noqa: E402
import acs_understand as U  # noqa: E402
import acs_workspace_service as S  # noqa: E402

WORDS = json.loads((ROOT / "acs_room_words.json").read_text(encoding="utf-8"))
EVERYDAY = "فيلا فيها مشب ومغاسل ومطبخ خارجي وجيم وسينما وركن قهوة ومنور ومظلة سيارات"


def rows(brief, metric=None):
    return [r for r in BC.extract(brief) if metric is None or r["metric"] == metric]


def room(i, role, name, x=0):
    return {"id": "r%d" % i, "role": role, "name": name, "rect": [x, 0, 3, 3]}


def model(rooms, site=None):
    return {"site": site or {"w": 30, "d": 30}, "levels": [{"index": 0, "template": "g"}],
            "floors": {"g": {"rooms": rooms}}}


def findings(brief, rooms):
    blocking, notes = BC.check(model(rooms), BC.extract(brief), brief)
    return [(f["code"], f["message"]) for f in blocking + notes]


class EverydayRooms(unittest.TestCase):
    def test_each_word_is_a_named_row_with_its_assumed_size(self):
        got = [(r["key"], r["label"], r["evidence"], r["shown"], r.get("assumed_m"))
               for r in rows(EVERYDAY, "stated_space_present")]
        self.assertEqual(got, [
            ("fire_pit", "مشب", "مشب", "موجود — 4 × 5 م (افتراض — عدّله)", [4, 5]),
            ("basin_room", "مغاسل", "ومغاسل", "موجود — 1.5 × 2 م (افتراض — عدّله)", [1.5, 2]),
            ("outdoor_kitchen", "مطبخ خارجي", "ومطبخ خارجي", "موجود — 3 × 4 م (افتراض — عدّله)", [3, 4]),
            ("gym", "نادي رياضي", "وجيم", "موجود — 4 × 5 م (افتراض — عدّله)", [4, 5]),
            ("cinema", "سينما منزلية", "وسينما", "موجود — 4 × 6 م (افتراض — عدّله)", [4, 6]),
            ("coffee_pantry", "ركن قهوة", "وركن قهوة", "موجود — 2 × 3 م (افتراض — عدّله)", [2, 3]),
            ("light_well", "منور", "ومنور", "موجود — 2 × 3 م (افتراض — عدّله)", [2, 3]),
            ("carport", "مظلة سيارات", "ومظلة سيارات", "موجود — 6 × 6 م (افتراض — عدّله)", [6, 6])])
        # «مطبخ خارجي» is not the kitchen, «صالة رياضية» not the living room.
        self.assertFalse(rows("مطبخ خارجي وصالة رياضية", "stated_room_size_m"))
        self.assertEqual([r["key"] for r in rows("نادي رياضي وصالة رياضية", "stated_space_present")], ["gym"])

    def test_the_assumed_sizes_are_one_file_said_as_assumptions_not_rules(self):
        self.assertIn("planning assumption", WORDS["_note"])
        self.assertIn("not a rule", WORDS["_note"])
        self.assertEqual(sorted(w["key"] for w in WORDS["rooms"]), sorted(
            ["fire_pit", "basin_room", "outdoor_kitchen", "gym", "cinema", "coffee_pantry", "light_well", "carport",
             "dining"]))       # «ومقلط» said once (live job f5637e48, test_owner_words_counts.py)
        for spec in WORDS["rooms"]:
            self.assertEqual(len(spec["default_m"]), 2, spec["key"])
            row = next(r for r in rows("فيلا فيها " + spec["label"], "stated_space_present") if r["key"] == spec["key"])
            self.assertEqual(row["shown"], "موجود — " + BC.assumed_shown(spec["default_m"]))
        self.assertEqual(BC.assumed_shown([4, 5]), "4 × 5 م (افتراض — عدّله)")
        # A size the brief gives is its own size row, not the assumption.
        self.assertEqual([(r["metric"], r.get("family"), r["sides"]) for r in rows("مشب 5 × 6")],
                         [("stated_room_size_m", "fire_pit", [5.0, 6.0])])

    def test_maqlatain_is_two_dining_rooms_and_each_majlis_its_own_row(self):
        got = [(r["metric"], r.get("family") or r.get("key"), r["expected"], r["evidence"])
               for r in rows("فيلا فيها مقلطين ومجلس رجال ومجلس نساء")]
        self.assertEqual(got, [("stated_room_count", "dining", 2, "مقلطين"),
                               ("stated_space_present", "majlis_men", 1, "ومجلس رجال"),
                               ("stated_space_present", "majlis_women", 1, "ومجلس نساء")])
        # With their sizes, each majlis keeps its own size row.
        self.assertEqual([(r["metric"], r["evidence"]) for r in rows("مجلس رجال 5 × 6 ومجلس نساء 4 × 5")],
                         [("stated_room_size_m", "مجلس رجال 5 × 6"), ("stated_room_size_m", "ومجلس نساء 4 × 5")])

    def test_a_negation_or_a_place_nearby_is_no_room(self):
        for brief in ("فيلا بدون مشب", "لا نريد سينما", "بيت قرب النادي", "فيلا بلا منور",
                      "الأرض قريبة من النادي الرياضي، فيلا 5 غرف", "قريب من النادي", "الأرض بجنب الجيم",
                      "الأرض مقابل السينما", "المدخل قرب مظلة السيارات"):
            self.assertFalse(rows(brief, "stated_space_present"), brief)
        # A place word guards the whole gym word, the cinema and the carport; «يتكون من» still asks.
        for brief, keys in (("فيها نادي رياضي", ["gym"]), ("الملحق يتكون من جيم وسينما", ["gym", "cinema"])):
            self.assertEqual([r["key"] for r in rows(brief, "stated_space_present")], keys, brief)

    def test_what_an_area_leaves_out_is_no_room(self):
        # «قبل خصم الجدران والدرج والمصعد والمناور» lists what the area leaves out, not spaces
        # asked for: no light well and no lift row (2026-12-10).
        for brief in ("فيلا دورين، مسطحات البناء 380 م² قبل خصم الجدران والدرج والمصعد والمناور",
                      "بعد خصم المناور والمصاعد", "المساحة لا تشمل الجدران والمنور",
                      "بدون احتساب مساحة بيت الدرج والمصعد والمنور"):
            self.assertFalse(rows(brief, "stated_space_present"), brief)
        # The list ends at its clause: a mark, or a word that starts a new request.
        for brief, keys in (("قبل خصم الجدران، ونبي منور في الوسط", ["light_well"]),
                            ("المساحة بعد خصم الجدران وفيها منور ومصعد", ["elevator", "light_well"]),
                            ("قبل خصم الجدران مع مصعد", ["elevator"]),
                            ("قبل خصم الجدران الدور الأرضي مجلس رجال", ["majlis_men"])):
            self.assertEqual([r["key"] for r in rows(brief, "stated_space_present")], keys, brief)
        # The owner brief's lift is still read, from its lobby and from its core.
        import test_floor_program as T
        self.assertNotIn("light_well", [r.get("key") for r in rows(T.BRIEF, "stated_space_present")])
        for brief in (T.BRIEF, "بهو مشترك فيه درج ومصعد", "الدرج والمصعد في نواة مشتركة"):
            self.assertIn("elevator", [r.get("key") for r in rows(brief, "stated_space_present")], brief[:40])

    def test_the_review_holds_them(self):
        self.assertEqual(findings("فيلا فيها مشب", []), [(
            "REQUIREMENT_MISMATCH", "ذكرتَ في وصفك «مشب»، ولا يوجد في التصميم فراغ أو عنصر بهذا الاسم. "
                                    "صحّح التصميم أو غيّر طلبك قبل الاعتماد.")])
        self.assertEqual(findings("فيلا فيها مشب", [room(1, "fire_pit", "جلسة")]), [], "the designer's role")
        self.assertEqual(findings("فيلا فيها مشب", [room(1, "other", "المشب")]), [], "its name")
        self.assertEqual(findings("فيلا فيها مغاسل", [room(1, "washroom", "مغاسل 1")]), [], "a washroom")
        men_women = "فيلا فيها مجلس رجال ومجلس نساء"
        self.assertEqual(findings(men_women, [room(1, "majlis", "مجلس الرجال"), room(2, "majlis", "مجلس النساء", 3)]), [])
        self.assertEqual(findings(men_women, [room(1, "majlis", "مجلس"), room(2, "majlis", "مجلس", 3)]), [
            ("BRIEF_NOT_COMPARED", "مجلس الرجال: في التصميم مجلسان، ولم يُسمَّ أيٌّ منها «مجلس الرجال»؛ راجعه بنفسك."),
            ("BRIEF_NOT_COMPARED", "مجلس النساء: في التصميم مجلسان، ولم يُسمَّ أيٌّ منها «مجلس النساء»؛ راجعه بنفسك.")])
        self.assertEqual([c for c, _ in findings(men_women, [room(1, "living", "صالة")])], ["REQUIREMENT_MISMATCH"] * 2)

    def test_every_path_holds_them(self):
        brief = EVERYDAY + "، ومقلطين، ومدرسة 15 فصلاً تتسع 500 طالب، وتأسيس مصعد"
        designer = [r for r in BC.extract(brief) if BC.every_path(r)]
        self.assertEqual(len(designer), 12)
        quick = S.stated_rows({"brief": brief, "requirements": []})
        self.assertEqual([r["id"] for r in quick if BC.every_path(r)], [r["id"] for r in designer])
        # The page's own rows are kept, not doubled; a plan read from a file is drawn as it is.
        again = S.stated_rows({"brief": brief, "requirements": designer})
        self.assertEqual(sum(1 for r in again if BC.every_path(r)), 12)
        self.assertFalse([r for r in S.stated_rows({"brief": brief, "requirements": [], "source_id": "file:1"})
                          if BC.every_path(r)])

    def test_the_planner_and_the_plan_name_them(self):
        for spec in WORDS["rooms"]:
            self.assertIn(spec["key"], BR.ROLES)
            self.assertIn(spec["key"], FP.COUNTED_ROLES)
            self.assertEqual(FP.ROLE_LABEL[spec["key"]], spec["plural_label"])
            self.assertIn(spec["key"], BR.SYSTEM)
            self.assertIn(spec["key"] + " (", U.KNOWLEDGE)       # the designer's room ids, with their Arabic word
        self.assertIn("«مقلطين» is two dining rooms", BR.SYSTEM)


class StatedCounts(unittest.TestCase):
    PHRASES = {
        "مدرسة 15 فصلاً": [("classroom", 15, "15 فصلاً")],
        "فندق 80 غرفة فندقية": [("hotel_room", 80, "80 غرفة فندقية")],
        "مستشفى 170 سريرًا و5 غرف عمليات": [("bed", 170, "170 سريرًا"), ("operating_room", 5, "و5 غرف عمليات")],
        "مبنى إداري 14 مكتبًا وغرفتا اجتماعات": [("office", 14, "14 مكتبًا"), ("meeting_room", 2, "وغرفتا اجتماعات")],
        "مول 218 محلًا": [("shop", 218, "218 محلًا")],
        # Not counts: a compound number this reader does not add up, a library's books. Such a number is
        # often a share, and the total beside it stays.
        "خمسة عشر فصلا": [],
        "مبنى إداري فيه اثنا عشر مكتبا": [],
        "فندق 75 غرفة فندقية، في كل دور خمسة عشر غرفة فندقية": [("hotel_room", 75, "75 غرفة فندقية")],
        "مجمع تجاري 30 محل، في كل دور اثنا عشر محل": [("shop", 30, "30 محل")],
        "مدرسة ثلاثة أدوار وفي كل دور خمسة عشر فصلا": [],
        "مكتبة فيها 3 مكتبات": [],
    }

    def test_the_counts_clients_state_are_rows(self):
        for brief, want in self.PHRASES.items():
            got = [(r["family"], r["expected"], r["evidence"]) for r in rows(brief, "stated_room_count")]
            self.assertEqual(got, want, brief)
            for r in rows(brief, "stated_room_count"):
                self.assertTrue(BC.every_path(r), brief)

    def test_the_review_says_drawn_out_of_asked_and_names_what_is_missing(self):
        brief = "مبنى إداري فيه 14 مكتبًا"
        offices = [room(i, "office", "مكتب %d" % i, 3 * i) for i in range(12)]
        self.assertEqual(findings(brief, offices), [(
            "REQUIREMENT_MISMATCH", "عدد المكاتب: طلبتَ 14، والمرسوم في التصميم 12 من 14؛ ينقص 2. "
                                    "صحّح التصميم أو غيّر طلبك قبل الاعتماد.")])
        self.assertEqual(findings(brief, offices + [room(20, "office", "مكتب"), room(21, "office", "مكتب")]), [])
        self.assertEqual(findings("فندق 80 غرفة فندقية", []), [(
            "REQUIREMENT_MISMATCH", "عدد الغرف الفندقية: طلبتَ 80، والمرسوم في التصميم 0 من 80؛ ينقص 80. "
                                    "صحّح التصميم أو غيّر طلبك قبل الاعتماد.")])

    def test_named_guest_bedrooms_are_counted_once_per_room(self):
        hotel = [dict(room(i, "bedroom", "غرفة النزلاء ١٠١ المهيأة", 3 * i), unit_id="R" + str(i))
                 for i in range(3)]
        hotel.extend([dict(room(3, "entrance", "مدخل غرفة النزلاء", 9), unit_id="R0"),
                      dict(room(4, "bedroom", "غرفة العاملين", 12), unit_id="staff"),
                      room(5, "bedroom", "غرفة النزلاء", 15)])
        self.assertEqual(findings("فندق 3 غرف فندقية", hotel), [])
        self.assertTrue(findings("فندق 4 غرف فندقية", hotel))

    def test_hall_uses_its_own_name_and_never_a_reference_to_a_served_room(self):
        for family, name in (("majlis", "مجلس الضيوف"), ("dining", "غرفة الطعام المستقلة")):
            self.assertTrue(BC.in_family(room(1, "hall", name), family))
            self.assertFalse(BC.in_family(room(1, "hall", "مدخل " + name), family))
            self.assertFalse(BC.in_family(room(1, "corridor", name), family))
            self.assertFalse(BC.in_family(room(1, "hall", "قاعة"), family))
        self.assertFalse(BC.in_family(room(1, "hall", "مجلس الضيوف"), "dining"))

    def test_a_single_bed_count_stays_in_the_named_bedroom(self):
        words = "الوحدة الثانية غرفة متعددة الأسرة\nأربعة أسرّة مفردة وخزائن"
        bed = {"kind": "bed_single", "x": .15, "z": .2, "w": .92, "d": 2, "pitch": 1.25, "count": 4}
        multi = dict(room(1, "bedroom", "غرفة النوم متعددة الأسرّة"), rect=[0, 0, 6, 4], objects=[bed])
        child = dict(room(2, "bedroom", "غرفة العائلة", 7), objects=[dict(bed, count=1)])
        self.assertEqual(findings(words, [multi, child]), [])
        bed["count"] = 3
        multi["furniture"] = [dict(bed, count=1), dict(bed, kind="bed", count=1, x=4)]
        multi["objects"].append(dict(bed, x=7, count=1))
        [(_, missing)] = findings(words, [multi, child])
        self.assertIn("المرسوم 3", missing)
        self.assertNotIn("تنويم", missing)
        self.assertTrue(findings(words, [child]))
        self.assertIn("تنويم", findings("مستشفى 4 أسرّة مفردة", [multi])[0][1])

    def test_the_designers_role_names_are_counted(self):
        hotel = [room(1, "guest_room", "غرفة 101"), room(2, "suite", "جناح", 3), room(3, "hotel_room", "غرفة", 6)]
        self.assertEqual(findings("فندق 3 غرف فندقية", hotel), [])
        school = [room(i, "classroom", "فصل", 3 * i) for i in range(2)] + [room(9, "other", "الفصل الثالث", 9)]
        self.assertEqual(findings("مدرسة 3 فصول", school), [])
        beds = [room(1, "patient_room", "غرفة تنويم"), room(2, "icu_room", "عناية", 3), room(3, "isolation_room", "عزل", 6)]
        self.assertEqual(findings("مستشفى 3 أسرة", beds), [])
        self.assertEqual(findings("مستشفى 4 أسرة", beds), [(
            "REQUIREMENT_MISMATCH", "عدد الأسرّة: طلبتَ 4، والمرسوم في التصميم 3 من 4؛ ينقص 1. (تُعدّ كل غرفة تنويم "
                                    "أو عزل أو عناية مركزة سريرًا واحدًا.) صحّح التصميم أو غيّر طلبك قبل الاعتماد.")])
        shops = [room(1, "shop", "محل 1"), room(2, "retail_unit", "محل 2", 3)]
        self.assertEqual(findings("سوق فيه محلين", shops), [])
        # The warehouse planner, the compiler and the admin rooms draw a meeting room as
        # role "meeting" (acs_geometry_contract.ADMIN_ROLES): three of them are the three
        # meeting rooms asked for, not «0 من 3» (study corpus offices-16).
        meetings = [room(1, "meeting", "قاعة اجتماعات 1"), room(2, "conference", "قاعة اجتماعات 2", 3),
                    room(3, "meeting_room", "قاعة اجتماعات 3", 6)]
        self.assertEqual(findings("مكتب شركة فيه 3 قاعات اجتماعات", meetings), [])

    def test_capacity_is_said_never_computed(self):
        got = [(r["expected"], r["shown"], r["unit"], r["evidence"]) for r in rows("مسجد يتسع 500 مصلٍ", "stated_capacity")]
        self.assertEqual(got, [(500, "500 مصلٍ — غير مفحوصة بعد", "people", "يتسع 500 مصلٍ")])
        # «مصلٍ» after a number is the capacity's people, not a prayer room.
        self.assertFalse(rows("مسجد يتسع 500 مصلٍ", "stated_space_present"))
        note = ("BRIEF_NOT_COMPARED", "السعة: غير مفحوصة بعد. طلبتَ «يتسع 500 مصلٍ»، ولا يحسب ACS السعة من مساحات "
                "التصميم بعد؛ راجعها مع المصمم. هذه ملاحظة لا تمنع الاعتماد.")
        self.assertEqual(findings("مسجد يتسع 500 مصلٍ", []), [note])
        self.assertEqual(findings("مسجد يتسع 500 مصلٍ", [room(1, "prayer_hall", "المصلى")]), [note], "never blocks")
        for brief, n in (("قاعة بطاقة استيعابية 300 شخص", 300), ("مدرسة تتسع ل 600 طالب", 600)):
            self.assertEqual([r["expected"] for r in rows(brief, "stated_capacity")], [n], brief)
        metric = json.loads((ROOT / "acs_requirement_metrics.json").read_text(encoding="utf-8"))["metrics"]["stated_capacity"]
        self.assertEqual((metric["unit"], metric["brief_supported"], metric["measurement"], metric["not_measured"]),
                         ("people", False, "not_checked_yet", ["area_per_person"]))

    def test_the_generated_words_are_current(self):
        out = subprocess.run([sys.executable, str(ROOT / "tools" / "build_requirement_metrics.py"), "--check"],
                             cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr.decode())


class ReadingSlips(unittest.TestCase):
    def test_feet_are_read_and_shown_converted(self):
        self.assertEqual([(r["family"], r["sides"], r["shown"]) for r in rows("غرفة نوم 12x14 ft", "stated_room_size_m")],
                         [("bedroom", [3.66, 4.27], "12 × 14 قدم = 3.66 × 4.27 م صافٍ بين الوجوه الداخلية للجدران")])
        self.assertEqual([(r["sides"], r["shown"]) for r in rows("أرض 60 × 80 قدم", "stated_plot_m")],
                         [([18.29, 24.38], "60 × 80 قدم = 18.29 × 24.38 م")])

    def test_a_lift_for_later_is_its_shaft_reserved(self):
        for brief, evidence in (("فيلا دورين مع تأسيس مصعد", "تأسيس مصعد"), ("فيلا دورين ومصعد مستقبلي", "مصعد"),
                                ("فيلا دورين ومصعد لاحقًا", "مصعد")):
            got = [(r.get("key"), r["shown"], r["evidence"]) for r in rows(brief, "stated_space_present")]
            self.assertEqual(got, [("lift_shaft", "محجوز لاحقًا", evidence)], brief)
            self.assertTrue(FP.lift_reserved(brief), brief)
        self.assertEqual([r.get("key") for r in rows("فيلا دورين ومصعد", "stated_space_present")], ["elevator"])
        self.assertFalse(FP.lift_reserved("فيلا دورين ومصعد"))
        self.assertEqual(findings("فيلا دورين مع تأسيس مصعد", []), [(
            "REQUIREMENT_MISMATCH", "ذكرتَ في وصفك «تأسيس مصعد»، ولا يوجد في التصميم بئر مصعد محجوز له. "
                                    "صحّح التصميم أو غيّر طلبك قبل الاعتماد.")])
        self.assertEqual(findings("فيلا دورين مع تأسيس مصعد", [room(1, "elevator", "بئر مصعد")]), [])

    def test_the_floor_program_names_the_reserved_shaft(self):
        import test_floor_program as T
        reserved = T.BRIEF.replace("فيه درج ومصعد", "فيه درج وتأسيس مصعد")
        self.assertNotEqual(reserved, T.BRIEF)
        names = lambda brief: sorted({z["name"] for z in FP.manifest(T.program(), brief, T.rows(), T.rules())["zones"]
                                      if z.get("role") == "elevator"})
        self.assertEqual(names(T.BRIEF), ["المصعد"])
        self.assertEqual(names(reserved), ["بئر مصعد محجوز"])

    def test_something_kept_for_later_or_if_possible_is_said_so(self):
        self.assertEqual([(r["key"], r["shown"]) for r in rows("فيلا ومسبح إن أمكن", "stated_space_present")],
                         [("pool", "اختياري — إن أمكن")])
        self.assertEqual(findings("فيلا ومسبح إن أمكن", []), [(
            "BRIEF_NOT_COMPARED", "«مسبح» اختياري — إن أمكن كما في وصفك، ولم يُرسم في هذا التصميم؛ هذه ملاحظة لا تمنع الاعتماد.")])

    def test_a_ground_annex_is_no_storey(self):
        for brief in ("فيلا دورين وملاحق أرضية", "فيلا دورين وملحق أرضي", "فيلا دورين وملحق خارجي"):
            self.assertEqual([r["expected"] for r in rows(brief, "level_count")], [2], brief)
            self.assertFalse(BC.extra_level(BC.plain(brief)), brief)
        self.assertTrue(BC.extra_level(BC.plain("فيلا دورين وملحق علوي")))
        self.assertFalse(rows("فيلا دورين وملحق علوي", "level_count"), "the upper annex is a storey: not held as two")

    def test_spoken_sizes_are_read(self):
        for brief, sides in (("صالة خمسة ونص في أربعة", [5.5, 4.0]), ("مطبخ ثلاثة وربع في أربعة", [3.25, 4.0])):
            self.assertEqual([r["sides"] for r in rows(brief, "stated_room_size_m")], [sides], brief)

    def test_eleven_to_nineteen_are_one_side(self):
        """«عشرين في خمسة عشر» was held as a plot of 20 × 5 m (30 December)."""
        for brief, sides in (("أرض عشرين في خمسة عشر متر", [20, 15]), ("أرضي خمسة عشر في عشرين", [15, 20]),
                             ("ارض خمسطعش في ثلاثين متر", [15, 30]), ("ارض اثني عشر في ثمانية عشر", [12, 18]),
                             ("ارض عشرين في خمسة متر", [20, 5]), ("ارض خمسة وعشرين في ثلاثين متر", [25, 30])):
            self.assertEqual([r["sides"] for r in rows(brief, "stated_plot_m")], [sides], brief)
        for brief, sides in (("صالة خمسة في خمسة عشر", [[5.0, 15.0]]), ("صالة خمسة في خمسة وعشرين", []),
                             ("مجلس خمسطعش في اثنعش", [[15.0, 12.0]]), ("صالة عشرة في اثني عشر ونص", [[10.0, 12.5]])):
            self.assertEqual([r["sides"] for r in rows(brief, "stated_room_size_m")], sides, brief)

    def test_eleven_to_nineteen_in_words_is_never_ten(self):
        """«خمسة عشر موقف سيارات» was held as 10 stalls, and bedrooms and docks alike (1 January 2027)."""
        words = {11: ("أحد عشر", "إحدى عشرة", "حدعش"), 12: ("اثنا عشر", "اثنتي عشرة", "اثنعش"), 13: ("ثلاثة عشر", "تلاتة عشر", "ثلطعش"),
                 14: ("أربعة عشر", "أربع عشرة"), 15: ("خمسة عشر", "خمس عشرة", "خمسطعش"), 16: ("ستة عشر", "سطعش"), 17: ("سبعة عشر",),
                 18: ("ثمانية عشر", "ثماني عشرة", "تمنطعش"), 19: ("تسعة عشر", "تسعطعش")}
        for said, metric in (("أبي %s موقف سيارات", "stated_parking_count"), ("مواقف تكفي %s سيارة", "stated_parking_count"),
                             ("كراج ل%s سيارة", "stated_parking_count"), ("سكن فيه %s غرفة نوم", "stated_room_count"),
                             ("مستودع فيه %s رصيف تحميل", "stated_dock_count"), ("عمارة كل دور %s شقة", "stated_units_per_level")):
            for n, all_said in words.items():
                for word in all_said:
                    got = rows(said % word, metric)
                    if metric != "stated_dock_count" and " " not in word:
                        # «خمسطعش» was never read but of docks: beside a total it would take the total's place.
                        self.assertEqual(got, [], said % word)
                        continue
                    self.assertEqual([r["expected"] for r in got], [n], said % word)
                    self.assertIn(word, got[0]["evidence"])

    def test_a_ten_beside_another_word_stays_ten(self):
        """Side by side on one line, and two numbers: one storey and ten stalls, two rooms of 10 × 6 each."""
        for brief, metric, want in (("عشرة مواقف", "stated_parking_count", [10]), ("لحد عشر مواقف", "stated_parking_count", [10]),
                                    ("3 مصاعد وعشرة مواقف", "stated_parking_count", [10]), ("عدد المصاعد خمسة\nعشرة مواقف", "stated_parking_count", [10]),
                                    ("فيلا دور واحد عشرة مواقف سيارات", "stated_parking_count", [10]), ("فيلا دور واحد عشرة مواقف سيارات", "level_count", [1]),
                                    ("فيلا دور واحد عشر غرف نوم", "stated_room_count", [10]), ("مستودع دور واحد عشرة أرصفة تحميل", "stated_dock_count", [10]),
                                    ("عمارة على شارع خمسة عشر محلات تحت وشقق فوق", "stated_room_count", []),
                                    ("بيت على شارع خمسة عشر دور واحد وفيه مجلس", "level_count", [1]), ("ثمن عشرة مواقف سيارات", "stated_parking_count", [10]),
                                    ("عمارة، خمسطعش موقف للزوار و60 موقف للسكان", "stated_parking_count", [60]),
                                    ("عمارة 4 أدوار قابلة للزيادة إلى خمسطعش أدوار", "level_count", [4]), ("مستشفى على حد 20 سرير", "stated_room_count", [20]),
                                    ("سكن عمال 45 غرفة نوم، في كل دور خمسطعش غرفة نوم", "stated_room_count", [45]),
                                    ("سكن عمال ثلاثة أدوار في كل دور خمسطعش غرفة نوم", "stated_room_count", []),
                                    ("مستودع أرصفة شحن اثنا عشر متر من الشارع", "stated_dock_count", []), ("مستودع أرصفة الشحن اثنا عشر", "stated_dock_count", [12]),
                                    ("ملحق فيه دورة مية وموقفين سيارات", "stated_parking_count", [2])):
            self.assertEqual([r["expected"] for r in rows(brief, metric)], want, brief)
        for brief, sides in (("مجلسين كل واحد عشرة في ستة", [10, 6]), ("غرفتين نوم كل واحد عشرة في خمسة", [10, 5])):
            self.assertEqual([r["sides"] for r in rows(brief, "stated_room_size_m")], [sides], brief)

    def test_what_stands_beside_such_a_number_is_read_as_before(self):
        sides = "شمالاً 25 م، جنوباً 25 م، شرقاً 35 م، غرباً 35 م"
        brief = "فيلا دورين، أبي خمسة عشر موقف سيارات. الأرض حدودها: " + sides
        self.assertEqual([(r["sides"], r["evidence"]) for r in rows(brief, "stated_plot_m")], [([25.0, 35.0], sides)])
        said = BC.unclear_items("أبي خمسة عشر موقف سيارات، فيلا دورين فيها خمس غرف نوم ومجلس وصالة، المجموع 4 غرف نوم")
        self.assertIn("\"خمس غرف نوم» و«4 غرف نوم\"", json.dumps(said, ensure_ascii=False))

    def test_a_size_in_feet_or_words_is_in_the_brief_for_the_card(self):
        def program(w, d):
            return {"levels": [{"units": [{"rooms": [{"role": "bedroom", "name": "غرفة نوم", "width_m": w, "depth_m": d}]}]}]}
        self.assertEqual(BR.text_checks(program(3.66, 4.27), "غرفة نوم 12x14 ft"), [])
        self.assertEqual(BR.text_checks(program(5.5, 4), "غرفة نوم خمسة ونص في أربعة"), [])

    def test_a_fountain_or_a_tank_is_not_planted(self):
        site = {"w": 30, "d": 30, "garden": [{"name": "نافورة", "rect": [1, 1, 2, 2]},
                                            {"name": "حديقة", "rect": [5, 5, 4, 4]}],
                "features": [{"kind": "water_tank", "name": "خزان مياه", "rect": [10, 10, 2, 2]},
                             {"kind": "garden", "name": "نافورة الحديقة", "rect": [14, 14, 3, 3]}]}
        self.assertEqual([(f["kind"], f["name"]) for f in SF.site_features(site)],
                         [("green", "حديقة"), ("green", "نافورة الحديقة")])
        _, _, not_drawn = SF.survey(site)
        self.assertEqual([(n["name"], n["reason"]) for n in not_drawn if n["kind"] == SF.UNDRAWN],
                         [("نافورة", "NOT_DRAWN_YET"), ("خزان مياه", "NOT_DRAWN_YET")])
        self.assertEqual([(n["code"], n["severity"], n["message"]) for n in SF.undrawn_notes(site)][0], (
            "SITE_ITEM_NOT_DRAWN", "advisory", "«نافورة» في الموقع لم يُرسم بعد: يرسم ACS حاليًا في الموقع المسابح "
            "والمساحات الخضراء والأسطح والممرات والمنحدرات والدرج والبوابات فقط. لا يمنع ذلك الاعتماد."))
        self.assertEqual(len(SF.undrawn_notes(site)), 2)



class OtherBuildingCounts(unittest.TestCase):
    """D1-10 (readiness 2026-12-16): the counts and capacity that define clinics, hotels,
    resorts, shops, halls and mosques are rows, like a villa's rooms. «ست غرف كشف» is the
    clinic example ACS itself fills in; «8 عيادات» stays one row; «4 كراسي» is furniture."""

    def rows(self, brief, metric):
        return [(r.get("family"), r["expected"]) for r in BC.extract(brief) if r["metric"] == metric]

    def test_counts_said_in_other_building_words(self):
        for brief, family, n in (("مجمع عيادات: استقبال وانتظار وست غرف كشف", "exam_room", 6),
                                 ("مجمع عيادات فيه 6 غرف كشف", "exam_room", 6),
                                 ("فندق فيه 60 غرفة نزلاء", "hotel_room", 60),
                                 ("منتجع فيه 12 شاليه", "chalet", 12),
                                 ("استراحة فيها شاليهين", "chalet", 2),
                                 ("مركز تجاري فيه 6 محلات كل محل 5×12", "shop", 6),
                                 ("مبنى إداري 10 مكاتب كل مكتب 3×4", "office", 10)):
            self.assertIn((family, n), self.rows(brief, "stated_room_count"), brief)
        self.assertEqual(self.rows("مستوصف فيه 8 عيادات", "stated_room_count"), [(None, 8)])

    def test_capacity_keeps_the_full_grouped_count_and_original_evidence(self):
        for phrase, n in (("يتسع 2,500 مصلي", 2500), ("لحوالي 11,400 مصلي", 11400),
                          ("لـ١٬٣٠٠ طالب", 1300), ("لـ2500 موظف", 2500),
                          ("تتسع حتى 1,100 شخص", 1100), ("٢٬٤٠٠ مقعد", 2400)):
            items = rows("قاعة " + phrase, "stated_capacity")
            self.assertEqual([(r["expected"], r["evidence"]) for r in items], [(n, phrase)])
        self.assertEqual([r["expected"] for r in rows("رجال لـ3,000 شخص ونساء لـ1,500 شخص", "stated_capacity")],
                         [3000, 1500])
        for phrase in ("لا أحتاج قاعة تتسع حتى ١٬٥٠٠ شخص", "لا أريد مكتب لـ2500 موظف",
                       "سعة 1,25 شخص", "يتسع 120,300 مصلي", "مساحة 1,500 م²", "غرفة طعام لـ 12 شخص"):
            self.assertFalse(rows(phrase, "stated_capacity"), phrase)

        fresh = "لا أريد قاعة لـ1,500 شخص، أحتاج قاعة لـ2,500 شخص"
        self.assertEqual([r["expected"] for r in rows(fresh, "stated_capacity")], [2500])

    def test_capacity_said_in_other_words(self):
        for brief, n in (("مطعم 120 كرسي", 120), ("مسرح 450 مقعد", 450), ("قاعة مناسبات 600 ضيف", 600),
                         ("مسجد يكفي 200 مصلي", 200), ("روضة أطفال 15 فصل لحوالي 450 طفل", 450)):
            self.assertEqual(self.rows(brief, "stated_capacity"), [(None, n)], brief)
        for brief in ("صالة فيها 4 كراسي", "مجلس 20 ضيف", "غرفة طعام لـ 12 شخص"):
            self.assertEqual(self.rows(brief, "stated_capacity"), [], brief)

    def test_a_count_with_its_size_is_kept_once(self):
        size = [r for r in BC.extract("3 غرف نوم 4×4") if r["metric"] == "stated_room_size_m"]
        self.assertEqual([(r["family"], r["count"]) for r in size], [("bedroom", 3)])
        self.assertEqual(self.rows("3 غرف نوم 4×4", "stated_room_count"), [])

if __name__ == "__main__":
    unittest.main()
