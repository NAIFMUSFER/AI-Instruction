"""New site admission. Use synthetic footprints in all four orientations."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from acs_service_access import repair
from acs_site_features import record_neighbor_lots
from acs_spatial_review import start
from acs_design_rules import text

REQUEST = "ممر خدمة للتوريد والوصول إلى الحاويات."


def draft():
    gate = dict(kind="gate", id="in", edge="N", span=[1, 2.5], name="بوابة الخدمة", rect=[1, 0, 1.5, .2])
    paths = [dict(kind="path", id="s", name="ممر خدمة", rect=[1, .2, 1.5, 10]),
             dict(kind="path", id="t", name="فرع الصيانة", rect=[2.5, 5, 5, 1.5])]
    bins = dict(kind="bin", id="w", name="حاوية", rect=[3.4, 9.9, 1.3, .7])
    room = dict(role="storage", rect=[4, 6.7, 3, 3], id="unit", name="مخزن",
                doors=[dict(id="open", edge="N", offset=1.6, width=1)])
    return dict(meta={"type": "villa"}, levels=[{"index": 0, "template": "a"}],
                floors={"a": {"rooms": [room]}}, wall_t=.2,
                site=dict(w=12, d=12, features=[gate, *paths, bins]))


def rotate(m):
    for obj in m["site"]["features"] + m["floors"]["a"]["rooms"]:
        x, y, w, d = obj["rect"]
        obj["rect"] = [round(12-y-d, 5), x, d, w]
        for door in obj.get("doors", []) + ([obj] if obj.get("kind") == "gate" else []):
            edge = door["edge"]
            if edge in "EW" and "offset" in door:
                door["offset"] = d-door["offset"]
            door["edge"] = dict(N="E", E="S", S="W", W="N")[edge]
            if "span" in door:
                r = obj["rect"]
                i = int(door["edge"] in "EW")
                door["span"] = [r[i], r[i]+r[i+2]]


class ServiceAccess(unittest.TestCase):
    def test_four_facades_no_change_to_source_or_openings(self):
        model = draft()
        for _ in range(4):
            source = deepcopy(model)
            out = repair(model, REQUEST)
            self.assertEqual(source, model)
            self.assertEqual(model["floors"], out["floors"])
            features = out["site"]["features"]
            self.assertEqual(features[:4], source["site"]["features"])
            self.assertEqual(len(features), 7)
            self.assertEqual(len(out["meta"]["repairs"]), 3)
            self.assertEqual(len({f["id"] for f in features}), 7)
            self.assertIs(repair(out, REQUEST), out)
            rotate(model)

    def test_only_reachable_thresholds_and_short_returns(self):
        src = draft()
        self.assertEqual(repair(src, "ممر خدمة")["site"]["features"][-1]["rect"], [5.1, 6.5, 1., .1])
        src["site"]["features"][3]["rect"] = [3.2, 3., .9, 1.]
        out = repair(src, "Service path to bins")
        self.assertEqual(len(out["site"]["features"]), 6)
        self.assertEqual(out["site"]["features"][-1]["rect"], [2.5, 3., .7, 1.])
        src["site"]["features"][3]["rect"] = [7., 1., 1., 1.]
        self.assertEqual(len(repair(src, REQUEST)["site"]["features"]), 5)

    def test_ambiguous_networks_cannot_borrow_a_family_route(self):
        for patch in [dict(name="مسار العائلة"), dict(name="ممر خدمة السيارات"),
                      dict(rect=[1, .4, 1.5, 9.8]), dict(rect=[2.5, .2, 1, 10])]:
            src = draft()
            src["site"]["features"][1].update(patch)
            self.assertIs(repair(src, REQUEST), src)
        for patch in [dict(edge="E"), dict(rect=[1, 1, 1.5, .2]), dict(name="بوابة المشاة")]:
            src = draft()
            src["site"]["features"][0].update(patch)
            self.assertIs(repair(src, REQUEST), src)

    def test_no_overlap_and_no_stretching_at_an_off_axis_door(self):
        for r in ([5.6, 6.53, .2, .05], [3., 5., 1., 1.]):
            m = draft()
            m["site"]["features"].append(dict(id="screen", kind="screen", name="حاجز", rect=r))
            self.assertIs(repair(m, "ممر خدمة"), m)
        for patch in [dict(offset=.2), dict(width=.4), dict(offset=3.3), dict(width=float('nan'))]:
            m = draft()
            m["floors"]["a"]["rooms"][0]["doors"][0].update(patch)
            self.assertIs(repair(m, "ممر خدمة"), m)

    def test_no_surface_on_either_leg_if_the_bend_is_blocked(self):
        for r in ([2.7, 10., .1, .1], [1.5, 10.3, .1, .1]):
            m = draft()
            m["site"]["features"].append(dict(kind="screen", rect=r))
            self.assertEqual(len(repair(m, REQUEST)["site"]["features"]), 6)

    def test_existing_sourced_sized_withdrawn_or_incomplete(self):
        for phrase in ["مطبخ", "بدون ممر خدمة", REQUEST+" ألغ ممر الخدمة", "ممر الخدمة بعرض متر",
                       "no service path", "service path width 2", "ممر خدمة ثابت"]:
            m = draft()
            self.assertIs(repair(m, phrase), m)
        for change in [lambda m: m["meta"].update(acs_plan_source="survey"),
                       lambda m: m["meta"].update(type="warehouse"),
                       lambda m: m["levels"].append(dict(index=1, template="a")),
                       lambda m: m["site"].update(obstacles=["unknown"]),
                       lambda m: m["floors"]["a"].update(locked=True),
                       lambda m: m["site"]["features"][0].update(pinned=True),
                       lambda m: m["site"]["features"][1].update(rect=[1, 2]),
                       lambda m: m["site"]["features"][1].update(id="service_link_1")]:
            m = draft()
            change(m)
            self.assertIs(repair(m, REQUEST), m)

    def test_real_entry_point_and_generation_rules(self):
        m = draft()
        out = start(m, REQUEST)
        self.assertEqual(len(out["site"]["features"]), 7)
        self.assertEqual(start(out, REQUEST), out)
        self.assertIn("touching corners", text(REQUEST))
        self.assertNotIn("touching corners", text("مكتب مدير"))


class NeighborLots(unittest.TestCase):
    def test_explicit_remaining_edges_only(self):
        for edge, word in zip("NESW", ("شمال", "شرق", "جنوب", "غرب")):
            model = draft()
            model["site"]["streets"] = [edge]
            brief = "الشارع من جهة ال%s، وباقي الواجهات أراضٍ مجاورة." % word
            out = record_neighbor_lots(model, brief)
            self.assertEqual(set(out["site"]["neighbors"]), set("NESW")-{edge})
            self.assertNotIn("neighbors", model["site"])
            self.assertIs(record_neighbor_lots(out, brief), out)

    def test_do_not_infer_from_absence_or_replace_existing_edges(self):
        m = draft()
        m["site"]["streets"] = ["N"]
        b = "الشارع شمالي وبقية الجهات جيران."
        for t in ("شارع شمالي", "الشارع غربي وبقية الجهات جيران.", "لا " + b, b+" شارع شرقي أيضا."):
            self.assertIs(record_neighbor_lots(m, t), m)
        for patch in (dict(streets=["N", "E"]), dict(neighbors={"W": "حديقة"}), dict(fixed=True)):
            model = deepcopy(m)
            model["site"].update(patch)
            self.assertIs(record_neighbor_lots(model, b), model)


if __name__ == "__main__":
    unittest.main()
