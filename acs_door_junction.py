"""Keep a bedroom leaf clear of the cross wall at a hall junction.

An opening that fits on the bedroom's long wall can still straddle two
neighbours. The sheets and meshes cut the long wall but leave the transverse
one in place. Only align to the hall that already holds the centre of the door.
The workspace's usual review, lock and recorded-repair rules apply.
"""
import copy

import acs_residential_access as access
import acs_room_shape as shape

CODE = 'BEDROOM_DOOR_JUNCTION'
VERSION_KEY = 'acs_bedroom_door_review'
VERSION = 'acs.bedroom-door/1'
HALL = ('corridor', 'hallway', 'hall', 'lobby', 'entrance')
EPS = access.EPS


def enabled(model):
    meta = model.get('meta')
    return isinstance(meta, dict) and meta.get(VERSION_KEY) == VERSION


def start_review(model):
    """Opt in only at admission of a newly generated, affected designer draft.

    A saved plan's review is also its export contract. Reopening an earlier
    revision must not silently change approval, geometry or its review packet.
    """
    if next(_conflicts(model), None) is None:
        return model
    return dict(model, meta={**(model.get('meta') or {}), VERSION_KEY: VERSION})


def _conflicts(model):
    """Rectangular bedroom to hall junctions with an actual transverse wall."""
    for template, rooms in access._rooms_of(model):
        halls = [r for r in rooms if r.get('role') in HALL and not shape.has_shape(r)]
        for room in rooms:
            if room.get('role') != 'bedroom' or shape.has_shape(room):
                continue
            for door in room.get('doors') or []:
                side = door.get('edge') if isinstance(door, dict) else None
                if side not in access.OPPOSITE or access.open_passage(door) or not access.wall(room, side):
                    continue
                span = access._door_span(room, side, door)
                line, start, end = access.edge(room, side)
                if not span or span[0] < start - EPS or span[1] > end + EPS:
                    continue
                centre = sum(span) / 2
                back = access.OPPOSITE[side]
                ends = ('W', 'E') if side in ('N', 'S') else ('N', 'S')
                for hall in halls:
                    other, lo, hi = access.edge(hall, back)
                    if abs(line - other) > EPS or not lo + EPS < centre < hi - EPS or not access.wall(hall, back):
                        continue
                    half = shape.wall_t_of(model, hall) / 2
                    if ((lo > start + EPS and access.wall(hall, ends[0]) and span[0] < lo + half - EPS)
                            or (hi < end - EPS and access.wall(hall, ends[1]) and span[1] > hi - half + EPS)):
                        yield template, room, door, hall, span
                    break


def findings(model):
    return [{'code': CODE, 'room_ref': [template, room['id']],
             'message': 'جدار متعامد عند الممر يضيّق فتحة باب «' + str(room.get('name') or 'غرفة النوم')
                        + '». حرّك الباب على نفس الجدار حتى تخلو الفتحة بكامل عرضها.'}
            for template, room, *_ in _conflicts(model)]


def _clear(room, side, skip, centre, radius, margin):
    """Do not slide into another opening, or into furniture on the approach."""
    for item in (room.get('doors') or []) + (room.get('windows') or []):
        if item is skip or item.get('edge') != side:
            continue
        span = access._door_span(room, side, item)
        if not span or min(span[1], centre + radius) > max(span[0], centre - radius) + EPS:
            return False
    line, _, _ = access.edge(room, side)
    axis = int(side in ('W', 'E'))
    for obj in (room.get('objects') or []) + (room.get('furniture') or []):
        if obj.get('count', 1) != 1 or not all(type(obj.get(k)) in (float, int) for k in ('x', 'z', 'w', 'd')):
            return False
        pos = [room['rect'][0] + obj['x'], room['rect'][1] + obj['z']]
        size = [obj['w'], obj['d']]
        if (abs(pos[axis] - centre) < radius + size[axis] / 2
                and abs(pos[1-axis] - line) < radius * 2 + margin + size[1-axis] / 2):
            return False
    return True


def slide(model, requirements, brief, *, locked=(), disclose=False):
    """Move a door and its exact twin together on the original shared edge."""
    candidate = copy.deepcopy(model)
    notes = []
    for template, room, door, hall, span in _conflicts(candidate):
        if any((template, r['id']) in locked for r in (room, hall)):
            continue
        if room.get('unit_id') != hall.get('unit_id'):
            continue
        side = door['edge']
        back = access.OPPOSITE[side]
        _, start, end = access.edge(room, side)
        _, lo, hi = access.edge(hall, back)
        # Retain the nominal width and leave a 5 cm jamb at the finished face.
        radius = (span[1] - span[0]) / 2
        margin = max(shape.wall_t_of(model, r) for r in (room, hall)) / 2 + 0.05
        left, right = max(start, lo) + radius + margin, min(end, hi) - radius - margin
        if right < left:
            continue
        centre = min(max(sum(span) / 2, left), right)
        twins = [item for item in hall.get('doors') or [] if item.get('edge') == back
                 and (other := access._door_span(hall, back, item))
                 and min(other[1], span[1]) > max(other[0], span[0]) + EPS]
        if len(twins) > 1:
            continue
        twin = twins[0] if twins else None
        if twin and any(abs(a - b) > EPS for a, b in zip(span, access._door_span(hall, back, twin))):
            continue
        if not (_clear(room, side, door, centre, radius, margin)
                and _clear(hall, back, twin, centre, radius, margin)):
            continue
        pair = access._one_centre(start, round(centre - start, 6), lo)
        if pair is None:
            continue
        door['offset'] = pair[0]
        if twin:
            twin['offset'] = pair[1]
        notes.append('نُقل باب «' + str(room.get('name') or 'غرفة النوم') + '» على جداره بعيدًا عن تقاطع الممر دون تغيير عرضه.')
    return (candidate, notes) if notes else (model, [])
