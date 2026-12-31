"""Detached service buildings, landscape objects and multi-floor grouping."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]
from test_spatial_intent import door, room, plan, status
from acs_service_path import join_thresholds
import acs_spatial_review as spatial
from acs_validate import _screen_bed

BRIEF = "ممر خدمة متصل بالمطبخ"


def compound():
    b = plan(room("kitchen", 1, 1, door("S", 2.5), id="a"),
             room("service_corridor", 2, 6, door("N", 2.1), id="b"))
    b["levels"][0]["index"] = 0
    b.update(wall_t=.2, site=dict(w=15, d=14, features=[
        dict(name="ممر التقديم", kind="path", rect=[1, 4.2, 3, 1.6]),
        dict(name="ممر التوريد", kind="path", rect=[4, 4.2, 2, 1.6])]))
    return b


def fenced():
    b = plan(room("office", 10, 1))
    b["levels"][0]["index"] = 0
    rows = [("pool", [4, 4, 2, 2]), ("fence", [3, 3, 4, .1]), ("fence", [3, 6.9, 4, .1]),
            ("fence", [6.9, 3.1, .1, 3.8]), ("fence", [3, 3.1, .1, 1.4]),
            ("fence", [3, 5.5, .1, 1.4]), ("pool_gate", [3, 4.5, .1, 1]), ("path", [1, 3, 1.5, 4])]
    b["site"] = dict(w=15, d=12, features=[dict(id=str(i), kind=k, rect=r) for i, (k, r) in enumerate(rows)])
    return b


class PoolAccess(unittest.TestCase):
    def test_exterior_only_full_gate_width_and_no_other_moves(self):
        for swap in (False, True):
            b = fenced()
            if swap:
                for f in b["site"]["features"]:
                    x, z, w, d = f["rect"]
                    f["rect"] = [z, x, d, w]
            old = deepcopy(b)
            text = "ممر مشاة إلى بوابة المسبح"
            m = spatial.start(b, text)
            self.assertEqual(b, old)
            features = m["site"]["features"]
            self.assertEqual(features[-1]["rect"], [4.5, 2.5, 1, .5] if swap else [2.5, 4.5, .5, 1])
            self.assertEqual(features[-2], b["site"]["features"][-1])
            self.assertEqual(features[-3]["rect"], b["site"]["features"][-2]["rect"])
            self.assertEqual(features[:-3], b["site"]["features"][:-2])
            self.assertEqual(spatial.start(m, text), m)

    def test_no_join_without_request_or_proof(self):
        for condition in ("long", "narrow", "obstructed", "approach", "fence", "locked", "imported",
                          "ambiguous", "width", "vehicle", "already", "inside", "room"):
            with self.subTest(condition=condition):
                b = fenced()
                features = b["site"]["features"]
                path = features[-1]
                if condition == "long":
                    path["rect"][2] -= .01
                if condition == "narrow":
                    path["rect"][3] = 2
                if condition == "obstructed":
                    features.append(dict(kind="bench", rect=[2.6, 4.6, .1, .1]))
                if condition == "approach":
                    features.append(dict(kind="tree", rect=[2.2, 4.7, .1, .1]))
                if condition == "fence":
                    features[1]["rect"][2] -= .3
                if condition == "locked":
                    features[-2]["locked"] = True
                if condition == "imported":
                    b["meta"] = dict(acs_plan_source="user")
                if condition == "ambiguous":
                    features.append(dict(kind="pool", rect=[8, 8, 1, 1]))
                if condition == "width":
                    path["width_m"] = 1.5
                if condition == "vehicle":
                    path["name"] = "مسار السيارات"
                if condition == "already":
                    path["rect"][2] = 2
                if condition == "inside":
                    path["rect"] = [3.2, 3.5, .6, 3]
                if condition == "room":
                    b["floors"]["g"]["rooms"][0]["rect"] = [2.6, 4.5, 1, 1]
                m = spatial.start(b, "اربط كل المناطق بممرات، مسبح خارجي")
                self.assertEqual(len(m["site"]["features"]), len(features))
        for text in ("مسبح في الحديقة", "لا أريد ممر للمسبح", "ممر للمسبح بعرض مترين",
                     "ممر للمسبح، عرض البوابة متر", "مسار للسيارات بجانب المسبح"):
            self.assertEqual(len(spatial.start(fenced(), text)["site"]["features"]), 8)


class Access(unittest.TestCase):
    def test_no_outdoor_paving_for_prohibited_or_indoor_connections(self):
        original = compound()
        linked = join_thresholds(original, BRIEF)
        for text in ("لا أريد " + BRIEF, "مابي " + BRIEF):
            self.assertEqual(status(original, text), ["met"])
            self.assertEqual(status(linked, text), ["unmet"])
            self.assertIs(join_thresholds(original, text), original)
            self.assertIs(join_thresholds(linked, text), linked)
        for suffix in (" من الداخل", " داخل المبنى", " من  الداخل"):
            self.assertEqual(status(linked, BRIEF + suffix), ["unmet"])
            self.assertIs(join_thresholds(original, BRIEF + suffix), original)

    def test_facing_thresholds_across_two_adjoining_strips(self):
        b = compound()
        old = deepcopy(b)
        self.assertEqual(status(b, BRIEF), ["unmet"])
        m = spatial.start(b, BRIEF)
        self.assertEqual(old, b)
        self.assertEqual(m["floors"], old["floors"])
        self.assertEqual(status(m, BRIEF), ["met"])
        self.assertEqual([v["rect"] for v in m["site"]["features"]], [[1, 4.1, 3, 1.8], [4, 4.1, 2, 1.8]])
        self.assertEqual(len(m["meta"]["repairs"]), 2)
        self.assertEqual(join_thresholds(m, BRIEF), m)
        self.assertEqual(status(m, "باب بين ممر الخدمة والمطبخ"), ["unmet"])

    def test_obstacles_discontinuities_and_locks_are_respected(self):
        for kind in ("gap", "not_full_width", "lock", "crossing", "no_entrance", "big_gap", "separate_floor"):
            with self.subTest(kind=kind):
                b = compound()
                a, c = features = b["site"]["features"]
                if kind == "gap":
                    c["rect"][0] += .02
                if kind == "not_full_width":
                    c["rect"][2] = .4
                if kind == "lock":
                    a["fixed"] = True
                if kind == "crossing":
                    features.append(dict(kind="barrier", rect=[3.8, 4, .1, 2]))
                if kind == "no_entrance":
                    b["floors"]["g"]["rooms"][0]["doors"] = []
                if kind == "big_gap":
                    a["rect"][1] += .03
                if kind == "separate_floor":
                    b["levels"][0]["index"] = 1
                self.assertIs(join_thresholds(b, BRIEF), b)
        b = compound()
        for text in ("، ممر الخدمة مسقوف", "، ممر الخدمة عرضه متران"):
            self.assertIs(join_thresholds(b, BRIEF+text), b)

    def test_real_footprints_and_stair_alignment(self):
        b = plan(room("stairs", 2, 0), room("office", 5, 0))
        b["levels"] = [dict(index=0, template="g"), dict(index=1, template="h")]
        b["floors"]["h"] = deepcopy(b["floors"]["g"])
        self.assertEqual(status(b, "مبنى واحد"), ["met"])
        b["floors"]["h"]["rooms"][0]["rect"][0] = 1
        self.assertEqual(status(b, "مبنى واحد"), ["unverified"])

    def test_duplicate_dining_rooms_only_when_identified_by_use(self):
        b = plan(room("majlis", 1, 0, door("E")), room("dining", 4, 0, name="مقلط"),
                 room("dining", 7, 0, name="غرفة الطعام العائلية"))
        brief = "باب بين المجلس وغرفة الطعام"
        self.assertEqual(status(b, brief), ["met"])
        b["floors"]["g"]["rooms"][-1]["name"] = "مقلط آخر"
        self.assertEqual(status(b, brief), ["unverified"])

    def test_thin_landscape_bed_is_not_an_undersized_room(self):
        screen = room("garden", 1, 1, walls="none",
                      objects=[dict(kind="barrier", x=.75, z=.2, w=1.4, d=.1, h=2)])
        screen["rect"][2:] = [1.5, .4]
        b = plan(screen)
        b["meta"] = dict(acs_item_anchor="centre")
        b["levels"][0]["index"] = 0
        self.assertTrue(_screen_bed(screen, b, "g"))
        for change in (dict(role="bedroom"), dict(walls="all"), dict(doors=[door("E")]),
                       dict(furniture=[{}]), dict(objects=[]), dict(objects=[dict(kind="bed")])):
            self.assertFalse(_screen_bed(dict(screen, **change), b, "g"))
        screen["objects"][0]["x"] = 1.
        self.assertFalse(_screen_bed(screen, b, "g"))


if __name__ == "__main__":
    unittest.main()
