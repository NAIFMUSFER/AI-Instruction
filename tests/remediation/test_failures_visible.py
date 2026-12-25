"""A failed paid design leaves a trace, saves when it is large, and tells the truth.

Live QA, 2026-11-29:
  1. A hospital the ACS Designer ran for 35-40 minutes (USD 10.11) ended FAILED
     with INPUT_LIMIT and no message; the page dropped its job id on seeing it,
     so the reopened project showed an empty brief and «مشروعك جاهز».
  2. The INPUT_LIMIT itself: the review's 900 kB / 50,000-value limit, sized for
     the quick generator, refused a hospital the designer had legitimately drawn.
  3. From 21:31Z every AI call was refused with «You have reached your specified
     API usage limits…», logged at INFO as ACS_UPSTREAM_BAD_REQUEST, no alert.

Offline: the jobs table is the PostgREST stand-in of test_workspace_job_lifecycle,
the Managed Agents API the stand-in of designer_fake_api, the revision store
SQLite. No network, no key, nothing paid.
"""
import copy
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import httpx

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import acs_agent_designer as D  # noqa: E402
import acs_api_errors as E  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
import acs_generation_job as JOBS  # noqa: E402
import acs_logging  # noqa: E402
import acs_plan_review as PR  # noqa: E402
import acs_plan_store as STORE  # noqa: E402
import acs_supabase_plan_store as SUPA  # noqa: E402
import acs_workspace_http as H  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402
from designer_fake_api import KEY, DesignerAPI  # noqa: E402
from test_workspace_job_lifecycle import ACTOR, PROJECT, Allow, JobsTable, authorize, call  # noqa: E402

JOB = "77777777-7777-4777-8777-777777777777"
NEWER = "88888888-8888-4888-8888-888888888888"
SID = "sesn_0000000009"
HOSPITAL_BRIEF = "مستشفى عام من ستة أدوار: طوارئ وعيادات خارجية وأجنحة تنويم وغرف عمليات."
USAGE_LIMIT = "You have reached your specified API usage limits. You will regain access on 2026-12-01 at 00:00 UTC."
CREDIT = "Your credit balance is too low to access the Anthropic API. Please go to Plans & Billing to upgrade or purchase credits."


def at(minutes_ago):
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).isoformat()


def hospital(floors=6, cols=15, rows=12, beds=4):
    """A synthetic hospital a designer might write: 1,080 wards on six storeys,
    each with its door, window and beds, every element with its id. With four
    beds a ward it holds about 58,000 JSON values: past the old 50,000-value
    limit that refused the live hospital, in about 0.7 MB of compact JSON."""
    levels, floors_out = [], {}
    for f in range(floors):
        name = "level_%d" % f
        levels.append({"id": "L%d" % f, "index": f, "name": "الدور %d" % f, "template": name})
        rooms = []
        for r in range(rows):
            for c in range(cols):
                rid = "%s_ward_%02d_%02d" % (name, r, c)
                rooms.append({"id": rid, "name": "غرفة تنويم %d-%d" % (r + 1, c + 1), "role": "ward",
                              "rect": [c * 6.0, r * 5.0, 6.0, 5.0],
                              "doors": [{"id": rid + "_d1", "edge": "N", "offset": 3.0, "width": 1.2, "height": 2.1,
                                         "material": "wood"}],
                              "windows": [{"id": rid + "_w1", "edge": "S", "offset": 3.0, "width": 1.5, "height": 1.4,
                                           "sill": 0.9}],
                              "furniture": [{"id": "%s_bed%d" % (rid, k), "kind": "hospital_bed", "x": 0.3 + 1.4 * k,
                                             "z": 1.0, "w": 1.0, "d": 2.1} for k in range(beds)]})
        floors_out[name] = {"rooms": rooms}
    return {"site": {"w": cols * 6.0 + 10, "d": rows * 5.0 + 10}, "floor_height": 3.6, "wall_h": 3.4, "wall_t": 0.2,
            "levels": levels, "floors": floors_out, "meta": {"type": "hospital", "assumptions": []}}


# FB-01 re-review (nit): the size rules below hold for any type, and hospitals are
# closed during the trial, so they are held on hospital()'s size as an open type, a
# hotel of the same rooms, doors, windows and beds, with no closure lifted.
HOTEL_BRIEF = "فندق من ستة أدوار فيه 1080 غرفة نزلاء، أربعة أسرّة في كل غرفة."


