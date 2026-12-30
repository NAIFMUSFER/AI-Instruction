"""What the owner rules out is a requirement (FB-04, readiness issues D1-01, D1-02, D1-80, S0-03).

Owner rule: a negation is a requirement. «فيلا دورين، مابي مسبح» held a pool, «ما ودي
بمصعد» a lift and «مابي قبو» a basement: the Saudi ways of saying no («مابي»، «مابغى»،
«ماله داعي»، «مو لازم»، «بلاش»، «مسبح لا»، «الغ»، «شيل»…) were read as asking. Now one
negation pattern is shared by every Python reader (acs_brief_check.NEGATION, NOT_NEEDED) and
mirrored by the page (public/app/core/brief-program.mjs); every element, room or storey the
brief rules out is a row «لا يُرسم — كما في وصفك» (stated_space_absent, expected 0), and the
review blocks a design that draws it, on every path (the designer, the quick generator, a
written edit, a plan read from a file), naming the owner's own words.

The phrases are tests/remediation/fixtures/brief_check/negation_phrases.json: the 62 Saudi
spellings of readiness study A22, the negation and scope cases of A15, the positive forms
(«لا بد من مصعد»، «لازم مصعد»، «ما يكون بدون مصعد»، «ودي مصعد»، «أبي مصعد») and the D1-80
scope cases. test_negation_parity.mjs holds the page's reader to the same file.

Round 2 (GM decisions of 15 Dec): «لا تنسى المسبح» and «ما أبي غير مسبح صغير» ask for the pool,
«لا يكون المسبح قريب من المجلس» asks for it with a place, «نبي كل شي الا المسبح» rules it out.
«بدون قبو ومسبح» rules out the basement and asks about the pool before generation (the page) and
in the review (BRIEF_UNCLEAR, a note in his words). «بدون دور ثالث» with no storey count is a row
on the storeys (stated_level_max), held and blocking on every path; a count he states wins when
it agrees, and one above it is asked about. The fixture holds the GM's probe and the families of
his decisions.

Round 3 (GM decisions of 15 Dec): the ground floor is «الأرضي» and the orders count above it, so
«بدون دور ثالث» keeps three storeys, said as ACS's reading: «3 أدوار على الأكثر (الأرضي والأول
والثاني) — هكذا فهمنا «بدون دور ثالث»». A storey count above it from the form or an edit is asked
about, never silent; «أضف دور ثالث» in an edit is his newer word and lifts the cap, the review
saying so with both his words; «بدون قبو وملحق علوي» leaves the annex unclear, neither counted nor
planned, and zoning names it in his words; «فيلا أرضي وأول، بدون مسبح» is two storeys on both
readers.

Offline: temporary SQLite stores and stand-in providers; no network, no paid call.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import acs_agent_designer as AD  # noqa: E402
import acs_apartment_quality as AQ  # noqa: E402
import acs_brief_check as B  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
import acs_dwelling_zoning as DZ  # noqa: E402
import acs_plot_rules as P  # noqa: E402
import acs_type_review as TR  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_bridge import existing_geometry_verifier  # noqa: E402
from acs_plan_review import PlanError, PlanWorkspace  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402

FIXTURE = HERE / "fixtures" / "brief_check" / "negation_phrases.json"
CASES = json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]
PROJECT = "11111111-1111-4111-8111-111111111111"
ACTOR = "22222222-2222-4222-8222-222222222222"
JOB = "33333333-3333-4333-8333-333333333333"
EDIT_JOB = "44444444-4444-4444-8444-444444444444"


def rows_of(brief, metric):
    return [r for r in B.extract(brief) if r.get("metric") == metric]


def keys(brief, metric):
    return sorted(r.get("key") for r in rows_of(brief, metric))


# ── the phrases ───────────────────────────────────────────────────────────────

class Phrases(unittest.TestCase):
    def test_exterior_annex_after_an_excluded_item_does_not_qualify_it(self):
        for brief, key in (("ما أبي درج ولا مسبح ولا ملحق خارجي", "pool"),
                           ("بدون قبو ولا ملحق خارجي", "basement")):
            self.assertIsNotNone(B.ruled_out(brief, key))
            self.assertIsNone(B.ruled_out(brief, "annex"))  # no inferred roof storey
        self.assertIsNone(B.ruled_out("بدون مسبح كبير ولا ملحق خارجي", "pool"))

    def test_the_fixture_holds_every_phrase_of_the_studies(self):
        groups = [c["group"] for c in CASES]
        self.assertEqual(groups.count("A22 basement") + groups.count("A22 lift"), 62)
        self.assertEqual(sum(g == "A15 negations" for g in groups), 48)
        self.assertEqual(sum(g.startswith("A15 negation-") for g in groups), 30 + 14 + 33 + 12)
        self.assertEqual(sum(g == "positive" for g in groups), 15)
        # FB-04 round 2: the GM's probe of 15 Dec, the forms his decisions name, phrases of
        # our own in every family of them, and the item said with «بـ/لـ» (prepositional).
        self.assertEqual(groups.count("R2 GM probe"), 25)
        families = ("emphatic", "exclusive", "exception", "predicate", "existential", "ordinal", "ambiguous-و",
                    "why-not", "prepositional")
        self.assertEqual({g for g in groups if g.startswith("R2 ") and g != "R2 GM probe"},
                         {"R2 " + f for f in families})
        self.assertEqual(sum(c["id"].startswith("R2-") and c["group"] != "R2 GM probe" for c in CASES), 79)
        # FB-04 round 3: the floor convention, the floor list beside a negation, the unclear storey.
        self.assertEqual({g: groups.count(g) for g in groups if g.startswith("R3 ")},
                         {"R3 floor convention": 5, "R3 floor list": 6, "R3 unclear storey": 3})
        # FB-04 round 5: the reviewer's r4_block.py phrases and the forms of decisions 1, 2, 4 and 7.
        self.assertEqual(sum(g.startswith("R4 ") for g in groups), 38)
        self.assertEqual({g: groups.count(g) for g in groups if g.startswith("R5 ")},
                         {"R5 list head": 7, "R5 closed tail": 12, "R5 asked about": 7, "R5 room on a storey": 4,
                          "R5 marks": 1})
        # FB-04 round 6: the re-review's blockers B1–B3 and the forms of decisions 8, 9, 11, 13 and 14.
        self.assertEqual({g: groups.count(g) for g in groups if g.startswith("R6 ")},
                         {"R6 heading": 6, "R6 asked about": 7, "R6 reason": 4, "R6 joined": 5, "R6 storey": 5,
                          "R6 qualified": 2, "R6 room after": 2})

    def test_each_phrase_is_read_as_the_owner_meant_it(self):
        for case in CASES:
            brief = case["brief"]
            with self.subTest(case["id"], brief=brief):
                absent = rows_of(brief, B.ABSENT_METRIC)
                present = keys(brief, "stated_space_present")
                self.assertEqual(sorted(r["key"] for r in absent), case["absent"])
                self.assertTrue(set(case["present"]) <= set(present), present)
                self.assertFalse(set(case["absent"]) & set(present), "a ruled-out item is not asked for")
                for row in absent:
                    # The row quotes the owner's own words and is held on every path.
                    self.assertIn(row["evidence"], brief)
                    self.assertEqual((row["expected"], row["shown"], row["source"]), (0, B.ABSENT_SHOWN, "requested"))
                    self.assertTrue(B.every_path(row))
                low = B.plain(brief)
                if "asks_basement" in case:
                    self.assertEqual(DZ.asks_for(brief, DZ._BASEMENT), case["asks_basement"])
                if "extra_level" in case:
                    self.assertEqual(B.extra_level(low), case["extra_level"])
                if "level_count" in case:
                    self.assertEqual([r["expected"] for r in rows_of(brief, "level_count")], [case["level_count"]])
                if "lift_ruled_out" in case:
                    self.assertEqual(AQ.lift_ruled_out(brief), case["lift_ruled_out"])
                for family, w, d in case.get("sizes", []):
                    self.assertIn([w, d], [r["sides"] for r in rows_of(brief, "stated_room_size_m")
                                           if r.get("family") == family])
                if "pool_size" in case:
                    self.assertEqual([r["sides"] for r in rows_of(brief, "stated_pool_size_m")], [case["pool_size"]])
                if "bedrooms" in case:
                    self.assertEqual([r["expected"] for r in rows_of(brief, "stated_room_count")
                                      if r.get("family") == "bedroom"], [case["bedrooms"]])
                for key, when in case.get("when", {}).items():
                    self.assertEqual([r.get("when") for r in rows_of(brief, "stated_space_present")
                                      if r.get("key") == key], [when])
                for key in case["absent"]:
                    self.assertIsNotNone(B.ruled_out(brief, key))
                # Round 2: the storeys a storey ruled out by its order caps, and what is asked about.
                self.assertEqual([r["expected"] for r in rows_of(brief, B.LEVEL_MAX_METRIC)],
                                 [case["level_max"]] if "level_max" in case else [])
                self.assertEqual([i[0] for i in B.unclear_items(brief)], case.get("unclear", []))

    def test_the_lift_negations_need_no_lift_in_the_floor_program(self):
        for case in CASES:
            if case.get("lift_ruled_out"):
                with self.subTest(case["id"]):
                    self.assertTrue(AQ.lift_ruled_out(case["brief"]))
        self.assertFalse(AQ.lift_ruled_out("عمارة سكنية ٤ أدوار، لا بد من مصعد"))
        self.assertFalse(AQ.lift_ruled_out("عمارة سكنية ٤ أدوار، نبي مصعد"))

    def test_a_change_word_after_the_negation_is_no_negation(self):
        # «بدون تغيير المسبح» keeps the pool; «لا تشيل المصعد» keeps the lift.
        for brief, key in (("فيلا فيها مسبح، بدون تغيير المسبح", "pool"),
                           ("فيلا فيها مصعد، لا تشيل المصعد", "elevator")):
            with self.subTest(brief):
                self.assertEqual(keys(brief, B.ABSENT_METRIC), [])
                self.assertIn(key, keys(brief, "stated_space_present"))

    def test_what_is_asked_about_is_said_in_his_words(self):
        # GM decision 3: neither a row nor silence; a free question on the page, a note here.
        brief = "فيلا دورين، بدون قبو ومسبح"
        [item] = B.unclear_items(brief)
        self.assertEqual(B.unclear_question(item), "كتبتَ «بدون قبو ومسبح»: هل «مسبح» مستبعد أيضًا أم مطلوب؟ "
                                                   "اكتب «بدون مسبح» أو «مع مسبح» في الوصف.")
        self.assertEqual(B.unclear_question(B.unclear_items("فيلا دورين، بدون ملحق وغرفة سائق")[0]),
                         "كتبتَ «بدون ملحق وغرفة سائق»: هل «غرفة سائق» مستبعدة أيضًا أم مطلوبة؟ "
                         "اكتب «بدون غرفة سائق» أو «مع غرفة سائق» في الوصف.")
        note = B.unclear_note(item)
        self.assertTrue(note.startswith("كتبتَ في وصفك «بدون قبو ومسبح»"), note)
        self.assertTrue(note.endswith("هذه ملاحظة لا تمنع الاعتماد."), note)
        self.assertNotRegex(note, r"[A-Za-z_]{3,}", "plain Arabic, no codes")
        # An ordinary room after «و» is not asked about.
        self.assertEqual(B.unclear_items("فيلا دورين، بدون قبو ومطبخ مفتوح"), [])

    def test_every_item_after_the_first_is_asked_about_once(self):
        # Round 4 (F3): «بدون قبو ومصعد ومسبح»: no row for the second or the third, one question
        # naming both, and one note of the review naming both; the third is never asked for.
        brief = "فيلا دورين، بدون قبو ومصعد ومسبح"
        [item] = B.unclear_items(brief)
        self.assertEqual(item[0], "brief-unclear-elevator")
        self.assertEqual(B.unclear_question(item), "كتبتَ «بدون قبو ومصعد ومسبح»: هل كلٌّ من «مصعد» و«مسبح» مستبعد "
                                                   "أيضًا أم مطلوب؟ اكتب «بدون» أو «مع» قبل كلٍّ منها في الوصف.")
        self.assertEqual((keys(brief, B.ABSENT_METRIC), keys(brief, "stated_space_present")), (["basement"], []))
        _, advisory = B.check(villa(), AD.requirements_for(None, [], brief), brief)
        [note] = [a["message"] for a in advisory if "«بدون قبو ومصعد ومسبح»" in a["message"]]
        self.assertEqual(note, "كتبتَ في وصفك «بدون قبو ومصعد ومسبح»، ولم يتضح هل كلٌّ من «مصعد» و«مسبح» مستبعد أيضًا "
                               "أم مطلوب؛ لم يُعدّ أيٌّ منها في المراجعة. اكتب «بدون» أو «مع» قبل كلٍّ منها في الوصف. "
                               "هذه ملاحظة لا تمنع الاعتماد.")

    def test_an_item_with_words_of_its_own_is_asked_about_them(self):
        # Round 5 (decision 2): «بدون مسبح خاص» neither rules the pool out nor asks for it; the
        # question asks whether he wants it as he wrote it, not whether it is «also» ruled out.
        [item] = B.unclear_items("فيلا دورين، بدون مسبح خاص")
        self.assertEqual(B.unclear_question(item), "كتبتَ «بدون مسبح خاص»: هل «مسبح» مستبعد أم مطلوب بما كتبته عنه؟ "
                                                   "اكتب «بدون مسبح» أو «مع مسبح» في الوصف.")
        self.assertEqual(B.unclear_note(item), "كتبتَ في وصفك «بدون مسبح خاص»، ولم يتضح هل «مسبح» مستبعد أم مطلوب بما "
                                               "كتبته عنه؛ لم يُعدّ في المراجعة. اكتب «بدون مسبح» أو «مع مسبح» في الوصف. "
                                               "هذه ملاحظة لا تمنع الاعتماد.")
        [item] = B.unclear_items("فيلا، ما نبي الدور الثالث كبير")
        self.assertEqual(B.unclear_question(item), "كتبتَ «ما نبي الدور الثالث كبير»: هل «الدور الثالث» مستبعد أم مطلوب "
                                                   "بما كتبته عنه؟ اكتب «بدون دور ثالث» أو «مع دور ثالث» في الوصف.")

    def test_marks_a_reader_cannot_see_are_dropped(self):
        # Round 4 (F9): zero-width and direction marks do not hide a ruling-out word.
        for mark in (0x200B, 0x200C, 0x200D, 0x200E, 0x200F, 0x061C, 0x2066, 0x2067, 0x2068, 0x2069, 0xFEFF):
            brief = "فيلا دورين، مابي" + chr(mark) + " مسبح"
            with self.subTest(hex(mark)):
                self.assertEqual(keys(brief, B.ABSENT_METRIC), ["pool"])
                [row] = rows_of(brief, B.ABSENT_METRIC)
                self.assertIn(row["evidence"], brief)

    def test_a_thing_said_both_ways_is_no_row_either_way(self):
        # Asked and ruled out in one brief: the owner is asked, nothing is decided for him.
        brief = "فيلا دورين مع مسبح، بدون مسبح"
        self.assertEqual(keys(brief, B.ABSENT_METRIC), [])


# ── FB-04 round 5: lists, words after the item, a room on a storey ─────────────

class Round5Readers(unittest.TestCase):
    """GM decisions of «FB-04 round 5»: a negated item is ruled out, asked for only with a
    positive marker, or asked about; it is never dropped and never decided alone."""

    def verdicts(self, brief, model):
        rows = AD.requirements_for(None, [], brief)
        return [b["message"] for b in B.check(model, rows, brief)[0]]

    def test_a_list_ends_at_the_first_item_asked_for(self):
        # Decision 1: the reviewer's r4_block.py phrases; what follows the marker is asked for.
        for brief, model, absent in (("فيلا دورين، بدون: قبو، ومع مسبح ومصعد", villa(pool=True, lift=True), ["basement"]),
                                     ("فيلا دورين، ما نبي: قبو، نبي مسبح بداله", villa(pool=True), ["basement"]),
                                     ("فيلا دورين، قبو؟ لا: نبي مسبح بداله", villa(pool=True), ["basement"]),
                                     ("فيلا دورين.\nبدون:\n1. قبو\n2. ملحق\n3. مسبح مطلوب", villa(pool=True),
                                      ["annex", "basement"]),
                                     ("فيلا دورين.\nما نبي:\nقبو\nملحق", villa(), ["annex", "basement"])):
            with self.subTest(brief):
                self.assertEqual(keys(brief, B.ABSENT_METRIC), absent)
                self.assertEqual(self.verdicts(brief, model), [])
                self.assertEqual([r["expected"] for r in rows_of(brief, "level_count")], [2])
                self.assertTrue(any("قبو" in m for m in self.verdicts(brief, villa(basement=True))))

    def test_words_of_the_closed_list_keep_the_item_ruled_out(self):
        # Decision 2: «على الإطلاق»، «في الوقت الحالي»، «في التصميم»، «في المشروع» rule it out as
        # the bare negation does; a basement so ruled out keeps the stated storey count.
        for brief, model, key in (("فيلا دورين، ما نبي مصعد على الإطلاق", villa(lift=True), "elevator"),
                                  ("فيلا دورين، بدون مسبح في الوقت الحالي", villa(pool=True), "pool"),
                                  ("فيلا دورين، المسبح ممنوع في التصميم", villa(pool=True), "pool"),
                                  ("فيلا دورين، القبو مو لازم في المشروع", villa(basement=True), "basement"),
                                  ("فيلا دورين، لا نريد قبو على الإطلاق", villa(basement=True), "basement"),
                                  ("فيلا دورين، بدون قبو نهائيًا", villa(basement=True), "basement"),
                                  ("فيلا دورين، المصعد ما نحتاجه أصلًا", villa(lift=True), "elevator")):
            with self.subTest(brief):
                self.assertEqual(keys(brief, B.ABSENT_METRIC), [key])
                self.assertEqual(B.unclear_items(brief), [])
                self.assertEqual(len(self.verdicts(brief, model)), 1)
                self.assertFalse(B.extra_level(B.plain(brief)))
                self.assertEqual([r["expected"] for r in rows_of(brief, "level_count")], [2])

    def test_other_words_after_the_item_ask_about_it_in_either_order(self):
        # Decision 2: the item is neither ruled out nor asked for, never dropped: it is asked
        # about, and a design with it is not refused for it.
        for brief, model, key in (("فيلا دورين، المسبح ما نبيه إلا صغير", villa(pool=True), "pool"),
                                  ("فيلا دورين، المسبح ما نبيه بالواجهة", villa(pool=True), "pool"),
                                  ("فيلا دورين، بدون مسبح خاص", villa(pool=True), "pool"),
                                  ("فيلا دورين، بدون مصعد بين الأدوار", villa(lift=True), "elevator"),
                                  ("فيلا دورين، ما نبي مسبح لكن نبي مكان له", villa(pool=True), "pool"),
                                  ("فيلا دورين، بدون قبو كبير", villa(basement=True), "basement"),
                                  ("فيلا دورين، ما نبي المسبح قدام المجلس", villa(pool=True), "pool")):
            with self.subTest(brief):
                self.assertEqual((keys(brief, B.ABSENT_METRIC), keys(brief, "stated_space_present")), ([], []))
                self.assertEqual([i[0] for i in B.unclear_items(brief)], ["brief-unclear-" + key])
                self.assertEqual(self.verdicts(brief, model), [])
                self.assertEqual([r["expected"] for r in rows_of(brief, "level_count")], [2])
        self.assertFalse(B.extra_level(B.plain("فيلا دورين، بدون قبو كبير")))

    def test_a_room_on_a_storey_is_no_cap(self):
        # Decision 4: «بدون مطبخ الدور الثاني» is about the kitchen; «بدون الدور الثاني» caps.
        for brief in ("فيلا أرضي وأول وثاني، بدون مطبخ الدور الثاني", "فيلا، بدون درج الدور الثالث",
                      "فيلا، بدون حمام الدور الثاني", "فيلا، بدون صالة الدور الثاني"):
            with self.subTest(brief):
                self.assertEqual(rows_of(brief, B.LEVEL_MAX_METRIC), [])
                self.assertEqual([i[0] for i in B.unclear_items(brief)], [])
        self.assertEqual([r["expected"] for r in rows_of("فيلا أرضي وأول وثاني، بدون مطبخ الدور الثاني", "level_count")],
                         [3])
        self.assertEqual([r["expected"] for r in rows_of("فيلا، بدون الدور الثاني", B.LEVEL_MAX_METRIC)], [2])



# ── FB-04 round 6: headings end a list, what follows an item decides, reasons are cut ──

class Round6(unittest.TestCase):
    """GM decisions 8–14 of «FB-04 round 6» (the re-review's blockers B1, B2 and B3)."""

    def verdicts(self, brief, model):
        rows = AD.requirements_for(None, [], brief)
        return [b["message"] for b in B.check(model, rows, brief)[0]]

    def follow(self, brief, text):
        rows = AD.requirements_for(None, [], brief)
        return B.follow_chat_request(villa(), villa(), brief, rows, text)

    def test_a_heading_line_ends_the_list(self):
        # Decision 8 (B1): «المطلوب:» (with «ال»), a storey heading or a positive word ends the list.
        for brief, model, absent in (("فيلا دورين\nما نبي:\nقبو\nملحق\nالمطلوب: مسبح ومصعد", villa(pool=True, lift=True),
                                      ["annex", "basement"]),
                                     ("فيلا دورين\nما نبي:\nقبو\nملحق\nالدور الأرضي: مجلس ومسبح", villa(pool=True),
                                      ["annex", "basement"]),
                                     ("فيلا دورين\nبدون:\nقبو\nمطلوب: مسبح", villa(pool=True), ["basement"]),
                                     ("فيلا دورين\nما نبي:\nقبو\nنبي مسبح", villa(pool=True), ["basement"])):
            with self.subTest(brief):
                self.assertEqual(keys(brief, B.ABSENT_METRIC), absent)
                self.assertEqual(B.unclear_items(brief), [])
                self.assertEqual(self.verdicts(brief, model), [])
                self.assertTrue(any("قبو" in m for m in self.verdicts(brief, villa(basement=True))))

    def test_words_of_place_or_shape_after_the_item_ask_about_it(self):
        # Decision 9 (B2): the item is asked about, and a design that has it is not refused for it.
        for brief, model, key in (("لا تحط المسبح ورا المجلس", villa(pool=True), "pool"),
                                  ("ما نبي المسبح واسع", villa(pool=True), "pool"),
                                  ("ما نبي المسبح وسط البيت", villa(pool=True), "pool"),
                                  ("لا تسوي المسبح بدون سور", villa(pool=True), "pool"),
                                  ("ما نبي المسبح من غير تظليل", villa(pool=True), "pool"),
                                  ("ما نبي المصعد مع الدرج", villa(lift=True), "elevator"),
                                  ("لا تحط المصعد وسط الصالة", villa(lift=True), "elevator")):
            brief = "فيلا دورين، " + brief
            with self.subTest(brief):
                self.assertEqual(keys(brief, B.ABSENT_METRIC), [])
                self.assertEqual([i[0] for i in B.unclear_items(brief)], ["brief-unclear-" + key])
                self.assertEqual(self.verdicts(brief, model), [])

    def test_a_reason_or_a_joined_item_keeps_it_ruled_out(self):
        # Decision 9 (B3): the reason is cut off; «ولا»/«أو» rule the next item out too; «ومع» asks for it.
        for brief, absent, present in (("ما نبي مسبح لأن الأرض صغيرة", ["pool"], []),
                                       ("بدون مصعد عشان الصيانة", ["elevator"], []),
                                       ("ما نبي قبو بسبب التكلفة", ["basement"], []),
                                       ("ما نبي مسبح ولا مصعد", ["elevator", "pool"], []),
                                       ("ما نبي مسبح أو مصعد", ["elevator", "pool"], []),
                                       ("بدون مسبح ومع مصعد", ["pool"], ["elevator"])):
            brief = "فيلا دورين، " + brief
            with self.subTest(brief):
                self.assertEqual(keys(brief, B.ABSENT_METRIC), absent)
                self.assertEqual(keys(brief, "stated_space_present"), present)
                self.assertEqual(B.unclear_items(brief), [])
                self.assertEqual([r["expected"] for r in rows_of(brief, "level_count")], [2])

    def test_the_file_he_reads_from_is_the_whole_plan(self):
        # test_plan_upload_browser.cjs: «بدون قبو من ملفي» rules the basement out, as «من المخطط» does.
        for brief in ("قراءة مخطط فيلا سكنية من دورين بدون قبو من ملفي.", "فيلا دورين، بدون قبو من الملف",
                      "فيلا دورين، بدون قبو من مخططي"):
            with self.subTest(brief):
                self.assertEqual(keys(brief, B.ABSENT_METRIC), ["basement"])
                self.assertEqual(B.unclear_items(brief), [])

    def test_a_storey_ruled_out_with_a_reason_or_a_verb_caps(self):
        # Decisions 9 and 11: never silent; capped at 3 as round 4 did.
        for brief in ("فيلا، ما نبي دور ثالث لأن الأرض صغيرة", "فيلا، صراحة الدور الثالث ما نبيه",
                      "فيلا، ما نبي نبني الدور الثالث", "فيلا، ما نبي نسوي الدور الثالث",
                      "فيلا، ما نبي نضيف الدور الثالث", "فيلا، أكيد الدور الثالث مو لازم"):
            with self.subTest(brief):
                self.assertEqual([r["expected"] for r in rows_of(brief, B.LEVEL_MAX_METRIC)], [3])

    def test_a_definite_room_after_the_item_ends_the_negation(self):
        # Decision 14: «بدون القبو المجلس 6 × 5 م» rules the basement out and reads the majlis's size.
        brief = "فيلا دورين، بدون القبو المجلس 6 × 5 م"
        rows = B.extract(brief)
        self.assertEqual(keys(brief, B.ABSENT_METRIC), ["basement"])
        self.assertEqual([(r["family"], r["sides"]) for r in rows if r["metric"] == "stated_room_size_m"],
                         [("majlis", [6.0, 5.0])])
        self.assertEqual(B.unclear_items(brief), [])

    def test_an_item_asked_for_and_qualified_elsewhere_is_asked_for(self):
        # Decision 13: «مع مسبح» is his word; what he says of it elsewhere is a note, never a question.
        brief = "فيلا دورين مع مسبح، لا يطل المسبح على الشارع"
        self.assertEqual(keys(brief, "stated_space_present"), ["pool"])
        self.assertEqual(B.unclear_items(brief), [])
        self.assertNotIn("pool", B.unclear_keys(brief))
        rows = AD.requirements_for(None, [], brief)
        blocking, advisory = B.check(villa(pool=True), rows, brief)
        self.assertEqual(blocking, [])
        notes = [a["message"] for a in advisory]
        self.assertIn("كتبتَ في وصفك «لا يطل المسبح على الشارع»، وطلبتَ «مسبح» في موضع آخر منه، فعدّه ACS مطلوبًا؛ "
                      "ولم يتحقق ACS مما كتبته عن مكانه أو شكله: راجعه في التصميم. هذه ملاحظة لا تمنع الاعتماد.", notes)
        self.assertFalse(any("«مع مسبح»" in m for m in notes))

    def test_an_edit_with_a_reason_takes_the_item_away(self):
        # B3 and decision 10: the reason is cut off; the version without the pool is not refused.
        for text in ("احذف المسبح لأنه مكلف", "شيل المسبح عشان الصيانة", "ما نبي المسبح لأن الصيانة مكلفة"):
            with self.subTest(text):
                brief, rows, changes = self.follow("فيلا دورين مع مسبح", text)
                self.assertEqual([(r["metric"], r["expected"], r["source_id"]) for r in rows if r.get("key") == "pool"],
                                 [(B.ABSENT_METRIC, 0, "chat:edit")])
                self.assertEqual(changes, [("مسبح", "موجود", "لا يُرسم — كما في طلبك")])
                self.assertEqual(B.check(villa(), rows, brief)[0], [])
                self.assertTrue(B.check(villa(pool=True), rows, brief)[0])
        brief, rows, changes = self.follow("فيلا", "ما نبي دور ثالث لأن الأرض صغيرة")
        self.assertEqual([(r["expected"], r["source_id"]) for r in rows if r["metric"] == B.LEVEL_MAX_METRIC],
                         [(3, "chat:edit")])

    def test_an_unclear_edit_leaves_a_note_never_nothing(self):
        # Decision 10: decision 0 holds in the edit path; the next edit drops the old note.
        brief, rows, changes = self.follow("فيلا دورين مع مسبح", "لا تحط المسبح ورا المجلس")
        self.assertEqual((changes, [r["key"] for r in rows if r["metric"] == B.ABSENT_METRIC]), ([], []))
        note = ("طلبتَ في تعديلك «لا تحط المسبح ورا المجلس»، ولم يتضح هل «المسبح» مستبعد أم مطلوب بما كتبته عنه؛ "
                "لم يُغيّر ACS بسببه شيئًا في المراجعة. اكتب «احذف المسبح» أو «أبقِ المسبح» في تعديل جديد. "
                "هذه ملاحظة لا تمنع الاعتماد.")
        blocking, advisory = B.check(villa(pool=True), rows, brief)
        self.assertEqual(blocking, [])
        self.assertIn(note, [a["message"] for a in advisory])
        later, kept, _ = B.follow_chat_request(villa(), villa(), brief, rows, "كبّر المطبخ إلى 5 × 4")
        self.assertNotIn(note, [a["message"] for a in B.check(villa(pool=True), B.rows_for(kept, later), later)[1]])
        brief, rows, changes = self.follow("فيلا", "ما نبي الدور الثالث وسط البيت")
        self.assertEqual(([r for r in rows if r["metric"] == B.LEVEL_MAX_METRIC], changes), ([], []))
        self.assertIn("طلبتَ في تعديلك «ما نبي الدور الثالث وسط البيت»، ولم يتضح هل «الدور الثالث» مستبعد أم مطلوب بما "
                      "كتبته عنه؛ لم يطبّق ACS بسببه حدًّا لعدد الأدوار.", " ".join(a["message"] for a in B.check(villa(), rows, brief)[1]))

    def test_i_want_you_to_add_lifts_the_cap(self):
        # Decision 12: «أبي/نبي + تضيف/نضيف/تزيد» is an add verb (decision 3).
        for text in ("أبي تضيف دور ثالث", "نبي نضيف دور ثالث", "نبغى تزيد دور ثالث"):
            with self.subTest(text):
                brief, rows, changes = self.follow(CAP_BRIEF, text)
                self.assertEqual([r.get("lifted") for r in rows if r["metric"] == B.LEVEL_MAX_METRIC], [True])
                self.assertEqual(changes, [("عدد الأدوار", "3 أدوار على الأكثر",
                                            "بلا حد أعلى — كما في طلبك الأحدث «%s»" % text)])
                self.assertEqual(B.check(storeys(villa(), 4), rows, brief)[0], [])


# ── D1-80: the negation ends at «و» and a new noun with a size ────────────────

class Scope(unittest.TestCase):
    BRIEF = "فيلا دورين، بدون قبو ومجلس 6 × 5"

    def test_the_basement_is_ruled_out_and_the_majlis_keeps_its_size(self):
        rows = B.extract(self.BRIEF)
        self.assertEqual([(r["key"], r["evidence"]) for r in rows if r["metric"] == B.ABSENT_METRIC],
                         [("basement", "بدون قبو")])
        self.assertEqual([(r["family"], r["sides"]) for r in rows if r["metric"] == "stated_room_size_m"],
                         [("majlis", [6.0, 5.0])])
        self.assertEqual([r["expected"] for r in rows if r["metric"] == "level_count"], [2])

    def test_every_path_holds_both_rows(self):
        designer = AD.requirements_for(None, [], self.BRIEF)
        quick = S.stated_rows({"brief": self.BRIEF, "requirements": []})
        for rows in (designer, quick):
            self.assertIn(("stated_room_size_m", "majlis"), {(r["metric"], r.get("family")) for r in rows})
            self.assertIn((B.ABSENT_METRIC, "basement"), {(r["metric"], r.get("key")) for r in rows})

    def test_the_cases_that_were_right_stay_right(self):
        for brief in ("فيلا دورين، بدون قبو. مجلس رجال 5.75 × 5.50 م", "فيلا دورين بدون قبو\nمجلس 6 × 5",
                      "فيلا دورين، بدون قبو، مجلس 6 × 5"):
            with self.subTest(brief):
                self.assertEqual(len(rows_of(brief, "stated_room_size_m")), 1)
                self.assertEqual(keys(brief, B.ABSENT_METRIC), ["basement"])


# ── the review: a drawn thing the brief rules out blocks ──────────────────────

def room(i, name, role, x, y, w, d):
    return {"id": "r%d" % i, "name": name, "role": role, "rect": [x, y, w, d]}


def villa(basement=False, pool=False, lift=False):
    """The A15 end-to-end villa: two storeys, a pool in its garden, a lift or a basement when asked."""
    g = [room(1, "مجلس", "majlis", 0, 0, 6, 5), room(2, "مطبخ", "kitchen", 6, 0, 4, 4),
         room(3, "صالة", "living", 0, 5, 6, 5), room(4, "حمام", "bathroom", 6, 4, 2, 2)]
    if lift:
        g.append(room(9, "مصعد", "elevator", 8, 4, 2, 2))
    f = [room(5, "غرفة نوم 1", "bedroom", 0, 0, 4, 4), room(6, "غرفة نوم 2", "bedroom", 4, 0, 4, 4),
         room(7, "حمام", "bathroom", 8, 0, 2, 2)]
    m = {"site": {"w": 20, "d": 30}, "wall_t": 0.2, "wall_h": 3.0, "floor_height": 3.5,
         "floors": {"ground": {"rooms": g}, "first": {"rooms": f}},
         "levels": [{"id": "L0", "name": "الدور الأرضي", "template": "ground", "index": 0, "elevation": 0},
                    {"id": "L1", "name": "الدور الأول", "template": "first", "index": 1, "elevation": 3.5}]}
    if pool:
        g.append(room(8, "مسبح", "pool", 0, 12, 4, 8))
    if basement:
        m["floors"]["basement"] = {"rooms": [room(20, "مستودع", "storage", 0, 0, 5, 5),
                                             room(21, "غرفة ألعاب", "living", 5, 0, 5, 5)]}
        m["levels"].insert(0, {"id": "B1", "name": "القبو", "kind": "basement", "template": "basement",
                               "index": -1, "elevation": -3.2})
    return m


def blocks(model, brief):
    rows = AD.requirements_for(None, [], brief)
    return B.check(model, rows, brief)


class EndToEnd(unittest.TestCase):
    """The A15 end-to-end cases, as product behaviour."""

    def test_a_villa_without_the_thing_passes(self):
        for brief in ("فيلا دورين، مابي مسبح", "فيلا دورين، بدون مسبح", "فيلا دورين، ما ودي بمسبح",
                      "فيلا دورين، المسبح ما له داعي", "فيلا دورين، مابي مصعد", "فيلا دورين، بدون مصعد",
                      "فيلا دورين، مسبح لا"):
            with self.subTest(brief):
                self.assertEqual(blocks(villa(), brief)[0], [])

    def test_an_item_said_with_bi_or_li_is_where_the_thing_ruled_out_is(self):
        # FB-04 round 2: «لا يكون بالمسبح سلم» asks for a pool with no ladder; it was a row that
        # the pool be absent, and a design with the pool he asked for was blocked.
        for brief, model in (("فيلا دورين، لا يكون بالمسبح سلم", villa(pool=True)),
                             ("فيلا دورين، بدون سلم للمسبح", villa(pool=True)),
                             ("فيلا دورين، ما نبي للمسبح سور", villa(pool=True)),
                             ("فيلا دورين، ما يكون المسبح داخل الفيلا", villa(pool=True)),
                             ("فيلا دورين، ما يكون للمصعد باب على المجلس", villa(lift=True))):
            with self.subTest(brief):
                self.assertEqual(blocks(model, brief)[0], [])
        # After a word of wanting or needing, «بـ/لـ» marks the thing itself.
        for brief, words in (("فيلا دورين، ما نحتاج للمسبح", "ما نحتاج للمسبح"),
                             ("فيلا دورين، بدون حاجة لمسبح", "بدون حاجة لمسبح")):
            with self.subTest(brief):
                blocking, _ = blocks(villa(pool=True), brief)
                self.assertEqual(len(blocking), 1)
                self.assertIn("كتبتَ في وصفك «%s»" % words, blocking[0]["message"])

    def test_a_pool_asked_and_not_drawn_still_blocks(self):
        blocking, _ = blocks(villa(), "فيلا دورين مع مسبح")
        self.assertEqual(len(blocking), 1)

    def test_a_drawn_pool_or_lift_the_brief_rules_out_blocks_in_his_words(self):
        for brief, model, words in (("فيلا دورين، مابي مسبح", villa(pool=True), "مابي مسبح"),
                                    ("فيلا دورين، بدون مسبح", villa(pool=True), "بدون مسبح"),
                                    ("فيلا دورين، ما ودي بمسبح", villa(pool=True), "ما ودي بمسبح"),
                                    ("فيلا دورين، المسبح ما له داعي", villa(pool=True), "المسبح ما له داعي"),
                                    ("فيلا دورين، مسبح لا", villa(pool=True), "مسبح لا"),
                                    ("فيلا دورين، مابي مصعد", villa(lift=True), "مابي مصعد"),
                                    ("فيلا دورين، بدون مصعد", villa(lift=True), "بدون مصعد")):
            with self.subTest(brief):
                blocking, _ = blocks(model, brief)
                self.assertEqual(len(blocking), 1)
                message = blocking[0]["message"]
                self.assertIn("كتبتَ في وصفك «%s»" % words, message)
                self.assertIn("صحّح التصميم أو غيّر طلبك قبل الاعتماد", message)
                self.assertNotRegex(message, r"[A-Za-z_]{3,}", "plain Arabic, no codes")

    def test_a_drawn_basement_blocks_when_the_brief_rules_it_out(self):
        for brief in ("فيلا دورين، بدون قبو", "فيلا دورين، لا أريد قبو", "فيلا دورين، مابي قبو",
                      "فيلا دورين، مابغى قبو", "فيلا دورين، مانبي قبو", "فيلا دورين، مو لازم قبو",
                      "فيلا دورين، القبو غير مطلوب", "فيلا دورين، القبو مو ضروري", "فيلا دورين، ممنوع القبو",
                      "فيلا دورين، ما له داعي القبو", "فيلا دورين، قبو لا", "فيلا دورين، استغنينا عن القبو"):
            with self.subTest(brief):
                model = villa(basement=True)
                blocking, _ = blocks(model, brief)
                self.assertEqual(len(blocking), 1)
                self.assertIn("وفي التصميم قبو. ", blocking[0]["message"], "its name, never the plan's own id")
                self.assertIn("كتبتَ في وصفك «", blocking[0]["message"])
                # The type review's UNASKED_BASEMENT names his words and blocks too.
                found = [f for f in DZ.storey_findings(model, brief) if f["code"] == "UNASKED_BASEMENT"]
                self.assertEqual([(f["ruled_out"], f["blocking"]) for f in found], [("basement", True)])
                typed = TR.review(model, brief)
                self.assertIn("UNASKED_BASEMENT", {i["code"] for i in typed["blocking"]})

    def test_two_basements_are_two_in_the_note(self):
        """«وفي التصميم قبو (القبو)» for a villa with two: he had «القبو» deleted and was refused still (26 Dec 2026).
        Each is called what every other note calls it."""
        def deep(*names, index=(-2, -1)):
            model = villa(basement=True)
            model["floors"]["deep"] = {"rooms": [room(22, "خزان", "storage", 0, 0, 5, 5)]}
            model["levels"].insert(0, dict(model["levels"][0], id="B2", template="deep", elevation=-6.4))
            for level, name, at in zip(model["levels"], names, index):
                level.update(name=name, index=at)
            return model
        for names, said in ((("القبو الثاني", "القبو"), "القبو الثاني، القبو"), (("B2", "B1"), "القبو الثاني، القبو"),
                            (("", ""), "القبو الثاني، القبو"), (("القبو", "القبو"), "القبو الثاني، القبو"),
                            (("قبو الخزانات", "تسوية"), "قبو الخزانات، تسوية")):
            with self.subTest(names=names):
                model = deep(*names)
                [refused] = blocks(model, "فيلا دورين، بدون قبو")[0]
                self.assertIn("وفي التصميم أكثر من قبو (%s). " % said, refused["message"])
                [ruled] = [f for f in DZ.storey_findings(model, "فيلا دورين، بدون قبو") if f["code"] == "UNASKED_BASEMENT"]
                self.assertEqual(ruled["ar"], "كتبتَ في وصفك «بدون قبو»، وفي التصميم أكثر من قبو (%s). احذفها كلها من التصميم." % said)
                [added] = [f for f in DZ.storey_findings(model, "فيلا دورين") if f["code"] == "UNASKED_BASEMENT"]
                self.assertTrue(added["ar"].startswith("أُضيف إلى التصميم أكثر من قبو (%s) لم تطلبها في وصفك. احذفها كلها" % said), added["ar"])
        same = deep("", "", index=(-1, -1))                     # one number given twice
        self.assertIn("(دوران باسم القبو)", blocks(same, "فيلا دورين، بدون قبو")[0][0]["message"])

    def test_a_storey_asked_for_by_its_own_name_was_asked_for(self):
        """«مع بيسمنت» was answered «أُضيف إلى التصميم قبو لم تطلبه». A name that a room carries too asks for no
        storey: «مواقف لسيارتين» is not a floor of cars under the house (26 Dec 2026)."""
        def told(name, brief, ident="B1"):
            model = villa(basement=True)
            model["levels"][0].update(name=name, id=ident)
            if ident != "B1":
                model["levels"][0].pop("kind")
                model["levels"][0]["template"] = "low"
                model["floors"]["low"] = model["floors"].pop("basement")
            return [f["code"] for f in DZ.storey_findings(model, brief)]
        for ident in ("B1", "L-1"):
            for name, brief in (("بيسمنت", "فيلا دورين مع بيسمنت"), ("القبو", "فيلا دورين وبيسمنت للمواقف"),
                                ("التسوية", "فيلا دورين مع تسوية"), ("دور الخدمات", "فيلا دورين مع دور خدمات"),
                                ("المواقف", "فيلا دورين مع دور مواقف")):
                self.assertEqual(told(name, brief, ident), [], (name, brief, ident))
            for name, brief in (("المواقف", "فيلا دورين مع مواقف لسيارتين"), ("المستودع", "فيلا دورين مع مستودع"),
                                ("التسوية", "فيلا دورين بدون تسوية"), ("التسوية", "فيلا دورين مع تسوية الأرض"),
                                ("التسوية", "فيلا دورين"),
                                ("بيسمنت", "فيلا دورين بدون بيسمنت")):
                self.assertEqual(told(name, brief, ident), ["UNASKED_BASEMENT"], (name, brief, ident))

    def test_a_villa_drawn_with_a_basement_and_mabi_qabu_is_refused_by_the_review(self):
        brief = "فيلا دورين، مابي قبو"
        ws = PlanWorkspace(existing_geometry_verifier)
        rev = ws.propose(villa(basement=True), brief=brief, requirements=AD.requirements_for(None, [], brief),
                         expected_head=None, note="FB-04")
        review = ws.review(rev.id)
        self.assertFalse(review["can_approve"])
        said = [i for i in review["issues"] if "«مابي قبو»" in str(i.get("message"))]
        self.assertEqual(len(said), 1, "said once: the type rule is not said a second time")
        self.assertNotIn("ruled_out", said[0])

    def test_a_basement_asked_for_or_not_mentioned_is_not_refused_by_the_brief(self):
        model = villa(basement=True)
        self.assertEqual(blocks(model, "فيلا دورين مع قبو")[0], [])
        self.assertEqual([f for f in DZ.storey_findings(model, "فيلا دورين مع قبو") if f["code"] == "UNASKED_BASEMENT"], [])
        # Silence stays what it was: the type review's advisory note, an assumption to show.
        silent = "فيلا دورين"
        self.assertEqual(blocks(model, silent)[0], [])
        found = [f for f in DZ.storey_findings(model, silent) if f["code"] == "UNASKED_BASEMENT"]
        self.assertEqual(len(found), 1)
        self.assertNotIn("ruled_out", found[0])
        typed = TR.review(model, silent)
        self.assertNotIn("UNASKED_BASEMENT", {i["code"] for i in typed["blocking"]})
        self.assertIn("UNASKED_BASEMENT", {i["code"] for i in typed["advisory"]})

    def test_an_annex_left_unclear_is_neither_counted_nor_planned(self):
        # Round 3 (decision 4): «بدون قبو وملحق علوي»: until he answers, the annex is no storey of
        # his count and zoning names it in his words, as his words, not a planning assumption.
        brief = "فيلا دورين، بدون قبو وملحق علوي"
        self.assertFalse(B.extra_level(B.plain(brief)))
        self.assertEqual([r["expected"] for r in rows_of(brief, "level_count")], [2])
        annex = villa()
        annex["floors"]["roof"] = {"rooms": [room(30, "غرفة نوم السائق", "bedroom", 0, 0, 4, 4)]}
        annex["levels"].append({"id": "R", "name": "الملحق العلوي", "template": "roof", "index": 2, "elevation": 7})
        [found] = [f for f in DZ.storey_findings(annex, brief) if f.get("kind") == "roof_annex"]
        self.assertEqual((found["code"], found["unclear"]), ("UNASKED_STOREY", "annex"))
        self.assertEqual(found["ar"], "كتبتَ في وصفك «بدون قبو وملحق»، ولم يتضح هل «ملحق» مستبعد أيضًا أم مطلوب، وفي "
                                      "التصميم ملحق علوي. لا يُضاف قبل أن تجيب: احذفه من التصميم، أو اكتب «بدون ملحق» "
                                      "أو «مع ملحق» في الوصف.")
        [said] = [i["message"] for i in TR._dwelling(annex, brief) if i["code"] == "UNASKED_STOREY"]
        self.assertTrue(said.startswith("كتبتَ في وصفك «بدون قبو وملحق»، ولم يتضح هل «ملحق» مستبعد"), said)
        self.assertNotIn(TR.SPEC["assumption_ar"], said)       # his words, not a planning assumption
        _, advisory = B.check(villa(), AD.requirements_for(None, [], brief), brief)
        self.assertEqual([a["requirement_id"] for a in advisory if a["code"] == B.UNCLEAR_CODE], ["brief-unclear-annex"])

    def test_the_storeys_are_found_as_the_type_review_finds_them(self):
        annex = villa()
        annex["floors"]["roof"] = {"rooms": [room(30, "غرفة نوم السائق", "bedroom", 0, 0, 4, 4)]}
        annex["levels"].append({"id": "R", "name": "الملحق العلوي", "template": "roof", "index": 2, "elevation": 7})
        bare_roof = villa()
        bare_roof["floors"]["roof"] = {"rooms": [room(31, "خزان", "tank", 0, 0, 2, 2)]}
        bare_roof["levels"].append({"id": "RF", "name": "السطح", "kind": "roof", "template": "roof", "index": 2})
        mezzanine = villa()
        mezzanine["floors"]["mezz"] = {"rooms": [room(32, "مكتب", "office", 0, 0, 4, 4)]}
        mezzanine["levels"].append({"id": "M", "name": "ميزانين", "template": "mezz", "index": 1, "elevation": 2})
        for model in (villa(), villa(basement=True), annex, bare_roof, mezzanine):
            for level in model["levels"]:
                with self.subTest(level=level["id"]):
                    theirs = DZ.level_kind(model, level)
                    self.assertEqual(B.storey_kind(model, level), theirs if theirs != "storey" else None)
        self.assertEqual(B.absent_found(annex, "annex"), "ملحق (الملحق العلوي)")
        self.assertIsNone(B.absent_found(bare_roof, "annex"))
        self.assertEqual(B.absent_found(mezzanine, "mezzanine"), "ميزانين")


# ── every path ────────────────────────────────────────────────────────────────

POOL_BRIEF = "فيلا دورين، بدون مسبح"
# The quick generator's synthetic plan (test_connected_workspace): a site 20 m wide, one storey.
QUICK_BRIEF = "موقع بعرض 20 متر، بدون مسبح"


def pool_said(items):
    return [i for i in items if "«بدون مسبح»" in str(i.get("message"))]


def workspace_model(pool=False):
    """The connected workspace's synthetic plan (test_connected_workspace.model), a pool beside it."""
    from test_connected_workspace import model
    building = model()
    if pool:
        building["floors"]["ground"]["rooms"].append(
            {"id": "pool", "role": "pool", "name": "مسبح", "walls": "none", "rect": [0, 10, 4, 8],
             "doors": [], "windows": [], "points": []})
    return building


def generate_command(brief, job=JOB):
    return {"action": "generate", "job_id": job, "brief": brief, "expected_head": None,
            "requirements": [{"id": "width", "metric": "site_width_m", "expected": 20, "source": "requested",
                              "evidence": "20", "confirmed": True}],
            "option": "A", "confirmed": True, "max_provider_calls": 3}


class EveryPath(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        db = SQLitePlanStore(Path(self.temp.name) / "plans.sqlite3")
        db.create_project(PROJECT, owner_id=ACTOR)
        self.store = SQLitePlanStoreAdapter(db)

    def tearDown(self):
        self.temp.cleanup()

    def refused(self, rid):
        ws = S.workspace(self.store, PROJECT, ACTOR)
        review = ws.review(rid)
        # Read in his words, the pool he does not want is asked about: no one approves the plan
        # before he accepts this very line, and what the building itself breaks holds as before.
        held = [i for i in review["issues"] if "ask" not in i]
        self.assertEqual(review["can_approve"], not held)
        approve = lambda keys: ws.approve(rid, expected_head=rid, actor_label=ACTOR, confirmed=True, acknowledge_concept_only=True,
                                          acknowledge_unmet=keys)
        said = pool_said(review["issues"])
        self.assertEqual(len(said), 1, review["issues"])
        self.assertTrue(said[0]["ask"]["held_out"] and said[0]["ask"]["own"])
        others = [i["ask"]["key"] for i in review["issues"] if i.get("ask") and i is not said[0]]
        with self.assertRaises(PlanError) as stopped:
            approve(others)
        self.assertEqual(stopped.exception.code, "PLAN_NOT_READY" if held else "UNMET_ACKNOWLEDGEMENT_REQUIRED")
        if not held:
            self.assertEqual(len(approve(others + [said[0]["ask"]["key"]]).accepted), len(others) + 1)
        self.assertEqual(said[0]["code"], "REQUIREMENT_MISMATCH")
        self.assertIn("كتبتَ في وصفك «بدون مسبح»، وفي التصميم مسبح", said[0]["message"])
        shown = pool_said(S.view(self.store, PROJECT, ACTOR)["review_findings"])
        self.assertEqual(len(shown), 1)
        return said[0]

    def test_the_designer_path(self):
        row = {"id": JOB, "expected_head": None, "resume_command": {"brief": POOL_BRIEF, "action": "design"}}
        rid = DW.admit(self.store, PROJECT, ACTOR, row, AD.normalise_building(villa(pool=True)))
        rows = json.loads(S.workspace(self.store, PROJECT, ACTOR).get(rid).requirements_json)
        self.assertIn((B.ABSENT_METRIC, "pool", "بدون مسبح"), {(r["metric"], r.get("key"), r.get("evidence")) for r in rows})
        self.refused(rid)

    def test_the_designer_path_without_a_pool_is_not_refused_for_it(self):
        row = {"id": JOB, "expected_head": None, "resume_command": {"brief": POOL_BRIEF, "action": "design"}}
        rid = DW.admit(self.store, PROJECT, ACTOR, row, AD.normalise_building(villa()))
        self.assertEqual(pool_said(S.workspace(self.store, PROJECT, ACTOR).review(rid)["issues"]), [])

    def test_the_quick_generator(self):
        from test_connected_workspace import Runner
        # FB-15: the quick generation is reviewed before it ends. The drawn pool moves to the
        # site, where the review leaves one note: the customer's own
        # words against it. Nothing in the plan needs repair, so the design is saved, and no one
        # can approve it before he decides (the pool, or his «بدون مسبح», or this line accepted).
        rid = S.generate_and_save(self.store, PROJECT, ACTOR, generate_command(QUICK_BRIEF),
                                  runner=Runner(workspace_model(pool=True)))
        saved = S.workspace(self.store, PROJECT, ACTOR).get(rid).model
        self.assertEqual([g["kind"] for g in saved["site"]["garden"]], ["pool"])
        rows = json.loads(S.workspace(self.store, PROJECT, ACTOR).get(rid).requirements_json)
        self.assertIn((B.ABSENT_METRIC, "pool"), {(r["metric"], r.get("key")) for r in rows})
        self.refused(rid)

    def test_a_written_edit_that_draws_it(self):
        import acs_generation_job as JOBS
        import acs_understand as U
        from test_connected_workspace import Runner
        head = S.generate_and_save(self.store, PROJECT, ACTOR, generate_command(QUICK_BRIEF),
                                   runner=Runner(workspace_model()))
        self.assertEqual(pool_said(S.workspace(self.store, PROJECT, ACTOR).review(head)["issues"]), [],
                         "no pool drawn, nothing said about it")
        mark = "\n\nالنموذج الحالي:\n"

        def provider(prompt, *args, **kwargs):
            building = json.loads(prompt[prompt.index(mark) + len(mark):])
            building["floors"]["ground"]["rooms"].append(
                {"id": "pool", "role": "pool", "name": "مسبح", "walls": "none", "rect": [0, 10, 4, 8],
                 "doors": [], "windows": [], "points": []})
            return json.dumps(building, ensure_ascii=False)
        runner = JOBS.JobRunner(executor="thread")
        with patch("acs_generation_job.default_runner", return_value=runner), \
                patch.object(U, "call_llm", side_effect=provider):
            saved = S.chat_and_save(self.store, PROJECT, ACTOR, {
                "action": "chat_edit", "job_id": EDIT_JOB, "expected_head": head, "confirmed": True,
                "max_provider_calls": 3, "notes": [{"text": "أضف غرفة جلوس خارجية في الحديقة"}]})
        self.assertNotEqual(saved, head)
        self.refused(saved)

    def test_a_plan_read_from_a_file(self):
        import acs_plan_sources as SRC
        from test_connected_workspace import Runner
        from test_plan_read_transcription import command, fixture, picture, read, row
        case = fixture("a_cad_ground")
        case["brief"] += "\n\nبدون مسبح"     # after the brief: its rows' spans still quote it
        building = copy.deepcopy(case["read"])
        # The owner's drawing shows a pool where the recorded read has its last ground room.
        last = next(iter(building["floors"].values()))["rooms"][-1]
        last.update(name="مسبح", role="pool")
        result, _ = read(case, "preserve", building)
        self.assertTrue(any(r.get("role") == "pool" or r.get("name") == "مسبح"
                            for f in result["building"]["floors"].values() for r in f["rooms"]))
        with patch.object(SRC, "read_source", return_value=(row(), picture())):
            rid = S.generate_and_save(self.store, PROJECT, ACTOR, command(case, "preserve"),
                                      runner=Runner(result["building"]))
        rows = json.loads(S.workspace(self.store, PROJECT, ACTOR).get(rid).requirements_json)
        self.assertIn((B.ABSENT_METRIC, "pool"), {(r["metric"], r.get("key")) for r in rows})
        self.refused(rid)

    def test_the_owner_may_keep_what_was_drawn(self):
        row = {"id": JOB, "expected_head": None, "resume_command": {"brief": POOL_BRIEF, "action": "design"}}
        rid = DW.admit(self.store, PROJECT, ACTOR, row, AD.normalise_building(villa(pool=True)))
        said = self.refused(rid)
        head = S.accept_design_value(self.store, PROJECT, ACTOR, {
            "action": "accept_design_value", "expected_head": rid, "requirement_id": said["requirement_id"],
            "confirmed": True})["head"]
        ws = S.workspace(self.store, PROJECT, ACTOR)
        after = {r["id"]: r for r in json.loads(ws.get(head).requirements_json)}[said["requirement_id"]]
        self.assertEqual((after["expected"], after["source_id"]), (1, "review:owner"))
        self.assertEqual(pool_said(ws.review(head)["issues"]), [])
        self.assertIn("قرار المالك في المراجعة (بدل لا يُرسم — كما في وصفك)", ws.get(head).brief)


# ── a written edit that rules something out, or asks for it back ─────────────

class EveryPathPlaced(unittest.TestCase):
    """«لا يكون بالمسبح سلم» on the designer path: the pool he asked for is no requirement
    to leave it out, and the review holds nothing against it."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        db = SQLitePlanStore(Path(self.temp.name) / "plans.sqlite3")
        db.create_project(PROJECT, owner_id=ACTOR)
        self.store = SQLitePlanStoreAdapter(db)

    def tearDown(self):
        self.temp.cleanup()

    def test_the_designer_path_keeps_the_pool(self):
        for brief in ("فيلا دورين، لا يكون بالمسبح سلم", "فيلا دورين، ما يكون المسبح داخل الفيلا"):
            with self.subTest(brief):
                row = {"id": JOB, "expected_head": None, "resume_command": {"brief": brief, "action": "design"}}
                rid = DW.admit(self.store, PROJECT, ACTOR, row, AD.normalise_building(villa(pool=True)))
                rows = json.loads(S.workspace(self.store, PROJECT, ACTOR).get(rid).requirements_json)
                self.assertNotIn(B.ABSENT_METRIC, {r["metric"] for r in rows})
                issues = S.workspace(self.store, PROJECT, ACTOR).review(rid)["issues"]
                self.assertEqual([i for i in issues if "المسبح" in str(i.get("message"))], [])


class ChatRequests(unittest.TestCase):
    def follow(self, brief, text):
        rows = AD.requirements_for(None, [], brief)
        return B.follow_chat_request(villa(), villa(), brief, rows, text)

    def test_remove_the_pool_becomes_a_row_the_design_must_meet(self):
        brief, rows, changes = self.follow("فيلا دورين مع مسبح", "احذف المسبح")
        pool = [r for r in rows if r.get("key") == "pool"]
        self.assertEqual([(r["metric"], r["expected"], r["source_id"]) for r in pool], [(B.ABSENT_METRIC, 0, "chat:edit")])
        self.assertEqual(len(changes), 1)
        self.assertIn("طلبك في التعديل بالكتابة", brief)
        blocking, _ = B.check(villa(pool=True), rows, brief)
        self.assertIn("طلبتَ في تعديلك ألّا يكون في التصميم مسبح، وفيه مسبح.", " ".join(b["message"] for b in blocking))

    def test_take_out_the_lift_please(self):
        _, rows, _ = self.follow("فيلا دورين مع مصعد", "شيل المصعد لو سمحت")
        self.assertEqual([r["metric"] for r in rows if r.get("key") == "elevator"], [B.ABSENT_METRIC])

    def test_add_a_basement_lifts_the_rule(self):
        brief, rows, changes = self.follow("فيلا دورين، بدون قبو", "أضف قبو")
        basement = [r for r in rows if r.get("key") == "basement"]
        self.assertEqual([(r["metric"], r["expected"]) for r in basement], [(B.ABSENT_METRIC, 1)])
        self.assertEqual(B.check(villa(basement=True), rows, brief)[0], [])

    def test_add_the_third_storey_lifts_the_cap_in_both_his_words(self):
        # Round 3 (decision 3): his newer word replaces the cap for the project; no dead end.
        from types import SimpleNamespace
        from acs_plan_projection import _requirements
        brief, rows, changes = self.follow(CAP_BRIEF, "أضف دور ثالث")
        [cap] = [r for r in rows if r["metric"] == B.LEVEL_MAX_METRIC]
        self.assertEqual((cap["lifted"], cap["expected"], cap["source_id"], cap["shown"]),
                         (True, None, B.CHAT_SOURCE, "بلا حد أعلى — كما في طلبك الأحدث «أضف دور ثالث»"))
        self.assertEqual(changes, [("عدد الأدوار", "3 أدوار على الأكثر", cap["shown"])])
        _requirements(SimpleNamespace(requirements_json=json.dumps(rows, ensure_ascii=False), brief=brief))
        blocking, advisory = B.check(storeys(villa(), 4), rows, brief)
        self.assertEqual(blocking, [])
        self.assertIn("كتبتَ في وصفك «بدون دور ثالث»، ثم طلبتَ في تعديلك «أضف دور ثالث». اعتمد ACS طلبك الأحدث: لم يعد "
                      "عدد الأدوار محدودًا بما فهمناه من وصفك، وهو 3 أدوار على الأكثر (الأرضي والأول والثاني). هذه "
                      "ملاحظة لا تمنع الاعتماد.", [a["message"] for a in advisory])
        # It stays lifted through the next edit, and the brief's words do not bring the cap back.
        later, kept, _ = B.follow_chat_request(villa(), villa(), brief, rows, "كبّر المطبخ إلى 5 × 4")
        self.assertEqual([r.get("lifted") for r in B.rows_for(kept, later) if r["metric"] == B.LEVEL_MAX_METRIC], [True])
        # A storey he only names, or one under the cap, lifts nothing.
        for text in ("أضف غرفة نوم في الدور الثالث", "أضف دور ثاني"):
            with self.subTest(text):
                _, rows, changes = self.follow(CAP_BRIEF, text)
                self.assertEqual(([r.get("lifted") for r in rows if r["metric"] == B.LEVEL_MAX_METRIC], changes),
                                 ([None], []))

    def test_only_a_verb_of_adding_or_raising_lifts_the_cap(self):
        # Round 5 (decision 3, replacing round 4's F4): an imperative add or raise verb at the head
        # of the clause is his newer request: it replaces the cap, with a note quoting both.
        for text in ("أضف دور ثالث", "ضيف دور ثالث", "أضف دورًا ثالثًا", "زد عدد الأدوار إلى 4", "زيد دور ثالث",
                     "زوّد دور ثالث", "ارفع عدد الأدوار إلى 4", "لو سمحت أضف دور ثالث"):
            with self.subTest(text):
                brief, rows, changes = self.follow(CAP_BRIEF, text)
                self.assertEqual([r.get("lifted") for r in rows if r["metric"] == B.LEVEL_MAX_METRIC], [True])
                self.assertEqual(changes, [("عدد الأدوار", "3 أدوار على الأكثر",
                                            "بلا حد أعلى — كما في طلبك الأحدث «%s»" % text)])
                blocking, advisory = B.check(storeys(villa(), 4), rows, brief)
                self.assertEqual(blocking, [])
                self.assertIn("كتبتَ في وصفك «بدون دور ثالث»، ثم طلبتَ في تعديلك «%s». اعتمد ACS طلبك الأحدث" % text,
                              " ".join(a["message"] for a in advisory))
        for text in ("اجعلها 3 أدوار", "أضف دور ثاني", "أضف غرفة نوم في الدور الثالث"):
            with self.subTest(text):
                brief, rows, changes = self.follow(CAP_BRIEF, text)
                self.assertEqual(changes, [])
                self.assertEqual(len(B.check(storeys(villa(), 4), rows, brief)[0]), 1)

    def test_a_count_or_a_storey_asked_for_otherwise_is_asked_about(self):
        # Round 5 (decision 3) with round 3 (decision 2): «اجعلها 4 أدوار» does not lift the cap; it
        # is asked about. The review notes both his words and holds the design to neither.
        for text in ("اجعلها 4 أدوار", "خلها 4 أدوار", "نبيها 4 أدوار", "نبي دور ثالث", "نبي دورًا ثالثًا"):
            with self.subTest(text):
                brief, rows, changes = self.follow(CAP_BRIEF, text)
                [cap] = [r for r in rows if r["metric"] == B.LEVEL_MAX_METRIC]
                self.assertEqual((cap.get("lifted"), cap["expected"], cap.get("conflict"), cap.get("asked")),
                                 (None, 3, 4, text))
                self.assertEqual(changes, [])
                blocking, advisory = B.check(storeys(villa(), 4), rows, brief)
                self.assertEqual(blocking, [])
                self.assertIn("كتبتَ في وصفك «بدون دور ثالث»، وفهمنا منه 3 أدوار على الأكثر (الأرضي والأول والثاني)، "
                              "وطلبتَ في تعديلك «%s»؛ ولم يتضح عدد الأدوار المطلوب" % text,
                              " ".join(a["message"] for a in advisory))

    def test_a_question_a_complaint_or_a_step_down_lifts_nothing(self):
        # Round 5 (decision 3): the reviewer's r4_chat.py phrases and their kin keep the cap.
        for text in ("ليش صارت 4 أدوار؟ نبيها 3 بس", "قللها من 4 أدوار إلى 3", "التصميم طلع 4 أدوار وهذا غلط",
                     "لا تخليها 4 أدوار", "نبي الدور الثالث يكون سطح بس", "كيف صارت 4 أدوار", "لماذا 4 أدوار",
                     "ما طلبت 4 أدوار", "نزّلها إلى 3 أدوار"):
            with self.subTest(text):
                brief, rows, changes = self.follow(CAP_BRIEF, text)
                [cap] = [r for r in rows if r["metric"] == B.LEVEL_MAX_METRIC]
                self.assertEqual((cap.get("lifted"), cap["expected"], cap.get("conflict"), changes), (None, 3, None, []))
                self.assertEqual(len(B.check(storeys(villa(), 4), rows, brief)[0]), 1)

    def test_a_room_on_a_storey_in_an_edit_is_no_cap(self):
        # Round 5 (decision 4): «شيل غرف الدور الثاني» is about the rooms, not the storey.
        for text in ("شيل غرف الدور الثاني", "الغ مطبخ الدور الثاني", "احذف حمام الدور الثاني", "شيل درج الدور الثالث"):
            with self.subTest(text):
                brief, rows, changes = self.follow("فيلا أرضي وأول وثاني", text)
                self.assertEqual([r for r in rows if r["metric"] == B.LEVEL_MAX_METRIC], [])
                self.assertEqual(B.check(storeys(villa(), 3), rows, brief)[0], [])
        brief, rows, _ = self.follow("فيلا أرضي وأول وثاني", "احذف الدور الثاني")
        self.assertEqual([r["expected"] for r in rows if r["metric"] == B.LEVEL_MAX_METRIC], [2])

    def test_a_cap_stated_in_an_edit_is_kept(self):
        # Round 4 (F4): «ما نبي دور ثالث» or «احذف الدور الثالث» in an edit caps the storeys,
        # exactly as «بدون قبو» in an edit rules the basement out.
        for text in ("ما نبي دور ثالث", "احذف الدور الثالث"):
            with self.subTest(text):
                brief, rows, changes = self.follow("فيلا", text)
                [cap] = [r for r in rows if r["metric"] == B.LEVEL_MAX_METRIC]
                self.assertEqual((cap["expected"], cap["source_id"]), (3, B.CHAT_SOURCE))
                self.assertEqual(len(changes), 1)
                self.assertEqual(len(B.check(storeys(villa(), 4), rows, brief)[0]), 1)
                self.assertEqual(B.check(storeys(villa(), 3), rows, brief)[0], [])

    def test_a_cap_stated_in_an_edit_is_said_in_his_edit_words(self):
        # Round 5 (decision 5): «طلبتَ في تعديلك «…»» with his own words, whole; never ACS's
        # label inside the quote, never credited to the brief.
        for brief0, text, n, said in (("فيلا", "ما نبي دور ثالث", 4, "ما نبي دور ثالث"),
                                      ("فيلا أرضي وأول وثاني", "احذف الدور الثاني", 3, "احذف الدور الثاني"),
                                      ("فيلا", "كبّر المطبخ إلى 5 × 4، وما نبي دور ثالث", 4, "وما نبي دور ثالث")):
            with self.subTest(text):
                brief, rows, _ = self.follow(brief0, text)
                [message] = [b["message"] for b in B.check(storeys(villa(), n), rows, brief)[0]]
                self.assertTrue(message.startswith("طلبتَ في تعديلك «%s»، وفهمنا منه " % said), message)
                self.assertNotIn("كتبتَ في وصفك", message)
                self.assertNotIn("هكذا فهمنا", message)
                self.assertNotIn("عدد الأدوار:", message)
        # A quote too long for the message is cut between words, never inside one.
        text = " ".join(["ما نبي دور ثالث"] + ["والحديقة واسعة ومظللة"] * 8)
        cut = B._cut_words(text)
        self.assertTrue(cut.endswith("…") and len(cut) <= 81, cut)
        self.assertTrue(text.startswith(cut[:-1]) and text[len(cut) - 1] == " ", cut)
        self.assertEqual(B._cut_words("ما نبي دور ثالث"), "ما نبي دور ثالث")

    def test_moving_an_item_keeps_it(self):
        # Round 4 (F1): «شيل X من … وحطه …» moves X; it does not remove it.
        for text in ("شيل المسبح من الواجهة وحطه ورا البيت", "شيل المسبح من قدام وخله ورا", "انقل المسبح من الأمام إلى الخلف"):
            with self.subTest(text):
                brief, rows, changes = self.follow("فيلا دورين مع مسبح", text)
                self.assertEqual([r for r in rows if r.get("metric") == B.ABSENT_METRIC], [])
                self.assertEqual(B.check(villa(pool=True), rows, brief)[0], [])

    def test_what_keeps_or_counts_is_no_ruling_out(self):
        for brief, text in (("فيلا دورين مع مسبح", "بدون تغيير المسبح، كبّر المطبخ إلى 5 × 4"),
                            ("فيلا دورين مع مصعد", "لا تشيل المصعد"),
                            ("فيلا دورين فيها 5 غرف نوم", "احذف غرفتي نوم")):
            with self.subTest(text):
                _, rows, _ = self.follow(brief, text)
                self.assertEqual([r for r in rows if r.get("metric") == B.ABSENT_METRIC], [])


# ── S0-03: a ruled-out basement is not offered for the parking ───────────────

class NoBasementParking(unittest.TestCase):
    PLOT = {"streets": ["N"], "parking": {"placement": "front_setback"}}

    def shortfall(self, brief):
        from test_plot_rules import program
        with self.assertRaises(PlanError) as caught:
            P.resolve(self.PLOT, brief, program(), "C")
        self.assertEqual(caught.exception.code, "PLOT_PARKING_DOES_NOT_FIT")
        return str(caught.exception)

    def test_the_basement_is_not_offered_when_the_brief_rules_it_out(self):
        for brief, words in (("عمارة سكنية، بدون قبو", "بدون قبو"), ("عمارة سكنية، مابي قبو", "مابي قبو"),
                             ("عمارة سكنية، القبو ماله داعي", "القبو ماله داعي")):
            with self.subTest(brief):
                said = self.shortfall(brief)
                self.assertNotIn("«في قبو»", said)
                self.assertIn("«%s»" % P.NO_BASEMENT_CHOICE, said)
                self.assertIn("لا نقترح القبو لأن وصفك يقول «%s»" % words, said)

    def test_the_question_is_unchanged_otherwise(self):
        self.assertIn("«تحت المبنى» (بيلوتي) أو «في قبو».", self.shortfall("عمارة"))
        self.assertIn("«في قبو»", self.shortfall("عمارة سكنية مع قبو"))

    def test_no_parking_drawn_says_why_no_basement_is_proposed(self):
        from test_plot_rules import NO_PARKING, program
        said = [a for a in P.resolve(NO_PARKING, "عمارة سكنية، بدون قبو", program(), "C")["assumptions"] if "موقف" in a]
        self.assertTrue(any("لا نقترح القبو لأن وصفك يقول «بدون قبو»" in a and "في قبو" not in a for a in said))
        plain = [a for a in P.resolve(NO_PARKING, "عمارة", program(), "C")["assumptions"] if "موقف" in a]
        self.assertTrue(any("وفّرها في قبو أو حل آخر قبل الترخيص." in a for a in plain))

    def test_the_answers_are_not_changed(self):
        from test_plot_rules import NO_PARKING, program
        before = P.resolve(NO_PARKING, "عمارة", program(), "C")
        after = P.resolve(NO_PARKING, "عمارة سكنية، بدون قبو", program(), "C")
        for key in ("parking", "envelope", "envelope_faces", "setbacks_m"):
            self.assertEqual(before[key], after[key], key)


# ── FB-04 round 2: «بدون دور ثالث» caps the storeys (GM decision 4) ──────────

def storeys(model, n):
    """``model`` with ``n`` storeys: its top storey's template repeated above it, under its roof."""
    model = copy.deepcopy(model)
    levels = [lv for lv in model["levels"] if lv.get("kind") != "roof"]
    roof = [lv for lv in model["levels"] if lv.get("kind") == "roof"]
    height = model.get("floor_height") or 3.5
    while len(levels) < n:
        i = len(levels)
        levels.append({"id": "L%d" % i, "name": "الدور %d" % i, "template": levels[-1]["template"],
                       "index": i, "elevation": height * i})
    for i, lv in enumerate(roof, len(levels)):
        lv.update(index=i, elevation=height * i)
    model["levels"] = levels + roof
    return model


CAP_BRIEF = "فيلا، بدون دور ثالث"


class StoreyCap(unittest.TestCase):
    def cap(self, rows):
        return [(r["expected"], r["evidence"], r["label"], r["shown"]) for r in rows if r["metric"] == B.LEVEL_MAX_METRIC]

    def test_the_row_in_his_words_on_every_reader(self):
        # Round 3: the ground floor and the orders above it; the count is our reading, said so.
        want = [(3, "بدون دور ثالث", "عدد الأدوار",
                 "3 أدوار على الأكثر (الأرضي والأول والثاني) — هكذا فهمنا «بدون دور ثالث»")]
        self.assertEqual(self.cap(B.extract(CAP_BRIEF)), want)
        self.assertTrue(B.every_path(rows_of(CAP_BRIEF, B.LEVEL_MAX_METRIC)[0]))
        self.assertEqual(self.cap(AD.requirements_for(None, [], CAP_BRIEF)), want)            # the designer
        self.assertEqual(self.cap(S.stated_rows({"brief": CAP_BRIEF, "requirements": []})), want)  # quick
        self.assertEqual(self.cap(S.stated_rows({"brief": CAP_BRIEF, "source_id": "s"})), want)   # a file
        self.assertEqual(self.cap(B.rows_for([], CAP_BRIEF)), want)                           # any version
        for brief, n in (("فيلا، ما نبي دور رابع", 4), ("فيلا، مابي دور خامس", 5), ("فيلا، الدور الثالث لا", 3),
                         ("فيلا، بلا دور ثالث", 3), ("فيلا، لا نريد طابق ثالث", 3), ("فيلا، بدون دور ثاني", 2)):
            with self.subTest(brief):
                self.assertEqual([r["expected"] for r in rows_of(brief, B.LEVEL_MAX_METRIC)], [n])

    def test_a_design_over_the_cap_blocks_in_his_words(self):
        rows = AD.requirements_for(None, [], CAP_BRIEF)
        self.assertEqual(B.check(villa(), rows, CAP_BRIEF)[0], [])
        self.assertEqual(B.check(storeys(villa(), 3), rows, CAP_BRIEF)[0], [])
        [block] = B.check(storeys(villa(), 4), rows, CAP_BRIEF)[0]
        self.assertEqual(block["message"], "كتبتَ في وصفك «بدون دور ثالث»، وفهمنا منه 3 أدوار على الأكثر (الأرضي والأول "
                                           "والثاني)، وفي التصميم 4 أدوار: الدور الأرضي (L0)، الدور الأول (L1)، الدور 2 "
                                           "(L2)، الدور 3 (L3). صحّح التصميم أو غيّر طلبك قبل الاعتماد.")
        # A basement or a roof annex is no storey of the count.
        self.assertEqual(B.check(villa(basement=True), rows, CAP_BRIEF)[0], [])

    def test_his_count_wins_when_it_agrees(self):
        brief = "فيلا دورين، بدون دور ثالث"
        self.assertEqual([r["expected"] for r in rows_of(brief, "level_count")], [2])
        self.assertEqual(rows_of(brief, B.LEVEL_MAX_METRIC), [])
        self.assertEqual(self.cap(S.stated_rows({"brief": brief, "requirements": []})), [])
        self.assertEqual(B.unclear_items(brief), [])
        self.assertEqual(DZ.stated_storeys(brief), 2, "«دور ثالث» ruled out names no storey of the villa")
        self.assertIsNone(DZ.stated_storeys(CAP_BRIEF))
        # Round 3 (decision 5): the floor list beside a negation in another clause is read by the
        # server as by the page, and his count wins there too.
        listed = "فيلا أرضي وأول، بدون دور ثالث"
        self.assertEqual([r["expected"] for r in rows_of(listed, "level_count")], [2])
        self.assertEqual(self.cap(B.rows_for(AD.requirements_for(None, [], listed), listed)), [])
        for brief in ("فيلا أرضي وأول بدون مسبح", "فيلا أرضي، وأول، بدون قبو"):      # set aside on both
            self.assertEqual(rows_of(brief, "level_count"), [], brief)
        # A revision that holds no count of his (a plan read from a file) still holds the cap.
        self.assertEqual(self.cap(B.rows_for([], listed))[0][0], 3)
        # «فيلا ثلاث أدوار، بدون دور ثالث»: three is the cap, so his count agrees and wins.
        agrees = "فيلا ثلاث أدوار، بدون دور ثالث"
        self.assertEqual(([r["expected"] for r in rows_of(agrees, "level_count")], rows_of(agrees, B.LEVEL_MAX_METRIC),
                          B.unclear_items(agrees)), ([3], [], []))

    def test_a_count_above_it_is_asked_never_picked(self):
        brief = "فيلا أربعة أدوار، بدون دور ثالث"
        self.assertEqual([r["expected"] for r in rows_of(brief, "level_count")], [4])
        self.assertEqual(rows_of(brief, B.LEVEL_MAX_METRIC), [])
        [item] = B.unclear_items(brief)
        self.assertEqual(B.unclear_question(item), "كتبتَ «أربعة أدوار» و«بدون دور ثالث»: كم عدد الأدوار المطلوب؟ "
                                                   "اكتب العدد الذي تريده في الوصف أو في حقل عدد الأدوار.")
        _, advisory = B.check(villa(), AD.requirements_for(None, [], brief), brief)
        said = [a for a in advisory if a["code"] == B.UNCLEAR_CODE]
        self.assertEqual([(a["requirement_id"], a["severity"]) for a in said], [("brief-level-cap", "advisory")])
        self.assertEqual(said[0]["message"], "كتبتَ في وصفك «أربعة أدوار» و«بدون دور ثالث»، ولم يتضح عدد الأدوار المطلوب، "
                                             "فلم يطبّق ACS الحد الأعلى للأدوار على التصميم. اكتب العدد الذي تريده. "
                                             "هذه ملاحظة لا تمنع الاعتماد.")

    def test_a_count_typed_above_it_is_asked_never_silent(self):
        # Round 3 (decision 2): the form's count above the cap is a conflict, noted in both his
        # words on every reader of the version; the page asks before any paid call
        # (test_negation_parity.mjs).
        form = {"id": "f", "metric": "level_count", "expected": 4, "source": "requested", "source_id": "brief:form",
                "evidence": "عدد الأدوار: 4"}
        note = ("كتبتَ في وصفك «بدون دور ثالث»، وفهمنا منه 3 أدوار على الأكثر (الأرضي والأول والثاني)، وفي حقل عدد "
                "الأدوار 4؛ ولم يتضح عدد الأدوار المطلوب، فلم يطبّق ACS هذا الحد على التصميم. اكتب العدد الذي تريده. "
                "هذه ملاحظة لا تمنع الاعتماد.")
        for rows in (AD.requirements_for(None, [], CAP_BRIEF) + [form], [form],
                     S.stated_rows({"brief": CAP_BRIEF, "requirements": [form]})):
            with self.subTest(len(rows)):
                blocking, advisory = B.check(storeys(villa(), 4), rows, CAP_BRIEF)
                self.assertEqual(blocking, [])
                self.assertIn(note, [a["message"] for a in advisory])
        # A count at or under the cap is his and agrees: no note, and the cap holds.
        agrees = dict(form, expected=3, evidence="عدد الأدوار: 3")
        rows = AD.requirements_for(None, [], CAP_BRIEF) + [agrees]
        self.assertEqual([a for a in B.check(storeys(villa(), 3), rows, CAP_BRIEF)[1] if "حقل عدد" in a["message"]], [])
        self.assertEqual(len(B.check(storeys(villa(), 4), rows, CAP_BRIEF)[0]), 1)

    def test_the_owner_may_keep_the_storeys_drawn(self):
        rows = AD.requirements_for(None, [], CAP_BRIEF)
        cap = rows_of(CAP_BRIEF, B.LEVEL_MAX_METRIC)[0]
        self.assertEqual(B.design_value(storeys(villa(), 4), cap, CAP_BRIEF), 4)
        self.assertEqual(B.shown(cap, 4), "4 أدوار — كما في التصميم")
        kept = [dict(r, expected=4) if r["metric"] == B.LEVEL_MAX_METRIC else r for r in rows]
        self.assertEqual(B.check(storeys(villa(), 4), kept, CAP_BRIEF)[0], [])


# The brief of every path below: three storeys at most, no basement, and a pool asked about.
STOREY_BRIEF = "موقع بعرض 20 متر، بدون دور ثالث، بدون قبو ومسبح"


def storeys_said(items):
    return [i for i in items if "«بدون دور ثالث»" in str(i.get("message"))]


class EveryPathStoreys(EveryPath):
    """GM decisions 3 and 4 on every path: the cap blocks a fourth storey in his words (round 3:
    the ground floor and the orders above it), and the pool he left unclear is a note in his
    words, never a row."""
    def refused_storeys(self, rid):
        ws = S.workspace(self.store, PROJECT, ACTOR)
        rows = json.loads(ws.get(rid).requirements_json)
        self.assertIn((B.LEVEL_MAX_METRIC, 3), {(r["metric"], r.get("expected")) for r in rows})
        self.assertNotIn("pool", {r.get("key") for r in rows})
        review = ws.review(rid)
        self.assertFalse(review["can_approve"])
        said = storeys_said(review["issues"])
        self.assertEqual(len(said), 1, review["issues"])
        self.assertEqual(said[0]["code"], "REQUIREMENT_MISMATCH")
        self.assertIn("كتبتَ في وصفك «بدون دور ثالث»، وفهمنا منه 3 أدوار على الأكثر (الأرضي والأول والثاني)، "
                      "وفي التصميم 4 أدوار", said[0]["message"])
        self.asked(review)
        return said[0]

    def asked(self, review):
        notes = [a for a in review.get("advisories", []) if a.get("code") == B.UNCLEAR_CODE]
        self.assertEqual([(a["requirement_id"], a["severity"]) for a in notes], [("brief-unclear-pool", "advisory")])
        self.assertIn("كتبتَ في وصفك «بدون قبو ومسبح»", notes[0]["message"])

    def test_the_designer_path(self):
        row = {"id": JOB, "expected_head": None, "resume_command": {"brief": STOREY_BRIEF, "action": "design"}}
        rid = DW.admit(self.store, PROJECT, ACTOR, row, AD.normalise_building(storeys(villa(), 4)))
        self.refused_storeys(rid)

    def test_the_designer_path_without_a_pool_is_not_refused_for_it(self):
        row = {"id": JOB, "expected_head": None, "resume_command": {"brief": STOREY_BRIEF, "action": "design"}}
        rid = DW.admit(self.store, PROJECT, ACTOR, row, AD.normalise_building(villa()))
        review = S.workspace(self.store, PROJECT, ACTOR).review(rid)
        self.assertEqual(storeys_said(review["issues"]), [])
        self.asked(review)

    def test_the_quick_generator(self):
        from test_connected_workspace import Runner
        # FB-15: four storeys against «بدون دور ثالث» end the quick generation «needs
        # repair», the draft saved, and its list says the negation in his words.
        with self.assertRaises(S.PlanNeedsRepair) as needs:
            S.generate_and_save(self.store, PROJECT, ACTOR, generate_command(STOREY_BRIEF),
                                runner=Runner(storeys(workspace_model(), 4)))
        rid = needs.exception.revision_id
        self.assertTrue(any("«بدون دور ثالث»" in b["message"] for b in needs.exception.blocking),
                        needs.exception.blocking)
        self.refused_storeys(rid)

    def test_a_written_edit_that_draws_it(self):
        import acs_generation_job as JOBS
        import acs_understand as U
        from test_connected_workspace import Runner
        head = S.generate_and_save(self.store, PROJECT, ACTOR, generate_command(STOREY_BRIEF),
                                   runner=Runner(workspace_model()))
        self.assertEqual(storeys_said(S.workspace(self.store, PROJECT, ACTOR).review(head)["issues"]), [])
        mark = "\n\nالنموذج الحالي:\n"

        def provider(prompt, *args, **kwargs):
            building = json.loads(prompt[prompt.index(mark) + len(mark):])
            return json.dumps(storeys(building, 4), ensure_ascii=False)
        runner = JOBS.JobRunner(executor="thread")
        with patch("acs_generation_job.default_runner", return_value=runner), \
                patch.object(U, "call_llm", side_effect=provider):
            saved = S.chat_and_save(self.store, PROJECT, ACTOR, {
                "action": "chat_edit", "job_id": EDIT_JOB, "expected_head": head, "confirmed": True,
                "max_provider_calls": 3, "notes": [{"text": "أضف غرفة جلوس خارجية في الحديقة"}]})
        self.assertNotEqual(saved, head)
        self.refused_storeys(saved)

    def test_a_written_edit_that_adds_the_storey(self):
        # Round 3 (decision 3): «أضف دور ثالث» is his newer word: the version is not refused for
        # it, and its review says so in both his words.
        import acs_generation_job as JOBS
        import acs_understand as U
        from test_connected_workspace import Runner
        head = S.generate_and_save(self.store, PROJECT, ACTOR, generate_command(STOREY_BRIEF),
                                   runner=Runner(workspace_model()))
        mark = "\n\nالنموذج الحالي:\n"

        def provider(prompt, *args, **kwargs):
            building = json.loads(prompt[prompt.index(mark) + len(mark):])
            return json.dumps(storeys(building, 4), ensure_ascii=False)
        runner = JOBS.JobRunner(executor="thread")
        with patch("acs_generation_job.default_runner", return_value=runner), \
                patch.object(U, "call_llm", side_effect=provider):
            saved = S.chat_and_save(self.store, PROJECT, ACTOR, {
                "action": "chat_edit", "job_id": EDIT_JOB, "expected_head": head, "confirmed": True,
                "max_provider_calls": 3, "notes": [{"text": "أضف دور ثالث"}]})
        review = S.workspace(self.store, PROJECT, ACTOR).review(saved)
        self.assertEqual(storeys_said(review["issues"]), [])
        self.assertTrue(any("ثم طلبتَ في تعديلك «أضف دور ثالث». اعتمد ACS طلبك الأحدث" in str(a.get("message"))
                            for a in review.get("advisories", [])), review.get("advisories"))

    def test_a_plan_read_from_a_file(self):
        import acs_plan_sources as SRC
        from test_connected_workspace import Runner
        from test_plan_read_transcription import command, fixture, picture, read, row
        case = fixture("a_cad_ground")
        # His form states no storey count here: the brief's own words hold the storeys.
        case["brief"] = case["brief"][:case["brief"].index("عدد الأدوار")].rstrip() + "\n\nبدون دور ثالث، بدون قبو ومسبح"
        case["requirements"] = [r for r in case["requirements"] if r["metric"] != "level_count"]
        result, _ = read(case, "preserve", storeys(case["read"], 4))
        with patch.object(SRC, "read_source", return_value=(row(), picture())):
            rid = S.generate_and_save(self.store, PROJECT, ACTOR, command(case, "preserve"),
                                      runner=Runner(result["building"]))
        self.refused_storeys(rid)

    def test_the_owner_may_keep_what_was_drawn(self):
        row = {"id": JOB, "expected_head": None, "resume_command": {"brief": STOREY_BRIEF, "action": "design"}}
        rid = DW.admit(self.store, PROJECT, ACTOR, row, AD.normalise_building(storeys(villa(), 4)))
        said = self.refused_storeys(rid)
        head = S.accept_design_value(self.store, PROJECT, ACTOR, {
            "action": "accept_design_value", "expected_head": rid, "requirement_id": said["requirement_id"],
            "confirmed": True})["head"]
        ws = S.workspace(self.store, PROJECT, ACTOR)
        after = {r["id"]: r for r in json.loads(ws.get(head).requirements_json)}[said["requirement_id"]]
        self.assertEqual((after["expected"], after["source_id"]), (4, "review:owner"))
        self.assertEqual(storeys_said(ws.review(head)["issues"]), [])




class Contradictions(unittest.TestCase):
    """FB-37 (D1-38): two counts for the same rooms, or an item ruled out and asked for in
    the same brief, are asked before any paid run and noted in the review; neither number
    nor reading is picked for him."""

    def test_two_bedroom_counts_are_asked(self):
        brief = "فيلا دورين، خمس غرف نوم ومجلس، المجموع ٤ غرف نوم"
        self.assertEqual([r["expected"] for r in rows_of(brief, "stated_room_count") if r.get("family") == "bedroom"], [])
        [item] = B.unclear_items(brief)
        self.assertEqual(B.unclear_question(item), "كتبتَ «خمس غرف نوم» و«٤ غرف نوم»: كم عدد غرف النوم المطلوب؟ "
                                                   "اكتب العدد الذي تريده مرة واحدة في الوصف.")
        _, advisory = B.check(villa(), AD.requirements_for(None, [], brief), brief)
        said = [a for a in advisory if a["code"] == B.UNCLEAR_CODE]
        self.assertEqual([(a["requirement_id"], a["severity"]) for a in said],
                         [("brief-conflict-count-bedroom", "advisory")])
        self.assertEqual(said[0]["message"], "كتبتَ في وصفك «خمس غرف نوم» و«٤ غرف نوم»، ولم يتضح عدد غرف النوم "
                                             "المطلوب، فلم يُعدّ في المراجعة. اكتب العدد الذي تريده مرة واحدة في "
                                             "الوصف. هذه ملاحظة لا تمنع الاعتماد.")

    def test_counts_that_add_up_or_sit_in_their_floors_are_not_asked(self):
        for brief in ("فيلا دورين، 4 غرف نوم، الأرضي غرفتين نوم والأول غرفتين نوم",
                      "فيلا دورين\n1. الدور الأرضي — مجلس وثلاث غرف نوم\n2. الدور الأول — أربع غرف نوم",
                      "فيلا دورين\n4. الدور الأرضي — مجلس وثلاث غرف نوم\n5. الدور الأول — صالة. إجمالي هذا الدور "
                      "أربع غرف نوم\n6. الدور الثاني — شقة بغرفتي نوم"):
            self.assertEqual(B.unclear_items(brief), [], brief)
        # A numbered section that names no floor ends the floor's: its count is the same rooms'.
        brief = "فيلا دورين\n1. الدور الأرضي — مجلس\n2. غرف النوم — خمس غرف نوم\n3. الملخص — المجموع ٤ غرف نوم"
        self.assertEqual([i[0] for i in B.unclear_items(brief)], ["brief-conflict-count-bedroom"])

    def test_an_item_ruled_out_and_asked_for_is_asked(self):
        brief = "فيلا دورين بدون قبو، غرفة خادمة في القبو ومجلس"
        self.assertEqual(rows_of(brief, B.ABSENT_METRIC), [])
        [item] = B.unclear_items(brief)
        self.assertEqual(B.unclear_question(item), "كتبتَ «بدون قبو» و«غرفة خادمة في القبو ومجلس»: هل «قبو» مطلوب أم "
                                                   "مستبعد؟ اكتب «مع قبو» أو «بدون قبو» مرة واحدة في الوصف.")
        _, advisory = B.check(villa(), AD.requirements_for(None, [], brief), brief)
        said = [a for a in advisory if a["code"] == B.UNCLEAR_CODE]
        self.assertEqual([a["requirement_id"] for a in said], ["brief-conflict-basement"])
        self.assertIn("«مع قبو» أو «بدون قبو»", said[0]["message"])
        self.assertTrue(said[0]["message"].endswith("هذه ملاحظة لا تمنع الاعتماد."))

if __name__ == "__main__":
    unittest.main()
