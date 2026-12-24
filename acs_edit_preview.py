"""What an edit changed in a draft's pieces, and a draft's own model for the 3D view.

The comparison (edit_preview) travels with every view of the version: names and counts only.
The model (draft_model) is read when the member opens the 3D, and is for show: no file is
made from it, and approval alone still makes files (acs_workspace_service.artifact).
"""
from collections import Counter
import copy
import math
import re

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


def draft_model(store, project_id, actor_id, revision_id):
    """The saved model of a version of the member's own project, for the 3D view.

    Owner 2026-12-24: a ready design opens on its model at once. An edit of it, or a quick
    draft, opened on a reduced sketch or on none (a store with racks, a room with a bay had
    none at all), so a design looked poorer after an edit than before it. Every draft is now
    drawn from the plan that is saved, as its approved version will be.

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
    return {"revision_id": revision.id, "model_hash": revision.model_hash, "building": building,
            "changed_level": changed}
