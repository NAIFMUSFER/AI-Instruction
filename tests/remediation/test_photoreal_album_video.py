"""«ألبوم صور واقعية» through fal.ai (owner 2026-11-30, acs_photoreal), and «جولة فيديو»
withdrawn (owner 2026-12-01: not suitable): the action is refused before anything
is read, written, counted or sent, and the tours stored before are kept but never
listed, polled or served.

Offline and unpaid, as test_photoreal.py: fal's queue and CDN are a scripted
stand-in behind acs_photoreal._http (a request id per submission, statuses and
results per request), the renders table is a PostgREST stand-in with the rules
of 20261130210000_acs_photoreal_album_video.sql and
20261130231500_acs_photoreal_ledger.sql (one job per project, an album's views
being one job; the rows written only by the begin/record RPCs; the usage counts
per kind; the schema keeps its video columns), and the private bucket is an
in-memory dict. No key, no network, no database. The database's own rules are
tested on PostgreSQL in test_photoreal_album_video_postgres.py; the page in
test_photoreal_album_ui.mjs and test_photoreal_album_video_browser.cjs.
"""
import asyncio
import base64
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import acs_designer_workspace as DW  # noqa: E402
import acs_logging  # noqa: E402
import acs_photoreal as P  # noqa: E402
import acs_workspace_http as H  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402
import test_photoreal as T  # noqa: E402

PROJECT, ACTOR, OTHER, KEY, BASE = T.PROJECT, T.ACTOR, T.OTHER, T.KEY, T.BASE
ALBUM = "a1b2c3d4-0000-4000-8000-000000000001"
AGAIN = "a1b2c3d4-0000-4000-8000-000000000009"   # a new press of the album button
VIEWS = ("front", "rear", "pool", "aerial", "living", "entrance")
ITEMS = ["a1b2c3d4-0000-4000-8000-00000000001%d" % i for i in range(6)]
VIDEO = "b1b2c3d4-0000-4000-8000-000000000001"
STILL = "c1c2c3d4-0000-4000-8000-000000000001"
CDN_IMAGE = "https://v3b.fal.media/files/zebra/render-%s.png"
# A tour stored before 2026-12-01, as the bucket holds it (kept, never served).
MP4 = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + b"\x00" * 4096
CAPTURES = [T.png(1536, 864 - 40 * i) for i in range(6)]


def iso(seconds_ago=0):
    return T.iso(seconds_ago)


class Store(T.Store):
    """acs_photoreal_renders and its RPCs as test_photoreal.Store models them,
    with every kind the schema keeps: the album and video columns, the one-job
    rule of 20261130210000 (an album's views being one job) and the counts per
    kind of 20261130231500."""


class Fal:
    """fal's queue and CDN, scripted per request: each submission gets its own
    request id; statuses and results are looked up by it."""

    def __init__(self):
        self.calls, self.n = [], 0
        self.submit_replies = []              # (status, doc) consumed first, then a fresh request id
        self.status_of = {}                   # request id -> [(status, doc)], the last one repeated
        self.result_of = {}                   # request id -> (status, doc)
        self.downloads = {}                   # url -> (status, bytes)
        self.unreachable = {}

    @staticmethod
    def rid(url):
        return url.split("/requests/", 1)[1].split("/", 1)[0]

    def kind(self, method, url):
        if method == "POST":
            return "submit"
        if url.endswith("/status"):
            return "status"
        if url.startswith(P.QUEUE):
            return "result"
        return "download"

    def __call__(self, method, url, *, headers=None, body=None, timeout, limit):
        kind = self.kind(method, url)
        self.calls.append({"kind": kind, "method": method, "url": url, "headers": dict(headers or {}),
                           "body": json.loads(body) if body else None, "timeout": timeout, "limit": limit})
        if kind in self.unreachable:
            raise self.unreachable[kind]
        if kind == "submit":
            if self.submit_replies:
                status, doc = self.submit_replies.pop(0)
            else:
                self.n += 1
                status, doc = 200, {"status": "IN_QUEUE", "request_id": "req-fal-%04d" % self.n}
        elif kind == "status":
            seq = self.status_of.get(self.rid(url), [(200, {"status": "COMPLETED"})])
            status, doc = seq.pop(0) if len(seq) > 1 else seq[0]
        elif kind == "result":
            rid = self.rid(url)
            status, doc = self.result_of.get(rid, (200, {"images": [{"url": CDN_IMAGE % rid}]}))
        else:
            return self.downloads.get(url, (200, T.RESULT))
        return status, json.dumps(doc).encode("utf-8")

    def of(self, kind):
        return [c for c in self.calls if c["kind"] == kind]


