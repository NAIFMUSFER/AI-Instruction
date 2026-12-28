"""The bedrooms and bathrooms a brief asks for, read whole (phone audit FV-1), and a
chat edit that resizes two rooms in one sentence (phone audit FA-2).

FV-1, 2026-12-08: the villa brief «فيلا دورين. الأرضي: مجلس رجال 5.75 × 5.50 ومطبخ 4 × 3.5
ودورة مياه للضيوف وغرفة سائق بحمام. الأول: غرفة نوم رئيسية بحمامها، وثلاث غرف نوم،
وحمامين.» was read as 3 bedrooms (only «ثلاث غرف نوم») and 2 bathrooms (only «حمامين»).
It asks for 4 family bedrooms (the master and three more); the driver's room is a staff
room, not a bedroom; its bathrooms and WCs are 5 (the master's, the driver's, two, the
guests' WC), counted as the review counts them (acs_brief_check FAMILIES["bathroom"]: a
WC and an en-suite are bathrooms, as the villa program's own total is).
- The server reader (acs_brief_check._totals) and the page's (brief-program.mjs
  roomTotals) read the same rows; a minimum («على الأقل») or a total the words leave open
  is a bound ("min", "about"), never an exact count that blocks approval.
- A staff room drawn as a bedroom («غرفة السائق», role bedroom) is counted as the staff
  room it is, in the review, the plan check and the floor program.
- The villa fields: readVilla and the AI reading's programFields fill the totals.

Study corpus, 2026-12-10: a bathroom count said whole after it («و6 دورات مياه بالمجموع») or
after the bedrooms («والمجموع 4 غرف نوم و5 حمامات») is the total; bedrooms counted in clauses
each headed by its floor («الأرضي … و3 غرف نوم، والأول 3 غرف نوم») add up; «بأربع غرف نوم»
is a count, and «و4 غرف نوم ماستر» four masters, not one more; a count is a stated size's
only when the size is said with it, not across another room («و3 غرف نوم وصالة عائلية ودرج
4.1 × 3.4 م»). The page reads them alike.

FA-2: «غيّر مقاس المطبخ إلى 4 × 3.5 والصالة إلى 6 × 5» changed the living room only. The
verb «غيّر» without its shadda is «غير» (other than), so the kitchen was read as ruled out.

Offline: no network, no paid calls. Node runs the page's own reader.
Run: python3 tests/remediation/test_brief_counts.py
"""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

import acs_brief_check as BC  # noqa: E402
from acs_floor_program import level_role_count  # noqa: E402
from acs_plan_review import _program  # noqa: E402

VILLA = ("فيلا دورين. الأرضي: مجلس رجال 5.75 × 5.50 ومطبخ 4 × 3.5 ودورة مياه للضيوف وغرفة سائق بحمام. "
         "الأول: غرفة نوم رئيسية بحمامها، وثلاث غرف نوم، وحمامين.")

