"""Fresh interior swing correction, with the drawing kit as the independent reader."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import acs_designer_draw as draw
from acs_layout_repair import analyze_layout
from acs_swing_repair import repair_swings


def draft():
    old = dict(id="store", role="storage", name="مخزن", rect=[4., 3., 2.4, 2.8],
               doors=[dict(id="left", edge="E", width=.9, height=2.1, offset=1.2)],
               objects=[dict(id="basin", kind="sink", x=1.65, z=.77, w=.4, d=.16, h=.9, y=0)])
    new = dict(id="sleep", role="bedroom", name="غرفة النوم", rect=[6.4, 3., 4.6, 4.],
               doors=[dict(id="right", edge="W", width=.9, height=2.1, offset=1.2)])
    return dict(site=dict(w=20., d=18.), wall_t=.2, wall_h=3., floor_height=3.3,
                meta=dict(type="residential", acs_item_anchor="centre"),
                floors={"g": {"rooms": [old, new]}},
                levels=[dict(id="lower", template="g", index=0, elevation=0.)])


def rooms(model):
    return model["floors"]["g"]["rooms"]


class SwingRepair(unittest.TestCase):

    def unchanged(self, b, brief=""):
        before = deepcopy(b)
        result = repair_swings(b, brief, is_new=True)
        self.assertEqual(result["building"], before)
        self.assertEqual(b, before)
        self.assertFalse(result["moves"])
        self.assertEqual(result["remaining"], analyze_layout(before))
        self.assertEqual(result["before"], result["after"])
        return result

    def test_paired_records_share_one_change_only(self):
        b = draft()
        before = deepcopy(b)
        result = repair_swings(b, "أريد غرفة ومخزنا بباب مباشر", is_new=True)
        self.assertEqual(b, before)
        self.assertEqual((result["before"], result["after"]), (1, 0))
        self.assertEqual(len(result["moves"]), 1)
        move = result["moves"][0]
        self.assertEqual((move["before"], move["after"]), ("store", "sleep"))
        self.assertAlmostEqual(move["free_span_m"], .8)
        for room in rooms(before):
            room["doors"][0]["swing_into"] = "sleep"
        self.assertEqual(before, result["building"])
        design = draw.Design(before)
        opening, = design.floor(design.levels[0]).openings
        self.assertEqual(opening["swing"]["into"], "sleep")
        self.assertEqual(len(opening["swing"]["records"]), 2)
        self.unchanged(before)

    def test_transposed_geometry_uses_the_correct_wall_axis(self):
        b = draft()
        for room in rooms(b):
            x, z, w, d = room["rect"]
            room["rect"] = [z, x, d, w]
            door = room["doors"][0]
            door["edge"] = {"E": "S", "W": "N"}[door["edge"]]
            for item in room.get("objects", []):
                item["x"], item["z"] = item["z"], item["x"]
                item["w"], item["d"] = item["d"], item["w"]
        result = repair_swings(b, is_new=True)
        self.assertEqual((result["before"], result["after"]), (1, 0))
        self.assertAlmostEqual(result["moves"][0]["free_span_m"], .8)

    def test_single_record_on_either_side(self):
        for side in (0, 1):
            b = draft()
            rooms(b)[side]["doors"] = []
            result = repair_swings(b, is_new=True)
            self.assertEqual((result["before"], result["after"]), (1, 0))
            self.assertFalse(rooms(result["building"])[side]["doors"])

    def test_mismatched_twin_is_never_edited_one_sided(self):
        for key, value in (("width", .85), ("offset", 1.24)):
            b = draft()
            rooms(b)[1]["doors"][0][key] = value
            self.unchanged(b)

    def test_no_permission_no_change(self):
        b = draft()
        self.assertFalse(repair_swings(b)["moves"])
        for group in (b, b["meta"], b["floors"]["g"], b["levels"][0], *rooms(b),
                      *[room["doors"][0] for room in rooms(b)]):
            group["locked"] = True
            self.unchanged(b)
            del group["locked"]
        for key, value in (("acs_plan_source", "drawing"), ("approved", True), ("type", "industrial"),
                           ("acs_item_anchor", "corner"), ("semantic_lock_manifest", {"locks": [1]})):
            b = draft()
            b["meta"][key] = value
            self.unchanged(b)
        b = draft()
        b["levels"].append(dict(id="upper", template="g", index=1, elevation=3.3))
        self.unchanged(b)

    def test_respect_explicit_swing_and_protected_doors(self):
        for brief in ("باب المخزن يفتح للداخل", "لا تغير اتجاه فتح الباب", "Keep the door opening into storage"):
            self.assertEqual(self.unchanged(draft(), brief)["after"], 1)
        for key, value in (("swing_into", "store"), ("hinge", "right"), ("kind", "emergency_exit"),
                           ("name", "باب طوارئ"), ("kind", "sliding"), ("fire_rating", 90)):
            b = draft()
            rooms(b)[1]["doors"][0][key] = value
            self.unchanged(b)

    def test_outdoors_egress_cores_and_split_levels_excluded(self):
        b = draft()
        rooms(b).pop()
        self.assertEqual(self.unchanged(b)["after"], 1)
        for role in ("stairs", "elevator", "corridor", "entrance", "hall", "parking", "yard", "balcony"):
            b = draft()
            rooms(b)[1]["role"] = role
            self.unchanged(b)
        for key, value in (("floor_level", .2), ("unit_id", "other"), ("equipment", [{"id": "fixed"}])):
            b = draft()
            rooms(b)[1][key] = value
            self.unchanged(b)

    def test_landing_must_be_clear_on_both_sides(self):
        b = draft()
        old, new = rooms(b)
        new["furniture"] = [dict(id="chair", kind="chair", x=.5, z=.85, w=.5, d=.5, h=1.)]
        self.assertEqual(self.unchanged(b)["after"], 1)
        del new["furniture"]
        old["objects"][0]["d"] = .6
        self.assertEqual(self.unchanged(b)["after"], 1)

    def test_another_opening_blocks_the_proposed_swing(self):
        b = draft()
        # A perpendicular leaf in the receiving room or a sliding passage still needs its approach.
        new = rooms(b)[1]
        new["doors"].append(dict(id="north", edge="N", width=.9, height=2.1, offset=.7, swing_into="sleep"))
        self.unchanged(b)
        new["doors"][-1].update(kind="sliding", width=1.)
        self.unchanged(b)

    def test_reject_new_review_issue_or_note(self):
        for finding in ((["new issue"], {}, []), ([], {}, ["new review note"])):
            with patch("acs_validate.review_building", side_effect=[([], {}, []), finding]):
                self.assertEqual(self.unchanged(draft())["after"], 1)


if __name__ == "__main__":
    unittest.main()
