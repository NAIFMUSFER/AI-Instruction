"""Synthetic outdoor screening cases. No project brief, owner data or generated plans."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from acs_self_heal import view_rows
from acs_service_privacy import findings, repair
from acs_site_features import measured_site_form

BRIEF = "أريد حجب الخدمات عن الجلسات الخارجية."


def draft():
    room = dict(id="u", name="غرفة المعدات", role="mechanical", rect=[8, 6, 2, 2])
    features = [
        dict(id="a", name="ساتر الخدمات", kind="screen", rect=[6, 1, .2, 5.8], h=2),
        dict(id="b", name="ساتر الحاويات", kind="screen", rect=[6, 7, .2, 4], h=2),
        dict(id="c", name="جلسة الأسرة", kind="deck", rect=[2, 5.9, 2, 2])]
    return dict(levels=[dict(index=0, template="g")], floors={"g": dict(rooms=[room])},
                site=dict(w=16, d=14, features=features))


class ServicePrivacy(unittest.TestCase):
    def test_join_changes_one_end_preserves_inputs_and_ground_routes(self):
        for swap in (False, True):
            m = draft()
            features = m["site"]["features"]
            features.append(dict(kind="path", name="ممر الصيانة", rect=[6.5, 1, 1.4, 10]))
            features.append(dict(kind="walkway", name="ممر الحديقة", rect=[4.4, 1, 1.2, 10]))
            if swap:
                for x in features + m["floors"]["g"]["rooms"]:
                    a, b, w, d = x["rect"]
                    x["rect"] = [b, a, d, w]
            old = deepcopy(m)
            alert, = findings(m, BRIEF)
            self.assertEqual(alert["severity"], "advisory")
            self.assertEqual(alert["code"], "SERVICE_PRIVACY")
            fixed = repair(m, BRIEF)
            self.assertEqual(m, old)
            self.assertEqual(fixed["site"]["features"][0]["rect"], [1, 6, 6, .2] if swap else [6, 1, .2, 6])
            self.assertEqual(fixed["site"]["features"][1:], features[1:])
            self.assertEqual(fixed["floors"], m["floors"])
            self.assertEqual(len(view_rows(fixed)), 1)
            self.assertEqual(findings(fixed, BRIEF), [])
            self.assertIs(repair(fixed, BRIEF), fixed)

    def test_oblique_ray_and_right_angle_return(self):
        m = draft()
        features = m["site"]["features"]
        features[1]["rect"] = [6, 7, 6, .2]
        features[2]["rect"] = [1, 9, 2, 2]
        m["floors"]["g"]["rooms"][0]["rect"] = [8, 4, 2, 2]
        self.assertTrue(findings(m, BRIEF))
        fixed = repair(m, BRIEF)
        self.assertEqual(fixed["site"]["features"][0]["rect"], [6, 1, .2, 6])
        self.assertEqual(fixed["site"]["features"][1:], features[1:])
        self.assertEqual(findings(fixed, BRIEF), [])

    def test_only_explicitly_named_measured_legacy_screens(self):
        m = draft()
        for f in m["site"]["features"][:2]:
            f["kind"] = "wall"
        fixed = repair(m, BRIEF)
        for f in fixed["site"]["features"][:2]:
            self.assertEqual(measured_site_form(f), dict(site_form="screen", height_m=2))
        self.assertEqual(len(view_rows(fixed)), 2)
        m["site"]["features"][0]["name"] = "جدار الخدمات"
        self.assertIs(repair(m, BRIEF), m)

    def test_no_inferred_height_opacity_or_privacy_from_planting(self):
        for data in (dict(h=None), dict(h=1.1), dict(h=2, height=3), dict(material="glass"),
                     dict(opaque=False), dict(name="ساتر الخدمات المفرغ"), dict(kind="fence"),
                     dict(kind="hedge"), dict(shape="circle"), dict(openings=[{}])):
            with self.subTest(data=data):
                m = draft()
                m["site"]["features"][0].update(data)
                self.assertIs(repair(m, BRIEF), m)
                m["site"]["features"][0]["rect"][3] = 6
                self.assertTrue(findings(m, BRIEF))

    def test_walks_obstacles_and_openings(self):
        for kind in ("service_path", "walkway", "paving", "gate", "ramp", "tree", "pool_fence", "light"):
            with self.subTest(kind=kind):
                m = draft()
                m["site"]["features"].append(dict(kind=kind, rect=[5, 6.8, 2, .2]))
                self.assertIs(repair(m, BRIEF), m)
        m = draft()
        room = m["floors"]["g"]["rooms"][0]
        room.update(rect=[7, 6, 2, 2], doors=[dict(edge="W", offset=1, width=.9)])
        self.assertIs(repair(m, BRIEF), m)

    def test_no_automatic_change_for_uncertain_or_owner_inputs(self):
        for edit in (lambda m: m.update(approved=True),
                     lambda m: m.update(meta=dict(acs_plan_source={"origin": "upload"})),
                     lambda m: m.update(meta=dict(outdoor_sizes=[dict(feature_id="a")])),
                     lambda m: m["levels"].append(dict(index=1, template="g")),
                     lambda m: m["site"].update(paths=[{}]),
                     lambda m: m["site"].update(locked_features=["a"]),
                     lambda m: m["site"]["features"][0].update(position_locked=True),
                     lambda m: m["site"]["features"][1].update(length=4),
                     lambda m: m["site"]["features"][0].update(rect=[6, 1, .2, 5]),
                     lambda m: m["site"]["features"][1].update(rect=[6.1, 7, .2, 4]),
                     lambda m: m["site"]["features"].pop(1),
                     lambda m: m["site"]["features"].append(dict(kind="deck", name="جلسة الطعام", rect=[7, 2, 2, 2]))):
            m = draft()
            edit(m)
            self.assertIs(repair(m, BRIEF), m)
            self.assertTrue(findings(m, BRIEF))

    def test_request_scope_and_explicit_measurements(self):
        m = draft()
        for brief in ("أريد جلسة خلف مبنى الخدمات", "لا تحجب الخدمات عن الجلسات",
                      "No screen between services and seating.", "أريد حجب المواقف عن الجلسة. يوجد مبنى خدمات.",
                      BRIEF + " لا أريد ساتر الخدمات."):
            self.assertEqual(findings(m, brief), [])
            self.assertIs(repair(m, brief), m)
        self.assertIs(repair(m, BRIEF + " طول الساتر ٥ أمتار."), m)
        self.assertIs(repair(m, BRIEF + " لا تعدّل السواتر."), m)
        self.assertIs(repair(m, BRIEF + " لا تغلق الفتحة."), m)
        self.assertIsNot(repair(m, "Hide services from the outdoor seating."), m)
        deck = m["site"]["features"].pop()
        deck.update(role="terrace")
        m["floors"]["g"]["rooms"].append(deck)
        self.assertTrue(findings(m, BRIEF))
        self.assertFalse(findings(repair(m, BRIEF), BRIEF))

    def test_invalid_or_excessive_input_cannot_trigger_repairs(self):
        cycle = draft()
        cycle["meta"] = cycle
        for model in (None, {}, [], cycle, dict(draft(), levels=[None]),
                      dict(draft(), meta={"data": [0]*50000}), dict(draft(), meta={"n": 10**400})):
            self.assertIs(repair(model, BRIEF), model)
            self.assertEqual(findings(model, BRIEF)[0]["severity"], "advisory")
        for edit in (lambda m: m["site"]["features"].extend([{}]*200),
                     lambda m: m["site"]["features"][0].update(h=float("nan")),
                     lambda m: m["site"]["features"][1].update(rect=[1, 2]),
                     lambda m: m["site"]["features"][2].update(name=["bad"]),
                     lambda m: m["floors"]["g"]["rooms"][0].update(doors=1),
                     lambda m: m["floors"]["g"]["rooms"].extend([
                         dict(name="معدات", role="plant_room", rect=[9, j, 1, 1]) for j in range(65)])):
            m = draft()
            edit(m)
            self.assertIs(repair(m, BRIEF), m)
            self.assertTrue(findings(m, BRIEF))
        m = draft()
        self.assertIs(repair(m, BRIEF*5000), m)
        self.assertEqual(findings(m, None), [])


if __name__ == "__main__":
    unittest.main()
