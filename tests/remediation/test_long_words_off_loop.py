# -*- coding: utf-8 -*-
"""One customer's long description keeps nobody else waiting (audit 25-12, security#0).

The server has one event loop. A description of 20,000 characters was read on it by the free
listing before a design: every other customer, and the host's health check, waited 14 seconds,
and the reading came before anyone asked whose project it was. Every command that carries the
customer's own words is now read by the worker pool, behind one function (_read_words), after
the membership read and under an hourly count.

Here every command of the workspace is sent a long text through the real middleware. The loop
may not stall longer than test_event_loop.py allows, and the word reader may not be called on
the loop's own thread with a long text, so a new command that reads on the loop fails here."""
import asyncio
import os
import re
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
os.environ.setdefault("ACS_ENV", "test")

import acs_brief_check as BC  # noqa: E402
import acs_cpu_pool as CPU  # noqa: E402
import acs_room_dimensions as RD  # noqa: E402
import acs_workspace_http as H  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402
from lib_loop_probe import MAX_STALL_MS, LoopMonitor  # noqa: E402
from test_connected_workspace import JOB, command  # noqa: E402
from test_designer_workspace import Http  # noqa: E402
from test_workspace_job_lifecycle import call  # noqa: E402

ROOMS = ("مجلس رجال", "مجلس نساء", "صالة معيشة", "مطبخ", "غرفة نوم", "حمام", "مقلط", "مستودع", "مكتب", "غرفة غسيل")


def programme(length, mark="، "):
    """A room programme of ``length`` characters: a size for every room, as a customer pastes one."""
    out, i = ["فيلا سكنية على أرض 25 × 30 م، ثلاثة أدوار بدون قبو."], 0
    while sum(map(len, out)) + len(mark) * len(out) < length:
        i += 1
        out.append("%s %d بمقاس %d × %s م" % (ROOMS[i % len(ROOMS)], i, 3 + i % 4, 4 + i % 3 / 2))
    return mark.join(out)[:length]


LONG = programme(19900)
QUICK = [{"id": m, "metric": m, "expected": v, "source": "requested", "evidence": str(v), "confirmed": True}
         for m, v in (("level_count", 3), ("site_width_m", 25), ("site_depth_m", 30))]
# Each command that takes the customer's words, whole and valid, with as many of them as it takes.
WORDS = {
    "design_rows": {"brief": LONG, "as_written": True},
    "design": {"job_id": JOB, "brief": LONG, "expected_head": None, "confirmed": True},
    "generate": dict(command(), brief=LONG, requirements=QUICK, building_type="villa", max_provider_calls=12),
    "read_brief": {"job_id": JOB, "brief": LONG, "confirmed": True, "max_provider_calls": 1},
    "chat_edit": {"job_id": JOB, "expected_head": "plan_one", "confirmed": True, "max_provider_calls": 3,
                  "notes": [{"text": LONG[i * 5900:(i + 1) * 5900]} for i in range(3)]},
}
WORD_FIELDS = ("brief", "notes", "text", "description", "words", "request", "message", "question")


def handled():
    """The commands the workspace answers, read from its own handler."""
    source = (ROOT / "acs_workspace_http.py").read_text(encoding="utf-8")
    body = source[source.index("async def _authorized_request"):]
    names = set(re.findall(r'action == "(\w+)"', body))
    for several in re.findall(r'action in [{(]([^})]*)[})]', body):
        names.update(re.findall(r'"(\w+)"', several))
    return names


