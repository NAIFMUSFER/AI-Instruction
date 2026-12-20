"""Large downloads share a bounded transfer slot until delivery or disconnect."""
import asyncio
import base64
import json
import unittest
from unittest.mock import patch

import acs_workspace_http as H
from test_workspace_admission_resilience import Block
from test_workspace_job_lifecycle import JOB, PROJECT, Harness, call, command

DOWNLOAD = {"action": "designer_file", "job_id": JOB, "file_id": "file_glb0000001"}
EXPORT = {"action": "artifact", "format": "pdf", "revision_id": "plan_" + "a" * 32}
RAW = bytes(range(256)) * 2101 + b"!"
NAME = 'مبنى "١".glb'


class Transfers(Harness):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(H, "_ACTOR_WINDOWS", H.RL.MemoryBackend(max_keys=32)))
        self.enterContext(patch.object(H, "_designer_file_gates", {}))
        self.enterContext(patch.object(H, "_export_gates", {}))
        self.enterContext(patch.object(H, "_export_actors", {}))
        for key in ("EXPORT_SLOTS", "DESIGNER_FILE_SLOTS"):
            self.enterContext(patch.object(H, key, 1))
        self.read = self.enterContext(patch.object(H, "_read_job", return_value={"id": JOB, "state": "SUCCEEDED"}))
        self.file = self.enterContext(patch.object(H.DESIGNER, "file", return_value=(NAME, RAW)))
        self.export = self.enterContext(patch.object(H.SERVICE, "isolated_artifact", return_value={
            "ok": True, "filename": NAME, "data_base64": base64.b64encode(RAW).decode("ascii"),
            "receipt": {"test": "نماذج"}}))

    async def request(self, payload, send):
        scope = {"type": "http", "path": "/v1/projects/%s/workspace" % PROJECT, "method": "POST",
                 "headers": [], "state": {}, "client": ("127.0.0.1", 1)}
        async def receive():
            return {"type": "http.request", "body": json.dumps(payload).encode(), "more_body": False}
        await self.middleware(scope, receive, send)

    async def test_chunks_preserve_exact_bytes_headers_and_metadata(self):
        for payload in (DOWNLOAD, EXPORT):
            with self.subTest(payload=payload["action"]):
                events = []
                async def send(message):
                    events.append(message)
                await self.request(payload, send)
                self.assertEqual(events[0]["status"], 200)
                headers = dict(events[0]["headers"])
                self.assertEqual(headers[b"cache-control"], b"no-store, private")
                self.assertEqual(headers[b"content-type"], b"application/json; charset=utf-8")
                self.assertGreater(len(events), 3)
                self.assertTrue(all(m["more_body"] for m in events[1:-1]))
                self.assertFalse(events[-1]["more_body"])
                self.assertLessEqual(max(len(m["body"]) for m in events[1:]), 256 * 1024)
                body = b"".join(m["body"] for m in events[1:])
                self.assertEqual(int(headers[b"content-length"]), len(body))
                data = json.loads(body)
                self.assertEqual(data.get("name", data.get("filename")), NAME)
                self.assertEqual(base64.b64decode(data["data_base64"], validate=True), RAW)
                if payload is EXPORT:
                    self.assertEqual(data["receipt"], {"test": "نماذج"})
        self.assertEqual(H._export_actors, {})

    async def test_slow_client_holds_the_slot_through_the_final_byte(self):
        for payload, stage, timeout in ((DOWNLOAD, self.file, "DESIGNER_FILE_WAIT_S"),
                                        (EXPORT, self.export, "EXPORT_WAIT_S")):
            with self.subTest(payload=payload["action"]), patch.object(H, timeout, .05):
                blocked, release = asyncio.Event(), asyncio.Event()
                async def send(message):
                    if message["type"] == "http.response.body" and not message.get("more_body"):
                        blocked.set()
                        await release.wait()
                first = asyncio.create_task(self.request(payload, send))
                try:
                    await asyncio.wait_for(blocked.wait(), 3)
                    self.assertEqual((await call(self.middleware, payload))[0], 503)
                    self.assertEqual(stage.call_count, 1)
                finally:
                    release.set()
                    await first
                self.assertEqual((await call(self.middleware, payload))[0], 200)
                self.assertEqual(stage.call_count, 2)
        self.assertEqual(H._export_actors, {})

    async def test_cancelled_export_keeps_its_slot_until_the_thread_stops(self):
        slow = Block(lambda *a: {"ok": True, "data_base64": ""})
        with patch.object(H, "EXPORT_WAIT_S", .05), patch.object(H.SERVICE, "isolated_artifact", slow):
            first = asyncio.create_task(call(self.middleware, EXPORT))
            try:
                await asyncio.wait_for(slow.entered.wait(), 3)
                first.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await asyncio.wait_for(first, 1)
                self.assertTrue(H._export_actors)
                self.assertEqual((await call(self.middleware, EXPORT))[0], 503)
            finally:
                slow.release.set()
        self.assertEqual((await call(self.middleware, EXPORT))[0], 200)
        self.assertEqual(H._export_actors, {})

    async def test_send_disconnect_does_not_send_fresh_headers_and_releases_slot(self):
        starts = []
        async def send(message):
            if message["type"] == "http.response.start":
                starts.append(message["status"])
            else:
                raise OSError("client disconnected")
        with self.assertRaises(OSError):
            await self.request(EXPORT, send)
        self.assertEqual(starts, [200])
        self.assertEqual(H._export_actors, {})

    async def test_stalled_body_releases_the_slot_on_timeout(self):
        async def send(message):
            if message["type"] == "http.response.body":
                await asyncio.Event().wait()
        with patch.object(H, "FILE_STALL_S", .05), self.assertRaises(asyncio.TimeoutError):
            await self.request(EXPORT, send)
        self.assertEqual(H._export_actors, {})
        self.assertEqual((await call(self.middleware, EXPORT))[0], 200)

    async def test_an_export_cannot_take_a_worker_already_reserved_for_a_paid_job(self):
        self.read.return_value = None
        execute = Block(lambda *a, **kw: "saved")
        with patch.object(H, "JOB_CAPACITY", 1), patch.object(H.SERVICE, "generate_and_save", execute):
            self.assertEqual((await call(self.middleware, command()))[0], 202)
            try:
                await asyncio.wait_for(execute.entered.wait(), 3)
                self.assertEqual((await call(self.middleware, EXPORT))[0], 503)
                self.export.assert_not_called()
            finally:
                execute.release.set()
                await asyncio.gather(*list(self.middleware.tasks))
        self.assertEqual((await call(self.middleware, EXPORT))[0], 200)

    async def test_compilation_reduces_available_paid_capacity_before_the_hold(self):
        self.read.return_value = None
        compile_file = Block(lambda *a: {"ok": True, "data_base64": ""})
        with patch.object(H, "JOB_CAPACITY", 1), patch.object(H.SERVICE, "isolated_artifact", compile_file), \
                patch.object(H.SERVICE, "generate_and_save", return_value="saved"):
            first = asyncio.create_task(call(self.middleware, EXPORT))
            try:
                await asyncio.wait_for(compile_file.entered.wait(), 3)
                status, reply = await call(self.middleware, command())
                self.assertEqual(status, 503)
                self.assertEqual(reply["error"]["code"], "GENERATION_BUSY")
                self.assertEqual((self.table.rows, H.SPEND.MEMORY.rows, self.limiter.calls), ({}, {}, []))
            finally:
                compile_file.release.set()
                await first
                await asyncio.gather(*list(self.middleware.tasks))