# brief → {family: (expected, bound)} of its building-wide rows
READINGS = {
    VILLA: {"bedroom": (4, None), "bathroom": (5, None)},
    "فيلا: ماستر + ٣ غرف، و٣ حمامات": {"bedroom": (4, None), "bathroom": (3, None)},
    "فيلا: ماستر + 3 غرف، و3 حمامات": {"bedroom": (4, None), "bathroom": (3, None)},
    "شقة: غرفة نوم رئيسية وغرفتين، وحمامين": {"bedroom": (3, None), "bathroom": (2, None)},
    "غرفة نوم رئيسية بحمامها، و3 غرف نوم، و2 حمامات": {"bedroom": (4, None), "bathroom": (3, None)},
    "غرفة نوم رئيسية بحمامها، و٣ غرف نوم، وحمامين ودورة مياه للضيوف": {"bedroom": (4, None), "bathroom": (4, None)},
    "فيلا على الأقل ٤ غرف نوم و٣ حمامات": {"bedroom": (4, "min"), "bathroom": (3, None)},
    "فيلا حوالي ٤ غرف نوم": {"bedroom": (4, "about")},
    "ثلاث غرف نوم فأكثر": {"bedroom": (3, "min")},
    "أربع غرف نوم بما فيها الماستر": {"bedroom": (4, None)},
    "٤ غرف نوم (منها ماستر)": {"bedroom": (4, None)},
    "غرفة ماستر من ضمن ٤ غرف نوم": {"bedroom": (4, None)},
    "غرفة نوم ماستر وثلاث غرف نوم أخرى": {"bedroom": (4, None)},
    "غرفة خادمة وغرفة سائق وثلاث غرف نوم وحمامين": {"bedroom": (3, None), "bathroom": (2, None)},
    "ثلاث غرف نوم، غرفة نوم للخادمة، وحمامين": {"bedroom": (3, None), "bathroom": (2, None)},
    "فيلا 5 غرف نوم منها جناح الوالدين، و6 دورات مياه بما فيها دورة مياه الضيوف": {"bedroom": (5, None), "bathroom": (6, None)},
    "حمام سباحة و3 حمامات": {"bathroom": (3, None)},
    "ثلاث غرف نوم كل غرفة بحمام، وحمامين للضيوف، و3 حمامات": {"bedroom": (3, None), "bathroom": (5, "min")},
    # A flat's own counts are not the building's, and two different totals are not read.
    "أبغى شقتين في كل دور، لكل شقة 3 غرف نوم.": {},
    "عمارة ثلاثة أدوار، شقتين في كل دور، كل شقة: غرفة نوم رئيسية بحمامها وثلاث غرف نوم وحمامين": {},
    "كل شقة فيها 3 غرف نوم، وفي الدور الأرضي مجلس و٣ دورات مياه": {"bathroom": (3, None)},
    "أربع غرف نوم؛ ٣ غرف نوم": {},
    # Study corpus 2026-12-10. Bathrooms said per floor stay a lower bound: «كل واحد بدورة مياه»
    # may hold more than one.
    "فيلا: الأرضي مجلس و3 غرف نوم ودورتين مياه، والأول 3 غرف نوم ودورتين مياه.": {"bedroom": (6, None), "bathroom": (2, "min")},
    "فيلا: الأرضي غرفتين نوم، والأول 4 غرف نوم.": {"bedroom": (6, None)},
    "فيلا: وغرفة خادمة و3 غرف نوم وصالة عائلية ودرج 4.1 × 3.4 م، و6 دورات مياه بالمجموع": {"bedroom": (3, None), "bathroom": (6, None)},
    "فيلا: غرفة نوم رئيسية بحمامها، وغرفة سائق بحمام، والمجموع 4 غرف نوم و5 حمامات": {"bedroom": (4, "min"), "bathroom": (5, None)},
    "استراحة بأربع غرف نوم ومجلس: و4 غرف نوم ماستر كل غرفة 5 × 6 م": {"bedroom": (4, None)},
    "فيلا: 3 غرف نوم ماستر": {"bedroom": (3, None)},
    # A whole of one or of eleven and more, in the words Arabic says it in; one room merely named is no count.
    "فيلا. المجموع غرفة نوم واحدة. المجموع حمام واحد.": {"bedroom": (1, None), "bathroom": (1, None)},
    "فيلا. المجموع 12 حمامًا ودورة مياه.": {"bathroom": (12, None)},
    "فيلا، غرفة نوم واحدة وحمام واحد": {}, "عمارة، كل شقة المجموع غرفة نوم واحدة": {},
    # A total that meets a least said before it is the count; one below it is asked about.
    "فيلا، ٤ غرف نوم على الأقل. المجموع 5 غرف نوم.": {"bedroom": (5, None)},
    "فيلا، ٤ غرف نوم على الأقل. المجموع 3 غرف نوم.": {}, "فيلا، ٤ غرف نوم. المجموع 5 غرف نوم.": {},
}


def totals(brief):
    return {r["family"]: (r["expected"], r.get("bound")) for r in BC.extract(brief)
            if r["metric"] == "stated_room_count" and r.get("family") in ("bedroom", "bathroom") and r.get("level") is None}


def node(script, payload):
    path = shutil.which("node")
    assert path is not None, "node runs the page's own reader"
    out = subprocess.run([path, "--input-type=module", "-e", script], input=json.dumps(payload).encode(),
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=ROOT, timeout=120)
    assert out.returncode == 0, out.stderr.decode()
    return json.loads(out.stdout)


def room(i, role, name, x=0):
    return {"id": "r%d" % i, "role": role, "name": name, "unit_id": "villa", "rect": [x, 0, 3, 3]}


