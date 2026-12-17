"""The design's assumptions reach the owner in plain Arabic (live A/B 2026-12-12, D3-02).

A villa's quick generation on live 852baea (plan_ebe4e5d7…) saved V1 with four of
the planner's notes in English, written with the plan's field names. The review
showed them half translated: «ارتفاع الدور 3.6 m and ارتفاع الجدار 3.0 m, عنصر في
التصميم 0.2 m assumed pending structural confirmation». The fix that followed hid
such lines and said only their count; a read of the stored versions then found 20
hidden lines in 8 versions, one of them an engineering fact («Only 3 bathrooms total
… no separate shared bath for other 3 bedrooms»). D3-02 (FB-21):

- the notes are asked for in Arabic where they are written: the quick generator's
  outline message (acs_understand.OUTLINE_MSG; the residential planning policy has no
  room left under its cap) and the designer's report rule;
- a line that opens with an ACS mark («قرار للمالك:»، «افتراض:»، «لم يُنفَّذ كل طلبك:» …)
  is always shown, whatever language follows it;
- letters are counted once the plan's ids, field names, numbers and units are set
  aside, so a mostly Arabic line that names room ids is shown;
- a line still mostly in another language is never dropped: it is sent apart, as
  written («assumptions_other_language»), and the shown list ends with its count
  line, from which the page opens it (test_assumption_notes.mjs). No paid translation.
"""
import copy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "remediation"))
import acs_agent_designer as D
import acs_residential_generation as G
import acs_understand as U
import acs_warehouse_generation as W
from acs_plan_bridge import (OWNER_MARKERS, marked, other_language_line, owner_assumptions, owner_notes,
                             owner_words, untranslated)

# meta.assumptions of the live V1, in its order (the four English lines are the planner's).
LIVE = [
    "dining area sized ~4×5 m per user-noted assumption (مقلط), adjustable",
    "floor_height 3.6 m and wall_h 3.0 m, wall_t 0.2 m assumed pending structural confirmation",
    "stair rectangle later sized for 3.6 m storey (clear length ≥4.05 m) per stair rule",
    "ground and upper corridors added only as circulation backbone, not client-named rooms",
    "حُرّك باب «الدرج» على جداره نفسه ليفتح على بسطة الدور لا على درجات القلبة؛ راجع موقعه.",
    "أُضيفت نافذة 1.2 × 1.2 م على جدار خارجي لـ«غرفة الخادمة»، «غرفة نوم ٤» بلا نافذة؛ راجع موضعها.",
    "افتراض: ارتداد أمامي (الشمال) 4 م — §4-1-4 (4، 5): خمس عرض الشارع ولا يقل عن 3 م، و6 م للشوارع 30 م فأكثر؛ عدّله حسب اشتراطات أمانة منطقتك.",
    "افتراض: 2 مواقف (لفيلا على أرض 750 م²) — §4-1-4 (14): موقف لكل فيلا حتى 400 م² وموقفان لما زاد.",
    "المساحة القابلة للبناء حتى الوجه الخارجي للجدران: x من 1.5 إلى 23.5 م وz من 5.5 إلى 28.5 م (22 × 23 م = 506 م²، 67.47٪ من الأرض). الارتداد يُقاس إلى الوجه الخارجي للجدار.",
    "أُضيف «مخزن» 2.5 × 2.2 م في الدور الأرضي مكان فراغ داخلي لم تغطّه أي غرفة، وبابه من «ممر الدور الأرضي»؛ لم يتغير مقاس أي غرفة.",
]
HEIGHTS = {"floor_height": 3.6, "wall_h": 3.0, "wall_t": 0.2}
# The engineering fact the stored versions hid (D3-02 data check, 2026-12).
BATHS = "Only 3 bathrooms total on the upper floor; no separate shared bath for other 3 bedrooms"
COUNT_4 = "كتب الذكاء الاصطناعي 4 ملاحظات بلغة غير العربية أو برموز هندسية، ولم نترجمها."
PLAN = {**HEIGHTS, "levels": [{"id": "L0", "template": "ground"}, {"id": "L1", "template": "upper"}],
        "floors": {"upper": {"rooms": [
            {"id": "bedroom_master", "name": "غرفة النوم الرئيسية", "doors": [{"id": "d_master"}]},
            {"id": "apt-A-bed1", "name": "غرفة نوم ١"}, {"id": "kitchen", "name": "المطبخ"},
            {"id": "dining", "name": "المقلط"}]}}}


