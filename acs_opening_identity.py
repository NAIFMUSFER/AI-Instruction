"""Versioned opening source identities shared by admission and authoring.

No geometry mutation, LLM call, authoring command or UI dependency.
"""
import re

# Reserved derived projections cannot become canonical opening sources.
DERIVED_NS = ("runtime:", "obstacle:", "portal:", "walk:", "vertical:",
              "measure:", "vis:", "clash_", "nav:", "egress:")


def _issue(code, subject, detail):
    return {"code": code, "severity": "ERROR", "subject": subject, "detail": detail}


def _all_rooms(model):
    return [(t, r) for t in sorted((model.get("floors") or {}).keys())
            for r in ((model["floors"][t] or {}).get("rooms") or [])]


def _space_key(building_id, template, room_id):
    return "%s.%s.%s" % (building_id, template, room_id)


_FEATURES = ("bays", "chamfers")      # acs_room_shape.FEATURE_KEYS: openings of their own


def _room_openings(room):
    """(key, i, op, feature) of each door and window of a room: its own first, as
    before, then each bay's and chamfer's (acs_room_shape), whose ``feature`` is
    (collection, index, name): the feature's id, else «bay_2» by its place. A
    feature's doors or windows that are not a list are left to the review
    (acs_room_shape.check_room: FEATURE_OPENING_INVALID)."""
    for key in ("doors", "windows"):
        for i, op in enumerate(room.get(key) or []):
            yield key, i, op, None
    for coll in _FEATURES:
        features = room.get(coll)
        if not isinstance(features, list):
            continue
        for j, feature in enumerate(features):
            if not isinstance(feature, dict):
                continue
            fid = feature.get("id")
            name = fid if isinstance(fid, str) and fid else "%s_%d" % (coll[:-1], j)
            for key in ("doors", "windows"):
                ops = feature.get(key)
                for i, op in enumerate(ops if isinstance(ops, list) else []):
                    yield key, i, op, (coll, j, name)


def _legacy_id(sid, key, i, feature):
    if feature is None:
        return "%s.%s_%d" % (sid, key[:-1], i)
    return "%s.%s.%s_%d" % (sid, feature[2], key[:-1], i)


def _id_path(t, room, key, i, feature):
    if feature is None:
        return "floors.%s.rooms.%s.%s[%d].id" % (t, room.get("id"), key, i)
    return "floors.%s.rooms.%s.%s[%d].%s[%d].id" % (t, room.get("id"), feature[0], feature[1], key, i)


def _held_key(t, room, key, oid, feature):
    if feature is None:
        return (t, room.get("id"), key, oid)
    return (t, room.get("id"), feature[0], feature[2], key, oid)


OPENING_IDENTITY_SCHEMA = "acs.opening-identity/1"


def opening_identity_issues(model, building_id="bld_0"):
    """Validate persistent source identities; legacy positional IDs remain readable."""
    issues, seen = [], set()
    reserved = {building_id, "site", "__proto__", "constructor", "prototype"}
    for t, room in _all_rooms(model):
        reserved.update([str(room.get("id")),
                         room.get("space_id") or _space_key(building_id, t, room.get("id"))])
    for lv in model.get("levels") or []:
        if isinstance(lv, dict):
            reserved.add(lv.get("id") or "%s.flr_%s" % (building_id, lv.get("index", 0)))
    marker = model.get("_opening_identity")
    if marker is not None and (not isinstance(marker, dict) or
            marker.get("schema") != OPENING_IDENTITY_SCHEMA or
            type(marker.get("next")) is not int or not 0 <= marker["next"] < 2147483647):
        issues.append(_issue("MODEL_INTEGRITY_FAILURE", "_opening_identity",
                             "unsupported opening identity version or allocator"))
    for t, room in _all_rooms(model):
        sid = room.get("space_id") or _space_key(building_id, t, room.get("id"))
        for key, i, op, feature in _room_openings(room):
            legacy = _legacy_id(sid, key, i, feature)
            if not isinstance(op, dict):
                issues.append(_issue("MODEL_INTEGRITY_FAILURE", legacy,
                                     "an opening record is not an object"))
                continue
            oid = op.get("id", legacy if marker is None else None)
            if (not isinstance(oid, str) or not oid or
                    len(oid.encode("utf-16-le", errors="surrogatepass")) // 2 > 256 or
                    re.search(r'''[@\s\x00-\x1f\x7f-\x9f\ufeff<>"'\\]''', oid) or
                    any(oid.startswith(ns) for ns in DERIVED_NS)):
                issues.append(_issue("MODEL_INTEGRITY_FAILURE", legacy,
                                     "opening identity is missing or invalid"))
                continue
            if oid in seen or oid in reserved:
                issues.append(_issue("ID_COLLISION", oid, "duplicate opening identity"))
            seen.add(oid)
    return issues


class OpeningIdentityError(ValueError):
    """The opening identity contract does not hold for this model."""


def _opening_id_counts(model):
    counts = {}
    for _t, room in _all_rooms(model):
        for _key, _i, op, _feature in _room_openings(room):
            oid = op.get("id") if isinstance(op, dict) else None
            if isinstance(oid, str):
                counts[oid] = counts.get(oid, 0) + 1
    return counts


