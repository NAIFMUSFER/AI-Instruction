"""Outside sightlines and fail-closed editing on new proposals."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from acs_private_terrace import findings, repair
from acs_service_privacy import _hits
from acs_site_features import measured_site_form
from acs_spatial_review import start
from acs_pool_view import findings as view_notes


BRIEF = "أريد جلسة خارجية خاصة أمام الغرفة مع حماية الخصوصية."


def model():
    room = dict(id="bed", name="غرفة نوم", role="bedroom", rect=[1, 5, 3.9, 5],
                doors=[dict(edge="E", offset=3.8, width=1)])
    return dict(levels=[dict(index=0, template="base")], floors=dict(base=dict(rooms=[room])),
                site=dict(w=18, d=18, features=[
                    dict(kind="seating", name="جلسة خاصة أمام الجناح", h=.06, rect=[5, 5, 3.2, 4]),
                    dict(kind="sofa", rect=[5.3, 5.4, 1.8, .8]),
                    dict(kind="table", rect=[5.5, 7, 1, .6]),
                    dict(kind="planting", name="صف نباتات للخصوصية", h=.8, rect=[7.58, 5.1, .5, 3]),
                    dict(kind="path", name="ممر خاص", rect=[5, 9, 3.2, 1]),
                    dict(kind="walkway", name="ممشى", rect=[8.2, 2, 1.5, 12]),
                    dict(kind="deck", name="جلسة عائلية", rect=[10, 3, 4.5, 3.5])]))


class WaterView(unittest.TestCase):
    request = "تراس بإطلالة على المسبح."

    def example(self):
        m = model()
        m["site"]["features"] = [
            dict(kind="terrace", name="جلسة عائلية", rect=[5, 2, 4, 3]),
            dict(kind="sofa", rect=[6, 3, 2, 1]),
            dict(kind="pool", rect=[5, 8, 4, 7]),
            dict(kind="pool_fence", h=1.5, rect=[4, 6, 7, .1])]
        return m

    def test_measured_barrier_is_reported_without_altering_the_design(self):
        from acs_spatial_review import findings as review, enabled
        for swap in (False, True):
            m = self.example()
            if swap:
                for item in m["site"]["features"]:
                    x, z, w, d = item["rect"]
                    item["rect"] = [z, x, d, w]
            orig = deepcopy(m)
            draft = start(m, self.request)
            self.assertTrue(enabled(draft))
            notes = [n for n in review(draft, self.request)[1] if n["code"] == "POOL_VIEW_OBSTRUCTED"]
            self.assertEqual([n["severity"] for n in notes], ["advisory"])
            self.assertEqual(draft["site"], orig["site"])
            self.assertEqual(orig, m)
            self.assertEqual(start(draft, self.request), draft)
            m["meta"] = {"acs_plan_source": "signed drawing"}
            self.assertIs(start(m, self.request), m)

    def test_sight_is_checked_at_the_crossing_height(self):
        m = self.example()
        fence = m["site"]["features"][-1]
        fence.update(h=.25)
        self.assertEqual(view_notes(m, self.request), [])
        fence.update(h=1.5, material="زجاج أمان شفاف")
        self.assertEqual(view_notes(m, self.request), [])
        fence.update(material="زجاج غير شفاف")
        self.assertTrue(view_notes(m, "Family patio overlooking the pool"))
        fence.update(rect=[4, 5.5, .6, .1])
        self.assertEqual(view_notes(m, self.request), [])
        fence.update(rect=[4, 6, 7, .1], h=None)
        self.assertEqual(view_notes(m, self.request), [])

    def test_dont_infer_a_view_from_a_pool_or_a_withdrawn_request(self):
        m = self.example()
        for text in ("جلسة عائلية ومسبح", "لا أريد جلسة تطل على المسبح", "جلسة تطل على المسبح إن أمكن",
                     self.request + " ألغِ المسبح.", "optional seating overlooking pool", None):
            self.assertEqual(view_notes(m, text), [], text)
        m["site"]["features"].append(dict(kind="pool", rect=[1, 2, 3, 4]))
        self.assertEqual(view_notes(m, self.request), [])


class Terrace(unittest.TestCase):
    def test_projection_preserves_entries_in_all_orientations(self):
        for swapped in (False, True):
            for mirrored in (False, True):
                m = model()
                room = m["floors"]["base"]["rooms"][0]
                for obj in m["site"]["features"] + [room]:
                    x, y, w, d = obj["rect"]
                    if mirrored:
                        x = round(18-x-w, 5)
                    obj["rect"] = [y, x, d, w] if swapped else [x, y, w, d]
                room["doors"][0]["edge"] = ("NS" if swapped else "WE")[not mirrored]
                saved = deepcopy(m)
                self.assertEqual(findings(m, BRIEF)[0]["code"], "PRIVATE_TERRACE_SIGHT")
                fixed = repair(m, BRIEF)
                self.assertEqual(m, saved)
                self.assertIsNot(fixed, m)
                parts = fixed["site"]["features"]
                self.assertEqual(parts[:-1], [dict(m["site"]["features"][0], kind="terrace"), *m["site"]["features"][1:]])
                self.assertEqual(measured_site_form(parts[-1]), dict(site_form="screen", height_m=1.8))
                self.assertTrue(parts[-1]["opaque"])
                self.assertEqual(findings(fixed, BRIEF), [])
                self.assertIs(repair(fixed, BRIEF), fixed)
                self.assertEqual(fixed["floors"], m["floors"])
                self.assertIn("١٫٨", fixed["meta"]["repairs"][-1]["text"])
                # Verify extremal rays independently, including the remote corner.
                def corners(f):
                    x, y, w, d = f["rect"]
                    return [(xx, yy) for xx in (x, x+w) for yy in (y, y+d)]
                for a in corners(parts[1]):
                    for b in corners(parts[-2]):
                        self.assertTrue(_hits(a, b, parts[-1]["rect"]))

    def test_explicit_request_only(self):
        m = model()
        for b in ("", "جلسة خاصة.", "لا أريد جلسة خاصة أو ساتر خصوصية", "جلسة عائلية مع خصوصية",
                  "جلسة خاصة للخصوصية إن أمكن", BRIEF+" بدون ساتر", BRIEF+" لا تعدل الجلسة",
                  BRIEF+" بدون حواجز", BRIEF+" أبق الساتر مفتوحًا", BRIEF+" احذف الجلسة الخاصة",
                  BRIEF+" ألغ الساتر", BRIEF+" تراجع عن طلب الساتر", BRIEF+" ممنوع إضافة حواجز",
                  BRIEF+" خل الجلسة مفتوحة", BRIEF+" لا أريد خصوصية للجلسة", "جلسة خاصة بعرض ٣ م للخصوصية"):
            self.assertIs(repair(m, b), m, b)
        self.assertIsNot(repair(m, BRIEF+" حاجز يمنع الرؤية من المدخل."), m)
        en = "Private outdoor seating with a privacy screen."
        m["site"]["features"][0]["name"] = "Private terrace"
        m["site"]["features"][-1]["name"] = "Family patio"
        self.assertIsNot(repair(m, en), m)
        self.assertIs(repair(m, en+" No screens."), m)
        m["meta"] = dict(acs_plan_source="import")
        self.assertIs(start(m, BRIEF), m)

    def test_reject_locked_raised_and_uncertain_geometry(self):
        for i, patch in ((0, {"locked": True}), (2, {"fixed": True}), (1, {"approved": True}),
                         (0, {"h": 0.7}), (0, {"height": .02}), (0, {"rotation": 30}),
                         (0, {"shape": "circle"}), (3, {"name": "زارع"}), (3, {"rect": [0, 0, 0, 0]}),
                         (4, {"kind": "road"}), (4, {"rect": [4, 9, 1, 1]}), (2, {"kind": "pool"}),
                         (6, {"id": "terrace_privacy_panel"}), (6, {"name": "تفاصيل"})):
            m = model()
            m["site"]["features"][i].update(patch)
            self.assertIs(repair(m, BRIEF), m, patch)
        for k, v in (("locked_features", ["z"]), ("objects", [{}]), ("setbacks_m", {"W": 10})):
            m = model()
            m["site"][k] = v
            self.assertIs(repair(m, BRIEF), m)
        m = model()
        m["levels"].append(dict(index=1, template="base"))
        self.assertIs(repair(m, BRIEF), m)
        self.assertEqual(findings(m, BRIEF)[0]["code"], "PRIVATE_TERRACE_UNVERIFIED")

    def test_do_not_cut_through_paths_furniture_or_window_frontage(self):
        for k in ("path", "door", "chair", "pool", "barrier", "gate", "tree"):
            m = model()
            m["site"]["features"].append(dict(kind=k, rect=[7.3, 5, .3, 1]))
            self.assertIs(repair(m, BRIEF), m)
        for key in ("windows", "doors"):
            m = model()
            m["floors"]["base"]["rooms"].append(dict(rect=[7, 1, 2, 2.2], **{key: [dict(edge="S", offset=.45, width=1.2)]}))
            self.assertIs(repair(m, BRIEF), m)

    def test_porous_labels_are_not_taken_as_proof(self):
        for changed in ({"h": 1}, {"material": "شبك"}, {"opaque": False}, {"openings": [{}]}):
            m = repair(model(), BRIEF)
            m["site"]["features"][-1].update(changed)
            self.assertEqual(findings(m, BRIEF)[0]["code"], "PRIVATE_TERRACE_SIGHT")
            self.assertIs(repair(m, BRIEF), m)


if __name__ == "__main__":
    unittest.main()
