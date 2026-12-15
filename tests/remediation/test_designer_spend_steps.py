#!/usr/bin/env python3
"""FB-02, round 3 (the general manager, 2026-12-15): a design's session cap on
the provider is its hold in the money ledger, raised one step at a time.

The platform checks a session's list cost against its cap before every model
request and pauses the session at the cap (idle, stop_reason budget_reached);
only a change of the cap resumes it, and the new cap must be above the consumed
cost. So the day's limit holds under concurrency only if every cap is first
granted by the ledger. Here:

  (a) a session paused at its cap and granted the next step: the ledger's hold
      grows to its spend + one step, the cap is set to the same figure, and the
      work resumes;
  (b) refused by the day's limit: the session stays paused, spends nothing more,
      and the job says so (progress.spend_wait); it continues by itself once the
      limit has room;
  (c) the server's watcher does the same for a design no page follows;
  (d) after a restart (nothing in this process's memory) the watcher finds the
      open designs from the ledger's own list;
  (e) 20 designs at once, public and team: no path, total or team cap is passed
      by more than one model request per design;
  (f) a cap the provider refuses as not above the spend is set again from the
      spend read afresh, never skipped;

and: a design starts capped at its first hold; no step passes the most one
design may spend, which ends the run with its design saved as stopped at its
budget; a design started before this rule is still counted at its old session
cap when nobody watches it; a paused design moves to the new day's figure; the
reset is said in Saudi time.

Offline: BudgetAPI (designer_fake_api) stands in for the provider and the
ledger is the process-local one. No network, no key, nothing paid.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import random
import sys
import threading
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import acs_agent_designer as D  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
import acs_spend_ledger as SPEND  # noqa: E402
import acs_workspace_http as H  # noqa: E402
from designer_fake_api import BudgetAPI  # noqa: E402

PROJECT = "51515151-0000-4000-8000-000000000001"
JOB = "52525252-0000-4000-8000-000000000001"
SID = "sesn_steps0000000001"
ACTOR = "53535353-0000-4000-8000-000000000001"
ENV = {"ACS_DESIGNER_RESERVE_CENTS": "500", "ACS_DESIGNER_STEP_CENTS": "500",
       "ACS_DESIGNER_SESSION_BUDGET_CENTS": "2000", "ACS_DESIGNER_DAILY_CAP_CENTS": "4000",
       "ACS_DESIGNER_RESERVE_MARGIN_CENTS": "200", "ACS_DESIGNER_USER_IDS": "", "ACS_SPEND_CAP_TOTAL_CENTS": "10000",
       "ACS_SPEND_CAP_TEAM_CENTS": "6000"}


class Store:
    """The job PATCHes advance() sends."""

    def __init__(self):
        self.patches = []

    def _request(self, method, path, payload=None, **kwargs):
        assert method == "PATCH", method
        self.patches.append(payload)


class Steps(unittest.TestCase):
    env = ENV

    def setUp(self):
        DW._LAST.clear()
        DW._LOCKS.clear()
        p = patch.dict(os.environ, self.env)
        p.start()
        self.addCleanup(p.stop)
        self.ledger = SPEND.MemoryBackend()
        SPEND.set_backend(self.ledger)
        self.addCleanup(SPEND.set_backend, None)
        self.api = BudgetAPI()
        self.store = Store()

    def start(self, job=JOB, sid=SID, project=PROJECT, actor=ACTOR):
        """A design as the workspace starts one: its first hold, then its session capped at it."""
        held = SPEND.reserve(None, SPEND.hold_key("job", job), "designer", actor, DW.first_hold_cents(), job)
        self.api.open(sid, DW.first_hold_cents(), project, job)
        return held

    @staticmethod
    def row(job=JOB, sid=SID):
        return {"id": job, "state": "RUNNING", "created_at": datetime.now(timezone.utc).isoformat(),
                "checkpoint": {"kind": "designer", "session_id": sid}}

    def poll(self, job=JOB, sid=SID, project=PROJECT):
        DW._LAST.clear()
        return DW.advance(self.store, project, ACTOR, self.row(job, sid), client=self.api.client())

    def work_until_paused(self, sid=SID, cents=37):
        n = 0
        while self.api.work(sid, cents):
            n += 1
        return n

    def held(self, job=JOB):
        return self.ledger.rows[SPEND.hold_key("job", job)]["held"]

    def budget_posts(self):
        return [r for r in self.api.sent if r.method == "POST" and r.url.path == "/v1/sessions/" + SID]


class Start(Steps):
    def test_a_design_starts_capped_at_its_first_hold(self):
        self.assertEqual(DW.first_hold_cents(), 500)
        with patch.dict(os.environ, {"ACS_DESIGNER_RESERVE_CENTS": "40"}):
            self.assertEqual(DW.first_hold_cents(), 100, "USD 1 at least: the designer's own floor")
        with patch.dict(os.environ, {"ACS_DESIGNER_RESERVE_CENTS": "3000"}):
            self.assertEqual(DW.first_hold_cents(), 2000, "never past the most one design may spend")
        with patch.dict(os.environ, {"ACS_DESIGNER_SESSION_BUDGET_CENTS": "300"}):
            self.assertEqual(DW.first_hold_cents(), 300)
        self.assertEqual((DW.STEP_CENTS, DW.step_cents()), (500, 500))
        for raw, cents in (("250", 250), ("50", 100), ("x", 500), ("", 500)):
            with patch.dict(os.environ, {"ACS_DESIGNER_STEP_CENTS": raw}):
                self.assertEqual(DW.step_cents(), cents, raw)
        seen = []

        def start(brief, title, budget_cents, client, **more):
            seen.append(budget_cents)
            return {"session_id": SID, "status": "running", "budget_cents": budget_cents}
        with patch.object(DW.D, "start", start):
            DW.begin(PROJECT, JOB, "فيلا دورين", client=self.api.client(), actor_id=ACTOR)
        self.assertEqual(seen, [500], "the session's first cap is the ledger's first hold")

    def test_the_hold_carries_its_cap_and_counts_at_it_watched_or_not(self):
        self.start()
        row = self.ledger.rows[SPEND.hold_key("job", JOB)]
        self.assertEqual((row["held"], row["max"]), (500, 500))
        with patch.object(SPEND.time, "monotonic", lambda: 10 ** 9):
            self.assertEqual(self.ledger.counted(row["day"])["designer"], 500,
                             "nobody watched it for hours: it is still counted at its hold, its cap")

    def test_a_design_started_before_the_rule_still_counts_at_its_old_cap_unwatched(self):
        cap = dict(SPEND.caps(), designer_session=2000)
        self.ledger.reserve("job:" + JOB, "designer", False, JOB, 500, cap)
        day = self.ledger.rows["job:" + JOB]["day"]
        self.assertEqual(self.ledger.counted(day)["designer"], 500)
        with patch.object(SPEND.time, "monotonic", lambda: 10 ** 9):
            self.assertEqual(self.ledger.counted(day)["designer"], 2000)


class PausedAndGranted(Steps):
    """(a)"""

    def test_the_cap_becomes_the_spend_plus_one_step_and_the_work_resumes(self):
        self.start()
        self.work_until_paused()
        spent = self.api.cost(SID)
        self.assertEqual((spent, self.api.sessions[SID]["status"]), (518, "idle"), "14 requests of 37: paused past 500")
        row = self.poll()
        self.assertEqual(self.api.cap(SID), spent + 500, "the cap: its spend so far plus one step")
        self.assertEqual(self.held(), spent + 500, "the ledger granted the same figure first")
        self.assertEqual(self.api.sessions[SID]["status"], "running", "the accepted cap resumed the paused work")
        self.assertEqual(self.api.budgets, [(SID, 1018, True)])
        [post] = self.budget_posts()
        self.assertEqual(json.loads(post.content),
                         {"budget": {"type": "limit", "max_list_cost": {"amount": "1018", "currency": "USD"}}})
        self.assertEqual(row["state"], "RUNNING")
        self.assertNotIn("spend_wait", row["progress"])
        self.assertTrue(self.api.work(SID, 37), "work goes on")

    def test_steps_go_on_until_the_most_one_design_may_spend_then_the_run_ends_at_its_budget(self):
        self.start()
        caps = []
        for _ in range(10):
            self.work_until_paused(cents=41)
            status = D.status(SID, self.api.client(), tag=D.PRODUCT_TAG, project_id=PROJECT)
            step = DW.raise_paused(None, JOB, SID, status, self.api.client(), PROJECT)
            caps.append(self.api.cap(SID))
            if step == "final":
                break
        self.assertEqual(step, "final")
        self.assertEqual(caps, [1033, 1566, 2000, 2000], "500, then three steps; the last stops at USD 20")
        self.assertLessEqual(self.api.cost(SID), 2000 + 41, "past its cap by one request at most")
        self.assertEqual(self.held(), 2000)
        self.assertEqual(DW._unconfirmed({"cost_cents": 2009, "budget_cents": 2000}, D.BUDGET_REACHED), "budget")
        self.assertEqual(DW._unconfirmed({"cost_cents": 499, "budget_cents": 500}, "end_turn"), "stopped",
                         "a run that ended by itself near a step's cap did not stop at its budget")
        self.assertEqual(DW._unconfirmed({"cost_cents": 499, "budget_cents": 500}), "budget",
                         "with no stop reason listed, a cost at the cap is read as before")
        self.assertEqual(self.api.removed, [], "the cap is never removed")

    def test_a_poll_of_a_running_design_never_raises_its_hold_past_its_cap(self):
        self.start()
        for _ in range(10):
            self.api.work(SID, 40)
        self.poll()
        self.assertEqual(self.held(), 500, "spent 400 + margin 200 stops at the session's cap of 500")
        self.work_until_paused(cents=40)
        SPEND.report(None, SPEND.hold_key("job", JOB), self.api.cost(SID), 200, path="designer")
        self.assertEqual(self.held(), 520, "the request that crossed the cap is counted")


class PausedAndRefused(Steps):
    """(b)"""
    env = dict(ENV, ACS_DESIGNER_DAILY_CAP_CENTS="900")

    def test_a_refused_step_leaves_the_session_paused_and_says_so(self):
        self.start()
        self.work_until_paused()
        spent = self.api.cost(SID)
        row = self.poll()
        self.assertEqual(self.api.sessions[SID]["status"], "idle", "still paused")
        self.assertEqual(self.api.cap(SID), 500, "its cap unchanged")
        self.assertEqual(self.budget_posts(), [], "no cap was sent")
        self.assertEqual(self.held(), spent, "the hold covers what was spent, no more")
        self.assertEqual(row["state"], "RUNNING", "the design is kept, not failed")
        self.assertIs(row["progress"]["spend_wait"], True, "the page is told it waits for the day's limit")
        self.assertEqual(H._public_progress(row["progress"])["spend_wait"], True, "and the page reads it")
        self.assertEqual(self.store.patches[-1]["progress"]["spend_wait"], True)
        for _ in range(5):
            self.assertFalse(self.api.work(SID, 37), "no request is made")
            self.poll()
        self.assertEqual(self.api.cost(SID), spent, "zero further spend")
        # Room returns (here the limit is raised): the next poll continues by itself.
        with patch.dict(os.environ, {"ACS_DESIGNER_DAILY_CAP_CENTS": "4000"}):
            row = self.poll()
        self.assertEqual(self.api.sessions[SID]["status"], "running")
        self.assertEqual(self.api.cap(SID), spent + 500)
        self.assertNotIn("spend_wait", row["progress"], "the waiting line is gone")


class DayWait(Steps):
    """The general manager, 2026-12-15 (round 4): a design paused at its cap whose
    step the day's limit refused waits until the next daily reset plus 60 minutes
    (not released by the 3-hour rule); refused again after that, the job ends,
    saying so in plain Arabic; nothing more is charged and its session is kept."""
    env = dict(ENV, ACS_DESIGNER_DAILY_CAP_CENTS="900")

    def hold_row(self):
        return self.ledger.rows[SPEND.hold_key("job", JOB)]

    def test_the_wait_ends_at_the_next_reset_plus_an_hour(self):
        utc = timezone.utc
        cases = ((datetime(2026, 12, 15, 22, 0, tzinfo=utc), datetime(2026, 12, 16, 1, 0, tzinfo=utc)),
                 (datetime(2026, 12, 16, 0, 30, tzinfo=utc), datetime(2026, 12, 17, 1, 0, tzinfo=utc)),
                 # 02:59 in Riyadh is 23:59 UTC the day before: the reset at 03:00 is a minute away.
                 (datetime(2026, 12, 16, 2, 59, tzinfo=timezone(timedelta(hours=3))),
                  datetime(2026, 12, 16, 1, 0, tzinfo=utc)))
        for since, until in cases:
            self.assertEqual(SPEND.day_wait_until(since), until, since)
        self.assertEqual(SPEND.DAY_WAIT_AFTER_RESET_MIN, 60)

    def test_a_refused_design_waits_and_its_wait_is_never_moved_later(self):
        self.start()
        self.work_until_paused()
        row = self.poll()
        self.assertEqual((row["state"], row["progress"]["spend_wait"]), ("RUNNING", True))
        until = row["progress"]["spend_wait_until"]
        self.assertEqual(until, self.hold_row()["wait_until"], "the job carries the ledger's wait")
        self.assertEqual(SPEND.instant(until), SPEND.day_wait_until(datetime.now(timezone.utc)))
        self.hold_row()["wait_until"] = earlier = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
        row = self.poll()
        self.assertEqual((row["state"], row["progress"]["spend_wait_until"]), ("RUNNING", earlier),
                         "refused again within its wait: it waits, from its first refusal")

    def test_refused_again_after_its_wait_the_job_ends_and_says_so(self):
        self.start()
        self.work_until_paused()
        spent = self.api.cost(SID)
        self.poll()
        self.hold_row()["wait_until"] = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
        row = self.poll()
        self.assertEqual((row["state"], row["error_code"]), ("FAILED", DW.DAY_LIMIT))
        self.assertEqual(self.store.patches[-1]["error_code"], DW.DAY_LIMIT)
        said = DW.failure_message(DW.DAY_LIMIT)
        for words in ("حدُّ الإنفاق اليومي", "بعد أن تجدّد الحد", "لم يُحتسب عليك أي مبلغ إضافي", "محفوظة ولم تُحذف"):
            self.assertIn(words, said)
        self.assertNotRegex(said, r"[A-Za-z]", "plain Arabic")
        self.assertEqual(H._job_view(dict(row, checkpoint={"kind": "designer", "session_id": SID}))["job"]
                         ["error_message"], said, "the page reads it")
        self.assertEqual((self.hold_row()["state"], self.hold_row()["spent"]), ("SETTLED", spent),
                         "settled at what it spent: nothing more charged")
        self.assertEqual((self.api.sessions[SID]["status"], self.api.cap(SID)), ("idle", 500), "its session is kept")
        self.assertEqual([r for r in self.api.sent if r.method == "DELETE"], [], "never deleted")
        self.assertEqual(self.budget_posts(), [])

    def test_given_its_step_after_the_day_turns_it_resumes(self):
        self.start()
        self.work_until_paused()
        spent = self.api.cost(SID)
        self.poll()
        self.hold_row()["wait_until"] = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
        with patch.dict(os.environ, {"ACS_DESIGNER_DAILY_CAP_CENTS": "4000"}):
            row = self.poll()
        self.assertEqual((row["state"], self.api.cap(SID)), ("RUNNING", spent + 500))
        self.assertNotIn("spend_wait", row["progress"])
        self.assertIsNone(self.hold_row()["refused_at"], "no longer waiting")

    def test_the_three_hours_count_from_the_end_of_its_wait(self):
        now = datetime.now(timezone.utc)
        row = dict(self.row(), created_at=(now - timedelta(hours=20)).isoformat())
        self.assertGreater(DW._stale_age_s(row, now), DW.STALE_RUN_S, "never waited: as before")
        waiting = dict(row, progress={"spend_wait": True, "spend_wait_until": (now + timedelta(hours=4)).isoformat()})
        self.assertLess(DW._stale_age_s(waiting, now), 0, "while it waits it is never stale")
        resumed = dict(row, progress={"spend_wait_until": (now - timedelta(hours=1)).isoformat()})
        self.assertEqual(round(DW._stale_age_s(resumed, now)), 3600, "an hour after its wait ended")

    def test_the_watcher_records_the_wait_and_leaves_the_end_to_the_poll(self):
        self.start()
        self.work_until_paused()
        jobs = {JOB: (PROJECT, SID)}.get
        self.assertEqual(DW.watch_once(client=self.api.client(), jobs=jobs, quiet_s=0), {"refused": 1})
        self.assertTrue(self.hold_row()["wait_until"], "a refusal with no page open is recorded")
        self.hold_row()["wait_until"] = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
        self.assertEqual(DW.watch_once(client=self.api.client(), jobs=jobs, quiet_s=0), {"stopped": 1})
        self.assertEqual((self.store.patches, self.hold_row()["state"]), ([], "HELD"),
                         "the watcher writes no job: the next poll ends it")
        self.assertEqual(self.poll()["error_code"], DW.DAY_LIMIT)


class Watcher(Steps):
    """(c), (d)"""

    def lookup(self, job_id):
        return {JOB: (PROJECT, SID)}.get(job_id)

    def test_the_watcher_raises_a_paused_design_no_page_follows(self):
        self.start()
        self.work_until_paused()
        spent = self.api.cost(SID)
        counts = DW.watch_once(client=self.api.client(), jobs=self.lookup, quiet_s=0)
        self.assertEqual(counts, {"raised": 1})
        self.assertEqual((self.api.cap(SID), self.held()), (spent + 500, spent + 500))
        self.assertEqual(self.api.sessions[SID]["status"], "running")
        self.assertEqual(self.store.patches, [], "the watcher writes no job: saving the design stays with the page")
        self.assertEqual(DW.watcher_state()["last_counts"], {"raised": 1})

    def test_the_watcher_skips_designs_a_page_followed_lately(self):
        self.start()
        self.work_until_paused()
        self.assertEqual(DW.watch_once(client=self.api.client(), jobs=self.lookup), {},
                         "touched just now: not due for WATCH_QUIET_S")
        self.assertEqual(self.budget_posts(), [])
        self.assertEqual((DW.WATCH_EVERY_S, DW.WATCH_QUIET_S), (60.0, 50))

    def test_the_watcher_waits_with_a_refused_design_and_settles_one_that_ended(self):
        with patch.dict(os.environ, {"ACS_DESIGNER_DAILY_CAP_CENTS": "900"}):
            self.start()
            self.work_until_paused()
            counts = DW.watch_once(client=self.api.client(), jobs=self.lookup, quiet_s=0)
        self.assertEqual(counts, {"refused": 1})
        self.assertEqual((self.api.sessions[SID]["status"], self.api.cap(SID)), ("idle", 500))
        self.api.sessions[SID]["status"] = "running"
        self.api.end(SID)
        self.assertEqual(DW.watch_once(client=self.api.client(), jobs=self.lookup, quiet_s=0), {"settled": 1})
        row = self.ledger.rows[SPEND.hold_key("job", JOB)]
        self.assertEqual((row["state"], row["spent"]), ("SETTLED", self.api.cost(SID)), "at its real cost")

    def test_the_watcher_shares_the_polls_lock(self):
        self.start()
        self.work_until_paused()
        lock = DW._lock(JOB)
        lock.acquire()
        try:
            self.assertEqual(DW.watch_once(client=self.api.client(), jobs=self.lookup, quiet_s=0), {"busy": 1})
        finally:
            lock.release()
        self.assertEqual(self.budget_posts(), [], "never raised twice at once")

    def test_after_a_restart_the_watcher_finds_the_designs_in_the_ledger(self):
        self.start()
        self.work_until_paused()
        # A restart: nothing of this design in the process's memory; the ledger
        # (the database in production) still holds it open.
        DW._LOCKS.clear()
        DW._LAST.clear()
        DW._MISSING.clear()
        with DW._WATCH_LOCK:
            DW._WATCH.update(last_counts={}, raised=0, settled=0, last_run_at=None)
        due = SPEND.designs_due(None, 0)
        self.assertEqual([d["job_id"] for d in due], [JOB])
        self.assertEqual(DW.watch_once(client=self.api.client(), jobs=self.lookup, quiet_s=0), {"raised": 1})
        self.assertEqual(self.api.sessions[SID]["status"], "running")

    def test_the_watcher_starts_only_against_the_real_ledger(self):
        self.assertFalse(SPEND.watch_ready(), "a test ledger: no watcher thread")
        self.assertFalse(DW.start_watcher())
        SPEND.set_backend(None)
        with patch.dict(os.environ, {"ACS_ENV": "production", "ACS_SPEND_LEDGER_KEY": "k" * 48,
                                     "ACS_AUTH_SUPABASE_URL": "https://example.supabase.co",
                                     "ACS_AUTH_SUPABASE_PUBLISHABLE_KEY": "sb_publishable_x"}):
            self.assertTrue(SPEND.watch_ready())
            store = SPEND.server_store()
            self.assertIsInstance(SPEND.backend(store), SPEND.WatchBackend)
            with patch.dict(os.environ, {"ACS_AUTH_SUPABASE_URL": "http://example.supabase.co"}):
                self.assertFalse(SPEND.watch_ready(), "https only")
        SPEND.set_backend(self.ledger)


class Concurrent(Steps):
    """(e)"""
    env = dict(ENV, ACS_DESIGNER_RESERVE_CENTS="100", ACS_DESIGNER_STEP_CENTS="100",
               ACS_DESIGNER_DAILY_CAP_CENTS="3000", ACS_SPEND_CAP_TOTAL_CENTS="2500", ACS_SPEND_CAP_TEAM_CENTS="800",
               ACS_DESIGNER_USER_IDS=",".join("54545454-0000-4000-8000-%012d" % n for n in range(5)))
    MOST = 40          # one model request at its dearest here

    def test_twenty_designs_at_once_stay_within_every_cap_by_one_request_each(self):
        designs = []
        for n in range(20):
            actor = "54545454-0000-4000-8000-%012d" % n if n < 5 else "55555555-0000-4000-8000-%012d" % n
            job = "56565656-0000-4000-8000-%012d" % n
            sid = "sesn_crowd%010d" % n
            self.start(job=job, sid=sid, project=PROJECT, actor=actor)
            designs.append((job, sid, n < 5))
        gate = threading.Barrier(20)
        outcomes, seen_over = {}, []

        def run(job, sid, seed):
            client = self.api.client()
            rnd = random.Random(seed)
            gate.wait()
            for _ in range(5000):
                if self.api.work(sid, rnd.randint(5, self.MOST)):
                    continue
                status = D.status(sid, client, tag=D.PRODUCT_TAG, project_id=PROJECT)
                with DW._lock(job):
                    step = DW.raise_paused(None, job, sid, status, client, PROJECT)
                with self.ledger.lock:
                    got = self.ledger.counted(self.ledger._today())
                if got["designer"] > 3000 or got["total"] > 2500 or got["team"] > 800:
                    seen_over.append(dict(got))
                if step in ("final", "refused"):
                    outcomes[job] = step
                    return
            outcomes[job] = "busy"

        threads = [threading.Thread(target=run, args=(job, sid, n)) for n, (job, sid, _) in enumerate(designs)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(120)
        self.assertEqual(len(outcomes), 20, "every design stopped: at its most or refused by a cap")
        self.assertEqual(seen_over, [], "the ledger never counted past a cap")
        public = [sid for _, sid, team in designs if not team]
        team = [sid for _, sid, team in designs if team]
        caps = {sid: self.api.cap(sid) for _, sid, _ in designs}
        cost = {sid: self.api.cost(sid) for _, sid, _ in designs}
        self.assertLessEqual(sum(caps[s] for s in public), 2500, "the public caps granted fit the total")
        self.assertLessEqual(sum(caps[s] for s in team), 800, "the team's fit the team cap")
        for sid in cost:
            self.assertLessEqual(cost[sid], caps[sid] + self.MOST, "%s: past its cap by one request at most" % sid)
        self.assertLessEqual(sum(cost[s] for s in public), 2500 + self.MOST * len(public))
        self.assertLessEqual(sum(cost[s] for s in team), 800 + self.MOST * len(team))
        self.assertGreater(sum(cost[s] for s in public), 2500 - 100 * len(public), "the total was used, not starved")
        refused = [job for job, step in outcomes.items() if step == "refused"]
        self.assertTrue(refused, "some designs wait for the day's limit")
        for job, sid, _ in designs:
            if outcomes[job] == "refused":
                self.assertEqual(self.api.sessions[sid]["status"], "idle", "a refused design stays paused")
                self.assertFalse(self.api.work(sid, 10))


class CapBelowSpend(Steps):
    """(f)"""

    def test_a_cap_refused_as_not_above_the_spend_is_set_from_the_spend_read_again(self):
        self.start()
        self.work_until_paused()
        shown = self.api.cost(SID)
        self.api.unseen[SID] = 600            # consumed beyond what the session's usage showed
        row = self.poll()
        self.assertEqual(self.api.budgets, [(SID, shown + 500, False), (SID, shown + 600 + 500, True)],
                         "refused (400), then set again from the fresh spend: never skipped")
        self.assertEqual(self.held(), shown + 1100, "the ledger granted each figure first")
        self.assertEqual(self.api.sessions[SID]["status"], "running")
        self.assertNotIn("spend_wait", row["progress"])

    def test_a_cap_still_refused_is_asked_again_at_the_next_poll(self):
        self.start()
        self.work_until_paused()
        original = BudgetAPI.__call__
        refusals = [0]

        def refusing(api, request):
            if request.method == "POST" and request.url.path == "/v1/sessions/" + SID and refusals[0] < DW.SET_TRIES:
                refusals[0] += 1
                api.sent.append(request)
                import httpx
                return httpx.Response(400, json={"error": {"type": "invalid_request_error", "message": api.LOW}})
            return original(api, request)
        with patch.object(BudgetAPI, "__call__", refusing):
            row = self.poll()
            self.assertEqual(refusals[0], DW.SET_TRIES)
            self.assertEqual(self.api.sessions[SID]["status"], "idle")
            self.assertNotIn("spend_wait", row["progress"], "not the day's limit")
            self.poll()
        self.assertEqual(self.api.sessions[SID]["status"], "running", "the next poll set it")


class NewDay(Steps):
    def test_a_design_paused_overnight_resumes_on_the_new_days_figure(self):
        self.start()
        self.work_until_paused()
        hold = SPEND.hold_key("job", JOB)
        yesterday = (datetime.now(timezone.utc).date() - timedelta(days=1)).isoformat()
        self.ledger.rows[hold]["day"] = yesterday
        today = self.ledger._today()
        self.assertEqual(self.ledger.counted(today)["designer"], 0, "yesterday's design is not in today's figure")
        other = SPEND.reserve(None, SPEND.hold_key("job", "57575757-0000-4000-8000-000000000001"), "designer",
                              "58585858-0000-4000-8000-000000000001", 3000, None)
        self.assertEqual(other["held_cents"], 3000)
        self.poll()
        self.assertEqual(self.api.sessions[SID]["status"], "idle", "today's 4000 cannot take 3000 + all of it")
        self.assertEqual(self.ledger.rows[hold]["day"], yesterday, "refused, it stays where it was")
        SPEND.settle(None, other["hold"], 100)
        self.poll()
        self.assertEqual(self.api.sessions[SID]["status"], "running")
        self.assertEqual(self.ledger.rows[hold]["day"], today, "granted, all of it moves to today")
        self.assertEqual(self.ledger.counted(today)["designer"], 100 + self.held())


class Wording(unittest.TestCase):
    def test_the_reset_is_said_in_saudi_time_everywhere(self):
        self.assertEqual(SPEND.RESET, "يتجدد الحد يوميًا الساعة 3 فجرًا بتوقيت السعودية")
        texts = [SPEND.MESSAGES[SPEND.REFUSED]] + [v for (code, _), v in SPEND.STOPPED.items() if code == SPEND.REFUSED]
        self.assertEqual(len(texts), 4)
        for text in texts:
            self.assertIn(SPEND.RESET, text)
            self.assertNotIn("غرينتش", text)
            self.assertNotIn("منتصف الليل", text)
        # The pages' own lines are checked by their Node suites (test_admin_spend_line,
        # test_spend_wait), from the functions themselves.
        self.assertNotIn("غرينتش", (HERE.parents[1] / "acs_spend_ledger.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
