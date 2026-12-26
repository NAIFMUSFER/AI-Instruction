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
import warehouse_planning as WP  # noqa: E402
from acs_edit_preview import draft_file  # noqa: E402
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
        crowded = {"id": "r", "kind": "pallet", "x": 1.0, "z": 1.0, "w": 20.0, "d": 2.0, "depth": 1.0, "rows": 3, "aisle": 3.0}
        kinds = {}
        self.assertTrue(D._complete_rack(crowded, room, kinds))
        self.assertEqual((crowded["rows"], crowded["depth"], crowded["aisle"]), (1, 2.0, 3.0), "one of three rows, back to back")
        self.assertEqual(kinds["rack_rows"], ["فراغ"], "and said")
        for bad in ({"depth": 0}, {"aisle": -1}, {"bay": "x"}):
            self.assertIsNone(D._complete_rack({"id": "r", "x": 1.0, "z": 1.0, "w": 20.0, "d": 2.0, **bad}, room, {}))


def one_rack(rack, kind="warehouse", high=9.0, name="صالة"):
    """The rack a design saves, and what its assumptions say of it."""
    room = {"id": "s", "name": name, "role": "storage", "rect": [2.0, 2.0, 40.0, 30.0], "wall_h": high, "doors": [],
            "windows": [], "racks": [{"id": "r", **rack}]}
    model = {"meta": {"type": kind}, "wall_t": 0.2, "wall_h": 3.4, "floor_height": 3.8, "site": {"w": 60, "d": 50},
             "levels": [{"index": 0, "template": "g"}], "floors": {"g": {"rooms": [room]}}}
    D.fill_3d_defaults(model)
    again = copy.deepcopy(model)
    D.fill_3d_defaults(again)
    assert again == model, "filled once"
    H._require_explicit_rack_geometry(model)
    return (room["racks"] or [None])[0], " ".join(model["meta"].get("assumptions", []))


