"""FB-03: what an AI request costs, which job it served, and what the job spent.

1. The estimate of a request is its tokens times the list price of the model that
   answered it (acs_ai_usage.LIST_PRICES, from the Anthropic API reference). A
   listed model is always priced from the table; the operator's
   ACS_PRICE_INPUT_PER_MTOK / ACS_PRICE_OUTPUT_PER_MTOK price only a model with
   no list price ("env_fallback"); with neither, no figure is given.
2. Money guard: no limit reads the estimate, so a new price can loosen none. The
   caps keep their values, and the designer's daily cap decides the same whatever
   the prices say.
3. Every AI log event of a quick generation job (in its own worker process, from
   the job's thread and from a thread the generation starts) and of a chat edit
   carries the job id; the job's stored cost is the sum of its requests; each of
   its phases has a start and an end.

No network, no key, no paid call: the provider is a fake SDK.
Run: ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_ai_cost_measure.py
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
import copy
import os
from pathlib import Path
import re
import sys
import tempfile
import types
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for path in (str(ROOT), str(HERE)):
    if path not in sys.path:
        sys.path.insert(0, path)
os.environ.setdefault("ACS_ENV", "test")

import acs_ai_usage as USAGE  # noqa: E402

JOB = "55555555-5555-4555-8555-555555555555"
EDIT_JOB = "66666666-6666-4666-8666-666666666666"
# The provider as the server reaches it in production, with a fake key; the
# container's own endpoint and price settings are dropped so the list price shows.
ENV = {"ACS_ENV": "test", "ACS_LLM_PROVIDER": "anthropic", "ACS_LLM_MODEL": "claude-sonnet-5",
       "ANTHROPIC_API_KEY": "sk-ant-" + "f" * 40, "ACS_UPSTREAM_BACKOFF_S": "0"}
DROP = ("ANTHROPIC_BASE_URL", "ACS_LLM_BASE_URL", "ACS_LLM_API_KEY", "ACS_LLM_FALLBACK_PROVIDER",
        "ACS_LLM_FALLBACK_API_KEY", "ACS_ALLOWED_MODELS", "ACS_PRICE_INPUT_PER_MTOK", "ACS_PRICE_OUTPUT_PER_MTOK")


def provider_env():
    """os.environ as the tests need it; restored when the block ends."""
    patch = mock.patch.dict(os.environ, ENV)

    class _Env:
        def __enter__(self):
            patch.__enter__()
            for key in DROP:
                os.environ.pop(key, None)
            return self

        def __exit__(self, *exc):
            return patch.__exit__(*exc)
    return _Env()


# ── a fake SDK: each reply's usage is known ──────────────────────────────────
def fake_anthropic():
    """An ``anthropic`` module whose replies cost (1000·n in, 300·n out) tokens, n the call number."""
    state = {"n": 0}

    class Usage:
        def __init__(self, n):
            self.input_tokens, self.output_tokens = 1000 * n, 300 * n

    class Block:
        type, text = "text", '{"ok": true}'

    class Message:
        def __init__(self, n):
            self.content, self.stop_reason, self.usage = [Block()], "end_turn", Usage(n)

    class Stream:
        def __init__(self, message):
            self.message = message

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get_final_message(self):
            return self.message

    class Messages:
        def _next(self):
            state["n"] += 1
            return Message(state["n"])

        def create(self, **kw):
            return self._next()

        def stream(self, **kw):
            return Stream(self._next())

    class Client:
        def __init__(self, api_key=None, base_url=None, timeout=None, max_retries=None):
            self.messages = Messages()

    module = types.ModuleType("anthropic")
    module.Anthropic, module.__version__ = Client, "0.47.0"
    return module


def capture(U, sink):
    import acs_logging as LOGGING

    class Capture(LOGGING.StructuredLogger):
        def __init__(self):
            LOGGING.StructuredLogger.__init__(self, service="ACS Understanding Engine")

        def _emit(self, level, event, **fields):
            record = LOGGING.StructuredLogger._emit(self, level, event, **fields)
            if record and record.get("event") == "llm_generation":
                sink.append(record)
            return record
    return Capture()


# ── the worker target of the faked quick job (runs in its own process) ──────
def quick_job():
    """A quick generation's AI requests, phase by phase, as the worker makes them:
    the brief read, the layout and a repair from the job's own thread, and the
    openings of two floors from a pool thread (as acs_understand.understand_deep)."""
    sys.modules["anthropic"] = fake_anthropic()
    import acs_understand as U
    from acs_workspace_progress import emit
    events = []
    U.LOG = capture(U, events)
    emit("UNDERSTANDING")
    U.call_llm("اقرأ الطلب", stage="brief_read")
    emit("LAYOUT", completed=0, total=2)
    U.call_llm("ارسم المخطط", stage="single")
    U.call_llm("أصلح المخطط", stage="repair")
    emit("ROOM_DETAILS", completed=1, total=2)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda i: U.call_llm("الفتحات %d" % i, stage="detail"), range(2)))
    emit("REVIEW", completed=2, total=2)
    emit("SAVING")
    return {"events": events}


class Store:
    """The job row's writes (PATCH) as _finish sends them."""

    def __init__(self):
        self.patches = []

    def _request(self, method, path, payload=None, **kwargs):
        assert method == "PATCH", (method, path)
        self.patches.append(copy.deepcopy(payload))


