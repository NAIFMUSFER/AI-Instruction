"""Live QA 2026-12-10 (H2): room sizes a brief states are held for every building type.

The QA warehouse brief said «مكتب استقبال 6 × 5 متر ومكتب مشرف 4 × 4 متر، وغرفة استراحة
5 × 4 متر ودورتا مياه كل واحدة 3 × 2 متر … كل مقاسات الغرف صافية من الداخل». Quick
generation read none of them: the plan drew each size on the wall centrelines (6 × 5 m
on the axes, 5.8 × 4.8 m clear) and the review passed it. Now:

- acs_brief_check reads the office, rest room, WC, guest room and store sizes, and keeps
  out a block of storeys («مكتب إداري من دورين 10 × 7 م»), the building itself
  («مستودع مواد غذائية 50 × 36») and a rest house («أبغى استراحة 30 × 40»);
- stated_size_rows carries them for a warehouse as for a dwelling;
- the warehouse planner is told each room's centreline rectangle, walled all round;
- the review blocks a room drawn smaller than the clear size asked, and passes it
  drawn at that size.

No provider is called.
"""
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests" / "remediation")]
os.environ.setdefault("ACS_ENV", "test")

import acs_brief_check as BC  # noqa: E402
import acs_workspace_service as S  # noqa: E402

SIZE = "stated_room_size_m"

# The two briefs of the live QA run (ACS-Live-QA-2026-12-10, test prompts).
QA_WAREHOUSE = (
    "مستودع صناعي للمواد الجافة في الرياض على أرض عرضها 80 متر وعمقها 60 متر، دور أرضي واحد "
    "وارتفاع صافٍ 9 متر. المبنى بعرض 55 متر وعمق 36 متر. الشارع شمالًا بعرض 24 متر. أريد منطقتي "
    "استلام وشحن منفصلتين، منطقتي فحص وتغليف، منطقة تخزين براكات منصات، ورافعة شوكية كهربائية. "
    "مكتب استقبال 6 × 5 متر ومكتب مشرف 4 × 4 متر، وغرفة استراحة 5 × 4 متر ودورتا مياه كل واحدة "
    "3 × 2 متر. أربعة أرصفة تحميل في الواجهة الشمالية، وممر رئيسي للرافعات بعرض 4 متر مع مسار مشاة "
    "منفصل، ومنطقة شحن بطاريات معزولة عن التخزين، ومخارج طوارئ موزعة. أريد ساحة شاحنات أمامية "
    "ومواقف سيارات منفصلة. كل مقاسات الغرف صافية من الداخل، ولا أريد قبوًا أو دورًا علويًا.")
QA_VILLA = (
    "صمّم فيلا سكنية من دورين على أرض عرضها 24 مترًا وعمقها 30 مترًا، الشارع جنوبًا بعرض 18 مترًا. "
    "الارتداد الأمامي 5 متر والخلفي 3 متر والجانبان 2 متر لكل جانب. المقاسات المذكورة للغرف صافية "
    "بين الوجوه الداخلية للجدران. الأرضي: مجلس رجال 6 × 5 متر بمدخل مستقل ودورة مياه ومغاسل للضيوف، "
    "صالة عائلية 6 × 5 متر، غرفة طعام 4 × 4 متر، مطبخ 5 × 4 متر، مستودع 2 × 2 متر، غرفة ضيف 4 × 4 "
    "متر مع حمام خاص. العلوي: غرفة نوم رئيسية 5 × 5 متر مع غرفة ملابس 3 × 2 متر وحمام خاص، وثلاث غرف "
    "نوم كل واحدة 4 × 4 متر، وحمامان مشتركان، وصالة عائلية 4 × 4 متر وغرفة غسيل 3 × 2 متر.")
# The ready example «مستودع أغذية بأرصفة تحميل»: its numbers are the building's and the office block's.
FOODSTORE = (
    "مستودع مواد غذائية 50 × 36 م بارتفاع صافي 9 م، الشارع من الشمال، خمسة أبواب تحميل على الواجهة "
    "الشمالية مع منصات تحميل، غرفة تبريد 12 × 10 م داخل المستودع، مكتب إداري من دورين 10 × 7 م ملاصق "
    "للمستودع، غرفة مضخات حريق، دورات مياه ومصلى للعمال، غرفة حارس عند البوابة، مواقف 8 سيارات و3 "
    "شاحنات، مخارج طوارئ.\nعرض الأرض ٧٣ متر وعمق الأرض ٨٠ متر.")


