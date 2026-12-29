"""Two reading slips of live job f5637e48 (2026-12-11, a paid quick generation that failed).

- The bedrooms and bathrooms are counted in the owner's own words. The signed-in page
  appends «نوع المشروع: …» and the form's values to the brief (brief-program.mjs
  buildBriefProgram, residential-options.mjs villaCommand); each value the form adds is a
  requirement row of its own («غرف نوم بحمام خاص: 1»، villaRows, programRows). The
  owner's «غرفة نوم ماستر بحمامها … وثلاثة حمامات» (4) was added up with the form's
  «4 حمامات ودورات مياه منها …» and read 7; the bedrooms read 3 and 4 and were dropped as
  two numbers for the same rooms. acs_brief_check._totals and brief-program.mjs roomTotals
  stop at the form's line, so the job's brief reads 4 bedrooms and 4 bathrooms.
- A dining room said once is a room the brief asks for: «مطبخ 4 × 3.5 م ومقلط» read the
  kitchen's size and nothing for «ومقلط», and the plan was drawn with no dining room.
  «مقلط»، «سفرة»، «غرفة طعام»، «صالة طعام» are a row of their own (ROOM_WORDS' rooms,
  acs_room_words.json), held on every path as the other everyday rooms are, with a
  default size shown as an assumption; «مقلطين» stays a count of two, a dining room given
  a size keeps its size row, and «بدون مقلط» asks for none. The page reads them alike
  (statedRooms).
"""
import json
import re
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import acs_brief_check as B  # noqa: E402
import acs_programs  # noqa: E402

# The live job's brief as the page sent it: the owner's words, then the form's lines.
JOB = ("فيلا دورين على أرض 20 × 30 م، والمدخل من الشمال على شارع بعرض 15 م. الارتداد 6 م من الشارع و2 م من "
       "الجوانب والخلف. بدون قبو. مجلس رجال 5.75 × 5.50 م قرب المدخل، والمجلس بزاوية دائرية. صالة 6 × 5 م، "
       "والصالة بجدار مائل على الحديقة. مطبخ 4 × 3.5 م ومقلط، وغرفة نوم ماستر بحمامها وثلاث غرف نوم، وثلاثة "
       "حمامات، وغرفة سائق. مسبح 8 × 4 م في الحديقة الخلفية، ومواقف لسيارتين أمام الفيلا.\n\n"
       "نوع المشروع: سكني / عمارة / فيلا\n"
       "برنامج الفيلا: 4 غرف نوم، منها غرفة نوم رئيسية بحمام خاص؛ 4 حمامات ودورات مياه منها دورة مياه "
       "للضيوف والحمام الخاص ودورة مياه لكل غرفة خدمة وحمام مشترك لغرف النوم الأخرى؛ بدون غرفة خادمة؛ "
       "غرفة سائق.\n"
       "غرف نوم بحمام خاص: 1\n"
       "غرفة السائق: 1\n"
       "تصور الفيلا المختار: بيت عائلي مدمج — أقل مساحة مبنية لنفس عدد الغرف، فتبقى مساحة أكبر للحديقة والمواقف.\n"
       "المدينة: غير محددة؛ جهة الشارع: لا أعرف الآن.")

DINING = (
    ("فيلا فيها مقلط", "مقلط"),
    ("مطبخ 4 × 3.5 م ومقلط", "ومقلط"),
    ("قصر فيه سفرة كبيرة", "سفرة"),
    ("فيلا: مجلس وغرفة طعام ومطبخ", "وغرفة طعام"),
    ("مطعم بصالة طعام وتحضير", "بصالة طعام"),
)
NO_DINING = ("فيلا بدون مقلط", "مستودع فيه مخزن طعام", "فيلا فيها مقلطين", "فيلا فيها مقلط 5 × 6 م")


def counts(brief):
    return sorted((r["family"], r["expected"]) for r in B.extract(brief)
                  if r["metric"] == "stated_room_count" and r["family"] in ("bedroom", "bathroom"))


