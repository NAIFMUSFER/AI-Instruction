"""Authenticated Supabase/PostgREST adapter for ACS Plan-first v2.

The adapter implements :class:`acs_plan_store_port.PlanStorePort` without a
service-role key. Each instance is request/session scoped to one already-verified
Supabase user access token and subject. Database RLS plus the atomic RPC boundary
provide the durable authorization/concurrency enforcement; the Python side keeps
all canonical receipt/hash validation authoritative before any write.

No CAD/BIM/3D artifact is accepted as authoring state here. Only canonical plan
revision and engineer approval receipts cross this boundary.
"""
from __future__ import annotations

import http.client
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any, Callable

from acs_plan_review import MAX_REVISIONS, PlanError
from acs_plan_store import (
    MAX_STORE_BYTES,
    approval_document,
    revision_document,
    _validate_approval_shape,
    _validate_revision_document,
)
from acs_plan_store_port import SNAPSHOT_SCHEMA

SCHEMA = "acs.plan-store/1.0"
# One revision row (its document, at most MAX_STORE_BYTES, with its approval) is
# the largest answer the workspace reads; history pages carry metadata only.
_MAX_RESPONSE_BYTES = MAX_STORE_BYTES + 1_000_000
# Review 28: the workspace read its revisions one request each. They now come
# several to a request, sized from the bytes per revision of the read before so
# an answer stays near this size; an answer past the ceiling is asked again in
# halves, and only one revision too large alone fails as before.
_REVISION_BATCH = 25
_REVISION_BATCH_BYTES = 1_000_000

# A function, table or column this server uses and the database does not have: a migration of
# supabase/migrations was not applied before the deploy. It never passes by itself.
_NOT_IN_DATABASE = frozenset({"PGRST202", "PGRST204", "PGRST205", "42703", "42883", "42P01"})
RUNNING_JOB_INDEX = "acs_workspace_jobs_one_running"
RESUME_JOB_INDEX = "acs_workspace_jobs_one_resume"
# One AI photoreal render running per project (acs_photoreal).
RUNNING_RENDER_INDEX = "acs_photoreal_renders_one_running"
# The shared rate-limit counters (acs_rate_limit.SharedWindows): PostgREST
# answers 404 naming this function until its migration is applied, and the
# limiter then keeps its in-process counts alone (/health says not_installed).
RATE_LIMIT_RPC = "acs_rate_limit_check"
# Frees the project of a job whose worker, in a live server process, has ended
# (acs_workspace_http._release_dead). Until its migration is applied PostgREST
# answers 404 (PGRST202) and the server keeps the 35-minute release alone.
DEAD_JOB_RPC = "acs_release_dead_job"
# The owner's admin page (acs_admin): until 20261207120000_acs_admin_page.sql is
# applied PostgREST answers 404 (PGRST202) and the page says to apply it.
ADMIN_RPCS = ("acs_admin_report", "acs_admin_set_balance")
JOURNEY_ADMIN_RPC = "acs_admin_journey"   # 20261208120000_acs_journey_events.sql
JOURNEY_TRIAL_RPC = "acs_admin_journey_since"   # 20261215120000_acs_admin_journey_trial.sql
TRIAL_USAGE_RPC = "acs_server_design_usage"
SERVER_PHOTO_MISSING = "SERVER_PHOTO_MISSING"   # 20261225170000_acs_server_counters.sql is not applied yet
TRIAL_PREVIEW_TIMEOUT_S = 1.5
_ERROR_MAP = {
    "ACS_WRITE_UNAVAILABLE": ("STORE_UNAVAILABLE", "Server write authority is unavailable"),
    "ACS_PROJECT_NOT_FOUND": ("PROJECT_NOT_FOUND", "Project does not exist or is not accessible"),
    "ACS_PROJECT_ACCESS_DENIED": ("PROJECT_ACCESS_DENIED", "Authenticated actor lacks the required project role"),
    "ACS_STALE_REVISION": ("STALE_REVISION", "Persisted project head changed; rebase explicitly"),
    "ACS_INVALID_REVISION_CHAIN": ("INVALID_REVISION_CHAIN", "Revision chain does not match persisted head"),
    "ACS_REVISION_EXISTS": ("REVISION_EXISTS", "Revision/version already exists in this project"),
    "ACS_REVISION_NOT_FOUND": ("REVISION_NOT_FOUND", "Approval revision is not persisted"),
    "ACS_APPROVAL_RECEIPT_CHANGED": ("APPROVAL_RECEIPT_CHANGED", "Approval does not match persisted revision/lock receipt"),
    "ACS_APPROVAL_EXISTS": ("APPROVAL_EXISTS", "Approval receipt is immutable once persisted"),
    "ACS_ADMIN_NOT_LISTED": ("ADMIN_NOT_LISTED", "The account is not on the database's admin list"),
    "ACS_ADMIN_BALANCE_INVALID": ("ADMIN_BALANCE_INVALID", "The balance or its time is out of bounds"),
    # Audit SEC-02 (20261209200000_acs_daily_caps.sql); said to the member as is.
    "ACS_UPLOAD_DAILY_LIMIT": ("PLAN_SOURCE_DAILY_LIMIT", "بلغت حد اليوم لرفع المخططات (100 ملف في 24 ساعة). يمكنك الرفع مجددًا غدًا."),
    # The library of reference designs (20261211120000_acs_design_references.sql); said to the member as is.
    "ACS_REFERENCE_NOT_APPROVED": ("REFERENCE_NOT_APPROVED", "لا يُستخدم مرجعًا إلا تصميم معتمد من مشروعك."),
    "ACS_REFERENCE_UNUSABLE": ("REFERENCE_UNUSABLE", "تعذّر أخذ مخطط صالح من هذه النسخة، فلم يُستخدم مرجعًا."),
}


