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
  access_line()                 «لم تُفحص متطلبات ذوي الإعاقة», said on every
                                review and every sheet until it is checked (D1-18)

FB-09 (readiness D1-16, D1-19, D1-23): a row is CHECKED only when a check computed
its topic and showed the result. A check whose result is kept in shadow, or that
measured nothing on this plan, does not check its row. A CHECKED row says against
what: assumed planning limits, not the building code (status_ar), or the Ministry's
general values, not the plot's own (a row's status_by_code_ar).

Types closed during the trial (acs_programs.json "trial_closed", readiness FB-01):
  closed_request(brief, explicit)   {"type", "words", "message"} when a request
                                    resolves to a closed type, else None
  refuse_closed(brief, explicit)    raises TRIAL_TYPE_CLOSED for such a request,
                                    before any job or paid call
  closed_plan(model, brief, explicit) / refuse_closed_plan(...)
                                    the same for any plan at its admission (a plan
                                    read from a file, a design, a quick result), by
                                    the plan's own type first: the last check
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
        hit = ran.intersection(row["check_codes"])
        status = CHECKED if hit else NOT_CHECKED
        said = words[status]
        by_code = SPEC["rows"][row["id"]].get("status_by_code_ar") or {}
        if hit and hit <= set(by_code):
            said = by_code[sorted(hit)[0]]
        out.append({"id": row["id"], "label_ar": row["label_ar"], "status": status, "status_ar": said})
    result = {"type": type_id, "type_ar": name, "title_ar": SPEC["title_ar"],
              "line_ar": SPEC["line_ar"] % name if name else SPEC["line_unknown_ar"], "rows": out,
              "access_ar": access_line()}
    if no_type_checks(type_id):
        result["no_type_checks_ar"] = SPEC["no_type_checks_ar"]    # D1-17: said, the type not hidden
    return result


def access_line():
    """Readiness D1-18 (interim): no review check looks at accessible use for any
    building type, so every review and every sheet says so in one line."""
    return SPEC["access_ar"]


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
_CLAUSE = re.compile(r"[\n.،,؛;!?؟]")


def _trial():
    import acs_programs as P
    return P.REGISTRY.get("trial_closed") or {}


def closed_types():
    """The program ids closed during the trial."""
    return frozenset(_trial().get("types") or ())


def _chosen(explicit, brief):
    """The owner's own choice of type, or None (acs_programs.chosen_type)."""
    import acs_programs as P
    return P.chosen_type(explicit, brief)


_VOCABULARY = None


def _vocabulary():
    """[(type, pattern, after, before, served)] compiled from acs_programs.closed_vocabulary:
    sources over folded text (acs_programs.fold)."""
    global _VOCABULARY
    if _VOCABULARY is None:
        import acs_programs as P
        _VOCABULARY = [(v["type"], re.compile(v["pattern"], re.I), re.compile(v["after"], re.I) if v["after"] else None,
                        re.compile(v["before"], re.I) if v["before"] else None,
                        re.compile(v["served"], re.I) if v.get("served") else None) for v in P.closed_vocabulary()]
    return _VOCABULARY


_OWNER = None


def _owner():
    """What owns the building («تابع لوزارة الصحة»): acs_programs.closed_owner, compiled."""
    global _OWNER
    if _OWNER is None:
        import acs_programs as P
        _OWNER = re.compile(P.closed_owner() or r"(?!)", re.I)
    return _OWNER


def _fold(text):
    import acs_programs as P
    return P.fold(text)


def _hits(text):
    """[(match, type, aside)] of every word of the closed vocabulary in ``text`` that
    its following words allow, read on the folded text (same length): ``aside`` when
    it is named as a place («قرب المستشفى», «المجاور للمستشفى») or as whom the
    building serves («تخدم المستشفيات», «للمستشفيات»)."""
    import acs_programs as P
    folded = P.fold(text)
    out = []
    for tid, pattern, after, before, served in _vocabulary():
        for m in pattern.finditer(folded):
            if after is not None and after.match(folded, m.end()):
                continue
            aside = (before is not None and before.search(folded[:m.start()]) is not None) \
                or (served is not None and served.search(folded[:m.end()]) is not None)
            out.append((m, tid, aside))
    return out


