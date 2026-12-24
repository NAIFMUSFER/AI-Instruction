"""A size or an area of the owner's that no row read is said, not dropped (FB-06, D1-12).

Readiness review D1-12: «غرفة عمال 3 × 4»، «أرض 400 م²» or «تراس خشب 20 × 3.5 م» reached
the designer as written, the review held the design to none of them, and nothing said so:
the confirmation listed what ACS read and what it will not draw, never what it did not read.
acs_brief_check.unread_items now lists each such size or area in his words, with what ACS
will not do: before a designer run (design_rows, which the quick run's confirmation asks too),
on the review card (state «not_done») and in report.md. A size a row reads is not listed, nor
a plot's area when the plot fields hold the plot, nor anything when the brief is longer than
the reader reads (its own row says so). A plain land's area is a row of its own since 2026-12-24.

The plot reader's slip found on the way: «أرض 400 م² فيها غرفة عمال 3×4 م» was read as a
3 × 4 m plot. A plot said as its area takes a later pair only when a size word brings it.
"""
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

import acs_brief_check as BC  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
import acs_report_facts as FACTS  # noqa: E402

STAFF = "فيلا دورين على أرض 400 م² فيها غرفة عمال 3 × 4 م ومجلس 6 × 5 م وسقف جملون"
# 2026-12-24: «على أرض 400 م²» is a row of its own now (acs_brief_check.LAND_AREA); an irregular land's area is not read.
UNEVEN = STAFF.replace("أرض 400", "أرض غير منتظمة مساحتها 400")
UNEVEN_LAND = "أرض غير منتظمة مساحتها 400 م²"
FIELDS = [{"metric": "site_width_m", "expected": 20}, {"metric": "site_depth_m", "expected": 20}]
LONG = "فيلا دورين. " + "، ".join("غرفة ملابس 4 × %.2f" % (3 + n / 100) for n in range(95)) + "."
CORPUS = HERE / "fixtures" / "study_182" / "cases.jsonl"


def labels(items):
    return [i["label"] for i in items]


def plot_rows(brief):
    return [r for r in BC.extract(brief, set()) if r["metric"] == "stated_plot_m"]


class PlotSaidAsArea(unittest.TestCase):
    def test_room_after_plot_area_is_not_the_plot(self):
        for brief in ("فيلا على أرض 400 م² فيها غرفة عمال 3×4 م", "فيلا على أرض ٤٠٠ م² فيها غرفة عمال ٣×٤ م",
                      "فيلا على أرض 400 م2 فيها مجلس 6×5 م"):
            with self.subTest(brief=brief):
                self.assertEqual(plot_rows(brief), [])

    def test_size_word_after_plot_area_still_gives_the_plot(self):
        for brief, sides in (("فيلا على أرض 600 م² بأبعاد 20 × 30 م", [20, 30]),
                             ("أرض زاوية مساحتها 720 م²، بأبعاد 24 × 30", [24, 30]),
                             ("أرض 600 م2 مقاسها 20 × 30", [20, 30]),
                             ("على أرض 20×30 م فيها مجلس 6×5", [20, 30])):
            with self.subTest(brief=brief):
                rows = plot_rows(brief)
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["sides"], sides)

    def test_room_is_read_as_a_room(self):
        rows = BC.extract("فيلا على أرض 400 م² فيها مجلس 6×5 م", set())
        self.assertEqual([r["shown"][:7] for r in rows if r["metric"] == "stated_room_size_m"], ["6 × 5 م"])


