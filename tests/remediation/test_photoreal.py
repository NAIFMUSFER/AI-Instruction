"""AI photoreal stills of the 3D view, through fal.ai (owner 2026-11-30, acs_photoreal).

Offline and unpaid: fal's queue and CDN are a scripted stand-in behind the
module's one transport function (acs_photoreal._http), the renders table and its
RPCs are a PostgREST stand-in with the migrations' rules (the member reads the
rows; acs_photoreal_begin / _record / _usage / _release_stale write and count
them as 20261130231500_acs_photoreal_ledger.sql does), and the private bucket is
an in-memory dict behind acs_designer_workspace.object_request. No key, no
network, no database. The database's own rules are tested on PostgreSQL in
test_photoreal_postgres.py; the page in test_photoreal_ui.mjs and
test_photoreal_browser.cjs.
"""
import asyncio
import base64
import copy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import struct
import sys
import threading
import unittest
import urllib.parse
import zlib
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import acs_designer_workspace as DW  # noqa: E402
import acs_logging  # noqa: E402
import acs_photoreal as P  # noqa: E402
import acs_workspace_http as H  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402

REAL_ALERT = acs_logging.alert

PROJECT = "11111111-1111-4111-8111-111111111111"
ACTOR = "22222222-2222-4222-8222-222222222222"
OTHER = "33333333-3333-4333-8333-333333333333"
RENDER = "44444444-4444-4444-8444-444444444444"
# FB-02 round 4: a start refused after its hold was taken released it, and a
# render id is never admitted again; the page sends a new id with a new press.
AGAIN = "44444444-4444-4444-8444-444444444445"
KEY = "fal-test-key-not-real"
SERVER_KEY = "synthetic-server-write-key-" + "0" * 16      # the server's own, never a member's
REQUEST = "019a1b2c-3d4e-7f80-9a1b-2c3d4e5f6a7b"
CDN = "https://v3b.fal.media/files/zebra/render.png"
BASE = "https://hyheddnhndhcsugkaerx.supabase.co"