class OffTheLoop(Http):
    """The designer's own harness: the real middleware over a table and a fake provider."""

    def setUp(self):
        super().setUp()
        self.loop_thread, self.read_here = threading.get_ident(), []

        async def finish(store, project_id, actor_id, cmd):
            return None

        def watched(real, name):
            def read(text, *a, **k):
                if isinstance(text, str) and len(text) > 3000 and threading.get_ident() == self.loop_thread:
                    self.read_here.append(name)
                return real(text, *a, **k)
            return read
        for p in (patch.object(self.middleware, "_finish", finish),
                  patch.object(BC, "normal", watched(BC.normal, "acs_brief_check.normal")),
                  patch.object(RD, "plain", watched(RD.plain, "acs_room_dimensions.plain"))):
            p.start()
            self.addCleanup(p.stop)

    async def sent(self, body):
        """(status, answer, the longest the loop stood still in ms)."""
        self.loop_thread = threading.get_ident()
        await asyncio.to_thread(CPU.default_pool().warmup)
        monitor = LoopMonitor()
        monitor.start()
        try:
            status, answer = await call(self.middleware, body)
        finally:
            await monitor.stop()
        return status, answer, monitor.max_stall_ms

    async def test_a_long_description_is_read_off_the_loop_by_every_command_that_takes_one(self):
        for action, fields in WORDS.items():
            with self.subTest(action):
                H.SPEND.MEMORY.reset()
                self.table.rows.clear()
                self.workspace.head = fields.get("expected_head")
                status, answer, stall = await self.sent(dict(fields, action=action))
                self.assertIn(status, (200, 202), answer.get("error"))
                self.assertEqual(self.read_here, [], "read on the loop's own thread")
                self.assertLess(stall, MAX_STALL_MS)
                if action == "design_rows":
                    self.assertGreater(len(answer["rows"]), 10, "the programme was read")
                status, answer, stall = await self.sent({"action": "job", "job_id": JOB})
                self.assertEqual((self.read_here, stall < MAX_STALL_MS), ([], True), "nor when it is looked at")
                await asyncio.gather(*list(self.middleware.tasks))

    async def test_no_other_command_takes_a_long_text_or_reads_one_on_the_loop(self):
        others = handled() - set(WORDS)
        self.assertGreater(len(others), 25, "the handler was read")
        self.assertLessEqual(set(WORDS), handled())
        for action in sorted(others):
            for field in WORD_FIELDS:
                value = [{"text": LONG[:5900]}] if field == "notes" else LONG
                status, answer, stall = await self.sent({"action": action, field: value})
                self.assertFalse(answer.get("ok"), "%s takes «%s»: add it to WORDS above" % (action, field))
                self.assertEqual(self.read_here, [], action)
                self.assertLess(stall, MAX_STALL_MS, action)

    async def test_the_project_is_asked_about_before_a_word_is_read(self):
        def denied(*a):
            raise PlanError("PROJECT_ACCESS_DENIED", "المشروع غير متاح لهذا الحساب.")
        for action, fields in WORDS.items():
            with self.subTest(action), patch.object(H.SERVICE, "workspace", denied), \
                    patch.object(CPU, "run", side_effect=AssertionError("read for a stranger")):
                status, answer = await call(self.middleware, dict(fields, action=action))
                self.assertEqual((status, answer["error"]["code"]), (403, "PROJECT_ACCESS_DENIED"))

    async def test_an_account_has_an_hourly_number_of_readings(self):
        with patch.dict(H.ACTOR_HOURLY, {"words": (2, H.ACTOR_HOURLY["words"][1])}), \
                patch.object(H, "_ACTOR_WINDOWS", H.RL.MemoryBackend(max_keys=10)):
            body = {"action": "design_rows", "brief": "فيلا دورين على أرض 20 × 25 م"}
            answers = [await call(self.middleware, body) for _ in range(3)]
        self.assertEqual([status for status, _ in answers], [200, 200, 429])
        self.assertRegex(answers[2][1]["error"]["message"], "بلغت حد قراءة الأوصاف")

    async def test_a_full_or_slow_reader_starts_nothing_and_says_so_in_arabic(self):
        for raised, code, words in ((CPU.PoolSaturated(), "GENERATION_BUSY", "أعِد المحاولة بعد قليل"),
                                    (CPU.PoolTimeout(), "DESCRIPTION_TOO_LONG", "أسطر وجمل قصيرة")):
            with self.subTest(code), patch.object(CPU, "run", side_effect=raised):
                status, answer = await self.design()
            self.assertEqual(answer["error"]["code"], code)
            self.assertIn(words, answer["error"]["message"])
            self.assertIn("لم يُحتسب عليك شيء", answer["error"]["message"])
            self.assertEqual((self.table.rows, self.api.sent, self.limiter.calls), ({}, [], []))

    async def test_a_refusal_and_its_words_cross_from_the_worker(self):
        status, answer = await self.design(brief="")
        self.assertEqual((status, answer["error"]["code"], answer["error"]["message"]),
                         (400, "DESCRIPTION_REQUIRED", "اكتب وصف المشروع أولًا."))

    async def test_two_readings_of_one_account_take_turns(self):
        """One account's long texts leave the other worker to everybody else."""
        running, most = [], []

        async def run(target, args=(), timeout_s=None):
            running.append(1)
            most.append(len(running))
            await asyncio.sleep(0.02)
            running.pop()
            return {"rows": [], "doubts": []}
        with patch.object(CPU, "run", run):
            await asyncio.gather(*(call(self.middleware, {"action": "design_rows", "brief": "فيلا"}) for _ in range(4)))
        self.assertEqual(max(most), 1)