def closed_hits(text, type_id=None):
    """[(index, type)] of the words of the closed vocabulary in ``text`` (lower
    case) that their guards allow, first first: not a home or school clinic
    («عيادة منزلية»), not a gym («مركز صحي رياضي»), not a place («قرب المستشفى»),
    not whom the building serves («تخدم المستشفيات»)."""
    out = [(m.start(), tid) for m, tid, aside in _hits(str(text or ""))
           if not aside and (type_id is None or tid == type_id)]
    order = list(_trial().get("types") or ())
    return sorted(out, key=lambda hit: (hit[0], order.index(hit[1])))


def _unplaced(text):
    """``text`` with each closed word named as a place («قرب المستشفى», «تابع
    لمستشفى», «المجاور للمستشفى») or as whom the building serves («يورّد الوجبات
    للمستشفيات») blanked, the same length: a hospital beside the building is not a
    request for a hospital (review S2). What owns the building («مستوصف تابع لوزارة
    الصحة»: not a government building) is blanked too. Only the closure and its tie
    question read it so; the type reader's own reading of the brief is unchanged."""
    text = str(text or "")
    spans = [m.span() for m, _, aside in _hits(text) if aside]
    spans += [m.span() for m in _owner().finditer(_fold(text))]
    for start, end in spans:
        text = text[:start] + " " * (end - start) + text[end:]
    return text


def tie_reading(brief):
    """The type reader's reading of the owner's own words with each closed word named
    as a place or as whom the building serves blanked: what the closure reads, so
    its question and its refusal read the same text («مسجد بجانب المستشفى العام» is a
    mosque, asked about nothing)."""
    import acs_programs as P
    return P.read_type(P.owner_words(_unplaced(brief)), by_name=False)


def beside_closed(brief):
    """The open type his words name beside a closed one, or None: «مجمع مكاتب لشركة تدير عيادات أسنان»
    names offices, «بصريات + عيادة عيون، محل أرضي» a shop. A word that only the building's owner,
    tenant or neighbour has must not close the request: he is asked, never refused. One the type
    reader weighs as surely as a type (runner_up), else a plain word of trial_closed.beside."""
    import acs_programs as P
    own = P.owner_words(_unplaced(brief))
    reading = P.read_type(own, by_name=False)
    other = reading["runner_up"]
    if reading["type"] in closed_types() and other is not None and other not in closed_types() \
            and (reading["runner_up_score"] or 0) >= P._SURE:
        return other
    folded = _fold(own).lower()
    found = [(m.start(), type_id) for type_id, pattern in P.closed_beside().items()
             for m in [re.search(pattern, folded)] if m]
    return min(found)[1] if found else None


def _read_closed(brief):
    """The closed type the owner's own words name, else None. Sure, or tied only
    with another closed type; a tie with an open type is asked, never refused.
    When no open type is sure either, a word of the closed vocabulary the type
    reader does not weigh («مستوصف», «مركز صحي», «عياده», «عيادتين», «مستشفي») names
    the type (B1): his words first, else the whole brief."""
    import acs_programs as P
    closed = closed_types()
    text = _unplaced(brief)                  # a hospital named as a place is not asked for (S2)
    own = P.owner_words(text)
    reading = P.read_type(own, by_name=False)   # points alone, as before FB-38 (read_type)
    if not reading["score"] or reading["score"] < P._SURE:
        reading = P.read_type(text, by_name=False)   # his words name none: the whole brief
    if reading["type"] in closed and (reading["score"] or 0) >= P._SURE \
            and (reading["confident"] or reading["runner_up"] in closed):
        return reading["type"]
    if reading["type"] in closed or (reading["score"] or 0) >= P._SURE:
        return None                          # an open type is sure, or a tie is asked
    hits = [h for h in closed_hits(own.lower()) or closed_hits(text.lower()) if h[1] in closed]
    return hits[0][1] if hits else None


