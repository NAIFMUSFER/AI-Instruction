"""The cost ledger of the AI photoreal renders after review round 5 (#4, #18,
#19, #15; 20261130231500_acs_photoreal_ledger.sql).

Offline and unpaid, with the stand-ins of test_photoreal.py (fal behind
acs_photoreal._http, the renders and their RPCs as the migrations write them,
the private bucket in memory):

  #4  the server never writes the table and never names a price, a model or a
      state: acs_photoreal_begin sets them; acs_photoreal_record moves the row.
      An account weighs on the shared cap for at most its own allowance, at
      the environment's limits (the owner's live 1000 a day and USD 100000, and
      the defaults 5 and USD 10).
  #18 acs_photoreal_usage is asked for the caller's own counts and nothing
      else; no account to leave out is ever sent; the spend never reaches the
      server or the page.
  #19 a start whose answer from fal is lost is UNCERTAIN in the database and
      stays in the day's cap after a restart (this process's memory gone); a
      render this process lost track of becomes UNCERTAIN, not an uncounted
      failure; an uncertain render settles with fal's answer when its request
      id is known, or after 30 minutes (still counted).
  #15 a render's follower stops as soon as its row is gone (the project
      deleted) or unreadable, and asks fal nothing more.
  #4  (and the album path) an album's later views are sent only for an album
      this server opened; one opened by calling the database directly gets
      them FAILED, never sent; one fal request id belongs to one render.

The database's own rules are tested on PostgreSQL in
test_photoreal_ledger_postgres.py.
"""
import copy
from concurrent.futures import ThreadPoolExecutor
import threading
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import acs_photoreal as P  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402
import test_photoreal as T  # noqa: E402
import test_photoreal_album_video as AV  # noqa: E402

PROJECT, ACTOR, OTHER, RENDER, REQUEST = T.PROJECT, T.ACTOR, T.OTHER, T.RENDER, T.REQUEST
ATTACKER = "99999999-9999-4999-8999-999999999999"
NEXT = "55555555-5555-4555-8555-555555555555"
ROOT = HERE.parents[1]
MIGRATION = ROOT / "supabase/migrations/20261130231500_acs_photoreal_ledger.sql"


def restart():
    """A deploy or a crash: a new process with nothing in memory."""
    P.LEDGER.clear()
    P._REQUESTS.clear()
    P._LAST.clear()
    P._SIZES.clear()
    P._FOLLOWING.clear()
    P._OPENED_ALBUMS.clear()


class WorkerCapacity(T.Base):
    def test_refuse_new_work_before_reserving_and_keep_retries_idempotent(self):
        with patch.object(P, "_FOLLOW_WATERMARK", 0), patch.object(P.SPEND, "reserve") as reserve:
            self.refused("PHOTOREAL_PROVIDER_BUSY")
            reserve.assert_not_called()
        self.assertEqual(self.store.rows, {})
        self.assertEqual(self.fal.calls, [])
        self.start()
        with patch.object(P, "_FOLLOW_WATERMARK", 0):
            self.assertEqual(self.start()["render"]["id"], RENDER)
        self.assertEqual(len(self.fal.of("submit")), 1)

    def test_backpressure_defers_only_download(self):
        self.start()
        self.poll()
        self.poll()
        with patch.object(P, "_COLLECTIONS", threading.BoundedSemaphore(0)):
            self.assertEqual(self.poll()["state"], "RUNNING")
            self.assertEqual(len(self.fal.of("download")), 0)
        self.assertEqual(self.poll()["state"], "SUCCEEDED")
        self.assertEqual(len(self.fal.of("submit")), 1)
        self.assertEqual(len(self.fal.of("download")), 1)

    def test_poll_history_is_pruned_without_forgetting_recent_rows(self):
        self.start()
        now = P.time.monotonic()
        P._LAST.update({str(i): now - 5000 for i in range(1024)})
        P._LAST[NEXT] = now
        P.handle(self.store, PROJECT, ACTOR, {"action": "status", "render_id": RENDER})
        self.assertEqual(set(P._LAST), {NEXT, RENDER})
        lock = P._lock(RENDER)
        self.assertIs(P._lock(RENDER), lock)
        self.assertTrue(lock.acquire(False))
        self.assertFalse(P._lock(RENDER).acquire(False))
        lock.release()