class ARackNobodyMeasured(unittest.TestCase):
    """25 Dec 2026, second check: a rack with no stated kind or height was an 8 m pallet rack of four levels in an
    archive, a grocery, a school's book store and a restaurant, its top through the roof of the storey."""

    def test_a_shelf_stands_where_no_pallets_are_stacked(self):
        for kind, name, high in (("office", "أرشيف", 3.2), ("retail", "بقالة", 3.5), ("school", "مستودع كتب", 3.2),
                                 ("restaurant", "مخزن", 3.2), ("warehouse", "مخزن قطع", 4.0), ("factory", "عدد", 3.0)):
            rack, said = one_rack({"rect": [3.0, 3.0, 6.0, 0.9]}, kind, high, name)
            with self.subTest(kind=kind, high=high):
                self.assertEqual((rack["kind"], rack["h"], rack["levels"], rack["aisle"]), ("shelf", 2.4, 5, 1.4))
                self.assertIn("الرف اليدوي: 2.4 م", said)
                self.assertNotIn("8.0 م", said)
        self.assertEqual(one_rack({"rect": [3.0, 3.0, 6.0, 1.1]})[0]["kind"], "pallet")
        for kind in ("retail", "office", "school", "auto_workshop"):
            self.assertEqual(one_rack({"rect": [3.0, 3.0, 6.0, 1.1]}, kind)[0]["kind"], "shelf", "a high hall is not a store: " + kind)
        self.assertEqual(one_rack({"rect": [3.0, 3.0, 6.0, 0.5]})[0]["kind"], "shelf", "no pallet stands on half a metre")
        self.assertEqual(one_rack({"rect": [3.0, 3.0, 6.0, 1.1], "h": 6.0}, "retail")[0]["kind"], "pallet", "stated 6 m high")
        for word, kind in (("selective", "pallet"), ("gondola", "shelf"), ("shelves", "shelf"), ("cage", "cage")):
            rack, _ = one_rack({"rect": [3.0, 3.0, 6.0, 1.1], "kind": word}, "retail", 6.0)
            self.assertEqual((rack["kind"], rack.get("kind_stated", word)), (kind, word))

    def test_no_rack_is_filled_higher_than_its_room(self):
        for name, (_, _, height, levels, _) in D.RACK_STANDARD.items():
            for high in (2.4, 3.2, 5.0, 8.0, 12.0):
                rack, _ = one_rack({"rect": [3.0, 3.0, 6.0, 1.0], "kind": name}, "warehouse", high)
                with self.subTest(kind=name, high=high):
                    self.assertLessEqual(rack["h"], min(height, high - WP.SPRINKLER_CLEARANCE) + 1e-9)
                    self.assertGreaterEqual(rack["h"], min(height, high - WP.SPRINKLER_CLEARANCE) - 0.1 - 1e-9)
                    self.assertLessEqual(abs(rack["levels"] - max(1, rack["h"] * levels / height)), 0.5 + 1e-9)
        building_wide, _ = one_rack({"rect": [3.0, 3.0, 6.0, 1.0], "kind": "pallet"}, "warehouse", None)
        self.assertEqual((building_wide["h"], building_wide["levels"]), (2.9, 1), "no room height: the building's walls")
        self.assertEqual(one_rack({"rect": [3.0, 3.0, 6.0, 1.0], "kind": "pallet", "h": 9.5}, "warehouse", 9.0)[0]["h"], 9.5,
                         "a stated height is kept: the review speaks of the roof")

    def test_no_rack_is_deeper_than_two_rows_back_to_back(self):
        """A zone 3.5 to 6 m wide with no stated depth became one rack as deep."""
        for name, (depth, _, _, _, _) in D.RACK_STANDARD.items():
            pair = 2 * depth + (0.2 if name == "pallet" else 0)
            for wide in (1.0, 2.4, 3.5, 4.5, 4.9, 5.2, 6.0, 9.0, 14.0):
                for more in ({}, {"rows": 1}, {"aisle": 3.0}):
                    rack, _ = one_rack({"rect": [3.0, 3.0, 20.0, wide], "kind": name, **more})
                    with self.subTest(kind=name, wide=wide, more=more):
                        self.assertLessEqual(rack["depth"], pair + 1e-9)
                        self.assertLessEqual(rack["rows"] * rack["depth"] + (rack["rows"] - 1) * rack["aisle"], wide + 1e-4)
        self.assertEqual([(r["rows"], r["depth"], r["aisle"]) for r in (
            one_rack({"rect": [3.0, 3.0, 20.0, w], "kind": "pallet"})[0] for w in (3.5, 5.2))], [(1, 2.4, 3.4), (2, 1.1, 3.0)])
        deep, _ = one_rack({"rect": [3.0, 3.0, 20.0, 5.0], "kind": "drive_in"})
        self.assertEqual((deep["kind"], deep["rows"], deep["depth"]), ("pallet", 1, 5.0), "pallets stand one behind another")

    def test_rows_are_never_drawn_with_an_aisle_no_one_passes(self):
        """Three rows in 4 m were drawn with 0.35 m between them."""
        for name in D.RACK_STANDARD:
            least = WP.PALLET_AISLE_MIN if name == "pallet" else 1.1
            for wide in (2.4, 4.0, 6.5, 9.0, 12.0):
                for rows in range(1, 7):
                    rack, said = one_rack({"rect": [3.0, 3.0, 20.0, wide], "kind": name, "rows": rows}, name="صالة الرفوف")
                    with self.subTest(kind=name, wide=wide, rows=rows):
                        self.assertGreaterEqual(rack["aisle"], least - 1e-9)
                        self.assertLessEqual(rack["rows"], rows)
                        self.assertEqual("عدد صفوف الرفوف المذكور في «صالة الرفوف»" in said, rack["rows"] != rows)
        for rows, wide, drawn in ((3, 4.0, (1, 2.4)), (2, 2.4, (1, 2.4)), (4, 9.0, (2, 2.4)), (2, 4.6, (2, 1.1))):
            rack, _ = one_rack({"rect": [3.0, 3.0, 20.0, wide], "kind": "pallet", "rows": rows})
            self.assertEqual((rack["rows"], rack["depth"]), drawn, (rows, wide))
        stated = {"rect": [3.0, 3.0, 20.0, 4.0], "kind": "pallet", "rows": 2, "depth": 1.1, "aisle": 1.7}
        self.assertEqual({k: one_rack(stated)[0][k] for k in ("rows", "depth", "aisle")}, {k: stated[k] for k in ("rows", "depth", "aisle")})


    def test_a_rack_larger_than_its_place_is_cut_to_it_and_said_never_removed(self):
        """Third release's check, 26 Dec 2026: a factory's rack of three stated rows where two stand was
        taken off its plan by the free completion, and by the save of a new design."""
        whole = {"x": 1.0, "z": 5.0, "w": 11.0, "d": 8.0, "dir": "x", "kind": "pallet", "rows": 2, "depth": 1.1,
                 "aisle": 3.0, "bay": 2.7, "levels": 3, "h": 4.5}
        rows = "عدد صفوف الرفوف المذكور في «المواد الخام» لا يسعه عرضها المرسوم"
        cut = "رفوف ذُكرت بمقاس لا يسعه مكانها أو المجسّم، فرُسم منها ما يسعه: «المواد الخام»: "
        for change, drawn, words in (
                ({}, {}, None),
                ({"rows": 3}, {"rows": 2, "depth": 1.1, "aisle": 3.0}, rows),
                ({"rows": 4}, {"rows": 2, "depth": 2.4, "aisle": 3.0}, rows),
                ({"levels": 11}, {"levels": 10}, cut + "10 مستويات بدل 11."),
                ({"w": 45.0}, {"x": 1.0, "w": 39.0}, cut + "الطول 39 م بدل 45 م."),
                ({"d": 34.0}, {"z": 5.0, "d": 25.0}, cut + "العرض 25 م بدل 34 م."),
                ({"w": 2.0}, {"bay": 2.0}, cut + "فتحة الرف 2 م بدل 2.7 م.")):
            for kind in ("factory", "logistics", "warehouse", "retail"):
                with self.subTest(change=change, kind=kind):
                    rack, said = one_rack({**whole, **change}, kind=kind, name="المواد الخام")
                    self.assertIsNotNone(rack, "the rack stays on the plan")
                    self.assertEqual({k: rack[k] for k in {**whole, **change, **drawn}}, {**whole, **change, **drawn})
                    self.assertNotIn("أُزيلت", said)
                    self.assertTrue(words in said if words else said == "", said)


