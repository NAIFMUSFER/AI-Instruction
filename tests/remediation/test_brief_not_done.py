"""Nothing the owner asks for is dropped without a word (B6, 2026-12-10).

Owner rule «لا يُسقط متطلب مذكور بصمت»: «مجلس بقبة»، «سقف جملون»، «صالة دبل هايت»،
«مشربيات»، «سكاي لايت» or «درج على شكل L» reached the planner and came out plain, and
nobody said so. Each element ACS does not draw yet (acs_brief_check.UNSUPPORTED_WORDS) is now a row
in the owner's own words (stated_unsupported), read alike by acs_brief_check and the page
(brief-program.mjs, from the generated unsupported-words.mjs): before a run it is listed
among what ACS will not do from his request, the review says what was drawn instead in a
note that never blocks approval, the review page pins the list (state «not_done») and the
designer's report.md carries it, on every path. A word ruled out («بدون قبة») makes no row.

The card's own notices are made true: pools, gardens, paving and gates are drawn in the
site (not «لا تُرسم بعد»), the planner is told to draw them there, and the stair notice
names only a form ACS does not draw. The page's confirmation, result card and plan-upload
notices are test_brief_not_done.mjs and test_designer_journey_browser.cjs.
"""
import copy
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import acs_agent_designer as D  # noqa: E402
import acs_brief_check as BC  # noqa: E402
import acs_brief_reader as BR  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
import acs_floor_program as F  # noqa: E402
import acs_report_facts as FACTS  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_bridge import (CHAT_UNCHANGED_CODE, ChatEditUnchanged, admit_bound_chat_edit_candidate,  # noqa: E402
                             shape_unchanged_reason)
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402
from acs_requirement_metrics import BRIEF_CHECKED, CHECKED_ELSEWHERE, unsupported_metrics  # noqa: E402
from test_brief_shape_words import VILLA, house, lock_workspace  # noqa: E402

FIXTURES = HERE / "fixtures"
PROJECT = "11111111-1111-4111-8111-111111111111"
ACTOR = "22222222-2222-4222-8222-222222222222"
JOB = "33333333-3333-4333-8333-333333333333"
NOTE_LEAD = "ملاحظة استشارية لا تمنع الاعتماد: "
SHOWN = {f["key"]: f["shown"] for f in BC.UNSUPPORTED_WORDS}

