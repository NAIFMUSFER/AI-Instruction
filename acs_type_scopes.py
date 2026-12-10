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
"""
from __future__ import annotations

import json
import os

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
    return {"type": type_id, "type_ar": name, "title_ar": SPEC["title_ar"],
            "line_ar": SPEC["line_ar"] % name if name else SPEC["line_unknown_ar"], "rows": out}


def stamp(model, brief=""):
    """The sheet's line naming the building type, in the words of the review."""
    name = type_name(building_type(model, brief))
    return SPEC["stamp_ar"] % name if name else SPEC["stamp_unknown_ar"]
