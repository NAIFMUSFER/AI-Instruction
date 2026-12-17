"""Wet rooms over rooms people sit or sleep in, and a flat's rooms behind other rooms (FB-14).

D1-25: 19 of the 22 stored villa versions had an upstairs bathroom at least half over a
majlis, a living or dining room or a bedroom of the storey below, and every one passed
review. Such a room is now told in every review: ACS's own planning note, never blocking.

D1-31: in a flat a bedroom reached only through a bathroom, the kitchen or another bedroom
passed, and so did a 0.5 m bedroom door: the "a bathroom is no passage" rule ran for villas
only. A flat now gets the villa's rule (blocking), a bedroom behind the kitchen or another
bedroom is told the same way, and a door narrower than the leaf ACS's drafting standard
gives its room is a note (the standard calls its widths common practice, not minimums).
"""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests' / 'remediation'))
import acs_apartment_quality as Q  # noqa: E402
import acs_floor_program as FP  # noqa: E402
import acs_residential_access as A  # noqa: E402
from acs_plan_bridge import existing_geometry_verifier  # noqa: E402
from acs_plan_lock_binding import PlanLockWorkspace  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / 'fixtures' / 'villa_program'
DOOR = {'height': 2.1, 'material': 'wood'}
NOT_A_PASSAGE = {'bath': 'ودورة المياه ليست ممرًا', 'kitchen': 'والمطبخ ليس ممرًا إلى غرفة نوم',
                 'bed1': 'وغرفة النوم ليست ممرًا إلى غرفة نوم أخرى'}
NAMES = {'bath': 'الحمام', 'kitchen': 'المطبخ', 'bed1': 'غرفة النوم 1'}


def fixture(name):
    return json.loads((FIXTURES / (name + '.json')).read_text(encoding='utf-8'))


def review(model, brief, requirements):
    ws = PlanLockWorkspace(existing_geometry_verifier)
    rev = ws.propose(model, brief=brief, requirements=requirements, expected_head=None, note='fb14')
    return ws.review(rev.id)


def codes(items):
    return sorted(i['code'] for i in items)


def space(rid, role, rect, name, unit=None):
    out = {'id': rid, 'name': name, 'role': role, 'rect': list(rect), 'doors': [], 'windows': []}
    if unit:
        out['unit_id'] = unit
    return out


def find(model, rid):
    return next(r for f in model['floors'].values() for r in f['rooms'] if r['id'] == rid)


def link(model, a, b, width):
    """Twin doors of one width, centred on the wall rooms a and b share."""
    a, b = find(model, a), find(model, b)
    for side, other in A.OPPOSITE.items():
        line, lo, hi = A.edge(a, side)
        line2, lo2, hi2 = A.edge(b, other)
        low, high = max(lo, lo2), min(hi, hi2)
        if abs(line - line2) < 1e-6 and high - low > 1e-6:
            centre = (low + high) / 2
            a['doors'].append(dict(DOOR, id=a['id'] + '_' + b['id'], edge=side, offset=centre - lo, width=width))
            b['doors'].append(dict(DOOR, id=b['id'] + '_' + a['id'], edge=other, offset=centre - lo2, width=width))
            return
    raise AssertionError('no shared wall: ' + a['id'] + ' ' + b['id'])


def flats(behind=None, role='bedroom'):
    """One storey, a common stair lobby between two flats. Flat A's second room («غرفة النوم 2»
    unless ``role`` says otherwise) touches only its bathroom, kitchen and first bedroom, and
    has one door, onto ``behind``. Flat B is sound."""
    rooms = [space('lobby', 'lobby', [10, 0, 2, 13], 'بهو الدرج')]
    for unit, x, inner in (('A', 8.8, 4.8), ('B', 12.0, 13.2)):
        tag = '' if unit == 'A' else '_b'
        rooms += [space('corridor' + tag, 'corridor', [x, 0, 1.2, 13], 'ممر الشقة', unit),
                  space('living' + tag, 'living', [inner, 0, 4, 4], 'الصالة', unit),
                  space('bath' + tag, 'bathroom', [inner, 4, 4, 2.5], 'الحمام', unit),
                  space('kitchen' + tag, 'kitchen', [inner, 6.5, 4, 3], 'المطبخ', unit),
                  space('bed1' + tag, 'bedroom', [inner, 9.5, 4, 3.5], 'غرفة النوم 1', unit)]
    rooms.append(space('bed2', role, [0.8, 4, 4, 9], 'غرفة النوم 2', 'A'))
    rooms[0]['doors'].append(dict(DOOR, id='street', edge='N', offset=1.0, width=1.2))
    model = {'site': {'w': 20.0, 'd': 15.0}, 'wall_h': 3.0, 'wall_t': 0.2, 'floor_height': 3.2,
             'levels': [{'id': 'L0', 'name': 'الدور الأرضي', 'index': 0, 'template': 'ground'}],
             'floors': {'ground': {'rooms': rooms}}, 'meta': {'type': 'residential'}}
    for tag in ('', '_b'):
        link(model, 'corridor' + tag, 'lobby', 1.0)
        for rid, width in (('living', 0.9), ('bath', 0.8), ('kitchen', 0.9), ('bed1', 0.9)):
            link(model, rid + tag, 'corridor' + tag, width)
    if behind:
        link(model, 'bed2', behind, 0.8 if behind == 'bath' else 0.9)
    return model