class AskedInArabic(unittest.TestCase):
    LINE = "اكتب كل ملاحظة للمالك في meta.assumptions بعربية واضحة؛ ويجوز أن تبقى المعرّفات والأرقام كما هي."

    def test_the_quick_generator_asks_in_its_outline_message(self):
        self.assertIn(self.LINE, U.OUTLINE_MSG)
        self.assertEqual(U.OUTLINE_MSG.count("meta.assumptions"), 1, "one line, said once")
        self.assertTrue(U.OUTLINE_MSG.endswith("طلب العميل:\n\n"), "the brief still follows the message")

    def test_the_shared_policy_stays_under_its_cap(self):
        # The line is in the stage message, not the residential policy every call pays.
        self.assertNotIn("meta.assumptions", G.PLANNING_SYSTEM)
        self.assertLess(len(G.PLANNING_SYSTEM), 2500)

    def test_the_designer_is_asked_beside_the_report_rule(self):
        rule = "Every note for the owner, in meta.assumptions as in report.md, is written in\n   plain Arabic; ids and numbers may stay as they are."
        self.assertIn(rule, D.SYSTEM)
        report = D.SYSTEM.index("8. Report: write")
        self.assertLess(report, D.SYSTEM.index(rule), "next to the report.md rule, in its step")
        self.assertLess(D.SYSTEM.index(rule), D.SYSTEM.index("9. Keep the deliverables in step"))

    def test_the_warehouse_policy_still_asks_for_arabic_notes(self):
        self.assertIn("Arabic line in the outline's meta.assumptions", W.PLANNING_SYSTEM)