class Base(unittest.TestCase):
    def setUp(self):
        P.LEDGER.clear()
        P.SPEND.MEMORY.reset()            # FB-02: each test starts an empty day in the money ledger
        P._PAUSE.update(until=0.0, code=None)
        for held in (P._REQUESTS, P._LAST, P._SIZES):
            held.clear()
        P._FOLLOWING.clear()
        P._OPENED_ALBUMS.clear()
        self.store, self.bucket, self.fal = Store(), T.Bucket(), Fal()
        self.spawned, self.alerts, self.slept = [], [], []
        for p in (patch.object(P, "_http", self.fal), patch.object(DW, "object_request", self.bucket),
                  patch.object(P, "_spawn", self.spawned.append), patch.object(P, "_sleep", self.slept.append),
                  patch.object(acs_logging, "alert", lambda code, now=None: self.alerts.append(code)),
                  patch.dict("os.environ", {"FAL_KEY": KEY, "ACS_DESIGNER_USER_IDS": ""})):
            p.start()
            self.addCleanup(p.stop)

    def call(self, **command):
        return P.handle(self.store, PROJECT, ACTOR, command)

    def view(self, at, album=ALBUM, render=None, **extra):
        out = {"action": "album", "album_id": album, "render_id": render or ITEMS[at], "index": at,
               "view": VIEWS[at], "lighting": "sunset", "view_source": "approved", "revision_id": "plan_v1",
               "capture_base64": base64.b64encode(CAPTURES[at]).decode("ascii")}
        out.update(extra)
        return P.handle(self.store, PROJECT, ACTOR, out)

    def refused(self, code, fn, *args, **kwargs):
        with self.assertRaises(PlanError) as caught:
            fn(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)
        return str(caught.exception)

    def poll_album(self, album=ALBUM):
        P._LAST.clear()
        return self.call(action="album_status", album_id=album)["album"]

    def follow_album(self, album=ALBUM):
        with patch.object(P, "ALBUM_JOIN_S", 0):
            return P.follow_album(self.store, PROJECT, album)

    def video(self, source=STILL, **extra):
        out = {"action": "video", "render_id": VIDEO, "source_render_id": source, "duration": 5}
        out.update(extra)
        return P.handle(self.store, PROJECT, ACTOR, out)

    def signed(self, render_id, part):
        return BASE + "/storage/v1/object/sign/acs-design-files/" + PROJECT + "/" + render_id + "/" + part + "?token=signed-token"


