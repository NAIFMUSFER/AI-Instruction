"""«ألبوم صور واقعية» and «جولة فيديو» through fal.ai (owner 2026-11-30, acs_photoreal).

Offline and unpaid, as test_photoreal.py: fal's queue and CDN are a scripted
stand-in behind acs_photoreal._http (a request id per submission, statuses and
results per request), the renders table is a PostgREST stand-in with the rules
of 20261130210000_acs_photoreal_album_video.sql (one job per project, an album's
views being one job; the columns a member may write; the usage counts per kind),
and the private bucket is an in-memory dict. No key, no network, no database.
The database's own rules are tested on PostgreSQL in
test_photoreal_album_video_postgres.py; the page in test_photoreal_album_ui.mjs
and test_photoreal_album_video_browser.cjs.
"""
import asyncio
import base64
import copy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import unittest
import urllib.parse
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
VIEWS = ("front", "rear", "pool", "aerial", "living", "entrance")
ITEMS = ["a1b2c3d4-0000-4000-8000-00000000001%d" % i for i in range(6)]
VIDEO = "b1b2c3d4-0000-4000-8000-000000000001"
STILL = "c1c2c3d4-0000-4000-8000-000000000001"
CDN_IMAGE = "https://v3b.fal.media/files/zebra/render-%s.png"
CDN_VIDEO = "https://v3b.fal.media/files/b/0a84ab51/output.mp4"
MP4 = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + b"\x00" * 4096
CAPTURES = [T.png(1536, 864 - 40 * i) for i in range(6)]
INSERTABLE = {"id", "project_id", "revision_id", "model", "unit_price_usd", "lighting", "view_source", "capture_path",
              "kind", "album_id", "album_index", "view_name", "duration_s", "source_render_id", "end_render_id"}


def iso(seconds_ago=0):
    return T.iso(seconds_ago)


