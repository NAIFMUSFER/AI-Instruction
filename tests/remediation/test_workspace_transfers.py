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


if __name__ == "__main__":
    unittest.main()