class Album(Base):
    def test_the_first_view_goes_alone_then_five_carry_it_as_a_reference(self):
        out = self.view(0)
        self.assertEqual((out["album"]["id"], out["album"]["state"], out["album"]["size"]), (ALBUM, "RUNNING", 6))
        [first] = self.fal.of("submit")
        self.assertEqual(first["url"], "https://queue.fal.run/fal-ai/nano-banana-2/edit")
        self.assertEqual(first["body"]["image_urls"], [self.signed(ITEMS[0], "capture")], "the first view alone")
        self.assertNotIn("second image", first["body"]["prompt"])
        self.assertIn("golden-hour sunset", first["body"]["prompt"])
        lead = self.store.rows[ITEMS[0]]
        self.assertEqual((lead["kind"], lead["album_id"], lead["album_index"], lead["view_name"], lead["unit_price_usd"],
                          lead["capture_path"], lead["fal_request_id"]),
                         ("album_item", ALBUM, 0, "front", 0.08, PROJECT + "/" + ITEMS[0] + "/capture", "req-fal-0001"))
        self.assertEqual(self.bucket.objects[PROJECT + "/" + ITEMS[0] + "/capture"], (CAPTURES[0], "image/png"))
        # Views that arrive while the first is still being made are stored and wait.
        self.fal.status_of["req-fal-0001"] = [(200, {"status": "IN_PROGRESS"})]
        for index in (1, 2):
            self.view(index)
        self.assertEqual(len(self.fal.of("submit")), 1, "nothing else is sent before the first is finished")
        self.assertEqual([self.store.rows[ITEMS[i]]["state"] for i in (1, 2)], ["RUNNING", "RUNNING"])
        self.assertIn(PROJECT + "/" + ITEMS[2] + "/capture", self.bucket.objects)
        self.assertEqual(self.poll_album()["state"], "RUNNING")
        # The first is finished: the waiting views go, each with it as the second image.
        self.fal.status_of["req-fal-0001"] = [(200, {"status": "COMPLETED"})]
        self.follow_album_until(lambda: self.store.rows[ITEMS[0]]["state"] == "SUCCEEDED")
        for index in (3, 4, 5):                 # arriving after the first is finished: sent at once
            self.view(index)
        sent = self.fal.of("submit")[1:]
        self.assertEqual(len(sent), 5)
        reference = self.signed(ITEMS[0], "render")
        by_capture = {c["body"]["image_urls"][0]: c["body"] for c in sent}
        for index in range(1, 6):
            body = by_capture[self.signed(ITEMS[index], "capture")]
            self.assertEqual(body["image_urls"], [self.signed(ITEMS[index], "capture"), reference],
                             "view %d carries the first render as its reference" % index)
            self.assertIn("The second image is a finished photorealistic render of another view of this same building",
                          body["prompt"])
            self.assertIn("golden-hour sunset", body["prompt"], "the album's one time of day")
            self.assertEqual(body["aspect_ratio"], P.aspect_ratio(1536, 864 - 40 * index), "each keeps its own framing")
            self.assertEqual((body["num_images"], body["resolution"], body["enable_web_search"]), (1, "1K", False))
        album = self.follow_album()
        self.assertEqual([r["state"] for r in sorted(album, key=lambda r: r["album_index"])], ["SUCCEEDED"] * 6)
        for index in range(6):
            name = PROJECT + "/" + ITEMS[index] + "/render"
            self.assertEqual(self.bucket.objects[name], (T.RESULT, "image/png"))
        status = self.poll_album()
        self.assertEqual((status["state"], [i["view_name"] for i in status["items"]], [i["image"] for i in status["items"]]),
                         ("SUCCEEDED", list(VIEWS), [True] * 6))
        self.assertNotIn("req-fal", json.dumps(status), "the page never sees fal's request ids")
        listed = self.call(action="list")
        self.assertEqual((listed["albums_per_day"], listed["albums_remaining"], listed["remaining"]), (2, 1, 5),
                         "one album of two today; the single images are counted apart")
        self.assertEqual(listed["album_views"], list(VIEWS))
        # Owner 2026-11-30: a limit of 100 a day or more holds nobody in practice:
        # its count left is not told (the server still counts).
        with patch.dict("os.environ", {"ACS_PHOTOREAL_ALBUMS_PER_ACCOUNT_DAILY": "1000", "ACS_PHOTOREAL_PER_ACCOUNT_DAILY": "1000"}):
            listed = self.call(action="list")
        self.assertEqual((listed["albums_per_day"], listed["albums_remaining"], listed["per_day"], listed["remaining"]), (1000, None, 1000, None))
        with patch.dict("os.environ", {"ACS_PHOTOREAL_ALBUMS_PER_ACCOUNT_DAILY": "3"}):
            listed = self.call(action="list")
        self.assertEqual((listed["albums_per_day"], listed["albums_remaining"]), (3, 2), "any other limit, with its own number")

    def follow_album_until(self, done, rounds=5):
        for _ in range(rounds):
            for row in [r for r in self.store.rows.values() if r.get("album_id") == ALBUM and r["state"] == "RUNNING"]:
                P.advance(self.store, PROJECT, copy.deepcopy(row), force=True)
            if done():
                return
        self.fail("not done")

    def test_the_album_is_one_job_of_the_project(self):
        self.view(0)
        self.view(1)
        msg = self.refused("PHOTOREAL_IN_PROGRESS", P.handle, self.store, PROJECT, ACTOR, T.command())
        self.assertEqual(msg, "توجد صور واقعية قيد الإعداد لهذا المشروع. انتظر حتى تكتمل ثم اطلب غيرها.",
                         "no tour is named any more")
        self.refused("PHOTOREAL_IN_PROGRESS", self.view, 0, album="a1b2c3d4-0000-4000-8000-000000000002",
                     render="a1b2c3d4-0000-4000-8000-000000000099")
        self.assertEqual(len(self.fal.of("submit")), 1)

    def test_a_view_failing_leaves_the_others_and_the_album_counts_once(self):
        self.view(0)
        self.fal.result_of["req-fal-0001"] = (200, {"images": [{"url": CDN_IMAGE % "req-fal-0001"}]})
        self.follow_album_until(lambda: self.store.rows[ITEMS[0]]["state"] == "SUCCEEDED")
        for index in range(1, 6):
            self.view(index)
        # fal refuses one view, another's result cannot be fetched.
        self.fal.result_of["req-fal-0003"] = (422, {"detail": [{"type": "content_policy_violation"}]})
        self.fal.downloads[CDN_IMAGE % "req-fal-0005"] = (404, b"")
        self.follow_album()
        status = self.poll_album()
        states = {i["view_name"]: (i["state"], i["error_code"]) for i in status["items"]}
        self.assertEqual(states["rear"], ("SUCCEEDED", None))
        self.assertEqual(states["pool"], ("FAILED", "PHOTOREAL_REFUSED"))
        self.assertEqual(states["living"], ("FAILED", "PHOTOREAL_FAILED"))
        self.assertEqual(status["state"], "SUCCEEDED", "an album with finished views is shown")
        self.assertIn("لم تُحسب", [i for i in status["items"] if i["view_name"] == "pool"][0]["error_message"])
        self.assertEqual(P.usage(self.store)["albums"], 1)
        self.assertEqual(P.LEDGER.account(ACTOR, "album"), 1, "counted once")
        self.assertAlmostEqual(P.LEDGER.spend(), 0.48, msg="fal took all six: the cap counts them")

    def test_a_first_view_fal_refuses_ends_the_album_uncounted(self):
        self.fal.submit_replies = [(429, {"error": "Too many requests"})]
        msg = self.refused("PHOTOREAL_PROVIDER_BUSY", self.view, 0)
        self.assertIn("لم تُحسب", msg)
        self.assertEqual(self.store.rows[ITEMS[0]]["state"], "FAILED")
        self.assertEqual((P.LEDGER.account(ACTOR, "album"), P.LEDGER.spend()), (0, 0),
                         "the album is not counted and the five views held for it are released")
        self.assertEqual(self.alerts, ["PHOTOREAL_PROVIDER_BUSY"])
        self.assertEqual(P.usage(self.store)["albums"], 0)

    def test_if_the_first_fails_the_others_go_without_a_reference(self):
        self.view(0)
        self.fal.status_of["req-fal-0001"] = [(200, {"status": "COMPLETED", "error": "boom", "error_type": "x"})]
        self.view(1)
        self.follow_album_until(lambda: self.store.rows[ITEMS[0]]["state"] == "FAILED")
        self.follow_album_until(lambda: self.store.rows[ITEMS[1]]["fal_request_id"] is not None)
        body = self.fal.of("submit")[-1]["body"]
        self.assertEqual(body["image_urls"], [self.signed(ITEMS[1], "capture")])
        self.assertNotIn("second image", body["prompt"])

    def test_who_may_add_a_view_and_until_when(self):
        self.view(0)
        self.refused("PHOTOREAL_INVALID", self.view, 1, album="a1b2c3d4-0000-4000-8000-000000000077")
        self.store.rows[ITEMS[0]]["created_by"] = OTHER
        self.refused("PHOTOREAL_INVALID", self.view, 1)
        self.store.rows[ITEMS[0]]["created_by"] = ACTOR
        self.store.rows[ITEMS[0]]["created_at"] = iso(P.ALBUM_JOIN_S + 5)
        self.assertIn("انتهى وقت إضافة صور هذا الألبوم", self.refused("PHOTOREAL_ALBUM_CLOSED", self.view, 1))
        self.assertNotIn(ITEMS[1], self.store.rows)
        self.refused("PHOTOREAL_INVALID", self.view, 1, index=6)
        self.refused("PHOTOREAL_INVALID", self.view, 1, view="roof")
        self.refused("PHOTOREAL_INVALID", self.view, 1, index="1")
        self.refused("PHOTOREAL_INVALID", self.view, 0, render=ALBUM)
        self.refused("PHOTOREAL_INVALID", self.view, 0, extra=True)
        # The same view sent twice is one view.
        before = len(self.fal.calls)
        self.assertEqual(self.view(0)["album"]["id"], ALBUM)
        self.assertEqual(len(self.fal.calls), before)

    def test_a_later_view_takes_the_albums_light_and_source(self):
        self.view(0)
        self.view(1, lighting="night", view_source="designer", revision_id="plan_elsewhere")
        row = self.store.rows[ITEMS[1]]
        self.assertEqual((row["lighting"], row["view_source"], row["revision_id"]), ("sunset", "approved", "plan_v1"))

    def test_views_that_never_came_are_released_when_the_album_ends(self):
        self.view(0)
        self.view(1)
        self.assertAlmostEqual(P.LEDGER.spend(), 0.48, msg="the whole album is held when it opens")
        self.follow_album()
        self.assertAlmostEqual(P.LEDGER.spend(), 0.16, msg="two were sent; the four that never came are released")
        self.assertEqual(P.LEDGER.account(ACTOR, "album"), 1)
        self.assertNotIn(ALBUM, P._FOLLOWING)

    def test_a_poll_moves_at_most_two_views(self):
        self.view(0)
        self.follow_album_until(lambda: self.store.rows[ITEMS[0]]["state"] == "SUCCEEDED")
        for index in range(1, 6):
            self.view(index)
        for rid in ("req-fal-%04d" % n for n in range(2, 7)):
            self.fal.status_of[rid] = [(200, {"status": "IN_PROGRESS"})]
        before = len(self.fal.of("status"))
        self.poll_album()
        self.assertEqual((len(self.fal.of("status")) - before, P.ALBUM_POLL_ADVANCE), (2, 2), "a poll is at most two bounded calls")
        self.assertEqual(len(self.spawned), 1, "one background thread follows the album")


