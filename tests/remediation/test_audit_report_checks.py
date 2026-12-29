"""Audit ENG-08: the «الفحوص» section of the designer's report is written by ACS.

The designer wrote the checks part of report.md in its own words, and could
explain a zoning advisory away in the assumptions. ACS now reads checks.json at
import (review_deliverables) and puts a section of its own at the top of the
report the owner downloads (annotate_report): per check, fixed words on what it
looks at and what it does not verify, and every finding left open as an item.
Offline: the provider's listing and download are patched; no key, no network.
"""
from __future__ import annotations

import json
import re
import unittest
from unittest.mock import patch

import acs_designer_workspace as DW
import acs_report_facts as FACTS

LATIN = re.compile(r"[A-Za-z][A-Za-z_.]*")
ALLOWED_LATIN = {"ACS", "PDF", "checks.json"}


def raw(checks):
    return json.dumps({"checks": checks}, ensure_ascii=False).encode("utf-8")


def row(review, state="SUCCEEDED"):
    return {"state": state, "checkpoint": {"kind": DW.KIND, "review": review}}


class Summary(unittest.TestCase):
    def test_every_arabic_finding_is_kept_blocking_first(self):
        advisories = [{"code": "Z%d" % i, "ar": "ملاحظة توزيع رقم %d" % i} for i in range(25)]
        found = FACTS.checks_summary(raw([
            {"module": "acs_life_safety", "function": "check",
             "blocking": ["الدرجان متقاربان: 4.0 م بين بابيهما."], "advisory": []},
            {"module": "acs_dwelling_zoning", "function": "check", "blocking": [], "advisory": advisories}]))
        self.assertTrue(found["present"])
        life, zoning = found["checks"]
        self.assertEqual((life["blocking"], life["advisory"], life["open"]),
                         (1, 0, [["blocking", "الدرجان متقاربان: 4.0 م بين بابيهما."]]))
        self.assertEqual(zoning["advisory"], 25)
        self.assertEqual([w for _, w in zoning["open"]], [a["ar"] for a in advisories])

    def test_missing_unreadable_and_bounded(self):
        self.assertEqual(FACTS.checks_summary(None), {"present": False})
        for bad in (b"{not json", b"\xff\xfe", b'{"checks": "all passed"}', b"42"):
            self.assertEqual(FACTS.checks_summary(bad), {"present": True, "unread": True}, bad)
        many = [{"module": "acs_validate", "advisory": ["ملاحظة %d" % i for i in range(30)]} for _ in range(40)]
        found = FACTS.checks_summary(raw(many))
        self.assertEqual(len(found["checks"]), FACTS.CHECKS_LISTED)
        self.assertEqual(found["skipped"], 40 - FACTS.CHECKS_LISTED)
        self.assertEqual(sum(len(c["open"]) for c in found["checks"]), FACTS.OPEN_ITEMS)
        self.assertEqual(sum(len(c["open"]) + c["other"] for c in found["checks"]), 30 * FACTS.CHECKS_LISTED,
                         "a finding past the bound is counted, not dropped")
        long = FACTS.checks_summary(raw([{"module": "acs_validate", "advisory": ["كلمة " * 200]}]))
        self.assertLessEqual(len(long["checks"][0]["open"][0][1]), FACTS.ITEM_CHARS)


