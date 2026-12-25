"""The last step of a paid quick generation or written edit (audit 25 Dec 2026, service1#3).

The request was answered and paid for; then one read failed, the answer to the save was
lost, or another tab saved a small edit. Each of these threw the result away, and the page
could say «لم تُحفظ نسخة جديدة» over a version that was saved. Through the real middleware
and the in-memory store; the provider's reply is a synthetic one and nothing is paid."""
import json
import re
import unittest
from pathlib import Path
from unittest.mock import patch

import acs_supabase_plan_store as STORE
import acs_understand as U
import test_workspace_job_lifecycle as T
from test_workspace_job_lifecycle import ACTOR, H, JOBS, OTHER, PROJECT, PlanError, call, command

EDIT = "66666666-6666-4666-8666-666666666666"
ROOT = Path(__file__).resolve().parents[2]


def away():
    return PlanError("STORE_UNAVAILABLE", "Supabase plan store is unavailable")


class LastStep(unittest.IsolatedAsyncioTestCase):
    setUp = T.GeneratedVersionChoice.setUp
    head, history = T.GeneratedVersionChoice.head, T.GeneratedVersionChoice.history
    job, poll, manual_edit = (T.GeneratedVersionChoice.job, T.GeneratedVersionChoice.poll,
                              T.GeneratedVersionChoice.manual_edit)

    async def first(self):
        await self.job(dict(command(), job_id=OTHER))
        return self.head()

    async def edit(self, head, meanwhile=None, change=None, job=EDIT):
        """A written edit that renames room b (or makes ``change`` to it); ``meanwhile`` runs before its
        reply. Its paid requests."""
        asked = []

        def reply(*args, **kwargs):
            asked.append(1)
            if meanwhile:
                meanwhile()
            return json.dumps({"edit": {"floors": {"ground": {"rooms": [dict(change or {"name": "مخزن المؤونة"}, id="b")]}}}},
                              ensure_ascii=False)
        runner = JOBS.JobRunner(executor="thread")
        with patch.object(JOBS, "default_runner", lambda: runner), patch.object(U, "call_llm", side_effect=reply):
            await self.job({"action": "chat_edit", "job_id": job, "expected_head": head, "confirmed": True,
                            "max_provider_calls": 3, "notes": [{"text": "غيّر اسم الغرفة إلى مخزن المؤونة"}]})
        return len(asked)

    def rooms(self):
        ws = H.SERVICE.workspace(self.store, PROJECT, ACTOR)
        return {r["id"]: r for r in ws.get(ws.head).model["floors"]["ground"]["rooms"]}

    def fails_once(self, name, after=False):
        """The store's ``name`` fails once: before it did anything, or after (its answer is lost)."""
        real, left = getattr(self.store, name), [1]

        def broken(*args, **kwargs):
            if not left[0]:
                return real(*args, **kwargs)
            left[0] = 0
            if after:
                real(*args, **kwargs)
            raise away()
        setattr(self.store, name, broken)

    async def test_a_newer_version_leaves_the_finished_edit_to_be_chosen_for_nothing(self):
        head = await self.first()
        paid = await self.edit(head, lambda: self.manual_edit([0, 0, 7, 7]))
        newer, job = self.head(), await self.poll(EDIT)
        self.assertEqual((paid, job["state"], job["error_code"]), (1, "FAILED", "GENERATION_CONFLICT"))
        self.assertEqual((job["choice"]["kind"], job["choice"]["adopted_revision_id"]), ("generated_version", None))
        self.assertIn("احتفظنا بنتيجته", job["error_message"])
        self.assertNotIn("المولّدة", job["error_message"])       # nothing was «generated» by an edit
        # The project opened later, on any device, still offers it.
        _, listed = await call(self.middleware, {"action": "generated_versions"})
        self.assertEqual([v["job_id"] for v in listed["versions"]], [EDIT])
        with patch.object(U, "call_llm", side_effect=AssertionError("paid twice")):
            status, chosen = await call(self.middleware, {"action": "adopt_generated", "job_id": EDIT,
                                                          "expected_head": newer, "confirmed": True})
            again = await call(self.middleware, {"action": "adopt_generated", "job_id": EDIT,
                                                 "expected_head": newer, "confirmed": True})
        self.assertEqual(status, 200, chosen)
        self.assertEqual(again[1]["revision_id"], chosen["revision_id"])
        self.assertEqual(self.rooms()["b"]["name"], "مخزن المؤونة")
        self.assertIn(newer, self.history())                     # the other tab's edit stays in the list

    async def test_one_failed_read_after_the_reply_still_saves_the_edit(self):
        head = await self.first()
        paid = await self.edit(head, lambda: self.fails_once("project_state"))
        job = await self.poll(EDIT)
        self.assertEqual((paid, job["state"], job["error_code"], len(self.history())), (1, "SUCCEEDED", None, 2))
        self.assertEqual(self.rooms()["b"]["name"], "مخزن المؤونة")
        self.assertEqual(job["revision_id"], self.head())

    async def test_a_written_edit_is_never_lost_to_a_wall_a_few_centimetres_off(self):
        """Room a is 8 × 8 at the land's corner; b comes back beside it, 2 mm or 3 cm into it or past the land."""
        import acs_self_heal as SH
        for rect, want in (([7.998, 0, 10.002, 8], [8, 0, 10, 8]), ([7.97, 0, 10.03, 8], [8, 0, 10, 8]),
                           ([10, -0.03, 8, 8.03], [10, 0, 8, 8])):
            with self.subTest(rect=rect):
                self.setUp()
                head = await self.first()
                paid = await self.edit(head, change={"rect": rect})
                job = await self.poll(EDIT)
                self.assertEqual((paid, job["state"], job["error_code"]), (1, "SUCCEEDED", None))
                got = self.rooms()
                self.assertEqual((got["a"]["rect"], got["b"]["rect"]), ([0, 0, 8, 8], want))
                ws = H.SERVICE.workspace(self.store, PROJECT, ACTOR)
                self.assertEqual([(r["step"], r["room_ref"]) for r in SH.rows(ws.get(ws.head).model)], [("slip", ["ground", "b"])])
                self.assertEqual(await self.edit(self.head(), change={"name": "مخزن"}, job="77777777-7777-4777-8777-777777777777"), 1)
                ws = H.SERVICE.workspace(self.store, PROJECT, ACTOR)
                self.assertEqual(SH.rows(ws.get(ws.head).model), [], "the next version's record is its own")

    async def test_a_saved_edit_is_never_called_a_failure(self):
        for lost in ("the save", "the read after it"):
            with self.subTest(lost=lost):
                self.setUp()
                head = await self.first()
                if lost == "the save":
                    self.fails_once("save_revision", after=True)
                else:
                    real = self.store.save_revision

                    def save(*args, **kwargs):
                        kept = real(*args, **kwargs)
                        self.fails_once("project_state")
                        return kept
                    self.store.save_revision = save
                await self.edit(head)
                job = await self.poll(EDIT)
                self.assertEqual((job["state"], job["error_code"], len(self.history())), ("SUCCEEDED", None, 2))
                self.assertEqual(job["revision_id"], self.head())

    async def test_one_failed_save_of_a_quick_generation_still_saves_it(self):
        head = await self.first()
        self.generated["floors"]["ground"]["rooms"][0]["rect"][2] -= 1
        self.fails_once("save_revision")
        runs = len(self.runs)
        await self.job(dict(command(), expected_head=head))
        job = await self.poll()
        self.assertEqual((len(self.runs) - runs, len(self.history())), (1, 2))
        self.assertEqual((job["revision_id"], job["choice"]), (self.head(), None))
        self.assertIn(job["error_code"], (None, "PLAN_NEEDS_REPAIR"))      # as its review finds it, in time or late

    async def test_a_store_away_to_the_end_is_waited_for_and_the_result_saved_at_the_next_look(self):
        head = await self.first()
        real, broken = {}, ("project_state", "save_revision", "_request")

        def gone(*args, **kwargs):
            raise away()

        def leave():
            for name in broken:
                real[name] = getattr(self.store, name)
                setattr(self.store, name, gone)
        await self.edit(head, leave)
        self.assertEqual(self.table.rows[EDIT]["state"], "RUNNING")        # not even the end could be written
        for name in broken:
            setattr(self.store, name, real[name])
        self.assertEqual(len(self.history()), 1)
        with patch.object(U, "call_llm", side_effect=AssertionError("paid twice")):
            job = await self.poll(EDIT)
        self.assertEqual((job["state"], job["error_code"], len(self.history())), ("SUCCEEDED", None, 2))
        self.assertEqual(self.rooms()["b"]["name"], "مخزن المؤونة")
        self.assertEqual(self.table.rows[EDIT]["state"], "SUCCEEDED")
        self.assertIsNone(self.table.rows[EDIT].get("checkpoint"))

    async def test_a_result_the_store_was_away_for_is_never_called_older_than_a_version_nobody_saved(self):
        """The store took the job's end, a moment after it refused the version itself."""
        for job in (EDIT, T.JOB):
            with self.subTest(job=job):
                self.setUp()
                head = await self.first() if job == EDIT else None      # the project's first plan too
                before, real = len(self.history()), {n: getattr(self.store, n) for n in ("project_state", "save_revision")}

                def gone(*args, **kwargs):
                    raise away()

                def leave():
                    for name in real:
                        setattr(self.store, name, gone)
                self.during = leave
                await (self.edit(head, leave) if job == EDIT else self.job(command()))
                self.assertEqual((self.table.rows[job]["state"], self.table.rows[job]["error_code"]), ("FAILED", "GENERATION_CONFLICT"))
                for name, back in real.items():
                    setattr(self.store, name, back)
                with patch.object(U, "call_llm", side_effect=AssertionError("paid twice")):
                    told = [await self.poll(job) for _ in range(2)]
                self.assertEqual(len(self.history()), before + 1, "saved at the next look, once")
                self.assertNotIn("أحدث", H.SERVICE.workspace(self.store, PROJECT, ACTOR).history()[-1]["note"], "none was newer")
                for said in told:
                    self.assertNotIn("حُفظت نسخة أحدث", str(said["error_message"]))
                    self.assertEqual((said["choice"] or {}).get("adopted_revision_id") or said["revision_id"], self.head())

    async def test_the_store_is_waited_for_only_once_the_answer_is_paid_for(self):
        head = await self.first()
        self.store.patience_s = 0.0
        seen = []
        await self.edit(head, lambda: seen.append(self.store.patience_s))
        self.assertEqual((seen, self.store.patience_s), ([0.0], STORE.PATIENCE_S))
        self.store.patience_s = 0.0
        self.during = lambda: seen.append(self.store.patience_s)
        await self.job(dict(command(), expected_head=self.head()))
        self.assertEqual((seen, self.store.patience_s), ([0.0, 0.0], STORE.PATIENCE_S))

    def test_one_place_reads_the_mark_a_job_leaves_on_its_version(self):
        # Elsewhere the mark is only written, in the note of a version being saved.
        for path in ROOT.glob("acs_*.py"):
            for line in path.read_text(encoding="utf-8").splitlines():
                if "adoption_marker(" in line or '"task:"' in line:
                    with self.subTest(path=path.name, line=line.strip()):
                        self.assertTrue("note" in line or (path.name == "acs_workspace_service.py"
                                                           and re.search(r"def |return \"task|marks = |^ +\+ ", line)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
