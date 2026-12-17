"""Audit ENG-09, FB-09 (D1-62): site coverage is measured where the cited rule puts
it, and an assumption beyond it is said as one.

The Ministry text gives an apartment building 65% on the ground floor (2-4 (1)) and
75% on the first and typical floors (2-4 (2)), and a villa 75% on the ground floor
(1-4 (1)) and 75% on the first floor (1-4 (2)). Each storey is measured against the
ratio its clause gives it, and the finding names the clause. A storey no clause or
plot datum gives a ratio (a basement, a villa storey above the first, the upper
storeys under a ratio the user gave) is held to the ground ratio, and its finding
says that this is an assumption, to be checked with the municipality. Offline.
"""
from __future__ import annotations

import unittest

import acs_plot_rules as P
from test_plot_rules import REVIEW_BRIEF, REVIEW_REQUIREMENTS, program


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

    def test_an_upper_floor_is_held_to_the_ratio_its_clause_gives(self):
        message = coverage(building(280, 340))
        self.assertIn("مساحة الدور 340 م² = 85٪ من الأرض، أكثر من نسبة البناء 75٪ (البند 2-4 (2): الدور الأول"
                      " والأدوار المتكررة حتى 75٪ من مساحة الأرض).", message)
        self.assertIn("(الدور الأول)", message)
        self.assertNotIn("احتياطًا", message, "the cited limit is not an assumption")

    def test_a_basement_is_not_the_ground_floor(self):
        message = coverage(building(280, 280, basement=380))
        self.assertIn("(القبو)", message)
        self.assertIn("فطُبّقت عليه نسبة الدور الأرضي احتياطًا؛ راجع ذلك مع أمانة منطقتك", message)

    def test_no_new_limit_is_invented(self):
        # Only the ratios of the plot's data are compared: 85% on the ground passes at 90%.
        self.assertIsNone(coverage(building(340, 300), ratio=0.9))
        self.assertEqual(set(P.DEFAULTS[P.VILLA]) - {"front_min_m", "front_wide_m", "front_ref", "street_min_m",
                                                      "street_ref", "neighbor_m", "neighbor_tall_m", "neighbor_ref",
                                                      "coverage", "coverage_ref", "coverage_upper", "coverage_upper_ref",
                                                      "coverage_upper_top", "parking_ref"}, set())


class MinistryRatios(unittest.TestCase):
    """D1-62: 65% on an apartment building's ground floor, 75% on its first and typical floors."""

    def defaults(self, brief=REVIEW_BRIEF, requirements=REVIEW_REQUIREMENTS):
        out = P.resolve({"streets": ["N"], "parking": {"placement": "none"}}, brief, requirements, "C")
        out.update(land={"w": 20, "d": 20}, envelope=[0, 0, 20, 20])
        return out

    def found(self, model, rules):
        return [f["message"] for f in P.check(model, rules)[0] if f["code"] == "PLOT_COVERAGE_EXCEEDED"]

    def test_the_apartment_defaults_are_the_ministry_ratios(self):
        rules = self.defaults()
        self.assertEqual((rules["dwelling"], rules["max_coverage"], rules["max_coverage_upper"]), ("apartments", 0.65, 0.75))
        text = "\n".join(rules["assumptions"])
        self.assertIn("نسبة البناء القصوى 65٪ للدور الأرضي و75٪ للدور الأول والأدوار المتكررة — البند 2-4 (1):"
                      " الدور الأرضي حتى 65٪ من مساحة الأرض، والبند 2-4 (2): الدور الأول والأدوار المتكررة حتى 75٪"
                      " من مساحة الأرض", text)
        self.assertNotIn("طُبّقت على كل الأدوار", text)

    def test_each_storey_against_its_own_ratio(self):
        rules = self.defaults()
        self.assertEqual(self.found(building(260, 300), rules), [], "65% ground and 75% above pass")
        [upper] = self.found(building(260, 310), rules)
        self.assertIn("77.5٪ من الأرض، أكثر من نسبة البناء 75٪ (البند 2-4 (2)", upper)
        self.assertIn("(الدور الأول)", upper)
        [ground] = self.found(building(270, 270), rules)
        self.assertIn("67.5٪ من الأرض، أكثر من نسبة البناء 65٪.", ground)
        self.assertIn("(الدور الأرضي)", ground)

    def test_a_stamp_from_before_the_upper_ratio_takes_it_from_the_defaults(self):
        rules = self.defaults()
        rules.pop("max_coverage_upper")
        self.assertEqual(self.found(building(260, 300), rules), [])

    def test_a_ratio_the_user_gave_holds_every_storey_as_an_assumption(self):
        rules = P.resolve({"streets": ["N"], "parking": {"placement": "none"}, "max_coverage": 0.6},
                          REVIEW_BRIEF, REVIEW_REQUIREMENTS, "C")
        rules.update(land={"w": 20, "d": 20}, envelope=[0, 0, 20, 20])
        self.assertIsNone(rules["max_coverage_upper"])
        [upper] = self.found(building(240, 260), rules)
        self.assertIn("أكثر من نسبة البناء 60٪.", upper)
        self.assertIn("احتياطًا", upper)

    def test_a_villa_storey_above_the_first_is_an_assumption(self):
        rules = self.defaults("فيلا سكنية", program(levels=2, units=1))
        self.assertEqual((rules["dwelling"], rules["max_coverage"], rules["max_coverage_upper"]), ("villa", 0.75, 0.75))
        model = building(280, 300)
        model["floors"]["T"] = {"rooms": [{"id": "t", "rect": [0, 0, 20, 16]}]}
        model["levels"].append({"index": 2, "template": "T"})
        [top] = self.found(model, rules)
        self.assertIn("80٪ من الأرض، أكثر من نسبة البناء 75٪.", top)
        self.assertIn("فطُبّقت عليه نسبة الدور الأرضي احتياطًا", top)
        [first] = self.found(building(280, 320), rules)
        self.assertIn("(البند 1-4 (2): الدور الأول حتى 75٪ من مساحة الأرض)", first)


if __name__ == "__main__":
    unittest.main(verbosity=2)
