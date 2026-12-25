"""Racks, lanes, production lines, stations, parking zones and docks stand where the design put
them, at the size it gave, whatever the building's type (audit of 25 Dec 2026).

The designer writes an item's place as «rect» in plan coordinates; the 3D reads x, z, w and d
from the room's corner. That reading was made for buildings of the type "warehouse" only: in a
factory, an office, a logistics hub or a basement car park the items had no x and z, so every one
was drawn at the north-west corner of its room at a size nobody gave. A rack drawn 2.4 m wide was
built 1.1 m in every type. Synthetic buildings; no provider call."""
import base64
import copy
import io
import json
import sys
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests/remediation")]

import acs_agent_designer as D  # noqa: E402
import acs_workspace_service as S  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
import acs_plan_drafting as DR  # noqa: E402
import acs_plan_ifc_elements as IE  # noqa: E402
import tools.acs_plan_handoff as H  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402
from test_approved_3d_matches_drawings import compiled  # noqa: E402
from test_designer_item_forms import ACTOR, JOB, PROJECT, approve, boxes, gltf, rooms_of, store  # noqa: E402

TYPES = ("warehouse", "factory", "industrial", "logistics", "office", "retail", "villa")


def door(i, edge, offset, width=1.2):
    return {"id": i, "edge": edge, "offset": offset, "width": width, "height": 2.1, "material": "wood"}


def plant(kind="factory", basement=True):
    """A 40 x 24 m hall whose items the designer wrote in plan coordinates, a store room beside it,
    and a basement car park. No item states what the designer leaves out in practice."""
    hall = {"id": "hall", "name": "صالة الإنتاج", "role": "production", "rect": [2.0, 1.0, 30.0, 24.0], "wall_h": 8.0,
            "doors": [door("d_hall", "S", 4.0, 1.5), door("d_hall2", "N", 25.0, 1.5)], "windows": [],
            "racks": [{"id": "rk_buffer", "kind": "pallet", "rect": [20.0, 4.0, 10.8, 2.4]}],
            "lanes": [{"id": "line_1", "kind": "conveyor", "rect": [6.0, 10.0, 22.0, 1.2]},
                      {"id": "line_2", "kind": "conveyor", "rect": [6.0, 15.0, 22.0, 1.2]},
                      {"id": "walk", "kind": "walkway", "rect": [3.0, 20.0, 27.0, 1.5]}],
            "stations": [{"id": "st_qa", "kind": "qa", "rect": [2.0, 18.0, 1.4, 0.9]},
                         {"id": "st_pack", "kind": "pack", "rect": [12.0, 1.0, 1.8, 0.9]}],
            "docks": [{"id": "dk", "edge": "N", "offset": 6.0, "width": 3.6}]}
    spares = {"id": "spares", "name": "مخزن قطع الغيار", "role": "storage", "rect": [32.0, 1.0, 10.0, 24.0],
              "doors": [door("d_spares", "W", 12.0)], "windows": [],
              "racks": [{"id": "rk_shelf", "kind": "shelf", "rect": [34.0, 3.0, 6.0, 0.8]}]}
    model = {"meta": {"type": kind, "name": "مبنى تجريبي"}, "site": {"w": 60.0, "d": 40.0}, "wall_h": 4.0, "wall_t": 0.2,
             "floor_height": 4.5, "floor_t": 0.3,
             "levels": [{"index": 0, "name": "الأرضي", "template": "level_0"}],
             "floors": {"level_0": {"rooms": [hall, spares]}}}
    if basement:
        model["levels"].insert(0, {"index": -1, "name": "القبو", "template": "level_b"})
        model["floors"]["level_b"] = {"rooms": [
            {"id": "park", "name": "مواقف القبو", "role": "parking", "rect": [2.0, 1.0, 40.0, 24.0],
             "doors": [door("d_park", "S", 20.0, 5.0)], "windows": [],
             "lanes": [{"id": "stalls_n", "kind": "parking", "rect": [6.0, 2.0, 30.0, 5.5]},
                       {"id": "stalls_s", "kind": "parking", "rect": [6.0, 18.0, 30.0, 5.5]},
                       {"id": "drive", "kind": "one_way", "rect": [6.0, 9.0, 30.0, 6.0]}]}]}
    return model


DRAWN = {(room["id"], collection, item["id"]): tuple(item["rect"])
         for floor in plant()["floors"].values() for room in floor["rooms"]
         for collection in ("racks", "lanes", "stations") for item in room.get(collection, [])}


def in_plan(room, item):
    """The item's own corner and size on the plan, from the fields the 3D reads."""
    return tuple(round(v, 6) for v in (room["rect"][0] + item["x"], room["rect"][1] + item["z"], item["w"], item["d"]))


def built(name, model, prefix):
    """The plan extent of the glTF nodes of one item."""
    found = [b for b in boxes(model, prefix) if b[0].split("|")[2] == name[0] and name[1](b[0].split("|")[3])]
    assert found, name[0]
    return (min(b[1][0] for b in found), min(b[1][2] for b in found),
            max(b[2][0] for b in found), max(b[2][2] for b in found))


