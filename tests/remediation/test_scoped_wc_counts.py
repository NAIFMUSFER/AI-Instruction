"""A WC count qualified by its users is distinct from a building-wide total.
Synthetic Arabic briefs only. Check both readers and the approval gate offline.
"""
import copy
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import acs_agent_designer as D  # noqa: E402
import acs_brief_check as BC  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from test_brief_counts import node  # noqa: E402

VISIT = "دورتا مياه للزوار"
ASK = VISIT + " إحداهما مهيأة"
SPLIT = "إجمالي ٣ دورات مياه، منها " + ASK + " ودورة مياه للعاملين"
ACCESS = "دورة مياه زوار مهيأة لذوي الإعاقة"
GUEST = "دورة مياه زوار"
STAFF = "دورة مياه العاملين"
LEVELS = "الدور الأرضي: دورتا مياه للزوار\nالدور الأول: ٣ دورات مياه للموظفين"
CONFLICT = "حمامان للزوار و٣ حمامات للزوار"
NEGATED = ("ما أبي دورتين مياه للزوار", "لا أريد حمامين للموظفين", "بدون دورتين مياه للزوار",
           "لم نطلب حمامين للعاملين", "دورتا مياه للزوار غير مطلوبتين", "حمامان للعمال غير مطلوبين",
           "دورتان مياه للضيوف ليست ضرورية", "دورتا مياه للزوار مستقبلًا")
VARIANTS = (ASK, "دورتان مياه للزبائن، إحداهما مهيأة لذوي الإعاقة", "حمامان للضيوف أحدهما مهيأ",
            "دورتين مياه للعملاء من ضمنها واحدة مهيأة", "٣ دورات مياه للزوار واحدة منها لذوي الاحتياجات الخاصة",
            "دورتا مياه للموظفات من ضمنهما واحدة مخصصة لذوي الإعاقة")
JOINT = ("دورتا مياه للزوار والعاملين", "حمامان للضيوف والموظفين", "حمامين للعمال والضيوف")


def model(*rooms):
    out = []
    for i, item in enumerate(rooms):
        room = {"name": item} if isinstance(item, str) else item
        out.append({"id": "r%d" % i, "role": "wc", "rect": [3*i, 0, 3, 3], **room})
    return {"site": {"w": 22, "d": 30}, "levels": [{"index": 0, "template": "g"}],
            "floors": {"g": {"rooms": out}}}


def counted(text):
    return [r for r in BC.extract(text) if r["metric"] == "stated_room_count"]


def counts(text):
    return [(r["family"], r["expected"], r.get("bound")) for r in counted(text)]


def review(text, *rooms):
    return BC.check(model(*rooms), counted(text), text)


