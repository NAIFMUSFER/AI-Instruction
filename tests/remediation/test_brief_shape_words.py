"""A curved or angled shape the owner states is a requirement ACS says it draws straight.

Owner rule «لا يُسقط متطلب مذكور بصمت» (stage 1, 2026-12-10): ACS draws every room and wall
as an axis-aligned rectangle, so «مجلس بواجهة نصف دائرية» or «جدار مائل» came out
rectangular and nobody was told. Each shape the brief gives a building part (the part, then
the shape word, in one clause) is now a row (stated_shape), read alike by acs_brief_check
and the page (brief-program.mjs): its label is the owner's own words, its «shown» says ACS
draws straight walls for now, and after a design the review says so in a note that never
blocks approval, on every path (the quick generator, the designer, a chat edit, a plan
read from a file). A ring road («الدائري»), an arch («أقواس»), a negation («بدون جدران
مائلة») or a corner plot is not a shape. A plan whose room is drawn non-rectangular says so
in plain Arabic and names the room. The visitor's free draft is test_brief_shape_words.mjs.

Stage 4 (2026-12-12): the server now draws what it can of those shapes (acs_shape_apply,
test_shape_apply.py): a curved wall or façade as a semicircular bay on an outside wall of
its room, an angled wall or corner as a cut corner (or a bay with two angled walls), a bay
window as a three-sided bay. The row says which in "drawn" (and "part" for a round room,
whose curved wall is drawn, not the whole room). The review then says only what the plan
does not have: a shape that found no outside wall («لم يتّسع المخطط لرسمه…»), a round room
in part, and every shape ACS does not draw (an octagon, an oval, a spiral stair, a roof),
as before. The visitor's free draft still draws every wall straight and says so.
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
import acs_designer_workspace as DW  # noqa: E402
import acs_plan_read_repair as RR  # noqa: E402
import acs_plan_review as PR  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_bridge import (CHAT_UNCHANGED_CODE, ChatEditUnchanged, admit_bound_chat_edit_candidate,  # noqa: E402
                             existing_geometry_verifier)
from acs_plan_lock_binding import PlanLockWorkspace  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402
from acs_requirement_metrics import BRIEF_CHECKED, CHECKED_ELSEWHERE, unsupported_metrics  # noqa: E402

FIXTURES = HERE / "fixtures"
PROJECT = "11111111-1111-4111-8111-111111111111"
ACTOR = "22222222-2222-4222-8222-222222222222"
JOB = "33333333-3333-4333-8333-333333333333"
NOTE_LEAD = "ملاحظة استشارية لا تمنع الاعتماد: "

# (brief, [(the owner's words, kind, "plot" or None)])
SHAPED = [
    ("فيلا دورين على أرض 20 × 30 م، مجلس بواجهة نصف دائرية، وثلاث غرف نوم",
     [("مجلس بواجهة نصف دائرية", "curved", None)]),
    ("أريد صالة دائرية في الدور الأرضي", [("صالة دائرية", "curved", None)]),
    ("فيلا بدرج حلزوني", [("درج حلزوني", "curved", None)]),
    ("مستودع بسقف مائل على الأرض 60×40", [("سقف مائل", "angled", None)]),
    ("أرض مثلثة مساحتها 600 م2", [("أرض مثلثة", "polygon", "plot")]),
    ("فيلا على أرض شبه منحرف 20 × 30 م", [("أرض شبه منحرف", "polygon", "plot")]),   # B11
    ("جدار مائل في الواجهة الشرقية", [("جدار مائل", "angled", None)]),
    ("غرفة مثمنة للضيوف", [("غرفة مثمنة", "polygon", None)]),
    ("صالة مسدسة الشكل", [("صالة مسدسة", "polygon", None)]),
    ("مسبح بيضاوي في الحديقة", [("مسبح بيضاوي", "curved", None)]),
    ("مجلس بجدار منحني", [("مجلس بجدار منحني", "curved", None)]),
    ("مجلسٌ دائريّ كبير", [("مجلسٌ دائريّ", "curved", None)]),   # his marks are his words
    # «اجعله منحنيًا»: the word as Arabic writes it after «اجعل» (live check 2026-12-12).
    ("اجعل جدار المجلس منحنيًا", [("جدار المجلس منحنيًا", "curved", None)]),
    ("اجعل جدار الصالة مائلًا", [("جدار الصالة مائلًا", "angled", None)]),
    ("جدار مائلاً في الواجهة", [("جدار مائلاً", "angled", None)]),
    # The room itself after «أريد»: «مجلسًا دائريًا»، «شباكًا بارزًا» (review of PR 479).
    ("فيلا من دورين، وأريد مجلسًا دائريًا", [("مجلسًا دائريًا", "curved", None)]),
    ("أريد شباكًا بارزًا في الصالة", [("شباكًا بارزًا", "angled", None)]),
    ("اجعل جدارًا مائلًا في المجلس", [("جدارًا مائلًا", "angled", None)]),
    ("أريد مجلسًا بيضاويًا", [("مجلسًا بيضاويًا", "curved", None)]),
    ("فيلا، صالة دائرية، وجدار مائل في المجلس", [("صالة دائرية", "curved", None), ("جدار مائل", "angled", None)]),
    ("a villa with a curved facade", [("curved facade", "curved", None)]),
    ("a bay window in the living room", [("bay window", "angled", None)]),
    ("a spiral staircase to the roof", [("spiral staircase", "curved", None)]),
    ("an octagonal hall", [("octagonal hall", "polygon", None)]),
    ("a triangular plot of 600 m2", [("triangular plot", "polygon", "plot")]),
    ("slanted roof over the garage", [("slanted roof", "angled", None)]),
    ("chamfered corner at the entrance", [("chamfered corner", "angled", None)]),
    # Owner's photo 2026-12-10 (a three-sided bay on the majlis): «شباك بارز» is a bay window.
    ("مجلس رجال بشباك بارز ثلاثي", [("مجلس رجال بشباك بارز", "angled", None)]),
    ("صالة بنافذة بارزة ومجلس بواجهة نصف دائرية",
     [("صالة بنافذة بارزة", "angled", None), ("مجلس بواجهة نصف دائرية", "curved", None)]),
    ("لا أريد قبو وأريد واجهة دائرية", [("واجهة دائرية", "curved", None)]),   # a new wish after the ruled-out one
]
# (brief, [(the owner's words, what ACS draws of it, "part" when a round room gets one curved wall)])
DRAWN = [
    ("اجعل المجلس دائري", [("المجلس دائري", "curve", True)]),
    ("فيلا من دورين، وأريد مجلسًا دائريًا", [("مجلسًا دائريًا", "curve", True)]),
    # A wall he names before the room is the wall he asks for, not a round room.
    ("اجعل جدار المجلس منحنيًا", [("جدار المجلس منحنيًا", "curve", None)]),
    ("واجهة المجلس نصف دائرية", [("واجهة المجلس نصف دائرية", "curve", None)]),
    ("مجلس بواجهة نصف دائرية", [("مجلس بواجهة نصف دائرية", "curve", None)]),
    ("أريد شباكًا بارزًا في الصالة", [("شباكًا بارزًا", "window", None)]),
    ("اجعل جدارًا مائلًا في المجلس", [("جدارًا مائلًا", "chamfer", None)]),
    ("أريد مجلسًا بيضاويًا", [("مجلسًا بيضاويًا", None, None)]),   # an oval room: not drawn
    ("أريد مدخلًا مقوسًا", [("مدخلًا مقوسًا", None, None)]),
    ("جدار المسبح دائري", [("جدار المسبح دائري", None, None)]),   # a pool, not a room
]
NOT_SHAPES = [
    "فيلا قريب من الدائري الشمالي",          # a ring road
    "فيلا على طريق الدائري",
    "بيت على الدائري",
    "near the circular road",
    "مجلس بأقواس",                            # an arch is an opening, not a shape
    "نوافذ بأقواس",
    "مدخل بقوس",
    "a round arch window",
    "فيلا بدون جدران مائلة",                  # ruled out
    "مجلس بلا أقواس",
    "لا أريد واجهة دائرية",
    "واجهة غير دائرية",
    "بدون واجهة دائرية أو مائلة",
    "no curved walls please",
    "I don't want a round majlis",
    "مجلس دائري لاحقًا",
    "أرض زاوية 20 × 30",                      # a corner plot
    "a corner plot of 20 by 30",
    "غرفة الدائرة الكهربائية",                 # the electrical circuit's room
    "فيلا دورين، مجلس بواجهة مستطيلة",
    "لا أريد أن تكون الواجهة دائرية",         # a wish ruled out, words between it and the noun
    "ما نبي المجلس يطلع دائري",
    "مدخل بارز",                              # stands out: not a bay unless it is a window
    "واجهة بارزة بحجر",
]


def shape_rows(rows):
    return [r for r in rows if isinstance(r, dict) and r.get("metric") == BC.SHAPE_METRIC]


def rows_of(brief):
    return shape_rows(BC.extract(brief))


def node(script, payload):
    path = shutil.which("node")
    assert path is not None, "node runs the page's own reader"
    result = subprocess.run([path, "--input-type=module", "-e", script], cwd=ROOT, check=True,
                            input=json.dumps(payload).encode(), stdout=subprocess.PIPE)
    return json.loads(result.stdout)


PAGE = ("import fs from 'node:fs';"
        "import {statedShapes,buildBriefProgram,requirementLabel,SHAPE_SHOWN,PLOT_SHAPE_SHOWN} from './public/app/core/brief-program.mjs';"
        "const input=JSON.parse(fs.readFileSync(0,'utf8'));const program=buildBriefProgram(input.form);"
        "process.stdout.write(JSON.stringify({rows:input.briefs.map(statedShapes),program,shown:[SHAPE_SHOWN,PLOT_SHAPE_SHOWN],"
        "labels:program.requirements.map(requirementLabel)}));")


def room(rid, name, role, rect, doors=(), windows=()):
    return {"id": rid, "name": name, "role": role, "rect": rect, "unit_id": "villa", "walls": ["N", "S", "E", "W"],
            "doors": [{"id": "d_%s_%d" % (rid, i), "edge": e, "offset": o, "width": w, "height": 2.1}
                      for i, (e, o, w) in enumerate(doors)],
            "windows": [{"id": "w_%s_%d" % (rid, i), "edge": e, "offset": o, "width": w, "height": 1.2, "sill": 0.9}
                        for i, (e, o, w) in enumerate(windows)],
            "points": []}


def house():
    """A one-storey villa the review can approve: every room a rectangle, as ACS draws them."""
    rooms = [
        room("l0_entrance", "المدخل", "entrance", [0, 0, 3, 3], [("N", 1.5, 1.1), ("E", 1.5, 1.0)]),
        room("l0_living", "صالة", "living", [3, 0, 6, 6], [("W", 1.5, 1.0), ("W", 4.5, 0.9), ("E", 3, 0.9), ("S", 3, 1.0)],
             [("N", 3, 1.5)]),
        room("l0_bed", "غرفة نوم", "bedroom", [0, 3, 3, 3], [("E", 1.5, 0.9), ("S", 1.5, 0.8)], [("W", 1.5, 1.2)]),
        room("l0_kitchen", "مطبخ", "kitchen", [9, 0, 3, 6], [("W", 3, 0.9)], [("E", 3, 1.2)]),
        room("l0_majlis", "مجلس الرجال", "majlis", [3, 6, 6, 4], [("N", 3, 1.0), ("S", 3, 1.1)], [("E", 2, 1.5)]),
        room("l0_bath", "حمام", "bathroom", [0, 6, 3, 4], [("N", 1.5, 0.8)], [("W", 2, 0.6)]),
    ]
    return {"meta": {"type": "villa"}, "wall_t": 0.2, "wall_h": 3, "floor_height": 3.2, "site": {"w": 20, "d": 20},
            "levels": [{"id": "L0", "name": "الدور الأرضي", "index": 0, "template": "level_0"}],
            "floors": {"level_0": {"rooms": rooms}}}


VILLA = "فيلا دور واحد على أرض 20 × 20 م"
SHAPED_VILLA = VILLA + "، مجلس بواجهة نصف دائرية، وجدار مائل في الصالة"
# A plan without the shapes asked (house() has none): each says it found no outside wall.
NO_ROOM = "، ولم يتّسع المخطط لرسمه على جدار خارجي دون أن يمسّ غرفة أخرى أو بابًا أو موقفًا، أو يخرج عن المساحة القابلة للبناء، فرُسم هذا الجزء بجدران مستقيمة."
MAJLIS_NOTE = "طلبتَ «مجلس بواجهة نصف دائرية»" + NO_ROOM
WALL_NOTE = "طلبتَ «جدار مائل»" + NO_ROOM
# A shape ACS does not draw (stage 1, unchanged).
STRAIGHT = "، ويرسم ACS حاليًا الجدران مستقيمة ومتعامدة فقط، فرُسم هذا الجزء بجدران مستقيمة."


def lock_workspace(model, brief, requirements):
    ws = PlanLockWorkspace(verifier=existing_geometry_verifier)
    first = ws.propose(copy.deepcopy(model), brief=brief, requirements=copy.deepcopy(requirements),
                       expected_head=None, note="V1")
    return ws, first


def shape_notes(review):
    return [a["message"] for a in review.get("advisories", []) if a.get("code") == BC.SHAPE_CODE]


def latin(text):
    """The Latin words of an Arabic message other than the product's name."""
    return re.findall(r"[A-Za-z]+", text.replace("ACS", ""))


