#!/usr/bin/env python3
"""The reading of a description into facts, asked of a text service (acs_facts_read), and the money of a
job whose worker was cut. The services are always fakes: no key, no network, no paid request."""
import asyncio
import contextlib
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [p for p in (str(ROOT), str(Path(__file__).resolve().parent)) if p not in sys.path]
KEYS = ("ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL", "OPENAI_API_KEY", "FAL_KEY", "ACS_TEXT_PROVIDER", "ACS_READING_FACTS",
        "ACS_ALLOWED_MODELS", "ACS_PRICE_INPUT_PER_MTOK", "ACS_PRICE_OUTPUT_PER_MTOK")
if __name__ == "__main__":           # a worker imports this file too, and keeps what its test gave it
    os.environ.setdefault("ACS_ENV", "test")
    for name in list(os.environ):
        if name in KEYS or name.startswith("ACS_LLM_"):
            del os.environ[name]

import acs_anthropic_text as AT
import acs_generation_job as JOBS
import acs_openai as OA
import acs_spend_ledger as SPEND
import acs_workspace_http as H
from lib_loop_probe import work_here
from test_connected_workspace import ACTOR, PROJECT, command as generate_command, model
from test_workspace_job_lifecycle import Harness, JobsTable, Workspace, call

FAKE_KEY = "sk-ant-" + "f" * 40       # shaped as a key, and nobody's
JOB = "55555555-5555-4555-8555-%012d"


# ── the fakes, in the job's own process ──────────────────────────────────────
def _next(state, answer):
    """The next step of the script, as the service answers it: ok, 429, unknown, silent or die."""
    step = state["steps"].pop(0) if state["steps"] else "silent"
    if step == "ok":
        return answer
    if step == "429":
        raise OA.Unavailable("http_429")
    if step == "unknown":
        raise OA.Interrupted()
    if step == "die":
        os._exit(9)
    return cut(state)


def cut(state):
    """Never comes back: the parent's clock passes its deadline (Clock) and it kills this process."""
    from acs_workspace_progress import _PROCESS
    Path(state["marker"]).write_text("silent")
    _PROCESS["sink"]({"mark": "silent"})         # wakes the parent, which reads its clock again
    time.sleep(600)


def fake_services(state):
    def refuse(*a, **k):
        raise AssertionError("a test never opens a connection")
    import httpx
    httpx.Client = httpx.AsyncClient = refuse
    result = OA.Result('{"ok": true}', 1000, 500, "end_turn")
    OA.respond = lambda body, timeout=480: _next(state, result)

    class Block:
        type, text = "text", '{"ok": true}'

    class Usage:
        input_tokens, output_tokens = 1000, 500

    class Message:
        content, stop_reason, usage = [Block()], "end_turn", Usage()

    class Stream:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get_final_message(self):
            return _next(state, Message())

    class Client:
        def __init__(self, **kw):
            self.messages = types.SimpleNamespace(stream=lambda **kw: Stream(), create=lambda **kw: _next(state, Message()))
    module = types.ModuleType("anthropic")
    module.Anthropic, module.__version__ = Client, "0.47.0"
    sys.modules["anthropic"] = module


def in_worker(target, kwargs, steps, marker):
    """The product's own worker function, with the services faked."""
    fake_services({"steps": list(steps), "marker": marker})
    module, name = target.split(":")
    return getattr(__import__(module), name)(**kwargs)


def paid_job(target, kwargs, steps, marker):
    """A worker that asks one request after another, then ends as its last step says:
    idle (killed between two requests), gone (dead by itself) or a result."""
    import acs_understand as U
    from acs_provider_budget import limited
    state = {"steps": list(steps[:-1]), "marker": marker}
    fake_services(state)
    with limited(12):
        while state["steps"]:
            U.call_llm("الطلب", stage="single")
    if steps[-1] == "gone":
        os._exit(9)
    return cut(state)


class Clock:
    """The parent's clock: past every deadline once the worker says it is silent."""

    def __init__(self, marker):
        self.marker = marker

    def __getattr__(self, name):
        return getattr(time, name)

    def monotonic(self):
        return time.monotonic() + (10 ** 6 if os.path.exists(self.marker) else 0)


