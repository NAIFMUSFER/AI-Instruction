"""Small sound buildings for the tests of the review, and one way to ask it about them.

No customer's plan, name or number: ``house`` is a villa of two storeys, ``flats`` two storeys of two
flats each on a shared lobby and stair, ``with_basement`` puts a storey under either. Every plan here
passes the review with no note, so a test that changes one thing measures that thing alone. North is
z = 0, east is x growing; a door's offset is its middle.
"""
from acs_plan_bridge import existing_geometry_verifier
from acs_plan_review import PlanWorkspace

WALLS = {"walls": "full"}
STOREYS = {-1: 'القبو', 0: 'الدور الأرضي', 1: 'الدور الأول', 2: 'الدور الثاني'}


def door(edge, offset, width=1.0, **more):
    return dict({'edge': edge, 'offset': offset, 'width': width, 'height': 2.1}, **more)


def window(edge, offset, width=1.4, **more):
    return dict({'edge': edge, 'offset': offset, 'width': width, 'height': 1.2, 'sill': .9}, **more)


def room(rid, role, rect, *doors, name=None, windows=(), **more):
    return dict({'id': rid, 'role': role, 'name': name or rid, 'rect': list(rect),
                 'doors': [dict(d) for d in doors], 'windows': [dict(w) for w in windows], 'objects': []},
                **dict(WALLS, **more))


def building(storeys, kind='villa', site=(24, 16)):
    """``storeys``: [(index, template, rooms, or None for a layout given already)]."""
    floors = {template: {'rooms': own} for _, template, own in storeys if own is not None}
    return {'meta': {'type': kind}, 'site': {'w': site[0], 'd': site[1]},
            'floor_height': 3.2, 'wall_h': 3.0, 'wall_t': .2,
            'levels': [{'id': 'L%d' % index, 'index': index, 'template': template, 'elevation': round(index * 3.2, 2),
                        'height': 3.2, 'name': STOREYS.get(index, 'دور')} for index, template, _ in storeys],
            'floors': floors}


def rooms(model, template):
    return {r['id']: r for r in model['floors'][template]['rooms']}


def house():
    """A villa, 12 x 9 m: a living room, a kitchen and a guest bathroom, two bedrooms over them."""
    ground = [
        room('hall', 'entrance', [5, 0, 3, 4], door('N', 1.5), door('W', 2), door('E', 2), door('S', 1.5), name='المدخل'),
        room('living', 'living', [0, 0, 5, 9], door('E', 2), name='الصالة', windows=[window('W', 4.5, 1.8)]),
        room('kitchen', 'kitchen', [8, 0, 4, 4], door('W', 2), door('S', 2), name='المطبخ', windows=[window('E', 2)]),
        room('bath', 'bathroom', [8, 4, 4, 5], door('N', 2), name='الحمام', windows=[window('E', 2.5, .6)]),
        room('stair_g', 'stairs', [5, 4, 3, 5], door('N', 1.5), name='الدرج', core_id='s1')]
    upper = [
        room('land', 'corridor', [5, 0, 3, 4], door('W', 2), door('E', 2), door('S', 1.5), name='الموزع',
             windows=[window('N', 1.5)]),
        room('bed1', 'bedroom', [0, 0, 5, 9], door('E', 2), name='غرفة نوم 1', windows=[window('W', 4.5, 1.8)]),
        room('bed2', 'bedroom', [8, 0, 4, 4], door('W', 2), door('S', 2), name='غرفة نوم 2', windows=[window('E', 2)]),
        room('bath_u', 'bathroom', [8, 4, 4, 5], door('N', 2), name='حمام علوي', windows=[window('E', 2.5, .6)]),
        room('stair_u', 'stairs', [5, 4, 3, 5], door('N', 1.5), name='الدرج', core_id='s1')]
    return building([(0, 'ground', ground), (1, 'upper', upper)])


