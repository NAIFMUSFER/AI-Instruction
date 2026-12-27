"""tools/review_compare.py: which buildings a new version of the code judges otherwise.

Run: ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_review_compare.py
"""
import contextlib
import io
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools")]

import review_compare as RC  # noqa: E402


class ReviewCompare(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plans = RC.buildings()

    def test_it_holds_every_kind_of_building_the_repository_keeps(self):
        names = set(self.plans)
        self.assertGreater(len(names), 200)
        for expected in ("facts_buildings/home", "facts_buildings/warehouse", "typology_fixtures/hotel",
                         "tests/remediation/fixtures/designer/villa_pilot.building"):
            self.assertIn(expected, names)

    def test_a_rule_that_blocks_a_sound_building_is_listed_and_fails(self):
        """A copy of the code with one stricter rule, against the code as it is."""
        chosen = {k: self.plans[k] for k in ("facts_buildings/warehouse", "facts_buildings/mosque", "facts_buildings/l_plate")}
        with tempfile.TemporaryDirectory() as folder:
            stricter = Path(folder) / "code"
            stricter.mkdir()
            for path in ROOT.iterdir():
                if path.is_file() and path.suffix in (".py", ".json"):
                    shutil.copy(path, stricter)
            shutil.copytree(ROOT / "tools", stricter / "tools", ignore=shutil.ignore_patterns("__pycache__"))
            rule = stricter / "warehouse_planning.py"
            rule.write_text(rule.read_text(encoding="utf-8") + '''
_before = blocking_findings
def blocking_findings(model, *rest):
    return _before(model, *rest) + ([{"code": "TEST_RULE", "severity": "error", "message": "قاعدة أشد"}]
                                    if model["meta"]["type"] == "warehouse" else [])
''', encoding="utf-8")
            printed, held = io.StringIO(), RC.buildings
            RC.buildings = lambda: chosen
            try:
                with contextlib.redirect_stdout(printed):
                    same = RC.main([str(ROOT), str(ROOT)])
                    code = RC.main([str(ROOT), str(stricter)])
            finally:
                RC.buildings = held
        lines = printed.getvalue().splitlines()
        self.assertEqual(same, 0)
        self.assertEqual(lines[0], "3 buildings reviewed: 0 change their verdict, 0 keep it with other notes, 0 with other words only.")
        self.assertEqual(code, 1)
        self.assertEqual(lines[1:], [
            "3 buildings reviewed: 1 change their verdict, 0 keep it with other notes, 0 with other words only.",
            "! VERDICT  facts_buildings/warehouse: can be approved -> blocked",
            "      + blocks  TEST_RULE: قاعدة أشد"])

    def test_a_note_in_other_words_is_not_a_note_come_and_gone(self):
        old = {"a": {"can": True, "issues": [], "advisories": [["X", "one"], ["Y", "same"]]}, "b": {"error": "PlanError: bad"},
               "c": {"can": True, "issues": [], "advisories": []}}
        new = {"a": {"can": True, "issues": [], "advisories": [["X", "two"], ["Y", "same"]]},
               "b": {"can": False, "issues": [["Z", "now"]], "advisories": []}, "c": {"error": "KeyError: 'x'"}}
        a, b, c = RC.changes(old, new)
        self.assertEqual((a["came"], a["went"], a["reworded"], a["worse"]), ([], [], [("advisories", "X", "one", "two")], False))
        self.assertEqual((b["was"], b["now"], b["came"], b["worse"]), ("cannot be reviewed", "blocked", [("issues", "Z", "now")], False))
        self.assertEqual((c["now"], c["worse"], c["error"]), ("cannot be reviewed", True, "KeyError: 'x'"))

    def test_a_stop_that_becomes_a_question_is_shown_as_one_and_is_not_worse(self):
        old = {"a": {"can": False, "issues": [["M", "four of five"]], "advisories": []}, "b": {"can": True, "issues": [], "advisories": []}}
        new = {"a": {"can": True, "issues": [], "asked": [["M", "four of five"]], "advisories": []},
               "b": {"can": False, "issues": [["Z", "now"]], "asked": [], "advisories": []}}
        a, b = RC.changes(old, new)
        self.assertEqual((a["was"], a["now"], a["worse"]), ("blocked", "can be approved once asked", False))
        self.assertEqual((a["came"], a["went"]), ([("asked", "M", "four of five")], [("issues", "M", "four of five")]))
        self.assertTrue(b["worse"])
        self.assertIn("      + asks    M: four of five", RC.told([a, b], 2).splitlines())
        # A plan approved with its questions answered that is stopped later is worse too.
        self.assertTrue(RC.changes({"a": new["a"]}, {"a": old["a"]})[0]["worse"])

    def test_a_name_that_is_no_version_is_refused(self):
        with tempfile.TemporaryDirectory() as folder, self.assertRaises(SystemExit) as refused:
            RC.version("no-such-version", folder)
        self.assertIn("no-such-version", str(refused.exception))


if __name__ == "__main__":
    unittest.main(verbosity=2)