class AlbumLimits(Base):
    def test_two_albums_a_day_and_an_album_whose_views_all_failed_is_not_counted(self):
        for n, album in enumerate(("e1000000-0000-4000-8000-000000000001", "e1000000-0000-4000-8000-000000000002")):
            for index in range(2):
                self.store.add("e10000%02d-0000-4000-8000-0000000000%d%d" % (n, n, index), album_id=album,
                               album_index=index, kind="album_item")
        self.store.add("e2000000-0000-4000-8000-000000000001", kind="album_item", album_index=0, state="FAILED",
                       album_id="e2000000-0000-4000-8000-000000000009")
        msg = self.refused("PHOTOREAL_ALBUM_DAILY_LIMIT", self.view, 0)
        self.assertIn("لكل حساب ألبومان يوميًا", msg)
        self.assertEqual((self.fal.calls, ITEMS[0] in self.store.rows), ([], False))
        # One of the two failed whole: room for another.
        for row in self.store.rows.values():
            if row.get("album_id") == "e1000000-0000-4000-8000-000000000002":
                row["state"] = "FAILED"
        # FB-02 round 4: the refused album's id is never admitted again; a new press is a new album.
        self.assertEqual(self.view(0, album=AGAIN)["album"]["state"], "RUNNING")
        listed = self.call(action="list")
        self.assertEqual(listed["albums_remaining"], 0)

    def test_the_cap_holds_six_images_for_an_album(self):
        self.store.extra_spend = 9.6                    # 9.6 + 6 x 0.08 = 10.08
        self.assertIn("اكتملت الصور الواقعية المتاحة اليوم", self.refused("PHOTOREAL_DAILY_CAP_REACHED", self.view, 0))
        self.assertEqual(self.fal.calls, [])
        self.store.extra_spend = 9.52                   # exactly the cap
        self.assertEqual(self.view(0, album=AGAIN)["album"]["state"], "RUNNING")      # a new press

    def test_the_owner_and_qa_are_exempt_and_not_in_the_cap(self):
        self.store.extra_spend = 50.0
        for n in range(3):
            self.store.add("e3000000-0000-4000-8000-00000000000%d" % n, kind="album_item", album_index=0,
                           album_id="e3000000-0000-4000-8000-00000000001%d" % n)
        with patch.dict("os.environ", {"ACS_DESIGNER_USER_IDS": ACTOR}):
            self.assertEqual(self.view(0)["album"]["state"], "RUNNING")
            listed = self.call(action="list")
            self.assertEqual((listed["unlimited"], listed["albums_remaining"]), (True, None))
        self.assertAlmostEqual(P.LEDGER.spend(), 0.0, msg="an exempt account's album is not in the shared cap")

    def test_a_paused_service_sends_no_album(self):
        P._PAUSE.update(until=1e18, code="PHOTOREAL_PROVIDER_CREDIT")
        self.assertIn("من جهتنا", self.refused("PHOTOREAL_PROVIDER_CREDIT", self.view, 0))
        self.assertEqual((self.fal.calls, self.store.rows), ([], {}))


