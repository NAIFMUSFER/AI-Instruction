"""The ACS Designer's deliverables are kept in our own Storage (audit 2026-11-29, DB-02).

A saved design's files (model, drawings, renders, report, building.json) were
served live from the provider's session. They are now copied into the private
bucket acs-design-files once the design is saved, a manifest written last, and
read from there first. Offline: the provider is designer_fake_api's DesignerAPI
through httpx.MockTransport, Storage is an in-memory bucket behind the same
request function (acs_designer_workspace.object_request), and that function's
own HTTP contract is checked against a stubbed urlopen. No network, no key.
"""
import asyncio
import base64
import hashlib
import io
import json
import sys
import threading
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

import httpx

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import acs_agent_designer as D  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402
from designer_fake_api import KEY, VILLA, DesignerAPI  # noqa: E402
from test_workspace_job_lifecycle import ACTOR, PROJECT, Allow, JobsTable, Workspace, authorize, call  # noqa: E402
import acs_workspace_http as H  # noqa: E402

JOB = "55555555-5555-4555-8555-555555555555"
SID = "sesn_0000000001"
MODEL = b"glTF" + bytes(2048)
REPORT = "# تقرير التصميم\n".encode("utf-8")
PREFIX = PROJECT + "/" + JOB + "/"


class Bucket:
    """acs-design-files as the Storage API keeps it for a project's member:
    objects by name, never replaced (x-upsert false: one that exists counts as
    done). Stands in for DW.object_request."""

    def __init__(self):
        self.objects, self.calls, self.lock = {}, [], threading.Lock()
        self.fail_upload, self.fail_read = set(), set()

    def __call__(self, store, method, name, raw=None, media=None):
        with self.lock:
            self.calls.append((method, name))
            if method == "GET":
                if name in self.fail_read:
                    raise PlanError("STORE_UNAVAILABLE", "تعذّر الوصول إلى ملفات التصميم المحفوظة.")
                if name not in self.objects:
                    raise DW.StoredMissing(name)
                return self.objects[name][0]
            if method == "POST":
                if name in self.fail_upload:
                    raise PlanError("STORE_UNAVAILABLE", "تعذّر الوصول إلى ملفات التصميم المحفوظة.")
                self.objects.setdefault(name, (bytes(raw), media))
                return None
            if method == "DELETE":
                self.objects.pop(name, None)
                return None
        raise AssertionError(method)

    def posted(self):
        return [name for method, name in self.calls if method == "POST"]

    def manifest(self):
        raw = self.objects.get(PREFIX + "manifest.json")
        return None if raw is None else json.loads(raw[0])


def finished_api():
    """A session that finished a design: building, PDF, model and report, plus
    ACS's own checks and the agent's script, which are not deliverables."""
    api = DesignerAPI()
    api.sessions[SID] = {"id": SID, "status": "running", "metadata": {"acs": D.PRODUCT_TAG, "project": PROJECT, "job": JOB}}
    api.finish(SID)
    api.files[SID] += [{"id": "file_glb0000001", "filename": "model.glb", "size_bytes": len(MODEL)},
                       {"id": "file_rep0000001", "filename": "report.md", "size_bytes": len(REPORT)}]
    api.contents.update(file_glb0000001=MODEL, file_rep0000001=REPORT)
    return api


def saved(**extra):
    return dict({"id": JOB, "project_id": PROJECT, "state": "SUCCEEDED",
                 "checkpoint": {"kind": "designer", "session_id": SID}}, **extra)


def content_reads(api):
    return [r.url.path.split("/")[3] for r in api.sent if r.url.path.endswith("/content")]


EXPECTED = {"file_bld0000001": ("building.json", VILLA, "application/json"),
            "file_pdf0000001": ("plans.pdf", b"%PDF-1.7 plans", "application/pdf"),
            "file_glb0000001": ("model.glb", MODEL, "model/gltf-binary"),
            "file_rep0000001": ("report.md", REPORT, "text/markdown")}


