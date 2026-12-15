"""What the review did not check for this building type (plan B1, gap G-01).

A hospital's review showed green rows although the checks that matter most for a
hospital (its exits, its bed corridors, access for disabled people) never ran,
and the owner read green as «checked». acs_type_scopes.json names, for every
program id of acs_programs.json, the checks that matter for that type, each with
the review checks that look at it (check_codes).

acs_plan_review.review() records the checks that actually ran on a revision
(its "checks_run") and returns scope() with it: a row is CHECKED only when one of
its check codes ran on that revision, never because of the type or a setting.
Every word the page, report.md and the sheets show comes from the JSON.

  building_type(model, brief)   the program id, or None when neither the model
                                nor the brief names one
  rows(type_id)                 [{id, label_ar, check_codes}] for that type
  scope(model, brief, ran)      the review's "type_scope" payload
  stamp(model, brief)           the sheet's line naming the type

Types closed during the trial (acs_programs.json "trial_closed", readiness FB-01):
  closed_request(brief, explicit)   {"type", "words", "message"} when a request
                                    resolves to a closed type, else None
  refuse_closed(brief, explicit)    raises TRIAL_TYPE_CLOSED for such a request,
                                    before any job or paid call
  closed_plan(model, brief, explicit) / refuse_closed_plan(...)
                                    the same for a plan read from an uploaded file,
                                    by the plan's own type, at its admission
  closed_tie(brief, explicit)       the question for words that tie a closed type
                                    with an open one, else ""
"""
from __future__ import annotations

import json
import os
import re

_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "acs_type_scopes.json")
with open(_PATH, encoding="utf-8") as _f:
    SPEC = json.load(_f)

CHECK_CODES = frozenset(SPEC["check_codes"])
UNKNOWN = "unknown"
NOT_CHECKED, CHECKED = "NOT_CHECKED", "CHECKED"


def rows(type_id):
    """The rows that matter for ``type_id`` (UNKNOWN for a type no one named)."""
    ids = SPEC["types"].get(type_id) or SPEC["types"][UNKNOWN]
    return [{"id": rid, "label_ar": SPEC["rows"][rid]["label_ar"],
             "check_codes": list(SPEC["rows"][rid]["check_codes"])} for rid in ids]


def _named(text):
    """The program id ``text`` names with evidence (acs_programs.detect_type), else None."""
    import acs_programs as P
    text = str(text or "").strip()
    if not text:
        return None
    pid = P.detect_type(text)
    if pid != P.DEFAULT_PROGRAM:
        return pid
    # detect_type falls back to the default with no evidence at all; the default
    # counts here only when one of its own words is written.
    low = text.lower()
    return pid if any(word in low for word in P.PROGRAMS[pid].get("strong", [])) else None


def building_type(model, brief=""):
    """The revision's type: the model's own type when it is a program id or names
    one, else the type its brief names, else None (not stated)."""
    import acs_programs as P
    meta = model.get("meta") if isinstance(model, dict) and isinstance(model.get("meta"), dict) else {}
    raw = meta.get("type")
    raw = raw.strip().lower() if isinstance(raw, str) else ""
    if raw in P.PROGRAMS:
        return raw
    return _named(raw) or _named(brief)


def type_name(type_id):
    import acs_programs as P
    program = P.PROGRAMS.get(type_id) if type_id else None
    return program.get("name_ar", "") if program else ""


def scope(model, brief, ran):
    """The review's "type_scope": the type, its name, the section's title and its
    one factual line, and every row with NOT_CHECKED or CHECKED. ``ran`` is the
    list of check codes that ran on this revision."""
    ran = set(ran or ())
    type_id = building_type(model, brief)
    name = type_name(type_id)
    words = SPEC["status_ar"]
    out = []
    for row in rows(type_id if type_id in SPEC["types"] else UNKNOWN):
        status = CHECKED if ran.intersection(row["check_codes"]) else NOT_CHECKED
        out.append({"id": row["id"], "label_ar": row["label_ar"], "status": status, "status_ar": words[status]})
    result = {"type": type_id, "type_ar": name, "title_ar": SPEC["title_ar"],
              "line_ar": SPEC["line_ar"] % name if name else SPEC["line_unknown_ar"], "rows": out}
    if no_type_checks(type_id):
        result["no_type_checks_ar"] = SPEC["no_type_checks_ar"]    # D1-17: said, the type not hidden
    return result


def stamp(model, brief=""):
    """The sheet's line naming the building type, in the words of the review."""
    name = type_name(building_type(model, brief))
    return SPEC["stamp_ar"] % name if name else SPEC["stamp_unknown_ar"]


def no_type_checks(type_id):
    """True for a named type ACS has no check of its own for (D1-17): no typology
    pack in acs_type_review.json, not a mosque, and none of its rows beyond the
    general ones (SPEC "general_rows") has a check code."""
    if not type_id or type_id == UNKNOWN or type_id not in SPEC["types"] or type_id == "mosque":
        return False
    import acs_type_review as TR
    if type_id in TR.SPEC["packs"]:
        return False
    general = set(SPEC["general_rows"])
    return not any(SPEC["rows"][rid]["check_codes"] for rid in SPEC["types"][type_id] if rid not in general)


# ── types closed during the trial (readiness FB-01, D1-14) ───────────────────
_TYPE_LINE = re.compile(r"(?m)^[ \t]*نوع المبنى[ \t]*:[ \t]*(.+?)[ \t]*$")
_CLAUSE = re.compile(r"[\n.،,؛;!?؟]")


def _trial():
    import acs_programs as P
    return P.REGISTRY.get("trial_closed") or {}


def closed_types():
    """The program ids closed during the trial."""
    return frozenset(_trial().get("types") or ())


