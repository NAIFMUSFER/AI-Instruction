"""A written edit, told as the parts it changes and applied here to the saved plan.

An edit used to be answered with the whole plan written out again. That was slow and
costly (8,000 to 28,000 tokens for one moved door), every room not asked about could come
back changed, and a provider that answers with the changed part alone was refused: both
edits of 2026-12-20 failed that way after a paid request each.

The reply now has the plan's own nesting and holds only what changes:

    {"edit": {"floors": {"level_0": {"rooms": [{"id": "kitchen", "rect": [...]}]}}},
     "copies": [{"from": "level_1", "to": "level_2", "levels": ["L2"]}],
     "removed": [{"floor": "level_0", "room": "kitchen", "in": "doors", "id": "d2"}]}

A floor no level uses is removed whole: {"floor": "level_9"}.

What it does not mention stays as it is, to the byte. Nothing is removed for not being
mentioned: a removal is written in ``removed``, or as a null key. A reply that names
something the plan does not hold, or two things at once, is refused whole, never guessed.

Pure: no model call, no geometry, no store. The caller checks the result as it checks any
edit (identities, validation, locks, admission).
"""
from __future__ import annotations

import copy
import math

NEW_OPENING_NEEDS = ("edge", "width")
OPENINGS = ("doors", "windows")
# What a plan holds beside its floors, levels, site and meta; a key it holds already is known too.
PLAN_KEYS = ("site", "floor_height", "wall_h", "wall_t")
REF = "ref:"                               # the name an element without an id has in one request
# Lists that describe one thing together (a room's outline, the plot's streets). Their parts
# have no name of their own: such a list is shown and written whole.
WHOLE_LISTS = ("bays", "chamfers", "parapet_spans", "streets")
# What a plan records line by line. A reply adds lines; the ones there stay.
RECORDS = ("assumptions", "requirements", "extras", "added")
# Written by the server; a reply never sets them (acs_plan_bridge refuses a reply that does).
SERVER_META = ("acs_", "_")


class ChangesError(ValueError):
    """The reply cannot be applied to this plan. ``args[0]`` says why, for the log."""


def is_changes(reply) -> bool:
    """A reply that tells changes, not a whole plan. A whole plan has its levels and the
    identity marker; a part of one, sent without the ``edit`` wrapper, has neither."""
    if not isinstance(reply, dict):
        return False
    if "edit" in reply or "removed" in reply or "copies" in reply:
        return True
    return ("levels" not in reply and "_opening_identity" not in reply
            and any(isinstance(reply.get(k), dict) for k in ("floors", "site", "meta")))


def _parts(reply):
    edit = reply.get("edit")
    if edit is None and not any(k in reply for k in ("edit", "removed", "copies")):
        edit = reply
    edit = {} if edit is None else edit
    beside = {k: reply[k] for k in ("floors", "levels") + PLAN_KEYS if k in reply} if edit is not reply else {}
    removed, copies = reply.get("removed") or [], reply.get("copies") or []
    if not isinstance(edit, dict):
        raise ChangesError("edit is not an object")
    if set(beside) & set(edit):
        raise ChangesError("a part of the plan is told twice")
    edit = dict(edit, **beside) if beside else edit
    if not all(isinstance(v, list) and all(isinstance(i, dict) for i in v) for v in (removed, copies)):
        raise ChangesError("removed or copies is not a list of objects")
    return edit, removed, copies


def _ident(item):
    value = item.get("id") if isinstance(item, dict) else None
    return value if (isinstance(value, str) and value) or type(value) is int else None


def _walk(value, visit):
    """``value`` copied, each element of its lists passed through ``visit``."""
    if isinstance(value, dict):
        return {k: v if k in WHOLE_LISTS else _walk(v, visit) for k, v in value.items()}
    if isinstance(value, list):
        return [visit(_walk(v, visit)) for v in value]
    return value


