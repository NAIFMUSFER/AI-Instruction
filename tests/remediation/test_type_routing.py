"""FB-38: the building type read and routed the same way on every path.

- D1-44: «هنجر», «عنبر», «مول», «مستوصف», «صيدلية» and the rest-house, office and shop
  briefs are read as their type (the study corpus holds the 38 misread briefs); a type
  the brief names comes before one only its rooms suggest (acs_programs.read_type), while
  the trial gate of closed types still counts points alone (by_name=False).
- D1-13: a plan's checks follow its type as acs_programs reads it, not its raw label: a
  mosque named «مسجد جامع» or "Mosque" takes the mosque pack, a cold store the warehouse
  checks, and a car workshop keeps the general exit checks.
- D1-46: the server refuses a quick job for a type the quick generator does not draw,
  in plain Arabic, before any job row or paid call.

Offline: no provider, nothing paid.
"""
import asyncio
import re
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import acs_programs as P  # noqa: E402
import acs_type_review as TR  # noqa: E402
import acs_type_scopes as TS  # noqa: E402
import acs_workspace_http as H  # noqa: E402
import acs_workspace_service as S  # noqa: E402
import warehouse_planning as W  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402
from test_connected_workspace import command as base_command  # noqa: E402
from test_workspace_job_lifecycle import Harness, call  # noqa: E402

ROW = {'id': 'width', 'metric': 'site_width_m', 'expected': 20, 'source': 'requested',
       'evidence': '20', 'confirmed': True}


def command(brief, **extra):
    return dict(base_command(), brief=brief, requirements=[dict(ROW)], **extra)


def read(text):
    r = P.read_type(text)
    return r["type"], r["confident"]


class Words(unittest.TestCase):
    def test_the_fix_plan_live_check_reads_a_warehouse(self):
        self.assertEqual(read("ابي هنقر تخزين 25×40"), ("warehouse", True))

    def test_shell_words_name_a_warehouse_or_a_factory_and_the_brief_decides(self):
        bare = P.read_type("هنجر")
        self.assertEqual((bare["type"], bare["runner_up"], bare["confident"]), ("warehouse", "factory", False))
        for text, pid in (("عنبر تخزين 30×50 مع رصيف", "warehouse"), ("مصنع جاهز صغير (هنجر)", "factory"),
                          ("ساحة شاحنات ومكاتب", "warehouse"), ("cross dock 60x30", "warehouse"),
                          ("ثلاجة تبريد 20×30", "cold_store")):
            with self.subTest(text=text):
                self.assertEqual(read(text)[0], pid)

    def test_a_ward_a_shed_over_a_majlis_and_a_room_in_a_building_are_not_its_type(self):
        self.assertNotEqual(read("عنبر مرضى من دورين")[0], "warehouse")
        self.assertEqual(read("فيلا مع مجلس تحت هنجر")[0], "villa")
        self.assertNotEqual(read("مركز صحي من دور واحد فيه استقبال وصيدلية")[0], "retail")
        self.assertEqual(read("Polyclinic of two floors with a pharmacy")[0], "clinic")

    def test_the_new_names_are_read_as_their_type(self):
        for text, pid in (("مول تجاري من ثلاثة أدوار", "retail"), ("صيدلية صغيرة", "retail"),
                          ("مستوصف صغير", "clinic"), ("مكتب محاماة في دور واحد", "office"),
                          ("مكتب شركة صغيرة", "office"), ("ابي فلة دورين", "villa"),
                          ("تاون هاوس دورين مع كراج", "villa"), ("a mall of 3 floors", "retail")):
            with self.subTest(text=text):
                self.assertEqual(read(text)[0], pid)

    def test_words_that_only_contain_a_name_are_not_it(self):
        for text in ("حفلة تخرج", "طفلة", "جوال محمول"):
            with self.subTest(text=text):
                self.assertNotIn(read(text)[0], {"villa", "retail"})
        self.assertEqual(read("a small villa of two floors"), ("villa", True), "«small» is no «mall»")

    def test_a_named_type_comes_before_one_only_its_rooms_suggest(self):
        self.assertEqual(read("استراحة فيها مجلس ومطبخ وحمامين ومسبح")[0], "istiraha")
        # The trial gate counts points alone, so a closed type's rooms are not outranked by a name.
        clinic_rooms = "فيلا فيها غرفة كشف وغرفة أشعة ومختبر وانتظار وصيدلية"
        self.assertEqual(read(clinic_rooms)[0], "villa")
        self.assertEqual(P.read_type(clinic_rooms, by_name=False)["type"], "clinic")
        # A villa is named beside it: he is asked, never refused (27 December 2026).
        self.assertIsNone(TS.closed_request(clinic_rooms))
        self.assertIn("نوع «عيادة» غير متاح", TS.closed_tie(clinic_rooms))

    def test_a_dispensary_goes_to_the_closed_health_gate(self):
        found = TS.closed_request("أبغى مستوصف من دورين فيه استقبال وصيدلية")
        self.assertEqual(found and found["type"], "clinic")


