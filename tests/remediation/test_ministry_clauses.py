"""Readiness D1-61 (FB-09): every Ministry clause number ACS shows exists in the
Ministry's text.

ACS cited «§4-4 (5)» and «§4-4 (8)» (and «§4-1-4», «§4-2-4»): the residential
requirements («اشتراطات المباني السكنية»، 2024) have no such sections. Their numbering,
copied from the readiness extraction of the Ministry's PDF into
fixtures/ministry_clauses.json, is: chapter 4's 12 general items (cited «البند N من
الفصل 4»), sections 1-4 (villas), 2-4 (apartment buildings) and 3-4, each with its
items in brackets, and section 4-1-5 (room sizes).

The test reads every clause reference in the files that show Ministry clauses to the
owner (and in the plot-rules document), and in the texts the plot rules write at run
time, and checks each section and item against the fixture. Offline; reads no
scratchpad.

Run: ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_ministry_clauses.py
"""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import acs_plot_rules as PR
from test_plot_rules import REVIEW_BRIEF, REVIEW_REQUIREMENTS, program

ROOT = Path(__file__).resolve().parents[2]
CLAUSES = json.loads((Path(__file__).resolve().parent / "fixtures" / "ministry_clauses.json").read_text(encoding="utf-8"))
# Where Ministry clauses are written: the plot rules, the villa and room checks, the
# room minimums the review cites, the page's plot and room modules, and the document.
FILES = ("acs_plot_rules.py", "acs_villa_program.py", "acs_residential_access.py", "acs_floor_layout.py",
         "acs_room_minimums.json", "public/app/core/plot-rules.mjs", "public/app/core/residential-program.mjs",
         "public/app/core/local-apartment.mjs", "docs/architecture/plot-rules.md")
# «البند 2-4 (1، 2)», «والبند 1-4 (11)», «§4-1-5 (1)», "section 1-4": a numbered section,
# its items optional; and a bare «2-4 (4)» as the comments and the document write it.
_WORD = r"(?<!\w)(?:و?(?:بالبند|للبند|البند)|بند)\s+"
SECTION = re.compile(r"(?:§\s*|" + _WORD + r"|\b(?:section|clause)s?\s+)(\d+(?:-\d+){1,2})(?:\s*\(([\d،,\s–-]+)\))?"
                     r"|(?<![\w.-])(\d+-\d+(?:-\d+)?)\s*\(([\d،,\s–-]+)\)")
# «البند 5 من الفصل 4»: a general item of a chapter.
CHAPTER_ITEM = re.compile(_WORD + r"(\d+)\s+من\s+الفصل\s+(\d+)")
GONE = ("§4-4", "§ 4-4", "4-4 (5)", "4-4 (8)", "§4-1-4", "§4-2-4", "4-1-4 (", "4-2-4 (")


def items(text):
    """The item numbers of «(1، 2)», «(4، 5)» or «(1–3)»."""
    out = []
    for part in re.split(r"[،,]", text):
        part = part.strip()
        span = re.match(r"^(\d+)\s*[–-]\s*(\d+)$", part)
        if span:
            out += list(range(int(span.group(1)), int(span.group(2)) + 1))
        elif part.isdigit():
            out.append(int(part))
    return out


def problems(text):
    """Every reference in ``text`` the Ministry's numbering does not have."""
    bad = []
    for m in SECTION.finditer(text):
        section, listed = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        known = CLAUSES["sections"].get(section)
        if known is None:
            bad.append(m.group(0))
            continue
        for n in items(listed or ""):
            if not 1 <= n <= known["items"]:
                bad.append(m.group(0))
    for m in CHAPTER_ITEM.finditer(text):
        chapter = CLAUSES["chapters"].get(m.group(2))
        if chapter is None or not 1 <= int(m.group(1)) <= chapter["items"]:
            bad.append(m.group(0))
    return bad


def runtime_texts():
    """The texts the plot rules write: refs, assumptions and notes of both defaults."""
    out = [PR.VILLA_UNITS_REF, PR.ANNEX_UNIT_REF, PR.PILOTIS_REF, PR.FRONT_PARKING_REF]
    for d in (PR.DEFAULTS["villa"], PR.DEFAULTS["apartments"]):
        out += [v for v in d.values() if isinstance(v, str)]
        out.append(PR.coverage_text(d))
    return out


class Numbering(unittest.TestCase):
    def test_the_fixture_matches_the_extraction(self):
        self.assertEqual({k: v["items"] for k, v in CLAUSES["sections"].items()},
                         {"1-4": 15, "2-4": 8, "3-4": 8, "4-1-5": 2})
        self.assertEqual(CLAUSES["chapters"]["4"]["items"], 12)
        for section in CLAUSES["sections"].values():
            self.assertTrue(all(1 <= int(n) <= section["items"] for n in section["cited"]))

    def test_the_reader_finds_bad_numbers(self):
        self.assertEqual(problems("البند 2-4 (1، 2) والبند 1-4 (11) والبند 5 من الفصل 4"), [])
        self.assertEqual(len(problems("§4-4 (5)")), 1)
        self.assertEqual(len(problems("البند 2-4 (9)")), 1)
        self.assertEqual(len(problems("البند 13 من الفصل 4")), 1)
        self.assertEqual(len(problems("بالبند 4-2-4 (6)")), 1)
        self.assertEqual(len(problems("والبند 4-4 (8)")), 1)
        self.assertEqual(len(problems("ratio of clause 2-4 (12)")), 1)
        self.assertEqual(len(problems("setbacks 2-4 (4) | 1-4 (16)")), 1)
        self.assertEqual(len(problems("1-4 (4–5)")), 0)


class Shown(unittest.TestCase):
    def test_every_clause_in_the_files_exists(self):
        for name in FILES:
            with self.subTest(file=name):
                text = (ROOT / name).read_text(encoding="utf-8")
                self.assertEqual(problems(text), [])
                for gone in GONE:
                    self.assertNotIn(gone, text)

    def test_every_clause_the_plot_rules_write_exists(self):
        texts = runtime_texts()
        plot = {"streets": ["N"], "parking": {"placement": "front_setback", "count": 6}}
        for brief, requirements in ((REVIEW_BRIEF, REVIEW_REQUIREMENTS), ("فيلا سكنية", program(levels=2, units=1))):
            rules = PR.resolve(dict(plot), brief, requirements, "C")
            texts += [v for v in rules.values() if isinstance(v, str)]
            texts += [s for v in rules.values() if isinstance(v, list) for s in v if isinstance(s, str)]
            texts += [str(v) for v in rules.values() if isinstance(v, dict)]
        for text in texts:
            with self.subTest(text=text[:60]):
                self.assertEqual(problems(text), [])
                self.assertNotIn("§", text)

    def test_the_pilotis_and_front_parking_items_are_chapter_four_general_items(self):
        # D1-61: once «§4-4 (5)» and «§4-4 (8)».
        self.assertIn("البند 5 من الفصل 4", PR.PILOTIS_REF)
        self.assertIn("البند 8 من الفصل 4", PR.FRONT_PARKING_REF)
        self.assertIn("البند 1-4 (11)", PR.FRONT_PARKING_REF)


if __name__ == "__main__":
    unittest.main(verbosity=2)
