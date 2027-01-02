"""No external API calls. Exercise the signed-in route, provider choice and failure boundaries."""
import asyncio
import json
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import httpx

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE)]
import acs_ai_usage as usage
import acs_anthropic_text as AT
import acs_openai as OA
import acs_openai_design as OD
import acs_understand as U
import test_designer_workspace as fixture


class Transport(unittest.TestCase):
    def test_household_answers_reach_both_designers_once_as_data(self):
        brief = ("فيلا في الرياض على أرض ٢٠ في ٢٥ من دورين.\n"
                 "تكوين الأسرة: 5 من أفراد الأسرة (بالغون 2، أولاد 2، بنات 1).\n"
                 "غرف البالغين: غرفة مشتركة للبالغين.\n"
                 "غرف الأبناء: غرفة للأولاد وأخرى للبنات، سرير لكل طفل.\n"
                 "إقامة الأجداد: غرفة في الدور الأرضي قرب حمام مهيأ مع وصول دون درجات.\n"
                 "مبيت الضيوف: غرفة مستقلة قريبة من المدخل.\n"
                 "حركة الأسرة: ممر خاص يربط غرف الأسرة بحمام قريب بعيدًا عن مسار الضيوف.\n"
                 "إجمالي غرف النوم: 5 غرف نوم.")
        request = OD.request(brief)
        for task in (request["input"], OD.D._task(brief)):
            self.assertEqual(task.count(brief), 1)
            self.assertIn("إجمالي غرف النوم للفيلا كلها 5", task)
        rows = OD.D.requirements_for(None, brief=brief)
        self.assertEqual([r["expected"] for r in rows if r.get("family") == "bedroom"], [5])
        for prompt in (request["instructions"], OD.D.system_prompt(True), OD.D.system_prompt(False)):
            self.assertNotIn(brief, prompt)
            words = " ".join(prompt.split())
            for rule in ("sleeping group", "Only when requested use غرفة نوم الأجداد",
                         "غرفة نوم الضيوف (id guest_bedroom)", "Day visits need no bedroom", "1.20 m clear main corridors",
                         "door swing arcs", "shared bath on that floor", "1.50 m turning circle",
                         "bed_single", "one per child", "Never shrink furniture"):
                self.assertIn(rule, words)

    def test_day_visitors_and_declined_elder_room_do_not_raise_the_total(self):
        brief = ("فيلا على أرض ٢٠ في ٢٥.\n"
                 "تكوين الأسرة: 5 من أفراد الأسرة (بالغون 2، أولاد 2، بنات 1).\n"
                 "غرف البالغين: غرفة مشتركة للبالغين.\n"
                 "غرف الأبناء: غرفة للأولاد وأخرى للبنات، سرير لكل طفل.\n"
                 "إقامة الأجداد: لا حاجة لغرفة للأجداد.\n"
                 "مبيت الضيوف: زيارات نهارية فقط بلا مبيت.\n"
                 "إجمالي غرف النوم: 3 غرف نوم.")
        rooms = [r for r in OD.D.requirements_for(None, brief=brief) if r["metric"] == "stated_room_count"]
        self.assertEqual([(r["family"], r["expected"]) for r in rooms], [("bedroom", 3)])
        for task in (OD.request(brief)["input"], OD.D._task(brief)):
            self.assertEqual(task.count(brief), 1)
            self.assertIn("إجمالي غرف النوم للفيلا كلها 3", task)

    def test_sorted_gates_room_access_and_dock_measurements(self):
        request = OD.request("فندق بوتيك على أرض ٢٦ × ٣٤")
        for prompt in (request["instructions"], OD.D.system_prompt(True), OD.D.system_prompt(False)):
            words = " ".join(prompt.split())
            for rule in ("W/E use site.d", "previous end < next start", "through common corridors",
                         "never windows in internal walls", "its side along the main street",
                         "site.w is the depth and site.d the width", "wins over the words width and depth",
                         "first dock centre from the room edge's start"):
                self.assertIn(rule, words)

    def test_both_designers_are_told_two_far_doors_of_one_hall_are_two_exits(self):
        """26 Dec 2026: the instructions said each space counts once, the review and its block two."""
        import acs_typology_common as C
        far, near = ([(0, (0.0, 0.0)), (0, (x, 0.0))] for x in (9.0, 3.0))
        self.assertEqual((C.separate_exits(far, 8), C.separate_exits(near, 8)), (2, 1))
        prompts = [OD.request("فندق بوتيك على أرض ٢٦ × ٣٤")["instructions"]]
        prompts.extend(OD.D.system_prompt(kit) for kit in (True, False))
        for prompt in prompts:
            words = " ".join(prompt.split())
            self.assertNotIn("counts each ground-floor space once", words)
            self.assertIn("Two exterior doors of one hall are two exits when they stand at least a third of the storey's "
                          "diagonal apart", words)
            self.assertIn("a building of flats, alone or above shops, of four storeys or more (the street storey counted)", words)
            self.assertIn("Preserve uploaded plans and flag unresolved routes", words)

    def test_both_designers_preserve_only_explicit_supported_facade_appearance(self):
        prompts = [OD.request("واجهة بحجر فاتح وزجاج مظلل")["instructions"]]
        prompts.extend(OD.D.system_prompt(kit) for kit in (True, False))
        for prompt in prompts:
            words = " ".join(prompt.split())
            for expected in ("meta.acs_facade_appearance", "stone_light|stone_beige|plaster_white|panel_gray",
                             "clear|tinted", "only these optional values", "unsupported, mixed or uncertain",
                             "conceptual visual appearance only", "not a physical material specification"):
                self.assertIn(expected, words)

    def test_production_default_and_rollback(self):
        with patch.dict("os.environ", {"ACS_ENV": "production", "OPENAI_API_KEY": "fake"}, clear=True):
            self.assertTrue(OA.enabled())
            with patch.dict("os.environ", {"ACS_TEXT_PROVIDER": "anthropic"}):
                self.assertFalse(OA.enabled())
            with patch.dict("os.environ", {"OPENAI_API_KEY": ""}):
                self.assertFalse(OA.enabled())

    def test_request_and_price_bound(self):
        body = OD.request("أريد فيلا ٢٠ في ٢٥")
        self.assertIn("فيلا ٢٠ في ٢٥", body["input"])
        self.assertFalse(body["store"])
        self.assertNotIn("tools", body)
        self.assertLessEqual((len(OA.encode(body)) + 2048)*8 + body["max_output_tokens"]*40,
                             OA.DESIGN_LIMIT_MICRO_USD)
        self.assertEqual(usage.list_price(OA.MODEL)["output"], 40)
        with self.assertRaises(OA.Unavailable):
            OD.request("س" * 300000)
        # It runs no check of its own, so nothing orders it to clear findings: what he may have been misread
        # to ask for stays between him and the review.
        self.assertNotIn("blocking", OA.encode(body).decode("utf-8"))

    def test_every_accepted_brief_leaves_room_for_a_large_building(self):
        # Live 2026-12-24: about 13,700 tokens were left, and a customer's apartment
        # building was cut off twice. 168 rooms, the most saved so far, need 33,000.
        for brief in ("عمارة سكنية من خمسة أدوار", "س" * OD.D.BRIEF_MAX_CHARS):
            self.assertEqual(OD.request(brief)["max_output_tokens"], OA.DESIGN_OUTPUT_TOKENS)
        self.assertGreater(OA.DESIGN_OUTPUT_TOKENS, 3 * 33000)
        self.assertGreaterEqual(OD.DW.first_hold_cents(), OA.DESIGN_LIMIT_CENTS, "the hold covers the most it can cost")
        self.assertLessEqual(OA.DESIGN_TIMEOUT_S + 300, OD.MAX_AGE, "time left to save and draw")

    def test_job_can_only_reduce_the_openai_allowance(self):
        brief = "أريد فيلا من دورين على أرض ٢٠ × ٢٥"
        instructions = OD.request(brief)["instructions"]
        for rule in ("5.5 m perpendicular", "unit_id", "clear landings", "shoe storage", "counted equipment",
                     "toilet_staff", "docks list"):
            self.assertIn(rule, instructions)
        # The supported design facts and explicit conceptual facade instructions
        # stand inside the same cap. For this short brief the minimum is now 59
        # cents, rather than 58; a smaller cap must refuse, never spend more.
        limited = OD.request(brief, max_cents=59)
        self.assertLessEqual((len(OA.encode(limited)) + 2048)*8 + limited["max_output_tokens"]*40, 590000)
        with self.assertRaises(OD.PlanError):
            OD.request(brief, max_cents=58)
        self.assertLess(limited["max_output_tokens"], OD.request(brief)["max_output_tokens"])
        with self.assertRaises(OD.PlanError):
            OD.request(brief, max_cents=2)
        for invalid in (True, OA.DESIGN_LIMIT_CENTS + 1, "80", 0):
            with self.assertRaises(OD.PlanError):
                OD.DW.design_command({"brief": brief, "openai_max_cents": invalid, "confirmed": True})

    def test_deltas_do_not_duplicate_content(self):
        data = {"status": "completed", "usage": {"input_tokens": 124, "output_tokens": 68},
                "output": [{"type": "message", "content": [{"type": "output_text", "text": "{}"}]}]}
        stream = ('data: {"type":"response.output_text.delta","delta":"{}"}\n\ndata: ' +
                  json.dumps({"type": "response.completed", "response": data}))
        result = OA._read(httpx.Response(200, text=stream), time.monotonic()+30)
        self.assertEqual((result.text, result.micro_usd), ("{}", 124*8 + 68*40))

    def test_no_replay_on_partial_stream_or_policy_refusal(self):
        for status, outcome in ((200, OA.Interrupted), (403, OA.Interrupted), (502, OA.Interrupted),
                                (401, OA.Unavailable), (429, OA.Unavailable)):
            with self.assertRaises(outcome):
                OA._read(httpx.Response(status, text='data: {"type":"response.created"}'), time.monotonic()+1)

    def test_both_services_share_one_list_of_what_was_refused_before_it_started(self):
        # Audit 25 Dec 2026: an overloaded first service (503) was «may have run», so the design
        # failed, was counted, and the service with room for it was never asked.
        self.assertEqual(AT._REFUSED - OA.REFUSED, {403}, "one list; a 403 there is the key's own permission")
        for status in sorted(OA.REFUSED):
            for service in (OA, AT):
                with self.subTest(status=status, service=service.PROVIDER), patch.object(OA, "heard"), \
                        self.assertRaises(OA.Unavailable):
                    service._read(httpx.Response(status, text="{}"), time.monotonic() + 1)
        for status in (500, 502, 504):
            for service in (OA, AT):
                with self.assertRaises(OA.Interrupted):
                    service._read(httpx.Response(status, text="{}"), time.monotonic() + 1)
        source = Path(OA.__file__).read_text() + Path(AT.__file__).read_text()
        self.assertEqual(source.count("429, 503, 529"), 2, "the list and what «full» means, no third copy")

    def test_the_owner_is_told_when_a_text_service_refuses_us(self):
        import acs_admin
        import acs_alert_notify
        import acs_logging
        import acs_workspace_progress as PROGRESS
        quota = json.dumps({"error": {"type": "insufficient_quota", "message": "private words"}})
        for status, text, service, code in ((401, "{}", OA, "TEXT_SERVICE_REFUSED"), (402, "{}", OA, "TEXT_SERVICE_REFUSED"),
                                            (429, quota, OA, "TEXT_SERVICE_REFUSED"), (403, "{}", OA, "TEXT_SERVICE_REFUSED"),
                                            (401, "{}", AT, "DESIGNER_NOT_CONFIGURED"),
                                            (402, "{}", AT, "DESIGNER_PROVIDER_CREDIT")):
            with self.subTest(status=status, service=service.PROVIDER), patch.object(acs_logging, "alert") as told, \
                    self.assertRaises((OA.Unavailable, OA.Interrupted)):
                service._read(httpx.Response(status, text=text), time.monotonic() + 1)
            told.assert_called_once_with(code)
        for code in ("TEXT_SERVICE_REFUSED", "TEXT_SERVICE_FULL"):
            self.assertIn(code, acs_alert_notify.EXPLAIN)
            self.assertIn(code, acs_admin.ALERT_LABELS)
        OA._FULL.clear()
        self.addCleanup(OA._FULL.clear)
        with patch.object(acs_logging, "alert") as told:
            self.assertEqual([OA.heard("openai", 503, now=t) for t in (0, 700, 710, 720, 730)], [None] * 5,
                             "a service that is full for a moment passes by itself")
            self.assertEqual(OA.heard("openai", 429, now=740), "TEXT_SERVICE_FULL")
        told.assert_called_once_with("TEXT_SERVICE_FULL")
        # A worker process hands it to the server, whose /health and notice the owner reads.
        seen = []
        with patch.object(acs_logging, "alert") as told, PROGRESS.channel(seen.append), self.assertRaises(OA.Unavailable):
            OA._read(httpx.Response(401, text="{}"), time.monotonic() + 1)
        told.assert_not_called()
        self.assertEqual(seen, [{"refused": {"provider": "openai", "status": 401, "kind": ""}}])

    def test_a_request_that_may_have_been_paid_is_never_booked_as_free(self):
        import acs_api_errors as E
        records = []
        import acs_workspace_progress as PROGRESS
        with patch.object(OA, "enabled", return_value=True), patch.object(OA, "respond", side_effect=OA.Interrupted()), \
                PROGRESS.channel(records.append, job_id=fixture.JOB), self.assertRaises(E.AcsApiError):
            U.call_llm("فيلا")
        [record] = [r["usage"] for r in records if "usage" in r]
        self.assertIsNone(record["cost_usd"])
        tel = {"_billed": {}, "outcome_uncertain": True, "model": "claude-sonnet-5"}
        with PROGRESS.channel(records.append, job_id=fixture.JOB):
            U._emit_generation_telemetry(tel, "single", model="claude-sonnet-5", success=False)
        self.assertIsNone(records[-1]["usage"]["cost_usd"], "the other text service is held to the same rule")
        with PROGRESS.channel(records.append, job_id=fixture.JOB):
            U._emit_generation_telemetry({"_billed": {}, "model": "claude-sonnet-5"}, "single",
                                         model="claude-sonnet-5", success=False)
        self.assertEqual(records[-1]["usage"]["cost_usd"], 0, "refused before it started: nothing to pay")

    def test_text_usage(self):
        tel = {"_billed": {}}
        with patch.object(OA, "enabled", return_value=True), patch.object(OA, "respond",
                return_value=OA.Result('{"ok":true}', 250, 100, "end_turn")):
            self.assertEqual(U._call_llm_impl("فيلا", telemetry=tel), '{"ok":true}')
        self.assertEqual(tel["provider"], "openai")
        self.assertEqual(tel["_billed"][OA.MODEL]["requests"], 1)
        self.assertAlmostEqual(usage.estimate_billed(tel["_billed"])[0], .006)