def png(width, height, extra=b""):
    """A real PNG of the given size (grey), with an optional extra chunk."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)
    rows = b"".join(b"\0" + b"\x80" * (width * 3) for _ in range(height))
    out = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    if extra:
        out += chunk(b"tEXt", extra)
    return out + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b"")


CAPTURE = png(1536, 864)
RESULT = png(1024, 576)


def iso(seconds_ago=0):
    return (datetime.now(timezone.utc) - timedelta(seconds=seconds_ago)).isoformat()


VIEWS = ("front", "rear", "pool", "aerial", "living", "entrance")
SETTINGS = {"image_model": "fal-ai/nano-banana-2/edit", "image_price_usd": 0.08,
            "video_model": "fal-ai/kling-video/v2.6/pro/image-to-video", "video_usd_per_second": 0.07}
BEGIN_ARGS = {"p_project", "p_render", "p_kind", "p_lighting", "p_view_source", "p_revision", "p_album", "p_album_index",
              "p_view_name", "p_duration", "p_source", "p_end", "p_limit", "p_cap_usd", "p_images", "p_albums",
              "p_videos"}


def _when(value):
    return datetime.fromisoformat(value)


class Store:
    """acs_photoreal_renders as PostgREST answers the signed-in member after
    20261130231500_acs_photoreal_ledger.sql (the migration's rules, in memory):
    the member reads the rows and never writes them (a table write fails the
    test); acs_photoreal_begin writes a RUNNING row with the model and price of
    the database's settings, one job per project, the limits it is passed and
    the day's cap against the platform's spend (never returned), each account
    counted for at most its allowance and the database's exempt accounts left
    out; acs_photoreal_record moves the starter's own row (request id written
    once); acs_photoreal_usage returns the caller's own counts;
    acs_photoreal_release_stale frees jobs past their deadline. ``extra_spend``
    stands for the counted renders of other accounts."""

    _base = BASE

    def __init__(self, actor=ACTOR):
        self.actor, self.rows, self.calls, self.lock = actor, {}, [], threading.Lock()
        self.revisions, self.member, self.role, self.extra_spend = {"plan_v1"}, True, "editor", 0.0
        self.signed, self.begun, self.usage_payloads, self.exempt = [], [], [], set()

    def _headers(self):
        return {"Authorization": "Bearer member-token", "apikey": "publishable"}

    def add(self, render_id, state="SUCCEEDED", actor=ACTOR, age_s=60, request_id="", project=PROJECT,
            kind="image", album_id=None, album_index=None, price=0.08, duration=None, failed_code=None):
        """A row as the database holds it (a fixture written as the RPCs would);
        each fixture carries its own request id unless one is named (None: never sent)."""
        if request_id == "":
            request_id = "fixture-" + render_id
        sent = request_id is not None or state == "UNCERTAIN"
        row = {"id": render_id, "project_id": project, "created_by": actor, "state": state, "model": P.MODEL["id"],
               "unit_price_usd": price, "lighting": "day", "view_source": "approved", "revision_id": None,
               "fal_request_id": request_id, "capture_path": project + "/" + render_id + "/capture",
               "result_path": project + "/" + render_id + "/render" if state == "SUCCEEDED" else None,
               "error_code": failed_code if state in ("FAILED", "UNCERTAIN") else None, "created_at": iso(age_s),
               "submitted_at": iso(age_s) if sent else None, "album_dispatch_at": None,
               "finished_at": iso(age_s) if state not in ("RUNNING",) else None,
               "kind": kind, "album_id": album_id, "album_index": album_index,
               "view_name": VIEWS[album_index] if album_index is not None else None, "duration_s": duration,
               "source_render_id": None, "end_render_id": None}
        if kind == "video":
            row.update(capture_path=None, model=SETTINGS["video_model"],
                       result_path=project + "/" + render_id + "/video.mp4" if state == "SUCCEEDED" else None)
        self.rows[render_id] = row
        return row

    # ── what the database counts ───────────────────────────────────────────
    def recent(self):
        cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
        return [r for r in self.rows.values() if _when(r["created_at"]) > cutoff]

    def own(self, account, kind):
        mine = [r for r in self.recent() if r["created_by"] == account and r["state"] in ("RUNNING", "SUCCEEDED")]
        if kind == "album":
            return len({r["album_id"] for r in mine if r["kind"] == "album_item"})
        return sum(1 for r in mine if r["kind"] == kind)

    def spend(self, images=None, albums=None, videos=None):
        """acs_private.acs_photoreal_spend, plus the other accounts' renders."""
        allowance = {"image": None if images is None else images * SETTINGS["image_price_usd"],
                     "album_item": None if albums is None else albums * 6 * SETTINGS["image_price_usd"],
                     "video": None if videos is None else videos * 10 * SETTINGS["video_usd_per_second"]}
        spent = {}
        for r in self.recent():
            if r["state"] == "FAILED" and r["fal_request_id"] is None and r["submitted_at"] is None:
                continue                                     # never sent
            if r["created_by"] in self.exempt:
                continue
            key = (r["created_by"], r["kind"])
            spent[key] = spent.get(key, 0.0) + r["unit_price_usd"]
        total = sum(v if allowance[k[1]] is None else min(v, allowance[k[1]]) for k, v in spent.items())
        return round(self.extra_spend + total, 6)

    # ── PostgREST ──────────────────────────────────────────────────────────
    def _request(self, method, path, payload=None, prefer=None):
        with self.lock:
            self.calls.append((method, path))
            split = urllib.parse.urlsplit(path)
            query = {k: v[0] for k, v in urllib.parse.parse_qs(split.query).items()}
            if split.path == "/rest/v1/acs_projects":
                return [{"id": PROJECT}] if self.member and query.get("id") == "eq." + PROJECT else []
            if split.path == "/rest/v1/acs_plan_revisions":
                rid = query.get("revision_id", "")[3:]
                return [{"revision_id": rid}] if rid in self.revisions else []
            if split.path == "/rest/v1/rpc/acs_photoreal_usage":
                self.usage_payloads.append(payload)
                assert payload == {}, "the caller names no account to leave out"
                return {"account": self.own(self.actor, "image"), "albums": self.own(self.actor, "album"),
                        "videos": self.own(self.actor, "video")}
            if split.path in P.SERVER_RPCS.values():
                # The server's twins (20261225170000_acs_server_counters.sql): the same work,
                # for the holder of the write key only.
                if payload.get("p_key") != SERVER_KEY:
                    raise PlanError("STORE_UNAVAILABLE", "Server write authority is unavailable")
                payload = {k: v for k, v in payload.items() if k != "p_key"}
                return self._begin(payload) if split.path == P.SERVER_RPCS[P.BEGIN_RPC] else self._record(payload)
            if split.path == "/rest/v1/rpc/acs_photoreal_begin":
                return self._begin(payload)
            if split.path == "/rest/v1/rpc/acs_photoreal_claim_view":
                assert method == "POST" and set(payload) == {"p_project", "p_render"}
                self._writer(payload["p_project"])
                r = self.rows.get(payload["p_render"])
                if (not r or r["project_id"] != payload["p_project"] or r["created_by"] != self.actor
                        or r["kind"] != "album_item" or not r["album_id"] or r["album_index"] not in range(1, 6)
                        or r["state"] != "RUNNING" or r["fal_request_id"] or r["submitted_at"]
                        or r["album_dispatch_at"] is not None):
                    return False
                r["album_dispatch_at"] = iso()
                return True
            if split.path == "/rest/v1/rpc/acs_photoreal_record":
                return self._record(payload)
            if split.path == "/rest/v1/rpc/acs_photoreal_release_stale":
                self._writer(payload["p_project"])
                now = datetime.now(timezone.utc)
                released = 0
                for r in self.rows.values():
                    if r["project_id"] != payload["p_project"]:
                        continue
                    limit = timedelta(minutes=25 if r["kind"] == "album_item" else 15)
                    if r["state"] == "RUNNING" and _when(r["created_at"]) < now - limit:
                        released += 1
                        r.update(state="UNCERTAIN" if r["fal_request_id"] is None else "FAILED",
                                 error_code="PHOTOREAL_TIMEOUT", finished_at=iso(),
                                 submitted_at=r["submitted_at"] or (iso() if r["fal_request_id"] is None else None))
                    elif r["state"] == "UNCERTAIN" and _when(r["created_at"]) < now - timedelta(minutes=30):
                        r["state"] = "FAILED"
                return released
            if split.path.startswith("/storage/v1/object/sign/"):
                self.signed.append((split.path, payload))
                return {"signedURL": split.path[len("/storage/v1"):] + "?token=signed-token"}
            if split.path == "/rest/v1/acs_photoreal_renders":
                assert method == "GET", "members only read the renders (20261130231500): %s" % method
                return self._read(query)
        raise AssertionError(path)

    def _writer(self, project):
        if not self.member or self.role not in ("owner", "editor") or project != PROJECT:
            raise PlanError("PROJECT_ACCESS_DENIED", "Authenticated actor lacks project access")

    def _read(self, query):
        def match(row):
            for key in ("project_id", "id", "state", "album_id"):
                if key in query and str(row.get(key)) != query[key][3:]:
                    return False
            return True
        found = [r for r in self.rows.values() if match(r)] if self.member else []
        if query.get("order", "").startswith("album_index"):
            found.sort(key=lambda r: r.get("album_index") or 0)
        else:
            found.sort(key=lambda r: r["created_at"], reverse=True)
        return [copy.deepcopy(r) for r in found][:int(query.get("limit", 100))]

    def _begin(self, a):
        assert set(a) == BEGIN_ARGS, set(a) ^ BEGIN_ARGS
        self.begun.append(dict(a))
        self._writer(a["p_project"])
        project, rid, kind = a["p_project"], a["p_render"], a["p_kind"]
        refused = lambda code: {"refused": code}                       # noqa: E731
        if kind not in ("image", "album_item", "video"):
            return refused("PHOTOREAL_INVALID")
        if rid in self.rows:
            if self.rows[rid]["project_id"] != project:
                return refused("PHOTOREAL_INVALID")
            return {"created": False, "render": copy.deepcopy(self.rows[rid])}
        lighting, source, revision = a["p_lighting"], a["p_view_source"], a["p_revision"]
        album, index = a["p_album"], a["p_album_index"]
        join = kind == "album_item" and isinstance(index, int) and index > 0
        if kind == "image":
            if any(a[k] is not None for k in ("p_album", "p_album_index", "p_view_name", "p_duration", "p_source",
                                              "p_end")):
                return refused("PHOTOREAL_INVALID")
        elif kind == "album_item":
            if (album is None or album == rid or type(index) is not int or not 0 <= index <= 5
                    or a["p_view_name"] not in VIEWS or a["p_duration"] or a["p_source"] or a["p_end"]):
                return refused("PHOTOREAL_INVALID")
            if index == 0:
                if any(r["album_id"] == album for r in self.rows.values()):
                    return refused("PHOTOREAL_INVALID")
            else:
                lead = next((r for r in self.rows.values() if r["project_id"] == project and r["album_id"] == album
                             and r["album_index"] == 0), None)
                if lead is None or lead["created_by"] != self.actor:
                    return refused("PHOTOREAL_INVALID")
                if _when(lead["created_at"]) <= datetime.now(timezone.utc) - timedelta(minutes=10):
                    return refused("PHOTOREAL_ALBUM_CLOSED")
                if any(r["album_id"] == album and r["album_index"] == index for r in self.rows.values()):
                    return refused("PHOTOREAL_INVALID")
                lighting, source, revision = lead["lighting"], lead["view_source"], lead["revision_id"]
        else:
            if (album or index is not None or a["p_view_name"] or a["p_duration"] not in (5, 10)
                    or not a["p_source"] or a["p_source"] == rid or a["p_end"] in (rid, a["p_source"])):
                return refused("PHOTOREAL_INVALID")
            stills = []
            for still in filter(None, (a["p_source"], a["p_end"])):
                row = self.rows.get(still)
                if (row is None or row["project_id"] != project or row["state"] != "SUCCEEDED"
                        or row["kind"] == "video" or row["result_path"] != project + "/" + still + "/render"):
                    return refused("PHOTOREAL_SOURCE_INVALID")
                stills.append(row)
            lighting, source, revision = stills[0]["lighting"], stills[0]["view_source"], stills[0]["revision_id"]
        if lighting not in ("day", "sunset", "night") or source not in ("approved", "designer"):
            return refused("PHOTOREAL_INVALID")
        if revision is not None and revision not in self.revisions:
            return refused("PHOTOREAL_INVALID")
        if any(r["project_id"] == project and r["state"] == "RUNNING"
               and (kind != "album_item" or r["album_id"] != album) for r in self.rows.values()):
            return refused("PHOTOREAL_IN_PROGRESS")
        if kind == "video":
            price, model, held, allowance = round(a["p_duration"] * SETTINGS["video_usd_per_second"], 4), \
                SETTINGS["video_model"], None, "video"
            held = price
        else:
            price, model = SETTINGS["image_price_usd"], SETTINGS["image_model"]
            held, allowance = (round(6 * price, 4), "album") if kind == "album_item" else (price, "image")
        if not join:
            if a["p_limit"] is not None and self.own(self.actor, allowance) >= a["p_limit"]:
                return refused({"album": "PHOTOREAL_ALBUM_DAILY_LIMIT", "video": "PHOTOREAL_VIDEO_DAILY_LIMIT"}
                               .get(allowance, "PHOTOREAL_ACCOUNT_DAILY_LIMIT"))
            if a["p_cap_usd"] is not None and \
                    self.spend(a["p_images"], a["p_albums"], a["p_videos"]) + held > a["p_cap_usd"] + 1e-9:
                return refused("PHOTOREAL_DAILY_CAP_REACHED")
        row = {"id": rid, "project_id": project, "revision_id": revision, "created_by": self.actor, "model": model,
               "unit_price_usd": price, "lighting": lighting, "view_source": source, "state": "RUNNING",
               "fal_request_id": None, "capture_path": None if kind == "video" else project + "/" + rid + "/capture",
               "result_path": None, "error_code": None, "created_at": iso(), "submitted_at": None,
               "finished_at": None, "album_dispatch_at": None, "kind": kind, "album_id": album, "album_index": index,
               "view_name": a["p_view_name"], "duration_s": a["p_duration"], "source_render_id": a["p_source"],
               "end_render_id": a["p_end"]}
        self.rows[rid] = row
        return {"created": True, "render": copy.deepcopy(row)}

    def _record(self, a):
        assert set(a) == {"p_project", "p_render", "p_event", "p_request_id", "p_error_code"}, set(a)
        self._writer(a["p_project"])
        event, request = a["p_event"], a["p_request_id"]
        assert event in ("submitted", "uncertain", "succeeded", "failed"), event
        assert request is None or P.REQUEST_ID.fullmatch(request), request
        r = self.rows.get(a["p_render"])
        if r is None or r["project_id"] != a["p_project"] or r["created_by"] != self.actor \
                or r["state"] not in ("RUNNING", "UNCERTAIN"):
            return None
        if r["fal_request_id"] and request and request != r["fal_request_id"]:
            return None
        if not r["fal_request_id"] and request and any(o["fal_request_id"] == request and o["id"] != r["id"]
                                                       for o in self.rows.values()):
            return None                                       # one fal request, one render
        request = r["fal_request_id"] or request
        if event == "submitted":
            if a["p_request_id"] is None:
                return None
            r.update(fal_request_id=request, submitted_at=r["submitted_at"] or iso())
        elif event == "uncertain":
            if r["state"] != "RUNNING" or request:
                return None
            r.update(state="UNCERTAIN", error_code=a["p_error_code"] or "PHOTOREAL_TIMEOUT",
                     submitted_at=r["submitted_at"] or iso(), finished_at=iso())
        elif event == "succeeded":
            if not request:
                return None
            r.update(state="SUCCEEDED", fal_request_id=request, submitted_at=r["submitted_at"] or iso(),
                     result_path=r["project_id"] + "/" + r["id"] + ("/video.mp4" if r["kind"] == "video" else "/render"),
                     error_code=None, finished_at=iso())
        else:
            if r["state"] == "UNCERTAIN" and not request:
                return None
            r.update(state="FAILED", fal_request_id=request,
                     submitted_at=(r["submitted_at"] or iso()) if request else r["submitted_at"],
                     error_code=a["p_error_code"] or "PHOTOREAL_FAILED", finished_at=iso())
        return copy.deepcopy(r)