class TheOwnerStatesAShape(unittest.TestCase):
    def test_each_shape_is_a_row_in_his_own_words(self):
        for brief, want in SHAPED:
            with self.subTest(brief=brief):
                rows = rows_of(brief)
                self.assertEqual([(r["label"], r["expected"], r.get("kind")) for r in rows], want)
                for n, row in enumerate(rows):
                    span = row["source_span"]
                    self.assertEqual(row["label"], row["evidence"])
                    self.assertEqual(brief[span["start"]:span["end"]], row["evidence"], "his words, where he wrote them")
                    self.assertEqual(row["id"], "brief-shape" + ("-%d" % (n + 1) if n else ""))
                    self.assertEqual((row["source"], row["source_id"], row["confirmed"]), ("requested", BC.SOURCE_ID, True))
                    self.assertEqual(row["shown"], BC.PLOT_SHAPE_SHOWN if row.get("kind") == "plot" else BC.SHAPE_SHOWN)
        self.assertEqual(BC.SHAPE_SHOWN, "يُرسم بجدران مستقيمة — الشكل المنحني أو المائل غير مدعوم بعد")
        self.assertEqual(BC.PLOT_SHAPE_SHOWN, "تُرسم الأرض مستطيلة — الأرض غير المستطيلة غير مدعومة بعد")
        print("PASS: «مجلس بواجهة نصف دائرية»، «أرض مثلثة»، «curved facade» are rows in his own words")

    def test_each_row_says_what_acs_draws_of_it(self):
        for brief, want in DRAWN:
            with self.subTest(brief=brief):
                self.assertEqual([(r["label"], r.get("drawn"), r.get("part")) for r in rows_of(brief)], want)
        print("PASS: «مجلسًا دائريًا» is a round room, «جدار المجلس منحنيًا» a curved wall, «مجلسًا بيضاويًا» not drawn")

    def test_a_road_an_arch_a_negation_or_a_corner_is_not_a_shape(self):
        for brief in NOT_SHAPES:
            with self.subTest(brief=brief):
                self.assertEqual(rows_of(brief), [])
        print("PASS: «الدائري الشمالي»، «أقواس»، «بدون جدران مائلة»، «أرض زاوية» make no row")

    def test_a_shape_said_twice_is_one_row(self):
        self.assertEqual([r["label"] for r in rows_of("مجلس دائري، ومجلس دائري")], ["مجلس دائري"])
        self.assertEqual([r["label"] for r in rows_of("فيلا بدرج دائري حلزوني")], ["درج دائري حلزوني"])
        self.assertEqual([r["label"] for r in rows_of("curved or angled walls")], ["curved or angled walls"])
        self.assertEqual([r["label"] for r in rows_of("a curved facade, and a curved facade")], ["curved facade"])
        print("PASS: the same words said twice, or two shape words for one part, are one row")

    def test_the_metric_is_checked_by_the_brief_check(self):
        self.assertIn(BC.SHAPE_METRIC, BC.METRICS)
        self.assertIn(BC.SHAPE_METRIC, BRIEF_CHECKED)
        self.assertIn(BC.SHAPE_METRIC, CHECKED_ELSEWHERE, "the plan review's own table does not hold it")
        self.assertEqual(unsupported_metrics(rows_of(SHAPED_VILLA)), [])
        self.assertNotIn(BC.SHAPE_METRIC, BC.ACCEPTABLE, "nothing to accept: the design is drawn straight")
        print("PASS: stated_shape is a known metric the brief check holds")

    def test_briefs_without_a_shape_read_and_review_as_before(self):
        def without(fn, *a):
            with patch.object(BC, "_shapes", lambda reader: None):
                return fn(*a)

        seen = 0
        for path in sorted(FIXTURES.rglob("*.json")):
            case = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(case, dict) or not isinstance(case.get("brief"), str):
                continue
            seen += 1
            with self.subTest(path=path.name):
                brief = case["brief"]
                rows = BC.extract(brief)
                self.assertEqual([r for r in rows if r.get("metric") != BC.SHAPE_METRIC], without(BC.extract, brief))
                if isinstance(case.get("model"), dict) and not shape_rows(rows):
                    held = case.get("requirements") if isinstance(case.get("requirements"), list) else rows
                    self.assertEqual(BC.check(case["model"], held, brief), without(BC.check, case["model"], held, brief))
        self.assertGreater(seen, 0)
        print("PASS: every other row of the product's briefs reads as before")