class NoVideo(Base):
    """«جولة فيديو» withdrawn (owner 2026-12-01). The schema and the rows stay
    (no migration, nothing deleted); the server makes, lists, follows and serves
    no tour."""

    def setUp(self):
        super().setUp()
        self.store.add(STILL, request_id="req-still-0001")
        self.store.rows[STILL]["lighting"] = "sunset"

    def nothing_happened(self, rows_before, calls_before=0):
        self.assertEqual(self.fal.calls, [], "fal is never called")
        self.assertEqual(self.store.begun, [], "nothing recorded: acs_photoreal_begin is never called")
        self.assertEqual(len(self.store.calls), calls_before, "nothing read or written in the database")
        self.assertEqual(set(self.store.rows), rows_before)
        self.assertEqual((P.LEDGER.items, self.spawned, self.alerts), ({}, [], []), "nothing counted, followed or alerted")
        self.assertEqual(P._REQUESTS, {})

    def test_the_video_action_is_refused_before_anything(self):
        rows = set(self.store.rows)
        msg = self.refused("PHOTOREAL_VIDEO_UNAVAILABLE", self.video)
        self.assertEqual(msg, "جولات الفيديو غير متاحة.")
        self.nothing_happened(rows)
        # Whatever the command holds: a pair of stills, ten seconds, junk, another account's id.
        end = "c1c2c3d4-0000-4000-8000-000000000002"
        self.store.add(end)
        rows = set(self.store.rows)
        for extra in ({"end_render_id": end, "duration": 10}, {"duration": 7}, {"prompt": "make it fly"},
                      {"source_render_id": "not-a-uuid"}, {"render_id": STILL}):
            with self.subTest(extra=extra):
                self.refused("PHOTOREAL_VIDEO_UNAVAILABLE", self.video, **extra)
        self.refused("PHOTOREAL_VIDEO_UNAVAILABLE", P.handle, self.store, PROJECT, ACTOR, {"action": "video"})
        self.nothing_happened(rows)

    def test_refused_without_a_key_for_an_exempt_account_and_while_paused(self):
        rows = set(self.store.rows)
        with patch.dict("os.environ", {"FAL_KEY": ""}):
            self.refused("PHOTOREAL_VIDEO_UNAVAILABLE", self.video)
        with patch.dict("os.environ", {"ACS_DESIGNER_USER_IDS": ACTOR}):
            self.refused("PHOTOREAL_VIDEO_UNAVAILABLE", self.video)
        P._PAUSE.update(until=1e18, code="PHOTOREAL_PROVIDER_CREDIT")
        self.refused("PHOTOREAL_VIDEO_UNAVAILABLE", self.video)
        self.nothing_happened(rows)

    def test_stored_tours_stay_but_are_never_listed_followed_or_served(self):
        running, done, failed = ("d1000000-0000-4000-8000-00000000000%d" % n for n in range(3))
        self.store.add(done, kind="video", duration=5, price=0.35)
        self.store.add(failed, kind="video", duration=10, price=0.7, state="FAILED")
        self.store.add(running, kind="video", duration=5, price=0.35, state="RUNNING", request_id="req-kling-0001",
                       age_s=30)
        self.bucket.objects[PROJECT + "/" + done + "/video.mp4"] = (MP4, "video/mp4")
        rows = copy.deepcopy(self.store.rows)
        listed = self.call(action="list")
        self.assertEqual([r["id"] for r in listed["renders"]], [STILL], "the still only: no tour is listed")
        self.assertNotIn("video", json.dumps(listed["renders"]))
        self.assertFalse({"videos_per_day", "videos_remaining", "video_durations", "video_end_frame"} & set(listed))
        self.assertEqual(listed["prices"], {"image": 0.08, "album": 0.48}, "no tour price")
        for render in (done, running, failed):
            with self.subTest(render=render):
                self.assertIn("غير متاحة", self.refused("PHOTOREAL_NOT_FOUND", self.call, action="status", render_id=render))
                self.refused("PHOTOREAL_NOT_FOUND", self.call, action="file", render_id=render)
        self.assertEqual(self.fal.calls, [], "a stored tour is never asked of fal")
        self.assertEqual(self.store.rows, rows, "every row as it was: nothing deleted or moved")
        self.assertEqual(self.bucket.objects[PROJECT + "/" + done + "/video.mp4"], (MP4, "video/mp4"), "the file stays")
        self.assertEqual(P.advance(self.store, PROJECT, copy.deepcopy(self.store.rows[running]), force=True)["state"],
                         "RUNNING", "never followed")
        self.assertEqual((self.fal.calls, self.spawned), ([], []))

    def test_the_images_and_albums_keep_their_own_counts_beside_stored_tours(self):
        for n in range(2):
            self.store.add("d2000000-0000-4000-8000-00000000000%d" % n, kind="video", duration=5, price=0.35)
        listed = self.call(action="list")
        self.assertEqual((listed["per_day"], listed["remaining"], listed["albums_per_day"], listed["albums_remaining"]),
                         (5, 4, 2, 2), "the still counts; the stored tours count for no image or album")
        self.assertEqual(P.handle(self.store, PROJECT, ACTOR, T.command())["render"]["state"], "RUNNING")
        self.assertEqual(self.store.begun[-1]["p_videos"], P.VIDEOS_PER_ACCOUNT_DAILY,
                         "the day's cap weighs the stored tours for at most their old allowance, as before")
        self.assertEqual((self.store.begun[-1]["p_duration"], self.store.begun[-1]["p_source"],
                          self.store.begun[-1]["p_end"]), (None, None, None))

    def test_no_tour_model_price_or_request_code_is_left(self):
        for name in ("VIDEO_MODEL", "VIDEO_DURATIONS", "video_price", "video_body", "video_prompt",
                     "VIDEO_NEGATIVE", "VIDEO_RUN_LIMIT_S", "VIDEO_MAX_BYTES", "videos_per_account_daily", "is_mp4"):
            self.assertFalse(hasattr(P, name), name)
        source = (HERE.parents[1] / "acs_photoreal.py").read_text(encoding="utf-8")
        for word in ("kling", "Kling", "video/mp4", "start_image_url", "end_image_url"):
            self.assertNotIn(word, source)
        self.assertEqual(P.prices(), {"image": 0.08, "album": 0.48})