class Bucket:
    """acs-design-files for the member: objects by name, never replaced."""

    def __init__(self):
        self.objects, self.fail_upload = {}, False

    def __call__(self, store, method, name, raw=None, media=None):
        if method == "GET":
            if name not in self.objects:
                raise DW.StoredMissing(name)
            return self.objects[name][0]
        if method == "POST":
            if self.fail_upload:
                raise PlanError("STORE_UNAVAILABLE", "تعذّر الوصول إلى ملفات التصميم المحفوظة.")
            self.objects.setdefault(name, (bytes(raw), media))
            return None
        raise AssertionError(method)


class Fal:
    """fal's queue and CDN, scripted. Every call is recorded with its headers."""

    def __init__(self):
        self.calls = []
        self.submit = (200, {"status": "IN_QUEUE", "request_id": REQUEST,
                             "status_url": P.status_url(REQUEST), "response_url": P.result_url(REQUEST)})
        self.statuses = [(200, {"status": "IN_QUEUE", "queue_position": 0}), (200, {"status": "IN_PROGRESS"}),
                         (200, {"status": "COMPLETED", "metrics": {"inference_time": 9.1}})]
        self.result = (200, {"images": [{"url": CDN, "content_type": "image/png", "file_name": "render.png"}],
                             "description": ""})
        self.download = (200, RESULT)
        self.unreachable = {}

    def kind(self, method, url):
        if method == "POST" and url == P.submit_url():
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
            status, doc = self.submit
        elif kind == "status":
            status, doc = self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]
        elif kind == "result":
            status, doc = self.result
        else:
            return self.download
        return status, doc if isinstance(doc, bytes) else json.dumps(doc).encode("utf-8")

    def of(self, kind):
        return [c for c in self.calls if c["kind"] == kind]


def command(**extra):
    out = {"action": "start", "render_id": RENDER, "lighting": "sunset", "view_source": "designer",
           "revision_id": "plan_v1", "capture_base64": base64.b64encode(CAPTURE).decode("ascii")}
    out.update(extra)
    return out


class Base(unittest.TestCase):
    def setUp(self):
        P.LEDGER.clear()
        P.SPEND.MEMORY.reset()            # FB-02: each test starts an empty day in the money ledger
        P._PAUSE.update(until=0.0, code=None)
        P._REQUESTS.clear()
        P._LAST.clear()
        P._OPENED_ALBUMS.clear()
        self.store, self.bucket, self.fal = Store(), Bucket(), Fal()
        self.spawned, self.alerts = [], []
        for p in (patch.object(P, "_http", self.fal), patch.object(DW, "object_request", self.bucket),
                  patch.object(P, "_spawn", self.spawned.append), patch.object(P, "_sleep", lambda s: None),
                  patch.object(acs_logging, "alert", lambda code, now=None: self.alerts.append(code)),
                  patch.dict("os.environ", {"FAL_KEY": KEY, "ACS_DESIGNER_USER_IDS": ""})):
            p.start()
            self.addCleanup(p.stop)

    def start(self, **extra):
        return P.handle(self.store, PROJECT, ACTOR, command(**extra))

    def refused(self, code, **extra):
        with self.assertRaises(PlanError) as caught:
            self.start(**extra)
        self.assertEqual(caught.exception.code, code)
        return str(caught.exception)

    def poll(self, render_id=RENDER):
        P._LAST.clear()
        return P.handle(self.store, PROJECT, ACTOR, {"action": "status", "render_id": render_id})["render"]


