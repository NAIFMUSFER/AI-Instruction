"""Read-only fit-out of an edited draft, paired with its existing plan projection.

Only visual dimensions and labels cross this boundary. The frozen building, source
documents, user notes and approval receipts never travel in a preview.
"""
from collections import Counter
import math
import re

_ITEMS = ('furniture', 'objects')
_MAX = 600
_FITOUT = re.compile(r'أثاث|اثاث|تأثيث|فرش|تجهيز|مكونات|معدات|كراسي|كرسي|طاول|كاونتر|كنب|مقهى|كوفي|ماكين|furnitur|table|chair|coffee|counter|equipment', re.I)


def _number(x):
    return type(x) in (int, float) and -10000 <= x <= 10000 and math.isfinite(x)


def _visual(source, keys):
    """Do not spread a nested dictionary or an arbitrary property into the viewer."""
    fields = {}
    for key in keys.split():
        v = source.get(key)
        if _number(v):
            fields[key] = v
        elif key in ('name', 'kind', 'type', 'role', 'mat', 'material', 'dir', 'edge', 'color',
                     'wall_color', 'floor_color', 'ceiling_color') and isinstance(v, str):
            fields[key] = v.replace('|', ' ')[:120]
    return fields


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


def _seating_overlap(data):
    """Screen axis-aligned single chairs/tables in plan only. A chair may
    tuck under a table, so this is a review note, never a collision verdict."""
    def single(o):
        return (o.get('count', 1) == 1 and not o.get('rot')
                and o.get('w', 0) > 0 and o.get('d', 0) > 0)

    pieces = [o for o in data.get('objects', []) if single(o)]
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
    if result['total'] > _MAX or len(model['levels']) > 24:
        return result
    # Avoid presenting a broken or simplified version of an unsupported space.
    # A missing layout leaves the inventory and the exact 2D plan available.
    import acs_room_shape as shape
    spaces = []
    size = 0
    for level in model['levels']:
        for room in model['floors'][level['template']]['rooms']:
            if shape.has_shape(room) or any(room.get(k) for k in ('docks','racks','stations','lanes')):
                return result
            data = _visual(room, 'role wall_h wall_t wall_color floor_color ceiling_color')
            walls = room.get('walls')
            if isinstance(walls, list) and all(edge in ('N','S','E','W') for edge in walls):
                data['walls'] = list(walls)
            elif walls in ('none','all','glass'):
                data['walls'] = walls
            for collection, keys in (
                    ('doors','edge offset width height material color'), ('windows','edge offset width height sill'),
                    ('points','type x z height'), ('objects','kind name mat color x y z w d h count pitch dir rot height'),
                    ('furniture','name mat x z w d h')):
                items = []
                for obj in room.get(collection) or []:
                    size += 1
                    if size > 1500 or not isinstance(obj, dict) or any(k in obj for k in ('form','stair','stair_provenance')):
                        return result
                    item = _visual(obj, keys)
                    if collection in _ITEMS and not all(k in item for k in ('x','z')):
                        return result
                    if collection == 'furniture' and any(item.get(k,0)<=0 for k in ('w','d','h')):
                        return result
                    if collection in ('windows','doors'):
                        if 'width' not in item and _number(obj.get('w')):
                            item['width'] = obj['w']
                        if item.get('edge') not in ('N','S','E','W') or 'offset' not in item:
                            return result
                    items.append(item)
                if items:
                    data[collection] = items
            if _seating_overlap(data):
                result['seating_overlap'] = True
            spaces.append([level['index'],room['id'],data])
            if len(spaces) > 300:
                return result
    result.update(spaces=spaces, heights=_visual(model,'wall_h wall_t floor_height'))
    return result
