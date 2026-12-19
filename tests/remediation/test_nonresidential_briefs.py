"""Regression cases from the public multi-program request form."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import acs_brief_check as brief
import acs_designer_workspace as designer
import acs_programs as programs


class BusinessBriefs(unittest.TestCase):
    def test_explicit_cold_storage_wins_over_loading_dock(self):
        for text in ("مستودع تبريد أغذية مع رصيف تحميل وغرفة تجميد",
                     "مستودع مبرد فيه رصيف تحميل"):
            self.assertEqual(programs.read_type(text)["type"], "cold_store")
        self.assertEqual(programs.read_type("مستودع عام برصيف تحميل")["type"], "warehouse")

    def test_labelled_rectangle_has_width_first_and_real_evidence(self):
        for text in ("مستودع على أرض مستطيلة عرضها ٣٢ م وعمقها ٤٥ م",
                     "مستودع على أرض عمقها ٤٥ م وعرضها ٣٢ م"):
            row = brief.brief_plot(text)
            self.assertEqual(row["sides"], [32, 45])
            a = row["source_span"]
            self.assertEqual(row["evidence"], text[a["start"]:a["end"]])
        for text in ("صالة مستطيلة عرضها ٣٢ م وعمقها ٤٥ م", "أرض عرضها ٣٢ م ومخزن عمقه ٤٥ م"):
            self.assertIsNone(brief.brief_plot(text))

    def test_single_floor_after_the_plot_or_street(self):
        for text in ("فرع بنك على أرض عرضها ٢٤ م وعمقها ٢٩ م، شارع شرقي ٢٠ م. دور أرضي.",
                     "معرض سيارات على أرض ٣٢ × ٣٨ م والشارع جنوبي بعرض ٣٠ م. دور أرضي بواجهة زجاجية.",
                     "مستودع تبريد على أرض 28 × 38 م، شارع شمالي ٢٤ م. دور أرضي بارتفاع ٦ م."):
            rows = designer.held_rows({"action": "design_rows", "brief": text})
            self.assertIn({"label": "عدد الأدوار", "shown": "1"}, rows)
        for text in ("مبنى على أرض ٢٤ × ٢٩ م. دور أرضي. والدور الأول مكاتب.",
                     "مبنى على أرض ٢٤ × ٢٩ م. للجناح دور أرضي.",
                     "مبنى على أرض ٢٤ × ٢٩ م. دور أرضي ودوران علويان."):
            self.assertFalse([r for r in brief.extract(text) if r["metric"] == "level_count" and r["expected"] == 1])


if __name__ == "__main__":
    unittest.main()