class UnreadItems(unittest.TestCase):
    def test_answered_plot_is_not_also_shown_as_unread(self):
        answer = "\nنطاق القياس: الأرض 20 × 25 م."
        for original in ("فيلا مساحة ٢٠ في ٢٥", "فلة بمساحة 20x25", "أبي فيلا 20*25 متر", "20 × 25"):
            text = original + answer + "\nأدوار الفيلا: دوران.\nإجمالي غرف النوم: 3 غرف نوم."
            self.assertEqual(plot_rows(text)[0]["sides"], [20, 25])
            self.assertEqual(BC.unread_items(text), [])
            self.assertFalse(any(r.get("unread") for r in BC.not_done(BC.extract(text), brief=text)))
        self.assertEqual(BC.unread_items("فلة بمساحة ٢٠٫٥×٢٥" + answer.replace("20", "20.5")), [])
        self.assertEqual(labels(BC.unread_items("فيلا مساحة ٢٠ في ٢٥، غرفة عمال 20 × 25 م" + answer)),
                         ["غرفة عمال 20 × 25 م"])

    def test_scope_does_not_hide_a_separate_or_unverified_measurement(self):
        original = "فيلا مساحة ٢٠ في ٢٥"
        answer = "\nنطاق القياس: الأرض 20 × 25 م."
        for suffix in ("", answer * 2, answer.replace("الأرض", "المبنى"),
                       answer.replace("20", "22"), answer.replace("20 × 25", "25 × 20")):
            self.assertIn(original, labels(BC.unread_items(original + suffix)))
        self.assertIn("غرفة عمال 20 × 25 م", labels(BC.unread_items("غرفة عمال 20 × 25 م" + answer)))

    def test_staff_room_and_plot_area_are_listed(self):
        self.assertEqual(labels(BC.unread_items(STAFF)), ["فيها غرفة عمال 3 × 4 م"])
        self.assertEqual([(r["label"], r["shown"]) for r in BC.extract(STAFF) if r["metric"] == BC.LAND_AREA], [("مساحة الأرض", "400 م²")])
        self.assertFalse([r for r in BC.extract(UNEVEN) if r["metric"] == BC.LAND_AREA])
        items = BC.unread_items(UNEVEN)
        self.assertEqual(labels(items), [UNEVEN_LAND, "فيها غرفة عمال 3 × 4 م"])
        self.assertEqual([i["shown"] for i in items], [BC.UNREAD_AREA_SHOWN, BC.UNREAD_SIZE_SHOWN])
        self.assertTrue(all(i["unread"] is True for i in items))

    def test_a_size_a_row_reads_is_not_listed(self):
        self.assertFalse(any("6 × 5" in label for label in labels(BC.unread_items(STAFF))))
        self.assertEqual(BC.unread_items("فيلا دورين على أرض 20 × 30 م فيها مجلس 6 × 5 م"), [])

    def test_plot_area_is_left_out_when_the_fields_hold_the_plot(self):
        self.assertEqual(labels(BC.unread_items(STAFF, FIELDS)), ["فيها غرفة عمال 3 × 4 م"])

    def test_an_area_that_repeats_the_size_beside_it_is_read(self):
        labels = lambda brief: [i["label"] for i in BC.unread_items(brief)]
        for brief in ("فيلا على أرض زاوية أبعادها 20 × 30 م (600 م²).", "أرض ٢٠ × ٣٠ م = ٦٠٠ م²",
                      "فيلا على أرض 20 في 30 بمساحة 600 م2", "أرض 17.5 × 30 م، مساحتها 525 متر مربع"):
            self.assertEqual(labels(brief), [], brief)
        # Two that disagree are said: nothing here knows which holds.
        self.assertEqual(labels("فيلا على أرض 20 × 30 م (500 م²)."), ["500 م²"])
        # An unread size stays listed; only its repeated area goes.
        self.assertEqual(labels("6 × 5 م (30 م²)"), ["6 × 5 م"])

    def test_long_brief_lists_nothing(self):
        self.assertGreater(BC.left_unread(LONG + " غرفة عمال 3 × 4."), 0)
        self.assertEqual(BC.unread_items(LONG + " غرفة عمال 3 × 4."), [])

    def test_words_end_at_the_number_before(self):
        brief = "فيلا: ممر 2 × 3.4 م وغرفة عمال 3 × 4 م"
        self.assertIn("وغرفة عمال 3 × 4 م", labels(BC.unread_items(brief)))

    def test_empty(self):
        for brief in (None, "", "   ", 5):
            self.assertEqual(BC.unread_items(brief), [])