def _events(*events):
    return "".join("event: %s\ndata: %s\n\n" % (e["type"], json.dumps(e)) for e in events)


class SecondService(unittest.TestCase):
    """The same design asked of the other service in one request (acs_anthropic_text)."""
    START = {"type": "message_start", "message": {"usage": {
        "input_tokens": 100, "cache_read_input_tokens": 20, "cache_creation_input_tokens": 4, "output_tokens": 1}}}
    TEXT = {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": "```json\n{\"a\""}}
    MORE = {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": ":1}\n```"}}
    END = {"type": "message_stop"}

    def read(self, *events, status=200):
        return AT._read(httpx.Response(status, text=_events(*events)), time.monotonic() + 30)

    def stop(self, reason, used=68):
        return {"type": "message_delta", "delta": {"stop_reason": reason}, "usage": {"output_tokens": used}}

    def test_the_same_rules_are_asked_for_within_what_one_design_may_cost(self):
        brief = "أريد فيلا ٢٠ في ٢٥"
        first, body = OD.request(brief), OD.request(brief, to=AT)
        self.assertEqual(body["system"], first["instructions"])
        self.assertIn(brief, body["messages"][0]["content"])
        self.assertEqual((body["max_tokens"], body["stream"], body["output_config"]),
                         (AT.DESIGN_OUTPUT_TOKENS, True, {"effort": "high"}))
        for word in ("tools", "temperature", "tool_choice", "thinking", "max_output_tokens"):
            self.assertNotIn(word, body)
        self.assertLessEqual((len(OA.encode(body)) + 2048) * AT.INPUT_USD_M + body["max_tokens"] * AT.OUTPUT_USD_M,
                             AT.DESIGN_LIMIT_MICRO_USD)
        self.assertLess(OD.request(brief, max_cents=55, to=AT)["max_tokens"], AT.DESIGN_OUTPUT_TOKENS)
        for model in OD.D.DESIGNER_MODELS:
            price = usage.list_price(model)
            self.assertEqual((price["input"], price["output"]), (AT.INPUT_USD_M, AT.OUTPUT_USD_M))

    def test_a_reply_is_read_with_its_whole_cost(self):
        thought = {"type": "content_block_delta", "index": 0, "delta": {"type": "thinking_delta", "thinking": "{no}"}}
        result = self.read(self.START, {"type": "ping"}, thought, self.TEXT, self.MORE, self.stop("end_turn"), self.END)
        self.assertEqual((result.text, result.stop), ('{"a":1}', "end_turn"))
        self.assertEqual(result.micro_usd, 124 * 4 + 68 * 20)
        for reason, told in (("max_tokens", "max_tokens"), ("refusal", "refusal"), ("end_turn", "empty")):
            result = self.read(self.START, self.stop(reason), self.END)
            self.assertEqual((result.text, result.stop, result.output_tokens), ("", told, 68))

    def test_a_refusal_to_start_is_free_and_a_cut_is_never_asked_again(self):
        for status in (400, 401, 402, 403, 404, 413, 429, 529):
            with self.assertRaises(AT.Unavailable):
                self.read(status=status)
        for status in (301, 500, 502, 504):
            with self.assertRaises(AT.Interrupted):
                self.read(status=status)
        said = json.dumps({"type": "error", "error": {"type": "overloaded_error", "message": "private words"}})
        with self.assertRaises(AT.Unavailable) as refused:
            AT._read(httpx.Response(529, text=said), time.monotonic() + 30)
        self.assertEqual(str(refused.exception), "http_529 overloaded_error")
        cut = {"type": "error", "error": {"type": "overloaded_error"}}
        for events in ((self.START, self.TEXT), (self.START, self.TEXT, cut), (self.START, self.TEXT, self.END),
                       (self.TEXT, self.stop("end_turn"), self.END)):
            with self.assertRaises(AT.Interrupted):
                self.read(*events)

    def test_no_key_means_not_started(self):
        with patch.object(AT.D, "api_key", side_effect=AT.D.DesignerError("DESIGNER_NOT_CONFIGURED", 503)):
            self.assertFalse(AT.enabled())
            with self.assertRaises(AT.Unavailable):
                AT.respond({})


class Drawings(unittest.TestCase):
    """24 Dec 2026: a covered car park open on its sides had wide openings where no wall
    stands, and every drawing of the paid design was thrown away, at each new try."""
    def test_an_opening_without_a_wall_never_costs_the_owner_his_files(self):
        import tempfile
        from test_design_correction import LIVABLE
        model = json.loads(json.dumps(LIVABLE))
        ground = model["floors"]["ground"]["rooms"]
        ground.append({"id": "cars", "name": "مواقف مغطاة", "role": "parking", "rect": [5.5, 22.5, 11, 3], "walls": ["N"],
                       "doors": [{"id": "wide", "edge": "S", "offset": 5.5, "width": 9, "kind": "opening"},
                                 {"id": "leaf", "edge": "E", "offset": 1.5, "width": .9, "height": 2.1}]})
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "building.json").write_bytes(OA.encode(model))
            (path / "report.md").write_text("x", encoding="utf-8")
            OD._draw(path)
            self.assertTrue(all((path / n).stat().st_size for n in ("plans.pdf", "plans.dxf", "model.glb")))
            self.assertLessEqual({"view_%d.png" % n for n in (1, 2, 3)} | {"elevation_%s.png" % s for s in "NESW"},
                                 {p.name for p in (path / "renders").iterdir()}, "within the memory the server gives")
            import acs_report_facts as FACTS
            summary = FACTS.checks_summary((path / "checks.json").read_bytes())
        [drawn] = [c for c in summary["checks"] if c["module"] == "acs_designer_draw"]
        self.assertEqual(drawn["open"], [["advisory", "لم ندرج في الرسم باب «مواقف مغطاة» في الدور الأرضي: لا يوجد جدار بعرضه كاملًا."]],
                         "the leaf is told; the wide passage is open air already")
        self.assertIn("اكتمال الرسم", FACTS.checks_markdown(summary))
        print("PASS: the plans, the DXF and the model are kept, and the door left out is named")

    def test_the_checks_file_says_of_the_exits_what_the_review_says(self):
        # Audit of 25 Dec 2026: goods stored above a store stood in the file as a crowd without a
        # second stair, a blocking line the review of the same plan did not have.
        import tempfile
        import acs_type_review as TR
        import facts_buildings
        model = facts_buildings.warehouse()
        ground = model["levels"][0]
        rooms = model["floors"][ground["template"]]["rooms"]
        hall = max(rooms, key=lambda r: r["rect"][2] * r["rect"][3])
        x, z, w, d = hall["rect"]
        z, d = z - 2, d + 2
        core = {"id": "core", "name": "الدرج", "role": "stairs", "core_id": "c1", "rect": [x + w, z, 3, 6.5], "walls": list("NSEW"),
                "doors": [], "windows": []}
        model["floors"]["upper"] = {"rooms": [
            {"id": "goods", "name": "مخزن علوي", "role": "storage", "rect": [x, z, w, d], "walls": list("NSEW"), "windows": [],
             "doors": [{"id": "g1", "edge": "E", "offset": 1.0, "width": .9, "height": 2.1}]}, core]}
        model["levels"].append({"id": "L1", "index": 1, "name": "الدور الأول", "template": "upper", "elevation": 6.0})
        self.assertGreater(w * d, 49 * 9.3)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "building.json").write_bytes(OA.encode(model))
            (path / "brief.txt").write_text("مستودع من دورين", encoding="utf-8")
            (path / "report.md").write_text("x", encoding="utf-8")
            OD._draw(path)
            [exits] = [c for c in json.loads((path / "checks.json").read_bytes())["checks"] if c["module"] == "acs_life_safety"]
        self.assertEqual((exits["blocking"], exits["advisory"]), tuple(TR.ways_out(model, "مستودع من دورين")))
        self.assertNotIn("EXIT_COUNT", str(exits))

    def test_outside_pictures_that_cannot_be_drawn_are_said_and_cost_nothing_else(self):
        # 25 Dec 2026: every design drawn here had lost them without a word.
        import subprocess
        import tempfile
        from test_design_correction import LIVABLE
        run = subprocess.run

        def cut(command, **more):
            if command[-1] == "views":
                (Path(command[2]) / "renders").mkdir()
                (Path(command[2]) / "renders" / "view_1.png").write_bytes(b"half a picture")
                raise subprocess.CalledProcessError(1, command)
            return run(command, **more)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "building.json").write_bytes(OA.encode(LIVABLE))
            (path / "report.md").write_text("x", encoding="utf-8")
            with patch.object(OD.subprocess, "run", cut), patch.object(OD.DW, "_warn") as warn:
                OD._draw(path)
            self.assertEqual(warn.call_args.args, ("openai_design_views_failed",))
            self.assertEqual([p.name for p in (path / "renders").glob("view_*")], [])
            self.assertTrue(all((path / n).stat().st_size for n in ("plans.pdf", "plans.dxf", "model.glb")))
            [drawn] = [c for c in json.loads((path / "checks.json").read_bytes())["checks"] if c["module"] == "acs_designer_draw"]
        self.assertEqual((drawn["blocking"], len(drawn["advisory"])), ([], 1))
        self.assertIn("الصور الخارجية", drawn["advisory"][0])
        print("PASS: outside pictures that failed are named in the checks, and the rest is delivered")


