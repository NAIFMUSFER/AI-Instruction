"""Plan-first approval boundary for ACS canonical Building JSON.

Headless foundation, not an HTTP authentication or CAD/BIM certification service.
No provider, network, geometry repair, or compiler call occurs in this module.
A trusted in-process verifier must establish topology and vertical circulation
before conceptual approval. Missing verification is never interpreted as PASS.
"""
from __future__ import annotations

import hashlib
import json
import math
import threading
import re
import uuid
from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import cached_property
from datetime import datetime, timezone
from typing import Any, Callable

import acs_room_shape as RS
from acs_plan_scorecard import local_warehouse_shell, measure_plan
from acs_requirement_metrics import CHECKED_ELSEWHERE, METRICS

SCHEMA = "acs.plan-review/1.0"
# The largest canonical building one revision may hold, in compact UTF-8 JSON.
# Live 2026-11-29: a hospital the ACS Designer wrote (35-40 minutes, USD 10)
# was refused at save with INPUT_LIMIT and lost: 900 kB and 50,000 JSON values
# had been sized for the quick generator's plans. Designer models carry every
# door, window, bed and fitting: the pilot villa measured 46 values (566 bytes)
# per room, so 50,000 values stopped a building near 1,000 rooms. 4 MB and
# 400,000 values hold MAX_ROOMS rooms at about 2 kB each. The store, its
# Supabase reads and the review packet are sized from these (acs_plan_store.
# MAX_STORE_BYTES, acs_supabase_plan_store._MAX_RESPONSE_BYTES); request bodies
# keep their own, smaller limits (acs_plan_http.MAX_BODY_BYTES).
MAX_BYTES = 4_000_000
MAX_NODES = 400_000
MAX_DEPTH = 32
MAX_ROOMS = 2048
MAX_LEVELS = 256
MAX_REQUIREMENTS = 512
MAX_REVISIONS = 100
EPS = 1e-7  # numerical tolerance, not a construction/regulatory allowance
_MISSING = object()
_PROVENANCE_ELEMENT_COLLECTIONS = (
    "racks", "docks", "lanes", "stations", "doors", "windows",
    "objects", "points", "furniture", "bays", "chamfers",
)


class PlanError(ValueError):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


class GeometryRefused(PlanError):
    """A plan its drawing cannot be made of, with what stops it: every refusal said «غرف متداخلة، أو خارج
    حدود الأرض» and «جرّب أبعادًا أخرى», of a stair left behind by its storey too (26 Dec 2026).
    ``issues``: the findings that stop it (_geometry); ``reason``: the first one, for the customer."""

    def __init__(self, issues: list[dict], model: dict):
        self.reason = stop_words(issues[0], model)
        self.detail = " ".join("%s %s" % (i.get("code"), i.get("path") or "") for i in issues[:4])
        PlanError.__init__(self, "INVALID_GEOMETRY", "تعذّر رسم المخطط: " + self.reason)

    def checkpoint(self) -> dict:
        """What a written edit's job keeps of it (acs_workspace_service.chat_failure_message)."""
        return {"kind": "geometry_refused", "reason": self.reason}


def canonical(value: Any) -> str:
    """Bounded JSON only; do not coerce missing/invalid values or use defaults."""
    count = 0

    def walk(item: Any, depth: int) -> None:
        nonlocal count
        count += 1
        if depth > MAX_DEPTH or count > MAX_NODES:
            raise PlanError("INPUT_LIMIT", "JSON nesting/node limit exceeded")
        if isinstance(item, dict):
            for key, child in item.items():
                if not isinstance(key, str) or key in {"__proto__", "prototype", "constructor"}:
                    raise PlanError("INVALID_JSON_KEY", "Unsupported JSON key")
                walk(child, depth + 1)
        elif isinstance(item, list):
            for child in item:
                walk(child, depth + 1)
        elif item is not None and type(item) not in (str, int, float, bool):
            raise PlanError("INVALID_JSON_VALUE", "Only JSON values are accepted")
        elif type(item) is float and not math.isfinite(item):
            raise PlanError("NON_FINITE", "A geometry value is not finite")
    try:
        walk(value, 0)
        text = json.dumps(value, sort_keys=True, ensure_ascii=False,
                          separators=(",", ":"), allow_nan=False)
        if len(text.encode("utf-8")) > MAX_BYTES:
            raise PlanError("INPUT_LIMIT", "JSON byte limit exceeded")
        return text
    except (RecursionError, UnicodeError, OverflowError, ValueError) as exc:
        if isinstance(exc, PlanError):
            raise
        raise PlanError("INVALID_JSON_VALUE", "Unsupported JSON representation") from exc


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def _number(value: Any) -> bool:
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except (OverflowError, ValueError):
        return False


