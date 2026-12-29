"""Geometric invariants for short, requested pedestrian approaches."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]
from acs_pedestrian_links import repair
from acs_service_path import _collision
from test_spatial_intent import door, plan, room


def site(*rows, rooms=()):
    m = plan(*(rooms or (room("office", 14, 15),)))
    m["levels"][0]["index"] = 0
    features = [dict(kind=k, name=n, rect=r, id=str(i)) for i, (k, n, r) in enumerate(rows)]
    m.update(wall_t=.2, site=dict(w=20, d=20, features=features))
    return m


SLEEP = "ممر مشاة يصل إلى وحدات النوم"
PLAY = "ممر إلى منطقة ألعاب الأطفال"
PLAYGROUND = ("playground", "ملعب الأطفال", [4, 4, 3, 3])
PATH = ("path", "ممر الحديقة", [3, 8.5, 9, 1.2])


class Walks(unittest.TestCase):
    def changed(self, model, text, additions=1):
        old = deepcopy(model)
        out = repair(model, text)
        self.assertEqual(old, model)
        self.assertNotEqual(out, model)
        self.assertEqual(repair(out, text), out)
        self.assertEqual(out["floors"], model["floors"])
        self.assertEqual(len(out["site"]["features"]), len(model["site"]["features"]) + additions)
        self.assertTrue(out["meta"]["repairs"])
        return out["site"]["features"]

    def test_spur_uses_clear_width_and_does_not_cross_existing_furniture(self):
        m = site(PLAYGROUND, PATH, ("bench", "bench", [4.1, 6.8, 1.8, .6]))
        f = self.changed(m, PLAY)
        self.assertEqual(f[:-1], m["site"]["features"])
        self.assertEqual(f[-1]["rect"], [6.1, 7, .9, 1.5])
        self.assertFalse(_collision(f[-1]["rect"], f[2]["rect"]))
        self.assertEqual(self.changed(m, "A walkway to the playground")[-1], f[-1])

    def test_door_normals_and_wall_faces(self):
        for edge, path, expected in (
                ("N", [3, 2, 5, 1.5], [5.05, 3.5, .9, .4]),
                ("W", [2, 3, 1.5, 5], [3.5, 5.05, .4, .9]),
                ("S", [3, 8.5, 5, 1.5], [5.05, 7.1, .9, 1.4]),
                ("E", [8.5, 3, 1.5, 5], [7.1, 5.05, 1.4, .9])):
            b = room("bedroom", 4, 4, door(edge, 1.5))
            m = site(("path", "walking", path), rooms=[b])
            self.assertEqual(self.changed(m, SLEEP)[-1]["rect"], expected)

    def test_pool_hygiene_only_on_dry_side(self):
        rooms = [room("toilet", 3, 2, door("S"), name="دورة مياه المسبح"),
                 room("multipurpose", 6, 2, door("S"), name="غرفة تبديل المسبح"),
                 room("mechanical", 9, 2, door("S"), name="معدات المسبح")]
        m = site(("path", "Pool path", [2, 6, 12, 1.5]), ("fence", "", [1, 7.5, 13, .1]),
                 ("pool", "", [2, 8, 8, 2]), rooms=rooms)
        f = self.changed(m, "ممر يصل إلى غرفة تبديل المسبح ودورة مياه المسبح", 2)
        self.assertEqual([x["rect"] for x in f[-2:]], [[3.55, 5.1, .9, .9], [6.55, 5.1, .9, .9]])
        self.assertEqual(repair(m, "ممر مشاة إلى بوابة المسبح"), m)

    def test_entry_garden_requires_a_pedestrian_gate_on_the_same_path(self):
        m = site(("path", "Entry", [9, 15, 2, 4.8]), ("gate", "بوابة المشاة", [9, 19.8, 2, .2]),
                 ("garden", "حديقة المدخل", [6, 15, 2, 3]))
        text = "مدخل المشاة ثم ممر وحديقة استقبال"
        self.assertEqual(self.changed(m, text)[-1]["rect"], [8, 16.05, 1, .9])
        for name in ("بوابة سيارات", "بوابة مشاة الخدمة"):
            m["site"]["features"][1]["name"] = name
            self.assertEqual(repair(m, text), m)

    def test_circle_reaches_arc_with_both_edges_of_walk(self):
        m = site(("terrace", "Firepit seating", [3, 3, 4, 4]), PATH)
        m["site"]["features"][0]["shape"] = "circle"
        f = self.changed(m, "Walkway to the firepit")
        x, z, w, d = f[-1]["rect"]
        self.assertAlmostEqual(z+d, 8.5)
        for end in (x, x+w):
            self.assertLess((end-5)**2+(z-5)**2, 4)

    def test_circular_patio_uses_a_clear_side_if_benches_block_centre(self):
        m = site(("terrace", "Firepit seating", [4, 1, 6, 6]), PATH,
                 ("bench", "Seat", [6, 6, 2, .7]))
        m["site"]["features"][0]["shape"] = "circle"
        f = self.changed(m, "Walkway to the seating")
        x, z, w, d = f[-1]["rect"]
        self.assertTrue(x+w < 6 or x > 8)
        self.assertAlmostEqual(z+d, 8.5)
        for end in (x, x+w):
            self.assertLess((end-7)**2+(z-4)**2, 9)

    def test_planted_area_approach_stops_at_the_boundary(self):
        m = site(("garden", "بستان مثمر", [4, 4, 3, 3]), PATH, ("tree", "Fruit tree", [4, 5, 2, 1.8]))
        f = self.changed(m, "أريد بستان فاكهة. تربط الممرات جميع المناطق")
        self.assertEqual(f[-1]["rect"], [5.05, 7, .9, 1.5])
        self.assertEqual(repair(m, "حديقة وبستان وممر المدخل"), m)

    def test_private_landing_stays_paved_without_double_area(self):
        b = room("bedroom", 2, 2, door("E", 2.3))
        m = site(("path", "Private bedroom approach", [5.1, 3.65, 1.5, 1.5]),
                 ("terrace", "Private terrace", [5.15, 1.9, 1.4, 1.65]),
                 ("chair", "Chair", [5.35, 2, .7, .7]), rooms=[b])
        text = SLEEP + ". جلسة خاصة أمام الباب"
        self.assertEqual(repair(m, SLEEP), m)
        f = self.changed(m, text, 0)
        self.assertEqual(f[2], m["site"]["features"][2])
        self.assertFalse(_collision(f[0]["rect"], f[1]["rect"]))
        self.assertEqual(f[0]["rect"], [5.1, 4.25, 1.5, .9])
        self.assertEqual(f[1]["rect"], [5.1, 1.9, 1.5, 2.35])
        for i in (0, 1):
            m["meta"] = dict(outdoor_sizes=[dict(feature_id=str(i))])
            self.assertEqual(repair(m, text), m)

    def test_named_entry_serves_only_its_adjacent_bedroom(self):
        bedroom = room("bedroom", 2, 2, door("S", 1.5), name="غرفة نوم الجناح الشرقي")
        m = site(("path", "مدخل الجناح الشرقي", [2.5, 5.4, 2, 2]), rooms=[bedroom])
        self.assertEqual(self.changed(m, SLEEP)[-1]["rect"], [3.05, 5.1, .9, .3])
        for name in ("مدخل الجناح", "مدخل الجناح الغربي", "مدخل مشترك للجناح الشرقي",
                     "مدخل الضيوف", "مدخل الخدمة للجناح الشرقي", "مدخل المشاة الرئيسي"):
            wrong = deepcopy(m)
            wrong["site"]["features"][0]["name"] = name
            self.assertEqual(repair(wrong, SLEEP), wrong, name)
        for name in ("طريق الضيوف", "وصلة خدمة", "مدخل رئيسي", "ممر الزوار", "ممر مشترك"):
            cross = deepcopy(m)
            cross["site"]["features"].append(dict(kind="path", name=name, rect=[2, 7.4, 4, 1.1]))
            self.assertEqual(repair(cross, SLEEP), cross, name)
        duplicate = room("bedroom", 9, 2, door("S"), name="الجناح الشرقي")
        m["floors"]["g"]["rooms"].append(duplicate)
        self.assertEqual(repair(m, SLEEP), m)
        m["floors"]["g"]["rooms"].pop()
        m["site"]["features"][0]["rect"][1] = 7
        self.assertEqual(repair(m, SLEEP), m)

    def test_seating_must_be_a_low_furnished_floor_before_retiling(self):
        bedroom = room("bedroom", 2, 2, door("E", 2), name="North suite")
        m = site(("path", "North suite entrance", [5.1, 3.4, 2, 1.8]),
                 ("seating", "Private seating", [5.1, 1.6, 2, 1.8]),
                 ("armchair", "Armchair", [5.45, 1.8, .8, .8]), rooms=[bedroom])
        m["site"]["features"][1]["h"] = .04
        text = "Walkway to bedroom. Private patio at door."
        rows = self.changed(m, text, 0)
        self.assertEqual(rows[1]["kind"], "seating")
        self.assertEqual(rows[1]["rect"], [5.1, 1.6, 2, 2.4])
        self.assertEqual(rows[0]["rect"], [5.1, 4, 2, 1.2])
        self.assertEqual(rows[2], m["site"]["features"][2])
        self.assertFalse(_collision(rows[0]["rect"], rows[1]["rect"]))
        for fields in (dict(h=.45), dict(h=None), dict(h=True), dict(height=.8),
                       dict(name="Private seating bench"), dict(approved=True), dict(depth_m=1.8)):
            bad = deepcopy(m)
            bad["site"]["features"][1].update(fields)
            self.assertEqual(repair(bad, text), bad, fields)
        m["site"]["features"][2]["rect"][0] = 10
        self.assertEqual(repair(m, text), m)

    def test_fruit_garden_only_at_clear_requested_edge(self):
        m = site(("garden", "أشجار مثمرة", [4, 4, 3, 3]), ("path", "ممر الحديقة", [4, 7.08, 3, 1.3]),
                 ("tree", "شجرة تين", [4.4, 4.3, 2, 2.5]))
        text = "أشجار مثمرة. ممرات تربط جميع المناطق."
        self.assertEqual(self.changed(m, text)[-1]["rect"], [5.05, 7, .9, .08])
        for name, direct in (("حديقة الأشجار المثمرة", "ممشى يصل إلى الأشجار المثمرة"),
                             ("Fruit tree garden", "Walkway to the fruit trees")):
            requested = deepcopy(m)
            requested["site"]["features"][0]["name"] = name
            self.assertEqual(self.changed(requested, direct)[-1]["rect"], [5.05, 7, .9, .08])
        for brief in ("ممر للمقاعد", "ممرات تربط جميع المناطق. لا أريد أشجار مثمرة", "أشجار مثمرة"):
            self.assertEqual(repair(m, brief), m)
        for kind, rect in (("screen", [4, 7.02, 3, .05]), ("planter", [4, 6.5, 3, .48]),
                           ("fence", [4, 7.45, 3, .05])):
            bad = deepcopy(m)
            bad["site"]["features"].append(dict(kind=kind, rect=rect))
            self.assertEqual(repair(bad, text), bad)
        m["site"]["features"][0]["kind"] = "tree"
        self.assertEqual(repair(m, text), m)

    def test_never_cross_objects_or_link_to_unrelated_circulation(self):
        for kind in ("chair", "tree", "road", "driveway", "fence", "pool", "pool_door",
                     "barrier", "screen", "parking", "tank", "wall", "unknown"):
            m = site(PLAYGROUND, PATH, (kind, "", [3, 8, 5, .05]))
            self.assertEqual(repair(m, PLAY), m)
        for name in ("guest entry", "ممر الضيوف", "وصلة خدمة الحاويات", "وصلة السيارات", "private path"):
            m = site(PLAYGROUND, ("path", name, PATH[2]))
            self.assertEqual(repair(m, PLAY), m)
        m = site(PLAYGROUND, PATH, rooms=[room("office", 4, 7)])
        self.assertEqual(repair(m, PLAY), m)
        # Only a slot touching the guest path would fit, which would also connect it.
        m = site(PLAYGROUND, PATH, ("path", "Guest", [3, 7, 2.05, 1.4]),
                 ("wall", "Screen", [5.95, 7, 3, 1.4]))
        self.assertEqual(repair(m, PLAY), m)

    def test_no_implicit_path_or_unsupported_model(self):
        m = site(PLAYGROUND, PATH)
        for brief in ("", None, "ألعاب أطفال", "لا أريد " + PLAY, PLAY + " إذا أمكن",
                      "ممر بعرض ١٫٥ متر لمنطقة ألعاب الأطفال", "Optional walkway to playground",
                      "ممر لمجلس الضيوف", "Service path to the playground"):
            self.assertEqual(repair(m, brief), m)
        for edit in (lambda b: b.update(approved=True),
                     lambda b: b.update(meta=dict(acs_plan_source="manual")),
                     lambda b: b["site"]["features"][0].update(fixed=True),
                     lambda b: b["site"]["features"][1].update(rect=[3, 13, 5, 2]),
                     lambda b: b["site"]["features"][1].update(rect=[3, 8, .35, 2]),
                     lambda b: b["site"]["features"][1].update(rect=[3, float("nan"), 5, 2]),
                     lambda b: b["site"]["features"][1].update(rect=[3, 7, 5, 2]),
                     lambda b: b["floors"]["g"]["rooms"][0].update(floor_level=.3),
                     lambda b: b["site"].update(ground_level_m=-.5),
                     lambda b: b["levels"].append(dict(index=1, template="u"))):
            b = deepcopy(m)
            edit(b)
            self.assertIs(repair(b, PLAY), b)


if __name__ == "__main__":
    unittest.main()