class Cut(Harness):
    """A worker killed at its deadline, or dead by itself, with a request the service was sent."""

    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.marker = os.path.join(folder.name, "silent")
        JOBS.reset_default_runner()
        self.addCleanup(JOBS.reset_default_runner)

    async def run_job(self, payload, steps, worker="paid_job", text="openai", n=1):
        """The job from its request to its receipt; ``steps`` are the service's answers."""
        real, marker = JOBS.JobRunner.run, self.marker

        def run(runner, target, kwargs=None, **controls):
            return real(runner, "test_facts_read:" + worker, {"target": target, "kwargs": kwargs, "steps": steps,
                                                              "marker": marker}, **controls)

        def edit(store, project_id, actor_id, cmd, *, on_progress=None):
            # As acs_workspace_service.chat_and_save calls its runner.
            return JOBS.default_runner().run("acs_workspace_service:budgeted_chat_candidate", {
                "building": model(), "notes": cmd["notes"], "max_provider_calls": cmd["max_provider_calls"]},
                job_id=cmd["job_id"], on_progress=on_progress)
        env = {"ACS_LLM_MODEL": "claude-sonnet-5", "ANTHROPIC_API_KEY": FAKE_KEY, "OPENAI_API_KEY": "sk-fake",
               "ACS_TEXT_PROVIDER": text, "ACS_UPSTREAM_BACKOFF_S": "0"}
        if payload["action"] == "chat_edit":
            self.workspace = Workspace("plan_head")
        with patch.dict(os.environ, env), patch.object(JOBS.JobRunner, "run", run), \
                patch.object(H.SERVICE, "chat_and_save", edit), patch.object(JOBS, "EXECUTOR", "process"), \
                patch.object(JOBS, "time", Clock(marker)), work_here():
            JOBS.reset_default_runner()
            status, body = await call(self.middleware, payload)
            self.assertEqual(status, 202, body)
            await asyncio.gather(*list(self.middleware.tasks))
        row, hold = self.table.rows[payload["job_id"]], SPEND.MEMORY.rows["job:" + payload["job_id"]]
        return row, hold, row["progress"]["measure"]

    def jobs(self):
        edit = {"action": "chat_edit", "job_id": JOB % 2, "expected_head": "plan_head",
                "notes": [{"text": "وسّع الغرفة"}], "confirmed": True, "max_provider_calls": 3}
        read = {"action": "read_brief", "job_id": JOB % 3, "brief": "فيلا من دورين على أرض 20 × 30 متر، أربع غرف نوم",
                "confirmed": True, "max_provider_calls": 1}
        return {"quick": dict(generate_command(), job_id=JOB % 1), "edit": edit, "reading": read}

    async def test_a_silent_first_request_keeps_the_hold_in_every_real_worker(self):
        for path, payload in self.jobs().items():
            with self.subTest(path):
                Path(self.marker).unlink(missing_ok=True)
                row, hold, measure = await self.run_job(payload, ["silent"], worker="in_worker")
                self.assertEqual((row["state"], row["error_code"], measure["requests"]), ("FAILED", "ACS_TIMEOUT", 0))
                self.assertEqual((hold["state"], hold["basis"], hold["spent"]), ("SETTLED", "reserved", hold["held"]),
                                 "the request was sent, and nobody knows what it cost")

    async def _case(self, path, steps, **more):
        Path(self.marker).unlink(missing_ok=True)
        SPEND.MEMORY.reset()
        self.table.rows.clear()
        return await self.run_job(self.jobs()[path], steps, **more)

    async def test_the_money_of_each_ending(self):
        # 1000 tokens in and 500 out: 2.8 cents at the second service, 0.7 at the first.
        cases = (
            ("answered, then killed between two requests", ["ok", "idle"], "ACS_TIMEOUT", ("measured", 2.8)),
            ("answered, then killed with one in flight", ["ok", "silent", "idle"], "ACS_TIMEOUT", ("reserved", None)),
            ("nothing sent", ["idle"], "ACS_TIMEOUT", ("released", 0)),
            ("refused for its rate, then answered by the other", ["429", "ok", "idle"], "ACS_TIMEOUT", ("measured", 0.7)),
            ("refused for its rate, then silent", ["429", "silent", "idle"], "ACS_TIMEOUT", ("reserved", None)),
            ("dead by itself in a request", ["ok", "die", "idle"], "GENERATION_WORKER_FAILED", ("reserved", None)),
            ("dead by itself in its first request", ["die", "idle"], "GENERATION_WORKER_FAILED", ("reserved", None)),
            ("dead by itself, all answered", ["ok", "ok", "gone"], "GENERATION_WORKER_FAILED", ("measured", 5.6)),
            ("dead before any request", ["gone"], "GENERATION_WORKER_FAILED", ("released", 0)),
        )
        for path in ("quick", "edit"):
            for name, steps, code, (basis, cents) in cases if path == "quick" else cases[:2]:
                with self.subTest(path + ": " + name):
                    row, hold, measure = await self._case(path, steps)
                    self.assertEqual((row["state"], row["error_code"]), ("FAILED", code), measure)
                    self.assertEqual(hold["basis"], basis, measure)
                    self.assertAlmostEqual(hold["spent"], hold["held"] if cents is None else cents, places=4)


if __name__ == "__main__":
    unittest.main(verbosity=1)