# (brief, [(the owner's words, the element)]) in the order he wrote them.
ASKED = [
    ("تأسيس مسبح", [("تأسيس مسبح", "pool_preparation")]),
    ("وتأسيس حمام سباحة", [("تأسيس حمام سباحة", "pool_preparation")]),
    ("بدون مسبح الآن مع تأسيس مسبح", [("تأسيس مسبح", "pool_preparation")]),
    ("تجهيز مكان لمسبح مستقبلي", [("تجهيز مكان لمسبح مستقبلي", "pool_preparation")]),
    ("فيلا دورين، مجلس بقبة، وسقف جملون، وصالة دبل هايت، ومشربيات على الواجهة، وسكاي لايت فوق الدرج، ودرج على شكل L",
     [("قبة", "dome"), ("سقف جملون", "pitched_roof"), ("دبل هايت", "double_height"), ("مشربيات", "mashrabiya"),
      ("سكاي لايت", "glass_roof"), ("درج على شكل L", "stair_form")]),
    ("مجلس بقبّة كبيرة، والقبة مزخرفة", [("قبّة", "dome")]),
    ("صالة بارتفاع مزدوج", [("ارتفاع مزدوج", "double_height")]),
    ("صالة مزدوجة الارتفاع", [("مزدوجة الارتفاع", "double_height")]),
    ("بهو بارتفاع دورين عند المدخل", [("بهو بارتفاع دورين", "double_height")]),
    ("مستودع جملون 30×50 م", [("جملون", "pitched_roof")]),
    ("سقف قرميد للملحق", [("سقف قرميد", "pitched_roof")]),
    ("سقف من الزجاج فوق الفناء", [("سقف من الزجاج", "glass_roof")]),
    ("رواشين خشبية في الدور الأول", [("رواشين", "mashrabiya")]),
    ("درج مستقيم للسطح", [("درج مستقيم", "stair_form")]),
    ("a villa with a domed majlis, a gable roof, a double-height living room and an L-shaped staircase",
     [("domed", "dome"), ("gable roof", "pitched_roof"), ("double-height", "double_height"),
      ("L-shaped staircase", "stair_form")]),
    # Independent owner descriptions. Assert the quoted text, including digits,
    # combining marks, joining letters and order, on both sides of the API.
    ("🌿 بيت ريفي بردهة رئيسية بارتفاع ٤ طوابق وكُوّةٍ سقفيّةٍ فوق الدرج",
     [("ردهة رئيسية بارتفاع ٤ طوابق", "interstorey_void"), ("كُوّةٍ سقفيّةٍ", "roof_window")]),
    ("صالة الجلوس العائلية بارتفاع طابقين فوقها نوافذ في السقف",
     [("صالة الجلوس العائلية بارتفاع طابقين", "double_height"), ("نوافذ في السقف", "roof_window")]),
    ("سلالم زجاجية معلقة عند البهو، وفوق القاعة سقف معدني منشاري",
     [("سلالم زجاجية معلقة", "stair_form"), ("سقف معدني منشاري", "folded_roof")]),
    ("مسبح تحته مخزن، ومعه شلّال صغير وبيرغولا، وبالمدخل نافورتان",
     [("شلّال", "waterfall"), ("بيرغولا", "pergola"), ("نافورتان", "fountain")]),
    ("الجناح بتسقيف زجاجي مع كواسر الشمس وأشرعة تظليل",
     [("تسقيف زجاجي", "glass_roof"), ("كواسر الشمس", "sun_breaker"), ("أشرعة تظليل", "tensile_shade")]),
    ("سوق فيه سلم كهربائي وفواصل خشبية قابلة للطي وجسر للمشاة",
     [("سلم كهربائي", "escalator"), ("فواصل خشبية قابلة للطي", "moving_partition"), ("جسر للمشاة", "footbridge")]),
    ("مسرح بمقاعد متدرجة وحديقة عمودية مع زراعة الأسطح",
     [("مقاعد متدرجة", "tiered_seating"), ("حديقة عمودية", "living_wall"), ("زراعة الأسطح", "green_roof")]),
    ("على موقع منحدر من الشمال مع ساتر ترابي عند الحد",
     [("موقع منحدر", "site_slope"), ("ساتر ترابي", "earth_berm")]),
    ("أحتاج تفاصيل التسليح ومخططات السباكة مع توزيع غرف البيت",
     [("تفاصيل التسليح", "structural_design"), ("مخططات السباكة", "services_design")]),
    ("بدون: نافورة، جسر مشاة، قبة. والمطلوب برجولة فقط", [("برجولة", "pergola")]),
    ("ما أبي غير شلال بدلاً من نافورة", [("شلال", "waterfall")]),
    ("ما نحتاج درج معلق لكن نبي شباك سقفي", [("شباك سقفي", "roof_window")]),
    ("أبي نافورة بالحوش، والمدخل بدون نافورة", [("نافورة", "fountain")]),
    ("أبي نافورة بالحوش، لكن بدون نافورة عند المدخل", [("نافورة", "fountain")]),
    ("أبي نافورة، وشلال مستقبلاً", [("نافورة", "fountain")]),
    ("تصميم بحديقة وببرجولة وبدرج طاير", [("برجولة", "pergola"), ("درج طاير", "stair_form")]),
    ("أبغى جدران خضراء مزروعة بالزهور، وسطح أخضر مشجر",
     [("جدران خضراء مزروعة", "living_wall"), ("سطح أخضر مشجر", "green_roof")]),
    ("فرق مناسيب الموقع كبير، وبهو استقبالي بارتفاع طابقين",
     [("فرق مناسيب الموقع", "site_slope"), ("بهو استقبالي بارتفاع طابقين", "double_height")]),
    ("قبة ودرج مستقيم", [("قبة", "dome"), ("درج مستقيم", "stair_form")]),
    ("لا تنسى السلم الكهربائي", [("السلم الكهربائي", "escalator")]),
    ("بدون حذف البرجولة", [("البرجولة", "pergola")]),
    ("No skylights but a floating staircase and a roof window",
     [("floating staircase", "stair_form"), ("roof window", "roof_window")]),
    ("Do not remove the pergola. Add a garden fountain instead of a waterfall.",
     [("pergola", "pergola"), ("garden fountain", "fountain")]),
    ("Use a saw-tooth roof with solar fins and operable glass partitions",
     [("saw-tooth roof", "folded_roof"), ("solar fins", "sun_breaker"), ("operable glass partitions", "moving_partition")]),
]
# Ruled out, or not the element at all.
NOT_ASKED = [
    "بدون تأسيس مسبح", "تجهيز مسبح", "مسبح 4×8",
    "فيلا بدون قبة ولا مشربيات",
    "بدون قبة أو مشربية",
    "سقف غير جملوني",
    "لا نريد قبة",
    "ما نبي سكاي لايت",
    "قبة مستقبلاً إن أمكن",
    "a villa, no skylight",
    "مبنى بارتفاع دورين على أرض 20 × 30 م",      # a two-storey building
    "مكتب مراقبة المخزون",                       # «مراقبة» holds «قبة» inside a word
    "شاشات تظليل مثقبة للشرفات",
    "فيلا بقبو ومسبح وحديقة وميزانين",            # drawn: a basement, a pool, a garden, a mezzanine
    "سقف مزدوج للعزل",
    "فيلا بدرج حلزوني",                           # a shape (stated_shape), not listed twice
    "مبنى سكني بارتفاع أربعة أدوار، الدور الأول مفتوح",
    "أرض عشرين في خمسة وعشرين وحديقة بفناء داخلي مفتوح للسماء ومنور",
    "مسبح داخلي ضحل ومسبح بالحوش وقبو مواقف ومنحدر للسيارات وميزانين",
    "أحتاج سور ببوابة وموقف مع مظلة سيارات ودرجات للمدخل ومنحدر للكراسي",
    "مجلس منخفض وجلسة غائرة، ومكتب عائلي مع حديقة خارجية",
    "مسجد باتجاه القبلة، بهو ومدخلان وأبواب زجاجية منزلقة",
    "قاعة محاضرات كبيرة وكراسي عادية، والمدرج في البرنامج خمسون طالبًا",
    "درج بقلبتين متعاكستين ومصعد، وأبواب قابلة للطي وقواطع ثابتة",
    "أبي سقف أبيض وجدار أخضر ودهان السطح أخضر فاتح وحديقة بالوسط",
    "مصنع وفيه سير ناقل، مستودع وباب متحرك وسلة معلقة",
    "غرفة كهرباء وغرفة تكييف على السطح، ومخطط معماري مع توزيع الأثاث",
    "مخزن أدوات السباكة وبلكونة مطلة على مصلى ذي جدار زجاجي",
    "منحدر المدخل مناسب للوصول، والأرض مستوية",
    "ما ودي ببرجولة ولا نوافير",
    "ما نحتاج درج خشبي معلق",
    "لا أحتاج فتحة سقفية",
    "ما أبي نافورة أو شلال",
    "كل شيء إلا الحديقة العمودية",
    "بدون:\n- كاسرات شمس\n- جسر مشاة\n- فتحات سقفية",
    "مظلة قماش غير مطلوبة",
    "نافورة ثم ألغ النافورة",
    "أريد نافورة ولكن لا أريد نافورة",
    "أبي برجولة، بل بدون البرجولة",
    "بدون جسر مشاة أو درج خشبي معلق أو شلال أو نافورة",
    "فتحات بين الأدوار للمصعد، وفتحات كبيرة بين الأدوار للسلالم",
    "برجولة مستقبلاً إن أمكن",
    "حط نافذة عادية بدل القبة",
    "a two-storey building, with a ramp, a gate and a carport",
    "sliding glass doors, a green wall colour, ordinary lighting and stairs",
    "avoid a pergola or a waterfall",
    "remove the roof window",
    "A pergola. Delete the pergola.",
    "do not add an escalator",
    "no structural drawings or electrical plans",
]


