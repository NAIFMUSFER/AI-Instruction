"""What an edit changed in a draft's pieces, and a draft's own model for the 3D view.

The comparison (edit_preview) travels with every view of the version: names and counts, and
what changed in the rooms, their openings and the site, in plain words.
The model (draft_model) is read when the member opens the 3D, with the server's own drawing
of it (draft_file), and both are for show: approval alone makes files (acs_workspace_service.artifact).
"""
from collections import Counter
import copy
import logging
import math
import re

from acs_geometry_contract import stair_room

_ITEMS = ('furniture', 'objects')
_MAX = 600
_FITOUT = re.compile(r'أثاث|اثاث|تأثيث|فرش|تجهيز|مكونات|معدات|كراسي|كرسي|طاول|كاونتر|كنب|مقهى|كوفي|ماكين|furnitur|table|chair|coffee|counter|equipment', re.I)


def _number(x):
    return type(x) in (int, float) and -10000 <= x <= 10000 and math.isfinite(x)


def _counts(model):
    counts = Counter()
    for level in model['levels']:
        for room in model['floors'][level['template']]['rooms']:
            for kind in _ITEMS:
                for item in room.get(kind) or []:
                    if not isinstance(item, dict):
                        return None
                    name = item.get('name') or item.get('kind') or ('قطعة أثاث' if kind == 'furniture' else 'عنصر')
                    count = item.get('count', 1) if kind == 'objects' else 1
                    if type(count) is not int or not 1 <= count <= 200:
                        return None
                    counts[str(name).strip()[:80]] += count
    return counts


def _seating_overlap(room):
    """Screen axis-aligned single chairs/tables in plan only. A chair may
    tuck under a table, so this is a review note, never a collision verdict."""
    def single(o):
        return (isinstance(o, dict) and o.get('count', 1) == 1 and not o.get('rot')
                and all(_number(o.get(k)) for k in ('x', 'z', 'w', 'd')) and o['w'] > 0 and o['d'] > 0)

    pieces = [o for o in room.get('objects') or [] if single(o)]
    tables = [o for o in pieces if o.get('kind') == 'table']
    for chair in pieces:
        if chair.get('kind') != 'chair':
            continue
        for table in tables:
            if all(abs(table[axis]-chair[axis])+.001 < (table[size]+chair[size])/2
                   for axis, size in (('x','w'), ('z','d'))):
                return True
    return False


_SHOWN = 6   # lines told; the rest are counted
_WAYS = ('corridor', 'hall', 'lobby', 'entrance', 'circulation')     # beside the stairs


def _said(thing, fallback):
    return "«" + (str(thing.get("name") or "").strip()[:60] or fallback) + "»"


def _metres(value):
    return ("%.2f" % value).rstrip("0").rstrip(".")


def _place(level, room, opening):
    """Where an opening stands in plan: a door two rooms record is one door."""
    x, z, w, d = room["rect"]
    at = float(opening.get("offset") or 0)
    edge = opening.get("edge")
    spot = {"N": (x + at, z), "S": (x + at, z + d), "W": (x, z + at), "E": (x + w, z + at)}.get(edge, (x, z))
    return level, round(spot[0] * 4), round(spot[1] * 4)


def _site_items(model):
    site = model.get("site") if isinstance(model.get("site"), dict) else {}
    return [item for key in ("features", "garden") for item in site.get(key) or [] if isinstance(item, dict)]


