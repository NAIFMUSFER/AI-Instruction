"""Review 56: a room without a rectangle no longer takes its whole floor plan with it.

``compile_architecture`` keeps a room the model gives no ``rect`` as a space whose rect is
``None``. The plan projection (``acs_visual.floor_plan`` and its browser twin
``projectArchitecturalLevel`` in public/app/core/disciplines.js) read ``rect[0]`` of every
space, so one such room raised and no room of that level was drawn. The room is now left
off the drawing, its width and depth are listed as unknown dimensions (as an opening of
unknown width is), and the two sides agree.

    python3 tests/remediation/test_plan_rectless_room.py
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from acs_arch import compile_architecture
from acs_visual import floor_plan

MODEL = {"site": {"w": 20, "d": 20}, "wall_t": 0.2, "wall_h": 3,
         "levels": [{"index": 0, "name": "G", "template": "g"}],
         "floors": {"g": {"rooms": [{"id": "majlis", "rect": [0, 0, 4, 4]},
                                    {"id": "kitchen", "rect": [4, 0, 3, 4]},
                                    {"id": "store"}]}}}
JS = """import {compileArchitecture, projectArchitecturalLevel} from './public/app/core/disciplines.js';
const M=JSON.parse(process.argv[1]);
console.log(JSON.stringify(projectArchitecturalLevel(compileArchitecture(M,'bld_0'),0)));"""
SHARED = ("walls", "openings", "spaces", "stairs", "dimensions", "extent", "counts")


def js_plan(model):
    out = subprocess.run(["node", "--input-type=module", "-e", JS, json.dumps(model)],
                         cwd=ROOT, capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


class RectlessRoomPlan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.arch = compile_architecture(json.loads(json.dumps(MODEL)))
        cls.py = floor_plan(cls.arch, 0)
        cls.js = js_plan(MODEL)

    def test_the_architecture_keeps_the_room_without_a_rectangle(self):
        store = [s for s in self.arch["spaces"] if s["id"].endswith(".store@0")]
        self.assertEqual(len(store), 1)
        self.assertIsNone(store[0]["rect"])

    def check(self, plan, side):
        names = sorted(s["id"].split(".")[-1] for s in plan["spaces"])
        self.assertEqual(names, ["kitchen@0", "majlis@0"], side + ": the rooms with a rectangle are drawn")
        unknown = [d for d in plan["dimensions"] if d["subject"].endswith(".store@0")]
        self.assertEqual(sorted(d["kind"] for d in unknown), ["space_depth", "space_width"], side)
        self.assertTrue(all(d["value_m"] is None and d["source"] == "unknown" for d in unknown),
                        side + ": its sizes are listed as unknown, never as numbers")
        self.assertGreaterEqual(plan["counts"]["unknown_dimensions"], 2, side)
        self.assertTrue(plan["walls"], side + ": the level's walls are drawn")

    def test_python_draws_the_rest_of_the_level(self):
        self.check(self.py, "python")

    def test_browser_twin_draws_the_rest_of_the_level(self):
        self.check(self.js, "js")

    def test_the_twins_agree(self):
        for key in SHARED:
            self.assertEqual(self.js[key], self.py[key], key)

    def test_a_room_with_a_rectangle_is_unchanged(self):
        whole = json.loads(json.dumps(MODEL))
        whole["floors"]["g"]["rooms"] = whole["floors"]["g"]["rooms"][:2]
        py = floor_plan(compile_architecture(json.loads(json.dumps(whole))), 0)
        js = js_plan(whole)
        for key in ("spaces", "counts"):
            self.assertEqual(js[key], py[key], key)
        self.assertEqual(py["counts"]["spaces"], 2)
        self.assertEqual([d for d in self.py["dimensions"] if not d["subject"].endswith(".store@0")],
                         py["dimensions"], "the other rooms' dimensions are as before")


if __name__ == "__main__":
    unittest.main()