def stored(store):
    return next(p for p in reversed(store.patches) if "state" in p)


def priced(event):
    tokens = USAGE.LIST_PRICES[event["model"]]
    return round((event["input_tokens"] * tokens["input"] + event["output_tokens"] * tokens["output"]) / 1e6, 6)


# ── 1. the price of a request ────────────────────────────────────────────────
class ListPrice(unittest.TestCase):
    def setUp(self):
        self.env = provider_env()
        self.env.__enter__()

    def tearDown(self):
        self.env.__exit__(None, None, None)

    def test_the_table_holds_the_reference_list_prices(self):
        # Anthropic API reference (models table; prompt-caching economics: a cache
        # read 0.1 of the input price, 0.05 on Opus 5.5; a 5-minute write 1.25).
        self.assertEqual(USAGE.LIST_PRICES, {
            "claude-opus-5-5": {"input": 4.00, "output": 20.00, "cache_read": 0.20, "cache_write": 5.00},
            "claude-opus-5-6": {"input": 4.00, "output": 20.00, "cache_read": 0.20, "cache_write": 5.00},
            "claude-sonnet-5": {"input": 2.00, "output": 10.00, "cache_read": 0.20, "cache_write": 2.50},
            "claude-sonnet-5-6": {"input": 2.00, "output": 10.00, "cache_read": 0.10, "cache_write": 2.50},
            "claude-haiku-4-5": {"input": 1.00, "output": 5.00, "cache_read": 0.10, "cache_write": 1.25},
        })

    def test_every_claude_model_the_server_may_call_has_a_price(self):
        render = (ROOT / "render.yaml").read_text(encoding="utf-8")
        named = set()
        for key in ("ACS_LLM_MODEL", "ACS_ALLOWED_MODELS", "ACS_LLM_FALLBACK_MODEL"):
            found = re.search(r"key:\s*%s\s*\n\s*value:\s*\"?([^\"\n]+)" % key, render)
            if found:
                named.update(m.strip() for m in found.group(1).split(",") if m.strip())
        import acs_agent_designer as D
        named.add(D.MODEL)
        claude = {m for m in named if m.startswith("claude-")}
        self.assertIn("claude-sonnet-5", claude)
        for model in sorted(claude):
            self.assertIsNotNone(USAGE.list_price(model), model)

    def test_a_model_with_no_list_price_gets_no_invented_figure(self):
        self.assertEqual(USAGE.estimate("deepseek-v4-pro", 1000, 1000), (None, None))
        self.assertEqual(USAGE.estimate("claude-unknown-9", 1000, 1000), (None, None))

    def test_the_estimate_is_tokens_times_the_price_of_the_model(self):
        for model, price in USAGE.LIST_PRICES.items():
            got = USAGE.estimate(model, 1_234_567, 89_012, cache_read=5_000, cache_write=7_000)
            want = (1_234_567 * price["input"] + 89_012 * price["output"]
                    + 5_000 * price["cache_read"] + 7_000 * price["cache_write"]) / 1e6
            self.assertEqual(got, (round(want, 6), "list"), model)
        self.assertEqual(USAGE.estimate("claude-sonnet-5", 11702, 16000), (0.183404, "list"))
        # A dated id is priced as its alias.
        self.assertEqual(USAGE.estimate("claude-haiku-4-5-20251001", 1_000_000, 0), (1.0, "list"))

    def test_a_listed_model_keeps_its_list_price_when_the_operator_sets_prices(self):
        # Render still carries 4/20 from before: it must not double the Sonnet 5 figure.
        for env in ({"ACS_PRICE_INPUT_PER_MTOK": "4", "ACS_PRICE_OUTPUT_PER_MTOK": "20"},
                    {"ACS_PRICE_INPUT_PER_MTOK": "3", "ACS_PRICE_OUTPUT_PER_MTOK": "15"},
                    {"ACS_PRICE_INPUT_PER_MTOK": "0"}):
            with mock.patch.dict(os.environ, env):
                self.assertEqual(USAGE.estimate("claude-sonnet-5", 11702, 16000), (0.183404, "list"), env)
                for model, price in USAGE.LIST_PRICES.items():
                    want = round((1_000_000 * price["input"] + 100_000 * price["output"]
                                  + 9_999 * price["cache_read"]) / 1e6, 6)
                    self.assertEqual(USAGE.estimate(model, 1_000_000, 100_000, cache_read=9_999),
                                     (want, "list"), (model, env))
                self.assertEqual(USAGE.estimate("claude-haiku-4-5-20251001", 1_000_000, 0), (1.0, "list"))

    def test_an_unlisted_model_is_priced_from_the_operators_fallback_only(self):
        with mock.patch.dict(os.environ, {"ACS_PRICE_INPUT_PER_MTOK": "3", "ACS_PRICE_OUTPUT_PER_MTOK": "15"}):
            for model in ("deepseek-v4-pro", "deepseek-v4-flash", "claude-unknown-9"):
                # input and output only: the fallback has no cache terms
                self.assertEqual(USAGE.estimate(model, 1_000_000, 100_000, cache_read=9_999),
                                 (4.5, "env_fallback"), model)
        with mock.patch.dict(os.environ, {"ACS_PRICE_INPUT_PER_MTOK": "4"}):
            self.assertEqual(USAGE.estimate("deepseek-v4-pro", 1_000_000, 1_000_000), (4.0, "env_fallback"))
        for empty in ({}, {"ACS_PRICE_INPUT_PER_MTOK": "", "ACS_PRICE_OUTPUT_PER_MTOK": " "},
                      {"ACS_PRICE_INPUT_PER_MTOK": "abc"}):
            with mock.patch.dict(os.environ, empty):
                for key in ("ACS_PRICE_INPUT_PER_MTOK", "ACS_PRICE_OUTPUT_PER_MTOK"):
                    if key not in empty:
                        os.environ.pop(key, None)
                self.assertEqual(USAGE.estimate("deepseek-v4-pro", 1_000_000, 0), (None, None), empty)
                self.assertEqual(USAGE.estimate("claude-sonnet-5", 1_000_000, 0), (2.0, "list"), empty)

    def test_a_call_priced_on_both_bases_says_mixed(self):
        billed = {}
        USAGE.bill(billed, "claude-sonnet-5", types.SimpleNamespace(input_tokens=1000, output_tokens=2000))
        USAGE.bill(billed, "deepseek-v4-pro", types.SimpleNamespace(input_tokens=1000, output_tokens=1000))
        with mock.patch.dict(os.environ, {"ACS_PRICE_INPUT_PER_MTOK": "1", "ACS_PRICE_OUTPUT_PER_MTOK": "2"}):
            self.assertEqual(USAGE.estimate_billed(billed), (round(0.002 + 0.02 + 0.001 + 0.002, 6), "mixed"))
        measure = USAGE.JobMeasure("LAYOUT")
        measure.usage({"kind": "layout", "cost_usd": 0.1, "price_basis": "list"})
        self.assertEqual(measure.view()["price_basis"], "list")
        measure.usage({"kind": "layout", "cost_usd": 0.1, "price_basis": "env_fallback"})
        self.assertEqual(measure.view()["price_basis"], "mixed")

    def test_every_paid_attempt_of_a_call_is_counted_under_its_own_model(self):
        billed = {}
        USAGE.bill(billed, "claude-sonnet-5", types.SimpleNamespace(input_tokens=1000, output_tokens=2000))
        USAGE.bill(billed, "claude-haiku-4-5", types.SimpleNamespace(input_tokens=500, output_tokens=100))
        self.assertEqual(USAGE.estimate_billed(billed), (round(0.002 + 0.02 + 0.0005 + 0.0005, 6), "list"))
        USAGE.bill(billed, "deepseek-v4-pro", types.SimpleNamespace(input_tokens=1, output_tokens=1))
        self.assertEqual(USAGE.estimate_billed(billed), (None, None))

    def test_the_log_event_carries_the_cost_of_both_attempts(self):
        import acs_understand as U
        events = []
        tel = {"_billed": {}, "input_tokens": 500, "output_tokens": 100}
        USAGE.bill(tel["_billed"], "claude-sonnet-5", types.SimpleNamespace(input_tokens=1000, output_tokens=2000))
        USAGE.bill(tel["_billed"], "claude-haiku-4-5", types.SimpleNamespace(input_tokens=500, output_tokens=100))
        with mock.patch.object(U, "LOG", capture(U, events)):
            U._emit_generation_telemetry(tel, "single", model="claude-haiku-4-5", duration_ms=5)
        event, = events
        self.assertEqual(event["estimated_cost_usd"], 0.023)
        self.assertEqual((event["paid_requests"], event["price_basis"], event["request_kind"]), (2, "list", "layout"))
        self.assertNotIn("job_id", event)                 # outside a job, no job id is invented

    def test_the_log_event_follows_the_rule_for_listed_and_unlisted_models(self):
        import acs_understand as U
        prices = {"ACS_PRICE_INPUT_PER_MTOK": "4", "ACS_PRICE_OUTPUT_PER_MTOK": "20"}

        def emit(model, env):
            events = []
            tel = {"_billed": {}}
            USAGE.bill(tel["_billed"], model, types.SimpleNamespace(input_tokens=1000, output_tokens=2000))
            with mock.patch.dict(os.environ, env), mock.patch.object(U, "LOG", capture(U, events)):
                if not env:
                    for key in prices:
                        os.environ.pop(key, None)
                U._emit_generation_telemetry(tel, "single", model=model, duration_ms=5)
            event, = events
            return event.get("estimated_cost_usd"), event.get("price_basis")

        self.assertEqual(emit("claude-sonnet-5", prices), (0.022, "list"))          # listed + env set
        self.assertEqual(emit("deepseek-v4-pro", prices), (0.044, "env_fallback"))  # unlisted + env set
        self.assertEqual(emit("deepseek-v4-pro", {}), (None, None))                 # unlisted + no env

    def test_a_claude_id_served_by_another_endpoint_has_no_list_price(self):
        import acs_understand as U
        prices = {"ACS_PRICE_INPUT_PER_MTOK": "1", "ACS_PRICE_OUTPUT_PER_MTOK": "2"}
        deepseek = {"ACS_LLM_PROVIDER": "deepseek", "ACS_LLM_BASE_URL": "https://api.deepseek.com/anthropic",
                    "ACS_LLM_API_KEY": "sk-" + "d" * 40, "ACS_LLM_MODEL": "claude-sonnet-5"}

        def call(extra, env_prices):
            events = []
            with provider_env(), mock.patch.dict(os.environ, dict(extra, **env_prices)), \
                    mock.patch.dict(sys.modules, {"anthropic": fake_anthropic()}), \
                    mock.patch.object(U, "LOG", capture(U, events)):
                U.call_llm("وصف قصير لمبنى للاختبار", stage="single", max_tokens=2000)
            event, = events
            return event

        anthropic = call({}, prices)        # Anthropic's own endpoint: the list price, whatever the env says
        self.assertEqual((anthropic["model"], anthropic["price_basis"], anthropic["estimated_cost_usd"]),
                         ("claude-sonnet-5", "list", priced(anthropic)))
        served = call(deepseek, prices)     # DeepSeek answering to the claude-* alias: the fallback
        self.assertEqual(served["model"], "claude-sonnet-5")
        self.assertEqual((served["price_basis"], served["estimated_cost_usd"]),
                         ("env_fallback", round((served["input_tokens"] * 1 + served["output_tokens"] * 2) / 1e6, 6)))
        bare = call(deepseek, {})           # and with no fallback set: no figure
        self.assertNotIn("estimated_cost_usd", bare)
        self.assertNotIn("price_basis", bare)
        proxied = call({"ANTHROPIC_BASE_URL": "https://gateway.example.test"}, {})
        self.assertNotIn("estimated_cost_usd", proxied, "an unknown host is not Anthropic's list price")

    def test_the_priced_id_follows_the_endpoint(self):
        self.assertEqual(USAGE.priced_id("claude-sonnet-5", "anthropic", None), "claude-sonnet-5")
        self.assertEqual(USAGE.priced_id("claude-sonnet-5", "anthropic", "api.anthropic.com"), "claude-sonnet-5")
        self.assertEqual(USAGE.priced_id("claude-sonnet-5", "deepseek", "api.deepseek.com"), "deepseek/claude-sonnet-5")
        self.assertEqual(USAGE.priced_id("claude-sonnet-5", "anthropic", "gateway.example.test"), "unknown/claude-sonnet-5")
        self.assertEqual(USAGE.priced_id("claude-opus-5-5", "unknown", None), "unknown/claude-opus-5-5")
        for model in ("deepseek/claude-sonnet-5", "unknown/claude-haiku-4-5-20251001"):
            self.assertIsNone(USAGE.list_price(model), model)


