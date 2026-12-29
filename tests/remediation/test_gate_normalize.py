"""Interior enclosure accesses do not perforate the property wall."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]

import acs_designer_draw as draw
import acs_site_features as site
from acs_gate_normalize import normalize_site_gates
from test_site_features_3d import JS_READER, boxes, building, compile_gltf


def project():
    return building({"w": 20, "d": 25, "boundary_wall": True, "boundary_wall_h": 2.2, "features": [
        dict(kind="gate", id="outside", edge="N", span=[3, 5], rect=[3, 0, 2, .2]),
        dict(kind="pool", id="water", name="المسبح", rect=[4, 2, 6, 2]),
        dict(kind="fence", id="f1", rect=[3, 5, 2, .1]),
        dict(kind="fence", id="f2", rect=[6, 5, 6, .1]),
        dict(kind="pool_gate", id="inner", name="بوابة المسبح", rect=[5, 5, 1, .1], h=1.2)
    ]})


class FencedGate(unittest.TestCase):
    def test_only_canonical_kind_changes_once(self):
        b = project()
        original = deepcopy(b)
        before = site.access_layout(b["site"])
        self.assertEqual(before["problems"], ["GATE_NOT_MEASURED"])
        m = normalize_site_gates(b)
        changed = m["site"]["features"][-1]
        self.assertEqual(changed, dict(b["site"]["features"][-1], kind="pool_door", source_kind="pool_gate"))
        self.assertEqual(original, b)
        self.assertIs(normalize_site_gates(m), m)
        after = site.access_layout(m["site"])
        self.assertFalse(after["problems"])
        self.assertEqual(before["gates"], after["gates"])
        self.assertEqual(len(after["gates"]), 1)

    def test_vertical_gap_in_a_playground_fence(self):
        b = project()
        for f in b["site"]["features"][-3:]:
            x, z, w, d = f["rect"]
            f["rect"] = [z, x, d, w]
        b["site"]["features"][-1].update(kind="playground_gate", name="باب الألعاب")
        after = normalize_site_gates(b)["site"]
        self.assertEqual(after["features"][-1]["kind"], "playground_door")
        self.assertEqual(site.access_layout(after)["problems"], [])

    def test_missing_or_ambiguous_evidence_never_reclassifies_an_opening(self):
        for spec in (dict(kind="gate"), dict(kind="car_gate"), dict(edge="N"), dict(x=3),
                     dict(span=[1, 2]), dict(width=1), dict(role="gate"), dict(locked=True),
                     dict(name="بوابة الشارع"), dict(rect=[5, 5, 2, .1]), dict(rect=[5, 0, 1, .1]),
                     dict(rect=[5, 5, .1, 1]), dict(rect=[5, 5, True, .1]), dict(rect=[1, 2])):
            with self.subTest(spec=spec):
                b = project()
                b["site"]["features"][-1].update(spec)
                self.assertIs(normalize_site_gates(b), b)
        b = project()
        del b["site"]["features"][2]
        self.assertIs(normalize_site_gates(b), b)
        b = project()
        b["meta"]["acs_plan_source"] = {"source": "drawing"}
        self.assertIs(normalize_site_gates(b), b)

    def test_bad_boundary_measurements_still_block(self):
        b = project()
        b["site"]["features"][0]["span"] = [3, 7]
        result = site.access_layout(normalize_site_gates(b)["site"])
        self.assertIn("GATE_NOT_MEASURED", result["problems"])
        self.assertFalse(result["gates"])

    def test_measured_leaf_adds_no_extra_basin_or_perimeter_cut(self):
        m = normalize_site_gates(project())
        gate = m["site"]["features"][-1]
        self.assertTrue(site.is_site_fixture(gate))
        self.assertFalse(draw._boundary_gate(gate))
        self.assertEqual(draw._feature_style(gate)[1:], ("door", 1.2))
        self.assertEqual(draw._feature_style(dict(gate, h=None)), ("none", None, 0.))
        self.assertEqual(len(site.access_layout(m["site"])["gates"]), 1)
        scene = draw.Model()
        draw._site_model(draw.Design(deepcopy(m)), scene)
        self.assertEqual(sum(box[1] == "water" for box in scene.boxes), 1)
        _, doc = compile_gltf(m)
        nodes = boxes(doc)
        self.assertEqual(sum(k.endswith("|water") for k in nodes), 1)
        self.assertEqual([k for k in nodes if k.startswith("SITE|gate|")], ["SITE|gate|outside|0"])
        edges = [nodes["SITE|leaf|inner"]]
        self.assertAlmostEqual(edges[0][1][1] - edges[0][0][1], 1.2)
        x, z, w, d = gate["rect"]
        for i, lo, hi in ((0, x, x + w), (2, z, z + d)):
            self.assertAlmostEqual(min(b[0][i] for b in edges), lo, places=5)
            self.assertAlmostEqual(max(b[1][i] for b in edges), hi, places=5)
        outlines = [q for q in site.site_plan(m["site"]) if q["id"] == "inner"]
        self.assertEqual([(q["name"], q["rect"]) for q in outlines], [(gate["name"], gate["rect"])])

    @unittest.skipUnless(shutil.which("node"), "Node required to compare both site readers")
    def test_client_and_server_agree(self):
        result = normalize_site_gates(project())["site"]
        cases = [[result, industrial] for industrial in (True, False)]
        page = subprocess.run([shutil.which("node"), "--input-type=module", "-e", JS_READER], cwd=ROOT,
                              input=json.dumps(cases).encode(), stdout=subprocess.PIPE, check=True)
        self.assertEqual(json.loads(page.stdout), [site.site_features(s, i) for s, i in cases])


if __name__ == "__main__":
    unittest.main()
