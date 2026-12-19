"""The final pre-payment card must keep the answers given in the villa dialog."""
import unittest

import acs_brief_check as check


class VillaConfirmation(unittest.TestCase):
    def test_answer_after_long_description_and_partial_floor(self):
        text = ("فيلا في الرياض. مجلس ضيوف مع مغاسل ٢ × ٣ م. "
                "في الأرضي غرفة نوم لكبير سن. في الدور الأول جناح رئيسي وغرفتا نوم للأطفال.\n"
                "أدوار الفيلا: دوران.\nإجمالي غرف النوم: 4 غرف نوم.")
        rows = check.extract(text)
        self.assertEqual([r["expected"] for r in rows if r["metric"] == "level_count"], [2])
        bedrooms = [r for r in rows if r.get("family") == "bedroom"]
        self.assertEqual([(r["expected"], r["evidence"]) for r in bedrooms], [(4, "4 غرف نوم")])
        sizes = [r for r in rows if r["metric"] == "stated_room_size_m"]
        self.assertEqual([r["family"] for r in sizes], ["basin_room"])
        self.assertIn("مغاسل", sizes[0]["evidence"])

    def test_conflicting_numbers_are_not_resolved_by_position(self):
        rows = check.extract("فيلا من ثلاثة أدوار. أريد 6 غرف نوم.\nأدوار الفيلا: دوران.\nإجمالي غرف النوم: 4 غرف نوم.")
        self.assertFalse(any(r["metric"] == "level_count" or r.get("family") == "bedroom" for r in rows))

    def test_repeated_and_existing_answers(self):
        brief = "فيلا.\nأدوار الفيلا: 3 أدوار."
        self.assertEqual([r["expected"] for r in check.extract(brief) if r["metric"] == "level_count"], [3])
        for rows in (check.extract(brief + "\nأدوار الفيلا: دوران."),
                     check.extract(brief, stated=[{"metric": "level_count"}])):
            self.assertFalse(any(r["metric"] == "level_count" for r in rows))

    def test_lot_then_floors(self):
        for lot in ("القطعة عرضها ٢٠ متر وعمقها ٢٥ متر", "عمق الأرض ٢٥ م وعرضها ٢٠ م", "أرض ٢٠ في ٢٥ بالمتر"):
            rows = check.extract("أبغى فيلا. " + lot + "، دوران فقط، المدخل من الغرب.")
            self.assertEqual([r["sides"] for r in rows if r["metric"] == "stated_plot_m"], [[20, 25]])
            self.assertEqual([r["expected"] for r in rows if r["metric"] == "level_count"], [2])
        for lot in ("غرفة عرضها ٦ متر وعمقها ٣ متر", "عمق الأرض ٢٠ م وعرضها ٩٠ سم"):
            self.assertIsNone(check.brief_plot(lot))
        self.assertFalse(any(r["metric"] == "level_count" for r in
                             check.extract("أبغى فيلا. الأرض ٢٠ × ٢٥ م، دور واحد للضيوف.")))

    def test_excluded_space_without_rule_has_manual_review_note(self):
        for phrase in ("لا تضف مسبح", "لا تضف منطقة صهر"):
            text = "فيلا دور واحد. " + phrase + "."
            rows = check.extract(text)
            notes = check.unread_exclusions(text, rows)
            self.assertEqual([n["label"] for n in notes], [] if "مسبح" in phrase else [phrase])
            self.assertTrue(all(n["unread"] for n in notes))

    def test_residential_lobby_does_not_rename_mixed_use_building(self):
        import acs_programs
        reading = acs_programs.read_type("مبنى متعدد الاستخدامات. ردهة سكنية ومحلات وحمام.")
        self.assertEqual(reading["type"], "mixed_use")

    def test_separate_sizes(self):
        rows = check.extract("أريد مجلس ٦ × ٥ م ومغاسل ٢ × ٣ م.")
        self.assertEqual([r["family"] for r in rows if r["metric"] == "stated_room_size_m"], ["majlis", "basin_room"])


if __name__ == "__main__":
    unittest.main()
