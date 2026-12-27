"""FB-15 · Quick generation: no hidden-reasoning dead ends, no blocked «success».

    python3 tests/remediation/test_fb15_quickgen_honest.py

D1-34/D4-34 · reasoning tokens under control
- The pinned library names ``thinking`` and ``output_config``. An adaptive-thinking
  model is sent adaptive thinking (its summary streamed) and its documented default
  effort, by name; a budget-only model is sent thinking off, by name.
- A streamed reply that spends most of its output cap reasoning with no visible text
  is stopped early (the rest of the cap is not paid). The low-effort request follows;
  if that one also only reasons, the stage ends with the ceiling code its caller splits
  on: a smaller piece (one storey, or half a storey's rooms) is asked.
- Part sizing counts the visible text only, never the reasoning tokens.
- Each request logs its effort, thinking setting, reasoning tokens and whether it
  was stopped; never the reasoning text.

D1-26 · a blocked plan never ends SUCCEEDED
- A quick generation is reviewed in full (the review approval uses) before it is
  saved; while it blocks, the free repairs are tried and kept only when they leave
  fewer findings. A draft that still blocks is saved and the job ends FAILED with
  PLAN_NEEDS_REPAIR and the draft's revision («needs_repair»): the blocking list in
  plain Arabic, what to do next, no paid resume, not counted against the limit.

No network, no key, no provider: the library is a stand-in and the provider calls
are faked.
"""
from __future__ import annotations

import asyncio
import copy
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import types
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import acs_api_errors as E  # noqa: E402
import acs_brief_check as BC  # noqa: E402
import acs_logging as LOGGING  # noqa: E402
import acs_plan_chunks as PC  # noqa: E402
import acs_rate_limit as RL  # noqa: E402
import acs_understand as U  # noqa: E402
import acs_workspace_http as H  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_review import PlanWorkspace  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402
from test_connected_workspace import ACTOR, PROJECT, Runner, approvable, command, model  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
FAKE_KEY = "sk-" + "f" * 32
# The reasoning text a stand-in reply streams: it must never reach a log line.
SECRET_THOUGHT = "Q7-REASONING-TEXT-NEVER-LOGGED-"
ENV = ("ACS_LLM_PROVIDER", "ACS_LLM_BASE_URL", "ACS_LLM_API_KEY", "ACS_LLM_MODEL",
       "ACS_LLM_FALLBACK_PROVIDER", "ACS_LLM_FALLBACK_API_KEY", "ANTHROPIC_API_KEY",
       "ANTHROPIC_BASE_URL", "ACS_ALLOWED_MODELS", "ACS_LLM_TRANSPORT", "ACS_UPSTREAM_BACKOFF_S",
       "ACS_THINKING_GUARD_FRACTION", "ACS_THINKING_GUARD_CHARS_PER_TOKEN",
       "ACS_THINKING_GUARD_TOKENS_PER_S")


# ═════════════════════ a stand-in for the pinned library ══════════════════════
def ev(kind, **fields):
    return NS(type=kind, **fields)