def sizes(brief):
    return [(r["family"], list(r["sides"]), r["count"]) for r in BC.extract(brief) if r["metric"] == SIZE]


def warehouse(drawn):
    """The QA warehouse's office strip beside its hall, each room ``drawn`` = its rectangle's sides."""
    names = [("office_1", "office", "مكتب الاستقبال"), ("office_2", "office", "مكتب المشرف"),
             ("rest_1", "rest_room", "غرفة الاستراحة"), ("wc_1", "bathroom", "دورة مياه 1"),
             ("wc_2", "bathroom", "دورة مياه 2")]
    rooms, x = [], 0.0
    for (rid, role, name), (w, d) in zip(names, drawn):
        rooms.append({"id": rid, "role": role, "name": name, "rect": [round(x, 4), 0, w, d], "walls": "full"})
        x += w
    rooms.append({"id": "hall", "role": "storage", "name": "صالة التخزين", "rect": [0, 6.4, 55, 29.6], "walls": "full"})
    return {"meta": {"type": "warehouse", "units": "m"}, "wall_t": 0.2, "wall_h": 9, "floor_height": 9,
            "levels": [{"id": "L0", "name": "الأرضي", "index": 0, "template": "level_0", "elevation": 0}],
            "floors": {"level_0": {"rooms": rooms}}}


def size_issues(model, rows, brief):
    blocking, advisory = BC.check(model, rows, brief)
    ids = {r["id"] for r in rows if r.get("metric") == SIZE}
    return ([i for i in blocking if i.get("requirement_id") in ids],
            [i for i in advisory if i.get("requirement_id") in ids])


class ReadsEveryRoomSize(unittest.TestCase):
    def test_the_qa_warehouse_rooms(self):
        self.assertEqual(sizes(QA_WAREHOUSE), [("office", [6.0, 5.0], 1), ("office", [4.0, 4.0], 1),
                                               ("rest_room", [5.0, 4.0], 1), ("bathroom", [3.0, 2.0], 2)])
        rows = [r for r in BC.extract(QA_WAREHOUSE) if r["metric"] == SIZE]
        self.assertEqual([r["label"] for r in rows],
                         ["مقاس مكتب استقبال", "مقاس مكتب مشرف", "مقاس غرفة الاستراحة", "مقاس دورة المياه"])
        self.assertTrue(all(r["basis"] == "clear" for r in rows))
        self.assertEqual([r["evidence"] for r in rows],
                         ["مكتب استقبال 6 × 5", "ومكتب مشرف 4 × 4", "وغرفة استراحة 5 × 4", "ودورتا مياه كل واحدة 3 × 2"])

    def test_the_qa_villa_store_and_guest_room(self):
        read = sizes(QA_VILLA)
        self.assertIn(("store", [2.0, 2.0], 1), read)
        self.assertIn(("guest_room", [4.0, 4.0], 1), read)

    def test_a_block_of_storeys_and_the_building_are_not_rooms(self):
        # «مكتب إداري من دورين 10 × 7 م» is the office block; «مستودع … 50 × 36» the building.
        self.assertEqual([s for s in sizes(FOODSTORE) if s[0] in ("office", "store")], [])

    def test_a_store_room_is_read_only_as_a_room(self):
        read = sizes("فيلا: مطبخ مفتوح ومكتب 3 × 3 م، ومخزن 2 × 1.5، أبغى استراحة 30 × 40")
        self.assertIn(("office", [3.0, 3.0], 1), read)
        self.assertIn(("store", [2.0, 1.5], 1), read)
        self.assertNotIn("rest_room", [s[0] for s in read])     # a rest house, not a staff room
        self.assertEqual(sizes("مستودع تخزين 40 × 30 م بارتفاع 10 م"), [])

    def test_a_room_after_the_building_word_is_still_read(self):
        # «مستودع» names the building here: the kitchen, the WC and the office after it keep their sizes.
        self.assertEqual(sizes("مستودع فيه مطبخ 3 × 2 م"), [("kitchen", [3.0, 2.0], 1)])
        self.assertEqual(sizes("مستودع فيه دورة مياه 3 × 2 م"), [("bathroom", [3.0, 2.0], 1)])
        self.assertEqual(sizes("مستودع فيه مكتب 6 × 5 م"), [("office", [6.0, 5.0], 1)])

    def test_two_wcs_are_counted(self):
        self.assertEqual(sizes("مستودع فيه دورتا مياه كل واحدة 3 × 2 م"), [("bathroom", [3.0, 2.0], 2)])
        self.assertEqual(sizes("فيلا فيها ثلاث دورات مياه 2 × 1.5 م"), [("bathroom", [2.0, 1.5], 3)])
        # A plural with no number states the size, not how many (as «غرف نوم 4 × 4»).
        self.assertEqual(sizes("فيلا فيها دورات مياه 2 × 1.5 م"), [("bathroom", [2.0, 1.5], 1)])