def inherited_collisions(model, building_id="bld_0"):
    """Repeated opening IDs an already admitted model carries: {id: occurrences}.

    Revision admission does not require unique opening IDs, and generated plans
    repeat them: a stair-template variant is a deep copy of its source template,
    openings included (acs_stairs.with_default_stairs), and a generated door can
    carry one ID on both of its faces. An edit of such a saved plan starts from
    it as it is. Only ID_COLLISION is inherited; a missing, malformed or derived
    namespace ID is not listed here and still fails closed.
    """
    counts = _opening_id_counts(model)
    return {i["subject"]: counts.get(i["subject"], 0)
            for i in opening_identity_issues(model, building_id)
            if i["code"] == "ID_COLLISION"}


def rekey_new_openings(before, reply, inherited=None, building_id="bld_0"):
    """Give a fresh ID to each opening the reply ADDED under an ID already taken.

    Live 2026-12-02 (job d775114c, P-3): a designer plan names its openings per
    room («d1», «d2»… in every room). An edit that added a door wrote the next
    room-local name («d2» in a room with one door, «d5» on the hall), which the
    whole building already used; the reply then failed as invalid after a paid
    five-minute call, and the owner got no edit.

    Only an opening new to its room is renamed: one whose (template, room, kind,
    ID) the source does not hold, with a valid-looking ID that now repeats
    beyond what the source repeated (``inherited``) or names a room, level or
    space. Every opening the source had keeps its ID untouched, so a copy of an
    existing opening in the same room, a missing ID, a malformed or derived ID,
    or a changed allocator still fails closed in :func:`stabilise_opening_ids`.
    Returns the paths renamed."""
    inherited = inherited or {}
    held = {}
    for t, room in _all_rooms(before):
        for key, _i, op, feature in _room_openings(room):
            if isinstance(op, dict) and isinstance(op.get("id"), str):
                k = _held_key(t, room, key, op["id"], feature)
                held[k] = held.get(k, 0) + 1
    reserved = {building_id, "site", "__proto__", "constructor", "prototype"}
    for t, room in _all_rooms(reply):
        reserved.update([str(room.get("id")), room.get("space_id") or _space_key(building_id, t, room.get("id"))])
    for lv in reply.get("levels") or []:
        if isinstance(lv, dict):
            reserved.add(lv.get("id") or "%s.flr_%s" % (building_id, lv.get("index", 0)))
    counts = _opening_id_counts(reply)
    used = set(counts) | reserved
    seen, fresh, changed = {}, [], []
    for t, room in _all_rooms(reply):
        for key, i, op, feature in _room_openings(room):
            oid = op.get("id") if isinstance(op, dict) else None
            if not isinstance(oid, str) or not oid:
                continue
            k = _held_key(t, room, key, oid, feature)
            seen[k] = seen.get(k, 0) + 1
            if seen[k] <= held.get(k, 0):
                continue                      # the source's own opening
            if k in held:
                continue                      # a second copy in the same room: ambiguous, fails closed
            if counts.get(oid, 0) <= inherited.get(oid, 1) and oid not in reserved:
                continue                      # new and unique (or within the source's repeats)
            if re.search(r'''[@\s\x00-\x1f\x7f-\x9f﻿<>"'\\]''', oid) or \
                    any(oid.startswith(ns) for ns in DERIVED_NS):
                continue                      # malformed: never repaired
            fresh.append((t, room, key, i, op, feature))
    for t, room, key, i, op, feature in fresh:
        base = "%s.%s_%s" % (room.get("id"), key[:-1], re.sub(r"[^A-Za-z0-9_-]", "", str(op["id"]))[:40] or "new")
        candidate, n = base, 1
        while candidate in used:
            n += 1
            candidate = "%s_%d" % (base, n)
        counts[op["id"]] -= 1
        op["id"] = candidate
        used.add(candidate)
        changed.append(_id_path(t, room, key, i, feature))
    return changed


def stabilise_opening_ids(model, building_id="bld_0", inherited=None):
    """Explicit, idempotent migration on a candidate/new model, never on saved history.

    Existing positional references become stored source IDs unchanged. No geometry
    or provenance is inferred. A migrated model with missing IDs fails closed.
    Callers include the returned paths in the same authoring revision.

    ``inherited`` (from :func:`inherited_collisions` of the admitted source) lets
    an edit keep the repeats that source already had, never more of them; any
    new repeat or invalid ID still fails closed.
    """
    issues = opening_identity_issues(model, building_id)
    if inherited:
        counts = _opening_id_counts(model)
        issues = [i for i in issues
                  if not (i["code"] == "ID_COLLISION" and i["subject"] in inherited
                          and counts.get(i["subject"], 0) <= inherited[i["subject"]])]
    if issues:
        raise OpeningIdentityError("invalid opening identity contract")
    if model.get("_opening_identity") is not None:
        return []
    changed = []
    for t, room in _all_rooms(model):
        sid = room.get("space_id") or _space_key(building_id, t, room.get("id"))
        for key, i, op, feature in _room_openings(room):
            if "id" not in op:
                op["id"] = _legacy_id(sid, key, i, feature)
                changed.append(_id_path(t, room, key, i, feature))
    model["_opening_identity"] = {"schema": OPENING_IDENTITY_SCHEMA, "next": 0}
    return changed + ["_opening_identity"]