class Section(unittest.TestCase):
    def section(self, checks):
        return FACTS.checks_markdown(FACTS.checks_summary(raw(checks)))

    def test_each_check_says_what_it_does_not_verify(self):
        modules = sorted(FACTS.CHECK_SCOPE) + ["acs_typology_office", "acs_healthcare_program"]
        text = self.section([{"module": m, "function": "check", "blocking": [], "advisory": []} for m in modules])
        self.assertTrue(text.startswith("## الفحوص\n"), text[:80])
        self.assertIn("لا من كلام التقرير", text)
        self.assertIn("ولا تعني مطابقة كود البناء", text)
        lines = [l for l in text.splitlines() if l.startswith("- **فحص ")]
        self.assertEqual(len(lines), len(modules))
        for line in lines:
            self.assertIn("ولا يتحقق من", line)
            self.assertTrue(line.endswith("النتيجة: بلا ملاحظات."), line)
        self.assertIn("متطلبات الحماية من الحريق كاملةً؛ يراجعها مهندس معتمد", text)
        self.assertIn("اشتراطات أمانة منطقتك لهذه الأرض", text)
        self.assertNotIn("### بنود مفتوحة", text, "nothing left open, no list")

    def test_every_finding_left_is_an_open_item_in_plain_arabic(self):
        text = self.section([
            {"module": "acs_life_safety.py", "function": "check",
             "blocking": ["دور سكني فوق الثالث يحتاج مخرجين (درجين منفصلين) وفيه 1 فقط."],
             "advisory": [{"code": "STAIR_FLIGHT_FITTED", "ar": "تنبيه درج: رُسم الدرج أضيق ليتسع."}]},
            {"module": "acs_dwelling_zoning", "function": "check", "blocking": [],
             "advisory": [{"ar": "المجلس يجاور غرفة نوم"}, "room names not found as written in plans.pdf"]},
            {"module": "my_extra_check", "function": "run", "blocking": [], "advisory": ["تحقق إضافي"]}])
        self.assertIn("النتيجة: ملاحظة واحدة تمنع الاعتماد ولم تُحل وملاحظة واحدة للمراجعة.", text)
        self.assertIn("النتيجة: ملاحظتان للمراجعة.", text)
        self.assertIn("\n### بنود مفتوحة\n", text)
        self.assertIn("- فحص المخارج والأدراج (يمنع الاعتماد ولم يُحل): دور سكني فوق الثالث يحتاج مخرجين", text)
        self.assertIn("- فحص المخارج والأدراج: تنبيه درج: رُسم الدرج أضيق ليتسع.", text)
        self.assertIn("- فحص توزيع المسكن: المجلس يجاور غرفة نوم", text)
        self.assertIn("- فحص لا يعرّفه ACS: تحقق إضافي", text)
        self.assertIn("- **فحص لا يعرّفه ACS**: لا يُعرف ما ينظر فيه وما لا يتحقق منه.", text)
        self.assertIn("- ملاحظات أخرى (1) لم تُعرض هنا لأنها مكتوبة بغير العربية", text)
        self.assertEqual(set(LATIN.findall(text)) - ALLOWED_LATIN, set(),
                         "no internal name or English text reaches the owner")

    def test_an_incomplete_plan_label_names_the_space_in_arabic(self):
        text = self.section([{"module": "acs_drawing_text", "function": "check",
                              "blocking": [], "advisory": ["room names not found as written in plans.pdf: حمام الجناح"]}])
        self.assertIn("دليل الفراغات. حمام الجناح", text)
        self.assertNotIn("plans.pdf", text)
        for flags in ({"judged": True}, {"unread": True}, {}):
            note = FACTS.not_done_markdown([dict(flags, label="الحديقة", shown="راجع المساحة")])
            self.assertIn("حالة الاعتماد", note)
            self.assertNotIn("رُسم الباقي", note)
            self.assertNotIn("لا يمنعك", note)

    def test_no_file_or_an_unreadable_one_says_so(self):
        absent = FACTS.checks_markdown({"present": False})
        self.assertIn("لم يسلّم المصمم ملف الفحوص (checks.json)", absent)
        self.assertIn("ولا يعتمد ACS ما يذكره التقرير عنها.", absent)
        unread = FACTS.checks_markdown({"present": True, "unread": True})
        self.assertIn("تعذّر على ACS قراءة ملف الفحوص", unread)
        self.assertIn("لا يذكر أي فحص", FACTS.checks_markdown(FACTS.checks_summary(raw([]))))


class Report(unittest.TestCase):
    DATA = "تقرير المصمم\n".encode("utf-8")

    def test_the_section_opens_the_report_the_owner_downloads(self):
        checks = FACTS.checks_summary(raw([{"module": "acs_validate", "blocking": [], "advisory": []}]))
        served = DW.annotate_report(row({"report": {"present": True, "mismatches": []}, "drawings": None,
                                         "section": True, "unconfirmed": None, "checks": checks}), self.DATA)
        self.assertEqual(served, (FACTS.checks_markdown(checks) + "\n---\n\n").encode("utf-8") + self.DATA)

    def test_after_acs_notices_and_before_the_report(self):
        checks = {"present": False}
        served = DW.annotate_report(row({"report": {"present": False}, "section": True, "unconfirmed": None,
                                         "checks": checks}), self.DATA).decode("utf-8")
        self.assertTrue(served.startswith("## " + DW.REPORT_NOTICE + "\n\n- لم يسلّم المصمم تقرير التصميم."), served)
        notice, rest = served.split("\n## الفحوص\n", 1)
        self.assertIn("المرجع هو التصميم المحفوظ", notice)
        self.assertTrue(rest.endswith("\n---\n\nتقرير المصمم\n"), rest)

    def test_a_design_reviewed_before_this_is_served_as_before(self):
        quiet = {"report": {"present": True, "mismatches": []}, "drawings": None, "section": True,
                 "unconfirmed": None}
        self.assertEqual(DW.annotate_report(row(quiet), self.DATA), self.DATA)
        self.assertEqual(DW.annotate_report(row(dict(quiet, checks={"present": False}), state="FAILED"),
                                            self.DATA), self.DATA)


class Review(unittest.TestCase):
    def review(self, files, body=b"{}"):
        def download(session, file_id, client, **kw):
            return None, body if file_id == "chk" else b"# report\n"
        with patch.object(DW.D, "outputs", lambda *a, **k: files), patch.object(DW.D, "download", download), \
                patch.object(DW, "_log", lambda *a, **k: None):
            return DW.review_deliverables("s", "p", {"floors": {}, "levels": []}, None)

    def test_checks_json_is_read_bounded(self):
        report = {"filename": "outputs/report.md", "file_id": "rep", "size_bytes": 10}
        body = raw([{"module": "acs_plot_rules", "blocking": [], "advisory": ["نسبة التغطية 61%"]}])
        listed = {"filename": "outputs/checks.json", "file_id": "chk", "size_bytes": len(body)}
        found = self.review([report, listed], body)
        self.assertEqual(found["checks"]["checks"][0]["open"], [["advisory", "نسبة التغطية 61%"]])
        self.assertEqual(self.review([report])["checks"], {"present": False})
        over = dict(listed, size_bytes=DW.CHECKS_MAX_BYTES + 1)
        self.assertEqual(self.review([report, over], body)["checks"], {"present": True, "unread": True})


if __name__ == "__main__":
    unittest.main(verbosity=2)