class ThePageReadsTheSame(unittest.TestCase):
    def test_the_page_builds_the_same_rows_and_sends_them(self):
        briefs = [b for b, _ in SHAPED] + [b for b, _ in DRAWN] + NOT_SHAPES + [
            "مجلس دائري، ومجلس دائري", "فيلا بدرج دائري حلزوني", "curved or angled walls",
            "اجعل المجلس دائري", "اجعل الواجهة الدائرية مستقيمة", "غيّر المجلس إلى دائري", "المدخل إلى الدائري",
            "الأرض 60×40 بسقف مائل", "قطعة أرض مثلثة الشكل", "فيلا كبيرة بواجهة منحنية 😀 وحديقة",
            "مجلسٌ دائريٌّ، وصالةٌ مثمّنة", "بيت بشرفة مقوسة"]
        form = {"brief": "فيلا سكنية على أرض 20 × 25 م، دورين، مجلس بواجهة نصف دائرية، وجدار مائل في الصالة.",
                "type": "residential", "width": "20", "depth": "25", "levels": "2", "rows": []}
        page = node(PAGE, {"briefs": briefs, "form": form})
        self.assertEqual(page["rows"], [rows_of(b) for b in briefs], "Python and the page build the same rows")
        self.assertEqual(page["shown"], [BC.SHAPE_SHOWN, BC.PLOT_SHAPE_SHOWN])
        program = page["program"]
        sent = shape_rows(program["requirements"])
        self.assertEqual([r["label"] for r in sent], ["مجلس بواجهة نصف دائرية", "جدار مائل"])
        self.assertEqual([label for label, r in zip(page["labels"], program["requirements"]) if r in sent],
                         ["مجلس بواجهة نصف دائرية", "جدار مائل"], "the card names each row in his words")
        for row in sent:
            self.assertEqual(program["brief"][row["source_span"]["start"]:row["source_span"]["end"]], row["evidence"])
        command = {"brief": program["brief"], "requirements": program["requirements"]}
        self.assertEqual(shape_rows(S.stated_rows(command)), sent, "the server adds no second row")
        self.assertEqual(unsupported_metrics(program["requirements"]), [])
        print("PASS: the page's rows are Python's, and the quick generator sends them")