def dining(brief):
    return [r for r in B.extract(brief) if r["metric"] == "stated_space_present" and r.get("key") == "dining"]


def node(script, data):
    exe = shutil.which("node")
    if not exe:
        raise unittest.SkipTest("node is not installed")
    done = subprocess.run([exe, "--input-type=module", "-e", script], cwd=ROOT, input=json.dumps(data),
                          capture_output=True, text=True, timeout=120)
    if done.returncode:
        raise AssertionError(done.stderr)
    return json.loads(done.stdout)


class OwnerWordsCounts(unittest.TestCase):
    def test_the_jobs_brief_reads_four_bedrooms_and_four_bathrooms(self):
        self.assertEqual(counts(JOB), [("bathroom", 4), ("bedroom", 4)])
        self.assertEqual(counts(JOB), counts(acs_programs.owner_words(JOB)))
        bath = next(r for r in B.extract(JOB) if r["metric"] == "stated_room_count" and r["family"] == "bathroom")
        self.assertNotIn("نوع المشروع", bath["evidence"])
        self.assertLess(bath["source_span"]["end"], JOB.index("نوع المشروع"))

    def test_the_forms_lines_alone_are_not_read_again(self):
        form = JOB[JOB.index("نوع المشروع"):]
        self.assertEqual(counts("فيلا دورين.\n\n" + form), [])
        # Without the form's line, the same words are the owner's and are read.
        self.assertEqual(counts("فيلا فيها 4 غرف نوم و4 حمامات"), [("bathroom", 4), ("bedroom", 4)])

    def test_a_count_after_a_floor_header_still_reads(self):
        brief = "فيلا.\nالدور الأرضي: مجلس وحمام\nالدور الأول: 3 غرف نوم وحمامين\n\nنوع المشروع: سكني / عمارة / فيلا\nبرنامج الفيلا: 5 غرف نوم"
        self.assertEqual([(r["family"], r["expected"], r["level"]) for r in B.extract(brief)
                          if r["metric"] == "stated_room_count" and r["family"] == "bedroom"], [("bedroom", 3, 1)])


# FB-37 (D1-42): a digit typed against its word («٤غرف»، «و3حمامات») and a letter typed
# twice («نووم») are read, on the server and on the page, quoting his own words.
SLIPS = [("فيلا دورين ٤غرف نووم ومجلس", [("bedroom", 4, "٤غرف نووم")]),
         ("فيلا دورين 4غرف نوم و3حمامات", [("bathroom", 3, "و3حمامات"), ("bedroom", 4, "4غرف نوم")]),
         ("فيلا دورين اربع غرف نوم و٣حمامات", [("bathroom", 3, "و٣حمامات"), ("bedroom", 4, "اربع غرف نوم")])]


class ReadingSlips(unittest.TestCase):
    def test_a_glued_digit_and_a_doubled_letter_are_read(self):
        for brief, want in SLIPS:
            self.assertEqual(sorted((r["family"], r["expected"], r["evidence"]) for r in B.extract(brief)
                                    if r["metric"] == "stated_room_count"), want, brief)
        # «نووم» is «نوم» wherever the brief says it: a size of the master bedroom too.
        sized = "فيلا دورين ٤ غرف نوم، غرفة النووم الرئيسية 5 × 4 م"
        self.assertIn("غرفة النووم الرئيسية 5 × 4", [r["evidence"] for r in B.extract(sized)
                                                    if r["metric"] == "stated_room_size_m"])
        # A digit before a word that is not a room count is not read as one.
        self.assertEqual(counts("فيلا دورين على أرض 20x30م"), [])