async def authorize(scope, send):
    scope["state"]["authenticated_user_id"] = ACTOR
    return True


class Route(Base):
    def setUp(self):
        super().setUp()
        self.middleware = H.WorkspaceMiddleware(None)
        for p in (patch.object(H.AUTH, "authorize_asgi", authorize),
                  patch.object(H.SESSION, "authenticated_supabase_plan_store", lambda scope: self.store)):
            p.start()
            self.addCleanup(p.stop)

    def http(self, payload):
        return asyncio.run(T.call(self.middleware, payload))

    def test_the_route_serves_albums_and_refuses_videos(self):
        self.store.add(STILL)
        self.fal.status_of["req-fal-0001"] = [(200, {"status": "IN_PROGRESS"})]
        payload = {"action": "album", "album_id": ALBUM, "render_id": ITEMS[0], "index": 0, "view": "front",
                   "lighting": "day", "view_source": "designer", "revision_id": None,
                   "capture_base64": base64.b64encode(CAPTURES[0]).decode("ascii")}
        status, body = self.http(payload)
        self.assertEqual((status, body["album"]["state"]), (200, "RUNNING"))
        status, body = self.http({"action": "album_status", "album_id": ALBUM})
        self.assertEqual(status, 200)
        submits = len(self.fal.of("submit"))
        for state in ("RUNNING", "SUCCEEDED"):
            self.store.rows[ITEMS[0]]["state"] = state
            status, body = self.http({"action": "video", "render_id": VIDEO, "source_render_id": STILL, "duration": 5})
            self.assertEqual((status, body["error"]["code"], body["error"]["message"]),
                             (400, "PHOTOREAL_VIDEO_UNAVAILABLE", "جولات الفيديو غير متاحة."))
        self.assertEqual(len(self.fal.of("submit")), submits)
        self.assertNotIn(VIDEO, self.store.rows)