class TheServerAddsTheRow(unittest.TestCase):
    def test_every_type_and_a_read_plan_gets_its_rows(self):
        for command, labels in (
                ({"brief": SHAPED_VILLA, "requirements": []}, ["مجلس بواجهة نصف دائرية", "جدار مائل"]),
                ({"brief": "مستودع تبريد على أرض مثلثة 60 × 40 م، 4 أرصفة تحميل، بسقف مائل", "requirements": []},
                 ["أرض مثلثة", "سقف مائل"]),
                ({"brief": "عمارة سكنية ثلاثة أدوار بواجهة منحنية", "requirements": [], "source_id": "plan:read"},
                 ["واجهة منحنية"]),
                ({"brief": VILLA, "requirements": []}, [])):
            with self.subTest(command=command):
                rows = S.stated_rows(command)
                self.assertEqual([r["label"] for r in shape_rows(rows)], labels)
                # FB-06: the designer's rows (the plot, the docks) are the brief's too; the rest is the sizes.
                self.assertEqual([r for r in rows if r.get("metric") != BC.SHAPE_METRIC
                                  and r.get("metric") not in S.DESIGNER_METRICS], S.stated_size_rows(command))
        taken = [{"id": "brief-shape", "metric": "unit_count", "expected": 6, "source": "inferred", "confirmed": True}]
        self.assertEqual([r["id"] for r in shape_rows(S.stated_rows({"brief": "صالة دائرية", "requirements": taken}))],
                         ["read-brief-shape"], "an id the page used is not taken twice")
        print("PASS: the server reads the shapes of every type's brief, and of a plan read from a file")

    def test_the_quick_generator_takes_the_rows(self):
        for brief in (SHAPED_VILLA, "مستودع تبريد على أرض مثلثة 60 × 40 م، 4 أرصفة تحميل، بسقف مائل"):
            with self.subTest(brief=brief):
                rows = S.stated_rows({"brief": brief, "requirements": []})
                out = S.generation_command({"action": "generate", "job_id": JOB, "brief": brief, "requirements": rows,
                                            "option": "A", "confirmed": True, "max_provider_calls": 4})
                self.assertEqual(shape_rows(out["requirements"]), shape_rows(rows))
        # The free layouts keep their layout when a shape row comes with the program.
        import acs_residential_layout as RL
        import test_residential_layout_fallback as TF
        brief = "عمارة دورين، كل دور شقتين. جهة الشارع: جنوب"
        said = brief + "\nبواجهة منحنية"
        drawn, curved = RL.propose(brief, TF.program()), RL.propose(said, TF.program() + rows_of(said))
        self.assertIsNotNone(curved, "a shape row never costs the fallback its layout")
        self.assertEqual(curved["floors"], drawn["floors"])
        print("PASS: the quick generator and its free layouts take the shape rows")