# FB-37 (D3-15): a room's own words name its size row: «مقلط» beside «غرفة طعام» are two
# rooms, «مطبخ تحضيري» and «مجلس خارجي» keep the word that tells them apart; a size's own
# words («حوالي») are not part of the name, and a plain «مطبخ» keeps the family's name.
TITLES = [("فيلا دورين، مقلط 4 × 6 وغرفة طعام 4 × 5", [("مقاس مقلط", "مقلط"), ("مقاس غرفة الطعام", None)]),
          ("فيلا دورين، مطبخ تحضيري 3 × 4 ومطبخ رئيسي 4 × 5",
           [("مقاس مطبخ تحضيري", "مطبخ تحضيري"), ("مقاس مطبخ رئيسي", "مطبخ رئيسي")]),
          ("فيلا دورين، مجلس خارجي 6 × 5 ومجلس رجال 7 × 5",
           [("مقاس مجلس خارجي", "مجلس خارجي"), ("مقاس مجلس رجال", "مجلس رجال")]),
          ("فيلا، غرفة طعام عائلية 4 × 5 ومطبخ 4 × 4 ومطبخ حوالي 3 × 3",
           [("مقاس غرفة طعام عائلية", "غرفة طعام عائلية"), ("مقاس المطبخ", None), ("مقاس المطبخ", None)])]


class RoomTitles(unittest.TestCase):
    def test_each_size_row_keeps_the_rooms_own_words(self):
        for brief, want in TITLES:
            self.assertEqual([(r["label"], r.get("title")) for r in B.extract(brief)
                              if r["metric"] == "stated_room_size_m"], want, brief)

    def test_the_page_names_them_alike(self):
        page = node("import fs from 'node:fs';import {roomSizes,requirementLabel} from './public/app/core/brief-program.mjs';"
                    "const b=JSON.parse(fs.readFileSync(0,'utf8'));process.stdout.write(JSON.stringify(b.map(x=>"
                    "roomSizes(x).map(r=>[requirementLabel(r),r.title??null]))))", [b for b, _ in TITLES])
        self.assertEqual(page, [[list(row) for row in want] for _, want in TITLES])


class DiningRoom(unittest.TestCase):
    def test_a_dining_room_said_once_is_a_row(self):
        for brief, words in DINING:
            got = dining(brief)
            self.assertEqual([r["evidence"] for r in got], [words], brief)
            row = got[0]
            self.assertEqual((row["label"], row["expected"], row["assumed_m"]), ("غرفة طعام", 1, [4, 5]))
            self.assertIn("افتراض", row["shown"])
            self.assertTrue(B.every_path(row), brief)

    def test_the_jobs_brief_asks_for_its_dining_room(self):
        self.assertEqual([r["evidence"] for r in dining(JOB)], ["ومقلط"])

    def test_no_row_where_none_is_asked_or_another_row_holds_it(self):
        for brief in NO_DINING:
            self.assertEqual(dining(brief), [], brief)
        self.assertEqual([(r["family"], r["expected"]) for r in B.extract("فيلا فيها مقلطين")
                          if r["metric"] == "stated_room_count"], [("dining", 2)])
        self.assertEqual([r["family"] for r in B.extract("فيلا فيها مقلط 5 × 6 م")
                          if r["metric"] == "stated_room_size_m"], ["dining"])

    def test_the_review_holds_the_design_to_it(self):
        row = dining("فيلا فيها مقلط")[0]

        def model(*rooms):
            return {"floors": {"0": {"rooms": [dict(r, rect=[0, 0, 4, 5]) for r in rooms]}}}

        named = model({"name": "غرفة الطعام", "role": "living"}, {"name": "مطبخ", "role": "kitchen"})
        by_role = model({"name": "Dining", "role": "dining"})
        none = model({"name": "صالة", "role": "living"}, {"name": "مطبخ", "role": "kitchen"})
        self.assertEqual(B.check(named, [row], "فيلا فيها مقلط")[0], [])
        self.assertEqual(B.check(by_role, [row], "فيلا فيها مقلط")[0], [])
        blocking, _ = B.check(none, [row], "فيلا فيها مقلط")
        self.assertEqual(len(blocking), 1)

    def test_the_quick_path_holds_it(self):
        import acs_workspace_service as S
        rows = S.stated_rows({"brief": "فيلا دورين فيها مجلس ومقلط ومطبخ", "requirements": []})
        self.assertEqual([r["evidence"] for r in rows if r.get("key") == "dining"], ["ومقلط"])