class AFlatsBedroomIsNotBehindAnotherRoom(unittest.TestCase):
    def test_the_flats_are_apartments_and_flat_b_is_sound(self):
        model = flats('bed1', role='office')
        self.assertEqual(A.dwelling_kind(model), A.APARTMENTS)
        self.assertEqual(A.issues(model), [])
        self.assertEqual(A.issues_as_drawn(model), [])

    def test_a_bedroom_reached_only_through_a_bathroom_a_kitchen_or_a_bedroom_blocks(self):
        for behind in ('bath', 'kitchen', 'bed1'):
            with self.subTest(behind=behind):
                model = flats(behind)
                found = A.issues(model)
                self.assertEqual([(i['room_ref'], i['severity']) for i in found], [(['ground', 'bed2'], 'error')],
                                 'said once, at the bedroom behind')
                item = found[0]
                self.assertTrue(item.get('via_wet') if behind == 'bath' else item.get('via_room'))
                self.assertTrue(A.review_only(item), 'kept for the review, never a failed job')
                self.assertTrue(item.get('in_flat'), "the generator's doorway steps leave a flat's finding to the review")
                message = item['message']
                for part in ('«غرفة النوم 2» لا يُوصل إليه من مدخل الشقة إلا عبر «' + NAMES[behind] + '»',
                             NOT_A_PASSAGE[behind], 'لا يلامس ممرًا أو صالة، فانقله حتى يلامس أحدها ثم افتحه عليه بباب'):
                    self.assertIn(part, message)
                # The review blocks it: the verifier's access findings are issues.
                verdict = existing_geometry_verifier(model)
                blocking = [i for i in verdict['issues'] if i.get('code') == 'RESIDENTIAL_ACCESS_DISCONNECTED']
                self.assertEqual([(i['room_ref'], i['severity']) for i in blocking], [(['ground', 'bed2'], 'error')])
                self.assertEqual(verdict['scopes']['topology'], 'FAIL')
        print('PASS: a flat bedroom behind a bathroom, the kitchen or another bedroom blocks')

    def test_the_layout_stage_tells_it_once_by_touching_walls(self):
        found = A.issues(flats(), doors=False)
        self.assertEqual([(i['room_ref'], i.get('via_room')) for i in found], [(['ground', 'bed2'], True)])
        for part in ('إلا عبر «المطبخ»، والمطبخ ليس ممرًا إلى غرفة نوم', 'اجعله يلامس ممرًا أو صالة أو بهوًا بحافة متلامسة'):
            self.assertIn(part, found[0]['message'])

    def test_sound_plans_behind_a_room_pass(self):
        for role, behind in (('maid_room', 'kitchen'), ('kitchen', 'kitchen'), ('office', 'bed1'), ('bathroom', 'bed1')):
            with self.subTest(role=role, behind=behind):
                self.assertEqual(A.issues(flats(behind, role=role)), [],
                                 "a maid's room or a second kitchen off the kitchen, a study or an en-suite inside a bedroom")
        # By touching walls too: a prep kitchen beside the kitchen and a bathroom (corner duplex, level 0).
        self.assertEqual(A.issues(flats(role='kitchen'), doors=False), [])
        print('PASS: a maid room off the kitchen, a study and an en-suite inside a bedroom pass')

    def test_the_villa_rule_is_unchanged(self):
        """In one dwelling only a bathroom is no passage (N3), as before FB-14."""
        for behind in ('kitchen', 'bed1'):
            with self.subTest(behind=behind):
                self.assertEqual(A.issues(flats(behind), dwelling=A.SINGLE_DWELLING), [])
        found = A.issues(flats('bath'), dwelling=A.SINGLE_DWELLING)
        self.assertEqual([(i['room_ref'], i.get('via_wet'), i.get('via_room'), i.get('in_flat')) for i in found],
                         [(['ground', 'bed2'], True, None, None)])
        self.assertIn('لا يُوصل إليه من المدخل إلا عبر «الحمام»، ودورة المياه ليست ممرًا', found[0]['message'])
        model = fixture('villa_reverify_v1')
        found = A.issues(model, doors=False, dwelling=A.dwelling_kind(model, 'فيلا', []))
        self.assertEqual([(i['room_ref'], i.get('via_wet')) for i in found], [(['ground', 'kitchen'], True)])
        self.assertIn('«المطبخ» لا يُوصل إليه من المدخل إلا عبر «دورة مياه الضيوف»، ودورة المياه ليست ممرًا: '
                      'اجعله يلامس ممرًا أو صالة أو بهوًا بحافة متلامسة.', found[0]['message'])
        print('PASS: the villa path is unchanged')