class Design(unittest.IsolatedAsyncioTestCase):
    setUp = fixture.Http.setUp
    design = fixture.Http.design
    poll = fixture.Http.poll
    load = fixture.Http.load

    async def run_job(self, reply, **extra):
        done = asyncio.Event()
        loop = asyncio.get_running_loop()
        original = OD._run
        def finish(*args):
            try:
                original(*args)
            finally:
                loop.call_soon_threadsafe(done.set)
        with patch.object(OA, "enabled", return_value=True), patch.object(OD, "_run", finish), \
                patch.object(OA, "respond", side_effect=[reply]) as responder:
            status, body = await self.design(**extra)
            self.assertEqual(status, 202, body)
            self.assertEqual(body["job"]["provider"], "openai")
            await asyncio.wait_for(done.wait(), timeout=5)
            self.assertEqual(responder.call_count, 1)
        # The thread itself ends a moment later. Every test uses the same job, and a job still
        # listed as running is left alone by the next one.
        async with asyncio.timeout(5):
            while OD.running(fixture.JOB):
                await asyncio.sleep(.005)
        return self.table.rows[fixture.JOB]

    def route(self, provider):
        return patch.dict("os.environ", {
            "ACS_DESIGNER_USER_IDS": "*",
            "ACS_DESIGNER_QA_ROUTES": f"{int(time.time())+3600},{fixture.ACTOR}={provider}"})

    async def test_comparison_is_temporary_explicit_and_charged_to_team(self):
        sp = OD.DW.SPEND
        with self.route("anthropic"):
            self.assertTrue(sp.team(fixture.ACTOR))
            self.assertTrue(OD.DW.unlimited(fixture.ACTOR))
            self.assertFalse(sp.team(fixture.PROJECT))
            self.assertFalse(OD.DW.unlimited(fixture.PROJECT))
            with patch.object(sp.time, "time", return_value=time.time() + 4000):
                self.assertFalse(sp.team(fixture.ACTOR))
                self.assertFalse(OD.DW.unlimited(fixture.ACTOR))
        for item in ("*=openai", "bad=anthropic", fixture.ACTOR+"=invalid",
                     fixture.ACTOR+"=openai,"+fixture.ACTOR+"=anthropic"):
            with patch.dict("os.environ", {"ACS_DESIGNER_QA_ROUTES": f"{int(time.time())+300},{item}"}):
                self.assertEqual(sp.comparison_accounts(), {})
        with self.assertRaises(OD.PlanError):
            OD.DW.design_command({"brief": "عمارة", "confirmed": True, "provider": "anthropic"})

    async def test_a_doubted_description_reaches_every_designer_with_the_doubt(self):
        """Owner 2026-12-24: he starts on his words as written, and the AI settles what a
        word rule doubted, whichever service designs."""
        doubted = "فيلا"
        status, body = await self.design(brief=doubted)
        self.assertEqual(body["error"]["code"], "BRIEF_NEEDS_DETAILS")
        shown = [body["error"]["message"]]          # what the page shows and sends back, word for word
        with patch.object(OD, "request", wraps=OD.request) as request:
            row = await self.run_job(OA.Unavailable("http_429"), brief=doubted, as_written=shown)
        self.assertEqual(len(row["resume_command"]["doubts"]["said"]), 1)
        self.assertEqual(request.call_args.args[3], row["resume_command"]["doubts"])
        prompt = OD.request(doubted, None, None, row["resume_command"]["doubts"])["input"]
        self.assertIn("<doubts>", str(prompt))
        self.assertIn("كم عدد الأدوار؟", str(prompt))
        self.assertNotIn("<doubts>", str(OD.request(doubted)["input"]))
        # The other service takes the job over: it reads the same doubt.
        session, = self.api.posted("/v1/sessions")
        self.assertIn("<doubts>", session["initial_events"][0]["description"])

    async def test_a_doubted_description_starts_the_managed_designer_too(self):
        _, body = await self.design(brief="فيلا")
        shown = [body["error"]["message"]]
        with self.route("anthropic"), patch.object(OA, "enabled", return_value=True):
            status, body = await self.design(brief="فيلا", as_written=["سؤال آخر"])
            self.assertEqual((status, body["error"]["message"]), (400, shown[0]), "not what he was shown")
            self.assertFalse(self.api.posted("/v1/sessions"))
            status, body = await self.design(brief="فيلا", as_written=shown)
        self.assertEqual(status, 202, body)
        session, = self.api.posted("/v1/sessions")
        self.assertIn("كم عدد الأدوار؟", session["initial_events"][0]["description"])

    async def test_the_other_service_designs_in_one_request_for_the_test_account_only(self):
        """The paid comparison, owner 2026-12-24: one request, then the same reading of the
        description and the same save as for the first service, and no managed session."""
        design = json.dumps({"program": {}, "building": json.loads(fixture.VILLA), "report": "مقترح"})
        with self.route("anthropic-text"), patch.object(AT, "enabled", return_value=True), \
                patch.object(OD, "_draw", side_effect=RuntimeError), \
                patch.object(AT, "respond", side_effect=[AT.Result(design, 1000, 5000, "end_turn")]) as asked, \
                patch.object(OA, "respond") as other:
            status, body = await self.design()
            self.assertEqual((status, body["job"]["provider"]), (202, "openai"), body)   # one request, for the page
            for _ in range(200):
                await asyncio.sleep(.02)
                if self.table.rows[fixture.JOB]["state"] != "RUNNING":
                    break
        row = self.table.rows[fixture.JOB]
        self.assertEqual((row["state"], row["revision_id"]), ("SUCCEEDED", "plan_designed"))
        self.assertEqual((row["checkpoint"]["provider"], row["checkpoint"]["model"]), ("anthropic", AT.MODEL))
        self.assertEqual(asked.call_args_list[0].args[0]["model"], AT.MODEL)
        self.assertGreaterEqual(row["checkpoint"]["cost_cents"], 10.4)
        other.assert_not_called()
        self.assertEqual(self.api.sent, [])

    async def finished(self):
        for _ in range(200):
            await asyncio.sleep(.02)
            if self.table.rows[fixture.JOB]["state"] != "RUNNING":
                break
        return self.table.rows[fixture.JOB]

    async def test_a_kind_the_second_service_designs_better_goes_to_it_for_every_customer(self):
        """Owner 2026-12-24: each kind of building to the service that did it better on the same words."""
        design = json.dumps({"program": {}, "building": json.loads(fixture.VILLA), "report": "مقترح"})
        warehouse = "مستودع 36 × 50 م على أرض 50 × 80 م، دور واحد"
        with patch.object(OD, "SECOND_TYPES", frozenset({"warehouse"})), patch.object(AT, "enabled", return_value=True), \
                patch.object(OA, "enabled", return_value=True):
            self.assertEqual(OD.services(warehouse), [AT, OA])
            self.assertEqual(OD.services("فيلا من دورين على أرض 20 × 25 م"), [OA])
            self.assertEqual(OD.services("مبنى من دورين", "warehouse"), [AT, OA], "his own choice of type")
            self.assertEqual(OD.services("مبنى من دورين\nنوع المبنى: مستودع"), [AT, OA], "the page's line")
            self.assertEqual(OD.services(warehouse, "villa"), [OA], "his choice wins over the words")
            with patch.object(OD, "_draw", side_effect=RuntimeError), patch.object(OA, "respond") as first, \
                    patch.object(AT, "respond", side_effect=[AT.Result(design, 1000, 5000, "end_turn")]) as second:
                status, body = await self.design(building_type="warehouse")
                self.assertEqual((status, body["job"]["provider"]), (202, "openai"), body)
                row = await self.finished()
        self.assertEqual((row["state"], row["checkpoint"]["provider"]), ("SUCCEEDED", "anthropic"))
        self.assertNotIn("pinned", row["checkpoint"])
        self.assertGreaterEqual(second.call_count, 1)
        first.assert_not_called()
        self.assertEqual(self.api.sent, [])

    async def test_the_kinds_of_the_comparison(self):
        """24 Dec 2026: flats, hotels, offices, warehouses and factories go to the second service, read from
        the customer's own words or his choice; a villa and a kind not tried stay with the first."""
        second = {"عمارة سكنية من أربعة أدوار، في كل دور شقتان": "apartment", "مبنى مكاتب إدارية من ثلاثة أدوار": "office",
                  "مستودع لوجستي على أرض 60 × 80 م": "warehouse", "مصنع مواد غذائية على أرض 50 × 60 م": "factory",
                  "فندق ثلاث نجوم من أربعة أدوار": "hotel"}
        first = {"فيلا من دورين على أرض 20 × 25 م": "villa", "مدرسة ابتدائية من دورين": "school",
                 "مسجد يتسع لخمسمئة مصلٍ": "mosque", "مطعم على أرض 20 × 30 م": "restaurant"}
        with patch.object(AT, "enabled", return_value=True), patch.object(OA, "enabled", return_value=True):
            for kinds, to in ((second, [AT, OA]), (first, [OA])):
                for brief, kind in kinds.items():
                    self.assertEqual(OD.services(brief), to, brief)
                    self.assertEqual(OD.services("مبنى من دورين", kind), to, kind)
            self.assertEqual(OD.services(""), [OA], "a kind that cannot be read")
        with patch.object(AT, "enabled", return_value=False), patch.object(OA, "enabled", return_value=True):
            self.assertEqual(OD.services("", "warehouse"), [OA], "the second service switched off")

    async def test_the_second_service_refusing_leaves_the_design_to_the_first_then_to_the_session(self):
        design = json.dumps({"program": {}, "building": json.loads(fixture.VILLA), "report": "مقترح"})
        with patch.object(OD, "SECOND_TYPES", frozenset({"warehouse"})), patch.object(AT, "enabled", return_value=True), \
                patch.object(OA, "enabled", return_value=True), patch.object(OD, "_draw", side_effect=RuntimeError), \
                patch.object(AT, "respond", side_effect=[OA.Unavailable("http_529 overloaded_error")]) as second, \
                patch.object(OA, "respond", side_effect=[OA.Result(design, 1000, 5000, "end_turn")]) as first:
            status, body = await self.design(building_type="warehouse")
            self.assertEqual(status, 202, body)
            row = await self.finished()
        self.assertEqual((row["state"], row["checkpoint"]["provider"], row["checkpoint"]["model"]),
                         ("SUCCEEDED", "openai", OA.MODEL))
        self.assertEqual(row["checkpoint"]["fallback_reason"], "http_529 overloaded_error")
        self.assertEqual(second.call_count, 1)
        self.assertIn("max_output_tokens", first.call_args_list[0].args[0], "asked in the first service's own terms")
        self.assertEqual(self.api.sent, [])

    async def test_both_refusing_opens_one_session(self):
        with patch.object(OD, "SECOND_TYPES", frozenset({"warehouse"})), patch.object(AT, "enabled", return_value=True), \
                patch.object(OA, "enabled", return_value=True), \
                patch.object(AT, "respond", side_effect=[OA.Unavailable("http_529")]), \
                patch.object(OA, "respond", side_effect=[OA.Unavailable("http_429")]):
            status, body = await self.design(building_type="warehouse")
            self.assertEqual(status, 202, body)
            for _ in range(200):
                await asyncio.sleep(.02)
                if self.api.posted("/v1/sessions"):
                    break
        self.assertEqual(len(self.api.posted("/v1/sessions")), 1)
        self.assertEqual(len(self.table.rows), 1)

    async def test_the_type_he_picked_is_told_to_every_service_that_designs_for_him(self):
        """25 Dec 2026, second check: he picks «مصنع» for words that read as a store, and every service was
        told the store («exactly "warehouse"»)."""
        words, told = "مستودع ومبنى إنتاج 40 × 60 م على أرض 60 × 80 م", 'meta.type is exactly "factory"'
        with patch.object(AT, "enabled", return_value=True), patch.object(OA, "enabled", return_value=True), \
                patch.object(AT, "respond", side_effect=[OA.Unavailable("http_529")]) as second, \
                patch.object(OA, "respond", side_effect=[OA.Unavailable("http_429")]) as first:
            status, body = await self.design(brief=words, building_type="factory")
            self.assertEqual(status, 202, body)
            for _ in range(200):
                await asyncio.sleep(.02)
                if self.api.posted("/v1/sessions"):
                    break
        for asked in (second, first):
            self.assertIn(told, json.dumps(asked.call_args_list[0].args[0]).replace('\\\\\\"', '"').replace('\\"', '"'))
        handed, = self.api.posted("/v1/sessions")
        self.assertIn(told, handed["initial_events"][0]["description"])

    async def test_the_type_he_picked_is_told_to_the_session_started_first(self):
        with self.route("anthropic"), patch.object(OA, "enabled", return_value=True):
            status, body = await self.design(brief="مستودع ومبنى إنتاج 40 × 60 م على أرض 60 × 80 م", building_type="factory")
        self.assertEqual(status, 202, body)
        session, = self.api.posted("/v1/sessions")
        self.assertIn('meta.type is exactly "factory"', session["initial_events"][0]["description"])

    async def test_a_connection_lost_on_the_second_service_is_never_asked_elsewhere(self):
        with patch.object(OD, "SECOND_TYPES", frozenset({"warehouse"})), patch.object(AT, "enabled", return_value=True), \
                patch.object(OA, "enabled", return_value=True), patch.object(OA, "respond") as first, \
                patch.object(AT, "respond", side_effect=[OA.Interrupted()]):
            await self.design(building_type="warehouse")
            row = await self.finished()
        self.assertEqual(row["error_code"], "PROVIDER_OUTCOME_UNKNOWN")
        first.assert_not_called()
        self.assertEqual(self.api.sent, [])

    async def test_the_other_service_refusing_starts_nothing_else(self):
        with self.route("anthropic-text"), patch.object(AT, "enabled", return_value=False), \
                patch.object(OA, "enabled", return_value=True), patch.object(OA, "respond") as other:
            status, body = await self.design()
            self.assertGreaterEqual(status, 400, body)
            status, body = await self.design(openai_max_cents=80)
            self.assertGreaterEqual(status, 400, body)
        other.assert_not_called()
        self.assertEqual((self.api.sent, self.table.rows), ([], {}))

    async def test_pinned_does_not_fall_back_on_refusal(self):
        with self.route("openai"):
            row = await self.run_job(OA.Unavailable("http_429"))
        self.assertEqual(row["error_code"], "DESIGNER_START_FAILED")
        self.assertEqual(self.api.sent, [])

    async def test_explicit_ceiling_blocks_handoff_after_launch_and_bounds_hold(self):
        with patch.object(OD.DW.SPEND, "reserve", wraps=OD.DW.SPEND.reserve) as reserve:
            row = await self.run_job(OA.Unavailable("http_429"), openai_max_cents=70)
        self.assertEqual(reserve.call_args.args[4], 70)
        self.assertEqual(row["error_code"], "DESIGNER_START_FAILED")
        self.assertEqual(self.api.sent, [])

    async def test_explicit_ceiling_does_not_start_a_managed_session(self):
        with patch.object(OA, "enabled", return_value=False):
            status, body = await self.design(openai_max_cents=80)
        self.assertGreaterEqual(status, 400, body)
        with self.route("anthropic"), patch.object(OA, "enabled", return_value=True):
            status, body = await self.design(openai_max_cents=80)
        self.assertGreaterEqual(status, 400, body)
        self.assertEqual(self.table.rows, {})
        self.assertEqual(self.api.sent, [])

    async def test_explicit_ceiling_also_blocks_handoff_at_start(self):
        with patch.object(OA, "enabled", return_value=True), patch.object(
                OD, "request", side_effect=OA.Unavailable("unavailable")):
            status, body = await self.design(openai_max_cents=80)
        self.assertGreaterEqual(status, 400, body)
        self.assertEqual(self.table.rows[fixture.JOB]["error_code"], "DESIGNER_START_FAILED")
        self.assertEqual(self.api.sent, [])

    async def test_managed_comparison_cannot_raise_its_first_hold(self):
        with self.route("anthropic"), patch.object(OA, "enabled", return_value=True), \
                patch.object(OD, "start") as text:
            status, body = await self.design()
            self.assertEqual(status, 202, body)
            text.assert_not_called()
        session, = self.api.posted("/v1/sessions")
        self.assertEqual(session["metadata"]["fixed_budget"], "1")
        with patch.object(OD.DW.SPEND, "extend") as extend:
            self.assertEqual(OD.DW.raise_paused(None, fixture.JOB, "s",
                {"cost_cents": 500, "fixed_budget": True}), "final")
            extend.assert_not_called()

    async def test_refused_start_hands_off_same_job_once(self):
        row = await self.run_job(OA.Unavailable("http_429"))
        self.assertEqual(row["checkpoint"]["provider"], "anthropic")
        self.assertEqual(len(self.api.posted("/v1/sessions")), 1)
        self.assertEqual(len(self.table.rows), 1)

    async def test_connection_loss_and_poll_never_replay(self):
        row = await self.run_job(OA.Interrupted())
        self.assertEqual(row["error_code"], "PROVIDER_OUTCOME_UNKNOWN")
        await self.poll()
        self.assertEqual(self.api.sent, [])

    async def test_invalid_paid_output_does_not_trigger_second_charge(self):
        row = await self.run_job(OA.Result("{}", 125, 82, "end_turn"))
        self.assertEqual(row["state"], "FAILED")
        self.assertEqual(row["checkpoint"]["cost_cents"], .428)
        self.assertEqual(self.api.sent, [])

    async def test_a_reply_cut_by_our_limit_is_said_so_and_not_counted(self):
        import acs_logging
        with patch.object(acs_logging, "alert") as alert:
            row = await self.run_job(OA.Result("", 6616, 40000, "max_tokens"))
        self.assertEqual((row["state"], row["error_code"]), ("FAILED", OD.DW.REPLY_CUT))
        self.assertAlmostEqual(row["checkpoint"]["cost_cents"], 165.2928)
        self.assertEqual(self.api.sent, [], "the paid request is not made again elsewhere")
        alert.assert_called_once_with(OD.DW.REPLY_CUT)
        self.assertFalse(OD.DW.counts_as_design(row))
        words = OD.DW.failure_message(OD.DW.REPLY_CUT)
        self.assertIn("حد من جهتنا", words)
        self.assertIn("لم يُحتسب عليك", words)

    async def test_design_admitted_even_if_plotter_unavailable(self):
        body = json.dumps({"program": {}, "building": json.loads(fixture.VILLA), "report": "مقترح"})
        with patch.object(OD, "_draw", side_effect=RuntimeError):
            row = await self.run_job(OA.Result(body, 120, 750, "end_turn"))
        self.assertEqual(row["revision_id"], "plan_designed")
        self.assertTrue(row["checkpoint"]["files_error"])
        self.assertEqual(self.api.sent, [])

    async def test_restart_preserves_a_saved_revision_and_does_not_replay_payment(self):
        row = {"id": fixture.JOB, "project_id": fixture.PROJECT, "created_by": fixture.ACTOR,
               "state": "RUNNING", "worker_id": "old", "phase": "SAVING",
               "checkpoint": {"kind": "designer", "session_id": "oai_old", "cost_cents": 27}}
        with patch.object(OD.DW, "_age_s", return_value=321), patch.object(OD.DW, "_patch"), \
                patch.object(OD.DW, "_saved_by_job", return_value="plan_saved"), \
                patch.object(OD.DW, "_settle") as settle, patch.object(OA, "respond") as paid:
            current = OD.DW.advance(self.table, fixture.PROJECT, fixture.ACTOR, row)
            self.assertEqual(current["revision_id"], "plan_saved")
            self.assertTrue(current["checkpoint"]["files_error"])
            self.assertEqual(settle.call_args.args[-1], 27)
            paid.assert_not_called()
        self.assertEqual(self.api.sent, [])

    async def test_rebuild_requires_a_job_owned_revision(self):
        row = {"id": fixture.JOB, "project_id": fixture.PROJECT, "created_by": fixture.ACTOR,
               "state": "FAILED", "phase": "SAVING", "error_code": "PROVIDER_OUTCOME_UNKNOWN",
               "checkpoint": {"kind": "designer", "session_id": "oai_old"}}
        with patch.object(OD.DW, "_saved_by_job", return_value=None), patch.object(OD, "_render") as render:
            self.assertFalse(OD.rebuild(self.table, row))
            render.assert_not_called()

    async def test_storage_round_trip(self):
        objects = {}
        def storage(store, method, name, raw=None, media=None):
            if method == "POST":
                objects[name] = raw
            return objects[name]
        row = {"id": fixture.JOB, "project_id": fixture.PROJECT, "state": "SUCCEEDED",
               "checkpoint": {"kind": "designer", "session_id": "oai_123"}}
        with patch.object(OD.DW, "object_request", storage):
            OD._keep(self.table, row, {"plans.pdf": b"%PDF-test"})
            entry, = OD.DW.stored_manifest(self.table, fixture.PROJECT, fixture.JOB)
            self.assertEqual(OD.DW._file(fixture.PROJECT, row, entry["file_id"], store=self.table),
                             ("plans.pdf", b"%PDF-test"))
        self.assertEqual(self.api.sent, [])


