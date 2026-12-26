"""acs_dwelling_zoning: guests at the door, the family's rooms private, and no
storey the owner did not ask for (owner 2026-12-06).

The owner's brief «عمارة سكنية من ٣ أدوار على أرض ٢٠×٢٥ متر، في كل دور شقتان، مع
درج مركزي وحوش خلفي.» came back as two mirrored flats a floor laid along a
1.20 x 10.80 m corridor: the majlis at the front, a bedroom behind it sharing its
wall, the kitchen, then the master bedroom and the living room; the guest WC in
the core halfway down the corridor; one bathroom, no en-suite; and a parking
basement no one asked for. «بالعقل كيف المجلس جنبه غرفة نوم والحمام حق الضيوف
بعيد جدا سيء التصميم». Synthetic buildings in the ACS schema; no network, no
provider call, nothing drawn."""
from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import acs_dwelling_zoning as Z  # noqa: E402
import acs_storey_names as S  # noqa: E402
import acs_agent_designer as D  # noqa: E402

OWNER_BRIEF = "عمارة سكنية من ٣ أدوار على أرض ٢٠×٢٥ متر، في كل دور شقتان، مع درج مركزي وحوش خلفي."
PLOT_W = 20.0


def door(edge, offset, width=0.9):
    return {"edge": edge, "offset": offset, "width": width, "height": 2.1}


def window(edge, offset, width=1.2):
    return {"edge": edge, "offset": offset, "width": width, "height": 1.4, "sill": 0.9}


def room(rid, name, role, rect, doors=(), windows=(), **extra):
    return dict({"id": rid, "name": name, "role": role, "rect": list(rect),
                 "doors": [dict(d, id="%s_d%d" % (rid, i)) for i, d in enumerate(doors)],
                 "windows": [dict(w, id="%s_w%d" % (rid, i)) for i, w in enumerate(windows)]}, **extra)


def mirror(rooms, unit):
    """The east flat: the west one mirrored about the plot's centre line."""
    flip = {"E": "W", "W": "E", "N": "N", "S": "S"}
    out = []
    for r in rooms:
        x, z, w, d = r["rect"]
        twin = copy.deepcopy(r)
        twin["id"] = r["id"].replace("_w_", "_e_")
        twin["rect"] = [round(PLOT_W - x - w, 4), z, w, d]
        twin["unit_id"] = unit
        for item in twin["doors"] + twin["windows"]:
            item["id"] = item["id"].replace("_w_", "_e_")
            if item["edge"] in ("N", "S"):
                item["offset"] = round(w - item["offset"], 4)
            item["edge"] = flip[item["edge"]]
        out.append(twin)
    return out


def flat_rooms(make_west):
    west = make_west()
    for r in west:
        r["unit_id"] = "flat_w"
    return west + mirror(west, "flat_e")


def building(core, flat, storeys=3, basement=False, prefix="level"):
    """Ground floor + a typical floor template for the floors above, two flats a
    floor, an optional parking basement B1 and a roof holding only the stair head."""
    ground = core(entrance=True) + flat_rooms(flat)
    typical = core(entrance=False) + flat_rooms(flat)
    levels = [{"id": "L0", "index": 0, "name": "الدور الأرضي", "template": "level_0",
               "elevation": 1.5 if basement else 0.0}]
    levels += [{"id": "L%d" % i, "index": i, "name": "الدور %d" % i, "template": "typical"}
               for i in range(1, storeys)]
    floors = {"level_0": {"rooms": ground}, "typical": {"rooms": typical},
              "roof": {"rooms": [room("roof_stair", "بيت الدرج", "stairs", core(False)[1]["rect"], core_id="core_1")]}}
    if basement:
        levels.insert(0, {"id": "B1", "index": -1, "name": "القبو", "template": "basement", "elevation": -2.3,
                          "kind": "basement"})
        floors["basement"] = {"rooms": [
            room("b_parking", "مواقف السيارات", "parking", [2.0, 3.0, 16.0, 11.0], walls="none"),
            room("b_ramp", "منحدر السيارات", "ramp", [2.0, 14.0, 4.0, 5.0]),
            room("b_pump", "غرفة المضخات", "pump_room", [6.0, 14.0, 3.0, 3.0], [door("N", 1.5)]),
            room("b_store", "مستودع", "storage", [9.0, 14.0, 3.0, 3.0], [door("N", 1.5)]),
        ]}
    levels.append({"id": "R", "index": storeys, "name": "السطح", "template": "roof", "kind": "roof"})
    return {"meta": {"type": "residential apartments", "assumptions": []}, "site": {"w": PLOT_W, "d": 25.0},
            "floor_height": 3.2, "wall_h": 3.0, "wall_t": 0.2, "levels": levels, "floors": floors}


# ── the owner's V1 (sizes are clear; rects run on the wall centrelines, +0.2) ─
def owner_core(entrance=True):
    lobby_doors = [door("S", 2.4)] + ([door("N", 2.4, 1.2)] if entrance else [])
    return [room("core_lobby", "بهو الدرج", "lobby", [7.6, 3.0, 4.8, 2.0], lobby_doors),
            room("core_stair", "الدرج", "stairs", [8.6, 5.0, 2.8, 4.0], [door("N", 1.4, 1.0)], core_id="core_1"),
            room("core_shaft_w", "مجرى خدمات", "shaft", [7.6, 5.0, 1.0, 4.0]),
            room("core_shaft_e", "مجرى خدمات", "shaft", [11.4, 5.0, 1.0, 4.0])]


def owner_flat():
    return [
        room("f_w_corridor", "ممر الشقة", "corridor", [6.2, 3.0, 1.4, 11.0], [door("E", 1.0)]),   # 1.20 x 10.80
        room("f_w_majlis", "مجلس", "majlis", [2.0, 3.0, 4.2, 4.6], [door("E", 0.7)],
             [window("N", 2.1), window("W", 2.3)]),                                             # 4.00 x 4.40
        room("f_w_bed", "غرفة نوم", "bedroom", [2.0, 7.6, 4.2, 3.2], [door("E", 1.6)], [window("W", 1.6)]),
        room("f_w_kitchen", "مطبخ", "kitchen", [2.0, 10.8, 4.2, 3.2], [door("E", 1.6)], [window("W", 1.6)]),
        room("f_w_guest_wc", "دورة مياه الضيوف", "bathroom", [7.6, 9.0, 2.4, 1.8], [door("W", 0.9, 0.8)]),
        room("f_w_bath", "حمام", "bathroom", [7.6, 10.8, 2.4, 3.2], [door("W", 1.6, 0.8)]),
        room("f_w_master", "غرفة النوم الرئيسية", "bedroom", [2.0, 14.0, 3.8, 5.0], [door("E", 2.5)],
             [window("W", 2.5), window("S", 1.9)]),                                             # 3.60 x 4.80
        room("f_w_living", "صالة المعيشة", "living", [5.8, 14.0, 4.2, 5.0], [door("N", 1.1)],
             [window("S", 2.1, 1.8)]),                                                          # 4.00 x 4.80
    ]