class FollowThreads(unittest.TestCase):
    def test_followers_release_capacity_on_exit_and_launch_error(self):
        finish = threading.Event()
        with patch.object(P, "_FOLLOWERS", set()):
            thread = P._spawn(lambda: finish.wait(5))
            try:
                self.assertEqual(len(P._FOLLOWERS), 1)
            finally:
                finish.set()
                thread.join(5)
            self.assertFalse(P._FOLLOWERS)
            with patch.object(threading.Thread, "start", side_effect=RuntimeError):
                self.assertRaises(RuntimeError, P._spawn, lambda: None)
            self.assertFalse(P._FOLLOWERS)


class AlbumCapacity(AV.Base):
    def waiting(self):
        self.view(0)
        self.view(1)
        P.advance(self.store, PROJECT, self.store.rows[AV.ITEMS[0]], force=True)
        self.assertEqual(self.store.rows[AV.ITEMS[0]]["state"], "SUCCEEDED")
        return self.store.rows[AV.ITEMS[1]]

    def test_two_workers_past_the_last_read_only_one_sends(self):
        row = self.waiting()
        barrier, request = threading.Barrier(2), self.store._request

        def racing(method, path, payload=None, prefer=None):
            if path == P.CLAIM_VIEW_RPC:
                barrier.wait(timeout=5)  # both have read RUNNING and neither has an id in memory
            return request(method, path, payload, prefer)

        # Direct calls bypass process-local locks, as on independent instances.
        with patch.object(self.store, "_request", racing), ThreadPoolExecutor(max_workers=2) as workers:
            jobs = [workers.submit(P._send_view, self.store, PROJECT, dict(row), T.KEY,
                                   self.store.rows[AV.ITEMS[0]], (1024, 768)) for _ in range(2)]
            for job in jobs:
                job.result(timeout=8)
        self.assertEqual(self.store.calls.count(("POST", P.CLAIM_VIEW_RPC)), 2)
        self.assertEqual(len(self.fal.of("submit")), 2, "only the lead and one paid view")
        self.assertTrue(row["fal_request_id"])

    def test_missing_or_malformed_claim_reply_never_sends(self):
        row = self.waiting()
        request = self.store._request
        for answer in (None, False, "true", 1, {"ok": True}, PlanError("STORE_UNAVAILABLE", "missing rpc")):
            def broken(method, path, payload=None, prefer=None):
                if path != P.CLAIM_VIEW_RPC:
                    return request(method, path, payload, prefer)
                if isinstance(answer, Exception):
                    raise answer
                return answer
            with patch.object(self.store, "_request", broken):
                P.advance(self.store, PROJECT, dict(row), force=True)
            self.assertEqual(len(self.fal.of("submit")), 1)
            self.assertIsNone(row["album_dispatch_at"])

    def test_lost_claim_reply_cannot_authorize_a_second_worker(self):
        row = self.waiting()
        request = self.store._request

        def lose_reply(method, path, payload=None, prefer=None):
            answer = request(method, path, payload, prefer)
            if path == P.CLAIM_VIEW_RPC:
                raise PlanError("STORE_UNAVAILABLE", "response lost after commit")
            return answer

        with patch.object(self.store, "_request", lose_reply):
            P.advance(self.store, PROJECT, dict(row), force=True)
        restart()
        self.assertTrue(row["album_dispatch_at"])
        self.poll_album()
        row["album_dispatch_at"] = T.iso(P.START_GRACE_S + 1)
        self.poll_album()
        self.assertEqual(row["state"], "UNCERTAIN")
        self.assertEqual(len(self.fal.of("submit")), 1)

    def test_crash_after_post_never_retries_dispatch(self):
        row = self.waiting()
        with patch.object(P, "_record_request", side_effect=RuntimeError("worker exited")):
            with self.assertRaises(RuntimeError):
                P.advance(self.store, PROJECT, dict(row), force=True)
        restart()
        self.assertTrue(row["album_dispatch_at"])
        self.assertIsNone(row["fal_request_id"])
        row["created_at"] = T.iso(P.ALBUM_ITEM_RUN_LIMIT_S + 10)
        with patch.object(P, "paused", return_value="PHOTOREAL_PROVIDER_BUSY"):
            P.advance(self.store, PROJECT, dict(row), force=True)
            self.assertEqual(row["state"], "RUNNING", "grace starts at claim, not creation")
            row["album_dispatch_at"] = T.iso(P.START_GRACE_S + 1)
            P.advance(self.store, PROJECT, dict(row), force=True)
        self.assertEqual(row["state"], "UNCERTAIN")
        self.assertAlmostEqual(self.store.spend(), 0.16)
        self.assertEqual(len(self.fal.of("submit")), 2)

    def test_stale_claim_expiry_or_paused_poll_cannot_fail_a_submitted_view(self):
        row = self.waiting()
        before = dict(row)
        row["album_dispatch_at"] = T.iso(P.START_GRACE_S + 1)
        pending = dict(row)
        P._record(self.store, PROJECT, row["id"], "submitted", request_id="req-remote-01")
        with patch.object(P, "paused", return_value="PHOTOREAL_PROVIDER_BUSY"):
            for stale in (before, pending):
                P.advance(self.store, PROJECT, stale, force=True)
                self.assertEqual(row["state"], "RUNNING")
        self.assertEqual(len(self.fal.of("submit")), 1)

    def test_submit_timeout_retains_the_claim_and_cost(self):
        row = self.waiting()
        self.fal.unreachable["submit"] = P.Unreachable(timeout=True)
        P.advance(self.store, PROJECT, dict(row), force=True)
        restart()
        self.poll_album()
        self.assertTrue(row["album_dispatch_at"])
        self.assertEqual(row["state"], "UNCERTAIN")
        self.assertAlmostEqual(self.store.spend(), 0.16)
        self.assertEqual(len(self.fal.of("submit")), 2)

    def test_expired_unsent_view_never_dispatches_after_the_lead_finishes(self):
        row = self.waiting()
        row["created_at"] = T.iso(P.ALBUM_ITEM_RUN_LIMIT_S + 1)
        self.poll_album()
        self.assertEqual((row["state"], row["error_code"]), ("FAILED", "PHOTOREAL_TIMEOUT"))
        self.assertAlmostEqual(self.store.spend(), 0.08)
        self.assertEqual(len(self.fal.of("submit")), 1)

    def test_delayed_album_poll_does_not_resubmit_a_completed_view(self):
        self.view(0)
        self.view(1)
        stale = copy.deepcopy(self.store.rows[AV.ITEMS[1]])
        self.follow_album()
        self.assertEqual(len(self.fal.of("submit")), 2)
        self.assertNotIn(stale["id"], P._REQUESTS)
        out = P.advance(self.store, PROJECT, stale, force=True)
        self.assertEqual(out["state"], "SUCCEEDED")
        self.assertEqual(len(self.fal.of("submit")), 2)

    def test_missing_or_unreadable_view_cannot_trigger_payment(self):
        self.view(0)
        self.view(1)
        stale = copy.deepcopy(self.store.rows[AV.ITEMS[1]])
        lead = self.store.rows[AV.ITEMS[0]]
        with patch.object(P, "read", side_effect=[None, PlanError("STORE_UNAVAILABLE", "offline")]):
            for _ in range(2):
                P._send_view(self.store, PROJECT, stale, T.KEY, lead, (1024, 768))
        self.assertEqual(len(self.fal.of("submit")), 1)

    def test_an_admitted_album_keeps_its_places_when_followers_busy(self):
        with patch.object(P, "_FOLLOW_WATERMARK", 0), patch.object(P.SPEND, "reserve") as reserve:
            self.refused("PHOTOREAL_PROVIDER_BUSY", self.view, 0)
            reserve.assert_not_called()
        self.view(0)
        with patch.object(P, "_FOLLOW_WATERMARK", 0):
            self.view(1)
        self.assertEqual(len(self.store.rows), 2)
        self.assertEqual(len(self.spawned), 1)