def villa(ground_extra=(), first_drop=0):
    ground = [room(1, "majlis", "مجلس رجال"), room(2, "kitchen", "مطبخ", 3), room(3, "wc", "دورة مياه الضيوف", 6),
              room(4, "bedroom", "غرفة السائق", 9), room(5, "bathroom", "حمام السائق", 12), *ground_extra]
    first = [room(6, "master_bedroom", "غرفة النوم الرئيسية"), room(7, "ensuite", "حمام الماستر", 3),
             room(8, "bedroom", "غرفة نوم 1", 6), room(9, "bedroom", "غرفة نوم 2", 9), room(10, "bedroom", "غرفة نوم 3", 12),
             room(11, "bathroom", "حمام 1", 15), room(12, "bathroom", "حمام 2", 18)]
    first = first[:len(first) - first_drop]
    return {"site": {"w": 30, "d": 30}, "levels": [{"index": 0, "template": "g"}, {"index": 1, "template": "f"}],
            "floors": {"g": {"rooms": ground}, "f": {"rooms": first}}}


def review(model, brief):
    return {r["family"]: BC._measure(model, r, set(), brief)[:2] for r in BC.extract(brief)
            if r["metric"] == "stated_room_count" and r.get("family") in ("bedroom", "bathroom")}


class BedAndClassCounts(unittest.TestCase):
    def test_attached_bed_counts_and_classroom_totals_method_agree_with_the_page(self):
        cases = {
            "مستشفى عام بـ170 سرير، قبو و4 أدوار.": [["bed", 170, "بـ170 سرير"]],
            "🏥 مستشفى بـ١٧٠ سريرًا": [["bed", 170, "بـ١٧٠ سريرًا"]],
            "مستشفى ب٣٢ سرير": [["bed", 32, "ب٣٢ سرير"]],
            "مستشفى ب١٧٠ سرير، و١٢٠ سرير": [],
            "مستشفى بدون بـ١٧٠ سرير": [],
            "لا أريد مستشفى بـ١٧٠ سرير": [],
            "بدون مستشفى ب٧٠ سرير": [],
            "مستشفى بـ١٧٠ م² و١٧ سرير": [["bed", 17, "و١٧ سرير"]],
            "مستشفى بـ١٫٥ سرير": [],
            "مستشفى بـ٣٢ سرير لكل شقة": [],
            "مستشفى عام بـ١٢ سرير لكل جناح": [],
            "مستشفى خاص بـ١٢ سرير في كل طابق": [],
            "مستشفى وفندق بـ١٠ سرير": [],
            "فندق بـ١٠ سرير": [],
            "شقة بـ١٢ سرير": [],
            "روضة ١٢ فصلًا، ٣ أفنية، في كل فناء ٤ فصول": [["classroom", 12, "١٢ فصلًا"]],
            "مدرسة 20 فصل، 4 أفنية، لكل فناء 5 فصول": [["classroom", 20, "20 فصل"]],
            "روضة 15 فصل لحوالي 450 طفل: ثلاث أفنية سداسية، في كل فناء خمس أضلاع فيها خمس فصول":
                [["classroom", 15, "15 فصل"]],
            "مدرسة 12 فصل، 3 أفنية، في كل فناء 5 فصول": [],
            "مدرسة 12 فصل، 3 أفنية، في كل فناء 4 فصول، والمجموع 13 فصل": [],
            "معهد في كل طابق 12 فصل، 3 أفنية، في كل فناء 4 فصول": [],
            "مدرسة 12 فصل، 3 أفنية، و4 فصول": [],
            "مدرسة 12 فصل، بدون 3 أفنية، في كل فناء 4 فصول": [],
            "مدرسة 12 فصل، 3 أفنية، في كل فناء المجموع 4 فصول": [],
            "مدرسة 12 فصل، 3 أفنية، في كل فناء 4 مختبرات": [["classroom", 12, "12 فصل"]],
        }
        page = node("import fs from 'node:fs';import {statedRooms} from './public/app/core/brief-program.mjs';"
                    "const b=JSON.parse(fs.readFileSync(0,'utf8'));process.stdout.write(JSON.stringify(b.map(text=>"
                    "statedRooms(text).filter(r=>['bed','classroom'].includes(r.family)).map(r=>"
                    "[r.family,r.expected,r.evidence,r.source_span]))));", list(cases))
        self.assertEqual(len(page), len(cases))
        for (text, expected), parsed in zip(cases.items(), page):
            with self.subTest(text=text):
                found = [[r["family"], r["expected"], r["evidence"], r["source_span"]] for r in BC.extract(text)
                         if r["metric"] == "stated_room_count" and r["family"] in ("bed", "classroom")]
                self.assertEqual([r[:3] for r in found], expected)
                self.assertEqual(found, parsed)
                for _, _, evidence, span in found:
                    self.assertEqual(text[span["start"]:span["end"]], evidence)