class Base(unittest.TestCase):
    def setUp(self):
        DW._MIRRORING.clear()
        DW._MIRROR_FAILED.clear()
        self.api = finished_api()
        self.client = self.api.client()
        self.bucket = Bucket()
        self.logged = []
        for p in (patch.object(DW, "object_request", self.bucket),
                  patch.object(DW, "_log", lambda event, exc=None, **f: self.logged.append(event))):
            p.start()
            self.addCleanup(p.stop)


class Mirror(Base):
    def test_every_deliverable_is_stored_then_the_manifest_last(self):
        self.assertTrue(DW.mirror(object(), PROJECT, saved(), self.client))
        posted = self.bucket.posted()
        self.assertEqual(posted[-1], PREFIX + "manifest.json", "the manifest is written last")
        self.assertEqual(sorted(posted[:-1]), sorted(PREFIX + fid for fid in EXPECTED))
        for fid, (filename, data, media) in EXPECTED.items():
            self.assertEqual(self.bucket.objects[PREFIX + fid], (data, media), filename + " stored byte for byte")
        self.assertNotIn(PREFIX + "file_chk0000001", self.bucket.objects, "ACS's own checks are not a deliverable")
        self.assertNotIn(PREFIX + "file_scr0000001", self.bucket.objects, "nor the agent's working script")
        manifest = self.bucket.manifest()
        self.assertEqual({e["file_id"]: (e["filename"], e["size"], e["sha256"], e["media_type"]) for e in manifest},
                         {fid: (n, len(d), hashlib.sha256(d).hexdigest(), m) for fid, (n, d, m) in EXPECTED.items()})
        self.assertEqual(self.bucket.objects[PREFIX + "manifest.json"][1], "application/json")
        self.assertEqual(self.logged, [])

    def test_a_second_copy_changes_nothing_and_asks_the_provider_nothing(self):
        self.assertTrue(DW.mirror(object(), PROJECT, saved(), self.client))
        sent, posted = len(self.api.sent), len(self.bucket.posted())
        self.assertTrue(DW.mirror(object(), PROJECT, saved(), self.client))
        self.assertEqual((len(self.api.sent), len(self.bucket.posted())), (sent, posted))

    def test_a_failed_upload_leaves_no_manifest_and_a_retry_copies_only_what_is_missing(self):
        self.bucket.fail_upload.add(PREFIX + "file_pdf0000001")
        self.assertFalse(DW.mirror(object(), PROJECT, saved(), self.client))
        self.assertIsNone(self.bucket.manifest(), "a partial copy has no manifest")
        self.assertIn("designer_files_store_failed", self.logged, "logged, never raised")
        stored_before = set(self.bucket.objects)
        self.assertTrue(stored_before, "the files before the failure are kept")
        self.bucket.fail_upload.clear()
        self.api.sent.clear()
        self.bucket.calls.clear()
        self.assertTrue(DW.mirror(object(), PROJECT, saved(), self.client))
        missing = sorted(fid for fid in EXPECTED if PREFIX + fid not in stored_before)
        # Review 65: every file is read from the provider again, so the manifest
        # records the provider's bytes, never what the bucket held; only what is
        # missing is stored.
        self.assertEqual(sorted(content_reads(self.api)), sorted(EXPECTED), "each file is checked against the provider")
        self.assertEqual(sorted(self.bucket.posted()), sorted([PREFIX + fid for fid in missing] + [PREFIX + "manifest.json"]),
                         "only what was not stored is stored again")
        self.assertEqual(len(self.bucket.manifest()), len(EXPECTED))

    def test_a_stored_file_that_is_not_the_providers_is_replaced_on_resume(self):
        """Review 65: a resumed copy took an object left in the bucket as it was,
        of the right size but other bytes, and the manifest recorded its hash."""
        for planted in (b"glTF" + b"\x01" * 2048, b"short"):
            with self.subTest(size=len(planted)):
                self.bucket.objects.clear()
                self.bucket.calls.clear()
                self.bucket.objects[PREFIX + "file_glb0000001"] = (planted, "model/gltf-binary")
                self.assertTrue(DW.mirror(object(), PROJECT, saved(), self.client))
                self.assertEqual(self.bucket.objects[PREFIX + "file_glb0000001"], (MODEL, "model/gltf-binary"),
                                 "the provider's bytes are stored in its place")
                self.assertIn(("DELETE", PREFIX + "file_glb0000001"), self.bucket.calls)
                entry = next(e for e in self.bucket.manifest() if e["file_id"] == "file_glb0000001")
                self.assertEqual((entry["size"], entry["sha256"]), (len(MODEL), hashlib.sha256(MODEL).hexdigest()))
                self.assertEqual(DW.file(PROJECT, saved(), "file_glb0000001", self.client, object()),
                                 ("model.glb", MODEL))

    def test_a_stored_file_that_is_the_providers_is_kept_on_resume(self):
        self.bucket.objects[PREFIX + "file_glb0000001"] = (MODEL, "model/gltf-binary")
        self.assertTrue(DW.mirror(object(), PROJECT, saved(), self.client))
        self.assertNotIn(PREFIX + "file_glb0000001", self.bucket.posted(), "the same bytes are not stored again")
        self.assertNotIn("DELETE", [method for method, _ in self.bucket.calls])

    def test_a_file_over_the_limit_is_refused_and_leaves_no_manifest(self):
        limit = max(len(data) for _, data, _ in EXPECTED.values()) + 100     # every other deliverable fits
        big = bytes(limit + 1)
        self.api.files[SID].append({"id": "file_big0000001", "filename": "render.png", "size_bytes": len(big)})
        self.api.contents["file_big0000001"] = big
        with patch.object(DW, "FILE_MAX_BYTES", limit):
            self.assertFalse(DW.mirror(object(), PROJECT, saved(), self.client))
            self.assertNotIn("file_big0000001", content_reads(self.api), "a listed size over the limit is not downloaded")
            # A listing that understates the size: the bytes themselves are refused.
            self.api.files[SID][-1]["size_bytes"] = 10
            self.assertFalse(DW.mirror(object(), PROJECT, saved(), self.client))
        self.assertIn("file_big0000001", content_reads(self.api))
        self.assertNotIn(PREFIX + "file_big0000001", self.bucket.objects)
        self.assertIsNone(self.bucket.manifest())

    def test_only_a_finished_design_with_a_session_is_copied(self):
        for row in ({"id": JOB, "state": "SUCCEEDED", "checkpoint": {"kind": "generation"}},
                    saved(state="RUNNING"), saved(state="FAILED", checkpoint={"kind": "designer", "session_id": None}),
                    saved(checkpoint={"kind": "designer", "session_id": None})):
            with self.subTest(row=row):
                self.assertFalse(DW.mirror(object(), PROJECT, row, self.client))
        self.assertEqual((self.bucket.calls, self.api.sent), ([], []))

    def test_a_design_that_failed_after_its_run_keeps_its_paid_files(self):
        """Live 2026-11-29: a hospital ran 35-40 minutes (USD 10.11) and failed at
        save as too large. Its drawings, model and report are copied like a saved
        design's, so they stay downloadable when the provider's session is gone."""
        self.assertTrue(DW.mirror(object(), PROJECT, saved(state="FAILED", error_code=DW.TOO_LARGE), self.client))
        self.assertEqual(sorted(e["file_id"] for e in self.bucket.manifest()), sorted(EXPECTED))
        self.api.sent.clear()
        listed = DW.files(PROJECT, saved(state="FAILED"), self.client, object())
        self.assertEqual(sorted(f["filename"] for f in listed), sorted(n for n, _, _ in EXPECTED.values()))
        self.assertEqual(DW.file(PROJECT, saved(state="FAILED"), "file_pdf0000001", self.client, object()),
                         ("plans.pdf", b"%PDF-1.7 plans"))
        self.assertEqual(self.api.sent, [], "served from our storage")

    def test_an_unreachable_provider_is_logged_not_raised(self):
        self.api.sessions.clear()
        self.assertFalse(DW.mirror(object(), PROJECT, saved(), self.client))
        self.assertEqual((self.bucket.posted(), self.logged), ([], ["designer_files_store_failed"]))

    def test_a_malformed_manifest_is_not_trusted_nor_overwritten(self):
        self.bucket.objects[PREFIX + "manifest.json"] = (b'[{"file_id":"../x"}]', "application/json")
        self.assertFalse(DW.mirror(object(), PROJECT, saved(), self.client))
        self.assertEqual(self.bucket.posted(), [])
        self.assertEqual([f["filename"] for f in DW.files(PROJECT, saved(), self.client, object())][:1], ["building.json"],
                         "the provider answers instead")