class PageReadsAlike(unittest.TestCase):
    def test_room_totals_and_stated_rooms_match(self):
        briefs = [JOB, "فيلا دورين.\n\n" + JOB[JOB.index("نوع المشروع"):]] + [b for b, _ in DINING] + list(NO_DINING) \
            + [b for b, _ in SLIPS]
        page = node("import fs from 'node:fs';import {roomTotals,statedRooms} from './public/app/core/brief-program.mjs';"
                    "const b=JSON.parse(fs.readFileSync(0,'utf8'));process.stdout.write(JSON.stringify(b.map(x=>["
                    "roomTotals(x).filter(r=>['bedroom','bathroom'].includes(r.family)).map(r=>[r.family,r.expected,r.evidence]),"
                    "statedRooms(x).filter(r=>r.key==='dining').map(r=>[r.metric,r.evidence,r.shown])])))", briefs)
        for brief, (totals, rooms) in zip(briefs, page):
            mine = [[r["family"], r["expected"], r["evidence"]] for r in B.extract(brief)
                    if r["metric"] == "stated_room_count" and r["family"] in ("bedroom", "bathroom")]
            self.assertEqual(sorted(totals), sorted(mine), brief)
            # FB-04: «بدون مقلط» is a row too, a dining room that is not drawn, on both readers.
            self.assertEqual(rooms, [[r["metric"], r["evidence"], r["shown"]] for r in B.extract(brief)
                                     if r.get("key") == "dining"
                                     and r["metric"] in ("stated_space_present", "stated_space_absent")], brief)
        self.assertEqual([[m for m, _, _ in rooms] for _, rooms in page][briefs.index("فيلا بدون مقلط")],
                         ["stated_space_absent"])


# D1-82: a brief stating 95 room sizes kept 80 rows and listed 40 before the design started; nothing
# said the rest. The rows not read, and those the list has no room for, are now said and counted.
# the storeys and 95 rooms, the last one with the full stop right after its size: 96 rows, 80 of them read
LONG = "فيلا دورين. " + "، ".join("غرفة ملابس 4 × %.2f" % (3 + n / 100) for n in range(95)) + "."


class SilentCaps(unittest.TestCase):
    def test_rows_past_the_cap_are_counted(self):
        self.assertEqual(len(B.extract(LONG)), B.MAX_ROWS)
        self.assertEqual(B.left_unread(LONG), 16)
        self.assertEqual(B.left_unread("فيلا دورين. مجلس 5 × 4 م."), 0)

    def test_the_review_says_them_first(self):
        _, advisory = B.check({"levels": [], "floors": {}}, B.extract(LONG), LONG)
        self.assertEqual(advisory[0]["requirement_id"], "brief-unread")
        self.assertIn("عددها 16", advisory[0]["message"])
        short = "فيلا دورين. مجلس 5 × 4 م."
        _, advisory = B.check({"levels": [], "floors": {}}, B.extract(short), short)
        self.assertNotIn("brief-unread", [a["requirement_id"] for a in advisory])

    def test_the_confirmation_counts_what_it_does_not_list(self):
        import acs_designer_workspace as DW
        held = DW.held_rows({"action": "design_rows", "brief": LONG})
        self.assertEqual(len(held), DW.HELD_LISTED)
        self.assertEqual(held[-1]["label"], "بنود لم نقرأها")
        self.assertIn("عددها 16", held[-1]["shown"])
        self.assertEqual(held[-2]["label"], "بنود أخرى")
        row = {"label": "a", "shown": "b"}
        listed = DW.held_listed([row] * 81)
        self.assertEqual((len(listed), listed[-1]["label"]), (40, "بنود أخرى"))
        self.assertIn("عددها 42", listed[-1]["shown"])          # 39 listed + 42 counted = 81
        few = [{"label": "a", "shown": "b"}] * 5
        self.assertEqual(DW.held_listed(few), few)
        self.assertEqual(DW.held_listed([{"label": "a", "shown": "b"}] * 40), [{"label": "a", "shown": "b"}] * 40)


