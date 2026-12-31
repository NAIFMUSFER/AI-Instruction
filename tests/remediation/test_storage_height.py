"""Mixed-height halls, explicit storage headroom and separate exclusions."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import acs_brief_check as brief
import warehouse_planning as warehouse


def plan(default, storage=None):
    rooms = [dict(id="h", name="تخزين", role="storage", rect=[3, 5, 19, 16]),
             dict(id="o", name="مكتب", role="office", rect=[22, 5, 4, 8])]
    if storage is not None:
        rooms[0]["wall_h"] = storage
    return dict(meta=dict(type="warehouse"), site=dict(w=30, d=45), wall_h=default,
                levels=[dict(id="a", index=0, template="ground")], floors=dict(ground=dict(rooms=rooms)))


def low(model):
    return [note for note in warehouse.check(model, []) if note["code"] == "WAREHOUSE_CLEAR_HEIGHT_LOW"]


class StorageHeight(unittest.TestCase):
    def test_office_records_are_not_a_second_goods_hall(self):
        text = "ارتفاع صافي للتخزين ٨ م"
        for name in ("غرفة الملفات", "الأرشيف", "غرفة الخوادم والوثائق", "Office records", "Server room"):
            m = plan(4, 10)
            rooms = m["floors"]["ground"]["rooms"]
            room = dict(id="files", role="storage", rect=[22, 13, 4, 3], name=name, wall_h=3.5)
            rooms.append(room)
            self.assertFalse(low(m), name)
            self.assertFalse(brief.check(m, brief.extract(text), text)[0], name)
            hall = dict(name="قاعة تخزين ثانية", rect=[3, 21, 19, 16])
            for extra in (dict(racks=[dict(id="r")]), dict(docks=[dict(id="d")]), hall, dict(hall, role="cold_storage")):
                self.assertEqual(min(warehouse.storage_wall_heights(m, [rooms[0], dict(room, **extra)])), 3.5)
            rooms.pop(0)
            self.assertTrue(low(m), name)

    def test_a_small_store_beside_the_hall_does_not_speak_for_it(self):
        text = "مستودع تبريد بارتفاع صافٍ للتخزين 10 م"
        rows = brief.extract(text)
        m = plan(11, 11)
        rooms = m["floors"]["ground"]["rooms"]
        rooms += [dict(id="p", role="storage", rect=[22, 13, 4, 4], name="مخزن مستلزمات التغليف", wall_h=3.45),
                  dict(id="s", role="storage", rect=[22, 17, 4, 4], name="مخزن الصيانة", wall_h=4.5),
                  dict(id="c", role="cold_room", rect=[22, 21, 4, 4], name="غرفة تبريد العينات", wall_h=3)]
        errors, notes = brief.check(m, rows, text)
        self.assertFalse(errors)
        self.assertFalse(low(m))
        for name in ("«مخزن الصيانة» 4.5 م", "«مخزن مستلزمات التغليف» 3.45 م", "«غرفة تبريد العينات» 3 م"):
            self.assertIn(name, notes[0]["message"])
        rooms[3]["racks"] = [dict(id="r")]              # goods on racks: it is one of the halls now
        errors, _ = brief.check(m, rows, text)
        self.assertIn("ارتفاع جدار «مخزن الصيانة» 4.5 م فقط", errors[0]["message"])
        self.assertTrue(low(m))
        rooms[3].pop("racks")
        rooms[0]["wall_h"] = 6                          # the hall itself is low
        errors, _ = brief.check(m, rows, text)
        self.assertIn("ارتفاع جدار «تخزين» 6 م فقط", errors[0]["message"])

    def test_short_office_does_not_shrink_hall_or_raise_low_hall(self):
        for default, height, expected in [(3.5, 11, False), (11, 4.5, True), (3.5, None, True), (11, None, False)]:
            with self.subTest(default=default, height=height):
                m = plan(default, height)
                old = deepcopy(m)
                notes = low(m)
                self.assertEqual(bool(notes), expected)
                if expected:
                    self.assertIn(str(height or default), notes[0]["message"])
                self.assertEqual(old, m)

    def test_rack_spaces_and_explicit_shell_bound_open_storage(self):
        m = plan(11, 10)
        rooms = m["floors"]["ground"]["rooms"]
        rooms.append(dict(id="p", role="picking", rect=[3, 21, 19, 8], wall_h=4, racks=[dict(id="p1")]))
        self.assertTrue(low(m))
        m = plan(11)
        m["floors"]["ground"]["rooms"].append(dict(id="envelope", rect=[3, 5, 23, 16], wall_h=4))
        self.assertTrue(low(m))
        m["floors"]["ground"]["rooms"][-1]["wall_h"] = 11
        self.assertFalse(low(m))
        m["wall_h"] = 4
        self.assertTrue(low(m))

    def test_storage_clearance_is_still_unverified_or_too_low(self):
        for text, height in (("الارتفاع الصافي للتخزين ٩ أمتار", 9), ("clear height for storage 875 cm", 8.75)):
            rows = brief.extract(text)
            self.assertEqual([(r["metric"], r["expected"]) for r in rows], [("stated_clear_height_m", height)])
            errors, notes = brief.check(plan(3.5, 11), rows, text)
            self.assertFalse(errors)
            self.assertEqual([n["code"] for n in notes], ["BRIEF_NOT_COMPARED"])
            self.assertIn("11 م", notes[0]["message"])
            errors, _ = brief.check(plan(11, 4.5), rows, text)
            self.assertEqual([e["code"] for e in errors], ["REQUIREMENT_MISMATCH"])
            self.assertIn("4.5 م", errors[0]["message"])
        self.assertFalse(brief.extract("لا أريد ارتفاع صافي للتخزين ٨ م"))

    def test_mandatory_minimum_requires_evidence(self):
        text = "ارتفاع صافي للتخزين لا يقل عن ٨ م"
        errors, _ = brief.check(plan(3, 12), brief.extract(text), text)
        self.assertEqual([e["code"] for e in errors], ["BRIEF_NOT_COMPARED"])

    def test_second_exclusion_ends_the_first_but_a_conjunction_alone_does_not(self):
        text = "بدون ميزانين وبدون مخزن تبريد"
        self.assertEqual(brief.unclear_items(text), [])
        rows = [r for r in brief.extract(text) if r.get("key") == "mezzanine"]
        self.assertEqual([(r["metric"], r["evidence"]) for r in rows], [("stated_space_absent", "بدون ميزانين")])
        self.assertIn("elevator", brief.unclear_keys("بدون ميزانين ومصعد"))


if __name__ == "__main__":
    unittest.main()