class RequestToFal(Base):
    def test_single_and_album_prompts_preserve_plain_window_views_without_assuming_a_pool(self):
        for light in P.TIME_OF_DAY:
            for reference in (False, True):
                with self.subTest(light=light, reference=reference):
                    text = P.prompt(light, reference=reference)
                    self.assertNotIn("the pool", text)
                    self.assertIn("An open cutaway is intentional", text)
                    self.assertIn("Where a window has a plain background, keep it plain", text)
                    self.assertIn("Never invent a landscape, skyline, neighboring structure, body of water or swimming pool", text)
                    self.assertIn("Retain water features only where they are clearly visible in the source view", text)

    def test_the_view_goes_to_nano_banana_2_as_a_short_lived_signed_url_with_the_fixed_prompt(self):
        out = self.start()
        self.assertEqual(out["render"]["state"], "RUNNING")
        [sent] = self.fal.of("submit")
        self.assertEqual(sent["url"], "https://queue.fal.run/fal-ai/nano-banana-2/edit")
        self.assertEqual(sent["method"], "POST")
        self.assertEqual(sent["headers"]["Authorization"], "Key " + KEY)
        self.assertEqual(sent["headers"]["X-Fal-Store-IO"], "0", "no request history kept at fal")
        self.assertEqual(json.loads(sent["headers"]["X-Fal-Object-Lifecycle-Preference"]),
                         {"expiration_duration_seconds": 86400})
        self.assertLessEqual(sent["timeout"], 20)
        body = sent["body"]
        self.assertEqual(set(body), {"prompt", "image_urls", "num_images", "resolution", "aspect_ratio",
                                     "output_format", "sync_mode", "limit_generations", "enable_web_search"})
        capture = PROJECT + "/" + RENDER + "/capture"
        self.assertEqual(body["image_urls"],
                         [BASE + "/storage/v1/object/sign/acs-design-files/" + capture + "?token=signed-token"])
        self.assertEqual(self.store.signed, [("/storage/v1/object/sign/acs-design-files/" + capture, {"expiresIn": 900})])
        self.assertEqual((body["num_images"], body["resolution"], body["output_format"]), (1, "1K", "png"))
        self.assertEqual((body["aspect_ratio"], body["sync_mode"], body["enable_web_search"]), ("16:9", False, False),
                         "1536 x 864 keeps its 16:9 framing; no paid web search")
        for words in ("exactly this building", "camera position, angle, lens and framing exactly",
                      "number and position of the floors, windows, doors and stairs", "every site element exactly as shown",
                      "do not add, remove, move or resize anything", "materials, lighting, sky, vegetation and reflections",
                      "Preserve the exact roofline", "Never invent roof railings",
                      "Saudi Arabia and the Gulf", "golden-hour sunset", "Do not add any other buildings, people, text, "
                      "logos or watermarks", "interior render if the view is inside"):
            self.assertIn(words, body["prompt"])
        self.assertEqual(self.bucket.objects[capture], (CAPTURE, "image/png"), "the capture is kept in the private bucket")
        row = self.store.rows[RENDER]
        self.assertEqual((row["state"], row["model"], row["unit_price_usd"], row["lighting"], row["view_source"],
                          row["revision_id"], row["fal_request_id"], row["capture_path"]),
                         ("RUNNING", "fal-ai/nano-banana-2/edit", 0.08, "sunset", "designer", "plan_v1", REQUEST, capture))
        self.assertTrue(row["submitted_at"])
        [begun] = self.store.begun
        self.assertEqual((begun["p_kind"], begun["p_lighting"], begun["p_view_source"], begun["p_revision"]),
                         ("image", "sunset", "designer", "plan_v1"))
        self.assertFalse({"p_model", "p_price", "p_unit_price_usd", "p_state", "p_request_id"} & set(begun),
                         "the database sets the model, the price and the state; the server only asks")
        self.assertEqual((begun["p_limit"], begun["p_cap_usd"], begun["p_images"], begun["p_albums"], begun["p_videos"]),
                         (5, 10.0, 5, 2, 2), "the environment's limits, checked again in the database")
        self.assertNotIn(KEY, json.dumps(out) + json.dumps(row), "the key never leaves for fal only")
        self.assertNotIn(REQUEST, json.dumps(out), "the page never sees fal's request id")
        self.assertEqual(len(self.spawned), 1, "the render is followed in the background")

    def test_the_time_of_day_and_the_framing_follow_the_owners_choice(self):
        self.assertIn("bright midday daylight", P.prompt("day"))
        self.assertIn("night, a deep blue night sky", P.prompt("night"))
        self.assertEqual([P.aspect_ratio(*s) for s in ((1536, 864), (1206, 1536), (900, 900), (1536, 700))],
                         ["16:9", "4:5", "1:1", "auto"], "a ratio fal does not offer is left to the image (auto)")
        self.start(lighting="night", render_id=OTHER, revision_id="plan_elsewhere", view_source="approved")
        body = self.fal.of("submit")[0]["body"]
        self.assertIn("Time of day: night", body["prompt"])
        self.assertIsNone(self.store.rows[OTHER]["revision_id"], "a revision not of this project is not recorded")

    def test_the_model_and_its_price_are_one_constant(self):
        self.assertEqual(P.MODEL, {"id": "fal-ai/nano-banana-2/edit", "unit_price_usd": 0.08})
        self.assertEqual(P.status_url("r-12345678"), "https://queue.fal.run/fal-ai/nano-banana-2/requests/r-12345678/status",
                         "fal's status and result URLs omit the endpoint path")
        with patch.dict(P.MODEL, {"id": "fal-ai/flux-pro/kontext", "unit_price_usd": 0.04}):
            self.assertEqual(P.submit_url(), "https://queue.fal.run/fal-ai/flux-pro/kontext")
            self.assertEqual(P.result_url("r-12345678"), "https://queue.fal.run/fal-ai/flux-pro/requests/r-12345678")

    def test_the_same_start_sent_twice_is_one_render(self):
        first = self.start()
        again = self.start()
        self.assertEqual(again["render"]["id"], first["render"]["id"])
        self.assertEqual(len(self.fal.of("submit")), 1)