def _words(brief, type_id):
    """The owner's words that name ``type_id``: the clause holding its first word,
    at most words_max characters, cut at a word with «…»; "" when none."""
    import acs_programs as P
    own = P.owner_words(str(brief or ""))
    low = own.lower()
    if len(low) != len(own):
        low = own
    low = _unplaced(low)                     # same length: a place is never the quoted word
    program = P.PROGRAMS.get(type_id) or {}
    guards = program.get("guards") or {}
    hits = [i for kw in list(program.get("strong") or []) + list(program.get("weak") or [])
            for i in (P._found(low, kw.lower(), guards.get(kw)),) if i >= 0]
    hits += [i for i, _ in closed_hits(low, type_id)]
    if not hits:
        return ""
    at = min(hits)
    start = max((m.end() for m in _CLAUSE.finditer(own, 0, at)), default=0)
    stop = _CLAUSE.search(own, at)
    segment = own[start:stop.start() if stop else len(own)]
    lead = len(segment) - len(segment.lstrip())
    segment, at = segment.strip(), at - start - lead
    limit = int(_trial().get("words_max") or 60)
    if segment in (type_name(type_id), "ال" + type_name(type_id)):
        return ""                            # «طلبت تصميم مستشفى», not «مستشفى («مستشفى»)» (N2)
    if len(segment) <= limit:
        return segment
    begin = 0 if at < limit - 20 else segment.rfind(" ", 0, max(0, at - 15)) + 1
    piece = segment[begin:begin + limit]
    if begin + limit < len(segment) and piece.rfind(" ") > at - begin:
        piece = piece[:piece.rfind(" ")]
    return ("…" if begin else "") + piece.strip() + ("…" if begin + len(piece) < len(segment) else "")


def closed_request(brief, explicit=None, read=None):
    """{"type", "words", "message"} when the request resolves to a type closed
    during the trial: the owner's choice when he made one (an open type he chose
    wins over his words), else the type his own words name. None otherwise.
    ``read``: the words an AI reading took ``explicit`` from ("" where it quotes
    none): one request was sent, so the message does not say that none was."""
    closed = closed_types()
    chosen = _chosen(explicit, brief)
    type_id = (chosen if chosen in closed else None) if chosen is not None else _read_closed(brief)
    if type_id is None or chosen is None and beside_closed(brief) is not None:
        return None                          # beside another building it is asked (closed_tie)
    words = _words(brief, type_id) if read is None or len(read) > int(_trial()["words_max"]) else read.strip()
    if read is not None and words.lstrip("وبل").removeprefix("ال") == type_name(type_id):
        words = ""                           # as _words says it: «طلبت تصميم عيادة» (N2)
    return {"type": type_id, "words": words,
            "message": _trial()["request_ar" if read is None else "read_ar"] % (type_name(type_id), " («%s»)" % words if words else "")}


def refuse_closed(brief, explicit=None, read=None):
    """Raise TRIAL_TYPE_CLOSED for a request of a closed type: before any job row,
    quota or paid call."""
    found = closed_request(brief, explicit, read)
    if found is not None:
        from acs_plan_review import PlanError
        raise PlanError("TRIAL_TYPE_CLOSED", found["message"])


def label_type(raw):
    """The type a plan's label names: a program id, a label of trial_closed
    plan_labels («health_center», «outpatient», «day_surgery»), or words that name
    one («polyclinic», «medical_center», «عيادة أسنان»); None when it names none.
    «nursing_home» names none: it is not closed (FB-01 re-review)."""
    import acs_programs as P
    raw = raw.strip().lower() if isinstance(raw, str) else ""
    if raw in P.PROGRAMS:
        return raw
    words = " ".join(raw.replace("_", " ").replace("-", " ").split())
    if not words:
        return None
    for type_id, labels in (_trial().get("plan_labels") or {}).items():
        if words in labels:
            return type_id
    return _read_closed(words) or _named(_unplaced(words))


def plan_type(model):
    """The type a plan names itself (its meta "type", else "building_type"):
    label_type's reading; None when it names none."""
    meta = model.get("meta") if isinstance(model, dict) and isinstance(model.get("meta"), dict) else {}
    for key in ("type", "building_type"):
        found = label_type(meta.get(key))
        if found is not None:
            return found
    return None


_ROOM_KINDS = None
_LETTER_BEFORE, _LETTER_AFTER = r"(?<![^\W\d_])", r"(?![^\W\d_])"