class Agreement(unittest.TestCase):
    def test_the_migration_the_server_and_the_page_agree(self):
        root = HERE.parents[1]
        sql = (root / "supabase/migrations/20261130210000_acs_photoreal_album_video.sql").read_text(encoding="utf-8")
        for needle in ("'image','album_item','video'", "'front','rear','pool','aerial','living','entrance'",
                       "duration_s in (5, 10)", "/video.mp4'", "interval '25 minutes'", "interval '15 minutes'",
                       "acs_photoreal_renders_one_running", "pg_advisory_xact_lock", "'video/mp4'",
                       "video\\.mp4", "'albums'", "'videos'", "interval '10 minutes'"):
            self.assertIn(needle, sql)
        self.assertEqual(P.ALBUM_VIEWS, VIEWS)
        self.assertEqual((P.ALBUM_STALE_S, P.STALE_S), (25 * 60, 15 * 60))
        self.assertLess(P.ALBUM_ITEM_RUN_LIMIT_S, P.ALBUM_STALE_S)
        self.assertLess(P.ALBUM_JOIN_S, 10 * 60, "the server closes an album before the database does")
        self.assertEqual((P.PER_ACCOUNT_DAILY, P.ALBUMS_PER_ACCOUNT_DAILY, P.VIDEOS_PER_ACCOUNT_DAILY), (5, 2, 2))
        self.assertIn("video", P.KINDS, "a stored tour is still read as one (and left out)")
        page = (root / "public/app/ui/album-views.mjs").read_text(encoding="utf-8")
        order = [page.index("['" + name + "'") for name in VIEWS]
        self.assertEqual(order, sorted(order), "the viewer frames the six views in the server's order")
        import acs_plan_http
        self.assertEqual([acs_plan_http._error_status(c) for c in ("PHOTOREAL_ALBUM_DAILY_LIMIT",
                                                                   "PHOTOREAL_ALBUM_CLOSED",
                                                                   "PHOTOREAL_VIDEO_UNAVAILABLE")], [409, 409, 400])


if __name__ == "__main__":
    unittest.main()