class Reads(Base):
    def setUp(self):
        super().setUp()
        self.assertTrue(DW.mirror(object(), PROJECT, saved(), self.client))
        self.provider_list = D.outputs(SID, self.client, tag=D.PRODUCT_TAG, project_id=PROJECT, deliverables=True)
        self.api.sent.clear()
        self.bucket.calls.clear()

    def test_the_list_and_every_file_come_from_storage_without_the_provider(self):
        listed = DW.files(PROJECT, saved(), self.client, object())
        self.assertEqual(listed, self.provider_list, "the same list, in the same shape, the UI received before")
        for fid, (filename, data, _) in EXPECTED.items():
            self.assertEqual(DW.file(PROJECT, saved(), fid, self.client, object()), (filename, data))
        self.assertEqual(self.api.sent, [], "no provider call")

    def test_a_file_the_manifest_does_not_list_is_refused_without_the_provider(self):
        for fid in ("file_chk0000001", "file_zzz0000001", "../manifest.json"):
            with self.subTest(fid=fid), self.assertRaises(PlanError) as refused:
                DW.file(PROJECT, saved(), fid, self.client, object())
            self.assertEqual(refused.exception.code, "REVISION_NOT_FOUND")
        self.assertEqual(self.api.sent, [])

    def test_a_sha_mismatch_falls_back_to_the_provider(self):
        name = PREFIX + "file_glb0000001"
        self.bucket.objects[name] = (b"glTF tampered", "model/gltf-binary")
        self.assertEqual(DW.file(PROJECT, saved(), "file_glb0000001", self.client, object()), ("model.glb", MODEL))
        self.assertIn("file_glb0000001", content_reads(self.api), "the provider's copy is served")
        self.assertIn("designer_file_storage_mismatch", self.logged)

    def test_a_storage_read_error_falls_back_to_the_provider(self):
        self.bucket.fail_read.add(PREFIX + "file_pdf0000001")
        self.assertEqual(DW.file(PROJECT, saved(), "file_pdf0000001", self.client, object()), ("plans.pdf", b"%PDF-1.7 plans"))
        self.bucket.fail_read.add(PREFIX + "manifest.json")
        self.assertEqual(DW.files(PROJECT, saved(), self.client, object()), self.provider_list)
        self.assertIn("designer_files_manifest_unreadable", self.logged)

    def test_a_non_designer_job_is_refused_as_today(self):
        row = {"id": JOB, "state": "SUCCEEDED", "checkpoint": {"kind": "generation"}}
        for read in (lambda: DW.files(PROJECT, row, self.client, object()),
                     lambda: DW.file(PROJECT, row, "file_pdf0000001", self.client, object())):
            with self.assertRaises(PlanError) as refused:
                read()
            self.assertEqual(refused.exception.code, "REVISION_NOT_FOUND")
        self.assertEqual((self.bucket.calls, self.api.sent), ([], []))