def _uuid(value: Any, label: str) -> str:
    if not isinstance(value, str):
        raise PlanError("INVALID_IDENTITY", f"{label} must be a UUID string")
    try:
        parsed = uuid.UUID(value)
    except (ValueError, AttributeError, TypeError) as exc:
        raise PlanError("INVALID_IDENTITY", f"{label} must be a UUID string") from exc
    if str(parsed) != value.lower():
        value = str(parsed)
    return value


class _ResponseTooLarge(PlanError):
    """The answer passed the store's ceiling: the same code and words as before."""


PATIENCE_S = 120.0      # how long work already paid for waits for the store to come back


def outlast(work: Callable[[], Any], seconds: float) -> Any:
    """``work()``, asked again while the store cannot be reached, for up to ``seconds``. For a
    read, or a write whose repeat is harmless; an answer over the ceiling is not a pause."""
    until, pause = time.monotonic() + seconds, 1.0
    while True:
        try:
            return work()
        except PlanError as exc:
            if exc.code != "STORE_UNAVAILABLE" or isinstance(exc, _ResponseTooLarge) \
                    or time.monotonic() + pause > until:
                raise
        time.sleep(pause)
        pause = min(10.0, pause * 2)


def _bounded_text(value: Any, label: str, *, limit: int = 200) -> str:
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
        raise PlanError("INVALID_STORED_VALUE", f"{label} must be non-empty and bounded")
    return value.strip()


def _write_key() -> str | None:
    """Use the same server credential and local-only exception as the spend ledger."""
    import acs_spend_ledger as spend
    if spend.memory_backend_in_use():
        return None
    key, _ = spend.ledger_key()
    if not 32 <= len(key) <= 256:
        raise PlanError("STORE_UNAVAILABLE", "Server write authority is unavailable")
    return key


