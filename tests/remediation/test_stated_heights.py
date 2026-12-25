"""A hall taller than its neighbours and a floor above its yard are drawn, not only written.

24 Dec 2026, the blind reading of five buildings: a factory's notes said its hall was about
8.5 m high and a warehouse's that its dock stood 1.20 m over the yard, while both drawings
showed 4.3 m and 0.15 m. The design was never told how the model states them, and the
sheets did not read the yard's level.
"""
import json
import pathlib
import struct
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import acs_agent_designer as AD  # noqa: E402
import acs_bim as BIM  # noqa: E402
import acs_designer_draw as K  # noqa: E402
import acs_openai_design as OD  # noqa: E402
import acs_plan_drafting as DR  # noqa: E402
from acs_plan_projection import project  # noqa: E402
from acs_plan_review import PlanWorkspace  # noqa: E402


def warehouse(ground=None, **site):
    """A 20 × 15 m hall 9 m high beside two storeys of offices."""
    door = {"id": "d", "edge": "W", "offset": 7.5, "width": 1.2, "height": 2.1}
    building = {
        "floor_height": 4.0, "wall_h": 3.8, "wall_t": 0.2,
        "site": {"w": 40, "d": 30, "streets": ["W"], "features": [
            {"id": "s", "kind": "steps", "rect": [6, 10, 2, 2], "from": -1.2, "to": 0, "direction": "E"},
            {"id": "r", "kind": "ramp", "rect": [2, 14, 8, 1.5], "from": -1.2, "to": 0, "direction": "E"},
            {"id": "l", "kind": "paving", "name": "بسطة", "rect": [8, 10, 2, 4], "elev": 0},
            {"id": "y", "kind": "paving", "name": "ساحة", "rect": [1, 18, 9, 8]}], **site},
        "levels": [{"id": "L0", "index": 0, "name": "الدور الأرضي", "template": "g"},
                   {"id": "L1", "index": 1, "name": "المكاتب", "template": "o"}],
        "floors": {"g": {"rooms": [
            {"id": "hall", "name": "صالة", "role": "storage", "rect": [10, 5, 20, 15], "wall_h": 9, "doors": [door], "windows": []},
            {"id": "lobby", "name": "مدخل", "role": "lobby", "rect": [10, 20, 6, 5], "doors": [], "windows": []}]},
            "o": {"rooms": [{"id": "office", "name": "مكتب", "role": "office", "rect": [10, 20, 6, 5], "doors": [], "windows": []}]}},
        "meta": {"type": "warehouse", "name": "مستودع"}}
    if ground is not None:
        building["site"]["ground_level_m"] = ground
    return building


def boxes(model, node, material):
    return [b[2:] for b in model.boxes if b[0] == node and b[1] == material]