class Backfill(Base):
    """A design saved before DB-02 has no manifest: the provider answers, and the
    copy starts in the background."""

    def setUp(self):
        super().setUp()
        self.started = []
        p = patch.object(DW, "_spawn", lambda target: self.started.append(target) or "thread")
        p.start()
        self.addCleanup(p.stop)

    def test_the_first_open_answers_from_the_provider_and_starts_the_copy(self):
        listed = DW.files(PROJECT, saved(), self.client, object())
        self.assertEqual([f["filename"] for f in listed], ["building.json", "plans.pdf", "model.glb", "report.md"])
        self.assertEqual((len(self.started), self.bucket.posted()), (1, []), "started, not run in the answer")
        self.assertEqual(DW.files(PROJECT, saved(), self.client, object()), listed)
        self.assertEqual(len(self.started), 1, "one copy per design at a time")
        self.started.pop()()
        self.api.sent.clear()
        self.assertEqual(DW.files(PROJECT, saved(), self.client, object()), listed)
        self.assertEqual(DW.file(PROJECT, saved(), "file_glb0000001", self.client, object()), ("model.glb", MODEL))
        self.assertEqual(self.api.sent, [], "kept: later opens need no provider")

    def test_a_download_also_starts_the_copy(self):
        self.assertEqual(DW.file(PROJECT, saved(), "file_pdf0000001", self.client, object()), ("plans.pdf", b"%PDF-1.7 plans"))
        self.assertEqual(len(self.started), 1)

    def test_a_failed_copy_waits_before_it_is_tried_again(self):
        self.bucket.fail_upload.add(PREFIX + "file_pdf0000001")
        DW.files(PROJECT, saved(), self.client, object())
        self.started.pop()()
        self.assertIsNone(self.bucket.manifest())
        DW.files(PROJECT, saved(), self.client, object())
        self.assertEqual(self.started, [], "not again within MIRROR_RETRY_S")
        self.bucket.fail_upload.clear()
        with patch.object(DW, "MIRROR_RETRY_S", 0.0):
            DW.files(PROJECT, saved(), self.client, object())
        self.started.pop()()
        self.assertEqual(len(self.bucket.manifest()), len(EXPECTED))

    def test_a_job_still_running_is_not_copied(self):
        DW.files(PROJECT, saved(state="RUNNING"), self.client, object())
        self.assertEqual(self.started, [])

    def test_an_oversize_file_is_still_refused_from_the_provider(self):
        with patch.object(DW, "FILE_MAX_BYTES", 1024), self.assertRaises(PlanError) as refused:
            DW.file(PROJECT, saved(), "file_glb0000001", self.client, object())
        self.assertEqual(refused.exception.code, "ARTIFACT_TOO_LARGE")