def near(got, rect, slack=0.02):
    x, z, w, d = rect
    return all(abs(a - b) <= slack for a, b in zip(got, (x, z, x + w, z + d)))


class TheImportKeepsThePlaceAndSize(unittest.TestCase):
    def test_every_type_reads_the_drawn_place(self):
        for kind in TYPES:
            rooms = rooms_of(D.normalise_building(plant(kind)))
            for (rid, collection, iid), rect in DRAWN.items():
                item = next(i for i in rooms[rid][collection] if i["id"] == iid)
                self.assertEqual(in_plan(rooms[rid], item), rect, (kind, rid, iid))
                self.assertNotIn("rect", item)

    def test_the_handoff_reads_the_whole_of_it_in_every_type(self):
        for kind in TYPES:
            model = D.normalise_building(plant(kind))
            for check in ("rack", "lane", "station", "dock"):
                getattr(H, "_require_explicit_%s_geometry" % check)(model)
            raw = plant(kind)
            for check in ("rack", "lane", "station", "dock"):
                with self.assertRaises(PlanError, msg=(kind, check)) as refused:
                    getattr(H, "_require_explicit_%s_geometry" % check)(raw)
                self.assertEqual(refused.exception.code, "DOWNSTREAM_GEOMETRY_NOT_SPECIFIED")

    def test_an_item_against_the_wall_stays_at_the_wall(self):
        rooms = rooms_of(D.normalise_building(plant()))
        stations = {s["id"]: s for s in rooms["hall"]["stations"]}
        self.assertEqual((stations["st_qa"]["x"], stations["st_pack"]["z"]), (0.0, 0.0), "0 is a place")

    def test_what_was_filled_is_said_and_nothing_is_removed(self):
        building = D.normalise_building(plant("office"))
        notes = building["meta"]["assumptions"]
        self.assertFalse([n for n in notes if "فأُزيلت" in n], notes)
        self.assertEqual(sum("بقية مقاسه المرسوم" in n for n in notes), 1, notes)


class ARackIsBuiltAtTheSizeItWasGiven(unittest.TestCase):
    def test_rows_and_depth_fill_the_stated_width(self):
        model = plant()
        model["floors"]["level_0"]["rooms"][1]["racks"].append(
            {"id": "block", "kind": "shelf", "rect": [34.0, 8.0, 6.0, 3.2], "aisle": 1.2})
        rooms = rooms_of(D.normalise_building(model))
        racks = {r["id"]: r for r in rooms["hall"]["racks"] + rooms["spares"]["racks"]}
        self.assertEqual({k: (r["rows"], r["depth"]) for k, r in racks.items()},
                         {"rk_buffer": (1, 2.4), "rk_shelf": (1, 0.8),
                          "block": (2, 1.0)}, "two rows and their stated 1.2 m aisle fill 3.2 m")
        room = {"rect": [0.0, 0.0, 30.0, 30.0]}
        wide = {"id": "r", "kind": "pallet", "x": 1.0, "z": 1.0, "w": 20.0, "d": 10.0, "depth": None, "aisle": None}
        D._complete_rack(wide, room, {})
        self.assertEqual((wide["rows"], wide["depth"], wide["aisle"]), (2, 1.1, 7.8), "the last row ends where the rack ends")
        short = {"id": "s", "kind": "pallet", "x": 1.0, "z": 1.0, "w": 2.0, "d": 1.0}
        self.assertTrue(D._complete_rack(short, room, {}), "a rack shorter than a standard bay is one bay, not removed")
        self.assertEqual((short["bay"], short["depth"]), (2.0, 1.0))

    def test_what_the_design_states_is_kept(self):
        room = {"rect": [0.0, 0.0, 30.0, 30.0]}
        stated = {"id": "r", "kind": "pallet", "x": 1.0, "z": 1.0, "w": 20.0, "d": 10.0, "depth": 1.2, "aisle": 3.2,
                  "rows": 2, "bay": 2.5, "levels": 3, "dir": "x", "h": 6.0}
        kept = copy.deepcopy(stated)
        self.assertFalse(D._complete_rack(stated, room, {}))
        self.assertEqual(stated, kept)

    def test_rows_that_cannot_stand_in_the_size_are_not_invented(self):
        room = {"rect": [0.0, 0.0, 30.0, 30.0]}
        crowded = {"id": "r", "kind": "pallet", "x": 1.0, "z": 1.0, "w": 20.0, "d": 2.0, "depth": 1.0, "rows": 3}
        self.assertIsNone(D._complete_rack(crowded, room, {}), "three rows of 1 m do not stand in 2 m")
        for bad in ({"depth": 0}, {"aisle": -1}, {"bay": "x"}):
            self.assertIsNone(D._complete_rack({"id": "r", "x": 1.0, "z": 1.0, "w": 20.0, "d": 2.0, **bad}, room, {}))