class Reading(unittest.TestCase):
    def test_the_villa_brief_is_four_bedrooms_and_five_bathrooms(self):
        rows = {r["family"]: r for r in BC.extract(VILLA) if r["metric"] == "stated_room_count"}
        self.assertEqual(rows["bedroom"]["expected"], 4)
        self.assertEqual(rows["bedroom"]["evidence"], "غرفة نوم رئيسية بحمامها، وثلاث غرف نوم")
        self.assertEqual(rows["bathroom"]["expected"], 5)
        self.assertNotIn("bound", rows["bedroom"])
        for row in rows.values():
            span = row["source_span"]
            self.assertEqual(VILLA[span["start"]:span["end"]], row["evidence"])

    def test_variants(self):
        for brief, want in READINGS.items():
            self.assertEqual(totals(brief), want, brief)

    def test_the_page_reads_the_same_rows(self):
        keys = ("family", "expected", "bound", "level", "evidence", "source_span", "shown")
        briefs = list(READINGS) + ["بيت من دورين.\nالدور الأرضي: مجلس وصالة ودورة مياه.\n"
                                   "الدور الأول: غرفة نوم ماستر بحمامها وأربع غرف نوم وحمامين."]
        server = [[{k: r.get(k) for k in keys} for r in BC.extract(b)
                   if r["metric"] == "stated_room_count" and r.get("family") in ("bedroom", "bathroom")] for b in briefs]
        page = node("import fs from 'node:fs';import {roomTotals} from './public/app/core/brief-program.mjs';"
                    "const b=JSON.parse(fs.readFileSync(0,'utf8'));process.stdout.write(JSON.stringify(b.map(x=>roomTotals(x)"
                    ".map(r=>({family:r.family,expected:r.expected,bound:r.bound??null,level:r.level,evidence:r.evidence,"
                    "source_span:r.source_span,shown:r.shown})))));", briefs)
        for brief, s, p in zip(briefs, server, page):
            self.assertEqual(p, s, brief)

    def test_the_page_offers_the_totals_and_fills_the_villa_fields(self):
        out = node("import fs from 'node:fs';import {analyzeBrief} from './public/app/core/brief-program.mjs';"
                   "import {readVilla} from './public/app/core/residential-program.mjs';"
                   "const b=JSON.parse(fs.readFileSync(0,'utf8'));process.stdout.write(JSON.stringify(b.map(x=>{"
                   "const a=analyzeBrief(x);return {rooms:a.candidates.filter(c=>c.metric==='room_count')"
                   ".map(c=>[c.role,c.expected,c.evidence]),questions:a.questions.length,villa:readVilla(x)};})));",
                   [VILLA, "فيلا: ماستر + ٣ غرف و ٣ حمامات", "فيلا فيها غرفة نوم رئيسية وغرفتين",
                    "فيلا على الأقل ٤ غرف نوم", "فيلا حوالي ٤ غرف نوم", "فيلا فيها ٥ غرف نوم وغرفة خادمة وغرفة سائق"])
        self.assertEqual(out[0]["rooms"], [["bedroom", 4, "غرفة نوم رئيسية بحمامها، وثلاث غرف نوم"],
                                           ["bathroom", 5, "ودورة مياه للضيوف وغرفة سائق بحمام. الأول: غرفة نوم رئيسية "
                                                           "بحمامها، وثلاث غرف نوم، وحمامين"]])
        self.assertEqual(out[0]["villa"], {"bedrooms": 4, "bathrooms": 5, "driver": "yes"})
        self.assertEqual(out[1]["rooms"], [["bedroom", 4, "ماستر + ٣ غرف"], ["bathroom", 3, "٣ حمامات"]])
        self.assertEqual(out[2]["rooms"], [["bedroom", 3, "غرفة نوم رئيسية وغرفتين"]])
        # A minimum or a rough count is never offered as an exact total; a stated minimum fills its least.
        self.assertEqual((out[3]["rooms"], out[3]["villa"]), ([], {"bedrooms": 4}))
        self.assertEqual((out[4]["rooms"], out[4]["villa"]), ([], {}))
        self.assertEqual(out[5]["villa"], {"bedrooms": 5, "maid": "yes", "driver": "yes"})

    def test_a_flats_counts_are_added_up_the_same_way(self):
        flat = "عمارة ثلاثة أدوار، شقتين في كل دور، كل شقة: غرفة نوم رئيسية بحمامها وثلاث غرف نوم وحمامين"
        out = node("import fs from 'node:fs';import {analyzeBrief} from './public/app/core/brief-program.mjs';"
                   "import {readResidential} from './public/app/core/residential-program.mjs';"
                   "const b=JSON.parse(fs.readFileSync(0,'utf8'));process.stdout.write(JSON.stringify(b.map(x=>({"
                   "rooms:analyzeBrief(x).candidates.filter(c=>/^room_count/.test(c.metric)).map(c=>[c.metric,c.role,c.expected,c.source]),"
                   "bedrooms:readResidential(x).bedrooms??null}))));",
                   [flat, "عمارة، كل شقة 3 غرف نوم و3 دورات مياه",
                    "عمارة، كل شقة: ثلاث غرف نوم منها رئيسية بدورة مياه، دورتا مياه أخريان", "عمارة، كل شقة حوالي 3 غرف نوم"])
        self.assertEqual(out[0], {"rooms": [["room_count_per_unit", "bedroom", 4, "requested"],
                                            ["room_count_per_unit", "bathroom", 3, "inferred"]], "bedrooms": 4})
        self.assertEqual(out[1]["rooms"], [["room_count_per_unit", "bedroom", 3, "requested"],
                                           ["room_count_per_unit", "bathroom", 3, "inferred"]])
        self.assertEqual(out[2]["rooms"], [["room_count_per_unit", "bedroom", 3, "requested"],
                                           ["room_count_per_unit", "bathroom", 3, "inferred"]])
        self.assertEqual(out[3]["rooms"], [], "a rough count of a flat is not offered as its count")

    def test_the_ai_reading_fills_each_floor_with_what_it_states_or_lists(self):
        def unit(bedrooms, bathrooms, rooms):
            return {"name": "الفيلا", "bedrooms": bedrooms, "bathrooms": bathrooms, "continues_below": False,
                    "rooms": [{"role": r, "name": n, "count": c, "width_m": None, "depth_m": None, "approx": False,
                               "ensuite": e, "note": None} for r, n, c, e in rooms]}
        ground = unit(None, 1, [("majlis", "مجلس رجال", 1, False), ("bathroom", "دورة مياه الضيوف", 1, False),
                                ("driver_room", "غرفة سائق", 1, False), ("bathroom", "حمام السائق", 1, False)])
        first = unit(4, 2, [("bedroom", "غرفة نوم رئيسية", 1, True), ("bathroom", "حمام الرئيسية", 1, False),
                            ("bedroom", "غرف نوم", 3, False), ("bathroom", "حمامين", 2, False)])
        sparse = unit(4, 3, [("bedroom", "غرفة نوم رئيسية", 1, True)])
        program = {"building_type": "villa", "levels": [{"name": "الأرضي", "use": "residential", "units": [ground]},
                                                        {"name": "الأول", "use": "residential", "units": [first]}],
                   "site": {"width_m": 20, "depth_m": 25, "street_sides": ["N"], "street_width_m": None,
                            "setbacks_m": {}, "footprint": {"width_m": None, "depth_m": None}},
                   "parking": {"placement": None, "count": None}, "core": {}, "city": None}
        out = node("import fs from 'node:fs';import {programFields} from './public/app/core/brief-reader.mjs';"
                   "const ps=JSON.parse(fs.readFileSync(0,'utf8'));process.stdout.write(JSON.stringify(ps.map(p=>programFields(p).villa)));",
                   [program, dict(program, levels=[program["levels"][0], dict(program["levels"][1], units=[sparse])])])
        # Stated «1» on the ground floor beside two listed: 2; the first floor lists 3.
        self.assertEqual(out[0], {"bedrooms": 4, "master": "yes", "bathrooms": 5, "maid": None, "driver": "yes"})
        # A floor that states more than it lists counts what it states.
        self.assertEqual((out[1]["bedrooms"], out[1]["bathrooms"]), (4, 5))