class Following(Base):
    def test_polls_follow_fal_and_store_the_image_in_our_own_bucket(self):
        self.start()
        self.assertEqual(self.poll()["state"], "RUNNING")       # IN_QUEUE
        self.assertEqual(self.poll()["state"], "RUNNING")       # IN_PROGRESS
        done = self.poll()                                      # COMPLETED
        self.assertEqual((done["state"], done["image"], done["error_message"]), ("SUCCEEDED", True, None))
        name = PROJECT + "/" + RENDER + "/render"
        self.assertEqual(self.bucket.objects[name], (RESULT, "image/png"))
        self.assertEqual(self.store.rows[RENDER]["result_path"], name)
        status = self.fal.of("status")[0]
        self.assertEqual(status["url"], "https://queue.fal.run/fal-ai/nano-banana-2/requests/" + REQUEST + "/status")
        self.assertLessEqual(status["timeout"], 10)
        self.assertEqual(self.fal.of("result")[0]["url"], "https://queue.fal.run/fal-ai/nano-banana-2/requests/" + REQUEST)
        download = self.fal.of("download")[0]
        self.assertEqual((download["url"], download["headers"]), (CDN, {}), "the key is never sent to the CDN")
        served = P.handle(self.store, PROJECT, ACTOR, {"action": "file", "render_id": RENDER})
        self.assertEqual((base64.b64decode(served["data_base64"]), served["media_type"]), (RESULT, "image/png"))
        listed = P.handle(self.store, PROJECT, ACTOR, {"action": "list"})
        self.assertEqual([(r["id"], r["state"], r["image"], r["lighting"]) for r in listed["renders"]],
                         [(RENDER, "SUCCEEDED", True, "sunset")])
        self.assertEqual((listed["enabled"], listed["unlimited"], listed["per_day"], listed["remaining"]), (True, False, 5, 4))

    def test_the_background_follower_finishes_it_without_the_page(self):
        self.start()
        [target] = self.spawned
        target()
        self.assertEqual(self.store.rows[RENDER]["state"], "SUCCEEDED")
        self.assertIn(PROJECT + "/" + RENDER + "/render", self.bucket.objects)

    def test_a_poll_is_one_bounded_call_and_never_waits_for_fal(self):
        self.start()
        before = len(self.fal.calls)
        self.poll()
        self.assertEqual(len(self.fal.calls) - before, 1)
        P.handle(self.store, PROJECT, ACTOR, {"action": "status", "render_id": RENDER})
        self.assertEqual(len(self.fal.calls) - before, 1, "a second poll within 2 s asks fal nothing")

    def test_an_image_url_outside_fals_cdn_is_never_fetched(self):
        self.fal.result = (200, {"images": [{"url": "https://169.254.169.254/latest/meta-data"}]})
        self.fal.statuses = [(200, {"status": "COMPLETED"})]
        self.start()
        done = self.poll()
        self.assertEqual((done["state"], done["error_code"]), ("FAILED", "PHOTOREAL_FAILED"))
        self.assertEqual(self.fal.of("download"), [])
        for url, allowed in (("https://v3.fal.media/files/a.png", True), ("https://fal.media/files/a.png", True),
                             ("https://storage.googleapis.com/falserverless/a.png", True),
                             ("https://storage.googleapis.com/bucket/a.png", False), ("http://v3.fal.media/a.png", False),
                             ("https://v3.fal.media.evil.test/a.png", False), ("https://evil.test/fal.media", False)):
            self.assertEqual(P.media_url_allowed(url), allowed, url)

    def test_a_view_fal_refuses_says_so_and_is_not_counted(self):
        self.fal.statuses = [(200, {"status": "COMPLETED"})]
        self.fal.result = (422, {"detail": [{"type": "content_policy_violation", "msg": "flagged"}]})
        self.start()
        done = self.poll()
        self.assertEqual((done["state"], done["error_code"]), ("FAILED", "PHOTOREAL_REFUSED"))
        self.assertIn("لم تُحسب من صورك اليوم", done["error_message"])
        self.assertNotIn("flagged", json.dumps(done, ensure_ascii=False))
        self.assertEqual(self.alerts, [], "a refused view is not an operator alert")
        self.assertEqual(P.usage(self.store)["account"], 0)
        self.assertEqual(P.LEDGER.account(ACTOR), 0)
        self.assertEqual(self.store.rows[RENDER]["state"], "FAILED")
        self.assertAlmostEqual(self.store.spend(), 0.08, msg="fal took it: the day's cap counts it")

    def test_no_money_stays_held_when_the_start_fails_in_any_way(self):
        """Audit 25 Dec 2026 (lead platform1+6): only a refusal of ours released the hold."""
        released = []
        with patch.object(P, "_begin", side_effect=RuntimeError("a bug")), \
                patch.object(P.SPEND, "release", side_effect=lambda store, hold, **kw: released.append(hold)), \
                self.assertRaises(RuntimeError):
            self.start()
        self.assertEqual(len(released), 1)
        self.assertEqual(self.fal.calls, [])

    def test_a_render_past_ten_minutes_is_closed_and_alerts(self):
        self.store.add(RENDER, state="RUNNING", age_s=P.RUN_LIMIT_S + 5)
        done = self.poll()
        self.assertEqual((done["state"], done["error_code"]), ("FAILED", "PHOTOREAL_TIMEOUT"))
        self.assertIn("PHOTOREAL_TIMEOUT", self.alerts)
        self.assertEqual(self.fal.calls, [])

    def test_a_lost_request_id_is_still_followed_from_memory(self):
        self.start()
        self.store.rows[RENDER]["fal_request_id"] = None          # the row write was lost
        P._REQUESTS[RENDER] = REQUEST
        self.fal.statuses = [(200, {"status": "COMPLETED"})]
        done = self.poll()
        self.assertEqual(done["state"], "SUCCEEDED")
        self.assertEqual(self.store.rows[RENDER]["fal_request_id"], REQUEST)


