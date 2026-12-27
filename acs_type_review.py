"""The building type's own rules in ACS's review, the same on every path (plan B7).

The owner's rule «Same checks for every path»: a plan gets the same validation and
review whether it comes from the AI designer, the quick generator, an import or an
edit. Until B7 the building-type packs (offices, shops and shop-and-flat
buildings, schools, mosques, hotels, clinics and hospitals), the full life-safety
check and the dwelling zoning ran only in the designer's sandbox, on the
designer's own drawing. acs_plan_review.review() now runs them on every revision
through review() below, as its scope "type_rules".

Which pack runs: the revision's type (acs_type_scopes.building_type) through
acs_type_review.json "packs"; a mosque by its type or its brief's words. The full
acs_life_safety.check runs on every type but the warehouse family (whose egress
warehouse_planning checks), without its stair-room codes (the review's own
stair_review already holds those) and, where a pack with storey exits ran,
without its storey exits (the pack counts them by the rooms' own uses). A plan
the review knows as homes is held to the dwelling stair rule even when its
meta.type is missing (_lived_in). acs_dwelling_zoning.check runs on dwellings.

Sizes: every minimum is held between the finished inside faces of the walls
(acs_typology_common.measured_clear), the owner's rule, not on the wall
centrelines the packs were written on.

What a finding becomes is decided from evidence, in acs_type_review.json:
- "blocking": codes that never fired falsely over the evidence models and pass
  a corpus case (tests/remediation/fixtures/study_182/models.json); they block
  only where the pack itself rates them an error. A code that qualifies but
  would stop a plan ACS's own quick generators make stays advisory, with the
  reason in "blocking_withheld".
- "advisory": codes that fired only correctly; shown, never blocking. One
  exception (FB-04): UNASKED_BASEMENT or UNASKED_STOREY for a storey the brief
  rules out («بدون قبو»، «مابي قبو») is the owner's requirement, not a planning
  assumption: it carries ``ruled_out`` and blocks; one the brief is silent on
  stays advisory.
- every other code is a shadow finding: computed and kept in the review result
  under "type_rules_shadow", never shown, never blocking.
A plan read from the owner's own file (a transcription) is held to the same
blocking set as a generated one (readiness FB-01, D1-89). A version already
approved is never judged again: its findings are advisory.

The exit rules (readiness FB-10, replacing FB-01's interim acceptance gate): a
code acs_life_safety.RULES lists blocks when its row may block (acs_life_safety.
blocks: its value cited to a clause, or verified against the Saudi text), else it
is told; acs_type_review.json's lists agree with the table. EXIT_COUNT and
EXIT_SEPARATION block; the dead-end corridors (EGRESS_DEAD_END) are measured on
every building type by acs_life_safety.dead_ends and told. Each such finding ends
with acs_life_safety.note_ar, which says where its value comes from. A pack's own
finding of a code the JSON lists in "replaced_pack_codes" is kept in shadow.

  review(model, brief, transcription=False, approved=False)
      -> {"blocking", "advisory", "shadow", "checks", "packs", "city"}
  ways_out(model, brief)   (blocking, advisory): the review's own findings on exits and stairs
  pack_of(model, brief)    the pack's name or None
  city_of(model, brief)    the city the plan or its brief names, or None
"""
from __future__ import annotations

import copy
import json
import os
import re

_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "acs_type_review.json")
with open(_PATH, encoding="utf-8") as _f:
    SPEC = json.load(_f)

SHOWN = frozenset(SPEC["blocking"]) | frozenset(SPEC["advisory"])


def _blocks(code):
    """An exit rule's verdict is its row in acs_life_safety.RULES (readiness FB-10)."""
    import acs_life_safety as LS
    return LS.blocks(code) if code in LS.RULES else code in SPEC["blocking"]


BLOCKING = frozenset(code for code in SHOWN if _blocks(code))
ADVISORY = SHOWN - BLOCKING
REPLACED = frozenset(SPEC["replaced_pack_codes"])
# A replaced code checks a row only from the pack that replaces it ("dead_ends").
PACK_CODES = {name: frozenset(c for c in codes if name == "dead_ends" or c not in REPLACED)
              for name, codes in SPEC["pack_codes"].items()}
_MOSQUE = re.compile(SPEC["mosque_words"], re.IGNORECASE)
_LATIN_NOTE = re.compile(r"\s*\((?:[^()]*[A-Za-z][^()]*)\)")
_LABEL = re.compile(r"^\[[^\]]*\]\s*")
_MAX = 64


