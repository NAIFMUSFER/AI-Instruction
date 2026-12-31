# -*- coding: utf-8 -*-
"""The exam of the reading of descriptions, run on the server (the owner's page).

Invented descriptions that nobody who builds the reading has seen are read one by one, by the request a
customer's would be (acs_facts_read), and each reply is kept as it came. The score is counted outside, against
labels that are not on the server (tests/reading/run_reading.py --replay). Customers see nothing of it.
An exam whose name says a way of reading («4-reader-medium») is read that way (acs_facts_read.way).

Only the owner starts it, and it costs money: the database (MIGRATION) lets a request leave once and never past
the ceiling of all exams, and each one is also held in the day's money ledger. It ends by itself when the texts,
the money or his session end, when the server restarts, or when three requests in a row bring no answer. Started
again, it goes on with the next text.
"""
from __future__ import annotations

import threading
import time
import uuid

import acs_facts_read as READ
import acs_spend_ledger as SPEND
from acs_logging import LOG
from acs_plan_review import PlanError
from acs_supabase_plan_store import PATIENCE_S, outlast

MIGRATION = "supabase/migrations/20261229150000_acs_reading_exam.sql"
SESSION_LEFT_S = 240        # no request leaves with less of his session left than it and its record can take
BUSY_S = 10                 # one place at most is free: it stays for a customer
_LOCK, _STOP = threading.Lock(), threading.Event()
_NOW = {"thread": None, "ended": None}

ENDED = {
    "done": "انتهى القياس: قُرئت كل الأوصاف.",
    "short": "انتهى القياس. أوصاف أُرسلت ولم يرجع لها رد: ",
    "paused": "القياس متوقف. اضغط «أكمل» ليتابع من حيث توقف.",
    "stopped": "أوقفتَ القياس. اضغط «أكمل» ليتابع من حيث توقف.",
    "session": "توقف القياس لأن جلستك قاربت الانتهاء. اضغط «أكمل» ليتابع من حيث توقف.",
    "restart": "توقف القياس لأن الخادم يُعاد تشغيله. اضغط «أكمل» بعد دقيقة.",
    "ceiling": "توقف القياس عند السقف الكلي. لن يُرسل أي طلب بعده.",
    "day": "توقف القياس عند حد إنفاق اليوم. " + SPEND.RESET + "، ثم اضغط «أكمل».",
    "silent": "توقف القياس: خدمة القراءة مشغولة أو لا ترد، فلم تُقرأ ثلاثة أوصاف متتالية. اضغط «أكمل» بعد قليل.",
    "account": "لم يبدأ القياس: حسابك ليس في قائمة حسابات الفريق على الخادم (ACS_DESIGNER_USER_IDS)، فسيُحسب القياس من حد العملاء اليومي.",
    "service": "لم يبدأ القياس: خدمة القراءة غير جاهزة.",
    "error": "توقف القياس بسبب عطل عندنا. لم يُرسل أي طلب بعده.",
}


def failure(exc):
    """(usage or None, what is kept of an error: its class and code, never its words). ``sent`` False only
    where nothing left: any doubt is money."""
    from acs_generation_job import JobRejected
    told = getattr(exc, "upstream", None)
    told = told if isinstance(told, dict) else {}
    error = {"class": type(exc).__name__, "code": getattr(exc, "code", None)}
    usage = told.get("usage") if isinstance(told.get("usage"), dict) else None
    if usage is None and (told.get("sent") is False or isinstance(exc, (JobRejected, PlanError))):
        error["sent"] = False
    return usage, error


def _call(store, name, **values):
    return store._rpc(name, dict(values, p_key=SPEND.ledger_key()[0]))


def view(store):
    """How far it is, for his page. No text leaves the server."""
    seen = _call(store, "acs_reading_exam")
    with _LOCK:
        running, ended = bool(_NOW["thread"] and _NOW["thread"].is_alive()), _NOW["ended"]
    out = {k: seen[k] for k in ("texts", "read", "waiting", "spent_cents", "ceiling_cents")}
    message, unread = ENDED.get(ended), out["texts"] - out["read"]
    if ended == "done" and unread:
        message = ENDED["short"] + str(unread) + "."
    elif ended is None and 0 < out["waiting"] < out["texts"]:       # a server that restarted meanwhile
        message = ENDED["paused"]
    return dict(out, running=running, stopping=running and _STOP.is_set(), full=not running and ended == "ceiling",
                message=None if running else message)