class TheApprovedFilesPutThemWhereDrawn(unittest.TestCase):
    def check(self, model, kind, basement=False):
        for want, (room, starts) in {
            (20.0, 4.0, 10.8, 2.4): ("hall", ("rack",)),
            (34.0, 3.0, 6.0, 0.8): ("spares", ("rack",)),
            (3.0, 20.0, 27.0, 1.5): ("hall", ("lane2",)),
            **({(6.0, 2.0, 30.0, 5.5): ("park", ("lane0",)), (6.0, 18.0, 30.0, 5.5): ("park", ("lane1",))}
               if basement else {}),
        }.items():
            got = built((room, lambda t, s=starts: t.startswith(s)), model, "")
            self.assertTrue(near(got, want, 0.15), (kind, room, starts, got, want))

    def test_every_type_with_its_basement_parking(self):
        for kind in TYPES:
            self.check(compiled(D.normalise_building(plant(kind))), kind, basement=True)

    def test_the_approved_gltf_and_obj_of_a_factory(self):
        tmp, plans = store()
        self.addCleanup(tmp.cleanup)
        rid = DW.admit(plans, PROJECT, ACTOR, {"id": JOB, "expected_head": None,
                                               "resume_command": {"brief": "مصنع"}},
                       D.normalise_building(plant("factory", basement=False)))
        approve(plans, rid)
        self.check(gltf(plans, rid), "factory")
        raw = S.artifact(plans, PROJECT, ACTOR, {"action": "artifact", "revision_id": rid, "format": "obj"})
        lines = zipfile.ZipFile(io.BytesIO(base64.b64decode(raw["data_base64"]))).read("model.obj").decode("ascii")
        name, rack = "", []
        for line in lines.splitlines():
            if line.startswith("o "):
                name = line[2:]
            elif line.startswith("v ") and "|hall|rack" in name:
                rack.append(tuple(map(float, line.split()[1:4])))
        self.assertTrue(rack, "the rack is in the OBJ")
        spans = [max(p[k] for p in rack) - min(p[k] for p in rack) for k in range(3)]
        self.assertAlmostEqual(spans[0], 10.8, delta=0.2)
        self.assertTrue(any(abs(span - 2.4) <= 0.2 for span in spans[1:]), ("drawn 2.4 m wide", spans))

    def test_a_version_saved_in_the_old_form_is_completed_in_place(self):
        """A factory or office approved before this repair: «إكمال قيم المجسّم», free, once."""
        tmp, plans = store()
        self.addCleanup(tmp.cleanup)
        rid = DW.admit(plans, PROJECT, ACTOR, {"id": JOB, "expected_head": None, "resume_command": {"brief": "مصنع"}},
                       plant("factory", basement=False))
        approve(plans, rid)
        with self.assertRaises(PlanError) as refused:
            gltf(plans, rid)
        self.assertEqual(refused.exception.code, "DOWNSTREAM_GEOMETRY_NOT_SPECIFIED")
        result = S.complete_openings(plans, PROJECT, ACTOR, {"action": "complete_openings", "expected_head": rid})
        self.assertGreaterEqual(result["completed_3d"]["placed"], 7)
        self.assertFalse(any(result["completed_3d"]["removed"].values()))
        self.assertIn("ووضع العناصر في مواضعها المرسومة", S.workspace(plans, PROJECT, ACTOR).get(result["head"]).revision.note)
        approve(plans, result["head"])
        self.check(gltf(plans, result["head"]), "factory")


class ADockIsDrawnWhereItStands(unittest.TestCase):
    def docks(self, dock):
        model = D.normalise_building(plant(basement=False))
        model["floors"]["level_0"]["rooms"][0]["docks"] = [dock]
        return DR.level_drafting(model, 0, [], [])

    def test_a_dock_with_no_pitch_or_count_is_one_door_on_the_sheet(self):
        draft = self.docks({"id": "dk", "edge": "N", "offset": 6.0, "width": 3.6})
        self.assertEqual([round(d["width"], 3) for d in draft["docks"]], [3.6])
        three = self.docks({"id": "dk", "edge": "N", "offset": 6.0, "width": 3.0, "count": 3})
        self.assertEqual(len(three["docks"]), 3, "no stated spacing: the 3D's own 4 m")

    def test_a_dock_with_no_place_is_reported_not_left_out_in_silence(self):
        draft = self.docks({"id": "dk", "edge": "N", "width": 3.6})
        self.assertEqual(draft["docks"], [])
        [row] = [r for r in draft["skipped"] if str(r.get("reason", "")).startswith("DOCK")]
        self.assertEqual((row["room_id"], row["object_id"]), ("hall", "dk"))
        model = D.normalise_building(plant(basement=False))
        model["floors"]["level_0"]["rooms"][0]["docks"] = [{"id": "dk", "edge": "N", "width": 3.6}]
        losses = IE.collect(model, {0: {"primitives": [], "source_map": []}})["losses"]
        self.assertEqual([x["message"] for x in losses if "dock" in x["message"]],
                         ["dock dk in hall states no wall, place or width and is not drawn or exported"])


if __name__ == "__main__":
    unittest.main()