def _meta(model):
    meta = model.get("meta") if isinstance(model, dict) else None
    return meta if isinstance(meta, dict) else {}


def pack_of(model, brief=""):
    """The typology pack this revision's type takes, or None. The type is the one
    acs_type_scopes.building_type resolves (a program id, a label that names one, else
    the brief's own type), not the raw label (FB-38, D1-13): «مسجد جامع» or "Mosque"
    takes the mosque pack, and a type the generators treat as another takes that
    one's pack (acs_programs.treated_as). A cold store's checks are the warehouse's
    (warehouse_planning.is_warehouse), not a pack."""
    import acs_programs as P
    import acs_type_scopes as TS
    declared = str(_meta(model).get("type") or "").strip().lower()
    type_id = TS.building_type(model, brief)
    if declared == "mosque" or (type_id is None and _MOSQUE.search(str(brief or ""))):
        return "mosque"
    if not type_id:
        return None
    return SPEC["packs"].get(type_id) or SPEC["packs"].get(P.treated_as(type_id))


def _cities():
    """The city names a brief is read for: the mosque pack's table, its Arabic
    aliases and the cities whose qibla depends on the site. «المدينة» alone is
    read only from a stated city field: in a brief it may be «the city»."""
    import acs_typology_mosque as M
    names = set(M.CITY_COORDS) | set(M.CITY_ALIASES.values()) \
        | {k for k in M.CITY_ALIASES if not k.isascii()} | set(SPEC["cities_without_qibla"])
    return sorted(names - set(SPEC["city_words_not_in_briefs"]), key=len, reverse=True)


def city_of(model, brief=""):
    """The city the plan states (its confirmed program, its meta) or the first
    one its brief names as a whole word, else None: never guessed."""
    meta = _meta(model)
    program = meta.get("acs_brief_program") if isinstance(meta.get("acs_brief_program"), dict) else {}
    for value in (program.get("city"), meta.get("city")):
        if isinstance(value, str) and value.strip():
            return value.strip()
    text = str(brief or "")
    found = []
    for name in _cities():
        hit = re.search(_city_words(name), text)
        if hit:
            found.append((hit.start(), -len(name), name))
    return min(found)[2] if found else None


def _city_words(name):
    """A city's name as a whole word, with the letters Arabic joins to it in front
    («بالرياض», «وفي جدة», «للرياض» for «ل» + «الرياض»)."""
    forms = [re.escape(name)]
    if name.startswith("ال"):
        forms.append("ل" + re.escape(name[1:]))
    return r"(?<![ء-ي])(?:[وف]?[بك]?)(?:" + "|".join(forms) + r")(?![ء-ي])"


def _school_gender(brief):
    """The school's pupils as the brief names them; «مختلطة» is a mixed school, and
    «بنين وبنات» (a complex of two schools) is not."""
    for gender, words in SPEC["school_gender_words"].items():
        if re.search(words, str(brief or "")):
            return gender
    return None


# Readiness D1-48 (A10-10): the school pack measured every school as one classroom of
# 30 pupils. The classroom count is the brief check's own row (one reader for the
# requirement row and the pack); the class size is said as «الفصل 25 طالب»، «كل فصل
# فيه 30 طالبًا» or «30 طالبًا في الفصل».
_CLASS_SIZE = re.compile(
    r"(?:(?<![ء-ي])(?:ال|لل|بال|كل\s+|سعه\s+(?:ال)?)(?:فصول|فصل)\S{0,3}\s+(?:[^\d\s،.]+\s+){0,2}?(?P<a>\d{1,2})"
    r"\s+(?:طالب|طالبه|تلميذ|تلميذه|طفل)"
    r"|(?<![\d.])(?P<b>\d{1,2})\s+(?:طالب|طالبه|تلميذ|تلميذه|طفل)\S{0,2}\s+(?:في|ب|ل|لكل)\s*(?:ال)?فصل)")


def _school_counts(brief):
    """{'classrooms': n, 'class_size': n} as far as the brief states them."""
    import acs_brief_check as BC
    out = {}
    for row in BC.extract(str(brief or "")):
        if row.get("metric") == "stated_room_count" and row.get("family") == "classroom" \
                and type(row.get("expected")) is int and row["expected"] > 0:
            out["classrooms"] = row["expected"]
            break
    m = _CLASS_SIZE.search(BC.normal(str(brief or ""))[0])
    size = int(m.group("a") or m.group("b")) if m else 0
    if 5 <= size <= 60:
        out["class_size"] = size
    return out