def features(rows):
    return [r for r in rows if isinstance(r, dict) and r.get("metric") == BC.FEATURE_METRIC]


def rows_of(brief):
    return features(BC.extract(brief))


def node(script, payload):
    path = shutil.which("node")
    assert path is not None, "node runs the page's own reader"
    result = subprocess.run([path, "--input-type=module", "-e", script], cwd=ROOT, check=True,
                            input=json.dumps(payload).encode(), stdout=subprocess.PIPE)
    return json.loads(result.stdout)


PAGE = ("import fs from 'node:fs';"
        "import {statedFeatures,buildBriefProgram,notDone,requirementLabel} from './public/app/core/brief-program.mjs';"
        "import {unsupportedWords} from './public/app/generated/unsupported-words.mjs';"
        "const input=JSON.parse(fs.readFileSync(0,'utf8'));const program=buildBriefProgram(input.form);"
        "process.stdout.write(JSON.stringify({rows:input.briefs.map(statedFeatures),program,words:unsupportedWords,"
        "notDone:notDone(program.requirements),labels:program.requirements.map(requirementLabel)}));")


def latin(text):
    """The Latin words of an Arabic message other than the product's name."""
    return re.findall(r"[A-Za-z]+", text.replace("ACS", ""))


def store():
    temp = tempfile.TemporaryDirectory()
    db = SQLitePlanStore(Path(temp.name) / "p.sqlite3")
    db.create_project(PROJECT, owner_id=ACTOR)
    return temp, SQLitePlanStoreAdapter(db)