class AudienceCounts(unittest.TestCase):
    def test_the_same_words_are_held_before_design_and_reviewed_afterwards(self):
        text = "مطعم عائلي، دور أرضي فقط، صالة طعام تكفي ٢٤ شخصًا، و" + ASK + "."
        building = model(ACCESS, GUEST, STAFF, {"role": "dining", "name": "صالة طعام"})
        before = copy.deepcopy(building)
        held = DW.held_rows({"action": "design_rows", "brief": text, "requirements": []})
        rows = D.requirements_for(building, [], text)
        row, = [r for r in rows if r["metric"] == "stated_room_count"]
        self.assertEqual((row["family"], row["expected"], row["evidence"]), ("visitor_wc", 2, "و"+ASK))
        self.assertTrue(row["accessible_one"])
        self.assertIn({"label": row["label"], "shown": row["shown"]}, held)
        self.assertIn("الزوار", row["label"])
        self.assertIn("مهيأة", row["shown"])
        errors, notes = BC.check(building, rows, text)
        self.assertFalse(errors)
        self.assertTrue(any("السعة" in n["message"] for n in notes))
        note, = [n["message"] for n in notes if n["requirement_id"] == row["id"]]
        for word in ("التسمية", "مسار الوصول", "عرض الباب", "الدوران"):
            self.assertIn(word, note)
        self.assertEqual(building, before)

    def test_exact_counts_and_whole_are_independent(self):
        self.assertEqual(counts(SPLIT), [("visitor_wc", 2, None), ("staff_wc", 1, None), ("bathroom", 3, None)])
        self.assertFalse(review(SPLIT, ACCESS, GUEST, STAFF)[0])
        for text, rooms in ((SPLIT, (ACCESS, STAFF, STAFF)), (SPLIT, (ACCESS, GUEST, GUEST)),
                            (SPLIT, (ACCESS, GUEST, STAFF, "دورة مياه إضافية")),
                            (ASK, (ACCESS, GUEST, GUEST)), (ASK, (ACCESS, STAFF)),
                            (VISIT, (STAFF, STAFF)), (VISIT, ()), ("إجمالي دورتا مياه", (ACCESS, GUEST, STAFF))):
            self.assertTrue(review(text, *rooms)[0], (text, rooms))
        self.assertFalse(review(VISIT, GUEST, GUEST, STAFF, STAFF)[0])
        self.assertEqual(counts(VISIT + " وحمام آخر"), [("visitor_wc", 2, None), ("bathroom", 3, "min")])
        self.assertTrue(review(VISIT + " وحمام آخر", GUEST, GUEST)[0])

    def test_a_declared_accessible_staff_wc_does_not_satisfy_the_guest_request(self):
        for suffix in ("", "غير مهيأة", "ليست مهيأة لذوي الإعاقة", "مو مهيأة", "مب مهيأة", "مش مهيأة",
                       "ماهي مهيأة", "مهيأة جزئياً", "مهيأة؟", "مهيأة مستقبلاً", "مهيأة مقترحة", "not accessible"):
            rooms = [GUEST, GUEST + " " + suffix, STAFF + " مهيأة"]
            errors, _ = review(ASK, *rooms)
            self.assertTrue(errors, suffix)
            self.assertIn("مهيأة", errors[0]["message"])
            self.assertIsNone(BC.design_value(model(*rooms), counted(ASK)[0]))
        self.assertFalse(review(VISIT, GUEST, GUEST + " غير مهيأة")[0])

    def test_only_explicit_and_consistent_evidence_counts(self):
        for room in ({"name": "دورة مياه مهيأة"}, {"name": "دورة مياه", "id": "guest_wc"},
                     {"role": "office", "name": "مكتب الزوار"}, {"role": "staff_toilet", "name": GUEST},
                     {"name": "دورة مياه للزوار والعاملين"}, {"name": "دورة مياه لغير الزوار"},
                     {"name": "دورة مياه مو للزوار"}, {"name": GUEST, "rect": [0, 0, 0, 2]}):
            self.assertTrue(review(ASK, ACCESS, room)[0], room)
        roles = [{"role": "accessible_toilet", "name": GUEST}, {"role": "public_toilet"},
                 {"role": "toilet_staff"}]
        self.assertFalse(review(SPLIT, *roles)[0])
        self.assertTrue(review(SPLIT, *roles, {"role": "toilet_students"})[0])
        self.assertFalse(review(SPLIT, "Accessible guest WC", "Visitor toilet", "Staff WC")[0])

    def test_counts_keep_bounds_and_floor_headers(self):
        minimum = "على الأقل دورتان مياه للزوار"
        self.assertEqual(counts(minimum), [("visitor_wc", 2, "min")])
        self.assertFalse(review(minimum, GUEST, GUEST, GUEST)[0])
        self.assertTrue(review(minimum, GUEST, STAFF)[0])
        errors, notes = review("حوالي ثلاث دورات مياه للموظفين", STAFF, STAFF)
        self.assertFalse(errors)
        self.assertTrue(notes)
        building = model(GUEST, GUEST)
        building["levels"].append({"index": 1, "template": "f"})
        building["floors"]["f"] = model(STAFF, STAFF, STAFF)["floors"]["g"]
        rows = counted(LEVELS)
        self.assertEqual([r.get("level") for r in rows], [0, 1])
        self.assertFalse(BC.check(building, rows, LEVELS)[0])
        building["floors"]["f"], building["floors"]["g"] = building["floors"]["g"], building["floors"]["f"]
        self.assertEqual(len(BC.check(building, rows, LEVELS)[0]), 2)

    def test_variants_conflicts_and_negation(self):
        for text in VARIANTS:
            row, = counted(text)
            self.assertTrue(row.get("accessible_one"), text)
            self.assertEqual(row["evidence"], text)
        for text in JOINT:
            self.assertEqual(counts(text), [("bathroom", 2, None)], text)
        for text in (*NEGATED, CONFLICT, "كل شقة فيها " + ASK, "فيلا\nنوع المشروع: فيلا\n" + VISIT):
            self.assertFalse(counted(text), text)
        self.assertEqual(BC.unclear_items(CONFLICT)[0][0], "brief-conflict-count-visitor_wc")
        self.assertEqual(counts(VISIT + "، " + ASK), [("visitor_wc", 2, None)])
        self.assertTrue(counted(VISIT + "، " + ASK)[0]["accessible_one"])
        for extra in (" ومخزن اختياري", "، المواقف اختيارية", " ومخزن غير مطلوب"):
            self.assertTrue(counted(ASK + extra)[0]["accessible_one"])

    def test_changing_the_number_does_not_waive_the_accessibility_request(self):
        for text, change in ((ASK, "اجعلها ٣ دورات مياه للزوار"), (VISIT, "اجعلها " + ASK)):
            new, rows, changes = BC.follow_chat_request({}, {}, text, counted(text), change)
            self.assertTrue(changes)
            self.assertTrue(rows[0]["accessible_one"])
            self.assertIn("مهيأة", rows[0]["shown"])
            self.assertTrue(BC.check(model(*([GUEST] * rows[0]["expected"])), rows, new)[0])