class Writes(T.Base):
    """#4: the server asks; the database writes the row, its price and its moves."""

    def test_a_whole_render_is_written_through_the_two_functions_only(self):
        self.start()
        self.fal.statuses = [(200, {"status": "COMPLETED"})]
        self.assertEqual(self.poll()["state"], "SUCCEEDED")
        writes = [(m, path) for m, path in self.store.calls if path.startswith(P.TABLE) and m != "GET"]
        self.assertEqual(writes, [], "the server never writes the renders table")
        rpcs = [path for m, path in self.store.calls if path.startswith("/rest/v1/rpc/")]
        self.assertEqual(rpcs, [P.BEGIN_RPC, P.RECORD_RPC, P.RECORD_RPC],
                         "recorded RUNNING, then fal's request id, then the stored result")
        [begun] = self.store.begun
        self.assertFalse({k for k in begun if "price" in k or "model" in k or "state" in k or "request" in k})
        row = self.store.rows[RENDER]
        self.assertEqual((row["result_path"], row["fal_request_id"]), (PROJECT + "/" + RENDER + "/render", REQUEST),
                         "the database names the stored result itself")

    def test_the_price_is_the_databases_and_this_process_counts_it(self):
        with patch.dict(T.SETTINGS, {"image_price_usd": 0.1}):
            self.start()
        self.assertEqual(self.store.rows[RENDER]["unit_price_usd"], 0.1)
        self.assertAlmostEqual(P.LEDGER.spend(), 0.1, msg="what the database recorded, not a price of the caller")

    def test_a_move_of_another_members_render_changes_nothing(self):
        self.store.add(RENDER, state="RUNNING", actor=OTHER, request_id=None, age_s=10)
        done = P._end(self.store, PROJECT, self.store.rows[RENDER], "PHOTOREAL_FAILED", spent=False)
        self.assertEqual(self.store.rows[RENDER]["state"], "RUNNING", "only the starter moves a render")
        self.assertEqual(done["state"], "FAILED", "the page is told what this process knows")

    def test_an_account_weighs_on_the_cap_for_at_most_its_allowance(self):
        """An account that writes priced rows itself (through the functions, with
        its own token) counts for no more than an account that used its day."""
        for n in range(200):                                 # forged: "sent", then "failed"
            self.store.add("eeeeeeee-eeee-4eee-8eee-%012d" % n, state="FAILED", actor=ATTACKER,
                           request_id="forged-%08d" % n, price=0.08)
        for n in range(20):
            self.store.add("ffffffff-ffff-4fff-8fff-%012d" % n, state="FAILED", actor=ATTACKER, kind="video",
                           request_id="forged-v%07d" % n, price=0.7, duration=10)
        self.assertAlmostEqual(self.store.spend(), 200 * 0.08 + 20 * 0.7, msg="unbounded, these would close the day")
        self.assertAlmostEqual(self.store.spend(5, 2, 2), 5 * 0.08 + 2 * 0.7)
        self.assertEqual(self.start()["render"]["state"], "RUNNING", "the attacker did not close the day for others")
        with patch.dict("os.environ", {"ACS_PHOTOREAL_DAILY_CAP_USD": "2.0"}):
            # 5 x 0.08 + 2 x 0.70 + this render's 0.08 (now RUNNING) + the next 0.08 = 1.96
            self.store.rows[RENDER]["state"] = "SUCCEEDED"
            self.assertEqual(self.start(render_id=NEXT)["render"]["state"], "RUNNING")