class NamedApartmentCounts(unittest.TestCase):
    brief = ("عمارة فيها في كل دور شقتان مختلفتان.\n"
             "الشقة الأمامية\n- مجلس للضيوف. جناح رئيسي يحتوي على غرفة نوم وحمام.\n"
             "- غرفتا نوم إضافيتان، مقاس كل غرفة تقريبًا ٤ × ٣٫٥ م.\n"
             "الشقة الخلفية\n- غرفة نوم رئيسية.\n- غرفة نوم ثانية.\n"
             "- لا أحتاج مجلس ضيوف منفصلًا في هذه الشقة.")

    def test_the_page_and_server_agree_about_two_different_flats(self):
        other = ("عمارة شقتان في كل دور. الشقة الأمامية فيها أربع غرف نوم. "
                 "الشقة الخلفية أصغر، فيها غرفتا نوم ومكتب، بلا مجلس ضيوف منفصل.")
        texts = [self.brief, other, other.replace("شقتان في كل دور", "شقتان في كل دور وفي كل دور شقتان"),
                 self.brief.replace("في هذه الشقة", "في هذا المشروع"),
                 (ROOT / "tests/fixtures/briefs/west-core-apartment-ar.txt").read_text(encoding="utf8")]
        self.assertFalse(BC.unclear_items(other))
        self.assertTrue(any(r.get("flat_scope") == "rear" and r.get("family") == "majlis"
                            and r["expected"] == 0 for r in BC.extract(other)))
        page = node("import fs from 'node:fs';import {roomTotals,unclearItems} from './public/app/core/brief-program.mjs';"
                    "const b=JSON.parse(fs.readFileSync(0,'utf8'));process.stdout.write(JSON.stringify(b.map(text=>"
                    "[roomTotals(text).filter(r=>r.family==='bedroom').map(r=>[r.flat_scope??null,r.expected,r.evidence]),"
                    "unclearItems(text).map(r=>r.id)])));", texts)
        for text, parsed in zip(texts, page):
            counts = [[r.get("flat_scope"), r["expected"], r["evidence"]] for r in BC.extract(text)
                      if r.get("family") == "bedroom" and r["metric"] == "stated_room_count"]
            self.assertEqual(parsed, [counts, [u[0] for u in BC.unclear_items(text)]])

    def test_scope_is_checked_for_each_flat_on_each_floor(self):
        rows = {(r["family"], r["flat_scope"]): r for r in BC.extract(self.brief) if "flat_scope" in r}
        self.assertEqual({k: r["expected"] for k, r in rows.items()},
                         {("bedroom", "front"): 3, ("bedroom", "rear"): 2, ("majlis", "rear"): 0})
        self.assertEqual(BC.unclear_items(self.brief), [])
        model = villa()
        model["meta"] = {"acs_apartment": {"street_edge": "N", "unit_edges": {"a": "N", "b": "S"}}}
        for floor in model["floors"].values():
            floor["rooms"] = [dict(room(i, "bedroom", "غرفة نوم", i * 3), unit_id="a" if i < 3 else "b")
                              for i in range(5)] + [dict(room(5, "majlis", "مجلس", 15), unit_id="a")]

        def issues():
            return {k for k, r in rows.items() if BC._measure(model, r, set(), self.brief)[0] == "mismatch"}

        self.assertFalse(issues())
        # Moving one bedroom to the other apartment keeps the total unchanged.
        first = model["floors"]["f"]["rooms"]
        first[2]["unit_id"] = "b"
        self.assertEqual(issues(), {("bedroom", "front"), ("bedroom", "rear")})
        first[2]["unit_id"] = "a"
        first[-1]["unit_id"] = "b"
        self.assertEqual(issues(), {("majlis", "rear")})
        del model["meta"]
        self.assertEqual(issues(), set(rows))

    def test_new_room_counts_are_read_and_unrelated_or_ambiguous_briefs_keep_their_checks(self):
        other = "عمارة في كل دور شقتان. الشقة الأمامية فيها ٤ غرف نوم. الشقة الخلفية فيها ثلاث غرف نوم."
        self.assertEqual({r["flat_scope"]: r["expected"] for r in BC.extract(other) if "flat_scope" in r},
                         {"front": 4, "rear": 3})
        for text in [self.brief.replace("في كل دور شقتان", "في كل دور ثلاث شقق"),
                     self.brief.replace("الشقة الخلفية", "الشقة الأمامية"),
                     self.brief + "\nالمجموع ١٩ غرفة نوم.", "فيلا ٤ غرف نوم. لا أحتاج مجلس ضيوف منفصلًا في هذه الشقة."]:
            self.assertFalse(any("flat_scope" in r and r["family"] == "bedroom" for r in BC.extract(text)))
        self.assertTrue(BC.unclear_items("لا أحتاج مجلس ضيوف منفصلًا في هذه الشقة."))
        self.assertTrue(BC.unclear_items(self.brief.replace("في هذه الشقة", "في هذا المشروع")))
        self.assertTrue(BC.unclear_items(self.brief.replace("في كل دور شقتان", "في كل دور ثلاث شقق")))
        self.assertIn("majlis", {r.get("key") for r in BC.absent_rows("عمارة بدون مجلس.")})