# Readiness D1-41: everyday Saudi words were left unread: «غرفة سواق وغرفة شغالة» had no row for either
# room, «كراج لسيارتين» no parking count, «ديوانية ٦ في ٨» no majlis size.
SAUDI = [
    ("ابي فيلا دورين فيها غرفة سواق وغرفة شغالة ومجلس حريم", ("stated_space_present", "driver_room")),
    ("ابي فيلا دورين فيها غرفة سواق وغرفة شغالة ومجلس حريم", ("stated_space_present", "maid_room")),
    ("ابي بيت دورين ٤ غرف نوم و٣ حمامات وغرفة للشغاله", ("stated_space_present", "maid_room")),
]


class SaudiWords(unittest.TestCase):
    def test_staff_rooms_are_read(self):
        for brief, (metric, key) in SAUDI:
            self.assertIn((metric, key), [(r["metric"], r.get("key")) for r in B.extract(brief)], brief)

    def test_a_garage_counts_the_cars(self):
        for brief, n in (("ابي فيلا دورين وكراج لسيارتين", 2), ("فيلا دورين وجراج يكفي 3 سيارات", 3),
                         ("فيلا دورين، الكراج لعدد 4 سيارات", 4)):
            got = [r["expected"] for r in B.extract(brief) if r["metric"] == "stated_parking_count"]
            self.assertEqual(got, [n], brief)
        self.assertEqual([r for r in B.extract("فيلا دورين بدون كراج لسيارتين") if r["metric"] == "stated_parking_count"], [])

    def test_sizes_of_the_dialect_rooms(self):
        want = {"نبي فيلا دورين وديوانية ٦ في ٨": ("majlis", [6, 8]),
                "فيلا دورين، غرفة للشغالة 3 × 3": ("maid_room", [3, 3]),
                "فيلا دورين، غرفة سواق 3 × 4": ("driver_room", [3, 4]),
                "فيلا دورين، غرفة عاملة 3 × 3": ("maid_room", [3, 3]),
                "فيلا دورين، دريسنج 3 × 2.5": ("dressing", [3, 2.5]),
                "فيلا دورين، أوفيس 4 × 4": ("office", [4, 4])}
        for brief, (family, sides) in want.items():
            rows = [(r.get("family"), r.get("sides")) for r in B.extract(brief) if r["metric"] == "stated_room_size_m"]
            self.assertEqual(rows, [(family, sides)], brief)
        if shutil.which("node"):
            script = ("import {roomSizes} from %s; const out={}; for (const b of %s) out[b]=roomSizes(b).map(r=>[r.role,r.sides]);"
                      "console.log(JSON.stringify(out));") % (json.dumps((ROOT / "public/app/core/brief-program.mjs").as_uri()),
                                                              json.dumps(list(want), ensure_ascii=False))
            out = json.loads(subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True,
                                            check=True).stdout)
            for brief, (family, sides) in want.items():
                self.assertEqual(out[brief], [[family, sides]], brief)

    def test_a_drawn_room_of_those_words_is_one_of_them(self):
        self.assertTrue(re.search(B.FAMILIES["maid_room"][1], B.plain("غرفة الشغالة")))
        self.assertTrue(re.search(B.FAMILIES["driver_room"][1], B.plain("غرفة السواق")))
        self.assertTrue(re.search(B.FAMILIES["majlis"][1], B.plain("الديوانية")))
        self.assertTrue(re.search(B.FAMILIES["maid_room"][1], B.plain("غرفة العاملة")))
        self.assertTrue(re.search(B.FAMILIES["dressing"][1], B.plain("دريسنج")))
        self.assertTrue(re.search(B.FAMILIES["office"][1], B.plain("الأوفيس")))

    def test_a_workers_room_is_not_the_maids(self):
        # «غرفة عمال» (a workers' room) is not «غرفة عاملة» (a maid's room).
        self.assertEqual([r for r in B.extract("مستودع وغرفة عمال 4 × 5") if r.get("family") == "maid_room"], [])
        self.assertIsNone(re.search(B.FAMILIES["maid_room"][1], B.plain("سكن العمال")))


