"""Offline fresh drafts, using the same hinges and footprints as the drawings."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from random import Random
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import acs_designer_draw as draw
from acs_layout_repair import analyze_layout, repair_generated_layout


def item(name, x, z, w=.5, d=.5, kind="chair", **extra):
    return dict(id=name, kind=kind, x=x, z=z, w=w, d=d, h=.9, **extra)


def draft(edge="N", layer="objects"):
    x, z = dict(N=(1.1, .65), S=(1.1, 3.35), E=(3.35, 1.1), W=(.65, 1.1))[edge]
    room = {"id": "suite", "name": "غرفة", "role": "bedroom", "rect": [12., 9., 4., 4.],
            "doors": [{"id": "entry", "edge": edge, "offset": 1., "width": 1., "height": 2.2}],
            layer: [item("seat", x, z)]}
    return {"meta": {"acs_item_anchor": "centre"}, "wall_t": .2, "floors": {"ground": {"rooms": [room]}}}


def rooms(b):
    return b["floors"]["ground"]["rooms"]


def dining():
    b = draft("S")
    r = rooms(b)[0]
    r.update(role="dining", rect=[4., 1., 5., 6.])
    r["doors"][0]["offset"] = 2.5
    r["objects"] = [item("meal", 2.5, 3.3, 1.25, 3., "dining")]
    seats = [(1.45, 2.5), (1.45, 3.5), (3.55, 2.5), (3.55, 3.5), (2.5, 1.4), (2.5, 5.2)]
    r["objects"].extend(item(str(i), x, z) for i, (x, z) in enumerate(seats))
    return b


class LayoutRepairTest(unittest.TestCase):

    @staticmethod
    def sleeping_pair(layer="objects", depth=4.4):
        b = draft("E", layer)
        r = rooms(b)[0]
        r["rect"][2:] = [4.6, depth]
        r["doors"][0]["offset"] = 2.1
        r[layer] = [item("large", 1.9, depth-1.2, 1.6, 2., "bed", fixed=True),
                    item("small", 3.9, 1.1, .9, 1.85, "bed_single")]
        return b

    def test_avoid_pinning_a_sleeping_pair_when_a_quarter_turn_fits(self):
        from acs_spatial_review import _disclose
        for layer in ("objects", "furniture"):
            b = self.sleeping_pair(layer)
            original = deepcopy(b)
            result = repair_generated_layout(b, is_new=True)
            self.assertEqual(b, original)
            self.assertEqual((result["before"], result["after"]), (1, 0))
            self.assertEqual(len(result["moves"]), 1)
            saved = _disclose(result)
            pair = rooms(saved)[0][layer]
            self.assertEqual(pair[0], rooms(b)[0][layer][0])
            self.assertEqual((pair[1]["rot"], pair[1]["w"], pair[1]["d"]), (90, .9, 1.85))
            boxes = [box for _, box in draw.room_item_boxes(saved["meta"], rooms(saved)[0], layer)]
            self.assertEqual(boxes[1][2:], (1.85, .9))
            self.assertGreaterEqual(boxes[0][1] - boxes[1][1] - boxes[1][3], .45)
            record = saved["meta"]["repairs"][-1]
            self.assertEqual((record["rotation_before"], record["rotation_after"]), (0, 90))
            self.assertIn("٩٠", record["text"])
            self.assertEqual(repair_generated_layout(saved, is_new=True)["moves"], [])

    def test_only_a_free_single_without_an_orientation_may_turn(self):
        for text in ("سرير الطفل باتجاه شرق", "الأسرّة بالعرض", "Do not rotate the bed"):
            self.assertUnmoved(self.sleeping_pair(), text)
        for extra in ({"rot": 0}, {"orientation_locked": True}, {"facing": "north"}):
            b = self.sleeping_pair()
            rooms(b)[0]["objects"][1].update(extra)
            changed = repair_generated_layout(b, is_new=True)
            self.assertNotIn("rotation_after", changed["moves"][0])
        b = self.sleeping_pair(depth=5.4)
        changed = repair_generated_layout(b, is_new=True)
        self.assertEqual(changed["after"], 0)
        self.assertNotIn("rot", rooms(changed["building"])[0]["objects"][1])

    def test_an_aligned_row_keeps_its_original_spacing_in_both_directions(self):
        for side in ("E", "S"):
            b = draft(side)
            r = rooms(b)[0]
            r["rect"][2:] = [6., 4.4] if side == "E" else [4.4, 6.]
            r["doors"][0]["offset"] = 2.1
            r["objects"] = [item(str(i), *([u, 1.1, 1., 1.9] if side == "E" else [1.1, u, 1.9, 1.]),
                                 kind="bed_single") for i, u in enumerate([1.5, 3., 4.5])]
            result = repair_generated_layout(b, is_new=True)
            self.assertEqual((result["before"], result["after"]), (1, 0))
            self.assertEqual(len(result["moves"]), 3)
            shifts = {tuple(round(n - o, 6) for n, o in zip(m["after"], m["before"]))
                      for m in result["moves"]}
            self.assertEqual(len(shifts), 1)
            r["objects"][0]["pinned"] = True
            self.assertEqual([s["item"] for s in repair_generated_layout(b, is_new=True)["moves"]], ["2"])
            del r["objects"][0]["pinned"]
            # A fixed obstacle sits just outside the original row.
            r["objects"].append(item("cabinet", *([.7, 1., .4, .8] if side == "E" else [1., .7, .8, .4]),
                                     kind="counter"))
            self.assertEqual([s["item"] for s in repair_generated_layout(b, is_new=True)["moves"]], ["2"])

    def assertUnmoved(self, b, brief="", **kwargs):
        prior = deepcopy(b)
        result = repair_generated_layout(b, brief, is_new=True, **kwargs)
        self.assertEqual(b, prior)
        self.assertEqual(result["building"], prior)
        self.assertEqual(result["moves"], [])
        self.assertEqual(result["before"], result["after"])
        return result

    def test_four_wall_directions_and_both_collections(self):
        for edge in "NESW":
            for layer in ("objects", "furniture"):
                with self.subTest(edge=edge, layer=layer):
                    b = draft(edge, layer)
                    prior = deepcopy(b)
                    result = repair_generated_layout(b, is_new=True)
                    self.assertEqual(result, repair_generated_layout(b, is_new=True))
                    self.assertEqual(prior, b)
                    self.assertEqual((result["before"], result["after"]), (1, 0))
                    self.assertEqual(len(result["moves"]), 1)
                    move = result["moves"][0]
                    pos = rooms(prior)[0][layer][0]
                    self.assertEqual(move["before"], [pos["x"], pos["z"]])
                    pos["x"], pos["z"] = move["after"]
                    self.assertEqual(result["building"], prior)  # No other field changed.
                    self.assertFalse(analyze_layout(prior))
                    self.assertUnmoved(prior)

    def test_furniture_type_without_rewriting_input_fields(self):
        b = draft(layer="furniture")
        seat = rooms(b)[0]["furniture"][0]
        seat["type"] = seat.pop("kind").upper()
        result = repair_generated_layout(b, is_new=True)
        self.assertEqual((result["before"], result["after"]), (1, 0))
        after = rooms(result["building"])[0]["furniture"][0]
        self.assertNotIn("kind", after)
        self.assertEqual(after["type"], "CHAIR")

    def test_generated_placements_never_add_hits(self):
        rng = Random(112)
        resolved = 0
        for _ in range(50):
            b = draft()
            r = rooms(b)[0]
            r["doors"].append(dict(id="opposite", edge="S", offset=rng.randrange(10, 30)/10, width=1., height=2.2))
            r["objects"] = [item(str(n), rng.randrange(4, 37)/10, rng.randrange(4, 37)/10,
                                 kind=rng.choice(("chair", "armchair", "bench", "sofa", "sink")))
                            for n in range(rng.randrange(1, 9))]
            old = analyze_layout(b)
            result = repair_generated_layout(b, is_new=True)
            new = analyze_layout(result["building"])
            self.assertEqual(result["remaining"], new)
            self.assertTrue(all(hit in old for hit in new))
            self.assertEqual(len(new) < len(old), bool(result["moves"]))
            self.assertFalse(any(m["kind"] == "sink" for m in result["moves"]))
            resolved += len(old) - len(new)
        self.assertGreater(resolved, 0)

    def test_draft_opt_in_and_deep_copy(self):
        b = draft()
        result = repair_generated_layout(b)
        self.assertEqual(result["building"], b)
        rooms(result["building"])[0]["id"] = "renamed"
        self.assertEqual(rooms(b)[0]["id"], "suite")
        self.assertFalse(result["moves"])
        self.assertUnmoved(b, locked=[("ground", "suite")])
        for key in ("approved", "locked", "fixed", "pinned", "constraints"):
            for record in (b, b["meta"], b["floors"]["ground"], rooms(b)[0], rooms(b)[0]["objects"][0]):
                record[key] = True
                self.assertUnmoved(b)
                del record[key]

    def test_explicit_language_and_ineligible_geometry(self):
        for brief in ("ضع الكرسي بجانب الباب", "أبق الأثاث كما هو", "Keep my chair by the north wall"):
            self.assertEqual(self.assertUnmoved(draft(), brief)["after"], 1)
        for key, value in (("kind", "sink"), ("kind", "counter"), ("y", 1), ("group_id", "desk"),
                           ("count", 2), ("rect", [12.8, 9.4, .5, .5])):
            b = draft()
            rooms(b)[0]["objects"][0][key] = value
            self.assertUnmoved(b)
        b = draft()
        rooms(b)[0]["objects"].append(item("unknown_footprint", 2., 2., rot=35))
        self.assertIn("unsupported_geometry", self.assertUnmoved(b)["skipped"])
        del b["meta"]["acs_item_anchor"]
        self.assertIn("unknown_anchor", self.assertUnmoved(b)["skipped"])

    def test_repeated_template_and_level_lock(self):
        b = draft()
        b["levels"] = [{"template": "ground", "index": i, "id": str(i)} for i in (0, 1)]
        self.assertIn("protected_or_shared", self.assertUnmoved(b)["skipped"])
        b["levels"].pop()
        b["levels"][0]["locked"] = True
        self.assertUnmoved(b)

    def test_sliding_door_and_true_arc(self):
        b = draft()
        r = rooms(b)[0]
        r["doors"][0]["kind"] = "sliding"
        self.assertEqual(self.assertUnmoved(b)["before"], 0)
        del r["doors"][0]["kind"]
        # The far corner of the swing bounding box is outside the actual arc.
        r["objects"] = [item("corner", 1.4, 1., .1, .1)]
        self.assertEqual(self.assertUnmoved(b)["before"], 0)

    def test_adjacent_room_lists_only_door(self):
        b = draft()
        door = rooms(b)[0].pop("doors")[0]
        door["edge"] = "S"
        rooms(b).append({"id": "hall", "name": "ممر", "role": "corridor",
                         "rect": [12., 7., 4., 2.], "doors": [door]})
        hits = analyze_layout(b)
        self.assertEqual([(h["room"], h["door_room"]) for h in hits], [("suite", "hall")])
        self.assertEqual(repair_generated_layout(b, is_new=True)["after"], 0)

    def test_fixed_obstacles_and_rotated_footprint(self):
        b = draft()
        r = rooms(b)[0]
        r["objects"][0].update(rot=90, w=.45, d=.8)
        r["furniture"] = [item("desk", 1.8, .6, .5, .8, "desk")]
        result = repair_generated_layout(b, is_new=True)
        self.assertEqual((result["before"], result["after"]), (1, 0))
        model = draw.Design(result["building"])
        floor = model.floor(model.levels[0])
        seat, box = next(draw.item_boxes(floor, floor.rooms[0], "objects"))
        self.assertEqual((seat["rot"], box[2:]), (90, (.8, .45)))
        self.assertGreater(box[1], 10.1)
        # In a tight space, leave the unresolved obstruction visible.
        r["rect"][2:] = [2.2, 1.5]
        self.assertEqual(self.assertUnmoved(b)["after"], 1)

    def test_preserve_straight_path_between_other_doors(self):
        b = draft()
        r = rooms(b)[0]
        r["furniture"] = [item("desk", 1.95, .65, .7, .9, "desk")]
        # Moving away from the N opening towards the middle would block W to E.
        r["doors"].extend(dict(id=edge, edge=edge, offset=1.7, width=.9, height=2.2) for edge in "WE")
        self.assertEqual(self.assertUnmoved(b)["after"], 1)
        for door in r["doors"][1:]:
            door["offset"] = 2.0
        result = repair_generated_layout(b, is_new=True)
        self.assertEqual(result["after"], 0)
        self.assertLess(result["moves"][0]["after"][1] + .25 + .3, 2.)

    def test_group_refuses_to_detach_other_attached_chair(self):
        b = dining()
        rooms(b)[0]["objects"].append(item("child_seat", 1.45, 2.5, .2, .2, "fixed"))
        self.assertEqual(self.assertUnmoved(b)["after"], 1)

    def test_overlapping_rooms_and_semantic_locks_are_left_for_review(self):
        b = draft()
        rooms(b).append({"id": "other", "name": "annex", "role": "bedroom", "rect": [13., 9.5, 1., 1.]})
        self.assertIn("unsupported_geometry", self.assertUnmoved(b)["skipped"])
        rooms(b).pop()
        b["meta"]["semantic_lock_manifest"] = {"locks": [{"selector": {"room_id": "suite"}}]}
        self.assertIn("not_new_or_locked", self.assertUnmoved(b)["skipped"])

    def test_balanced_dining_and_group_integrity(self):
        b = dining()
        result = repair_generated_layout(b, "أريد طاولة طعام وستة كراسي", is_new=True)
        self.assertEqual((result["before"], result["after"]), (1, 0))
        data = rooms(result["building"])[0]["objects"]
        self.assertEqual(data[0], rooms(b)[0]["objects"][0])
        self.assertEqual(len(data), 7)
        self.assertEqual(len({i["x"] for i in data[1:]}), 2)
        self.assertEqual(len({i["z"] for i in data[1:]}), 3)
        self.assertUnmoved(result["building"])
        rooms(b)[0]["objects"][1]["locked"] = True
        self.assertUnmoved(b)

    def test_wardrobe_can_close_back_gap_only(self):
        b = draft("S")
        r = rooms(b)[0]
        r["doors"][0].update(width=.9, offset=1.1)
        r["objects"] = [item("clothes", .45, 2.75, .5, 1.1, "wardrobe")]
        r["objects"][0]["h"] = 2.
        result = repair_generated_layout(b, "مكان مخصص للخزان والخدمات الفنية", is_new=True)
        self.assertEqual((result["before"], result["after"]), (1, 0))
        x, z = result["moves"][0]["after"]
        self.assertEqual(z, 2.75)
        self.assertGreater(x - .25, .1)
        self.assertLess(x + .25, .65)
        self.assertUnmoved(b, "لا تغير موضع خزانة الملابس")


if __name__ == "__main__":
    unittest.main()