class LiveAndDefaultLimits(T.Base):
    """The environment's limits keep working: the owner's live values and the defaults."""

    def test_the_defaults(self):
        self.start()
        begun = self.store.begun[-1]
        self.assertEqual((begun["p_limit"], begun["p_cap_usd"], begun["p_images"], begun["p_albums"],
                          begun["p_videos"]), (5, 10.0, 5, 2, 2))
        for n in range(4):
            self.store.add("aaaaaaaa-aaaa-4aaa-8aaa-%012d" % n)
        self.store.rows[RENDER]["state"] = "SUCCEEDED"
        self.refused("PHOTOREAL_ACCOUNT_DAILY_LIMIT", render_id=NEXT)
        self.store.extra_spend = 9.95
        self.store.rows.clear()
        P.LEDGER.clear()
        # A new press, a new render id (FB-02 round 4: a refused render's id is never admitted again).
        self.refused("PHOTOREAL_DAILY_CAP_REACHED", render_id="aaaaaaaa-aaaa-4aaa-8aaa-000000009998")

    def test_the_owners_open_site_1000_a_day_and_usd_100000(self):
        env = {"ACS_PHOTOREAL_PER_ACCOUNT_DAILY": "1000", "ACS_PHOTOREAL_DAILY_CAP_USD": "100000"}
        for n in range(998):
            self.store.add("aaaaaaaa-aaaa-4aaa-8aaa-%012d" % n)
        self.store.extra_spend = 5000.0
        with patch.dict("os.environ", env):
            self.assertEqual(self.start()["render"]["state"], "RUNNING", "the 999th of the day")
            begun = self.store.begun[-1]
            self.assertEqual((begun["p_limit"], begun["p_cap_usd"], begun["p_images"]), (1000, 100000.0, 1000))
            self.store.rows[RENDER]["state"] = "SUCCEEDED"
            self.assertEqual(self.start(render_id=NEXT)["render"]["state"], "RUNNING", "the 1000th")
            self.store.rows[NEXT]["state"] = "SUCCEEDED"
            self.refused("PHOTOREAL_ACCOUNT_DAILY_LIMIT", render_id="aaaaaaaa-aaaa-4aaa-8aaa-000000009999")
            listed = P.handle(self.store, PROJECT, ACTOR, {"action": "list"})
            self.assertEqual((listed["per_day"], listed["remaining"]), (1000, 0))