def _room_kinds():
    """[(kind, pattern)] of trial_closed clinical_rooms, over folded lower-case text:
    whole words (a number may follow: «كشف 1»), «ال» allowed on each word."""
    global _ROOM_KINDS
    if _ROOM_KINDS is None:
        import acs_programs as P
        out = []
        for kind, words in ((_trial().get("clinical_rooms") or {}).get("kinds") or {}).items():
            phrases = sorted({r"\s+(?:ال)?".join(re.escape(P.fold(w)) for w in str(p).lower().split()) for p in words},
                             key=lambda p: (-len(p), p))
            out.append((kind, re.compile(_LETTER_BEFORE + "(?:و|ف)?(?:لل|ب|ل|ك)?(?:ال)?(?:" + "|".join(phrases) + ")"
                                         + P.OWNER + "?" + _LETTER_AFTER)))
        _ROOM_KINDS = out
    return _ROOM_KINDS


def _room_words(model):
    """Each room's name, label and role, folded lower-case words («exam_room» → «exam room»)."""
    import acs_programs as P
    floors = model.get("floors") if isinstance(model, dict) else None
    floors = floors.values() if isinstance(floors, dict) else floors if isinstance(floors, list) else ()
    for floor in floors:
        rooms = floor.get("rooms") if isinstance(floor, dict) else None
        for room in rooms if isinstance(rooms, list) else ():
            if isinstance(room, dict):
                text = " ".join(room[k] for k in ("name", "name_ar", "label", "role", "type", "kind", "use")
                                if isinstance(room.get(k), str))
                yield P.fold(" ".join(text.lower().replace("_", " ").replace("-", " ").split()))


def room_type(model):
    """The health type a plan's rooms show (FB-01 re-review): rooms of min_kinds
    different clinical kinds or more (كشف، طوارئ، عمليات، أشعة، تنويم، عيادة، مختبر
    طبي، غرفة علاج) make a clinic, or a hospital when one is a hospital kind
    (تنويم، عمليات); else None. One «غرفة طبيب» in a villa, or a school's clinic,
    is one kind or none."""
    spec = _trial().get("clinical_rooms") or {}
    kinds = {kind for text in _room_words(model) for kind, pattern in _room_kinds() if pattern.search(text)}
    if not spec or len(kinds) < int(spec.get("min_kinds") or 2):
        return None
    return "hospital" if kinds & set(spec.get("hospital_kinds") or ()) else "clinic"


# What lets its storeys or flats to others: «عيادات» in one of these are clinics of their own, with their rooms and all.
# Two rooms of a school's or a club's own nurse are not.
_LET = {None, "commercial", "mixed_use", "retail", "office", "apartment", "residential", "villa"}


def listed_clinics(rooms, type_id=None):
    """The words of the first clinic in what he asks for of any building, or None: a plan of it would be refused at its
    admission (room_type), after the design is paid for. ``rooms``: [(text, role words, how many)] of a list read from his
    words. Different clinical kinds (min_kinds; an exam room is a clinic's), or several clinics in a building that lets them."""
    spec, kinds, several = _trial().get("clinical_rooms") or {}, {}, None
    import acs_programs as P
    for text, named, n in rooms:
        low = P.fold(" ".join((str(text) + " " + str(named)).lower().split()))
        for kind, pattern in _room_kinds():
            if pattern.search(low):
                kinds.setdefault("clinic" if kind == "exam" else kind, text)
                if kind in ("exam", "clinic") and n > 1:
                    several = several or text
    if not spec or not closed_types():
        return None
    if len(kinds) >= int(spec.get("min_kinds") or 2):
        return next(iter(kinds.values()))
    return several if type_id in _LET else None


def plan_closed(model, label=None):
    """The closed type a plan shows by itself, else None: its own type (plan_type;
    else ``label``, the type the designer wrote in program.json, when building.json
    names none), else its rooms (room_type). An open type the plan names does not
    hide clinical rooms."""
    closed = closed_types()
    own = plan_type(model)
    if own is None and label is not None:
        own = label_type(label)
    if own in closed:
        return own
    rooms = room_type(model)
    return rooms if rooms in closed else None


