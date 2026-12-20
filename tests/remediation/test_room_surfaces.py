"""A pool stored as a space keeps its room tag, area and source in every export."""
import copy
import unittest
from xml.etree import ElementTree as ET

import acs_brief_check as brief
import acs_designer_draw as kit
import acs_plan_drafting as draft
from test_site_features_drawings import approved, project, to_svg, villa


def study():
    model = villa({"w": 20, "d": 25})
    rooms = model["floors"]["home"]["rooms"]
    rooms[0]["name"] = "صالة مطلة على المسبح"
    model["floors"]["upper"] = copy.deepcopy(model["floors"]["home"])
    model["levels"][1]["template"] = "upper"
    rooms.extend([
        {"id": "timber", "role": "deck", "walls": "none", "name": "سطح المسبح", "rect": [4, 16, 12, 2]},
        {"id": "swim", "role": "pool", "walls": "none", "name": "المسبح", "rect": [4, 18, 10, 4],
         "pool": {"depth_shallow_m": 1.2, "depth_deep_m": 1.8}},
    ])
    return model


def sheet(revision, level=0):
    packet = project(revision, level)
    return draft.level_drafting(revision.model, level, packet["primitives"], packet["source_map"])


class RoomSurfaces(unittest.TestCase):
    def test_site_label_clears_measurements_without_moving_a_gate_or_dimension(self):
        model = villa({"w": 20, "d": 25, "features": [
            {"kind": "green", "name": "حديقة غربية", "rect": [2, 17, 6, 4]},
            {"kind": "gate", "edge": "W", "x": 14, "width": 3, "name": "بوابة الطلاب والمشاة"}]})
        _, revision = approved(model)
        site = sheet(revision)["site"]
        paper = draft.Paper(draft.sheet_for(model))
        ops = {"site": [], "site_texts": [], "texts": [], "dims": [
            {"axis": "x", "a": 3, "b": 7, "line": 19.1, "face": 16, "outward": 1, "text": "4.00", "flip": False},
            {"axis": "z", "a": 5, "b": 23, "line": 2.5, "face": 4, "outward": -1, "text": "18.00", "flip": False}]}
        draft._site_ops(site, paper, ops)
        previous = copy.deepcopy(ops)
        dims = draft._dim_text_boxes(ops["dims"], paper)
        labels = ops["site_texts"]
        self.assertEqual(len(labels), 2)
        for text in labels:
            self.assertTrue(any(draft._overlaps(draft._text_box(text, paper), b) for b in dims))
        draft._clear_site_dimensions(site, ops, paper, [])
        for text in labels:
            self.assertFalse(any(draft._overlaps(draft._text_box(text, paper), b) for b in dims))
        left, top, right, bottom = draft._text_box(labels[0], paper)
        self.assertGreaterEqual(paper.to_model((left, top))[0], 2)
        self.assertLessEqual(paper.to_model((right, bottom))[1], 21)
        self.assertEqual(labels[1]["at"][0], previous["site_texts"][1]["at"][0])
        self.assertTrue(12.5 < labels[1]["at"][1] < 15.5)
        self.assertEqual(ops["site"], previous["site"])
        self.assertEqual(ops["dims"], previous["dims"])
        again = copy.deepcopy(ops)
        draft._clear_site_dimensions(site, ops, paper, [])
        self.assertEqual(ops, again)

    def test_designer_kit_retains_all_geometry_and_respects_custom_floor(self):
        model = study()
        baseline = copy.deepcopy(model)
        for item in baseline["floors"]["home"]["rooms"][-2:]:
            item["role"] = "terrace"
        original = kit.build_model(kit.Design(baseline))
        design = kit.Design(model)
        output = kit.build_model(design)
        self.assertEqual([b[2:] for b in output.boxes], [b[2:] for b in original.boxes])
        surfaces = {b[1]: [b[2], b[4], b[5], b[7]] for b in output.boxes if b[1] in {"water", "deck"}}
        self.assertEqual(surfaces, {"water": [4, 18, 14, 22], "deck": [4, 16, 16, 18]})
        floor = design.floor(model["levels"][0])
        for item in floor.rooms[-2:]:
            self.assertEqual(kit.room_fill(floor, item), kit.SITE_STYLE[item["role"]][0])
        model["floors"]["home"]["rooms"][-1]["floor_color"] = "#7baabb"
        custom = kit.build_model(kit.Design(model))
        self.assertFalse(any(b[1] == "water" for b in custom.boxes))

    def test_draw_and_measure_the_original_spaces_once(self):
        model = study()
        original = copy.deepcopy(model)
        _, revision = approved(model)
        ground = sheet(revision)
        self.assertNotIn("site", sheet(revision, 1))
        tags = {t["role"]: t for t in ground["tags"]}
        self.assertEqual(len(tags), 4)
        areas = ground["site"]["features"]
        self.assertEqual([f["kind"] for f in areas], ["deck", "pool"])
        for f, area in zip(areas, [24., 40.]):
            source = tags[f["kind"]]
            self.assertEqual(f["source_id"], source["source_id"])
            self.assertEqual(f["rect"], source["rect"])
            self.assertEqual(f["area_m2"], area)
            self.assertNotIn("depth_m", f)
            self.assertEqual(f["label"], "")
        self.assertEqual(ground["net_area_open_air_m2"], 64.)
        ops = draft.plan_ops(ground, draft.Paper(draft.sheet_for(model)))
        self.assertEqual([op["layer"] for op in ops["site"] if op["op"] == "fill"],
                         ["A-SITE-DECK", "A-SITE-POOL"])
        self.assertEqual(len(ops["rooms"]), 4)
        self.assertFalse(ops["site_texts"])
        svg = ET.fromstring(to_svg(revision, 0))
        self.assertEqual([n.attrib["data-site-feature"] for n in svg.iter() if "data-site-feature" in n.attrib],
                         ["deck", "pool"])
        self.assertEqual(model, original)

    def test_pool_size_cannot_be_met_by_the_lounge_or_the_deck(self):
        model = study()
        rooms = model["floors"]["home"]["rooms"]
        pool = rooms.pop()
        self.assertFalse(brief._present(model, "pool"))
        model["site"]["features"] = [
            {"kind": "pool", "rect": [4, 18, 10, 4]},
            {"kind": "path", "name": "ممشى المسبح", "rect": [4, 22, 10, 1]},
        ]
        self.assertEqual(brief._pools(model), [[4, 18, 10, 4]])
        for sides, state in [([8, 8], "mismatch"), ([12, 2], "mismatch"),
                             ([10, 1], "mismatch"), ([4, 10], "ok")]:
            row = {"metric": "stated_pool_size_m", "sides": sides, "shown": " × ".join(map(str, sides))}
            self.assertEqual(brief._measure(model, row, set(), "")[0], state)
        model["site"]["features"] = []
        rooms.append(pool)
        for role in ["pool", "swimming_pool", "room", ""]:
            pool["role"] = role
            self.assertEqual(brief._pools(model), [pool["rect"]])
        for name in ["صالة مطلة على المسبح", "سطح المسبح", "دورة مياه المسبح"]:
            pool["name"] = name
            self.assertFalse(brief._present(model, "pool"))

    def test_existing_site_record_has_priority(self):
        model = study()
        model["site"]["features"] = [
            {"id": "listed", "kind": "pool", "rect": [4, 18, 10, 4], "name": "مسبح", "depth_m": 1.6}
        ]
        _, revision = approved(model)
        pools = [f for f in sheet(revision)["site"]["features"] if f["kind"] == "pool"]
        self.assertEqual(len(pools), 1)
        self.assertEqual(pools[0]["id"], "listed")
        self.assertAlmostEqual(pools[0]["depth_m"], 1.6)

    def test_role_aliases_and_no_paint_by_name_or_roof_role(self):
        model = study()
        deck, pool = model["floors"]["home"]["rooms"][-2:]
        deck["role"] = "pool_deck"
        pool["role"] = "swimming_pool"
        _, revision = approved(model)
        areas = sheet(revision)["site"]["features"]
        self.assertEqual([f["kind"] for f in areas], ["deck", "pool"])
        self.assertEqual(kit._room_surface(pool), "pool")
        self.assertEqual(kit._room_surface(deck), "deck")
        for role in ["roof_deck", "terrace", "living", "pool_equipment"]:
            self.assertIsNone(kit._room_surface({**pool, "role": role}))
        self.assertIsNone(kit._room_surface({**pool, "walls": "full"}))


if __name__ == "__main__":
    unittest.main()