class StateReads(Harness):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(H, "STATE_READ_SLOTS", 1))
        self.enterContext(patch.object(H, "STATE_READ_WAIT_S", .05))
        self.enterContext(patch.object(H, "_state_read_gates", {}))
        self.enterContext(patch.object(H.DESIGNER, "enabled", return_value=False))

    async def test_stalled_projection_keeps_job_polls_available_and_times_out_only_waiters(self):
        self.table.rows[JOB] = {"id": JOB, "project_id": PROJECT, "state": "SUCCEEDED", "revision_id": "saved"}
        slow = Block(lambda *args: {"ok": True, "head": None})
        with patch.object(H.SERVICE, "view", slow):
            first = asyncio.create_task(call(self.middleware, {"action": "state"}))
            try:
                await asyncio.wait_for(slow.entered.wait(), 2)
                with patch.object(H.SERVICE, "view") as queued:
                    status, body = await call(self.middleware, {"action": "state"})
                    self.assertEqual(status, 503)
                    self.assertEqual(body["error"]["code"], "STATE_BUSY")
                    self.assertTrue(body["error"]["retryable"])
                    self.assertEqual(body["error"]["message"], H.STATE_BUSY)
                    self.assertEqual((await self.poll())["state"], "SUCCEEDED")
                    queued.assert_not_called()
            finally:
                slow.release.set()
                self.assertEqual((await first)[0], 200)
        self.assertEqual((H.SPEND.MEMORY.rows, self.limiter.calls), ({}, []))

    async def test_cancelled_open_keeps_its_permit_until_the_worker_finishes(self):
        slow = Block(lambda *args: {"ok": True, "head": None})
        with patch.object(H.SERVICE, "view", slow):
            first = asyncio.create_task(call(self.middleware, {"action": "state"}))
            try:
                await asyncio.wait_for(slow.entered.wait(), 2)
                first.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await first
                with patch.object(H.SERVICE, "view") as queued:
                    self.assertEqual((await call(self.middleware, {"action": "state"}))[0], 503)
                    queued.assert_not_called()
            finally:
                slow.release.set()
                await asyncio.gather(*list(H._detached_transfers))
        with patch.object(H.SERVICE, "view", return_value={"ok": True, "head": None}):
            self.assertEqual((await call(self.middleware, {"action": "state"}))[0], 200)


