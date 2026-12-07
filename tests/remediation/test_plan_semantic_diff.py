import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from acs_plan_review import PlanError
from acs_plan_semantic_diff import diff_models


def residential():
    return {
        "site": {"w": 20.0, "d": 25.0},
        "floor_height": 3.2,
        "levels": [{"name": "G", "template": "ground"}],
        "floors": {
            "ground": {
                "rooms": [
                    {
                        "id": "majlis",
                        "name": "Majlis",
                        "rect": {"x": 0.0, "z": 0.0, "w": 5.0, "d": 4.0},
                        "requirement_ids": ["req-majlis-area"],
                    },
                    {
                        "id": "elevator",
                        "name": "Elevator",
                        "rect": {"x": 5.5, "z": 0.0, "w": 2.0, "d": 2.0},
                        "requirement_ids": ["req-elevator-position"],
                    },
                ]
            }
        },
    }


def warehouse():
    return {
        "site": {"w": 80.0, "d": 100.0},
        "levels": [{"name": "G", "template": "warehouse"}],
        "floors": {
            "warehouse": {
                "rooms": [
                    {
                        "id": "staging",
                        "role": "staging",
                        "rect": {"x": 0.0, "z": 0.0, "w": 20.0, "d": 20.0},
                        "requirement_ids": ["req-staging-area"],
                        "racks": [
                            {
                                "id": "rack-a",
                                "x": 2.0,
                                "z": 2.0,
                                "w": 1.2,
                                "d": 8.0,
                                "levels": 4,
                                "requirement_ids": ["req-rack-a-geometry"],
                            }
                        ],
                        "docks": [
                            {
                                "id": "dock-1",
                                "edge": "south",
                                "x": 3.0,
                                "z": 0.0,
                                "w": 3.0,
                                "d": 1.0,
                                "requirement_ids": ["req-dock-south"],
                            }
                        ],
                        "lanes": [
                            {
                                "id": "aisle-a",
                                "kind": "forklift",
                                "dir": "z",
                                "x": 6.0,
                                "z": 1.0,
                                "w": 3.0,
                                "d": 15.0,
                                "requirement_ids": ["req-main-aisle"],
                            }
                        ],
                    },
                    {
                        "id": "storage",
                        "role": "storage",
                        "rect": {"x": 20.0, "z": 0.0, "w": 40.0, "d": 40.0},
                        "requirement_ids": ["req-storage-area"],
                    },
                ]
            }
        },
    }