class Limits(Base):
    def test_five_renders_a_day_per_account_and_a_failed_one_is_not_counted(self):
        for n in range(4):
            self.store.add("aaaaaaaa-aaaa-4aaa-8aaa-%012d" % n)
        for n in range(3):
            self.store.add("bbbbbbbb-bbbb-4bbb-8bbb-%012d" % n, state="FAILED")
        self.store.add("cccccccc-cccc-4ccc-8ccc-000000000001", age_s=25 * 3600)   # yesterday
        self.start()
        self.assertEqual(self.store.rows[RENDER]["state"], "RUNNING", "the fifth of the day")
        self.store.rows[RENDER]["state"] = "SUCCEEDED"
        message = self.refused("PHOTOREAL_ACCOUNT_DAILY_LIMIT", render_id=OTHER)
        self.assertIn("5 صور واقعية يوميًا", message)
        self.assertNotIn(OTHER, self.store.rows, "nothing is written for a refused start")
        self.assertEqual(len(self.fal.of("submit")), 1, "nothing is sent to fal")

    def test_the_count_left_and_the_refusal_follow_the_configured_number(self):
        """Owner 2026-11-30: open to everyone with ACS_PHOTOREAL_PER_ACCOUNT_DAILY=1000.
        A limit of 100 or more holds nobody in practice: no count left is told. Any
        other limit is told with its own number, in the list and in the refusal."""
        for n in range(2):
            self.store.add("aaaaaaaa-aaaa-4aaa-8aaa-%012d" % n)
        with patch.dict("os.environ", {"ACS_PHOTOREAL_PER_ACCOUNT_DAILY": "1000"}):
            listed = P.handle(self.store, PROJECT, ACTOR, {"action": "list"})
            self.assertEqual((listed["unlimited"], listed["per_day"], listed["remaining"]), (False, 1000, None))
            self.assertIn("1000 صورة واقعية يوميًا", P.message("PHOTOREAL_ACCOUNT_DAILY_LIMIT"))
        with patch.dict("os.environ", {"ACS_PHOTOREAL_PER_ACCOUNT_DAILY": "99"}):
            listed = P.handle(self.store, PROJECT, ACTOR, {"action": "list"})
            self.assertEqual((listed["per_day"], listed["remaining"]), (99, 97), "99 is still a limit")
        with patch.dict("os.environ", {"ACS_PHOTOREAL_PER_ACCOUNT_DAILY": "3"}):
            listed = P.handle(self.store, PROJECT, ACTOR, {"action": "list"})
            self.assertEqual((listed["per_day"], listed["remaining"]), (3, 1))
            self.start()
            self.store.rows[RENDER]["state"] = "SUCCEEDED"
            message = self.refused("PHOTOREAL_ACCOUNT_DAILY_LIMIT", render_id=OTHER)
        self.assertEqual(message, "لكل حساب 3 صور واقعية يوميًا. يمكنك طلب صورة جديدة بعد 24 ساعة من أقدم صورك اليوم.")
        with patch.dict("os.environ", {"ACS_PHOTOREAL_PER_ACCOUNT_DAILY": "2"}):
            self.assertEqual(P.message("PHOTOREAL_ACCOUNT_DAILY_LIMIT"),
                             "لكل حساب صورتان واقعيتان يوميًا. يمكنك طلب صورة جديدة بعد 24 ساعة من أقدم صورك اليوم.")
        with patch.dict("os.environ", {"ACS_PHOTOREAL_PER_ACCOUNT_DAILY": "1"}):
            self.assertIn("صورة واقعية واحدة يوميًا", P.message("PHOTOREAL_ACCOUNT_DAILY_LIMIT"))
        # Albums alike: their own configured number, none told at 100 or more.
        self.assertEqual(P.message(P.LIMIT_CODES["album"]), P._ERRORS["PHOTOREAL_ALBUM_DAILY_LIMIT"], "the default reads as before")
        with patch.dict("os.environ", {"ACS_PHOTOREAL_ALBUMS_PER_ACCOUNT_DAILY": "3"}):
            self.assertEqual(P.message("PHOTOREAL_ALBUM_DAILY_LIMIT"),
                             "لكل حساب 3 ألبومات يوميًا. يمكنك طلب ألبوم جديد بعد 24 ساعة من أقدم ألبوماتك اليوم.")
            listed = P.handle(self.store, PROJECT, ACTOR, {"action": "list"})
            self.assertEqual(listed["albums_per_day"], 3)
            self.assertEqual(P.told_daily_limit("album"), 3)
        with patch.dict("os.environ", {"ACS_PHOTOREAL_ALBUMS_PER_ACCOUNT_DAILY": "1000"}):
            self.assertEqual((P.told_daily_limit("album"), P.told_daily_limit()), (None, 5))
        # Owner 2026-12-01: no video tour, so no tour allowance is told or refused.
        self.assertEqual(set(P.LIMIT_CODES), {"image", "album"})
        self.assertNotIn("PHOTOREAL_VIDEO_DAILY_LIMIT", P._ERRORS)
        self.assertFalse({"videos_per_day", "videos_remaining", "video_durations", "video_end_frame"} & set(listed))

    def test_the_owner_and_qa_are_exempt_exactly_as_from_the_designers_free_tier(self):
        for n in range(6):
            self.store.add("aaaaaaaa-aaaa-4aaa-8aaa-%012d" % n)
        self.store.extra_spend = 50.0
        with patch.dict("os.environ", {"ACS_DESIGNER_USER_IDS": "*"}):
            self.refused("PHOTOREAL_ACCOUNT_DAILY_LIMIT")         # «*» opens the designer, it exempts nobody
        with patch.dict("os.environ", {"ACS_DESIGNER_USER_IDS": "*," + ACTOR + "," + OTHER}):
            out = self.start(render_id=AGAIN)
            self.assertEqual(out["render"]["state"], "RUNNING", "a listed account has no daily limit and no cap")
            self.assertEqual((self.store.begun[-1]["p_limit"], self.store.begun[-1]["p_cap_usd"]), (None, None))
            listed = P.handle(self.store, PROJECT, ACTOR, {"action": "list"})
            self.assertEqual((listed["unlimited"], listed["remaining"]), (True, None))
        self.assertAlmostEqual(P.LEDGER.spend(), 0.0, msg="this process leaves the exempt account out of the cap")
        # The shared cap in the database leaves out its own list of exempt accounts, never one the caller names.
        self.assertTrue(all(payload == {} for payload in self.store.usage_payloads))
        # 9.3 + the two exempt accounts (each counted for at most its allowance, 5 x 0.08) + 0.08 > 10
        self.store.extra_spend = 9.3
        self.store.rows[AGAIN]["state"] = "SUCCEEDED"
        for n in range(6, 12):
            self.store.add("aaaaaaaa-aaaa-4aaa-8aaa-%012d" % n, actor=OTHER)
        self.store.actor = "55555555-5555-4555-8555-555555555555"
        self.refused("PHOTOREAL_DAILY_CAP_REACHED", render_id="aaaaaaaa-aaaa-4aaa-8aaa-000000000020")
        self.store.exempt = {ACTOR, OTHER}
        self.assertEqual(self.start(render_id="aaaaaaaa-aaaa-4aaa-8aaa-000000000021")["render"]["state"], "RUNNING",
                         "the exempt accounts' renders are not counted in the cap the others share")

    def test_the_days_cap_of_ten_dollars_counts_every_accounts_recorded_renders(self):
        self.store.extra_spend = 9.95
        message = self.refused("PHOTOREAL_DAILY_CAP_REACHED")
        self.assertIn("اكتملت الصور الواقعية المتاحة اليوم", message)
        self.assertEqual(self.fal.calls, [])
        self.store.extra_spend = 9.92                              # 9.92 + 0.08 is the cap itself
        self.assertEqual(self.start(render_id=AGAIN)["render"]["state"], "RUNNING")
        with patch.dict("os.environ", {"ACS_PHOTOREAL_DAILY_CAP_USD": "20"}):
            self.store.extra_spend = 15.0
            self.store.rows[AGAIN]["state"] = "SUCCEEDED"
            self.assertEqual(self.start(render_id=OTHER)["render"]["state"], "RUNNING")

    def test_rewriting_the_rows_does_not_lower_either_count(self):
        """Rows can leave the database's counts (a project deleted with its
        renders): what this process sent is counted too, whichever is larger."""
        for n in range(5):
            rid = "aaaaaaaa-aaaa-4aaa-8aaa-%012d" % n
            self.start(render_id=rid)
            self.store.rows[rid]["state"] = "SUCCEEDED"
        self.store.rows.clear()                                    # the member's rows gone
        self.refused("PHOTOREAL_ACCOUNT_DAILY_LIMIT")
        P.LEDGER.clear()
        P.SPEND.MEMORY.reset()            # FB-02: the money ledger's day too; this checks the module's own counts
        with patch.dict("os.environ", {"ACS_PHOTOREAL_PER_ACCOUNT_DAILY": "500", "ACS_PHOTOREAL_DAILY_CAP_USD": "0.2"}):
            self.start(render_id="aaaaaaaa-aaaa-4aaa-8aaa-000000000010")
            self.store.rows.clear()
            self.start(render_id="aaaaaaaa-aaaa-4aaa-8aaa-000000000011")
            self.store.rows.clear()
            self.refused("PHOTOREAL_DAILY_CAP_REACHED", render_id="aaaaaaaa-aaaa-4aaa-8aaa-000000000012")

    def test_one_render_at_a_time_per_project(self):
        self.store.add(OTHER, state="RUNNING", age_s=30)
        self.assertIn("قيد الإعداد", self.refused("PHOTOREAL_IN_PROGRESS"))
        self.store.rows[OTHER]["created_at"] = iso(P.STALE_S + 60)  # no server can still finish it
        self.assertEqual(self.start()["render"]["state"], "RUNNING")
        self.assertEqual(self.store.rows[OTHER]["state"], "FAILED")
        self.assertIn(("POST", "/rest/v1/rpc/acs_photoreal_release_stale"), self.store.calls)

    def test_the_databases_one_running_index_is_the_same_refusal(self):
        real = self.store._request

        def racing(method, path, payload=None, prefer=None):
            if method == "POST" and path == P.BEGIN_RPC:
                raise PlanError("PHOTOREAL_IN_PROGRESS", "Another photoreal render is running for this project")
            return real(method, path, payload, prefer)
        self.store._request = racing
        self.assertIn("قيد الإعداد", self.refused("PHOTOREAL_IN_PROGRESS"))


