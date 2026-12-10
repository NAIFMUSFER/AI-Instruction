"""Audit ENG-09: site coverage is measured where the cited rule puts it, and an
assumption beyond it is said as one.

The clause behind the default ratio (DEFAULTS coverage_ref, MOMAH 2024 §4-1-4 (1)
and §4-2-4 (1)) limits the ground floor. Neither it nor the plot's data gives
another storey a limit of its own, and none is invented here: the ground floor is
measured against the ratio, another storey is still held to it as before, and its
finding names the storey and says that the same ratio was applied as an
assumption, to be checked with the municipality. Offline.
"""
from __future__ import annotations

import unittest

import acs_plot_rules as P
from test_plot_rules import REVIEW_BRIEF, REVIEW_REQUIREMENTS


def rules(coverage=0.75):
    """Rules as the server derives them, on a 20 × 20 m plot with the given ratio."""
    out = P.resolve({"streets": ["N"], "parking": {"placement": "front_setback", "count": 6}},
                    REVIEW_BRIEF, REVIEW_REQUIREMENTS, "C")
    out.update(land={"w": 20, "d": 20}, envelope=[0, 0, 20, 20], max_coverage=coverage)
    return out


def building(ground, upper, basement=None):
    """Storeys of one room each, the given areas in square metres (a 20 m wide room)."""
    floors = {"G": {"rooms": [{"id": "g", "rect": [0, 0, 20, ground / 20]}]},
              "U": {"rooms": [{"id": "u", "rect": [0, 0, 20, upper / 20]}]}}
    levels = [{"index": 0, "template": "G"}, {"index": 1, "template": "U"}]
    if basement is not None:
        floors["B"] = {"rooms": [{"id": "b", "rect": [0, 0, 20, basement / 20]}]}
        levels.insert(0, {"index": -1, "template": "B"})
    return {"floors": floors, "levels": levels}


def coverage(model, ratio=0.75):
    blocking, _ = P.check(model, rules(ratio))
    found = [f for f in blocking if f["code"] == "PLOT_COVERAGE_EXCEEDED"]
    return found[0]["message"] if found else None


class Coverage(unittest.TestCase):
    def test_within_the_ratio_on_every_floor(self):
        self.assertIsNone(coverage(building(300, 300)))

    def test_the_ground_floor_over_the_ratio_is_the_cited_limit(self):
        message = coverage(building(320, 360))
        self.assertIn("مساحة الدور 320 م² = 80٪ من الأرض", message)
        self.assertIn("(الدور الأرضي)", message)
        self.assertNotIn("احتياطًا", message, "the cited limit is not an assumption")

    def test_an_upper_floor_over_it_is_held_to_it_as_an_assumption(self):
        message = coverage(building(280, 340))
        self.assertIn("مساحة الدور 340 م² = 85٪ من الأرض، أكثر من نسبة البناء 75٪.", message)
        self.assertIn("(الدور الأول)", message)
        self.assertIn("لا تذكر بيانات الأرض حدًّا مختلفًا لغير الدور الأرضي", message)
        self.assertIn("احتياطًا؛ راجع ذلك مع أمانة منطقتك", message)

    def test_a_basement_is_not_the_ground_floor(self):
        message = coverage(building(280, 280, basement=380))
        self.assertIn("(القبو)", message)
        self.assertIn("احتياطًا", message)

    def test_no_new_limit_is_invented(self):
        # Only the ratio of the plot's data is compared: the same building passes at 90%.
        self.assertIsNone(coverage(building(280, 340), ratio=0.9))
        self.assertEqual(set(P.DEFAULTS[P.VILLA]) - {"front_min_m", "front_wide_m", "front_ref", "street_min_m",
                                                      "street_ref", "neighbor_m", "neighbor_tall_m", "neighbor_ref",
                                                      "coverage", "coverage_ref", "parking_ref"}, set())


if __name__ == "__main__":
    unittest.main(verbosity=2)