class AfterTheDesignIsSaved(unittest.IsolatedAsyncioTestCase):
    """Through the workspace route, as the page drives it."""

    def setUp(self):
        D._UPLOADED.clear()
        DW._LAST.clear()
        DW._MIRRORING.clear()
        DW._MIRROR_FAILED.clear()
        self.api = DesignerAPI()
        self.bucket = Bucket()
        self.table = JobsTable()
        self.threads, self.held = [], None
        self.middleware = H.WorkspaceMiddleware(None)
        H.SPEND.MEMORY.reset()      # FB-02: each test starts an empty day in the money ledger
        self.addCleanup(H.SPEND.MEMORY.reset)
        real_client, real_spawn = D.Client, DW._spawn

        def spawn(target):
            if self.held is not None:          # the test runs it when it chooses
                self.held.append(target)
                return "held"
            thread = real_spawn(target)
            self.threads.append(thread)
            return thread
        for p in (patch.object(H.AUTH, "authorize_asgi", authorize),
                  patch.object(H.SESSION, "authenticated_supabase_plan_store", lambda scope: self.table),
                  patch.object(H.SERVICE, "workspace", lambda *a: Workspace()),
                  patch.object(H.RL, "default_limiter", lambda: Allow()),
                  patch.object(D, "Client", lambda *a, **k: real_client(key=KEY, transport=httpx.MockTransport(self.api))),
                  patch.object(DW, "admit", lambda *a: "plan_designed"),
                  patch.object(DW, "object_request", self.bucket),
                  patch.object(DW, "_spawn", spawn),
                  patch.dict("os.environ", {"ACS_DESIGNER_USER_IDS": ACTOR})):
            p.start()
            self.addCleanup(p.stop)

    async def finish_design(self):
        status, body = await call(self.middleware, {"action": "design", "job_id": JOB, "brief": "فيلا دورين",
                                                    "expected_head": None, "confirmed": True})
        self.assertEqual(status, 202)
        sid = self.table.rows[JOB]["checkpoint"]["session_id"]
        self.api.finish(sid)
        DW._LAST.clear()
        status, body = await call(self.middleware, {"action": "job", "job_id": JOB})
        self.assertEqual(body["job"]["state"], "SUCCEEDED")
        return sid

    async def test_the_poll_that_saves_the_design_starts_the_copy_without_waiting_for_it(self):
        self.held = []
        await self.finish_design()
        self.assertEqual((len(self.held), self.bucket.posted()), (1, []), "the answer did not wait for the copy")
        self.held.pop()()
        self.assertEqual({e["filename"] for e in self.bucket.manifest()}, {"building.json", "plans.pdf"})

    async def test_after_the_copy_the_files_are_served_from_storage(self):
        await self.finish_design()
        for thread in self.threads:
            await asyncio.to_thread(thread.join, 10)
        self.assertIsNotNone(self.bucket.manifest(), "copied once the design was saved")
        self.api.sent.clear()
        status, body = await call(self.middleware, {"action": "designer_files", "job_id": JOB})
        self.assertEqual(sorted(f["filename"] for f in body["files"]), ["building.json", "plans.pdf"])
        self.assertEqual(set(body["files"][0]), {"file_id", "filename", "size_bytes"})
        status, body = await call(self.middleware, {"action": "designer_file", "job_id": JOB, "file_id": "file_bld0000001"})
        self.assertEqual((status, body["name"], base64.b64decode(body["data_base64"])), (200, "building.json", VILLA))
        status, body = await call(self.middleware, {"action": "designer_file", "job_id": JOB, "file_id": "file_chk0000001"})
        self.assertEqual((status, body["error"]["code"]), (404, "REVISION_NOT_FOUND"))
        self.assertEqual(self.api.sent, [], "no provider call once the files are ours")

    async def test_booklet_keeps_originals_and_downloads_only_the_same_projects_designer_photos(self):
        from pypdf import PdfReader
        from PIL import Image

        pdf = (HERE / "fixtures" / "designer" / "drawing_text" / "shaped.pdf").read_bytes()
        original = self.api.finish

        def finish(sid):
            original(sid)
            self.api.files[sid][1]["size_bytes"] = len(pdf)
            self.api.contents["file_pdf0000001"] = pdf
            self.api.files[sid].append({"id": "file_rep0000001", "filename": "report.md", "size_bytes": len(REPORT)})
            self.api.contents["file_rep0000001"] = REPORT

        self.api.finish = finish
        await self.finish_design()
        for thread in self.threads:
            await asyncio.to_thread(thread.join, 10)
        self.api.sent.clear()
        cmd = {"action": "designer_booklet", "job_id": JOB}
        revision = self.table.rows[JOB]["revision_id"]
        self.assertTrue(revision)
        photo = H.PHOTOREAL
        rid = "77777777-7777-4777-8777-777777777777"
        obj = photo.object_name(PROJECT, rid, "render")
        row = dict(project_id=PROJECT, id=rid, result_path=obj, kind="image", view_source="designer",
                   revision_id=revision, state="SUCCEEDED")
        stream = io.BytesIO()
        Image.new("RGB", (640, 480), "indigo").save(stream, format="PNG")
        read = self.table._request

        def gallery(method, path, *args, **kwargs):
            if path.startswith(photo.TABLE + "?"):
                self.assertEqual(method, "GET")
                self.assertIn("project_id=eq." + PROJECT, path)
                return [dict(row, project_id="other"), dict(row, revision_id="old"), dict(row, view_source="edited"),
                        dict(row, result_path="other"), row, row]
            return read(method, path, *args, **kwargs)

        with patch.object(self.table, "_request", gallery), patch.object(photo, "_object", return_value=stream.getvalue()) as image:
            status, denied = await call(self.middleware, dict(cmd, revision_id="other"))
            self.assertFalse(denied["ok"])
            image.assert_not_called()
            status, result = await call(self.middleware, cmd)
            self.assertEqual(status, 200, result.get("error"))
            self.assertEqual(result["name"], "booklet.pdf")
            doc = PdfReader(io.BytesIO(base64.b64decode(result["data_base64"])))
            self.assertGreaterEqual(len(doc.pages), len(PdfReader(io.BytesIO(pdf)).pages) + 3)
            self.assertEqual(doc.pages[1].mediabox, PdfReader(io.BytesIO(pdf)).pages[0].mediabox)
            image.assert_called_once_with(self.table, "GET", obj)
            self.assertEqual(self.api.sent, [])
            image.reset_mock()
            with patch.object(DW, "files_withheld", return_value=True):
                status, denied = await call(self.middleware, cmd)
                self.assertEqual((status, denied["error"]["code"]), (404, "REVISION_NOT_FOUND"))
            image.assert_not_called()

    async def test_damaged_plan_has_no_invented_booklet_and_original_remains_available(self):
        await self.finish_design()
        for thread in self.threads:
            await asyncio.to_thread(thread.join, 10)
        status, error = await call(self.middleware, {"action": "designer_booklet", "job_id": JOB})
        self.assertFalse(error["ok"])
        self.assertNotIn("data_base64", error)
        status, doc = await call(self.middleware, {"action": "designer_file", "job_id": JOB, "file_id": "file_pdf0000001"})
        self.assertEqual(base64.b64decode(doc["data_base64"]), b"%PDF-1.7 plans")