def start(store, actor_id, until, draining=lambda: False, runner=None):
    """True when it runs now. ``until``: when his session ends (seconds since 1970), or None."""
    with _LOCK:
        if _NOW["thread"] and _NOW["thread"].is_alive():
            return True
        _STOP.clear()
        _NOW["ended"] = None
        _NOW["thread"] = threading.Thread(target=_run, args=(store, actor_id, until, draining, runner),
                                          name="reading-exam", daemon=True)
        _NOW["thread"].start()
    return True


def stop():
    """The text being read is finished: it is paid."""
    _STOP.set()


def _run(store, actor_id, until, draining, runner):
    try:
        why = _texts(store, actor_id, until, draining, runner)
    except Exception as exc:                    # noqa: BLE001 - whatever failed, nothing more is sent
        why = "error"
        LOG.error("reading_exam_failed", error_class=type(exc).__name__, error_code=getattr(exc, "code", None))
    _NOW["ended"] = why
    LOG.info("reading_exam_ended", reason=why)


def _texts(store, actor_id, until, draining, runner):
    if runner is None:
        from acs_generation_job import default_runner
        runner = default_runner()
    if not SPEND.team(actor_id):                # else it would use up the reading money customers have for the day
        return "account"
    silent = 0
    while True:
        if _STOP.is_set():
            return "stopped"
        if draining():
            return "restart"
        if until is not None and time.time() > until - SESSION_LEFT_S:
            return "session"
        if silent == 3:                         # a wrong setting or an outage would spend every text for nothing
            return "silent"
        if runner.available() < min(2, runner.capacity):
            _STOP.wait(BUSY_S)
            continue
        text = _call(store, "acs_reading_exam")["next"]
        if text is None:
            return "done"
        answered = _one(store, actor_id, text, runner)
        if isinstance(answered, str):
            return answered
        silent = 0 if answered else silent + 1


def _one(store, actor_id, text, runner):
    """One text: True when it brought an answer, False when not, or the reason the exam ends."""
    write = lambda record: _call(store, "acs_reading_exam_write", p_exam=text["exam"], p_place=text["place"], p_record=record)
    words, way = text["words"], READ.way(text["exam"])
    try:
        worst = round(READ.plan(words, **way)["worst_cents"], 4)
    except PlanError as exc:
        if exc.code != "FACTS_TOO_LONG":
            return "service"
        write({"state": "done", "worst_cents": 0, "raw": None, "usage": None, "seconds": 0, "error": failure(exc)[1]})
        return True                             # that text's own failure, and no request of it exists
    try:
        held = SPEND.reserve(store, SPEND.hold_key("exam", uuid.uuid4()), "reading", actor_id, worst)["hold"]
    except SPEND.Unavailable:
        return "error"
    except SPEND.Refused:
        return "day"
    # its own name: an answer is taken for this request alone
    record, raw, usage, error = {"state": "sent", "id": str(uuid.uuid4()), "worst_cents": worst}, None, None, None
    try:
        said = write(record)
    except Exception:                           # not known to be written: nothing is sent, and the text is still to be asked
        SPEND.release(store, held, "reading")
        record.update(state="done", raw=None, usage=None, seconds=0, error={"class": "NotSent", "code": None, "sent": False})
        outlast(lambda: write(record), PATIENCE_S)
        return False
    if said.get("ok") is not True:
        SPEND.release(store, held, "reading")
        return "ceiling" if said.get("why") == "ceiling" else True
    began = time.monotonic()
    try:
        got = runner.run(READ.TARGET, {"text": words, "max_provider_calls": 1, **way}, timeout_s=READ.wall(words))
        raw, usage = got["raw"], got["usage"]
    except Exception as exc:                    # noqa: BLE001 - every failure is a record with its money
        usage, error = failure(exc)
    record.update(state="done", raw=raw, usage=usage, seconds=round(time.monotonic() - began, 2), error=error)
    if error and error.get("sent") is False:
        SPEND.release(store, held, "reading")
    else:
        SPEND.settle(store, held, (usage or {}).get("cents"), "reading")
    outlast(lambda: write(record), PATIENCE_S)  # it is paid: kept even when the database is away for a moment
    LOG.info("reading_exam_text", exam=text["exam"], place=text["place"], cents=(usage or {}).get("cents"),
             seconds=record["seconds"], error_code=(error or {}).get("code"))
    return error is None
