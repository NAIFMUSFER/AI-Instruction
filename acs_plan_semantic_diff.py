"""Deterministic semantic diff for ACS Plan-first canonical revisions.

The diff is intentionally geometry/data driven. It does not ask a model to explain
or rank a design, does not infer regulatory compliance, and never uses array
position as engineering identity. Rooms require stable explicit IDs. Nested plan
elements use their explicit IDs when available; if a changed collection contains
unidentified items, the collection is reported as identity-unresolved rather than
matched heuristically.

Requirement impact is deliberately narrower than the semantic change set: only
explicit canonical ``requirement_ids`` attached to a changed room/element are
surfaced. The diff never infers impact from wording, roles, geometry or metrics and
therefore never claims that the reported requirement list is complete.
"""
from __future__ import annotations

import json
from typing import Any

from acs_plan_review import PlanError, canonical, digest
from acs_plan_semantic_locks import _ELEMENT_COLLECTIONS

# A room's bays and chamfers (acs_room_shape) are diffed as elements, and their own
# doors and windows as elements of theirs: identity adds feature_collection and
# feature_id to the room's.
_FEATURE_COLLECTIONS = ("bays", "chamfers")
_FEATURE_OPENINGS = ("doors", "windows")

SCHEMA = "acs.plan-semantic-diff/1.0"
MAX_CHANGES = 512
MAX_VISIBLE_VALUE_CHARS = 2048
MAX_REQUIREMENT_ID_CHARS = 160
_VISIBLE_FIELDS = frozenset({
    "rect", "x", "z", "w", "d", "h", "levels", "edge", "dir", "kind",
    "role", "name", "type", "template", "floor_height", "wall_h", "wall_t",
})


