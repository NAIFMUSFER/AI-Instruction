"""Sizes in lists of furnished sleeping units and named halls."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import acs_brief_check as brief
import acs_room_dimensions as dimensions


def sizes(text):
    return [r for r in brief.extract(text) if r["metric"] == "stated_room_size_m"]


FAMILY = "الوحدة الرابعة: غرفة عائلية\n\n- غرفة بمقاس صافٍ ٣٫٥ × ٤ م.\n- سرير مزدوج ودولاب."
MULTI = "وحدة 7: غرفة متعددة الأسرة\n• غرفة بأبعاد ٧ × ٣ أمتار.\n• خمسة أسرّة مفردة."


class UnitSizes(unittest.TestCase):
    def test_units_need_both_a_heading_and_bed_evidence(self):
        for text in (FAMILY.split("\n", 1)[1], FAMILY.rsplit("\n", 1)[0], FAMILY.replace("غرفة عائلية", "صالة"),
                     FAMILY.replace("سرير", "بدون سرير"), FAMILY.replace("مزدوج", "مزدوج اختياري"),
                    FAMILY + "\nألغ الغرفة العائلية", "لا أريد " + FAMILY, FAMILY.replace("غرفة بمقاس", "بدون غرفة بمقاس"),
                     FAMILY.replace("غرفة بمقاس", "غرفة بمقاس اختياري"), MULTI.replace("خمسة أسرّة", "بابان")):
            self.assertEqual(sizes(text), [], text)

    def test_each_measurement_keeps_the_evidence_and_basis(self):
        text = "🏠 جناح رئيسي 4 × 3\n" + FAMILY + "\n" + MULTI
        rows = sizes(text)
        self.assertEqual([(r["family"], r["sides"], r["basis"]) for r in rows],
                         [("bedroom", [4, 3], "clear"), ("bedroom", [3.5, 4], "clear"), ("bedroom", [7, 3], "clear")])
        for row in rows:
            pos = row["source_span"]
            self.assertEqual(text[pos["start"]:pos["end"]], row["evidence"])
        self.assertTrue(rows[0]["master"])
        self.assertFalse(rows[1].get("master"))

    def test_late_revocation_is_scoped_and_unrelated_rooms_stay_specific(self):
        text = FAMILY + "\n" + MULTI + "\nألغ الوحدة الرابعة"
        self.assertEqual([r["sides"] for r in sizes(text)], [[7, 3]])
        self.assertFalse(sizes(MULTI + "\nاحذف الوحدة ٧"))
        self.assertEqual([r["family"] for r in sizes(FAMILY.replace("غرفة بمقاس", "غرفة غسيل بمقاس"))], ["laundry"])
        self.assertEqual([r["family"] for r in sizes("غرفة بمقاس غير محدد، مطبخ 4 × 4")], ["kitchen"])

    def test_measure_real_rooms_and_flag_the_undersized_one(self):
        text = "مجلس ٤ × ٤، غرفة طعام ٣ × ٣\n" + FAMILY + "\n" + MULTI
        rooms = [dict(id=str(i), name=name, role=role, rect=[i * 10, 0, w + .2, d + .2])
                 for i, (name, role, w, d) in enumerate((
                     ("مجلس الرجال", "hall", 4, 4), ("غرفة طعام الأسرة", "hall", 3, 3),
                     ("العائلية", "bedroom", 3.5, 4), ("الجماعية", "bedroom", 7, 3)))]
        model = dict(floors={"f": dict(rooms=rooms)}, levels=[dict(index=0, template="f")], wall_t=.2)
        rows = sizes(text)
        targets = dimensions.size_targets(model, rows)
        self.assertEqual([chosen[0][1]["id"] for _, chosen in targets], ["0", "1", "2", "3"])
        self.assertFalse(brief.check(model, rows, text)[0])
        rooms[3]["rect"][2] -= .6
        errors, _ = brief.check(model, rows, text)
        self.assertEqual([i["requirement_id"] for i in errors], [rows[3]["id"]])


if __name__ == "__main__":
    unittest.main()