# ── a well zoned flat: guests at the door, a private wing behind the living room
def good_core(entrance=True):
    lobby_doors = [door("S", 1.2, 1.0)] + ([door("N", 1.2, 1.2)] if entrance else [])
    return [room("core_lobby", "بهو الدرج", "lobby", [8.8, 3.0, 2.4, 3.6], lobby_doors),
            room("core_stair", "الدرج", "stairs", [8.8, 6.6, 2.4, 5.4], [door("N", 1.2, 1.0)], core_id="core_1")]


def good_flat():
    return [
        room("f_w_guest_wc", "دورة مياه الضيوف", "bathroom", [6.0, 3.0, 2.8, 1.8], [door("S", 1.4, 0.8)],
             [window("N", 1.4, 0.6)]),
        room("f_w_entry", "مدخل الشقة", "entrance", [6.0, 4.8, 2.8, 2.8], [door("E", 0.9), door("S", 1.4)]),
        room("f_w_majlis", "مجلس", "majlis", [2.0, 3.0, 4.0, 4.6], [door("E", 2.8)],
             [window("N", 2.0), window("W", 2.3)]),
        room("f_w_living", "صالة المعيشة", "living", [2.0, 7.6, 6.8, 4.4], [], [window("W", 2.2, 1.8)]),
        room("f_w_kitchen", "مطبخ", "kitchen", [2.0, 12.0, 3.0, 3.0], [door("N", 1.5)], [window("W", 1.5)]),
        room("f_w_corridor", "ممر غرف النوم", "corridor", [5.0, 12.0, 1.2, 6.4], [door("N", 0.6)]),
        room("f_w_bath", "حمام", "bathroom", [6.2, 12.0, 2.4, 2.6], [door("W", 1.3, 0.8)]),
        room("f_w_shaft", "مجرى خدمات", "shaft", [8.6, 12.0, 1.4, 2.6]),
        room("f_w_linen", "خزانة", "storage", [6.2, 14.6, 1.2, 2.8], [door("W", 1.4, 0.8)]),
        room("f_w_ensuite", "حمام غرفة النوم الرئيسية", "bathroom", [7.4, 14.6, 2.6, 2.8], [door("S", 1.3, 0.8)]),
        room("f_w_bed2", "غرفة نوم ٢", "bedroom", [2.0, 15.0, 3.0, 3.4], [door("E", 1.0)], [window("W", 1.7)]),
        room("f_w_bed3", "غرفة نوم ٣", "bedroom", [2.0, 18.4, 4.2, 3.6], [door("N", 3.6)],
             [window("W", 1.8), window("S", 2.1)]),
        room("f_w_master", "غرفة النوم الرئيسية", "bedroom", [6.2, 17.4, 3.8, 4.6], [door("W", 0.55)],
             [window("S", 1.9, 1.6)]),
    ]


def owner_building(**kw):
    return building(owner_core, owner_flat, basement=True, **kw)


def good_building(**kw):
    return building(good_core, good_flat, **kw)


def codes(findings):
    return sorted({f["code"] for f in findings})


def flat(text):
    """The text with its line breaks and indents read as single spaces."""
    return " ".join(text.split())