class Review(unittest.TestCase):
    def test_a_drivers_room_drawn_as_a_bedroom_is_not_a_family_bedroom(self):
        self.assertEqual(review(villa(), VILLA), {"bedroom": ("ok", ""), "bathroom": ("ok", "")})
        self.assertEqual(BC.staff_role({"role": "bedroom", "name": "غرفة السائق"}), "driver_room")
        self.assertEqual(BC.staff_role({"role": "bedroom", "name": "غرفة نوم العاملة"}), "maid_room")
        self.assertIsNone(BC.staff_role({"role": "bedroom", "name": "غرفة نوم 1"}))
        self.assertIsNone(BC.staff_role({"role": "bathroom", "name": "حمام السائق"}))
        self.assertTrue(BC.in_family({"role": "bedroom", "name": "غرفة السائق"}, "driver_room"))
        self.assertFalse(BC.in_family({"role": "bedroom", "name": "غرفة السائق"}, "bedroom"))

    def test_an_exact_count_holds_both_ways(self):
        status, message = review(villa(first_drop=1), VILLA)["bathroom"]
        self.assertEqual((status, message), ("mismatch", "عدد الحمامات ودورات المياه: طلبتَ 5، وفي التصميم 4."))
        status, _ = review(villa(ground_extra=[room(13, "bedroom", "غرفة الضيوف", 15)]), VILLA)["bedroom"]
        self.assertEqual(status, "mismatch")

    def test_a_minimum_blocks_only_fewer_and_a_rough_count_never(self):
        brief = "فيلا على الأقل ٤ غرف نوم"
        self.assertEqual(review(villa(ground_extra=[room(13, "bedroom", "غرفة الضيوف", 15)]), brief)["bedroom"], ("ok", ""))
        self.assertEqual(review(villa(), brief)["bedroom"], ("ok", ""))
        status, message = review(villa(first_drop=4), brief)["bedroom"]
        self.assertEqual(status, "mismatch")
        self.assertIn("4 على الأقل", message)
        status, message = review(villa(first_drop=4), "فيلا حوالي ٤ غرف نوم")["bedroom"]
        self.assertEqual(status, "note")
        self.assertIn("نحو 4", message)

    def test_the_plan_check_and_the_floor_program_count_the_staff_room_as_one(self):
        model = {"site": {"w": 30, "d": 25}, "floor_height": 3.2, "wall_h": 3, "wall_t": .2,
                 "levels": [{"index": 0, "template": "g"}],
                 "floors": {"g": {"rooms": [room(1, "entrance", "المدخل"), room(2, "corridor", "الممر", 3),
                                            room(3, "bedroom", "غرفة نوم 1", 6), room(4, "bedroom", "غرفة نوم 2", 9),
                                            room(5, "bedroom", "غرفة السائق", 12)]}}}

        def issues(role, expected):
            return _program(model, "فيلا", [{"id": "n", "metric": "room_count", "role": role, "expected": expected,
                                             "source": "inferred", "confirmed": True}])
        self.assertEqual(issues("bedroom", 2), [])
        self.assertEqual(issues("driver_room", 1), [])
        self.assertEqual([i["code"] for i in issues("bedroom", 3)], ["REQUIREMENT_MISMATCH"])
        self.assertEqual((level_role_count(model, 0, "bedroom"), level_role_count(model, 0, "driver_room")), (2, 1))