class EveryNoteReachesTheOwner(unittest.TestCase):
    def test_the_live_english_lines_are_told_from_acs_own_lines(self):
        self.assertEqual([untranslated(v) for v in LIVE], [True] * 4 + [False] * 6)
        self.assertFalse(untranslated(None))
        self.assertFalse(untranslated(""))

    def test_the_live_list_keeps_every_line(self):
        shown, other = owner_notes(LIVE, HEIGHTS)
        self.assertEqual(shown[:6], LIVE[4:], "ACS's own lines are kept, in their order")
        self.assertEqual(shown[6], "ارتفاع الدور 3.6 م، وارتفاع الجدار 3 م وسماكته 0.2 م قيم أولية للمراجعة.")
        self.assertEqual(shown[7], COUNT_4, "the count says how many, and that they are untranslated")
        self.assertEqual(len(shown), 8)
        # Before D3-02 these four lines were absent; now each is sent, as written.
        self.assertEqual(other, LIVE[:4], "the notes in another language are sent apart, as written, in order")
        self.assertEqual(len(other) + 6, len(LIVE), "no line is lost")
        self.assertEqual(other_language_line(len(other)), shown[-1])
        self.assertFalse(any(untranslated(v) for v in shown))
        self.assertEqual(owner_assumptions(LIVE, HEIGHTS), shown, "owner_assumptions is the shown list")

    def test_the_hidden_engineering_fact_reaches_the_owner(self):
        shown, other = owner_notes([BATHS] + LIVE[4:6], PLAN)
        self.assertIn(BATHS, other, "the bathroom count fact is sent, word for word")
        self.assertEqual(shown[-1], "كتب الذكاء الاصطناعي ملاحظة واحدة بلغة غير العربية أو برموز هندسية، ولم نترجمها.")

    def test_a_line_with_an_acs_mark_is_always_shown(self):
        for mark in OWNER_MARKERS:
            line = mark + " " + BATHS
            self.assertTrue(marked(line), line)
            shown, other = owner_notes([line], PLAN)
            self.assertEqual((shown, other), ([line], []), line)
        # Written without its marks, or after a bullet, it is the same mark.
        for line in ("لم ينفذ كل طلبك: kitchen size kept because the stair needs the wall",
                     "- قرار للمالك: choose a lift or a larger stair", "• افتراض: front setback assumed 4 m"):
            self.assertEqual(owner_notes([line], PLAN), ([line], []), line)
        self.assertFalse(marked("the owner decides: " + BATHS))

    def test_a_mostly_arabic_line_with_room_ids_stays_visible(self):
        lines = ["نُقل باب bedroom_master وapt-A-bed1 إلى جدار kitchen الشمالي",
                 "أُضيفت d_master في upper بعرض 0.9 m عند L1",
                 "سماكة wall_t = 0.2 m وارتفاع floor_height 3.6 m"]
        for line in lines:
            self.assertFalse(untranslated(line, PLAN), line)
        self.assertEqual(owner_notes(lines, PLAN), (lines, []))
        # A room id is known from the plan: without it, this short line reads as English.
        short = "مطبخ kitchen بجوار dining"
        self.assertFalse(untranslated(short, PLAN))
        self.assertTrue(untranslated(short))
        # Ids and numbers alone are no language: the page reads them by name.
        self.assertEqual(owner_notes(["wall_t=0.2; floor_height=3.6", "apt-A-bed1 kitchen"], PLAN)[1], [])

    def test_a_list_without_another_language_is_left_as_it_is(self):
        self.assertEqual(owner_notes(LIVE[4:], HEIGHTS), (LIVE[4:], []))
        self.assertEqual(owner_notes([], HEIGHTS), ([], []))

    def test_counts_and_heights_are_said_only_where_they_hold(self):
        one = owner_assumptions(LIVE[:1] + LIVE[4:5], HEIGHTS)
        self.assertTrue(one[-1].startswith("كتب الذكاء الاصطناعي ملاحظة واحدة بلغة غير العربية"))
        two = owner_assumptions(LIVE[:2], HEIGHTS)
        self.assertTrue(two[-1].startswith("كتب الذكاء الاصطناعي ملاحظتين بلغة غير العربية"))
        self.assertTrue(other_language_line(12).startswith("كتب الذكاء الاصطناعي 12 ملاحظة "))
        said = ["ارتفاع الدور 3.2 م، وارتفاع الجدار 3 م وسماكته 0.2 م قيم أولية للمراجعة."]
        self.assertEqual(sum("ارتفاع الدور" in v for v in owner_assumptions(said + LIVE[:2], HEIGHTS)), 1,
                         "a height ACS already states is not said twice")
        self.assertFalse(any("ارتفاع الدور" in v for v in owner_assumptions(LIVE[:2], {})),
                         "no height is stated that the plan does not hold")

    def test_the_review_view_sends_every_line(self):
        from test_residential_layout_fallback import program
        from test_connected_workspace import WorkspaceLifecycle, Runner, command, PROJECT, ACTOR
        from acs_residential_layout import propose
        import acs_workspace_service as S
        rows = program()
        brief = 'عمارة دورين، كل دور شقتين. جهة الشارع: جنوب'
        b = copy.deepcopy(propose(brief, rows))
        b['meta']['assumptions'] = LIVE[:4] + ["قرار للمالك: " + BATHS] + list(b['meta']['assumptions'])
        fixture = WorkspaceLifecycle()
        fixture.setUp()
        try:
            cmd = dict(command(), brief=brief, requirements=rows, max_provider_calls=6)
            S.generate_and_save(fixture.store, PROJECT, ACTOR, cmd, runner=Runner(b))
            state = S.view(fixture.store, PROJECT, ACTOR)
        finally:
            fixture.tearDown()
        shown, other = state['planning_assumptions'], state['assumptions_other_language']
        self.assertEqual(other, LIVE[:4], "the English lines reach the page, as written")
        self.assertIn("قرار للمالك: " + BATHS, shown, "a decision for the owner is shown, never set aside")
        self.assertEqual(shown[-1], COUNT_4, shown[-1])


class WordTable(unittest.TestCase):
    def test_wall_thickness_and_carport(self):
        self.assertEqual(owner_words("سماكة الجدار wall_t 0.2 م"), "سماكة الجدار 0.2 م", "not said twice")
        self.assertEqual(owner_words("القيمة wall_t 0.2 م"), "القيمة سماكة الجدار 0.2 م")
        self.assertEqual(owner_words("أُضيف carport أمام المدخل"), "أُضيف مظلة سيارات أمام المدخل")
        self.assertEqual(owner_words("موقف carport موجود"), "موقف مظلل موجود", "a shaded stall stays one")

    def test_a_bracketed_reason_is_kept(self):
        self.assertEqual(owner_words("بقيت السماكة 0.2 م (pending structural confirmation)"),
                         "بقيت السماكة 0.2 م (pending structural confirmation)")
        self.assertEqual(owner_words("بسقيفة (canopy) فوق الموقف"), "بسقيفة فوق الموقف", "a one-word gloss goes")


if __name__ == "__main__":
    unittest.main()