class TheOwnersFlat(unittest.TestCase):
    def setUp(self):
        self.blocking, self.advisory = Z.check(owner_building(), OWNER_BRIEF)

    def test_the_guest_wc_is_too_far_from_the_majlis(self):
        far = [f for f in self.blocking if f["code"] == "GUEST_WC_FAR"]
        # Two flats on the ground floor and two on the typical floor.
        self.assertEqual(sorted((f["template"], f["unit_id"]) for f in far),
                         [("level_0", "flat_e"), ("level_0", "flat_w"), ("typical", "flat_e"), ("typical", "flat_w")])
        west = next(f for f in far if f["template"] == "typical" and f["unit_id"] == "flat_w")
        self.assertEqual(west["rooms"], ["f_w_majlis", "f_w_guest_wc"])
        self.assertEqual(west["measure"], "walk", "measured along the corridor, door to door")
        self.assertAlmostEqual(west["distance_m"], 6.36, places=2)
        self.assertGreater(west["distance_m"], Z.GUEST_WC_MAX_M)
        self.assertEqual(west["levels"], ["L1", "L2"])
        self.assertIn("دورة مياه الضيوف «دورة مياه الضيوف» تبعد نحو 6.4 م عن باب المجلس «مجلس»", west["ar"])
        self.assertTrue(west["ar"].startswith("الدور الأول والدور الثاني، الشقة «flat_w»: "))

    def test_the_bedroom_beside_the_majlis_is_said(self):
        wall = [f for f in self.advisory if f["code"] == "BEDROOM_WALL_MAJLIS"]
        self.assertEqual(len(wall), 4)
        self.assertEqual(wall[0]["rooms"], ["f_w_bed", "f_w_majlis"])
        self.assertAlmostEqual(wall[0]["shared_m"], 4.2)
        # Its door opens onto the corridor the majlis opens off: in the guests' way.
        zone = [f for f in self.blocking if f["code"] == "BEDROOM_IN_GUEST_ZONE"]
        self.assertEqual({tuple(f["rooms"]) for f in zone}, {("f_w_bed", "f_w_corridor"), ("f_e_bed", "f_e_corridor")})
        self.assertNotIn("f_w_master", [f["rooms"][0] for f in zone], "the master opens off the living room")

    def test_no_en_suite_one_bathroom_and_a_long_corridor(self):
        found = codes(self.advisory)
        for code in ("MASTER_NO_ENSUITE", "SINGLE_BATHROOM", "LONG_CORRIDOR", "BEDROOM_WALL_MAJLIS"):
            self.assertIn(code, found)
        one = next(f for f in self.advisory if f["code"] == "SINGLE_BATHROOM")
        self.assertIn("ولها حمام واحد فقط عدا دورة مياه الضيوف", one["ar"])
        bare = owner_building()
        for floor in bare["floors"].values():
            floor["rooms"] = [r for r in floor["rooms"] if r["role"] != "bathroom" or Z.is_guest_named(r)]
        none = next(f for f in Z.check(bare, OWNER_BRIEF)[1] if f["code"] == "SINGLE_BATHROOM")
        self.assertIn("ولا حمام لها عدا دورة مياه الضيوف", none["ar"])
        # 26 Dec 2026: a guest WC is named only where one is drawn.
        for floor in bare["floors"].values():
            floor["rooms"] = [r for r in floor["rooms"] if not Z.is_bath(r)]
        none = next(f for f in Z.check(bare, OWNER_BRIEF)[1] if f["code"] == "SINGLE_BATHROOM")
        self.assertIn("ولا حمام لها. اجعل لغرفة النوم الرئيسية حمامًا خاصًا", none["ar"])
        self.assertNotIn("الضيوف", none["ar"])
        master = [f for f in self.advisory if f["code"] == "MASTER_NO_ENSUITE"]
        self.assertEqual(sorted(f["rooms"][0] for f in master), ["f_e_master", "f_e_master", "f_w_master", "f_w_master"])
        corridor = next(f for f in self.advisory if f["code"] == "LONG_CORRIDOR")
        self.assertAlmostEqual(corridor["length_m"], 10.8)

    def test_the_basement_was_not_asked_for(self):
        [basement] = [f for f in self.blocking if f["code"] == "UNASKED_BASEMENT"]
        self.assertEqual(basement["levels"], ["B1"])
        self.assertEqual(basement["rooms"], ["b_parking", "b_ramp", "b_pump", "b_store"])
        self.assertIn("قبو", basement["ar"])
        # FB-04 round 5 (F8): «ar» reaches the owner (review_findings, «التفاصيل»): it speaks to him
        # in the second person; the designer's protocol words stay in «designer», read by him alone.
        self.assertIn("لم تطلبه في وصفك", basement["ar"])
        self.assertNotIn("المالك", basement["ar"])
        self.assertNotIn("الوصف يذكر", basement["ar"])
        self.assertIn("لم يطلبه الوصف", basement["designer"])
        self.assertIn("«قرار للمالك:»", basement["designer"])
        self.assertNotIn("UNASKED_STOREY", codes(self.blocking), "three storeys above ground, as asked")

    def test_every_finding_says_it_in_arabic_with_its_rooms(self):
        for f in self.blocking + self.advisory:
            self.assertIsInstance(f["ar"], str)
            self.assertRegex(f["ar"], "[؀-ۿ]")
            self.assertIsInstance(f["rooms"], list)
            self.assertIs(f["blocking"], f in self.blocking)
        self.assertEqual(codes(self.blocking), ["BEDROOM_IN_GUEST_ZONE", "GUEST_WC_FAR", "UNASKED_BASEMENT"])

    def test_flats_without_unit_ids_are_read_floor_by_floor(self):
        b = owner_building()
        for floor in b["floors"].values():
            for r in floor["rooms"]:
                r.pop("unit_id", None)
        blocking, advisory = Z.check(b, OWNER_BRIEF)
        self.assertEqual(codes(blocking), ["BEDROOM_IN_GUEST_ZONE", "GUEST_WC_FAR", "UNASKED_BASEMENT"])
        far = [f for f in blocking if f["code"] == "GUEST_WC_FAR"]
        self.assertEqual(len(far), 4, "each majlis against its own flat's guest WC")
        self.assertTrue({"BEDROOM_WALL_MAJLIS", "MASTER_NO_ENSUITE", "LONG_CORRIDOR"} <= set(codes(advisory)))
        self.assertNotIn("unit_id", far[0])


class AWellZonedFlat(unittest.TestCase):
    def test_guests_at_the_door_and_a_private_wing_pass(self):
        blocking, advisory = Z.check(good_building(), "عمارة سكنية من ٣ أدوار، في كل دور شقتان")
        self.assertEqual(blocking, [])
        self.assertEqual(advisory, [])

    def test_it_passes_without_a_brief_too(self):
        self.assertEqual(Z.check(good_building()), ([], []))

    def test_the_guest_wc_is_a_few_steps_from_the_majlis(self):
        b = good_building()
        rooms = b["floors"]["typical"]["rooms"]
        rooms[[r["id"] for r in rooms].index("f_w_guest_wc")]["name"] = "دورة مياه"
        # Not named for guests: the bathroom nearest the flat's door stands for it.
        self.assertEqual(Z.check(b)[0], [])
        b2 = good_building()
        wc = next(r for r in b2["floors"]["typical"]["rooms"] if r["id"] == "f_w_guest_wc")
        b2["floors"]["typical"]["rooms"].remove(wc)
        blocking, _ = Z.check(b2)
        # Without it the nearest bathroom is the family one across the living room:
        # not reachable through the entry, it is measured in a straight line.
        [far] = [f for f in blocking if f["code"] == "GUEST_WC_FAR"]
        self.assertEqual(far["rooms"], ["f_w_majlis", "f_w_bath"])
        self.assertEqual(far["measure"], "straight")

    def test_a_bedroom_door_into_the_entry_or_the_majlis_blocks(self):
        b = good_building()
        rooms = b["floors"]["typical"]["rooms"]
        # The guest WC's place by the flat's door given to a bedroom: it opens into the guests' entry.
        wc = next(r for r in rooms if r["id"] == "f_w_guest_wc")
        wc.update(id="f_w_bed4", name="غرفة نوم ٤", role="bedroom")
        [into] = [f for f in Z.check(b)[0] if f["code"] == "BEDROOM_IN_GUEST_ZONE"]
        self.assertEqual((into["rooms"], into["unit_id"]), (["f_w_bed4", "f_w_entry"], "flat_w"))
        self.assertIn("يفتح على «مدخل الشقة»، وعليه يفتح المجلس «مجلس» أيضًا", into["ar"])
        # A bedroom north of the majlis with a door into it.
        b = good_building()
        rooms = b["floors"]["typical"]["rooms"]
        next(r for r in rooms if r["id"] == "f_w_majlis")["doors"].append(dict(door("N", 2.0), id="m_n"))
        rooms.append(room("f_w_bed4", "غرفة نوم ٤", "bedroom", [2.0, 1.0, 4.0, 2.0], [door("S", 2.0)], unit_id="flat_w"))
        [into] = [f for f in Z.check(b)[0] if f["code"] == "BEDROOM_IN_GUEST_ZONE"]
        self.assertEqual(into["rooms"], ["f_w_bed4", "f_w_majlis"])
        self.assertIn("يفتح على المجلس «مجلس»", into["ar"])
        # Sharing the majlis's wall is said too, as advice.
        self.assertIn("BEDROOM_WALL_MAJLIS", codes(Z.check(b)[1]))

    def test_a_maids_room_and_a_guest_bedroom_are_not_family_bedrooms(self):
        for name, role in (("غرفة الخادمة", "maid_room"), ("غرفة نوم الضيوف", "bedroom")):
            self.assertFalse(Z.is_bedroom({"name": name, "role": role}), name)
        self.assertFalse(Z.is_majlis({"name": "مدخل المجلس", "role": "lobby"}))
        self.assertFalse(Z.is_majlis({"name": "دورة مياه المجلس", "role": "bathroom"}))
        self.assertFalse(Z.is_majlis({"name": "مجلس العائلة", "role": "living"}))
        self.assertTrue(Z.is_majlis({"name": "مجلس الرجال", "role": "living"}))
        self.assertFalse(Z.is_bath({"name": "حمام السباحة", "role": "pool"}))