class Linear(unittest.TestCase):
    """What made one text take 14 to 88 seconds: work done again for every size, digit or blank."""

    def test_the_whole_text_is_folded_once_not_once_a_size(self):
        RD._clause_cuts.cache_clear()
        RD.declared_basis.cache_clear()
        text, folds, real = RD.plain(programme(6000)), [], RD.fold
        with patch.object(RD, "fold", lambda t: folds.append(len(t)) or real(t)):
            for m in re.finditer(r"\d+ × ", text):
                RD.size_basis(text, m.start())
        self.assertLessEqual(len([n for n in folds if n > 1000]), 2)

    def test_a_long_description_without_a_mark_is_read_as_fast_as_any(self):
        """No comma, no stop, no line break: one clause, which each item in it had read again
        from its start (9 seconds for each of these before)."""
        import acs_designer_workspace as DW
        from acs_room_dimensions import plain
        land = "فيلا دورين على أرض 20 × 25 م مجلس 5 × 6 م وصالة 6 × 7 م ومطبخ 4 × 4 م وأربع غرف نوم مع حمام لكل غرفة ومصعد ودرج ومواقف سيارتين وملحق خارجي بمساحة 30 م² "
        for name, said in (("sizes and areas", land), ("rooms joined", "غرفة نوم 4 × 5 م وحمام 2 × 3 م و"),
                           ("storeys over shops", "محلات في الأرضي وفوقها 3 أدوار سكنية ")):
            text = (said * 700)[:19900]
            self.assertIsNone(BC._CLAUSE_END.search(plain(text)), name)
            spent = []
            for part in (text[:4975], text):
                began = time.process_time()
                rows = DW.held_rows({"action": "design_rows", "brief": part, "as_written": True}, [])
                spent.append(time.process_time() - began)
                self.assertTrue(rows)
            with self.subTest(name, seconds=spent):
                self.assertLess(spent[1], 6)
                self.assertLess(spent[1], 10 * max(spent[0], 0.1), "four times the words, not sixteen times the work")

    def test_a_run_of_digits_or_blanks_is_read_in_a_moment(self):
        for name, text in (("digits", "فيلا دورين " + "1" * 19000), ("blanks", "فيلا دورين" + " " * 19000 + "وقبو"),
                           ("tabs", "ثلاثة أدوار" + "\t" * 19000 + "وملحق")):
            with self.subTest(name):
                began = time.perf_counter()
                BC.extract(text)
                BC.unread_items(text)
                self.assertLess(time.perf_counter() - began, 5)

    def test_what_is_read_beside_them_is_the_same(self):
        def read(gap):
            return [(r["metric"], r.get("expected"), r["shown"]) for r in
                    BC.extract("فيلا دورين" + gap + "بدون" + gap + "قبو،" + gap + "مجلس 5 × 6 م")]
        self.assertEqual(read(" " * 40), read(" "))
        self.assertGreater(len(read(" ")), 2)
        self.assertEqual([i["label"] for i in BC.unread_items("غرفة عمال 1234567890123 × 4 م")],
                         ["غرفة عمال 1234567890123 × 4 م"], "a long number is still shown whole")


if __name__ == "__main__":
    # The designer's own tests are run by their own file.
    for name in dir(OffTheLoop):
        if name.startswith("test_") and name not in vars(OffTheLoop):
            setattr(OffTheLoop, name, None)
    del Http
    unittest.main(verbosity=1)