class Store(T.Store):
    """acs_photoreal_renders as PostgREST answers the member, with the album and
    video columns and the one-job rule of 20261130210000."""

    def add(self, render_id, state="SUCCEEDED", actor=ACTOR, age_s=60, request_id=T.REQUEST, project=PROJECT,
            kind="image", album_id=None, album_index=None, price=0.08, duration=None, failed_code=None):
        super().add(render_id, state=state, actor=actor, age_s=age_s, request_id=request_id, project=project)
        row = self.rows[render_id]
        row.update(kind=kind, album_id=album_id, album_index=album_index,
                   view_name=VIEWS[album_index] if album_index is not None else None, duration_s=duration,
                   source_render_id=None, end_render_id=None, unit_price_usd=price,
                   error_code=failed_code if state == "FAILED" else None)
        if kind == "video":
            row.update(capture_path=None, model=P.VIDEO_MODEL["id"],
                       result_path=project + "/" + render_id + "/video.mp4" if state == "SUCCEEDED" else None)
        return row

    def _request(self, method, path, payload=None, prefer=None):
        split = urllib.parse.urlsplit(path)
        if split.path == "/rest/v1/rpc/acs_photoreal_usage":
            with self.lock:
                self.calls.append((method, path))
                self.exclude_seen.append(payload["p_exclude"])
                cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
                recent = [r for r in self.rows.values() if datetime.fromisoformat(r["created_at"]) > cutoff]
                mine = [r for r in recent if r["created_by"] == self.actor and r["state"] != "FAILED"]
                return {"account": sum(1 for r in mine if r.get("kind", "image") == "image"),
                        "albums": len({r["album_id"] for r in mine if r.get("kind") == "album_item"}),
                        "videos": sum(1 for r in mine if r.get("kind") == "video"),
                        "spend_usd": self.extra_spend + sum(
                            r["unit_price_usd"] for r in recent if r["created_by"] not in payload["p_exclude"]
                            and not (r["state"] == "FAILED" and r["fal_request_id"] is None))}
        return super()._request(method, path, payload, prefer)

    def _table(self, method, query, payload):
        def match(row):
            for key in ("project_id", "id", "state", "album_id"):
                if key in query and str(row.get(key)) != query[key][3:]:
                    return False
            return True
        if method == "GET":
            found = [r for r in self.rows.values() if match(r)]
            if query.get("order", "").startswith("album_index"):
                found.sort(key=lambda r: r.get("album_index") or 0)
            else:
                found.sort(key=lambda r: r["created_at"], reverse=True)
            return [copy.deepcopy(r) for r in found][:int(query.get("limit", 100))]
        if method == "POST":
            if payload["id"] in self.rows:
                return []
            assert set(payload) <= INSERTABLE, "only the columns the member may insert: %s" % set(payload)
            kind = payload.get("kind", "image")
            for r in self.rows.values():
                if r["project_id"] == payload["project_id"] and r["state"] == "RUNNING" and (
                        payload.get("album_id") is None or r.get("album_id") != payload.get("album_id")):
                    raise PlanError("PHOTOREAL_IN_PROGRESS", "Another photoreal render is running for this project")
            if kind == "album_item":
                assert payload["capture_path"] == payload["project_id"] + "/" + payload["id"] + "/capture"
                assert 0 <= payload["album_index"] < 6 and payload["view_name"] in VIEWS
                if any(r.get("album_id") == payload["album_id"] and r.get("album_index") == payload["album_index"]
                       for r in self.rows.values()):
                    raise PlanError("STORE_UNAVAILABLE", "duplicate view")
            if kind == "video":
                assert "capture_path" not in payload and payload["duration_s"] in (5, 10)
                source = self.rows.get(payload["source_render_id"])
                assert source and source["project_id"] == payload["project_id"] and source["state"] == "SUCCEEDED"
            row = dict({"kind": "image", "album_id": None, "album_index": None, "view_name": None, "duration_s": None,
                        "source_render_id": None, "end_render_id": None, "capture_path": None}, **payload)
            row.update(created_by=self.actor, state="RUNNING", fal_request_id=None, result_path=None, error_code=None,
                       created_at=iso(), submitted_at=None, finished_at=None)
            self.rows[row["id"]] = row
            return [copy.deepcopy(row)]
        return super()._table(method, query, payload)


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
            default = ({"video": {"url": CDN_VIDEO, "content_type": "video/mp4", "file_name": "output.mp4"}}
                       if "/kling-video/" in url else {"images": [{"url": CDN_IMAGE % rid}]})
            status, doc = self.result_of.get(rid, (200, default))
        else:
            return self.downloads.get(url, (200, MP4 if url == CDN_VIDEO else T.RESULT))
        return status, json.dumps(doc).encode("utf-8")

    def of(self, kind):
        return [c for c in self.calls if c["kind"] == kind]


class Base(unittest.TestCase):
    def setUp(self):
        P.LEDGER.clear()
        P._PAUSE.update(until=0.0, code=None)
        for held in (P._REQUESTS, P._LAST, P._SIZES):
            held.clear()
        P._FOLLOWING.clear()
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

    def poll(self, render_id):
        P._LAST.clear()
        return self.call(action="status", render_id=render_id)["render"]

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
        self.assertIn("قيد الإعداد", msg)
        self.store.add(STILL)
        self.refused("PHOTOREAL_IN_PROGRESS", self.video)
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
        self.assertEqual(self.view(0)["album"]["state"], "RUNNING")
        listed = self.call(action="list")
        self.assertEqual(listed["albums_remaining"], 0)

    def test_the_cap_holds_six_images_for_an_album(self):
        self.store.extra_spend = 9.6                    # 9.6 + 6 x 0.08 = 10.08
        self.assertIn("اكتملت الصور الواقعية المتاحة اليوم", self.refused("PHOTOREAL_DAILY_CAP_REACHED", self.view, 0))
        self.assertEqual(self.fal.calls, [])
        self.store.extra_spend = 9.52                   # exactly the cap
        self.assertEqual(self.view(0)["album"]["state"], "RUNNING")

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