class LargeInputs(Harness):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(H.SOURCES, "list_sources", return_value=[]))
        self.enterContext(patch.object(H.PHOTOREAL, "member", return_value=True))
        self.enterContext(patch.object(H, "LARGE_BODY_SLOTS", 1))
        self.enterContext(patch.object(H, "LARGE_BODY_WAIT_S", .05))

    async def post(self, length, receive, photo=False):
        route = "photoreal" if photo else "plan-source"
        headers = [] if length is None else [(b"content-length", str(length).encode())]
        scope = {"type": "http", "path": f"/v1/projects/{PROJECT}/workspace/{route}", "method": "POST",
                 "headers": headers, "state": {}, "client": ("127.0.0.1", 1)}
        events = []
        async def send(message):
            events.append(message)
        await self.middleware(scope, receive, send)
        return events[0]["status"], json.loads(b"".join(e["body"] for e in events[1:]))

    async def test_declared_size_is_checked_before_receiving_large_inputs(self):
        reads = []
        async def receive():
            reads.append(True)
            return {"type": "http.request", "body": b'{"action":"list"}'}
        for photo, limit in ((False, H.SOURCES.MAX_BODY), (True, H.PHOTOREAL.MAX_BODY)):
            status, _ = await self.post(limit + 1, receive, photo)
            self.assertEqual(status, 413)
        self.assertEqual(reads, [])

    async def test_open_queue_leaves_authenticated_uploads_available(self):
        import acs_cpu_pool as CPU
        raw = b'{"action":"upload"}' + b" " * H.HTTP.MAX_BODY_BYTES

        async def receive():
            return {"type": "http.request", "body": raw}

        slow = Block(lambda *args: {"ok": True, "head": None})
        with patch.object(H, "STATE_READ_SLOTS", 1), patch.object(H.SERVICE, "view", slow), \
                patch.object(H, "_ACTOR_WINDOWS", H.RL.MemoryBackend(max_keys=32)):
            first = asyncio.create_task(call(self.middleware, {"action": "state"}))
            try:
                await asyncio.wait_for(slow.entered.wait(), 2)
                with patch.object(H.AUTH, "authorize_asgi", wraps=H.AUTH.authorize_asgi) as authorize, \
                        patch.object(CPU, "run", return_value={}), \
                        patch.object(H.SOURCES, "save_source", return_value={"id": "saved"}) as store:
                    status, response = await self.post(len(raw), receive)
                    self.assertEqual((status, response["source"]["id"]), (200, "saved"))
                    authorize.assert_awaited_once()
                    store.assert_called_once()
            finally:
                slow.release.set()
                self.assertEqual((await first)[0], 200)

    async def test_large_and_chunked_requests_are_bounded_without_blocking_small_reads(self):
        blocked, release = asyncio.Event(), asyncio.Event()
        small = b'{"action":"list"}'
        large = small + b" " * H.HTTP.MAX_BODY_BYTES
        reads = []
        async def slow():
            blocked.set()
            await release.wait()
            return {"type": "http.request", "body": large}
        async def quick():
            reads.append(True)
            return {"type": "http.request", "body": small}
        first = asyncio.create_task(self.post(len(large), slow))
        try:
            await asyncio.wait_for(blocked.wait(), 2)
            for size in (len(large), None):
                status, response = await self.post(size, quick)
                self.assertEqual(status, 503)
                self.assertEqual(response["error"]["code"], "UPLOAD_BUSY")
                self.assertTrue(response["error"]["retryable"])
            self.assertEqual(reads, [], "queued uploads should not buffer their bodies")
            self.assertEqual((await self.post(len(small), quick))[0], 200)
            self.assertEqual(len(reads), 1)
        finally:
            release.set()
            self.assertEqual((await first)[0], 200)
        self.assertEqual((await self.post(None, quick))[0], 200)

    async def test_large_capture_keeps_its_permit_if_the_request_waiter_disconnects(self):
        capture = json.dumps({"action": "start", "capture_base64": "A" * H.HTTP.MAX_BODY_BYTES}).encode()
        async def receive():
            return {"type": "http.request", "body": capture}
        render = Block(lambda *a: {"ok": True})
        with patch.object(H.PHOTOREAL, "handle", render):
            first = asyncio.create_task(self.post(len(capture), receive, True))
            try:
                await asyncio.wait_for(render.entered.wait(), 2)
                first.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await first
                with patch.object(H.PHOTOREAL, "handle", return_value={"ok": True}) as second:
                    self.assertEqual((await self.post(len(capture), receive, True))[0], 503)
                    second.assert_not_called()
            finally:
                render.release.set()
        with patch.object(H.PHOTOREAL, "handle", return_value={"ok": True}):
            self.assertEqual((await self.post(len(capture), receive, True))[0], 200)


if __name__ == "__main__":
    unittest.main()