def one_flat(*rooms):
    """One flat on one floor, without unit_ids: the floor is read as one dwelling."""
    return {"meta": {"type": "residential apartments"}, "wall_t": 0.2, "floor_height": 3.2,
            "levels": [{"id": "L0", "index": 0, "name": "الدور الأرضي", "template": "t"}],
            "floors": {"t": {"rooms": list(rooms)}}}


class TheLivingRoomAndTheMaster(unittest.TestCase):
    """Round 5 (2026-12-07): a flat's «صالة» of 4.0 x 4.4 m clear (17.6 m2) beside a
    master bedroom of 5.1 x 3.7 m clear (18.9 m2); nothing said it."""

    BED2 = room("bed2", "غرفة نوم 2", "bedroom", [0, 4.6, 3.2, 3.9], [door("E", 1.0)])

    def living(self, b):
        return [f for f in Z.check(b)[1] if f["code"] == "LIVING_SMALLER_THAN_MASTER"]

    def test_a_living_room_smaller_than_the_master_is_said(self):
        b = one_flat(room("living", "صالة الشقة", "living", [0, 0, 4.2, 4.6], [door("S", 1.0)]),
                     room("master", "غرفة النوم الرئيسية", "bedroom", [4.2, 0, 5.3, 3.9], [door("W", 1.0)]),
                     self.BED2)
        [found] = self.living(b)
        self.assertIs(found["blocking"], False, "advice, never blocking")
        self.assertEqual(found["rooms"], ["living", "master"])
        self.assertEqual((found["living_m2"], found["master_m2"]), (17.6, 18.87), "clear of 0.2 m walls")
        self.assertIn("صالة العائلة «صالة الشقة» صافيها نحو 17.6 م²", found["ar"])
        self.assertIn("غرفة النوم الرئيسية «غرفة النوم الرئيسية» (نحو 18.9 م²)", found["ar"])
        self.assertNotRegex(found["ar"], "[A-Za-z_]", "plain Arabic")
        self.assertEqual(Z.check(b)[0], [])
        # Larger than the master: nothing to say.
        b["floors"]["t"]["rooms"][0]["rect"] = [0, 0, 4.8, 4.6]
        self.assertEqual(self.living(b), [])

    def test_the_master_is_the_largest_bedroom_when_none_is_named(self):
        b = one_flat(room("living", "المعيشة", "room", [0, 0, 4.2, 4.6]),
                     room("bed1", "غرفة نوم 1", "bedroom", [4.2, 0, 5.3, 3.9], [door("W", 1.0)]),
                     self.BED2)
        [found] = self.living(b)
        self.assertEqual(found["rooms"], ["living", "bed1"], "a living room by its name alone")

    def test_the_majlis_and_the_dining_room_are_not_the_living_room(self):
        b = one_flat(room("majlis", "مجلس", "majlis", [0, 8.5, 6.2, 5.2]),
                     room("dining", "صالة الطعام", "room", [6.2, 8.5, 5.2, 5.2]),
                     room("living", "صالة العائلة", "family", [0, 0, 4.2, 4.6]),
                     room("master", "غرفة النوم الرئيسية", "bedroom", [4.2, 0, 5.3, 3.9]), self.BED2)
        [found] = self.living(b)
        self.assertEqual(found["rooms"], ["living", "master"])
        for r in ({"name": "صالة الطعام", "role": "room"}, {"name": "مجلس", "role": "majlis"},
                  {"name": "صالة المدخل", "role": "hall"}, {"name": "صالة الاستقبال", "role": "room"}):
            self.assertFalse(Z.is_living(r), r["name"])
        self.assertTrue(Z.is_living({"name": "صالة", "role": "living"}))
        # No living room at all: nothing to compare.
        rooms = b["floors"]["t"]["rooms"]
        del rooms[2]
        self.assertEqual(self.living(b), [])

    def test_the_designer_is_told(self):
        system = flat(D.SYSTEM)
        self.assertIn("The family living area is never smaller than the master bedroom", system)


class TheDesignersEarlierVillas(unittest.TestCase):
    """The pilot and kit villas: a men's and a women's majlis, each with its own WC
    («دورة مياه الرجال», «دورة مياه النساء») off its own vestibule or the entrance."""

    def test_each_majlis_is_measured_to_its_own_wc_and_villa_corridors_are_not(self):
        fixtures = ROOT / "tests" / "remediation" / "fixtures" / "designer"
        kit = json.loads((fixtures / "villa_kit.building").read_bytes())
        pilot = json.loads((fixtures / "villa_pilot.building").read_bytes())
        self.assertEqual(Z.check(kit), ([], []))
        self.assertEqual(Z.check(kit, "فيلا دورين"), ([], []))
        self.assertEqual(Z.check(pilot), ([], []))
        self.assertEqual(Z.check(pilot, "فيلا دورين وملحق علوي"), ([], []))
        [annex] = Z.check(pilot, "فيلا دورين")[0]   # its third level, «الملحق العلوي», holds rooms
        self.assertEqual((annex["code"], annex["kind"], annex["levels"]), ("UNASKED_STOREY", "roof_annex", ["L2"]))
        self.assertTrue(Z.is_guest_named({"name": "دورة مياه النساء", "role": "bathroom"}))
        self.assertTrue(Z.is_guest_named({"name": "دورة مياه المجلس", "role": "toilet"}))
        self.assertFalse(Z.is_guest_named({"name": "حمام", "role": "bathroom"}))


