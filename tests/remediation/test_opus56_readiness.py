"""Opus 5.6 readiness: what the server would send claude-opus-5-6, checked
offline against the request shapes Opus 5.6 refuses with a 400.

The HTTP transport is a local mock: no key, no provider call, no bill.
Rules checked (Opus 5.6 migration guide): no disabled thinking, no thinking
budget, no forced tool_choice, no temperature/top_p/top_k, no assistant prefill.
Also: the model is priced, runs at the effort Opus 5.5 ran at, and the designer
stays on Opus 5.5 unless ACS_DESIGNER_MODEL says otherwise.
"""
import contextlib
import importlib
import io
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import anthropic
import httpx

OPUS_56 = "claude-opus-5-6"
STAGES = ("plan", "repair", "openings", "understand", None)


def _message(model):
    return dict(id="msg_local", type="message", role="assistant", model=model,
                content=[dict(type="text", text='{"ok":1}')], stop_reason="end_turn",
                stop_sequence=None, usage=dict(input_tokens=10, output_tokens=20))


def _stream(message):
    start = dict(message, content=[], stop_reason=None)
    events = [dict(type="message_start", message=start),
              dict(type="content_block_start", index=0, content_block=dict(type="text", text="")),
              dict(type="content_block_delta", index=0,
                   delta=dict(type="text_delta", text=message["content"][0]["text"])),
              dict(type="content_block_stop", index=0),
              dict(type="message_delta", delta=dict(stop_reason="end_turn", stop_sequence=None),
                   usage=dict(output_tokens=20)),
              dict(type="message_stop")]
    return "".join("event: %s\ndata: %s\n\n" % (e["type"], json.dumps(e)) for e in events)


def refused_by_opus_56(body):
    found = []
    thinking = body.get("thinking") or {}
    if thinking.get("type") == "disabled":
        found.append("thinking.disabled")
    if thinking.get("type") == "enabled" or "budget_tokens" in thinking:
        found.append("thinking budget")
    if (body.get("tool_choice") or {}).get("type") in ("any", "tool"):
        found.append("forced tool_choice")
    found += [k for k in ("temperature", "top_p", "top_k") if k in body]
    messages = body.get("messages") or []
    if messages and messages[-1].get("role") == "assistant":
        found.append("assistant prefill")
    return found


class Opus56Wire(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {
            "ACS_LLM_PROVIDER": "anthropic", "ANTHROPIC_API_KEY": "local-transport-test-key",
            "ACS_LLM_MODEL": OPUS_56, "ACS_ALLOWED_MODELS": OPUS_56,
            "ACS_UPSTREAM_BACKOFF_S": "0"}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        import acs_provider
        import acs_understand
        importlib.reload(acs_provider)
        self.U = importlib.reload(acs_understand)
        self.sent = []

        def handle(request):
            body = json.loads(request.content)
            self.sent.append(body)
            message = _message(OPUS_56)
            if body.get("stream"):
                return httpx.Response(200, headers={"content-type": "text/event-stream"},
                                      text=_stream(message))
            return httpx.Response(200, json=message)

        self.client = anthropic.Anthropic(
            api_key="local-transport-test-key", max_retries=0,
            http_client=httpx.Client(transport=httpx.MockTransport(handle)))
        self.addCleanup(self.client.close)

    def first_body(self, stage):
        self.sent.clear()
        with patch.object(self.U, "_build_client", return_value=self.client), \
                contextlib.redirect_stdout(io.StringIO()):
            output = self.U._call_llm_impl("one room", max_tokens=64, telemetry={}, stage=stage)
        self.assertEqual(output, '{"ok":1}')
        return self.sent[0]

    def test_no_stage_sends_a_shape_opus_56_refuses(self):
        for stage in STAGES:
            with self.subTest(stage=stage):
                body = self.first_body(stage)
                self.assertEqual(body["model"], OPUS_56)
                self.assertEqual(refused_by_opus_56(body), [])
                self.assertEqual((body.get("thinking") or {}).get("type"), "adaptive")

    def test_opus_56_runs_at_the_effort_opus_55_ran_at(self):
        self.assertEqual(self.U._default_effort(OPUS_56), self.U._default_effort("claude-opus-5-5"))
        self.assertEqual(self.U._default_effort(OPUS_56), "medium")
        self.assertEqual(self.U._default_effort("claude-sonnet-5"), "high")
        self.assertEqual(self.first_body("plan").get("output_config"), {"effort": "medium"})


class Opus56Pricing(unittest.TestCase):
    def test_opus_56_is_priced_like_opus_55(self):
        import acs_ai_usage as USAGE
        self.assertEqual(USAGE.list_price(OPUS_56), USAGE.list_price("claude-opus-5-5"))
        usd, basis = USAGE.estimate(OPUS_56, 1_000_000, 1_000_000)
        self.assertEqual((usd, basis), (24.0, "list"))


class DesignerModel(unittest.TestCase):
    def load(self, value=None):
        env = {} if value is None else {"ACS_DESIGNER_MODEL": value}
        with patch.dict(os.environ, env, clear=True):
            import acs_agent_designer
            return importlib.reload(acs_agent_designer)

    def tearDown(self):
        self.load()

    def test_unset_keeps_production_on_opus_55(self):
        self.assertEqual(self.load().MODEL, "claude-opus-5-5")

    def test_preview_can_choose_opus_56(self):
        designer = self.load(OPUS_56)
        self.assertEqual(designer.MODEL, OPUS_56)
        self.assertEqual(designer._agent_body()["model"], OPUS_56)

    def test_an_unknown_id_falls_back_to_the_default(self):
        self.assertEqual(self.load("claude-opus-9-9").MODEL, "claude-opus-5-5")
        self.assertEqual(self.load("  ").MODEL, "claude-opus-5-5")


if __name__ == "__main__":
    unittest.main(verbosity=2)