class TheOwnerAsksForAnElement(unittest.TestCase):
    def test_future_provision_is_distinct_from_a_pool_now(self):
        def pool_rows(text):
            return {r["metric"] for r in BC.extract(text)
                    if r.get("key") == "pool" or r.get("expected") == "pool_preparation"
                    or r["metric"] == "stated_pool_size_m"}

        for text in ("تأسيس مسبح 4×8", "تأسيس حمام سباحة", "حجز مساحة للمسبح", "تجهيز مكان لمسبح مستقبلي"):
            self.assertEqual(pool_rows(text), {BC.FEATURE_METRIC}, text)
        self.assertEqual(pool_rows("بدون تأسيس مسبح"), set())
        self.assertEqual(pool_rows("بدون مسبح الآن مع تأسيس مسبح"), {"stated_space_absent", BC.FEATURE_METRIC})
        self.assertEqual(pool_rows("تأسيس مسبح، وأريد مسبحا للأطفال الآن"), {"stated_space_present", BC.FEATURE_METRIC})
        self.assertEqual(pool_rows("تجهيز مسبح"), {"stated_space_present"})
        self.assertEqual(pool_rows("مسبح 4×8"), {"stated_space_present", "stated_pool_size_m"})

    def test_current_floors_exclude_explicit_future_addition(self):
        for text in ("لا أريد دور أرضي مصمم يتحمل دور أول مستقبلاً", "ما أبي دور أرضي مصمم يتحمل دور أول مستقبلاً"):
            self.assertFalse(any(r["metric"] == "level_count" for r in BC.extract(text)))
        for text, n in (("دور أرضي مصمم يتحمل دور أول مستقبلاً", 1), ("دور أرضي وأول", 2)):
            self.assertEqual([r["expected"] for r in BC.extract(text) if r["metric"] == "level_count"], [n])

    def test_each_element_is_a_row_in_his_own_words(self):
        for brief, want in ASKED:
            with self.subTest(brief=brief):
                rows = rows_of(brief)
                self.assertEqual([(r["label"], r["expected"]) for r in rows], want)
                for n, row in enumerate(rows):
                    span = row["source_span"]
                    self.assertEqual(row["label"], row["evidence"])
                    self.assertEqual(brief[span["start"]:span["end"]], row["evidence"], "his words, where he wrote them")
                    self.assertEqual(row["id"], "brief-unsupported" + ("-%d" % (n + 1) if n else ""))
                    self.assertEqual((row["source"], row["source_id"], row["confirmed"]), ("requested", BC.SOURCE_ID, True))
                    self.assertEqual(row["shown"], SHOWN[row["expected"]])
        print("PASS: «قبة»، «سقف جملون»، «دبل هايت»، «مشربيات»، «سكاي لايت»، «درج على شكل L» are rows in his words")

    def test_a_negation_a_word_inside_another_or_a_drawn_element_is_no_row(self):
        for brief in NOT_ASKED:
            with self.subTest(brief=brief):
                self.assertEqual(rows_of(brief), [])
        print("PASS: «بدون قبة»، «لا نريد قبة»، «مراقبة»، «مبنى بارتفاع دورين»، a pool or a basement make no row")

    def test_the_words_say_what_is_drawn_instead_in_plain_arabic(self):
        self.assertEqual([f["key"] for f in BC.UNSUPPORTED_WORDS],
                         ["dome", "pitched_roof", "double_height", "mashrabiya", "glass_roof", "stair_form",
                          "interstorey_void", "roof_window", "folded_roof", "pergola", "tensile_shade", "sun_breaker",
                          "escalator", "moving_partition", "tiered_seating", "green_roof", "living_wall", "site_slope",
                          "earth_berm", "fountain", "waterfall", "footbridge", "structural_design", "services_design",
                          "pool_preparation"])
        self.assertEqual(set(SHOWN), {key for _, pairs in ASKED for _, key in pairs})
        for f in BC.UNSUPPORTED_WORDS:
            for text in (f["shown"], f["note"], f["name"]):
                with self.subTest(text=text):
                    self.assertEqual(latin(text), [], "plain Arabic: " + text)
                    self.assertNotRegex(text, r"قريب|لاحق|المرحلة القادمة|\d", "no date is promised")
            self.assertIn("غير مدعوم", f["shown"])
        print("PASS: every element says what ACS draws instead, in plain Arabic, with no date promised")

    def test_the_metric_is_checked_by_the_brief_check(self):
        self.assertIn(BC.FEATURE_METRIC, BC.METRICS)
        self.assertIn(BC.FEATURE_METRIC, BRIEF_CHECKED)
        self.assertIn(BC.FEATURE_METRIC, CHECKED_ELSEWHERE, "the plan review's own table does not hold it")
        self.assertEqual(unsupported_metrics(rows_of(ASKED[0][0])), [])
        self.assertNotIn(BC.FEATURE_METRIC, BC.ACCEPTABLE, "nothing to accept: it is not drawn")
        self.assertEqual(BC.NOT_DONE_METRICS, (BC.SHAPE_METRIC, BC.FEATURE_METRIC))
        print("PASS: stated_unsupported is a known metric the brief check holds")

    def test_briefs_without_such_an_element_read_and_review_as_before(self):
        seen = 0
        for path in sorted(FIXTURES.rglob("*.json")):
            case = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(case, dict) or not isinstance(case.get("brief"), str):
                continue
            seen += 1
            with self.subTest(path=path.name):
                rows = BC.extract(case["brief"])
                with patch.object(BC, "_features", lambda reader: None):
                    without = BC.extract(case["brief"])
                self.assertEqual([r for r in rows if r.get("metric") != BC.FEATURE_METRIC], without)
                self.assertEqual(features(rows), [], "no product brief names one")
        self.assertGreater(seen, 0)
        print("PASS: every other row of the product's briefs reads as before")


