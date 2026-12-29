# -*- coding: utf-8 -*-
"""What a customer reads when a job of his did not finish: the reason and the way on.

One place. The reason was asked of four tables in the job route and of another two for a design,
and a direct command had two more nobody asked: a written edit refused for a locked room said
only «تعذّر إكمال التعديل» and told him to send it, and pay for it, again; a busy AI service was
told as «راجع وصفك» (audit 25-12: service1#1, service2#2, integration#1).

``reason(row)``   the sentence, never None. The most particular words first (the money stop, the
                  reading's, the edit's, the design's), then the words of a direct command, then
                  the AI service's, then one general sentence.
``way(row)``      what he should do, as one word of WAYS. The page words it, for each kind of job
                  (public/app/ui/failure-words.mjs); only there are kept stages spoken of, since
                  only a job that can go on has any to use.
"""
from __future__ import annotations

import acs_api_errors as E

# resume: go on from the stages kept. wait: ours or the AI service's; the same request later.
# again: the same request now, nothing to change. shorter: a written edit the reply did not get
# through; again, in smaller parts. latest: open the newest version first. unlock: a locked room is
# in the way. edit: change what was asked.
WAYS = ("resume", "wait", "again", "shorter", "latest", "unlock", "edit")
WAIT = frozenset(E.OPERATOR_ALERT_CODES) | {
    E.ACS_UPSTREAM_AUTH, E.ACS_UPSTREAM_PERMISSION, E.ACS_UPSTREAM_MODEL_REJECTED, E.ACS_UPSTREAM_BAD_REQUEST,
    E.ACS_UPSTREAM_MAX_TOKENS, E.ACS_UPSTREAM_RATE_LIMIT, E.ACS_UPSTREAM_OVERLOADED, E.ACS_UPSTREAM_UNAVAILABLE,
    E.ACS_UPSTREAM_NOT_CONFIGURED, E.ACS_NOT_CONFIGURED, E.ACS_INTEGRATION_ERROR, E.ACS_RATE_LIMITED, "GENERATION_BUSY",
    "DESIGNER_NOT_CONFIGURED", "DESIGNER_PROVIDER_CREDIT", "DESIGNER_PROVIDER_LIMIT", "DESIGNER_PROVIDER_BUSY",
    "DESIGNER_START_FAILED"}
AGAIN = frozenset({
    E.ACS_TIMEOUT, E.ACS_INTERNAL, E.ACS_UPSTREAM_TIMEOUT, E.ACS_UPSTREAM_CONNECTION, E.ACS_UPSTREAM_EMPTY_RESPONSE,
    E.ACS_UPSTREAM_INVALID_JSON, E.ACS_UPSTREAM_TRAILING_JSON, E.ACS_UPSTREAM_UNKNOWN, "SERVER_RESTART",
    "GENERATION_WORKER_FAILED", "GENERATION_FAILED", "PROVIDER_OUTCOME_UNKNOWN", "PROJECT_ACCESS_DENIED",
    "DESIGNER_FAILED", "DESIGNER_OUTPUT_MISSING", "DESIGNER_OUTPUT_INVALID", "DESIGNER_SESSION_GONE",
    "DESIGNER_START_UNCONFIRMED", "DESIGNER_DAY_LIMIT", "DESIGNER_REPLY_CUT"})
SHORTER = frozenset({
    E.ACS_TIMEOUT, E.ACS_UPSTREAM_TIMEOUT, E.ACS_UPSTREAM_EMPTY_RESPONSE, E.ACS_UPSTREAM_INVALID_JSON,
    E.ACS_UPSTREAM_TRAILING_JSON, E.ACS_UPSTREAM_TRUNCATED, E.ACS_UPSTREAM_NO_VISIBLE_OUTPUT,
    E.ACS_PROVIDER_BUDGET_EXHAUSTED})
LATEST = frozenset({"STALE_REVISION", "LOCK_SOURCE_CHANGED", "REVISION_EXISTS"})
UNLOCK = frozenset({"LOCK_VIOLATION", "LOCK_CONTEXT_CHANGED"})
GENERAL = "توقف الطلب قبل أن يكتمل لسبب لم نتعرف عليه. إن تكرر ذلك فراسلنا من «تواصل معنا»."


def _command(row):
    return row.get("resume_command") if isinstance(row.get("resume_command"), dict) else {}


def _facts(row):
    """A reading into facts (acs_facts_read): it words its own failures."""
    return _command(row).get("action") == "read_brief" and _command(row).get("facts") is True


def _store_down(code):
    from acs_plan_http import PLAN_ERROR_ARABIC as DIRECT
    return DIRECT.get(code) == DIRECT["STORE_UNAVAILABLE"]


def code_words(code):
    """The words of a code by itself, or None: as a job says it, then as a direct command does,
    then as the AI service's failures are told everywhere else."""
    from acs_plan_http import PLAN_ERROR_ARABIC
    from acs_workspace_service import geometry_failure_message
    return geometry_failure_message(code) or PLAN_ERROR_ARABIC.get(code) or E.MESSAGE_AR.get(code)


def _words(row):
    """The words of this job's code for this kind of job, or None."""
    import acs_brief_reader as BRIEF
    import acs_designer_workspace as DESIGNER
    import acs_spend_ledger as SPEND
    import acs_workspace_service as SERVICE
    code, action = row.get("error_code"), _command(row).get("action")
    if DESIGNER.is_designer(row):
        return DESIGNER.failure_message(code) or code_words(code)
    reading, edit = action == "read_brief", action == "chat_edit"
    if _facts(row):
        import acs_facts_read
        said = acs_facts_read.failure_message(code)
        if said:
            return said
    return (SPEND.stopped_message(code, "reading" if reading else "edit" if edit else "job")
            or (BRIEF.failure_message(code) if reading else None)
            or SERVICE.unchanged_chat_message(row) or SERVICE.proposed_message(row)
            or (SERVICE.chat_failure_message(row) if edit else None)
            or DESIGNER.message(code) or code_words(code))


def reason(row):
    """Why the failed job ``row`` did not finish, in plain Arabic."""
    import acs_designer_workspace as DESIGNER
    return _words(row) or (DESIGNER.message("DESIGNER_FAILED") if DESIGNER.is_designer(row) else GENERAL)


def way(row, *, can_resume=False):
    """What the customer should do next, as one word of WAYS. A code nobody worded is ours, never
    a fault in what he wrote."""
    import acs_spend_ledger as SPEND
    code = row.get("error_code")
    if can_resume:
        return "resume"
    if code in WAIT or SPEND.stopped_message(code):
        return "wait"
    if code in UNLOCK:
        return "unlock"
    if code in LATEST:
        return "latest"
    if code in SHORTER and _command(row).get("action") == "chat_edit":
        return "shorter"
    if _facts(row):
        return "edit" if code == "FACTS_TOO_LONG" else "again"     # only its length is his to change
    return "again" if code in AGAIN or _store_down(code) or _words(row) is None else "edit"
