"""ACS Designer (Claude Managed Agents) against an offline stand-in for the API.

No network and no paid call: httpx.MockTransport answers every request the way
the Managed Agents API reference documents, and records what was sent.
"""
from __future__ import annotations

import copy
import json
from datetime import datetime, timezone
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import acs_agent_designer as D  # noqa: E402

KEY = "sk-ant-test-0000000000000000000000000000"


class FakeAPI:
    def __init__(self, sessions=(), agents=(), environments=()):
        self.sent, self.files, self.uploads, self.deleted = [], {}, 0, []
        # A session's own events (GET /v1/sessions/{id}/events), as the API lists them.
        self.events = {}
        self.sessions = {s["id"]: s for s in sessions}
        self.agents, self.environments = list(agents), list(environments)
        self.refuse_environment_update = False

    def __call__(self, request):
        self.sent.append(request)
        path, method = request.url.path, request.method
        body = json.loads(request.content) if request.headers.get("content-type") == "application/json" else None
        if path == "/v1/environments" and method == "GET":
            return httpx.Response(200, json={"data": self.environments})
        if path == "/v1/environments" and method == "POST":
            env = {"id": "env_0123456789", "name": body["name"], "config": body["config"],
                   "metadata": body.get("metadata") or {}}
            self.environments.append(env)
            return httpx.Response(200, json=env)
        if path.startswith("/v1/environments/") and method == "POST":
            if self.refuse_environment_update:
                return httpx.Response(400, json={"error": {"type": "invalid_request_error"}})
            env = next(e for e in self.environments if e["id"] == path.rsplit("/", 1)[1])
            env.update(body)
            return httpx.Response(200, json=env)
        if path == "/v1/agents" and method == "GET":
            return httpx.Response(200, json={"data": self.agents})
        if path == "/v1/agents" and method == "POST":
            agent = dict(body, id="agent_0123456789", version=1)
            self.agents.append(agent)
            return httpx.Response(200, json=agent)
        if path.startswith("/v1/agents/") and method == "POST":
            agent = next(a for a in self.agents if a["id"] == path.rsplit("/", 1)[1])
            agent.update(body, version=agent["version"] + 1)
            return httpx.Response(200, json=agent)
        if path == "/v1/files" and method == "POST":
            self.uploads += 1
            return httpx.Response(200, json={"id": "file_up%010d" % self.uploads})
        if path.startswith("/v1/files/") and method == "DELETE":
            # Files API DeleteFile: {"id", "type": "file_deleted"}; recorded for the tests.
            fid = path.rsplit("/", 1)[1]
            self.deleted.append(fid)
            return httpx.Response(200, json={"id": fid, "type": "file_deleted"})
        if path == "/v1/files" and method == "GET":
            sid = request.url.params.get("scope_id")
            return httpx.Response(200, json={"data": self.files.get(sid, [])})
        if path.startswith("/v1/files/") and path.endswith("/content"):
            return httpx.Response(200, content=b"%PDF-1.7 plans")
        if path == "/v1/sessions" and method == "GET":
            return httpx.Response(200, json={"data": list(self.sessions.values())})
        if path == "/v1/sessions" and method == "POST":
            sid = "sesn_%010d" % (len(self.sessions) + 1)
            # A session holds its outcome's evaluation from the start, "pending"
            # until the grader scores (live QA 2026-11-29, E-6).
            outcomes = [{"result": "pending", "iteration": 0} for e in body.get("initial_events") or []
                        if e.get("type") == "user.define_outcome"]
            self.sessions[sid] = dict(body, id=sid, status="running", usage={}, outcome_evaluations=outcomes,
                                      created_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"))
            return httpx.Response(200, json=self.sessions[sid])
        if path.startswith("/v1/sessions/") and path.endswith("/events") and method == "POST":
            sid = path.split("/")[3]
            self.sessions[sid]["status"] = "running"
            return httpx.Response(200, json={"data": []})
        if path.startswith("/v1/sessions/") and path.endswith("/events") and method == "GET":
            sid = path.split("/")[3]
            if sid not in self.sessions:
                return httpx.Response(404, json={"error": {}})
            wanted = request.url.params.get_list("types[]")
            found = [e for e in self.events.get(sid, []) if not wanted or e.get("type") in wanted]
            if request.url.params.get("order") == "desc":
                found = list(reversed(found))
            return httpx.Response(200, json={"data": found, "next_page": None})
        if path.startswith("/v1/sessions/") and method == "GET":
            s = self.sessions.get(path.rsplit("/", 1)[1])
            return httpx.Response(200, json=s) if s else httpx.Response(404, json={"error": {}})
        return httpx.Response(500, json={"error": {"message": "unexpected " + method + " " + path}})

    def client(self):
        return D.Client(key=KEY, transport=httpx.MockTransport(self))

    def posted(self, path):
        return [json.loads(r.content) for r in self.sent if r.method == "POST" and r.url.path == path
                and r.headers.get("content-type") == "application/json"]


def spent(sid, cents, status="idle", cap=800):
    return {"id": sid, "status": status, "metadata": {"acs": D.PILOT_TAG},
            "usage": {"list_cost": {"amount": str(cents), "currency": "USD"}},
            "budget": {"type": "limit", "max_list_cost": {"amount": str(cap), "currency": "USD"}}}


class StartSession(unittest.TestCase):
    def setUp(self):
        D._UPLOADED.clear()
        self.api = FakeAPI()
        self.out = D.start("عمارة سكنية ٤ أدوار على أرض ٣٠ في ٢٥ متر", "apt4", client=self.api.client())
        self.session = self.api.posted("/v1/sessions")[0]

    def test_one_session_with_a_hard_budget_an_outcome_and_the_checks(self):
        # Every design draws with the kit unless told not to (owner 2026-12-06,
        # tests/remediation/test_designer_draw_kit.py): what that adds is read here.
        kit = D.DRAW_KIT_DEFAULT
        self.assertEqual(self.out, dict({"session_id": "sesn_0000000001", "status": "running", "budget_cents": 800},
                                        **({"draw_kit": True} if kit else {})))
        self.assertEqual(self.session["budget"], {"type": "limit", "max_list_cost": {"amount": "800", "currency": "USD"}})
        self.assertEqual(self.session["metadata"], dict({"acs": D.PILOT_TAG}, **({"draw_kit": "1"} if kit else {})))
        [event] = self.session["initial_events"]
        self.assertEqual(event["type"], "user.define_outcome")
        self.assertEqual(event["max_iterations"], 3)
        self.assertIn("<brief>\nعمارة سكنية ٤ أدوار على أرض ٣٠ في ٢٥ متر\n</brief>", event["description"])
        self.assertEqual(event["rubric"], {"type": "text", "content": D.RUBRIC})
        mounts = sorted(r["mount_path"] for r in self.session["resources"])
        self.assertEqual(mounts, sorted("/acs_checks/" + n for n in ("README.md",) + D.CHECK_FILES + D.CHECK_DATA
                                        + ((D.DRAW_KIT_FILE,) if kit else ())))

    def test_the_agent_is_opus_with_sandbox_tools_and_no_web(self):
        [agent] = self.api.posted("/v1/agents")
        self.assertEqual(agent["model"], "claude-opus-5-5")
        self.assertEqual(agent["metadata"]["fingerprint"], D.agent_fingerprint(D.DRAW_KIT_DEFAULT))
        [toolset] = agent["tools"]
        self.assertEqual({c["name"]: c["enabled"] for c in toolset["configs"]}, {"web_fetch": False, "web_search": False})
        self.assertEqual(self.session["agent"], {"type": "agent", "id": "agent_0123456789", "version": 1})
        [env] = self.api.posted("/v1/environments")
        self.assertEqual(env["config"]["networking"], {"type": "limited", "allow_package_managers": True})

    def test_headers_carry_the_version_and_beta_but_never_the_key_in_a_body(self):
        for r in self.api.sent:
            self.assertEqual(r.headers["anthropic-version"], D.API_VERSION)
            self.assertEqual(r.headers["x-api-key"], KEY)
            self.assertNotIn(KEY.encode(), r.content)
        betas = {r.url.path: r.headers.get("anthropic-beta") for r in self.api.sent}
        self.assertEqual(betas["/v1/sessions"], D.BETA)
        self.assertIsNone(betas["/v1/files"], "uploads go to the stable Files API")

    def test_a_second_session_reuses_the_agent_the_environment_and_the_uploads(self):
        before = self.api.uploads
        D.start("فيلا دورين", client=self.api.client())
        self.assertEqual(len(self.api.posted("/v1/agents")), 1)
        self.assertEqual(len(self.api.posted("/v1/environments")), 1)
        self.assertEqual(self.api.uploads, before)

    def test_the_environment_pins_ezdxf_to_the_servers_own_version(self):
        """Owner 2026-11-30: the designer reads the owner's DXF with the parser
        that drew its preview, the version requirements.txt pins. The pin is one
        of the environment's packages (ENV_PIP, #267); a changed package set is a
        new environment by its fingerprinted name, never an in-place update."""
        [env] = self.api.posted("/v1/environments")
        pinned = next(line.split()[0] for line in (ROOT / "requirements.txt").read_text().splitlines()
                      if line.startswith("ezdxf=="))
        self.assertIn(pinned, env["config"]["packages"]["pip"])
        self.assertTrue(env["config"]["networking"]["allow_package_managers"], "packages need the registries")
        self.assertEqual(env["name"], D.environment_name())
        D.start("فيلا", client=self.api.client())
        self.assertEqual(len(self.api.posted("/v1/environments")), 1, "the current environment is reused")
        self.assertFalse([r for r in self.api.sent if r.url.path.startswith("/v1/environments/")],
                         "an environment is never updated in place")

    def test_a_changed_prompt_updates_the_agent_in_place(self):
        with patch.object(D, "SYSTEM", D.SYSTEM + "\nExtra."):
            D.start("فيلا", client=self.api.client())
        updates = [r for r in self.api.sent if r.method == "POST" and r.url.path == "/v1/agents/agent_0123456789"]
        self.assertEqual(len(updates), 1)
        self.assertEqual(self.api.posted("/v1/sessions")[-1]["agent"]["version"], 2)


class Spend(unittest.TestCase):
    def test_the_pilot_cap_counts_spent_and_running_caps(self):
        api = FakeAPI(sessions=[spent("sesn_a000000001", 1500), spent("sesn_a000000002", 900, "running", 1000),
                                dict(spent("sesn_a000000003", 9999), metadata={})])
        self.assertEqual(D.committed_cents(api.client()), 2500, "another project's session is not the pilot's")
        D.start("مستودع", budget_cents=800, client=api.client())      # 2500 + 800 <= 4000
        api = FakeAPI(sessions=[spent("sesn_a000000001", 3300)])
        with self.assertRaises(D.DesignerError) as refused:
            D.start("مستودع", budget_cents=800, client=api.client())
        self.assertEqual(refused.exception.code, "DESIGNER_PILOT_CAP_REACHED")
        self.assertEqual(api.posted("/v1/sessions"), [])

    def test_budgets_and_briefs_out_of_bounds_are_refused_before_any_call(self):
        api = FakeAPI()
        for kwargs, code in (({"budget_cents": 50}, "DESIGNER_BUDGET_INVALID"),
                             ({"budget_cents": 2001}, "DESIGNER_BUDGET_INVALID"),
                             ({"budget_cents": 8.0}, "DESIGNER_BUDGET_INVALID")):
            with self.assertRaises(D.DesignerError) as refused:
                D.start("فيلا", client=api.client(), **kwargs)
            self.assertEqual(refused.exception.code, code)
        # Owner 2026-11-30: USD 20 a design at most, and descriptions of 20000 characters.
        self.assertEqual((D.SESSION_BUDGET_MAX_CENTS, D.BRIEF_MAX_CHARS, D.SESSION_BUDGET_CENTS), (2000, 20000, 800))
        for brief, code in (("   ", "DESIGNER_BRIEF_REQUIRED"), ("x" * 20001, "DESIGNER_BRIEF_TOO_LONG"),
                            (None, "DESIGNER_BRIEF_REQUIRED")):
            with self.assertRaises(D.DesignerError) as refused:
                D.start(brief, client=api.client())
            self.assertEqual(refused.exception.code, code)
        self.assertEqual(api.sent, [])
        # The longest description and the largest budget allowed are sent as they are.
        out = D.start("ب" * 20000, budget_cents=2000, client=api.client())
        self.assertEqual(out["budget_cents"], 2000)
        [session] = api.posted("/v1/sessions")
        self.assertEqual(session["budget"]["max_list_cost"]["amount"], "2000")
        self.assertIn("ب" * 20000, session["initial_events"][0]["description"])


class SessionList(unittest.TestCase):
    """Review 2026-11-30 (#20): the list stopped after 20 pages without a word and
    read the whole history, so the USD 40 cap and the per-account count could
    miss sessions. Sessions are read newest first within the window; a list
    still going at the page limit refuses the start."""

    def listing(self, pages, per_page=1, newest="2026-11-30T10:00:00Z", step_hours=0):
        self.calls = []

        def handler(request):
            self.calls.append(dict(request.url.params))
            page = int(request.url.params.get("page") or 0)
            data = []
            for i in range(per_page):
                n = page * per_page + i
                created = datetime.fromisoformat(newest.replace("Z", "+00:00")).timestamp() - n * step_hours * 3600
                data.append({"id": "sesn_%010d" % n, "metadata": {"acs": D.PRODUCT_TAG, "actor": "a"},
                             "created_at": datetime.fromtimestamp(created, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                             "status": "running", "usage": {"list_cost": {"amount": "0"}},
                             "budget": {"max_list_cost": {"amount": "1000"}}})
            if request.method == "POST":
                return httpx.Response(500, json={"error": {}})
            return httpx.Response(200, json={"data": data, "next_page": str(page + 1) if page + 1 < pages else None})
        return D.Client(key=KEY, transport=httpx.MockTransport(handler))

    def test_a_list_past_the_page_limit_refuses_the_start_with_the_cap_message(self):
        client = self.listing(pages=21)
        with self.assertRaises(D.DesignerError) as listed:
            D.committed_cents(client, D.PRODUCT_TAG, "2026-11-29T10:00:00")
        self.assertEqual(listed.exception.code, "DESIGNER_LIST_INCOMPLETE", "never a count from part of the list")
        self.assertEqual(len(self.calls), 20)
        with self.assertRaises(D.DesignerError) as refused:
            D.start("فيلا", client=self.listing(pages=21), tag=D.PRODUCT_TAG, since="2026-11-29T10:00:00",
                    cap_cents=4000)
        self.assertEqual((refused.exception.code, refused.exception.status), ("DESIGNER_DAILY_CAP_REACHED", 409))
        self.assertFalse(any("page" not in c and c.get("order") != "desc" for c in self.calls))

    def test_sessions_are_read_newest_first_and_only_back_to_the_window(self):
        client = self.listing(pages=30, per_page=2, step_hours=1)     # 2 h of sessions per page
        found = D.pilot_sessions(client, D.PRODUCT_TAG, "2026-11-29T10:00:00")
        self.assertEqual(len(self.calls), 13, "the window's 24 h end on page 13; page 14 on is never read")
        first = self.calls[0]
        self.assertEqual((first.get("order"), first.get("created_at[gte]"), first.get("include_archived")),
                         ("desc", "2026-11-29T10:00:00Z", "true"))
        self.assertEqual(len(found), 25, "every session of the 24 h, none older")
        self.assertEqual(D.committed_cents(self.listing(pages=30, per_page=2, step_hours=1), D.PRODUCT_TAG,
                                           "2026-11-29T10:00:00"), 25 * 1000)

    def test_the_shared_caps_words_promise_no_calendar_day(self):
        import acs_designer_workspace as DW
        # A rolling 24 hours shared by every account, not a calendar day: the words
        # say so and do not promise «غدًا» (owner launch, 2026-12-12).
        for words in ("آخر 24 ساعة", "وصفك محفوظ", "التوليد السريع"):
            self.assertIn(words, DW.message("DESIGNER_DAILY_CAP_REACHED"), "the message of the shared cap")
        self.assertNotIn("غدًا", DW.message("DESIGNER_DAILY_CAP_REACHED"))


class Results(unittest.TestCase):
    def setUp(self):
        s = spent("sesn_b000000001", 512)
        s["outcome_evaluations"] = [{"result": "needs_revision", "iteration": 0, "explanation": "criterion 4"},
                                    {"result": "satisfied", "iteration": 1, "explanation": "all met"}]
        s["usage"]["active_seconds"] = 1260
        self.api = FakeAPI(sessions=[s, dict(spent("sesn_c000000001", 1), metadata={"acs": "other"})])
        self.api.files["sesn_b000000001"] = [{"id": "file_p000000001", "filename": "plans.pdf", "size_bytes": 14}]

    def test_status_reports_cost_time_and_grading(self):
        out = D.status("sesn_b000000001", client=self.api.client())
        self.assertEqual((out["cost_cents"], out["budget_cents"], out["active_seconds"]), (512, 800, 1260))
        self.assertEqual([o["result"] for o in out["outcomes"]], ["needs_revision", "satisfied"])

    def test_only_the_pilots_sessions_and_their_own_files_are_served(self):
        self.assertEqual(D.download("sesn_b000000001", "file_p000000001", client=self.api.client()),
                         ("plans.pdf", b"%PDF-1.7 plans"))
        for sid, fid, code in (("sesn_c000000001", "file_p000000001", "DESIGNER_NOT_FOUND"),
                               ("sesn_b000000001", "file_x000000009", "DESIGNER_NOT_FOUND"),
                               ("../v1/agents", "file_p000000001", "DESIGNER_SESSION_INVALID"),
                               ("sesn_b000000001", "file_p/../x", "DESIGNER_FILE_INVALID")):
            with self.assertRaises(D.DesignerError) as refused:
                D.download(sid, fid, client=self.api.client())
            self.assertEqual(refused.exception.code, code)

    def test_provider_errors_carry_only_a_fixed_code(self):
        api = httpx.MockTransport(lambda r: httpx.Response(400, json={"error": {"message": "echo: سر"}}))
        with self.assertRaises(D.DesignerError) as refused:
            D.status("sesn_b000000001", client=D.Client(key=KEY, transport=api))
        self.assertEqual(str(refused.exception), "DESIGNER_UPSTREAM_400")

    def test_provider_refusals_the_operator_must_fix_get_their_own_code_and_an_alert(self):
        """Live 2026-11-28: the Anthropic credit reached zero and the owner saw a
        generic «لم يكتمل التصميم». The refusal now has its own code and an
        ACS_ALERT log line; the provider's text still never leaves the client."""
        credit = {"type": "error", "error": {"type": "invalid_request_error", "message":
                  "Your credit balance is too low to access the Anthropic API. Please go to Plans & Billing."}}
        cases = ((400, credit, "DESIGNER_PROVIDER_CREDIT", True),
                 (402, {"error": {"type": "billing_error", "message": "x"}}, "DESIGNER_PROVIDER_CREDIT", True),
                 (401, {"error": {"type": "authentication_error", "message": "invalid x-api-key"}}, "DESIGNER_NOT_CONFIGURED", True),
                 (429, {"error": {"type": "rate_limit_error", "message": "slow down"}}, "DESIGNER_PROVIDER_BUSY", False),
                 (529, {"error": {"type": "overloaded_error", "message": "Overloaded"}}, "DESIGNER_PROVIDER_BUSY", False),
                 (503, None, "DESIGNER_PROVIDER_BUSY", False),
                 (400, {"error": {"type": "invalid_request_error", "message": "echo: سر"}}, "DESIGNER_UPSTREAM_400", False))
        import acs_logging
        for status, body, code, alerted in cases:
            reply = httpx.Response(status, json=body) if body is not None else httpx.Response(status, content=b"<html>")
            api = httpx.MockTransport(lambda r, reply=reply: reply)
            with patch.object(acs_logging.LOG, "error") as log, self.assertRaises(D.DesignerError) as refused:
                D.status("sesn_b000000001", client=D.Client(key=KEY, transport=api))
            self.assertEqual(refused.exception.code, code, status)
            self.assertEqual(str(refused.exception), code, "only the fixed code, never the provider text")
            self.assertEqual(log.called, alerted, code)
            if alerted:
                self.assertEqual(log.call_args.args, ("ACS_ALERT designer_provider",))
                self.assertEqual(log.call_args.kwargs, {"error_code": code, "status": status, "method": "GET"})


CREDIT_TEXT = ("Your credit balance is too low to access the Anthropic API. "
               "Please go to Plans & Billing to upgrade or purchase credits.")


def session_error(kind, message, retry="exhausted", at="2026-11-30T15:05:10.000Z", n=1):
    """One session.error event as GET /v1/sessions/{id}/events lists it (the
    Managed Agents session error objects: type, message, retry_status)."""
    return {"type": "session.error", "id": "sevt_%010d" % n, "processed_at": at,
            "error": {"type": kind, "message": message, "retry_status": {"type": retry}}}


class StoppedMidRun(unittest.TestCase):
    """Live 2026-11-30 (job b6ae01a0): a run that had worked 915 s and spent USD
    3.24 stopped when the account's credit ran out; the session's error events say
    so. The provider's code is read from them; its text never leaves this module."""

    def setUp(self):
        s = spent("sesn_e000000001", 324)
        s["outcome_evaluations"] = [{"result": "running", "iteration": 0}]
        self.api = FakeAPI(sessions=[s])
        self.sid = "sesn_e000000001"

    def failure(self, *events, outcomes=()):
        self.api.events[self.sid] = list(events)
        return D.session_failure(self.sid, self.api.client(), outcomes=outcomes)

    def test_each_kind_of_provider_stop_has_its_code(self):
        usage = "You have reached your specified API usage limits. You will regain access on 2026-12-01 at 00:00 UTC."
        cases = (
            ((session_error("billing_error", CREDIT_TEXT),), "DESIGNER_PROVIDER_CREDIT"),
            ((session_error("billing_error", CREDIT_TEXT, retry="terminal"),), "DESIGNER_PROVIDER_CREDIT"),
            ((session_error("billing_error", usage),), "DESIGNER_PROVIDER_LIMIT"),
            ((session_error("model_rate_limited_error", usage),), "DESIGNER_PROVIDER_LIMIT"),
            ((session_error("model_rate_limited_error", "Rate limited"),), "DESIGNER_PROVIDER_BUSY"),
            ((session_error("model_overloaded_error", "Overloaded"),), "DESIGNER_PROVIDER_BUSY"),
            ((session_error("model_request_failed_error", "authentication_error: invalid x-api-key"),),
             "DESIGNER_NOT_CONFIGURED"),
            ((session_error("unknown_error", CREDIT_TEXT),), "DESIGNER_PROVIDER_CREDIT"),
            # Retried while the credit lasted, then the turn died on it.
            ((session_error("model_overloaded_error", "Overloaded", "retrying", "2026-11-30T15:01:00Z", 1),
              session_error("billing_error", CREDIT_TEXT, "exhausted", "2026-11-30T15:05:10Z", 2)),
             "DESIGNER_PROVIDER_CREDIT"),
        )
        for events, code in cases:
            with self.subTest(code=code, kinds=[e["error"]["type"] for e in events]):
                self.assertEqual(self.failure(*events), code)
        [listing] = [r for r in self.api.sent if r.url.path.endswith("/events")][-1:]
        self.assertEqual((listing.url.params.get("types[]"), listing.url.params.get("order")), ("session.error", "desc"))

    def test_a_turn_that_ended_for_another_reason_is_not_the_providers(self):
        self.assertIsNone(self.failure())                                         # no error at all
        self.assertIsNone(self.failure(session_error("tool_use_limit_reached_error", "limit")))
        self.assertIsNone(self.failure(session_error("mcp_connection_failed_error", CREDIT_TEXT)))
        # A credit error retried away, then the turn died on something else.
        self.assertIsNone(self.failure(
            session_error("billing_error", CREDIT_TEXT, "retrying", "2026-11-30T15:00:00Z", 1),
            session_error("compaction_limit_reached_error", "compacted", "exhausted", "2026-11-30T15:05:00Z", 2)))
        self.assertIsNone(self.failure(session_error("model_request_failed_error", "bad request")))

    def test_the_graders_last_word_counts_only_in_the_providers_own_wording(self):
        out = [{"result": "failed", "iteration": 1, "explanation": CREDIT_TEXT}]
        self.assertEqual(self.failure(outcomes=out), "DESIGNER_PROVIDER_CREDIT")
        out = [{"result": "failed", "iteration": 1, "explanation": "The billing counter design is missing a quota row."}]
        self.assertIsNone(self.failure(outcomes=out), "a brief about billing is not the account's billing")

    def test_an_unreadable_session_is_not_classified(self):
        self.assertIsNone(D.session_failure("sesn_x000000404", self.api.client()))
        self.assertIsNone(D.session_failure("../v1/agents", self.api.client()))

    def test_only_the_operators_codes_raise_the_alert(self):
        import acs_logging
        for code, alerted in (("DESIGNER_PROVIDER_CREDIT", True), ("DESIGNER_PROVIDER_LIMIT", True),
                              ("DESIGNER_NOT_CONFIGURED", True), ("DESIGNER_PROVIDER_BUSY", False)):
            with patch.object(acs_logging.LOG, "error") as log, patch.object(acs_logging, "alert") as alert:
                self.assertEqual(D.operator_alert(code, "session"), alerted)
            self.assertEqual(log.called, alerted, code)
            if alerted:
                self.assertEqual(log.call_args.kwargs, {"error_code": code, "status": None, "method": "session"})
                alert.assert_called_once_with(code)


def at(seconds):
    return "2026-12-03T02:31:%06.3fZ" % seconds if seconds < 60 else \
        "2026-12-03T02:%02d:%06.3fZ" % (31 + int(seconds // 60), seconds % 60)


class Timeline(unittest.TestCase):
    """Owner 2026-12-04: a design took 15 to 30 minutes and more. Where a run's
    time went is read from the session's own events (no model is called): the
    model's requests with their tokens, each tool call, the grader's rounds."""

    SID = "sesn_t000000001"

    def setUp(self):
        s = spent(self.SID, 735)
        s["usage"]["active_seconds"] = 141.0
        s["outcome_evaluations"] = [{"result": "satisfied", "iteration": 0}]
        self.api = FakeAPI(sessions=[s])
        secret = "سطر من وصف المالك لا يخرج"
        self.api.events[self.SID] = [
            {"type": "user.define_outcome", "id": "sevt_u1", "processed_at": at(0)},
            {"type": "span.model_request_start", "id": "sevt_m1", "processed_at": at(1)},
            {"type": "agent.tool_use", "id": "sevt_t1", "name": "write", "processed_at": at(41),
             "input": {"file_path": "/mnt/session/outputs/draw_plans.py", "content": secret + "x" * 475}},
            {"type": "span.model_request_end", "id": "sevt_m1e", "model_request_start_id": "sevt_m1",
             "processed_at": at(41), "model_usage": {"input_tokens": 3000, "output_tokens": 900,
                                                     "cache_read_input_tokens": 0, "cache_creation_input_tokens": 3000}},
            {"type": "agent.tool_result", "id": "sevt_r1", "tool_use_id": "sevt_t1", "processed_at": at(41.5)},
            {"type": "span.model_request_start", "id": "sevt_m2", "processed_at": at(42)},
            {"type": "agent.tool_use", "id": "sevt_t2", "name": "bash", "processed_at": at(50),
             "input": {"command": "cd /mnt/session/outputs\n  &&   python3 draw_plans.py"}},
            {"type": "span.model_request_end", "id": "sevt_m2e", "model_request_start_id": "sevt_m2",
             "processed_at": at(50), "model_usage": {"input_tokens": 200, "output_tokens": 100,
                                                     "cache_read_input_tokens": 6000, "cache_creation_input_tokens": 0}},
            # A result that names no call answers the oldest call still open.
            {"type": "agent.tool_result", "id": "sevt_r2", "processed_at": at(80)},
            {"type": "agent.thread_context_compacted", "id": "sevt_c1", "processed_at": at(80.5)},
            {"type": "span.outcome_evaluation_start", "id": "sevt_g1", "iteration": 0, "processed_at": at(81)},
            {"type": "span.outcome_evaluation_end", "id": "sevt_g1e", "outcome_evaluation_start_id": "sevt_g1",
             "iteration": 0, "result": "satisfied", "explanation": secret, "usage": {"output_tokens": 350},
             "processed_at": at(141)},
            {"type": "session.status_idle", "id": "sevt_i1", "processed_at": at(141)},
        ]

    def test_the_run_is_split_into_model_tools_and_grader(self):
        t = D.timeline(self.SID, self.api.client())
        self.assertEqual((t["wall_seconds"], t["events"], t["cost_cents"], t["active_seconds"]), (141.0, 13, 735, 141.0))
        self.assertEqual(t["model"], {"requests": 2, "seconds": 48.0, "input_tokens": 3200, "output_tokens": 1000,
                                      "cache_read_input_tokens": 6000, "cache_creation_input_tokens": 3000})
        self.assertEqual(t["tools"], {"write": {"calls": 1, "seconds": 0.5, "chars": 534},
                                      "bash": {"calls": 1, "seconds": 30.0, "chars": 52}})
        self.assertEqual((t["tool_seconds"], t["grader_seconds"], t["compactions"]), (30.5, 60.0, 1))
        self.assertEqual(t["grader"], [{"iteration": 0, "result": "satisfied", "seconds": 60.0, "output_tokens": 350}])
        self.assertEqual(t["written"], {"draw_plans.py": {"writes": 1, "edits": 0, "chars": 534}})

    def test_the_steps_are_in_order_and_name_files_and_commands_never_content(self):
        t = D.timeline(self.SID, self.api.client())
        self.assertEqual([(s["t"], s["kind"]) for s in t["steps"]],
                         [(1.0, "model"), (41.0, "tool"), (42.0, "model"), (50.0, "tool"), (80.5, "compacted"),
                          (81.0, "grade")])
        self.assertEqual(t["steps"][1], {"t": 41.0, "kind": "tool", "name": "write", "what": "draw_plans.py",
                                         "chars": 534, "s": 0.5})
        self.assertEqual(t["steps"][3]["what"], "cd /mnt/session/outputs && python3 draw_plans.py")
        self.assertEqual(t["steps"][0], {"t": 1.0, "kind": "model", "s": 40.0, "out": 900, "read": 0, "new": 3000})
        self.assertNotIn("المالك", json.dumps(t, ensure_ascii=False), "what was written and the grader's text stay out")
        self.assertNotIn("steps", D.timeline(self.SID, self.api.client(), steps=False))

    def test_events_are_read_to_the_last_page_and_a_foreign_session_is_refused(self):
        events, pages = self.api.events[self.SID], []

        def handler(request):
            if request.url.path.endswith("/events"):
                page = request.url.params.get("page")
                pages.append(page)
                half = len(events) // 2
                return httpx.Response(200, json={"data": events[half:], "next_page": None} if page else
                                      {"data": events[:half], "next_page": "cursor-2"})
            return self.api(request)
        t = D.timeline(self.SID, D.Client(key=KEY, transport=httpx.MockTransport(handler)))
        self.assertEqual((pages, t["events"], t["model"]["requests"]), ([None, "cursor-2"], 13, 2))
        with self.assertRaises(D.DesignerError) as refused:
            D.timeline(self.SID, self.api.client(), tag=D.PRODUCT_TAG)
        self.assertEqual(refused.exception.code, "DESIGNER_NOT_FOUND")

    def test_a_run_with_no_events_yet_is_empty_not_an_error(self):
        self.api.events[self.SID] = []
        t = D.timeline(self.SID, self.api.client())
        self.assertEqual((t["wall_seconds"], t["model"]["requests"], t["tools"], t["grader"], t["steps"]),
                         (0.0, 0, {}, [], []))


class ConceptOnly(unittest.TestCase):
    """Audit 2026-11-29: the designer's drawings downloaded with no «not for
    construction» notice (1 of 7 DXFs carried one). With the designer open to
    every account, each sheet, DXF block and report carries the stamp, the rubric
    checks it, and the page says it before and after the design."""

    def test_the_prompt_and_rubric_require_the_stamp(self):
        self.assertIn("مكتب هندسي مرخّص", D.STAMP_AR)
        for text in (D.STAMP_AR, D.STAMP_EN):
            self.assertIn(text, D.SYSTEM)
        self.assertIn(D.STAMP_AR, D.RUBRIC)
        self.assertIn("opens with «" + D.STAMP_AR + "»", D.RUBRIC)

    def test_the_page_says_concept_only_on_the_card_the_confirmation_and_the_files(self):
        page = (ROOT / "public" / "app" / "ui" / "connected-workspace.mjs").read_text(encoding="utf-8")
        self.assertIn('<p class="cw-muted cw-designer-concept">النتيجة تصميم مبدئي للدراسة، وليست للتنفيذ أو الترخيص؛ يلزم اعتمادها من مكتب هندسي مرخّص.</p>', page)
        # test_account_trial_workspace.mjs checks both rendered messages and the return path.
        self.assertIn("confirmPaid(designConfirmation(state,BRIEF_TO_PROVIDER),", page)
        self.assertIn("confirmPaid(planUpload.named(source)+' '+designConfirmation(state,BRIEF_TO_PROVIDER,PLAN_TO_PROVIDER),", page)
        self.assertIn("هي تصميم مبدئي للدراسة، وليست للتنفيذ أو الترخيص؛ يلزم اعتمادها من مكتب هندسي مرخّص.</p>", page)


class TheFootprintIsSizedOneWay(unittest.TestCase):
    """Round 5 (2026-12-07): one brief («عمارة سكنية من ٣ أدوار على أرض ٢٠×٢٥ متر، في كل
    دور شقتان، مع درج مركزي وحوش خلفي») came back 16 x 19 m three metres from the
    street, and 16 x 16 m six metres back. The designer is given one rule for the
    footprint, the grader checks it, and the owner reads the failed criterion."""

    @staticmethod
    def flat(text):
        return " ".join(text.split())

    def test_the_prompt_sizes_the_footprint_from_the_plot_and_the_yard_asked(self):
        for kit in (False, True):
            prompt = self.flat(D.system_prompt(kit=kit))
            for words in ("Size the footprint the same way every time.",
                          "When neither the brief nor the owner's drawing states the building's size, it is the "
                          "whole buildable width and the whole depth from the front setback line back to the rear "
                          "yard the brief asks for",
                          "the buildable envelope acs_plot_rules gives (the plot less its front, side and rear "
                          "setbacks, cut from the rear to the coverage ratio)",
                          "keep a rear yard as deep as the rear setback and at least 3 m",
                          "Draw it smaller only when the rooms the brief asks for need less, and then keep the full "
                          "width, stand on the front setback line and shorten the depth from the rear",
                          "Never set the building further back from the street for a ramp",
                          '"footprint": {"width_m", "depth_m", "front_gap_m", "rear_gap_m", "basis"',
                          "«أبعاد المبنى:»"):
                self.assertIn(words, prompt, (kit, words))
            # The rules it sits beside are unchanged: a stated size is clear between the wall faces.
            for words in ("A room size the owner states (in the brief or written on his drawing) is its CLEAR size, "
                          "between the finished inside faces of the walls",
                          "(5.75 x 5.50 clear with wall_t 0.2 is a 5.95 x 5.70 rect)",
                          "Keep every stated size exactly (clear within 0.05 m)"):
                self.assertIn(words, prompt, (kit, words))

    def test_the_rubric_grades_it_as_criterion_13(self):
        rubric = self.flat(D.RUBRIC)
        self.assertIn("13. The footprint is sized by the rule of step 4:", rubric)
        self.assertIn("program.json records \"footprint\" with its basis and reason, and report.md states it in "
                      "a line starting «أبعاد المبنى:»", rubric)
        numbers = [int(n) for n in __import__("re").findall(r"^(\d+)\. ", D.RUBRIC, 8)]
        self.assertEqual(numbers, list(range(1, 15)))
        self.assertIn("\n15. The owner uploaded a plan drawing", D._rubric({"mode": "preserve", "floors": []}))

    def test_a_finding_that_rests_on_a_sentence_is_read_again_before_the_design_is_changed(self):
        """27 Dec 2026: «zero blocking findings» had the designer bend a design to a misread sentence. The rule is
        said once, in the checks' README; step 5 and the grader, who sees the rubric alone, refer to it."""
        for kit in (False, True):
            readme, prompt = self.flat(D.checks_readme(kit)), self.flat(D.system_prompt(kit))
            self.assertIn('One with "ask" rests on a sentence of the brief', readme)
            self.assertIn("change the design only if it is what the owner asks for. If not, say so in checks.json; it "
                          "does not count as blocking.", readme)
            self.assertIn("not to explain away.", readme, "every other blocking finding is a defect")
            self.assertIn('Fix every blocking finding by changing the design (for one with "ask", do as the checks '
                          'README says)', prompt)
            self.assertIn("A finding still blocking after the last round stays", prompt)
        self.assertIn('with zero blocking findings. Re-running them gives the same result. A finding with "ask" does '
                      'not count as blocking, here or in 12, when checks.json says why', self.flat(D.RUBRIC))

    def test_the_owner_reads_criteria_13_to_15_in_arabic(self):
        import acs_designer_workspace as DW
        self.assertEqual(sorted(DW.RUBRIC_AR), list(range(1, 16)), "a label for every criterion")
        for number in (13, 14, 15):
            label = DW.RUBRIC_AR[number]
            self.assertRegex(label, "[\u0600-\u06ff]")
            self.assertNotRegex(label, "[A-Za-z]", "plain Arabic")
        self.assertIn("أبعاد المبنى", DW.RUBRIC_AR[13])
        self.assertIn("منور", DW.RUBRIC_AR[14])
        self.assertIn("مخططك المرفوع", DW.RUBRIC_AR[15])
        said = DW.grader_reasons([{"explanation": "Criterion 13: FAIL - footprint 16x16, set back 6 m\n"
                                                  "14. not met: the light well is not a room\n"
                                                  "15. not met: rooms differ from the drawing\n"
                                                  "12) passes"}])
        self.assertEqual(said, [DW.RUBRIC_AR[13], DW.RUBRIC_AR[14], DW.RUBRIC_AR[15]])


class Resume(unittest.TestCase):
    """Live 2026-11-28: the account's credit ran out and five pilot sessions
    stopped mid-work. A new outcome on the same session keeps its files."""

    def test_an_idle_session_gets_a_continue_outcome_within_its_own_budget(self):
        api = FakeAPI(sessions=[spent("sesn_d000000001", 369)])
        out = D.resume("sesn_d000000001", client=api.client())
        self.assertEqual(out, {"session_id": "sesn_d000000001", "status": "running", "headroom_cents": 431})
        [sent] = api.posted("/v1/sessions/sesn_d000000001/events")
        [event] = sent["events"]
        self.assertEqual(event["type"], "user.define_outcome")
        self.assertIn("Do not start over", event["description"])
        self.assertEqual(event["rubric"]["content"], D.RUBRIC)

    def test_busy_spent_foreign_or_over_the_pilot_total_is_refused(self):
        cases = ((spent("sesn_d000000001", 100, "running"), "DESIGNER_SESSION_BUSY"),
                 (spent("sesn_d000000001", 790), "DESIGNER_SESSION_BUDGET_SPENT"),
                 (dict(spent("sesn_d000000001", 100), metadata={}), "DESIGNER_NOT_FOUND"))
        for session, code in cases:
            api = FakeAPI(sessions=[session])
            with self.assertRaises(D.DesignerError) as refused:
                D.resume("sesn_d000000001", client=api.client())
            self.assertEqual(refused.exception.code, code)
            self.assertEqual(api.posted("/v1/sessions/sesn_d000000001/events"), [])
        api = FakeAPI(sessions=[spent("sesn_d000000001", 100), spent("sesn_d000000002", 3500)])
        with self.assertRaises(D.DesignerError) as refused:   # 3600 spent + 700 headroom > 4000
            D.resume("sesn_d000000001", client=api.client())
        self.assertEqual(refused.exception.code, "DESIGNER_PILOT_CAP_REACHED")


class Checks(unittest.TestCase):
    def test_every_check_module_imports_alone_as_the_sandbox_mounts_it(self):
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            for name, data in D.check_bundle():
                (Path(tmp) / name).write_bytes(data)
            names = [n[:-3] for n in D.CHECK_FILES]
            code = "import sys; sys.path.insert(0, %r); import %s" % (tmp, ", ".join(names))
            run = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, cwd=tmp)
            self.assertEqual(run.returncode, 0, run.stderr[-800:])

    # Every check CHECKS_README names, as a program the sandbox and the server both run.
    RUN_CHECKS = """
import importlib, json, sys
sys.path.insert(0, sys.argv[1])
said = {}
for name, plan in json.load(open(sys.argv[2], encoding="utf-8")).items():
    for module, function, *more in json.loads(sys.argv[3]):
        key = "%s: %s.%s" % (name, module, function)
        try:
            found = getattr(importlib.import_module(module), function)(plan, *more)
            rows = [f for part in found for f in (part if isinstance(part, list) else [part])]
            said[key] = sorted("%s %s" % (f.get("code"), f.get("message") or f.get("ar")) if isinstance(f, dict) else str(f)
                               for f in rows)
        except Exception as error:
            said[key] = "%s: %s" % (type(error).__name__, error)
print(json.dumps(said))
"""

    def test_every_check_the_readme_names_runs_in_the_sandbox_and_says_what_the_server_says(self):
        """Audit of 25 Dec 2026: the README told the designer to run its building's own pack, and in the
        sandbox all six raised «No module named acs_room_dimensions» on every plan."""
        import subprocess
        import tempfile
        import facts_buildings
        import test_healthcare_program
        import typology_fixtures as F
        calls = [["acs_typology_" + name, "check", {}] for name in ("office", "retail", "school", "mosque", "hotel")] + [
            ["acs_healthcare_program", "check", "clinic"], ["warehouse_planning", "check"],
            ["warehouse_planning", "blocking_findings", "", []], ["acs_validate", "validate_building"],
            ["acs_validate", "review_building"], ["acs_residential_access", "issues_as_drawn"], ["acs_residential_access", "issues"],
            ["acs_residential_access", "detail_issues"], ["acs_dwelling_zoning", "check", ""], ["acs_life_safety", "check"],
            ["acs_core_align", "mismatches"], ["acs_plan_integrity", "interior_voids"]]
        for line in D.CHECKS_README.splitlines():
            cells = [cell.strip() for cell in line.split("|")]
            if len(cells) > 4 and "check(b" in cells[4]:
                self.assertIn([cells[2], "check"], [call[:2] for call in calls])
        plans = {"office": F.office(), "retail": F.mixed_use(), "school": F.school(), "mosque": F.mosque(), "hotel": F.hotel(),
                 "clinic": test_healthcare_program.clinic(), "warehouse": facts_buildings.warehouse(), "home": facts_buildings.home()}
        for name in list(plans):                           # and with thicker walls, so that sizes have something to say
            plans[name + " in thick walls"] = dict(copy.deepcopy(plans[name]), wall_t=0.45)
        with tempfile.TemporaryDirectory() as tmp:
            box = Path(tmp) / "checks"
            box.mkdir()
            for name, data in D.check_bundle():
                (box / name).write_bytes(data)
            (Path(tmp) / "plans.json").write_text(json.dumps(plans, ensure_ascii=False), encoding="utf-8")

            def run(folder):
                done = subprocess.run([sys.executable, "-I", "-c", self.RUN_CHECKS, str(folder), str(Path(tmp) / "plans.json"),
                                       json.dumps(calls)], capture_output=True, text=True, cwd=tmp)
                self.assertEqual(done.returncode, 0, done.stderr[-800:])
                return json.loads(done.stdout)
            sandbox, server = run(box), run(ROOT)
        self.assertEqual(len(server), len(plans) * len(calls))
        for key, said in server.items():
            with self.subTest(check=key):
                self.assertNotIsInstance(said, str, said)
                self.assertEqual(sandbox[key], said)

    def test_the_sandbox_counts_the_stalls_a_plan_draws_as_the_server_does(self):
        """Live re-test 2026-12-08 («بدون-قبو-2»): acs_plot_rules counted no drawn stall in
        the sandbox, because acs_brief_check was not mounted, and the designer reported a
        shortfall of 9 stalls for a plan that draws 6, with a note on the missing module."""
        import subprocess
        import tempfile
        import acs_plot_rules
        model = {"levels": [{"index": 0, "template": "level_0"}], "floors": {"level_0": {"rooms": [
            {"id": "level_0_parking", "name": "مواقف السيارات", "role": "parking", "rect": [0, 0, 10, 5.5]}]}},
            "site": {"features": [{"kind": "parking", "name": "مواقف خارجية", "rect": [12, 0, 6, 5.5],
                                   "stalls": [[12, 0, 3, 5.5], [15, 0, 3, 5.5]]}]}}
        server = acs_plot_rules._drawn_stalls(model)
        self.assertGreaterEqual(server, 5)
        with tempfile.TemporaryDirectory() as tmp:
            for name, data in D.check_bundle():
                (Path(tmp) / name).write_bytes(data)
            code = ("import sys, json; sys.path.insert(0, %r); import acs_plot_rules; "
                    "print(acs_plot_rules._drawn_stalls(json.loads(sys.argv[1])))" % tmp)
            run = subprocess.run([sys.executable, "-I", "-c", code, json.dumps(model)],
                                 capture_output=True, text=True, cwd=tmp)
            self.assertEqual(run.returncode, 0, run.stderr[-800:])
            self.assertEqual(int(run.stdout.strip()), server)

    def test_the_sandbox_reads_the_same_rules_as_the_task(self):
        import subprocess
        import tempfile
        import acs_design_rules
        briefs = ["فيلا من دورين", "مبنى مكاتب من أربعة أدوار", "مدرسة من دورين فيها 12 فصل", "مستودع"]
        with tempfile.TemporaryDirectory() as tmp:
            for name, data in D.check_bundle():
                (Path(tmp) / name).write_bytes(data)
            code = ("import json, sys; sys.path.insert(0, %r); import acs_design_rules as R; "
                    "print(json.dumps([R.text(brief) for brief in json.loads(sys.argv[1])]))" % tmp)
            run = subprocess.run([sys.executable, "-I", "-c", code, json.dumps(briefs)],
                                 capture_output=True, text=True, cwd=tmp)
            self.assertEqual(run.returncode, 0, run.stderr[-800:])
            self.assertEqual(json.loads(run.stdout), [acs_design_rules.text(brief) for brief in briefs])

    def test_the_readme_names_every_module_and_the_prompt_every_output(self):
        for name in D.CHECK_FILES:
            self.assertIn(name[:-3], D.CHECKS_README)
        for out in ("program.json", "building.json", "checks.json", "plans.dxf", "plans.pdf", "model.glb",
                    "report.md", "renders/"):
            self.assertIn(out, D.SYSTEM)
            self.assertIn(out, D.RUBRIC)


class TheLightWellIsARoom(unittest.TestCase):
    """Live 2026-12-07 (three storeys, two flats a floor): the designer's 2 x 3.8 m light
    well, onto which both flats' kitchens and en-suites open their only windows, was in
    its model and its report but not in building.json, and the owner could not approve
    the design for two «فراغ داخل المبنى لا تغطيه أي غرفة» findings."""
    FIXTURE = ROOT / "tests" / "remediation" / "fixtures" / "designer" / "light_well_flats.building"
    WELL = [9.0, 11.7, 2.0, 3.8]

    def building(self, named):
        building = json.loads(self.FIXTURE.read_text(encoding="utf-8"))
        if named:
            for template, floor in building["floors"].items():
                floor["rooms"].append({"id": template + "_light_well", "name": "منور", "role": "courtyard",
                                       "rect": list(self.WELL), "doors": [], "windows": []})
        return building

    def test_the_designer_is_told_to_name_it_and_checks_for_floor_no_room_covers(self):
        for words in ("A court or light\n   well inside the footprint («فناء», «منور»)", '"role": "courtyard"',
                      "acs_plan_integrity.interior_voids"):
            self.assertIn(words, D.SYSTEM)
        self.assertIn("14. No floor inside the building is left out of building.json", D.RUBRIC)
        self.assertIn("acs_plan_integrity.interior_voids(building) returns no finding", D.RUBRIC)
        self.assertIn("| acs_plan_integrity | module docstring | interior_voids(b)", D.CHECKS_README)
        for name in ("acs_plan_integrity.py", "acs_geometry_contract.py", "acs_storey_names.py"):
            self.assertIn(name, D.CHECK_FILES)

    def test_the_sandbox_check_finds_the_unnamed_light_well_and_passes_the_named_one(self):
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            for name, data in D.check_bundle():
                (Path(tmp) / name).write_bytes(data)
            for named, count in ((False, 2), (True, 0)):
                (Path(tmp) / "building.json").write_text(json.dumps(self.building(named), ensure_ascii=False),
                                                         encoding="utf-8")
                code = ("import json, sys; sys.path.insert(0, %r); import acs_plan_integrity as I; "
                        "print(json.dumps(I.interior_voids(json.load(open(%r, encoding='utf-8')))))"
                        % (tmp, str(Path(tmp) / "building.json")))
                run = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, cwd=tmp)
                self.assertEqual(run.returncode, 0, run.stderr[-800:])
                found = json.loads(run.stdout)
                with self.subTest(named=named):
                    self.assertEqual(len(found), count, found)
                    if count:
                        self.assertIn("لا تغطيه أي غرفة", found[0]["message"])

    def test_the_approved_3d_leaves_it_open_above_the_ground_storey(self):
        """Unnamed, the light well was a hole in every slab; named «منور» it stays one
        above the ground storey and in the roof (acs_storey_geometry.plate and open_to_sky,
        twins in core/storey-geometry.mjs): the plates end at the faces of its walls."""
        import tempfile
        import acs_compiler as C
        from acs_roof import with_default_roof
        x0, z0, w, d = self.WELL
        half = self.building(True)["wall_t"] / 2
        x0, z0, w, d = x0 + half, z0 + half, w - 2 * half, d - 2 * half
        original = C.Builder.add_box

        def slabs_over(building):
            seen = set()

            def spy(bld, cx, cy, cz, ex, ey, ez, mat, name, *a, **k):
                if (name.startswith("FLOOR|") and "|slab|" in name and cx - ex / 2 < x0 + w - 1e-6
                        and cx + ex / 2 > x0 + 1e-6 and cz - ez / 2 < z0 + d - 1e-6 and cz + ez / 2 > z0 + 1e-6):
                    seen.add(name.split("|")[1])
                return original(bld, cx, cy, cz, ex, ey, ez, mat, name, *a, **k)
            model, _, error = with_default_roof(D.normalise_building(building))
            self.assertIsNone(error)
            self.assertEqual([lv["index"] for lv in model["levels"] if lv.get("kind") == "roof"], [3])
            with patch.object(C.Builder, "add_box", spy), tempfile.TemporaryDirectory() as tmp:
                C.compile_building(model, os.path.join(tmp, "m.gltf"))
            return sorted(seen)
        self.assertEqual(slabs_over(self.building(False)), [])
        self.assertEqual(slabs_over(self.building(True)), ["F0"], "its ground-storey floor only, no roof over it")

    def test_the_review_holds_a_named_light_well_as_open_to_the_sky(self):
        from acs_plan_bridge import existing_geometry_verifier
        from acs_plan_review import PlanWorkspace
        brief = ("عمارة سكنية من ٣ أدوار إجمالًا: الأرضي والأول والثاني، بدون قبو، على أرض ٢٠×٢٥ متر، "
                 "في كل دور شقتان، مع درج مركزي وحوش خلفي.")
        # FE-1 (2026-12-08): the stair room's door (east side, 0.4-1.4 m from its south
        # wall) reaches 0.38 m past the first riser ACS draws at 1.02 m: on the ground
        # and first floors that holds the fixture too, named well or not.
        stair = ["STAIR_DOOR_ON_FLIGHT"] * 2
        for named, codes in ((False, ["PLAN_INTERIOR_VOID"] * 2 + stair), (True, stair)):
            ws = PlanWorkspace(existing_geometry_verifier)
            building = D.normalise_building(self.building(named))
            revision = ws.propose(building, brief=brief, requirements=D.requirements_for(building, [], brief),
                                  expected_head=None, note="V1")
            issues = ws.review(revision.id).get("issues", [])
            with self.subTest(named=named):
                # no door asked of it, the kitchens' and en-suites' windows onto it on a facade,
                # no path to it from the stair
                self.assertEqual([i["code"] for i in issues if i.get("severity") != "advisory"], codes,
                                 [i.get("message") for i in issues])

    def test_the_free_door_step_leaves_the_named_design_nothing_to_block(self):
        """FE-1 follow-up: the designer's own loop never sees the stair door rule (its
        sandbox runs acs_life_safety.check, the grader its rubric), so it spends no paid
        turn on it; the review's free «انقل باب الدرج إلى البسطة» clears it after import."""
        from acs_plan_bridge import existing_geometry_verifier
        from acs_plan_review import PlanWorkspace
        from acs_residential_generation import land_stair_doors
        self.assertNotIn("stair_review", D.SYSTEM + D.RUBRIC)
        brief = ("عمارة سكنية من ٣ أدوار إجمالًا: الأرضي والأول والثاني، بدون قبو، على أرض ٢٠×٢٥ متر، "
                 "في كل دور شقتان، مع درج مركزي وحوش خلفي.")
        building = D.normalise_building(self.building(True))
        requirements = D.requirements_for(building, [], brief)
        moved, notes = land_stair_doors(building, requirements, brief, disclose=False)
        self.assertEqual(len(notes), 2, notes)
        ws = PlanWorkspace(existing_geometry_verifier)
        revision = ws.propose(moved, brief=brief, requirements=requirements, expected_head=None, note="V2")
        issues = ws.review(revision.id).get("issues", [])
        self.assertEqual([i["code"] for i in issues if i.get("severity") != "advisory"], [],
                         [i.get("message") for i in issues])


class Routes(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient
        import acs_understand_api as API
        self.http = TestClient(API.app)

    def test_every_route_is_absent_without_a_configured_and_presented_token(self):
        token = "t" * 40
        cases = ({}, {"ACS_DESIGNER_ADMIN_TOKEN": "short"}, {"ACS_DESIGNER_ADMIN_TOKEN": token})
        for env in cases:
            with patch.dict(os.environ, env, clear=False):
                if "ACS_DESIGNER_ADMIN_TOKEN" not in env:
                    os.environ.pop("ACS_DESIGNER_ADMIN_TOKEN", None)
                headers = {"X-ACS-Admin-Token": "wrong"} if env.get("ACS_DESIGNER_ADMIN_TOKEN") == token else {}
                self.assertEqual(self.http.get("/admin/designer/sessions/sesn_b000000001", headers=headers).status_code, 404)
                self.assertEqual(self.http.post("/admin/designer/sessions", json={"brief": "فيلا"},
                                                headers=headers).status_code, 404)

    def test_a_presented_token_reaches_the_designer(self):
        token = "t" * 40
        with patch.dict(os.environ, {"ACS_DESIGNER_ADMIN_TOKEN": token}), \
                patch.object(D, "status", lambda sid, tag: {"session_id": sid, "status": "idle", "tag": tag}), \
                patch.object(D, "start", side_effect=D.DesignerError("DESIGNER_PILOT_CAP_REACHED", 409)):
            ok = self.http.get("/admin/designer/sessions/sesn_b000000001", headers={"X-ACS-Admin-Token": token})
            self.assertEqual(ok.json(), {"session_id": "sesn_b000000001", "status": "idle", "tag": D.PILOT_TAG})
            # A workspace design is read with its own tag, for support; any other tag is not found.
            ok = self.http.get("/admin/designer/sessions/sesn_b000000001?tag=designer", headers={"X-ACS-Admin-Token": token})
            self.assertEqual(ok.json()["tag"], D.PRODUCT_TAG)
            for path in ("/admin/designer/sessions/sesn_b000000001?tag=other",
                         "/admin/designer/sessions/sesn_b000000001/timeline?tag=other",
                         "/admin/designer/sessions/sesn_b000000001/files?tag=other",
                         "/admin/designer/sessions/sesn_b000000001/files/file_abc0000001?tag=other"):
                self.assertEqual(self.http.get(path, headers={"X-ACS-Admin-Token": token}).status_code, 404, path)
            self.assertEqual(self.http.get("/admin/designer/sessions/sesn_b000000001?tag=designer").status_code, 404,
                             "no token, no answer, whatever the tag")
            with patch.object(D, "timeline", lambda sid, tag, steps: {"session_id": sid, "tag": tag, "steps": steps}):
                read = self.http.get("/admin/designer/sessions/sesn_b000000001/timeline?tag=designer&steps=false",
                                     headers={"X-ACS-Admin-Token": token})
                self.assertEqual(read.json(), {"session_id": "sesn_b000000001", "tag": D.PRODUCT_TAG, "steps": False})
                self.assertEqual(self.http.get("/admin/designer/sessions/sesn_b000000001/timeline").status_code, 404)
            refused = self.http.post("/admin/designer/sessions", json={"brief": "فيلا"},
                                     headers={"X-ACS-Admin-Token": token})
            self.assertEqual((refused.status_code, refused.json()), (409, {"error": {"code": "DESIGNER_PILOT_CAP_REACHED"}}))


if __name__ == "__main__":
    unittest.main(verbosity=2)