class ThePageReadsTheSameWords(unittest.TestCase):
    def test_each_feature_in_requests_exclusions_and_lists(self):
        # Exercise just the shared scope reader across the full matrix. The
        # owner examples above and the mixed project below use full extract().
        words = ["تأسيس مسبح", "قبة", "سقف جملون", "بهو وسطي بارتفاع ثلاثة أدوار", "صالة معيشة بارتفاع دورين",
                 "مشربيات", "سكاي لايت", "سلم معلق", "جسور مشاة", "ساتر ترابي", "أرض فيها انحدار",
                 "سقف مزروع", "حديقة عمودية", "سلم كهربائي", "جدار متحرك", "أشرعة تظليل", "سقف منحوت",
                 "مقاعد مدرجة", "مخطط إنشائي", "تصميم السباكة", "فتحة سقفية", "شلال", "نافورة",
                 "برجولة", "كاسرات شمس"]
        excluded = [
            "بدون {}", "لا نبي {}", "لا أريد {}", "ما ودي ب{}", "لا تضيف {}", "لا تسوي لي {}",
            "مو لازم {}", "ما أبي {}", "أريد الحديقة بدل {}", "ما أبي في الموقع أي {}",
            "بدون: {}, قبو", "استغنينا عن {}", "احذف {}", "شيل {}", "خل البيت من دون {}",
            "كل شي إلا {}", "{} مو ضروري", "{} غير مطلوبة", "{} لاحقًا", "مَـا\u200cأَبِي {}",
            "ما نبغى مصعد أو مسبح أو قبو أو {}", "المطلوب حديقة بدلاً من {}",
        ]
        requested = [
            "أبي {}", "فيلا مع {}", "بدون قبو، نحتاج {}", "بدون قبو ومع {}", "ما أبي إلا {}",
            "لا تنسى {}", "لا مانع من {}", "لا بد من {}", "لا أبي مسبح وأبي {}",
            "بدون قبو لكن مع {}", "حديقة من غير مواقف وأضف {}", "بيت خلفه حديقة وبه {}، ومصعد مستقبلاً",
            "ما نحتاج موقف أو قبو ومع {}", "🧱 مـا نبي: قبو، ومطلوب {}", "🏠 بيت على أرض ١٨ × ٣٢٫٥ متر، و{}",
        ]
        briefs, rows = [], []
        for asked, templates in [(False, excluded), (True, requested)]:
            for template in templates:
                for word in words:
                    text = template.format(word)
                    reader = BC._Reader(text)
                    BC._features(reader)
                    self.assertEqual([r["label"] for r in reader.rows], [word] if asked else [], text)
                    briefs.append(text)
                    rows.append(reader.rows)
        self.assertEqual({r["expected"] for group in rows for r in group}, set(SHOWN))
        form = {"brief": VILLA, "type": "residential", "width": "20", "depth": "20", "levels": "1", "rows": []}
        browser = node(PAGE, {"briefs": briefs, "form": form})["rows"]
        self.assertEqual(len(browser), len(rows))
        for text, page, server in zip(briefs, browser, rows):
            self.assertEqual(page, server, text)

    def test_mixed_scope_at_confirmation_and_review(self):
        base = "فيلا على أرض ٢٠ × ٢٥ م، دورين، سور وبوابة، مسبح وحديقة"
        text = base + "، مع مظلة قماش ونافورة، بدون شلال"
        form = {"brief": text, "type": "residential", "width": "20", "depth": "25", "levels": "2", "rows": []}
        page = node(PAGE, {"briefs": [text], "form": form})
        rows = BC.extract(text)
        expected = [{"label": "مظلة قماش", "shown": SHOWN["tensile_shade"]},
                    {"label": "نافورة", "shown": SHOWN["fountain"]}]
        self.assertEqual(page["rows"][0], features(rows))
        self.assertEqual(page["notDone"], expected)
        held = DW.held_rows({"action": "design_rows", "brief": text})
        self.assertEqual([x for x in held if x.get("advisory")], [dict(x, advisory=True) for x in expected])
        self.assertEqual(BC.not_done(rows, drawing=True), expected)
        self.assertEqual([r for r in rows if r["metric"] != BC.FEATURE_METRIC], BC.extract(base))
        self.assertEqual(BC.not_done(BC.extract(base)), [])
        model = house()
        before = copy.deepcopy(model)
        blocking, notes = BC.check(model, rows, text)
        self.assertEqual(model, before)
        self.assertEqual(blocking, BC.check(model, BC.extract(base), base)[0])
        self.assertEqual([n["severity"] for n in notes if n["code"] == BC.FEATURE_CODE],
                         ["advisory", "advisory"])

    def test_the_generated_module_is_the_servers_list(self):
        built = subprocess.run([sys.executable, "tools/build_unsupported_words.py", "--check"], cwd=ROOT)
        self.assertEqual(built.returncode, 0, "public/app/generated/unsupported-words.mjs is the server's list")
        page = node(PAGE, {"briefs": [], "form": {"brief": VILLA, "type": "residential", "width": "20", "depth": "20",
                                                  "levels": "1", "rows": []}})
        self.assertEqual(page["words"], [{k: f[k] for k in ("key", "name", "ar", "en", "shown", "note")}
                                         for f in BC.UNSUPPORTED_WORDS])
        print("PASS: the page's list is acs_brief_check.UNSUPPORTED_WORDS, written by its build script")

    def test_the_page_builds_the_same_rows_and_sends_them(self):
        briefs = [b for b, _ in ASKED] + NOT_ASKED + ["قبة 😀 وسقف جملون", "مجلسٌ بقبّةٍ"]
        form = {"brief": "فيلا سكنية على أرض 20 × 25 م، دورين، مجلس بقبة وواجهة نصف دائرية، وصالة دبل هايت.",
                "type": "residential", "width": "20", "depth": "25", "levels": "2", "rows": []}
        page = node(PAGE, {"briefs": briefs, "form": form})
        self.assertEqual(page["rows"], [rows_of(b) for b in briefs], "Python and the page build the same rows")
        program = page["program"]
        sent = features(program["requirements"])
        self.assertEqual([r["label"] for r in sent], ["قبة", "دبل هايت"])
        self.assertEqual([label for label, r in zip(page["labels"], program["requirements"]) if r in sent],
                         ["قبة", "دبل هايت"], "the card names each row in his words")
        for row in sent:
            self.assertEqual(program["brief"][row["source_span"]["start"]:row["source_span"]["end"]], row["evidence"])
        command = {"brief": program["brief"], "requirements": program["requirements"]}
        self.assertEqual(features(S.stated_rows(command)), sent, "the server adds no second row")
        self.assertEqual(unsupported_metrics(program["requirements"]), [])
        # The page's list before a run is the server's (acs_brief_check.not_done).
        self.assertEqual(page["notDone"], BC.not_done(program["requirements"]))
        self.assertEqual(page["notDone"], [{"label": "واجهة نصف دائرية", "shown": BC.SHAPE_SHOWN},
                                           {"label": "قبة", "shown": SHOWN["dome"]},
                                           {"label": "دبل هايت", "shown": SHOWN["double_height"]}])
        print("PASS: the page's rows are Python's, the quick generator sends them, and both list the same")


