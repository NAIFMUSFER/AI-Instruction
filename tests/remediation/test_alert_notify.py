"""Owner 2026-12-09 «وين يجيني التنبيه»: an AI credit that runs out, or the designer's
daily cap, reaches the owner at once (acs_alert_notify), not when GitHub gets to
the scheduled uptime workflow (about twice a day). Loopback only. GitHub is a stand-in.
"""
from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import unittest
import urllib.error
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import acs_alert_notify as N  # noqa: E402
import acs_logging as LOGGING  # noqa: E402

TOKEN = "github_pat_" + "x" * 40      # not a real token's value
ON = {N.TOKEN_ENV: TOKEN}


class Reply:
    def __init__(self, status, doc):
        self.status, self._raw = status, json.dumps(doc).encode()

    def read(self, n=-1):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class GitHub:
    """Answers like the REST API; records what was asked."""

    def __init__(self, open_issue=None, fail=None):
        self.calls, self.open_issue, self.fail = [], open_issue, fail

    def __call__(self, request, timeout=None):
        body = json.loads(request.data.decode()) if request.data else None
        self.calls.append({"method": request.get_method(), "url": request.full_url, "body": body,
                           "auth": request.get_header("Authorization")})
        if self.fail:
            raise urllib.error.HTTPError(request.full_url, self.fail, "x", {}, io.BytesIO(b"{}"))
        if request.get_method() == "GET":
            return Reply(200, [self.open_issue] if self.open_issue else [])
        if request.full_url.endswith("/comments"):
            return Reply(201, {"id": 1})
        return Reply(201, {"number": 7, "html_url": "https://github.com/NAIFMUSFER/AI-Instruction/issues/7"})


class Notify(unittest.TestCase):
    def setUp(self):
        N.reset()
        self.addCleanup(N.reset)

    def test_without_the_token_nothing_is_sent(self):
        with patch.dict(os.environ, {N.TOKEN_ENV: ""}):
            hub = GitHub()
            self.assertFalse(N.configured())
            self.assertFalse(N.notify("DESIGNER_PROVIDER_CREDIT", background=False, opener=hub))
            self.assertEqual(N.send_test(opener=hub), (None, "ALERT_NOTICE_OFF"))
            self.assertEqual(hub.calls, [])
            self.assertFalse(N.status()["configured"])

    def test_a_credit_alert_opens_the_issue_the_owner_is_mailed(self):
        hub = GitHub()
        with patch.dict(os.environ, ON):
            self.assertTrue(N.notify("DESIGNER_PROVIDER_CREDIT", background=False, opener=hub))
        get, post = hub.calls
        self.assertEqual(get["method"], "GET")
        self.assertIn("/repos/NAIFMUSFER/AI-Instruction/issues?labels=acs-alert&state=open", get["url"])
        self.assertEqual((post["method"], post["url"]), ("POST", "https://api.github.com/repos/NAIFMUSFER/AI-Instruction/issues"))
        self.assertEqual(post["body"]["labels"], ["acs-alert"])
        self.assertTrue(post["body"]["title"].startswith("تنبيه تشغيل ACS: "))
        self.assertIn("بتوقيت السعودية", post["body"]["title"])
        self.assertIn("نفد رصيد Anthropic", post["body"]["body"])
        self.assertIn("DESIGNER_PROVIDER_CREDIT", post["body"]["body"])
        self.assertEqual(post["auth"], "Bearer " + TOKEN)
        self.assertNotIn(TOKEN, json.dumps(post["body"], ensure_ascii=False), "the token is never in the message")
        self.assertEqual(N.status()["state"], "sent")

    def test_an_open_alert_issue_gets_a_comment_not_a_second_issue(self):
        hub = GitHub(open_issue={"number": 5, "html_url": "https://github.com/NAIFMUSFER/AI-Instruction/issues/5"})
        with patch.dict(os.environ, ON):
            N.notify("DESIGNER_DAILY_CAP_REACHED", background=False, opener=hub)
        self.assertEqual([c["method"] for c in hub.calls], ["GET", "POST"])
        self.assertTrue(hub.calls[1]["url"].endswith("/issues/5/comments"))
        self.assertIn("السقف اليومي", hub.calls[1]["body"]["body"])

    def test_one_message_per_code_every_six_hours(self):
        hub = GitHub()
        with patch.dict(os.environ, ON):
            self.assertTrue(N.notify("ACS_UPSTREAM_BILLING", now=1000.0, background=False, opener=hub))
            self.assertFalse(N.notify("ACS_UPSTREAM_BILLING", now=1000.0 + 3600, background=False, opener=hub))
            self.assertTrue(N.notify("PHOTOREAL_PROVIDER_CREDIT", now=1000.0 + 3600, background=False, opener=hub),
                            "another code is its own message")
            self.assertTrue(N.notify("ACS_UPSTREAM_BILLING", now=1000.0 + N.NOTIFY_EVERY_S, background=False, opener=hub))
        self.assertEqual(sum(1 for c in hub.calls if c["method"] == "POST"), 3)

    def test_a_busy_or_slow_provider_is_not_sent(self):
        hub = GitHub()
        with patch.dict(os.environ, ON):
            for code in ("PHOTOREAL_PROVIDER_BUSY", "PHOTOREAL_TIMEOUT", "DESIGNER_PROVIDER_BUSY", "ANY_OTHER"):
                self.assertFalse(N.notify(code, background=False, opener=hub), code)
        self.assertEqual(hub.calls, [])

    def test_a_refused_token_is_kept_for_the_admin_page_and_never_raised(self):
        hub = GitHub(fail=403)
        with patch.dict(os.environ, ON), patch.object(LOGGING.LOG, "_stream", io.StringIO()) as log:
            self.assertTrue(N.notify("DESIGNER_PROVIDER_LIMIT", background=False, opener=hub))
            self.assertEqual(N.send_test(opener=hub), (None, "GITHUB_403"))
            status = N.status()
        self.assertEqual((status["state"], status["error"], status["configured"]), ("failed", "GITHUB_403", True))
        self.assertIn("alert_notice_failed", log.getvalue())
        self.assertNotIn(TOKEN, log.getvalue())

    def test_the_admin_test_alert_returns_the_issue_link(self):
        hub = GitHub()
        with patch.dict(os.environ, ON):
            link, error = N.send_test(opener=hub)
        self.assertEqual((link, error), ("https://github.com/NAIFMUSFER/AI-Instruction/issues/7", None))
        self.assertIn("تنبيه تجربة", hub.calls[1]["body"]["body"])

    def test_a_malformed_token_or_repository_counts_as_off(self):
        for env in ({N.TOKEN_ENV: "short"}, {N.TOKEN_ENV: "has space " + "x" * 30},
                    {N.TOKEN_ENV: TOKEN, N.REPO_ENV: "not a repo"}):
            with self.subTest(env=list(env)), patch.dict(os.environ, env):
                self.assertFalse(N.configured())

    def test_the_message_names_saudi_time(self):
        title, body = N.message("DESIGNER_PROVIDER_CREDIT", datetime(2026, 12, 9, 21, 30, tzinfo=timezone.utc))
        self.assertIn("2026-12-10 00:30 بتوقيت السعودية", title)
        self.assertIn("الرمز: DESIGNER_PROVIDER_CREDIT", body)