def _places(building, visit):
    out = dict(building)
    if isinstance(building.get("site"), dict):
        out["site"] = _walk(building["site"], visit)
    if isinstance(building.get("floors"), dict):
        out["floors"] = {t: _walk(f, visit) for t, f in building["floors"].items()}
    return out


def named(building: dict) -> dict:
    """The plan as a request shows it: an element that has no id (a socket, a chair) is given
    one for this request, so that a reply can name it and none is lost for not being named."""
    count = [0]

    def visit(item):
        if not isinstance(item, dict) or _ident(item) is not None or "id" in item:
            return item
        count[0] += 1
        return dict(item, id="%s%d" % (REF, count[0]))
    return _places(building, visit)


def unnamed(building: dict) -> dict:
    """The plan without the names :func:`named` gave."""
    def visit(item):
        if isinstance(item, dict) and isinstance(item.get("id"), str) and item["id"].startswith(REF):
            return {k: v for k, v in item.items() if k != "id"}
        return item
    return _places(building, visit)


def _by_id(items):
    return isinstance(items, list) and any(_ident(i) for i in items)


def _find(items, ident, what):
    at = [i for i, item in enumerate(items) if _ident(item) == ident]
    if len(at) > 1:
        raise ChangesError("%s %s is not one element" % (what, ident))
    return at[0] if at else None


def _merge(old, new, key=""):
    """``old`` with what ``new`` says: keys by name, elements by id. Null removes a key and an
    empty list empties one; a list whose elements have no ids (a rect) is replaced whole."""
    if isinstance(old, dict) and isinstance(new, dict):
        out = dict(old)
        for name, value in new.items():
            if value is None:
                out.pop(name, None)
            else:
                out[name] = _merge(out.get(name), value, name)
        return out
    if new and isinstance(new, list) and (_by_id(old) or (old in (None, []) and key in OPENINGS)):
        out = list(old or [])
        for item in new:
            if not isinstance(item, dict):
                raise ChangesError("an element of %s is not an object" % key)
            ident = _ident(item)
            at = _find(out, ident, key) if ident else _same(out, item, key)
            if at is not None:
                out[at] = _merge(out[at], item, key)
                continue
            if key in OPENINGS and not all(item.get(k) is not None for k in NEW_OPENING_NEEDS):
                # Neither one the room holds nor enough of a new one to draw.
                raise ChangesError("%s %s is not in the plan" % (key, ident))
            out.append(_own_id(_clean(item), key, out))
        return out
    if isinstance(old, (dict, list)) and type(new) is not type(old) or _number(old) and not _number(new):
        raise ChangesError("%s is not of the kind the plan holds" % key)
    return _clean(new)


def _number(value):
    return type(value) in (int, float)


def _same(items, item, key):
    """Where an element told without its id already is: the same opening on its wall, or the
    same piece in its place."""
    keys = ("edge", "offset") if key in OPENINGS else [k for k in item if k != "id"]
    if not all(item.get(k) is not None for k in keys):
        return None
    at = [i for i, held in enumerate(items) if isinstance(held, dict)
          and all(held.get(k) == item[k] for k in keys)]
    return at[0] if len(at) == 1 else None


def _clean(value):
    """A new part as sent, without the keys it sets to null."""
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_clean(v) for v in value]
    return copy.deepcopy(value)


def _own_id(item, key, items):
    """An added door or window with no id gets one its room does not use; the caller makes
    it the building's own (acs_opening_identity.rekey_new_openings)."""
    if key in OPENINGS and _ident(item) is None:
        used, n = {_ident(i) for i in items}, 1
        while "%s_new_%d" % (key[:-1], n) in used:
            n += 1
        item["id"] = "%s_new_%d" % (key[:-1], n)
    return item


