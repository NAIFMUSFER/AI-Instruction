"""Setbacks a brief states, read alike by every reader.

Live QA 2026-12-10: «الارتداد الأمامي 4 متر والخلفي 2 متر والجانبي 2 متر» gave no
setback row at all, «الارتداد الأمامي 6 م» was read as 6 m on every side, «جانبي
1.5 م» split its sentence at the point, and «الارتداد 3 م من كل الجهات والشارع 15 م»
gave no row. The visitor's free generator measured the land with the default setbacks
whatever the brief said.

acs_brief_check.setback_words gives the stated_setback_m rows; the visitor's
generator (public/app/core/plot-rules.mjs statedSetbacks, which local-apartment.mjs uses) reads the same cases
(fixtures/brief_check/setback_words.json; test_setback_words.mjs), and
warehouse_planning.side_setbacks maps them to the plot's edges from the street.

Offline: no network, no paid calls.
Run: ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_setback_words.py
"""
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

import acs_brief_check as B  # noqa: E402
import warehouse_planning as W  # noqa: E402

WORDS = HERE / "fixtures" / "brief_check" / "setback_words.json"


def rows(brief):
    return [row for row in B.extract(brief) if row.get("metric") == "stated_setback_m"]


class SetbackWords(unittest.TestCase):
    def test_the_shared_cases(self):
        cases = json.loads(WORDS.read_text(encoding="utf-8"))["cases"]
        self.assertGreaterEqual(len(cases), 10)
        for case in cases:
            with self.subTest(brief=case["brief"]):
                self.assertEqual([[row["side"], row["expected"]] for row in rows(case["brief"])], case["setbacks"])

    def test_long_unrelated_sentence_keeps_offsets_and_decimal_points(self):
        brief = "حوش " * 4500 + "امامي 9 م.\nالارتداد الجانبي 1.5 م. خلفي 7 م"
        self.assertEqual([(brief[a:b], side, n) for a, b, side, n in B.setback_words(brief)],
                         [("الجانبي 1.5 م", "sides", 1.5)])

    def test_each_row_quotes_its_own_words(self):
        brief = "عمارة سكنية على أرض 24 × 30 متر. الارتداد الأمامي 4 متر والخلفي 2 متر والجانبي 2 متر."
        self.assertEqual([row["evidence"] for row in rows(brief)], ["الأمامي 4 متر", "والخلفي 2 متر", "والجانبي 2 متر"])
        self.assertEqual([row["label"] for row in rows(brief)], ["الارتداد الأمامي", "الارتداد الخلفي", "الارتداد الجانبي"])

    def test_one_side_is_not_every_side(self):
        # «الارتداد الأمامي 6 م» is the front alone: the others stay unstated, not 6 m.
        self.assertEqual(W.side_setbacks(rows("الارتداد الأمامي 6 م"), "S"), {"S": 6.0})
        self.assertEqual(W.side_setbacks(rows("الارتداد الأمامي 4 م والخلفي 2 م والجانبي 1.5 م"), "E"),
                         {"E": 4.0, "W": 2.0, "N": 1.5, "S": 1.5})

    def test_a_setback_from_the_street_is_the_front_alone(self):
        self.assertEqual([(r["side"], r["expected"]) for r in rows("الارتداد 3 م من الشارع")], [("front", 3.0)])
        # A side word right after the number keeps it off the other sides; unread, the
        # visitor's card names «الارتدادات» as not applied rather than guess every side.
        self.assertEqual(rows("الارتداد 3 م والشارع 15 م"), [])


if __name__ == "__main__":
    unittest.main()