class Packs(unittest.TestCase):
    """Every type goes through the server review with the pack its type takes."""

    EXPECTED = {"office": "office", "retail": "retail", "commercial": "retail", "mixed_use": "retail",
                "school": "school", "hotel": "hotel", "clinic": "healthcare", "hospital": "healthcare",
                "mosque": "mosque"}

    def test_every_program_takes_its_pack_by_id(self):
        for pid in P.PROGRAMS:
            with self.subTest(pid=pid):
                self.assertEqual(TR.pack_of({"meta": {"type": pid}}), self.EXPECTED.get(pid))

    def test_a_mosque_label_takes_the_mosque_pack(self):
        for label in ("mosque", "Mosque", "مسجد جامع", "جامع"):
            with self.subTest(label=label):
                self.assertEqual(TR.pack_of({"meta": {"type": label}}), "mosque")
        self.assertEqual(TR.pack_of({"meta": {}}, "مسجد جمعة على أرض 30 × 40 م"), "mosque")
        self.assertIsNone(TR.pack_of({"meta": {"type": "villa"}}, "فيلا بجانب المسجد"))

    def test_a_cold_store_takes_the_warehouse_checks_and_a_workshop_keeps_its_exits(self):
        for label in ("cold_store", "مستودع تبريد", "Cold storage", "warehouse", "مستودع", "factory"):
            with self.subTest(label=label):
                self.assertTrue(W.is_warehouse({"meta": {"type": label}}))
        for label in ("auto_workshop", "ورشة سيارات", "villa", "office", "", "عمارة"):
            with self.subTest(label=label):
                self.assertFalse(W.is_warehouse({"meta": {"type": label}}))
        room = {"id": "r1", "role": "storage", "rect": [0, 0, 20, 30], "walls": ["N", "S", "E", "W"],
                "doors": [], "windows": []}
        model = {"floors": {"g": {"rooms": [room]}}, "levels": [{"index": 0, "template": "g"}]}
        cold, _, _ = TR.findings(dict(model, meta={"type": "cold_store"}))
        workshop, _, _ = TR.findings(dict(model, meta={"type": "auto_workshop"}))
        self.assertNotIn("life_safety", cold, "the warehouse checks hold a cold store's exits")
        self.assertIn("life_safety", workshop, "a car workshop keeps the general exit checks")


class QuickRefusal(unittest.TestCase):
    def test_a_type_the_quick_generator_does_not_draw_is_refused_in_arabic(self):
        for brief, chosen, name in (("فندق من ستة أدوار فيه مطعم وصالة استقبال", None, "فندق"),
                                    ("مبنى من ثلاثة أدوار", "office", P.program("office")["name_ar"]),
                                    ("مصنع جاهز صغير (هنجر)", None, P.program("factory")["name_ar"])):
            with self.subTest(brief=brief), self.assertRaises(PlanError) as caught:
                S.generation_command(command(brief, **({"building_type": chosen} if chosen else {})))
            self.assertEqual(caught.exception.code, "QUICK_TYPE_NOT_DRAWN")
            message = str(caught.exception)
            self.assertIn("«%s»" % name, message)
            self.assertIn("التوليد السريع يرسم المباني السكنية والمستودعات فقط", message)
            self.assertIsNone(re.search(r"[A-Za-z]{3,}", message), message)

    def test_homes_warehouses_and_cold_stores_pass_and_accepted_requests_are_not_asked_again(self):
        for brief in ("فيلا من دورين", "ابي هنقر تخزين 25×40", "ثلاجة تبريد 20×30", "عمارة سكنية من 3 أدوار"):
            with self.subTest(brief=brief):
                self.assertEqual(S.generation_command(command(brief))["brief"], brief)
        hotel = "فندق من ستة أدوار فيه مطعم"
        resumed = command(hotel, resume_job_id="88888888-8888-4888-8888-888888888888")
        self.assertEqual(S.generation_command(resumed)["brief"], hotel)
        self.assertEqual(S.generation_command(command(hotel), kept=True)["brief"], hotel)

    def test_a_hospital_named_as_a_place_is_not_the_type_on_the_quick_path_or_in_its_worker(self):
        brief = "سكن عمال من ثلاثة أدوار قرب المستشفى."
        self.assertEqual(S.brief_type(command(brief)), "residential")
        self.assertEqual(S.generation_command(command(brief))["brief"], brief)
        seen = []

        class Stop(Exception):
            pass

        def residential(type_id):
            seen.append(type_id)
            raise Stop()
        import acs_understand as U
        with patch.object(U, "_is_residential", residential), self.assertRaises(Stop):
            S.generate_plan_candidate(brief, {}, None, 1)
        self.assertEqual(seen, ["residential"], "the worker reads the brief as the refusal does")
        with self.assertRaises(PlanError) as caught:
            S.generation_command(command("مكاتب إدارية تابعة لمستشفى خاص."))
        self.assertEqual(caught.exception.code, "QUICK_TYPE_NOT_DRAWN")
        self.assertIn("«%s»" % P.program("office")["name_ar"], str(caught.exception))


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
        status, body = await call(self.middleware, command("فندق من ستة أدوار فيه مطعم وصالة استقبال"))
        await asyncio.gather(*list(self.middleware.tasks))
        self.assertGreaterEqual(status, 400, body)
        self.assertEqual(body["error"]["code"], "QUICK_TYPE_NOT_DRAWN")
        self.assertEqual((self.table.rows, self.started), ({}, []), "nothing written, nothing paid")


if __name__ == "__main__":
    unittest.main(verbosity=2)