class RaisedAtOnce(unittest.TestCase):
    def setUp(self):
        LOGGING._ALERTS.clear()
        N.reset()
        self.addCleanup(LOGGING._ALERTS.clear)

    def test_every_alert_goes_to_the_notifier(self):
        with patch.object(N, "notify") as notify:
            LOGGING.alert("DESIGNER_PROVIDER_CREDIT")
        notify.assert_called_once_with("DESIGNER_PROVIDER_CREDIT")
        with patch.object(N, "notify", side_effect=RuntimeError("down")):
            LOGGING.alert("ACS_UPSTREAM_BILLING")             # a notifier fault never loses the alert
        self.assertEqual([a["code"] for a in LOGGING.recent_alerts()], ["ACS_UPSTREAM_BILLING", "DESIGNER_PROVIDER_CREDIT"])

    def test_health_keeps_an_alert_a_day_for_a_schedule_that_runs_twice_a_day(self):
        LOGGING.alert("DESIGNER_PROVIDER_CREDIT", now=1000.0)
        self.assertEqual(LOGGING.recent_alerts(now=1000.0 + 11 * 3600), [{"code": "DESIGNER_PROVIDER_CREDIT", "minutes_ago": 660}])
        self.assertEqual(LOGGING.recent_alerts(now=1000.0 + 24 * 3600 + 1), [])

    def test_the_designers_daily_cap_raises_an_alert_and_the_pilot_does_not(self):
        import httpx
        import acs_agent_designer as D
        spent = {"data": [{"id": "sesn_a000000001", "metadata": {"acs": D.PRODUCT_TAG, "actor": "x"},
                           "created_at": "2026-12-09T10:00:00Z", "status": "running",
                           "usage": {"list_cost": {"amount": "0"}}, "budget": {"max_list_cost": {"amount": "9900"}}}],
                 "next_page": None}

        def handler(request):
            if request.method == "GET":
                return httpx.Response(200, json=spent)
            raise AssertionError("no session is opened past the cap")
        client = D.Client(key="k" * 40, transport=httpx.MockTransport(handler))
        with patch.object(N, "notify") as notify:
            with self.assertRaises(D.DesignerError) as refused:
                D.start("فيلا", client=client, tag=D.PRODUCT_TAG, since="2026-12-09T00:00:00", cap_cents=10000)
        self.assertEqual(refused.exception.code, "DESIGNER_DAILY_CAP_REACHED")
        self.assertEqual([a["code"] for a in LOGGING.recent_alerts()], ["DESIGNER_DAILY_CAP_REACHED"])
        notify.assert_called_once_with("DESIGNER_DAILY_CAP_REACHED")
        LOGGING._ALERTS.clear()
        spent["data"][0]["metadata"]["acs"] = D.PILOT_TAG
        with self.assertRaises(D.DesignerError):
            D.start("فيلا", client=client, tag=D.PILOT_TAG, since="2026-12-09T00:00:00", cap_cents=10000)
        self.assertEqual(LOGGING.recent_alerts(), [], "the admin pilot's own cap is no alert")