def flats():
    """Two storeys, 16 x 12 m, two flats a storey: every room of a flat opens on its hall, the hall on the lobby."""
    def flat(unit, letter, turned):
        at = lambda x, z, w, d: [16 - x - w if turned else x, z, w, d]
        out, into = ('E', 'W') if turned else ('W', 'E')        # the outside wall's side, the lobby's side
        own = lambda part, role, rect, *doors, name, windows=(): room(
            unit + '_' + part, role, at(*rect), *doors, name='%s %s' % (name, letter), windows=windows, unit_id=unit)
        return [own('hall', 'entrance', [4.5, 2, 2, 10], door(out, 1.25), door(into, 7), door('N', 1, .8), door(out, 4.75),
                    door(out, 8.5), name='مدخل الشقة'),
                own('bed', 'bedroom', [0, 0, 4.5, 4.5], door(into, 3.25), name='غرفة نوم', windows=[window(out, 2.2)]),
                own('living', 'living', [0, 4.5, 4.5, 4.5], door(into, 2.25), name='الصالة', windows=[window(out, 2.2)]),
                own('kitchen', 'kitchen', [0, 9, 4.5, 3], door(into, 1.5), name='المطبخ', windows=[window(out, 1.5)]),
                own('bath', 'bathroom', [4.5, 0, 2, 2], door('S', 1, .8), name='الحمام', windows=[window('N', 1, .6)])]

    def storey(tag, street):
        return [room(tag + '_lobby', 'lobby', [6.5, 6, 3, 6], door('W', 3), door('E', 3), door('N', 1.5),
                     *([door('S', 1.5, 1.2)] if street else []), name='بهو الدور',
                     windows=[] if street else [window('S', 1.5)]),
                room(tag + '_stair', 'stairs', [6.5, 0, 3, 6], door('S', 1.5), name='الدرج', core_id='s1'),
                *flat(tag + '_a', 'أ', False), *flat(tag + '_b', 'ب', True)]
    return building([(0, 'ground', storey('g', True)), (1, 'upper', storey('u', False))], kind='apartments')


def with_store(rid, name, use):
    """house() with a room of 4 x 2 m behind the bathroom of both storeys: its hidden id, its name, its use."""
    model = house()
    for template, bath in (('ground', 'bath'), ('upper', 'bath_u')):
        bath = rooms(model, template)[bath]
        bath['rect'] = [8, 4, 4, 3]
        bath['windows'][0]['offset'] = 1.5
        bath['doors'].append(door('S', 2))
        model['floors'][template]['rooms'].append(room(rid + '_' + template, use, [8, 7, 4, 2], door('N', 2), name=name))
    return model


def with_basement(model, *own):
    """``model`` with a storey under the street's, holding ``own`` rooms (a store of 4 x 4 m when none)."""
    own = list(own) or [room('store', 'storage', [0, 0, 4, 4], door('E', 2), name='مخزن القبو')]
    model['floors']['basement'] = {'rooms': own}
    model['levels'].insert(0, {'id': 'B1', 'index': -1, 'template': 'basement', 'elevation': -3.2, 'height': 3.2,
                               'name': 'القبو'})
    return model


def review(model, approved=False, brief='مخطط'):
    """The whole review of a plan as the owner reads it; ``approved`` as he reads a version he took."""
    workspace = PlanWorkspace(existing_geometry_verifier)
    storeys = [level for level in model['levels'] if level.get('kind') != 'roof']
    revision = workspace.propose(model, brief=brief, expected_head=None, note='مخطط', requirements=[
        {'id': 'r1', 'metric': 'level_count', 'expected': len(storeys), 'source': 'inferred', 'confirmed': True}])
    if approved:
        workspace._approvals[revision.id] = True
    return workspace.review(revision.id)


def codes(report, key='issues'):
    return [note.get('code') for note in report.get(key) or []]


def messages(report, key='issues'):
    return [note.get('message') or note.get('code') for note in report.get(key) or []]