class Uncertain(T.Base):
    """#19: what fal may have charged stays in the cap, in the database."""

    def test_a_lost_answer_is_still_counted_after_a_restart(self):
        with patch.dict("os.environ", {"ACS_PHOTOREAL_DAILY_CAP_USD": "0.12"}):
            self.fal.unreachable["submit"] = P.Unreachable(timeout=True)
            self.assertIn("لم تُحسب من صورك اليوم", self.refused("PHOTOREAL_TIMEOUT"))
            row = self.store.rows[RENDER]
            self.assertEqual((row["state"], row["fal_request_id"]), ("UNCERTAIN", None))
            self.assertTrue(row["submitted_at"], "it was sent")
            restart()
            self.assertEqual(P.LEDGER.spend(), 0, "the new process remembers nothing")
            self.fal.unreachable.clear()
            # 0.08 lost + 0.08 > 0.12: the database still counts the lost one.
            self.assertIn("اكتملت الصور الواقعية المتاحة اليوم",
                          self.refused("PHOTOREAL_DAILY_CAP_REACHED", render_id=NEXT))
        self.assertEqual(len(self.fal.of("submit")), 1, "nothing more was sent")
        self.assertEqual(P.usage(self.store)["account"], 0, "the owner was told it is not counted for them")
        self.assertEqual(P.view(self.store.rows[RENDER])["state"], "FAILED")
        self.assertEqual(self.start(render_id=NEXT)["render"]["state"], "RUNNING",
                         "an uncertain render does not hold the project")

    def test_a_render_this_process_lost_track_of_stays_counted(self):
        self.start()
        self.store.rows[RENDER].update(fal_request_id=None, submitted_at=None)   # the id never reached the row
        restart()                                                               # ... and the process died
        self.store.rows[RENDER]["created_at"] = T.iso(P.START_GRACE_S + 5)
        done = self.poll()
        self.assertEqual(done["state"], "FAILED", "for the owner: failed, not counted for them")
        self.assertEqual(self.store.rows[RENDER]["state"], "UNCERTAIN")
        self.assertAlmostEqual(self.store.spend(), 0.08, msg="it may have been sent: the cap keeps it")

    def test_an_uncertain_render_settles_with_fals_answer_when_its_id_is_known(self):
        self.store.add(RENDER, state="UNCERTAIN", request_id=None, age_s=30, failed_code="PHOTOREAL_TIMEOUT")
        P._REQUESTS[RENDER] = REQUEST
        self.fal.statuses = [(200, {"status": "COMPLETED"})]
        done = self.poll()
        self.assertEqual((done["state"], done["image"]), ("SUCCEEDED", True))
        self.assertEqual(self.store.rows[RENDER]["fal_request_id"], REQUEST)
        self.setUp()
        self.store.add(RENDER, state="UNCERTAIN", request_id=None, age_s=30, failed_code="PHOTOREAL_TIMEOUT")
        P._REQUESTS[RENDER] = REQUEST
        self.fal.statuses = [(200, {"status": "COMPLETED", "error": "boom", "error_type": "x"})]
        self.assertEqual(self.poll()["state"], "FAILED")
        self.assertEqual((self.store.rows[RENDER]["state"], self.store.rows[RENDER]["fal_request_id"]),
                         ("FAILED", REQUEST))
        self.assertAlmostEqual(self.store.spend(), 0.08, msg="fal took it: still counted")

    def test_an_uncertain_render_without_an_id_settles_after_thirty_minutes_still_counted(self):
        self.store.add(RENDER, state="UNCERTAIN", request_id=None, age_s=P.SETTLE_S + 60, failed_code="PHOTOREAL_TIMEOUT")
        self.assertEqual(self.poll()["state"], "FAILED")
        self.assertEqual(self.fal.calls, [], "no request id: nothing to ask fal")
        self.store._request("POST", P.RELEASE_RPC, {"p_project": PROJECT})
        self.assertEqual(self.store.rows[RENDER]["state"], "FAILED")
        self.assertAlmostEqual(self.store.spend(), 0.08, msg="settled, and still in the day's cap: it was sent")

    def test_a_running_render_past_its_deadline_without_an_id_becomes_uncertain(self):
        self.store.add(OTHER, state="RUNNING", request_id=None, age_s=P.STALE_S + 60)
        self.assertEqual(self.start()["render"]["state"], "RUNNING")
        self.assertEqual(self.store.rows[OTHER]["state"], "UNCERTAIN", "released, and still counted")
        self.assertAlmostEqual(self.store.spend(), 0.16)

    def test_an_album_whose_first_view_was_lost_stays_in_the_cap(self):
        album = AV.ALBUM
        self.fal.unreachable["submit"] = P.Unreachable(timeout=True)
        command = {"action": "album", "album_id": album, "render_id": AV.ITEMS[0], "index": 0, "view": "front",
                   "lighting": "day", "view_source": "approved", "revision_id": None,
                   "capture_base64": T.base64.b64encode(AV.CAPTURES[0]).decode("ascii")}
        with self.assertRaises(PlanError) as caught:
            P.handle(self.store, PROJECT, ACTOR, command)
        self.assertEqual(caught.exception.code, "PHOTOREAL_TIMEOUT")
        self.assertEqual(self.store.rows[AV.ITEMS[0]]["state"], "UNCERTAIN")
        self.assertAlmostEqual(self.store.spend(), 0.08)
        self.assertEqual(P.usage(self.store)["albums"], 0, "the album is not counted for the account")