class Video(Base):
    def setUp(self):
        super().setUp()
        self.store.add(STILL, request_id="req-still-0001")
        self.store.rows[STILL]["lighting"] = "sunset"

    def test_kling_gets_the_still_as_the_first_frame_audio_off(self):
        out = self.video()
        self.assertEqual((out["render"]["kind"], out["render"]["state"], out["render"]["duration_s"]), ("video", "RUNNING", 5))
        [sent] = self.fal.of("submit")
        self.assertEqual(sent["url"], "https://queue.fal.run/fal-ai/kling-video/v2.6/pro/image-to-video")
        self.assertEqual(sent["headers"]["Authorization"], "Key " + KEY)
        self.assertEqual(sent["headers"]["X-Fal-Store-IO"], "0")
        body = sent["body"]
        self.assertEqual(set(body), {"prompt", "start_image_url", "duration", "negative_prompt", "generate_audio"})
        self.assertEqual((body["start_image_url"], body["duration"], body["generate_audio"]),
                         (self.signed(STILL, "render"), "5", False), "the still the owner has; no audio (half the price)")
        for words in ("Slow, smooth cinematic camera move", "gentle orbit around exactly this building",
                      "slow dolly forward", "do not change shape or position", "only the camera moves",
                      "Do not add any new buildings, people, cars, animals, text, logos or watermarks"):
            self.assertIn(words, body["prompt"])
        for words in ("distort", "warping", "morphing", "changing geometry", "new buildings", "people", "text"):
            self.assertIn(words, body["negative_prompt"])
        row = self.store.rows[VIDEO]
        self.assertEqual((row["kind"], row["model"], row["unit_price_usd"], row["duration_s"], row["source_render_id"],
                          row["capture_path"], row["lighting"], row["fal_request_id"]),
                         ("video", "fal-ai/kling-video/v2.6/pro/image-to-video", 0.35, 5, STILL, None, "sunset",
                          "req-fal-0001"))
        self.assertEqual(len(self.spawned), 1, "followed in the background")

    def test_the_model_and_its_prices_are_one_constant(self):
        self.assertEqual(P.VIDEO_MODEL, {"id": "fal-ai/kling-video/v2.6/pro/image-to-video", "usd_per_second": 0.07})
        self.assertEqual((P.video_price(5), P.video_price(10), P.album_price()), (0.35, 0.7, 0.48))
        self.assertEqual(P.prices(), {"image": 0.08, "album": 0.48, "video": {"5": 0.35, "10": 0.7}})
        self.assertEqual(P.status_url("r-12345678", P.VIDEO_MODEL["id"]),
                         "https://queue.fal.run/fal-ai/kling-video/requests/r-12345678/status")
        self.assertEqual(P.result_url("r-12345678", P.VIDEO_MODEL["id"]),
                         "https://queue.fal.run/fal-ai/kling-video/requests/r-12345678")

    def test_from_the_front_to_the_pool_and_ten_seconds(self):
        end = "c1c2c3d4-0000-4000-8000-000000000002"
        self.store.add(end)
        self.video(end_render_id=end, duration=10)
        body = self.fal.of("submit")[0]["body"]
        self.assertEqual((body["start_image_url"], body["end_image_url"], body["duration"]),
                         (self.signed(STILL, "render"), self.signed(end, "render"), "10"))
        self.assertIn("from the first view of this building to its last view", body["prompt"])
        row = self.store.rows[VIDEO]
        self.assertEqual((row["end_render_id"], row["unit_price_usd"], row["duration_s"]), (end, 0.7, 10))

    def test_polls_follow_the_queue_and_store_the_mp4(self):
        self.video()
        self.fal.status_of["req-fal-0001"] = [(200, {"status": "IN_QUEUE", "queue_position": 3}),
                                              (200, {"status": "IN_PROGRESS"}), (200, {"status": "IN_PROGRESS"}),
                                              (200, {"status": "COMPLETED"})]
        for _ in range(3):
            self.assertEqual(self.poll(VIDEO)["state"], "RUNNING")
        done = self.poll(VIDEO)
        self.assertEqual((done["state"], done["video"], done["image"]), ("SUCCEEDED", True, False))
        status = self.fal.of("status")[0]
        self.assertEqual(status["url"], "https://queue.fal.run/fal-ai/kling-video/requests/req-fal-0001/status")
        self.assertLessEqual(status["timeout"], 10)
        download = self.fal.of("download")[0]
        self.assertEqual((download["url"], download["headers"]), (CDN_VIDEO, {}), "the key never goes to the CDN")
        self.assertEqual((download["limit"], download["timeout"]), (40 * 1024 * 1024, P.VIDEO_DOWNLOAD_TIMEOUT_S))
        name = PROJECT + "/" + VIDEO + "/video.mp4"
        self.assertEqual(self.bucket.objects[name], (MP4, "video/mp4"))
        self.assertEqual(self.store.rows[VIDEO]["result_path"], name)
        served = self.call(action="file", render_id=VIDEO)
        self.assertEqual((served["media_type"], base64.b64decode(served["data_base64"])), ("video/mp4", MP4))
        self.assertEqual(self.call(action="list")["videos_remaining"], 1)

    def test_the_background_thread_asks_at_bounded_intervals_and_stops_at_the_limit(self):
        self.video()
        self.fal.status_of["req-fal-0001"] = [(200, {"status": "IN_PROGRESS"})]

        def sleeping(seconds):
            self.slept.append(seconds)
            if len(self.slept) == 4:              # the clip has now run past its limit
                self.store.rows[VIDEO]["created_at"] = iso(P.VIDEO_RUN_LIMIT_S[5] + 1)
        with patch.object(P, "_sleep", sleeping):
            done = P.follow(self.store, PROJECT, self.store.rows[VIDEO])
        self.assertEqual((done["state"], done["error_code"]), ("FAILED", "PHOTOREAL_TIMEOUT"))
        self.assertEqual(set(self.slept), {P.VIDEO_FOLLOW_EVERY_S}, "one status read every few seconds")
        self.assertEqual(len(self.fal.of("status")), 3, "one bounded call per round, none after the limit")
        self.assertIn("PHOTOREAL_TIMEOUT", self.alerts)
        self.assertEqual((P.VIDEO_RUN_LIMIT_S[5], P.VIDEO_RUN_LIMIT_S[10]), (360, 540))
        self.assertIn("جولة الفيديو وقتًا أطول", P.view(self.store.rows[VIDEO])["error_message"])
        self.assertEqual(P.LEDGER.account(ACTOR, "video"), 0, "a clip that timed out is not counted for the account")
        self.assertAlmostEqual(P.LEDGER.spend(), 0.35, msg="fal took it: its price stays in the day's cap")

    def test_a_ten_second_clip_gets_its_longer_limit(self):
        self.store.add(VIDEO, state="RUNNING", kind="video", duration=10, price=0.7, request_id="req-fal-0009",
                       age_s=P.VIDEO_RUN_LIMIT_S[5] + 30)
        self.fal.status_of["req-fal-0009"] = [(200, {"status": "IN_PROGRESS"})]
        self.assertEqual(self.poll(VIDEO)["state"], "RUNNING", "10 s: not closed at 6 minutes")
        self.store.rows[VIDEO]["created_at"] = iso(P.VIDEO_RUN_LIMIT_S[10] + 1)
        self.assertEqual(self.poll(VIDEO)["error_code"], "PHOTOREAL_TIMEOUT")

    def test_a_result_that_is_not_an_mp4_or_not_on_fals_cdn_fails(self):
        self.video()
        self.fal.downloads[CDN_VIDEO] = (200, b"<html>not a video</html>")
        done = self.poll(VIDEO)
        self.assertEqual((done["state"], done["error_code"]), ("FAILED", "PHOTOREAL_FAILED"))
        self.assertIn("تعذّر إعداد جولة الفيديو", done["error_message"])
        self.assertNotIn(PROJECT + "/" + VIDEO + "/video.mp4", self.bucket.objects)
        self.setUp()
        self.video()
        self.fal.result_of["req-fal-0001"] = (200, {"video": {"url": "https://169.254.169.254/x.mp4"}})
        self.assertEqual(self.poll(VIDEO)["state"], "FAILED")
        self.assertEqual(self.fal.of("download"), [])

    def test_only_a_finished_still_of_the_project_starts_a_video(self):
        running = "c1c2c3d4-0000-4000-8000-000000000003"
        self.store.add(running, state="FAILED")
        for source in (running, "c1c2c3d4-0000-4000-8000-000000000404"):
            self.assertIn("اختر صورة واقعية مكتملة", self.refused("PHOTOREAL_SOURCE_INVALID", self.video, source=source))
        old = "c1c2c3d4-0000-4000-8000-000000000005"
        self.store.add(old, kind="video", price=0.35, duration=5)
        self.refused("PHOTOREAL_SOURCE_INVALID", self.video, source=old)
        self.refused("PHOTOREAL_INVALID", self.video, duration=7)
        self.refused("PHOTOREAL_INVALID", self.video, duration="5")
        self.refused("PHOTOREAL_INVALID", self.video, end_render_id=STILL)
        self.refused("PHOTOREAL_INVALID", self.video, render_id=STILL)
        self.refused("PHOTOREAL_INVALID", self.video, prompt="make it fly")
        self.assertEqual(self.fal.calls, [])
        self.assertNotIn(VIDEO, self.store.rows)

    def test_an_album_view_starts_a_video_too(self):
        self.store.add(ITEMS[0], kind="album_item", album_id=ALBUM, album_index=0)
        self.video(source=ITEMS[0])
        self.assertEqual(self.fal.of("submit")[0]["body"]["start_image_url"], self.signed(ITEMS[0], "render"))