def _chosen(explicit, brief):
    """The owner's own choice of type: a known type id sent with the request (a
    chip, an answer, the form), else the «نوع المبنى: …» line the page adds to the
    designer's brief for an answer (building-type.mjs forDesigner); else None."""
    import acs_programs as P
    if isinstance(explicit, str) and P.program(explicit.strip().lower()) is not None:
        return explicit.strip().lower()
    found = _TYPE_LINE.findall(str(brief or ""))
    if found:
        name = found[-1].strip()
        for pid, program in P.PROGRAMS.items():
            if program.get("name_ar") == name:
                return pid
    return None


def _read_closed(brief):
    """The closed type the owner's own words name, else None. Sure, or tied only
    with another closed type; a tie with an open type is asked, never refused."""
    import acs_programs as P
    closed = closed_types()
    text = str(brief or "")
    reading = P.read_type(P.owner_words(text))
    if not reading["score"] or reading["score"] < P._SURE:
        reading = P.read_type(text)          # his words name none: the whole brief
    if reading["type"] in closed and (reading["score"] or 0) >= P._SURE \
            and (reading["confident"] or reading["runner_up"] in closed):
        return reading["type"]
    return None


def _words(brief, type_id):
    """The owner's words that name ``type_id``: the clause holding its first word,
    at most words_max characters, cut at a word with «…»; "" when none."""
    import acs_programs as P
    own = P.owner_words(str(brief or ""))
    low = own.lower()
    if len(low) != len(own):
        low = own
    program = P.PROGRAMS.get(type_id) or {}
    guards = program.get("guards") or {}
    hits = [i for kw in list(program.get("strong") or []) + list(program.get("weak") or [])
            for i in (P._found(low, kw.lower(), guards.get(kw)),) if i >= 0]
    if not hits:
        return ""
    at = min(hits)
    start = max((m.end() for m in _CLAUSE.finditer(own, 0, at)), default=0)
    stop = _CLAUSE.search(own, at)
    segment = own[start:stop.start() if stop else len(own)]
    lead = len(segment) - len(segment.lstrip())
    segment, at = segment.strip(), at - start - lead
    limit = int(_trial().get("words_max") or 60)
    if len(segment) <= limit:
        return segment
    begin = 0 if at < limit - 20 else segment.rfind(" ", 0, max(0, at - 15)) + 1
    piece = segment[begin:begin + limit]
    if begin + limit < len(segment) and piece.rfind(" ") > at - begin:
        piece = piece[:piece.rfind(" ")]
    return ("…" if begin else "") + piece.strip() + ("…" if begin + len(piece) < len(segment) else "")


def closed_request(brief, explicit=None):
    """{"type", "words", "message"} when the request resolves to a type closed
    during the trial: the owner's choice when he made one (an open type he chose
    wins over his words), else the type his own words name. None otherwise."""
    closed = closed_types()
    chosen = _chosen(explicit, brief)
    type_id = (chosen if chosen in closed else None) if chosen is not None else _read_closed(brief)
    if type_id is None:
        return None
    words = _words(brief, type_id)
    return {"type": type_id, "words": words,
            "message": _trial()["request_ar"] % (type_name(type_id), " («%s»)" % words if words else "")}


def refuse_closed(brief, explicit=None):
    """Raise TRIAL_TYPE_CLOSED for a request of a closed type: before any job row,
    quota or paid call."""
    found = closed_request(brief, explicit)
    if found is not None:
        from acs_plan_review import PlanError
        raise PlanError("TRIAL_TYPE_CLOSED", found["message"])


def closed_plan(model, brief="", explicit=None):
    """The closed type of a plan read from the owner's file, else None: the owner's
    choice wins; otherwise the plan's own type (building_type)."""
    closed = closed_types()
    chosen = _chosen(explicit, brief)
    if chosen is not None:
        return chosen if chosen in closed else None
    type_id = building_type(model, brief)
    return type_id if type_id in closed else None


def refuse_closed_plan(model, brief="", explicit=None):
    """Raise TRIAL_TYPE_CLOSED when a plan read from a file is of a closed type: it
    is not saved, and nothing paid follows its reading."""
    type_id = closed_plan(model, brief, explicit)
    if type_id is not None:
        from acs_plan_review import PlanError
        raise PlanError("TRIAL_TYPE_CLOSED", _trial()["file_ar"] % type_name(type_id))


def closed_note(reading):
    """«"عيادة" غير متاح في الفترة التجريبية بعد.» for a question that offers a
    closed type, else ""."""
    reading = reading or {}
    names = [type_name(t) for t in (reading.get("type"), reading.get("runner_up")) if t in closed_types()]
    return " ".join(_trial()["answer_ar"] % n for n in names if n)


def closed_tie(brief, explicit=None):
    """For words that name a closed type and an open one equally, with no choice of
    the owner's: the question «هل تقصد … أم …؟» with the closed one said, else ""."""
    import acs_programs as P
    if _chosen(explicit, brief) is not None:
        return ""
    reading = P.read_type(P.owner_words(str(brief or "")))
    pair = {reading["type"], reading["runner_up"]}
    if (reading["score"] or 0) >= P._SURE and reading["runner_up_score"] == reading["score"] \
            and reading["runner_up"] is not None and len(closed_types() & pair) == 1:
        return (P.type_question(reading) + " " + closed_note(reading)).strip()
    return ""


def file_job_message():
    """A failed job's reason when the plan read from the owner's file was of a closed type."""
    return _trial().get("file_job_ar")


def example_message(type_id):
    return _trial()["example_ar"] % type_name(type_id)


def edit_message(type_id):
    return _trial()["edit_ar"] % type_name(type_id)