class Usage(T.Base):
    """#18: the server asks for the account's own counts, and gets nothing else."""

    def test_usage_is_the_callers_own_counts_and_no_account_is_named(self):
        self.store.add(OTHER, actor=ATTACKER)
        self.store.add(RENDER)
        counted = P.usage(self.store)
        self.assertEqual(counted, {"account": 1, "albums": 0}, "no tour count is read: tours are not offered")
        self.assertEqual(self.store.usage_payloads, [{}])
        self.assertFalse(hasattr(P, "excluded_accounts"), "the server no longer names accounts to leave out")

    def test_neither_the_page_nor_the_server_sees_the_spend(self):
        self.store.extra_spend = 7.5
        listed = P.handle(self.store, PROJECT, ACTOR, {"action": "list"})
        self.assertNotIn("7.5", T.json.dumps(listed))
        self.assertFalse({k for k in listed if "spend" in k})
        self.start()
        begun = self.store.begun[-1]
        self.assertFalse({k for k in begun if "exclude" in k or "exempt" in k}, "the database's own list, not the caller's")

    def test_a_usage_answer_without_the_callers_count_is_refused(self):
        real = self.store._request

        def answer(method, path, payload=None, prefer=None):
            if path == P.USAGE_RPC:
                return {"spend_usd": 3.0}
            return real(method, path, payload, prefer)
        self.store._request = answer
        with self.assertRaises(PlanError) as caught:
            P.usage(self.store)
        self.assertEqual(caught.exception.code, "STORE_UNAVAILABLE")


class Follower(T.Base):
    """#15: a follower stops as soon as its render is gone or unreadable."""

    def test_the_follower_stops_when_the_project_was_deleted(self):
        self.start()
        self.fal.statuses = [(200, {"status": "IN_PROGRESS"})]
        rounds = []

        def sleeping(seconds):
            rounds.append(seconds)
            if len(rounds) == 2:
                self.store.rows.clear()                      # the project and its renders deleted
        with patch.object(P, "_sleep", sleeping):
            out = P.follow(self.store, PROJECT, copy.deepcopy(self.store.rows[RENDER]))
        self.assertIsNone(out)
        self.assertEqual(len(rounds), 2, "it stopped at the first read after the deletion")
        self.assertEqual(len(self.fal.of("status")), 1, "fal was asked once, before the deletion, never after")
        self.assertEqual(self.fal.of("result") + self.fal.of("download"), [])

    def test_the_follower_stops_when_the_member_can_no_longer_read_it(self):
        self.start()
        real = self.store._request

        def denied(method, path, payload=None, prefer=None):
            if method == "GET" and path.startswith(P.TABLE):
                raise PlanError("PROJECT_ACCESS_DENIED", "Authenticated actor lacks project access")
            return real(method, path, payload, prefer)
        self.store._request = denied
        self.assertIsNone(P.follow(self.store, PROJECT, copy.deepcopy(self.store.rows[RENDER])))
        self.assertEqual(self.fal.of("status"), [])

    def test_a_follower_rides_out_two_failed_reads_and_stops_at_the_third(self):
        self.start()
        real, failing = self.store._request, {"n": 0}

        def flaky(method, path, payload=None, prefer=None):
            if method == "GET" and path.startswith(P.TABLE) and failing["n"]:
                failing["n"] -= 1
                raise PlanError("STORE_UNAVAILABLE", "Supabase plan store is unavailable")
            return real(method, path, payload, prefer)
        self.store._request = flaky
        failing["n"] = 2
        self.fal.statuses = [(200, {"status": "COMPLETED"})]
        done = P.follow(self.store, PROJECT, copy.deepcopy(self.store.rows[RENDER]))
        self.assertEqual(done["state"], "SUCCEEDED", "two failed reads in a row: it carries on")
        self.setUp()
        self.start()
        self.store._request = flaky
        failing["n"] = 3
        self.assertIsNone(P.follow(self.store, PROJECT, copy.deepcopy(self.store.rows[RENDER])))
        self.assertEqual(self.fal.of("status"), [], "fal is never asked without the row as it stands")

    def test_the_album_follower_stops_when_the_album_is_gone_and_keeps_what_was_sent(self):
        command = {"action": "album", "album_id": AV.ALBUM, "render_id": AV.ITEMS[0], "index": 0, "view": "front",
                   "lighting": "day", "view_source": "approved", "revision_id": None,
                   "capture_base64": T.base64.b64encode(AV.CAPTURES[0]).decode("ascii")}
        P.handle(self.store, PROJECT, ACTOR, command)
        self.fal.statuses = [(200, {"status": "IN_PROGRESS"})]
        rounds = []

        def sleeping(seconds):
            rounds.append(seconds)
            if len(rounds) == 2:
                self.store.rows.clear()
        with patch.object(P, "_sleep", sleeping):
            rows = P.follow_album(self.store, PROJECT, AV.ALBUM)
        self.assertEqual(len(rounds), 2)
        self.assertEqual([r["album_index"] for r in rows], [0])
        self.assertEqual(len(self.fal.of("status")), 1)
        self.assertAlmostEqual(P.LEDGER.spend(), 0.08, msg="the view fal took stays counted; the five never sent are released")
        self.assertNotIn(AV.ALBUM, P._FOLLOWING)