class ChatEditSizes(unittest.TestCase):
    """FA-2: every room a resize request names is read, whatever the verb."""
    REQUESTS = {
        "غيّر مقاس المطبخ إلى 4 × 3.5 والصالة إلى 6 × 5": [("kitchen", [4.0, 3.5]), ("living", [6.0, 5.0])],
        "غير مقاس المطبخ إلى 4 × 3.5 والصالة إلى 6 × 5": [("kitchen", [4.0, 3.5]), ("living", [6.0, 5.0])],
        "لو سمحت غير المطبخ إلى 4 × 3.5": [("kitchen", [4.0, 3.5])],
        "كبّر المطبخ إلى ٤٫٥ × ٣٫٥": [("kitchen", [4.5, 3.5])],
        "خلّ المطبخ 4.5 في 3.5 والمجلس 6 في 5": [("kitchen", [4.5, 3.5]), ("majlis", [6.0, 5.0])],
        "المطبخ يصير ٤ × ٣٫٥ والصالة ٥ × ٤": [("kitchen", [4.0, 3.5]), ("living", [5.0, 4.0])],
        "غير أبعاد الصالة إلى ٦ × ٥": [("living", [6.0, 5.0])],
        # «من غير», «بدون» and «غير» (other than) before a room still rule it out.
        "كل الغرف غير المطبخ 4 × 4": [],
        "من غير المطبخ إلى 4 × 3.5": [],
        "بدون مطبخ 4 × 3.5": [],
    }

    def test_the_request_reader_reads_every_room(self):
        for text, want in self.REQUESTS.items():
            got = [(r["family"], r["sides"]) for r in BC.request_rows(text) if r["metric"] == "stated_room_size_m"]
            self.assertEqual(got, want, text)

    def test_the_page_reads_the_same_sizes(self):
        texts = list(self.REQUESTS)
        page = node("import fs from 'node:fs';import {roomSizes} from './public/app/core/brief-program.mjs';"
                    "const b=JSON.parse(fs.readFileSync(0,'utf8'));process.stdout.write(JSON.stringify(b.map(x=>roomSizes(x)"
                    ".map(r=>r.evidence))));", texts)
        for text, evidence in zip(texts, page):
            self.assertEqual(evidence, [r["evidence"] for r in BC.extract(text) if r["metric"] == "stated_room_size_m"], text)

    def test_the_edit_follows_both_rooms(self):
        brief = "فيلا دور واحد: مطبخ 3 × 3 وصالة 5 × 5 ومجلس 5 × 4.5"
        rows = [r for r in BC.extract(brief) if r["metric"] == "stated_room_size_m"]
        model = {"floors": {"level_0": {"rooms": []}}, "levels": [{"template": "level_0"}]}
        for text, want in self.REQUESTS.items():
            if not want:
                continue
            _, after, changes = BC.follow_chat_request(model, model, brief, rows, text)
            self.assertEqual([c[0] for c in changes], ["مقاس " + BC.FAMILIES[f][2] for f, _ in want], text)
            sides = {r["family"]: r["sides"] for r in after if r["metric"] == "stated_room_size_m"}
            for family, new in want:
                self.assertEqual(sides[family], new, text)