class TextDesignReview(unittest.TestCase):
    """Run the normal text reply decoder and persist a real concept approval."""

    def test_managed_entrance_and_annex_require_a_real_geometric_match(self):
        import acs_agent_designer as designer
        import acs_brief_judge as judge
        text = "فيلا سكنية من دورين وملحق علوي على أرض ٢٠×٣٠ م، مجلس رجال قرب المدخل، أربع غرف نوم ومصعد."

        def pending(model, words):
            rows = designer.requirements_for(model, [], words)
            result = judge.require_match(model, words, rows, managed=True)
            return judge.of(result)["match"]["pending"]

        villa = json.loads(fixture.VILLA)
        self.assertFalse(pending(villa, text))
        for other in (text.replace("دورين", "ثلاثة أدوار"), text.replace("مجلس رجال", "مطبخ"),
                      text.replace("قرب", "يفتح على"), text.replace("المدخل", "المدخل وله شرفة")):
            self.assertTrue(pending(villa, other), other)
        for change in ("floor", "opening", "distance"):
            other = json.loads(fixture.VILLA)
            rooms = judge.indexed_rooms(other)
            if change == "floor":
                other["levels"][-1]["name"] = "الدور الثاني"
            elif change == "opening":
                hall = rooms["r4"][1]
                hall["doors"] = [d for d in hall["doors"] if d.get("to") != "exterior"]
            else:
                rooms["r1"][1]["rect"][2] -= 1
            self.assertTrue(pending(other, text), change)

    def test_quoted_phrases_can_overlap_but_they_cannot_swallow_an_exclusion(self):
        import acs_brief_judge as judge
        for text, quotes in (
                ("فيلا على أرض 20×30، مجلس ضيوف ومجلس", ("مجلس", "فيلا", "أرض 20×30", "مجلس ضيوف")),
                ("فيلا على أرض 20×30 فيها مجلس ضيوف ومسبح", ("فيلا", "أرض 20×30", "مجلس ضيوف", "مسبح")),
                ("Please design a villa with a recording studio", ("villa", "recording studio"))):
            demands = [{"words": q, "state": "met"} for q in quotes]
            result = judge.result(json.dumps({"demands": demands}), text, [])
            model = judge.stamped(json.loads(fixture.VILLA), result)
            self.assertFalse(OD.DW.brief_review_pending(model, [], text), text)
            self.assertTrue(OD.DW.brief_review_pending(model, [], text + "، بدون مصعد"))
            stale = judge.stamped(model, result, read=False)
            self.assertTrue(OD.DW.brief_review_pending(stale, [], text))

    def test_one_opening_cannot_prove_another_or_an_extra_request(self):
        import acs_brief_judge as judge
        model = json.loads(fixture.VILLA)
        rooms = judge.indexed_rooms(model)
        door = {"op": "connects", "ref": "r14", "other": "r15"}
        wall = {"op": "touches", "ref": "r1", "other": "r4"}
        kitchen = "المطبخ يفتح على غرفة الخادمة"
        hall = "مجلس الرجال بجوار بهو المدخل"
        self.assertTrue(judge._covered(kitchen, [door], rooms, [], set()))
        self.assertTrue(judge._covered(hall, [wall], rooms, [], set()))
        for words, proof in ((hall, [door]), (kitchen, [wall]), (kitchen + " وله شرفة", [door]),
                             ("مجلس الرجال يفتح على بهو المدخل", [dict(wall, op="connects")]),
                             ("المطبخ بجوار غرفة الخادمة ومجلس الرجال يفتح على بهو المدخل", [door, wall])):
            self.assertFalse(judge._covered(words, proof, rooms, [], set()))
        for key in ("typology", "interior_wall_t", "exterior_wall_t"):
            changed = dict(model, meta=dict(model.get("meta", {}), **{key: 0.47}))
            self.assertNotEqual(judge._basis(model, hall, []), judge._basis(changed, hall, []))

    def test_unverified_full_design_is_approved_only_with_his_own_acknowledgement(self):
        # A doubt about the match is told and asked once. It never closes approval for good (30 December 2026).
        import tempfile
        import acs_brief_judge as judge
        for state in ("recovered", "unavailable", "local_failure", "omitted", "unseen", "part", "unmet", "met"):
            with self.subTest(state=state), tempfile.TemporaryDirectory() as folder:
                db = fixture.SQLitePlanStore(Path(folder) / "plan.sqlite3")
                db.create_project(fixture.PROJECT, owner_id=fixture.ACTOR)
                store = fixture.SQLitePlanStoreAdapter(db)
                words = "غرفة تسجيل صوتي بجدران عازلة وممر معلق"
                brief = "فيلا على أرض 20×30" + ("، " + words if state != "met" else "")
                row = {"id": fixture.JOB, "project_id": fixture.PROJECT, "created_by": fixture.ACTOR,
                       "expected_head": None, "resume_command": {"action": "design", "brief": brief},
                       "checkpoint": {"kind": "designer", "session_id": "oai_local"}}

                def review(model, findings, again=()):
                    if state == "unavailable":
                        return None
                    demands = [{"words": "فيلا على أرض 20×30", "state": "met"}]
                    if state in ("unseen", "part", "unmet"):
                        demands.append({"words": words, "state": state, "why": "لم يتضح هذا البند في الرسم."})
                    return judge.result(json.dumps({"demands": demands}), brief, findings)

                # A reply recovered from storage has no follow-up callbacks.
                options = {} if state == "recovered" else {"judge": review, "correct": lambda *args: None}
                from contextlib import nullcontext
                check = (patch.object(judge, "indexed_rooms", side_effect=ValueError("offline"))
                         if state == "local_failure" else nullcontext())
                with check, patch.object(OD, "_update"), patch.object(OD, "_render", return_value={}), patch.object(OD, "_finish"):
                    OD.deliver(store, row, json.dumps({"building": json.loads(fixture.VILLA)}), **options)
                view = fixture.S.view(store, fixture.PROJECT, fixture.ACTOR)
                rid = view["head"]
                self.assertTrue(rid)
                self.assertEqual(view["brief"], brief)
                approval = {"action": "approve", "expected_head": rid, "confirmed": True, "acknowledge_concept_only": True}

                def approve(**extra):
                    return fixture.execute_persisted_plan_command(
                        store, fixture.PROJECT, dict(approval, **extra), actor_id=fixture.ACTOR,
                        verifier=fixture.S.existing_geometry_verifier)

                if state == "met":
                    self.assertIsNone(view["authority"].get("grader"))
                    self.assertNotIn("grader_acknowledged", approve()["approval"])
                else:
                    self.assertEqual(view["authority"]["grader"]["why"], "brief_review")
                    self.assertIs(view["brief_judgement"]["unproved"], True)
                    if state in ("omitted", "local_failure", "recovered", "unavailable"):
                        self.assertTrue(any(d["state"] == "unseen" and d["words"] == words
                                            for d in view["brief_judgement"]["demands"]))
                    for wrong in ({}, {"acknowledge_grader_unfinished": "yes"}):
                        with self.assertRaises(fixture.PlanError) as refused:
                            approve(**wrong)
                        self.assertEqual(refused.exception.code, "GRADER_UNFINISHED_ACKNOWLEDGEMENT_REQUIRED")
                    self.assertIsNone(fixture.S.workspace(store, fixture.PROJECT, fixture.ACTOR).baseline)
                    self.assertEqual(approve(acknowledge_grader_unfinished=True)["approval"]["grader_acknowledged"], "unfinished")
                self.assertTrue(fixture.S.workspace(store, fixture.PROJECT, fixture.ACTOR).approved(rid))


if __name__ == "__main__":
    unittest.main(verbosity=2)