def _template(plan, name):
    """The floor a reply means: a floor's name, else a level's id when that level is alone on it."""
    floors = plan["floors"]
    if not isinstance(name, str):
        return None
    if name in floors:
        return name
    named = [lv for lv in plan["levels"] if isinstance(lv, dict) and lv.get("id") == name]
    if len(named) == 1:
        template = named[0].get("template")
        if sum(1 for lv in plan["levels"] if isinstance(lv, dict) and lv.get("template") == template) == 1:
            return template
        raise ChangesError("floor %s is shared by more than one level" % name)
    return None


def _level_at(levels, item):
    """Where the level a reply mentions is: by its id, else by a floor only it uses, else by its index."""
    for key in ("id", "template", "index"):
        value = item.get(key)
        if value is None:
            continue
        at = [i for i, lv in enumerate(levels) if isinstance(lv, dict) and lv.get(key) == value]
        if len(at) == 1:
            return at[0]
        if key == "id":
            break                          # a new level, or one the plan gives no id
    at = [i for i, lv in enumerate(levels) if isinstance(lv, dict) and lv.get("id") is None
          and item.get("template") is not None and lv.get("template") == item["template"]
          and lv.get("index") == item.get("index")]
    return at[0] if len(at) == 1 else None


def _copy_floors(plan, copies):
    for item in copies:
        source, name, wanted = item.get("from"), item.get("to"), item.get("levels")
        source = _template(plan, source) if isinstance(source, str) else None
        if source is None or not isinstance(name, str) or not name or name in plan["floors"]:
            raise ChangesError("a floor copy names no floor, or one that exists")
        if not isinstance(wanted, list) or not wanted:
            raise ChangesError("a floor copy names no level")
        plan["floors"][name] = copy.deepcopy(plan["floors"][source])
        for ident in wanted:
            at = [i for i, lv in enumerate(plan["levels"]) if isinstance(lv, dict)
                  and lv.get("template") == source and ident in (lv.get("id"), lv.get("index"))]
            if len(at) != 1:
                raise ChangesError("level %s is not on the copied floor" % ident)
            plan["levels"][at[0]] = dict(plan["levels"][at[0]], template=name)


def _rooms(plan, floors):
    if not isinstance(floors, dict):
        raise ChangesError("floors is not an object")
    for name, floor in floors.items():
        template = _template(plan, name)
        if isinstance(floor, list):
            floor = {"rooms": floor}
        if not isinstance(floor, dict):
            raise ChangesError("floor %s is not an object" % name)
        rooms = floor.get("rooms")
        if rooms is not None and not (isinstance(rooms, list) and all(_ident(r) for r in rooms)):
            raise ChangesError("a room of floor %s has no id" % name)
        if template is None:
            if not any(isinstance(lv, dict) and lv.get("template") == name for lv in plan["levels"]):
                raise ChangesError("no level is on floor %s" % name)
            template = name
            plan["floors"][name] = {"rooms": []}
        held = plan["floors"][template]
        other = {k: v for k, v in floor.items() if k != "rooms"}
        held = _merge(held, other) if other else dict(held)
        kept = list(held.get("rooms") or [])
        for room in rooms or []:
            at = _find(kept, room["id"], "room")
            if at is None and not isinstance(room.get("rect"), list):
                raise ChangesError("room %s is not on floor %s" % (room["id"], name))
            if at is None:
                room = _merge({}, room)
                kept.append(room)
            else:
                kept[at] = _merge(kept[at], room)
        held["rooms"] = kept
        plan["floors"][template] = held