class NotDone(unittest.TestCase):
    def test_with_brief_the_unread_follow(self):
        for brief, land in ((STAFF, []), (UNEVEN, [UNEVEN_LAND])):
            out = BC.not_done(BC.extract(brief, set()), brief=brief, drawing=True)
            self.assertEqual(labels(out), ["سقف جملون", *land, "فيها غرفة عمال 3 × 4 م"])
            self.assertNotIn("unread", out[0])

    def test_without_brief_nothing_changes(self):
        rows = BC.extract(STAFF, set())
        self.assertEqual(labels(BC.not_done(rows, drawing=True)), ["سقف جملون"])

    def test_report_lead_names_what_was_not_read(self):
        section = FACTS.not_done_markdown(BC.not_done(BC.extract(STAFF, set()), brief=STAFF))
        self.assertIn("أو ما لم نقرأه آليًا", section)
        self.assertIn("- «فيها غرفة عمال 3 × 4 م»: " + BC.UNREAD_SIZE_SHOWN, section)
        plain = FACTS.not_done_markdown(BC.not_done(BC.extract(STAFF, set())))
        self.assertNotIn("لم نقرأه", plain)


class DesignRows(unittest.TestCase):
    def test_confirmed_villa_dimensions_appear_once_in_the_paid_summary(self):
        text = ("فيلا مساحة ٢٠ في ٢٥\nنطاق القياس: الأرض 20 × 25 م.\nأدوار الفيلا: دوران."
                "\nإجمالي غرف النوم: 3 غرف نوم.\nارتفاع السور: 2.4 م.")
        held = DW.held_rows({"action": "design_rows", "brief": text})
        self.assertEqual([r["shown"] for r in held if r["label"] == "أبعاد الأرض"], ["20 × 25 م"])
        self.assertFalse(any(r.get("unread") for r in held))

    def test_confirmation_lists_them_with_what_acs_will_not_do(self):
        for brief, land in ((STAFF, []), (UNEVEN, [UNEVEN_LAND])):
            held = DW.held_rows({"action": "design_rows", "brief": brief})
            unread = [r for r in held if r.get("unread")]
            self.assertEqual(labels(unread), [*land, "فيها غرفة عمال 3 × 4 م"])
            self.assertTrue(all(r["advisory"] is True for r in unread))
            self.assertIn("مقاس المجلس", labels(held))
            self.assertEqual("مساحة الأرض" in labels(held), not land)

    def test_long_brief_keeps_its_own_row(self):
        held = DW.held_rows({"action": "design_rows", "brief": LONG})
        self.assertFalse(any(r.get("unread") for r in held))
        self.assertEqual(held[-1]["label"], "بنود لم نقرأها")

    def test_kept_list_keeps_the_mark(self):
        row = {"resume_command": {"brief": STAFF}, "checkpoint": {"kind": DW.KIND, "review": {"not_done": [
            {"label": "فيها غرفة عمال 3 × 4 م", "shown": BC.UNREAD_SIZE_SHOWN, "unread": True},
            {"label": "سقف جملون", "shown": "x"}]}}}
        self.assertTrue(DW.is_designer(row))
        self.assertEqual(DW.not_done_items(row)[0].get("unread"), True)
        self.assertNotIn("unread", DW.not_done_items(row)[1])
        # Before the review keeps its list: read from the brief the job holds.
        del row["checkpoint"]["review"]
        self.assertIn("فيها غرفة عمال 3 × 4 م", labels(DW.not_done_items(row)))


class Corpus(unittest.TestCase):
    def test_every_label_is_his_words_and_no_read_size_is_listed(self):
        cases = [json.loads(line) for line in CORPUS.read_text(encoding="utf-8").splitlines() if line.strip()]
        found = land = 0
        for case in cases:
            brief = case.get("brief")
            if not isinstance(brief, str):
                continue
            items = BC.unread_items(brief)
            self.assertLessEqual(len(items), BC.UNREAD_LISTED)
            found += len(items)
            land += len([r for r in BC.extract(brief) if r["metric"] == BC.LAND_AREA])
            for item in items:
                number = item["label"].split()[-1] if item["label"].split()[-1] not in ("م", "م²", "م2") \
                    else item["label"].split()[-2]
                self.assertIn(number, brief, item["label"])
        # Measured 2026-12-16: 60 sizes and areas in 182 briefs no row read. 2026-12-24: 22 of them, the
        # land's area each time, are rows now and 37 are still listed; none may leave both lists.
        self.assertGreaterEqual(land, 22)
        self.assertGreaterEqual(found + land, 59)


if __name__ == "__main__":
    unittest.main()