class TheReviewSaysItInANote(unittest.TestCase):
    def test_the_note_names_his_words_and_does_not_block(self):
        rows = BC.extract(SHAPED_VILLA)
        blocking, advisory = BC.check(house(), rows, SHAPED_VILLA)
        self.assertEqual(blocking, [])
        shapes = [a for a in advisory if a["code"] == BC.SHAPE_CODE]
        self.assertEqual([(a["requirement_id"], a["severity"], a["message"]) for a in shapes],
                         [("brief-shape", "advisory", MAJLIS_NOTE), ("brief-shape-2", "advisory", WALL_NOTE)])
        for a in shapes:
            self.assertEqual(latin(a["message"]), [], "plain Arabic: " + a["message"])
            self.assertNotRegex(a["message"], r"قريب|لاحق|المرحلة القادمة|\d", "no date is promised")
        octagon = "فيلا، صالة مثمنة"
        self.assertEqual([a["message"] for a in BC.check(house(), BC.extract(octagon), octagon)[1]
                          if a["code"] == BC.SHAPE_CODE], ["طلبتَ «صالة مثمنة»" + STRAIGHT], "not drawn: said as before")
        plot = rows_of("أرض مثلثة مساحتها 600 م2")
        self.assertEqual([a["message"] for a in BC.check(house(), plot, "أرض مثلثة مساحتها 600 م2")[1]
                          if a["code"] == BC.SHAPE_CODE],
                         ["ذكرتَ «أرض مثلثة»، ويرسم ACS الأرض حاليًا مستطيلة فقط، فرُسمت الأرض مستطيلة."])
        print("PASS: «طلبتَ «مجلس بواجهة نصف دائرية»، ولم يتّسع المخطط لرسمه…» is a note")

    def test_a_plan_with_shapes_asked_is_approved_as_one_without(self):
        plain_ws, plain_first = lock_workspace(house(), VILLA, BC.extract(VILLA))
        ws, first = lock_workspace(house(), SHAPED_VILLA, BC.extract(SHAPED_VILLA))
        before, after = plain_ws.review(plain_first.id), ws.review(first.id)
        self.assertTrue(before["can_approve"], before["issues"])
        self.assertEqual((after["can_approve"], after["issues"]), (True, []), "the note never blocks")
        self.assertEqual(shape_notes(after), [MAJLIS_NOTE, WALL_NOTE])
        self.assertEqual(shape_notes(before), [])
        approval = ws.approve(first.id, expected_head=first.id, actor_label="owner", confirmed=True,
                              acknowledge_concept_only=True)
        self.assertEqual(approval.revision_id, first.id)
        print("PASS: the review says it, and the plan is approved as it would be without the words")

    def test_the_designer_holds_it_and_its_review_says_it(self):
        held = DW.held_rows({"action": "design_rows", "brief": SHAPED_VILLA})
        # Stage 4: ACS draws both on the saved design where they fit, so neither is listed
        # as something ACS will not do; a round room is, with what is drawn of it.
        self.assertEqual([r["label"] for r in held], ["أبعاد الأرض", "عدد الأدوار"])
        self.assertTrue(all("advisory" not in r for r in held))
        round_ = DW.held_rows({"action": "design_rows", "brief": VILLA + "، مجلس دائري، وصالة مثمنة"})
        self.assertIn({"label": "مجلس دائري", "shown": BC.PART_SHOWN, "advisory": True}, round_)
        self.assertIn({"label": "صالة مثمنة", "shown": BC.SHAPE_SHOWN, "advisory": True}, round_)
        self.assertEqual([r["label"] for r in shape_rows(D.requirements_for(None, [], SHAPED_VILLA))],
                         ["مجلس بواجهة نصف دائرية", "جدار مائل"])
        self.assertIn("invent no other shape", D.SYSTEM, "the designer keeps the room a rectangle at its size")
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        db = SQLitePlanStore(Path(temp.name) / "p.sqlite3")
        db.create_project(PROJECT, owner_id=ACTOR)
        store = SQLitePlanStoreAdapter(db)
        DW.admit(store, PROJECT, ACTOR, {"id": JOB, "expected_head": None,
                                         "resume_command": {"brief": SHAPED_VILLA, "action": "design"}}, house())
        state = S.view(store, PROJECT, ACTOR)
        found = [f for f in state["review_findings"] if f["code"] == BC.SHAPE_CODE]
        # The majlis got its curved bay (said as ACS's assumption); the living room's only
        # outside wall is on the plot's edge, so its angled wall is said in a note.
        self.assertEqual([(f["message"], f["requirement_id"]) for f in found], [(NOTE_LEAD + WALL_NOTE, None)])
        self.assertEqual(state["not_done"], [{"label": "جدار مائل", "shown": BC.UNPLACED_SHOWN}])
        self.assertIn("رُسم ما طلبتَه «مجلس بواجهة نصف دائرية» في «مجلس الرجال» في الدور الأرضي: بُني على جداره "
                      "الشرقي بروز نصف دائري عرضه الصافي 3 م وعمقه 1.5 م. المقاس افترضه ACS لأنك لم تذكره، "
                      "ويمكنك تعديله بالكتابة.", state["planning_assumptions"])
        print("PASS: the designer's design gets the curved majlis, and its review says the wall that did not fit")