# ── 2. money guard ───────────────────────────────────────────────────────────
class MoneyGuard(unittest.TestCase):
    # The only modules that may name the estimate: the request's telemetry, its
    # log filter, the job's stored measure, and the price table itself; and, since
    # FB-02, the money ledger that settles a job at its measured cost (its module
    # and its migrations, the second of which redefines the job's settle) -- the
    # one limit allowed to read it. The reading into facts reads the price table, not a
    # spent estimate: its one request may not cost more than a reading holds.
    READERS = {"acs_understand.py", "acs_logging.py", "acs_workspace_http.py", "acs_ai_usage.py",
               "acs_spend_ledger.py", "acs_facts_read.py", "20261216120000_acs_spend_ledger.sql",
               "20261216140000_acs_spend_extend.sql"}
    # The estimate's names, and a read of the job's stored measure (progress["measure"]).
    WORDS = re.compile(r"estimated_cost|cost_usd|ACS_PRICE_|acs_ai_usage|LIST_PRICES|JobMeasure"
                       r"|progress.{0,40}measure")

    def test_no_limit_reads_the_estimated_cost(self):
        found = set()
        for path in list(ROOT.glob("*.py")) + list((ROOT / "public").rglob("*.mjs")) \
                + list((ROOT / "public").rglob("*.js")) + list((ROOT / "supabase").rglob("*.sql")):
            if "vendor" in path.parts:
                continue
            if self.WORDS.search(path.read_text(encoding="utf-8", errors="replace")):
                found.add(path.name)
        self.assertEqual(found - self.READERS, set())
        for name in ("acs_designer_workspace.py", "acs_agent_designer.py", "acs_photoreal.py",
                     "acs_rate_limit.py", "acs_provider_budget.py", "acs_admin.py", "acs_understand_api.py"):
            self.assertNotIn(name, found, name)

    def test_the_stored_measure_is_only_logged_and_stored(self):
        source = (ROOT / "acs_workspace_http.py").read_text(encoding="utf-8")
        uses = re.findall(r"measured\[\"(\w+)\"\]", source)
        self.assertTrue(set(uses) <= {"requests", "input_tokens", "output_tokens", "cost_usd", "price_basis",
                                      "unpriced_requests"})
        for line in source.splitlines():
            if "measured[" in line:
                self.assertNotRegex(line, r"[<>]=?|\bif\b|raise", line)

    def test_the_caps_keep_their_values(self):
        import acs_agent_designer as D
        import acs_designer_workspace as W
        import acs_photoreal as PHOTO
        import acs_rate_limit as RL
        self.assertEqual((W.DAILY_CAP_CENTS, W.SESSION_BUDGET_CENTS, W.PER_ACCOUNT), (4000, 2000, 1))
        self.assertEqual((D.TOTAL_CAP_CENTS, D.SESSION_BUDGET_CENTS), (4000, 800))
        self.assertEqual(PHOTO.DAILY_CAP_USD, 10.0)
        self.assertEqual(RL.limits_from_env({}), {"gen_hour": 8, "gen_day": 25, "edit_hour": 30, "global_day": 100})

    def test_the_designer_daily_cap_decides_the_same_whatever_the_prices(self):
        import acs_agent_designer as D
        import acs_designer_workspace as W
        from acs_plan_review import PlanError
        actor = "77777777-7777-4777-8777-777777777777"
        decisions = []
        for prices in ({}, {"ACS_PRICE_INPUT_PER_MTOK": "0", "ACS_PRICE_OUTPUT_PER_MTOK": "0"},
                       {"ACS_PRICE_INPUT_PER_MTOK": "1000", "ACS_PRICE_OUTPUT_PER_MTOK": "1000"}):
            row = []
            for committed in (1000, 2001, 3999):
                with mock.patch.dict(os.environ, prices), \
                        mock.patch.dict(os.environ, {"ACS_DESIGNER_USER_IDS": ""}), \
                        mock.patch.object(USAGE, "LIST_PRICES", {}), \
                        mock.patch.object(D, "committed_cents", return_value=committed), \
                        mock.patch.object(D, "_cap_alert"):
                    try:
                        W.cap_precheck(actor, client=object())
                        row.append("allowed")
                    except PlanError as exc:
                        row.append(exc.code)
            decisions.append(row)
        self.assertEqual(decisions[0], ["allowed", "DESIGNER_DAILY_CAP_REACHED", "DESIGNER_DAILY_CAP_REACHED"])
        self.assertEqual(decisions, [decisions[0]] * 3)