class Refusals(Base):
    CASES = (
        ((401, {"detail": "Invalid API key"}), "PHOTOREAL_PROVIDER_KEY", True),
        ((403, {"detail": "Forbidden"}), "PHOTOREAL_PROVIDER_KEY", True),
        ((402, {"detail": "Payment required"}), "PHOTOREAL_PROVIDER_CREDIT", True),
        ((403, {"detail": "User is locked. Reason: Exhausted balance."}), "PHOTOREAL_PROVIDER_CREDIT", True),
        ((429, {"error": "Too many requests", "request_id": None}), "PHOTOREAL_PROVIDER_BUSY", True),
        ((500, {"detail": "boom", "error_type": "internal_error"}), "PHOTOREAL_PROVIDER_BUSY", True),
        ((503, {"detail": "no runner", "error_type": "runner_scheduling_failure"}), "PHOTOREAL_PROVIDER_BUSY", True),
        ((422, {"detail": [{"type": "value_error", "msg": "bad image_urls"}]}), "PHOTOREAL_UPSTREAM_REJECTED", True),
    )

    def test_each_refusal_of_fal_is_a_plain_arabic_message_an_alert_and_not_counted(self):
        for reply, code, alerted in self.CASES:
            with self.subTest(status=reply[0], code=code):
                self.setUp()
                self.fal.submit = reply
                message = self.refused(code)
                self.assertTrue(any("؀" <= ch <= "ۿ" for ch in message), message)
                for leaked in ("Invalid", "locked", "Exhausted", "boom", "runner", "bad image_urls", "Traceback"):
                    self.assertNotIn(leaked, message, "fal's words never reach the owner")
                if code in P.OPERATOR_CODES:
                    self.assertIn("من جهتنا", message)
                    self.assertIn("أُبلغ فريق ACS", message)
                row = self.store.rows[RENDER]
                self.assertEqual((row["state"], row["error_code"], row["fal_request_id"]), ("FAILED", code, None))
                self.assertEqual(self.alerts, [code] if alerted else [])
                self.assertEqual((P.usage(self.store), self.store.spend()),
                                 ({"account": 0, "albums": 0}, 0.0),
                                 "a render fal refused counts neither for the account nor the day")
                self.assertEqual((P.LEDGER.account(ACTOR), P.LEDGER.spend()), (0, 0))

    def test_a_timeout_alerts_is_not_counted_for_the_account_but_its_price_stays_in_the_day(self):
        self.fal.unreachable["submit"] = P.Unreachable(timeout=True)
        self.assertIn("أطول من المسموح", self.refused("PHOTOREAL_TIMEOUT"))
        self.assertEqual(self.alerts, ["PHOTOREAL_TIMEOUT"])
        self.assertEqual(P.LEDGER.account(ACTOR), 0)
        self.assertAlmostEqual(P.LEDGER.spend(), 0.08, msg="fal may have taken it: the cap counts it")
        row = self.store.rows[RENDER]
        self.assertEqual((row["state"], row["fal_request_id"], row["error_code"]), ("UNCERTAIN", None, "PHOTOREAL_TIMEOUT"),
                         "durably: the database counts it too, a restart does not forget it")
        self.assertAlmostEqual(self.store.spend(), 0.08)
        self.assertEqual(P.usage(self.store)["account"], 0, "not counted for the account")
        self.setUp()
        self.fal.unreachable["submit"] = P.Unreachable(timeout=False)
        self.refused("PHOTOREAL_PROVIDER_BUSY")
        self.assertEqual(P.LEDGER.spend(), 0)

    def test_a_bad_key_or_no_credit_pauses_new_renders_and_reaches_health(self):
        self.fal.submit = (401, {"detail": "Invalid API key"})
        self.refused("PHOTOREAL_PROVIDER_KEY")
        sent = len(self.fal.calls)
        self.refused("PHOTOREAL_PROVIDER_KEY", render_id=OTHER)
        self.assertEqual(len(self.fal.calls), sent, "no render is sent while paused")
        self.assertNotIn(OTHER, self.store.rows)
        P._PAUSE["until"] = 0.0
        self.fal.submit = Fal().submit
        self.assertEqual(self.start(render_id=OTHER)["render"]["state"], "RUNNING")

    def test_an_operator_alert_is_listed_on_health(self):
        """The designer's mechanism: an ERROR-level ACS_ALERT line and the code
        on /health, which the uptime workflow turns into an issue."""
        self.addCleanup(lambda: acs_logging._ALERTS.pop("PHOTOREAL_PROVIDER_CREDIT", None))
        with patch.object(acs_logging, "alert", REAL_ALERT), patch.object(acs_logging.LOG, "error") as logged:
            P._alert("PHOTOREAL_PROVIDER_CREDIT", 402, "submit")
        self.assertIn("PHOTOREAL_PROVIDER_CREDIT", [a["code"] for a in acs_logging.recent_alerts()])
        self.assertEqual(logged.call_args.args, ("ACS_ALERT photoreal_provider",))
        self.assertEqual(logged.call_args.kwargs, {"error_code": "PHOTOREAL_PROVIDER_CREDIT", "status": 402,
                                                   "stage": "submit"})
        self.assertEqual(P.paused(), "PHOTOREAL_PROVIDER_CREDIT")
        uptime = (HERE.parents[1] / ".github/workflows/uptime-alert.yml").read_text(encoding="utf-8")
        self.assertIn("PHOTOREAL_PROVIDER_CREDIT", uptime, "the alert issue says what the code means")

    def test_a_capture_that_cannot_be_stored_is_never_sent(self):
        self.bucket.fail_upload = True
        self.assertIn("لم تُرسل", self.refused("PHOTOREAL_STORE_UNAVAILABLE"))
        self.assertEqual(self.fal.calls, [])
        self.assertEqual((self.store.rows[RENDER]["state"], P.LEDGER.spend(), P.LEDGER.account(ACTOR)), ("FAILED", 0, 0))
        self.assertEqual(self.store.spend(), 0.0, "never sent: not in the database's cap either")


