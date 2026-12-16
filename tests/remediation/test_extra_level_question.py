"""FB-41 (1): a storey count that leaves out the annex or roof room the brief names.

Live, 15 Dec: «ابي فيلا دورين … وغرفة الشغالة بالسطح» and «فيلا من دورين مع ملحق علوي»
confirmed two storeys; the plan drew the roof room as a third storey and failed its own
floor count (PLAN_LAYOUT_INCOMPLETE) after the paid calls. Now:

- «سطح» words (بالسطح، غرفة سطح، في/على/فوق السطح، دور السطح) are an extra storey like
  «ملحق»/«روف» (acs_room_words.json storeys/annex), and «بدون سطح»/«بدون ملحق» are not;
- a confirmed storey count equal to the count the brief states beside such a storey is
  asked about, in the owner's words, before any job or paid call (generation and the
  designer alike); a count that takes it in is not.

Offline: no provider, nothing paid.
"""
import asyncio
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import acs_brief_check as BC  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
import acs_workspace_http as H  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402
from test_connected_workspace import command  # noqa: E402
from test_workspace_job_lifecycle import Harness, call  # noqa: E402

MAID = ("السلام عليكم، ابي فيلا دورين على ارض 20 في 25. ابي خمس غرف نوم كلها فوق وكل غرفة بحمامها. "
        "وغرفة الشغالة بالسطح.")
ANNEX = "أرغب في تصميم فيلا من دورين مع ملحق علوي على أرض مساحتها 375 م² (15 × 25 م)."


def levels(n, evidence="دورين"):
    return [{"id": "levels", "metric": "level_count", "expected": n, "source": "requested",
             "evidence": evidence, "confirmed": True}]


class Words(unittest.TestCase):
    def test_roof_words_are_an_extra_storey_and_their_negation_is_not(self):
        for text, extra in (("فيلا دورين وغرفة الشغالة بالسطح", True), ("فيلا دورين وغرفة سطح", True),
                            ("فيلا دورين وغرفة غسيل في السطح", True), ("فيلا دورين مع روف", True),
                            ("فيلا دورين مع ملحق علوي", True), ("فيلا دورين ودور السطح فيه غرفة خادمة", True),
                            ("فيلا دورين بدون ملحق", False), ("فيلا دورين بدون سطح", False),
                            ("فيلا دورين بدون غرفة سطح", False), ("فيلا دورين وما ابي قبو ولا ملحق", False),
                            ("فيلا دورين والسطح للخدمات والصيانة", False), ("فيلا دورين وسطح الماء 3 × 7", False),
                            ("فيلا دورين ومسطحات خضراء", False), ("فيلا دورين وخزان على السطح", False),
                            ("فيلا دورين وخزان بالسطح", False), ("فيلا دورين مع ألواح طاقة شمسية فوق السطح", False)):
            with self.subTest(text=text):
                self.assertEqual(BC.extra_level(BC.plain(text)), extra)
                rows = [r["expected"] for r in BC.extract(text) if r["metric"] == "level_count"]
                self.assertEqual(rows, [] if extra else [2], "the brief's own count is held only without one")

    def test_a_basement_is_extra_but_not_above(self):
        low = BC.plain("عمارة ثلاثة أدوار ومواقف في القبو")
        self.assertEqual((BC.extra_level(low), BC.extra_level(low, above=True)), (True, False))


class Question(unittest.TestCase):
    def test_the_count_the_brief_states_beside_a_roof_room_is_asked_in_his_words(self):
        asked = BC.extra_level_conflict(MAID, levels(2))
        self.assertIn("«دورين»", asked)
        self.assertIn("«وغرفة الشغالة بالسطح»", asked)
        self.assertIn("فاجعل عدد الأدوار 3", asked)
        self.assertIn("لم يُحتسب أي طلب", asked)
        annex = BC.extra_level_conflict(ANNEX, levels(2))
        self.assertIn("«ملحق علوي»", annex)
        self.assertIn("«دورين»", annex, "the count is quoted as the page quotes it, without «من»")
        self.assertNotIn("«من دورين»", annex)

    def test_no_question_when_the_count_takes_it_in_or_the_brief_rules_it_out(self):
        self.assertIsNone(BC.extra_level_conflict(MAID, levels(3)))
        self.assertIsNone(BC.extra_level_conflict("فيلا دورين بدون ملحق على أرض 20 × 25 م", levels(2)))
        self.assertIsNone(BC.extra_level_conflict("فيلا دورين بدون سطح", levels(2)))
        self.assertIsNone(BC.extra_level_conflict("فيلا دورين، 3 أدوار إجمالًا مع ملحق علوي", levels(2)))
        self.assertIsNone(BC.extra_level_conflict("عمارة ثلاثة أدوار ومواقف في القبو", levels(3)),
                          "a basement is not a storey above the count")
        self.assertIsNone(BC.extra_level_conflict(MAID, []), "nothing confirmed, nothing to ask")

    def test_generation_refuses_before_any_job(self):
        cmd = dict(command(), brief=MAID, requirements=levels(2))
        with self.assertRaises(PlanError) as ctx:
            S.generation_command(cmd)
        self.assertEqual(ctx.exception.code, "BRIEF_EXTRA_LEVEL_UNCLEAR")
        self.assertIn("بالسطح", str(ctx.exception))

    def test_the_designer_asks_the_same(self):
        with self.assertRaises(PlanError) as ctx:
            DW.stated_requirements(levels(2), MAID)
        self.assertEqual(ctx.exception.code, "BRIEF_EXTRA_LEVEL_UNCLEAR")


class NothingStarts(Harness):
    def setUp(self):
        super().setUp()
        self.started = []

        async def finish(store, project_id, actor_id, cmd):
            self.started.append(cmd)
        p = patch.object(self.middleware, "_finish", finish)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(H.ACTIVE_PROJECTS.clear)

    async def test_no_job_row_and_no_paid_start(self):
        status, body = await call(self.middleware, dict(command(), brief=MAID, requirements=levels(2)))
        await asyncio.gather(*list(self.middleware.tasks))
        self.assertGreaterEqual(status, 400, body)
        self.assertEqual(body["error"]["code"], "BRIEF_EXTRA_LEVEL_UNCLEAR")
        self.assertIn("وغرفة الشغالة بالسطح", body["error"]["message"])
        self.assertEqual((self.table.rows, self.started), ({}, []), "nothing written, nothing paid")


if __name__ == "__main__":
    unittest.main(verbosity=2)
