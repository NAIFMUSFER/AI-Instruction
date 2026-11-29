"""The Managed Agents API stand-in shared by the designer tests.

Offline: FakeAPI (test_agent_designer) answers every request through
httpx.MockTransport, so no request leaves the process and no key is needed.
DesignerAPI adds what a finished design session holds: real file contents,
the villa the pilot designed on 2026-11-28 as its building.json. Used by
test_designer_workspace and by the browser backend's fake designer
(connected_workspace_browser_server.py --designer).
"""
from pathlib import Path
import sys

import httpx

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from test_agent_designer import FakeAPI, KEY  # noqa: E402,F401

VILLA = (HERE / "fixtures" / "designer" / "villa_pilot.building").read_bytes()


class DesignerAPI(FakeAPI):
    """FakeAPI whose session files carry real contents."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.contents = {}

    def __call__(self, request):
        if request.url.path.startswith("/v1/files/") and request.url.path.endswith("/content"):
            fid = request.url.path.split("/")[3]
            if fid in self.contents:
                self.sent.append(request)
                return httpx.Response(200, content=self.contents[fid])
        return super().__call__(request)

    def finish(self, sid, result="satisfied", building=VILLA):
        self.sessions[sid].update(status="idle", outcome_evaluations=[{"result": result, "iteration": 0}])
        self.files[sid] = [{"id": "file_bld0000001", "filename": "building.json", "size_bytes": len(building)},
                           {"id": "file_pdf0000001", "filename": "plans.pdf", "size_bytes": 14},
                           {"id": "file_chk0000001", "filename": "acs_validate.py", "size_bytes": 10},
                           {"id": "file_scr0000001", "filename": "design.py", "size_bytes": 10}]
        self.contents["file_bld0000001"] = building