class VideoLimits(Base):
    def setUp(self):
        super().setUp()
        self.store.add(STILL)

    def test_two_videos_a_day_a_failed_one_not_counted(self):
        self.store.add("d1000000-0000-4000-8000-000000000001", kind="video", duration=5, price=0.35)
        self.store.add("d1000000-0000-4000-8000-000000000002", kind="video", duration=5, price=0.35, state="FAILED")
        self.assertEqual(self.video()["render"]["state"], "RUNNING", "the second of the day")
        self.store.rows[VIDEO]["state"] = "SUCCEEDED"
        msg = self.refused("PHOTOREAL_VIDEO_DAILY_LIMIT", self.video, render_id="d1000000-0000-4000-8000-000000000003")
        self.assertIn("لكل حساب جولتا فيديو يوميًا", msg)
        self.assertEqual(len(self.fal.of("submit")), 1)
        self.assertEqual(P.handle(self.store, PROJECT, ACTOR, T.command())["render"]["state"], "RUNNING",
                         "the images keep their own count")

    def test_the_cap_counts_the_clips_price(self):
        self.store.extra_spend = 9.4                     # 9.4 + 0.70 > 10, 9.4 + 0.35 fits
        self.refused("PHOTOREAL_DAILY_CAP_REACHED", self.video, duration=10)
        self.assertEqual(self.video(duration=5)["render"]["state"], "RUNNING")

    def test_each_refusal_of_fal_is_said_of_the_video_and_not_counted(self):
        for reply, code in (((401, {"detail": "Invalid API key"}), "PHOTOREAL_PROVIDER_KEY"),
                            ((402, {"detail": "Payment required"}), "PHOTOREAL_PROVIDER_CREDIT"),
                            ((429, {"error": "Too many requests"}), "PHOTOREAL_PROVIDER_BUSY"),
                            ((503, {"detail": "no runner"}), "PHOTOREAL_PROVIDER_BUSY"),
                            ((422, {"detail": [{"type": "content_policy_violation"}]}), "PHOTOREAL_REFUSED")):
            with self.subTest(code=code, status=reply[0]):
                self.setUp()
                self.fal.submit_replies = [reply]
                msg = self.refused(code, self.video)
                self.assertTrue(any("؀" <= ch <= "ۿ" for ch in msg))
                for leaked in ("Invalid", "Payment", "runner", "content_policy"):
                    self.assertNotIn(leaked, msg)
                if code == "PHOTOREAL_PROVIDER_BUSY":
                    self.assertIn("لم تُحسب من جولاتك اليوم", msg)
                self.assertEqual(self.store.rows[VIDEO]["state"], "FAILED")
                self.assertEqual((P.LEDGER.account(ACTOR, "video"), P.LEDGER.spend()), (0, 0))
                self.assertEqual(P.paused(), code if code in P.OPERATOR_CODES else None,
                                 "a key or credit refusal pauses everything for 10 minutes")

    def test_a_submit_timeout_keeps_the_price_in_the_cap(self):
        self.fal.unreachable["submit"] = P.Unreachable(timeout=True)
        self.assertIn("جولة الفيديو وقتًا أطول", self.refused("PHOTOREAL_TIMEOUT", self.video))
        self.assertAlmostEqual(P.LEDGER.spend(), 0.35)
        self.assertEqual(P.LEDGER.account(ACTOR, "video"), 0)

    def test_without_a_key_nothing_happens(self):
        with patch.dict("os.environ", {"FAL_KEY": ""}):
            self.refused("PHOTOREAL_NOT_CONFIGURED", self.video)
            self.refused("PHOTOREAL_NOT_CONFIGURED", self.view_zero)
        self.assertEqual(self.fal.calls, [])

    def view_zero(self):
        return Base.view(self, 0)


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

    def test_the_route_serves_albums_and_videos_with_their_statuses(self):
        self.store.add(STILL)
        self.fal.status_of["req-fal-0001"] = [(200, {"status": "IN_PROGRESS"})]
        payload = {"action": "album", "album_id": ALBUM, "render_id": ITEMS[0], "index": 0, "view": "front",
                   "lighting": "day", "view_source": "designer", "revision_id": None,
                   "capture_base64": base64.b64encode(CAPTURES[0]).decode("ascii")}
        status, body = self.http(payload)
        self.assertEqual((status, body["album"]["state"]), (200, "RUNNING"))
        status, body = self.http({"action": "album_status", "album_id": ALBUM})
        self.assertEqual(status, 200)
        status, body = self.http({"action": "video", "render_id": VIDEO, "source_render_id": STILL, "duration": 5})
        self.assertEqual((status, body["error"]["code"]), (409, "PHOTOREAL_IN_PROGRESS"))
        self.store.rows[ITEMS[0]]["state"] = "FAILED"
        status, body = self.http({"action": "video", "render_id": VIDEO, "source_render_id": ITEMS[0], "duration": 5})
        self.assertEqual((status, body["error"]["code"]), (400, "PHOTOREAL_SOURCE_INVALID"), "a failed view is no start")
        for n in range(2):
            self.store.add("d2000000-0000-4000-8000-00000000000%d" % n, kind="video", duration=5, price=0.35)
        status, body = self.http({"action": "video", "render_id": VIDEO, "source_render_id": STILL, "duration": 5})
        self.assertEqual((status, body["error"]["code"]), (409, "PHOTOREAL_VIDEO_DAILY_LIMIT"))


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
        self.assertLess(max(P.VIDEO_RUN_LIMIT_S.values()), P.STALE_S)
        self.assertLess(P.ALBUM_JOIN_S, 10 * 60, "the server closes an album before the database does")
        self.assertEqual((P.PER_ACCOUNT_DAILY, P.ALBUMS_PER_ACCOUNT_DAILY, P.VIDEOS_PER_ACCOUNT_DAILY), (5, 2, 2))
        self.assertLessEqual(P.VIDEO_MAX_BYTES, 41943040, "within the bucket's own limit")
        page = (root / "public/app/ui/album-views.mjs").read_text(encoding="utf-8")
        order = [page.index("['" + name + "'") for name in VIEWS]
        self.assertEqual(order, sorted(order), "the viewer frames the six views in the server's order")
        import acs_plan_http
        self.assertEqual([acs_plan_http._error_status(c) for c in ("PHOTOREAL_ALBUM_DAILY_LIMIT",
                                                                   "PHOTOREAL_VIDEO_DAILY_LIMIT",
                                                                   "PHOTOREAL_ALBUM_CLOSED",
                                                                   "PHOTOREAL_SOURCE_INVALID")], [409, 409, 409, 400])


if __name__ == "__main__":
    unittest.main()
