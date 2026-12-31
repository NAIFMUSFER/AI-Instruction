"""Synthetic patios. Never substitute a hand-edited user design in these tests."""

import sys
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from acs_outdoor_dining import repair
from acs_spatial_review import start

ASK = "أريد طاولة طعام خارجية قريبة من المطبخ والشواء."
EN = "An outdoor dining table near the kitchen and grill."


def sample():
    def item(key, kind, rect, name=""):
        return {"id": key, "name": name or kind, "kind": kind, "rect": rect}

    features = [
        item("deck", "deck", [3, 4, 6, 6]),
        item("seats", "dining", [4.1, 6, 2.6, 1.2]),
        item("left", "chair", [3.35, 6.3, 0.6, 0.6]),
        item("right", "chair", [6.85, 6.3, 0.6, 0.6]),
        item("herbs", "garden", [5.5, 5.5, 2, 2], "Herb garden"),
        item("bbq", "grill", [12, 2, 1, 1]),
        item("walk", "path", [2, 10.5, 13, 1]),
    ]
    kitchen = {
        "id": "cook",
        "name": "Kitchen",
        "role": "kitchen",
        "rect": [10, 6, 4, 4],
        "windows": [{"edge": "E", "offset": 2.0, "width": 1.5}],
    }
    return {
        "levels": [{"template": "first", "index": 0}],
        "floors": {"first": {"rooms": [kitchen]}},
        "site": {"w": 22, "d": 18, "features": features},
        "meta": {},
    }


class Patio(unittest.TestCase):
    def test_preserves_area_clearance_and_group(self):
        for text in (ASK, EN):
            m = sample()
            got = repair(m, text)
            self.assertEqual(m, sample())
            a, b = m["site"]["features"], got["site"]["features"]
            self.assertEqual(len(b), len(a) + 1)
            self.assertEqual([a[0], a[5], a[6]], [b[0], b[5], b[6]])
            for i in (1, 2, 3):
                self.assertAlmostEqual(b[i]["rect"][0] - a[i]["rect"][0], 0.6)
                self.assertEqual(b[i]["rect"][1:], a[i]["rect"][1:])
            self.assertAlmostEqual(
                sum(x["rect"][2] * x["rect"][3] for x in b if x["kind"] == "garden"), 4.0, places=3
            )
            for i in (4, 7):
                x, z, w, d = b[i]["rect"]
                self.assertTrue(x >= 9 or z >= 10 or x + w <= 3 or z + d <= 4)
                self.assertTrue(x >= 15 or z >= 11.5 or z + d <= 10.5)
            self.assertEqual(got, repair(got, text))
            said = [r["text"] for r in got["meta"]["repairs"]]
            self.assertEqual((len(said), len(set(said))), (2, 2), "the planting and the seating, each said once")
            self.assertEqual(start(m, text)["site"], got["site"])

    def test_no_implicit_consent(self):
        for text in (
            "",
            None,
            "Dining",
            "لا أريد طاولة طعام خارجية قريبة من المطبخ والشواء.",
            ASK + " لا تحرك الكراسي",
            ASK + " حديقة الأعشاب ثابتة.",
            EN + " Keep the herb garden.",
            "No outdoor dining table near kitchen and grill.",
            ASK + ASK,
        ):
            m = sample()
            self.assertIs(m, repair(m, text))

    def test_ambiguous_and_protected(self):
        for index in range(7):
            m = sample()
            m["site"]["features"][index]["locked"] = True
            self.assertIs(m, repair(m, ASK))
        m = sample()
        m["meta"]["acs_plan_source"] = "imported"
        self.assertIs(m, repair(m, ASK))
        for i in (1, 5):
            m = sample()
            c = deepcopy(m["site"]["features"][i])
            c["id"] = "other"
            m["site"]["features"].append(c)
            self.assertIs(m, repair(m, ASK))

    def test_avoid_loss_and_regression(self):
        for extra in (
            {"kind": "path", "rect": [14.2, 7, 1, 2]},
            {"kind": "tree", "rect": [6, 6, 0.4, 0.4]},
            {"kind": "pond", "rect": [5, 5, 1, 1]},
        ):
            m = sample()
            m["site"]["features"].append(dict(id="other", **extra))
            self.assertIs(m, repair(m, ASK))
        m = sample()
        m["site"]["features"][5]["rect"] = [0.5, 3, 1, 1]
        self.assertIs(m, repair(m, ASK))
        m = sample()
        m["floors"]["first"]["rooms"][0]["windows"] = []
        self.assertIs(m, repair(m, ASK))


if __name__ == "__main__":
    unittest.main()