class SupabasePlanStore:
    """PlanStorePort implemented over Supabase PostgREST with user JWT identity."""

    # A subclass's own database refusals (marker -> (code, message)), read after
    # _ERROR_MAP: the server's finisher of designs (acs_design_finisher).
    _EXTRA_ERRORS: dict = {}

    # How long a read or a version's write waits for the database: not at all for a page's
    # own request; PATIENCE_S once the store carries work already paid for.
    patience_s = 0.0

    def __init__(
        self,
        project_url: str,
        publishable_key: str,
        access_token: str,
        *,
        actor_id: str,
        timeout_s: float = 8.0,
        transport: Callable[..., tuple[int, bytes]] | None = None,
    ):
        try:
            parsed = urllib.parse.urlsplit(project_url)
        except Exception as exc:
            raise PlanError("INVALID_STORE", "Supabase project URL is invalid") from exc
        if (
            parsed.scheme.lower() != "https" or not parsed.hostname
            or parsed.username or parsed.password or parsed.query or parsed.fragment
            or parsed.path not in ("", "/")
        ):
            raise PlanError("INVALID_STORE", "Supabase project URL must be an HTTPS origin")
        self._base = project_url.rstrip("/")
        self._publishable_key = _bounded_text(publishable_key, "publishable_key", limit=4096)
        self._access_token = _bounded_text(access_token, "access_token", limit=8192)
        self._actor_id = _uuid(actor_id, "actor_id")
        self._timeout_s = min(20.0, max(1.0, float(timeout_s)))
        self._transport = transport or self._urllib_transport
        self._last_response_bytes = 0

    @property
    def actor_id(self) -> str:
        return self._actor_id

    def _assert_actor(self, actor_id: str) -> None:
        if _uuid(actor_id, "actor_id") != self._actor_id:
            raise PlanError(
                "PROJECT_ACCESS_DENIED",
                "Store actor must match the authenticated Supabase subject",
            )

    def _headers(self, *, prefer: str | None = None) -> dict[str, str]:
        headers = {
            "Authorization": "Bearer " + self._access_token,
            "apikey": self._publishable_key,
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "acs-plan-store/2.0",
        }
        if prefer is not None:
            headers["Prefer"] = prefer
        return headers

    @staticmethod
    def _urllib_transport(*, method: str, url: str, headers: dict[str, str],
                          body: bytes | None, timeout: float) -> tuple[int, bytes]:
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                raw = response.read(_MAX_RESPONSE_BYTES + 1)
                return int(response.status), raw
        except urllib.error.HTTPError as exc:
            raw = exc.read(_MAX_RESPONSE_BYTES + 1)
            return int(exc.code), raw
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise PlanError("STORE_UNAVAILABLE", "Supabase plan store is unavailable") from exc

    def _request(self, method: str, path: str, payload: dict | None = None,
                 *, prefer: str | None = None, timeout_s: float | None = None) -> Any:
        send = lambda: self._send(method, path, payload, prefer=prefer, timeout_s=timeout_s)
        return outlast(send, self.patience_s) if method == "GET" else send()

    def _send(self, method: str, path: str, payload: dict | None = None,
              *, prefer: str | None = None, timeout_s: float | None = None) -> Any:
        # Workspace, designer and shutdown receipts use the same narrow patch
        # contract. The finisher has its own job-scoped RPC in its subclass.
        if method == "PATCH" and path.startswith("/rest/v1/acs_workspace_jobs?"):
            key = _write_key()
            if key is not None:
                return self._patch_job(key, path, payload, prefer)
        body = None
        if payload is not None:
            try:
                body = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                                  separators=(",", ":"), allow_nan=False).encode("utf-8")
            except (TypeError, ValueError, OverflowError, RecursionError) as exc:
                raise PlanError("INVALID_STORED_VALUE", "Supabase payload is not valid JSON") from exc
        try:
            status, raw = self._transport(
                method=method,
                url=self._base + path,
                headers=self._headers(prefer=prefer),
                body=body,
                timeout=self._timeout_s if timeout_s is None else min(timeout_s, self._timeout_s),
            )
        except (http.client.HTTPException, OSError) as exc:
            # A truncated chunked success *or* error response may raise
            # IncompleteRead. Never parse a partial receipt or retry a write.
            raise PlanError("STORE_UNAVAILABLE", "Supabase plan store is unavailable") from exc
        if len(raw) > _MAX_RESPONSE_BYTES:
            raise _ResponseTooLarge("STORE_UNAVAILABLE", "Supabase response exceeded the bounded store contract")
        self._last_response_bytes = len(raw)
        if status in (401, 403):
            raise PlanError("PROJECT_ACCESS_DENIED", "Authenticated actor lacks project access")
        if status == 413:
            # A body the gateway will not take: retrying it never succeeds, so it
            # is not the transient STORE_UNAVAILABLE.
            raise PlanError("STORE_INPUT_LIMIT", "Supabase refused the payload as too large")
        if status < 200 or status >= 300:
            marker = err_code = None
            try:
                err = json.loads(raw.decode("utf-8")) if raw else {}
                msg = err.get("message") if isinstance(err, dict) else None
                marker = msg if isinstance(msg, str) else None
                err_code = err.get("code") if isinstance(err, dict) else None
            except Exception:
                marker = None
            if path == "/rest/v1/rpc/" + DEAD_JOB_RPC and (status == 404 or err_code == "PGRST202"):
                raise PlanError("DEAD_JOB_RELEASE_MISSING", "The dead-job release function is not installed")
            if path in tuple("/rest/v1/rpc/" + name for name in ADMIN_RPCS) and (status == 404 or err_code == "PGRST202"):
                raise PlanError("ADMIN_REPORT_MISSING", "The admin report functions are not installed")
            if path.startswith("/rest/v1/rpc/acs_design_reference_") and (status == 404 or err_code == "PGRST202"):
                raise PlanError("REFERENCE_LIBRARY_MISSING", "مكتبة المراجع غير مفعّلة بعد.")
            if path.startswith("/rest/v1/rpc/acs_spend_") and (status == 404 or err_code == "PGRST202"):
                raise PlanError("SPEND_LEDGER_MISSING", "The spend ledger functions are not installed")
            if path == "/rest/v1/rpc/" + JOURNEY_ADMIN_RPC and (status == 404 or err_code == "PGRST202"):
                raise PlanError("ADMIN_JOURNEY_MISSING", "The journey report function is not installed")
            if path == "/rest/v1/rpc/" + JOURNEY_TRIAL_RPC and (status == 404 or err_code == "PGRST202"):
                raise PlanError("ADMIN_JOURNEY_TRIAL_MISSING", "The trial journey report function is not installed")
            if path == "/rest/v1/rpc/" + TRIAL_USAGE_RPC and err_code == "PGRST202":
                raise PlanError("TRIAL_USAGE_MISSING", "The design allowance function is not installed")
            if path.startswith("/rest/v1/rpc/acs_server_photoreal_") and (status == 404 or err_code == "PGRST202"):
                raise PlanError(SERVER_PHOTO_MISSING, "The server's photo functions are not installed")
            if path.startswith("/rest/v1/rpc/acs_finisher_") and (status == 404 or err_code == "PGRST202"):
                # 20261217120000_acs_design_finisher.sql is not applied yet.
                raise PlanError("FINISHER_MISSING", "The design finisher functions are not installed")
            if path.startswith("/rest/v1/rpc/acs_reading_exam") and (status == 404 or err_code == "PGRST202"):
                # 20261229150000_acs_reading_exam.sql is not applied yet.
                raise PlanError("READING_EXAM_MISSING", "The reading exam functions are not installed")
            mapped = _ERROR_MAP.get(marker) or self._EXTRA_ERRORS.get(marker)
            if mapped:
                raise PlanError(mapped[0], mapped[1])
            if status == 409 and marker and RUNNING_JOB_INDEX in marker:
                # Audit P0-3: the database holds one RUNNING job per project for
                # every server instance; a second one is refused here.
                raise PlanError("GENERATION_IN_PROGRESS", "Another job is already running for this project")
            if status == 409 and marker and RESUME_JOB_INDEX in marker:
                raise PlanError("STALE_REVISION", "سبق استئناف هذه المهمة. افتح أحدث حالة للمشروع للمتابعة.")
            if status == 409 and marker and RUNNING_RENDER_INDEX in marker:
                raise PlanError("PHOTOREAL_IN_PROGRESS", "Another photoreal render is running for this project")
            if status == 404 and marker and RATE_LIMIT_RPC in marker:
                raise PlanError("RATE_LIMIT_STORE_MISSING", "The shared rate-limit function is not installed")
            if err_code in _NOT_IN_DATABASE:
                import acs_logging
                acs_logging.LOG.error("ACS_ALERT_DATABASE_UPDATE_MISSING", error_code="DATABASE_UPDATE_MISSING",
                                      endpoint=path.split("?")[0])
                acs_logging.alert("DATABASE_UPDATE_MISSING")
            raise PlanError("STORE_UNAVAILABLE", "Supabase plan-store request failed closed")
        if not raw:
            return None
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception as exc:
            raise PlanError("STORE_UNAVAILABLE", "Supabase returned malformed JSON") from exc

    def _rpc(self, name: str, payload: dict) -> dict:
        result = self._request("POST", "/rest/v1/rpc/" + name, payload)
        if not isinstance(result, dict):
            raise PlanError("STORE_UNAVAILABLE", "Supabase RPC returned an invalid document")
        return result

    def uses_server_writes(self) -> bool:
        return _write_key() is not None

    def is_project_tester(self, actor_id: str) -> bool:
        """A narrow, authenticated self-check. Missing policy means regular limits."""
        self._assert_actor(actor_id)
        if getattr(self, "acs_finisher", False) or not self.uses_server_writes():
            return False
        try:
            result = self._request("POST", "/rest/v1/rpc/acs_project_tester", {},
                                   timeout_s=TRIAL_PREVIEW_TIMEOUT_S)
        except PlanError:
            return False
        return result is True

    def is_unlimited_project_tester(self, actor_id: str) -> bool:
        """Verified self only. Reuse the answer briefly on this request's store,
        never across accounts, and fall back to regular limits on RPC failure."""
        self._assert_actor(actor_id)
        if getattr(self, "acs_finisher", False) or not self.uses_server_writes():
            return False
        now = time.monotonic()
        cached = getattr(self, "_tester_access", None)
        if cached and 0 <= now - cached[0] < 5:
            return cached[1]
        try:
            result = self._request("POST", "/rest/v1/rpc/acs_project_tester_unlimited", {},
                                   timeout_s=TRIAL_PREVIEW_TIMEOUT_S)
        except PlanError:
            return False
        if isinstance(result, bool):
            self._tester_access = (now, result)
        return result is True

    def design_trial_usage(self, actor_id, policy, *, preview=False):
        """Read only this authenticated subject's totals. Older databases
        have no aggregate RPC and continue to use their project-visible count."""
        self._assert_actor(actor_id)
        key = _write_key()
        if key is None:
            return None
        try:
            result = self._request("POST", "/rest/v1/rpc/" + TRIAL_USAGE_RPC,
                                   {"p_key": key, "p_trial": policy},
                                   timeout_s=TRIAL_PREVIEW_TIMEOUT_S if preview else None)
        except PlanError as exc:
            if exc.code == "TRIAL_USAGE_MISSING":
                return None
            raise
        if (not isinstance(result, dict) or set(result) != {"used", "pending"}
                or any(type(n) is not int or n < 0 for n in result.values())):
            raise PlanError("STORE_UNAVAILABLE", "Unable to verify design allowance")
        return result

    def _plan_write(self, project_id, expected_head, kind, document):
        params = {"p_project": project_id, "p_expected_head": expected_head}
        key = _write_key()
        if key is None:
            params["p_" + kind] = document
            return self._rpc("acs_save_plan_" + kind, params)
        return self._rpc("acs_server_plan_write", dict(
            params, p_key=key, p_kind=kind, p_document=document))

    def start_job(self, row, limits):
        self._assert_actor(row["created_by"])
        params = {
            "p_project": _uuid(row["project_id"], "project_id"),
            "p_job": _uuid(row["id"], "job_id"), "p_row": row,
            "p_limits": limits, "p_key": _write_key(), "p_attempt": str(uuid.uuid4()),
        }
        try:
            return self._rpc("acs_server_start_job", params)
        except PlanError as exc:
            if exc.code != "STORE_UNAVAILABLE":
                raise
            # Retry one ambiguous delivery with the very same attempt token.
            # A different HTTP call always gets a distinct token.
            return self._rpc("acs_server_start_job", params)

    def _patch_job(self, key, path, payload, prefer):
        # Preserve every filter. Never turn an unrecognized conditional update
        # into a broader one. The RPC always requires RUNNING and the creator.
        query = urllib.parse.parse_qs(path.split("?", 1)[1], keep_blank_values=True)
        if (set(query) - {"project_id", "id", "select", "state"}
                or query.get("state", ["eq.RUNNING"]) != ["eq.RUNNING"]
                or query.get("select", ["id,state"]) != ["id,state"]):
            raise PlanError("STORE_UNAVAILABLE", "Unsupported job filter")
        params = {"p_key": key, "p_patch": payload}
        for name, param in (("project_id", "p_project"), ("id", "p_job")):
            values = query.get(name, [])
            if len(values) != 1 or not values[0].startswith("eq."):
                raise PlanError("STORE_UNAVAILABLE", "Missing job identity")
            params[param] = _uuid(values[0][3:], name)
        rows = self._rpc("acs_server_patch_job", params).get("rows")
        if (not isinstance(rows, list) or len(rows) > 1
                or rows and (not isinstance(rows[0], dict) or rows[0].get("id") != params["p_job"]
                             or rows[0].get("state") not in ("RUNNING", "SUCCEEDED", "FAILED"))):
            raise PlanError("STORE_UNAVAILABLE", "Invalid job update receipt")
        if prefer == "return=representation":
            return rows
        if not rows:
            raise PlanError("PROJECT_ACCESS_DENIED", "Job no longer writable")
        return None

    def create_project(self, *, name: str) -> dict:
        """Create a cloud store aggregate for this authenticated user.

        The generated UUID is storage/session identity only; it is not injected into
        the Canonical ACS Model and therefore cannot become geometry/source authority.
        """
        name = _bounded_text(name, "project_name", limit=200)
        result = self._request(
            "POST",
            "/rest/v1/acs_projects?select=id,owner_id,name,head_revision_id,baseline_revision_id",
            {"owner_id": self._actor_id, "name": name},
            prefer="return=representation",
        )
        if not isinstance(result, list) or len(result) != 1 or not isinstance(result[0], dict):
            raise PlanError("STORE_UNAVAILABLE", "Supabase project creation returned an invalid receipt")
        row = result[0]
        project_id = _uuid(row.get("id"), "project_id")
        if _uuid(row.get("owner_id"), "owner_id") != self._actor_id:
            raise PlanError("STORED_PROJECT_TAMPERED", "Created project owner receipt is inconsistent")
        return {
            "schema": SCHEMA,
            "project_id": project_id,
            "owner_id": self._actor_id,
            "name": row.get("name"),
            "head_revision_id": row.get("head_revision_id"),
            "baseline_revision_id": row.get("baseline_revision_id"),
        }

    def _project_read(self, project_id: str, *, after: int | None = None) -> dict:
        # The inner membership is filtered by the verified subject. All reads
        # use the user's token and the existing table SELECT policies.
        fields = "id,head_revision_id,baseline_revision_id,memberships:acs_project_members!inner(user_id,role)"
        query = {"id": "eq." + project_id, "memberships.user_id": "eq." + self._actor_id}
        if after is not None:
            fields += (",revisions:acs_plan_revisions!acs_plan_revisions_project_id_fkey("
                       "revision_id,number:revision_number,parent_id:parent_revision_id,"
                       "created_by,created_at,content_hash,bound_content_hash)")
            query.update({"revisions.order": "revision_number.asc", "revisions.limit": "25",
                          "revisions.revision_number": f"gt.{after}"})
        query["select"] = fields
        rows = self._request("GET", "/rest/v1/acs_projects?" + urllib.parse.urlencode(query))
        if rows == []:
            raise PlanError("PROJECT_ACCESS_DENIED", "Authenticated actor lacks project access")
        if (not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict)
                or rows[0].get("id") != project_id):
            raise PlanError("STORED_PROJECT_TAMPERED", "Invalid project read receipt")
        memberships = rows[0].get("memberships")
        if (not isinstance(memberships, list) or len(memberships) != 1
                or not isinstance(memberships[0], dict) or memberships[0].get("user_id") != self._actor_id
                or memberships[0].get("role") not in {"owner", "editor", "viewer"}):
            raise PlanError("PROJECT_ACCESS_DENIED", "Authenticated actor lacks project access")
        return rows[0]

    def project_state(self, project_id: str, *, actor_id: str) -> dict:
        from acs_plan_store_reload import check_extra_history, HISTORY_ROW_OVERHEAD
        self._assert_actor(actor_id)
        project_id = _uuid(project_id, "project_id")
        history = []
        while True:
            row = self._project_read(project_id, after=len(history))
            authority = (row.get("head_revision_id"), row.get("baseline_revision_id"),
                         row["memberships"][0]["role"])
            if not history:
                head, baseline, role = authority
            elif authority != (head, baseline, role):
                raise PlanError("STALE_REVISION", "Project changed during recovery")
            page = row.get("revisions")
            if not isinstance(page, list) or len(page) > 25:
                raise PlanError("STORED_PROJECT_TAMPERED", "Invalid revision metadata page")
            for item in page:
                parent_id = history[-1]["revision_id"] if history else None
                if (not isinstance(item, dict) or type(item.get("number")) is not int
                        or item["number"] != len(history) + 1 or item.get("parent_id") != parent_id
                        or not isinstance(item.get("revision_id"), str) or not item["revision_id"]):
                    raise PlanError("INVALID_REVISION_CHAIN", "Revision metadata chain is inconsistent")
                history.append(item)
            if len(history) > MAX_REVISIONS:
                check_extra_history((len(history) - MAX_REVISIONS) * HISTORY_ROW_OVERHEAD)
            if len(page) < 25:
                break
        if head != (history[-1]["revision_id"] if history else None):
            raise PlanError("STORED_PROJECT_TAMPERED", "Project head disagrees with revision metadata")
        return {"schema": SCHEMA, "project_id": project_id, "role": role,
                "head_revision_id": head, "baseline_revision_id": baseline, "revisions": history}

    def workspace_snapshot(self, project_id: str, *, actor_id: str) -> dict:
        from acs_plan_store_reload import account_extra_revision
        state = self.project_state(project_id, actor_id=actor_id)
        project_id = state["project_id"]
        if state["role"] not in {"editor", "owner"}:
            raise PlanError("PROJECT_ACCESS_DENIED", "Writable recovery requires editor membership")
        revisions, approvals = [], []
        extra_bytes = 0
        items, position, size = state["revisions"], 0, 1
        while position < len(items):
            batch = items[position:position + size]
            try:
                rows = self._revision_rows(project_id, [item["number"] for item in batch])
            except _ResponseTooLarge as exc:
                if len(batch) == 1:
                    raise PlanError(exc.code, str(exc)) from None
                size = (len(batch) + 1) // 2
                continue
            if not isinstance(rows, list) or len(rows) > len(batch):
                raise PlanError("STORED_PROJECT_TAMPERED", "Invalid revision response")
            asked, found = {item["number"] for item in batch}, {}
            for row in rows:
                number = row.get("revision_number") if isinstance(row, dict) else None
                if type(number) is not int or number not in asked:
                    raise PlanError("STORED_PROJECT_TAMPERED", "Invalid revision response")
                found.setdefault(number, []).append(row)
            for item in batch:
                doc, approval = self._revision_row(project_id, found.get(item["number"], []), item)
                if len(revisions) >= MAX_REVISIONS:
                    extra_bytes = account_extra_revision(extra_bytes, doc)
                revisions.append(doc)
                if approval is not None:
                    approvals.append(approval)
            position += len(batch)
            per_revision = max(1, self._last_response_bytes // max(1, len(rows)))
            size = max(1, min(_REVISION_BATCH, _REVISION_BATCH_BYTES // per_revision))
        if revisions:
            final = self._project_read(project_id)
            if final["memberships"][0]["role"] not in {"editor", "owner"}:
                raise PlanError("PROJECT_ACCESS_DENIED", "Writable membership changed during recovery")
            if any(final.get(key) != state[key] for key in ("head_revision_id", "baseline_revision_id")):
                raise PlanError("STALE_REVISION", "Project changed during recovery")
        return {"schema": SNAPSHOT_SCHEMA, "project_id": project_id, "revisions": revisions,
                "approvals": approvals, "head_revision_id": state["head_revision_id"],
                "baseline_revision_id": state["baseline_revision_id"]}

    def _revision_rows(self, project_id: str, numbers: list[int]) -> Any:
        query = urllib.parse.urlencode({
            "select": "project_id,revision_number,revision_json,approval:acs_plan_approvals(approval_json)",
            "project_id": "eq." + project_id,
            "revision_number": "in.(" + ",".join(str(number) for number in numbers) + ")",
            "order": "revision_number.asc", "limit": str(len(numbers)),
        })
        return self._request("GET", "/rest/v1/acs_plan_revisions?" + query)

    @staticmethod
    def _revision_row(project_id: str, rows: list, item: dict) -> tuple[dict, dict | None]:
        """One revision's row checked as when it was read alone."""
        if rows == []:
            raise PlanError("PROJECT_ACCESS_DENIED", "Revision is no longer available to this actor")
        if (len(rows) != 1 or not isinstance(rows[0], dict)
                or rows[0].get("project_id") != project_id or "approval" not in rows[0]):
            raise PlanError("STORED_PROJECT_TAMPERED", "Invalid revision response")
        doc = rows[0].get("revision_json")
        _validate_revision_document(doc)
        for key in ("revision_id", "number", "parent_id", "content_hash", "bound_content_hash"):
            if doc[key] != item.get(key):
                raise PlanError("STORED_REVISION_TAMPERED", "Revision differs from its metadata")
        # PostgREST represents a unique foreign key as a to-one relationship.
        # Also accept a zero/one-item list on servers using to-many inference.
        approval = rows[0]["approval"]
        if isinstance(approval, list) and len(approval) <= 1:
            approval = approval[0] if approval else None
        if approval is None:
            return doc, None
        if not isinstance(approval, dict):
            raise PlanError("STORED_APPROVAL_TAMPERED", "Invalid approval response")
        receipt = approval.get("approval_json")
        _validate_approval_shape(receipt)
        if receipt["revision_id"] != doc["revision_id"]:
            raise PlanError("STORED_APPROVAL_TAMPERED", "Approval revision identity changed")
        return doc, receipt

    def save_revision(self, project_id: str, *, actor_id: str,
                      revision: Any, expected_head: str | None) -> dict:
        self._assert_actor(actor_id)
        project_id = _uuid(project_id, "project_id")
        doc = revision_document(revision)
        if expected_head is not None:
            _bounded_text(expected_head, "expected_head", limit=160)
        lost = []               # writes with no answer: one of them may have been kept

        def write():
            try:
                return self._plan_write(project_id, expected_head, "revision", doc)
            except PlanError as exc:
                if exc.code == "STORE_UNAVAILABLE":
                    lost.append(exc)
                elif lost and self._kept(project_id, doc):
                    return doc
                raise
        result = outlast(write, self.patience_s)
        _validate_revision_document(result)
        if result != doc:
            raise PlanError("STORED_REVISION_TAMPERED", "Supabase write receipt changed the canonical revision")
        return result

    def _kept(self, project_id: str, doc: dict) -> bool:
        """True when this very version is already in the project's history."""
        rows = self._revision_rows(project_id, [doc["number"]])
        return isinstance(rows, list) and any(isinstance(r, dict) and r.get("revision_json") == doc for r in rows)

    def save_approval(self, project_id: str, *, actor_id: str,
                      approval: Any, expected_head: str) -> dict:
        self._assert_actor(actor_id)
        project_id = _uuid(project_id, "project_id")
        expected_head = _bounded_text(expected_head, "expected_head", limit=160)
        doc = approval_document(approval)
        result = self._plan_write(project_id, expected_head, "approval", doc)
        _validate_approval_shape(result)
        if result != doc:
            raise PlanError("STORED_APPROVAL_TAMPERED", "Supabase write receipt changed the approval")
        return result