def closed_plan(model, brief="", explicit=None):
    """The closed type of a plan at its admission, else None: what the plan shows
    by itself first (plan_closed: its own type, its clinical rooms), whatever the
    owner chose or wrote (a design returned as a hospital under «نوع المبنى: فيلا»
    is a hospital); a plan that names no type and shows none is held to the
    owner's choice, else to the type his words name (closed_request's reading)."""
    found = plan_closed(model)
    if found is not None or plan_type(model) is not None:
        return found
    chosen = _chosen(explicit, brief)
    if chosen is not None:
        return chosen if chosen in closed_types() else None
    named = closed_request(brief)
    return named["type"] if named else None


def refuse_untyped_upload(explicit):
    """An upload-mode start (the designer from a saved plan, the quick «read my
    file») without the owner's choice of type: refused, free, before any job or
    paid call (FB-01 re-review). The uploaded plan and its words may name no type."""
    if explicit is None:
        from acs_plan_review import PlanError
        raise PlanError("UPLOAD_TYPE_NEEDED", _trial()["upload_type_ar"])


def refuse_closed_plan(model, brief="", explicit=None, *, read_from_file=True):
    """Raise TRIAL_TYPE_CLOSED when a plan is of a closed type: it is not saved.
    ``read_from_file``: the plan was read from the owner's file (its words say
    so); else it is a design or a generated plan."""
    type_id = closed_plan(model, brief, explicit)
    if type_id is not None:
        from acs_plan_review import PlanError
        raise PlanError("TRIAL_TYPE_CLOSED", _trial()["file_ar" if read_from_file else "plan_ar"] % type_name(type_id))


def rooms_message(words):
    """What he is told of clinics in a building of an open type, by his own words."""
    words = " ".join(str(words).split())
    most = int(_trial()["words_max"])
    return _trial()["rooms_ar"] % (words if len(words) <= most else words[:most].rsplit(" ", 1)[0] + "…")


def closed_note(reading):
    """«نوع «عيادة» غير متاح في الفترة التجريبية بعد.» for a question whose
    reading holds a closed type, else ""."""
    reading = reading or {}
    names = [type_name(t) for t in (reading.get("type"), reading.get("runner_up")) if t in closed_types()]
    return " ".join(_trial()["answer_ar"] % n for n in names if n)


def closed_question(reading):
    """The question for an unsure reading. A closed type is never offered as an
    answer (N2): «هل تقصد «فيلا» أم نوعًا آخر؟ نوع «عيادة» غير متاح في الفترة
    التجريبية بعد.»; any other reading is acs_programs.type_question's."""
    import acs_programs as P
    reading = reading or {}
    pair = [t for t in (reading.get("type"), reading.get("runner_up")) if t]
    shut = [t for t in pair if t in closed_types()]
    open_ = [t for t in pair if t not in closed_types()]
    if shut and open_:
        return _trial()["tie_ar"] % type_name(open_[0]) + " " + closed_note(reading)
    return (P.type_question(reading) + " " + closed_note(reading)).strip()


def closed_tie(brief, explicit=None):
    """For words that name a closed type and an open one equally, or a closed one beside
    another building (beside_closed), with no choice of the owner's: closed_question's
    question, else ""."""
    import acs_programs as P
    if _chosen(explicit, brief) is not None:
        return ""
    closed, beside = _read_closed(brief), beside_closed(brief)
    if closed is not None and beside is not None:
        return closed_question({"type": beside, "runner_up": closed})
    reading = tie_reading(brief)             # the text the refusal reads: a place is no type
    pair = {reading["type"], reading["runner_up"]}
    if (reading["score"] or 0) >= P._SURE and reading["runner_up_score"] == reading["score"] \
            and reading["runner_up"] is not None and len(closed_types() & pair) == 1:
        return closed_question(reading)
    return ""


def file_job_message():
    """A failed job's reason when the plan read from the owner's file was of a closed type."""
    return _trial().get("file_job_ar")


def design_job_message():
    """A designer run's reason when its design was of a closed type: read after the
    paid run, nothing saved, its drawings and files not served (S1)."""
    return _trial().get("design_job_ar")


def example_message(type_id):
    return _trial()["example_ar"] % type_name(type_id)


def edit_message(type_id):
    return _trial()["edit_ar"] % type_name(type_id)
