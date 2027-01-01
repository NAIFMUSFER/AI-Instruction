"""The ACS Designer in the signed-in workspace (beta).

A project owner starts a design from a brief; the run lives in a Claude
Managed Agents session (acs_agent_designer), not in this process. The job row
(acs_workspace_jobs) records the session in its checkpoint, and advance() brings
it up to date: at every poll of that job, made with the owner's own fresh
session, and, with no page open, at the server's own finisher
(acs_design_finisher, about every 90 seconds, FB-23):

  running  -> the job stays RUNNING with a progress phase;
  finished -> building.json is read from the session, normalised for the
              review's explicit forms, admitted on the head the owner started
              from and saved as a normal revision (note "... task:<job_id>"),
              so the existing 2D review, approval and 3D viewer serve it; the
              agent's PDF, DXF, model, renders and report stay downloadable,
              copied into our own Storage (mirror, audit DB-02); ACS reads the
              report and the PDF against the saved building and says what it
              found (notices: in the job, above the files, atop the report);
  failed   -> the job fails with a fixed code and a plain reason (a building
              too large for one revision says so); what the session delivered
              is copied to our Storage too, so the paid files stay downloadable.

Between polls the server's finisher saves a finished design and its watcher
handles its money, both reading their list from the database, so a deploy or a
restart loses nothing and no long-lived worker holds the owner's token: the
finisher calls only its own database functions (the anon role with the ledger
key, 20261217120000_acs_design_finisher.sql), which act on one running design
and save it as the job's creator. A session is capped at its hold in the money
ledger, and when it pauses at that cap the hold and the cap grow by one step
(raise_paused), by a poll or, for a design no page follows, by the watcher
(watch_once) or the finisher. A poll, the watcher and the finisher take one
lock per job, so one design is never advanced twice at once.
Access is limited to the accounts
in ACS_DESIGNER_USER_IDS until billing is connected, and all workspace
sessions together may commit at most ACS_DESIGNER_DAILY_CAP_CENTS in 24 hours.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone

import acs_agent_designer as D
import acs_rate_limit as RL
import acs_spend_ledger as SPEND
from acs_plan_review import PlanError

KIND = "designer"
NOTE = "تصميم ACS Designer · "
DAILY_CAP_CENTS = 4000            # USD 40 per rolling 24 hours, all workspace sessions together
SESSION_BUDGET_CENTS = 2000       # USD 20 (owner 2026-11-30): the most one design may spend
# building.json as the agent wrote it. Its size counted against the review's
# limit was the indented text (live 2026-11-29); indentation is up to about 2.5x
# the compact form, so the file may be this large and the compact model is held
# to the review's own limit (acs_plan_review.MAX_BYTES) once it is read.
BUILDING_RAW_MAX_BYTES = 12 * 1024 * 1024
TOO_LARGE = "DESIGNER_BUILDING_TOO_LARGE"
DAY_LIMIT = "DESIGNER_DAY_LIMIT"   # the day's limit stopped a waiting design (FB-02 round 4)
# FB-23: the run's session no longer answers at the provider (MISSING_POLLS reads
# in a row found none: deleted, or out of this key's reach). Ours, never the
# owner's: nothing is saved.
SESSION_GONE = "DESIGNER_SESSION_GONE"
# The reply reached our own length limit before the building file was whole (live
# 2026-12-24, twice for one customer).
REPLY_CUT = "DESIGNER_REPLY_CUT"
# A design that saved nothing is not one of the account's designs (counts_as_design), and it was
# paid for all the same: an account gets this many of them in 24 hours (unsaved_tries).
UNSAVED_A_DAY = 3
TRIES_A_DAY = "DESIGNER_TRIES_A_DAY"
# Refusals of a design too large to save as one revision, from the review
# (JSON size, values, rooms, levels), the store or the review packet.
SIZE_REFUSALS = frozenset({"INPUT_LIMIT", "STORE_INPUT_LIMIT", "REVIEW_VIEW_LIMIT", TOO_LARGE})
# A detailed model is large: the live warehouse (2026-11-28) wrote a 14.8 MB
# model.glb, every pallet load modelled. The pilot's were under 0.5 MB.
FILE_MAX_BYTES = 40 * 1024 * 1024
POLL_EVERY_S = 15.0

_ERRORS = {
    "DESIGNER_NOT_ENABLED": "التصميم الكامل بالذكاء متاح حاليًا لحسابات التجربة فقط.",
    "DESIGNER_DAILY_CAP_REACHED": "بلغت التصاميم الكاملة المجانية حدّها المشترك بين كل الحسابات في آخر 24 ساعة. وصفك محفوظ. يتجدد الحد مع مرور الساعات، فجرّب بعد قليل، أو اختر «التوليد السريع» الآن.",
    "DESIGNER_NETWORK_DAILY_LIMIT": "بدأت حسابات كثيرة تصاميمها المجانية من شبكتك خلال 24 ساعة، فلم يبدأ هذا التصميم ولم يُحتسب عليك. وصفك محفوظ. حاول غدًا، أو اختر «التوليد السريع» الآن، أو راسلنا من «تواصل معنا» إن كنت في شركة أو مكتب.",
    # Worded with the configured number when refused (account_limit_message).
    "DESIGNER_ACCOUNT_DAILY_LIMIT": None,
    TRIES_A_DAY: "بدأنا لحسابك ثلاثة تصاميم خلال 24 ساعة ولم تُحفظ نسخة من أي منها، ولم يُحتسب عليك شيء منها. أوقفنا "
                 "المحاولات مؤقتًا حتى لا يتكرر السبب نفسه، ووصفك محفوظ. قسّم المبنى إلى مراحل، أو اختر «التوليد السريع» "
                 "الآن، أو حاول بعد 24 ساعة من أولها، أو راسلنا من «تواصل معنا».",
    "DESIGNER_IN_PROGRESS": "يوجد تصميم جارٍ لهذا المشروع. تابعه حتى ينتهي.",
    "DESIGNER_FAILED": "لم يكتمل التصميم. لم تُحفظ نسخة جديدة؛ يمكنك المحاولة مرة أخرى.",
    "DESIGNER_BUDGET_REACHED": "بلغ المصمم حد تكلفة الجلسة قبل أن يكتب ملف المبنى، فلم تُحفظ نسخة جديدة. "
                               "جرّب وصفًا أقصر أو قسّم المشروع إلى مراحل.",
    "DESIGNER_OUTPUT_MISSING": "انتهى التصميم دون ملف المبنى. لم تُحفظ نسخة.",
    "DESIGNER_OUTPUT_INVALID": "ملف المبنى الناتج غير صالح. لم تُحفظ نسخة.",
    # Not a list of files (live QA 2026-11-30: it promised «والتقرير» to a hospital
    # whose session wrote none): the page lists the files actually kept, below it.
    TOO_LARGE: "المبنى أكبر من حد الحفظ في تصميم واحد، فلم تُحفظ نسخة جديدة. قسّمه إلى مراحل، مثل جناح أو "
               "مجموعة أدوار في كل تصميم، ثم صمّم كل مرحلة.",
    "DESIGNER_NOT_CONFIGURED": "التصميم الكامل متوقف مؤقتًا لسبب تشغيلي من جهتنا، وقد أُبلغ فريق ACS. حاول لاحقًا.",
    "DESIGNER_PROVIDER_CREDIT": "التصميم الكامل متوقف مؤقتًا لسبب تشغيلي من جهتنا، وقد أُبلغ فريق ACS. حاول لاحقًا.",
    "DESIGNER_PROVIDER_LIMIT": "التصميم الكامل متوقف مؤقتًا لسبب تشغيلي من جهتنا، وقد أُبلغ فريق ACS. حاول لاحقًا.",
    "DESIGNER_PROVIDER_BUSY": "خدمة الذكاء الاصطناعي مزدحمة الآن. حاول بعد دقائق.",
    "DESIGNER_START_FAILED": "تعذّر بدء التصميم الآن من جهتنا. حاول بعد دقائق.",
    # FB-02 round 4 (the general manager): paused at its cost step, refused its
    # next step by the day's limit, and refused again after the day turned over.
    DAY_LIMIT: "أوقف حدُّ الإنفاق اليومي على الذكاء الاصطناعي هذا التصميم: توقف عند حد تكلفته ولم يُسمح له "
               "بالمتابعة حتى بعد أن تجدّد الحد، فلم تُحفظ نسخة جديدة ولم يُحتسب عليك أي مبلغ إضافي. "
               "جلسة التصميم محفوظة ولم تُحذف؛ يمكنك بدء تصميم جديد.",
    # Review 2026-11-30 (#5): the provider may have opened the session though its
    # answer was lost. Searched for by its job, not found: never «nothing ran».
    "DESIGNER_START_UNCONFIRMED": "انقطع الرد بعد طلب بدء التصميم، ولم نجد جلسة لهذا التصميم لدى مزوّد الذكاء "
                                  "الاصطناعي بعد البحث عنها، فلم تُحفظ نسخة. يمكنك المحاولة من جديد؛ وصفك محفوظ.",
    "DESIGNER_PLAN_INVALID": "تعذّر إرسال مخططك المرفوع إلى المصمم، فلم يبدأ التصميم. أعد اختيار المخطط المحفوظ ثم حاول.",
    # Audit TC-05: the page checks the description first, but a description of
    # control characters only, or one the uploaded plan's text makes too long,
    # reaches the designer's own check. «من جهتنا، حاول بعد دقائق» was wrong for both.
    "DESIGNER_BRIEF_REQUIRED": "اكتب وصف المشروع أولًا، فلم يبدأ التصميم.",
    SESSION_GONE: "لم نعد نجد جلسة هذا التصميم لدى مزوّد الذكاء الاصطناعي، فلم تُحفظ نسخة جديدة ولم يُحتسب "
                  "عليك هذا التصميم. يمكنك بدء تصميم جديد؛ وصفك محفوظ.",
    REPLY_CUT: "المبنى كبير، ووصل ملفه إلى حد الطول قبل أن يكتمل. هذا حد من جهتنا وليس خطأ في وصفك. لم تُحفظ "
               "نسخة جديدة، ولم يُحتسب عليك هذا التصميم. حاول مرة أخرى، وإن تكرر فقسّم المبنى إلى مراحل.",
    "DESIGNER_BRIEF_TOO_LONG": "الوصف أطول من حد المصمم (‎" + str(D.BRIEF_MAX_CHARS)
                               + " حرف)، فلم يبدأ التصميم. اختصره ثم أرسله.",
}


def message(code):
    if code == "DESIGNER_ACCOUNT_DAILY_LIMIT":
        return account_limit_message()
    return _ERRORS.get(code)


def failure_message(code):
    """The designer's own words for a failed design, or None: acs_failure_words goes on from
    there. A size refusal saved under the review's own code says the building is too large."""
    if code in SIZE_REFUSALS:
        return _ERRORS[TOO_LARGE]
    if code == CLOSED_TYPE:
        import acs_type_scopes as TS
        return TS.design_job_message()       # read after the paid run; nothing saved or served (S1)
    if code == "SERVER_RESTART":
        return ("توقف التصميم قبل أن يصل لأن الخادم أُعيد تشغيله لتحديثه. هذا من جهتنا: لم تُحفظ نسخة، ولم يُحتسب "
                "عليك هذا التصميم، ووصفك محفوظ.")
    return message(code)


def _listed():
    regular = {v.strip() for v in os.environ.get("ACS_DESIGNER_USER_IDS", "").split(",") if v.strip()}
    return regular | set(SPEND.comparison_accounts())


def enabled(actor_id):
    """Signed-in accounts that may start a design. «*» opens it to every account
    (owner 2026-11-29: free for users until payments are switched on)."""
    listed = _listed()
    return isinstance(actor_id, str) and bool(actor_id) and (actor_id in listed or "*" in listed)


def unlimited(actor_id):
    """Accounts named in the list (the owner, QA) have no limit (owner
    2026-11-29): neither the per-account limit nor the day's cap, and their
    designs do not count against the cap the other accounts share."""
    return isinstance(actor_id, str) and actor_id in _listed()


def design_trial_exempt(store, actor_id):
    """The pilot's design allowance leaves shared spending, holds, queue
    capacity and the limits on pictures in force."""
    if unlimited(actor_id):
        return True
    from acs_supabase_plan_store import SupabasePlanStore
    if not isinstance(store, SupabasePlanStore):
        return False
    verify = getattr(store, "is_unlimited_project_tester", None)
    return callable(verify) and verify(actor_id) is True


PER_ACCOUNT = 1             # owner 2026-12-23: one free full design for a new account (two since 2026-12-09)


def per_account_limit():
    """The designs one account may open in its window (limit_window_start):
    ACS_DESIGNER_PER_ACCOUNT, or the earlier name ACS_DESIGNER_PER_ACCOUNT_DAILY."""
    raw = os.environ.get("ACS_DESIGNER_PER_ACCOUNT", "").strip() or \
        os.environ.get("ACS_DESIGNER_PER_ACCOUNT_DAILY", PER_ACCOUNT)
    try:
        return max(0, int(raw))
    except ValueError:
        return PER_ACCOUNT


# FB-28 (D4-10): the free designs were tied to the account alone, so a new account, or
# a deleted one opened again, brought new ones. One network may start them for at most
# this many accounts in 24 hours. Not one: a household, an office and a mobile
# operator's customers can share an address. Listed accounts are not held to it.
PER_NETWORK = 5
FREE_BY_NETWORK = RL.NewcomersPerNetwork(86400)


def per_network_limit():
    return RL.env_int("ACS_DESIGNER_ACCOUNTS_PER_NETWORK_DAY", PER_NETWORK, minimum=1)


def take_network_place(network, actor_id):
    """Counts this account among its network's free designs of the day: «new», «held»
    (counted before), or the refusal."""
    place = FREE_BY_NETWORK.take(network, actor_id, per_network_limit())
    if place is None:
        try:
            from acs_logging import LOG
            LOG.warn("designer_network_limit", error_code="DESIGNER_NETWORK_DAILY_LIMIT")
        except Exception:
            pass
        raise _refuse("DESIGNER_NETWORK_DAILY_LIMIT")
    return place


# Owner 2026-12-09: an account's free designs (PER_ACCOUNT) are for the whole trial,
# not a day, until payments are switched on; then every design is paid. They are
# counted from TRIAL_SINCE, the day of that decision, so a design tried before it
# is not held against anyone. ACS_DESIGNER_LIMIT_SINCE moves the start (an
# ISO-8601 time, UTC when it names no zone) or, as «24h», restores the rolling
# day. A value that cannot be read counts from TRIAL_SINCE: the stricter window.
TRIAL_SINCE = "2026-12-09T00:00:00+00:00"
ROLLING_DAY = "24h"