def _templates(model):
    return {(lv.get("id") or lv.get("template")): lv.get("template")
            for lv in model.get("levels") or [] if isinstance(lv, dict)}


_UNIT = re.compile(r"«[A-Za-z]+_(\d+)»")


def _plain(message):
    """The pack's text as the owner reads it: no «[template/room]» label, no
    parenthesised English role names, the few role words a pack writes in its
    advice in Arabic, and a flat the plan calls «apartment_2» as «2»."""
    text = _LATIN_NOTE.sub("", _LABEL.sub("", str(message or "")))
    for word, arabic in SPEC["words_ar"].items():
        text = text.replace(word, arabic)
    text = _UNIT.sub(lambda m: "«" + m.group(1) + "»", text)
    return re.sub(r"\s{2,}", " ", text).strip()


def _item(code, pack, severity, message, room_ref=None):
    out = {"code": code, "severity": severity, "message": _plain(message), "scope": "type_rules", "pack": pack}
    if isinstance(room_ref, (list, tuple)) and len(room_ref) == 2 and all(isinstance(v, str) for v in room_ref):
        out["room_ref"] = list(room_ref)
    return out


def _same_finding(f):
    """What a pack's finding is about, whatever its figures: its code, storey and room."""
    ref = f.get("room_ref")
    return (f.get("code"), f.get("template"), f.get("storey"), tuple(ref) if isinstance(ref, (list, tuple)) else None)


def pack_options(pack, brief, city=None):
    """What the pack is asked with, as far as the brief states it: a mosque's city, a school's
    pupils. The designer is told the program counted from the same (acs_design_rules)."""
    options = {}
    if pack == "mosque" and city:
        options["city"] = city
    if pack == "school":
        gender = _school_gender(brief)
        if gender:
            options["gender"] = gender
        options.update(_school_counts(brief))
    return options


def _pack_findings(pack, model, brief, city):
    import acs_typology_common as C
    if pack == "healthcare":
        import acs_healthcare_program as HC
        import acs_type_scopes as TS
        typology = HC.typology_of(brief, model) or TS.building_type(model, brief)
        with C.measured_clear(model):
            blocking, advisory = HC.check(model, typology if typology in HC.TYPOLOGIES else "clinic")
    else:
        module = __import__(SPEC["pack_modules"][pack])
        options = pack_options(pack, brief, city)
        with C.measured_clear(model):
            blocking, advisory = module.check(model, options)
        blocking = [dict(f) for f in blocking]
        if (any(f.get("severity") == "error" for f in blocking)
                and C.other_words(model, *(getattr(module, name, None) for name in ("KNOWN_ROLES", "LOADS")))):
            # Audit of 25 Dec 2026: the packs read every word a room goes by. What stops a plan
            # only since its «meeting» is counted as a meeting room is told, not blocked: plans
            # already held keep their approval. Measured apart: a pack's renamed rooms keep
            # their clear sizes by identity.
            with C.measured_clear(model), C.own_words():
                before = {_same_finding(f) for f in module.check(model, options)[0]}
            for f in blocking:
                if f.get("severity") == "error" and _same_finding(f) not in before:
                    f["severity"] = "advisory"
    out = [_item(f.get("code"), pack, f.get("severity") or "advisory", f.get("message"), f.get("room_ref"))
           for f in list(blocking) + list(advisory) if isinstance(f, dict)]
    for item in out:
        if item["code"] in REPLACED:
            item["replaced"] = True          # kept in shadow (review): another check measures it
    return out


def _lived_in(model, brief, type_id):
    """True when the review knows the building as homes: by its type, or, with no
    type, by the rooms people live in (acs_residential_access.residential) in a
    building that reads as no other use."""
    if type_id in SPEC["life_safety_residential_types"]:
        return True
    if type_id is not None:
        return False
    import acs_residential_access as A
    return A.residential(model) and A.dwelling_kind(model, brief) != A.NON_DWELLING


def _safety_model(model, type_id, brief=""):
    """The plan as acs_life_safety reads it: one the review knows as homes is read
    as residential (one villa as a villa, which keeps one stair), and one it knows as
    a store or a factory by the brief alone as that, for this check only."""
    import acs_life_safety as LS
    import warehouse_planning as WP
    read = None
    if not LS._residential(model) and _lived_in(model, brief, type_id):
        read = "villa" if type_id == "villa" else "residential"
    elif not WP.is_warehouse(model) and WP.is_warehouse({"meta": {"type": type_id}}):
        read = type_id
    return dict(model, meta=dict(_meta(model), type=read)) if read else model