class AlbumOpenedAroundTheServer(AV.Base):
    """An album's later views are sent at the platform's cost only for an album
    this server opened through its start path (the limits and the cap checked).
    One opened by calling the database's functions directly gets its later views
    FAILED (PHOTOREAL_ALBUM_UNVERIFIED), never sent to fal; after a restart the
    server's own album goes on once fal confirms its first view's request id."""

    def forge(self, render, index, album=AV.ALBUM):
        """A view written by the member's own token through acs_photoreal_begin,
        around the server (no limit, no cap), with its capture uploaded."""
        payload = dict.fromkeys(T.BEGIN_ARGS)
        payload.update(p_project=PROJECT, p_render=render, p_kind="album_item", p_lighting="day",
                       p_view_source="approved", p_album=album, p_album_index=index, p_view_name=AV.VIEWS[index])
        self.assertTrue(self.store._request("POST", P.BEGIN_RPC, payload)["created"])
        self.bucket.objects[PROJECT + "/" + render + "/capture"] = (AV.CAPTURES[index], "image/png")

    def move(self, render, event, request=None):
        return self.store._request("POST", P.RECORD_RPC, {"p_project": PROJECT, "p_render": render, "p_event": event,
                                                           "p_request_id": request, "p_error_code": None})

    def assert_refused_unsent(self, views, spend):
        self.poll_album()
        self.follow_album()
        for index in views:
            item = next(i for i in self.poll_album()["items"] if i["album_index"] == index)
            self.assertEqual((item["state"], item["error_code"]), ("FAILED", "PHOTOREAL_ALBUM_UNVERIFIED"))
            self.assertIn("لم تُحسب", item["error_message"])
            row = self.store.rows[AV.ITEMS[index]]
            self.assertEqual((row["fal_request_id"], row["submitted_at"]), (None, None), "recorded as never sent")
        self.assertEqual(self.fal.of("submit"), [], "nothing of an album opened around the server is sent to fal")
        self.assertAlmostEqual(self.store.spend(), spend, msg="its later views add nothing to the day's cap")

    def test_an_album_opened_by_calling_the_database_directly_is_never_sent(self):
        self.forge(AV.ITEMS[0], 0)
        self.move(AV.ITEMS[0], "failed")                      # its first view "done", never sent
        for index in (1, 2):
            self.forge(AV.ITEMS[index], index)
        self.assert_refused_unsent((1, 2), 0.0)
        self.assertEqual(self.fal.calls, [], "no request id to check: fal is not even asked")

    def test_a_first_view_with_a_request_id_fal_does_not_know_is_not_trusted(self):
        self.forge(AV.ITEMS[0], 0)
        self.move(AV.ITEMS[0], "submitted", "forged-00000001")
        self.move(AV.ITEMS[0], "succeeded")
        self.forge(AV.ITEMS[1], 1)
        self.fal.status_of["forged-00000001"] = [(404, {"detail": "Request not found"})]
        self.assert_refused_unsent((1,), 0.08)            # the forged first view itself, at the real price
        self.assertEqual({AV.Fal.rid(c["url"]) for c in self.fal.of("status")}, {"forged-00000001"})

    def test_a_request_id_of_another_render_cannot_be_copied_onto_a_first_view(self):
        self.store.add(AV.STILL, request_id="req-still-0001")      # a real render of the member's
        self.forge(AV.ITEMS[0], 0)
        self.assertIsNone(self.move(AV.ITEMS[0], "submitted", "req-still-0001"), "one fal request, one render")
        self.move(AV.ITEMS[0], "failed")
        self.forge(AV.ITEMS[1], 1)
        self.assert_refused_unsent((1,), 0.08)            # the member's real still only

    def test_after_a_restart_the_servers_own_album_goes_on_once_fal_confirms_its_first_view(self):
        self.view(0)
        self.poll_album()                                     # the first view finishes
        self.assertEqual(self.store.rows[AV.ITEMS[0]]["state"], "SUCCEEDED")
        restart()
        before = len(self.fal.of("status"))
        self.view(1)
        self.assertEqual(len(self.fal.of("status")) - before, 1, "fal is asked once about the first view")
        sent = self.fal.of("submit")
        self.assertEqual(len(sent), 2)
        self.assertEqual(sent[1]["body"]["image_urls"],
                         [self.signed(AV.ITEMS[1], "capture"), self.signed(AV.ITEMS[0], "render")])
        self.view(2)
        self.assertEqual(len(self.fal.of("status")) - before, 1, "then the album is the server's again")
        self.assertEqual(len(self.fal.of("submit")), 3)

    def test_when_fal_cannot_say_a_view_waits_and_is_never_sent_unchecked(self):
        self.view(0)
        self.poll_album()
        restart()
        self.fal.unreachable["status"] = P.Unreachable()
        self.view(1)
        self.assertEqual(self.store.rows[AV.ITEMS[1]]["state"], "RUNNING")
        self.assertEqual(len(self.fal.of("submit")), 1, "only the first view was ever sent")
        self.store.rows[AV.ITEMS[1]]["created_at"] = T.iso(P.ALBUM_ITEM_RUN_LIMIT_S + 5)
        item = self.poll_album()["items"][1]
        self.assertEqual((item["state"], item["error_code"]), ("FAILED", "PHOTOREAL_ALBUM_UNVERIFIED"))
        self.assertEqual(len(self.fal.of("submit")), 1)
        self.assertAlmostEqual(self.store.spend(), 0.08, msg="only the first view, which fal took")


