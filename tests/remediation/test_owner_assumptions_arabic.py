"""The design's assumptions reach the owner in plain Arabic (live A/B 2026-12-12).

A villa's quick generation on live 852baea (plan_ebe4e5d7…) saved V1 with four of
the planner's notes in English, written with the plan's field names. The review
showed them half translated: «ارتفاع الدور 3.6 m and ارتفاع الجدار 3.0 m, عنصر في
التصميم 0.2 m assumed pending structural confirmation». Now:

- the residential planning policy asks for plain Arabic notes, as the warehouse
  policy already did;
- the review never shows a line written in English: it stays in the version as
  written and is said in one Arabic line, and the storey and wall heights are
  said from the plan itself.
"""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import acs_generation as G
import acs_residential_generation as R
import acs_warehouse_generation as W
from acs_plan_bridge import owner_assumptions, untranslated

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


class PlannerWritesArabic(unittest.TestCase):
    def test_the_planning_policies_ask_for_plain_arabic_notes(self):
        self.assertTrue(R.PLANNING_SYSTEM.endswith(G.OWNER_TEXT_RULE))
        # The warehouse policy already asked for Arabic lines, within its size budget.
        self.assertIn("Arabic line in the outline's meta.assumptions", W.PLANNING_SYSTEM)
        self.assertIn("plain Arabic", G.OWNER_TEXT_RULE)
        for key in ("meta.assumptions", "floor_height", "wall_t"):
            self.assertIn(key, G.OWNER_TEXT_RULE)


class ReviewShowsArabicOnly(unittest.TestCase):
    def test_the_live_english_lines_are_told_from_acs_own_lines(self):
        self.assertEqual([untranslated(v) for v in LIVE], [True] * 4 + [False] * 6)
        self.assertFalse(untranslated(None))
        self.assertFalse(untranslated(""))

    def test_the_live_list_reads_in_arabic_with_the_plan_heights(self):
        shown = owner_assumptions(LIVE, HEIGHTS)
        self.assertEqual(shown[:6], LIVE[4:], "ACS's own lines are kept, in their order")
        self.assertEqual(shown[6], "ارتفاع الدور 3.6 م، وارتفاع الجدار 3 م وسماكته 0.2 م قيم أولية للمراجعة.")
        self.assertEqual(shown[7], "كتب الذكاء الاصطناعي 4 ملاحظات بالإنجليزية عن التصميم، "
                                   "فلم نعرضها هنا؛ وهي محفوظة مع النسخة كما كتبها.")
        self.assertEqual(len(shown), 8)
        self.assertFalse(any(untranslated(v) for v in shown))
        self.assertFalse(any(word in v for v in shown for word in ("floor_height", "wall_t", "assumed")))

    def test_a_list_without_english_is_left_as_it_is(self):
        self.assertEqual(owner_assumptions(LIVE[4:], HEIGHTS), LIVE[4:])
        self.assertEqual(owner_assumptions([], HEIGHTS), [])

    def test_counts_and_heights_are_said_only_where_they_hold(self):
        one = owner_assumptions(LIVE[:1] + LIVE[4:5], HEIGHTS)
        self.assertTrue(one[-1].startswith("كتب الذكاء الاصطناعي ملاحظة واحدة بالإنجليزية"))
        two = owner_assumptions(LIVE[:2], HEIGHTS)
        self.assertTrue(two[-1].startswith("كتب الذكاء الاصطناعي ملاحظتين بالإنجليزية"))
        said = ["ارتفاع الدور 3.2 م، وارتفاع الجدار 3 م وسماكته 0.2 م قيم أولية للمراجعة."]
        self.assertEqual(sum("ارتفاع الدور" in v for v in owner_assumptions(said + LIVE[:2], HEIGHTS)), 1,
                         "a height ACS already states is not said twice")
        self.assertFalse(any("ارتفاع الدور" in v for v in owner_assumptions(LIVE[:2], {})),
                         "no height is stated that the plan does not hold")

    def test_the_review_view_shows_no_english_line(self):
        from test_residential_layout_fallback import program
        from test_connected_workspace import WorkspaceLifecycle, Runner, command, PROJECT, ACTOR
        from acs_residential_layout import propose
        import acs_workspace_service as S
        rows = program()
        brief = 'عمارة دورين، كل دور شقتين. جهة الشارع: جنوب'
        b = copy.deepcopy(propose(brief, rows))
        b['meta']['assumptions'] = LIVE[:4] + list(b['meta']['assumptions'])
        fixture = WorkspaceLifecycle()
        fixture.setUp()
        try:
            cmd = dict(command(), brief=brief, requirements=rows, max_provider_calls=6)
            S.generate_and_save(fixture.store, PROJECT, ACTOR, cmd, runner=Runner(b))
            shown = S.view(fixture.store, PROJECT, ACTOR)['planning_assumptions']
        finally:
            fixture.tearDown()
        self.assertTrue(shown)
        self.assertFalse(any(untranslated(v) for v in shown), shown)
        self.assertTrue(shown[-1].startswith("كتب الذكاء الاصطناعي 4 ملاحظات بالإنجليزية"), shown[-1])


if __name__ == "__main__":
    unittest.main()
