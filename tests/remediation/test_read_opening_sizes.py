"""The gates, garage doors and wide windows of an uploaded plan are read as drawn (audit of 25 Dec 2026).

A door wider than 3 m, a window wider than 4 m and every opening after a room's eighth were left
out of the read, and the owner was told they «did not fall on the wall of their room». Openings up
to 8 m and up to 40 a room are kept, each omission says its own reason, and a gate's height is
stated as an assumption. Synthetic plans; no provider call."""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests/remediation")]

import acs_plan_sources as S  # noqa: E402
from acs_plan_bridge import existing_geometry_verifier  # noqa: E402


def door(edge, offset, width):
    return {"edge": edge, "offset": offset, "width": width}


def hall(doors, windows=(), rid="hall", name="الصالة", role="storage", rect=(0, 0, 40, 25)):
    return {"id": rid, "name": name, "role": role, "rect": list(rect), "doors": list(doors), "windows": list(windows)}


def read(rooms, wall_h=6, kind="warehouse"):
    """The read of one floor as _read_floor admits it."""
    return S.read_rooms({"site": {"w": 60, "d": 45}, "floor_height": wall_h + 0.5, "wall_h": wall_h, "wall_t": 0.2,
                         "levels": [{"index": 0, "template": "g"}], "floors": {"g": {"rooms": copy.deepcopy(rooms)}},
                         "meta": {}}, btype=kind)


def said(out):
    return out["meta"].get("assumptions", [])


def doors(out, rid="hall"):
    return [d for r in out["floors"]["g"]["rooms"] if r["id"] == rid for d in r["doors"]]


def home(wide, wall_h=3.6):
    """A living room and a dining room with a wide opening between them, and a garage on the street."""
    return read([hall([door("E", 2.5, wide), door("S", 2.5, 1.2)], rid="living", name="المعيشة", role="living", rect=(0, 0, 6, 5)),
                 hall([door("W", 2.5, wide)], rid="dining", name="الطعام", role="dining", rect=(6, 0, 5, 5)),
                 hall([door("S", 3, 4.5), door("W", 1, 0.9)], rid="garage", name="الكراج", role="garage", rect=(11, 0, 6, 5))],
                wall_h=wall_h, kind="villa")