class Agreement(unittest.TestCase):
    def test_the_migration_and_the_server_agree(self):
        sql = MIGRATION.read_text(encoding="utf-8")
        self.assertGreater(MIGRATION.name, "20261130210000_acs_photoreal_album_video.sql")
        for needle in ("'fal-ai/nano-banana-2/edit', 0.08, 'fal-ai/kling-video/v2.6/pro/image-to-video', 0.07",
                       "'RUNNING','UNCERTAIN','SUCCEEDED','FAILED'", "drop function if exists public.acs_photoreal_usage(uuid[])",
                       "public.acs_photoreal_begin(", "public.acs_photoreal_record(", "acs_private.acs_photoreal_spend(",
                       "revoke all on table public.acs_photoreal_renders from public, anon, authenticated",
                       "grant select on table public.acs_photoreal_renders to authenticated",
                       "interval '30 minutes'", "interval '25 minutes'", "interval '15 minutes'",
                       "interval '10 minutes'", "acs_private.acs_project_delete_check(p_project uuid)",
                       "'ACS_PROJECT_BUSY'", "p_albums * 6 *", "p_videos * 10 *", "'^[A-Za-z0-9-]{8,80}$'"):
            self.assertIn(needle, sql)
        self.assertNotIn("service_role", sql, "no service key: the member's own token")
        self.assertEqual((P.MODEL["id"], P.MODEL["unit_price_usd"]), ("fal-ai/nano-banana-2/edit", 0.08))
        self.assertFalse(hasattr(P, "VIDEO_MODEL"), "the server sends no tour (owner 2026-12-01); the database keeps its setting")
        self.assertEqual((P.SETTLE_S, P.STALE_S, P.ALBUM_STALE_S), (30 * 60, 15 * 60, 25 * 60))
        self.assertEqual(P.ALBUM_SIZE, 6)
        self.assertEqual(T.SETTINGS, {"image_model": P.MODEL["id"], "image_price_usd": P.MODEL["unit_price_usd"],
                                      "video_model": "fal-ai/kling-video/v2.6/pro/image-to-video",
                                      "video_usd_per_second": 0.07},
                         "the stand-in's settings are the migration's")


if __name__ == "__main__":
    unittest.main()
