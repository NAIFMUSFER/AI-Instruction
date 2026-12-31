"""What a full design keeps separately from the logs. All storage calls are local doubles."""
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import acs_auth_gateway as gateway
import acs_designer_workspace as workspace
import acs_openai_design as design

PROJECT = "11111111-1111-4111-8111-111111111111"
JOB = "22222222-2222-4222-8222-222222222222"
PAGE = (ROOT / "public/privacy.html").read_text(encoding="utf-8")
AR, EN = [re.sub(r"\s+", " ", re.sub("<[^>]+>", "", part))
          for part in PAGE.split('<section class="card en"', 1)]


class PrivacyRecovery(unittest.TestCase):
    def test_usage_cleanup_discloses_batch_size_and_delays(self):
        migrations = ROOT / "supabase/migrations"
        expire = (migrations / "20261208120000_acs_journey_events.sql").read_text(encoding="utf-8")
        record = (migrations / "20261223190000_acs_visit_measure.sql").read_text(encoding="utf-8")
        self.assertIn("x.created_at < now() - interval '180 days'", expire)
        self.assertIn("acs_private.acs_journey_expire(64)", record)
        self.assertIn("تجاوز عمرها 180 يومًا", AR)
        self.assertIn("حتى 64 سجلًا", AR)
        self.assertIn("قد يتأخر الحذف", AR)
        self.assertIn("older than 180 days", EN)
        self.assertIn("up to 64 records", EN)
        self.assertIn("Deletion may be delayed", EN)

    def test_complete_reply_goes_to_project_storage_and_can_be_read_after_restart(self):
        store, row = object(), {"project_id": PROJECT, "id": JOB}
        reply = '{"report":"مخطط تجريبي"}'
        name = workspace.object_name(PROJECT, JOB, design.ANSWER)
        self.assertEqual(workspace.BUCKET, gateway.DESIGN_FILES_BUCKET)
        with patch.object(design, "_HELD", {}), patch.object(workspace, "object_request") as storage:
            self.assertTrue(design.keep_answer(store, row, reply))
            storage.assert_called_once_with(store, "POST", name, reply.encode(), "application/json")
            design._HELD.clear()
            storage.return_value = reply.encode()
            self.assertEqual(design.kept_answer(store, PROJECT, JOB), reply)
            storage.assert_called_with(store, "GET", name)

    def test_memory_copy_has_a_count_limit_disclosed_in_both_languages(self):
        size = design._HELD_MOST
        with patch.object(design, "_HELD", {}):
            for n in range(size + 1):
                design._in_hand({"project_id": PROJECT, "id": str(n)}, f"example response {n}")
            self.assertEqual(len(design._HELD), size)
            self.assertNotIn((PROJECT, "0"), design._HELD)
        self.assertIn(f"إلى {size} ردًا في الذاكرة", AR)
        self.assertIn(f"up to {size} responses in memory", EN)

    def test_expiry_uses_a_monotonic_clock_and_retries_do_not_extend_it(self):
        row = {"project_id": PROJECT, "id": JOB}
        with patch.object(design, "_HELD", {}), patch.object(design.time, "monotonic") as clock, \
                patch.object(workspace, "object_request", return_value=b"stored") as storage:
            clock.return_value = 10
            design._in_hand(row, "temporary")
            clock.return_value = 10 + design._HELD_TTL_S - 1
            self.assertEqual(design.kept_answer(None, PROJECT, JOB), "temporary")
            storage.assert_not_called()
            design._in_hand(row, "temporary")
            clock.return_value += 1
            self.assertEqual(design.kept_answer(None, PROJECT, JOB), "stored")
            self.assertEqual(design._HELD, {})
            storage.assert_called_once()
            design._in_hand(row, "another")
            clock.return_value += design._HELD_TTL_S
            design.sweep_answers()
            self.assertEqual(design._HELD, {})
        self.assertEqual(design._HELD_TTL_S, 30 * 60)
        self.assertIn("بعد 30 دقيقة", AR)
        self.assertIn("after 30 minutes", EN)

    def test_only_successful_deletion_forgets_all_local_answers_of_the_project(self):
        other = "33333333-3333-4333-8333-333333333333"
        with patch.object(design, "_HELD", {}):
            design._in_hand({"project_id": PROJECT, "id": JOB}, "first")
            design._in_hand({"project_id": PROJECT, "id": "job2"}, "second")
            self.assertIsNone(design._held_answer(other, JOB))
            design._in_hand({"project_id": other, "id": JOB}, "separate")
            with patch.object(gateway, "_request", side_effect=[(200, []), (409, {"message": "ACS_PROJECT_BUSY"})]):
                self.assertIsNotNone(gateway._delete_project_rows("fixture", PROJECT))
            self.assertEqual(design._held_answer(PROJECT, JOB), "first")
            with patch.object(gateway, "_request", side_effect=[(200, []), (200, {})]):
                self.assertIsNone(gateway._delete_project_rows("fixture", PROJECT))
            self.assertIsNone(design._held_answer(PROJECT, JOB))
            self.assertIsNone(design._held_answer(PROJECT, "job2"))
            self.assertEqual(design._held_answer(other, JOB), "separate")

    def test_project_deletion_includes_the_recovery_object_returned_by_the_database(self):
        name = workspace.object_name(PROJECT, JOB, design.ANSWER)
        entry = workspace.BUCKET + ":" + name
        with patch.object(gateway, "_request", side_effect=[(200, [entry]), (200, {}), (200, {})]) as call:
            self.assertIsNone(gateway._delete_project_rows("fixture", PROJECT))
            remove = call.call_args_list[1]
            self.assertEqual(remove.args, ("DELETE", "/storage/v1/object/" + workspace.BUCKET))
            self.assertEqual(remove.kwargs["payload"], {"prefixes": [name]})

    def test_notice_distinguishes_logs_and_project_recovery_in_both_languages(self):
        for page, terms in [
            (AR, ("سجلات التشغيل", "نسخة الاستعادة", "نص الرد كما وصل", "التخزين الخاص بالمشروع",
                  "عند اكتمال حذف المشروع", "سجل جلسة التصميم")),
            (EN, ("operational logs", "Recovery copy", "response text as received", "private project storage",
                  "when project deletion completes", "design session history")),
        ]:
            for term in terms:
                with self.subTest(term=term):
                    self.assertIn(term, page)
        self.assertIn("ما لا يُخزَّن في سجلات التشغيل", AR)
        self.assertIn("What is NOT stored in operational logs", EN)
        self.assertNotIn("ما لا يُخزَّن على الخادم", AR)
        self.assertNotIn("What is NOT stored</h3>", PAGE)


if __name__ == "__main__":
    unittest.main(verbosity=2)