class AChatEditAsksForAShape(unittest.TestCase):
    def test_the_shape_asked_for_in_the_chat_is_a_row(self):
        rows = BC.extract(VILLA)
        brief, after, changes = BC.follow_chat_request(house(), house(), VILLA, rows, "اجعل المجلس دائري")
        self.assertEqual(changes, [])
        added = shape_rows(after)
        self.assertEqual([(r["id"], r["label"], r["evidence"], r["source_id"]) for r in added],
                         [("chat-shape", "المجلس دائري", "المجلس دائري", BC.CHAT_SOURCE)])
        self.assertTrue(brief.endswith("\n" + BC.CHAT_LEAD + ": المجلس دائري"))
        self.assertEqual(brief[added[0]["source_span"]["start"]:added[0]["source_span"]["end"]], "المجلس دائري")
        again = BC.follow_chat_request(house(), house(), brief, after, "اجعل المجلس دائري")
        self.assertEqual(len(shape_rows(again[1])), 1, "asked twice, one row")
        for text in ("عالج الملاحظة التالية مع الحفاظ على المتطلبات المؤكدة: اجعل المجلس دائري",
                     "اجعل الواجهة الدائرية مستقيمة", "كبّر المطبخ إلى 5 × 4 م"):
            with self.subTest(text=text):
                self.assertEqual(shape_rows(BC.follow_chat_request(house(), house(), VILLA, rows, text)[1]), [])
        print("PASS: «اجعل المجلس دائري» is a row of the new version; keeping or straightening it is not")

    def test_the_reply_that_changed_nothing_says_why(self):
        ws, first = lock_workspace(house(), VILLA, BC.extract(VILLA))
        with self.assertRaises(ChatEditUnchanged) as caught:
            admit_bound_chat_edit_candidate(ws, [{"text": "اجعل الصالة مثمنة والدرج حلزوني"}], expected_head=first.id,
                                            candidate=house())
        said = ("طلبتَ «الصالة مثمنة» و«الدرج حلزوني»، ويرسم ACS حاليًا الجدران مستقيمة ومتعامدة فقط، "
                "فبقي المخطط كما هو ولم نحسب طلبك منفّذًا.")
        self.assertEqual((caught.exception.code, str(caught.exception), caught.exception.outcome),
                         (CHAT_UNCHANGED_CODE, said, "not_possible"))
        self.assertEqual(latin(said), [])
        # The job keeps the reason, and says it again the same way when the page asks later.
        row = {"error_code": CHAT_UNCHANGED_CODE, "checkpoint": caught.exception.checkpoint(), "provider_calls": 0}
        self.assertEqual((S.unchanged_chat_message(row), S.unchanged_outcome(row)), (said, "not_possible"))
        with self.assertRaises(ChatEditUnchanged) as other:
            admit_bound_chat_edit_candidate(ws, [{"text": "انقل نافذة المجلس"}], expected_head=first.id, candidate=house())
        self.assertTrue(str(other.exception).startswith("لم يتغيّر المخطط: أعاد الذكاء الاصطناعي المخطط نفسه"))
        # Stage 4: a shape ACS draws that finds no outside wall (the living room's only one is
        # on the plot's edge) says so, and the job says it again the same way.
        with self.assertRaises(ChatEditUnchanged) as tight:
            admit_bound_chat_edit_candidate(ws, [{"text": "اجعل جدار الصالة مائل"}], expected_head=first.id,
                                            candidate=house())
        said = ("طلبتَ «جدار الصالة مائل»، ولم يتّسع المخطط لرسمه على جدار خارجي دون أن يمسّ غرفة أخرى أو بابًا "
                "أو موقفًا، أو يخرج عن المساحة القابلة للبناء، فبقي المخطط كما هو ولم نحسب طلبك منفّذًا.")
        self.assertEqual((str(tight.exception), tight.exception.outcome), (said, "not_possible"))
        row = {"error_code": CHAT_UNCHANGED_CODE, "checkpoint": tight.exception.checkpoint(), "provider_calls": 0}
        self.assertEqual(S.unchanged_chat_message(row), said)
        print("PASS: a shape the reply left undrawn says why: not drawn by ACS, or no outside wall for it")

    def test_the_edited_version_says_it_and_stays_approvable(self):
        # Stage 4: the reply returned the plan as it was, and ACS draws the curved wall
        # itself; the version is saved with it, said as ACS's assumption, and stays approvable.
        ws, first = lock_workspace(house(), VILLA, BC.extract(VILLA))
        edited = admit_bound_chat_edit_candidate(ws, [{"text": "اجعل المجلس دائري"}], expected_head=first.id,
                                                 candidate=house())
        self.assertEqual([(r["label"], r.get("drawn"), r.get("part")) for r in shape_rows(json.loads(edited.requirements_json))],
                         [("المجلس دائري", "curve", True)])
        majlis = next(r for r in edited.model["floors"]["level_0"]["rooms"] if r["id"] == "l0_majlis")
        self.assertEqual([(b["kind"], b["edge"]) for b in majlis["bays"]], [("semicircle", "E")])
        self.assertIn("رُسم ما طلبتَه «المجلس دائري» في «مجلس الرجال» في الدور الأرضي: بُني على جداره الشرقي بروز نصف "
                      "دائري عرضه الصافي 3 م وعمقه 1 م. المقاس افترضه ACS لأنك لم تذكره، ويمكنك تعديله بالكتابة.",
                      edited.model["meta"]["assumptions"])
        review = ws.review(edited.id)
        self.assertEqual(shape_notes(review),
                         ["طلبتَ «المجلس دائري»، فرُسم بجدار خارجي منحني؛ أما غرفة دائرية بالكامل فلا يرسمها ACS بعد."])
        self.assertTrue(review["can_approve"], review["issues"])
        print("PASS: «اجعل المجلس دائري» saves a version with its curved wall, says the rest, and stays approvable")