class Configuration(Base):
    def test_without_a_key_the_service_says_it_is_not_on_yet_and_nothing_happens(self):
        with patch.dict("os.environ", {"FAL_KEY": ""}):
            self.assertEqual(self.refused("PHOTOREAL_NOT_CONFIGURED"), "الخدمة غير مفعّلة بعد.")
            listed = P.handle(self.store, PROJECT, ACTOR, {"action": "list"})
        self.assertEqual((listed["enabled"], listed["remaining"]), (False, None))
        self.assertEqual((self.store.rows, self.fal.calls, self.bucket.objects), ({}, [], {}))

    def test_the_capture_is_checked_on_the_server(self):
        cases = (("not base64 !", "PHOTOREAL_CAPTURE_INVALID"),
                 (base64.b64encode(b"\xff\xd8\xff\xe0 a jpeg").decode(), "PHOTOREAL_CAPTURE_INVALID"),
                 (base64.b64encode(png(2048, 1152)).decode(), "PHOTOREAL_CAPTURE_INVALID"),
                 (base64.b64encode(png(32, 32)).decode(), "PHOTOREAL_CAPTURE_INVALID"),
                 (base64.b64encode(png(1536, 864, extra=bytes(range(256)) * 16500)).decode(), "PHOTOREAL_CAPTURE_TOO_LARGE"))
        for value, code in cases:
            with self.subTest(code=code, size=len(value)):
                message = self.refused(code, capture_base64=value)
                if code.endswith("TOO_LARGE"):
                    self.assertIn("4 ميغابايت", message)
        self.refused("PHOTOREAL_INVALID", lighting="noon")
        self.refused("PHOTOREAL_INVALID", view_source="guest")
        self.refused("PHOTOREAL_INVALID", render_id="not-a-uuid")
        self.refused("PHOTOREAL_INVALID", extra_field=1)
        self.assertEqual((self.store.rows, self.fal.calls), ({}, []))


async def authorize(scope, send):
    scope["state"]["authenticated_user_id"] = ACTOR
    return True


async def call(middleware, payload, raw=None):
    scope = {"type": "http", "path": "/v1/projects/%s/workspace/photoreal" % PROJECT, "method": "POST",
             "headers": [], "state": {}, "client": ("127.0.0.1", 1)}
    body = raw if raw is not None else json.dumps(payload).encode()
    events = []

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message):
        events.append(message)

    await middleware(scope, receive, send)
    return events[0]["status"], json.loads(events[1]["body"])


class Route(Base):
    def setUp(self):
        super().setUp()
        self.middleware = H.WorkspaceMiddleware(None)
        for p in (patch.object(H.AUTH, "authorize_asgi", authorize),
                  patch.object(H.SESSION, "authenticated_supabase_plan_store", lambda scope: self.store)):
            p.start()
            self.addCleanup(p.stop)

    def http(self, payload, raw=None):
        return asyncio.run(call(self.middleware, payload, raw))

    def test_the_route_starts_follows_and_serves_a_render(self):
        status, body = self.http(command())
        self.assertEqual((status, body["render"]["state"]), (200, "RUNNING"))
        self.fal.statuses = [(200, {"status": "COMPLETED"})]
        status, body = self.http({"action": "status", "render_id": RENDER})
        self.assertEqual((status, body["render"]["state"]), (200, "SUCCEEDED"))
        status, body = self.http({"action": "file", "render_id": RENDER})
        self.assertEqual((status, base64.b64decode(body["data_base64"])), (200, RESULT))

    def test_original_view_is_read_only_and_scoped_like_the_finished_image(self):
        self.http(command())
        req = {"action": "file", "render_id": RENDER, "capture": True}
        self.assertEqual(self.http(req)[0], 404)
        self.fal.statuses = [(200, {"status": "COMPLETED"})]
        self.http({"action": "status", "render_id": RENDER})
        status, image = self.http(req)
        self.assertEqual((status, base64.b64decode(image["data_base64"])), (200, CAPTURE))
        self.assertEqual(self.http(dict(req, capture="yes"))[0], 400)
        self.store.rows[RENDER]["capture_path"] = PROJECT + "/" + OTHER + "/capture"
        self.assertEqual(self.http(req)[0], 404)
        self.assertEqual(len(self.fal.of("submit")), 1)

    def test_refusals_carry_their_status_and_arabic_only(self):
        with patch.dict("os.environ", {"FAL_KEY": ""}):
            status, body = self.http(command())
        self.assertEqual((status, body["error"]["code"], body["error"]["message"]),
                         (503, "PHOTOREAL_NOT_CONFIGURED", "الخدمة غير مفعّلة بعد."))
        self.store.extra_spend = 10
        status, body = self.http(command())
        self.assertEqual((status, body["error"]["code"]), (409, "PHOTOREAL_DAILY_CAP_REACHED"))
        self.store.extra_spend = 0
        self.fal.submit = (402, {"detail": "Exhausted balance"})
        status, body = self.http(command(render_id=AGAIN))
        self.assertEqual((status, body["error"]["code"]), (503, "PHOTOREAL_PROVIDER_CREDIT"))
        self.assertNotIn("Traceback", json.dumps(body))
        self.assertNotIn("Exhausted", json.dumps(body))
        status, body = self.http({"action": "file", "render_id": OTHER})
        self.assertEqual((status, body["error"]["code"]), (404, "PHOTOREAL_NOT_FOUND"))

    def test_a_body_over_the_capture_limit_is_refused_in_arabic_before_it_is_read_whole(self):
        raw = json.dumps(command(capture_base64="A" * (P.MAX_BODY + 10))).encode()
        status, body = self.http(None, raw=raw)
        self.assertEqual((status, body["error"]["code"]), (413, "PHOTOREAL_CAPTURE_TOO_LARGE"))
        self.assertIn("4 ميغابايت", body["error"]["message"])
        self.assertEqual(self.store.rows, {})

    def test_a_non_member_is_refused_before_the_capture_is_read(self):
        self.store.member = False
        status, body = self.http(command())
        self.assertEqual((status, body["error"]["code"]), (403, "PROJECT_ACCESS_DENIED"))
        self.assertEqual((self.store.rows, self.fal.calls), ({}, []))


class Boundaries(unittest.TestCase):
    def test_renders_are_never_an_engineering_deliverable_nor_read_into_the_model(self):
        root = HERE.parents[1]
        for name in ("acs_workspace_service.py", "acs_compiler.py", "acs_plan_drafting.py", "acs_plan_dxf.py",
                     "acs_plan_ifc_elements.py", "tools/acs_plan_handoff.py", "tools/acs_plan_cad_export.py",
                     "tools/acs_plan_pdf_export.py", "tools/acs_plan_ifc_export.py", "tools/acs_plan_svg_export.py",
                     "acs_designer_workspace.py", "acs_agent_designer.py"):
            text = (root / name).read_text(encoding="utf-8")
            self.assertNotIn("photoreal", text.lower(), name + " must not read renders")

    def test_the_migration_and_the_server_agree(self):
        root = HERE.parents[1]
        sql = (root / "supabase/migrations/20261130180000_acs_photoreal_renders.sql").read_text(encoding="utf-8")
        for needle in ("acs_photoreal_renders_one_running", "acs_photoreal_usage(p_exclude uuid[]",
                       "acs_photoreal_release_stale(p_project uuid)", "interval '15 minutes'",
                       "'day','sunset','night'", "'approved','designer'"):
            self.assertIn(needle, sql)
        self.assertEqual(P.STALE_S, 15 * 60)
        self.assertEqual((P.LIGHTING, P.VIEW_SOURCES), (("day", "sunset", "night"), ("approved", "designer")))
        import acs_supabase_plan_store as S
        self.assertEqual(S.RUNNING_RENDER_INDEX, "acs_photoreal_renders_one_running")
        docker = (root / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("acs_photoreal.py", docker, "the server image ships the module")


if __name__ == "__main__":
    unittest.main()
