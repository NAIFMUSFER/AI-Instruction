"""Readiness D1-48 (finding A10-10): the school pack measured every school as one
classroom of 30 pupils and never knew a mixed school, whatever the brief said.

The review now hands the pack the classroom count (the brief check's own row), the
class size the brief states, and «مختلطة»; «بنين وبنات» (a complex of two schools)
and «غير مختلطة» are not a mixed school.

The classroom count itself is held by the brief check's row (a blocking mismatch);
the pack's PROGRAM_ROLE_MISSING and ROOM_TOO_SMALL stay shadow codes (logged, never
shown), and SCHOOL_MIXED_GENDER is shown as advice (acs_type_review.json).
"""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "remediation"))

import acs_type_review as TR  # noqa: E402
import typology_fixtures as TF  # noqa: E402


def codes(brief):
    return [f["code"] for f in TR.findings(TF.school(), brief)[1]]


def minima(brief):
    """The classroom minimum area each classroom finding names (m²)."""
    out = set()
    for f in TR.findings(TF.school(), brief)[1]:
        if f["code"] == "ROOM_TOO_SMALL" and "فصل دراسي" in f["message"]:
            out.add(float(re.search(r"تخطيطي ([\d.]+)", f["message"]).group(1)))
    return out


class SchoolBrief(unittest.TestCase):
    def test_counts_read_from_the_brief(self):
        said = {"أبغى مدرسة ابتدائية من دورين، فيها 12 فصلًا ومكتبة": {"classrooms": 12},
                "مدرسة بنين فيها ستة فصول، الفصل 25 طالب": {"classrooms": 6, "class_size": 25},
                "مدرسة 8 فصول كل فصل فيه 30 طالبًا": {"classrooms": 8, "class_size": 30},
                "مدرسة بنات 10 فصول، 28 طالبة في الفصل": {"classrooms": 10, "class_size": 28},
                "روضة 6 فصول سعة الفصل 20 طفل": {"classrooms": 6, "class_size": 20},
                "مدرسة بنين": {}}
        for brief, counts in said.items():
            self.assertEqual(TR._school_counts(brief), counts, brief)

    def test_who_the_school_is_for(self):
        said = {"مدرسة مختلطة 8 فصول": "mixed", "مدرسة غير مختلطة للبنين": "boys",
                "مجمع مدارس بنين وبنات": "girls", "روضة مختلطة": "early_childhood",
                "مدرسة بنين": "boys", "مدرسة": None}
        for brief, gender in said.items():
            self.assertEqual(TR._school_gender(brief), gender, brief)

    def test_fewer_classrooms_than_asked_is_found(self):
        self.assertNotIn("PROGRAM_ROLE_MISSING", codes("مدرسة بنين فيها 8 فصول"))
        missing = [f for f in TR.findings(TF.school(), "مدرسة بنين فيها 12 فصلًا")[1]
                   if f["code"] == "PROGRAM_ROLE_MISSING"]
        self.assertEqual(len(missing), 1)
        self.assertEqual(missing[0]["severity"], "error")
        self.assertIn("12", missing[0]["message"])
        self.assertIn("8", missing[0]["message"])

    def test_the_stated_class_size_sets_the_classroom_area(self):
        self.assertEqual(minima("مدرسة بنين 8 فصول"), {55.74})           # 30 pupils, the default
        self.assertEqual(minima("مدرسة بنين 8 فصول، الفصل 40 طالب"), {74.32})

    def test_a_mixed_school_is_said_in_plain_arabic(self):
        found = TR.findings(TF.school(), "مدرسة مختلطة 8 فصول")[1]
        self.assertIn("SCHOOL_MIXED_GENDER", [f["code"] for f in found])
        self.assertNotIn("SCHOOL_MIXED_GENDER", codes("مجمع مدارس بنين وبنات"))
        for f in found:     # «فصل a» is the fixture's own room name
            self.assertIsNone(re.search(r"[A-Za-z]", re.sub(r"«[^»]*»", "", f["message"])), f["message"])


if __name__ == "__main__":
    unittest.main()