class EveryPathKeepsTheRow(unittest.TestCase):
    BRIEF = VILLA + "، مجلس بقبة وواجهة نصف دائرية، وسقف جملون"

    def test_every_type_and_a_read_plan_gets_its_rows(self):
        for command, labels in (
                ({"brief": self.BRIEF, "requirements": []}, ["قبة", "سقف جملون"]),
                ({"brief": "مستودع جملون على أرض 60 × 40 م، 4 أرصفة تحميل", "requirements": []}, ["جملون"]),
                ({"brief": "عمارة سكنية ثلاثة أدوار بمشربيات", "requirements": [], "source_id": "plan:read"}, ["مشربيات"]),
                ({"brief": VILLA, "requirements": []}, [])):
            with self.subTest(command=command):
                rows = S.stated_rows(command)
                self.assertEqual([r["label"] for r in features(rows)], labels)
        print("PASS: the server reads them for every type's brief, and for a plan read from a file")

    def test_the_quick_generator_and_its_free_layouts_take_the_rows(self):
        rows = S.stated_rows({"brief": self.BRIEF, "requirements": []})
        out = S.generation_command({"action": "generate", "job_id": JOB, "brief": self.BRIEF, "requirements": rows,
                                    "option": "A", "confirmed": True, "max_provider_calls": 4})
        self.assertEqual(features(out["requirements"]), features(rows))
        import acs_residential_layout as RL
        import test_residential_layout_fallback as TF
        brief = "عمارة دورين، كل دور شقتين. جهة الشارع: جنوب"
        said = brief + "\nبمشربيات"
        drawn, asked = RL.propose(brief, TF.program()), RL.propose(said, TF.program() + rows_of(said))
        self.assertIsNotNone(asked, "an element row never costs the fallback its layout")
        self.assertEqual(asked["floors"], drawn["floors"])
        print("PASS: the quick generator and its free layouts take the rows")

    def test_the_review_says_it_in_a_note_and_the_plan_is_approved(self):
        rows = BC.extract(self.BRIEF)
        blocking, advisory = BC.check(house(), rows, self.BRIEF)
        self.assertEqual(blocking, [])
        said = [(a["requirement_id"], a["severity"], a["message"]) for a in advisory if a["code"] == BC.FEATURE_CODE]
        self.assertEqual(said, [
            ("brief-unsupported", "advisory", "طلبتَ «قبة»، ولا يرسم ACS القباب بعد، فرُسم السقف مستويًا."),
            ("brief-unsupported-2", "advisory", "طلبتَ «سقف جملون»، ويرسم ACS حاليًا الأسقف مستوية فقط، فرُسم السقف مستويًا.")])
        ws, first = lock_workspace(house(), self.BRIEF, rows)
        review = ws.review(first.id)
        self.assertEqual((review["can_approve"], review["issues"]), (True, []), "the note never blocks")
        ws.approve(first.id, expected_head=first.id, actor_label="owner", confirmed=True, acknowledge_concept_only=True)
        print("PASS: «طلبتَ «قبة»، ولا يرسم ACS القباب بعد…» is a note, and the plan is approved as before")

    def test_the_designer_lists_it_and_the_review_page_pins_it(self):
        held = DW.held_rows({"action": "design_rows", "brief": self.BRIEF})
        self.assertIn({"label": "قبة", "shown": SHOWN["dome"], "advisory": True}, held, "said before he starts")
        self.assertIn({"label": "سقف جملون", "shown": SHOWN["pitched_roof"], "advisory": True}, held)
        # Room shapes stage 4: ACS draws the curved façade on the design, so it is not
        # listed as something ACS will not do; the design below has it on the majlis.
        self.assertNotIn("واجهة نصف دائرية", [r["label"] for r in held])
        temp, adapter = store()
        self.addCleanup(temp.cleanup)
        DW.admit(adapter, PROJECT, ACTOR, {"id": JOB, "expected_head": None,
                                           "resume_command": {"brief": self.BRIEF, "action": "design"}}, house())
        state = S.view(adapter, PROJECT, ACTOR)
        self.assertEqual(state["not_done"], [{"label": "قبة", "shown": SHOWN["dome"]},
                                             {"label": "سقف جملون", "shown": SHOWN["pitched_roof"]}])
        self.assertTrue(any(str(a).startswith("رُسم ما طلبتَه «واجهة نصف دائرية» في «مجلس الرجال»")
                            for a in state["planning_assumptions"]), state["planning_assumptions"])
        notes = [f["message"] for f in state["review_findings"] if f["code"] == BC.FEATURE_CODE]
        self.assertEqual(notes, [NOTE_LEAD + "طلبتَ «قبة»، ولا يرسم ACS القباب بعد، فرُسم السقف مستويًا.",
                                 NOTE_LEAD + "طلبتَ «سقف جملون»، ويرسم ACS حاليًا الأسقف مستوية فقط، فرُسم السقف مستويًا."])
        self.assertEqual(S.view(adapter, PROJECT, ACTOR)["not_done"], state["not_done"], "the same list every time")
        print("PASS: the designer's confirmation lists them apart, and the review page pins them")

    def test_a_version_without_one_pins_nothing(self):
        temp, adapter = store()
        self.addCleanup(temp.cleanup)
        DW.admit(adapter, PROJECT, ACTOR, {"id": JOB, "expected_head": None,
                                           "resume_command": {"brief": VILLA, "action": "design"}}, house())
        self.assertEqual(S.view(adapter, PROJECT, ACTOR)["not_done"], [])
        print("PASS: nothing to say, nothing pinned")

    def test_report_md_carries_the_list(self):
        row = {"id": JOB, "state": "SUCCEEDED", "resume_command": {"brief": self.BRIEF, "action": "design"},
               "checkpoint": {"kind": DW.KIND}}
        data = "تقرير المصمم\n".encode("utf-8")
        served = DW.annotate_report(row, data).decode("utf-8")
        section = FACTS.not_done_markdown(BC.not_done(D.requirements_for(None, [], self.BRIEF), drawing=True))
        self.assertTrue(served.startswith("## " + FACTS.NOT_DONE_TITLE + "\n"), served)
        self.assertEqual(served, section + "\n---\n\nتقرير المصمم\n")
        self.assertIn("- «قبة»: " + SHOWN["dome"], section)
        self.assertIn("- «سقف جملون»: " + SHOWN["pitched_roof"], section)
        self.assertNotIn("واجهة نصف دائرية", section, "ACS draws it (room shapes stage 4)")
        # The saved design's own list (kept with the job when it was saved) is the one
        # report.md says: a shape the design could not take is listed, as on its review page.
        kept = [{"label": "واجهة نصف دائرية", "shown": BC.UNPLACED_SHOWN}, {"label": "قبة", "shown": SHOWN["dome"]}]
        saved = dict(row, checkpoint={"kind": DW.KIND, "review": {"not_done": kept}})
        self.assertIn("- «واجهة نصف دائرية»: " + BC.UNPLACED_SHOWN, DW.annotate_report(saved, data).decode("utf-8"))
        self.assertEqual(DW.annotate_report(dict(row, resume_command={"brief": VILLA}), data), data,
                         "a brief with nothing to say leaves the report as the designer wrote it")
        self.assertEqual(FACTS.not_done_markdown([]), "")
        print("PASS: report.md opens with «%s», each in his words" % FACTS.NOT_DONE_TITLE)