class AFlatsDoorWidths(unittest.TestCase):
    def narrow(self, model):
        return [i for i in Q.check(model) if i['code'] == Q.DOOR_CODE]

    def test_the_sound_flats_have_no_door_note(self):
        self.assertEqual(self.narrow(flats('bed1', role='office')), [])

    def test_a_half_metre_bedroom_door_is_told_with_the_standards_leaf(self):
        model = flats('bed1', role='office')
        for rid, door in (('bed1', 'bed1_corridor'), ('corridor', 'corridor_bed1')):
            next(d for d in find(model, rid)['doors'] if d['id'] == door)['width'] = 0.5
        found = self.narrow(model)
        self.assertEqual([(i['room_ref'], i['severity']) for i in found], [(['ground', 'bed1'], 'advisory')])
        self.assertIn('باب «غرفة النوم 1» من «ممر الشقة» عرضه 0.5 م، والعرض المعتاد لباب غرفة نوم 0.9 م '
                      'في معيار الرسم لدى ACS (عرف بناء، لا بند في كود البناء)؛ وسّعه إليه.', found[0]['message'])
        self.assertEqual(Q.door_leaf('bedroom'), 0.9)
        # A note, never blocking: the verifier has no finding for it, and the review lists it
        # among the advisories.
        self.assertEqual(existing_geometry_verifier(model)['issues'],
                         existing_geometry_verifier(flats('bed1', role='office'))['issues'])
        result = review(model, 'عمارة شقق، شقتان في الدور', [])
        self.assertIn(Q.DOOR_CODE, codes(result['advisories']))
        self.assertNotIn(Q.DOOR_CODE, codes(result['issues']))
        print('PASS: a 0.5 m bedroom door is told against the 0.9 m leaf, never blocking')

    def test_doors_at_their_leaf_or_without_one_are_not_told(self):
        model = flats('bed1', role='dressing')
        # A dressing room has no leaf in the standard: its 0.6 m door is not told.
        for rid, door in (('bed2', 'bed2_bed1'), ('bed1', 'bed1_bed2')):
            next(d for d in find(model, rid)['doors'] if d['id'] == door)['width'] = 0.6
        self.assertEqual(self.narrow(model), [])
        # A bathroom's 0.8 m door is its leaf.
        self.assertEqual(Q.door_leaf('bathroom'), 0.8)
        self.assertEqual(self.narrow(flats('bed1', role='office')), [])
        # The flat's own door from the landing is left to the generator, which narrows it
        # to 0.9 m beside a shallow landing on purpose (STAIR_DOOR_NARROW_M).
        model = flats('bed1', role='office')
        for rid, door in (('corridor', 'corridor_lobby'), ('lobby', 'lobby_corridor')):
            next(d for d in find(model, rid)['doors'] if d['id'] == door)['width'] = 0.9
        self.assertEqual(self.narrow(model), [])

    def test_a_villa_gets_no_door_note(self):
        case = fixture('villa_livable')
        model = copy.deepcopy(case['model'])
        for room in model['floors']['upper']['rooms']:
            for door in room['doors']:
                door['width'] = 0.5
        self.assertFalse(Q.applies(model, case['brief'], case['requirements']))
        self.assertEqual([i for i in Q.check(model, case['brief'], case['requirements'])
                          if i['code'] == Q.DOOR_CODE], [])


