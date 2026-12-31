"""Mixed planting. Synthetic layouts only, including no-move cases."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from acs_orchard import repair, repair_perimeter


AR = "أبي حديقة صغيرة فيها أحواض خضار وأشجار مثمرة."
EN = "A kitchen garden with fruit trees and raised vegetable beds."


def feature(key, kind, name, rect):
    return dict(id=key, kind=kind, name=name, rect=rect)


def model(split=False):
    if split:
        rows = [feature("north", "garden", "Vegetable garden", [1, 1, 5, 2]),
                feature("a", "planter", "Vegetables", [1.2, 1.3, 2, 1]),
                feature("b", "planter", "Vegetables", [3.6, 1.3, 2, 1]),
                feature("south", "garden", "Lemon orchard", [3, 4, 2.35, 4]),
                feature("lemon", "tree", "Lemon tree", [3.2, 4.2, 1.4, 1.4]),
                feature("fig", "fruit_tree", "Fig tree", [3.2, 6.1, 1.4, 1.4])]
    else:
        rows = [feature("g", "garden", "حديقة الخضار", [2, 2, 6, 4]),
                feature("a", "planter", "حوض خضروات", [2.3, 2.5, 1.3, 2.6]),
                feature("lemon", "tree", "شجرة ليمون", [8.35, 2.55, 1.4, 1.4]),
                feature("palm", "tree", "نخلة", [4.1, 2.6, 1.4, 1.4])]
    return dict(levels=[dict(template="g", index=0)], floors=dict(g=dict(rooms=[])),
                site=dict(w=20, d=19, features=rows), meta=dict(repairs=[dict(id="r1", step="earlier")]))


def inside(small, big):
    return all(big[k] <= small[k] and small[k]+small[k+2] <= big[k]+big[k+2] for k in (0, 1))


def disjoint(a, b):
    return any(a[k]+a[k+2] <= b[k] or b[k]+b[k+2] <= a[k] for k in (0, 1))


class Planting(unittest.TestCase):
    def test_keep_other_plants_and_source_unchanged(self):
        for text in (AR, EN, "حديقة تضم أشجار رمان وأحواض خضروات"):
            with self.subTest(brief=text):
                b = model()
                src = deepcopy(b)
                m = repair(b, text)
                self.assertEqual(src, b)
                self.assertIsNot(m, b)
                garden, bed, tree, palm = m["site"]["features"]
                self.assertTrue(inside(tree["rect"], garden["rect"]))
                self.assertTrue(disjoint(tree["rect"], bed["rect"]))
                self.assertTrue(disjoint(tree["rect"], palm["rect"]))
                self.assertEqual([garden, bed, palm], [src["site"]["features"][k] for k in (0, 1, 3)])
                self.assertEqual(tree["rect"][2:], [1.4, 1.4])
                self.assertEqual(m["meta"]["repairs"][0], b["meta"]["repairs"][0])
                log = m["meta"]["repairs"][1]
                self.assertEqual(log["before"], b["site"]["features"][2]["rect"])
                self.assertEqual(log["after"], tree["rect"])
                self.assertIs(m, repair(m, text))

    def test_multiple_trees_or_none(self):
        b = model()
        rows = b["site"]["features"]
        rows.append(feature("fig", "tree", "Fig", [8.3, 4.45, 1.2, 1.2]))
        m = repair(b, EN)
        garden, bed, lemon, palm, fig = [f["rect"] for f in m["site"]["features"]]
        self.assertTrue(inside(lemon, garden) and inside(fig, garden))
        self.assertTrue(disjoint(fig, lemon))
        self.assertIs(m, repair(m, EN))
        rows[-1]["rect"][0] = 15
        self.assertIs(repair(b, EN), b)

    def test_separate_orchard_keep_trees_and_original_plot_usable(self):
        b = model(split=True)
        old = deepcopy(b)
        m = repair(b, EN)
        self.assertIsNot(m, b)
        self.assertEqual(b, old)
        rows = m["site"]["features"]
        north, a, c, south, tree, fig = (r["rect"] for r in rows)
        self.assertEqual(len(rows), len(old["site"]["features"]))
        self.assertEqual(rows[-2:], old["site"]["features"][-2:])
        self.assertEqual(north, old["site"]["features"][0]["rect"])
        self.assertEqual(sum(inside(p, north) for p in (a, c)), 1)
        self.assertEqual(sum(inside(p, south) for p in (a, c)), 1)
        for p in (a, c):
            self.assertEqual(sorted(p[2:]), [1, 2])
            self.assertTrue(disjoint(p, tree) and disjoint(p, fig))
        self.assertTrue(inside(tree, south) and inside(fig, south))
        self.assertTrue(inside(old["site"]["features"][3]["rect"], south))
        self.assertLessEqual(south[2]*south[3], 2.35*4*1.5)
        self.assertIs(repair(m, EN), m)

    def test_rotation_when_seating_blocks_extension_and_heat_disclosed(self):
        b = model(split=True)
        features = b["site"]["features"]
        features.append(feature("seat", "bench", "Bench", [1.5, 8.1, 6, 1]))
        features.append(feature("heat", "fire_pit", "Fire", [10, 4, 1, 1]))
        original = deepcopy(b)
        m = repair(b, AR)
        self.assertEqual(original, b)
        self.assertIsNot(m, b)
        revised = m["site"]["features"]
        self.assertEqual(features[4:], revised[4:])
        changed = [item for item, prior in zip(revised[1:3], features[1:3]) if item != prior]
        self.assertEqual(len(changed), 1)
        target = changed[0]["rect"]
        self.assertEqual(target[2:], [1, 2])
        self.assertTrue(inside(target, revised[3]["rect"]))
        self.assertTrue(inside(features[3]["rect"], revised[3]["rect"]))
        self.assertTrue(disjoint(revised[3]["rect"], features[-2]["rect"]))
        record = next(r for r in m["meta"]["repairs"] if r.get("item") == changed[0]["id"])
        self.assertIn("ربع دورة", record["text"])
        self.assertIn("4.00", record["text"])
        self.assertIs(repair(m, AR), m)
        for c in ("حديقة تضم جميع أحواض الخضروات وأشجار الرمان",
                  "A garden with both vegetable beds and fruit trees"):
            self.assertIs(repair(b, c), b)

    def test_never_reduce_existing_tree_heat_distance(self):
        b = model()
        b["site"]["features"].append(feature("heat", "fire_pit", "Fire", [.2, 2, 1, 3]))
        self.assertIs(repair(b, AR), b)

    def test_no_inference_from_separate_conditional_or_locked_requests(self):
        for text in ("أشجار مثمرة. حديقة فيها أحواض خضار", "حديقة مع أحواض خضار بدون أشجار مثمرة",
                     "حديقة مع أحواض خضار أو أشجار مثمرة", "حديقة مع أحواض وأشجار مثمرة إن أمكن",
                     AR + " لا تحرك الأشجار.", "حديقة ٤ × ٦ فيها أحواض خضار وأشجار مثمرة",
                     "حديقة مع أشجار مثمرة وأحواض خضار منفصلة", EN + " Keep the lemon tree in place.",
                     "A garden without fruit trees, with vegetable beds", "A garden with flower beds and fruit trees",
                     AR + " ألغ الأشجار.", "حديقة فيها أشجار مثمرة وأحواض زينة",
                     "A garden and separate fruit trees and beds", "", None):
            b = model()
            with self.subTest(brief=text):
                self.assertIs(repair(b, text), b)

    def test_veto_pins_unknown_geometry_and_conflicts(self):
        for key in ("locked", "user_defined", "position_locked", "pinned", "imported", "approved",
                    "constraints", "anchor", "fixed", "width", "callout", "rotation"):
            b = model()
            b["site"]["features"][2][key] = True
            with self.subTest(key=key):
                self.assertIs(repair(b, AR), b)
        for scenario in ("measured", "user", "path", "setbacks", "malformed", "pool", "bench", "fire",
                         "house", "outlines", "two", "nonfruit", "wrong_crop", "stale", "crowded"):
            b = model()
            site = b["site"]
            rows = site["features"]
            if scenario == "measured":
                b["meta"]["outdoor_sizes"] = [dict(feature_id="g")]
            elif scenario == "user":
                b["meta"]["acs_plan_source"] = "user"
            elif scenario == "setbacks":
                site["setbacks_m"] = dict(W=3)
            elif scenario == "malformed":
                rows.append(dict(kind="seat"))
            elif scenario == "house":
                b["floors"]["g"]["rooms"].append(dict(rect=[8.05, 1, .14, 8], type="kitchen"))
            elif scenario == "outlines":
                site["polygon"] = [[0, 0], [20, 0], [10, 5]]
            elif scenario == "two":
                rows.append(feature("other", "garden", "Garden", [1, 1, 7, 6]))
            elif scenario == "nonfruit":
                rows[2]["name"] = "Shade tree"
            elif scenario == "wrong_crop":
                rows[1]["name"] = "حوض أزهار"
            elif scenario == "stale":
                rows[2]["id"] = "a"
            elif scenario == "crowded":
                rows[3]["rect"] = [4, 2.1, 4, 3.8]
                rows.append(feature("s", "bench", "Bench", [8, 2, .25, 4]))
            elif scenario == "fire":
                rows.append(feature("bbq", "grill", "Grill", [5.8, 2, .5, 3]))
            else:
                rows.append(feature("other", scenario, "Site", [7.8, 2, .3, 4]))
            with self.subTest(scenario=scenario):
                self.assertIs(repair(b, AR), b)

    def test_no_decimation_or_crossing_a_path(self):
        for case in ("only", "path", "fire", "seating", "trees"):
            b = model(split=True)
            rows = b["site"]["features"]
            if case == "only":
                rows.pop(1)
            elif case == "trees":
                rows[3]["name"] = "Privacy screen"
            elif case == "path":
                rows.append(feature("walk", "path", "Path", [0, 3.1, 12, .8]))
            elif case == "fire":
                rows.append(feature("heat", "fire_pit", "Fire", [2.1, 5, .8, 1]))
            else:
                rows.append(feature("l", "terrace", "Terrace", [1, 4, 2, 4]))
                rows.append(feature("r", "bench", "Bench", [5.35, 4, 2, 4]))
            with self.subTest(case=case):
                self.assertIs(repair(b, EN), b)



PERIMETER = "أحتاج شجيرات على الأطراف مع إبقاء الممرات خالية."


def boundary():
    b = model()
    b["site"]["features"] = [feature("north", "garden", "حديقة", [4, 1, 5, 1.5])]
    return b


class PerimeterShrubs(unittest.TestCase):
    def test_one_strip_within_green_space_and_no_original_edits(self):
        for text, turn in ((PERIMETER, False), ("Low shrubs along the property boundary", True)):
            with self.subTest(text=text):
                b = boundary()
                if turn:
                    b["site"]["features"][0]["rect"] = [1, 4, 1.5, 5]
                src = deepcopy(b)
                m = repair_perimeter(b, text)
                self.assertEqual(b, src)
                self.assertIsNot(m, b)
                host, strip = m["site"]["features"]
                self.assertEqual(host, src["site"]["features"][0])
                self.assertEqual(strip["kind"], "shrub")
                self.assertTrue(inside(strip["rect"], host["rect"]))
                self.assertEqual(strip["rect"][2:], [1, 4.5] if turn else [4.5, 1])
                self.assertEqual(m["meta"]["repairs"][-1]["after"], strip["rect"])
                self.assertIs(repair_perimeter(m, text), m)

    def test_withdrawn_counted_and_unrelated_requests(self):
        for text in ("شجيرات بجوار المدخل", "أشجار على الأطراف", "لا أريد شجيرات على الأطراف",
                     "أريد ثلاث شجيرات على الأطراف", PERIMETER + " ألغ الشجيرات.",
                     "بلا شجيرات على الأطراف", "سبع شجيرات على الأطراف", "شجيرات على الأطراف الشمالية",
                     PERIMETER + " ألغها.", "ما أبي شجيرات على الأطراف", "Shrubs at the perimeter. Remove them.",
                     "شجيرات على الأطراف إن أمكن", "3 shrubs around the edge", "No shrubs along the perimeter",
                     "Shrubs on the boundary. Remove the shrubs.", "Shrubs along the perimeter. No planting.",
                     "A shrub hedge on the boundary.", "Shrubs along the boundary if possible."):
            with self.subTest(brief=text):
                b = boundary()
                self.assertIs(repair_perimeter(b, text), b)

    def test_do_not_duplicate_planted_or_named_shrubs(self):
        for kind, name in (("shrub", "Low green"), ("hedge", "Low green"), ("planting", "شجيرات عطرية"),
                           ("garden", "Flowering hedge"), ("planter", "سياج نباتي"), ("garden", "bushes")):
            with self.subTest(kind=kind, name=name):
                b = boundary()
                b["site"]["features"].append(feature("plant", kind, name, [12, 7, 1, 1]))
                self.assertIs(repair_perimeter(b, PERIMETER), b)

    def test_hold_openings_sightlines_services_setbacks_and_pins_clear(self):
        for conflict in ("path", "garden", "tank", "fence", "pool", "terrace", "fire_pit", "tree", "bench",
                         "windows", "doors", "camera", "setback", "lock", "measured", "shape", "objects"):
            with self.subTest(conflict=conflict):
                b = boundary()
                site = b["site"]
                g = site["features"][0]
                if conflict in ("windows", "doors"):
                    room = dict(rect=[5, 10, 4, 3], role="bedroom")
                    room[conflict] = [dict(edge="N", offset=1, width=1)]
                    b["floors"]["g"]["rooms"].append(room)
                elif conflict == "camera":
                    b["meta"]["views"] = [dict(camera=[6, 2, 12], target=[6, 1, 1])]
                elif conflict == "setback":
                    site["setbacks_m"] = dict(N=2)
                elif conflict == "lock":
                    g["user_placed"] = True
                elif conflict == "measured":
                    b["meta"]["outdoor_sizes"] = [dict(feature_id=g["id"])]
                elif conflict == "shape":
                    g["shape"] = "circle"
                elif conflict == "objects":
                    site["objects"] = [dict(kind="utility")]
                else:
                    z = 6 if conflict == "fire_pit" else 1.5
                    site["features"].append(feature("block", conflict, "Object", [5.2, z, .5, .5]))
                self.assertIs(repair_perimeter(b, PERIMETER), b)


if __name__ == "__main__":
    unittest.main()