def changes(old, new):
    """What an edit changed, a line each: a room's name and clear size, a room added or taken
    out, its doors and windows, the site's elements. Live 2026-12-24: a member asked for a room
    to become an office and for a wider window, both were done, and the page answered that no
    furniture was found. Only what is seen to differ is said; nothing says the rest is the same."""
    from acs_room_dimensions import clear_sizes
    before = {(level, room.get("id")): room for level, room in _rooms(old, False)}
    after = {(level, room.get("id")): room for level, room in _rooms(new, False)}
    sizes = [clear_sizes(m) for m in (old, new)]
    template = [{level["index"]: level["template"] for level in m["levels"]} for m in (old, new)]
    lines, doors = [], {}

    def size(which, key):
        return sizes[which].get((template[which].get(key[0]), key[1]))

    site = [Counter(str(item.get("name") or "").strip()[:60] for item in _site_items(m)) for m in (old, new)]
    for key, room in after.items():
        was = before.get(key)
        if was is None:
            clear = size(1, key)
            lines.append("أُضيف " + _said(room, "فراغ") + (" (%s × %s م)" % tuple(map(_metres, clear)) if clear else ""))
            continue
        if was == room:
            continue
        if str(was.get("name")) != str(room.get("name")):
            lines.append("تغيّر اسم %s إلى %s" % (_said(was, "فراغ"), _said(room, "فراغ")))
        one, two = size(0, key), size(1, key)
        if one and two and any(abs(a - b) > .009 for a, b in zip(one, two)):
            lines.append("مقاس %s من %s × %s إلى %s × %s م" % ((_said(room, "فراغ"),) + tuple(map(_metres, tuple(one) + tuple(two)))))
        elif list(was["rect"][:2]) != list(room["rect"][:2]):
            lines.append("تغيّر موضع " + _said(room, "فراغ"))
        for kind, label, added, gone in (("windows", "نافذة", "أُضيفت نافذة إلى ", "أُزيلت نافذة من "),
                                         ("doors", "باب", "أُضيف باب إلى ", "أُزيل باب من ")):
            had = {o.get("id"): o for o in was.get(kind) or [] if isinstance(o, dict)}
            has = {o.get("id"): o for o in room.get(kind) or [] if isinstance(o, dict)}
            for ident in list(has) + [i for i in had if i not in has]:
                a, b = had.get(ident), has.get(ident)
                if a == b:
                    continue
                if a is None or b is None:
                    line = (added if a is None else gone) + _said(room, "فراغ")
                    told = []
                else:
                    line = None
                    told = ["%s من %s إلى %s م" % (word, _metres(a[k]), _metres(b[k]))
                            for k, word in (("width", "العرض"), ("height", "الارتفاع"), ("sill", "ارتفاع الجلسة"))
                            if _number(a.get(k)) and _number(b.get(k)) and abs(a[k] - b[k]) > .009]
                    if not told and (a.get("edge"), a.get("offset")) != (b.get("edge"), b.get("offset")):
                        told = ["تغيّر الموضع"]
                if told:
                    line = "%s %s: %s" % (label, _said(room, "فراغ"), "، ".join(told))
                if not line:
                    continue
                if kind == "doors":
                    spot = _place(key[0], room if b else was, b or a)
                    if spot in doors:   # its other side: a room's name says more than a corridor's
                        if doors[spot][1]:
                            lines[doors[spot][0]] = line
                        continue
                    doors[spot] = (len(lines), stair_room(room) or room.get("role") in _WAYS)
                lines.append(line)
    moved = {str(room.get("name") or "").strip()[:60] for key, room in before.items() if key not in after}
    for key, room in before.items():
        # An open-air room moved to the site's elements (a pool) is still there.
        if key not in after and not site[1][str(room.get("name") or "").strip()[:60]]:
            lines.append("أُزيل " + _said(room, "فراغ"))
    for sign, word in ((site[1] - site[0], "أُضيف إلى الموقع "), (site[0] - site[1], "أُزيل من الموقع ")):
        for name, count in sign.items():
            if name and name not in moved:
                lines.append(word + "«" + name + "»" + (" × %d" % count if count > 1 else ""))
    return lines


