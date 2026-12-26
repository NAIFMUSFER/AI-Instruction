"""One building type, whatever word the designer wrote for it (audit of 25 Dec 2026).

The same plan got walls round its closed rooms, dock checks and the warehouse's review as
"warehouse", and none of them as "distribution_center", «مستودع» or "cold-storage": each reader
compared the word with its own list. The import now reads the word once (acs_programs.named_type
and checked_type) and keeps the designer's own in meta.type_stated. No provider call."""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests/remediation")]

import acs_agent_designer as D  # noqa: E402
import acs_design_rules as R  # noqa: E402
import acs_programs as P  # noqa: E402
import acs_type_scopes as TS  # noqa: E402
import acs_workspace_service as S  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
from test_designer_item_forms import ACTOR, JOB, PROJECT, qa_warehouse, store  # noqa: E402

WORDS = (("warehouse", "warehouse"), ("Warehouse ", "warehouse"), ("distribution_center", "warehouse"),
         ("storage-building", "warehouse"), ("مستودع", "warehouse"), ("cold_store", "warehouse"),
         ("cold-storage", "warehouse"), ("logistics_center", "warehouse"), ("industrial_building", "industrial"),
         ("light_industrial", "industrial"), ("مبنى صناعي", "industrial"), ("manufacturing_facility", "factory"),
         ("manufacturing_plant", "factory"), ("production_facility", "factory"), ("مصنع", "factory"),
         ("office_building", "office"), ("apartment_building", "apartment"), ("mixed-use", "mixed_use"),
         ("mixed_use", "mixed_use"), ("car_showroom", "retail"), ("فيلا", "villa"), ("villa", "villa"))


def meta_after(word):
    building = {"meta": {"type": word}, "floors": {"g": {"rooms": []}}}
    return D.normalise_building(building)["meta"]


def typed(word):
    building = qa_warehouse()
    building["meta"]["type"] = word
    return D.normalise_building(building)


class TheTypeWord(unittest.TestCase):
    def test_every_word_becomes_the_program_the_checks_read(self):
        for word, kind in WORDS:
            with self.subTest(word=word):
                self.assertEqual(meta_after(word)["type"], kind)
                self.assertIn(kind, P.PROGRAMS)

    def test_the_designers_own_word_is_kept_beside_it(self):
        self.assertEqual(meta_after("distribution_center")["type_stated"], "distribution_center")
        self.assertNotIn("type_stated", meta_after("warehouse"), "nothing was read into it")

    def test_a_word_that_names_no_program_stays_as_written(self):
        for word in ("building", "نادي رياضي", "", "structure"):
            self.assertEqual(meta_after(word), {"type": word})
        # The program says less than these: whoever counts flats or checks homes reads the word.
        for word in ("residential apartment building", "Residential Villa", "سكني", "mixed-use residential building"):
            self.assertEqual(meta_after(word), {"type": word})

        for word in ("سكن ممرضات تابع لمستشفى", "villa with an examination room, radiology and a lab"):
            meta = meta_after(word)
            self.assertEqual(TS.plan_closed({"meta": meta, "floors": {}}), TS.plan_closed({"meta": {"type": word}, "floors": {}}),
                             "the trial's closed types are decided as before")

    def test_a_design_with_no_type_is_still_a_dwelling(self):
        for meta in ({}, {"type": None}, {"type": ["warehouse"]}):
            building = {"meta": copy.deepcopy(meta), "floors": {"g": {"rooms": []}}}
            self.assertEqual(D.normalise_building(building)["meta"], meta)
        self.assertNotIn("meta", D.normalise_building({"floors": {}}))

    def test_reading_twice_changes_nothing(self):
        once = typed("cold_store")
        twice = D.normalise_building(copy.deepcopy(once))
        self.assertEqual((once["meta"]["type"], once["meta"]["type_stated"]),
                         (twice["meta"]["type"], twice["meta"]["type_stated"]))
        self.assertEqual(twice["meta"]["type_stated"], "cold_store")

    def test_the_same_plan_gets_the_same_walls_and_the_same_review(self):
        def result(word):
            tmp, plans = store()
            self.addCleanup(tmp.cleanup)
            building = typed(word)
            rid = DW.admit(plans, PROJECT, ACTOR, {"id": JOB, "expected_head": None,
                                                   "resume_command": {"brief": "مستودع"}}, building)
            review = S.workspace(plans, PROJECT, ACTOR).review(rid)
            return (json.dumps(building["floors"], sort_keys=True, ensure_ascii=False), review["can_approve"],
                    [i["code"] for i in review["issues"]], [a["code"] for a in review["advisories"]])
        want = result("warehouse")
        self.assertIn('"walls": "full"', want[0])
        for word in ("distribution_center", "مستودع", "cold_store", "cold-storage", "storage_facility"):
            with self.subTest(word=word):
                self.assertEqual(result(word), want)

    def test_the_label_words_are_never_read_in_a_customers_text(self):
        """«مبنى صناعي» as a design's type names it; inside a brief it may be the neighbour."""
        labels = {label for key, words in P.REGISTRY["type_labels"].items() if not key.startswith("_") for label in words}
        strong = {word for program in P.PROGRAMS.values() for word in program.get("strong", [])}
        self.assertFalse(labels & strong)
        self.assertEqual(P.read_type("فيلا دورين بجوار مبنى صناعي")["type"], "villa")
        self.assertEqual(P.read_type("villa next to an industrial building")["type"], "villa")

    def test_the_designer_is_told_the_exact_word(self):
        for brief, kind in (("مستودع تبريد 40 × 30 م", "warehouse"), ("مصنع أثاث", "factory"), ("فيلا دورين", "villa"),
                            ("مبنى مكاتب", "office")):
            with self.subTest(brief=brief):
                self.assertIn('meta.type is exactly "%s"' % kind, R.text(brief))


if __name__ == "__main__":
    unittest.main()
