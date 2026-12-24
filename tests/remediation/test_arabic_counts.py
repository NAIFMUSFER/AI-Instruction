"""Arabic number agreement in user-visible text: 1, 2, 3, 10, 11 and 100 for each builder."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import acs_api_errors as E  # noqa: E402
import acs_agent_designer as AD  # noqa: E402
import acs_brief_check as BC  # noqa: E402
import acs_distance as DI  # noqa: E402
import acs_dwelling_zoning as DZ  # noqa: E402
import acs_plan_drafting as PD  # noqa: E402
import acs_plot_rules as PR  # noqa: E402
import acs_report_facts as RF  # noqa: E402

NUMS = (1, 2, 3, 10, 11, 100)


class Counts(unittest.TestCase):
    def check(self, fn, expected):
        self.assertEqual([fn(n) for n in NUMS], expected)

    def test_ar_count(self):
        self.check(lambda n: E.ar_count(n, "دور واحد", "دوران", "أدوار", "دورًا"),
                   ["دور واحد", "دوران", "3 أدوار", "10 أدوار", "11 دورًا", "100 دور"])

    def test_floors_flats_stalls(self):
        self.check(DZ._floors_ar, ["دور واحد", "دوران", "3 أدوار", "10 أدوار", "11 دورًا", "100 دور"])
        self.check(PR._flats_words, ["شقة واحدة", "شقتان", "3 شقق", "10 شقق", "11 شقة", "100 شقة"])
        # After a verb or a preposition: «لا تكفي شقتين»، «في دورين»، «كتبتَ دورًا واحدًا».
        self.check(lambda n: PR._flats_words(n, True), ["شقة واحدة", "شقتين", "3 شقق", "10 شقق", "11 شقة", "100 شقة"])
        self.check(lambda n: PR._floors_words(n, True), ["دور واحد", "دورين", "3 أدوار", "10 أدوار", "11 دورًا", "100 دور"])
        self.check(lambda n: DZ._floors_ar(n, True), ["دورًا واحدًا", "دورين", "3 أدوار", "10 أدوار", "11 دورًا", "100 دور"])
        self.check(PR._stalls_words, ["موقف واحد", "موقفان", "3 مواقف", "10 مواقف", "11 موقفًا", "100 موقف"])
        self.check(PR._floors_words, ["دور واحد", "دوران", "3 أدوار", "10 أدوار", "11 دورًا", "100 دور"])

    def test_parking_words(self):
        self.check(PD.parking_words, ["موقف واحد", "موقفان", "3 مواقف", "10 مواقف", "11 موقفًا", "100 موقف"])
        self.assertEqual(PD.parking_words(0), "")

    def test_notes_and_rooms(self):
        self.check(RF._notes, ["ملاحظة واحدة", "ملاحظتان", "3 ملاحظات", "10 ملاحظات", "11 ملاحظة", "100 ملاحظة"])
        self.check(BC._rooms_count, ["غرفة واحدة", "غرفتان", "3 غرف", "10 غرف", "11 غرفة", "100 غرفة"])
        self.check(DI._segments_ar, ["مقطع واحد", "مقطعان", "3 مقاطع", "10 مقاطع", "11 مقطعًا", "100 مقطع"])

    def test_designer_notes(self):
        for n, word in zip(NUMS, ["رف واحد", "رفين", "3 أرفف", "10 أرفف", "11 رفًّا", "100 رف"]):
            filled = {k: 0 for k in AD._COMPLETERS}
            filled["racks"] = n
            self.assertIn(word, AD._filled_notes("X", filled)[0])

    def test_error_messages_plain(self):
        for code, text in E.MESSAGE_AR.items():
            for bad in ("JSON", "مفتاح", "نشر", "عطل داخلي", "POST"):
                self.assertNotIn(bad, text, code)
            self.assertNotRegex(text.replace("ACS", ""), r"[A-Za-z]{3,}", code)

    def test_a_message_says_the_team_was_told_only_when_an_alert_is_raised(self):
        for code, text in E.MESSAGE_AR.items():
            self.assertEqual("أُبلغ فريق" in text, code in E.OPERATOR_ALERT_CODES, code)

    def test_a_room_without_a_name_is_called_by_its_role(self):
        from acs_storey_names import said_name
        self.assertEqual([said_name(r) for r in ({"id": "receiving", "role": "receiving", "name": None},
                                                 {"id": "z1", "role": "storage", "name": " تخزين جاف "},
                                                 {"id": "z2", "role": "new_role"}, {})],
                         ["منطقة الاستلام", "تخزين جاف", "z2", "فراغ"])

    def test_our_own_fault_is_not_put_on_the_owners_words(self):
        for code in (E.ACS_INTEGRATION_ERROR, E.ACS_UPSTREAM_BAD_REQUEST, E.ACS_UPSTREAM_MAX_TOKENS):
            self.assertIn("من جهتنا", E.MESSAGE_AR[code])
            self.assertNotIn("اختصر", E.MESSAGE_AR[code])


if __name__ == "__main__":
    unittest.main()