class Response:
    def __init__(self, data):
        self.data = data

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, limit=-1):
        return self.data if limit < 0 else self.data[:limit]


class Store:
    _base = "https://project.supabase.example"

    def _headers(self):
        return {"Authorization": "Bearer user-session-token", "apikey": "publishable", "Accept": "application/json",
                "Content-Type": "application/json"}


def refusal(code, body=None):
    raw = json.dumps(body).encode() if body is not None else b""
    return urllib.error.HTTPError("https://project.supabase.example", code, "x", {}, io.BytesIO(raw))


class StorageRequest(unittest.TestCase):
    """The real request function: the user's own token, the fixed private
    bucket, no replacing, and the Storage API's errors read as they mean."""

    def answer(self, outcome):
        self.sent = []

        def urlopen(request, timeout=None):
            self.sent.append(request)
            if isinstance(outcome, Exception):
                raise outcome
            return Response(outcome)
        return patch("urllib.request.urlopen", urlopen)

    def test_an_upload_uses_the_users_token_on_the_fixed_private_path_and_never_replaces(self):
        with self.answer(b'{"Key":"x"}'):
            self.assertIsNone(DW.object_request(Store(), "POST", PREFIX + "file_glb0000001", MODEL, "model/gltf-binary"))
        [request] = self.sent
        self.assertEqual((request.get_method(), request.full_url),
                         ("POST", "https://project.supabase.example/storage/v1/object/acs-design-files/" + PREFIX + "file_glb0000001"))
        headers = {k.lower(): v for k, v in request.header_items()}
        self.assertEqual((headers["authorization"], headers["x-upsert"], headers["content-type"]),
                         ("Bearer user-session-token", "false", "model/gltf-binary"))
        self.assertEqual(request.data, MODEL)

    def test_a_read_returns_the_bytes_and_a_missing_object_says_so(self):
        with self.answer(MODEL):
            self.assertEqual(DW.object_request(Store(), "GET", PREFIX + "file_glb0000001"), MODEL)
        self.assertNotIn("content-type", {k.lower() for k, _ in self.sent[0].header_items()})
        for missing in (refusal(404), refusal(400, {"statusCode": "404", "error": "not_found", "message": "Object not found"})):
            with self.answer(missing), self.assertRaises(DW.StoredMissing):
                DW.object_request(Store(), "GET", PREFIX + "manifest.json")

    def test_an_object_that_exists_counts_as_done(self):
        for exists in (refusal(409), refusal(400, {"statusCode": "409", "error": "Duplicate"})):
            with self.answer(exists):
                self.assertIsNone(DW.object_request(Store(), "POST", PREFIX + "manifest.json", b"[]", "application/json"))

    def test_any_other_answer_fails_closed(self):
        for outcome in (refusal(400, {"statusCode": "403", "error": "Unauthorized"}), refusal(500),
                        urllib.error.URLError("down"), TimeoutError()):
            for method in ("GET", "POST"):
                with self.subTest(outcome=outcome, method=method), self.answer(outcome), self.assertRaises(PlanError) as failed:
                    DW.object_request(Store(), method, PREFIX + "manifest.json", b"[]" if method == "POST" else None)
                self.assertEqual(failed.exception.code, "STORE_UNAVAILABLE")

    def test_a_stored_object_over_the_limit_is_refused(self):
        with patch.object(DW, "FILE_MAX_BYTES", 16), self.answer(bytes(17)), self.assertRaises(PlanError) as refused:
            DW.object_request(Store(), "GET", PREFIX + "file_glb0000001")
        self.assertEqual(refused.exception.code, "ARTIFACT_TOO_LARGE")

    def test_only_the_fixed_names_are_built(self):
        self.assertEqual(DW.object_name(PROJECT, JOB, "file_glb0000001"), PREFIX + "file_glb0000001")
        self.assertEqual(DW.object_name(PROJECT, JOB, "manifest.json"), PREFIX + "manifest.json")
        for project, job, part in ((PROJECT, JOB, "../manifest.json"), (PROJECT, JOB, "file_glb0000001\n"),
                                   (PROJECT, JOB, "model.glb"), ("AAAAAAAA-AAAA-4AAA-8AAA-AAAAAAAAAAAA", JOB, "file_glb0000001"),
                                   (PROJECT, "x/" + JOB, "file_glb0000001"), (PROJECT, None, "manifest.json")):
            with self.subTest(part=part), self.assertRaises(PlanError):
                DW.object_name(project, job, part)