def _levels(plan, levels):
    if not isinstance(levels, list) or not all(isinstance(lv, dict) for lv in levels):
        raise ChangesError("levels is not a list of objects")
    before, out, made = plan["levels"], list(plan["levels"]), {}
    for item in levels:
        at = _level_at(before, item)
        if at is not None:
            name, source = item.get("template"), before[at].get("template")
            if isinstance(name, str) and (name not in plan["floors"] or name in made):
                # A saved level moved to a floor of its own: that floor starts as the one it had,
                # so that the rooms the reply does not mention are still there.
                if made.setdefault(name, source) != source or source not in plan["floors"]:
                    raise ChangesError("floor %s is made of two" % name)
                plan["floors"].setdefault(name, copy.deepcopy(plan["floors"][source]))
            out[at] = _merge(out[at], item)
        elif isinstance(item.get("template"), str) and item.get("index") is not None:
            out.append(_clean(item))
        else:
            raise ChangesError("a level is not in the plan")
    if all(type(lv.get("index")) is int for lv in out):
        out.sort(key=lambda lv: lv["index"])
    plan["levels"] = out


def _measured(value):
    return value if type(value) in (int, float) and math.isfinite(value) else None


def _standing(levels, first, base, rise):
    """The storeys as the reply gives them already follow one another, by number and by height."""
    if [lv.get("index") for lv in levels] != [first + i - base for i in range(len(levels))]:
        return False
    heights = [_measured(lv.get("elevation")) for lv in levels]
    return rise is None or None not in heights and all(
        0 < over - z < rise(lv) + 2 for lv, z, over in zip(levels, heights, heights[1:]))


def restack(before: dict, plan: dict) -> dict:
    """``plan`` with its storeys counted again when an edit added or removed one, or gave two the
    same number: the ground storey keeps its number and its level, what is under the ground stays
    under it (-1, -2, …), each storey stands on the one below it, and a roof stays on top. A name
    that only counts its storey counts it anew, unless the reply gave it a name. One place for every
    written edit, whichever way the reply was written. ``plan`` itself when the storeys are the
    ones the saved plan had, or already stand one on another under their own numbers."""
    saved = [lv for lv in before.get("levels") or [] if isinstance(lv, dict)]
    levels = plan.get("levels")
    if (not isinstance(levels, list) or levels == before.get("levels") or not all(isinstance(lv, dict) for lv in levels)
            or not saved or any(type(lv.get("index")) is not int for lv in saved)):
        return plan
    storey = _measured(plan.get("floor_height")) or 3.2
    roofs = [lv for lv in levels if lv.get("kind") == "roof"]
    kept = [(at, lv) for lv in levels if lv.get("kind") != "roof" for at in [_level_at(saved, lv)] if at is not None]
    if len({at for at, _ in kept}) != len(kept):
        return plan                            # two storeys of the reply are one of the plan: not a list to count
    added = [lv for lv in levels if lv.get("kind") != "roof" and not any(lv is k for _, k in kept)]
    if not added and len(kept) == sum(lv.get("kind") != "roof" for lv in saved) \
            and [lv.get("index") for _, lv in kept] == [saved[at]["index"] for at, _ in kept]:
        return plan
    told = any(_measured(lv.get("elevation")) is not None for lv in saved)
    was = {id(lv): saved[at] for at, lv in kept}

    def rise(lv):                              # floor to floor, as the saved plan had it
        own = was.get(id(lv), lv)
        here = _measured(own.get("elevation"))
        over = [z for z in (_measured(other.get("elevation")) for other in saved) if z is not None and here is not None and z > here]
        return min(over) - here if own is not lv and over else _measured(lv.get("height")) or storey

    from acs_storey_names import recount, under_street

    def counted(numbered):                     # «الدور الثاني» is «الدور الأول» once the first floor is gone
        text = lambda lv: lv["name"] if isinstance(lv.get("name"), str) else ""
        here = {at for at, _ in kept}
        rows = [(text(lv), was[id(lv)]["index"] if text(lv) and lv["name"] == was.get(id(lv), {}).get("name") else None, n)
                for lv, n in numbered] + [(text(lv), lv["index"], None) for at, lv in enumerate(saved) if at not in here and lv.get("kind") != "roof"]
        return [dict(lv, name=name) if name != text(lv) else lv for (lv, _), name in zip(numbered, recount(rows))]

    low = {id(rows[at]) for rows in (levels, saved) for at in under_street(rows)}
    under = lambda lv: id(lv) in low

    order = [lv for _, lv in sorted(kept, key=lambda pair: saved[pair[0]]["index"])]
    if len({lv.get("index") for lv in order}) == len(order) and all(type(lv.get("index")) is int for lv in order):
        order.sort(key=lambda lv: lv["index"])  # the reply may have counted them itself
    for lv in added:                           # by its height while every storey says one, else by its number
        high = all(_measured(other.get("elevation")) is not None for other in order)
        z, n = _measured(lv.get("elevation")) if high else None, lv.get("index")
        at = next((i for i, other in enumerate(order) if (
            other["elevation"] > z - 0.01 if z is not None else
            type(n) is int and type(other.get("index")) is int and other["index"] >= n)), len(order))
        order.insert(at, lv)
    order.sort(key=lambda lv: not under(lv))
    base = next((i for i, lv in enumerate(order) if not under(lv)), len(order))
    first = min((lv["index"] for lv in saved if lv.get("kind") != "roof" and not under(lv)), default=0)
    if _standing(order + roofs, first, base, rise if told else None):
        named = counted([(lv, lv["index"]) for lv in levels])
        return plan if named == levels else dict(plan, levels=named)
    ground = [_measured(lv.get("elevation")) for lv in saved if lv["index"] == first]
    z = ground[0] if ground and ground[0] is not None else first * storey
    height = {}
    for i in range(base, len(order)):
        height[i], z = z, z + rise(order[i])
    top, z = z, height.get(base, 0.0)
    for i in range(base - 1, -1, -1):
        z -= rise(order[i])
        height[i] = z
    out = []
    for i, lv in enumerate(counted([(lv, first + i - base) for i, lv in enumerate(order)]) + roofs):
        lv = dict(lv, index=first + min(i, len(order)) - base)
        if told:
            lv["elevation"] = round(height.get(i, top), 3)
        elif _measured(lv.get("elevation")) is not None and abs(lv["elevation"] - lv["index"] * storey) > storey / 2:
            del lv["elevation"]                # the storeys are counted by their number here
        out.append(lv)
    return dict(plan, levels=out)