class TheOpeningsAreReadAsDrawn(unittest.TestCase):
    def test_gates_up_to_eight_metres_are_kept(self):
        out = read([hall([door("S", 5, 4.0), door("S", 15, 4.5), door("S", 30, 1.0), door("N", 10, 8.0)])], wall_h=8.0)
        self.assertEqual([d["width"] for d in doors(out)], [4.0, 4.5, 1.0, 8.0])
        review = existing_geometry_verifier(json.loads(json.dumps(out)))
        self.assertEqual([], review["issues"])

    def test_a_gate_is_three_metres_high_and_the_height_is_an_assumption(self):
        out = read([hall([door("S", 5, 4.0), door("S", 30, 1.0)])])
        self.assertEqual([d["height"] for d in doors(out)], [S.DOCK_DOOR_H, S.DOOR_HEIGHT])
        self.assertIn(S.GATE_DEFAULTS_NOTE, said(out))
        self.assertIn(S.DOOR_DEFAULTS_NOTE, said(out))
        self.assertIn("بارتفاع 3 م", S.GATE_DEFAULTS_NOTE)
        only = read([hall([door("S", 5, 4.0)])])
        self.assertNotIn(S.DOOR_DEFAULTS_NOTE, said(only), "no ordinary door was read")

    def test_a_gate_never_stands_higher_than_its_wall(self):
        for wall_h in (2.8, 3.0):
            out = read([hall([door("S", 5, 4.0)])], wall_h=wall_h)
            self.assertEqual([d["height"] for d in doors(out)], [S.DOOR_HEIGHT], wall_h)
            self.assertNotIn(S.GATE_DEFAULTS_NOTE, said(out))

    def test_a_wide_opening_inside_a_home_is_no_gate_and_its_garage_door_is(self):
        out = home(3.0)
        self.assertEqual([d["height"] for d in doors(out, "living")], [S.DOOR_HEIGHT, S.DOOR_HEIGHT])
        self.assertEqual([d["height"] for d in doors(out, "dining")], [S.DOOR_HEIGHT])
        self.assertEqual([d["height"] for d in doors(out, "garage")], [S.DOCK_DOOR_H, S.DOOR_HEIGHT])

    def test_a_wide_opening_between_two_halls_of_a_factory_is_a_gate(self):
        rooms = [hall([door("E", 10, 4.0)], rid="hall"),
                 hall([door("W", 10, 4.0)], rid="store", name="المخزن", rect=(40, 0, 15, 25))]
        for kind in ("factory", "warehouse", "مصنع"):
            out = read(rooms, kind=kind)
            self.assertEqual([d["height"] for d in doors(out) + doors(out, "store")], [S.DOCK_DOOR_H] * 2, kind)

    def test_a_shop_front_and_a_wide_window_are_kept(self):
        out = read([hall([], windows=[door("N", 15, 6.0), door("N", 30, 1.5)])])
        self.assertEqual([w["width"] for w in out["floors"]["g"]["rooms"][0]["windows"]], [6.0, 1.5])
        self.assertEqual(said(out), [S.WINDOW_DEFAULTS_NOTE])

    def test_a_long_facade_keeps_its_openings(self):
        out = read([hall([door("S", 1 + 2 * i, 1.0) for i in range(12)], windows=[door("N", 1 + 2 * i, 1.2) for i in range(18)])])
        room = out["floors"]["g"]["rooms"][0]
        self.assertEqual((len(room["doors"]), len(room["windows"])), (12, 18))
        self.assertFalse([a for a in said(out) if "تُركت" in a])


class EachOmissionSaysItsReason(unittest.TestCase):
    def test_width_place_and_overlap_are_told_apart(self):
        out = read([hall([door("S", 15, 12.0), door("S", 39.9, 1.0), door("S", 30, .2)],
                         windows=[door("N", 15, 20.0), door("N", 30, 1.5), door("N", 30.5, 1.5)])])
        notes = "\n".join(said(out))
        self.assertIn("تُركت 1 فتحة باب لم تقع قراءتها على جدار غرفتها", notes)
        self.assertIn("تُركت 2 فتحة باب لأن عرضها أقل من 0.5 م أو أكثر من 8 م (0.2 م، 12 م)", notes)
        self.assertIn("تُركت 1 من النوافذ المقروءة لأن عرضها أقل من 0.4 م أو أكثر من 8 م (20 م)", notes)
        self.assertIn("تُركت 1 من النوافذ المقروءة لأنها لم تقع على جدار خارجي لغرفتها أو تداخلت مع فتحة أخرى", notes)
        self.assertEqual(notes.count("أضفها بالتعديل إن كانت في ملفك"), 4)

    def test_a_window_taller_than_the_wall_says_so(self):
        [note] = said(read([hall([], windows=[door("N", 15, 1.5)])], wall_h=2.0))
        self.assertIn("تُركت 1 من النوافذ المقروءة لأن أعلاها الافتراضي 2.3 م فوق الجدار المقروء بارتفاع 2 م", note)

    def test_more_than_forty_in_one_room_says_so(self):
        out = read([hall([door("S", .5 + i * .9, .6) for i in range(44)], windows=[door("N", .5 + i * .9, .6) for i in range(43)])])
        room = out["floors"]["g"]["rooms"][0]
        self.assertEqual((len(room["doors"]), len(room["windows"])), (40, 40))
        notes = "\n".join(said(out))
        self.assertIn("تُركت 4 فتحة باب لأننا نقرأ 40 لكل فراغ على الأكثر", notes)
        self.assertIn("تُركت 3 من النوافذ المقروءة لأننا نقرأ 40 لكل فراغ على الأكثر", notes)


if __name__ == "__main__":
    unittest.main()