@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("jq") and shutil.which("curl"),
                     "the alert probe runs on Ubuntu with curl and jq")
class PublicProbe(unittest.TestCase):
    """Run the workflow's actual probe against a loopback site. No GitHub token or issue step."""

    def probe(self, overrides):
        defaults = {
            "/": (200, (ROOT / "public/index.html").read_text(encoding="utf-8")),
            "/ready/auth": (200, '{"ok":true,"ready":true}'),
            "/health": (200, '{"ok":true,"alerts":[]}'),
        }
        defaults["/?signin=1"] = defaults["/"]
        calls = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                calls.append(self.path)
                replies = overrides.get(self.path)
                status, data = replies.pop(0) if replies else defaults[self.path]
                self.send_response(status)
                self.send_header("Content-Type", "text/html; charset=utf-8" if self.path.startswith("/?") or
                                 self.path == "/" else "application/json")
                self.send_header("Set-Cookie", "session=PRIVATE")
                self.send_header("X-NF-Request-ID", "A" * 26)
                self.send_header("CF-Ray", "PRIVATE@invalid")
                self.send_header("Age", "17")
                self.send_header("Retry-After", "20")
                self.end_headers()
                self.wfile.write(data.encode())

        yaml = (ROOT / ".github/workflows/uptime-alert.yml").read_text(encoding="utf-8")
        probe = yaml.split("id: probe", 1)[1].split("run: |", 1)[1].split("\n      - name:", 1)[0]
        with HTTPServer(("127.0.0.1", 0), Handler) as server, tempfile.TemporaryDirectory() as tmp:
            url = "http://127.0.0.1:" + str(server.server_port)
            out = Path(tmp, "output")
            env = dict(PATH=os.environ["PATH"], SITE=url, API=url, GITHUB_OUTPUT=str(out), HOME=tmp)
            thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
            thread.start()
            try:
                result = subprocess.run(["bash", "-ec", "sleep() { :; }\n" + textwrap.dedent(probe)],
                                        env=env, capture_output=True, text=True, timeout=20, check=True)
            finally:
                server.shutdown()
                thread.join()
            output = out.read_text(encoding="utf-8")
            self.assertNotIn("PRIVATE", output + result.stdout + result.stderr)
            self.assertEqual(len(output.splitlines()), 1)
            return calls, output.strip(), result.stdout

    def test_transient_503_preserves_diagnostics_and_recovers_without_paging(self):
        calls, output, log = self.probe({"/?signin=1": [(503, "PRIVATE")]})
        self.assertEqual(calls, ["/health", "/", "/?signin=1", "/?signin=1", "/ready/auth"])
        self.assertEqual(output, "problem=")
        self.assertIn("/?signin=1 HTTP 503 x-nf-request-id=" + "A" * 26, log)
        self.assertIn("age=17 retry-after=20", log)

    def test_persistent_503_and_bad_200_responses_preserve_operator_alerts(self):
        calls, output, _ = self.probe({
            "/health": [(200, '{"ok":true,"alerts":[{"code":"PHOTOREAL_TIMEOUT","minutes_ago":6}]}')],
            "/": [(200, "<html>PRIVATE</html>")] * 2,
            "/?signin=1": [(503, "PRIVATE")] * 2,
            "/ready/auth": [(200, '{"ok":true,"ready":false}')] * 2,
        })
        self.assertEqual(len(calls), 7)
        self.assertIn("PHOTOREAL_TIMEOUT (قبل 6", output)
        self.assertIn("/ HTTP 200 invalid-html", output)
        self.assertIn("/?signin=1 HTTP 503", output)
        self.assertIn("/ready/auth HTTP 200 invalid-auth", output)

    def test_missing_form_and_bad_health_payload_do_not_clear_an_alert(self):
        calls, output, _ = self.probe({
            "/health": [(200, '{"ok":true,"alerts":[{"code":"PRIVATE@invalid","minutes_ago":1}]}')] * 3,
            "/?signin=1": [(200, '<section id="guestIntro">')] * 2,
        })
        self.assertEqual(calls.count("/health"), 3)
        self.assertIn("/health HTTP 200 invalid-health", output)
        self.assertIn("/?signin=1 HTTP 200 invalid-html", output)


