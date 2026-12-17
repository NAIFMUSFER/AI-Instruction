"""Readiness D1-19 (FB-09): every row of the building-code matrix is checked or
listed as not checked.

The matrix (readiness phase A11, 68 rows: stairs, parking, setbacks and coverage,
rooms, exits, corridors, doors, access, light and ventilation, other) is copied in
fixtures/sbc_matrix_rows.json with, for each row, where ACS stands on it now:

- checked: the module and the finding code (or words) that compute and show it; a
  typology pack's code kept in shadow (acs_type_review "shadow_reasons") does not
  count, since its result is never shown;
- not_checked: the row of «ما لم نفحصه لهذا النوع» (acs_type_scopes.json) that lists
  it, for the building types named there; for each of them the row never reads
  checked, even when every check that can run on that type ran;
- disclosed: the files and the words that tell the user it is not checked, or that
  its value is an assumption.

A row A11 found not checked (or with a wrong threshold) is listed as not checked or
disclosed; a row A11 found partial says which part is not checked ("gap") and lists
or discloses it, or names the fix that checks it now. Offline; reads no scratchpad.

Run: ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_sbc_matrix_rows.py
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import acs_programs as P
import acs_type_review as TR
import acs_type_scopes as TS

ROOT = Path(__file__).resolve().parents[2]
MATRIX = json.loads((Path(__file__).resolve().parent / "fixtures" / "sbc_matrix_rows.json").read_text(encoding="utf-8"))
GROUPS = {"ST": 10, "PK": 13, "SB": 13, "RM": 4, "EX": 9, "CR": 3, "DR": 5, "AC": 3, "VL": 4, "OT": 4}
SHADOW = set(TR.SPEC["shadow_reasons"])
PACK_MODULES = ("acs_typology_", "acs_healthcare_program")
REVIEW_ROWS = {row["check"]: row for row in TR.SPEC["rows"].values()}


def packs_of(type_id):
    """The packs acs_type_review.findings runs on a plan of this type."""
    ran = []
    pack = TR.pack_of({"meta": {"type": type_id}})
    if pack:
        ran.append(pack)
    industrial = (P.PROGRAMS.get(type_id) or {}).get("domain") == "industrial"
    if type_id not in TR.SPEC["life_safety_skip_types"] and not industrial:
        ran.append("life_safety")
    # Readiness FB-10 (D1-64): the dead-end measure runs on every type; it gives its code
    # where a storey above the ground that needs two exits has a common corridor.
    ran.append("dead_ends")
    if type_id in TR.SPEC["dwelling_types"]:
        ran.append("dwelling_zoning")
    return ran


def can_run(code, type_id):
    """False for a type_* check the review cannot give on this type: no pack of the
    type gives a shown code of its row, or a code the row needs (acs_type_review.checks;
    rooms of the right role are assumed present). Every other check code can run."""
    row = REVIEW_ROWS.get(code)
    if row is None:
        return True
    given = set()
    for pack in packs_of(type_id):
        given |= TR.PACK_CODES.get(pack, frozenset())
    return bool(set(row["codes"]) & TR.SHOWN & given) and set(row.get("needs") or ()) <= given


def types_of(entry):
    return list(TS.SPEC["types"]) if entry["types"] == "all" else entry["types"]


def disclosures(row):
    return row.get("disclosed") or []


class TheMatrix(unittest.TestCase):
    def test_all_sixty_eight_rows_are_here(self):
        ids = [row["id"] for row in MATRIX["rows"]]
        expected = ["%s-%02d" % (group, n) for group, count in GROUPS.items() for n in range(1, count + 1)]
        self.assertEqual(len(ids), 68)
        self.assertEqual(sorted(ids), sorted(expected))

    def test_every_row_is_checked_or_listed_as_not_checked(self):
        for row in MATRIX["rows"]:
            with self.subTest(row=row["id"]):
                listed = bool(row.get("not_checked") or disclosures(row))
                self.assertTrue(row.get("checked") or listed, row["id"])
                status = row["a11_status"]
                if status in ("NOT_CHECKED", "WRONG_THRESHOLD"):
                    self.assertTrue(listed, "A11 found it not checked: it is listed or disclosed as such")
                if status == "PARTIAL":
                    self.assertTrue(row.get("gap"), "a partial row says which part is not checked")
                    self.assertTrue(listed or row.get("fixed_by"), "and lists or discloses that part")


class Checked(unittest.TestCase):
    def test_each_checked_row_names_a_finding_that_is_shown(self):
        sources = {}
        for row in MATRIX["rows"]:
            for item in row.get("checked") or ():
                with self.subTest(row=row["id"], item=item):
                    module = item["module"]
                    text = sources.setdefault(module, (ROOT / module).read_text(encoding="utf-8"))
                    needle = item.get("code") or item.get("text")
                    self.assertTrue(needle, row["id"])
                    self.assertIn(needle, text, "%s computes %s" % (module, needle))
                    if item.get("code") and module.startswith(PACK_MODULES):
                        self.assertNotIn(item["code"], SHADOW, "a pack code kept in shadow is not shown")
                        self.assertIn(item["code"], TR.SHOWN)


class NotChecked(unittest.TestCase):
    def test_each_not_checked_row_is_listed_and_never_reads_checked(self):
        for row in MATRIX["rows"]:
            for entry in row.get("not_checked") or ():
                rid = entry["row"]
                self.assertIn(rid, TS.SPEC["rows"], row["id"])
                for type_id in types_of(entry):
                    with self.subTest(row=row["id"], scope=rid, type=type_id):
                        self.assertIn(rid, TS.SPEC["types"][type_id])
                        if rid == "plot":
                            continue    # reads checked on the plot's figures; see the next test
                        ran = sorted(code for code in TS.CHECK_CODES if can_run(code, type_id))
                        scope = TS.scope({"meta": {"type": type_id}}, "", ran)
                        status = {r["id"]: r["status"] for r in scope["rows"]}
                        self.assertEqual(status[rid], "NOT_CHECKED", "every check that can run on this type ran")

    def test_the_plot_row_on_defaults_says_it_is_not_the_plots_own(self):
        # SB-11: on the national defaults the plot row says so, not plain «checked».
        scope = TS.scope({"meta": {"type": "villa"}}, "", ["plot_defaults"])
        plot = next(r for r in scope["rows"] if r["id"] == "plot")
        self.assertEqual(plot["status"], "CHECKED")
        self.assertIn("لا باشتراطات أرضك", plot["status_ar"])

    def test_dead_ends_can_read_checked_and_healthcare_exits_read_not_checked(self):
        # D1-16: the packs' dead-end code is kept in shadow; since readiness FB-10 (D1-64)
        # acs_life_safety measures the dead ends on every type, so their row can be checked
        # (the packs' own code still checks no row). D1-18 (refuted in part): clinic and
        # hospital exits read not checked, since the healthcare pack computes no travel distance.
        self.assertTrue(can_run("type_dead_ends", "office"))
        self.assertNotIn("EGRESS_DEAD_END", TR.PACK_CODES["office"] | TR.PACK_CODES["life_safety"])
        self.assertTrue(can_run("type_exits", "office"))
        for type_id in ("clinic", "hospital", "apartment"):
            self.assertFalse(can_run("type_exits", type_id), type_id)


class Disclosed(unittest.TestCase):
    def test_each_disclosure_is_in_its_file(self):
        for row in MATRIX["rows"]:
            for item in disclosures(row):
                with self.subTest(row=row["id"], file=item["file"]):
                    self.assertIn(item["text"], (ROOT / item["file"]).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
