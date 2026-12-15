"""The Managed Agents API stand-in shared by the designer tests.

Offline: FakeAPI (test_agent_designer) answers every request through
httpx.MockTransport, so no request leaves the process and no key is needed.
DesignerAPI adds what a finished design session holds: real file contents,
the villa the pilot designed on 2026-11-28 as its building.json. Used by
test_designer_workspace and by the browser backend's fake designer
(connected_workspace_browser_server.py --designer). BudgetAPI adds sessions
that spend against their cap and pause at it, as the platform's session budgets
do (test_designer_spend_steps, test_spend_ledger_postgres).
"""
import json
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


class BudgetAPI(DesignerAPI):
    """DesignerAPI whose sessions spend against their cap as the platform does
    (Managed Agents session budgets, FB-02 round 3).

    work(sid, cents) is one model request: refused before it starts when the
    session has reached its cap (it pauses: idle, session.status_idle with
    stop_reason budget_reached); the request that crosses the cap completes.
    POST /v1/sessions/{id} with a budget changes the cap: one not strictly above
    the consumed cost is a 400 (and the session's usage catches up with what it
    had not shown yet, ``unseen``); an accepted one resumes a paused session.
    A budget of null (removal) is recorded and refused here: ACS never sends it."""

    LOW = "budget.max_list_cost must be greater than the session's consumed list cost"

    def __init__(self, **kw):
        super().__init__(**kw)
        import threading
        self.lock = threading.RLock()
        self.unseen = {}          # sid -> cents consumed that the session's usage does not show yet
        self.budgets = []         # (sid, cents asked, accepted)
        self.removed = []
        self._tick = 0

    def open(self, sid, cap, project, job, actor="actor", spent=0):
        """A running workspace session capped at ``cap`` cents."""
        with self.lock:
            self.sessions[sid] = {
                "id": sid, "status": "running", "outcome_evaluations": [{"result": "running", "iteration": 0}],
                "metadata": {"acs": "designer", "project": project, "job": job, "actor": actor},
                "usage": {"list_cost": {"amount": str(spent), "currency": "USD"}, "active_seconds": 60},
                "budget": {"type": "limit", "max_list_cost": {"amount": str(cap), "currency": "USD"}}}
        return sid

    def cost(self, sid):
        return int(self.sessions[sid]["usage"]["list_cost"]["amount"])

    def cap(self, sid):
        return int(self.sessions[sid]["budget"]["max_list_cost"]["amount"])

    def _now(self):
        self._tick += 1
        return "2026-12-15T10:%02d:%02d.%06dZ" % (self._tick // 3600 % 60, self._tick // 60 % 60, self._tick)

    def pause(self, sid):
        with self.lock:
            self.sessions[sid]["status"] = "idle"
            self.events.setdefault(sid, []).append({"type": "session.status_idle", "processed_at": self._now(),
                                                    "stop_reason": {"type": "budget_reached"}})

    def end(self, sid, reason="end_turn"):
        with self.lock:
            self.sessions[sid]["status"] = "idle"
            self.events.setdefault(sid, []).append({"type": "session.status_idle", "processed_at": self._now(),
                                                    "stop_reason": {"type": reason}})

    def work(self, sid, cents):
        """One model request of ``cents``; False when the session is not running
        (paused at its cap, or ended): nothing is spent."""
        with self.lock:
            s = self.sessions[sid]
            if s["status"] != "running":
                return False
            if self.cost(sid) + self.unseen.get(sid, 0) >= self.cap(sid):
                self.pause(sid)                  # the gate before each request
                return False
            s["usage"]["list_cost"]["amount"] = str(self.cost(sid) + cents)
            if self.cost(sid) + self.unseen.get(sid, 0) >= self.cap(sid):
                self.pause(sid)                  # the request that crossed it completed
            return True

    def __call__(self, request):
        path, method = request.url.path, request.method
        parts = path.split("/")
        if method == "POST" and len(parts) == 4 and parts[1:3] == ["v1", "sessions"] and parts[3].startswith("sesn_"):
            sid = parts[3]
            self.sent.append(request)
            body = json.loads(request.content)
            with self.lock:
                s = self.sessions.get(sid)
                if s is None:
                    return httpx.Response(404, json={"error": {}})
                if "budget" in body and body["budget"] is None:
                    self.removed.append(sid)
                    return httpx.Response(400, json={"error": {"type": "invalid_request_error"}})
                amount = int(body["budget"]["max_list_cost"]["amount"])
                consumed = self.cost(sid) + self.unseen.get(sid, 0)
                if amount <= consumed:
                    self.budgets.append((sid, amount, False))
                    s["usage"]["list_cost"]["amount"] = str(consumed)      # its usage catches up
                    self.unseen.pop(sid, None)
                    return httpx.Response(400, json={"error": {"type": "invalid_request_error", "message": self.LOW}})
                self.budgets.append((sid, amount, True))
                s["budget"] = {"type": "limit", "max_list_cost": {"amount": str(amount), "currency": "USD"}}
                paused = [e for e in self.events.get(sid, []) if e.get("type") == "session.status_idle"]
                if s["status"] == "idle" and paused and paused[-1]["stop_reason"]["type"] == "budget_reached":
                    s["status"] = "running"      # an accepted change resumes the paused work
                return httpx.Response(200, json=s)
        return super().__call__(request)