def stacked(upper, rect, lower='majlis'):
    names = {'majlis': 'المجلس', 'bedroom': 'غرفة النوم الرئيسية', 'bathroom': 'دورة مياه الضيوف'}
    return {'levels': [{'id': 'L0', 'index': 0, 'template': 'ground'},
                       {'id': 'L1', 'index': 1, 'template': 'upper'}],
            'floors': {'ground': {'rooms': [space('below', lower, [0, 0, 5, 4], names[lower]),
                                            space('hall', 'corridor', [5, 0, 2, 4], 'الممر')]},
                       'upper': {'rooms': [space('wet', upper, rect, 'حمام الدور الأول' if upper == 'bathroom'
                                                 else 'مطبخ الدور الأول')]}}}


class AWetRoomOverADryRoom(unittest.TestCase):
    def test_a_bathroom_over_the_majlis_is_told_with_its_storeys_and_share(self):
        found = FP.wet_over_dry(stacked('bathroom', [3.6, 0, 2, 2]))
        self.assertEqual(found, [{
            'code': 'WET_ROOM_OVER_DRY_ROOM', 'severity': 'advisory', 'room_ref': ['upper', 'wet'],
            'message': 'نحو 70٪ من مساحة «حمام الدور الأول» في الدور الأول فوق «المجلس» في الدور الأرضي؛ '
                       'يُفضَّل نقل «حمام الدور الأول» فوق حمام أو مطبخ أو ممر لتجنّب تمديدات الصرف فوق المجلس. '
                       'ملاحظة تخطيطية من ACS، وليست بندًا في كود البناء.'}])
        print('PASS: a bathroom 70 % over the majlis is told, with both storeys')

    def test_under_half_over_it_is_not_told(self):
        self.assertEqual(FP.wet_over_dry(stacked('bathroom', [4.2, 0, 2, 2])), [], '40 % over the majlis')
        self.assertEqual(len(FP.wet_over_dry(stacked('bathroom', [4.0, 0, 2, 2]))), 1, '50 % is told')

    def test_a_bathroom_over_a_bathroom_is_not_told(self):
        self.assertEqual(FP.wet_over_dry(stacked('bathroom', [0, 0, 2, 2], lower='bathroom')), [])

    def test_a_kitchen_over_a_bedroom_is_told(self):
        found = FP.wet_over_dry(stacked('kitchen', [0, 0, 3, 3], lower='bedroom'))
        self.assertEqual(len(found), 1)
        for part in ('نحو 100٪ من مساحة «مطبخ الدور الأول»', 'فوق «غرفة النوم الرئيسية» في الدور الأرضي',
                     'تمديدات الصرف فوق غرفة النوم'):
            self.assertIn(part, found[0]['message'])

    def test_the_note_never_blocks_approval(self):
        case = fixture('villa_livable')
        result = review(case['model'], case['brief'], case['requirements'])
        notes = [i for i in result['advisories'] if i['code'] == 'WET_ROOM_OVER_DRY_ROOM']
        self.assertEqual([i['room_ref'] for i in notes], [['upper', 'bath_1']])
        self.assertIn('نحو 100٪ من مساحة «', notes[0]['message'])
        self.assertIn('في الدور الأول فوق «', notes[0]['message'])
        self.assertNotIn('WET_ROOM_OVER_DRY_ROOM', codes(result['issues']))
        with patch.object(FP, 'wet_over_dry', return_value=[]):
            without = review(case['model'], case['brief'], case['requirements'])
        self.assertTrue(result['can_approve'])
        self.assertEqual(result['can_approve'], without['can_approve'])
        self.assertEqual(result['issues'], without['issues'])
        print('PASS: the stacking note rides with the advisories and never blocks approval')

    def test_every_code_has_an_arabic_title(self):
        floor = (ROOT / 'public/app/core/floor-program.mjs').read_text(encoding='utf-8')
        flat = (ROOT / 'public/app/core/residential-program.mjs').read_text(encoding='utf-8')
        self.assertIn("WET_ROOM_OVER_DRY_ROOM:'حمام أو مطبخ فوق مجلس أو صالة أو غرفة نوم'", floor)
        self.assertIn("APT_DOOR_NARROW: 'باب أضيق من العرض المعتاد لغرفته'", flat)
        self.assertIn('APT_DOOR_NARROW', Q.CODES)


if __name__ == '__main__':
    unittest.main(verbosity=1)