class StoreysTheOwnerDidNotAskFor(unittest.TestCase):
    def test_a_basement_is_blocking_unless_the_brief_asks_for_one(self):
        b = building(good_core, good_flat, basement=True)
        for brief in ("عمارة سكنية من ٣ أدوار، بدون قبو", "عمارة سكنية من ٣ أدوار، في كل دور شقتان",
                      "ما طلبت قبو؛ عمارة ٣ أدوار", "a 3-storey block of flats, no basement"):
            with self.subTest(brief=brief):
                self.assertEqual(codes(Z.check(b, brief)[0]), ["UNASKED_BASEMENT"])
        for brief in ("عمارة سكنية من ٣ أدوار مع قبو للمواقف", "3 floors with a basement car park",
                      "عمارة ٣ أدوار وسرداب"):
            with self.subTest(brief=brief):
                self.assertEqual(Z.check(b, brief), ([], []))
        self.assertEqual(Z.check(b), ([], []), "without the brief nothing is said of the storeys")

    def test_a_basement_is_read_from_its_level(self):
        for level in ({"id": "B1", "index": -1}, {"id": "P", "index": 0, "kind": "basement"},
                      {"id": "x", "index": 0, "name": "القبو"}, {"id": "x", "index": 0, "elevation": -3.0}):
            self.assertEqual(Z.level_kind({}, dict(level, template="t")), "basement", level)
        drawn = {"floors": {"t": {"rooms": [room("r", "صالة", "living", [0, 0, 4, 4])]}, "r": {"rooms": []}}}
        self.assertEqual(Z.level_kind(drawn, {"id": "L0", "index": 0, "elevation": 1.5, "template": "t"}), "storey")
        # A roof is no storey, whether or not its level says kind "roof"; nor is a level with nothing drawn.
        for level in ({"id": "R", "index": 3, "template": "r"}, {"id": "L3", "index": 3, "name": "السطح", "template": "r"},
                      {"id": "L3", "index": 3, "template": "r"}):
            self.assertIsNone(Z.level_kind(drawn, level), level)
        self.assertEqual(Z.level_kind(drawn, {"id": "L3", "index": 3, "name": "السطح", "template": "t"}), "roof_annex",
                         "a living room on the roof is an annex")

    def test_an_extra_storey_is_blocking(self):
        b = good_building(storeys=4)
        [extra] = Z.check(b, OWNER_BRIEF)[0]
        self.assertEqual((extra["code"], extra["kind"], extra["levels"]), ("UNASKED_STOREY", "extra", ["L3"]))
        # FB-04 round 5 (F8): to the owner in the second person; the designer's words in «designer».
        self.assertIn("رُسم في التصميم 4 أدوار فوق الأرض، وكتبتَ في وصفك 3 أدوار. إن قصدتَ 3 أدوار فوق الدور الأرضي", extra["ar"])
        self.assertIn("رُسم 4 أدوار فوق الأرض والوصف يذكر 3", extra["designer"])
        self.assertEqual(Z.check(b, "عمارة سكنية من ٤ أدوار")[0], [])
        for level in b["levels"]:
            level.pop("kind", None)   # the roof read by its name and its stair head alone
        self.assertEqual(Z.check(b, "عمارة سكنية من ٤ أدوار")[0], [])

    def test_a_roof_annex_with_rooms_is_a_storey(self):
        b = good_building()
        b["floors"]["roof"]["rooms"].append(room("roof_bed", "غرفة نوم", "bedroom", [2.0, 3.0, 4.0, 4.0]))
        [annex] = Z.check(b, OWNER_BRIEF)[0]
        self.assertEqual((annex["code"], annex["kind"]), ("UNASKED_STOREY", "roof_annex"))
        self.assertEqual(Z.check(b, OWNER_BRIEF + " مع ملحق علوي")[0], [])

    def test_the_stated_storey_count(self):
        cases = {"عمارة سكنية من ٣ أدوار": 3, "ثلاثة أدوار": 3, "فيلا دورين": 2, "بيت دور واحد": 1,
                 "أرضي + دورين": 3, "أرضي و٣ أدوار": 4, "عدد الأدوار: 4": 4, "G+2": 3, "a 3-storey house": 3,
                 "two floors": 2, "في كل دور شقتان": None, "٣ أدوار والدور الثالث ملحق": None,
                 "٣ أدوار أو ٤ أدوار": None, "": None}
        for brief, n in cases.items():
            self.assertEqual(Z.stated_storeys(brief), n, brief)


    def test_one_storey_more_than_he_wrote_is_told_with_both_meanings(self):
        """«محلات في الدور الأرضي وفوقها 3 أدوار شقق»: the fourth storey was «لم تطلبه … احذفه». Words that spared it
        left a third storey of «فيلا دورين، الكراج تحت، وغرف النوم فوق» untold (26 Dec 2026)."""
        import acs_type_review as TR
        cases = json.loads((Path(__file__).parent / "fixtures/brief_check/storeys_over.json").read_text(encoding="utf-8"))["briefs"]
        built = {n: good_building(storeys=n) for n in range(1, 8)}
        def extra(brief, storeys):
            return [f for f in Z.check(built[storeys], brief)[0] if f["code"] == "UNASKED_STOREY"]
        for brief, _, _, n in cases:
            self.assertEqual(Z.stated_storeys(brief), n, brief)
            if n is None:
                self.assertEqual(extra(brief, 5), [], brief)      # no count of his to compare with
                continue
            self.assertEqual(extra(brief, n), [], brief)
            [note] = extra(brief, n + 1)
            wrote, last = Z._floors_ar(n, True), Z._floors_ar(n + 1)
            self.assertEqual(note["ar"], "رُسم في التصميم %s فوق الأرض، وكتبتَ في وصفك %s. إن قصدتَ %s فوق الدور الأرضي فالتصميم "
                             "كما طلبت. وإن كان العدد للمبنى كله فالدور الزائد (%s) لم تطلبه: احذفه من التصميم، أو اكتب في "
                             "الوصف عدد الأدوار الذي تريده." % (last, wrote, wrote, S.floor_name(n)), brief)
            self.assertIn("إن كان يعدّ الأدوار فوق الدور الأرضي فالتصميم كما طُلب", note["designer"], brief)
            self.assertIn("(L%d) لم يطلبه المالك" % n, note["designer"], brief)
            # Two or more storeys over his number are in neither meaning.
            [note] = extra(brief, n + 2)
            self.assertIn("وكتبتَ في وصفك %s؛ الدور الزائد" % wrote, note["ar"], brief)
            self.assertEqual(note["levels"], ["L%d" % n, "L%d" % (n + 1)], brief)
        # Advice in the review, under a title true of both; his number written as the note asks clears it.
        found = TR.review(built[4], "عمارة سكنية: محلات في الدور الأرضي وفوقها 3 أدوار شقق")
        self.assertNotIn("UNASKED_STOREY", codes(found["blocking"]))
        self.assertIn("UNASKED_STOREY", codes(found["advisory"]))
        self.assertIn("UNASKED_STOREY:'دور زائد على ما كتبته'", (ROOT / "public/app/ui/review-words.mjs").read_text(encoding="utf-8"))
        self.assertEqual(extra("عمارة سكنية من 4 أدوار: محلات في الدور الأرضي وشقق فوقها", 4), [])