def _id(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 160


def vertical_geometry_coverage(model: dict, core_alignment: str) -> dict:
    """تغطية معلنة، لا شرط اعتماد جديد ولا إثبات صلاحية الدرج للمشي.

    PRESENT means dimensioned core objects were declared. It does not establish
    flights, landings, headroom, slab openings or a continuous traversable path.
    The architectural compiler's existing object classifier supplies the kind.
    """
    from acs_arch import _core_kind
    from acs_geometry_contract import core_room, stair_room
    coverage = {'core_alignment': core_alignment, 'physical_traversal': 'NOT_VERIFIED',
                'geometry_scope': 'EXPLICIT_CORE_OBJECTS',
                'geometry': 'NOT_VERIFIED', 'missing_geometry': []}
    levels = model.get('levels')
    valid_levels = isinstance(levels, list) and all(isinstance(level, dict)
        and isinstance(level.get('template'), str) and level['template'] in model['floors']
        for level in levels)
    if not valid_levels:
        return coverage
    levels=[level for level in levels if level.get('kind')!='roof']
    from acs_stairs import has_u_stairs, stair_connections
    connections=[]
    if has_u_stairs(model):
        try:
            connections=stair_connections(model)
        except ValueError as exc:
            coverage['geometry']='MISSING'
            coverage['missing_geometry']=[{'code':str(exc)}]
            return coverage
        coverage['geometry_scope']='EXPLICIT_U_FLIGHTS_AND_LANDINGS'
    missing = []
    unknown = not levels
    def complete(obj):
        return (isinstance(obj, dict) and _core_kind(obj) is not None
                and all(_number(obj.get(k)) for k in ('x', 'y', 'z', 'w', 'd', 'h'))
                and all(obj[k] > 0 for k in ('w', 'd', 'h')))
    def objects_of(room):
        objects = room.get('objects')
        return objects if isinstance(objects, list) else []
    for level in levels if len(levels) > 1 else []:
        floor = model['floors'].get(level['template'], {})
        cores = [r for r in floor.get('rooms', [])
                 if core_room(r)]
        floor_objects = [obj for r in floor.get('rooms', []) for obj in objects_of(r)
                         if isinstance(obj, dict) and _core_kind(obj) is not None]
        if not cores:
            unknown = unknown or not any(complete(obj) for obj in floor_objects)
        for room in cores:
            kind = 'STAIR' if stair_room(room) else 'ELEVATOR_SHAFT'
            represented = any(complete(obj) and _core_kind(obj) == kind for obj in objects_of(room))
            if kind=='STAIR' and connections:
                represented=represented or any(c['target_level_index']==level.get('index') and
                    c['target_room_id']==room.get('id') for c in connections)
            if not represented:
                # عنصر في غرفة أخرى لا يثبت ارتباطه بهذه النواة ولا يثبت غيابه.
                if any(complete(obj) and _core_kind(obj) == kind for obj in floor_objects):
                    unknown = True
                    continue
                missing.append({'level_index': level.get('index'), 'room_id': room.get('id'),
                                'core_id': room.get('core_id'), 'kind': kind})
    coverage['geometry'] = ('NOT_APPLICABLE' if len(levels) == 1 else
                            'MISSING' if missing else 'NOT_VERIFIED' if unknown else 'PRESENT')
    coverage['missing_geometry'] = missing
    return coverage


def _room_index(model: dict) -> dict[tuple[str, str], dict]:
    out = {}
    for template, floor in (model.get("floors") or {}).items():
        for room in floor.get("rooms", []):
            out[(template, room["id"])] = room
    return out


LAYOUT_UNMET = "LAYOUT_UNMET"
_REF_PREFIX = re.compile(r"^\s*\[[^\]]{0,200}\]\s*")


def layout_digest(model: dict) -> str:
    """The room rectangles and storeys a layout's findings were measured on (FB-41)."""
    floors = model.get("floors") if isinstance(model.get("floors"), dict) else {}
    rooms = sorted([str(t), str(r.get("id")), canonical(r.get("rect"))]
                   for t, f in floors.items() if isinstance(f, dict)
                   for r in (f.get("rooms") or []) if isinstance(r, dict))
    levels = [[l.get("index"), l.get("template")] for l in model.get("levels") or [] if isinstance(l, dict)]
    return digest({"rooms": rooms, "levels": levels})


def layout_unmet_issues(model: dict, requirements: list, brief: str = "") -> list[dict]:
    """The blocking items of meta.acs_layout_unmet (acs_residential_generation.unmet_stamp):
    one per finding the kept layout did not clear, each in plain Arabic, a requirement in
    the owner's own words. Nothing once the rooms are no longer the ones measured."""
    meta = model.get("meta") if isinstance(model, dict) else None
    kept = meta.get("acs_layout_unmet") if isinstance(meta, dict) else None
    if not isinstance(kept, dict) or kept.get("layout") != layout_digest(model):
        return []
    said = {r.get("id"): r for r in requirements or [] if isinstance(r, dict)}
    floors = model.get("floors") if isinstance(model.get("floors"), dict) else {}
    storey = {}
    for level in model.get("levels") or []:
        if isinstance(level, dict) and isinstance(level.get("template"), str) and isinstance(level.get("name"), str):
            storey.setdefault(level["template"], level["name"])
    out = []
    for item in (kept.get("findings") or [])[:40]:
        if not isinstance(item, dict) or not isinstance(item.get("code"), str):
            continue
        message = _REF_PREFIX.sub("", str(item.get("message") or "")).strip()[:400]
        ref = item.get("room_ref")
        found = {"code": LAYOUT_UNMET, "severity": "error", "finding": item["code"][:80]}
        req = said.get(item.get("requirement_id"))
        if req is not None:
            words = str(req.get("evidence") or "").strip()[:200]
            text = "لم يتحقق ما طلبته" + (" «%s»" % words if words else "") + (": " + message if message else ".")
            found["requirement_id"] = req.get("id")
            from acs_brief_check import from_words
            if from_words(req):
                found["ask"] = _asked_row(model, req, "لم يتحقق في توزيع الغرف", "أقبل توزيع الغرف كما في التصميم", brief)
        elif isinstance(ref, list) and len(ref) == 2:
            room = next((r for r in ((floors.get(ref[0]) or {}).get("rooms") or [])
                         if isinstance(r, dict) and r.get("id") == ref[1]), {})
            name = str(room.get("name") or ref[1])[:80]
            text = "«%s»%s: %s" % (name, " في " + storey[ref[0]] if ref[0] in storey else "",
                                   message or "بقيت فيه ملاحظة لم يصححها التصحيح التلقائي.")
            found["room_ref"] = [str(ref[0]), str(ref[1])]
        else:
            text = message or "بقيت في توزيع الغرف ملاحظة لم يصححها التصحيح التلقائي."
        found["message"] = "لم يجتز توزيع الغرف الفحص بعد التصحيح، فحُفظ مسودة غير قابلة للاعتماد — " + text
        out.append(found)
    return out


def _structure(model: Any) -> None:
    """Reject ambiguous identities before revisions, locks, or checks are recorded."""
    if not isinstance(model, dict) or not isinstance(model.get("floors"), dict):
        raise PlanError("INVALID_MODEL", "Building.floors must be an object")
    levels = model.get("levels")
    if isinstance(levels, list) and len(levels) > MAX_LEVELS:
        raise PlanError("INPUT_LIMIT", "Too many levels for this review boundary")
    total = 0
    for template, floor in model["floors"].items():
        if not _id(template) or not isinstance(floor, dict) or not isinstance(floor.get("rooms"), list):
            raise PlanError("INVALID_MODEL", "Each template needs an explicit rooms array")
        seen = set()
        for room in floor["rooms"]:
            total += 1
            if not isinstance(room, dict) or not _id(room.get("id")) or room["id"] in seen:
                raise PlanError("AMBIGUOUS_ROOM_ID", "Missing or duplicate room identity")
            seen.add(room["id"])
    if total > MAX_ROOMS:
        raise PlanError("INPUT_LIMIT", "Too many rooms for this review boundary")


def _provenance_requirement_ids(requirements: list[dict]) -> set[str]:
    """Return only unambiguous requirement ids and validate optional external ids.

    General Program defects remain review findings.  This admission helper is
    deliberately narrower: it rejects only provenance metadata that would make
    an explicit canonical entity→requirement link ambiguous or untraceable.
    """
    counts = Counter(
        row.get("id") for row in requirements
        if isinstance(row, dict) and _id(row.get("id"))
    )
    valid = set()
    for row in requirements:
        if not isinstance(row, dict):
            continue
        rid = row.get("id")
        if not _id(rid) or counts[rid] != 1:
            continue
        source_id = row.get("source_id", _MISSING)
        if source_id is not _MISSING and not _id(source_id):
            raise PlanError("INVALID_PROVENANCE_SOURCE_ID",
                            "Requirement source_id must be a non-empty bounded identity")
        valid.add(rid)
    return valid


def _validate_requirement_links(entity: dict, requirement_ids: set[str], *, nested: bool) -> None:
    raw = entity.get("requirement_ids", _MISSING)
    if raw is _MISSING:
        return
    if (not isinstance(raw, list) or any(not _id(rid) for rid in raw)
            or len(raw) != len(set(raw)) or any(rid not in requirement_ids for rid in raw)):
        raise PlanError("INVALID_PROVENANCE_LINK",
                        "requirement_ids must be unique stable ids of unambiguous requirements")
    if nested and raw and not _id(entity.get("id")):
        raise PlanError("AMBIGUOUS_PROVENANCE_TARGET",
                        "Linked nested canonical elements require a stable explicit id")


def _validate_provenance_links(model: dict, requirements: list[dict]) -> None:
    """Fail closed before history records malformed explicit provenance links."""
    requirement_ids = _provenance_requirement_ids(requirements)
    for floor in model["floors"].values():
        for room in floor["rooms"]:
            _validate_requirement_links(room, requirement_ids, nested=False)
            for collection in _PROVENANCE_ELEMENT_COLLECTIONS:
                items = room.get(collection)
                if not isinstance(items, list):
                    continue
                for item in items:
                    if isinstance(item, dict):
                        _validate_requirement_links(item, requirement_ids, nested=True)
                        if collection in RS.FEATURE_KEYS:
                            # A bay's or chamfer's own doors and windows.
                            for key in RS.OPENING_KEYS:
                                for opening in (item.get(key) if isinstance(item.get(key), list) else []):
                                    if isinstance(opening, dict):
                                        _validate_requirement_links(opening, requirement_ids, nested=True)


def non_rectangular_message(room: dict) -> str:
    """The owner's words for a room drawn non-rectangular («polygon»): the room as the plan
    names it, that ACS draws rooms as rectangles only for now, and what to do."""
    name = room.get("name") if isinstance(room.get("name"), str) else ""
    name = name.strip()[:60]
    who = "الغرفة «%s» مرسومة" % name if name else "في المخطط غرفة مرسومة"
    return (who + " بشكل غير مستطيل، ويرسم ACS الغرف حاليًا مستطيلات فقط، فلا تُعتمد هذه النسخة. "
            "ارسم هذه الغرفة مستطيلًا أو قسّمها إلى مستطيلات، ثم ارفع المخطط من جديد أو أعد الطلب.")


# What each finding of this check says. A job keeps the code alone (acs_workspace_service), never a
# room's name or its geometry, so it reads these; the review names the room and reads ROOM_MESSAGES.
GEOMETRY_MESSAGES = {
    "AREA_EXCEEDS_SITE": "مجموع مساحات الفراغات التي ولّدها النظام أكبر من مساحة الموقع. لا يكفي تغيير مواقعها؛ يلزم مراجعة أحجام الفراغات والتوزيع.",
    "SITE_NOT_SPECIFIED": "أبعاد الموقع في المخطط الناتج غير محددة أو غير صالحة.",
    "DIMENSION_NOT_SPECIFIED": "بعض ارتفاعات المبنى أو سماكات الجدران في المخطط الناتج غير محددة أو غير صالحة.",
    "LEVELS_NOT_SPECIFIED": "المخطط الناتج لا يحدد الأدوار.",
    "INVALID_LEVEL": "تعريف الأدوار أو ربطها بالمخططات غير صالح.",
    "INVALID_LEVEL_ELEVATION": "منسوب أحد الأدوار ليس رقمًا صالحًا.",
    "NO_OCCUPIED_LEVEL": "المخطط الناتج سطح فقط، ولا دور تحته.",
    "UNREFERENCED_TEMPLATE": "يوجد مخطط دور غير مرتبط بأدوار المبنى.",
    "EMPTY_TEMPLATE": "أحد مخططات الأدوار لا يحتوي فراغات.",
    "INVALID_RECT": "أبعاد أحد الفراغات في المخطط الناتج غير صالحة.",
    "OUTSIDE_SITE": "يوجد فراغ خارج حدود الأرض في المخطط الناتج.",
    "UNRESOLVED_SPACE": "لم يكتمل تخطيط بعض الفراغات؛ لم تُعتمد الأبعاد البديلة.",
    # The job keeps this code only, never the room's name (the review's own finding names it).
    "UNSUPPORTED_NON_RECTANGULAR_SPACE": "في المخطط غرفة مرسومة بشكل غير مستطيل، ويرسم ACS الغرف حاليًا مستطيلات فقط، "
                                         "فلم تُحفظ النسخة. ارسم تلك الغرفة مستطيلًا أو قسّمها إلى مستطيلات، "
                                         "ثم ارفع المخطط من جديد أو أعد الطلب.",
    "ROOM_OVERLAP": "توجد غرف أو فراغات متداخلة في المخطط الناتج.",
    "INVALID_ROOM_FEATURE": "في إحدى الغرف بروز أو شطف أبعاده أو موضعه غير صالح.",
    "FEATURE_OUTSIDE_SITE": "بروز إحدى الغرف يخرج عن حدود الأرض في المخطط الناتج.",
    "FEATURE_OVERLAP": "بروز إحدى الغرف يتداخل مع غرفة أخرى في المخطط الناتج.",
    "NON_FINITE_MEASUREMENT": "تعذّر حساب قياسات صالحة للمخطط الناتج.",
    "EMPTY_MODEL": "المخطط الناتج لا يحتوي مخططات أدوار.",
    "ADDITIONAL_ISSUES_OMITTED": "بقيت ملاحظات أخرى لم تُعرض هنا. صحّح المعروض منها ثم راجع النسخة من جديد.",
}
# The same findings about one room or one storey, with what to do: %s is the room beside it.
ROOM_MESSAGES = {
    "INVALID_RECT": "مقاسه أو موضعه ناقص أو غير صالح. اكتب طوله وعرضه في تعديل مكتوب، أو احذفه.",
    "OUTSIDE_SITE": "يخرج عن حدود الأرض. أزِحه إلى داخلها أو صغّره.",
    "UNRESOLVED_SPACE": "لم يكتمل تخطيطه، ومقاسه المرسوم مؤقت. اكتب مقاسه في تعديل مكتوب، أو احذفه.",
    "FEATURE_OUTSIDE_SITE": "بروزه يخرج عن حدود الأرض. قلّل عمق البروز أو أزِح الغرفة.",
    "ROOM_OVERLAP": "يتداخل مع «%s» في الدور نفسه. أزِح أحدهما أو صغّره حتى يتلامس جداراهما.",
    "FEATURE_OVERLAP": "يتداخل مع «%s» عند البروز. قلّل عمق البروز أو أزِح إحدى الغرفتين.",
}


def stop_words(issue: dict, model: dict) -> str:
    """A finding of _geometry in one sentence for a customer who has no review to open: the room and its
    storey by their names, never «[template/room]»."""
    from acs_storey_names import floors_text, said_name
    words = str(issue.get("message") or "في المخطط خلل يمنع رسمه. أعد طلبك بتغيير واحد في كل مرة.")
    lead = re.match(r"\[([^/\]]+)/([^\]]+)\]\s*", words)
    if not lead:
        return words
    template, room_id = lead.groups()
    room = next((r for r in model["floors"][template]["rooms"] if r["id"] == room_id), {})
    at = [l["index"] for l in model["levels"] if l.get("template") == template]
    return "«%s»%s: %s" % (said_name(room)[:60], " في " + floors_text(at, model) if at else "", words[lead.end():])


def _level_fault(level: Any, seen: set, model: dict) -> str:
    """What is wrong with one storey of the list, by its name, and what to do."""
    from acs_storey_names import floor_name, own_name, storey_name
    if not isinstance(level, dict):
        return "أحد أدوار المبنى بلا اسم ولا رقم ولا غرف. اطلب بتعديل مكتوب حذفه، أو اكتب اسمه وغرفه."
    index = level.get("index")
    name = storey_name(level, model["levels"]) if type(index) is int or own_name(level, model["levels"]) else "أحد أدوار المبنى"
    if type(index) is not int:
        return name + " بلا رقم يبيّن مكانه بين الأدوار. اطلب بتعديل مكتوب أن يوضع فوق دور تسمّيه أو تحته."
    if index in seen:
        same = floor_name(index)
        return ("في التصميم دوران كلاهما %s" % same if name == same else "%s يحمل رقم دور آخر، وهو رقم %s" % (name, same)) \
            + ". اطلب بتعديل مكتوب ترتيب الأدوار واحدًا فوق الآخر، أو حذف المكرر."
    return name + " بلا مخطط: لا غرف مرسومة له. اطلب بتعديل مكتوب إضافة غرفه، أو حذف الدور."


def _spare_words(rooms: list) -> str:
    """A floor plan no storey uses, told by its rooms: its key is ACS's own."""
    from acs_storey_names import said_name
    if not rooms:
        return "في التصميم مخطط دور فارغ لا يتبع أي دور من أدوار المبنى. اطلب بتعديل مكتوب حذفه."
    named = list(dict.fromkeys("«%s»" % said_name(dict(r, id=None))[:40] for r in rooms))
    return ("في التصميم مخطط دور لا يتبع أي دور من أدوار المبنى، وفيه %s%s. اطلب بتعديل مكتوب أن يُجعل لدور تسمّيه، أو أن يُحذف."
            % ("، ".join(named[:3]), " وغيرها" if len(named) > 3 else ""))


DIMENSION_AR = {"floor_height": "ارتفاعات الأدوار", "wall_h": "ارتفاعات الجدران", "wall_t": "سماكات الجدران"}


def _geometry(model: dict) -> tuple[list[dict], dict]:
    """(issues, metrics). Every issue says in plain Arabic which room or storey and what to do:
    an overlap told by its code alone read «ملاحظة تحتاج المراجعة» (audit, 25 Dec 2026)."""
    from acs_storey_names import floors_text, said_name
    issues: list[dict] = []
    def issue(code, path, message=None, room=None, other=None):
        """``room`` is (template, room); ``other`` the room it runs into."""
        if len(issues) < 256:
            if room is not None and code in ROOM_MESSAGES:
                words = ROOM_MESSAGES[code]
                message = "[%s/%s] %s" % (room[0], room[1]["id"], words % said_name(other)[:60] if other is not None else words)
            message = message or GEOMETRY_MESSAGES.get(code)
            issues.append({"code": code, "path": path, "severity": "error", **({"message": message} if message else {})})
        elif len(issues) == 256:
            issues.append({"code": "ADDITIONAL_ISSUES_OMITTED", "severity": "error",
                           "message": GEOMETRY_MESSAGES["ADDITIONAL_ISSUES_OMITTED"]})
    site = model.get("site")
    w, d = (site.get("w"), site.get("d")) if isinstance(site, dict) else (None, None)
    good_site = all(_number(v) and v > 0 for v in (w, d))
    if not good_site:
        issue("SITE_NOT_SPECIFIED", "/site")
    for key in ("floor_height", "wall_h", "wall_t"):
        v = model.get(key)
        if not _number(v) or v <= 0:
            issue("DIMENSION_NOT_SPECIFIED", "/" + key,
                  DIMENSION_AR[key] + " في هذا المخطط غير محددة أو غير صالحة. اكتبها في تعديل مكتوب.")
    levels = model.get("levels")
    levels_valid = isinstance(levels, list) and bool(levels)
    if not levels_valid:
        issue("LEVELS_NOT_SPECIFIED", "/levels")
        levels = []
    seen, used = set(), set()
    for level in levels:
        if (not isinstance(level, dict) or type(level.get("index")) is not int
                or level["index"] in seen or not _id(level.get("template"))
                or level["template"] not in model["floors"]):
            issue("INVALID_LEVEL", "/levels", _level_fault(level, seen, model))
            levels_valid = False
            if isinstance(level, dict) and _id(level.get("template")):
                used.add(level["template"])     # its rooms belong to it, whatever its number
            continue
        if "elevation" in level and not _number(level["elevation"]):
            issue("INVALID_LEVEL_ELEVATION", "/levels")
            levels_valid = False
        seen.add(level["index"])
        used.add(level["template"])
    areas, room_counts = {}, {}
    for template, floor in model["floors"].items():
        path = "/floors/" + template
        rooms = floor["rooms"]
        if template not in used:
            issue("UNREFERENCED_TEMPLATE", path, _spare_words(rooms))
        if not rooms:
            at = [l["index"] for l in levels if isinstance(l, dict) and l.get("template") == template and type(l.get("index")) is int]
            issue("EMPTY_TEMPLATE", path, floors_text(at, model) + " بلا غرف مرسومة. أضف غرفه في تعديل مكتوب، أو احذف الدور." if at else None)
        valid = []
        for room in rooms:
            ref = path + "/rooms/" + room["id"]
            rect = room.get("rect")
            if (not isinstance(rect, list) or len(rect) != 4
                    or not all(_number(x) for x in rect) or rect[2] <= 0 or rect[3] <= 0):
                issue("INVALID_RECT", ref, room=(template, room))
                continue
            x, z, rw, rd = rect
            outside = good_site and (x < -EPS or z < -EPS or x + rw > w + EPS or z + rd > d + EPS)
            if outside:
                issue("OUTSIDE_SITE", ref, room=(template, room))
            if room.get("acs_unresolved"):
                issue("UNRESOLVED_SPACE", ref, room=(template, room))
            if room.get("polygon") is not None:
                issue("UNSUPPORTED_NON_RECTANGULAR_SPACE", ref, non_rectangular_message(room))
            # Record the shape flag with each room before checking its neighbours.
            shaped = RS.has_shape(room)
            if shaped:
                # Bays and chamfers: the validator's own findings (acs_validate).
                from acs_validate import room_feature_issues
                wrong = room_feature_issues(template, room["id"], room, model)
                if wrong:
                    issue("INVALID_ROOM_FEATURE", ref, " ".join([wrong[0]] + [w.split("] ", 1)[-1] for w in wrong[1:]]))
                box = RS.bounds(room)
                if good_site and not outside and box is not None and (
                        box[0] < -EPS or box[1] < -EPS or box[2] > w + EPS or box[3] > d + EPS):
                    issue("FEATURE_OUTSIDE_SITE", ref, room=(template, room))
            valid.append((room, shaped))
        # Validate shell bounds above. Its walls enclose the zones, but the
        # shell itself contributes no occupied area. Use the scorecard's test.
        shell = local_warehouse_shell(model, template, rooms)
        if shell is not None:
            valid = [(r, flag) for r, flag in valid if r is not shell]
        for i, (room, shaped) in enumerate(valid):
            x, z, rw, rd = room["rect"]
            for other, other_shaped in valid[i + 1:]:
                ox, oz, ow, od = other["rect"]
                if (min(x + rw, ox + ow) - max(x, ox) > EPS
                        and min(z + rd, oz + od) - max(z, oz) > EPS):
                    issue("ROOM_OVERLAP", [template, room["id"], other["id"]], room=(template, room), other=other)
                elif (shaped or other_shaped) and RS.bay_overlap(room, other, EPS) > 0:
                    issue("FEATURE_OVERLAP", [template, room["id"], other["id"]], room=(template, room), other=other)
        areas[template] = sum(r["rect"][2] * r["rect"][3] for r, _ in valid)
        if not _number(areas[template]):
            issue("NON_FINITE_MEASUREMENT", path)
        room_counts[template] = len(rooms) - int(shell is not None)
    if not model["floors"]:
        issue("EMPTY_MODEL", "/floors")
    from acs_stairs import _uses_stair_contract, fault_words, stair_connections, template_scope_aliases, validate_stair_report
    if not issues and _uses_stair_contract(model):
        try:
            template_scope_aliases(model)
            stair_connections(model)
            validate_stair_report(model)
        except ValueError as exc:
            issue(str(exc), '/floors', fault_words(exc, model))
    # A level explicitly declared ``kind: "roof"`` is a roof deck, never an occupied
    # storey (acs_arch reports it the same way). It stays in the model, the plans
    # and the 3D artifact, and is measured separately instead of inflating storey
    # count, space count or room area. Only the explicit kind is honoured here;
    # a template that merely has "roof" in its name keeps its previous treatment.
    roof_levels = [l for l in levels if l.get("kind") == "roof"] if levels_valid else []
    occupied_levels = [l for l in levels if l.get("kind") != "roof"] if levels_valid else []
    if levels_valid and roof_levels and not occupied_levels:
        issue("NO_OCCUPIED_LEVEL", "/levels")
    total_area = sum(areas[l["template"]] for l in occupied_levels) if levels_valid and not issues else None
    if total_area is not None and not _number(total_area):
        issue("NON_FINITE_MEASUREMENT", "/levels")
        total_area = None
    metrics = {
        "level_count": len(occupied_levels) if levels_valid else None,
        "space_instance_count": sum(room_counts[l["template"]] for l in occupied_levels) if levels_valid else None,
        "roof_level_count": len(roof_levels) if levels_valid else None,
        "roof_deck_rect_area_m2": (sum(areas[l["template"]] for l in roof_levels)
                                   if levels_valid and not issues else None),
        # This is NOT GFA/NFA: it is the sum of non-overlapping canonical rect areas.
        "space_rect_area_m2": total_area,
        "gross_floor_area_m2": None, "net_floor_area_m2": None, "efficiency": None,
    }
    if total_area is not None and RS.features_present(model):
        # What bays add and chamfers take away, on the wall centrelines as the rects
        # are measured; the rect area above keeps its documented scope.
        delta = 0.0
        for level in occupied_levels:
            for room in model["floors"][level["template"]]["rooms"]:
                if RS.has_shape(room):
                    parts = RS.area_parts(room)
                    delta += parts["bay_area"] - parts["chamfer_area"]
        metrics["space_shape_delta_m2"] = delta
    return issues, metrics


def _unfinished(what: str, approved: bool = False) -> dict:
    """The note of a check that could not finish: never read as a check that passed. It
    blocks, and is only told on a version approved before."""
    return {"code": "VERIFICATION_UNAVAILABLE", "severity": "advisory" if approved else "error",
            "message": "لم يكتمل فحص " + what + " لهذا المخطط" + ("" if approved else "، فلا يُعتمد قبل اكتماله")
            + ". حدّث الصفحة لإعادة المراجعة، وإن بقي ذلك فاطلب التعديل الأخير بصياغة أخرى."}


def _pilotis_parking(model: dict) -> bool:
    """Only a server-stamped plot-rules block declares a pilotis parking floor."""
    meta = model.get("meta")
    rules = meta.get("acs_plot_rules") if isinstance(meta, dict) else None
    parking = rules.get("parking") if isinstance(rules, dict) else None
    return isinstance(parking, dict) and parking.get("placement") == "pilotis"


def _level_unit_ids(model: dict, levels: list) -> list[set]:
    """The flat ids drawn on each occupied storey, in storey order."""
    return [{room.get("unit_id") for room in model["floors"][level["template"]]["rooms"] if _id(room.get("unit_id"))}
            for level in levels]


def _dwelling_links(model: dict, levels: list) -> dict:
    """Review 95: {(storey, unit_id): (storey - 1, unit_id)} for each drawn upper part of a
    dwelling over several floors (a duplex) of the revision's confirmed program. Plans
    tell flats apart by their ids on each floor only, so the program's continuation
    says which drawn flats are one dwelling (acs_floor_program.plan_links). Empty
    without a confirmed program or a duplex in it: every flat counts as before."""
    meta = model.get("meta")
    if not isinstance(meta, dict) or meta.get("acs_brief_program") is None:
        return {}
    from acs_floor_program import plan_links, stamped_program
    program = stamped_program(model)
    return plan_links(program, _level_unit_ids(model, levels)) if program is not None else {}


def _plot_footprint(model: dict) -> bool:
    meta = model.get("meta")
    rules = meta.get("acs_plot_rules") if isinstance(meta, dict) else None
    return isinstance(rules, dict) and isinstance(rules.get("building_footprint"), list)


def recorded_land(model: dict) -> dict:
    """The land a plan whose site is its building records beside it ({"w", "d"} in
    meta.acs_plot, written by the manifests and the generation), else {}."""
    meta = model.get("meta")
    land = meta.get("acs_plot") if isinstance(meta, dict) else None
    return land if isinstance(land, dict) else {}


def land_axis(model: dict, metric: str, value, expected, most=False) -> str:
    """The side of the plan ("w" along x, "d" along z) a land's or a building's stated
    width or depth is measured on. A land's width is its side along the street: beside an
    east or west street that side runs north-south, so the width may stand on z and the
    depth on x (a warehouse's land «عرضها على الشارع الغربي 50 م وعمقها 80 م»): the side
    nearer to what was stated is taken. Without such a street the width is x.
    ``value(axis)``: what the plan holds there; ``most``: a smaller one holds too."""
    own, other = ("w", "d") if "_width_" in metric else ("d", "w")
    site = model.get("site")
    from acs_site_features import street_sides

    def miss(axis):
        found = value(axis)
        if not (_number(found) and _number(expected)):
            return math.inf
        return max(0.0, found - expected) if most else abs(found - expected)
    beside = any(side in ("E", "W") for side in street_sides(site))
    return other if beside and miss(other) < miss(own) else own


def _room_extent(model: dict, axis: int):
    """Largest occupied-storey extent of the room rectangles along x (2) or z (3)."""
    out = None
    for level in model.get("levels") or []:
        if not isinstance(level, dict) or level.get("kind") == "roof":
            continue
        rects = [r.get("rect") for r in (model["floors"].get(level.get("template")) or {}).get("rooms", [])]
        rects = [r for r in rects if isinstance(r, list) and len(r) == 4 and all(_number(v) for v in r)]
        if rects:
            lo = min(r[axis - 2] for r in rects)
            hi = max(r[axis - 2] + r[axis] for r in rects)
            out = hi - lo if out is None else max(out, hi - lo)
    return out


# FE-2 (2026-12-08): a confirmed requirement the plan misses was shown with no
# words at all. Every REQUIREMENT_MISMATCH now says what was asked and what the
# plan holds, in the owner's language.
def _shown_value(value, unit):
    if unit == "count" and float(value).is_integer():
        return "%d" % value
    if unit == "ratio":
        return ("%.1f" % (value * 100)).rstrip("0").rstrip(".") + "٪"
    text = ("%.2f" % value).rstrip("0").rstrip(".")
    return text + {"m": " م", "m2": " م²"}.get(unit, "")


def _row_label(model, r):
    """What a program row counts or measures, in the owner's language, with its storey."""
    from acs_brief_check import _PLURAL, FAMILIES
    from acs_residential_access import ROLE_AR
    metric = r.get("metric")
    spec = METRICS.get(metric) if isinstance(METRICS.get(metric), dict) else {}
    label = spec.get("label_ar") if isinstance(spec.get("label_ar"), str) else ""
    if not label or label == metric:
        label = "متطلب مؤكد"
    for unit_words in (" (م²)", " (م)"):
        label = label.removesuffix(unit_words)
    role = r.get("role")
    if _id(role):
        if metric in ("room_count", "room_count_by_level") and role in _PLURAL:
            label = _PLURAL[role]
        else:
            # The kind's Arabic name, else the plan's own name for a room of it;
            # never the role's id («crossdock»), which is not the owner's word.
            words = FAMILIES[role][2] if role in FAMILIES else ROLE_AR.get(role)
            if words is None:
                import re
                named = [re.sub(r"\s*[0-9\u0660-\u0669]+$", "", str(room.get("name") or "").strip())
                         for floor in (model.get("floors") or {}).values() if isinstance(floor, dict)
                         for room in floor.get("rooms") or []
                         if isinstance(room, dict) and room.get("role") == role]
                words = next((n for n in named if n and not re.fullmatch(r"[A-Za-z0-9_.#:@ -]+", n)), None)
            label += (" «%s»" % words[:60]) if words else " من النوع المطلوب"
    level = r.get("level")
    if type(level) is int:
        from acs_storey_names import floor_name
        label += " في " + floor_name(level)
    template = r.get("template")
    floor = (model.get("floors") or {}).get(template) if _id(template) else None
    if isinstance(floor, dict) and isinstance(floor.get("name"), str) and floor["name"].strip():
        label += " في «%s»" % floor["name"].strip()[:60]
    return label


def _mismatch_message(model, r, actual, minimum=False, maximum=False):
    """«عدد الحمامات ودورات المياه: المتطلب المؤكد 2، وفي التصميم 0.», in the words
    acs_workspace_service.mismatch_message and acs_brief_check use."""
    label = _row_label(model, r)
    unit = (METRICS.get(r.get("metric")) or {}).get("unit")
    who = "طلبتَ" if r.get("source") == "requested" else "المتطلب المؤكد"
    want = _shown_value(r.get("expected"), unit) + (" على الأقل" if minimum else " على الأكثر" if maximum else "")
    return "%s: %s %s، وفي التصميم %s." % (label, who, want, _shown_value(actual, unit))


def _understood_row(model, r):
    """What a row of the program asks for, short: «4 شقق في كل دور»، «عرض الأرض 20 م»، «دوران»."""
    from acs_brief_check import _ASK_COUNTS, METRICS as BRIEF_METRICS, counted, storeys_said, understood
    metric, n = r.get("metric"), r.get("expected")
    if metric in BRIEF_METRICS and metric not in METRICS:
        return understood(r)
    if not _number(n):
        return _row_label(model, r)
    unit = (METRICS.get(metric) or {}).get("unit")
    if metric in ("site_width_m", "site_depth_m", "building_width_m", "building_depth_m"):
        return "%s %s %s" % ("عرض" if "_width_" in metric else "عمق", "الأرض" if metric.startswith("site") else "المبنى", _shown_value(n, "m"))
    if type(n) is int:
        if metric == "level_count":
            return storeys_said(n)
        if metric in ("unit_count", "unit_count_per_level"):
            return counted(n, "unit") + " في كل دور" * (metric != "unit_count")
        kind = {"dock_count": "dock", "ensuite_bedroom_count": "bedroom", "ensuite_bedroom_count_by_level": "bedroom"}.get(metric, r.get("role"))
        if kind in _ASK_COUNTS and r.get("edge") is None and (
                metric == "dock_count" or metric.startswith(("room_count", "ensuite_bedroom_count"))):
            where = ""
            if type(r.get("level")) is int:
                from acs_storey_names import floor_name
                where = " في " + floor_name(r["level"])
            elif _id(r.get("template")):
                floor = (model.get("floors") or {}).get(r["template"])
                where = " في «%s»" % str((floor.get("name") if isinstance(floor, dict) else None) or r["template"])[:60]
            return (counted(n, kind) + " بحمام خاص على الأقل" * metric.startswith("ensuite")
                    + " في كل شقة" * (metric == "room_count_per_unit") + where)
    bound = " على الأقل" if metric.startswith(("min_", "ensuite")) else " على الأكثر" if metric.startswith("max_") else ""
    return "%s %s%s" % (_row_label(model, r), _shown_value(n, unit), bound)


def _asked_row(model, r, drawn, tick, text):
    """The ``ask`` of a finding on a program row that rests on his words (acs_brief_check.ask_row)."""
    from acs_brief_check import ask_row
    return ask_row(r, {"understood": _understood_row(model, r), "drawn": drawn, "tick": tick,
                       "own": r.get("metric") == "level_count"}, text)


def _drawn_row(model, r, actual):
    """(what the plan has, his tick) of a measured program row."""
    from acs_brief_check import NONE_THERE, is_service_roof, storey_kind, storeys_said, storeys_tick
    metric, n = r.get("metric"), r.get("expected")
    unit = (METRICS.get(metric) or {}).get("unit")
    if metric == "level_count":
        # «دوران وقبو», not «3 أدوار»: a basement, a mezzanine and an annex are named, as he names them.
        kinds = Counter(storey_kind(model, lv) for lv in model["levels"]
                        if isinstance(lv, dict) and lv.get("kind") != "roof" and not is_service_roof(model, lv))
        beside = [word for kind, word in (("basement", "قبو"), ("mezzanine", "ميزانين"), ("roof_annex", "ملحق علوي")) if kinds[kind]]
        if beside and kinds[None]:
            return " و".join([storeys_said(kinds[None])] + beside), "أقبل أدوار المبنى كما في التصميم"
        return storeys_said(actual), storeys_tick(actual, n)
    if not actual:
        return NONE_THERE, "أقبل التصميم كما هو"
    drawn = _shown_value(actual, unit)
    return (drawn + {"unit_count_per_level": " في كل دور", "room_count_per_unit": " في كل شقة"}.get(metric, ""),
            "أقبل %s بدل %s" % (drawn, _shown_value(n, unit)) if n else "وجودها في التصميم يناسبني")


def _program(model: dict, text: str, requirements: list[dict]) -> list[dict]:
    from acs_brief_check import flats_drawn as told_flats, from_words
    issues = []
    def issue(code, rid, message=None, told=None):
        """``told``: (what the plan has, his tick) of a miss of the row ``r``: a row that rests on
        his words is asked about, it does not stop the approval."""
        item = {"code": code, "requirement_id": rid, "severity": "error"}
        if message:
            item["message"] = message[:1000]
        if told and from_words(r):
            item["ask"] = _asked_row(model, r, *told, text)
        issues.append(item)
    if not requirements:
        issue("PROGRAM_NOT_CONFIRMED", None)
        return issues
    seen = set()
    rooms = _room_index(model)
    levels = model.get("levels") if isinstance(model.get("levels"), list) else []
    # Programme requirements (storeys, units, rooms per level) describe occupied
    # storeys; an explicit roof level is not one of them.
    levels = [lv for lv in levels if not (isinstance(lv, dict) and lv.get("kind") == "roof")]
    instances = Counter(lv.get("template") for lv in levels
                        if isinstance(lv, dict) and isinstance(lv.get("template"), str))
    # The scorecard is deterministic and reads only canonical geometry/explicit
    # operational data. Unknown measurements stay None rather than being guessed.
    scorecard = measure_plan(model)
    warehouse_metrics = scorecard["metrics"] if scorecard["typology"] == "warehouse" else None
    # B10: in a villa with rental flats «عدد الشقق» counts the flats; the owner's own
    # dwelling (acs_villa_program.owner_unit) is not one of them.
    owner = None
    if any(isinstance(r, dict) and r.get("metric") in {"unit_count", "unit_count_per_level", "room_count_per_unit"}
           for r in requirements):
        from acs_residential_access import VILLA_WITH_UNITS, dwelling_kind
        try:
            if dwelling_kind(model, text, requirements) == VILLA_WITH_UNITS:
                from acs_villa_program import owner_unit
                owner = owner_unit(model, text, requirements)
        except (AttributeError, KeyError, TypeError):
            owner = None
    # One pass per template/role, not requirements × levels × all room objects.
    counts = Counter()
    from acs_brief_check import FAMILIES as _FAMILIES, in_family as _in_family
    from acs_brief_check import _STAFF_WC_ROLES, _UNNAMED_ROLES
    _NAMELESS_ROLES = _UNNAMED_ROLES | _STAFF_WC_ROLES
    from acs_stairs import template_scope_aliases
    try:
        aliases=template_scope_aliases(model)
    except ValueError as exc:
        issue(str(exc),None)
        return issues
    # A staff room drawn as a bedroom («غرفة السائق») is counted as the staff room it is,
    # never as one of the family's bedrooms (FV-1, acs_brief_check.counted_role).
    from acs_brief_check import counted_role
    for (template, _), room in rooms.items():
        n = instances[template]
        counts[(None, None)] += n
        for selector in {template}|aliases.get(template,set()):
            counts[(selector, None)] += n
        if _id(room.get("role")):
            role = counted_role(room)
            counts[(None, role)] += n
            for selector in {template}|aliases.get(template,set()):
                counts[(selector, role)] += n
        # FE-2: a room whose role names no kind of its own counts as the kind its
        # own name says, as the brief check counts it (acs_brief_check.in_family): a
        # generated warehouse WC is role 'staff' named «دورة مياه». A name that says
        # two kinds counts as neither.
        own = str(room.get("role") or "").strip().lower()
        if own in _NAMELESS_ROLES:
            kinds = [family for family in _FAMILIES if family != own and _in_family(room, family)]
            if len(kinds) == 1:
                counts[(None, kinds[0])] += n
                for selector in {template}|aliases.get(template,set()):
                    counts[(selector, kinds[0])] += n
    building_axes = {r.get("metric") for r in requirements if isinstance(r, dict)} & {"building_width_m", "building_depth_m"}
    for r in requirements:
        rid = r.get("id") if isinstance(r, dict) else None
        if not isinstance(r, dict) or not _id(rid) or rid in seen:
            issue("INVALID_REQUIREMENT", rid)
            continue
        seen.add(rid)
        source, expected = r.get("source"), r.get("expected")
        evidence = r.get("evidence")
        source_span = r.get("source_span", _MISSING)
        if source_span is not _MISSING:
            span_valid = (
                isinstance(source_span, dict)
                and set(source_span) == {"start", "end"}
                and type(source_span.get("start")) is int
                and type(source_span.get("end")) is int
                and 0 <= source_span["start"] < source_span["end"] <= len(text)
            )
            if not span_valid:
                issue("INVALID_SOURCE_SPAN", rid)
            elif (not isinstance(evidence, str)
                  or text[source_span["start"]:source_span["end"]] != evidence):
                issue("SOURCE_SPAN_MISMATCH", rid)
        if source not in ("requested", "inferred", "unknown"):
            issue("INVALID_PROVENANCE", rid)
        elif source == "requested" and (not isinstance(evidence, str) or not evidence.strip() or evidence not in text):
            issue("MISSING_SOURCE_EVIDENCE", rid)
        elif source == "inferred" and r.get("confirmed") is not True:
            issue("INFERENCE_NOT_CONFIRMED", rid)
        if source == "unknown" or expected is None:
            issue("REQUIREMENT_NOT_SPECIFIED", rid)
            continue
        kind = r.get("metric")
        if kind in CHECKED_ELSEWHERE:
            continue  # the owner's brief numbers and room decisions: checked in review() (acs_brief_check, the verifier)
        if kind not in METRICS:
            issue("REQUIREMENT_METRIC_NOT_SUPPORTED", rid)
            continue
        actual = _MISSING
        minimum = False
        maximum = False
        uneven = "غير محدد في التصميم", "أقبل التصميم كما هو"       # said of what cannot be measured
        if kind in ("site_width_m", "site_depth_m"):
            site = model.get("site") if isinstance(model.get("site"), dict) else {}
            valid_expected = _number(expected) and expected > 0
            sized = ("building_width_m" if kind == "site_width_m" else "building_depth_m") in building_axes
            plotted = _plot_footprint(model)      # else a sized building is itself the model's site
            axis = "w" if kind == "site_width_m" else "d"
            if plotted or not sized:
                axis = land_axis(model, kind, site.get, expected, most=sized)
            actual = site.get(axis)
            if sized:
                if plotted:
                    # Plot rules make the site the land; the building stands inside it.
                    maximum = True
                else:
                    # With a confirmed building size the model's site is the building.
                    # Review 48: that the building fits is not the land measured. The
                    # land is the one the plan records beside its building (meta.acs_plot),
                    # which the building must stand on and which must be the land stated.
                    land = recorded_land(model).get(axis)
                    if _number(actual) and _number(land) and land > 0:
                        if actual - EPS > land:
                            # The building is wider (deeper) than the land it records: a fault of
                            # the drawing itself, so no tick answers it, wherever the row was read.
                            issue("REQUIREMENT_MISMATCH" if valid_expected else "INVALID_EXPECTATION", rid,
                                  "%s: المبنى في المخطط %s وهو أكبر من الأرض المسجلة %s." % (
                                      "عرض الموقع" if axis == "w" else "عمق الموقع",
                                      _shown_value(actual, "m"), _shown_value(land, "m")) if valid_expected else None)
                            continue
                        actual = land
                    else:
                        # A revision saved before the land was recorded: the building
                        # must still fit the land stated, as before. It is not blocked
                        # for a land it had no place to record (the owner's saved designs).
                        maximum = True
        elif kind in ("building_width_m", "building_depth_m"):
            site = model.get("site") or {}
            actual = site.get("w" if kind == "building_width_m" else "d") if isinstance(site, dict) else None
            valid_expected = _number(expected) and expected > 0
            if _plot_footprint(model):
                # Plot rules make the site the land; the confirmed building size
                # is then the footprint the rooms must fit inside.
                extent = {"w": _room_extent(model, 2), "d": _room_extent(model, 3)}
                actual = extent[land_axis(model, kind, extent.get, expected, most=True)]
                maximum = True
        elif kind == "building_target_area_m2":
            # Explicit total canonical room-rectangle area across physical levels;
            # this is not gross floor area or a buildable footprint claim.
            actual = scorecard.get("metrics", {}).get("space_rect_area_m2")
            valid_expected = _number(expected) and expected > 0
        elif kind == "level_count":
            from acs_brief_check import is_service_roof
            counted_levels = [lv for lv in levels if not is_service_roof(model, lv)]
            actual = len(counted_levels)
            valid_expected = type(expected) is int and expected > 0
            # FB-05 (D1-39): «مبنى مكاتب 4 أدوار وقبو» is four storeys and a basement, «3 أدوار
            # وميزانين» three and a mezzanine. The brief check counts the storeys without them
            # (acs_brief_check.storeys_drawn); «3 أدوار بما فيها القبو» counts the basement.
            # Either count that is the confirmed one holds.
            if valid_expected and actual != expected:
                from acs_brief_check import storey_kind
                above = [lv for lv in counted_levels if storey_kind(model, lv) not in ("basement", "mezzanine")]
                if len(above) == expected:
                    actual = len(above)
                else:
                    # «فيلا دورين وملحق»: two storeys and the annex his words name, whether the number was
                    # typed or read. One they do not name is a storey more.
                    from acs_brief_check import names_storey_above
                    annexes = [lv for lv in counted_levels if storey_kind(model, lv) == "roof_annex"]
                    if annexes and expected in (actual - len(annexes), len(above) - len(annexes)) and names_storey_above(text):
                        actual = expected
        elif kind in {"unit_count", "unit_count_per_level"}:
            per_level = [len(ids - {owner}) for ids in _level_unit_ids(model, levels)]
            if kind == "unit_count_per_level" and _pilotis_parking(model) and per_level and per_level[0] == 0:
                # The plot rules put parking under the building: the ground
                # storey holds no flats and "per level" means the floors above.
                per_level = per_level[1:]
            # Review 95: a dwelling drawn over two floors (a duplex of the confirmed
            # program) is one flat in the total; per floor it is every flat there.
            if kind == "unit_count" and owner is not None:
                from acs_villa_program import flats_drawn
                actual = flats_drawn(model, owner)
            elif kind == "unit_count_per_level" and owner is not None:
                # Only the storeys the flats are on: the owner's own floors hold none.
                drawn = [n for n in per_level if n]
                actual = drawn[0] if drawn and len(set(drawn)) == 1 else None
            else:
                actual = (sum(per_level) - len(_dwelling_links(model, levels)) if kind == "unit_count"
                          else (per_level[0] if per_level and len(set(per_level)) == 1 else None))
            valid_expected = type(expected) is int and expected > 0
            if actual is None and any(per_level):
                drawn, tick = told_flats([n for n in per_level if n], expected)
                bare = per_level.count(0) if owner is None else 0
                uneven = drawn + ("، ودور بلا شقق" if bare == 1 else "، وأدوار بلا شقق" if bare else ""), tick
        elif kind == "room_count_per_unit":
            role = r.get("role")
            per_dwelling = Counter()
            links = _dwelling_links(model, levels)
            for i, (level, units) in enumerate(zip(levels, _level_unit_ids(model, levels))):
                level_rooms = model["floors"][level["template"]]["rooms"]
                for unit in units - {owner}:
                    # Every part of one dwelling adds to the dwelling's own count.
                    home = (i, unit)
                    while home in links:
                        home = links[home]
                    per_dwelling[home] += sum(room.get("unit_id") == unit and counted_role(room) == role for room in level_rooms)
            unit_counts = list(per_dwelling.values())
            actual = unit_counts[0] if unit_counts and len(set(unit_counts)) == 1 else None
            if actual is None and unit_counts:
                uneven = "من %d إلى %d في الشقة" % (min(unit_counts), max(unit_counts)), "أقبل العدد كما في التصميم"
            valid_expected = type(expected) is int and expected >= 0 and _id(role)
        elif kind == "ensuite_bedroom_count":
            # Bedrooms whose private bathroom opens only into them; unknown
            # (None) before openings exist, never a guessed zero.
            from acs_villa_program import ensuite_bedroom_count
            actual = ensuite_bedroom_count(model)
            valid_expected = type(expected) is int and expected >= 0
            minimum = True
        elif kind in {"room_count_by_level", "ensuite_bedroom_count_by_level"}:
            # One occupied floor of a confirmed per-floor program, counted from
            # the ground floor up (acs_floor_program); an en-suite count is
            # unknown (None) before openings exist, never a guessed zero.
            from acs_floor_program import level_ensuite_count, level_role_count
            level, role = r.get("level"), r.get("role")
            per_role = kind == "room_count_by_level"
            valid_selector = type(level) is int and level >= 0 and (_id(role) if per_role else role is None)
            if valid_selector:
                actual = level_role_count(model, level, role) if per_role else level_ensuite_count(model, level)
            valid_expected = type(expected) is int and expected >= 0 and valid_selector
            minimum = not per_role
        elif kind == "room_count":
            template, role = r.get("template"), r.get("role")
            valid_selector = ((template is None or (_id(template) and template in model["floors"]))
                              and (role is None or _id(role)))
            actual = counts[(template, role)] if valid_selector else None
            valid_expected = type(expected) is int and expected >= 0 and valid_selector
        elif kind == "min_room_area_m2":
            target = r.get("room")
            room = rooms.get(tuple(target)) if isinstance(target, list) and len(target) == 2 and all(isinstance(x, str) for x in target) else None
            rect = room.get("rect") if room else None
            if isinstance(rect, list) and len(rect) == 4 and all(_number(v) for v in rect):
                actual = rect[2] * rect[3]
                # An original template selector retains its physical variants;
                # a later edit to one instance cannot evade the requirement.
                for template, sources in aliases.items():
                    if target[0] in sources:
                        variant=rooms.get((template,target[1]));vrect=variant.get('rect') if variant else None
                        if not isinstance(vrect,list) or len(vrect)!=4 or not all(_number(v) for v in vrect):
                            actual=None;break
                        actual=min(actual,vrect[2]*vrect[3])
            valid_expected = _number(expected) and expected > 0 and room is not None
            minimum = True
        elif kind in {"min_space_area_by_role_m2", "max_space_area_by_role_m2"}:
            role = r.get("role")
            if not _id(role):
                issue("INVALID_REQUIREMENT_SELECTOR", rid)
                continue
            measured = scorecard.get("metrics") if isinstance(scorecard, dict) else None
            by_role = measured.get("space_area_by_role_m2") if isinstance(measured, dict) else None
            complete_area = measured.get("space_rect_area_m2") if isinstance(measured, dict) else None
            # An absent role is a measured zero only when the complete canonical
            # room-rectangle denominator is measurable. Partial geometry stays unknown.
            actual = (by_role.get(role.strip().lower(), 0.0)
                      if isinstance(by_role, dict) and complete_area is not None else None)
            valid_expected = _number(expected) and expected >= 0
            minimum = kind == "min_space_area_by_role_m2"
            maximum = kind == "max_space_area_by_role_m2"
        elif kind in {"min_zone_area_m2", "min_zone_area_ratio", "max_zone_area_ratio",
                      "dock_count", "min_dock_count", "min_dock_count_by_zone_role",
                      "max_dock_count_by_zone_role", "min_rack_group_count",
                      "min_rack_geometric_bay_level_positions", "min_station_count",
                      "min_lane_area_m2", "min_lane_centerline_length_m",
                      "max_lane_centerline_length_m", "max_lane_overlap_area_m2",
                      "max_rack_lane_overlap_area_m2", "max_rack_overlap_area_m2",
                      "max_configured_route_length_m", "min_expansion_reserve_area_m2"}:
            if warehouse_metrics is None:
                issue("REQUIREMENT_METRIC_NOT_APPLICABLE", rid, told=("لا يُقاس في هذا النوع من المباني", "أقبل التصميم كما هو"))
                continue
            if kind == "min_zone_area_m2":
                role = r.get("role")
                if not _id(role):
                    issue("INVALID_REQUIREMENT_SELECTOR", rid)
                    continue
                by_role = warehouse_metrics.get("zone_area_by_role_m2")
                # A partial/invalid plan must not be converted into a partial area.
                actual = (by_role.get(role.strip().lower(), 0.0)
                          if isinstance(by_role, dict)
                          and warehouse_metrics.get("space_rect_area_m2") is not None else None)
                valid_expected = _number(expected) and expected > 0
                minimum = True
            elif kind in {"min_zone_area_ratio", "max_zone_area_ratio"}:
                role = r.get("role")
                if not _id(role):
                    issue("INVALID_REQUIREMENT_SELECTOR", rid)
                    continue
                by_role = warehouse_metrics.get("zone_area_ratio_by_role")
                # Zero for an absent role is valid only when the complete measured
                # denominator exists; incomplete geometry must remain unmeasurable.
                actual = (by_role.get(role.strip().lower(), 0.0)
                          if isinstance(by_role, dict)
                          and warehouse_metrics.get("space_rect_area_m2") is not None else None)
                valid_expected = _number(expected) and 0.0 <= expected <= 1.0
                minimum = kind == "min_zone_area_ratio"
                maximum = kind == "max_zone_area_ratio"
            elif kind in {"dock_count", "min_dock_count"}:
                edge = r.get("edge")
                if edge is not None and (not _id(edge) or edge.upper() not in {"N", "S", "E", "W"}):
                    issue("INVALID_REQUIREMENT_SELECTOR", rid)
                    continue
                valid_expected = type(expected) is int and expected >= 0
                minimum = kind == "min_dock_count"
                if edge is None:
                    actual = warehouse_metrics.get("dock_count")
                else:
                    by_edge = warehouse_metrics.get("dock_count_by_edge")
                    total = warehouse_metrics.get("dock_count")
                    actual = by_edge.get(edge.upper(), 0) if isinstance(by_edge, dict) else None
                    # A dock group with no edge may stand on any wall: the count on one
                    # wall is then unknown, not the classified count (review 69). Only a
                    # minimum the classified docks already meet is measured.
                    unplaced = (total - sum(by_edge.values())
                                if actual is not None and type(total) is int else None)
                    if unplaced != 0 and not (minimum and valid_expected and actual is not None
                                              and actual >= expected):
                        actual = None
            elif kind in {"min_dock_count_by_zone_role", "max_dock_count_by_zone_role"}:
                role = r.get("role")
                if not _id(role):
                    issue("INVALID_REQUIREMENT_SELECTOR", rid)
                    continue
                by_role = warehouse_metrics.get("dock_count_by_zone_role")
                # An absent role is a measured zero only when every explicit non-zero
                # dock count has an unambiguous canonical owning zone role.
                actual = by_role.get(role.strip().lower(), 0) if isinstance(by_role, dict) else None
                valid_expected = type(expected) is int and expected >= 0
                minimum = kind == "min_dock_count_by_zone_role"
                maximum = kind == "max_dock_count_by_zone_role"
            elif kind == "min_rack_group_count":
                actual = warehouse_metrics.get("rack_group_count")
                valid_expected = type(expected) is int and expected >= 0
                minimum = True
            elif kind == "min_rack_geometric_bay_level_positions":
                # This is a geometric planning count only: explicit rack run/bay/row
                # and declared level geometry. It is not usable or load-rated capacity.
                actual = warehouse_metrics.get("rack_geometric_bay_level_positions")
                valid_expected = type(expected) is int and expected >= 0
                minimum = True
            elif kind == "min_station_count":
                actual = warehouse_metrics.get("station_count")
                valid_expected = type(expected) is int and expected >= 0
                minimum = True
            elif kind == "min_expansion_reserve_area_m2":
                # The scorecard establishes zero only when the canonical warehouse
                # room collection is fully inspectable and no expansion reserve is
                # declared. Missing/invalid reserve geometry stays None and therefore
                # fails closed as REQUIREMENT_NOT_MEASURABLE below.
                actual = warehouse_metrics.get("expansion_reserve_area_m2")
                valid_expected = _number(expected) and expected >= 0
                minimum = True
            elif kind == "max_configured_route_length_m":
                route_id = r.get("route_id")
                if not _id(route_id):
                    issue("INVALID_REQUIREMENT_SELECTOR", rid)
                    continue
                by_id = warehouse_metrics.get("configured_route_length_by_id_m")
                # A named route is never inferred or treated as measured zero. The
                # scorecard fails the full configured-route set closed when any
                # route geometry is malformed, so missing/partial data remains unknown.
                actual = by_id.get(route_id.strip()) if isinstance(by_id, dict) else None
                valid_expected = _number(expected) and expected >= 0
                maximum = True
            elif kind == "max_lane_overlap_area_m2":
                kind_a, kind_b = r.get("kind_a"), r.get("kind_b")
                if (not _id(kind_a) or not _id(kind_b)
                        or kind_a.strip().lower() == kind_b.strip().lower()):
                    issue("INVALID_REQUIREMENT_SELECTOR", rid)
                    continue
                pair = "|".join(sorted((kind_a.strip().lower(), kind_b.strip().lower())))
                by_pair = warehouse_metrics.get("lane_overlap_area_by_kind_pair_m2")
                actual = by_pair.get(pair, 0.0) if isinstance(by_pair, dict) else None
                valid_expected = _number(expected) and expected >= 0
                maximum = True
            elif kind == "max_rack_lane_overlap_area_m2":
                lane_kind = r.get("kind")
                if not _id(lane_kind):
                    issue("INVALID_REQUIREMENT_SELECTOR", rid)
                    continue
                by_kind = warehouse_metrics.get("rack_lane_overlap_area_by_lane_kind_m2")
                actual = by_kind.get(lane_kind.strip().lower(), 0.0) if isinstance(by_kind, dict) else None
                valid_expected = _number(expected) and expected >= 0
                maximum = True
            elif kind == "max_rack_overlap_area_m2":
                actual = warehouse_metrics.get("rack_overlap_area_m2")
                valid_expected = _number(expected) and expected >= 0
                maximum = True
            elif kind in {"min_lane_centerline_length_m", "max_lane_centerline_length_m"}:
                lane_kind = r.get("kind")
                if not _id(lane_kind):
                    issue("INVALID_REQUIREMENT_SELECTOR", rid)
                    continue
                by_kind = warehouse_metrics.get("lane_centerline_length_by_kind_m")
                # An absent lane kind is a measured zero only when every declared
                # lane has complete explicit orientation/geometry. Partial totals
                # remain unknown rather than being treated as zero.
                actual = by_kind.get(lane_kind.strip().lower(), 0.0) if isinstance(by_kind, dict) else None
                valid_expected = _number(expected) and expected >= 0
                minimum = kind == "min_lane_centerline_length_m"
                maximum = kind == "max_lane_centerline_length_m"
            else:
                lane_kind = r.get("kind")
                if not _id(lane_kind):
                    issue("INVALID_REQUIREMENT_SELECTOR", rid)
                    continue
                by_kind = warehouse_metrics.get("lane_area_by_kind_m2")
                actual = by_kind.get(lane_kind.strip().lower(), 0.0) if isinstance(by_kind, dict) else None
                valid_expected = _number(expected) and expected > 0
                minimum = True
        else:
            issue("REQUIREMENT_METRIC_NOT_SUPPORTED", rid)
            continue
        if not valid_expected:
            issue("INVALID_EXPECTATION", rid)
        elif actual is _MISSING or actual is None or not _number(actual):
            issue("REQUIREMENT_NOT_MEASURABLE", rid, told=uneven)
        elif minimum and actual + EPS < expected:
            issue("REQUIREMENT_MISMATCH", rid, _mismatch_message(model, r, actual, minimum=True), _drawn_row(model, r, actual))
        elif maximum and actual - EPS > expected:
            issue("REQUIREMENT_MISMATCH", rid, _mismatch_message(model, r, actual, maximum=True), _drawn_row(model, r, actual))
        elif not minimum and not maximum and abs(actual - expected) > EPS:
            issue("REQUIREMENT_MISMATCH", rid, _mismatch_message(model, r, actual), _drawn_row(model, r, actual))
    return issues


@dataclass(frozen=True)
class Revision:
    id: str
    number: int
    parent_id: str | None
    model_json: str
    requirements_json: str
    brief: str
    note: str
    locked_rooms: tuple[tuple[str, str], ...]
    created_at: str

    @property
    def model(self) -> dict:
        return json.loads(self.model_json)  # every caller receives a detached copy

    @property
    def model_hash(self) -> str:
        return hashlib.sha256(self.model_json.encode("utf-8")).hexdigest()

    @cached_property
    def content_hash(self) -> str:
        # Every field is an immutable string or tuple of this frozen revision, so
        # the hash is computed once per object, not on each of the ~20 reads of
        # one workspace view. A revision that fails canonical() raises each time.
        return digest({"model": self.model, "requirements": json.loads(self.requirements_json),
                       "brief": self.brief, "locks": [list(x) for x in self.locked_rooms]})


# ── what is asked once before approval ───────────────────────────────────────
# What he put in a box, pressed or decided holds, and so do the rules of building. What a machine
# read in his sentences can be read wrongly: when the plan differs from it, the finding stays in the
# review's issues with ``ask`` (acs_brief_check.ask), and he approves the plan by accepting it.
def holding(findings) -> list:
    """The findings that stop the approval, whatever he accepts."""
    return [item for item in findings if not isinstance(item.get("ask"), dict)]


def _told_only(findings) -> list:
    """Findings made advice: nothing is asked about a thing that is only told."""
    return [{k: v for k, v in dict(item, severity="advisory").items() if k != "ask"} for item in findings]


def _subject(issue, row):
    """(what a finding of his words is about, the number asked for or None when the finding does not
    say it), or None: two findings of one subject and one number say one thing."""
    code, metric, n = issue.get("code"), row.get("metric"), row.get("expected")
    level = row.get("level") if type(row.get("level")) is int else None
    if code == "SITE_STALL_COUNT":
        return "stalls", None
    if code == "WAREHOUSE_DOCKS_FEWER_THAN_STATED":
        return "docks", None
    if code == LAYOUT_UNMET or not metric:
        return None
    if metric == "stated_parking_count":
        return "stalls", n
    if metric in ("stated_dock_count", "dock_count") and row.get("edge") is None:
        return "docks", n
    if metric in ("level_count", "stated_level_max"):
        return "storeys", n
    if metric in ("stated_units_per_level", "unit_count_per_level"):
        return ("flats", level), n
    if metric in ("stated_room_count", "room_count", "room_count_by_level") and row.get("template") is None:
        kind = row.get("family") or row.get("role")
        return (("rooms", kind, level), n) if kind else None
    return None


def _said_once(issues, rows) -> list:
    """``issues`` without the asked findings another one already says: the same requirement kept with
    the layout, the parking he wrote measured by the brief check and by the site, a storey count and
    its limit. The one that holds stays, then the one he ruled out, then the one with his words."""
    by_id = {r.get("id"): r for r in rows if isinstance(r, dict)}
    rank = lambda i: (0 if not i.get("ask") else 1 if i["ask"]["held_out"] else 2 if i["ask"]["said"] else 3)
    subjects = [_subject(i, by_id.get(i.get("requirement_id")) or {}) for i in issues]
    bare = lambda said: re.sub(r"(?<!\w)ال(?=\w{2})", "", str(said))      # «غرفة السائق 3 × 4 م» and «غرفة سائق»
    gone = set()
    for a, issue in enumerate(issues):
        ask = issue.get("ask")
        if not isinstance(ask, dict):
            continue
        for b, other in enumerate(issues):
            if a == b or b in gone:
                continue
            same = (issue.get("code") == LAYOUT_UNMET and issue.get("requirement_id") == other.get("requirement_id")
                    and other.get("code") != LAYOUT_UNMET)
            if subjects[a] and subjects[b] and subjects[a][0] == subjects[b][0]:
                n, m = subjects[a][1], subjects[b][1]
                same = same or not other.get("ask") or n is None or m is None or n == m
            twice = isinstance(other.get("ask"), dict) and issue.get("code") == other.get("code") and all(
                ask[k] == other["ask"][k] for k in ("said", "understood", "drawn")) and not issue.get("requirement_id")
            if (same or twice) and (rank(other), b) < (rank(issue), a):
                gone.add(a)
                break
            # «مسبح 4 × 8 م» and «مسبح», none drawn: one missing thing, said with the size he gave it.
            if ask["drawn"].startswith("لا ") and isinstance(other.get("ask"), dict) \
                    and other["ask"]["drawn"] == ask["drawn"] and other["ask"]["tick"] == ask["tick"] \
                    and bare(other["ask"]["understood"]).startswith(bare(ask["understood"]) + " ") and rank(other) <= rank(issue):
                gone.add(a)
                break
    # A land said by its two sides is not asked about again side by side.
    sides = [(r.get("sides") or []) for i in issues if (r := by_id.get(i.get("requirement_id")) or {}).get("metric") == "stated_plot_m"]
    for a, issue in enumerate(issues):
        row = by_id.get(issue.get("requirement_id")) or {}
        if issue.get("ask") and row.get("metric") in ("site_width_m", "site_depth_m") and any(row.get("expected") in s for s in sides):
            gone.add(a)
    return [i for n, i in enumerate(issues) if n not in gone]


def _keyed(content_hash, issues) -> None:
    """Give each asked finding the key he approves it by: this version, this line. The same line of
    another version has another key, and no two of one version have the same."""
    seen = Counter()
    for item in issues:
        if isinstance(item.get("ask"), dict):
            line = [content_hash, item.get("code"), item.get("requirement_id"), item.get("room_ref"), item.get("message")]
            seen[canonical(line)] += 1
            if seen[canonical(line)] > 1:
                line.append(seen[canonical(line)])
            item["ask"] = dict(item["ask"], key=digest(line)[:16])


MAX_ACCEPTED = 128
UNMET_NOT_ACCEPTED = ("لم يُعتمد المخطط بعد: فيه فروق عن وصفك لم تضع علامة أمامها. حدّث الصفحة، ثم اقرأها في "
                      "«اعتماد المخطط» وضع علامة أمامها.")


def valid_accepted(value) -> bool:
    """Is this the list of accepted differences an approval keeps?"""
    text = lambda v, most: isinstance(v, str) and 0 < len(v) <= most
    return isinstance(value, (list, tuple)) and len(value) <= MAX_ACCEPTED and all(
        isinstance(item, dict) and set(item) == {"key", "said", "understood", "drawn"} and text(item["key"], 64)
        and all(item[k] is None or text(item[k], 200) for k in ("said", "understood", "drawn")) for item in value)


@dataclass(frozen=True)
class Approval:
    revision_id: str
    content_hash: str
    model_hash: str
    actor_label: str  # host MUST resolve/authenticate identity; not a verified licence
    approved_at: str
    scope: str = "CONCEPTUAL_DESIGN_ONLY"
    # The differences from his description he accepted, as he read them: {key, said, understood, drawn}.
    accepted: tuple = ()


# What stands on the land beside the building. None of it moves or resizes a room.
ON_THE_LAND = ("features", "garden", "paths", "gates")


def _around_a_room(model: dict) -> dict:
    """What can move or resize a locked room without a word of the room changing: the land, the
    levels, the heights and the wall thicknesses, and every part of the plan this code does not
    know. Not in it: what the server writes beside a plan (``_opening_identity``, the notes and
    counts of ``meta``) and the automatic roof it redraws after every edit; that there is one
    stays in it. A written edit writes those itself, so with them in it every first edit of a
    plan with one locked room was refused after it was paid for (audit 25-12). Nor a storey's
    name: the answer to «هل الدور الأول على شارع؟» is kept in it (acs_plot_rules.take_street_answer)."""
    import acs_roof
    out = {k: v for k, v in model.items() if k not in ("floors", "meta") and not k.startswith("_")}
    if isinstance(out.get("site"), dict):
        out["site"] = {k: v for k, v in out["site"].items() if k not in ON_THE_LAND}
    roofs = acs_roof._auto_roof_levels(model)
    if isinstance(out.get("levels"), list):
        out["levels"] = [{k: v for k, v in level.items() if k != "name"} if isinstance(level, dict) else level
                         for level in out["levels"] if level not in roofs]
    if roofs:
        out["automatic_roof"] = True
    meta = model.get("meta") if isinstance(model.get("meta"), dict) else {}
    out["meta"] = {k: meta[k] for k in ("exterior_wall_t", "interior_wall_t") if k in meta}
    return out


def lock_contents(model: dict, refs) -> str:
    """All a new version may not change while ``refs`` are locked (PlanWorkspace._check_locks)."""
    index = _room_index(model)
    return canonical({"rooms": [index.get(ref) for ref in refs], "around": _around_a_room(model),
                      "floors": [{k: v for k, v in (model["floors"].get(template) or {}).items() if k != "rooms"}
                                 for template in sorted({template for template, _ in refs})]})


# The storeys a review's own brief check already stops the plan for («بدون قبو»): keys of
# acs_brief_check.STOREY_KEYS. The verifier is given the plan alone, so it reads them here.
_ruled_out = ContextVar("acs_plan_review_ruled_out", default=frozenset())


@contextmanager
def _ruling_out(keys):
    token = _ruled_out.set(frozenset(keys))
    try:
        yield
    finally:
        _ruled_out.reset(token)


def ruled_out_here(model):
    """The storeys of ``model`` the brief under review rules out, and whose drawing it already blocks:
    told to be taken out, no note asks for a stair to them (26 Dec 2026)."""
    from acs_brief_check import ruled_storeys
    return ruled_storeys(model, _ruled_out.get()) if _ruled_out.get() else []


class PlanWorkspace:
    """Process-local revision aggregate. Persist externally; no cloud-save claim.

    The verifier is a trusted server-side integration, never client-supplied JSON.
    It returns {scopes:{topology:PASS,vertical_circulation:PASS},issues:[]}.
    No missing verifier or failed check can approve a draft.
    """
    def __init__(self, verifier: Callable[[dict], dict] | None = None):
        self._verifier = verifier
        self._revisions: dict[str, Revision] = {}
        self._approvals: dict[str, Approval] = {}
        self._head: str | None = None
        self._baseline: str | None = None
        # Only authenticated store recovery may grant a larger workspace.
        # The reservation covers unsaved documents and is recomputed on reload.
        self._history_reservation: int | None = None
        self._mutex = threading.RLock()

    @property
    def head(self) -> str | None:
        return self._head

    @property
    def baseline(self) -> str | None:
        return self._baseline

    def get(self, revision_id: str) -> Revision:
        try:
            return self._revisions[revision_id]
        except KeyError as exc:
            raise PlanError("REVISION_NOT_FOUND", "Unknown plan revision") from exc

    def approved(self, revision_id: str) -> bool:
        """True when the owner approved this revision (its review keeps the rules it
        was approved under, acs_residential_access.approved_context)."""
        return revision_id in self._approvals

    def ensure_history_capacity(self, *, tester_edits: bool = True) -> None:
        with self._mutex:
            if len(self._revisions) < MAX_REVISIONS:
                return
            if not tester_edits or self._history_reservation is None:
                raise PlanError("HISTORY_LIMIT", "Archive this workspace before adding revisions")
            if len(self._revisions) >= self._history_reservation:
                raise PlanError("HISTORY_LIMIT", "بلغ سجل هذا المشروع حد الحجم الآمن. نسخك محفوظة. تواصل معنا إذا احتجت إلى مساحة إضافية.")

    def propose(self, model: dict, *, brief: str, requirements: list[dict],
                expected_head: str | None, note: str) -> Revision:
        with self._mutex:
            if expected_head != self._head:
                raise PlanError("STALE_REVISION", "The plan changed; rebase the proposal explicitly")
            self.ensure_history_capacity()
            if not isinstance(brief, str) or not brief.strip() or not isinstance(note, str) or not note.strip():
                raise PlanError("DESCRIPTION_REQUIRED", "Brief and explicit change note are required")
            if not isinstance(requirements, list):
                raise PlanError("INVALID_PROGRAM", "Requirements must be an array")
            if len(requirements) > MAX_REQUIREMENTS:
                raise PlanError("INPUT_LIMIT", "Too many requirements for this review boundary")
            model_json = canonical(model)
            requirements_json = canonical(requirements)
            canonical({"brief": brief, "note": note})
            model = json.loads(model_json)
            requirements = json.loads(requirements_json)
            _structure(model)
            _validate_provenance_links(model, requirements)
            canonical({"model": model, "requirements": requirements, "brief": brief, "note": note})
            locked = ()
            if self._head:
                previous = self.get(self._head)
                locked = previous.locked_rooms
                self._check_locks(previous, model)
            rev = Revision("plan_" + uuid.uuid4().hex, len(self._revisions) + 1,
                           self._head, model_json, requirements_json, brief, note,
                           locked, datetime.now(timezone.utc).isoformat())
            self._revisions[rev.id] = rev
            self._head = rev.id
            return rev

    def withdraw(self, revision_id: str) -> Revision:
        """Take back the head proposal ``revision_id`` before it is saved (FB-15: a
        free repair is tried on a generated plan and the better of the two is kept).
        The head returns to its parent; the proposal is returned for restore()."""
        with self._mutex:
            rev = self._revisions.get(revision_id)
            if rev is None or self._head != revision_id or revision_id in self._approvals:
                raise PlanError("STALE_REVISION", "Only the unsaved head proposal can be withdrawn")
            del self._revisions[revision_id]
            self._head = rev.parent_id
            return rev

    def restore(self, rev: Revision) -> Revision:
        """Put back a proposal withdraw() took, on the head it was made from."""
        with self._mutex:
            if self._head != rev.parent_id or rev.id in self._revisions:
                raise PlanError("STALE_REVISION", "The plan changed; the proposal cannot be restored")
            self._revisions[rev.id] = rev
            self._head = rev.id
            return rev

    def _check_locks(self, previous: Revision, model: dict) -> None:
        old = previous.model
        index = _room_index(model)
        original = _room_index(old)
        for ref in previous.locked_rooms:
            if ref not in index or canonical(index[ref]) != canonical(original[ref]):
                raise PlanError("LOCK_VIOLATION", "A locked room was removed or changed")
        if previous.locked_rooms:
            if canonical(_around_a_room(old)) != canonical(_around_a_room(model)):
                raise PlanError("LOCK_CONTEXT_CHANGED", "The enclosing model context changed")
            for template, _ in previous.locked_rooms:
                a = {k: v for k, v in old["floors"][template].items() if k != "rooms"}
                b = {k: v for k, v in model["floors"][template].items() if k != "rooms"}
                if canonical(a) != canonical(b):
                    raise PlanError("LOCK_CONTEXT_CHANGED", "The enclosing template context changed")

    def set_room_lock(self, room_ref: tuple[str, str], *, locked: bool,
                      expected_head: str) -> Revision:
        with self._mutex:
            if type(locked) is not bool or expected_head != self._head:
                raise PlanError("STALE_REVISION", "Invalid or stale lock operation")
            old = self.get(expected_head)
            if not isinstance(room_ref, tuple) or len(room_ref) != 2 or not all(isinstance(x, str) for x in room_ref) or room_ref not in _room_index(old.model):
                raise PlanError("ROOM_NOT_FOUND", "Lock needs a stable (template, room ID)")
            locks = set(old.locked_rooms)
            if locked:
                locks.add(room_ref)
            else:
                locks.discard(room_ref)
            canonical({"model": old.model, "requirements": json.loads(old.requirements_json),
                       "brief": old.brief, "locks": [list(x) for x in sorted(locks)]})
            # The note is shown to the owner in the version list: name the room,
            # not its (template, id) tuple.
            room = _room_index(old.model)[room_ref]
            name = room.get("name") if isinstance(room.get("name"), str) and room["name"].strip() else room_ref[1]
            rev = self.propose(old.model, brief=old.brief,
                               requirements=json.loads(old.requirements_json), expected_head=expected_head,
                               note=("قفل الفراغ: " if locked else "إلغاء قفل الفراغ: ") + name.strip()[:120])
            # No published revision is mutated; replace this just-created value.
            from dataclasses import replace
            rev = replace(rev, locked_rooms=tuple(sorted(locks)))
            self._revisions[rev.id] = rev
            return rev

    def review(self, revision_id: str) -> dict:
        rev = self.get(revision_id)
        model = rev.model
        geometry_issues, metrics = _geometry(model)
        # The checks that ran on this revision (acs_type_scopes.json "check_codes"):
        # a row of «ما لم نفحصه لهذا النوع» is CHECKED only when one of its checks
        # is listed here, never because of the building type or a setting (B1).
        ran = ["geometry", "program"]
        # The rows as the review holds them (acs_brief_check.current_rows): a brief row
        # whose number is not what its own words say is held to its words. Shown and
        # checked only; the stored rows, and so the version's hashes, do not change.
        from acs_brief_check import current_rows, read_by_ai
        program_issues = _program(model, rev.brief, current_rows(json.loads(rev.requirements_json), rev.brief))
        # Every number the owner's brief states, against the plan (review
        # 2026-12-01 #1, acs_brief_check): a difference blocks, the rest are notes.
        brief_notes, ruled_blocked, ruled_held, brief_rows = [], set(), set(), json.loads(rev.requirements_json)
        if not geometry_issues:
            from acs_brief_check import check as brief_check, rows_for, ABSENT_METRIC, METRICS as BRIEF_METRICS
            brief_blocking, brief_notes = brief_check(model, json.loads(rev.requirements_json), rev.brief)
            program_issues = program_issues + brief_blocking
            ran.append("brief")
            # FB-04: a storey the brief rules out and the design draws, blocked here in the
            # owner's words, is not said a second time by the type rules (UNASKED_*, below).
            # One he is only asked about may stay, so it is no reason to leave another of its
            # checks out: its missing stair still stops the plan (_ruling_out takes the held ones).
            blocked = {i.get("requirement_id") for i in brief_blocking}
            if blocked:
                held = {i.get("requirement_id") for i in holding(brief_blocking)}
                brief_rows = rows_for(brief_rows, rev.brief) + [
                    r for r in brief_rows if isinstance(r, dict) and r.get("metric") not in BRIEF_METRICS]
                ruled = [r for r in brief_rows if r.get("metric") == ABSENT_METRIC and r.get("id") in blocked]
                ruled_blocked = {r.get("key") for r in ruled}
                ruled_held = {r.get("key") for r in ruled if r.get("id") in held}
        issues = geometry_issues + program_issues
        # A room read from the owner's drawing whose drawn shape is not its saved
        # rectangle (an L, or a box cut back over its neighbour) waits for him:
        # saved as a draft, never approvable as it is (review 2026-11-30, #2).
        from acs_plan_read_repair import shape_findings
        issues.extend(shape_findings(model))
        # Bays and chamfers: checked above like every room (acs_room_shape.check_room),
        # and since room shapes stage 3 drawn truly by the sheets, the 3D model and the
        # IFC, so a plan with them is approved like any other (the hold
        # ROOM_FEATURE_OUTPUT_PENDING is gone; old stored reviews may still name it).
        scopes = {"rectangular_geometry": "FAIL" if geometry_issues else "PASS",
                  "program": "FAIL" if holding(program_issues) else "PASS",
                  "topology": "NOT_VERIFIED", "vertical_circulation": "NOT_VERIFIED",
                  "regulatory_compliance": "NOT_VERIFIED", "structural_safety": "NOT_VERIFIED"}
        # A plan read from the owner's file (server-stamped receipt) is approved
        # as a disclosed transcription: notes that need doors it does not show
        # are advisory there, and unproven paths stay NOT_VERIFIED, not FAIL.
        from acs_validate import transcribed
        transcription = transcribed(model)
        approved = rev.id in self._approvals
        notes, stairless = [], []
        if self._verifier is not None and not geometry_issues:
            try:
                # The revision's own brief tells a villa from an apartment building. A
                # version the owner approved keeps the room minimums it was approved
                # under: what only the newer table finds is a note there (B13).
                from acs_residential_access import approved_context, dwelling_context
                with dwelling_context(rev.brief, json.loads(rev.requirements_json)), \
                        approved_context(self.approved(revision_id)), _ruling_out(ruled_held):
                    evidence = self._verifier(model)
                if digest(model) != rev.model_hash:
                    raise PlanError("MUTATING_VERIFIER", "Verifier must not rewrite the plan")
                if not isinstance(evidence, dict) or not isinstance(evidence.get("issues"), list):
                    raise PlanError("INVALID_VERIFICATION", "Missing verification evidence")
                for key in ("topology", "vertical_circulation"):
                    state = (evidence.get("scopes") or {}).get(key)
                    if state not in ("PASS", "FAIL", "NOT_VERIFIED"):
                        raise PlanError("INVALID_VERIFICATION", "Unknown scope result")
                    scopes[key] = state
                for item in evidence["issues"]:
                    if not isinstance(item, dict) or not _id(item.get("code")):
                        raise PlanError("INVALID_VERIFICATION", "Malformed issue")
                issues.extend(evidence["issues"])
                stairless = evidence.get("stairless") or []
                notes = evidence.get("advisories") or []
                if not isinstance(notes, list) or any(
                        not isinstance(item, dict) or not _id(item.get("code")) for item in notes):
                    raise PlanError("INVALID_VERIFICATION", "Malformed advisory")
                if "basement" in ruled_held:        # no advice to add a stair to a basement that may not stay
                    notes = [item for item in notes if item["code"] != "BASEMENT_WITHOUT_STAIR"]
                ran.append("topology")
            except Exception:
                notes = []
                scopes["topology"] = scopes["vertical_circulation"] = "NOT_VERIFIED"
                issues.append(_unfinished("الأبواب والممرات والأدراج"))
        # Floor no room covers, and what an edit broke against its parent revision
        # (an emptied gap, a warehouse vehicle door narrowed below the minimum):
        # live QA E-5/E-9 had both pass as topology PASS (acs_plan_integrity).
        if not geometry_issues:
            from acs_plan_integrity import review_findings
            parent = self._revisions.get(rev.parent_id) if rev.parent_id else None
            try:
                integrity = review_findings(rev.model_json, parent.model_json if parent is not None else None)
                ran.append("integrity")
            except Exception:
                integrity, told = [], approved or bool(transcription)
                missed = _unfinished("الفراغات المتروكة بين الغرف", told)
                if told:
                    notes = list(notes) + [missed]
                else:
                    issues.append(missed)
            if integrity and transcription:
                # The owner's own drawing is read as drawn: shown, never blocking.
                notes = list(notes) + [dict(item, severity="advisory") for item in integrity]
            elif integrity:
                issues.extend(integrity)
                scopes["topology"] = "FAIL"
        # Plot rules (setbacks, parking, Saudi residential basics) exist only on
        # revisions generated with them; older revisions review as before.
        meta = model.get("meta")
        plot = meta.get("acs_plot_rules") if isinstance(meta, dict) else None
        advisories = []
        if plot is not None:
            if geometry_issues:
                scopes["plot_rules"] = "NOT_VERIFIED"
            else:
                from acs_plot_rules import check as plot_check
                blocking, advisories = plot_check(model, plot, rev.brief)
                issues.extend(blocking)
                if not any(item.get("code") == "PLOT_RULES_INVALID" for item in blocking):
                    ran.append("plot_rules")
                scopes["plot_rules"] = "FAIL" if holding(blocking) else "PASS"
        elif not geometry_issues:
            # Review 2026-12-01 #8: every residential revision is measured, against
            # the defaults when nothing was stated (told, not blocking).
            from acs_plot_rules import default_check
            blocking, advisories = default_check(model, rev.brief, json.loads(rev.requirements_json), transcription,
                                                 ran=ran)
            issues.extend(blocking)
        # An upper storey's door onto a fall blocks a plan of any type, whatever path it came
        # by (audit 2026-12-25): the plot rules above ask it of the plans that carry them.
        if not geometry_issues:
            from acs_plot_rules import fall_findings, open_edge_notes, street_door_notes
            if "plot_rules" not in ran:
                issues.extend(fall_findings(model, rev.brief))
            advisories = advisories + street_door_notes(model, rev.brief) + open_edge_notes(model)
        # Review 2026-12-01 #9: a ground floor with no exterior door, and a room of
        # a plan read from the owner's file that no drawn door reaches, block.
        # #6: a stair room too small for its stair, or a flight drawn narrower, is told.
        # FE-1 (2026-12-08): the stair drawn in a stair room below the code minimum,
        # without a floor landing at its foot, or with a door onto its flights blocks,
        # as an opening collision or a missing way in does (acs_life_safety.stair_review);
        # on the owner's own drawing it is told.
        # Round 6: a back yard the brief asked for with no ground-floor door onto it is told.
        # Review 52: a ramp whose written slope its drawn run and rise do not give is told.
        if not geometry_issues:
            from acs_residential_access import entry_findings
            from acs_life_safety import stair_review
            from acs_plot_rules import back_yard_note
            from acs_site_features import STALL_FIX, access_findings, slope_notes, undrawn_notes
            issues.extend(entry_findings(model, transcription))
            # FB-12: the revision's own brief tells a stair several dwellings share
            # from a villa's, and a version the owner approved is told what a newer
            # stair rule finds (acs_residential_access contexts, as the verifier above).
            from acs_residential_access import approved_context, dwelling_context
            with dwelling_context(rev.brief, json.loads(rev.requirements_json)), \
                    approved_context(self.approved(revision_id)):
                stair_blocking, stair_notes = stair_review(model, transcription)
            issues.extend(stair_blocking)
            ran.append("stair_review")
            # His wishes as a pattern finds them in his words: none where an AI read them, for its rows are his list.
            wishes = "" if read_by_ai(brief_rows) else rev.brief
            advisories = (advisories + stair_notes + back_yard_note(model, wishes)
                          + slope_notes(model.get("site")) + undrawn_notes(model.get("site")))
            access = access_findings(model.get("site"), wishes, transcription or self.approved(revision_id), model)
            said = {row.get("message") for row in issues + brief_notes}  # the brief check's own words, said once
            # So is a count of his that the AI's reading made a note: it quotes the same words.
            quoted = lambda row: "ask" in row and any(
                row["message"].removesuffix(STALL_FIX).rstrip(". ") in str(note.get("message")) for note in brief_notes)
            access = [row for row in access if row["message"] not in said and not quoted(row)]
            issues.extend(row for row in access if row["severity"] == "error")
            advisories.extend(row for row in access if row["severity"] == "advisory")
        # One villa or house: separate bedrooms, bathrooms per storey, guest WC,
        # kitchen and majlis (acs_villa_program). Apartment revisions are unchanged.
        # Malformed geometry already blocks; the dwelling is then not read.
        # B10: a villa with rental flats reviews the owner's dwelling as a villa and
        # each flat for a kitchen and a bathroom (acs_villa_program.units_check).
        single = with_units = False
        if not geometry_issues:
            requirements = json.loads(rev.requirements_json)
            from acs_residential_access import SINGLE_DWELLING, VILLA_WITH_UNITS, dwelling_kind
            kind = dwelling_kind(model, rev.brief, requirements)
            single, with_units = kind == SINGLE_DWELLING, kind == VILLA_WITH_UNITS
            # What only the plan's type says makes the villa program advice (26 December 2026).
            typed = single and dwelling_kind(model, rev.brief, requirements, by_type=False) != SINGLE_DWELLING
        if single or with_units:
            from acs_villa_program import check as villa_check, owner_unit, units_check
            if single:
                blocking, advice = villa_check(model, rev.brief, requirements, plot=plot)
            else:
                owner = owner_unit(model, rev.brief, requirements)
                blocking, advice = (villa_check(model, rev.brief, requirements, plot=plot, unit=owner)
                                    if owner is not None else ([], []))
                flat_blocking, flat_advice = units_check(model, rev.brief, requirements, owner)
                blocking, advice = blocking + flat_blocking, advice + flat_advice
            if transcription or typed:
                # The owner's own drawing is read, not designed here: livability
                # notes are shown, and the owner decides what to change.
                advice = _told_only(blocking) + advice
                blocking = []
            issues.extend(blocking)
            advisories = advisories + advice
            scopes["dwelling_program"] = "FAIL" if holding(blocking) else "PASS"
            ran.append("villa_program")
        # Livable flats in an apartment building (acs_apartment_quality): the
        # living room against the bedrooms, room proportions, flats balanced on
        # a floor and a lift from four storeys. Advisory notes; the owner's own
        # drawing (a transcription) is read, not judged here.
        apartment_notes = []
        if not geometry_issues and not single and not transcription:
            from acs_apartment_quality import applies as apartment_applies, check as apartment_check
            apartment_notes = apartment_check(model, rev.brief, requirements)
            advisories = advisories + apartment_notes
            if apartment_applies(model, rev.brief, requirements):
                ran.append("apartment_quality")
        if not geometry_issues and not transcription:
            from acs_apartment_quality import narrow_ways
            advisories = advisories + narrow_ways(model, apartment_notes)
        # A confirmed step-01 program (acs_brief_reader) is checked floor by
        # floor: rooms, floors drawn alike, target sizes and wet stacks
        # (acs_floor_program). Revisions without one review as before.
        brief_program = meta.get("acs_brief_program") if isinstance(meta, dict) else None
        if brief_program is not None:
            from acs_brief_reader import usable
            program = usable(brief_program)
            if program is None:
                issues.append({"code": "BRIEF_PROGRAM_INVALID", "severity": "error",
                               "message": "برنامج الأدوار المحفوظ مع هذه النسخة غير صالح؛ أعد التوليد من بطاقة البرنامج."})
                scopes["brief_program"] = "FAIL"
            elif geometry_issues:
                scopes["brief_program"] = "NOT_VERIFIED"
            else:
                from acs_floor_program import check as program_check
                blocking, advice = program_check(model, program, json.loads(rev.requirements_json))
                issues.extend(blocking)
                advisories = advisories + advice
                scopes["brief_program"] = "FAIL" if blocking else "PASS"
                ran.append("floor_program")
        # Readiness D1-25: a bathroom, WC, laundry or kitchen with half its area or more over
        # a majlis, a living or dining room or a bedroom of the storey below is told in every
        # review, whatever the type or the path the plan came by (acs_floor_program.wet_over_dry):
        # ACS's own planning note, never blocking.
        if not geometry_issues:
            from acs_floor_program import wet_over_dry
            advisories = advisories + wet_over_dry(model)
        # Warehouse planning dimensions (dock frontage and spacing, staging, truck
        # court for the brief's trucks, clear height, rack aisles, a building on its
        # plot line with no stated setback): review notes measured from the plan,
        # never blocking. Its exits (readiness FB-10) are blocking_findings': the
        # walk to a personnel exit, their number for the floor's people, and a
        # plan with none block where acs_life_safety.RULES says so.
        warehouse_notes, warehouse_topics = [], set()
        if not geometry_issues:
            from warehouse_planning import check as warehouse_check
            warehouse_notes = warehouse_check(model, json.loads(rev.requirements_json), rev.brief,
                                              topics=warehouse_topics)
            # Review 2026-12-01 #3: a warehouse without its loading doors blocks.
            from warehouse_planning import blocking_findings as warehouse_blocking
            found = warehouse_blocking(model, rev.brief, json.loads(rev.requirements_json), transcription)
            if approved:
                # An exit rule never judges a version already approved again (as the type rules).
                import acs_life_safety as LS
                found = [dict(f, severity="advisory") if f.get("code") in LS.RULES else f for f in found]
            issues.extend(f for f in found if f["severity"] == "error")
            warehouse_notes = warehouse_notes + [f for f in found if f["severity"] != "error"]
            advisories = advisories + warehouse_notes
            from warehouse_planning import measured as warehouse_measured
            if warehouse_measured(model):
                ran.append("warehouse_planning")
                # Readiness D1-16 (FB-09): each warehouse row names the topic measured
                # on this plan; racks and egress only when something was measured.
                ran.extend(sorted(warehouse_topics))
        # B7, «the same checks on every path»: the building type's own rules (the
        # typology pack, the full life-safety check, the dwelling zoning) as the
        # designer's sandbox runs them, held to clear sizes (acs_type_review). Its
        # shadow codes are kept here and never shown; the owner's own drawing is held
        # to the same blocking set (FB-01, D1-89); on a version already approved,
        # nothing of it blocks.
        type_notes, type_shadow = [], None
        if not geometry_issues:
            import acs_type_review
            try:
                typed = acs_type_review.review(model, rev.brief, transcription=bool(transcription),
                                               approved=approved)
            except Exception:
                typed = None
                scopes["type_rules"] = "NOT_VERIFIED"
                missed = _unfinished("قواعد نوع المبنى", approved)
                if approved:
                    advisories = advisories + [missed]
                else:
                    issues.append(missed)
            if typed is not None:
                if read_by_ai(brief_rows):     # its rows say which storeys he asks for, never a pattern on his first words
                    typed.update({k: [i for i in typed[k] if i.get("code") not in ("UNASKED_BASEMENT", "UNASKED_STOREY")]
                                  for k in ("blocking", "advisory")})
                typed["blocking"] = [{k: v for k, v in i.items() if k != "ruled_out"} for i in typed["blocking"]
                                     if not i.get("ruled_out") or i["ruled_out"] not in ruled_blocked]
                # A living room smaller than its flat's largest bedroom is told once, not again as smaller than the master.
                told = [n.get("room_ref") for n in apartment_notes if n.get("code") == "APT_LIVING_SMALLER_THAN_BEDROOM"]
                # A storey with no stair is told by the storeys the stair should join, not again as an exit.
                for kind in ("blocking", "advisory"):
                    typed[kind] = [{k: v for k, v in i.items() if k != "stairless"} for i in typed[kind]
                                   if not i.get("stairless") or not set(i["stairless"]) <= set(stairless)]
                typed["advisory"] = [{k: v for k, v in i.items() if k != "ruled_out"} for i in typed["advisory"]
                                     if i.get("code") != "LIVING_SMALLER_THAN_MASTER" or i.get("room_ref") not in told]
            if typed is not None and typed["packs"]:
                issues.extend(typed["blocking"])
                type_notes, type_shadow = typed["advisory"], typed["shadow"]
                advisories = advisories + type_notes
                scopes["type_rules"] = "FAIL" if holding(typed["blocking"]) else "PASS"
                ran.extend(typed["checks"])
        # FB-41: a paid layout kept with the hard findings no repair cleared is a draft
        # «غير قابل للاعتماد»: each finding blocks, named in plain Arabic, while its rooms
        # stand where they were measured (an edit that moves them is reviewed afresh).
        if not approved:
            issues.extend(layout_unmet_issues(model, json.loads(rev.requirements_json), rev.brief))
        if not geometry_issues and not approved:
            # Every plan is told what stands between its rooms, doors and furniture. It stops a design
            # admitted under these checks (acs_spatial_review.mark), whichever way it came; a version
            # saved before them, or read from the owner's file, is told and may be approved.
            import acs_spatial_review as spatial
            holds = spatial.enabled(model) and not transcription
            try:
                conflicts, unknown = spatial.findings(model, rev.brief)
            except Exception:
                missed = _unfinished("العلاقات بين الغرف وحركة الأبواب", not holds)
                conflicts, unknown = ([missed], []) if holds else ([], [missed])
            else:
                if not holds:
                    conflicts, unknown = [], spatial.told(conflicts) + unknown
            issues.extend(conflicts)
            advisories = advisories + unknown
            if holding(conflicts):
                scopes["program"] = "FAIL"
        # One thing he wrote is asked about in one line; each line has the key he approves it by.
        issues = [dict(item) for item in _said_once(issues, brief_rows)]
        _keyed(rev.content_hash, issues)
        ready = not holding(issues) and all(
            scopes[k] == "PASS" or (transcription and k in ("topology", "vertical_circulation")
                                    and scopes[k] == "NOT_VERIFIED")
            for k in ("rectangular_geometry", "program", "topology", "vertical_circulation"))
        # لا ننقل ادعاء مشي من المقترح أو المدقّق؛ هذه التغطية مشتقة من النموذج.
        coverage = {'vertical_circulation': vertical_geometry_coverage(
            rev.model, scopes['vertical_circulation'])}
        result = {"schema": SCHEMA, "revision_id": rev.id, "content_hash": rev.content_hash,
                  "model_hash": rev.model_hash, "can_approve": ready, "scopes": scopes,
                  "metrics": metrics, "issues": issues, "construction_approved": False,
                  "coverage": coverage}
        advisories = advisories + brief_notes
        if plot is not None or single or brief_program is not None or notes or warehouse_notes or apartment_notes \
                or brief_notes or advisories:
            result["advisories"] = notes + advisories  # never block approval
        if type_shadow is not None:
            result["type_rules_shadow"] = type_shadow     # computed, never shown, never blocking (B7)
        if transcription:
            result["transcription"] = True
        # What this review did not check for the revision's building type, named (B1).
        import acs_type_scopes
        result["checks_run"] = ran
        result["type_scope"] = acs_type_scopes.scope(model, rev.brief, ran)
        return result

    def approve(self, revision_id: str, *, expected_head: str, actor_label: str,
                confirmed: bool, acknowledge_concept_only: bool, acknowledge_unmet=()) -> Approval:
        """``acknowledge_unmet``: the keys of the differences from his description he accepts
        (``ask["key"]`` of the review). Every one of this version is needed once; a version already
        approved is approved again without them."""
        with self._mutex:
            if expected_head != self._head or revision_id != self._head:
                raise PlanError("STALE_REVISION", "Approval must refer to the currently reviewed revision")
            if confirmed is not True or acknowledge_concept_only is not True or not _id(actor_label):
                raise PlanError("EXPLICIT_APPROVAL_REQUIRED", "Explicit conceptual-design approval is required")
            # #155: a reviewable warehouse draft is not an approvable warehouse.
            # Do not infer clear height or wall engineering at the approval boundary.
            from warehouse_vertical_stage_gate import require_warehouse_vertical_for_downstream
            require_warehouse_vertical_for_downstream(self.get(revision_id).model, "APPROVAL")
            report = self.review(revision_id)
            if not report["can_approve"]:
                raise PlanError("PLAN_NOT_READY", "Resolve failed or unverified plan checks first")
            asked = [item["ask"] for item in report.get("issues") or ()]
            given = {key for key in acknowledge_unmet if isinstance(key, str)} if isinstance(
                acknowledge_unmet, (list, tuple, set, frozenset)) else set()
            if revision_id not in self._approvals and any(ask["key"] not in given for ask in asked):
                raise PlanError("UNMET_ACKNOWLEDGEMENT_REQUIRED", UNMET_NOT_ACCEPTED)
            if expected_head != self._head:
                raise PlanError("STALE_REVISION", "The plan changed during verification")
            rev = self.get(revision_id)
            approval = self._approvals.get(revision_id) or Approval(
                revision_id, rev.content_hash, rev.model_hash, actor_label,
                datetime.now(timezone.utc).isoformat(),
                accepted=tuple({k: ask[k] for k in ("key", "said", "understood", "drawn")} for ask in asked))
            self._approvals[revision_id] = approval
            self._baseline = revision_id
            return approval

    def handoff(self, revision_id: str) -> dict:
        """Exact approved Building, without another LLM or silent plan repair."""
        with self._mutex:
            rev = self.get(revision_id)
            # Defence in depth for old/imported receipts: BIM/3D can never inherit
            # a warehouse baseline whose vertical engineering facts are unresolved.
            from warehouse_vertical_stage_gate import require_warehouse_vertical_for_downstream
            require_warehouse_vertical_for_downstream(rev.model, "BIM_3D")
            approval = self._approvals.get(revision_id)
            if approval is None:
                raise PlanError("APPROVAL_REQUIRED", "Drafts cannot enter the approved 3D path")
            if approval.content_hash != rev.content_hash or approval.model_hash != rev.model_hash:
                raise PlanError("BASELINE_CHANGED", "Approved content does not match its receipt")
            model = rev.model
            return {"building": model, "baseline": {
                "schema": SCHEMA, "revision_id": rev.id, "model_hash": rev.model_hash,
                "content_hash": rev.content_hash, "approval_scope": approval.scope},
                "source_map": [{"level_index": lv["index"], "template": lv["template"],
                                "room_id": room["id"]}
                               for lv in model["levels"]
                               for room in model["floors"][lv["template"]]["rooms"]]}

    def history(self) -> list[dict]:
        # An approved row says when (owner journey J3-2: the review shows the shown
        # version as approved, with its date, instead of offering approval again).
        # plan_version: the first version that holds this same plan. A version that only accepted
        # a value, saved a lock or kept his answer about the street (acs_plot_rules) is not «after his
        # edits»: the designer's files are still its own.
        from acs_plot_rules import answered_street, without_street_answer
        with self._mutex:
            answered = any(answered_street(r.model_json) for r in self._revisions.values())
            plan = {r.id: canonical(without_street_answer(r.model)) if answered else r.model_json
                    for r in self._revisions.values()}
            first: dict[str, int] = {}
            for r in self._revisions.values():
                first.setdefault(plan[r.id], r.number)
            return [dict({"revision_id": r.id, "version": r.number, "parent_id": r.parent_id,
                          "plan_version": first[plan[r.id]],
                          "state": "APPROVED" if r.id in self._approvals else "DRAFT",
                          "baseline": r.id == self._baseline, "note": r.note,
                          # Audit UXAD-12: the version list says when each version was saved.
                          "created_at": r.created_at},
                         **({"approved_at": self._approvals[r.id].approved_at} if r.id in self._approvals else {}))
                    for r in self._revisions.values()]