class FamiliesFitTheRoomsDrawn(unittest.TestCase):
    def test_a_staff_rest_room(self):
        self.assertTrue(BC.in_family({"role": "rest_room", "name": "غرفة الاستراحة"}, "rest_room"))
        self.assertTrue(BC.in_family({"role": "staff", "name": "استراحة الموظفين"}, "rest_room"))
        self.assertFalse(BC.in_family({"role": "office", "name": "مكتب المشرف"}, "rest_room"))

    def test_a_guest_room_drawn_as_a_bedroom(self):
        self.assertTrue(BC.in_family({"role": "bedroom", "name": "غرفة الضيوف"}, "guest_room"))
        self.assertTrue(BC.in_family({"role": "guest_room", "name": "غرفة ضيف"}, "guest_room"))
        self.assertFalse(BC.in_family({"role": "bedroom", "name": "غرفة نوم 2"}, "guest_room"))

    def test_a_size_at_the_end_of_a_sentence(self):
        for end in (".", ". ما ابي قبو", ". المسبح كبير", ".\nو٤ غرف نوم", "؛ بدون قبو", " م. بدون قبو"):
            for size in ("٥×٦", "5 × 6", "٥ في ٦", "5.5 × 6.25"):
                with self.subTest(size + end):
                    rows = S.stated_size_rows({"brief": "فيلا دورين المجلس " + size + end, "requirements": []})
                    self.assertEqual(1, len([r for r in rows if r["role"] == "majlis"]))

    def test_a_study_is_an_office(self):
        self.assertTrue(BC.in_family({"role": "study", "name": "غرفة الدراسة"}, "office"))


class WarehouseCarriesItsSizes(unittest.TestCase):
    def rows(self):
        return S.stated_size_rows({"brief": QA_WAREHOUSE, "requirements": []})

    def test_rows_for_a_warehouse(self):
        rows = self.rows()
        self.assertEqual([(r["role"], r["sides"], r["count"]) for r in rows],
                         [("office", [6.0, 5.0], 1), ("office", [4.0, 4.0], 1),
                          ("rest_room", [5.0, 4.0], 1), ("bathroom", [3.0, 2.0], 2)])
        self.assertEqual(len({r["id"] for r in rows}), 4)
        self.assertTrue(all("per_unit" not in r for r in rows), "a warehouse has no flats")

    def test_the_planner_is_told_each_rectangle(self):
        text = S.stated_sizes_text(self.rows())
        self.assertIn('"walls": "full"', text)
        for line in ("«مكتب استقبال»: ارسم مستطيلها 6.2 × 5.2 م على محاور الجدران (6 × 5 م صافيًا",
                     "«مكتب مشرف»: ارسم مستطيلها 4.2 × 4.2 م",
                     "«غرفة الاستراحة»: ارسم مستطيلها 5.2 × 4.2 م",
                     "«دورة المياه» (2 غرف): ارسم مستطيلها 3.2 × 2.2 م"):
            self.assertIn(line, text)
        self.assertEqual(S.stated_sizes_text([]), "")

    def test_drawn_on_the_centrelines_is_blocked(self):
        # The live QA plan: each stated size drawn as the centreline rectangle.
        rows = self.rows()
        blocking, _ = size_issues(warehouse([(6, 5), (4, 4), (5, 4), (3, 2), (3, 2)]), rows, QA_WAREHOUSE)
        self.assertEqual(sorted(i["requirement_id"] for i in blocking), sorted(r["id"] for r in rows))
        rest = next(i["message"] for i in blocking if i["requirement_id"] == rows[2]["id"])
        self.assertIn("طلبتَ 5 × 4 م صافٍ", rest)
        self.assertIn("«غرفة الاستراحة» 4.8 × 3.8 م صافيًا", rest)

    def test_drawn_at_the_clear_size_passes(self):
        rows = self.rows()
        blocking, advisory = size_issues(warehouse([(6.2, 5.2), (4.2, 4.2), (5.2, 4.2), (3.2, 2.2), (3.2, 2.2)]),
                                         rows, QA_WAREHOUSE)
        self.assertEqual(blocking, [])
        self.assertEqual(advisory, [])


if __name__ == "__main__":
    unittest.main()