def thinking_deltas(n, chars=400):
    piece = (SECRET_THOUGHT * (chars // len(SECRET_THOUGHT) + 1))[:chars]
    return [ev("content_block_delta", index=0, delta=NS(type="thinking_delta", thinking=piece))
            for _ in range(n)]


def reply(thinking=0, text=None, thinking_tokens=None, output_tokens=None):
    """One streamed reply: its events and the final message the stream would assemble."""
    events = [ev("message_start", message=NS(usage=NS(input_tokens=5000, output_tokens=1))),
              ev("content_block_start", index=0, content_block=NS(type="thinking", thinking=""))]
    events += thinking_deltas(thinking)
    events.append(ev("content_block_stop", index=0))
    blocks = [NS(type="thinking", thinking="")]
    if text is not None:
        events.append(ev("content_block_start", index=1, content_block=NS(type="text", text="")))
        events += [ev("content_block_delta", index=1, delta=NS(type="text_delta", text=text[i:i + 50]))
                   for i in range(0, len(text), 50)]
        events.append(ev("content_block_stop", index=1))
        blocks.append(NS(type="text", text=text))
    out = output_tokens if output_tokens is not None else thinking * 100 + len(text or "")
    usage = NS(input_tokens=5000, output_tokens=out,
               output_tokens_details=NS(thinking_tokens=thinking_tokens))
    events.append(ev("message_delta", delta=NS(stop_reason="end_turn"), usage=usage))
    events.append(ev("message_stop"))
    return events, NS(content=blocks, stop_reason="end_turn" if text else "max_tokens", usage=usage)


class Stream:
    """The context manager messages.stream returns: iterable, then the final message."""

    def __init__(self, events, final):
        self.events, self.final = events, final
        self.consumed, self.final_read, self.closed = 0, False, False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.closed = True
        return False

    def __iter__(self):
        for event in self.events[self.consumed:]:
            self.consumed += 1
            yield event

    def get_final_message(self):
        self.final_read = True
        for _ in self:              # the library reads the stream to its end first
            pass
        return self.final


def install(*replies):
    """A stand-in ``anthropic`` whose messages.stream takes the arguments the pinned
    library names (thinking and output_config among them, no **kwargs)."""
    sent, streams = [], []

    class Messages:
        def stream(self, *, max_tokens, messages, model, metadata=None, output_config=None,
                   stop_sequences=None, system=None, temperature=None, thinking=None,
                   tool_choice=None, tools=None, top_k=None, top_p=None, extra_headers=None,
                   extra_query=None, extra_body=None, timeout=None):
            if len(sent) >= len(replies):
                raise AssertionError("more requests than the test allows")
            sent.append({k: v for k, v in dict(model=model, max_tokens=max_tokens, thinking=thinking,
                                               output_config=output_config, extra_body=extra_body).items()
                         if v is not None})
            stream = Stream(*replies[len(sent) - 1])
            streams.append(stream)
            return stream

        def create(self, **kw):
            raise AssertionError("the stream is the transport here")

    class Client:
        def __init__(self, **kw):
            self.messages = Messages()

    sdk = types.ModuleType("anthropic")
    sdk.Anthropic, sdk.__version__ = Client, "0.125.0"
    sys.modules["anthropic"] = sdk
    return sent, streams


class Captured(LOGGING.StructuredLogger):
    """The log as it leaves the allowlist."""

    def __init__(self, sink):
        LOGGING.StructuredLogger.__init__(self, service="ACS Understanding Engine")
        self.sink = sink

    def _emit(self, level, event, **fields):
        record = LOGGING.StructuredLogger._emit(self, level, event, **fields)
        if record:
            self.sink.append(record)
        return record


class Provider(unittest.TestCase):
    MODEL = "claude-sonnet-5"

    @classmethod
    def setUpClass(cls):
        cls.saved_env = {k: os.environ.get(k) for k in ENV}
        cls.saved_sdk = sys.modules.get("anthropic")

    @classmethod
    def tearDownClass(cls):
        for key, value in cls.saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        if cls.saved_sdk is None:
            sys.modules.pop("anthropic", None)
        else:
            sys.modules["anthropic"] = cls.saved_sdk

    def setUp(self):
        for key in ENV:
            os.environ.pop(key, None)
        os.environ.update(ACS_LLM_PROVIDER="anthropic", ACS_LLM_API_KEY=FAKE_KEY,
                          ACS_LLM_MODEL=self.MODEL, ACS_UPSTREAM_BACKOFF_S="0")
        with U._STREAM_RATE_LOCK:
            U._STREAM_RATES.clear()     # no speed learned: the stop reads counts only

    def call(self, stage="brief_read", max_tokens=16000, sink=None):
        tel = {"_billed": {}}
        saved, U.LOG = U.LOG, Captured(sink if sink is not None else [])
        try:
            try:
                out = U._call_llm_impl("فيلا من دورين في الرياض", max_tokens=max_tokens,
                                       stage=stage, telemetry=tel)
            except E.AcsApiError as exc:
                out = exc
            U._emit_generation_telemetry(tel, stage, duration_ms=1, success=not isinstance(out, Exception))
        finally:
            U.LOG = saved
        return out, tel


# ═══════════════════ ١ · a reply that only reasons is stopped early ═══════════════════
class ReasoningStopsEarly(Provider):

    def test_a_reply_reasoning_to_its_cap_is_stopped_early_and_a_smaller_piece_is_asked(self):
        # 16000 tokens cap; the stop is at 80% (12800 tokens), read at 4 characters per
        # token of streamed reasoning: the 128th delta of 400 characters. Each reply
        # would reason 200 deltas (20000 tokens, past the cap) before any text.
        sink = []
        sent, streams = install(reply(thinking=200, text='{"floors":{}}'),
                                reply(thinking=200, text='{"floors":{}}'))
        out, tel = self.call(sink=sink)
        head = 2                          # message_start, content_block_start
        self.assertEqual([s.consumed for s in streams], [head + 128] * 2,
                         "each stream is stopped at the delta that reaches 80% of the cap")
        self.assertLess(streams[0].consumed, len(streams[0].events))
        self.assertEqual([(s.final_read, s.closed) for s in streams], [(False, True)] * 2,
                         "the rest of the reply is never read, and the stream is closed")
        self.assertEqual([s["output_config"] for s in sent], [{"effort": "high"}, {"effort": "low"}],
                         "the default effort first, then one request at low effort")
        self.assertTrue(all(s["thinking"] == {"type": "adaptive", "display": "summarized"} for s in sent), sent)
        # Both stopped: the stage ends with a ceiling code, which its caller answers
        # with a smaller piece (see PartSizing: one storey's zones in two halves).
        self.assertIsInstance(out, E.AcsApiError)
        self.assertEqual(out.code, E.ACS_UPSTREAM_NO_VISIBLE_OUTPUT)
        self.assertIn(out.code, E.CEILING_CODES)
        self.assertEqual(out.upstream["kind"], "thinking_guard")
        self.assertEqual((tel["stop_reason"], tel["thinking_guard"], tel["thinking_tokens"],
                          tel["output_tokens"], tel["effort_sent"], tel["thinking_type"]),
                         ("thinking_guard", True, 12800, 12800, "low", "adaptive"))
        billed = sum(e["output_tokens"] for e in tel["_billed"].values())
        requests = sum(e["requests"] for e in tel["_billed"].values())
        self.assertEqual((requests, billed), (2, 25600), "what each stopped reply spent is billed as estimated")
        # One log line, with the effort, the thinking setting and the reasoning count, never its text.
        [line] = [r for r in sink if r.get("event") == "llm_generation"]
        self.assertEqual((line.get("stages"), line.get("effort"), line.get("thinking_type"),
                          line.get("thinking_tokens"), line.get("thinking_guard"), line.get("stop_reason"),
                          line.get("paid_requests"), line.get("content_block_types")),
                         ("brief_read", "low", "adaptive", 12800, True, "thinking_guard", 2, "thinking:1"))
        self.assertNotIn(SECRET_THOUGHT, json.dumps(sink, ensure_ascii=False))

    def test_the_low_effort_request_that_answers_is_kept(self):
        answer = '{"floors":{"ground":{"rooms":[]}}}'
        sent, streams = install(reply(thinking=200, text=answer),
                                reply(thinking=10, text=answer, thinking_tokens=1000, output_tokens=1020))
        out, tel = self.call()
        self.assertEqual(out, answer)
        self.assertEqual(streams[0].consumed, 130)
        self.assertTrue(streams[1].final_read, "the answering stream is read to its end")
        self.assertEqual([s["output_config"]["effort"] for s in sent], ["high", "low"])
        self.assertEqual((tel["stop_reason"], tel["thinking_guard"], tel["thinking_tokens"], tel["effort_sent"]),
                         ("end_turn", False, 1000, "low"))
        self.assertEqual(sum(e["requests"] for e in tel["_billed"].values()), 2)

    def test_a_reply_that_answers_within_the_cap_is_not_touched(self):
        answer = '{"floors":{}}'
        sent, streams = install(reply(thinking=100, text=answer, thinking_tokens=10000, output_tokens=10010))
        out, tel = self.call()
        self.assertEqual(out, answer)
        self.assertEqual(len(sent), 1, "one request: nothing stopped, nothing asked again")
        self.assertEqual(streams[0].consumed, len(streams[0].events))
        self.assertEqual((tel["thinking_guard"], tel["thinking_tokens"], tel["effort_sent"]), (False, 10000, "high"))

    def test_the_stop_can_be_turned_off(self):
        os.environ["ACS_THINKING_GUARD_FRACTION"] = "0"
        answer = '{"floors":{}}'
        sent, streams = install(reply(thinking=200, text=answer))
        out, tel = self.call()
        self.assertEqual(out, answer, "off: the reply is read to its end as before")
        self.assertEqual(sent[0]["thinking"], {"type": "adaptive"}, "no summary asked when nothing reads it")


class GuardUnit(unittest.TestCase):
    SETTINGS = {"fraction": 0.8, "chars_per_token": 4.0, "tokens_per_s": 0.0}

    def test_visible_text_disarms_it(self):
        guard = U._ReasoningGuard(1000, "m", self.SETTINGS, clock=lambda: 0.0)
        guard.see(ev("content_block_delta", delta=NS(type="text_delta", text="{")))
        self.assertFalse(any(guard.see(e) for e in thinking_deltas(20)),
                         "once visible text arrives the reply is never stopped")

    def test_a_reported_reasoning_count_is_read(self):
        guard = U._ReasoningGuard(1000, "m", self.SETTINGS, clock=lambda: 0.0)
        usage = NS(output_tokens=820, output_tokens_details=NS(thinking_tokens=790))
        self.assertFalse(guard.see(ev("message_delta", usage=usage)))
        usage = NS(output_tokens=830, output_tokens_details=NS(thinking_tokens=800))
        self.assertTrue(guard.see(ev("message_delta", usage=usage)))
        self.assertEqual(guard.estimate, 800)

    def test_a_reasoning_speed_reads_a_reply_that_streams_no_summary(self):
        now = [0.0]
        guard = U._ReasoningGuard(1000, "m", dict(self.SETTINGS, tokens_per_s=10.0), clock=lambda: now[0])
        guard.see(ev("content_block_start", content_block=NS(type="thinking")))
        now[0] = 79.0
        self.assertFalse(guard.see(ev("ping")))
        now[0] = 80.0
        self.assertTrue(guard.see(ev("ping")), "800 tokens at 10 per second reach 80% of 1000")

    def test_off_never_stops(self):
        guard = U._ReasoningGuard(1000, "m", dict(self.SETTINGS, fraction=0.0), clock=lambda: 0.0)
        self.assertFalse(any(guard.see(e) for e in thinking_deltas(50)))


# ═══════════════════ ٢ · the thinking setting each model is sent ═══════════════════
class ThinkingSetting(Provider):

    def test_an_adaptive_model_is_sent_adaptive_thinking_and_its_default_effort(self):
        sent, _ = install(reply(thinking=5, text='{"floors":{}}'))
        self.call()
        self.assertEqual(sent, [{"model": "claude-sonnet-5", "max_tokens": 16000,
                                 "thinking": {"type": "adaptive", "display": "summarized"},
                                 "output_config": {"effort": "high"}}])

    def test_a_plan_part_is_asked_at_low_effort_once(self):
        sent, _ = install(reply(thinking=5, text='{"rooms":[]}'))
        self.call(stage="plan_chunk")
        self.assertEqual([s["output_config"] for s in sent], [{"effort": "low"}])


class BudgetModel(Provider):
    MODEL = "claude-haiku-4-5"

    def test_a_budget_model_is_sent_thinking_off_by_name(self):
        sent, _ = install(reply(text='{"floors":{}}'))
        out, tel = self.call()
        self.assertEqual(sent, [{"model": "claude-haiku-4-5", "max_tokens": 16000, "thinking": {"type": "disabled"}}])
        self.assertEqual((tel["thinking_type"], tel["effort_sent"]), ("disabled", None))


# ═══════════════════ ٣ · parts are sized by their visible text ═══════════════════
class PartSizing(unittest.TestCase):

    def test_reasoning_tokens_are_not_plan_content(self):
        base = PC.estimate_plan_zone_tokens()
        out = 20 * base
        legacy = PC.measured_zone_rate(out, 1, tokens_are_content_proxy=True)
        self.assertEqual(legacy, out + 1, "the old reading: every output token is content")
        visible = PC.measured_zone_rate(out, 1, tokens_are_content_proxy=True, thinking_tokens=out - 3 * base)
        self.assertEqual(visible, 3 * base + 1, "the reasoning tokens a reply reports are taken off")
        chars = PC.measured_zone_rate(out, 1, tokens_are_content_proxy=True,
                                      visible_chars=int(3 * base * PC.VISIBLE_CHARS_PER_TOKEN))
        self.assertLessEqual(chars, 3 * base + 2, "without a reported count the visible text measures it")
        self.assertEqual(PC.measured_zone_rate(out, 1, tokens_are_content_proxy=True, visible_chars=0), base,
                         "a reply with no visible text measures nothing")

    def test_a_stopped_part_is_asked_again_as_two_smaller_ones(self):
        zones = {"z%d" % i: {"id": "z%d" % i, "role": "bedroom", "template": "ground"} for i in range(8)}
        chunk = {"index": 0, "count": 8, "zone_ids": sorted(zones), "budget": 16000,
                 "template": "ground", "chunk_count": 1}
        asked = []

        def plan_chunk(description, part, zones_by_id, telemetry=None, **kw):
            asked.append(list(part["zone_ids"]))
            if len(part["zone_ids"]) > PC.MIN_CHUNK_ZONES:
                # As _call_llm_impl leaves it after the reasoning stop (ReasoningStopsEarly).
                telemetry.update(stop_reason="thinking_guard", output_tokens=12800, output_chars=0,
                                 thinking_tokens=12800, max_output_tokens=16000)
                raise E.AcsApiError(E.ACS_UPSTREAM_NO_VISIBLE_OUTPUT, "stopped")
            telemetry.update(stop_reason="end_turn", output_tokens=4000, output_chars=2200,
                             thinking_tokens=3000, max_output_tokens=16000)
            return [{"id": z, "rect": [0, 0, 3, 3]} for z in part["zone_ids"]], []

        results, stages = [], []
        with patch.object(U, "_plan_chunk", plan_chunk):
            rate = U._plan_chunk_split("وصف", chunk, zones, "claude-sonnet-5", "residential", results, stages)
        self.assertEqual(asked, [sorted(zones), sorted(zones)[:4], sorted(zones)[4:]],
                         "the storey's part is asked again in two halves")
        split = [i for _, _, issues in results for i in issues if i["code"] == "PLAN_CHUNK_SPLIT"]
        self.assertEqual([(i["zones"], i["into"]) for i in split], [(8, [4, 4])])
        self.assertEqual(sorted(r["id"] for _, rooms, _ in results for r in rooms), sorted(zones))
        # The stopped reply (no visible text) measured nothing; each half's reply spent
        # 4000 output tokens, 3000 of them reasoning: 1000 visible for 4 zones.
        self.assertEqual(rate, max(PC.estimate_plan_zone_tokens(), 1000 // 4 + 1))
        self.assertLess(rate, 4000 // 4 + 1, "the reasoning tokens did not size the next parts")


# ═══════════════════ ٤ · a blocked plan ends «needs repair» ═══════════════════
class NeedsRepair(unittest.TestCase):
    """model('warehouse') has no staff exit (WAREHOUSE_NO_PERSONNEL_EXIT): its review
    blocks it; approvable('warehouse') is the same with one."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        db = SQLitePlanStore(Path(self.temp.name) / "plans.sqlite3")
        db.create_project(PROJECT, owner_id=ACTOR)
        self.store = SQLitePlanStoreAdapter(db)

    def tearDown(self):
        self.temp.cleanup()

    def generate(self, building):
        return S.generate_and_save(self.store, PROJECT, ACTOR, command(), runner=Runner(building))

    def test_a_blocked_quick_plan_is_saved_as_a_draft_and_the_job_does_not_succeed(self):
        with self.assertRaises(S.PlanNeedsRepair) as needs:
            self.generate(model("warehouse"))
        exc = needs.exception
        self.assertEqual((exc.code, str(exc)), (S.NEEDS_REPAIR_CODE, S.NEEDS_REPAIR_MESSAGE))
        view = S.view(self.store, PROJECT, ACTOR)
        self.assertEqual(view["head"], exc.revision_id, "the draft is saved and shown")
        self.assertEqual([h["state"] for h in view["history"] if h["revision_id"] == exc.revision_id], ["DRAFT"])
        self.assertFalse(S.workspace(self.store, PROJECT, ACTOR).review(exc.revision_id)["can_approve"])
        self.assertIn("WAREHOUSE_NO_PERSONNEL_EXIT", {b["code"] for b in exc.blocking})
        for item in exc.blocking:
            self.assertRegex(item["message"], "[\u0600-\u06FF]", "each finding in Arabic")
            self.assertNotRegex(item["message"], r"\[[^\]]*/[^\]]*\]", "no raw room ids")
        self.assertEqual(exc.total, len(exc.blocking))

    def test_an_approvable_quick_plan_still_succeeds(self):
        rid = self.generate(approvable("warehouse"))
        self.assertTrue(S.workspace(self.store, PROJECT, ACTOR).review(rid)["can_approve"])

    def test_a_free_repair_that_clears_the_finding_is_kept(self):
        def repair(building, requirements, brief, locked):
            fixed = copy.deepcopy(building)
            fixed["floors"]["ground"]["rooms"][0]["doors"] = copy.deepcopy(
                approvable("warehouse")["floors"]["ground"]["rooms"][0]["doors"])
            return fixed, ["مخرج للعاملين أُضيف في جدار التخزين الغربي."]
        with patch.object(S, "_free_repairs", repair):
            rid = self.generate(model("warehouse"))
        ws = S.workspace(self.store, PROJECT, ACTOR)
        self.assertTrue(ws.review(rid)["can_approve"], "the repaired plan is the one saved")
        self.assertEqual([d["id"] for d in ws.get(rid).model["floors"]["ground"]["rooms"][0]["doors"]], ["exit-a"])
        self.assertEqual(len(S.view(self.store, PROJECT, ACTOR)["history"]), 1, "one version, not two")

    def test_a_free_repair_that_does_not_help_is_dropped(self):
        def repair(building, requirements, brief, locked):
            return copy.deepcopy(building), ["تغيير لا يغيّر شيئًا."]
        with patch.object(S, "_free_repairs", repair):
            with self.assertRaises(S.PlanNeedsRepair) as needs:
                self.generate(model("warehouse"))
        view = S.view(self.store, PROJECT, ACTOR)
        self.assertEqual(view["head"], needs.exception.revision_id)
        self.assertEqual(len(view["history"]), 1, "the first proposal stands; the trial is not saved")


def asking():
    """The review with ``ask`` on what rests on his sentences, as the review itself marks it."""
    real = PlanWorkspace.review

    def review(ws, revision_id):
        report, revision = copy.deepcopy(real(ws, revision_id)), ws.get(revision_id)
        rows = {r.get("id"): r for r in BC.current_rows(json.loads(revision.requirements_json), revision.brief)}
        for issue in report["issues"]:
            if BC.from_words(rows.get(issue.get("requirement_id"))):
                issue.setdefault("ask", {"said": None, "understood": None, "drawn": None})
        return report
    return patch.object(PlanWorkspace, "review", review)


class OnlyAsked(unittest.TestCase):
    """27 Dec 2026: what a machine read in his sentences is asked once before approval. It never ends a quick
    run as failed, and a card that also has real faults lists such lines apart."""
    ROWS = [{"id": "cars", "metric": "stated_parking_count", "expected": 9, "label": "المواقف", "source": "requested",
             "evidence": "9 مواقف سيارات", "source_id": "brief:text"},
            {"id": "said-width", "metric": "site_width_m", "expected": 33, "source": "requested", "evidence": "33",
             "source_id": "brief:text"}]

    setUp, tearDown = NeedsRepair.setUp, NeedsRepair.tearDown

    def generate(self, building, rows=ROWS):
        asked = dict(command(), brief="مستودع بعرض 33 متر، 9 مواقف سيارات", requirements=copy.deepcopy(rows))
        with asking():
            return S.generate_and_save(self.store, PROJECT, ACTOR, asked, runner=Runner(building))

    def review(self, rid):
        with asking():
            return S.workspace(self.store, PROJECT, ACTOR).review(rid)

    def test_a_run_with_only_lines_to_ask_ends_done(self):
        rid = self.generate(approvable("warehouse"))
        left = self.review(rid)["issues"]
        self.assertEqual({i["requirement_id"] for i in left}, {"cars", "said-width"}, "both are still said")
        self.assertTrue(all(i.get("ask") for i in left))
        # The same receipt, when it was lost: done as well.
        row = {"id": "j", "state": "SUCCEEDED", "revision_id": rid, "resume_command": {"action": "generate"}}
        with asking():
            self.assertEqual(H._recovered_outcome(S.workspace(self.store, PROJECT, ACTOR), row)["state"], "SUCCEEDED")

    def test_the_same_numbers_from_a_box_still_need_a_repair(self):
        with self.assertRaises(S.PlanNeedsRepair) as needs:
            self.generate(approvable("warehouse"), [dict(r, source_id="brief:form") for r in self.ROWS])
        self.assertTrue(needs.exception.blocking)
        self.assertFalse([i for i in needs.exception.blocking if i.get("asked")])

    def test_a_mixed_card_keeps_the_asked_lines_apart(self):
        with self.assertRaises(S.PlanNeedsRepair) as needs:
            self.generate(model("warehouse"))
        exc = needs.exception
        asked = [i for i in exc.blocking if i.get("asked")]
        self.assertEqual((len(asked), {i["decision"] for i in asked}), (2, {True}))
        self.assertIn("WAREHOUSE_NO_PERSONNEL_EXIT", {i["code"] for i in exc.blocking if not i.get("asked")})
        self.assertEqual(exc.blocking[-2:], asked, "what holds the approval comes first")
        self.assertEqual(H.blocking_of({"blocking": exc.blocking}), exc.blocking, "the mark reaches the page")

    def test_neither_kind_hides_the_other_and_the_total_is_what_holds(self):
        held = [{"code": "H%d" % (n % 3), "message": "h%d" % n} for n in range(15)]
        asked = [{"code": "REQUIREMENT_MISMATCH", "message": "a%d" % n, "decision": True, "asked": True} for n in range(14)]
        shown, total = S.blocking_card(asked + held)
        self.assertEqual([len([i for i in shown if bool(i.get("asked")) is kind]) for kind in (False, True)], [12, 12])
        self.assertEqual(total - 12, 15, "without the asked lines shown: every finding that holds")
        self.assertEqual({i["code"] for i in shown[:3]}, {"H0", "H1", "H2"}, "each kind of finding first")
        self.assertEqual(H.blocking_of({"blocking": shown}), shown)
        self.assertEqual(len(H.blocking_of({"blocking": asked + held})), 24)
        self.assertEqual(S.blocking_card(held), (S.shown_blocking(held), 15), "as before when nothing is asked")
        self.assertTrue(S.only_decisions(asked))
        self.assertFalse(S.only_decisions(asked + held[:1]))

    def test_the_way_on_names_a_decision_only_when_one_holds_the_approval(self):
        asked = {"code": "REQUIREMENT_MISMATCH", "message": "عدد الأرصفة", "decision": True, "asked": True}
        for blocking, decide in (([asked, Receipt.BLOCKING[1]], False), ([asked, *Receipt.BLOCKING], True)):
            receipt, _ = Receipt.finish(Receipt(), blocking, len(blocking))
            job = H._job_view(Receipt.row(Receipt(), receipt))["job"]
            self.assertEqual(job["blocking"], blocking)
            self.assertEqual(H.NEEDS_REPAIR_DECIDE in job["next"], decide)


class Receipt(unittest.TestCase):
    BLOCKING = [{"code": "REQUIREMENT_MISMATCH", "message": "مقاس مقترح — المجلس: 5.75 × 5.50 م", "decision": True},
                {"code": "WAREHOUSE_NO_PERSONNEL_EXIT", "message": "لا مخرج للعاملين في المستودع."}]

    class Store:
        def __init__(self, rows=None):
            self.patches, self.rows = [], rows or []

        def _request(self, method, path, payload=None, **kwargs):
            if method == "GET":
                return copy.deepcopy(self.rows)
            self.patches.append(copy.deepcopy(payload))

    class Log:
        def __init__(self):
            self.events = []

        def info(self, event, **fields):
            self.events.append((event, fields))
        warn = error = info

        def exception(self, event, exc, **fields):
            self.events.append((event, fields))

    def finish(self, blocking, total):
        store, log = self.Store(), self.Log()

        def generate(store, project_id, actor_id, command, *, on_progress=None):
            raise S.PlanNeedsRepair("rev-draft", blocking, total)
        with patch.object(H.SERVICE, "generate_and_save", generate), patch.object(H, "LOG", log):
            asyncio.run(H.WorkspaceMiddleware(None)._finish(store, "p", "a", {"action": "generate", "job_id": "j"}))
        receipt = next(p for p in reversed(store.patches) if "state" in p)
        finished = next(f for e, f in log.events if e == "workspace_job_finished")
        return receipt, finished

    def row(self, receipt):
        return dict(receipt, id="j", checkpoint={"kind": "start"}, provider_calls=3, expected_head="rev-before",
                    resume_command={"action": "generate"})

    def test_the_job_ends_failed_with_its_draft_never_succeeded(self):
        receipt, finished = self.finish(self.BLOCKING, 20)
        self.assertEqual((receipt["state"], receipt["error_code"], receipt["revision_id"]),
                         ("FAILED", "PLAN_NEEDS_REPAIR", "rev-draft"))
        self.assertEqual(receipt["progress"]["blocking"], self.BLOCKING)
        self.assertEqual(receipt["progress"]["blocking_total"], 20)
        self.assertEqual((finished["review_blocking"], finished["review_blocking_codes"]),
                         (20, ["REQUIREMENT_MISMATCH", "WAREHOUSE_NO_PERSONNEL_EXIT"]))

    def test_the_job_says_what_happened_and_what_to_do_and_is_not_counted(self):
        receipt, _ = self.finish(self.BLOCKING, 20)
        job = H._job_view(self.row(receipt))["job"]
        self.assertEqual((job["outcome"], job["can_resume"], job["counted"], job["revision_id"]),
                         ("needs_repair", False, False, "rev-draft"))
        self.assertEqual(job["error_message"], S.NEEDS_REPAIR_MESSAGE)
        self.assertEqual(job["next"], H.NEEDS_REPAIR_NEXT + " " + H.NEEDS_REPAIR_DECIDE)
        self.assertEqual((job["blocking"], job["blocking_total"]), (self.BLOCKING, 20))
        receipt, _ = self.finish(self.BLOCKING[1:], 1)
        self.assertEqual(H._job_view(self.row(receipt))["job"]["next"], H.NEEDS_REPAIR_NEXT,
                         "the decision sentence only when the list holds a decision")

    def test_a_lost_receipt_ends_as_the_worker_would_have_ended_it(self):
        """Audit 25 Dec 2026 (lead service2+1): a draft that waits only for the owner's yes was
        recovered as failed, while the worker's own end calls it done."""
        class Ws:
            get = staticmethod(lambda rid: type("R", (), {"id": rid, "model": {}})())
            review = staticmethod(lambda rid: {})
        row = {"id": "j", "state": "SUCCEEDED", "revision_id": "rev-draft", "resume_command": {"action": "generate"}}
        for found, state in ((self.BLOCKING[:1], "SUCCEEDED"), (self.BLOCKING, "FAILED")):
            with self.subTest(state=state), patch.object(S, "blocking_issues", return_value=found), \
                    patch.object(S, "blocking_list", return_value=found):
                self.assertEqual(H._recovered_outcome(Ws, row)["state"], state)

    def test_the_reopened_project_shows_the_card_until_the_draft_is_left(self):
        receipt, _ = self.finish(self.BLOCKING, 2)
        row = dict(self.row(receipt), created_at="2026-12-17T10:00:00Z", finished_at="2026-12-17T10:05:00Z",
                   brief="مستودع", created_by="a")
        store = self.Store([row])
        card = H._last_failed_job(store, "p", "a", "rev-draft")
        self.assertEqual((card["kind"], card["outcome"], card["revision_id"], card["reference_revision_id"],
                          card["counted"], card["can_resume"], card["blocking_total"]),
                         ("generate", "needs_repair", "rev-draft", "rev-draft", False, False, 2))
        self.assertEqual(card["blocking"], self.BLOCKING)
        self.assertIsNone(H._last_failed_job(store, "p", "a", "rev-later"), "an edit after it: the card goes")

    def test_a_needs_repair_job_is_given_back_to_the_generation_limit(self):
        now = datetime(2026, 12, 17, 10, 30, tzinfo=timezone.utc)
        rows = [{"created_at": (now - timedelta(minutes=5)).isoformat(), "state": "FAILED",
                 "error_code": "PLAN_NEEDS_REPAIR"},
                {"created_at": (now - timedelta(hours=3)).isoformat(), "state": "FAILED",
                 "error_code": "PLAN_NEEDS_REPAIR"},
                {"created_at": now.isoformat(), "state": "FAILED", "error_code": "GENERATION_FAILED"}]
        allowance = H._repair_allowance(self.Store(rows), "a", now=now)
        self.assertEqual(allowance, {"gen_hour": 1, "gen_day": 2})

        # A ceiling: only the day's first two are given back, so a brief that always blocks
        # cannot generate without limit. The third, this hour, counts.
        many = [{"created_at": (now - timedelta(hours=h)).isoformat(), "state": "FAILED",
                 "error_code": "PLAN_NEEDS_REPAIR"} for h in (5, 4)]
        many.append({"created_at": (now - timedelta(minutes=1)).isoformat(), "state": "FAILED",
                     "error_code": "PLAN_NEEDS_REPAIR"})
        self.assertEqual(H.NEEDS_REPAIR_GIVEBACK_DAY, 2)
        self.assertEqual(H._repair_allowance(self.Store(many), "a", now=now), {"gen_day": 2},
                         "only the day's first two are given back")

        class Broken:
            def _request(self, *a, **k):
                raise RuntimeError("down")
        self.assertEqual(H._repair_allowance(Broken(), "a", now=now), {}, "a failed read gives nothing back")

        limiter = RL.RateLimiter(backend=RL.MemoryBackend(), limits=dict(RL.DEFAULT_LIMITS, gen_hour=1),
                                 fail_policy=RL.FAIL_CLOSED)
        t = 1_800_000_000
        self.assertTrue(limiter.check("actor:a", "gen", now=t)["allowed"])
        self.assertFalse(limiter.check("actor:a", "gen", now=t + 1)["allowed"], "the limit as it was")
        self.assertTrue(limiter.check("actor:a", "gen", now=t + 2, allowance={"gen_hour": 1})["allowed"],
                        "the needs-repair job is not counted")
        self.assertFalse(limiter.check("actor:a", "gen", now=t + 3, allowance={"gen_hour": 1})["allowed"],
                         "only as many as were given back")


# ═══════════════════ ٥ · the job card ═══════════════════
CARD = r"""
const W = await import(process.argv[1]);
const nodes = {};
const node = id => nodes[id] ??= {id, textContent: '', hidden: false, children: [],
  replaceChildren() { this.children = []; }};
const el = (tag, text, parent, cls) => { const n = {tag, textContent: text ?? '', children: [], cls};
  parent.children.push(n); return n; };
const job = JSON.parse(process.argv[2]);
const shown = W.repairCard(job, node, el, '', {});
const box = nodes.cwLastFailureFiles;
const list = box.children.find(c => c.tag === 'ul');
console.log(JSON.stringify({shown, title: nodes.cwLastFailureTitle.textContent,
  reason: nodes.cwLastFailureReason.textContent, kept: nodes.cwLastFailureKept.textContent,
  next: nodes.cwLastFailureNext.textContent, adoptHidden: nodes.cwLastFailureAdopt.hidden,
  lines: list ? list.children.map(c => c.textContent) : [],
  other: W.repairCard({outcome: 'failed'}, node, el, '', {})}));
"""


class Card(unittest.TestCase):
    def render(self, job):
        node = shutil.which("node")
        self.assertIsNotNone(node, "node runs the page's own card code")
        module = (ROOT / "public/app/ui/failure-words.mjs").as_uri()
        out = subprocess.run([node, "--input-type=module", "-e", CARD, module, json.dumps(job, ensure_ascii=False)],
                             capture_output=True, text=True, timeout=60, check=True)
        return json.loads(out.stdout)

    def test_the_card_says_what_happened_what_blocks_it_and_what_to_do(self):
        blocking = Receipt.BLOCKING
        card = self.render({"outcome": "needs_repair", "revision_id": "rev-draft", "counted": False,
                            "error_message": S.NEEDS_REPAIR_MESSAGE, "blocking": blocking, "blocking_total": 5})
        self.assertTrue(card["shown"])
        self.assertFalse(card["other"], "another failure keeps its own card")
        self.assertEqual(card["title"], "حُفظ المخطط مسودة تحتاج إصلاحًا")
        self.assertEqual(card["reason"], S.NEEDS_REPAIR_MESSAGE)
        self.assertTrue(card["adoptHidden"])
        self.assertIn("ولا تُعتمد قبل إصلاح", card["kept"])
        self.assertTrue(card["next"].startswith("الخطوة التالية: "), card["next"])
        self.assertIn("بلا طلب جديد", card["next"], "a proposal he can accept is said as his decision")
        self.assertTrue(card["next"].endswith("لا تُحسب من حد التوليد أول محاولتين كهذه في اليوم."), card["next"])
        self.assertEqual(card["lines"], [b["message"] for b in blocking]
                         + ["و3 ملاحظات أخرى تمنع الاعتماد، كلها في ملاحظات المراجعة."])
        for line in card["lines"] + [card["title"], card["reason"], card["kept"], card["next"]]:
            self.assertFalse(re.search(r"[A-Z]{3,}_[A-Z_]+", line), "no codes shown: " + line)


if __name__ == "__main__":
    unittest.main(verbosity=2)