class TheCommandLine(unittest.TestCase):
    def test_the_command_writes_the_checks_json_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "building.json").write_text(json.dumps(owner_building(), ensure_ascii=False), encoding="utf-8")
            Path(tmp, "brief.txt").write_text(OWNER_BRIEF, encoding="utf-8")
            # As the sandbox runs it: the script's own folder holds acs_typology_common.
            run = subprocess.run([sys.executable, str(ROOT / "acs_dwelling_zoning.py"), tmp,
                                  "--brief-file", str(Path(tmp, "brief.txt"))], capture_output=True, text=True, cwd=tmp)
            self.assertEqual(run.returncode, 1, run.stderr[-600:])
            entry = json.loads(run.stdout)
            self.assertEqual((entry["module"], entry["function"]), ("acs_dwelling_zoning", "check"))
            self.assertIn("UNASKED_BASEMENT", codes(entry["blocking"]))
            Path(tmp, "building.json").write_text(json.dumps(good_building(), ensure_ascii=False), encoding="utf-8")
            run = subprocess.run([sys.executable, str(ROOT / "acs_dwelling_zoning.py"), tmp],
                                 capture_output=True, text=True, cwd=tmp)
            self.assertEqual((run.returncode, json.loads(run.stdout)["blocking"]), (0, []), run.stderr[-600:])



class TheDesignerIsToldAndChecked(unittest.TestCase):
    def test_both_prompts_carry_the_zoning_rules_and_the_storey_rule(self):
        for prompt in (flat(D.system_prompt(kit=False)), flat(D.system_prompt(kit=True))):
            for words in ("The guest zone sits at the dwelling's door", "within about 5 m of the dwelling's door",
                          "A guest never walks past bedrooms or through the family living area",
                          "No bedroom door opens into the majlis or the guest lobby",
                          "say why in meta.assumptions", "on an exterior wall",
                          "The master bedroom has an en-suite bathroom",
                          "assume 3 bedrooms for a Saudi family flat", "A long corridor that only lines rooms up",
                          "on every dwelling acs_dwelling_zoning.check(building, brief)",
                          "Each advisory finding of acs_dwelling_zoning is fixed in the design or explained",
                          "Draw exactly the storeys the brief states",
                          "«٣ أدوار» means the ground, first and second floors",
                          "Never add a basement, mezzanine, roof annex or extra storey",
                          "starting «قرار للمالك:»", "a parking basement, a pilotis ground floor",
                          "what each changes and the stall count each gives",
                          "1.5 stalls per flat (MOMAH 2024", "place the stalls that fit at grade",
                          "never a reason to add a storey",
                          "never label an assumed value as municipal practice"):
                self.assertIn(words, prompt)
            self.assertNotIn("apartment_parking); take setbacks", prompt,
                             "parking is no longer an order to reach the count at any cost")

    def test_the_rubric_has_the_zoning_criterion_and_the_storey_rule(self):
        rubric = flat(D.RUBRIC)
        self.assertIn("\n12. Every dwelling is zoned", D.RUBRIC)
        for words in ("no bedroom door opens into the majlis or the guest lobby",
                      "the guest WC opens off that same entry or lobby beside the majlis",
                      "a guest passes no bedroom door and crosses no family living area",
                      "the master bedroom has an en-suite and another bathroom serves the other bedrooms",
                      "acs_dwelling_zoning.check(building, brief) returns no blocking finding",
                      "exactly the storeys the brief states («٣ أدوار» is the ground, first and second floors)",
                      "no basement, mezzanine, roof annex or extra storey the brief does not ask for",
                      "acs_dwelling_zoning for a dwelling"):
            self.assertIn(words, rubric)
        numbers = [int(n) for n in __import__("re").findall(r"^(\d+)\. ", D._rubric({"mode": "preserve"}), 8)]
        self.assertEqual(numbers, list(range(1, 16)), "the owner's-drawing criterion follows the light-well one as 15")

    def test_the_module_goes_into_the_sandbox_and_the_image(self):
        self.assertIn("acs_dwelling_zoning.py", D.CHECK_FILES)
        self.assertIn("acs_dwelling_zoning", D.CHECKS_README)
        self.assertIn("acs_dwelling_zoning", D.checks_readme(kit=True))
        self.assertIn("acs_dwelling_zoning.py", dict(D.check_bundle(True)))
        docker = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("COPY acs_dwelling_zoning.py ./", docker)

    def test_the_owner_reads_the_failed_criterion_in_arabic(self):
        import acs_designer_workspace as DW
        self.assertEqual(DW.grader_reasons([{"result": "failed", "explanation": "12. FAIL: guest WC far"}]),
                         [DW.RUBRIC_AR[12]])
        self.assertIn("الضيوف", DW.RUBRIC_AR[12])
        self.assertEqual(DW.grader_reasons([{"result": "failed", "explanation": "15. FAIL: plan"}]),
                         [DW.RUBRIC_AR[15]], "the owner's-drawing criterion is not read as the zoning one")

    def test_the_owner_reads_the_check_by_its_arabic_name(self):
        import acs_plan_bridge as B
        self.assertEqual(B.module_word("acs_dwelling_zoning"), "فحص تقسيم المسكن")
        page = (ROOT / "public" / "app" / "ui" / "connected-workspace.mjs").read_text(encoding="utf-8")
        self.assertIn("acs_dwelling_zoning:'فحص تقسيم المسكن'", page, "the page names it as the server does")


# ── plan B8 (G-20): guests reach the majlis without crossing the family ──────
GUEST_CODES = {"GUEST_PATH_THROUGH_BEDROOM", "GUEST_PATH_THROUGH_FAMILY", "SERVING_PATH_THROUGH_MAJLIS",
               "MUQALLAT_NOT_BY_MAJLIS", "WOMEN_MAJLIS_NO_WC"}


