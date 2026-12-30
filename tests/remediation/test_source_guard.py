"""Offline private scan contract. The socket peer sends fixed, synthetic verdicts."""
import os
import socket
import io
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import acs_plan_sources as S
from test_plan_source_upload import ACTOR, PROJECT, SOURCE, picture, upload


@unittest.skipUnless(hasattr(socket, "AF_UNIX"), "requires Unix sockets")
class SourceGuard(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = tmp.name + "/scan.sock"
        env = patch.dict(os.environ, ACS_PLAN_SCAN_REQUIRED="1", ACS_PLAN_SCAN_SOCKET=self.path)
        env.start()
        self.addCleanup(env.stop)

    def stream(self, raw, verdict):
        # Model the private stream in memory so CI never needs socket permissions.
        with patch.object(socket, "socket") as endpoint:
            peer = endpoint.return_value.__enter__.return_value
            peer.recv.side_effect = [verdict[:5], verdict[5:], b""]
            try:
                S.scan_private(raw)
            finally:
                endpoint.assert_called_once_with(socket.AF_UNIX, socket.SOCK_STREAM)
                peer.connect.assert_called_once_with(self.path)
                stream = io.BytesIO(b"".join(c.args[0] for c in peer.sendall.call_args_list))
                self.assertEqual(stream.read(10), b"zINSTREAM\0")
                received = bytearray()
                while True:
                    n, = struct.unpack("!I", stream.read(4))
                    if not n:
                        break
                    self.assertLessEqual(n, 65536)
                    received.extend(stream.read(n))
                self.assertEqual(stream.read(), b"")
                self.assertEqual(received, raw)

    def test_only_complete_clean_verdict_accepted(self):
        self.stream(b"synthetic" * 18000, b"stream: OK\0")
        for verdict in [b"stream: OK", b"", b"stream: unavailable ERROR\0", b"x" * 1024]:
            with self.assertRaises(S.PlanError) as caught:
                self.stream(picture(), verdict)
            self.assertEqual(caught.exception.code, "PLAN_SOURCE_UNAVAILABLE")

    def test_bad_verdict_private(self):
        with self.assertRaises(S.PlanError) as caught:
            self.stream(picture(), b"stream: internal-label FOUND\0")
        self.assertEqual(caught.exception.code, "INVALID_PLAN_SOURCE")
        self.assertNotIn("internal-label", str(caught.exception))

    def test_unavailable_before_decoding_or_inspection(self):
        for path in [self.path, "", "example.invalid", "local"]:
            with patch.dict(os.environ, ACS_PLAN_SCAN_SOCKET=path):
                for validate in [S.validate_upload, S.inspect_upload]:
                    command = upload()
                    if validate is S.inspect_upload:
                        command.pop("source_id")
                        command.update(action="inspect", media_type="image/vnd.dxf", name="sample.dxf")
                    result = validate(command)
                    self.assertEqual(result["error"]["code"], "PLAN_SOURCE_UNAVAILABLE")
                    self.assertNotIn("scan.sock", str(result))

    def test_no_partial_write_on_preview_failure(self):
        for off in ("0", "", " 0 ", "false"):      # a setting saved blank turns no upload away
            with patch.dict(os.environ, ACS_PLAN_SCAN_REQUIRED=off, ACS_PLAN_SCAN_SOCKET=""):
                checked = S.validate_upload(upload())
        with patch.object(S, "_upload_day_reached", return_value=False), patch.object(S, "object_request") as put, \
                patch.object(S, "scan_private", side_effect=[None, S.PlanError("INVALID_PLAN_SOURCE","رفض")]):
            with self.assertRaises(S.PlanError):
                S.save_source(None, PROJECT, ACTOR, checked)
            put.assert_not_called()

    def test_rescan_on_read_after_digest_check(self):
        with patch.object(S, "source", return_value={"sha256": S.sha(picture())}), \
                patch.object(S, "object_request", return_value=picture()):
            with self.assertRaises(S.PlanError) as caught:
                S.read_source(None, PROJECT, SOURCE)
            self.assertEqual(caught.exception.code, "PLAN_SOURCE_UNAVAILABLE")


if __name__ == "__main__":
    unittest.main()