class AChatEditAsksForAnElement(unittest.TestCase):
    def test_the_element_asked_for_in_the_chat_is_a_row(self):
        rows = BC.extract(VILLA)
        brief, after, changes = BC.follow_chat_request(house(), house(), VILLA, rows, "أضف قبة للمجلس")
        self.assertEqual(changes, [])
        added = features(after)
        self.assertEqual([(r["id"], r["label"], r["source_id"]) for r in added], [("chat-feature", "قبة", BC.CHAT_SOURCE)])
        self.assertTrue(brief.endswith("\n" + BC.CHAT_LEAD + ": قبة"))
        again = BC.follow_chat_request(house(), house(), brief, after, "أضف قبة للمجلس")
        self.assertEqual(len(features(again[1])), 1, "asked twice, one row")
        self.assertEqual(features(BC.follow_chat_request(house(), house(), VILLA, rows, "احذف القبة؛ بدون قبة")[1]), [])
        print("PASS: «أضف قبة للمجلس» is a row of the new version")

    def test_the_reply_that_changed_nothing_says_why(self):
        ws, first = lock_workspace(house(), VILLA, BC.extract(VILLA))
        with self.assertRaises(ChatEditUnchanged) as caught:
            admit_bound_chat_edit_candidate(ws, [{"text": "أضف قبة للمجلس وسقف جملون"}], expected_head=first.id,
                                            candidate=house())
        said = "طلبتَ «قبة» و«سقف جملون»، وهذا لا يرسمه ACS بعد، فبقي المخطط كما هو ولم نحسب طلبك منفّذًا."
        self.assertEqual((caught.exception.code, str(caught.exception)), (CHAT_UNCHANGED_CODE, said))
        self.assertEqual(latin(said), [])
        row = {"error_code": CHAT_UNCHANGED_CODE, "checkpoint": caught.exception.checkpoint(), "provider_calls": 0}
        self.assertEqual(S.unchanged_chat_message(row), said, "the job says it again the same way")
        self.assertTrue(shape_unchanged_reason("اجعل الصالة مثمنة").endswith("ويرسم ACS حاليًا الجدران مستقيمة ومتعامدة فقط، "
                                                                           "فبقي المخطط كما هو ولم نحسب طلبك منفّذًا."))
        # A shape ACS draws (stage 4) that found no outside wall says that instead.
        self.assertTrue(shape_unchanged_reason("اجعل المجلس دائري").endswith(
            "ولم يتّسع المخطط لرسمه على جدار خارجي دون أن يمسّ غرفة أخرى أو بابًا أو موقفًا، أو يخرج عن المساحة القابلة للبناء، "
            "فبقي المخطط كما هو ولم نحسب طلبك منفّذًا."))
        print("PASS: «أضف قبة للمجلس» answered with the same plan says ACS does not draw it yet")