@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("bash"), "GNU date on Ubuntu")
class ScheduleInterval(unittest.TestCase):
    def run_step(self, value, status=0):
        workflow = (ROOT / ".github/workflows/uptime-alert.yml").read_text(encoding="utf-8")
        script = workflow.split("id: cadence", 1)[1].split("run: |", 1)[1].split("\n      - name:", 1)[0]
        with tempfile.TemporaryDirectory() as tmp:
            gh = Path(tmp, "gh")
            gh.write_text('#!/bin/bash\nprintf "%s" "$*" > request\nprintf "%s" "$STAMP"\nexit "$RC"\n')
            gh.chmod(0o700)
            summary = Path(tmp, "summary")
            result = subprocess.run(["bash", "-ec", textwrap.dedent(script)], cwd=tmp, check=True,
                                    capture_output=True, text=True, timeout=20,
                                    env=dict(PATH=tmp + ":" + os.environ["PATH"], HOME=tmp, STAMP=value,
                                             RC=str(status), GH_REPO="o/r", GITHUB_STEP_SUMMARY=str(summary)))
            self.assertIn("?event=schedule&status=success&per_page=1", Path(tmp, "request").read_text())
            return result.stdout + result.stderr + summary.read_text()

    def test_measure_a_gap_without_opening_an_outage_issue(self):
        for minutes in (10, 30, 270):
            stamp = datetime.fromtimestamp(time.time() - minutes * 60, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            result = self.run_step(stamp)
            self.assertIn(str(minutes) + " minutes", result)
            self.assertEqual("::warning::Monitoring gap" in result, minutes >= 30)

    def test_unavailable_history_is_unknown_and_does_not_leak_a_response(self):
        for value, status in (("", 0), ("PRIVATE\n::error::PRIVATE", 0),
                              ("2026-99-99T00:00:00Z", 0), ("2026-12-01T00:00:00Z", 1)):
            result = self.run_step(value, status)
            self.assertIn("::warning::Scheduled check interval unknown", result)
            self.assertNotIn("PRIVATE", result)


@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("bash"), "GNU date on Ubuntu")
class IssueStep(unittest.TestCase):
    """The workflow's own issue step with a stand-in ``gh``: an open issue does not silence what lasts."""

    def step(self, problem, open_issue="", updated_h=0.0):
        yaml = (ROOT / ".github/workflows/uptime-alert.yml").read_text(encoding="utf-8")
        script = textwrap.dedent(yaml.split("name: Open or close the alert issue", 1)[1].split("run: |\n", 1)[1])
        updated = datetime.fromtimestamp(time.time() - updated_h * 3600, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        fake = """gh() { case "$1 $2" in
          "issue list") echo "%s";; "issue view") echo "%s";;
          "issue create"|"issue comment"|"issue close") printf '%%s\\n' "DID $2 $*";; esac; }
        """ % (open_issue, updated)
        done = subprocess.run(["bash", "-ec", textwrap.dedent(fake) + script], capture_output=True, text=True, timeout=20,
                              check=True, env=dict(PATH=os.environ["PATH"], PROBLEM=problem, GH_REPO="o/r",
                                                   GITHUB_SERVER_URL="https://github.com", GITHUB_RUN_ID="1"))
        return [line.split()[1] for line in done.stdout.splitlines() if line.startswith("DID ")], done.stdout

    def test_a_problem_that_lasts_is_said_again_every_six_hours(self):
        self.assertEqual(self.step("عطل")[0], ["create"])
        self.assertEqual(self.step("عطل", "7", 1)[0], [], "said an hour ago")
        did, out = self.step("عطل", "7", 6.5)
        self.assertEqual(did, ["comment"])
        self.assertIn("ما زال يحتاج تدخلك", out)
        self.assertEqual(self.step("", "7", 9)[0], ["close"])
        self.assertEqual(self.step("")[0], [])


class RefusedKey(unittest.TestCase):
    """D4-26: a key or model the provider refuses stops every quick generation and written edit."""

    def test_a_refused_key_or_model_alerts_the_owner_and_a_busy_provider_does_not(self):
        import acs_api_errors as E

        class Refusal(Exception):
            def __init__(self, status):
                super().__init__("refused")
                self.status_code = status

        for status, code in ((401, "ACS_UPSTREAM_AUTH"), (403, "ACS_UPSTREAM_PERMISSION"),
                             (404, "ACS_UPSTREAM_MODEL_REJECTED")):
            LOGGING._ALERTS.clear()
            with patch.object(N, "notify") as notify:
                self.assertEqual(E.classify_upstream(Refusal(status)).code, code)
            notify.assert_called_once_with(code)
            self.assertIn(code, N.NOTIFY_CODES)
        LOGGING._ALERTS.clear()
        with patch.object(N, "notify") as notify:
            E.classify_upstream(Refusal(529))
        notify.assert_not_called()

    def test_every_operator_code_has_words_for_the_owner(self):
        import acs_api_errors as E
        import acs_admin as A
        self.assertLessEqual(E.OPERATOR_ALERT_CODES, N.NOTIFY_CODES)
        self.assertLessEqual(E.OPERATOR_ALERT_CODES, set(A.ALERT_LABELS), "the admin page names it in Arabic")


class Surfaces(unittest.TestCase):
    def test_the_workflow_explains_the_new_codes_and_the_day_window(self):
        workflow = (ROOT / ".github" / "workflows" / "uptime-alert.yml").read_text(encoding="utf-8")
        for needle in ("DESIGNER_DAILY_CAP_REACHED", "DESIGNER_LIST_INCOMPLETE", "the last 24 hours",
                       "ACS_ALERT_GITHUB_TOKEN"):
            self.assertIn(needle, workflow)

    def test_the_admin_page_shows_the_notice_and_offers_a_test(self):
        import acs_admin as A
        self.assertIn("DESIGNER_DAILY_CAP_REACHED", A.ALERT_LABELS)
        page = (ROOT / "public" / "admin" / "index.html").read_text(encoding="utf-8")
        script = (ROOT / "public" / "admin" / "admin.mjs").read_text(encoding="utf-8")
        for needle in ('id="alertNotice"', 'id="alertTest"', 'id="alertTestStatus"'):
            self.assertIn(needle, page)
        for needle in ('call("/admin/alert-test"', "renderNotice(data.alert_notice)", "ACS_ALERT_GITHUB_TOKEN"):
            self.assertIn(needle, script)

    def test_the_route_is_the_owners_only_and_says_when_it_is_off(self):
        from fastapi.testclient import TestClient
        import acs_understand_api as API
        import acs_auth as AUTH
        import acs_admin as A
        sys.path.insert(0, str(ROOT / "tests" / "remediation"))
        from test_admin_page import OWNER, OTHER, authorize_as
        http = TestClient(API.app)

        def ask(actor, method="POST", env=None):
            with patch.dict(os.environ, dict({A.ADMIN_ENV: OWNER}, **(env or {}))), \
                    patch.object(AUTH, "authorize_asgi", authorize_as(actor, None)):
                return http.request(method, "/admin/alert-test", headers={"Authorization": "Bearer t"}, json={})
        with patch.object(N, "send_test", side_effect=AssertionError("not reached")):
            self.assertEqual(ask(None).status_code, 404)
            self.assertEqual(ask(OTHER).status_code, 404)
            self.assertEqual(ask(OWNER, "GET").status_code, 404)
        off = ask(OWNER, env={N.TOKEN_ENV: ""})
        self.assertEqual(off.status_code, 409)
        self.assertEqual(off.json()["error"]["code"], "ALERT_NOTICE_OFF")
        self.assertIn("ACS_ALERT_GITHUB_TOKEN", off.json()["error"]["message"])
        with patch.object(N, "send_test", return_value=("https://github.com/NAIFMUSFER/AI-Instruction/issues/7", None)):
            ok = ask(OWNER, env=ON)
        self.assertEqual((ok.status_code, ok.json()), (200, {"sent": True, "link": "https://github.com/NAIFMUSFER/AI-Instruction/issues/7"}))
        with patch.object(N, "send_test", return_value=(None, "GITHUB_403")):
            refused = ask(OWNER, env=ON)
        self.assertEqual(refused.status_code, 502)
        self.assertIn("Issues", refused.json()["error"]["message"])
        self.assertNotIn("/admin/alert-test", http.get("/openapi.json").json().get("paths", {}))


if __name__ == "__main__":
    unittest.main()