class SemanticDiffTests(unittest.TestCase):
    def test_residential_room_geometry_change_is_explicit(self):
        before = residential()
        after = copy.deepcopy(before)
        after["floors"]["ground"]["rooms"][0]["rect"]["w"] = 6.0
        result = diff_models(before, after)
        self.assertEqual(result["schema"], "acs.plan-semantic-diff/1.0")
        self.assertEqual(result["change_count"], 1)
        change = result["changes"][0]
        self.assertEqual(change["kind"], "room")
        self.assertEqual(change["template"], "ground")
        self.assertEqual(change["room_id"], "majlis")
        self.assertEqual(change["change"], "modified")
        self.assertEqual(change["changed_fields"], ["rect"])
        self.assertEqual(change["linked_requirement_ids"], ["req-majlis-area"])
        self.assertEqual(result["linked_requirement_ids"], ["req-majlis-area"])
        self.assertEqual(result["requirement_impact_basis"], "explicit_entity_links_only")
        self.assertFalse(result["claims_complete_requirement_impact"])
        self.assertFalse(result["claims_best_option"])
        self.assertFalse(result["claims_regulatory_compliance"])

    def test_warehouse_staging_change_does_not_invent_rack_or_dock_changes(self):
        before = warehouse()
        after = copy.deepcopy(before)
        after["floors"]["warehouse"]["rooms"][0]["rect"]["d"] = 24.0
        result = diff_models(before, after)
        self.assertEqual(result["change_count"], 1)
        change = result["changes"][0]
        self.assertEqual((change["kind"], change["room_id"]), ("room", "staging"))
        self.assertNotIn("racks", change["changed_fields"])
        self.assertNotIn("docks", change["changed_fields"])
        self.assertNotIn("lanes", change["changed_fields"])
        self.assertEqual(change["linked_requirement_ids"], ["req-staging-area"])
        self.assertEqual(result["linked_requirement_ids"], ["req-staging-area"])

    def test_nested_warehouse_element_change_uses_stable_identity(self):
        before = warehouse()
        after = copy.deepcopy(before)
        after["floors"]["warehouse"]["rooms"][0]["racks"][0]["w"] = 1.4
        result = diff_models(before, after)
        self.assertEqual(result["change_count"], 1)
        change = result["changes"][0]
        self.assertEqual(change["kind"], "element")
        self.assertEqual(change["collection"], "racks")
        self.assertEqual(change["element_id"], "rack-a")
        self.assertEqual(change["changed_fields"], ["w"])
        self.assertEqual(change["linked_requirement_ids"], ["req-rack-a-geometry"])
        self.assertEqual(result["linked_requirement_ids"], ["req-rack-a-geometry"])
        self.assertNotIn("req-dock-south", result["linked_requirement_ids"])
        self.assertNotIn("req-main-aisle", result["linked_requirement_ids"])

    def test_requirement_link_change_is_visible_even_without_geometry_change(self):
        before = residential()
        after = copy.deepcopy(before)
        after["floors"]["ground"]["rooms"][0]["requirement_ids"] = ["req-majlis-area-v2"]
        result = diff_models(before, after)
        self.assertEqual(result["change_count"], 1)
        change = result["changes"][0]
        self.assertEqual(change["changed_fields"], ["requirement_ids"])
        self.assertEqual(
            change["linked_requirement_ids"],
            ["req-majlis-area", "req-majlis-area-v2"],
        )
        self.assertEqual(
            result["linked_requirement_ids"],
            ["req-majlis-area", "req-majlis-area-v2"],
        )

    def test_array_reorder_is_not_a_semantic_change(self):
        before = warehouse()
        after = copy.deepcopy(before)
        after["floors"]["warehouse"]["rooms"].reverse()
        result = diff_models(before, after)
        self.assertEqual(result["change_count"], 0)
        self.assertEqual(result["changes"], [])
        self.assertEqual(result["linked_requirement_ids"], [])

    def test_added_and_removed_stable_rooms_are_reported(self):
        before = residential()
        after = copy.deepcopy(before)
        after["floors"]["ground"]["rooms"] = [after["floors"]["ground"]["rooms"][0]]
        after["floors"]["ground"]["rooms"].append(
            {
                "id": "dining",
                "rect": {"x": 6.0, "z": 2.0, "w": 4.0, "d": 4.0},
                "requirement_ids": ["req-dining-area"],
            }
        )
        result = diff_models(before, after)
        summary = {(row["kind"], row.get("room_id"), row["change"]) for row in result["changes"]}
        self.assertIn(("room", "elevator", "removed"), summary)
        self.assertIn(("room", "dining", "added"), summary)
        self.assertEqual(
            result["linked_requirement_ids"],
            ["req-dining-area", "req-elevator-position"],
        )

    def test_a_field_set_to_null_is_not_a_field_left_out(self):
        """Review 50: a field left out and the same field set to null hashed apart
        and diffed as no change."""
        def one(before, after):
            result = diff_models(before, after)
            self.assertNotEqual(result["before_model_hash"], result["after_model_hash"])
            self.assertEqual(result["change_count"], 1)
            return result["changes"][0]

        before = residential()
        del before["floors"]["ground"]["rooms"][1]["name"]
        after = copy.deepcopy(before)
        after["floors"]["ground"]["rooms"][1]["name"] = None
        change = one(before, after)
        self.assertEqual((change["kind"], change["room_id"], change["changed_fields"]), ("room", "elevator", ["name"]))
        self.assertNotIn("before_values", change)
        self.assertEqual(change["after_values"], {"name": None})
        self.assertEqual(one(after, before)["changed_fields"], ["name"])

        before = warehouse()
        after = copy.deepcopy(before)
        after["floors"]["warehouse"]["rooms"][0]["docks"][0]["door"] = None
        change = one(before, after)
        self.assertEqual((change["kind"], change["element_id"], change["changed_fields"]), ("element", "dock-1", ["door"]))

        before = residential()
        after = copy.deepcopy(before)
        after["roof"] = None
        self.assertEqual(one(before, after)["changed_fields"], ["roof"])

        # A container's form alone (left out, null, empty): its items cannot show it.
        for path, value in ((("floors",), None), (("floors", "ground", "rooms"), None),
                            (("floors", "warehouse", "rooms", 1, "racks"), []),
                            (("floors", "warehouse", "rooms", 1, "docks"), None)):
            before = warehouse() if "warehouse" in path else residential()
            if path == ("floors",):
                before["floors"] = {}
            elif path[-1] == "rooms":
                before["floors"]["ground"]["rooms"] = []
            after = copy.deepcopy(before)
            holder = after
            for key in path[:-1]:
                holder = holder[key]
            holder[path[-1]] = value
            self.assertEqual(one(before, after)["changed_fields"], [path[-1]], path)
        # The same value stays no change.
        self.assertEqual(diff_models(warehouse(), warehouse())["change_count"], 0)

    def test_duplicate_room_identity_fails_closed(self):
        before = residential()
        after = copy.deepcopy(before)
        after["floors"]["ground"]["rooms"].append(copy.deepcopy(after["floors"]["ground"]["rooms"][0]))
        with self.assertRaises(PlanError) as ctx:
            diff_models(before, after)
        self.assertEqual(ctx.exception.code, "INVALID_DIFF_IDENTITY")

    def test_duplicate_nested_element_identity_fails_closed(self):
        before = warehouse()
        after = copy.deepcopy(before)
        after["floors"]["warehouse"]["rooms"][0]["racks"].append(
            copy.deepcopy(after["floors"]["warehouse"]["rooms"][0]["racks"][0])
        )
        with self.assertRaises(PlanError) as ctx:
            diff_models(before, after)
        self.assertEqual(ctx.exception.code, "INVALID_DIFF_IDENTITY")


if __name__ == "__main__":
    unittest.main(verbosity=2)