class TheCardSaysWhatIsTrue(unittest.TestCase):
    @staticmethod
    def program(stair="u_two_flights", outdoor=True):
        p = json.loads((FIXTURES / "brief_reader" / "owner_program.json").read_text(encoding="utf-8"))
        p["core"]["stair"] = stair
        if not outdoor:
            p["outdoor"] = []
        return BR.validate_program(p)

    def test_pools_and_gardens_are_said_to_be_drawn(self):
        notes = {c["code"]: c["message"] for c in self.program()["cannot_do"]}
        self.assertEqual(notes["OUTDOOR"], "المسبح والحديقة والممرات والبلاط والبوابات تُرسم في الموقع مستطيلاتٍ؛ "
                                           "الأشكال الحرة وأثاث الجلسات والطعام الخارجي لا تُرسم بعد.")
        self.assertNotIn("OUTDOOR", {c["code"] for c in self.program(outdoor=False)["cannot_do"]})
        print("PASS: the card says pools, gardens, paving and gates are drawn in the site")

    def test_only_a_stair_form_acs_does_not_draw_is_named(self):
        self.assertNotIn("STAIR_TYPE", {c["code"] for c in self.program()["cannot_do"]}, "the U stair is drawn")
        for stair, words in (("spiral", "الحلزوني"), ("straight", "المستقيم"), ("l_shape", "على شكل L")):
            with self.subTest(stair=stair):
                notes = {c["code"]: c["message"] for c in self.program(stair)["cannot_do"]}
                self.assertEqual(notes["STAIR_TYPE"], "الدرج " + words + " لا يُرسم بعد؛ يرسم ACS درجًا بقلبتين متعاكستين.")
        print("PASS: the stair notice names the form asked for, and only one ACS does not draw")

    def test_the_planner_is_told_to_draw_them_in_the_site(self):
        program = self.program()
        for text in (BR.prompt_summary(program), F.prompt_text(program)):
            with self.subTest(text=text[:40]):
                self.assertNotIn("outdoor_not_drawn", text)
                self.assertNotIn("لا تُرسم", text)
                self.assertIn('"outdoor":[', text)
                self.assertIn("site.garden / site.paths / site.gates", text)
        self.assertNotIn("site.garden", F.prompt_text(self.program(outdoor=False)), "nothing outdoor, nothing said")
        print("PASS: the planner is told to write them in the site, not that they are not drawn")


if __name__ == "__main__":
    unittest.main()