def _life_safety(model, skip, type_id, brief=""):
    import acs_life_safety as LS
    return _safety_items(model, LS.check(_safety_model(model, type_id, brief)), skip, "life_safety")


def _safety_items(model, found, skip=(), pack="life_safety"):
    """acs_life_safety findings as review items, each ending with where its rule's
    value comes from (acs_life_safety.note_ar, readiness FB-10)."""
    import acs_life_safety as LS
    templates = _templates(model)
    out = []
    for f in found:
        if f.get("code") in skip:
            continue
        template = templates.get(f.get("level"))
        ref = [template, f["room"]] if isinstance(template, str) and isinstance(f.get("room"), str) else None
        message = " ".join(part for part in (str(f.get("ar") or "").strip(), LS.note_ar(f.get("code"))) if part)
        out.append(_item(f.get("code"), "dead_ends" if f.get("code") == "EGRESS_DEAD_END" else pack,
                         "error" if f.get("blocking") else "advisory", message, ref)
                   | ({"stairless": f["stairless"]} if f.get("stairless") else {}))
    return out


def _dwelling(model, brief):
    import acs_dwelling_zoning as DZ
    blocking, advisory = DZ.check(model, brief)
    out = []
    for f in list(blocking) + list(advisory):
        rooms = f.get("rooms") if isinstance(f.get("rooms"), list) else []
        ref = [f["template"], rooms[0]] if isinstance(f.get("template"), str) and rooms and isinstance(rooms[0], str) else None
        message = str(f.get("ar") or "")
        if f.get("code") in SPEC["assumption_codes"] and not f.get("ruled_out") and not f.get("unclear"):
            message = message.rstrip() + " " + SPEC["assumption_ar"]
        item = _item(f.get("code"), "dwelling_zoning", "error" if f.get("blocking") else "advisory", message, ref)
        if isinstance(f.get("ruled_out"), str):
            # FB-04: a storey the brief rules out («بدون قبو»، «مابي قبو») drawn anyway: the
            # owner's requirement, not a planning assumption; it blocks (review below).
            item["ruled_out"] = f["ruled_out"]
            if isinstance(f.get("ask"), dict):      # his words, read by a machine: he is asked about it
                item["ask"] = f["ask"]
        out.append(item)
    return out


def findings(model, brief=""):
    """(packs that ran, every finding of them, unclassified), on a copy of ``model``."""
    import acs_type_scopes as TS
    model = copy.deepcopy(model)
    type_id = TS.building_type(model, brief)
    pack = pack_of(model, brief)
    city = city_of(model, brief)
    ran, found = [], []
    if pack:
        found += _pack_findings(pack, model, brief, city)
        ran.append(pack)
    # A cold store is checked as a warehouse (FB-38): warehouse_planning holds the
    # exits of every type of the industrial domain (warehouse_planning.is_warehouse).
    import acs_programs as P
    industrial = (P.PROGRAMS.get(type_id) or {}).get("domain") == "industrial"
    import acs_life_safety as LS
    if type_id not in SPEC["life_safety_skip_types"] and not industrial:
        skip = set(SPEC["life_safety_skip_codes"])
        if pack in SPEC["packs_with_storey_exits"]:
            skip |= set(SPEC["life_safety_storey_exit_codes"])
        found += _life_safety(model, skip, type_id, brief)
        ran.append("life_safety")
    else:
        # Readiness FB-10 (D1-64): the dead-end corridors on every type; a warehouse's
        # exits are warehouse_planning's, its office block's corridors are measured here.
        found += _safety_items(model, LS.dead_ends(model), (), "dead_ends")
        if industrial or type_id in SPEC["life_safety_skip_types"]:
            # The stairs of its storeys above the ground, which warehouse_planning does not count: told.
            above = [dict(f, blocking=False) for f in LS.check(_safety_model(model, type_id, brief))
                     if f["code"] == "EXIT_COUNT"]
            found += _safety_items(model, above)
            ran += ["stairs_above"] * bool(above)      # named, so the review shows it
    # Its row reads checked only where a storey's common corridor was measured.
    if LS.dead_ends_measured(_safety_model(model, type_id, brief)):
        ran.append("dead_ends")
    if type_id in SPEC["dwelling_types"]:
        found += _dwelling(model, brief)
        ran.append("dwelling_zoning")
    if pack == "mosque":
        found = [_qibla_text(f, city) for f in found]
    return ran, found, city