class DesignerFileSlotTests(unittest.TestCase):
    """Audit SC-03/V-01: a designer file is sent as base64 inside JSON, three to four times
    its size in memory, on one 512 MB process. At most two are read and encoded at once."""

    def test_a_third_file_waits_then_is_told_to_retry(self):
        import acs_workspace_http as H

        async def go():
            first, second = H._designer_file_slot(), H._designer_file_slot()
            await first.__aenter__()
            await second.__aenter__()
            with patch.object(H, "DESIGNER_FILE_WAIT_S", 0.05), self.assertRaises(PlanError) as refused:
                async with H._designer_file_slot():
                    pass
            self.assertEqual(refused.exception.code, "STORE_UNAVAILABLE")
            self.assertIn("حاول بعد دقيقة", str(refused.exception))
            # A slot that comes free is taken by the one waiting.
            waiting = asyncio.ensure_future(H._designer_file_slot().__aenter__())
            await asyncio.sleep(0.01)
            self.assertFalse(waiting.done())
            await first.__aexit__(None, None, None)
            third = await asyncio.wait_for(waiting, 1)
            await third.__aexit__(None, None, None)
            await second.__aexit__(None, None, None)

        asyncio.run(go())
        asyncio.run(go())  # a new event loop gets its own gate

    def test_the_file_is_encoded_inside_the_slot(self):
        import acs_workspace_http as H
        async def transfer():
            parts = []
            async def send(message):
                if message["type"] == "http.response.body":
                    parts.append(message["body"])
            async with H._designer_file_slot() as slot:
                name, raw = await slot.run(H.DESIGNER.file, "p", {"id": "j"}, "f1", None, "store")
                await H._send_download({}, send, {"name": name}, raw)
            return json.loads(b"".join(parts))

        with patch.object(H.DESIGNER, "file", return_value=("model.glb", b"\x00glTF")) as read:
            self.assertEqual(asyncio.run(transfer()),
                             {"name": "model.glb", "data_base64": base64.b64encode(b"\x00glTF").decode("ascii")})
        read.assert_called_once_with("p", {"id": "j"}, "f1", None, "store")

if __name__ == "__main__":
    unittest.main(verbosity=2)