def _since_setting():
    """The trial's start as a UTC datetime, or None for the rolling day."""
    raw = os.environ.get("ACS_DESIGNER_LIMIT_SINCE", "").strip()
    if raw.lower() == ROLLING_DAY:
        return None
    for value in (raw, TRIAL_SINCE):
        if not value:
            continue
        try:
            when = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            continue
        return (when if when.tzinfo else when.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
    raise AssertionError("TRIAL_SINCE is not a date")


def limit_scope():
    """«trial»: the designs are counted over the whole trial; «day»: over the last 24 h."""
    return "day" if _since_setting() is None else "trial"


def limit_window_start(now=None):
    """Where the account's count starts: the trial's start, or 24 h before ``now``."""
    since = _since_setting()
    return since if since is not None else (now or datetime.now(timezone.utc)) - timedelta(hours=24)


# A per-account limit this high holds nobody in practice (owner 2026-11-30: the
# site opened to everyone with ACS_DESIGNER_PER_ACCOUNT_DAILY=1000): the page
# then says «مجاني في الفترة التجريبية.» with no number. The server still counts.
NO_PRACTICAL_LIMIT = 100


def account_limit(actor_id):
    """The designs the page tells this account it has (in the trial, or a day, as
    limit_scope says), or None when it is held to none: a listed account, or a
    configured limit of NO_PRACTICAL_LIMIT or more."""
    if unlimited(actor_id):
        return None
    limit = per_account_limit()
    return limit if limit < NO_PRACTICAL_LIMIT else None


def arabic_count(n, one, two, few, many):
    """«n things» in Arabic: one and two are whole phrases (they carry no number),
    few follows 3-10 (and 103-110, ...), many 11-99, and the singular of one
    follows 100, 1000 and the like."""
    if n == 1:
        return one
    if n == 2:
        return two
    rest = n % 100
    noun = few if 3 <= rest <= 10 else many if rest >= 11 else one.rsplit(" ", 1)[0]
    return str(int(n)) + " " + noun   # Western digits, as the page writes numbers (audit AR-07)


def designs_text(n):
    """«تصميم كامل واحد» / «تصميمان كاملان» / «5 تصاميم كاملة» / «12 تصميمًا كاملًا»."""
    return arabic_count(n, "تصميم كامل واحد", "تصميمان كاملان", "تصاميم كاملة", "تصميمًا كاملًا")


def account_limit_message(limit=None, scope=None):
    """The refusal of a design past the account's designs, with the configured
    number: in the trial (owner 2026-12-09) or in the rolling day."""
    limit = per_account_limit() if limit is None else limit
    if limit < 1:
        return "التصميم الكامل غير متاح لحسابك حاليًا في الفترة التجريبية المجانية؛ وصفك محفوظ."
    if (scope or limit_scope()) == "trial":
        used = "واستخدمته" if limit == 1 else "واستخدمتهما" if limit == 2 else "واستخدمتها"
        return ("لكل حساب " + designs_text(limit) + " مجانًا في الفترة التجريبية، " + used + ". "
                "بعد انتهاء الفترة التجريبية يصبح كل تصميم مدفوعًا؛ وصفك محفوظ.")
    oldest = "تصميمك" if limit == 1 else "أقدم تصميميك" if limit == 2 else "أقدم تصاميمك"
    return ("لكل حساب " + designs_text(limit) + " يوميًا في الفترة التجريبية المجانية. "
            "يمكنك التصميم من جديد بعد 24 ساعة من " + oldest + ".")


CLOSED_TYPE = "TRIAL_TYPE_CLOSED"


def files_withheld(row):
    """True for a design refused at its admission because its own type is closed
    during the trial (FB-01, S1): its drawings, model and report are a clinic's or
    a hospital's, so none is served or copied to our Storage. The run still counts
    against the account's designs (COUNTED_ENDS)."""
    return isinstance(row, dict) and row.get("error_code") == CLOSED_TYPE


# The two ends without a version that still use one of the account's designs: the design was
# finished, and the member's own act keeps it out. Its type is closed during the trial, or he saved
# another version while it ran (the design waits for him: «احفظ التصميم كنسخة»).
COUNTED_ENDS = (CLOSED_TYPE, "STALE_REVISION")


def counts_as_design(row):
    """Whether a run is one of the account's designs: by what he received, never by what went
    wrong (audit 25 Dec 2026: every failure used one of his free designs unless its code had been
    added to a list, so an unreadable reply, a lost connection or a store that was away did).
    It counts while it runs and when it saved its version; an end without one does not, but for
    COUNTED_ENDS. The one rule: the job view, designs_counted and, through trial_admission, the
    database (acs_private.acs_trial_slot)."""
    checkpoint = row.get("checkpoint") if isinstance(row, dict) and isinstance(row.get("checkpoint"), dict) else {}
    return isinstance(checkpoint.get("session_id"), str) and bool(checkpoint["session_id"]) \
        and (row.get("state") != "FAILED" or row.get("error_code") in COUNTED_ENDS)


def _trial_since(now):
    return limit_window_start(now).strftime("%Y-%m-%dT%H:%M:%SZ")


def trial_admission(now=None):
    """Server-only policy for the atomic job insert and the balance: the window, and the ends
    that count (counts_as_design). The two lists of what does not count are read only by a
    database that 20261225150000_acs_unsaved_design_not_counted has not reached yet."""
    return {"limit": per_account_limit(), "since": _trial_since(now), "count_failed": sorted(COUNTED_ENDS),
            "skip_errors": sorted(_NOT_THE_DESIGN | {REPLY_CUT}), "skip_failures": sorted(D.PROVIDER_FAILURES)}


def trial_usage(store, actor_id, now=None, *, preview=False):
    from acs_supabase_plan_store import SupabasePlanStore
    if not isinstance(store, SupabasePlanStore) or getattr(store, "acs_server", False) is True:
        return None
    return store.design_trial_usage(actor_id, trial_admission(now), preview=preview)


def designs_counted(store, actor_id, now=None):
    """This account's designs in its window (limit_window_start: the trial, or the last 24 h),
    each held to counts_as_design. The keyed aggregate includes uses after the project
    or membership is gone. Older stores see only their RLS-readable jobs."""
    usage = trial_usage(store, actor_id, now)
    if usage is not None:
        # The second check just before launching a worker sees that worker's
        # own pending row. Pending slots are guarded by the insert transaction.
        return usage["used"]
    since = _trial_since(now)
    # A page full of designs that saved nothing cannot hide a later saved one.
    # Scan in stable primary-key order only until the allowance is exhausted.
    query = ("/rest/v1/acs_workspace_jobs?created_by=eq." + actor_id
             + "&checkpoint->>kind=eq." + KIND + "&checkpoint->>session_id=not.is.null"
             + "&created_at=gte." + since
             + "&select=id,state,error_code,session_id:checkpoint->>session_id&order=id.asc&limit=50")
    used, cap, after = 0, per_account_limit(), ""
    while True:
        rows = store._request("GET", query + ("&id=gt." + after if after else ""))
        if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
            raise PlanError("STORE_UNAVAILABLE", "تعذّر التحقق من حصة التصميم. حاول لاحقًا.")
        used += sum(1 for r in rows if counts_as_design(dict(r, checkpoint={"session_id": r.get("session_id")})))
        if len(rows) < 50 or used >= cap:
            return used
        try:
            cursor = str(uuid.UUID(str(rows[-1].get("id"))))
            if cursor <= after:
                raise ValueError()
        except ValueError:
            raise PlanError("STORE_UNAVAILABLE", "تعذّر التحقق من حصة التصميم. حاول لاحقًا.") from None
        after = cursor


# These ends say nothing about the design: the service stopped or never began, its answer was never
# seen, this server was replaced under it, or a part of ours failed after it. They never hold the
# member back: a shorter description would end the same.
_NOT_THE_DESIGN = D.PROVIDER_FAILURES | {SESSION_GONE, "DESIGNER_START_FAILED", "SERVER_RESTART", "STORE_UNAVAILABLE",
                                         "PROVIDER_OUTCOME_UNKNOWN", "DESIGNER_FAILED"}


def refuse_unsaved_again(store, actor_id, now=None):
    """Refuses a new design to an account whose last UNSAVED_A_DAY of the day were paid for and
    saved nothing: they are not its designs (counts_as_design), so a building that never comes
    out whole is stopped here, before anything is held or written."""
    since = ((now or datetime.now(timezone.utc)) - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    rows = store._request("GET", "/rest/v1/acs_workspace_jobs?created_by=eq." + actor_id
                          + "&checkpoint->>kind=eq." + KIND + "&checkpoint->>session_id=not.is.null"
                          + "&created_at=gte." + since + "&state=eq.FAILED"
                          + "&select=error_code,provider_failure:checkpoint->>provider_failure&limit=50")
    if not isinstance(rows, list):
        raise PlanError("STORE_UNAVAILABLE", "تعذّر التحقق من حصة التصميم. حاول لاحقًا.")
    ends = [r.get("error_code") for r in rows if r.get("error_code") not in _NOT_THE_DESIGN
            and r.get("provider_failure") not in D.PROVIDER_FAILURES and r.get("error_code") not in COUNTED_ENDS]
    if len(ends) >= UNSAVED_A_DAY:
        raise _refuse(TOO_LARGE if set(ends) <= SIZE_REFUSALS | {REPLY_CUT} else TRIES_A_DAY)


def reply_cut_alert():
    """The owner hears that a customer's design did not fit our own limit."""
    try:
        import acs_logging
        acs_logging.alert(REPLY_CUT)
    except Exception:   # an alert never changes how the design ends
        pass


def session_budget_cents():
    """One design's spend cap: ACS_DESIGNER_SESSION_BUDGET_CENTS, held between USD 1
    and the designer's own ceiling (acs_agent_designer.SESSION_BUDGET_MAX_CENTS)."""
    try:
        value = int(os.environ.get("ACS_DESIGNER_SESSION_BUDGET_CENTS", SESSION_BUDGET_CENTS))
    except ValueError:
        value = SESSION_BUDGET_CENTS
    return max(100, min(value, D.SESSION_BUDGET_MAX_CENTS))


def brief_length_message(length, limit=None):
    """A description over the designer's limit, said with both numbers."""
    limit = D.BRIEF_MAX_CHARS if limit is None else limit
    return ("الوصف \u200e" + str(length) + " حرف، والحد \u200e" + str(limit)
            + " حرف. اختصره ثم أرسله.")


def daily_cap_cents():
    try:
        return max(0, int(os.environ.get("ACS_DESIGNER_DAILY_CAP_CENTS", DAILY_CAP_CENTS)))
    except ValueError:
        return DAILY_CAP_CENTS


def _refuse(code, status_hint=None):
    return PlanError(code, message(code) or "تعذّر التصميم.")


def cap_precheck(actor_id, client=None):
    """Audit V-04: the day's cap the accounts share, read before a start spends one
    of the account's generations (acs_rate_limit) or writes its job row: a start
    the cap refuses was counted against the account's hour and day and left a
    FAILED job. The check under the start lock in D.start still decides; when the
    sessions cannot be read here, it is left to that check, as before."""
    if unlimited(actor_id):
        return
    since = (datetime.now(timezone.utc) - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%S")
    try:
        committed = D.committed_cents(client or D.Client(), D.PRODUCT_TAG, since, _listed() - {"*"})
    except Exception:
        return
    if committed + session_budget_cents() > daily_cap_cents():
        D._cap_alert("DESIGNER_DAILY_CAP_REACHED")   # the owner hears of it, as from D.start
        raise _refuse("DESIGNER_DAILY_CAP_REACHED")


# With a saved plan (start mode «عندي مخطط جاهز أرفعه»), an empty brief means
# «transcribe my plan»; the drawing is the input, the brief only adds to it.
PLAN_BRIEF = "صمّم المبنى كما في مخططي المرفوع."


TYPED_LINES, TYPED_LINE_CHARS = 60, 300


def typed_lines_of(command, brief):
    """What his boxes hold, as sentences the page names beside the description (``typed_lines``,
    public/app/core/typed-lines.mjs): those it added to ``brief`` as whole lines, and those of values
    his own words say too, which are not said twice. A row that says what one of them says is his
    entry and not a reading of his words (D.brief_rows)."""
    lines = command.get("typed_lines", [])
    if not isinstance(lines, list) or len(lines) > TYPED_LINES or not all(
            isinstance(line, str) and line.strip() and "\n" not in line and len(line) <= TYPED_LINE_CHARS for line in lines):
        raise PlanError("INVALID_PLAN_COMMAND", "ما كُتب في الخانات غير صالح. حدّث الصفحة ثم أعد المحاولة.")
    return lines


def design_command(command, reading=None):
    """The checked start of a full design. ``reading``: the finished reading of his words that the command
    names (``reading``, «فهمنا من وصفك»: acs_facts_read.of_job); the start then rests on its lines (read_start)."""
    from acs_workspace_service import checked_command
    out = checked_command(command, {"job_id", "brief", "expected_head", "confirmed",
                                    "source_id", "source_mode", "source_read", "requirements", "reread",
                                    "draw_kit", "building_type", "openai_max_cents", "as_written", "typed_lines",
                                    *(("reading",) if reading else ())})
    doubts = written_doubts(out)
    if "openai_max_cents" in out:
        import acs_openai as OA
        limit = out["openai_max_cents"]
        if type(limit) is not int or not 1 <= limit <= OA.DESIGN_LIMIT_CENTS or out.get("source_id") is not None:
            raise PlanError("INVALID_PLAN_COMMAND", "حد تكلفة طلب التصميم غير صالح.")
    if "reread" in out and (out["reread"] is not True or out.get("source_id") is None):
        raise PlanError("INVALID_PLAN_SOURCE", "«اقرأ الملف من جديد» يكون مع مخطط محفوظ.")
    # The page never sends it: how the owner's and QA's accounts asked for one
    # design drawn with the drawing kit while it was measured (begin() below);
    # every design draws with it now.
    if "draw_kit" in out and out["draw_kit"] is not True:
        raise PlanError("INVALID_PLAN_COMMAND", "الطلب يحتوي حقولاً غير مدعومة.")
    if out.get("confirmed") is not True:
        raise PlanError("EXPLICIT_CONFIRMATION_REQUIRED", "أكد بدء التصميم الكامل أولًا.")
    plan_options(out)                    # refused here, before any job or paid call
    brief = out.get("brief")
    if out.get("source_id") is not None and isinstance(brief, str) and not brief.strip():
        out["brief"] = brief = PLAN_BRIEF
    if not isinstance(brief, str) or not brief.strip():
        raise PlanError("DESCRIPTION_REQUIRED", "اكتب وصف المشروع أولًا.")
    if len(brief.strip()) > D.BRIEF_MAX_CHARS:
        raise PlanError("DESCRIPTION_TOO_LONG", brief_length_message(len(brief.strip())))
    typed = typed_lines_of(out, brief)   # kept in the command, for admit() and every later import
    if reading:
        return read_start(out, reading, typed)
    if typed:
        out["brief"] = brief = D.typed_beside(brief, typed)
    chosen = chosen_type(out)
    closed_types_refused(brief, chosen)  # FB-01: before any job, quota or paid call
    if out.get("source_id") is not None:
        # A design from a saved plan needs the owner's type first (FB-01 re-review):
        # the drawing and PLAN_BRIEF may name none, and a clinic drawn from it would be saved.
        import acs_type_scopes as TS
        TS.refuse_untyped_upload(chosen)
    expected = out.get("expected_head")
    if expected is not None and (not isinstance(expected, str) or len(expected) > 160):
        raise PlanError("STALE_REVISION", "معرّف النسخة غير صالح.")
    if "requirements" in out:
        out["requirements"] = stated_requirements(out["requirements"], brief, doubts)
    stated = out.get("requirements") or []
    if out.get("source_id") is None:     # FB-08: what the confirmation said, held at the start too
        before_design(brief, D.requirements_for(None, stated, brief), stated, doubts=doubts)
    if doubts is not None:
        out["doubts"] = accepted_doubts(out.pop("as_written"), doubts, D.requirements_for(None, stated, brief, typed))
    return out


def read_start(out, stored, typed):
    """design_command of a start whose words an AI read: his list («فهمنا من وصفك»), with what he answered and changed
    applied to the stored reading, is what the design is held to. Every sentence of his changes stands on a line of its
    own after the description, so no one who reads the brief finds the old words alone; the rows are the list's
    (acs_facts.start_rows) and his boxes', and no pattern reads the description, now or later (BC.read_by_ai).
    A line he settled is his last word, then what he typed in a box, then what was read and left standing: a box beside
    a line of another number is his box, never a refusal."""
    import acs_brief_check as BC
    import acs_facts as FACTS
    import acs_facts_read as FR
    sent, brief, shown = out.pop("reading"), out["brief"], out.pop("as_written", [])
    boxes = [r for r in out.get("requirements") or [] if isinstance(r, dict) and r.get("source_id") == FACTS.HIS_ROW] \
        if isinstance(out.get("requirements"), list) else out.get("requirements")
    if out.get("source_id") is not None:
        raise PlanError("INVALID_PLAN_COMMAND", FR.NOT_TAKEN)       # a drawing's start is today's
    boxes = [] if boxes is None else stated_requirements(boxes, brief, read=True)
    if stored["brief"] not in FR.words_of(brief, [*typed, *(r["evidence"] for r in boxes)]):
        raise FR.stale()
    found = FR.settle(stored, sent, chosen_type(out))
    if found["type"] and (found["type"].get("his") or found["type"]["state"] == "read"):
        out["building_type"] = _type_listed(brief, found["type"]["id"])
    closed_types_refused(brief, chosen_type(out))
    expected = out.get("expected_head")
    if expected is not None and (not isinstance(expected, str) or len(expected) > 160):
        raise PlanError("STALE_REVISION", "معرّف النسخة غير صالح.")
    his = _values([r for r in FACTS.start_rows(stored["brief"], _said_after(stored["brief"], found), found) if r["source_id"] == FACTS.HIS_ROW])
    boxes, beside = _his_boxes(brief, boxes, typed, found["touched"], his, _values(found["was"]))
    out["brief"] = brief = _said_after("\n".join([brief, *beside]), found)
    if len(brief.strip()) > D.BRIEF_MAX_CHARS:
        raise PlanError("DESCRIPTION_TOO_LONG", brief_length_message(len(brief.strip())))
    held, read, boxed = _values(boxes), [], set()
    for r in FACTS.start_rows(stored["brief"], brief, found):
        said = held.get(_subject(r)) if r["source_id"] != FACTS.HIS_ROW and not r.get("told") else None
        if said:
            boxed.add(int(r["id"].split("-")[1]))                   # no open point, whatever his words say of it
        if said and _values([r])[_subject(r)] != said:              # his box holds; his words say otherwise, and he is asked once
            r["open"] = True
        elif said or boxes and r["metric"] == BC.NONE_STATED:
            continue
        read.append(r)
    out["requirements"] = rows = boxes + read
    _checked_rows(rows, brief)
    refused = _read_fit(rows, found)
    if refused and not BC.was_told(refused[1], shown):
        raise PlanError(*refused)                                    # said once: his yes starts it (written_doubts)
    out["typed_lines"] = [*typed, *(x["text"] for x in found["said"])]
    asked = {q["n"]: q["text"] for q in found["questions"]}
    open_ = [(x["n"], "«%s»" % x["quote"]) for x in [*found["lines"], *found["left"]] if x["state"] == "ask" and x["n"] not in asked and not x.get("unsaid")]
    out["doubts"] = {"read_by": BC.READ_MARK, "held": [x["text"] for x in found["said"]] + [_boxed(r) for r in boxes],
                     "said": [text for n, text in [*asked.items(), *open_] if n not in boxed]
                     + [_NOT_STARTED.sub("", t).strip() for t in dict.fromkeys(shown)]}
    return out


def _type_listed(brief, kind):
    """The type of the list he started from, or his answer on it. «سكني» is every home, and shops under flats are
    «متعدد الاستخدامات»: where his words name the home itself, its own rules hold."""
    import acs_programs as P
    import acs_type_scopes as TS
    named = TS.building_type(None, brief)
    home = named and P.family(named) == "residential"
    return named if kind == "residential" and home or kind == "mixed_use" and named == "apartment" else kind


def _values(rows):
    """{what it is about: its value} of the rows; the two sides of the land, typed or written, are one land."""
    import acs_brief_check as BC
    out = {_subject(r): (BC._value_of(r), r.get("bound")) for r in rows}
    sides = [out.get(_subject({"metric": m}), (None,))[0] for m in ("site_width_m", "site_depth_m")]
    if None not in sides:
        out[_subject({"metric": "stated_plot_m"})] = tuple(sorted(sides)), None
    return out


def _boxed(row):
    """«عدد الأدوار: 3»: a value of his box, as the designer is told it."""
    from acs_workspace_service import DESIGNED_METRICS
    if row.get("metric") in STATED_METRICS and not row.get("shown"):
        return "%s: %g%s" % (DESIGNED_METRICS[row["metric"]], row["expected"], "" if row["metric"] == "level_count" else " م")
    return "%s: %s" % (row["label"], row["shown"]) if row.get("label") and row.get("shown") else row["evidence"]


def _subject(row):
    """What a row is about: a line of the list and a box that say the same thing of the same place meet in it."""
    import acs_brief_check as BC
    row, told = row.get("about") or row, row.get("told") is True and not row.get("about")
    thing = BC.thing_of(row)
    what = ("told", row["id"]) if told else ("thing", thing) if thing else BC._subject(row)
    return what, row.get("level"), row.get("scope") if row.get("scope") != "building" else None


def _said_after(brief, found):
    """``brief``, then each sentence that says what he changed or answered on his list, on a line of its own."""
    return "\n".join([brief, *(x["text"] for x in found["said"])])


def _his_boxes(brief, stated, typed, touched, settled, was):
    """(the rows of what he typed in boxes, the lines of it that ``brief`` does not hold yet). ``typed``: sentences ACS
    wrote for his boxes, the one thing read here by rule. A value whose line he then changed on the list is not held any
    more: ``touched``, its place in the brief; ``settled``, _values of what he settled; ``was``, of what his lines said
    before. Of the land he settled, neither side is held."""
    import acs_brief_check as BC
    land, sides = _subject({"metric": "stated_plot_m"}), ("site_width_m", "site_depth_m")
    over = lambda row: _subject(row) in settled or row["metric"] in sides and land in settled \
        or was.get(_subject(row)) == _values([row])[_subject(row)] or row["metric"] in sides and row["expected"] in was.get(land, ((),))[0]
    beside, rows, at = [], [], {}
    for start, line in _lines_at(brief):
        at.setdefault(line.strip(), start + len(line) - len(line.lstrip()))
    end = len(brief)
    for row in stated:
        start = brief.rfind(row["evidence"])
        rows.append(dict(row, source_span={"start": start, "end": start + len(row["evidence"])}))
    for k, line in enumerate(dict.fromkeys(line.strip() for line in typed), 1):
        found = [r for r in BC.extract(line, stated) if r["metric"] != BC.NONE_STATED]
        start = at.get(line)
        if start is None:
            found = [r for r in found if not over(r)]
            if not found:
                continue
            start = end + 1
            beside.append(line)
            end = start + len(line)
        rows += [dict(r, id="box-%d-%s" % (k, r["id"]), source_id="brief:form",
                      source_span={"start": start + r["source_span"]["start"], "end": start + r["source_span"]["end"]}) for r in found]
    kept, seen = [], set()
    for row in rows:
        a, b = row["source_span"]["start"], row["source_span"]["end"]
        if over(row) or _subject(row) in seen or any(x < b and a < y for x, y in touched):
            continue
        seen.add(_subject(row))
        kept.append(dict(row, read_by=BC.READ_MARK))
    return kept, beside


def _lines_at(brief):
    at = 0
    for line in brief.split("\n"):
        yield at, line
        at += len(line) + 1


def _checked_rows(rows, brief):
    """The rows as the review will take them: a wrong one is found here, before anything is paid for."""
    from acs_plan_projection import _requirements
    from acs_plan_review import canonical
    from types import SimpleNamespace
    _requirements(SimpleNamespace(requirements_json=canonical(rows), brief=brief))


def _read_fit(rows, found):
    """fit_refusal over the lines that say a number outright: «حوالي»، «لا يزيد عن» settle no sum, and a storey named
    beside the count («ملحق»، «قبو») is counted by nobody here, so the sum of the rooms is not said at all."""
    sure = [r for r in rows if not r.get("open") and r.get("bound") not in ("about", "max") and not (r["metric"] == "level_count" and "bound" in r)]
    refused = fit_refusal("", sure)
    more = any(x["state"] == "read" and x["fact"]["kind"] in ("basement", "annex") and x["fact"].get("state") != "ruled_out" for x in found["lines"])
    return None if refused and refused[0] == ROOMS_EXCEED and more else refused


def written_doubts(command, listing=False):
    """An empty list when the owner chose, after reading what ACS doubted in his description,
    to start on it as he wrote it (``as_written``), else None. Owner 2026-12-24: «المفروض
    الذكاء يفهم الطلب ويحلل وينفذ». A word rule may misread a sentence, so what it finds
    before a design is said once and no longer ends the matter: the designer is told of each
    doubt, settles it from the whole description and writes how he read it
    (acs_brief_frame.as_written). The review still holds the design to every size he stated.

    A start sends the doubts he was shown, word for word; the free listing (``listing``,
    held_rows) sends True, as nothing was shown yet."""
    if "as_written" not in command:
        return None
    shown = command["as_written"]
    if shown is not True if listing else not (
            isinstance(shown, list) and 1 <= len(shown) <= DOUBTS_SHOWN
            and all(isinstance(t, str) and t.strip() and len(t) <= 2000 for t in shown)):
        raise PlanError("INVALID_PLAN_COMMAND", "الطلب يحتوي حقولاً غير مدعومة.")
    return []


DOUBTS_SHOWN = 40
_PLOT_AND_STOREYS = ("site_width_m", "site_depth_m", "level_count", "stated_plot_m", "stated_plot_area_m2")


def accepted_doubts(shown, found, read):
    """What the designer is told of a start on the description as written: {"said": the doubts
    the owner read, the page's own and the server's, "held": what he typed in a box, which the
    review holds the design to, "read": the land and storeys a rule of ACS's read in his sentences,
    which the designer settles from the whole description (a neighbour's «دور واحد» was an order
    before)}: the designer takes his prose over a line of the form, except what is held. His yes covers what he was
    shown: a doubt found here that he was not (the free listing did not answer) refuses the
    start in its own words, before any job or paid call."""
    from acs_brief_check import from_words, was_told
    for code, text in found:
        if not was_told(text, shown):
            raise PlanError(code, text)
    held, typed, told = [], [], []
    for row in read:
        lands = told if from_words(row) else held
        if row.get("metric") in STATED_METRICS and not row.get("shown"):
            lands.append(_boxed(row))
        elif row.get("metric") in _PLOT_AND_STOREYS and row.get("label") and row.get("shown"):
            lands.append("%s: %s" % (row["label"], row["shown"]))
        elif row.get("source_id") == "brief:form" and row.get("label") and row.get("shown"):
            typed.append("%s: %s" % (row["label"], row["shown"]))
    # A dozen to a line: few lines are told (acs_brief_frame.as_written).
    held += ["؛ ".join(typed[n:n + 12]) for n in range(0, len(typed), 12)]
    return {"said": [_NOT_STARTED.sub("", t).strip() for t in dict.fromkeys(shown)],
            "held": list(dict.fromkeys(held)), **({"read": list(dict.fromkeys(told))} if told else {})}


def _doubted(doubts, code, text):
    """A doubt about the description: refused, or kept in ``doubts`` for the designer."""
    if doubts is None:
        raise PlanError(code, text)
    doubts.append((code, text))


# «لم يبدأ التصميم …» ends every refusal; the design starts here.
_NOT_STARTED = re.compile(r"\s*لم يبدأ التصميم ولم يُحتسب[^.]*\.\s*$")


def chosen_type(out):
    """The owner's choice of type sent with a design (building_type: a type chip, an
    answer), lower case, else None; any other value is refused, as the quick
    generator refuses it."""
    chosen = out.get("building_type")
    if chosen is None:
        return None
    import acs_programs as P
    if not isinstance(chosen, str) or P.program(chosen) is None:
        raise PlanError("INVALID_BUILDING_TYPE", "اختر نوع المبنى من القائمة.")
    out["building_type"] = chosen.lower()
    return out["building_type"]


def closed_types_refused(brief, chosen=None):
    """A design of a type closed during the trial (FB-01, acs_programs.json
    "trial_closed") is refused by the type the brief resolves to; words that name
    a closed type and an open one equally are asked about, as the quick generator
    asks, never designed. The brief carries the owner's answer as «نوع المبنى: …»
    (building-type.mjs forDesigner); ``chosen`` is his choice sent as building_type."""
    import acs_type_scopes as TS
    TS.refuse_closed(brief, chosen)
    question = TS.closed_tie(brief, chosen)
    if question:
        raise PlanError("TYPE_CHOICE_NEEDED", question + " اختر نوع المبنى فوق الوصف ثم أعد الطلب.")


def land_clashes(command):
    """The land's boxes of step 1 (``plot``, ``front``: a quick generation's own block and the
    entrance street he chose) that say otherwise than the description: acs_plot_rules.field_conflicts,
    read before a start by both ways in. No job and no provider request."""
    if command.get("plot") is None:
        return []
    import acs_plot_rules as PR
    return PR.field_conflicts(command.get("brief"), PR.validate_input(command["plot"]), command.get("front"))


def held_rows(command, doubts=None):
    """What the review will hold a design of this brief to, for the owner's
    confirmation before he starts it: [{"label", "shown"}], the rows admit()
    builds (D.requirements_for) from the same brief and stated rows design_command
    takes. Round 5 (2026-12-07): the confirmation said «سنراجع التصميم على ما
    ذكرته: عدد الأدوار 3», while the review also held the plot, the flats on each
    floor and the lift ACS read in the brief. No job and no provider request.

    With ``as_written`` in the command, what would refuse the start is put in ``doubts``
    (a list: [(code, text)]) and the rows are listed all the same: the page shows both and
    the owner chooses (written_doubts)."""
    import acs_brief_check as BC
    from acs_workspace_service import checked_command, DESIGNED_METRICS
    out = checked_command(command, {"brief", "requirements", "source_id", "quick", "as_written", "plot", "front",
                                    "typed_lines"})
    if written_doubts(out, listing=True) is None:
        doubts = None
    elif doubts is None:
        doubts = []
    if "quick" in out and out["quick"] is not True:
        raise PlanError("INVALID_PLAN_COMMAND", "الطلب يحتوي حقولاً غير مدعومة.")
    brief = out.get("brief")
    if out.get("source_id") is not None and isinstance(brief, str) and not brief.strip():
        brief = PLAN_BRIEF
    if not isinstance(brief, str) or not brief.strip():
        raise PlanError("DESCRIPTION_REQUIRED", "اكتب وصف المشروع أولًا.")
    if len(brief.strip()) > D.BRIEF_MAX_CHARS:
        raise PlanError("DESCRIPTION_TOO_LONG", brief_length_message(len(brief.strip())))
    typed = typed_lines_of(out, brief)   # refused here as the start would refuse them
    brief = D.typed_beside(brief, typed) if typed else brief
    closed_types_refused(brief)          # said before the owner confirms the design
    stated = stated_requirements(out["requirements"], brief, doubts) if "requirements" in out else []
    rows, read = [], D.requirements_for(None, stated, brief, typed)
    if out.get("source_id") is None:     # FB-08: an uploaded plan is the request itself
        quick = out.get("quick") is True
        before_design(brief, read, stated, ask=not quick, doubts=doubts, what="التوليد" if quick else "التصميم")
    for row in read:
        metric = row.get("metric")
        if metric == "stated_none":        # «لا يوجد ما يُقارن بالتصميم»: no row to hold
            continue
        if BC.shape_drawn_of(row) and not row.get("part"):
            # Room shapes stage 4 (2026-12-12): a curved or angled wall, a cut corner or a
            # bay window ACS draws on the saved design where it fits; the review says it
            # when it does not fit. Nothing to list before the design starts.
            continue
        if BC.shape_drawn_of(row):         # a round room: its curved wall is drawn, not the whole room
            row = dict(row, shown=BC.PART_SHOWN)
        if metric in STATED_METRICS:       # the owner's own rows carry no label
            label = DESIGNED_METRICS[metric]
            shown = "%g" % row["expected"] + ("" if metric == "level_count" else " م")
        else:
            label, shown = str(row.get("label") or "").strip(), str(row.get("shown") or "").strip()
        if metric == "stated_room_count" and row.get("family") == "office" and type(row.get("level")) is int:
            label += " في " + BC.floor_name(row["level"])
        if label and shown:
            # A curved or angled shape is drawn straight, and an element ACS does not draw
            # yet is not drawn (acs_brief_check._shapes, _features); neither holds the design
            # back: the confirmation lists them apart, as what ACS will not do (B6).
            rows.append({"label": label[:120], "shown": shown[:120],
                         **({"advisory": True} if metric in BC.NOT_DONE_METRICS else {})})
            # A quick start's page compares it with the option he presses (design-start.mjs withUnheld).
            if out.get("quick") is True and metric == "stated_room_count" and row.get("level") is None \
                    and row.get("source_id") == BC.SOURCE_ID and type(row.get("expected")) in (int, float):
                rows[-1]["room"] = {"roles": sorted(BC.FAMILIES.get(row["family"], (set(),))[0] | {row["family"]}),
                                    "count": row["expected"], "words": str(row.get("evidence") or "").strip()[:120],
                                    **({"min": True} if row.get("bound") == "min" else {})}
    # FB-06 (D1-12): a size or an area of his that no row read is listed with them, in his
    # words: it reaches the designer as written, and the review does not hold the design to it.
    seen = {BC.plain(r["label"]) for r in rows}
    rows += [{"label": item["label"][:120], "shown": item["shown"][:120], "advisory": True, "unread": True}
             for item in BC.unread_items(brief, read) + BC.unread_exclusions(brief, read) if BC.plain(item["label"]) not in seen]
    # Quote the owner's per-floor clauses for mixed-use projects. No number
    # from an unverified clause becomes a requirement or unlocks a paid call.
    if not out.get("source_id") and len(rows) < HELD_LISTED:
        import acs_programs
        if acs_programs.read_type(brief)["type"] == "mixed_use":
            for clause in BC.mixed_floor_clauses(brief):
                if len(rows) >= HELD_LISTED:
                    break
                rows.append({"label": clause, "shown": "راجع توزيع الاستخدامات على هذا الدور في المخطط.",
                             "advisory": True, "unread": True})
    return held_listed(rows, BC.left_unread(brief, stated))


HELD_LISTED = 40        # rows the confirmation lists (connected-workspace designHeld)


# FB-08 (D1-04, D1-05): asked or refused for free before a paid design, from the owner's own
# words and fields only (no ACS default and no invented setback): a brief in which ACS reads
# nothing to design to is asked about; stated setbacks that leave no buildable area in the
# stated plot, and stated clear room sizes whose total exceeds that area on the stated storeys,
# are refused with his numbers and a proposal: ACS never reduces a stated size silently. The
# page (designHeld) says each before the paid dialog; design_command refuses the start too, and
# the quick generator holds its confirmed rows to the same fit_refusal (generation_command).
NEEDS_DETAILS = "BRIEF_NEEDS_DETAILS"
NO_ROOM_LEFT = "BRIEF_SETBACKS_LEAVE_NO_ROOM"
ROOMS_EXCEED = "BRIEF_ROOMS_EXCEED_PLOT"
NOTHING_SPENT = "لم يبدأ التصميم ولم يُحتسب عليك شيء."
_QUESTIONS = {
    "dwelling": ("كم عدد الأدوار؟", "ما الغرف التي تريدها وكم عددها؟ مثل: 4 غرف نوم ومجلس رجال ومقلط وصالة ومطبخ.",
                 "ما أبعاد الأرض إن كانت معروفة؟ مثل: أرض 20 × 30 م."),
    "apartment": ("كم عدد الأدوار؟", "كم شقة في كل دور؟", "ما غرف كل شقة؟ مثل: 3 غرف نوم وصالة ومطبخ وحمامان.",
                  "ما أبعاد الأرض إن كانت معروفة؟ مثل: أرض 20 × 30 م."),
    "industrial": ("ما مساحة المبنى أو أبعاده؟ مثل: 40 × 60 م.", "كم الارتفاع الصافي المطلوب؟",
                   "كم باب أو رصيف تحميل تحتاج؟", "هل تريد مكاتب أو غرفًا أخرى؟ وكم عددها؟"),
    "other": ("كم عدد الأدوار؟", "ما الفراغات التي تريدها وكم عددها؟ مثل: 6 مكاتب وقاعة اجتماعات ودورتا مياه.",
              "ما أبعاد الأرض أو مساحة المبنى إن كانت معروفة؟ مثل: أرض 20 × 30 م."),
}
_ORDINALS = "١٢٣٤"


def _m(value):
    return ("%.2f" % value).rstrip("0").rstrip(".")


def _storeys(n):
    return "دور واحد" if n == 1 else "دورين" if n == 2 else "%d أدوار" % n


# Words that say something to design to, whether or not a rule of ACS's read them (brief text
# folded: ى→ي, ة→ه, أ/إ/آ→ا): a storey, a room, a home or a flat, a number in words, a measure,
# the land. A word that only names the building («مستودع»، «مكتب إداري») says none of these. 26 of 330 sample descriptions were asked «لا يذكر ما نصمم عليه: لا عدد أدوار ولا
# غرف» while they said «دورين»، «غرفه وحده وحمام»، «أربع غرف» (27 December 2026).
_SAID_WORDS = re.compile(
    r"(?<!\w)(?:و|ف)?(?:ال|لل|بال|ب|ل|ك)?(?:"
    r"دور\w*|ادوار|طابق\w*|طوابق|ارضي\w*|ملحق\w*|ملاحق|سطح|روف|ميزانين"
    r"|غرف\w*|غرفتين|حجرات|حجرتين|مجلس\w*|مجالس|صال\w*|مقلط\w*|مطبخ\w*|مطابخ|حمام\w*|دورات|مغاسل|مغسل\w*|جناح\w*|اجنح\w*"
    r"|مخزن|مخازن|مصل\w*|فصل|فصول|قاع\w*|مسبح\w*|حوش\w*|فناء|موقف\w*|مواقف|جراج|مصعد\w*"
    r"|شق\w{1,4}|وحد(?:ه|تين|ات)|استديو\w*"
    r"|متر\w*|امتار|مساح\w*|عرض\w*|طول\w*|عمق\w*|ارتفاع\w*|ارتداد\w*|شارع\w*|شارعين"
    r"|واحد|اثنين|اثنان|ثلاث\w*|ثلث|اربع\w*|خمس\w*|ست|سته|ستين|سبع\w*|ثمان\w*|تسع\w*|عشر\w*|ميه|مايه|مئه|ميتين"
    r")(?!\w)")


def says_something(brief):
    """Whether his words name anything to design to: a digit, a basement, or a word of _SAID_WORDS."""
    from acs_programs import fold
    from acs_storey_names import BASEMENT_ASKED
    folded = fold(brief if isinstance(brief, str) else "")
    return bool(re.search(r"[0-9\u0660-\u0669\u06F0-\u06F9]", folded)
                or _SAID_WORDS.search(folded) or BASEMENT_ASKED.search(folded))


def details_question(brief, read, stated=(), what="التصميم"):
    """The plain questions for a brief that says nothing to design to (says_something; ``read``,
    the rows D.requirements_for read, hold only «stated_none»; no unread size or area, no row
    past the reading limit, no stated field), by the type it names; None when it states anything.
    What ACS did not read is not «not said»: the designer reads the whole description."""
    import acs_brief_check as BC
    # A number is something he stated, read or not («مستودع 40 × 60 م»): the designer reads it.
    if stated or says_something(brief) \
            or any(r.get("metric") != "stated_none" for r in read) or BC.unread_items(brief, read) \
            or BC.left_unread(brief, stated):
        return None
    import acs_programs as P
    seen = P.read_type(brief)            # «بيت»، «منزل»: a dwelling; «مكتب» read unsure: the general questions
    kind = seen.get("type")
    group = ("dwelling" if kind in ("villa", "istiraha") or (kind == "residential" and seen.get("confident"))
             else "apartment" if kind == "apartment"
             else "industrial" if P.is_industrial(kind) or kind == "cold_store" else "other")
    asked = " ".join("%s) %s" % (_ORDINALS[i], q) for i, q in enumerate(_QUESTIONS[group]))
    said = brief.strip()
    quoted = "«%s» " % said if len(said) <= 40 else ""
    return ("وصفك %sلا يذكر ما نصمم عليه: لا عدد أدوار ولا غرف ولا أبعاد. أضف إلى وصفك إجابة سؤال واحد على الأقل "
            "ثم أعد الطلب: %s %s" % (quoted, asked, NOTHING_SPENT.replace("التصميم", what)))


def _plot(rows):
    """(a, b): the plot's sides in metres the rows state (the step ١ fields, else the brief's
    «أرض 12 × 20 م»), or None."""
    side = {r.get("metric"): r.get("expected") for r in rows
            if r.get("metric") in ("site_width_m", "site_depth_m") and type(r.get("expected")) in (int, float)}
    if side.get("site_width_m", 0) > 0 and side.get("site_depth_m", 0) > 0:
        return float(side["site_width_m"]), float(side["site_depth_m"])
    for r in rows:
        sides = r.get("sides")
        if r.get("metric") == "stated_plot_m" and isinstance(sides, list) and len(sides) == 2 \
                and all(type(v) in (int, float) and v > 0 for v in sides):
            return float(sides[0]), float(sides[1])
    return None


def _setbacks(rows, brief):
    """{side: metres} of the setbacks the owner stated (front, back, sides, N, S, E, W; «من
    كل الجهات» on every side), from the rows, else from the brief; unstated sides are 0."""
    import acs_brief_check as BC
    found = [r for r in rows if r.get("metric") == "stated_setback_m"] or \
        [r for r in BC.extract(brief) if r.get("metric") == "stated_setback_m"]
    out = {}
    for r in found:
        value, side = r.get("expected"), r.get("side")
        if type(value) not in (int, float) or value < 0:
            continue
        for s in ("N", "S", "E", "W") if side == "all" else (side,):
            if s in ("front", "back", "sides", "N", "S", "E", "W"):
                out[s] = max(out.get(s, 0.0), float(value))
    return out


def _envelopes(a, b, setbacks):
    """[(width, depth)] left by the setbacks in an a × b plot, for each way they may lie on it
    (the street on either pair of sides), or None when relative and compass sides are mixed."""
    rel = any(s in setbacks for s in ("front", "back", "sides"))
    compass = any(s in setbacks for s in ("N", "S", "E", "W"))
    if rel and compass:
        return None
    g = setbacks.get
    if rel:
        pairs = (2 * g("sides", 0.0), g("front", 0.0) + g("back", 0.0))
    else:
        pairs = (g("E", 0.0) + g("W", 0.0), g("N", 0.0) + g("S", 0.0))
    return [(a - pairs[0], b - pairs[1]), (a - pairs[1], b - pairs[0])]


def fit_refusal(brief, rows, what="التصميم"):
    """(code, plain Arabic) when the owner's own plot, setbacks, storeys and clear room sizes
    cannot hold the design, else None. Only what he stated counts: with no plot, nothing is
    checked; with no setback, the plot itself is the area; with no storey count, the rooms
    are not summed. Rooms are summed clear (his sizes), before walls and corridors, so a total
    over the area is certain not to fit."""
    import acs_brief_check as BC
    from acs_plot_rules import MIN_ENVELOPE_M
    rows = [r for r in rows or () if isinstance(r, dict)]
    plot = _plot(rows)
    if plot is None:
        return None
    a, b = plot
    setbacks = _setbacks(rows, brief)
    shapes = _envelopes(a, b, setbacks) if setbacks else [(a, b)]
    if shapes is None:
        return None
    left = [(w, d) for w, d in shapes if w >= MIN_ENVELOPE_M and d >= MIN_ENVELOPE_M]
    plot_text = "%s × %s م" % (_m(a), _m(b))
    end = NOTHING_SPENT.replace("التصميم", what)
    if not left:
        named = "، ".join("%s %s م" % (BC.SIDE_AR.get(s, s), _m(v)) for s, v in setbacks.items() if v)
        return NO_ROOM_LEFT, ("الارتدادات التي ذكرتها (%s) لا تترك مساحة بناء كافية (أقل من %s م) في أرض %s. "
                              "راجع الارتدادات أو أبعاد الأرض في وصفك ثم أعد الطلب. %s"
                              % (named, _m(MIN_ENVELOPE_M), plot_text, end))
    levels = next((r.get("expected") for r in rows if r.get("metric") == "level_count" and r.get("template") is None
                   and type(r.get("expected")) is int and r["expected"] > 0), None)
    if levels is None:
        return None
    sized = [r for r in rows if r.get("metric") == "stated_room_size_m" and "per_unit" not in r
             and not BC.shape_drawn_of(r) and isinstance(r.get("sides"), list) and len(r["sides"]) == 2
             and all(type(v) in (int, float) and v > 0 for v in r["sides"])]
    total = sum(r["sides"][0] * r["sides"][1] * (r.get("count") if type(r.get("count")) is int else 1) for r in sized)
    total += sum(r["expected"] * (r.get("count") if type(r.get("count")) is int else 1) for r in rows
                 if r.get("metric") == "stated_room_area_m2" and "per_unit" not in r
                 and type(r.get("expected")) in (int, float) and r["expected"] > 0)
    low = BC.normal(brief)[0].lower() if isinstance(brief, str) else ""
    extra = len({m[0] for m in BC.ruled_mentions(low) if BC._counted_extra(m)}) if low and BC.extra_level(low) else 0
    w, d = max(left, key=lambda s: s[0] * s[1])
    floor = w * d
    if total <= floor * (levels + extra) + 1e-6:
        return None
    where = ("المساحة التي تتركها الارتدادات التي ذكرتها في أرض %s هي %s × %s م = %s م²" % (plot_text, _m(w), _m(d), _m(floor))
             if setbacks else "مساحة الأرض %s = %s م²" % (plot_text, _m(floor)))
    need = max(levels + 1, math.ceil(total / floor - 1e-9) - extra)
    big = max(sized, key=lambda r: r["sides"][0] * r["sides"][1], default=None)
    example = ""
    if big is not None:
        f = math.sqrt(floor * (levels + extra) / total)
        name = re.sub(r"^مقاس\s+", "", str(big.get("label") or "").strip()) or "أكبر غرفة"
        example = ("؛ مثلًا يصبح «%s» %s × %s م على الأكثر بدل %s × %s م إن صغّرت كل الغرف بالنسبة نفسها"
                   % (name, _m(math.floor(big["sides"][0] * f * 20) / 20), _m(math.floor(big["sides"][1] * f * 20) / 20),
                      _m(big["sides"][0]), _m(big["sides"][1])))
    return ROOMS_EXCEED, ("مجموع مساحات الغرف التي ذكرت مقاساتها صافيةً %s م²، و%s في %s%s، قبل الجدران والممرات. "
                          "لن نصغّر غرفة ذكرت مقاسها دون موافقتك. نقترح أن تجعل المبنى %s على الأقل، "
                          "أو أن تصغّر الغرف حتى يقل مجموعها عن %s م²%s. عدّل وصفك ثم أعد الطلب. %s"
                          % (_m(total), where, _storeys(levels),
                             " مع %s" % ("الدور الإضافي الذي ذكرته" if extra == 1 else "الأدوار الإضافية التي ذكرتها")
                             if extra else "", _storeys(need), _m(floor * (levels + extra)), example, end))


def before_design(brief, read, stated=(), ask=True, doubts=None, what="التصميم"):
    """FB-08: refuse, for free, a design the owner's own words cannot start (details_question
    when ``ask``, then fit_refusal over ``read``, the rows D.requirements_for read), or keep
    each in ``doubts`` when he starts on his description as written (written_doubts)."""
    question = details_question(brief, read, stated) if ask else None
    if question:
        _doubted(doubts, NEEDS_DETAILS, question)
    refused = fit_refusal(brief, read, what)
    if refused:
        _doubted(doubts, *refused)


def held_listed(rows, unread=0):
    """``rows`` as the confirmation lists them, at most HELD_LISTED. D1-82: rows past the list's
    room, and rows of a long brief the reader did not read (``unread``), were left out unsaid;
    each is now one row of its own at the list's end, counted."""
    import acs_brief_check as BC
    tail = [{"label": "بنود لم نقرأها", "shown": BC.unread_note(unread)[:300]}] if unread else []
    if len(rows) + len(tail) > HELD_LISTED:
        keep = HELD_LISTED - len(tail) - 1
        tail.insert(0, {"label": "بنود أخرى", "shown": "نراجع التصميم عليها أيضًا (عددها %d)، "
                                                       "ولا تتسع لها هذه القائمة." % (len(rows) - keep)})
        rows = rows[:keep]
    return rows + tail


# Review 2026-11-30 (#1): the design was reviewed against the plot and floor count
# the designer itself wrote, so «5 floors on 30 × 40» came back as 3 floors on
# 20 × 30 and was approvable. The page now sends what the client stated (his
# brief's explicit numbers and the step ١ fields he filled) as requested rows,
# carried in the job's resume_command; admit() reviews the design against them.
STATED_METRICS = ("site_width_m", "site_depth_m", "level_count")
STATED_LIMITS = {"site_width_m": 1000, "site_depth_m": 1000, "level_count": 60}


def _stated_number(row):
    value, metric = row.get("expected"), row["metric"]
    return type(value) in (int, float) and value == value and 0 < value <= STATED_LIMITS[metric] \
        and (metric != "level_count" or type(value) is int)


def stated_requirements(rows, brief, doubts=None, read=False):
    """The client's stated plot and floor count, checked: requested rows of
    STATED_METRICS only, each once, its evidence in the brief the designer gets.
    A row whose number is not what its own words say («عدد الأدوار 2» quoting
    «٤ أدوار») is not his: it is read again from those words, or left out when
    they state several numbers, and the brief is then read for it
    (acs_brief_check.held_to_its_words; D.requirements_for reads the brief).
    ``read``: an AI read the brief, so no pattern looks for a difference in it (read_start)."""
    from acs_brief_check import from_a_request, held_to_its_words, plot_conflict
    from acs_plan_projection import _requirements
    from acs_plan_review import canonical
    from types import SimpleNamespace
    bad = PlanError("INVALID_PROGRAM", "أرقام الأرض والأدوار المرسلة مع التصميم غير صالحة؛ راجعها ثم أعد المحاولة.")
    if not isinstance(rows, list) or len(rows) > len(STATED_METRICS):
        raise bad
    seen, kept = set(), []
    for row in from_a_request(rows):
        if not isinstance(row, dict) or row.get("metric") not in STATED_METRICS or row["metric"] in seen \
                or row.get("source") != "requested" or row.get("confirmed") is not True:
            raise bad
        seen.add(row["metric"])
        if not _stated_number(row):
            raise bad
        evidence = row.get("evidence")
        if not isinstance(evidence, str) or not evidence.strip() or evidence not in brief:
            raise PlanError("MISSING_SOURCE_EVIDENCE", "كل رقم ذكرته للأرض أو الأدوار يجب أن يكون في وصف التصميم.")
        row = held_to_its_words(row)
        if row is None:
            continue
        if not _stated_number(row):          # its own words state a number out of range
            raise bad
        kept.append(row)
    _requirements(SimpleNamespace(requirements_json=canonical(kept), brief=brief))
    if read:
        return kept
    # Live 2026-12-11: a plot the brief says and a different one in the fields held the
    # fields' and dropped the brief's without a word (acs_brief_check.plot_conflict).
    clash = plot_conflict(brief, kept)
    if clash:
        _doubted(doubts, "BRIEF_FIELDS_CONFLICT", clash)
    # FB-41: the storey count held while the brief names an annex or a roof room too.
    from acs_brief_check import extra_level_conflict
    asked = extra_level_conflict(brief, kept)
    if asked:
        _doubted(doubts, "BRIEF_EXTRA_LEVEL_UNCLEAR", asked)
    return kept


def plan_options(command):
    """The saved plan a design starts from, or None: {mode, scale, north,
    floors: [{source_id, level}]}, checked as the plan reader checks it
    (acs_plan_sources.read_options). The plot section is hidden in upload mode,
    so «the drawing's extent is the plot» needs no width and depth here: the
    designer reads them from the drawing."""
    if command.get("source_id") is None:
        if command.get("source_mode") is not None or command.get("source_read") is not None:
            raise PlanError("INVALID_PLAN_SOURCE", "اختر المخطط المحفوظ أولًا.")
        return None
    import acs_plan_sources as PS
    mode = command.get("source_mode")
    if mode not in D.PLAN_POLICY:
        raise PlanError("INVALID_PLAN_SOURCE", "اختر ما نفعل بالمخطط.")
    read = command.get("source_read") if command.get("source_read") is not None else {}
    extent = isinstance(read, dict) and read.get("scale") == {"kind": "extent"}
    probe = {"source_id": command.get("source_id"), "requirements": None,
             "source_read": dict(read, scale=None) if extent else read}
    options = PS.read_options(probe)
    if len(options["floors"]) > D.PLAN_FLOOR_MAX:
        raise PlanError("INVALID_PLAN_SOURCE", "اختر حتى %d أدوار للمصمم." % D.PLAN_FLOOR_MAX)
    return {"mode": mode, "scale": {"kind": "extent"} if extent else options["scale"],
            "north": options["north"], "floors": options["floors"]}


def read_plan(store, project_id, options):
    """The saved drawings for start(): an image or a DXF as saved (a DXF also
    brings the PNG ACS drew of the chosen part, and that part's rectangle and
    units: the designer reads the DXF itself for every dimension), and a PDF as
    the chosen page alone, cut out here (review 2026-11-30, #3: the whole file
    went to the provider for one page). The provider holds each file only for
    the run (purge_plan_files)."""
    import acs_plan_sources as PS
    floors, rows = [], []
    for floor in options["floors"]:
        row, raw = PS.read_source(store, project_id, floor["source_id"], "original")
        rows.append(row)
        media = row.get("media_type")
        page = row.get("page") if media in ("application/pdf", D.DXF_MEDIA) else None
        if media == "application/pdf":
            raw, page = PS.page_pdf(raw, page), 1
        item = {"level": floor["level"], "media_type": media, "data": raw, "page": page}
        if media == D.DXF_MEDIA:
            item["render"] = PS.read_source(store, project_id, floor["source_id"], "preview")[1]
            item["cad"] = row.get("cad_view")
        floors.append(item)
    PS.check_file_scale(rows, options["scale"])
    return {"mode": options["mode"], "scale": options["scale"], "north": options["north"], "floors": floors}


def is_designer(row):
    checkpoint = row.get("checkpoint") if isinstance(row, dict) else None
    return isinstance(checkpoint, dict) and checkpoint.get("kind") == KIND


# One start at a time in this process (one uvicorn process, render.yaml): two
# starts at the same moment could both pass the daily cap before either session
# exists.
_START = threading.Lock()


def _ended_unconfirmed(session):
    """A session that stopped without the grader's verdict (idle or terminated,
    its last outcome neither satisfied nor out of iterations)."""
    if session.get("status") not in ("idle", "terminated"):
        return False
    results = [o.get("result") for o in session.get("outcome_evaluations") or [] if isinstance(o, dict)]
    return not results or results[-1] not in (CONFIRMED, OUT_OF_ITERATIONS)


def begin(project_id, job_id, brief, client=None, actor_id=None, plan=None, draw_kit=False,
          references=None, doubts=None, chosen=None):
    """Open the session for one design; returns the job checkpoint.

    Every design draws with the drawing kit (acs_agent_designer.DRAW_KIT_DEFAULT,
    owner 2026-12-06). ``draw_kit`` True asks for it by name; it is honoured for
    the listed accounts only (the owner, QA), so no other account can choose how
    its design is drawn.

    The account's designs were counted when its job was written (counts_as_design,
    trial_admission), in one transaction and in a table no member can write.

    ``references`` is the library's block of reference designs (acs_design_library,
    ACS_DESIGN_REFERENCES); it is passed on only when there is one. ``doubts``: the owner
    starts on his description as written, with these doubts of ACS's reader (written_doubts).
    ``chosen``: the building type he picked on the page (building_type), told to the designer."""
    began = datetime.now(timezone.utc)
    since = (began - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%S")     # the day's cap
    try:
        with _START:
            client = client or D.Client()
            meta = {"project": project_id, "job": job_id}
            if isinstance(actor_id, str) and actor_id:
                meta["actor"] = actor_id
                if actor_id in SPEND.comparison_accounts():
                    meta["fixed_budget"] = "1"  # never auto-extend a comparison session
            listed = _listed() - {"*"}
            # FB-02: the day's money is the ledger's (acs_spend_ledger). The session's
            # cap is its first hold (round 3): it grows a step at a time, each step
            # through the ledger's check (raise_paused), never past session_budget_cents.
            out = D.start(brief, "ACS " + project_id[:8], first_hold_cents(), client,
                          tag=D.PRODUCT_TAG, metadata=meta,
                          cap_cents=None, since=since,
                          capped=False, exclude_actors=listed, plan=plan,
                          draw_kit=True if draw_kit is True and unlimited(actor_id) else None,
                          **({"references": references} if references else {}),
                          **({"doubts": doubts} if doubts is not None else {}),
                          **({"chosen": chosen} if chosen else {}))
    except D.StartUnconfirmed as exc:
        return _unconfirmed_start(job_id, client, began, exc)
    except D.DesignerError as exc:
        # Nothing ran: «لم يكتمل التصميم» would say a design started and stopped.
        raise _refuse(exc.code if exc.code in _ERRORS else "DESIGNER_START_FAILED") from None
    except PlanError:
        raise                  # a refusal of ours stays as it is
    except Exception as exc:   # a reply that is not JSON, a missing id (audit DP-01)
        try:
            from acs_logging import LOG
            LOG.exception("designer_start_failed", exc, job_id=job_id)
        except Exception:
            pass
        raise _refuse("DESIGNER_START_FAILED") from None
    checkpoint = {"kind": KIND, "session_id": out["session_id"]}
    if out.get("plan_files"):
        checkpoint["plan_files"] = list(out["plan_files"])
    if out.get("draw_kit") is True:
        checkpoint["draw_kit"] = True
    return checkpoint


# ── a start whose answer was lost (review 2026-11-30, #5) ───────────────────
# POST /v1/sessions went out and no answer came back (a read timeout, a dropped
# connection, a gateway error). The provider may have opened the session, which
# runs and spends. Before, the job failed with no session, the owner read that
# nothing started, and a retry opened a second paid session. Now the job
# stays RUNNING as «بدء غير مؤكد» (phase START_UNCONFIRMED) while it is looked
# for by its job id; reconcile() attaches it when found, and closes the job
# with DESIGNER_START_UNCONFIRMED once it has stayed unfound for STALE_START_S.
UNCONFIRMED_START = "unconfirmed"
FIND_MARGIN = timedelta(minutes=10)     # a session is created after its job row


def _unconfirmed_start(job_id, client, began, exc):
    since = (began - FIND_MARGIN).strftime("%Y-%m-%dT%H:%M:%S")
    try:
        found = find_session(job_id, client, since)
    except D.DesignerError:
        found = None
    if found:
        checkpoint = {"kind": KIND, "session_id": found}
        if exc.plan_files:
            checkpoint["plan_files"] = list(exc.plan_files)
        _warn("designer_start_answer_lost", request_id=job_id, found=True)
        return checkpoint
    if exc.answered:
        # A reply that is not a session, and no session holds the job: as before.
        D.discard_files(exc.plan_files, client)
        _log("designer_start_failed", request_id=job_id, error_code=exc.code)
        refusal = _refuse("DESIGNER_START_FAILED")
        # FB-02 round 4 (independent review): a 2xx came back, so a session the
        # listing did not show may still run and spend: the start keeps its hold.
        refusal.may_have_run = True
        raise refusal
    _warn("designer_start_answer_lost", request_id=job_id, found=False)
    return {"kind": KIND, "session_id": None, "start": UNCONFIRMED_START, "plan_files": list(exc.plan_files)}


def unconfirmed(row):
    checkpoint = row.get("checkpoint") if isinstance(row, dict) else None
    return isinstance(checkpoint, dict) and checkpoint.get("start") == UNCONFIRMED_START \
        and (not checkpoint.get("session_id") or bool(checkpoint.get("handoff_started_at")))


# ── polling ──────────────────────────────────────────────────────────────────
_LOCKS: dict = {}
_LAST: dict = {}
_MISSING: dict = {}           # job id -> status reads in a row that found no session
MISSING_POLLS = 4             # about a minute of polls (audit DP-05)
_UNLISTED: dict = {}          # job id -> reads in a row of a session idle at its cap, its stop not listed
_GUARD = threading.Lock()


def _lock(job_id):
    with _GUARD:
        return _LOCKS.setdefault(job_id, threading.Lock())


# Said in the design's own assumptions, which the review shows beside it, when
# the session ended before the independent grader confirmed the design.
UNCONFIRMED = {
    "brief_review": "لم نتأكد من مطابقة كل تفاصيل وصفك للمخطط. قارن طلبك الأصلي بالغرف والمقاسات والتفاصيل الخاصة قبل الاعتماد. يمكنك تعديل المسودة أولًا.",
    "brief_changed": "تغيّر التصميم أو الوصف بعد المراجعة، فلم نتأكد من مطابقة هذه النسخة لوصفك. قارنها بطلبك الأصلي قبل الاعتماد.",
    "budget": "توقف المصمم عند حد تكلفة الجلسة قبل أن يكمل المقيّم المستقل مراجعته. "
              "التصميم محفوظ كما كتبه؛ راجعه مع تقرير المصمم ونتائج فحص ACS قبل الاعتماد.",
    "rejected": "لم يعتمد المقيّم المستقل التصميم كاملًا. التصميم محفوظ كما كتبه؛ "
                "راجعه مع تقرير المصمم ونتائج فحص ACS قبل الاعتماد.",
    "stopped": "توقفت جلسة المصمم قبل أن يكمل المقيّم المستقل مراجعته. التصميم محفوظ كما كتبه؛ "
               "راجعه مع تقرير المصمم ونتائج فحص ACS قبل الاعتماد.",
    # Live 2026-11-30: the run stopped mid-way for a reason on ACS's side (the AI
    # provider's account); never the owner's brief. The team is alerted.
    "provider": "توقفت جلسة المصمم لسبب تشغيلي من جهتنا قبل أن يكمل المقيّم المستقل مراجعته، وقد أُبلغ فريق ACS. "
                "التصميم محفوظ كما كتبه؛ راجعه مع تقرير المصمم ونتائج فحص ACS قبل الاعتماد.",
    # Review 2026-11-30 (#10): the grader's own "max_iterations_reached" ends a run
    # whose last iteration it did not accept; the design is saved, never as confirmed.
    "max_iterations": "استنفد المصمم جولات المراجعة المسموحة قبل أن يعتمد المقيّم المستقل التصميم كاملًا. "
                      "التصميم محفوظ كما كتبه في آخر جولة؛ راجعه مع تقرير المصمم ونتائج فحص ACS قبل الاعتماد.",
    # A design saved later from its kept file (recoverable) whose run's end was not
    # recorded: never shown as confirmed.
    "unknown": "حُفظ هذا التصميم من ملف المصمم المحفوظ بعد أن تعذّر حفظه عند انتهاء جلسته، ولم تُسجَّل نتيجة المقيّم "
               "المستقل له. التصميم محفوظ كما كتبه؛ راجعه مع تقرير المصمم ونتائج فحص ACS قبل الاعتماد.",
}
# What a run's end said of the grader, kept on a job whose save was refused
# (checkpoint[RUN_END]): a key of UNCONFIRMED, or CONFIRMED_END.
RUN_END, CONFIRMED_END = "grader_end", "confirmed"

# The grader's results that end a run with a design to import: "satisfied" is the
# grader's confirmation; "max_iterations_reached" is not (UNCONFIRMED["max_iterations"]).
CONFIRMED = "satisfied"
OUT_OF_ITERATIONS = "max_iterations_reached"

# ── the grader's verdict at approval (review 2026-12-01 #2) ─────────────────
# Five designs were approved though the independent grader stopped at its budget
# or rejected them: the warning was a line of the assumptions, and approval read
# nothing. The verdict is now kept in the design (meta.acs_grader) and approval
# requires the owner's explicit acknowledgement (acs_plan_commands): after a
# rejection «أعتمد رغم رفض المراجع الآلي», with the reasons listed; after a run that
# stopped first «لم يكتمل التحقق الآلي». Nothing is run again and nothing is paid.
GRADER_KEY = "acs_grader"
GRADER_REJECTED, GRADER_UNFINISHED = "rejected", "unfinished"
REJECTED_WHY = ("rejected", "max_iterations")
ACK_REJECTED = "أعتمد رغم رفض المراجع الآلي"
ACK_UNFINISHED = "لم يكتمل التحقق الآلي"
# The rubric's criteria (acs_agent_designer.RUBRIC), named for the owner.
RUBRIC_AR = {1: "الملفات المسلّمة ناقصة أو لا تُفتح", 2: "برنامج المشروع لا يذكر كل ما في الوصف",
             3: "المبنى لا يطابق البرنامج (الأدوار أو الفراغات أو المقاسات أو الارتدادات)",
             4: "فحوص ACS فيها ملاحظات تمنع الاعتماد", 5: "الحركة: غرفة بلا باب أو لا تصل من المدخل، أو الدرج غير متطابق بين الأدوار",
             6: "غرفة سكن بلا نافذة على جدار خارجي", 7: "المخططات لا تطابق النموذج أو ينقصها عنصر",
             8: "النص العربي في المخططات مقلوب أو منفصل الحروف", 9: "لا يوجد مقطع رأسي من النموذج",
             10: "المجسّم لا يطابق النموذج", 11: "التقرير لا يطابق النموذج أو ينقصه بند",
             12: "تقسيم المسكن: المجلس ودورة مياه الضيوف ليسا عند مدخله، أو غرفة نوم في طريق الضيوف",
             13: "أبعاد المبنى لم تُحسب بالطريقة الثابتة (العرض القابل للبناء كاملًا، والعمق من الارتداد "
                 "الأمامي حتى الحوش المطلوب)، أو لم يذكر التقرير أبعاده وسببها",
             14: "في المبنى مساحة لا تغطيها أي غرفة، أو فناء أو منور غير مسمّى في النموذج",
             15: "التصميم لا يطابق مخططك المرفوع (الأرض أو الغرف أو مقاساتها أو الأبواب والنوافذ أو عناصر الموقع)"}
_FAILED_LINE = re.compile(r"fail|not met|not satisfied|missing|does not|doesn't|❌|✗", re.I)
_CRITERION = re.compile(r"(?:criteri(?:on|a)\s*#?\s*|#\s*|^[\s\-*•]*\(?)(1[0-5]|[1-9])\s*[.):\-–]", re.I)


def grader_reasons(outcomes):
    """The rubric criteria the grader's last explanation marks failed, in Arabic."""
    explanation = ""
    for outcome in reversed([o for o in outcomes or () if isinstance(o, dict)]):
        if isinstance(outcome.get("explanation"), str) and outcome["explanation"].strip():
            explanation = outcome["explanation"]
            break
    found = []
    for line in explanation.splitlines():
        if not _FAILED_LINE.search(line):
            continue
        match = _CRITERION.search(line[:80])
        number = int(match.group(1)) if match else None
        if number in RUBRIC_AR and number not in found:
            found.append(number)
    return [RUBRIC_AR[n] for n in found[:6]]


def grader_verdict(why, outcomes=()):
    """meta.acs_grader for a design the grader did not confirm (``why`` a key of UNCONFIRMED)."""
    if why not in UNCONFIRMED:
        return None
    rejected = why in REJECTED_WHY
    return {"verdict": GRADER_REJECTED if rejected else GRADER_UNFINISHED, "why": why,
            "reasons": (grader_reasons(outcomes) if rejected else []) or [UNCONFIRMED[why]]}


def grader_state(model):
    """{verdict, why, reasons} of a design the independent grader did not accept, or
    None. A design saved before the stamp is read from the line its assumptions open with."""
    meta = model.get("meta") if isinstance(model, dict) and isinstance(model.get("meta"), dict) else {}
    stamp = meta.get(GRADER_KEY)
    if isinstance(stamp, dict) and stamp.get("verdict") in (GRADER_REJECTED, GRADER_UNFINISHED):
        reasons = [r[:300] for r in stamp.get("reasons") or [] if isinstance(r, str) and r.strip()][:6]
        why = stamp.get("why") if stamp.get("why") in UNCONFIRMED else None
        return {"verdict": stamp["verdict"], "why": why,
                "reasons": reasons or ([UNCONFIRMED[why]] if why else [])}
    assumptions = meta.get("assumptions") if isinstance(meta.get("assumptions"), list) else []
    for text in assumptions[:8]:
        for why, said in UNCONFIRMED.items():
            if text == said:
                return grader_verdict(why)
    return None


def brief_review_pending(model, requirements, brief):
    """Check the final layout, not a judgement on an earlier correction.

    A text run can finish without a second reading (including recovery from
    a saved answer). Keep the drawing as an unconfirmed
    draft. Never replace a stronger, independent refusal.
    """
    import acs_brief_check as BC
    import acs_brief_judge as JUDGE
    if grader_state(model) is not None:
        return False
    reading = JUDGE.view(model)
    if (not reading or reading["stale"] or any(d["state"] != "met" for d in reading["demands"])
            or BC.not_done(requirements, model, brief)):
        return True
    # Each accepted demand quotes the owner's own words (JUDGE.result).
    # A review of just the land can say "met" while omitting a whole room.
    # Be conservative: uncovered words ask the owner, never roll back the
    # design, change the brief, select an example or spend another call.
    original = " ".join(BC.plain(brief).split())
    rest = list(original)
    quotes = [" ".join(BC.plain(d["words"]).split()) for d in reading["demands"]]
    for words in sorted(quotes, key=len, reverse=True):
        # Prefer an unused occurrence before handling overlapping quotes.
        pos = "".join(rest).find(words)
        if pos < 0:
            pos = original.find(words)
        if pos >= 0:
            rest[pos:pos + len(words)] = " " * len(words)
    filler = {"اريد", "ابغي", "ابي", "لي", "صمم", "تصميم", "من", "فضلك", "علي", "مع", "في", "فيها", "فيه", "و",
              "please", "design", "a", "an", "the", "on", "and", "with"}
    return any(word not in filler for word in re.findall(r"\w+", "".join(rest)))


def carry_grader(before, candidate):
    """A chat edit keeps the grader's verdict: an edited design is still one it did not accept."""
    state = grader_state(before)
    meta = candidate.get("meta") if isinstance(candidate.get("meta"), dict) else None
    if meta is not None:
        meta.pop(GRADER_KEY, None)
    if state is not None:
        candidate.setdefault("meta", {})
        if isinstance(candidate["meta"], dict):
            candidate["meta"][GRADER_KEY] = state
    # A changed model may never supply or discard the review of the last version.
    from acs_brief_judge import KEY, of
    reviewed = of(before)
    if reviewed and "match" in reviewed:
        import copy
        candidate.setdefault("meta", {})[KEY] = copy.deepcopy(reviewed)
    return candidate


def approval_verdict(model, brief="", rows=()):
    """What he must acknowledge to approve this version: the grader's verdict, or that its match
    with his whole description was not proved (acs_brief_judge.match_open), or None. A doubt
    is told and asked once; it never closes approval for good. The one owner of this answer."""
    from acs_brief_judge import match_open
    state, still = grader_state(model), match_open(model, brief, rows)
    if still and (state is None or state["why"] in ("brief_review", "brief_changed")):
        return grader_verdict("brief_changed" if still == "changed" else "brief_review")
    return state


def grader_acknowledged(model, command, brief="", rows=()):
    """Refuse approval of a design the grader did not accept, or whose match with his description
    is not proved, without the owner's explicit acknowledgement of exactly that; returns the
    verdict acknowledged."""
    state = approval_verdict(model, brief, rows)
    if state is None:
        return None
    if state["verdict"] == GRADER_REJECTED:
        if command.get("acknowledge_grader_rejected") is not True:
            raise PlanError("GRADER_REJECTION_ACKNOWLEDGEMENT_REQUIRED",
                            "رفض المراجع الآلي المستقل هذا التصميم: " + "؛ ".join(state["reasons"])
                            + ". لا يُعتمد إلا بإقرارك «" + ACK_REJECTED + "».")
    elif command.get("acknowledge_grader_unfinished") is not True:
        raise PlanError("GRADER_UNFINISHED_ACKNOWLEDGEMENT_REQUIRED",
                        state["reasons"][0] + " أقرّ بأنه «" + ACK_UNFINISHED + "» قبل الاعتماد.")
    return state["verdict"]


def _unconfirmed(status, reason=None):
    """Why the grader did not confirm the design (a key of UNCONFIRMED). ``reason``:
    the session's own stop reason when it was read (D.idle_reason); without it,
    a cost at its cap is read as the cap."""
    spent, budget = status.get("cost_cents") or 0, status.get("budget_cents") or 0
    if reason == D.BUDGET_REACHED or (reason is None and budget and spent >= budget - 25):
        return "budget"
    results = [o.get("result") for o in status.get("outcomes") or []]
    return "rejected" if results and results[-1] == "failed" else "stopped"


# Live QA 2026-11-29 (E-6): the progress card said «مقيّم مستقل يراجع التصميم»
# from second 8 of a run whose grader never finished. A session holds its
# outcome's evaluation from the start, its result "pending" or "running" while
# the agent works and "evaluating" only while the grader scores an iteration
# (Managed Agents outcomes); the review phase is shown for that alone.
GRADING = "evaluating"


def _phase(status):
    results = [o.get("result") for o in status.get("outcomes") or []]
    return "REVIEW" if results and results[-1] == GRADING else "LAYOUT"


# Launch test 2026-12-02: one phase line ran for 34 minutes with nothing else to
# read. The grader's rounds are in the session's outcome evaluations: how many it
# has finished, and whether its last sent the design back to be improved. They
# travel with the job's progress once the grader has begun (before that, the
# phase line says all there is).
GRADED = frozenset({CONFIRMED, OUT_OF_ITERATIONS, "needs_revision", "failed"})


def _rounds(status):
    results = [o.get("result") for o in status.get("outcomes") or []]
    graded = [r for r in results if r in GRADED]
    if not graded and GRADING not in results:
        return {}
    return {"reviews": len(graded), "revising": bool(graded) and graded[-1] == "needs_revision"
            and results[-1] != GRADING, "rounds": D.MAX_ITERATIONS}


def _finished(status):
    """('import' | 'fail' | None) for a session status."""
    if status.get("status") == "terminated":
        return "fail"
    if status.get("status") != "idle":
        return None
    results = [o.get("result") for o in status.get("outcomes") or []]
    last = results[-1] if results else None
    return "import" if last in (CONFIRMED, OUT_OF_ITERATIONS) else "fail"


def _out_of_iterations(status):
    """True when the grader ended the run out of iterations, not satisfied."""
    results = [o.get("result") for o in status.get("outcomes") or []]
    return bool(results) and results[-1] == OUT_OF_ITERATIONS


def _patch(store, project_id, job_id, payload):
    from acs_workspace_http import _job_query
    store._request("PATCH", _job_query(project_id, job_id), payload)


# Audit 2026-11-29 (DP-01): a start whose session id was never saved (the
# checkpoint PATCH failed, or the reply could not be read) stayed RUNNING with no
# session; polls never advanced it and every new design answered «يوجد تصميم
# جارٍ» for good, while the session it opened could still spend up to its cap.
STALE_START_S = 300            # a start with no session id after 5 minutes
STALE_RUN_S = 3 * 3600         # a run whose session cannot be read after 3 hours


def _stale_age_s(row, now=None):
    """Seconds since a run's 3-hour stale clock started: its start, or the end
    of its wait for the day's limit (progress.spend_wait_until, FB-02 round 4),
    whichever is later. Negative while a design waits: never stale then."""
    age = _age_s(row, now)
    progress = row.get("progress") if isinstance(row.get("progress"), dict) else {}
    until = SPEND.instant(progress.get("spend_wait_until"))
    if age is None or until is None:
        return age
    return min(age, ((now or datetime.now(timezone.utc)) - until).total_seconds())


def _age_s(row, now=None):
    started = _started(row)
    if started is None:
        return None
    return ((now or datetime.now(timezone.utc)) - started).total_seconds()


def find_session(job_id, client=None, since=None):
    """The session a start opened for ``job_id``, found by its metadata among
    the sessions created at or after ``since`` (naive UTC ISO-8601). Raises
    DesignerError when the list cannot be read to its end."""
    client = client or D.Client()
    for s in D.pilot_sessions(client, D.PRODUCT_TAG, since):
        sid = s.get("id")
        if (s.get("metadata") or {}).get("job") == job_id and isinstance(sid, str) and D.SESSION_ID.match(sid):
            return sid
    return None


def reconcile(store, project_id, row, client=None, now=None):
    """A RUNNING designer job that lost its session: attach the session it opened,
    or close it. Cheap (no call) unless the job is 5 minutes old without a session.
    Returns the row as it now stands."""
    if row.get("state") != "RUNNING" or not is_designer(row):
        return row
    age = _age_s(row, now)
    if age is None:
        return row
    checkpoint = row.get("checkpoint") if isinstance(row.get("checkpoint"), dict) else {}
    lost = unconfirmed(row)
    if not lost and (checkpoint.get("session_id") or age <= STALE_START_S):
        return row
    if lost:
        handoff = SPEND.instant(checkpoint.get("handoff_started_at"))
        if handoff is not None:
            # The first provider may already have used the original five
            # minutes. The backup has its own discovery window, and remains
            # reserved while the local thread is actually opening it.
            import acs_openai_design as OD
            if OD.running(row["id"]):
                return row
            age = min(age, ((now or datetime.now(timezone.utc)) - handoff).total_seconds())
        # Looked for at most once per POLL_EVERY_S while young (a poll every few seconds).
        moment = time.monotonic()
        key = "find:" + str(row["id"])
        if age <= STALE_START_S and moment - _LAST.get(key, -1e9) < POLL_EVERY_S:
            return row
        _LAST[key] = moment
    try:
        found = find_session(row["id"], client, _find_since(row))
    except D.DesignerError:
        if age <= STALE_RUN_S:
            return row                         # the provider will answer later
        found = None
    if found:                                  # the paid run is kept and followed
        checkpoint = {k: v for k, v in checkpoint.items() if k not in ("start", "handoff_started_at")}
        checkpoint["session_id"] = found
        update = {"checkpoint": checkpoint}
        if lost:
            update["phase"] = "LAYOUT"
        _patch(store, project_id, row["id"], update)
        return dict(row, **update)
    if age <= STALE_START_S:
        return row                             # an unconfirmed start is looked for again
    return _fail(store, project_id, row, "DESIGNER_START_UNCONFIRMED" if lost else "DESIGNER_START_FAILED")


def _find_since(row):
    started = _started(row)
    return None if started is None else (started - FIND_MARGIN).strftime("%Y-%m-%dT%H:%M:%S")


def _started(row):
    value = row.get("created_at")
    if not isinstance(value, str):
        return None
    try:
        started = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return started if started.tzinfo else started.replace(tzinfo=timezone.utc)


def _building(session_id, project_id, client):
    files = D.outputs(session_id, client, tag=D.PRODUCT_TAG, project_id=project_id)
    found = [f for f in files if f.get("filename") == "building.json"]
    if not found:
        raise _refuse("DESIGNER_OUTPUT_MISSING")
    # The newest, as D.outputs lists oldest first (audit DP-11); refused on its listed
    # size before it is downloaded into memory (audit DP-07).
    newest = found[-1]
    if type(newest.get("size_bytes")) is int and newest["size_bytes"] > BUILDING_RAW_MAX_BYTES:
        raise _refuse(TOO_LARGE)
    _, raw = D.download(session_id, newest["file_id"], client, tag=D.PRODUCT_TAG, project_id=project_id)
    return parsed_building(raw, _program_bytes(session_id, project_id, client, files))


# program.json is where the designer writes the building type (acs_agent_designer:
# «Understand: write program.json - building type, …»); building.json has no type
# field. Read only for that type, bounded; never fails an import.
PROGRAM_RAW_MAX_BYTES = 512 * 1024
_PROGRAM_TYPE_KEYS = ("building_type", "type", "buildingType", "building_use", "use", "typology")


def _program_bytes(session_id, project_id, client, files):
    """The run's newest program.json, or None when it is missing, too large or unreadable."""
    try:
        found = [f for f in files if f.get("filename") == "program.json"]
        if not found or (type(found[-1].get("size_bytes")) is int and found[-1]["size_bytes"] > PROGRAM_RAW_MAX_BYTES):
            return None
        _, raw = D.download(session_id, found[-1]["file_id"], client, tag=D.PRODUCT_TAG, project_id=project_id)
        return raw if isinstance(raw, (bytes, bytearray)) and len(raw) <= PROGRAM_RAW_MAX_BYTES else None
    except Exception:
        return None


def program_type(raw):
    """The building type program.json states, as written («عيادة أسنان», "clinic",
    {"value": "مستوصف", "basis": "stated"}), or None. Its top level and one level
    under "building", "project" or "program"."""
    try:
        program = json.loads(bytes(raw).decode("utf-8")) if raw is not None and len(raw) <= PROGRAM_RAW_MAX_BYTES else None
    except (UnicodeDecodeError, ValueError, RecursionError, TypeError):
        return None
    if not isinstance(program, dict):
        return None
    places = [program] + [program[k] for k in ("building", "project", "program") if isinstance(program.get(k), dict)]
    for place in places:
        for key in _PROGRAM_TYPE_KEYS:
            value = place.get(key)
            if isinstance(value, dict):
                value = next((value[k] for k in ("value", "id", "type", "name", "en", "ar")
                              if isinstance(value.get(k), str) and value[k].strip()), None)
            if isinstance(value, str) and value.strip():
                return value.strip()[:200]
    return None


def parsed_building(raw, program=None):
    """building.json's bytes as the review's model: read, checked and normalised
    (acs_agent_designer.normalise_building), the same for a run's import and a
    re-import of its stored file. ``program``: the run's program.json bytes, whose
    type counts when building.json names none (FB-01 re-review)."""
    if len(raw) > BUILDING_RAW_MAX_BYTES:
        raise _refuse(TOO_LARGE)
    try:
        building = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
        raise _refuse("DESIGNER_OUTPUT_INVALID") from None
    if not isinstance(building, dict) or not isinstance(building.get("floors"), dict):
        raise _refuse("DESIGNER_OUTPUT_INVALID")
    building = D.normalise_building(building)
    _without_authority(building)
    import acs_type_scopes as TS
    if TS.plan_closed(building, program_type(program)) is not None:
        # Its own type before its size (FB-01, S1): a hospital too large to save is
        # still a hospital, so its files are withheld like any other (files_withheld).
        # Its type is building.json's, else program.json's, else its clinical rooms'.
        raise PlanError(CLOSED_TYPE, TS.design_job_message())
    if compact_bytes(building) > _max_bytes():
        raise _refuse(TOO_LARGE)            # what the review would refuse, said before it runs
    return building


def _without_authority(building):
    """Audit DP-02, «same checks for every path»: no design states its own review,
    approval or plan-file receipt; ACS sets those itself. The quick generator's
    reply that carries one is refused (acs_plan_bridge._reject_provider_authority_changes);
    a designer run is paid work told to leave them out, so a stray key is dropped,
    logged, and the design is reviewed like any other."""
    from acs_plan_bridge import _SERVER_DERIVED_BUILDING_FIELDS
    dropped = sorted(key for key in _SERVER_DERIVED_BUILDING_FIELDS if key in building)
    for key in dropped:
        del building[key]
    meta = building.get("meta")
    if isinstance(meta, dict) and "acs_plan_source" in meta:
        del meta["acs_plan_source"]
        dropped.append("meta.acs_plan_source")
    from acs_door_junction import VERSION_KEY
    if isinstance(meta, dict) and VERSION_KEY in meta:
        del meta[VERSION_KEY]
        dropped.append("meta." + VERSION_KEY)
    from acs_spatial_review import VERSION_KEY as SPATIAL_VERSION
    if isinstance(meta, dict) and SPATIAL_VERSION in meta:
        del meta[SPATIAL_VERSION]
        dropped.append("meta." + SPATIAL_VERSION)
    if isinstance(meta, dict) and "repairs" in meta:
        del meta["repairs"]             # FB-35: only ACS writes what it repaired (acs_self_heal)
        dropped.append("meta.repairs")
    from acs_brief_check import JUDGED_KEY
    if isinstance(meta, dict) and JUDGED_KEY in meta:
        del meta[JUDGED_KEY]            # only ACS writes how the description was read (acs_brief_judge)
        dropped.append("meta." + JUDGED_KEY)
    if dropped:
        _warn("designer_authority_dropped", error_code=",".join(dropped)[:80])
    return building


def _max_bytes():
    from acs_plan_review import MAX_BYTES
    return MAX_BYTES


def compact_bytes(building):
    """The model's size as the review and the store count it: compact UTF-8 JSON,
    without the indentation the agent may have written."""
    try:
        return len(json.dumps(building, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8"))
    except (TypeError, ValueError, OverflowError, RecursionError):
        raise _refuse("DESIGNER_OUTPUT_INVALID") from None


def _chosen_type(command, building):
    """The building type the owner chose with this design, for its admission: {} when he chose none.
    A plan that names no type of its own takes his choice as its type. The admission used to read
    the type from his words again: offices he asked for and chose, for a company that runs dental
    clinics, were designed, paid for, and refused as a clinic (27 December 2026)."""
    import acs_type_scopes as TS
    chosen = command.get("building_type")
    if chosen is None:
        return {}
    meta = building.setdefault("meta", {}) if isinstance(building, dict) else None
    if isinstance(meta, dict) and TS.plan_type(building) is None:
        meta["type"] = chosen
    return {"building_type": chosen}


def _brief_review_mode(row, command, judge=None):
    """Use the original job's review path on both admission and re-import.

    Uploaded drawings have their own checks. A text judgement requires its
    evidence. Only an identified managed session may use the independently
    measured description when no per-room judgement is available.
    """
    if command.get("source_id") is not None:
        return False
    if by_text(row) or judge is not None:
        return True
    if not command.get("require_match"):
        return False
    session = row["checkpoint"].get("session_id") if is_designer(row) else None
    if command["require_match"] is True and isinstance(session, str) and session.strip():
        return "managed"
    return True


def admit(store, project_id, actor_id, row, building, correct=None, judge=None):
    """Save the design as a revision on the head the owner started from. ``judge``: the AI's
    own reading of the description against it, and ``correct``: one paid correction of what
    then blocks it or is missing (acs_workspace_service.judge_gate, correction_gate)."""
    import acs_workspace_service as SERVICE
    command = row.get("resume_command") or {}
    ws = SERVICE.workspace(store, project_id, actor_id)
    if ws.head != row.get("expected_head"):
        saved = SERVICE.saved_by(ws, row["id"])
        if saved:
            return saved       # saved by an earlier poll that could not mark the job
        raise PlanError("STALE_REVISION", "تغيّرت النسخة الحالية أثناء التصميم؛ لم تُحفظ نسخة فوقها.")
    # The client's stated plot and floors (#1) and every number of his brief ACS
    # reads are the design's requirements; none is taken from the design (#1, 2026-12-01).
    stated = command.get("requirements") if isinstance(command.get("requirements"), list) else []
    brief = command.get("brief") or ""
    admitted = {"brief": brief, "requirements": D.requirements_for(building, stated, brief, command.get("typed_lines")),
                "expected_head": row.get("expected_head"), **_chosen_type(command, building)}
    # The design's own type is the last check, whatever the brief or the upload said
    # (FB-01, B1): one of a type closed during the trial is not saved; the job fails
    # with TRIAL_TYPE_CLOSED and its files are not served (files_withheld).
    import acs_type_scopes as TS
    TS.refuse_closed_plan(building, brief, command.get("building_type"), read_from_file=False)
    # A stated room size the designer could not fit, with the largest clear size
    # that fits and why, rides on the owner's row as «مقاس مقترح» (owner 2026-12-01).
    import acs_room_dimensions as RD
    RD.proposals(building, admitted["requirements"])
    building = _stair_doors(building, admitted, ws)
    # A fresh paid description is reviewed under today's opening rules. Do
    # not opt an owner drawing or an older revision into a new review on read.
    if command.get("source_id") is None:
        from acs_door_junction import start_review
        building = start_review(building)
    # FB-35 (D1-63): the same free repairs and full review as a quick generation
    # (review_gate); a design that still blocks is saved as its draft with its review.
    try:
        return SERVICE._admit_generated(store, project_id, actor_id, admitted, building, ws, source_receipt=None,
                                        on_progress=None, note=NOTE + SERVICE.adoption_marker(row["id"]),
                                        fresh_defaults=False, gate={},
                                        spatial=_spatial(command),
                                        **({"correct": correct, "judge": judge,
                                            "require_brief_review": _brief_review_mode(row, command, judge)}
                                           if command.get("source_id") is None else {}))
    except PlanError as exc:
        if exc.code != "STALE_REVISION":
            raise
        # FB-23: the head moved while this design was admitted. When the move is
        # this job's own version, saved meanwhile by a poll or the finisher in
        # another process (a deploy runs two for a moment), it is this save's.
        saved = _saved_by_job(store, project_id, actor_id, row["id"])
        if saved is None:
            raise
        return saved


def _spatial(command):
    """How a design enters the spatial review: one asked for before the review was, is told."""
    import acs_workspace_service as SERVICE
    if command.get("action") != "design" or command.get("require_match") is not True:
        return None
    return SERVICE.spatial_admission(command)


def by_text(row):
    """A design written in one request by a thread of this server (acs_openai_design),
    not in a session the provider keeps."""
    return is_designer(row) and str(row["checkpoint"].get("session_id") or "").startswith("oai_")


def _saved_by_job(store, project_id, actor_id, job_id, reimported=False):
    """The revision this job saved (its note's marker), or None; with ``reimported``, also one
    imported later from what the job kept (the latest)."""
    import acs_workspace_service as SERVICE
    return SERVICE.saved_by(SERVICE.workspace(store, project_id, actor_id), job_id,
                            *((reimport_marker(job_id),) if reimported else ()))


def _stair_doors(building, admitted, ws):
    """The design with the free stair-door step a quick generation takes
    (acs_residential_generation.land_stair_doors): a stair door the designer put
    beside the flights or on the half landing slides onto the floor landing, is
    narrowed to fit it, or, when the stair has another door on the landing, is
    removed with the door across; each change is said in the design's assumptions.
    A change is kept only when the review then has one stair-door note fewer and
    nothing new; no room changes size and no locked room changes. The owner's villa
    review (2026-12-17) showed six such doors on a design, none moved, because the
    designer path skipped this step. No provider call. FB-35: the record
    (meta.repairs) is ACS's own: one the design brought is dropped first."""
    from acs_self_heal import record, reset
    building = reset(building)
    head = ws.get(ws.head) if ws.head else None
    try:
        from acs_residential_generation import land_stair_doors
        fixed, _ = land_stair_doors(building, admitted["requirements"], admitted["brief"],
                                    locked=head.locked_rooms if head is not None else ())
    except Exception:
        return building
    return record("stair_door", building, fixed)     # FB-35: each move is a row of the record


def _life_safety_notes(building, brief=""):
    """ACS checks every imported design itself (audit ENG-01): a design the agent
    graded can still lack an exit. Each exit the review stops it for (acs_type_review.
    ways_out) becomes a plain note at the head of the design's assumptions, which the
    owner reads in the review and report. A stair room too small is not written here: the
    free repairs that follow widen it and say so, and the review holds one they cannot."""
    try:
        import acs_type_review as TR
        notes = ["تنبيه سلامة: " + f["message"] for f in TR.ways_out(building, brief)[0]
                 if f["code"] != "STAIR_ROOM_SHORT"]
    except Exception:
        return
    meta = building.get("meta") if isinstance(building.get("meta"), dict) else None
    if notes and meta is not None:
        prior = meta.get("assumptions") if isinstance(meta.get("assumptions"), list) else []
        meta["assumptions"] = list(dict.fromkeys(notes)) + prior


# ── what ACS itself finds in the delivered files (live QA 2026-11-29) ───────
# E-6: the warehouse's report.md described an earlier iteration (one stair,
# rooms that no longer exist, other sizes) and the reason was buried in the
# assumptions. E-7: its plans.pdf drew Arabic reversed. E-12: no design held a
# section. At import ACS reads report.md and plans.pdf itself, against the
# building it saves, and says what it found plainly: in the workspace when the
# design is saved, above its files, and at the top of the report the owner
# downloads. The building and its assumptions are not changed by it.
REPORT_MAX_BYTES = 512 * 1024
PDF_REVIEW_MAX_BYTES = 25 * 1024 * 1024
REVIEW_MISMATCHES = 12
CHECKS_MAX_BYTES = 512 * 1024


def _basename(name):
    return name.rsplit("/", 1)[-1].lower() if isinstance(name, str) else ""


def review_deliverables(session_id, project_id, building, client):
    """{"report": {"present", "mismatches"} | None, "drawings": {...} | None,
    "section": bool | None}; None where the file could not be read. "section" is
    None, with "pdf_unread": True, when no section image was delivered and the
    plans.pdf that was could not be read (review 57): unknown, not absent. Never
    raises: a design is saved whatever its files hold."""
    out = {"report": None, "drawings": None, "section": None}
    try:
        listed = D.outputs(session_id, client, tag=D.PRODUCT_TAG, project_id=project_id, deliverables=True)
    except Exception as exc:
        _log("designer_review_unavailable", exc, request_id=session_id)
        return out
    latest = {}
    for f in listed:
        latest[_basename(f.get("filename"))] = f          # a file written again: the last one
    section = any(n.startswith("section") and n.endswith(".png") for n in latest)

    def read(name, limit):
        f = latest.get(name)
        if f is None:
            return None
        if type(f.get("size_bytes")) is int and f["size_bytes"] > limit:
            raise ValueError("too large to review")
        _, raw = D.download(session_id, f["file_id"], client, tag=D.PRODUCT_TAG, project_id=project_id)
        if len(raw) > limit:
            raise ValueError("too large to review")
        return raw
    return audit_files(building, read, section, session_id)


def audit_files(building, read, section, session_id):
    """Review the same files regardless of which designer supplied the model."""
    import acs_drawing_text as TEXT
    import acs_report_facts as FACTS
    out = {"report": None, "drawings": None, "section": None}
    try:
        raw = read("report.md", REPORT_MAX_BYTES)
        found = FACTS.mismatches(raw.decode("utf-8", "replace"), building) if raw is not None else []
        out["report"] = {"present": raw is not None, "mismatches": found[:REVIEW_MISMATCHES]}
    except Exception as exc:
        _log("designer_report_review_failed", exc, request_id=session_id)
    try:
        raw = read("plans.pdf", PDF_REVIEW_MAX_BYTES)
        if raw is not None:
            text = TEXT.pdf_report(raw)
            names = [r["name"] for level in FACTS.facts(building)["levels"] for r in level["rooms"]
                     if TEXT.has_arabic(r["name"])]
            out["drawings"] = {"arabic_words": text["arabic_words"], "problems": len(text["problems"]),
                               "missing": text["missing"], "arabic_names": bool(names),
                               "examples": list(dict.fromkeys(TEXT.example(p["word"], names)
                                                              for p in text["problems"]))[:3]}
            section = section or any("مقطع" in FACTS.plain(w) for w in text["words"])
    except Exception as exc:
        _log("designer_drawing_review_failed", exc, request_id=session_id)
        out["pdf_unread"] = True
        section = section or None     # the PDF may hold the section: not known, not absent
    out["section"] = section
    # The «الفحوص» section of the report the owner downloads (audit ENG-08).
    try:
        out["checks"] = FACTS.checks_summary(read("checks.json", CHECKS_MAX_BYTES))
    except Exception as exc:
        _log("designer_checks_review_failed", exc, request_id=session_id)
        out["checks"] = {"present": True, "unread": True}
    return out


def _places(n):
    """«n places» with the Arabic counted noun's agreement."""
    if n == 1:
        return "موضع واحد"
    if n == 2:
        return "موضعين"
    return ("%d مواضع" if n <= 10 else "%d موضعًا") % n


def review_notes(review):
    """What the owner must know of the delivered files, in plain Arabic."""
    import acs_report_facts as FACTS
    notes = []
    report = review.get("report") if isinstance(review, dict) else None
    if isinstance(report, dict) and not report.get("present"):
        notes.append("لم يسلّم المصمم تقرير التصميم.")
    elif isinstance(report, dict) and report.get("mismatches"):
        found = report["mismatches"]
        notes.append("تقرير المصمم لا يطابق التصميم المحفوظ في %s، مثل: %s المرجع هو التصميم المحفوظ، لا التقرير."
                     % (_places(len(found)), FACTS.describe(found[0])))
    drawings = review.get("drawings") if isinstance(review, dict) else None
    if isinstance(drawings, dict):
        if drawings.get("problems"):
            examples = "، ".join("«%s»" % e for e in drawings.get("examples") or [])
            notes.append("في ملف المخططات PDF أسماء عربية مقلوبة أو حروفها منفصلة%s، فلا تعتمد على قراءتها منه؛ "
                         "الأسماء الصحيحة في المخطط المحفوظ." % ((" مثل " + examples) if examples else ""))
        if drawings.get("missing"):
            notes.append("في ملف المخططات PDF حروف لا تظهر (مربعات فارغة).")
        if drawings.get("arabic_names") and not drawings.get("arabic_words") and not drawings.get("problems"):
            notes.append("تعذّر على ACS قراءة الأسماء العربية في ملف المخططات PDF للتحقق من اتجاهها.")
    if isinstance(review, dict) and review.get("section") is False:
        notes.append("لا يوجد مقطع رأسي للمبنى بين ملفات هذا التصميم؛ سلّم المصمم المخططات والمجسّم فقط.")
    elif isinstance(review, dict) and review.get("section") is None and review.get("pdf_unread"):
        notes.append("تعذّر على ACS فحص ملف المخططات PDF، فلم يتحقق من وجود مقطع رأسي للمبنى فيه؛ "
                     "افتح الملف للتأكد.")
    # What the drawings leave out (acs_openai_draw.draw): it stood in the checks file alone, so a
    # design without its outside pictures said nothing where the member looks (25 Dec 2026).
    checks = review.get("checks") if isinstance(review, dict) else None
    left_out = [words for check in (checks or {}).get("checks") or [] if check.get("module") == "acs_designer_draw"
                for _, words in check.get("open") or []]
    notes += left_out[:3]
    if len(left_out) > 3:
        notes.append("نواقص أخرى في الرسم عددها %d، وتفصيلها في «ملف الفحوص»." % (len(left_out) - 3))
    return notes


def notices(row):
    """Plain Arabic notes on a saved design: whether the independent grader
    finished, and what ACS found in its files. Empty for a design saved before
    ACS reviewed files, and for one with nothing to say."""
    checkpoint = row.get("checkpoint") if isinstance(row, dict) else None
    reused = checkpoint.get("reused_reading") if isinstance(checkpoint, dict) else None
    if is_designer(row) and row.get("state") == "SUCCEEDED" and isinstance(reused, dict):
        from acs_plan_sources import reused_note
        return [reused_note(reused)]      # the same file read before: that reading (review 2026-12-01 #12)
    review = checkpoint.get("review") if isinstance(checkpoint, dict) else None
    if is_designer(row) and row.get("state") == "SUCCEEDED" and checkpoint.get("files_error"):
        return ["حُفظ التصميم ويمكنك مراجعته وفتح المجسّم. ملفات التنزيل لم تجهز بعد: "
                "افتح «ملفات التصميم» فنعيد رسمها دون تكلفة."]
    if not is_designer(row) or row.get("state") != "SUCCEEDED" or not isinstance(review, dict):
        return []
    why = review.get("unconfirmed")
    return ([UNCONFIRMED[why]] if why in UNCONFIRMED else []) + review_notes(review)


REPORT_NOTICE = "تنبيه من ACS قبل قراءة هذا التقرير"


def not_done_items(row):
    """What ACS did not do from the request of designer job ``row``, in the owner's
    words (B6): the rows admit() holds the design to (D.requirements_for, from the
    same brief and stated rows), each shape drawn straight and each element not drawn
    yet, as the review page pins them (acs_workspace_service.view "not_done")."""
    import acs_brief_check as BC
    command = row.get("resume_command") if isinstance(row, dict) and is_designer(row) else None
    if not isinstance(command, dict) or not isinstance(command.get("brief"), str):
        return []
    # Room shapes stage 4: a shape ACS draws is listed only where the saved design does
    # not have it, as its review page says (saved_not_done, kept with the job).
    checkpoint = row.get("checkpoint") if isinstance(row.get("checkpoint"), dict) else {}
    review = checkpoint.get("review") if isinstance(checkpoint.get("review"), dict) else {}
    kept = review.get("not_done")
    if isinstance(kept, list) and all(isinstance(r, dict) and isinstance(r.get("label"), str)
                                      and isinstance(r.get("shown"), str) for r in kept):
        return [{"label": r["label"][:120], "shown": r["shown"][:160], **{k: True for k in ("unread", "judged") if r.get(k) is True}}
                for r in kept[:16]]
    stated = command.get("requirements") if isinstance(command.get("requirements"), list) else []
    return BC.not_done(D.requirements_for(None, stated, command["brief"]), brief=command["brief"], drawing=True)


def annotate_report(row, data):
    """report.md as the owner downloads it: ACS's notes first, then each
    difference from the saved design, then what ACS did not do from his request in
    his words (B6), then the «الفحوص» section ACS writes from checks.json (audit
    ENG-08), then «ما لم نفحصه لهذا النوع» from ACS's own review of the saved version
    (B1), then the designer's report unchanged. A design reviewed before ACS read
    checks.json, or saved before B1, gets no such section."""
    import acs_report_facts as FACTS
    notes = notices(row)
    checkpoint = row.get("checkpoint") if isinstance(row, dict) else None
    review = checkpoint.get("review") if isinstance(checkpoint, dict) else None
    saved = is_designer(row) and row.get("state") == "SUCCEEDED" and isinstance(review, dict)
    checks = review.get("checks") if saved else None
    missing = not_done_items(row)
    unchecked = FACTS.type_scope_markdown(review.get("type_scope")) if saved else ""
    if not notes and not isinstance(checks, dict) and not missing and not unchecked:
        return data
    lines = []
    if notes:
        found = ((review.get("report") or {}).get("mismatches") or []) if isinstance(review, dict) else []
        lines = ["## " + REPORT_NOTICE, ""] + ["- " + n for n in notes]
        if found:
            lines += ["", "ما يخالف فيه هذا التقرير التصميمَ المحفوظ:", ""] + ["- " + FACTS.describe(m) for m in found]
        lines += ["", "المرجع هو التصميم المحفوظ في ACS كما يظهر في صفحة المراجعة.", ""]
    if missing:
        lines += [FACTS.not_done_markdown(missing)]
    if isinstance(checks, dict):
        lines += [FACTS.checks_markdown(checks)]
    if unchecked:
        lines += [unchecked]
    lines += ["---", "", ""]
    return "\n".join(lines).encode("utf-8") + data


def saved_not_done(store, project_id, actor_id, revision_id):
    """What ACS did not do from the request in the saved version, as its review page
    pins it (acs_workspace_service.view "not_done"), kept with the job for report.md;
    None when the version cannot be read now."""
    try:
        import json
        import acs_brief_check as BC
        import acs_workspace_service as SERVICE
        revision = SERVICE.workspace(store, project_id, actor_id).get(revision_id)
        return BC.not_done(json.loads(revision.requirements_json), revision.model, revision.brief)
    except Exception:
        return None


def type_scope(store, project_id, actor_id, revision_id):
    """«ما لم نفحصه لهذا النوع» of the saved version as ACS's review gives it to
    every path (acs_plan_review "type_scope"), kept with the job for report.md;
    None when the review cannot be read now. The review fills the cache the
    owner's next open of the version reads."""
    try:
        import acs_workspace_service as SERVICE
        scope = SERVICE.cached_reviews(SERVICE.workspace(store, project_id, actor_id)).review(revision_id)["type_scope"]
    except Exception:
        return None
    return scope if isinstance(scope, dict) else None


def advance(store, project_id, actor_id, row, client=None, now=None, reread=None):
    """Bring a RUNNING designer job up to date; returns the row to report.

    ``reread()``: the job's row as the database holds it now, read once this
    call holds the job's lock (FB-23): a poll and the server's finisher each
    read the row before they take the lock, and the other may have ended the
    job meanwhile. A job no longer running is returned as it is, untouched."""
    if row.get("state") != "RUNNING" or not is_designer(row) or unconfirmed(row):
        return row
    job_id = row["id"]
    lock = _lock(job_id)
    if not lock.acquire(blocking=False):
        return row                                   # a poll or the finisher is advancing it
    try:
        moment = time.monotonic() if now is None else now
        if moment - _LAST.get(job_id, -1e9) < POLL_EVERY_S:
            return row
        _LAST[job_id] = moment
        if reread is not None:
            try:
                fresh = reread()
            except Exception:                        # noqa: BLE001 — read again at the next turn
                return row
            if not isinstance(fresh, dict):
                return row
            if fresh.get("state") != "RUNNING" or not is_designer(fresh) \
                    or not fresh["checkpoint"].get("session_id") or unconfirmed(fresh):
                return fresh                         # ended meanwhile (or not this path's): left as it is
            row = fresh
        session_id = row["checkpoint"]["session_id"]
        if by_text(row):
            # Only the originating thread may ask the service. What it already paid for is
            # finished here once that thread is gone (OD.recover); nothing is asked again.
            import acs_openai_design as OD
            from acs_workspace_http import WORKER_ID
            here = row.get("worker_id") == WORKER_ID
            # Its reply is kept and waits for the member: the finisher, which may not read it, ends
            # it hours later only, and «احفظ التصميم كنسخة» still offers it then.
            late = (_age_s(row) or 0) > (STALE_RUN_S if row["checkpoint"].get("handed") is True else OD.MAX_AGE)
            if not OD.gone(row) and not late:
                return row
            try:
                found = OD.recover(store, row)
            except PlanError as exc:
                if exc.code != "STORE_UNAVAILABLE":
                    raise
                return row                           # the store is away: asked again at the next poll
            if found is not None or not late and not OD.may_finish(store, row):
                return found or row
            return _fail(store, project_id, row, OD.last_word(job_id) or (
                "PROVIDER_OUTCOME_UNKNOWN" if here else "SERVER_RESTART"))
        try:
            status = D.status(session_id, client, tag=D.PRODUCT_TAG, project_id=project_id)
        except D.DesignerError as exc:
            if exc.status == 404:
                # Audit DP-05: one answer that found no session failed a paid run at
                # once. It must hold for MISSING_POLLS reads in a row.
                missing = _MISSING[job_id] = _MISSING.get(job_id, 0) + 1
                _warn("designer_session_missing", request_id=job_id, error_code="404x%d" % missing)
                if missing >= MISSING_POLLS:
                    # FB-23: gone at the provider (deleted, or out of this key's
                    # reach): said so, and not one of the account's designs.
                    _MISSING.pop(job_id, None)
                    return _fail(store, project_id, row, SESSION_GONE, client=client)
                return row
            age = _stale_age_s(row)
            if age is not None and age > STALE_RUN_S:
                # Unreadable for 3 hours (a rotated key, a lost account): close it
                # instead of answering «جارٍ» for good (audit DP-01).
                return _fail(store, project_id, row, "DESIGNER_FAILED", client=client)
            return row                               # transient: the next poll asks again
        _MISSING.pop(job_id, None)
        verdict = _finished(status)
        cost = status.get("cost_cents")
        cost = cost if isinstance(cost, (int, float)) and not isinstance(cost, bool) and cost >= 0 else None
        reason = None
        if verdict == "fail" and status.get("status") == "idle":
            # FB-02 round 3: idle with the work not done may be a pause at the cap.
            try:
                reason = D.idle_reason(session_id, client)
            except D.DesignerError:
                return row                           # read again at the next poll
            if reason is None and _unconfirmed(status) == "budget":
                # FB-02 round 4: idle at its cap with its stop not listed yet, it may
                # be paused there (budget_reached) and be raised. Read again, as the
                # watcher does; MISSING_POLLS reads in a row before it is ended.
                unlisted = _UNLISTED[job_id] = _UNLISTED.get(job_id, 0) + 1
                if unlisted < MISSING_POLLS:
                    return row
        _UNLISTED.pop(job_id, None)
        if reason == D.BUDGET_REACHED or verdict is None:
            # FB-02: the hold follows the run: max(held, spent so far, the margin within the cap).
            if cost is not None:
                SPEND.report(store, _hold(job_id), cost, SPEND.designer_margin_cents(), path="designer")
            seen = {}
            step = raise_paused(store, job_id, session_id, status, client, project_id, seen) \
                if reason == D.BUDGET_REACHED else None
            if step == "stopped":
                return _day_limit_end(store, project_id, row, cost, client)
            if step != "final":
                update = _running(status, waiting=step == "refused",
                                  until=seen.get("wait_until") or _waited(row))
                _patch(store, project_id, job_id, update)
                return dict(row, **update)
            # The most one design may spend: the run ends here, its design saved («budget»).
        # A run the provider stopped mid-way (its credit, usage limit, key or load:
        # live 2026-11-30) is ours, never the owner's brief: the provider's code,
        # the operator alerted (/health), and it is not the account's design of the day.
        provider = D.session_failure(session_id, client, outcomes=status.get("outcomes") or ()) \
            if verdict == "fail" else None
        if provider and not D.operator_alert(provider, "session"):
            _warn("designer_provider_stopped", request_id=job_id, error_code=provider)
        # What the job record says of the files is what the files route lists.
        listed = _deliverables(session_id, project_id, client)
        extra = dict({} if listed is None else {"files": listed}, **({"provider_failure": provider} if provider else {}))
        # Audit BR-10: what the run cost (its session's list cost, in cents) stays
        # with the job, saved or failed; the page's listing never selects it.
        extra["cost_cents"] = max(0, int(status.get("cost_cents") or 0))
        # FB-02: the session has ended; its cost is final (unknown: the hold is kept).
        _settle(store, _hold(job_id), cost)
        # The owner paid for the run: whenever it ended, a design the agent wrote is
        # saved for the owner's review, which ACS checks like any other version. Only
        # the grader's confirmation is missing, and the design itself says so.
        why = ("provider" if provider else _unconfirmed(status, reason)) if verdict == "fail" else \
            ("max_iterations" if _out_of_iterations(status) else None)
        # What the grader said goes with the files of a design that is not saved now:
        # one saved from them later (recoverable) is never shown as confirmed unless it was.
        unsaved = dict(extra, **{RUN_END: why or CONFIRMED_END})
        try:
            building = _building(session_id, project_id, client)
        except D.DesignerError as exc:
            # Audit V-01: the run ended but its files could not be listed or read
            # now (a 5xx, a page that did not finish). A later poll reads them again;
            # past the stale age the job fails with its files kept, never «جارٍ» for good.
            _warn("designer_output_unread", request_id=job_id, error_code=str(exc.code)[:80])
            age = _stale_age_s(row)
            if age is None or age <= STALE_RUN_S:
                return row
            return _fail_finished(store, project_id, row, provider or "DESIGNER_FAILED", client, unsaved)
        except PlanError as exc:
            code = str(exc.code)[:80]
            if provider and code in ("DESIGNER_OUTPUT_MISSING", "DESIGNER_OUTPUT_INVALID"):
                code = provider                  # cut short: a file missing or half written
            elif why is not None and code == "DESIGNER_OUTPUT_MISSING":
                code = "DESIGNER_BUDGET_REACHED" if why == "budget" else "DESIGNER_FAILED"
            return _fail_finished(store, project_id, row, code, client, unsaved)
        if why is not None:
            meta = building.setdefault("meta", {}) if isinstance(building.get("meta", {}), dict) else None
            if meta is not None:
                notes = meta.get("assumptions") if isinstance(meta.get("assumptions"), list) else []
                meta["assumptions"] = [UNCONFIRMED[why]] + notes
                meta[GRADER_KEY] = grader_verdict(why, status.get("outcomes"))   # read at approval (#2)
        _life_safety_notes(building, (row.get("resume_command") or {}).get("brief") or "")
        try:
            revision_id = admit(store, project_id, actor_id, row, building)
        except PlanError as exc:
            code = str(exc.code)[:80]
            if code == "FINISHER_JOB_DONE":
                raise                                # the server's finisher: ended meanwhile elsewhere
            age = _age_s(row)
            if code == "STORE_UNAVAILABLE" and (age is None or age <= STALE_RUN_S):
                # A store that did not answer: the paid design is saved by a later
                # poll, not failed for good (the run is still in its session).
                try:
                    from acs_logging import LOG
                    LOG.warn("designer_save_deferred", request_id=job_id, error_code=code)
                except Exception:
                    pass
                return row
            # A design too large for one revision says so (live 2026-11-29: a
            # hospital failed with the review's INPUT_LIMIT and no message).
            return _fail_finished(store, project_id, row, TOO_LARGE if code in SIZE_REFUSALS else code, client, unsaved)
        # Read once the design is saved (a save deferred to a later poll reads nothing).
        review = dict(review_deliverables(session_id, project_id, building, client), unconfirmed=why)
        scope = type_scope(store, project_id, actor_id, revision_id)
        if scope is not None:
            review["type_scope"] = scope         # report.md's «ما لم نفحصه لهذا النوع» (B1)
        missing = saved_not_done(store, project_id, actor_id, revision_id)
        if missing is not None:
            review["not_done"] = missing         # report.md's «ما لم ننفّذه من طلبك بعد» (B6, stage 4)
        done = {"state": "SUCCEEDED", "revision_id": revision_id, "error_code": None, "phase": "SAVING",
                "checkpoint": dict(row["checkpoint"], review=review, **extra, **purge_now(row, client),
                                   **_ended_by(store)),
                "finished_at": datetime.now(timezone.utc).isoformat()}
        _patch(store, project_id, job_id, done)
        finished = dict(row, **done)
        ended(store, finished)
        # The deliverables go to our own Storage in the background: this answer
        # is not delayed, and a copy that fails is retried when they are opened.
        mirror_later(store, project_id, finished, client)
        return finished
    finally:
        lock.release()


def _running(status, waiting=False, until=None):
    """A running design's phase and progress. ``waiting``: paused at its cap and
    refused the next step by the day's limit (the page says so: spend_wait).
    ``until``: the end of its wait (the ledger's wait_until), kept once it has
    waited: its 3-hour stale clock starts there (_stale_age_s)."""
    minutes = int((status.get("active_seconds") or 0) // 60)
    progress = {"completed": minutes, "total": 30, **_rounds(status)}
    if waiting:
        progress["spend_wait"] = True
    if isinstance(until, str) and SPEND.instant(until):
        progress["spend_wait_until"] = until
    return {"phase": _phase(status), "progress": progress}


def _waited(row):
    progress = row.get("progress") if isinstance(row.get("progress"), dict) else {}
    return progress.get("spend_wait_until")


def _day_limit_end(store, project_id, row, cost, client=None):
    """The general manager, 2026-12-15 (round 4): a design paused at its cap and
    refused its next step by the day's limit waits until the next daily reset
    plus 60 minutes. Refused again after that, the job ends here: its hold
    settles at what the session spent (nothing more is charged), and its session
    is kept, paused at its cap (never deleted)."""
    if cost is not None:
        SPEND.settle(store, _hold(row["id"]), cost, path="designer")
    _warn("designer_day_limit_end", request_id=row["id"], error_code=DAY_LIMIT)
    return _fail(store, project_id, row, DAY_LIMIT, client=client)


# ── a design's money, a step at a time (FB-02, round 3) ─────────────────────
# The general manager, 2026-12-15: a design's session cap on the provider always
# equals its hold in the money ledger. The session starts capped at its first
# hold (first_hold_cents). Paused at that cap (budget_reached), the hold grows by
# one step through the ledger's locked check (acs_spend_ledger.extend) and only
# then is the cap set to the session's spend so far plus that step, which
# resumes it. Refused, the session stays paused and spends nothing more; the job
# says so (progress.spend_wait) and the next poll, or the watcher, asks again.
# No step passes session_budget_cents, and the cap is never removed.
STEP_CENTS = 500
SET_TRIES = 3


def first_hold_cents():
    """A design's first hold in the ledger and its session's first cap:
    ACS_DESIGNER_RESERVE_CENTS, between USD 1 and the most one design may spend."""
    return max(100, min(SPEND.designer_reserve_cents(), session_budget_cents()))


def step_cents():
    """What a paused design is given at a time: ACS_DESIGNER_STEP_CENTS (USD 5
    by default), USD 1 at least."""
    try:
        value = int(os.environ.get("ACS_DESIGNER_STEP_CENTS", STEP_CENTS))
    except ValueError:
        value = STEP_CENTS
    return max(100, value)


def _spent(status):
    cost = status.get("cost_cents")
    return cost if type(cost) is int and cost >= 0 else None


def raise_paused(store, job_id, session_id, status, client=None, project_id=None, seen=None):
    """One more step for a design paused at its session cap. Returns "raised";
    "refused" (the day's limit: the session stays paused, nothing more spent);
    "stopped" (refused again after its wait for the day's limit ended: the next
    reset plus 60 minutes; the poll ends the job, FB-02 round 4); "final" (it
    has reached the most one design may spend); or "error" (the
    ledger or the provider did not answer: asked again at the next poll). A cap
    the provider refuses as not above the session's spend is set again from the
    spend read afresh, never skipped."""
    if status.get("fixed_budget"):
        return "final"
    hold = _hold(job_id)
    for attempt in range(SET_TRIES):
        spent = _spent(status)
        if spent is None or hold is None:
            return "error"
        need = min(spent + step_cents(), session_budget_cents())
        if need <= spent:
            return "final"
        granted = SPEND.extend(store, hold, spent, need, path="designer")
        if not granted.get("ok"):
            if granted.get("stop") != SPEND.REFUSED:
                return "error"
            if seen is not None:
                seen["wait_until"] = granted.get("wait_until")
            return "stopped" if SPEND.wait_over(granted) else "refused"
        try:
            D.set_budget(session_id, need, client)
            _note("designer_step_granted", request_id=job_id, held_cents=need, spent_cents=spent)
            return "raised"
        except D.DesignerError as exc:
            if exc.code != "DESIGNER_UPSTREAM_400":
                _warn("designer_step_unset", request_id=job_id, error_code=exc.code)
                return "error"
        _warn("designer_step_below_spend", request_id=job_id, held_cents=need, attempt=attempt + 1)
        try:
            status = D.status(session_id, client, tag=D.PRODUCT_TAG, project_id=project_id)
        except D.DesignerError:
            return "error"
    return "error"


# ── the server's watcher of designs no page follows (FB-02, round 3) ────────
# The owner's rule: a member need not keep the page open. About every minute the
# server reads from the database (acs_spend_ledger.designs_due: the open designer
# holds no poll has touched for WATCH_QUIET_S, with their running jobs' sessions)
# and does for each what a poll would do for its money: a running session's
# spend raises its hold, a session paused at its cap is given its next step or
# stays paused, and a session that ended settles at its cost. Saving the design
# is the member's next poll's or, with no page open, the server's finisher's
# (acs_design_finisher, FB-23). It takes the poll's own lock, so one design is
# never raised twice at once; its list lives in the database, so a restart loses
# nothing.
WATCH_EVERY_S = 60.0
WATCH_QUIET_S = 50
_WATCH = {"started_at": None, "last_run_at": None, "last_error": None, "last_counts": {}, "raised": 0,
          "settled": 0}
_WATCH_LOCK = threading.Lock()
_WATCHER = None


def _watch_one(store, item, client, jobs=None):
    """What the watcher did for one design (a word for its counts)."""
    job_id = item.get("job_id")
    project_id, session_id = item.get("project_id"), item.get("session_id")
    if (not project_id or not session_id) and jobs is not None:
        project_id, session_id = jobs(job_id) or (None, None)
    if not isinstance(session_id, str) or not D.SESSION_ID.match(session_id) or not project_id \
            or _hold(job_id) is None:
        return "skipped"
    lock = _lock(job_id)
    if not lock.acquire(blocking=False):
        return "busy"                                # a poll is advancing it now
    try:
        hold = _hold(job_id)
        try:
            status = D.status(session_id, client, tag=D.PRODUCT_TAG, project_id=project_id)
            reason = D.idle_reason(session_id, client) if status.get("status") == "idle" else None
        except D.DesignerError:
            return "error"
        spent = _spent(status)
        if status.get("status") == "terminated" or (reason is not None and reason != D.BUDGET_REACHED):
            if spent is None:
                return "unknown"
            SPEND.settle(store, hold, spent, path="designer")       # ended: its cost is final
            return "settled"
        if status.get("status") == "idle" and reason is None:
            return "unknown"                         # its stop is not listed yet: asked again later
        if spent is not None:
            SPEND.report(store, hold, spent, SPEND.designer_margin_cents(), path="designer")
        if reason == D.BUDGET_REACHED:
            return raise_paused(store, job_id, session_id, status, client, project_id)
        return "running"
    finally:
        lock.release()


def watch_once(store=None, client=None, jobs=None, quiet_s=WATCH_QUIET_S):
    """One pass of the watcher; returns its counts by outcome, or None when the
    ledger could not list the designs. ``jobs`` (job id -> (project id, session
    id)) is the process-local ledger's lookup in development and tests."""
    store = SPEND.server_store() if store is None else store
    moment = datetime.now(timezone.utc).isoformat()
    counts = {}
    try:
        due = SPEND.designs_due(store, quiet_s)
        if due and client is None:
            client = D.Client()
    except Exception as exc:                                    # noqa: BLE001 — told on the owner's page
        code = str(getattr(exc, "code", "") or type(exc).__name__)[:80]
        with _WATCH_LOCK:
            _WATCH.update(last_run_at=moment, last_error=code)
        _warn("designer_watch_failed", error_code=code)
        return None
    for item in due:
        try:
            outcome = _watch_one(store, item, client, jobs)
        except Exception as exc:                                # noqa: BLE001 — the next design goes on
            outcome = "error"
            _warn("designer_watch_item_failed", request_id=item.get("job_id"), error_code=type(exc).__name__)
        counts[outcome] = counts.get(outcome, 0) + 1
    with _WATCH_LOCK:
        _WATCH.update(last_run_at=moment, last_error=None, last_counts=dict(counts),
                      raised=_WATCH["raised"] + counts.get("raised", 0),
                      settled=_WATCH["settled"] + counts.get("settled", 0))
    if counts:
        _note("designer_watch", **{"n_" + k: v for k, v in sorted(counts.items())})
    return counts


def start_watcher(every_s=WATCH_EVERY_S):
    """The watcher's thread, once per process, when the real ledger is reachable
    here (acs_spend_ledger.watch_ready); False when it is not started."""
    global _WATCHER
    if not SPEND.watch_ready():
        return False
    with _WATCH_LOCK:
        if _WATCHER is not None and _WATCHER.is_alive():
            return True

        def loop():
            while True:
                time.sleep(every_s)
                try:
                    watch_once()
                except Exception as exc:                        # noqa: BLE001 — never ends the thread
                    _warn("designer_watch_failed", error_code=type(exc).__name__)

        _WATCHER = threading.Thread(target=loop, name="acs-design-watcher", daemon=True)
        _WATCHER.start()
        _WATCH["started_at"] = datetime.now(timezone.utc).isoformat()
    return True


def watcher_state():
    """What the watcher did in this process, for the owner's page."""
    with _WATCH_LOCK:
        state = dict(_WATCH, last_counts=dict(_WATCH["last_counts"]))
    state["running"] = _WATCHER is not None and _WATCHER.is_alive()
    state["ready"] = SPEND.watch_ready()
    return state


def _hold(job_id):
    """The money ledger's key of a design's reservation (acs_workspace_http),
    or None for an id that is no job's."""
    try:
        return SPEND.hold_key("job", job_id)
    except (TypeError, ValueError):
        return None


def _fail(store, project_id, row, code, checkpoint=None, client=None):
    failed = {"state": "FAILED", "error_code": code, "finished_at": datetime.now(timezone.utc).isoformat()}
    purged = purge_now(row, client)
    by = _ended_by(store)
    if checkpoint or purged or by:
        failed["checkpoint"] = dict(row.get("checkpoint") or {}, **(checkpoint or {}), **purged, **by)
    _patch(store, project_id, row["id"], failed)
    # FB-02: a design that ends here without a final cost keeps its hold (never
    # zero); one whose cost was settled already is left as it is.
    _settle(store, _hold(row["id"]), None)
    out = dict(row, **failed)
    ended(store, out)
    return out


def _settle(store, hold, cents):
    """A design's hold at its end (SPEND.settle). The server's finisher reaches
    the ledger for a known cost only; its job's end settles a hold still open in
    the database itself, at what it counts (acs_finisher_job), so an unknown
    cost is left to that rather than queued for good."""
    if cents is None and getattr(store, "acs_finisher", False) is True:
        return None
    return SPEND.settle(store, hold, cents, path="designer")


def _ended_by(store):
    """The checkpoint's mark of a job the server's finisher ended: its files are
    copied to our Storage at the member's next poll or open (mirror_later)."""
    return {"ended_by": "server"} if getattr(store, "acs_finisher", False) is True else {}


# Audit D4-04 (the member told when a design ends) hooks in here: each callable
# is called with the ended row and who ended it ("server" or "poll"). None yet.
# The finisher calls it only for an end it wrote; a poll in another process (a
# deploy runs two for a moment) may report an end already written, so a hook
# keys what it does by the job's id.
ON_END: list = []


def ended(store, row):
    """A design's job has just ended, saved or failed, by a poll or by the
    server's finisher (FB-23). Logged; then each ON_END hook. Never raises."""
    by = "server" if getattr(store, "acs_finisher", False) is True else "poll"
    _note("designer_job_ended", request_id=row.get("id"), state=row.get("state"),
          error_code=row.get("error_code"), by=by)
    for hook in list(ON_END):
        try:
            hook(row, by)
        except Exception as exc:                    # noqa: BLE001 — the job has ended all the same
            _log("designer_end_hook_failed", exc, request_id=row.get("id"))


# ── the owner's drawings at the provider (review 2026-11-30, #3) ────────────
# The drawings uploaded for a run (checkpoint plan_files) are deleted from the
# provider when the run ends, saved or failed, before the job's last write (a
# finished job row can no longer be updated), which records what was deleted
# (plan_files_deleted) and what is left. What is left is tried again whenever
# the job is read and when the project or the account is deleted; a file no
# delete reaches expires on its own (acs_agent_designer.PLAN_FILE_EXPIRES_S).
PURGE_RETRY_S = 60.0
_PURGED: set = set()


def purge_now(row, client=None):
    """Delete a run's drawings at the provider now; the checkpoint fields that
    record it ({} when the run sent none). Never raises."""
    checkpoint = row.get("checkpoint") if isinstance(row, dict) and isinstance(row.get("checkpoint"), dict) else {}
    sent = checkpoint.get("plan_files")
    if not sent or not isinstance(sent, list):
        return {}
    try:
        deleted, left = D.delete_files(sent, client)
    except Exception as exc:
        _log("designer_plan_files_delete_failed", exc, request_id=row.get("id"))
        deleted, left = [], list(sent)
    _PURGED.update(deleted)
    try:
        from acs_logging import LOG
        LOG.info("designer_plan_files_deleted", request_id=row.get("id"), deleted=len(deleted), left=len(left))
    except Exception:
        pass
    return {"plan_files": left, "plan_files_deleted": list(checkpoint.get("plan_files_deleted") or []) + deleted}


def purge_plan_files(store, project_id, row, client=None):
    """A finished run whose drawings could not all be deleted when it ended: try
    again, at most once per PURGE_RETRY_S. The job row is final and is not
    written; returns the row as it now stands. Never raises."""
    checkpoint = row.get("checkpoint") if isinstance(row, dict) else None
    if not is_designer(row) or row.get("state") == "RUNNING" or not checkpoint.get("plan_files"):
        return row
    left = [f for f in checkpoint["plan_files"] if f not in _PURGED]
    key = "purge:" + str(row.get("id"))
    if not left or time.monotonic() - _LAST.get(key, -1e9) < PURGE_RETRY_S:
        return row
    _LAST[key] = time.monotonic()
    purged = purge_now(dict(row, checkpoint=dict(checkpoint, plan_files=left)), client)
    return dict(row, checkpoint=dict(checkpoint, **purged)) if purged else row


def _fail_finished(store, project_id, row, code, client=None, checkpoint=None):
    """A run that ended but whose design was not saved: the job fails with its
    code, and what the session delivered (drawings, model, report) is copied to
    our own Storage like a saved design's, so the paid files are never lost.
    ``checkpoint`` adds what the run's end showed: how many files it kept, and
    the provider's code when the provider stopped it."""
    if code == CLOSED_TYPE:
        # A design of a type closed during the trial (S1): nothing of it is kept.
        checkpoint = dict(checkpoint or {}, files=0)
    failed = _fail(store, project_id, row, code, checkpoint, client)
    mirror_later(store, project_id, failed, client)    # none for a withheld design (_kept)
    return failed


def _deliverables(session_id, project_id, client):
    """How many files the owner can download from this run, or None when the
    session cannot be read now (the job then says what it always said)."""
    try:
        return len(D.outputs(session_id, client, tag=D.PRODUCT_TAG, project_id=project_id, deliverables=True))
    except Exception as exc:
        _warn("designer_files_uncounted", request_id=session_id, error_class=type(exc).__name__)
        return None


def _warn(event, **fields):
    try:
        from acs_logging import LOG
        LOG.warn(event, **fields)
    except Exception:
        pass


def _note(event, **fields):
    try:
        from acs_logging import LOG
        LOG.info(event, **fields)
    except Exception:
        pass


# ── files kept in our own Storage (audit 2026-11-29, DB-02) ─────────────────
# The deliverables of a paid design were served live from the provider's
# session, which ACS does not keep. Once a design is saved, mirror() copies them
# into the private bucket acs-design-files with the signed-in user's own token
# (no service key, no signed URL):
#   <project>/<job>/<provider file id>   one deliverable, never replaced
#   <project>/<job>/manifest.json        [{file_id, filename, size, sha256,
#                                          media_type}], written LAST: its
#                                          presence means the copy is complete.
# Reads use Storage first and check each file's sha256; the provider's session
# is the fallback. Storage policies: supabase/migrations/20261129192814_acs_design_files.sql.
BUCKET = "acs-design-files"
MANIFEST = "manifest.json"
MANIFEST_MAX_BYTES = 256 * 1024
MIRROR_RETRY_S = 600.0           # a failed copy is tried again on an open after 10 minutes
STORAGE_TIMEOUT_S = 60.0         # a 40 MB model each way
SHA256 = re.compile(r"[0-9a-f]{64}")
MEDIA_TYPES = {".pdf": "application/pdf", ".dxf": "image/vnd.dxf", ".glb": "model/gltf-binary",
               ".png": "image/png", ".md": "text/markdown", ".json": "application/json"}


class StoredMissing(Exception):
    """The object is not in the bucket (or not visible to this member)."""


class _Incomplete(Exception):
    """One deliverable cannot be copied; the manifest is not written."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _log(event, exc=None, **fields):
    try:
        from acs_logging import LOG
        if exc is None:
            LOG.error(event, **fields)
        else:
            LOG.exception(event, exc, code=str(getattr(exc, "code", "") or "")[:80] or None, **fields)
    except Exception:
        pass


def _identity(value):
    try:
        if isinstance(value, str) and str(uuid.UUID(value)) == value:
            return value
    except ValueError:
        pass
    raise PlanError("REVISION_NOT_FOUND", "لا توجد ملفات تصميم لهذه المهمة.")


def object_name(project_id, job_id, part):
    """<project>/<job>/<file id or manifest.json>, the only names the bucket's
    insert policy admits."""
    if part != MANIFEST and not (isinstance(part, str) and D.FILE_ID.fullmatch(part)):
        raise PlanError("REVISION_NOT_FOUND", "الملف غير متاح لهذا التصميم.")
    return _identity(project_id) + "/" + _identity(job_id) + "/" + part


def media_type(filename):
    lower = filename.lower() if isinstance(filename, str) else ""
    return next((m for suffix, m in MEDIA_TYPES.items() if lower.endswith(suffix)), "application/octet-stream")


def _storage_status(exc):
    """The Storage API answers some errors 400 with the real status in its body."""
    try:
        body = json.loads(exc.read(4096).decode("utf-8"))
        return int(body.get("statusCode"))
    except Exception:
        return exc.code


def object_request(store, method, name, raw=None, media=None):
    """One object of the private bucket, with the signed-in user's JWT.

    GET returns its bytes (StoredMissing when absent); POST stores ``raw`` and
    never replaces an object (x-upsert false): one that already exists counts
    as done; DELETE removes it. Tests replace this function with a dict."""
    headers = store._headers()
    headers.update({"Content-Type": media or "application/octet-stream", "x-upsert": "false"})
    if method != "POST":
        headers.pop("Content-Type")
    request = urllib.request.Request(store._base + "/storage/v1/object/" + BUCKET + "/" + name, data=raw,
                                     headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=STORAGE_TIMEOUT_S) as response:
            data = response.read(FILE_MAX_BYTES + 1)
    except urllib.error.HTTPError as exc:
        status = _storage_status(exc)
        if method == "GET" and status == 404:
            raise StoredMissing(name) from None
        if method == "POST" and status == 409:
            return None
        if method == "DELETE" and status == 404:
            return None
        raise PlanError("STORE_UNAVAILABLE", "تعذّر الوصول إلى ملفات التصميم المحفوظة.") from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise PlanError("STORE_UNAVAILABLE", "تعذّر الوصول إلى ملفات التصميم المحفوظة.") from None
    if len(data) > FILE_MAX_BYTES:
        raise PlanError("ARTIFACT_TOO_LARGE", "الملف أكبر من الحد المسموح للتنزيل.")
    return data if method == "GET" else None


def with_files(store, project_id, row):
    """``row`` as its stored files show it. A finished job's row can no longer be written, so
    a list drawn after the job ended (or by a server that was replaced) is looked for where it
    is: the mark «files_error» holds only while no list is stored."""
    checkpoint = row.get("checkpoint") if isinstance(row, dict) else None
    if store is None or not isinstance(checkpoint, dict) or not checkpoint.get("files_error"):
        return row
    import acs_openai_design as OD
    try:
        listed = stored_manifest(store, project_id, row["id"])
        if listed is None:
            return row
        try:
            review = json.loads(object_request(store, "GET", object_name(project_id, row["id"], OD.REVIEW)))
        except StoredMissing:
            review = None
    except Exception as exc:
        _log("designer_files_manifest_unreadable", exc, request_id=row.get("id"))
        return row
    seen = dict({k: v for k, v in checkpoint.items() if k != "files_error"}, files=len(listed))
    return dict(row, checkpoint=dict(seen, review=review) if isinstance(review, dict) else seen)


def _entries(raw):
    """A stored manifest, checked; ValueError when it is not one."""
    if len(raw) > MANIFEST_MAX_BYTES:
        raise ValueError("manifest too large")
    entries = json.loads(raw.decode("utf-8"))
    if not isinstance(entries, list):
        raise ValueError("manifest is not a list")
    for e in entries:
        if not (isinstance(e, dict) and isinstance(e.get("file_id"), str) and D.FILE_ID.fullmatch(e["file_id"])
                and isinstance(e.get("filename"), str) and e["filename"]
                and type(e.get("size")) is int and 0 <= e["size"] <= FILE_MAX_BYTES
                and isinstance(e.get("sha256"), str) and SHA256.fullmatch(e["sha256"])
                and isinstance(e.get("media_type"), str)):
            raise ValueError("manifest entry")
    return entries


def stored_manifest(store, project_id, job_id):
    """The design's stored file list, or None while its copy is not complete."""
    try:
        raw = object_request(store, "GET", object_name(project_id, job_id, MANIFEST))
    except StoredMissing:
        return None
    return _entries(raw)


def _copy(store, project_id, job_id, listed, client):
    """One deliverable into the bucket; its manifest entry, from the provider's
    own bytes.

    Review 65: an object an earlier, partial copy left was trusted as it was,
    and the manifest took its hash. Each file is now downloaded from the
    provider again; the stored object is kept only when it is those bytes, and
    another one is deleted and stored again."""
    file_id, filename = listed.get("file_id"), listed.get("filename")
    if not (isinstance(file_id, str) and D.FILE_ID.fullmatch(file_id)) or \
            not isinstance(filename, str) or not 0 < len(filename) <= 255:
        raise _Incomplete("DESIGNER_FILE_INVALID")
    hinted = listed.get("size_bytes")
    if type(hinted) is int and hinted > FILE_MAX_BYTES:
        raise _Incomplete("ARTIFACT_TOO_LARGE")              # refused before it is downloaded
    name, media = object_name(project_id, job_id, file_id), media_type(filename)
    # The file was listed for this session just above (outputs), as download() checks.
    data = client.call("GET", "/v1/files/" + file_id + "/content", beta=False, raw=True)
    if len(data) > FILE_MAX_BYTES:
        raise _Incomplete("ARTIFACT_TOO_LARGE")
    try:
        kept = object_request(store, "GET", name)            # left by an earlier, partial copy
    except StoredMissing:
        kept = None
    if kept != data:
        if kept is not None:
            object_request(store, "DELETE", name)            # not the provider's bytes
        object_request(store, "POST", name, data, media)
    return {"file_id": file_id, "filename": filename, "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(), "media_type": media}


def mirror(store, project_id, row, client=None):
    """Copy a saved design's deliverables into our own Storage; True once its
    manifest is stored.

    Safe to repeat: a design whose manifest exists is left as it is, and a file
    an earlier copy stored is not stored again when it is the provider's bytes
    (each is downloaded again to check). The manifest is written last, so a
    partial copy never has one. Errors are logged, never raised."""
    job_id = row.get("id") if isinstance(row, dict) else None
    try:
        if not _kept(row):
            return False
        if stored_manifest(store, project_id, job_id) is not None:
            return True
        client = client or D.Client()
        listed = D.outputs(row["checkpoint"]["session_id"], client, tag=D.PRODUCT_TAG, project_id=project_id,
                           deliverables=True)
        entries = [_copy(store, project_id, job_id, f, client) for f in listed]
        manifest = json.dumps(entries, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        object_request(store, "POST", object_name(project_id, job_id, MANIFEST), manifest, "application/json")
        try:
            from acs_logging import LOG
            LOG.info("designer_files_stored", request_id=job_id, files=len(entries))
        except Exception:
            pass
        return True
    except Exception as exc:
        _log("designer_files_store_failed", exc, request_id=job_id)
        return False


def _kept(row):
    """A design whose deliverables are copied: its run ended (saved, or failed
    after its session wrote files: live 2026-11-29, a hospital too large to save)
    and its session is known. A run still going, or a start that opened no
    session, has nothing to keep."""
    return (is_designer(row) and row.get("state") in ("SUCCEEDED", "FAILED") and not files_withheld(row)
            and isinstance(row["checkpoint"].get("session_id"), str) and bool(row["checkpoint"]["session_id"])
            and not by_text(row))


_MIRRORING: set = set()
_MIRROR_FAILED: dict = {}


def _spawn(target):
    thread = threading.Thread(target=target, name="acs-designer-files", daemon=True)
    thread.start()
    return thread


def mirror_later(store, project_id, row, client=None):
    """mirror() in a background thread, so the answer that started it is not
    delayed. It uses this request's store and token (valid for about an hour).
    One copy per design at a time in this process; a failed one is tried again
    after MIRROR_RETRY_S. Returns the thread, or None when nothing started."""
    job_id = row.get("id") if isinstance(row, dict) else None
    if not _kept(row) or not isinstance(job_id, str):
        return None
    if getattr(store, "acs_server", False) is True:
        # FB-23: the server's finisher has no Storage access; the member's next
        # poll of the job (ended_by) or open of its files copies them.
        return None
    with _GUARD:
        if job_id in _MIRRORING or time.monotonic() - _MIRROR_FAILED.get(job_id, -1e12) < MIRROR_RETRY_S:
            return None
        _MIRRORING.add(job_id)

    def finish(stored):
        with _GUARD:
            _MIRRORING.discard(job_id)
            if stored:
                _MIRROR_FAILED.pop(job_id, None)
            else:
                _MIRROR_FAILED[job_id] = time.monotonic()

    def run():
        stored = False
        try:
            stored = mirror(store, project_id, row, client)
        finally:
            finish(stored)

    try:
        # The provider client is made here, with the configuration of the request
        # that asked, not later in the thread.
        client = client or D.Client()
        return _spawn(run)
    except Exception as exc:
        finish(False)
        _log("designer_files_store_failed", exc, request_id=job_id)
        return None


def _stored_list(store, project_id, row):
    """The manifest's entries, or None (no store, no complete copy, or a read
    that failed: the provider answers instead)."""
    if store is None:
        return None
    try:
        return stored_manifest(store, project_id, row.get("id"))
    except Exception as exc:
        _log("designer_files_manifest_unreadable", exc, request_id=row.get("id"))
        return None


def _stored_file(store, project_id, row, entry):
    """A stored deliverable whose sha256 matches its manifest entry, or None."""
    try:
        data = object_request(store, "GET", object_name(project_id, row.get("id"), entry["file_id"]))
    except Exception as exc:
        _log("designer_file_storage_read_failed", exc, request_id=row.get("id"))
        return None
    if hashlib.sha256(data).hexdigest() != entry["sha256"]:
        _log("designer_file_storage_mismatch", request_id=row.get("id"))
        return None
    return data


def _provider_files(project_id, row, client):
    session_id = row["checkpoint"].get("session_id")
    if not isinstance(session_id, str) or not session_id or session_id.startswith("oai_"):
        # A start that opened no session (refused before it ran) wrote no files.
        raise PlanError("REVISION_NOT_FOUND", "لا توجد ملفات تصميم لهذه المهمة.")
    try:
        return D.outputs(session_id, client, tag=D.PRODUCT_TAG, project_id=project_id, deliverables=True)
    except D.DesignerError as exc:
        if exc.status == 404:
            raise PlanError("REVISION_NOT_FOUND", "لا توجد ملفات تصميم لهذه المهمة.") from None
        raise PlanError("STORE_UNAVAILABLE", "تعذّر قراءة ملفات التصميم. حاول لاحقًا.") from None


# ── files ────────────────────────────────────────────────────────────────────
def files(project_id, row, client=None, store=None):
    """The design's deliverables as [{file_id, filename, size_bytes}]: from our
    own Storage once its copy is complete (no provider call), else from the
    provider's session, and the copy starts in the background, so a design
    made before DB-02 is kept the first time its files are opened. Any designer
    job is answered, whatever its state: a design that failed after its session
    ended (too large to save, live 2026-11-29) keeps its paid files too; only a
    job of another kind is refused."""
    if not is_designer(row):
        raise PlanError("REVISION_NOT_FOUND", "لا توجد ملفات تصميم لهذه المهمة.")
    _refuse_withheld(row)
    stored = _stored_list(store, project_id, row)
    if stored is not None:
        return [{"file_id": e["file_id"], "filename": e["filename"], "size_bytes": e["size"]} for e in stored]
    if store is not None and row.get("project_id") == project_id:
        import acs_openai_design as OD
        if OD.rebuild(store, row):
            raise PlanError("STORE_UNAVAILABLE", "نعيد رسم ملفات النسخة المحفوظة دون تكلفة. افتح الملفات بعد قليل.")
    if by_text(row):
        return []                           # nothing was drawn, and no provider's session holds any
    listed = _provider_files(project_id, row, client)
    if store is not None:
        mirror_later(store, project_id, row, client)
    return listed


def file(project_id, row, file_id, client=None, store=None):
    """(filename, bytes) of one deliverable: from Storage when its manifest lists
    it and its sha256 matches, else from the provider's session. report.md
    opens with what ACS found (annotate_report); the stored copy stays as the
    designer wrote it."""
    name, data = _file(project_id, row, file_id, client, store)
    if _basename(name) == "report.md":
        data = annotate_report(with_files(store, project_id, row), data)
    return name, data


def _refuse_withheld(row):
    """A design of a type closed during the trial serves no file (S1)."""
    if files_withheld(row):
        raise PlanError("REVISION_NOT_FOUND", "ملفات هذا التصميم غير متاحة: وجدناه لمبنى صحي، "
                        "وهذا النوع غير متاح في الفترة التجريبية بعد.")


def _file(project_id, row, file_id, client=None, store=None):
    if not is_designer(row):
        raise PlanError("REVISION_NOT_FOUND", "لا توجد ملفات تصميم لهذه المهمة.")
    _refuse_withheld(row)
    stored = _stored_list(store, project_id, row)
    if stored is not None:
        entry = next((e for e in stored if e["file_id"] == file_id), None)
        if entry is None:
            raise PlanError("REVISION_NOT_FOUND", "الملف غير متاح لهذا التصميم.")
        data = _stored_file(store, project_id, row, entry)
        if data is not None:
            return entry["filename"], data
    allowed = {f["file_id"]: f for f in _provider_files(project_id, row, client)}
    if stored is None and store is not None:
        mirror_later(store, project_id, row, client)
    if file_id not in allowed:
        raise PlanError("REVISION_NOT_FOUND", "الملف غير متاح لهذا التصميم.")
    # Audit DP-07: refused on the size the listing gives before the file is read
    # into memory; the length is checked again once it is.
    listed = allowed[file_id].get("size_bytes")
    if type(listed) is int and listed > FILE_MAX_BYTES:
        raise PlanError("ARTIFACT_TOO_LARGE", "الملف أكبر من الحد المسموح للتنزيل.")
    try:
        name, data = D.download(row["checkpoint"]["session_id"], file_id, client, tag=D.PRODUCT_TAG,
                                project_id=project_id)
    except D.DesignerError:
        raise PlanError("STORE_UNAVAILABLE", "تعذّر تنزيل الملف. حاول لاحقًا.") from None
    if len(data) > FILE_MAX_BYTES:
        raise PlanError("ARTIFACT_TOO_LARGE", "الملف أكبر من الحد المسموح للتنزيل.")
    return name, data


# ── a saved design imported again with the current importer (owner 2026-12-01) ─
# «بيتي» (6e7b8b48) was approved while the importer of the time dropped its four
# loading docks (R01/R02/S01/S02), written by their position; the importer now
# reads them (#289). A saved design is imported again from the building.json kept
# in our own Storage, the way its run imported it (its brief, its stated rows and
# its grader's verdict), and saved as a new version on the current head, to be
# reviewed like any version: no session, no paid call. A version that would
# repeat the head is not saved («لا تغيير»). Versions saved after the design's
# import (the owner's own edits) are not carried into it: they are listed to the
# owner first and confirmed by their ids, and the new version names them in its
# assumptions, so he can make each again by a written edit.
REIMPORT_MARK = "reimport:"
REIMPORT_NOTE = NOTE + "إعادة استيراد · "
LATER_EDITS_LEAD = "أُعيد استيراد التصميم من ملف المصمم المحفوظ، ولم تُنقل إليه تعديلاتك اللاحقة: "
REIMPORT_UNCHANGED = "لا تغيير: إعادة استيراد التصميم بالمستورد الحالي تعطي النسخة الحالية نفسها، فلم تُحفظ نسخة جديدة."
REIMPORT_BUSY = "يوجد تصميم أو توليد أو تعديل جارٍ لهذا المشروع. انتظر حتى ينتهي ثم أعد استيراد التصميم."
REIMPORT_ERRORS = {
    "DESIGNER_REIMPORT_NONE": "لا يوجد في هذا المشروع تصميم كامل محفوظ من حسابك يمكن إعادة استيراده.",
    "DESIGNER_FILES_NOT_STORED": "ملف المبنى لهذا التصميم غير محفوظ في ملفاتنا بعد، فلم يُعد استيراده ولم تُحفظ نسخة. "
                                 "افتح «ملفات التصميم» ثم حاول بعد دقائق.",
    "DESIGNER_FILES_CORRUPT": "ملف المبنى المحفوظ لهذا التصميم تالف أو غير صالح، فلم يُعد استيراده ولم تُحفظ نسخة جديدة.",
}
LOCK_REFUSALS = frozenset({"LOCK_VIOLATION", "LOCK_CONTEXT_CHANGED", "LOCK_SOURCE_CHANGED", "LOCK_TARGET_NOT_FOUND",
                           "LOCK_MANIFEST_TAMPERED"})
_NOTE_TAIL = re.compile(r"\s*[·،]?\s*(?:معرّف متابعة التعديل:\s*)?(?:task|reimport):[0-9a-f-]+\s*$")
_ARABIC = re.compile(r"[؀-ۿ]")


def reimport_marker(job_id):
    return REIMPORT_MARK + job_id


def reimportable(row):
    """A design whose run saved a version and wrote files (a reused reading wrote
    none), or one whose run ended and whose save was refused (recoverable)."""
    checkpoint = row.get("checkpoint") if isinstance(row, dict) else None
    return (is_designer(row) and isinstance(checkpoint.get("session_id"), str) and bool(checkpoint["session_id"])
            and (row.get("state") == "SUCCEEDED" and isinstance(row.get("revision_id"), str) or recoverable(row)))


def recoverable(row):
    """A design whose run ended with files and whose save ACS refused: no version
    was saved for it (launch QA 2026-12-03: a villa finished after 37 minutes was
    refused at import for a door id written twice; its files were kept and the
    customer had no way back to them but a new paid design). Its kept
    building.json is imported with the current importer like a saved design's
    («احفظ التصميم كنسخة»): no session, no paid call, every check run again."""
    checkpoint = row.get("checkpoint") if isinstance(row, dict) else None
    code = row.get("error_code") if isinstance(row, dict) else None
    # Refused at the save, by the review's or the store's own code. A run that
    # wrote no readable building (the designer's codes) or one too large for a
    # version would be refused the same way again: not offered.
    # A text design's DESIGNER_FAILED is a fault of ours after its reply was kept.
    refused_at_save = (not (isinstance(code, str) and code.startswith("DESIGNER_"))
                       or code == "DESIGNER_FAILED" and by_text(row)) and code not in SIZE_REFUSALS \
        and code != CLOSED_TYPE           # a type closed during the trial is refused again (S1)
    return (is_designer(row) and row.get("state") == "FAILED" and not row.get("revision_id") and refused_at_save
            and isinstance(checkpoint.get("session_id"), str) and bool(checkpoint["session_id"]))


def _reimport_refusal(code):
    return PlanError(code, REIMPORT_ERRORS[code])


def _from_answer(store, project_id, row):
    """(building, program) of a text design whose files were never made: read from its paid
    reply, kept as it came (acs_openai_design.keep_answer); None when it is not there."""
    if not by_text(row):
        return None
    import acs_openai_design as OD
    text = OD.kept_answer(store, project_id, row["id"])
    return OD.read_answer(text)[:2] if text else None


def stored_building(store, project_id, row, saved=None):
    """The design's building.json as kept in our Storage: its manifest's last entry of that name
    (the import read the last one written), its sha256 checked. Where it was never drawn: what
    would have been, ``saved``, the version it became (its corrections are in it), and the
    reply it kept only when it became none."""
    try:
        listed = stored_manifest(store, project_id, row["id"])
    except (ValueError, UnicodeDecodeError, RecursionError):
        raise _reimport_refusal("DESIGNER_FILES_CORRUPT") from None
    found = [e for e in listed or () if e["filename"] == "building.json"]
    if not found:
        if saved is not None and by_text(row):
            import acs_openai as OA
            return OA.encode(saved.model)
        kept = _from_answer(store, project_id, row)
        if kept is None:
            raise _reimport_refusal("DESIGNER_FILES_NOT_STORED")
        return kept[0]
    try:
        raw = object_request(store, "GET", object_name(project_id, row["id"], found[-1]["file_id"]))
    except StoredMissing:
        raise _reimport_refusal("DESIGNER_FILES_NOT_STORED") from None
    if hashlib.sha256(raw).hexdigest() != found[-1]["sha256"]:
        raise _reimport_refusal("DESIGNER_FILES_CORRUPT")
    return raw


def stored_program(store, project_id, row):
    """The design's program.json as kept in our Storage, its sha256 checked, else None."""
    try:
        found = [e for e in stored_manifest(store, project_id, row["id"]) or () if e["filename"] == "program.json"]
        if not found:
            return (_from_answer(store, project_id, row) or (None, None))[1]
        raw = object_request(store, "GET", object_name(project_id, row["id"], found[-1]["file_id"]))
        return raw if hashlib.sha256(raw).hexdigest() == found[-1]["sha256"] else None
    except Exception:
        return None


def reimport_ready(store, project_id, row, actor_id=None):
    """True when the page may offer «أعد استيراد التصميم» (a saved design whose building.json is
    in our Storage) or «احفظ التصميم كنسخة» (a finished design whose save was refused): the same
    import, run through for this member and not saved, is accepted now. Never raises."""
    if not reimportable(row) or store is None:
        return False
    try:
        if recoverable(row):
            actor_id = actor_id or row["created_by"]
            import acs_workspace_service as SERVICE
            _imported(store, project_id, actor_id, SERVICE.workspace(store, project_id, actor_id), row, dry=True)
            return True
        return any(e["filename"] == "building.json" for e in stored_manifest(store, project_id, row["id"]) or ()) \
            or _from_answer(store, project_id, row) is not None
    except Exception:
        return False


def edit_label(revision):
    """«النسخة 2 «…»»: a version in the owner's words, its note without the job marker
    (plain words for a version, as the workspace says it: audit AR-07)."""
    note = " ".join(_NOTE_TAIL.sub("", str(revision.get("note") or "")).split())[:120]
    return "النسخة %s «%s»" % (revision.get("version"), note if _ARABIC.search(note) else "تعديل محفوظ")


def later_edits(history, row):
    """The versions saved after the design's latest import (its run's, or a
    re-import of it), oldest first; None when that import is not in the history."""
    marker, base = reimport_marker(row["id"]), None
    for index, revision in enumerate(history):
        if revision.get("revision_id") == row.get("revision_id") or (revision.get("note") or "").endswith(marker):
            base = index
    if base is None and recoverable(row):
        # Never saved: its version would have stood on the head its run began from.
        began = row.get("expected_head")
        base = -1 if began is None else next((i for i, r in enumerate(history) if r.get("revision_id") == began), None)
    if base is None:
        return None
    return [{"revision_id": r["revision_id"], "version": r.get("version"), "label": edit_label(r)}
            for r in history[base + 1:]]


def later_edits_message(later):
    return ("ستُفقد هذه التعديلات اللاحقة: " + "، ".join(e["label"] for e in later)
            + ". النسخة الجديدة تُبنى من ملف المصمم المحفوظ وحده؛ تبقى هذه النسخ في سجل النسخ، "
              "وتستطيع إعادة كل تعديل بالتعديل بالكتابة. أكّد ذلك ثم أعد الاستيراد.")


def latest_design(store, project_id, actor_id):
    """This account's latest saved design of the project, or None."""
    rows = store._request("GET", "/rest/v1/acs_workspace_jobs?project_id=eq." + project_id + "&created_by=eq."
                          + str(actor_id) + "&state=eq.SUCCEEDED&checkpoint->>kind=eq." + KIND
                          + "&checkpoint->>session_id=not.is.null"
                          + "&select=id,project_id,state,revision_id,checkpoint,resume_command,created_at"
                          + "&order=created_at.desc&limit=1")
    if not isinstance(rows, list):
        raise PlanError("STORE_UNAVAILABLE", "تعذّر قراءة التصاميم المحفوظة.")
    return next((r for r in rows if reimportable(r)), None)


def _comparable(revision):
    """A version as a re-import compares it: its design without the line naming
    the later edits a re-import left out, its brief and its rows."""
    from acs_plan_review import canonical
    model = json.loads(canonical(revision.model))
    meta = model.get("meta") if isinstance(model.get("meta"), dict) else {}
    if isinstance(meta.get("assumptions"), list):
        meta["assumptions"] = [a for a in meta["assumptions"] if not (isinstance(a, str) and a.startswith(LATER_EDITS_LEAD))]
    return canonical({"model": model, "brief": revision.brief,
                      "requirements": json.loads(revision.requirements_json)})


def _arabic_refusal(exc):
    """A refusal of the save in the owner's words (the review's own are English)."""
    code = str(exc.code)
    if _ARABIC.search(str(exc)):
        return exc
    if code in LOCK_REFUSALS:
        return PlanError(code, "في النسخة الحالية أقفال على غرف أو عناصر يغيّرها إعادة الاستيراد. ألغِ الأقفال "
                               "ثم أعد الاستيراد؛ لم تُحفظ نسخة جديدة.")
    if code in SIZE_REFUSALS:
        return PlanError(code, _ERRORS[TOO_LARGE])
    if code == "STALE_REVISION":
        return PlanError(code, "تغيّرت النسخة الحالية. افتح آخر نسخة ثم أعد الاستيراد.")
    return PlanError(code, "تعذّرت إعادة استيراد التصميم، فلم تُحفظ نسخة جديدة.")


def _imported(store, project_id, actor_id, ws, row, *, expected=None, confirmed=None, dry=False):
    """The kept design of ``row`` imported on the project's head and checked as any version is:
    (the version it already is or None, the later versions it leaves out, the new revision's id,
    None when it repeats the head). ``dry``: nothing asked of him and nothing saved, only the
    refusal he would meet."""
    import acs_workspace_service as SERVICE
    history = ws.history()
    later = later_edits(history, row)
    if later is None:
        raise _reimport_refusal("DESIGNER_REIMPORT_NONE")
    base = next((r for r in reversed(history) if r["revision_id"] == row.get("revision_id")
                 or (r.get("note") or "").endswith(reimport_marker(row["id"]))), None)
    try:
        building = parsed_building(stored_building(store, project_id, row, ws.get(base["revision_id"]) if base else None),
                                   stored_program(store, project_id, row))
    except PlanError as exc:
        if exc.code in ("DESIGNER_OUTPUT_INVALID", "DESIGNER_OUTPUT_MISSING"):
            raise _reimport_refusal("DESIGNER_FILES_CORRUPT") from None
        raise
    if dry:
        expected = ws.head
    # A design never saved may be the project's first version: no head to stand on.
    elif expected != ws.head or not (isinstance(expected, str) or expected is None and base is None):
        raise PlanError("STALE_REVISION", "تغيّرت النسخة الحالية. افتح آخر نسخة ثم أعد الاستيراد.")
    elif not (isinstance(confirmed, list) and all(isinstance(v, str) for v in confirmed)) \
            or sorted(confirmed) != sorted(e["revision_id"] for e in later):
        raise PlanError("LATER_EDITS_CONFIRMATION_REQUIRED", later_edits_message(later) if later else
                        "تغيّرت النسخ منذ عرض التعديلات اللاحقة. افتح آخر نسخة ثم أعد الاستيراد.")
    # The grader's verdict as its run left it: the stamp of the design's own version,
    # else the one its job recorded (a design saved before the stamp, like «بيتي»).
    review = row["checkpoint"].get("review") if isinstance(row["checkpoint"].get("review"), dict) else {}
    why = review.get("unconfirmed")

    saved = row.get("revision_id") or (base["revision_id"] if base else None)
    try:
        first = ws.get(saved).model if saved else None       # the version saved from these files
    except PlanError:
        first = None
    stamped = grader_state(first) if first is not None else None
    if recoverable(row):
        # Its run saved no review: the verdict of the version already saved from it,
        # else what its run's end recorded, else unknown (never shown as confirmed).
        ended = row["checkpoint"].get(RUN_END)
        if base:
            why = (stamped or {}).get("why")
        elif ended == CONFIRMED_END:
            why = None
        else:
            why = ended if ended in UNCONFIRMED else "unknown"
    meta = building.setdefault("meta", {}) if isinstance(building.get("meta", {}), dict) else None
    if why in UNCONFIRMED and meta is not None:
        notes = meta.get("assumptions") if isinstance(meta.get("assumptions"), list) else []
        meta["assumptions"] = [UNCONFIRMED[why]] + notes
        meta[GRADER_KEY] = stamped or grader_verdict(why)
    original = row.get("resume_command") if isinstance(row.get("resume_command"), dict) else {}
    brief = original.get("brief") or ""
    _life_safety_notes(building, brief)
    if later and meta is not None:
        meta["assumptions"] = [LATER_EDITS_LEAD + "، ".join(e["label"] for e in later)
                               + ". أعد ما تريده منها بالتعديل بالكتابة؛ النسخ السابقة باقية في سجل النسخ."] \
            + (meta.get("assumptions") or [])
    stated = original.get("requirements") if isinstance(original.get("requirements"), list) else []
    admitted = {"brief": brief, "requirements": D.requirements_for(building, stated, brief, original.get("typed_lines")),
                "expected_head": expected, **_chosen_type(original, building)}
    # A design of a type closed during the trial (FB-01) is not imported again.
    import acs_type_scopes as TS
    TS.refuse_closed(brief, original.get("building_type"))
    TS.refuse_closed_plan(building, brief, original.get("building_type"), read_from_file=False)
    import acs_room_dimensions as RD
    RD.proposals(building, admitted["requirements"])
    building = _stair_doors(building, admitted, ws)
    # The files are held to the checks of the version saved from them, and first saved here, to
    # those of a new design: importing one again neither drops a check nor adds one to an older design.
    import acs_door_junction as junction
    import acs_spatial_review as spatial
    if original.get("source_id") is None and (first is None or junction.enabled(first)):
        building = junction.start_review(building)
    head = _comparable(ws.get(expected)) if expected is not None else None
    repeats = (lambda revision: True) if dry else \
        None if head is None else lambda revision: _comparable(revision) == head
    try:
        return base, later, SERVICE._admit_generated(
            store, project_id, actor_id, admitted, building, ws, source_receipt=None, on_progress=None,
            note=REIMPORT_NOTE + reimport_marker(row["id"]), fresh_defaults=False, unchanged=repeats, gate={},
            require_brief_review=_brief_review_mode(row, original),
            spatial=_spatial(original) if first is None or spatial.enabled(first) else None)
    except PlanError as exc:
        raise _arabic_refusal(exc) from None


def reimport(store, project_id, actor_id, command):
    """«أعد استيراد التصميم»: the project's saved design (``job_id``, else this
    account's latest) imported again from its stored building.json; no provider
    call. The same for a finished design whose save was refused (recoverable,
    named by its ``job_id``): its first version, on the current head or as the
    project's first («احفظ التصميم كنسخة»; ``recover`` true in the preview). ``preview``: what it would do, {"reimport": {job_id, version,
    later_edits}}, once its file is read and checked as the import checks it. ``confirmed`` with
    ``expected_head`` (the head) and ``later_edits`` (the ids of the versions it
    leaves out, as previewed): the new version's view, or {"unchanged": True}."""
    import acs_workspace_service as SERVICE
    from acs_workspace_http import _id, _read_job, busy
    preview = command.get("preview") is True
    if not preview and command.get("confirmed") is not True:
        raise PlanError("EXPLICIT_CONFIRMATION_REQUIRED", "أكّد إعادة استيراد التصميم أولًا.")
    try:
        ws = SERVICE.workspace(store, project_id, actor_id)          # owner or editor
    except PlanError as exc:
        if exc.code == "PROJECT_ACCESS_DENIED":
            raise PlanError("PROJECT_ACCESS_DENIED", "إعادة استيراد التصميم لمالك المشروع ومحرريه فقط.") from None
        raise
    job_id = command.get("job_id")
    row = _read_job(store, project_id, _id(job_id)) if job_id is not None else latest_design(store, project_id, actor_id)
    if not row or not reimportable(row):
        raise _reimport_refusal("DESIGNER_REIMPORT_NONE")
    if busy(store, project_id):
        raise PlanError("GENERATION_IN_PROGRESS", REIMPORT_BUSY)
    before = ws.head
    edits = command.get("later_edits")
    base, later, revision_id = _imported(store, project_id, actor_id, ws, row, dry=preview,
                                         expected=command.get("expected_head"), confirmed=[] if edits is None else edits)
    if preview:
        return {"ok": True, "reimport": {"job_id": row["id"], "version": base.get("version") if base else None,
                                         "head": before, "later_edits": later, "recover": base is None}}
    _log_info("designer_reimported", request_id=row["id"], saved=revision_id is not None, later=len(later),
              recovered=base is None)
    if revision_id is None:
        return {"ok": True, "unchanged": True, "head": before, "message": REIMPORT_UNCHANGED}
    result = SERVICE.view(store, project_id, actor_id, revision_id)
    result["later_edits"] = later
    result["recovered"] = base is None
    return result


def _log_info(event, **fields):
    try:
        from acs_logging import LOG
        LOG.info(event, **fields)
    except Exception:
        pass