def _qibla_text(item, city):
    """A city named whose qibla the table cannot give (Makkah: it depends on the site)."""
    if item["code"] == "MOSQUE_QIBLA_UNKNOWN" and city:
        return dict(item, message=SPEC["qibla_city_unknown_ar"] % city)
    return item


def _rooms(model):
    for floor in (model.get("floors") or {}).values() if isinstance(model, dict) else ():
        for room in (floor.get("rooms") if isinstance(floor, dict) else None) or []:
            if isinstance(room, dict):
                yield room


def _role_set(name):
    """A role set a row names as "module.NAME" (acs_type_review.json rows)."""
    module, _, attr = name.rpartition(".")
    return frozenset(getattr(__import__(module), attr))


def checks(model, ran):
    """The acs_type_scopes check codes whose rows this review now looks at: a row
    counts when a pack that ran gives one of its shown codes, every code it
    "needs" comes from a pack that ran, and, where the row names roles, the plan
    has a room of one of them (see rows_note in acs_type_review.json)."""
    import acs_healthcare_program as HC
    roles = set()
    for room in _rooms(model):
        role = str(room.get("role") or "").strip().lower()
        roles |= {role, HC.role_of(role)}
    given = set()
    for p in ran:
        given |= PACK_CODES.get(p, frozenset())
    out = []
    for row in SPEC["rows"].values():
        if not set(row["codes"]) & SHOWN & given:
            continue
        if not set(row.get("needs") or ()) <= given:
            continue
        wanted = set(row.get("roles") or ())
        for name in row.get("role_sets") or ():
            wanted |= _role_set(name)
        if wanted and not roles & wanted:
            continue
        out.append(row["check"])
    return sorted(set(out))


def review(model, brief="", transcription=False, approved=False):
    """The type rules of one revision, classified. Never raises on a malformed
    plan: the review's own geometry checks refuse it. ``transcription`` no longer
    changes what blocks (FB-01, D1-89); it is kept for the callers."""
    ran, found, city = findings(model, brief)
    blocking, advisory, shadow, seen = [], [], [], set()
    for item in found:
        key = (item["code"], item["message"])
        if key in seen:              # a floor template on several storeys: once
            continue
        seen.add(key)
        code = item["code"]
        if code not in SHOWN or item.pop("replaced", False):
            shadow.append(item)
        elif (code in BLOCKING or item.get("ruled_out")) and item["severity"] == "error" \
                and not approved:
            blocking.append(dict(item, severity="error"))
        else:
            item.pop("ask", None)
            advisory.append(dict(item, severity="advisory"))
    return {"blocking": blocking[:_MAX], "advisory": advisory[:_MAX], "shadow": shadow[:_MAX],
            "checks": checks(model, ran), "packs": ran, "city": city}


# The findings of a revision's review that are about its ways out and the size of its stairs.
_WAYS_OUT = frozenset({"EGRESS_EXITS_SHORT", "EXIT_COUNT", "EXIT_SEPARATION", "ROOM_EXITS", "EGRESS_DEAD_END",
                       "STAIR_ROOM_SHORT", "STAIR_FIT", "STAIR_FLIGHT_FITTED"})


def ways_out(model, brief="", requirements=None):
    """(blocking, advisory): what the review says of this plan's exits and stairs, for the notes a
    design is saved with and for its checks file. One reading: the audit of 25 Dec 2026 found a
    hall of 600 m2 warned of 215 people in a design whose review counted 67 and approved it,
    because the notes came from acs_life_safety.check alone, which knows no building's own count."""
    import acs_life_safety as LS
    import warehouse_planning as WP
    typed = review(model, brief)
    stairs, stair_notes = LS.stair_review(model)
    egress = [f for f in WP.blocking_findings(model, brief, requirements) if f.get("topic") == "egress"]
    found = [(f, "error") for f in typed["blocking"]] + [(f, "advisory") for f in typed["advisory"]] \
        + [(f, f["severity"]) for f in egress] + [(f, "error") for f in stairs] + [(f, "advisory") for f in stair_notes]
    out = {"error": [], "advisory": []}
    for f, severity in found:
        if f["code"] in _WAYS_OUT or f.get("topic") == "egress":
            out[severity].append({k: v for k, v in f.items() if k != "stairless"})
    return out["error"], out["advisory"]
