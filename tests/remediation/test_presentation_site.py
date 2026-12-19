"""One surveyed perimeter in the designer drawings and the approved model."""
import copy
import importlib.util
import tempfile
import unittest
from pathlib import Path

import acs_designer_draw as kit
from acs_site_features import access_layout


def building():
    return {
        "meta": {"name": "نموذج موقع تجريبي"},
        "levels": [{"index": 0, "template": "home"}],
        "floors": {"home": {"rooms": [{"id": "lounge", "name": "المعيشة", "rect": [5, 5, 6, 6]}]}},
        "site": {
            "w": 20, "d": 25, "boundary_wall": True, "boundary_wall_h": 2.4,
            "garden": [{"name": "مسبح", "rect": [5, 16, 5, 3]}],
            "paths": [{"rect": [1, 3, 2, 6]}],
            "gates": [{"edge": "east", "centre": 20, "width_m": 5.6}],
            "features": [
                {"kind": "gate", "rect": [19.8, 3, .2, 1.2]},
                {"role": "gate", "edge": "E", "span": [9, 10.2]},
                {"kind": "parking", "rect": [13.8, 17.2, 5.5, 5.6],
                 "stalls": [[13.8, 17.2, 5.5, 2.8], [13.8, 20, 5.5, 2.8]]}
            ]
        }
    }


def solids(design, material):
    model = kit.Model()
    kit._site_model(design, model)
    return [row[2:] for row in model.boxes if row[1] == material]


class PerimeterPresentation(unittest.TestCase):
    def test_backyard_deck_never_conceals_the_water_face(self):
        model = building()
        model["site"]["features"].append({"kind": "pool_deck", "rect": [4, 15, 7, 5]})
        design = kit.Design(model)
        deck, = solids(design, "deck")
        water, = solids(design, "water")
        self.assertGreater(water[4], deck[4])
        self.assertEqual(water[0::3], (5, 10))
        self.assertEqual(water[2::3], (16, 19))

    def test_renderer_uses_contract_and_preserves_original(self):
        model = building()
        original = copy.deepcopy(model)
        design = kit.Design(model)
        layout = access_layout(model["site"])
        self.assertEqual(layout["problems"], [])
        self.assertEqual(len(layout["walls"]), 7)
        self.assertEqual(len(layout["stalls"]), 2)
        y = design.ground
        expected = [(x, y, z, x+w, y+2.4, z+d) for x, z, w, d in [a["rect"] for a in layout["walls"]]]
        self.assertEqual(solids(design, "boundary"), expected)
        self.assertEqual(len(solids(design, "water")), 1)
        for (a, b), (lo, hi) in zip(kit._site_openings(design), [(3, 4.2), (9, 10.2), (17.2, 22.8)]):
            self.assertEqual(a[0], 20)
            self.assertEqual(b[0], 20)
            self.assertAlmostEqual(a[1], lo)
            self.assertAlmostEqual(b[1], hi)
        self.assertEqual(model, original)

    def test_no_implicit_sealed_perimeter(self):
        for gate in [{"edge": "E", "span": [8, 9]}, {"edge": "E", "x": 20, "center": 15, "width": 1}]:
            model = building()
            model["site"]["gates"] = [gate]
            self.assertFalse(solids(kit.Design(model), "boundary"))
        model = building()
        model["site"]["boundary_wall"] = False
        self.assertFalse(solids(kit.Design(model), "boundary"))

    @unittest.skipUnless(importlib.util.find_spec("ezdxf"), "ezdxf is optional")
    def test_dxf_carries_measured_stalls_and_openings(self):
        import ezdxf
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "plans.dxf"
            kit.write_dxf(kit.Design(building()), str(path))
            site = ezdxf.readfile(path).blocks["SITE"]
            self.assertEqual(len(site.query('LWPOLYLINE[layer=="A-SITE-WALL"]')), 7)
            self.assertEqual(len(site.query('LWPOLYLINE[layer=="A-SITE-PARKING"]')), 2)
            gates = site.query('LINE[layer=="A-SITE-GATE"]')
            self.assertEqual(len(gates), 3)
            self.assertAlmostEqual(gates[2].dxf.start.y, -17.2)
            self.assertAlmostEqual(gates[2].dxf.end.y, -22.8)


if __name__ == "__main__":
    unittest.main()