def _lists(holder, ident, within):
    """Every list under ``holder`` with the element ``ident``: (list, position)."""
    found = []
    for key, value in holder.items():
        if not isinstance(value, list):
            continue
        for i, item in enumerate(value):
            if not isinstance(item, dict):
                continue
            if _ident(item) == ident and within in (None, key):
                found.append((holder, key, i))
            found += _lists(item, ident, within)
    return found


def _drop(holder, item, what):
    ident, within = item.get("id"), item.get("in")
    found = _lists(holder, ident, within) if isinstance(ident, str) and ident else []
    if len(found) != 1:
        raise ChangesError("%s %s to remove is not one element of the plan" % (what, ident))
    owner, key, i = found[0]
    owner[key] = owner[key][:i] + owner[key][i + 1:]


def _remove(plan, removed):
    spare = []                                 # floors to drop: the plan of no level, whole or room by room
    for item in removed:
        if item.get("floor") is not None and not any(k in item for k in ("room", "id", "in")):
            if not isinstance(item["floor"], str) or item["floor"] not in plan["floors"]:
                raise ChangesError("floor %s to remove is not in the plan" % item["floor"])
            spare.append(item["floor"])
        elif item.get("floor") is not None:
            template = _template(plan, item["floor"])
            rooms = list(plan["floors"].get(template, {}).get("rooms") or []) if template else []
            at = _find(rooms, item.get("room"), "room") if item.get("room") else None
            if at is None:
                raise ChangesError("room %s to remove is not in the plan" % item.get("room"))
            if item.get("id") is None:
                if item.get("in") is not None:
                    raise ChangesError("an element to remove has no id")
                del rooms[at]
            else:
                rooms[at] = copy.deepcopy(rooms[at])
                _drop(rooms[at], item, "element")
            plan["floors"][template] = dict(plan["floors"][template], rooms=rooms)
            if not rooms and template not in _used(plan):
                spare.append(template)
        elif item.get("site") is not None:
            site = copy.deepcopy(plan.get("site") or {})
            _drop(site, {"id": item.get("id"), "in": item["site"] if isinstance(item["site"], str) else None}, "site element")
            plan["site"] = site
        elif item.get("level") is not None:
            at = [i for i, lv in enumerate(plan["levels"]) if isinstance(lv, dict)
                  and item["level"] in (lv.get("id"), lv.get("index"))]
            if len(at) != 1:
                raise ChangesError("level %s to remove is not in the plan" % item["level"])
            plan["levels"].pop(at[0])
        else:
            raise ChangesError("a removal names nothing")
    if removed and not plan["levels"]:
        raise ChangesError("no storey is left")
    for template in spare:
        if template in _used(plan):            # a storey is removed by its level, never through its floor
            raise ChangesError("floor %s to remove is the floor of a level" % template)
        plan["floors"].pop(template, None)