def _stable_id(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 160


def _requirement_id(value: Any) -> bool:
    return (isinstance(value, str) and bool(value.strip())
            and len(value) <= MAX_REQUIREMENT_ID_CHARS)


def _detached(value: Any) -> Any:
    return json.loads(canonical(value))


_ABSENT = object()


def _empty(value: Any) -> bool:
    return value is _ABSENT or value is None or value == [] or value == {}


def _changed_fields(before: dict, after: dict, *, exclude=(), containers=()) -> list[str]:
    """Fields whose stored value differs; a field left out differs from one set to
    null (review 50). A container diffed item by item (``containers``, among the
    excluded) is named only when its form alone changed: absent, null or empty
    on both sides, which its items cannot show."""
    excluded = set(exclude)
    keys = (set(before) | set(after)) - excluded
    changed = {key for key in keys if before.get(key, _ABSENT) != after.get(key, _ABSENT)}
    for key in containers:
        old, new = before.get(key, _ABSENT), after.get(key, _ABSENT)
        if old != new and _empty(old) and _empty(new):
            changed.add(key)
    return sorted(changed)


def _visible_values(source: dict, fields: list[str]) -> dict:
    out = {}
    for key in fields:
        if key not in _VISIBLE_FIELDS or key not in source:
            continue
        value = source[key]
        try:
            text = canonical(value)
        except PlanError:
            continue
        if len(text) <= MAX_VISIBLE_VALUE_CHARS:
            out[key] = _detached(value)
    return out


def _explicit_requirement_ids(entity: dict | None) -> list[str]:
    """Return validated explicit provenance links attached to one canonical entity.

    Canonical revision admission already validates these links. This additional
    guard keeps the standalone diff fail-closed instead of silently dropping a
    malformed provenance field and then presenting an incomplete list as evidence.
    Missing ``requirement_ids`` is valid and means no explicit entity link exists.
    """
    if entity is None or "requirement_ids" not in entity:
        return []
    raw = entity.get("requirement_ids")
    if (not isinstance(raw, list)
            or any(not _requirement_id(value) for value in raw)):
        raise PlanError(
            "INVALID_DIFF_PROVENANCE",
            "Semantic diff requires stable explicit requirement_ids when supplied",
        )
    normalized = [value.strip() for value in raw]
    if len(normalized) != len(set(normalized)):
        raise PlanError(
            "INVALID_DIFF_PROVENANCE",
            "Semantic diff requirement_ids must be unique",
        )
    return sorted(normalized)


def _record(*, kind: str, change: str, before: dict | None = None,
            after: dict | None = None, changed_fields: list[str] | None = None,
            **identity) -> dict:
    row = {"kind": kind, "change": change, **identity}
    if changed_fields is not None:
        row["changed_fields"] = changed_fields
    if before is not None:
        row["before_hash"] = digest(before)
    if after is not None:
        row["after_hash"] = digest(after)
    if changed_fields:
        before_values = _visible_values(before or {}, changed_fields)
        after_values = _visible_values(after or {}, changed_fields)
        if before_values:
            row["before_values"] = before_values
        if after_values:
            row["after_values"] = after_values
    row["linked_requirement_ids"] = sorted(set(
        _explicit_requirement_ids(before) + _explicit_requirement_ids(after)
    ))
    return row


def _room_index(floor: dict, *, template: str) -> dict[str, dict]:
    rooms = floor.get("rooms")
    if rooms is None:
        rooms = []
    if not isinstance(rooms, list):
        raise PlanError("INVALID_DIFF_IDENTITY", "Plan diff requires a room array")
    out: dict[str, dict] = {}
    for room in rooms:
        if not isinstance(room, dict) or not _stable_id(room.get("id")):
            raise PlanError(
                "INVALID_DIFF_IDENTITY",
                "Plan diff requires stable explicit room ids",
            )
        room_id = room["id"].strip()
        if room_id in out:
            raise PlanError("INVALID_DIFF_IDENTITY", "Duplicate room id in semantic diff")
        out[room_id] = room
    return out


def _element_state(room: dict, collection: str) -> tuple[dict[str, dict] | None, Any]:
    items = room.get(collection)
    if items is None:
        items = []
    if not isinstance(items, list):
        raise PlanError("INVALID_DIFF_IDENTITY", "Nested plan collection must be an array")
    indexed: dict[str, dict] = {}
    complete = True
    for item in items:
        if not isinstance(item, dict):
            complete = False
            continue
        item_id = item.get("id")
        if not _stable_id(item_id):
            complete = False
            continue
        item_id = item_id.strip()
        if item_id in indexed:
            raise PlanError("INVALID_DIFF_IDENTITY", "Duplicate nested element id in semantic diff")
        indexed[item_id] = item
    return (indexed if complete else None), items


def _append(changes: list[dict], row: dict) -> None:
    if len(changes) >= MAX_CHANGES:
        raise PlanError("DIFF_TOO_LARGE", "Semantic diff exceeds the bounded change count")
    changes.append(row)


def _diff_collection(changes: list[dict], before_room: dict, after_room: dict,
                     *, template: str, room_id: str, collection: str, feature: dict | None = None) -> None:
    """``feature`` ({"feature_collection", "feature_id"}): the bay or chamfer whose own
    doors or windows ``collection`` is, within ``before_room`` / ``after_room`` (the feature)."""
    place = {"template": template, "room_id": room_id, **(feature or {})}
    if collection in _FEATURE_COLLECTIONS and not all(
            isinstance(side.get(collection), list) or side.get(collection) is None
            for side in (before_room, after_room)):
        # A malformed feature list (the review reports it) is diffed whole.
        if before_room.get(collection) != after_room.get(collection):
            _append(changes, {"kind": "collection", "change": "modified", **place, "collection": collection,
                              "identity": "UNRESOLVED", "before_hash": digest(before_room.get(collection)),
                              "after_hash": digest(after_room.get(collection)), "linked_requirement_ids": []})
        return
    before_index, before_items = _element_state(before_room, collection)
    after_index, after_items = _element_state(after_room, collection)
    if before_items == after_items:
        return
    if before_index is None or after_index is None:
        _append(changes, {
            "kind": "collection",
            "change": "modified",
            **place,
            "collection": collection,
            "identity": "UNRESOLVED",
            "before_hash": digest(before_items),
            "after_hash": digest(after_items),
            "linked_requirement_ids": [],
        })
        return
    nested = collection in _FEATURE_COLLECTIONS and feature is None
    for element_id in sorted(set(before_index) | set(after_index)):
        before = before_index.get(element_id)
        after = after_index.get(element_id)
        identity = {
            **place,
            "collection": collection,
            "element_id": element_id,
        }
        if before is None:
            _append(changes, _record(kind="element", change="added", after=after, **identity))
            continue
        if after is None:
            _append(changes, _record(kind="element", change="removed", before=before, **identity))
            continue
        if not nested:
            fields = _changed_fields(before, after, exclude={"id"})
        else:
            fields = _changed_fields(before, after, exclude={"id", *_FEATURE_OPENINGS},
                                     containers=_FEATURE_OPENINGS)
        if fields:
            _append(changes, _record(
                kind="element", change="modified", before=before, after=after,
                changed_fields=fields, **identity,
            ))
        if nested:
            for key in _FEATURE_OPENINGS:
                _diff_collection(changes, before, after, template=template, room_id=room_id, collection=key,
                                 feature={"feature_collection": collection, "feature_id": element_id})


def diff_models(before_model: dict, after_model: dict) -> dict:
    """Return a stable-identity diff between two canonical ACS plan models."""
    if not isinstance(before_model, dict) or not isinstance(after_model, dict):
        raise PlanError("INVALID_PLAN", "Semantic diff requires two canonical plan objects")
    before = _detached(before_model)
    after = _detached(after_model)
    changes: list[dict] = []

    global_fields = _changed_fields(before, after, exclude={"floors"}, containers=("floors",))
    if global_fields:
        _append(changes, _record(
            kind="global", change="modified", before=before, after=after,
            changed_fields=global_fields,
        ))

    before_floors = before.get("floors") or {}
    after_floors = after.get("floors") or {}
    if not isinstance(before_floors, dict) or not isinstance(after_floors, dict):
        raise PlanError("INVALID_DIFF_IDENTITY", "Plan diff requires a floors object")

    for template in sorted(set(before_floors) | set(after_floors)):
        before_floor = before_floors.get(template)
        after_floor = after_floors.get(template)
        if before_floor is None:
            if not isinstance(after_floor, dict):
                raise PlanError("INVALID_DIFF_IDENTITY", "Floor template must be an object")
            _append(changes, _record(
                kind="template", change="added", after=after_floor, template=template,
            ))
            continue
        if after_floor is None:
            if not isinstance(before_floor, dict):
                raise PlanError("INVALID_DIFF_IDENTITY", "Floor template must be an object")
            _append(changes, _record(
                kind="template", change="removed", before=before_floor, template=template,
            ))
            continue
        if not isinstance(before_floor, dict) or not isinstance(after_floor, dict):
            raise PlanError("INVALID_DIFF_IDENTITY", "Floor template must be an object")

        floor_fields = _changed_fields(before_floor, after_floor, exclude={"rooms"}, containers=("rooms",))
        if floor_fields:
            _append(changes, _record(
                kind="template", change="modified", before=before_floor, after=after_floor,
                changed_fields=floor_fields, template=template,
            ))

        before_rooms = _room_index(before_floor, template=template)
        after_rooms = _room_index(after_floor, template=template)
        for room_id in sorted(set(before_rooms) | set(after_rooms)):
            before_room = before_rooms.get(room_id)
            after_room = after_rooms.get(room_id)
            identity = {"template": template, "room_id": room_id}
            if before_room is None:
                _append(changes, _record(kind="room", change="added", after=after_room, **identity))
                continue
            if after_room is None:
                _append(changes, _record(kind="room", change="removed", before=before_room, **identity))
                continue

            room_fields = _changed_fields(
                before_room, after_room, exclude={"id", *_ELEMENT_COLLECTIONS},
                containers=sorted(_ELEMENT_COLLECTIONS),
            )
            if room_fields:
                _append(changes, _record(
                    kind="room", change="modified", before=before_room, after=after_room,
                    changed_fields=room_fields, **identity,
                ))
            for collection in sorted(_ELEMENT_COLLECTIONS):
                _diff_collection(
                    changes, before_room, after_room,
                    template=template, room_id=room_id, collection=collection,
                )

    linked_requirement_ids = sorted({
        requirement_id
        for change in changes
        for requirement_id in change.get("linked_requirement_ids", [])
    })
    return {
        "schema": SCHEMA,
        "before_model_hash": digest(before),
        "after_model_hash": digest(after),
        "change_count": len(changes),
        "changes": changes,
        "linked_requirement_ids": linked_requirement_ids,
        "requirement_impact_basis": "explicit_entity_links_only",
        "claims_complete_requirement_impact": False,
        "claims_best_option": False,
        "claims_regulatory_compliance": False,
        "claims_structural_safety": False,
    }
