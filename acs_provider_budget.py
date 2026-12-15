"""Optional request budget, enabled only inside a dedicated proposal worker.

Before each AI request the job's money is asked too (FB-02, the general
manager's decision of 2026-12-15): the server's ledger must hold enough for it
(acs_workspace_progress.may_send). Refused or unanswered, the request is not
sent and the job stops as it does at its request limit
(ACS_PROVIDER_BUDGET_EXHAUSTED: what was done is kept, the job can be resumed);
the server names the stop by the ledger's code."""
from contextlib import contextmanager
from contextvars import ContextVar
import threading

_budget = ContextVar("acs_provider_request_budget", default=None)
# One request decided at a time: the count's check, the money's answer and the
# count itself (a worker serves one job; threads it starts share its count).
_GATE = threading.Lock()


def active():
    return _budget.get() is not None


def consume():
    import acs_api_errors as E
    from acs_workspace_progress import may_send, spent
    budget = _budget.get()
    with _GATE:
        if budget is not None and budget["used"] >= budget["limit"]:
            raise E.AcsApiError(E.ACS_PROVIDER_BUDGET_EXHAUSTED, retryable=False)
        # A thread the job starts may not see its count, but it sees the money.
        if not may_send(None if budget is None else budget["used"] + 1):
            raise E.AcsApiError(E.ACS_PROVIDER_BUDGET_EXHAUSTED, retryable=False)
        if budget is None:
            return
        budget["used"] += 1
        used = budget["used"]
    spent(used)


@contextmanager
def limited(limit, used=0):
    if type(limit) is not int or not 1 <= limit <= 12:
        raise ValueError("Invalid proposal request budget")
    if type(used) is not int or not 0 <= used <= limit:
        raise ValueError("Invalid consumed request budget")
    budget = {"limit": limit, "used": used}
    token = _budget.set(budget)
    try:
        yield budget
    finally:
        _budget.reset(token)