class StatedHeights(unittest.TestCase):

    def test_the_design_is_told_how_the_model_states_them(self):
        for text in (AD.system_prompt(True), json.dumps(OD.request("مستودع على أرض 40 × 30 م"), ensure_ascii=False)):
            flat = " ".join(text.replace("\\n", " ").replace('\\"', '"').split())
            for words in ('states its own "wall_h" in metres', "site.ground_level_m (-1.20 for a 1.20 m dock)",
                          'kind "ramp" or "steps" with "rect", "from", "to"', "Never leave a height or a level in words only"):
                self.assertIn(words, flat)

    def test_a_usual_yard_is_drawn_as_before(self):
        for ground in (None, 0, -0.1, -0.15):
            design = K.Design(warehouse(ground))
            model = K.build_model(design)
            self.assertEqual(design.ground, -0.15, ground)
            self.assertEqual(model.tops, [])
            self.assertTrue(all(b[4] - b[1] <= design.slab + 1e-9 for b in boxes(model, "L0", "slab")), "no base")
            self.assertLess(max(b[4] for b in boxes(model, "SITE", "paving")), 0)

    def test_a_basements_parking_hall_is_a_room(self):
        """25 Dec 2026, a hotel: its section showed soil where 30 cars stand."""
        hall = {"id": "p", "name": "مواقف", "role": "parking", "rect": [6, 4, 20, 14], "doors": [], "windows": []}
        building = dict(warehouse(), parapet_h=1.0)
        building["levels"].append({"id": "B1", "index": -1, "name": "القبو", "template": "b"})
        building["floors"]["b"] = {"rooms": [hall]}
        building["floors"]["g"]["rooms"].append(dict(hall, id="yard", rect=[31, 5, 6, 10]))
        design = K.Design(building)
        below, ground = (design.floor(next(l for l in design.levels if l["index"] == i)) for i in (-1, 0))
        self.assertEqual([r["id"] for r in below.inside], ["p"])
        self.assertTrue(all(w["ext"] and w["h"] for w in below.walls))
        self.assertNotIn("yard", [r["id"] for r in ground.inside], "a stall at grade stays in the open")
        model = K.build_model(design)
        self.assertTrue([b for b in model.boxes if b[0] == "B1" and b[6] - b[3] > 3], "its walls stand")
        for material in ("roof", "parapet"):           # the yard covers what lies beyond the building
            self.assertTrue(all(b[1] > 1 for b in boxes(model, "ROOF", material)), material)
        self.assertTrue(boxes(model, "ROOF", "parapet"), "the building's own roof keeps its parapet")

    def test_the_approved_files_count_it_indoors(self):
        """The sheet gave a hotel's 609 m² hall with the pools and the terraces, and the IFC as outside."""
        building = dict(warehouse(), meta={"type": "office", "name": "مكاتب"})
        hall = {"id": "p", "name": "مواقف", "role": "parking", "rect": [10, 5, 20, 15], "doors": [], "windows": []}
        building["levels"].append({"id": "B1", "index": -1, "name": "القبو", "template": "b"})
        building["floors"]["b"] = {"rooms": [hall]}
        building["floors"]["g"]["rooms"].append(dict(hall, id="yard", rect=[31, 5, 6, 10]))
        rev = PlanWorkspace().propose(building, brief="مكاتب بقبو", requirements=[], expected_head=None, note="قبو")
        areas = {}
        for index in (-1, 0):
            sheet = project(rev, index)
            areas[index] = DR.level_drafting(rev.model, index, sheet["primitives"], sheet["source_map"])
        self.assertAlmostEqual(areas[-1]["net_area_total_m2"], 19.8 * 14.8, places=2)
        self.assertNotIn("net_area_open_air_m2", areas[-1])
        self.assertAlmostEqual(areas[0]["net_area_open_air_m2"], 5.8 * 9.8, places=2)
        spaces = {(s["level_index"], s["number"]): s["exterior"] for s in BIM.build_exchange({"model": rev.model})["exchange"]["spaces"]}
        self.assertEqual((spaces[(-1, "p")], spaces[(0, "yard")], spaces[(0, "hall")]), (False, True, False))

    def test_a_raised_floor_stands_on_its_base_and_is_reached(self):
        design = K.Design(warehouse(-1.2))
        model = K.build_model(design)
        self.assertEqual(design.ground, -1.2)
        self.assertEqual(min(b[1] for b in boxes(model, "L0", "slab")), -1.2)
        paving = boxes(model, "SITE", "paving")
        steps = sorted((b for b in paving if 6 <= b[0] < 8 and b[2] == 10 and b[5] == 12), key=lambda b: b[0])
        self.assertEqual(len(steps), 8)
        self.assertEqual([round(b[4], 2) for b in steps], [-1.05, -0.9, -0.75, -0.6, -0.45, -0.3, -0.15, 0.0])
        self.assertTrue(any(b[0] == 8 and b[4] == 0 for b in paving), "the landing at the floor's level")
        (_, _, corners, heights), = model.tops
        self.assertEqual({(x, h) for (x, _), h in zip(corners, heights)}, {(2, -1.2), (10, 0)})
        core = [b for b in paving if b[2] == 14 and b[5] == 15.5]
        self.assertTrue(core)
        for x0, _, _, _, top, _ in core:
            self.assertLessEqual(top, -1.2 + 1.2 * (x0 - 2) / 8 + 1e-9, "the core stays under the slope")

    def test_a_basement_needs_no_base(self):
        building = warehouse(-1.2)
        building["levels"].insert(0, {"id": "B1", "index": -1, "name": "القبو", "template": "b", "elevation": -4.0})
        building["floors"]["b"] = {"rooms": [{"id": "park", "name": "مواقف", "role": "parking", "rect": [10, 5, 20, 20],
                                              "doors": [], "windows": []}]}
        design = K.Design(building)
        model = K.build_model(design)
        self.assertTrue(all(b[4] - b[1] <= design.slab + 1e-9 for node in ("B1", "L0") for b in boxes(model, node, "slab")))

    def test_the_hall_keeps_its_height_in_the_drawings(self):
        design = K.Design(warehouse(-1.2))
        self.assertAlmostEqual(design.top(), 9.2)
        walls = [b for b in K.build_model(design).boxes if b[0] == "L0" and b[2] > 25]
        self.assertAlmostEqual(max(b[6] for b in walls), 9.0)

    def test_the_files_open(self):
        with tempfile.TemporaryDirectory() as out:
            design = K.Design(warehouse(-1.2))
            model = K.build_model(design)
            path = pathlib.Path(out) / "model.glb"
            K.write_glb(design, model, path)
            data = path.read_bytes()
            self.assertEqual(struct.unpack("<4sII", data[:12]), (b"glTF", 2, len(data)))
            K.render_view(model, (-10, 8, -5), (15, 0, 12), pathlib.Path(out) / "view.png")
            for number, cut in enumerate(K.section_cuts(design)):
                K.section_sheet(design, cut, "A-20%d" % (number + 1))


if __name__ == "__main__":
    unittest.main()