class BrowserParity(unittest.TestCase):
    def test_browser_and_service_agree_including_unicode_offsets(self):
        texts = [*VARIANTS, *JOINT, *NEGATED, SPLIT, LEVELS, CONFLICT, ASK + " ومخزن اختياري", "كل شقة فيها " + VISIT,
                 "📝 معرض، ودَوْرتَا مِيَاه لِلزُّوَّار إِحْدَاهُمَا مُهَيَّأَةٌ", "٢ دورات مياه للطاقم على الأقل",
                 "نحو ثلاث دورات مياه للعمال", "دورتان مياه للضيوف ودورة مياه للموظفات", VISIT + " وحمام آخر"]
        page = node("""
          import fs from 'node:fs';
          import {statedRooms,roomTotals,unclearItems} from './public/app/core/brief-program.mjs';
          const texts=JSON.parse(fs.readFileSync(0,'utf8'));
          console.log(JSON.stringify(texts.map(t=>({
            rows: [...statedRooms(t),...roomTotals(t)].filter(r=>r.metric==='stated_room_count'),
            conflicts: unclearItems(t).filter(r=>r.how==='count').map(r=>r.id)
          }))));
        """, texts)
        keys = ("family", "expected", "bound", "level", "label", "shown", "evidence", "source_span", "accessible_one")
        for text, got in zip(texts, page):
            project = lambda rows: [{k: r.get(k) for k in keys} for r in rows]
            self.assertEqual(project(got["rows"]), project(counted(text)), text)
            self.assertEqual(got["conflicts"], [item[0] for item in BC.unclear_items(text) if item[-1] == "count"])
            for row in got["rows"]:
                span = row["source_span"]
                self.assertEqual(text[span["start"]:span["end"]], row["evidence"])
        self.assertIn("ٌ", page[-5]["rows"][0]["evidence"])

    def test_a_guest_count_never_fills_a_villas_whole_bathroom_field(self):
        text = "فيلا دور أرضي، " + ASK
        page = node("""
          import fs from 'node:fs';
          import {analyzeBrief,buildBriefProgram} from './public/app/core/brief-program.mjs';
          import {readVilla} from './public/app/core/residential-program.mjs';
          const brief=JSON.parse(fs.readFileSync(0,'utf8'));
          const program=buildBriefProgram({brief,type:'residential',width:20,depth:25,levels:1});
          console.log(JSON.stringify({program, villa:readVilla(brief), candidates:analyzeBrief(brief).candidates}));
        """, text)
        self.assertNotIn("bathrooms", page["villa"])
        self.assertFalse(any(c.get("role") == "bathroom" for c in page["candidates"]))
        for request in ({"brief": text, "requirements": []}, page["program"]):
            row, = [r for r in S.stated_rows(request) if r.get("family") == "visitor_wc"]
            self.assertTrue(row["accessible_one"])
            self.assertEqual(row["expected"], 2)


if __name__ == "__main__":
    unittest.main()