class APieceIsNamedInArabicOrNotAtAll(unittest.TestCase):
    """The designer's own kind became the name: «service_bay», «car_lift» and «checkout», read by the customer."""

    def items(self, collection, *kinds):
        room = {"id": "s", "name": "صالة", "role": "workshop", "rect": [0.0, 0.0, 40.0, 30.0], "wall_h": 6.0, "doors": [],
                "windows": [], collection: [{"id": "i%d" % k, "kind": word, "rect": [2.0 + 3 * k, 2.0, 2.5, 5.0]}
                                            for k, word in enumerate(kinds)]}
        model = {"meta": {"type": "auto_workshop"}, "site": {"w": 60, "d": 50}, "wall_h": 6.0, "wall_t": 0.2, "floor_height": 6.2,
                 "floor_t": 0.2, "levels": [{"index": 0, "template": "g", "name": "الأرضي"}], "floors": {"g": {"rooms": [room]}}}
        D.fill_3d_defaults(model)
        found = {i["id"]: i for c in (collection, "furniture") for i in room.get(c) or []}
        return model, [found["i%d" % k] for k in range(len(kinds))]

    def test_lanes_and_stations(self):
        kinds = ("service_bay", "waiting line", "parking", "walkway", "mystery_strip")
        _, lanes = self.items("lanes", *kinds)
        self.assertEqual([i.get("name") for i in lanes], ["موقف صيانة", "طابور انتظار", "مواقف سيارات", "ممر مشاة", None])
        self.assertEqual([i["kind_stated"] for i in lanes], list(kinds), "the designer's word is kept")
        kinds = ("car_lift", "checkout", "queue", "forklift_charger", "blast_cell")
        model, stations = self.items("stations", *kinds)
        self.assertEqual([i.get("name") for i in stations],
                         ["رافعة سيارات", "كاشير", "طابور انتظار", "شاحن رافعات", D.FURNITURE_NAME])
        parts = " ".join(b[0] for b in boxes(compiled(model), "FURN|"))
        self.assertIn("رافعة سيارات", parts)
        self.assertNotRegex(parts, "|".join(kinds))

    def test_a_name_the_design_gives_is_kept(self):
        room = {"id": "s", "rect": [0.0, 0.0, 40.0, 30.0]}
        lane = {"id": "l", "kind": "service_bay", "name": "موقف 3", "x": 1.0, "z": 1.0, "w": 3.0, "d": 5.0}
        D._complete_lane(lane, room, {"lane": H.LANE_KINDS})
        self.assertEqual((lane["name"], lane["kind"]), ("موقف 3", "zone"))

    def test_every_name_of_the_table_is_arabic(self):
        for words, name in D.ITEM_NAMES:
            self.assertRegex(name, "^[\u0621-\u0652 ]+$", words)
            self.assertEqual(tuple(D.L.singular(w) for w in words), words, "looked up in the singular")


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

    def old_form(self, model):
        tmp, plans = store()
        self.addCleanup(tmp.cleanup)
        rid = DW.admit(plans, PROJECT, ACTOR, {"id": JOB, "expected_head": None, "resume_command": {"brief": "مصنع"}},
                       model)
        approve(plans, rid)
        return plans, rid

    def test_a_version_approved_in_the_old_form_opens_where_its_plan_draws_it(self):
        """26 Dec 2026, third release's check: every factory and office approved on the live site keeps its
        racks and lines as rects; their approved 3D opens there, and was refused here."""
        for kind in ("factory", "office", "logistics", "retail"):
            with self.subTest(kind=kind):
                plans, rid = self.old_form(plant(kind, basement=False))
                before = S.workspace(plans, PROJECT, ACTOR).get(rid).model_hash
                self.check(gltf(plans, rid), kind)
                self.assertEqual(S.workspace(plans, PROJECT, ACTOR).get(rid).model_hash, before, "the plan is not touched")

    def test_its_draft_is_drawn_as_its_approval(self):
        """One picture before and after the approval (acs_edit_preview.draft_file), of an old form too."""
        for kind in ("factory", "office"):
            with self.subTest(kind=kind):
                plans, rid = self.old_form(plant(kind, basement=False))
                draft = draft_file(S.workspace(plans, PROJECT, ACTOR).get(rid))
                approved = gltf(plans, rid)
                self.assertIn("acs_plan_draft", draft.pop("extras"))
                approved.pop("extras")
                self.assertEqual(draft, approved)

    def test_values_the_free_completion_refuses_still_open(self):
        for bad in ({"rows": 40, "depth": 1.1, "aisle": 3.0}, {"levels": 11}, {"levels": 0}, {"dir": "y"}, {"aisle": 0},
                    {"w": 400.0}, {"rows": "2"}):
            model = plant("factory", basement=False)
            hall = next(r for f in model["floors"].values() for r in f["rooms"] if r["id"] == "hall")
            hall["racks"][0].update(bad)
            with self.subTest(bad=bad):
                plans, rid = self.old_form(model)
                nodes = [n["name"] for n in gltf(plans, rid)["nodes"] if "|hall|rack" in n.get("name", "")]
                self.assertTrue(nodes, "the rack is drawn, not removed")

    def test_a_warehouse_is_refused_as_before_until_completed(self):
        plans, rid = self.old_form(plant("warehouse", basement=False))
        with self.assertRaises(PlanError) as refused:
            gltf(plans, rid)
        self.assertEqual(refused.exception.code, "DOWNSTREAM_GEOMETRY_NOT_SPECIFIED")

    def test_a_rack_that_does_not_fit_is_corrected_by_the_free_completion(self):
        """A warehouse's rack of nine stated rows was refused as invalid, and the completion took the rack away."""
        model = D.normalise_building(plant("warehouse", basement=False))
        hall = next(r for f in model["floors"].values() for r in f["rooms"] if r["id"] == "hall")
        rack = hall["racks"][0]
        rack.update(rows=9, depth=1.1, aisle=3.0)
        plans, rid = self.old_form(model)
        with self.assertRaises(PlanError) as refused:
            gltf(plans, rid)
        self.assertEqual(refused.exception.code, "DOWNSTREAM_GEOMETRY_INVALID")
        result = S.complete_openings(plans, PROJECT, ACTOR, {"action": "complete_openings", "expected_head": rid})
        self.assertFalse(any(result["completed_3d"]["removed"].values()))
        done = S.workspace(plans, PROJECT, ACTOR).get(result["head"]).model
        self.assertIn("عدد صفوف الرفوف المذكور في", " ".join(done["meta"]["assumptions"]))
        approve(plans, result["head"])
        self.check(gltf(plans, result["head"]), "warehouse")

    def test_a_version_saved_in_the_old_form_is_completed_in_place(self):
        """«إكمال قيم المجسّم», free, once: the values are then the version's own, and said."""
        plans, rid = self.old_form(plant("factory", basement=False))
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