# ── 3. the job's id, cost and phase times ────────────────────────────────────
class QuickJob(unittest.TestCase):
    """A quick generation run by the production executor: its own process (spawn)."""

    @classmethod
    def setUpClass(cls):
        import acs_generation_job as JOBS
        import acs_workspace_http as H
        cls.store, cls.events = Store(), []
        runner = JOBS.JobRunner(capacity=1, executor="process", start_method="spawn")

        def generate_and_save(store, project_id, actor_id, command, *, on_progress=None):
            # As acs_workspace_service.generate_and_save calls its runner (see
            # test_generate_and_save_names_the_job below).
            out = runner.run("test_ai_cost_measure:quick_job", {}, request_id=command["job_id"],
                             job_id=command["job_id"], on_progress=on_progress, timeout_s=120)
            cls.events.extend(out["events"])
            return "rev-quick"
        with provider_env(), mock.patch.object(H.SERVICE, "generate_and_save", generate_and_save):
            asyncio.run(H.WorkspaceMiddleware(None)._finish(
                cls.store, "11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222",
                {"action": "generate", "job_id": JOB}))
        cls.receipt = stored(cls.store)
        cls.measure = cls.receipt["progress"]["measure"]

    def test_the_job_succeeded(self):
        self.assertEqual((self.receipt["state"], self.receipt["revision_id"]), ("SUCCEEDED", "rev-quick"))

    def test_every_ai_log_event_of_the_job_carries_its_id(self):
        self.assertEqual(len(self.events), 5)
        self.assertEqual({e.get("job_id") for e in self.events}, {JOB})
        self.assertEqual(sorted(e["request_kind"] for e in self.events),
                         ["layout", "openings", "openings", "reading", "repair"])
        for event in self.events:
            self.assertEqual(event["estimated_cost_usd"], priced(event))
            self.assertEqual((event["price_basis"], event["paid_requests"]), ("list", 1))

    def test_the_stored_cost_is_the_sum_of_its_requests(self):
        self.assertEqual(self.measure["requests"], 5)
        self.assertEqual(self.measure["paid_requests"], 5)
        self.assertEqual(self.measure["cost_usd"], round(sum(e["estimated_cost_usd"] for e in self.events), 6))
        self.assertEqual(self.measure["input_tokens"], sum(e["input_tokens"] for e in self.events))
        self.assertEqual(self.measure["output_tokens"], sum(e["output_tokens"] for e in self.events))
        self.assertEqual(self.measure["price_basis"], "list")
        self.assertEqual(self.measure["models"], {"claude-sonnet-5": 5})
        kinds = self.measure["kinds"]
        self.assertEqual({k: v["requests"] for k, v in kinds.items()},
                         {"reading": 1, "layout": 1, "repair": 1, "openings": 2})
        self.assertEqual(round(sum(v["cost_usd"] for v in kinds.values()), 6), self.measure["cost_usd"])
        for kind in kinds.values():
            self.assertLessEqual(kind["start"], kind["end"])

    def test_each_phase_has_a_start_and_an_end(self):
        phases = self.measure["phases"]
        self.assertEqual([p["phase"] for p in phases], ["UNDERSTANDING", "LAYOUT", "ROOM_DETAILS", "REVIEW", "SAVING"])
        for before, after in zip(phases, phases[1:]):
            self.assertEqual(before["end"], after["start"])
        for phase in phases:
            self.assertRegex(phase["start"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$")
            self.assertRegex(phase["end"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$")
            self.assertLessEqual(phase["start"], phase["end"])

    def test_each_progress_write_carries_the_measure_so_far(self):
        writes = [p for p in self.store.patches if "phase" in p]
        self.assertEqual([p["phase"] for p in writes], ["UNDERSTANDING", "LAYOUT", "ROOM_DETAILS", "REVIEW", "SAVING"])
        self.assertEqual(writes[2]["progress"]["completed"], 1)
        self.assertEqual(writes[2]["progress"]["measure"]["requests"], 3)

    def test_the_page_never_sees_the_measure(self):
        import acs_workspace_http as H
        view = H._job_view({"id": JOB, "state": "SUCCEEDED", "revision_id": "rev-quick",
                            "progress": self.receipt["progress"], "resume_command": {}})
        self.assertNotIn("measure", view["job"]["progress"])
        self.assertEqual(view["job"]["progress"], {k: v for k, v in self.receipt["progress"].items() if k != "measure"})


class CallersNameTheJob(unittest.TestCase):
    def test_generate_and_save_names_the_job(self):
        import acs_workspace_service as S
        from acs_plan_store import SQLitePlanStore
        from acs_plan_store_port import SQLitePlanStoreAdapter
        from test_connected_workspace import ACTOR, JOB as GENERATE_JOB, PROJECT, Runner, command, model
        with tempfile.TemporaryDirectory() as directory:
            db = SQLitePlanStore(Path(directory) / "plans.sqlite3")
            db.create_project(PROJECT, owner_id=ACTOR)
            runner = Runner(model())
            S.generate_and_save(SQLitePlanStoreAdapter(db), PROJECT, ACTOR, command(), runner=runner)
        (_, _, controls), = runner.calls
        self.assertEqual(controls["job_id"], GENERATE_JOB)

    def test_the_brief_reading_names_the_job(self):
        import acs_brief_reader as B
        calls = []

        class Runner:
            def run(self, target, kwargs, **controls):
                calls.append(controls)
                return None
        from acs_plan_review import PlanError
        with self.assertRaises(PlanError):
            B.read_and_check({"action": "read_brief", "brief": "فيلا من دورين على أرض 20 × 30 م", "max_provider_calls": 1,
                              "confirmed": True, "job_id": JOB}, runner=Runner())
        self.assertEqual(calls[0]["job_id"], JOB)


class ChatEdit(unittest.TestCase):
    """A chat edit, from the job's receipt down to the provider call, in the
    executor the tests can drive in-process (the thread executor)."""

    def test_the_edits_ai_events_carry_its_job_id_and_its_cost_is_stored(self):
        import acs_generation_job as JOBS
        import acs_understand as U
        import acs_workspace_http as H
        import acs_workspace_service as S
        from acs_plan_store import SQLitePlanStore
        from acs_plan_store_port import SQLitePlanStoreAdapter
        from test_connected_workspace import ACTOR, PROJECT, Runner, command, model

        class EditStore(SQLitePlanStoreAdapter, Store):
            def __init__(self, db):
                SQLitePlanStoreAdapter.__init__(self, db)
                Store.__init__(self)

        events, finished = [], []
        real = H.LOG

        class Finished:                   # the server's own line for the finished job
            def __getattr__(self, name):
                return getattr(real, name)

            def info(self, event, **fields):
                if event == "workspace_job_finished":
                    finished.append(fields)
                return real.info(event, **fields)

        def apply_notes(building, notes, model=None):
            U.call_llm("عدّل المخطط", stage="edit")
            edited = copy.deepcopy(building)
            edited["floors"]["ground"]["rooms"][0]["name"] = "الصالة"
            return edited
        with tempfile.TemporaryDirectory() as directory, provider_env(), \
                mock.patch.dict(sys.modules, {"anthropic": fake_anthropic()}), \
                mock.patch.object(U, "LOG", capture(U, events)), \
                mock.patch.object(U, "apply_notes", apply_notes), mock.patch.object(H, "LOG", Finished()), \
                mock.patch("acs_generation_job.default_runner", return_value=JOBS.JobRunner(executor="thread")):
            db = SQLitePlanStore(Path(directory) / "plans.sqlite3")
            db.create_project(PROJECT, owner_id=ACTOR)
            store = EditStore(db)
            head = S.generate_and_save(store, PROJECT, ACTOR, command(), runner=Runner(model()))
            asyncio.run(H.WorkspaceMiddleware(None)._finish(store, PROJECT, ACTOR, {
                "action": "chat_edit", "job_id": EDIT_JOB, "expected_head": head, "confirmed": True,
                "max_provider_calls": 3, "notes": [{"text": "سمّ الغرفة الأولى الصالة"}]}))
        receipt = stored(store)
        self.assertEqual(receipt["state"], "SUCCEEDED", receipt)
        event, = events
        self.assertEqual((event["job_id"], event["request_kind"]), (EDIT_JOB, "edit"))
        self.assertEqual(event["estimated_cost_usd"], priced(event))
        measure = receipt["progress"]["measure"]
        self.assertEqual((measure["requests"], measure["cost_usd"]), (1, event["estimated_cost_usd"]))
        self.assertEqual(measure["kinds"]["edit"]["requests"], 1)
        for phase in measure["phases"]:
            self.assertTrue(phase["start"] and phase["end"], phase)
        # A chat edit sends no phase event: its time is recorded as the edit.
        self.assertEqual([p["phase"] for p in measure["phases"]], ["EDITING"])
        line, = [r for r in finished if r.get("request_id") == EDIT_JOB]
        self.assertEqual((line["unpriced_requests"], line["price_basis"], line["estimated_cost_usd"]),
                         (0, "list", measure["cost_usd"]))


class Measure(unittest.TestCase):
    def test_an_unpriced_request_is_counted_and_never_priced_as_zero(self):
        measure = USAGE.JobMeasure("UNDERSTANDING")
        measure.usage({"kind": "layout", "model": "deepseek-v4-pro", "input_tokens": 10, "output_tokens": 5,
                       "paid_requests": 1, "cost_usd": None, "duration_ms": 100})
        self.assertIsNone(measure.view()["cost_usd"])
        self.assertEqual(measure.view()["unpriced_requests"], 1)
        measure.usage({"kind": "layout", "model": "claude-sonnet-5", "input_tokens": 10, "output_tokens": 5,
                       "paid_requests": 1, "cost_usd": 0.5, "price_basis": "list", "duration_ms": 100})
        # The priced part only, and the basis says so: never "list" with a request missing.
        self.assertEqual((measure.view()["cost_usd"], measure.view()["unpriced_requests"],
                          measure.view()["price_basis"]), (0.5, 1, "partial"))
        whole = USAGE.JobMeasure("UNDERSTANDING")
        whole.usage({"kind": "layout", "cost_usd": 0.5, "price_basis": "list"})
        self.assertEqual((whole.view()["unpriced_requests"], whole.view()["price_basis"]), (0, "list"))

    def test_a_job_with_no_ai_request_spent_nothing(self):
        measure = USAGE.JobMeasure("UNDERSTANDING")
        measure.close()
        view = measure.view()
        self.assertEqual((view["requests"], view["cost_usd"], view["price_basis"]), (0, 0.0, None))
        self.assertTrue(view["phases"][0]["end"])

    def test_a_resumed_job_names_its_first_phase_from_its_first_event(self):
        measure = USAGE.JobMeasure(None)
        measure.phase("LAYOUT")
        measure.phase("LAYOUT")
        measure.phase("REVIEW")
        self.assertEqual([p["phase"] for p in measure.view()["phases"]], ["LAYOUT", "REVIEW"])


if __name__ == "__main__":
    unittest.main()