def guest_villa(majlis_to_living=False, majlis_to_muqallat=True, muqallat_to_living=True, guest_wc_in_bedroom=False,
                family_door=True, guest_entry_name="مدخل الضيوف", doors=True):
    """A one-storey villa, the street to the north: the guests' entrance, the men's
    majlis and the مقلط along the front, the family's own entrance beside them; the
    guest WC, the family hall and the kitchen behind; a bedroom and a bath at the back."""
    rooms = [
        room("guest_entry", guest_entry_name, "entrance", [0, 0, 3, 5],
             [door("N", 1.0, 1.1), door("E", 2.0)] + ([] if guest_wc_in_bedroom else [door("S", 1.0, 0.8)])),
        room("majlis", "مجلس الرجال", "majlis", [3, 0, 6, 5],
             ([door("E", 2.0)] if majlis_to_muqallat else []) + ([door("S", 1.0)] if majlis_to_living else [])),
        room("muqallat", "المقلط", "dining", [9, 0, 4, 5], [door("S", 1.5)] if muqallat_to_living else []),
        room("family_entry", "مدخل العائلة", "entrance", [13, 0, 3, 5],
             ([door("N", 1.0, 1.1)] if family_door else []) + [door("S", 1.0)]),
        room("guest_wc", "دورة مياه الضيوف", "bathroom", [0, 5, 3, 2.5],
             [door("S", 1.0, 0.8)] if guest_wc_in_bedroom else []),
        room("bed_side", "غرفة نوم 2", "bedroom", [0, 7.5, 3, 3.5], [door("E", 1.0)]),
        room("living", "صالة العائلة", "living", [3, 5, 10, 5]),
        room("kitchen", "المطبخ", "kitchen", [13, 5, 3, 5], [door("W", 2.0)]),
        room("bed", "غرفة النوم الرئيسية", "bedroom", [3, 10, 4, 4], [door("N", 1.0)]),
        room("bath", "حمام", "bathroom", [7, 10, 3, 4], [door("N", 1.0, 0.8)]),
    ]
    if not doors:
        for r in rooms:
            r["doors"] = []
    return {"meta": {"type": "villa"}, "wall_t": 0.2, "floor_height": 3.2, "site": {"w": 20, "d": 20},
            "levels": [{"id": "L0", "index": 0, "name": "الدور الأرضي", "template": "ground"}],
            "floors": {"ground": {"rooms": rooms}}}


def guest_findings(b):
    blocking, advisory = Z.check(b, "فيلا دور واحد")
    return [f for f in blocking + advisory if f["code"] in GUEST_CODES]


class GuestsReachTheMajlisWithoutCrossingTheFamily(unittest.TestCase):
    """Plan B8: the guests' walk from their own entrance to the majlis, the مقلط and
    the guest WC; the serving walk from the kitchen to the مقلط; the مقلط beside the
    majlis; the women's majlis with a WC of its own."""

    def test_a_villa_zoned_for_guests_passes(self):
        self.assertEqual(guest_findings(guest_villa()), [])

    def test_guests_through_the_family_hall_are_told(self):
        b = guest_villa(majlis_to_living=True, majlis_to_muqallat=False)
        [found] = guest_findings(b)
        self.assertEqual((found["code"], found["blocking"]), ("GUEST_PATH_THROUGH_FAMILY", False))
        self.assertEqual(found["rooms"], ["living", "muqallat"])
        self.assertIn("يصل الضيف من مدخل الضيوف إلى المقلط «المقلط» مرورًا بـ«صالة العائلة»", found["ar"])
        self.assertNotRegex(found["ar"], "[A-Za-z_]", "plain Arabic")

    def test_guests_through_a_bedroom_block(self):
        b = guest_villa(majlis_to_living=True, guest_wc_in_bedroom=True)
        found = guest_findings(b)
        self.assertEqual([(f["code"], f["blocking"]) for f in found], [("GUEST_PATH_THROUGH_BEDROOM", True)])
        self.assertEqual(found[0]["rooms"], ["bed_side", "guest_wc"])
        self.assertIn("دورة مياه الضيوف «دورة مياه الضيوف» مرورًا بغرفة النوم «غرفة نوم 2»", found[0]["ar"])
        self.assertIn(found[0], Z.check(b, "فيلا دور واحد")[0], "it blocks the designer's own check")

    def test_one_front_door_for_all_is_never_judged(self):
        for b in (guest_villa(majlis_to_living=True, majlis_to_muqallat=False, family_door=False),
                  guest_villa(majlis_to_living=True, guest_wc_in_bedroom=True, family_door=False),
                  # No entrance named for guests and no door in the majlis: no guest entrance.
                  guest_villa(majlis_to_living=True, guest_wc_in_bedroom=True, guest_entry_name="المدخل"),
                  # No door drawn: no walk to judge.
                  guest_villa(majlis_to_living=True, guest_wc_in_bedroom=True, doors=False)):
            self.assertEqual([f["code"] for f in guest_findings(b)
                              if f["code"].startswith("GUEST_PATH")], [])

    def test_serving_through_the_majlis_is_told(self):
        b = guest_villa(majlis_to_living=True, muqallat_to_living=False)
        [found] = guest_findings(b)
        self.assertEqual((found["code"], found["blocking"]), ("SERVING_PATH_THROUGH_MAJLIS", False))
        self.assertEqual(found["rooms"], ["kitchen", "muqallat", "majlis"])
        self.assertIn("طريق التقديم من المطبخ «المطبخ» إلى المقلط «المقلط» يمر بالمجلس «مجلس الرجال»", found["ar"])

    def test_the_muqallat_beside_the_majlis(self):
        def plan(muqallat_x):
            return one_flat(room("majlis", "المجلس", "majlis", [0, 0, 5, 4], [door("E", 1.0)]),
                            room("hall", "بهو الضيوف", "lobby", [5, 0, 2, 4], [door("N", 0.5, 1.0)]),
                            room("muqallat", "طعام الضيوف", "dining", [muqallat_x, 0, 4, 4], [door("W", 1.0)]))
        found = [f for f in Z.check(plan(7))[1] if f["code"] in GUEST_CODES]
        self.assertEqual([(f["code"], f["rooms"]) for f in found], [("MUQALLAT_NOT_BY_MAJLIS", ["muqallat", "majlis"])])
        self.assertIn("المقلط «طعام الضيوف» لا يلاصق المجلس «المجلس»", found[0]["ar"])
        # Sharing the majlis's wall (the hall moved behind): beside it.
        b = plan(5)
        b["floors"]["t"]["rooms"][1]["rect"] = [0, 4, 9, 2]
        self.assertEqual([f for f in Z.check(b)[1] if f["code"] in GUEST_CODES], [])
        self.assertTrue(Z.is_muqallat({"name": "المقلط", "role": "dining"}))
        self.assertFalse(Z.is_muqallat({"name": "صالة الطعام", "role": "dining"}), "the family's dining room")

    def test_the_womens_majlis_has_its_own_wc(self):
        def plan(wc_name="دورة مياه الضيوف", wc_door="men", women="مجلس النساء", men=True):
            rooms = [room("women", women, "majlis", [5, 0, 5, 4], [door("N", 1.0)] if wc_door == "lobby" else []),
                     room("hall", "الممر", "corridor", [0, 4, 10, 1.5], [door("N", 1.0), door("N", 6.0)]),
                     room("wc", wc_name, "bathroom", [10, 0, 2, 2.5] if wc_door == "women" else [0, 5.5, 2, 2.5],
                          [door("W", 1.0, 0.8)] if wc_door == "women" else [door("N", 1.0, 0.8)])]
            if men:
                rooms.insert(0, room("men", "مجلس الرجال", "majlis", [0, 0, 5, 4]))
            if wc_door == "lobby":
                rooms.append(room("lobby", "مدخل مجلس النساء", "lobby", [5, -2, 5, 2], [door("E", 0.5, 0.8)]))
                rooms[-2]["rect"], rooms[-2]["doors"] = [10, -2, 2, 2], [door("W", 0.5, 0.8)]
            return one_flat(*rooms)

        def told(b):
            return [f for f in Z.check(b)[1] if f["code"] == "WOMEN_MAJLIS_NO_WC"]
        [found] = told(plan())
        self.assertEqual(found["rooms"], ["women"])
        self.assertIn("مجلس النساء «مجلس النساء» ليس له دورة مياه خاصة", found["ar"])
        self.assertEqual(len(told(plan(women="مجلس الحريم"))), 1, "«الحريم» too")
        self.assertEqual(told(plan(wc_name="دورة مياه النساء")), [], "a WC named for women")
        self.assertEqual(told(plan(wc_door="women")), [], "a WC that opens into the women's majlis")
        self.assertEqual(told(plan(wc_door="lobby")), [], "a WC on the women's own lobby")
        self.assertEqual(told(plan(men=False)), [], "one majlis: the guest WC serves it")
        self.assertEqual(Z.MAJLIS_WORDS["majlis_women"].pattern,
                         json.loads((ROOT / "acs_room_words.json").read_text(encoding="utf-8"))["majlis"][1]["design"],
                         "the brief reader's words, not a second list")

    def test_the_review_holds_the_bedroom_walk_and_tells_the_rest(self):
        import acs_type_review as TR
        result = TR.review(guest_villa(majlis_to_living=True, guest_wc_in_bedroom=True), "فيلا دور واحد")
        self.assertIn("GUEST_PATH_THROUGH_BEDROOM", [f["code"] for f in result["blocking"]])
        drawn = TR.review(guest_villa(majlis_to_living=True, guest_wc_in_bedroom=True), "فيلا دور واحد",
                          transcription=True)
        # D1-89 (FB-01): an uploaded or imported drawing gets the same blocking set as a
        # generated plan; only a version already approved keeps the old downgrade.
        self.assertIn("GUEST_PATH_THROUGH_BEDROOM", [f["code"] for f in drawn["blocking"]], "the owner's drawing")
        kept = TR.review(guest_villa(majlis_to_living=True, guest_wc_in_bedroom=True), "فيلا دور واحد",
                         transcription=True, approved=True)
        self.assertNotIn("GUEST_PATH_THROUGH_BEDROOM", [f["code"] for f in kept["blocking"]], "an approved version")
        told = TR.review(guest_villa(majlis_to_living=True, majlis_to_muqallat=False), "فيلا دور واحد")
        [item] = [f for f in told["advisory"] if f["code"] == "GUEST_PATH_THROUGH_FAMILY"]
        self.assertTrue(item["message"].endswith(TR.SPEC["assumption_ar"]), "an assumed planning rule")
        self.assertEqual([f for f in told["blocking"] if f["code"] in GUEST_CODES], [])