# FB-46 (live check of 16 Dec on 48368f71): a sentence with a ruling-out clause held its room counts
# back on the page (only the vague «راجع الشرط أو نطاق العدد…» was asked) while the server read them.
# A ruling-out clause that holds no number qualifies only what it names; both readers keep the count.
# One that holds a number, or a sentence with another qualifier, is still asked about.
RULED_KEEP = {"فيلا دورين 5 غرف نوم وبدون قبو": 5,
              "فيلا دورين فيها 5 غرف نوم، بدون غرفة خادمة": 5,
              "فيلا دورين خمس غرف نوم ولا يوجد مجلس": 5,
              "بدون قبو، فيلا دورين 4 غرف نوم": 4,
              "فيلا دورين ٤ غرف نوم بلا مسبح": 4,
              "فيلا أرضي وأول وثاني، بدون دور ثالث، 6 غرف نوم": 6,
              "فيلا دورين 5 غرف نوم بدون قبو ولا ملحق": 5}
# A number in it, another qualifier, a count's scope («لا تشمل») or a second item joined to it
# («بدون قبو وملحق علوي»: is the annex ruled out too?).
RULED_ASKED = ("فيلا 5 غرف نوم او 6 بدون قبو", "فيلا دورين 5 غرف نوم بدون ثلاث حمامات",
               "فيلا 5 غرف نوم لا تشمل غرفة الخادمة", "فيلا دورين 5 غرف نوم بدون قبو وملحق علوي")


class RuledOutClause(unittest.TestCase):
    def page(self, briefs):
        script = ("import {analyzeBrief} from %s; const out={}; for (const b of JSON.parse(require_input())) {const a=analyzeBrief(b);"
                  "out[b]={beds:a.candidates.filter(r=>r.metric==='room_count'&&r.role==='bedroom').map(r=>Number(r.expected)),asked:a.questions.length};}"
                  "console.log(JSON.stringify(out));") % json.dumps((ROOT / "public/app/core/brief-program.mjs").as_uri())
        script = script.replace("require_input()", "require('node:fs').readFileSync(0,'utf8')").replace(
            "import {analyzeBrief}", "import {createRequire} from 'node:module'; const require=createRequire(import.meta.url); import {analyzeBrief}")
        return node(script, list(briefs))

    def test_the_count_beside_it_is_read_on_both(self):
        out = self.page(RULED_KEEP)
        for brief, n in RULED_KEEP.items():
            self.assertEqual(counts(brief), [("bedroom", n)], brief)
            self.assertEqual(out[brief], {"beds": [n], "asked": 0}, brief)

    def test_a_number_in_it_or_another_qualifier_is_still_asked(self):
        out = self.page(RULED_ASKED)
        for brief in RULED_ASKED:
            self.assertEqual(out[brief]["beds"], [], brief)
            self.assertGreater(out[brief]["asked"], 0, brief)

    def test_the_ruled_out_item_is_still_ruled_out(self):
        rows = B.extract("فيلا دورين 5 غرف نوم وبدون قبو")
        self.assertTrue(any(r["metric"] == "stated_space_absent" and r.get("key") == "basement" for r in rows))


if __name__ == "__main__":
    unittest.main()