def edit_preview(ws, revision, history):
    """Project the saved revision, never the originating designer attachment."""
    from acs_ready_examples import NOTE
    # A full design: the designer's, or a ready design, whose draft opens in 3D too.
    full = ('تصميم ACS Designer ·', NOTE)
    if not revision.parent_id:
        return None
    by_id = {h['revision_id']: h for h in history}
    row = by_id.get(revision.id)
    if not row or row['state'] != 'DRAFT' or str(revision.note).startswith('تصميم ACS Designer ·'):
        return None
    model = revision.model
    old = ws.get(revision.parent_id).model
    designer = False
    for _ in range(len(by_id)):
        row = by_id.get(row.get('parent_id'))
        if not row:
            break
        if str(row.get('note')).startswith(full):
            designer = True
            break
    current, previous = _counts(model), _counts(old)
    if current is None or previous is None:
        return None
    if not designer and current == previous and not _FITOUT.search(str(revision.note)) and not str(revision.note).startswith("إضافة سور "):
        return None
    added, removed = current - previous, previous - current
    result = dict(revision_id=revision.id, model_hash=revision.model_hash,
                  parent_id=revision.parent_id, read_only=True, total=sum(current.values()),
                  added=added.most_common(8), removed=removed.most_common(8),
                  additions=sum(added.values()), removals=sum(removed.values()))
    try:
        lines = changes(old, model)
    except Exception:
        lines = []   # an older plan with a part missing: told as before
    if lines:
        result['changes'], result['more'] = lines[:_SHOWN], max(0, len(lines) - _SHOWN)
    # «خل غرف النوم ٤» on a plan that has four: nothing drawn differs, and his request does.
    from acs_plan_bridge import CHAT_FOLLOWED_LEAD, _line_key
    notes = lambda m: [a for a in (m.get('meta') or {}).get('assumptions') or [] if isinstance(a, str) and a.startswith(CHAT_FOLLOWED_LEAD)]
    before = {_line_key(a) for a in notes(old)}      # a reply may write the note of an earlier edit back with its marks changed
    asked = [a for a in notes(model) if _line_key(a) not in before]
    if asked:
        result['asked'] = asked[0]
    if result['total'] <= _MAX and any(_seating_overlap(room) for _, room in _rooms(model)):
        result['seating_overlap'] = True
    return result


def _rooms(model, roof=True):
    """Every room of every storey, with its storey's number; roof=False leaves the roof out."""
    for level in model['levels']:
        if not roof and level.get('kind') == 'roof':
            continue
        for room in model['floors'][level['template']]['rooms']:
            yield level['index'], room


_FILE_MAX = 12 * 1024 * 1024   # as an approved file is delivered (acs_workspace_service.artifact)


def draft_file(revision):
    """The draft drawn by the builder of the approved files, so a design looks the same before
    and after its approval: its stairs, its floors and outer walls, and the doorways the room
    beside records. None when it cannot be drawn: the page then draws the plan itself.
    """
    try:
        from tools.acs_plan_handoff import compile_draft_view
        return compile_draft_view(revision, _FILE_MAX)
    except Exception as error:
        logging.getLogger(__name__).warning("a draft's 3D file was not made: %s", type(error).__name__)
        return None


def draft_model(store, project_id, actor_id, revision_id):
    """The saved model of a version of the member's own project, for the 3D view.

    Owner 2026-12-24: a ready design opens on its model at once. An edit of it, or a quick
    draft, opened on a reduced sketch or on none (a store with racks, a room with a bay had
    none at all), so a design looked poorer after an edit than before it. Every draft is now
    drawn from the plan that is saved, by the builder that will draw its approved version
    (`gltf`, left out when it could not be made).

    Two notes for the view, never saved: `changed_level`, the one storey the edit changed
    (None when it is several, or the plot), and meta.acs_emptied_rooms, the rooms whose own
    pieces the edit took away. The view adds no furniture of its own there: it would read as
    an edit not done.
    """
    import acs_workspace_service as SERVICE
    from acs_plan_review import PlanError
    if not isinstance(revision_id, str) or not 0 < len(revision_id) <= 160:
        raise PlanError("INVALID_PLAN_COMMAND", "النسخة غير محددة.")
    ws = SERVICE.workspace(store, project_id, actor_id)
    revision = ws.get(revision_id)
    building, changed = copy.deepcopy(revision.model), None
    if revision.parent_id:
        before = {(level, room.get('id')): room for level, room in _rooms(ws.get(revision.parent_id).model, False)}
        after = {(level, room.get('id')): room for level, room in _rooms(building, False)}
        levels = {key[0] for key in before.keys() | after.keys() if before.get(key) != after.get(key)}
        changed = levels.pop() if len(levels) == 1 else None
        emptied = [f"{level}|{ident}" for (level, ident), room in after.items()
                   if any(before.get((level, ident), {}).get(k) for k in _ITEMS) and not any(room.get(k) for k in _ITEMS)]
        if emptied:
            building['meta'] = dict(building.get('meta') or {}, acs_emptied_rooms=emptied)
    file = draft_file(revision)
    return {"revision_id": revision.id, "model_hash": revision.model_hash, "building": building,
            "changed_level": changed, **({"gltf": file} if file else {})}