class APlanWithANonRectangularRoom(unittest.TestCase):
    def test_the_message_names_the_room_in_plain_arabic(self):
        model = house()
        majlis = next(r for r in model["floors"]["level_0"]["rooms"] if r["id"] == "l0_majlis")
        majlis["polygon"] = [[3, 6], [9, 6], [9, 10], [6, 11], [3, 10]]
        issues, _ = PR._geometry(model)
        said = ("الغرفة «مجلس الرجال» مرسومة بشكل غير مستطيل، ويرسم ACS الغرف حاليًا مستطيلات فقط، فلا تُعتمد هذه "
                "النسخة. ارسم هذه الغرفة مستطيلًا أو قسّمها إلى مستطيلات، ثم ارفع المخطط من جديد أو أعد الطلب.")
        self.assertEqual([(i["code"], i["severity"], i["message"]) for i in issues],
                         [("UNSUPPORTED_NON_RECTANGULAR_SPACE", "error", said)])
        ws, first = lock_workspace(model, VILLA, BC.extract(VILLA))
        review = ws.review(first.id)
        self.assertFalse(review["can_approve"])
        self.assertIn(said, [i.get("message") for i in review["issues"]])
        nameless = dict(majlis, name="")
        self.assertTrue(PR.non_rectangular_message(nameless).startswith("في المخطط غرفة مرسومة بشكل غير مستطيل"))
        # The job keeps the code only: its message says the same without the room's name.
        job = S.geometry_failure_message("PLAN_GEOMETRY_UNSUPPORTED_NON_RECTANGULAR_SPACE")
        self.assertEqual(job, "في المخطط غرفة مرسومة بشكل غير مستطيل، ويرسم ACS الغرف حاليًا مستطيلات فقط، فلم تُحفظ "
                              "النسخة. ارسم تلك الغرفة مستطيلًا أو قسّمها إلى مستطيلات، ثم ارفع المخطط من جديد أو أعد الطلب.")
        for text in (said, job):
            self.assertEqual(latin(text), [])
        print("PASS: «الغرفة «مجلس الرجال» مرسومة بشكل غير مستطيل…» says what to do")

    def test_a_room_read_from_a_drawing_is_named_in_plain_arabic(self):
        model = house()
        majlis = next(r for r in model["floors"]["level_0"]["rooms"] if r["id"] == "l0_majlis")
        majlis[RR.SHAPE_KEY] = {"reason": "POLYGON", "area_m2": 21.5}
        found = RR.shape_findings(model)
        self.assertEqual(len(found), 1)
        text = RR.shape_note(majlis)
        self.assertTrue(text.startswith("«مجلس الرجال» شكلها في المخطط الأصلي غير مستطيل"), text)
        self.assertEqual(latin(text), [])
        self.assertTrue(found[0]["message"].endswith(text))
        print("PASS: a room read non-rectangular from his drawing is named, in plain Arabic")


if __name__ == "__main__":
    unittest.main(verbosity=1)