class KitchensNamedApart(unittest.TestCase):
    """Plan B8: «مطبخ رئيسي ومطبخ خدمة» asks for two kitchens though it says no number
    (study corpus villas-16, villas-31, apartments-08)."""

    def kitchens(self, brief):
        import acs_brief_check as BC
        return [(r["expected"], r.get("also")) for r in BC.extract(brief)
                if r["metric"] == "stated_room_count" and r.get("family") == "kitchen"]

    def test_each_kind_of_kitchen_is_one_more(self):
        self.assertEqual(self.kitchens("فيلا فيها مطبخ رئيسي ومطبخ خدمة وغسيل"), [(2, None)])
        self.assertEqual(self.kitchens("فيلا فيها مطبخ مفتوح ومطبخ مغلق"), [(2, None)])
        self.assertEqual(self.kitchens("المطبخ الرئيسي ومطبخ التحضير والمطبخ الخارجي"), [(3, ["outdoor_kitchen"])])
        self.assertEqual(self.kitchens("مطبخ داخلي صغير، ومطبخ خارجي مع مستودع"), [(2, ["outdoor_kitchen"])])
        self.assertEqual(self.kitchens("مطبخ تحضيري ومطبخ التحضير ومطبخ رئيسي"), [(2, None)], "one kind, two spellings")
        for brief in ("فيلا فيها مطبخ مفتوح على الصالة", "المطبخ مفتوح والمطبخ الخارجي بجوار الحوش",
                      "بدون مطبخ خارجي، مطبخ رئيسي", "كل شقة فيها مطبخ رئيسي ومطبخ خدمة"):
            self.assertEqual(self.kitchens(brief), [], brief)
        self.assertEqual(self.kitchens("مطبخين: رئيسي وخارجي"), [(2, None)], "a number said is the count")

    def test_an_outdoor_kitchen_drawn_is_one_of_them(self):
        import acs_brief_check as BC
        brief = "فيلا دور واحد فيها مطبخ داخلي صغير، ومطبخ خارجي"
        rows = BC.extract(brief)

        def model(*kitchens):
            return {"meta": {"type": "villa"}, "levels": [{"id": "L0", "index": 0, "template": "g"}],
                    "floors": {"g": {"rooms": [room("bed", "غرفة نوم", "bedroom", [0, 0, 4, 4])] + [
                        room("k%d" % i, name, role, [4 + 4 * i, 0, 4, 4]) for i, (name, role) in enumerate(kitchens)]}}}

        def told(m):
            return [f for f in BC.check(m, rows, brief)[0] if "المطابخ" in f.get("message", "")]
        self.assertEqual(told(model(("المطبخ", "kitchen"), ("المطبخ الخارجي", "outdoor_kitchen"))), [])
        [short] = told(model(("المطبخ", "kitchen")))
        self.assertIn("عدد المطابخ: طلبتَ 2، وفي التصميم 1.", short["message"])

    def test_the_generator_reads_each_kitchen_by_its_role(self):
        import acs_residential_generation as R
        for role, canonical in (("مطبخ الخدمة", "kitchen"), ("المطبخ التحضيري", "kitchen"), ("مطبخ التحضير", "kitchen"),
                                ("المطبخ المفتوح", "kitchen"), ("مطبخ مغلق", "kitchen"), ("المطبخ الداخلي", "kitchen"),
                                ("المطبخ الخارجي", "outdoor_kitchen")):
            self.assertEqual(R._canonical_role(role), canonical, role)


if __name__ == "__main__":
    unittest.main(verbosity=2)