def _meta(plan, meta):
    if not isinstance(meta, dict):
        raise ChangesError("meta is not an object")
    said = {k: v for k, v in meta.items() if not k.startswith(SERVER_META)}
    records = {k: said.pop(k) for k in RECORDS if k in said}
    out = dict(plan.get("meta") or {})
    for key, value in said.items():
        if value is None:
            out.pop(key, None)
        else:
            both = isinstance(out.get(key), dict) and isinstance(value, dict) and key != "chat_outcome"
            out[key] = _merge(out[key], value, key) if both else _clean(value)
    for key, lines in records.items():
        held = out.get(key) if isinstance(out.get(key), list) else [out[key]] if out.get(key) else []
        new = [v for v in (lines if isinstance(lines, list) else [lines])
               if (isinstance(v, str) and v.strip() or isinstance(v, dict) and v) and v not in held]
        if new:
            out[key] = held + new
    plan["meta"] = out


def _used(plan):
    return {lv.get("template") for lv in plan["levels"] if isinstance(lv, dict) and isinstance(lv.get("template"), str)}


def apply(building: dict, reply: dict) -> dict:
    """The saved plan with the reply's changes. ``building`` is not touched; its untouched
    rooms are in the result as they were. Raises ChangesError when a change does not fit it."""
    edit, removed, copies = _parts(reply)
    plan = dict(building, floors=dict(building.get("floors") or {}), levels=list(building.get("levels") or []))
    used = _used(plan)
    _copy_floors(plan, copies)
    for key, value in edit.items():
        if key == "floors" or edit is reply and key in ("chat_outcome", "assumptions"):
            continue
        if key == "levels":
            _levels(plan, value)
        elif key == "meta":
            _meta(plan, value)
        elif key.startswith("_"):
            continue                       # the plan's identity record is the server's
        elif value is not None and (key in PLAN_KEYS or key in building):
            plan[key] = _merge(plan.get(key), value, key)
        else:
            raise ChangesError("%s is not a part of a plan" % key)
    if edit.get("floors") is not None:
        gone = [k for k, v in edit["floors"].items() if v is None] if isinstance(edit["floors"], dict) else []
        _rooms(plan, {k: v for k, v in edit["floors"].items() if k not in gone} if gone else edit["floors"])
        removed = removed + [{"floor": k} for k in gone]        # a null key is a removal here too
    _remove(plan, removed)
    for template in used - _used(plan):
        plan["floors"].pop(template, None)  # the last level on it is on another floor now
    # What the reply says of itself may stand beside the changes instead of in meta.
    if edit is not reply and isinstance(reply.get("meta"), dict):
        _meta(plan, reply["meta"])
    for key in ("chat_outcome", "assumptions"):
        if reply.get(key) is not None:
            _meta(plan, {key: reply[key]})
    return copy.deepcopy(plan)