class MasterOrTheOthers(unittest.TestCase):
    """Final audit FV-1 follow-up (2026-12-09): a size after «غير الماستر» or after «… وثلاث غرف
    نوم أخرى» is the other bedrooms', never the master's (clear sizes are the owner's rule)."""
    BRIEFS = {
        "فيلا دورين، غرفة نوم ماستر 5 × 4.5 وغرفة نوم غير الماستر 4 × 4":
            [("bedroom", True, [5.0, 4.5], 1), ("bedroom", None, [4.0, 4.0], 1)],
        "فيلا دورين، غرفة نوم ماستر وثلاث غرف نوم أخرى 4 × 4": [("bedroom", None, [4.0, 4.0], 3)],
        # Still the master's: its own words, its dressing room, «منها رئيسية».
        "غرفة نوم رئيسية بغرفة ملابس 5 × 4": [("bedroom", True, [5.0, 4.0], 1)],
        "ثلاث غرف نوم منها رئيسية 4.5 × 4 م": [("bedroom", True, [4.5, 4.0], 1)],
        "غرفة النوم الرئيسية 5 × 4 وغرفتين نوم 4 × 4": [("bedroom", True, [5.0, 4.0], 1), ("bedroom", None, [4.0, 4.0], 2)],
    }

    def test_the_size_goes_to_the_rooms_it_names(self):
        for text, want in self.BRIEFS.items():
            got = [(r["family"], r.get("master"), r["sides"], r["count"])
                   for r in BC.extract(text) if r["metric"] == "stated_room_size_m"]
            self.assertEqual(got, want, text)
            self.assertEqual([r["label"] for r in BC.extract(text) if r["metric"] == "stated_room_size_m"],
                             ["مقاس غرفة النوم الرئيسية" if m else "مقاس غرفة النوم" for _, m, _, _ in want], text)

    def test_the_page_reads_the_same(self):
        texts = list(self.BRIEFS)
        page = node("import fs from 'node:fs';import {roomSizes} from './public/app/core/brief-program.mjs';"
                    "const b=JSON.parse(fs.readFileSync(0,'utf8'));process.stdout.write(JSON.stringify(b.map(x=>roomSizes(x)"
                    ".map(r=>[r.family,r.master??null,r.sides,r.count,r.evidence]))));", texts)
        for text, rows in zip(texts, page):
            want = [[f, m, s, c] for f, m, s, c in self.BRIEFS[text]]
            self.assertEqual([r[:4] for r in rows], want, text)
            self.assertEqual([r[4] for r in rows],
                             [r["evidence"] for r in BC.extract(text) if r["metric"] == "stated_room_size_m"], text)


if __name__ == "__main__":
    unittest.main()