def guest_wing(floors=6, cols=15, rows=12, beds=4):
    """hospital() as a hotel: each ward a guest room («غرفة نزلاء», guest_room), each bed a bed."""
    building = hospital(floors, cols, rows, beds)
    for level in building["floors"].values():
        for room in level["rooms"]:
            room.update(name=room["name"].replace("غرفة تنويم", "غرفة نزلاء"), role="guest_room")
            for item in room["furniture"]:
                item["kind"] = "bed"
    building["meta"]["type"] = "hotel"
    return building


def values(item):
    if isinstance(item, dict):
        return 1 + sum(values(v) for v in item.values())
    if isinstance(item, list):
        return 1 + sum(values(v) for v in item)
    return 1


# ── 1. the state names the last failed job ──────────────────────────────────
class LastFailedJob(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.table = JobsTable()
        self.head = None
        self.middleware = H.WorkspaceMiddleware(None)
        for p in (patch.object(H.AUTH, "authorize_asgi", authorize),
                  patch.object(H.SESSION, "authenticated_supabase_plan_store", lambda scope: self.table),
                  patch.object(H.SERVICE, "view", lambda *a: {"ok": True, "head": self.head, "history": []}),
                  patch.object(H.RL, "default_limiter", lambda: Allow()),
                  patch.dict("os.environ", {"ACS_DESIGNER_USER_IDS": ACTOR})):
            p.start()
            self.addCleanup(p.stop)

    def job(self, job_id=JOB, minutes_ago=30, **row):
        base = {"id": job_id, "project_id": PROJECT, "created_by": ACTOR, "state": "FAILED",
                "error_code": "INPUT_LIMIT", "expected_head": None, "created_at": at(minutes_ago),
                "finished_at": at(minutes_ago - 5), "provider_calls": 0,
                "checkpoint": {"kind": "designer", "session_id": SID},
                "resume_command": {"action": "design", "brief": HOSPITAL_BRIEF, "confirmed": True, "job_id": job_id}}
        base.update(row)
        self.table.rows[job_id] = base
        return base

    async def state(self):
        status, body = await call(self.middleware, {"action": "state"})
        self.assertEqual(status, 200, body)
        return body

    async def test_the_live_hospital_is_shown_with_its_reason_its_brief_and_its_files(self):
        """The QA's job exactly: FAILED, INPUT_LIMIT, no message, no revision."""
        self.job()
        body = await self.state()
        failed = body["last_failed_job"]
        self.assertEqual({k: failed[k] for k in ("id", "kind", "error_code", "finished_at")},
                         {"id": JOB, "kind": "design", "error_code": "INPUT_LIMIT",
                          "finished_at": self.table.rows[JOB]["finished_at"]})
        self.assertEqual(failed["error_message"], DW.message(DW.TOO_LARGE), "never null: the plain reason")
        for words in ("المبنى أكبر من حد الحفظ", "قسّمه إلى مراحل"):
            self.assertIn(words, failed["error_message"])
        # Live QA 2026-11-30: it promised «والتقرير» to a session that wrote no report.
        # The page says which files are kept from the files listed (test_failure_card.mjs).
        for promise in ("التقرير", "AutoCAD", "المجسم"):
            self.assertNotIn(promise, failed["error_message"])
        self.assertEqual(failed["brief"], HOSPITAL_BRIEF, "the brief the owner typed comes back")
        self.assertIs(failed["files"], True, "its session wrote files")
        self.assertIsNone(failed["reference_revision_id"])
        self.assertEqual((failed["can_resume"], failed["beyond_quick"]), (False, False))
        # The fields the page already reads are unchanged.
        self.assertEqual((body["ok"], body["designer_enabled"], body["running_job"]), (True, True, None))

    async def test_a_newer_revision_or_a_newer_job_ends_it(self):
        self.job()
        self.head = "plan_saved_since"
        self.assertIsNone((await self.state())["last_failed_job"], "a revision saved since: the failure is past")
        self.head = None
        self.job(NEWER, minutes_ago=2, state="RUNNING", error_code=None, finished_at=None)
        body = await self.state()
        self.assertIsNone(body["last_failed_job"], "a job running now is followed instead")
        self.assertEqual(body["running_job"]["id"], NEWER)
        self.table.rows[NEWER].update(state="SUCCEEDED")
        self.assertIsNone((await self.state())["last_failed_job"])

    async def test_a_brief_read_after_it_is_passed_over_and_a_kept_version_is_not_a_failure(self):
        self.job()
        self.job(NEWER, minutes_ago=1, state="SUCCEEDED", error_code=None,
                 checkpoint={"kind": "brief_program", "program": {}}, resume_command={"action": "read_brief"})
        self.assertEqual((await self.state())["last_failed_job"]["id"], JOB)
        self.table.rows.clear()
        self.job(error_code=S.CONFLICT_CODE, checkpoint={"kind": "generated_version", "building": {}},
                 resume_command={"action": "generate", "brief": "فيلا"})
        self.assertIsNone((await self.state())["last_failed_job"], "the generated-version choice has its own card")

    async def test_quick_generation_plan_reading_and_edits_say_what_failed(self):
        self.job(error_code="ACS_PROVIDER_LIMIT", checkpoint=None, provider_calls=1,
                 resume_command={"action": "generate", "brief": "فيلا من دورين", "option": "A"})
        failed = (await self.state())["last_failed_job"]
        self.assertEqual((failed["kind"], failed["error_message"], failed["brief"], failed["files"]),
                         ("generate", E.OPERATOR_PAUSE_AR, "فيلا من دورين", False))
        self.job(error_code="PLAN_SOURCE_READ_MALFORMED", checkpoint=None,
                 resume_command={"action": "generate", "brief": "اقرأ مخططي", "source_id": "src"})
        failed = (await self.state())["last_failed_job"]
        self.assertEqual((failed["kind"], failed["error_message"]),
                         ("read_plan", S.geometry_failure_message("PLAN_SOURCE_READ_MALFORMED")))
        self.job(error_code="ACS_UPSTREAM_BILLING", checkpoint=None, expected_head="plan_v1",
                 resume_command={"action": "chat_edit", "notes": [{"text": "وسّع المجلس"}]})
        self.head = "plan_v1"
        failed = (await self.state())["last_failed_job"]
        self.assertEqual((failed["kind"], failed["error_message"], failed["brief"], failed["reference_revision_id"]),
                         ("chat_edit", E.OPERATOR_PAUSE_AR, None, "plan_v1"))

    async def test_a_resumable_quick_generation_offers_its_resume(self):
        self.job(error_code="PLAN_LAYOUT_INCOMPLETE", checkpoint={"kind": "layout", "building": {"floors": {}}},
                 provider_calls=4, resume_command={"action": "generate", "brief": "عمارة"})
        failed = (await self.state())["last_failed_job"]
        self.assertEqual((failed["can_resume"], failed["provider_calls"]), (True, 4))

    async def test_a_start_with_no_session_has_no_files_and_the_plan_stand_in_is_not_a_brief(self):
        self.job(error_code="DESIGNER_PROVIDER_LIMIT", checkpoint={"kind": "designer", "session_id": None},
                 resume_command={"action": "design", "brief": DW.PLAN_BRIEF, "source_id": "src"})
        failed = (await self.state())["last_failed_job"]
        self.assertEqual((failed["files"], failed["brief"]), (False, None))
        self.assertIn("من جهتنا", failed["error_message"])

    async def test_readings_of_the_description_never_hide_the_failure_before_them(self):
        """Audit 25 Dec 2026 (lead service1+0): the failure was looked for in the five newest jobs only."""
        self.job()
        for n in range(7):
            self.job("99999999-9999-4999-8999-99999999999%d" % n, minutes_ago=20 - n, state="SUCCEEDED", error_code=None,
                     checkpoint={"kind": "brief_program"}, resume_command={"action": "read_brief", "brief": "x"})
        self.assertEqual((await self.state())["last_failed_job"]["id"], JOB)

    async def test_a_long_description_travels_with_its_running_job(self):
        """Audit 25 Dec 2026 (lead service2+4): 60,000 characters are accepted, and another device got
        an empty box for one over 20,000."""
        long = "فيلا دورين. " * 2500
        self.job(state="RUNNING", error_code=None, resume_command={"action": "generate", "brief": long})
        self.assertGreater(len(long), 20000)
        self.assertEqual(H._running_job(self.table, PROJECT)["brief"], long)

    async def test_a_listing_that_fails_never_stops_the_project_opening(self):
        self.job()
        real = self.table._request

        def broken(method, path, payload=None, **kwargs):
            if "order=created_at.desc" in path:
                raise PlanError("STORE_UNAVAILABLE", "Supabase plan store is unavailable")
            return real(method, path, payload, **kwargs)
        self.table._request = broken
        body = await self.state()
        self.assertEqual((body["ok"], body["last_failed_job"]), (True, None))

    def test_the_listing_selects_paths_not_whole_checkpoints(self):
        """A quick generation's checkpoint holds its building: a state read stays light,
        and only columns the jobs table has are named (an unknown one fails the read)."""
        seen = []

        class Store:
            def _request(self, method, path, payload=None, **kwargs):
                seen.append(path)
                return []
        H._last_failed_job(Store(), PROJECT, ACTOR, None)
        query = seen[0].split("select=", 1)[1].split("&", 1)[0]
        self.assertNotIn(",checkpoint,", "," + query + ",")
        self.assertNotIn(",resume_command,", "," + query + ",")
        self.assertIn("checkpoint_kind:checkpoint->>kind", query)
        self.assertIn("brief:resume_command->>brief", query)
        columns = {c.split(":")[-1].split("->>")[0] for c in query.split(",")}
        migrations = "".join(p.read_text() for p in (HERE.parents[1] / "supabase" / "migrations").glob("*workspace*.sql"))
        for column in columns:
            self.assertIn(column, migrations, "the jobs table has " + column)
        self.assertIn("created_by=eq." + ACTOR, seen[0])


# ── 2. the provider account's limit: its code, an alert, the truth ──────────
class ProviderError(Exception):
    def __init__(self, text, status=400, name="BadRequestError", etype="invalid_request_error"):
        super().__init__(text)
        self.status_code, self.message = status, text
        self.body = {"type": "error", "error": {"type": etype, "message": text}}
        self.__class__ = type(name, (ProviderError,), {})


class ProviderLimit(unittest.TestCase):
    def setUp(self):
        with acs_logging._ALERTS_LOCK:
            acs_logging._ALERTS.clear()
        p = patch.object(acs_logging.LOG, "error")
        self.log = p.start()
        self.addCleanup(p.stop)

    def alerts(self):
        return [a["code"] for a in acs_logging.recent_alerts()]

    def events(self):
        return [c.args[0] for c in self.log.call_args_list]

    def test_the_usage_limit_has_its_own_code_an_alert_and_the_owner_message(self):
        err = E.classify_upstream(ProviderError(USAGE_LIMIT), provider="anthropic")
        self.assertEqual((err.code, err.status, err.retryable), (E.ACS_PROVIDER_LIMIT, 503, False))
        self.assertEqual(err.message, "التوليد متوقف مؤقتًا لسبب تشغيلي من جهتنا، وقد أُبلغ فريق ACS. "
                                      "حاول لاحقًا؛ لم يُحتسب عليك شيء ولم تتغير نسخك.")
        self.assertEqual(self.events(), ["ACS_ALERT provider_limit"], "ERROR level, once")
        fields = self.log.call_args.kwargs
        self.assertEqual((fields["error_code"], fields["status"]), (E.ACS_PROVIDER_LIMIT, 400))
        self.assertIn("regain access on 2026-12-01", fields["provider_detail"], "the operator reads when it returns")
        self.assertEqual(self.alerts(), [E.ACS_PROVIDER_LIMIT], "/health lists it for the uptime workflow")
        envelope = json.dumps(err.envelope("req_x"), ensure_ascii=False)
        for secret in ("usage limit", "regain", "2026-12-01", "credit", "billing", "رصيد", "فوتر", "حساب"):
            self.assertNotIn(secret, envelope, "the owner never reads the provider's text or the account's state")

    def test_the_credit_refusal_tells_the_owner_the_same_and_alerts(self):
        err = E.classify_upstream(ProviderError(CREDIT), provider="anthropic")
        self.assertEqual((err.code, err.message), (E.ACS_UPSTREAM_BILLING, E.OPERATOR_PAUSE_AR))
        self.assertEqual(self.events(), ["ACS_ALERT provider_billing"])
        self.assertEqual(self.alerts(), [E.ACS_UPSTREAM_BILLING])

    def test_a_rate_limit_or_a_plain_bad_request_is_not_an_account_limit(self):
        busy = E.classify_upstream(ProviderError("Number of request tokens has exceeded your per-minute usage limit",
                                                 status=429, name="RateLimitError", etype="rate_limit_error"))
        plain = E.classify_upstream(ProviderError("messages: text content blocks must be non-empty"))
        self.assertEqual((busy.code, plain.code), (E.ACS_UPSTREAM_RATE_LIMIT, E.ACS_UPSTREAM_BAD_REQUEST))
        self.assertEqual((self.events(), self.alerts()), ([], []))

    def test_a_limit_met_in_a_worker_is_alerted_in_the_process_that_serves_health(self):
        """The quick generator, the chat and the brief reader run their calls in a
        worker process: its alert was in memory /health never reads."""
        payload = {"acs_code": E.ACS_PROVIDER_LIMIT, "message": E.OPERATOR_PAUSE_AR, "retryable": False,
                   "upstream": {"provider": "anthropic", "kind": "BadRequestError", "status": 400, "detail": USAGE_LIMIT}}
        with self.assertRaises(E.AcsApiError) as raised:
            JOBS._reraise_classified(payload)
        self.assertEqual((raised.exception.code, raised.exception.message), (E.ACS_PROVIDER_LIMIT, E.OPERATOR_PAUSE_AR))
        self.assertEqual(self.events(), ["ACS_ALERT provider_limit"])
        self.assertEqual(self.log.call_args.kwargs["seen"], "worker")
        self.assertEqual(self.alerts(), [E.ACS_PROVIDER_LIMIT])
        with self.assertRaises(E.AcsApiError):
            JOBS._reraise_classified({"acs_code": E.ACS_UPSTREAM_TIMEOUT, "message": "x"})
        self.assertEqual(len(self.events()), 1, "only the operator's codes alert")

    def test_every_job_view_tells_the_owner_the_truth(self):
        for action, extra in (("generate", {"brief": "فيلا"}), ("chat_edit", {}), ("read_brief", {"brief": "فيلا"})):
            for code in (E.ACS_PROVIDER_LIMIT, E.ACS_UPSTREAM_BILLING):
                row = {"id": JOB, "state": "FAILED", "error_code": code, "checkpoint": None,
                       "resume_command": dict(extra, action=action)}
                with self.subTest(action=action, code=code):
                    self.assertEqual(H._job_view(row)["job"]["error_message"], E.OPERATOR_PAUSE_AR)
        self.assertEqual(S.geometry_failure_message(E.ACS_PROVIDER_LIMIT), E.OPERATOR_PAUSE_AR)
        self.assertIn(E.ACS_PROVIDER_LIMIT, E.FALLBACK_ELIGIBLE_ON_BILLING, "the same opt-in switch as the credit")

    def test_the_designer_names_the_usage_limit_and_alerts(self):
        refused = httpx.Response(400, json={"type": "error", "error": {"type": "invalid_request_error",
                                                                       "message": USAGE_LIMIT}})
        client = D.Client(key=KEY, transport=httpx.MockTransport(lambda request: refused))
        with self.assertRaises(D.DesignerError) as raised:
            client.call("GET", "/v1/sessions")
        self.assertEqual((raised.exception.code, raised.exception.status), ("DESIGNER_PROVIDER_LIMIT", 503))
        self.assertIn(("ACS_ALERT designer_provider",), [c.args for c in self.log.call_args_list])
        self.assertEqual(self.alerts(), ["DESIGNER_PROVIDER_LIMIT"])
        self.assertEqual(DW.message("DESIGNER_PROVIDER_LIMIT"), DW.message("DESIGNER_PROVIDER_CREDIT"))
        busy = httpx.Response(429, json={"error": {"type": "rate_limit_error", "message": "usage limit per minute"}})
        self.assertEqual(D.provider_refusal(busy), ("DESIGNER_PROVIDER_BUSY", 503), "a rate limit stays busy")

    def test_the_uptime_workflow_names_the_new_codes(self):
        workflow = (HERE.parents[1] / ".github" / "workflows" / "uptime-alert.yml").read_text(encoding="utf-8")
        for code in ("ACS_PROVIDER_LIMIT", "DESIGNER_PROVIDER_LIMIT", "ACS_UPSTREAM_BILLING", ".alerts // []"):
            self.assertIn(code, workflow)


# ── 3. a large designer building saves; one too large says so ───────────────
class Store(SQLitePlanStoreAdapter):
    """The SQLite revision store, plus the job PATCHes advance() sends."""

    def __init__(self, db):
        super().__init__(db)
        self.patches = []

    def _request(self, method, path, payload=None, **kwargs):
        assert method == "PATCH", method
        self.patches.append(payload)


class DesignerRun(unittest.TestCase):
    """A design ending in the stand-in Managed Agents API, saved to SQLite."""

    def setUp(self):
        DW._LAST.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        db = SQLitePlanStore(Path(self.tmp.name) / "p.sqlite3")
        db.create_project(PROJECT, owner_id=ACTOR)
        self.store = Store(db)
        self.api = DesignerAPI()
        self.api.sessions[SID] = {"id": SID, "status": "running", "usage": {},
                                  "metadata": {"acs": D.PRODUCT_TAG, "project": PROJECT, "job": JOB}}
        self.kept = []
        p = patch.object(DW, "mirror_later", lambda store, project_id, row, client=None: self.kept.append(row))
        p.start()
        self.addCleanup(p.stop)

    BRIEF = HOSPITAL_BRIEF

    def row(self):
        return {"id": JOB, "state": "RUNNING", "expected_head": None, "created_at": at(40),
                "checkpoint": {"kind": "designer", "session_id": SID},
                "resume_command": {"action": "design", "brief": self.BRIEF}}

    def run_design(self, raw):
        self.api.finish(SID, building=raw)
        DW._LAST.clear()
        return DW.advance(self.store, PROJECT, ACTOR, self.row(), client=self.api.client())


class LargeDesign(DesignerRun):
    # The size rules the live hospital met, held on a hotel of its size (guest_wing):
    # hospitals are closed during the trial, before a design's size
    # (TheTrialClosureComesBeforeTheSize below).
    BRIEF = HOTEL_BRIEF

    def test_a_design_the_size_of_the_live_hospital_past_the_old_limit_is_saved(self):
        building = guest_wing()
        compact = json.dumps(building, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.assertGreater(values(building), 50_000, "past the 50,000 values that refused the live hospital")
        self.assertLess(len(compact), 900_000, "and within the old 900 kB, as the live one was")
        with patch.object(PR, "MAX_NODES", 50_000):
            refused = self.run_design(compact)
        self.assertEqual((refused["state"], refused["error_code"]), ("FAILED", DW.TOO_LARGE),
                         "under the old limit: refused, now said plainly (it was INPUT_LIMIT, no message)")
        self.assertEqual(self.kept, [refused], "and its paid files are kept")
        saved = self.run_design(compact)
        self.assertEqual(saved["state"], "SUCCEEDED", saved.get("error_code"))
        ws = S.workspace(self.store, PROJECT, ACTOR)
        self.assertEqual(ws.head, saved["revision_id"])
        self.assertEqual(sum(len(f["rooms"]) for f in ws.get(ws.head).model["floors"].values()
                             if f["rooms"] and f["rooms"][0]["role"] == "guest_room"), 1080)
        beds = [item for f in ws.get(ws.head).model["floors"].values() for r in f["rooms"] for item in r.get("furniture") or []]
        self.assertEqual((len(beds), {b["h"] for b in beds}), (4320, {0.55}),
                         "every bed is kept: its missing height is the 3D library's bed, not a removal")
        # The owner opens it: the review packet fits the browser's own limits, and
        # each level carries its own provenance rows (the union is the whole map).
        view = S.view(self.store, PROJECT, ACTOR)
        payload = json.loads(view["review_packet"]["payload_json"])
        self.assertLess(len(view["review_packet"]["payload_json"].encode("utf-8")), 4 * 1024 * 1024)
        for projection in payload["projections"]:
            self.assertEqual({row["source"]["level_index"] for row in projection["source_map"]},
                             {projection["level_index"]})
        rows = [row["source_id"] for p in payload["projections"] for row in p["source_map"]]
        self.assertEqual(len(rows), len(set(rows)), "each provenance row once")

    def test_the_indented_file_the_agent_writes_counts_as_its_compact_model(self):
        """The old raw-size check counted indentation: a 1.6 MB indented file of a
        0.7 MB model was refused as «غير صالح» before the review saw it."""
        pretty = json.dumps(guest_wing(), ensure_ascii=False, indent=2).encode("utf-8")
        self.assertGreater(len(pretty), 900_000)
        saved = self.run_design(pretty)
        self.assertEqual(saved["state"], "SUCCEEDED", saved.get("error_code"))

    def test_a_building_too_large_for_one_revision_says_so_and_keeps_its_files(self):
        building = guest_wing(floors=1, cols=2, rows=2, beds=1)
        building["meta"]["notes"] = "ملاحظة " * (PR.MAX_BYTES // 12)
        failed = self.run_design(json.dumps(building, ensure_ascii=False).encode("utf-8"))
        self.assertEqual((failed["state"], failed["error_code"]), ("FAILED", DW.TOO_LARGE))
        self.assertEqual(self.store.patches[-1]["error_code"], DW.TOO_LARGE)
        self.assertEqual(self.kept, [failed], "the paid files are copied to our storage")
        # What the grader said of the run goes with the kept file: a design saved from
        # it later (DW.recoverable) is never shown as confirmed unless it was.
        self.assertEqual(self.store.patches[-1]["checkpoint"][DW.RUN_END], DW.CONFIRMED_END)
        message = H._job_view(failed)["job"]["error_message"]
        for words in ("المبنى أكبر من حد الحفظ", "قسّمه إلى مراحل"):
            self.assertIn(words, message)
        self.assertIs(H._job_view(failed)["job"]["files"], True)
        listed = DW.files(PROJECT, failed, self.api.client())
        self.assertEqual(sorted(f["filename"] for f in listed), ["building.json", "plans.pdf"],
                         "the files list answers a FAILED design")
        self.assertIsNone(S.workspace(self.store, PROJECT, ACTOR).head, "nothing was saved")

    def test_more_rooms_than_one_review_holds_is_too_large_not_a_bare_input_limit(self):
        with patch.object(PR, "MAX_ROOMS", 100):
            failed = self.run_design(json.dumps(guest_wing(floors=1, cols=12, rows=10, beds=1)).encode("utf-8"))
        self.assertEqual(failed["error_code"], DW.TOO_LARGE)

    def test_a_store_that_does_not_answer_leaves_the_design_to_the_next_poll(self):
        def unavailable(*args, **kwargs):
            raise PlanError("STORE_UNAVAILABLE", "Supabase plan store is unavailable")
        building = json.dumps(guest_wing(floors=1, cols=2, rows=2, beds=1)).encode("utf-8")
        with patch.object(DW, "admit", unavailable):
            waiting = self.run_design(building)
        self.assertEqual(waiting["state"], "RUNNING", "the paid design is not failed for a store blip")
        self.assertEqual(self.store.patches, [])
        saved = self.run_design(building)
        self.assertEqual(saved["state"], "SUCCEEDED")

    def test_a_raw_file_past_its_own_limit_is_too_large_before_it_is_parsed(self):
        with patch.object(DW, "BUILDING_RAW_MAX_BYTES", 1000):
            failed = self.run_design(json.dumps(guest_wing(floors=1, cols=2, rows=2, beds=1)).encode("utf-8"))
        self.assertEqual(failed["error_code"], DW.TOO_LARGE)


class TheTrialClosureComesBeforeTheSize(DesignerRun):
    """FB-01, review S1: a hospital's design, read once the paid run has ended (a
    run started before the closure, or a drawing that named no type), is refused by
    its own type before its size. Too large to save or not, nothing of it is saved,
    served or copied to our storage, and the run still counts."""

    def assertWithheld(self, failed):
        self.assertEqual((failed["state"], failed["error_code"]), ("FAILED", DW.CLOSED_TYPE))
        self.assertFalse(DW._kept(failed), "not copied to our storage")
        self.assertEqual(self.store.patches[-1]["checkpoint"]["files"], 0)
        view = H._job_view(failed)["job"]
        self.assertIs(view["files"], False)
        self.assertIs(view["counted"], True, "the paid run still counts")
        self.assertIn("فلم يُحفظ شيء من هذا التصميم", view["error_message"])
        with self.assertRaises(PlanError) as refused:
            DW.files(PROJECT, failed, self.api.client())
        self.assertEqual(refused.exception.code, "REVISION_NOT_FOUND")
        self.assertIsNone(S.workspace(self.store, PROJECT, ACTOR).head, "nothing was saved")

    def test_a_hospital_past_the_limit_is_a_hospital_not_a_building_too_large(self):
        with patch.object(PR, "MAX_NODES", 50_000):
            self.assertWithheld(self.run_design(json.dumps(hospital(), ensure_ascii=False).encode("utf-8")))

    def test_a_hospital_that_fits_is_refused_the_same(self):
        self.assertWithheld(self.run_design(json.dumps(hospital(floors=1, cols=2, rows=2, beds=1)).encode("utf-8")))


class StoreLimits(unittest.TestCase):
    def test_every_layer_holds_the_largest_revision(self):
        self.assertEqual((PR.MAX_BYTES, PR.MAX_NODES), (4_000_000, 400_000))
        self.assertGreaterEqual(STORE.MAX_STORE_BYTES, PR.MAX_BYTES + 500_000,
                                "the model, its brief, note, requirements, hashes and room locks")
        self.assertGreater(SUPA._MAX_RESPONSE_BYTES, STORE.MAX_STORE_BYTES, "a revision row with its approval")
        self.assertLess(H.HTTP.MAX_BODY_BYTES, PR.MAX_BYTES, "a browser command keeps its own, smaller limit")

    def test_a_large_revision_document_is_stored_and_read_back(self):
        from acs_plan_lock_binding import PlanLockWorkspace
        model = {"floors": {"g": {"rooms": [{"id": "r", "rect": [0, 0, 4, 4]}]}},
                 "levels": [{"index": 0, "template": "g"}], "fixture": "x" * 3_500_000}
        ws = PlanLockWorkspace()
        revision = ws.propose(model, brief="Synthetic", requirements=[], expected_head=None, note="large")
        document = STORE.revision_document(revision)
        STORE._validate_revision_document(document)
        self.assertGreater(len(json.dumps(document)), 3_000_000, "past the old 2.5 MB store and 3 MB read limits")

    def test_a_body_the_gateway_refuses_as_too_large_is_not_a_store_blip(self):
        def transport(**kwargs):
            return 413, b'{"message":"Payload Too Large"}'
        store = SUPA.SupabasePlanStore("https://fixture.invalid", "test-key", "test-token", actor_id=ACTOR,
                                       transport=transport)
        with self.assertRaises(PlanError) as refused:
            store._request("POST", "/rest/v1/rpc/acs_save_plan_revision", {"p_revision": {}})
        self.assertEqual(refused.exception.code, "STORE_INPUT_LIMIT")
        self.assertEqual(DW.failure_message("STORE_INPUT_LIMIT"), DW.message(DW.TOO_LARGE))

    def test_every_failed_design_has_a_reason(self):
        import acs_failure_words as WORDS        # one word table for failures (audit 25 Dec 2026)

        def reason(code):
            return WORDS.reason({"error_code": code, "checkpoint": {"kind": DW.KIND, "session_id": "sesn_1"}})
        for code in ("INPUT_LIMIT", "STORE_INPUT_LIMIT", "REVIEW_VIEW_LIMIT", "SOMETHING_NEW", None,
                     "STALE_REVISION", "PLAN_GEOMETRY_ROOM_OVERLAP", "DESIGNER_BUDGET_REACHED"):
            with self.subTest(code=code):
                message = reason(code)
                self.assertTrue(isinstance(message, str) and message.strip())
        self.assertEqual(reason("SOMETHING_NEW"), DW.message("DESIGNER_FAILED"))
        self.assertEqual(reason("PLAN_GEOMETRY_ROOM_OVERLAP"),
                         S.geometry_failure_message("PLAN_GEOMETRY_ROOM_OVERLAP"))

    def test_the_page_offers_a_first_phase_for_every_code_a_design_too_large_fails_with(self):
        """Live QA 2026-11-30: the hospital's INPUT_LIMIT (saved before the code was
        DESIGNER_BUILDING_TOO_LARGE) offered «صمّم مرة أخرى», the same paid run.
        The page's set is the server's (its behaviour: test_failure_card.mjs)."""
        import re
        page = (HERE.parents[1] / "public" / "app" / "ui" / "failure-words.mjs").read_text(encoding="utf-8")
        listed = re.search(r"const SIZE_REFUSALS=new Set\(\[(.*?)\]\);", page).group(1)
        codes = {c.strip().strip("'") for c in listed.split(",")}
        self.assertEqual(codes, set(DW.SIZE_REFUSALS))


if __name__ == "__main__":
    unittest.main(verbosity=2)
