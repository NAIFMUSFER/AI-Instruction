"""A word that rules an item out reaches only along its own clause and line (final live check
2026-12-11). «بدون قبو. مجلس رجال 5.75 × 5.50 م» asks for a majlis of that clear size, but the
reader took «قبو.» as the one word a negation may reach past, read the majlis size as ruled
out and dropped the row without a word; «بدون قبو، صالة 6 × 5» lost the living room the same
way. The same reach ruled out a lift («بدون قبو. مصعد للأدوار»), a rental flat («فيلا بدون قبو.
شقة للإيجار») and centreline wording («غير صافية. من محور الجدار»). A full stop, a comma, a
semicolon, a colon, a question or exclamation mark, or a new line ends the reach; a word that
rules out the very next item still does. The page's readers read the same cases alike
(test_negation_clause.mjs)."""
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import acs_apartment_quality as Q  # noqa: E402
import acs_brief_check as B  # noqa: E402
import acs_residential_access as A  # noqa: E402
import acs_room_dimensions as RD  # noqa: E402

MAJLIS = "مجلس رجال 5.75 × 5.50 م قرب المدخل، والمجلس بزاوية دائرية."
KEPT = {
    "بدون قبو. " + MAJLIS: [("مجلس رجال", [5.75, 5.5])],
    "بدون قبو، " + MAJLIS: [("مجلس رجال", [5.75, 5.5])],
    "بدون قبو\n" + MAJLIS: [("مجلس رجال", [5.75, 5.5])],
    "بدون قبو؛ " + MAJLIS: [("مجلس رجال", [5.75, 5.5])],
    "بدون قبو. صالة 6 × 5 م.": [("الصالة", [6, 5])],
    "ما نبي ملحق، مطبخ 4 × 3.5 م": [("المطبخ", [4, 3.5])],
}
RULED_OUT = ["بدون مجلس 5 × 4", "بلا صالة 6 × 5 م", "لا نريد مطبخ 4 × 3", "بدون قبو مجلس 5 × 4"]


def sizes(brief):
    return [(r["label"].replace("مقاس ", ""), r["sides"]) for r in B.extract(brief) if r["metric"] == "stated_room_size_m"]


class NegationClause(unittest.TestCase):
    def test_explicit_or_list_with_other_amenities(self):
        for b in ("لا تضف مواقف أو حديقة أو مسبحًا", "ما أبي حوش أو سكن أو مسبح", "بدون شرفة أو مواقف أو مسبح"):
            self.assertTrue(B.ruled_out(b, "pool"), b)
        for b in ("بدون حديقة. مسبح", "أريد حديقة أو مواقف أو مسبح", "لا تضف شرفة، لكن أريد مسبحًا",
                  "لا أريد حديقة أو أريد مسبحا", "ما يكون بدون حديقة أو مواقف أو مسبح"):
            self.assertFalse(B.ruled_out(b, "pool"), b)


    def test_a_size_after_a_ruled_out_clause_is_kept(self):
        for brief, want in KEPT.items():
            with self.subTest(brief=brief):
                self.assertEqual(sizes(brief), want)

    def test_a_negation_still_rules_out_the_item_after_it(self):
        for brief in RULED_OUT:
            with self.subTest(brief=brief):
                self.assertEqual(sizes(brief), [])

    def test_the_owners_brief_keeps_every_row(self):
        brief = ("فيلا دورين على أرض 20 × 30 م، والمدخل من الشمال على شارع بعرض 15 م. "
                 "الارتداد 6 م من الشارع و2 م من الجوانب والخلف. بدون قبو. " + MAJLIS
                 + " صالة 6 × 5 م، والصالة بجدار مائل على الحديقة. مطبخ 4 × 3.5 م ومقلط، "
                 "وغرفة نوم ماستر بحمامها وثلاث غرف نوم، وثلاثة حمامات، وغرفة سائق. "
                 "مسبح 8 × 4 م في الحديقة الخلفية، ومواقف لسيارتين أمام الفيلا.")
        self.assertEqual(sizes(brief), [("مجلس رجال", [5.75, 5.5]), ("الصالة", [6, 5]), ("المطبخ", [4, 3.5])])
        metrics = [r["metric"] for r in B.extract(brief)]
        for metric in ("stated_pool_size_m", "stated_parking_count", "stated_setback_m", "stated_entrance_side", "stated_shape"):
            self.assertIn(metric, metrics)

    def test_a_lift_after_a_ruled_out_clause_is_asked_for(self):
        self.assertFalse(Q.lift_ruled_out("عمارة 4 أدوار بدون قبو. مصعد للأدوار"))
        self.assertFalse(Q.lift_ruled_out("عمارة 4 أدوار فيها مصعد للأدوار. ما ابي مسبح"))
        for brief in ("عمارة 4 أدوار بدون مصعد", "عمارة 4 أدوار، المصعد غير مطلوب", "ما نبي مصعد"):
            with self.subTest(brief=brief):
                self.assertTrue(Q.lift_ruled_out(brief))

    def test_a_rental_flat_after_a_ruled_out_clause_is_asked_for(self):
        self.assertEqual(A.villa_units("فيلا بدون قبو. شقة للإيجار في الدور الأرضي"), {"flats": 1, "annex": False, "split": False})
        self.assertIsNone(A.villa_units("فيلا بدون شقق"))
        self.assertIsNone(A.villa_units("فيلا ما نبي شقة للإيجار"))

    def test_centreline_wording_after_a_ruled_out_clause_counts(self):
        self.assertTrue(RD.says_centreline("المقاسات غير صافية. من محور الجدار"))
        self.assertFalse(RD.says_centreline("المقاسات ليست من محور الجدار"))


if __name__ == "__main__":
    unittest.main()
