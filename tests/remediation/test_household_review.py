"""The optional household interview has consequences in the measured plan review."""
from pathlib import Path
import copy
import json
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import acs_villa_program as V
from acs_plan_bridge import existing_geometry_verifier
from acs_plan_lock_binding import PlanLockWorkspace


GROUND = 'إقامة الأجداد: غرفة في الدور الأرضي.'
STEP_FREE = 'إقامة الأجداد: غرفة في الدور الأرضي قرب حمام مهيأ مع وصول دون درجات.'
GUEST = 'مبيت الضيوف: غرفة مستقلة قريبة من المدخل.'
FAMILY = 'حركة الأسرة: ممر خاص يربط غرف الأسرة بحمام قريب بعيدًا عن مسار الضيوف.'
SCREEN = 'حركة الأسرة: تقليل طول الممرات مع حجب أبواب الحمامات عن الصالة والمدخل.'
NO_ROOMS = 'إقامة الأجداد: لا حاجة لغرفة للأجداد.\nمبيت الضيوف: زيارات نهارية فقط بلا مبيت.'


def room(rid, role, name, rect, *doors):
    return dict(id=rid, role=role, name=name, rect=rect, walls='all',
                doors=[dict(edge=edge, offset=offset, width=.9, height=2.1) for edge, offset in doors])


def suite(width=1.5, length=4):
    # Opposing doors on the two ends of the passage, wall axes 0.20 m thick.
    return [room('bed', 'bedroom', 'غرفة نوم الأجداد', [0, 0, 4, 4], ('E', .6)),
            room('pass', 'corridor', 'ممر الأسرة', [4, 0, length, width], ('W', .6), ('E', .6)),
            room('bath', 'bathroom', 'حمام العائلة', [4 + length, 0, 2, 3], ('W', .6))]


def model(floor):
    return {'floors': {'g': {'rooms': floor}}, 'levels': [{'index': 0, 'template': 'g'}], 'wall_t': .2}


def notes(building, *answers, unit=None):
    brief = '\n'.join(('أبغى فيلا سكنية', *answers))
    blocking, advisory = V.check(building, brief, [], plot={}, unit=unit)
    original, existing = V.check(building, 'أبغى فيلا سكنية', [], plot={}, unit=unit)
    assert original == blocking
    assert all(item['severity'] == 'advisory' for item in advisory)
    return {item['code']: item for item in advisory if item not in existing}


class HouseholdReview(unittest.TestCase):
    def test_skips_declines_ambiguous_or_edited_answers_change_nothing(self):
        for text in [None, '', NO_ROOMS, 'لا أحتاج غرفة للأجداد', GROUND + '\n' + NO_ROOMS,
                     STEP_FREE + '\n' + GROUND, GUEST.replace('قريبة', 'بعيدة')]:
            self.assertFalse(V.household_preferences(text))
        self.assertFalse(notes(model(suite(.99)), NO_ROOMS))
        self.assertEqual(V.household_preferences('\r\n'.join((STEP_FREE, GUEST, SCREEN))),
                         {'elders', 'step_free', 'overnight', 'screened_baths'})

    def test_approval_and_model_are_preserved_when_two_requested_rooms_are_unidentified(self):
        fixture = Path(__file__).parent / 'fixtures' / 'villa_program' / 'villa_livable.json'
        case = json.loads(fixture.read_text(encoding='utf-8'))
        original = copy.deepcopy(case['model'])
        ws = PlanLockWorkspace(existing_geometry_verifier)
        rev = ws.propose(case['model'], brief='\n'.join([case['brief'], STEP_FREE, GUEST]),
                         requirements=case['requirements'], expected_head=None, note='household')
        check = ws.review(rev.id)
        self.assertTrue(check['can_approve'], check['issues'])
        self.assertEqual(check['scopes']['dwelling_program'], 'PASS')
        self.assertEqual({'VILLA_ELDER_ROOM', 'VILLA_OVERNIGHT_ROOM'},
                         {a['code'] for a in check['advisories'] if a['code'].startswith('VILLA_')})
        self.assertEqual(original, case['model'])

    def test_ground_floor_is_neither_basement_nor_tenant(self):
        building = model(suite())
        building['levels'].insert(0, {'template': 'b', 'index': -1, 'kind': 'basement'})
        building['floors']['b'] = {'rooms': suite()}
        self.assertFalse(notes(building, GROUND))
        floor = building['floors']['g']['rooms']
        for r in floor:
            r['unit_id'] = 'owner'
        floor[0]['unit_id'] = 'flat'
        self.assertIn('VILLA_ELDER_ROOM', notes(building, GROUND, unit='owner'))

    def test_misplaced_room_points_to_actual_storey(self):
        building = model(suite())
        building['floors']['g']['rooms'][0].update(name='غرفة نوم البنت')
        building['levels'].append({'template': 'up', 'index': 1})
        building['floors']['up'] = {'rooms': suite()}
        self.assertEqual(notes(building, GROUND)['VILLA_ELDER_ROOM']['room_ref'], ['up', 'bed'])

    def test_short_route_cannot_cross_a_kitchen_bedroom_or_stair(self):
        for use in ('kitchen', 'bedroom', 'stairs'):
            floor = suite()
            floor[1].update(role=use, name=use)
            self.assertFalse(notes(model(floor), GROUND))
            self.assertIn('VILLA_ELDER_BATH_ROUTE', notes(model(floor), STEP_FREE))
            self.assertIn('VILLA_FAMILY_BATH_ROUTE', notes(model(floor), FAMILY))

    def test_an_adjacency_or_one_sided_door_is_not_a_route(self):
        floor = suite()
        floor[2]['doors'].clear()
        self.assertIn('VILLA_ELDER_BATH_ROUTE', notes(model(floor), STEP_FREE))
        for r in floor:
            r['doors'].clear()
        self.assertFalse(notes(model(floor), STEP_FREE, FAMILY))

    def test_distance_is_measured_between_openings(self):
        self.assertFalse(notes(model(suite(length=6)), STEP_FREE))
        found = notes(model(suite(length=8)), STEP_FREE)['VILLA_ELDER_BATH_FAR']
        self.assertEqual(found['room_ref'], ['g', 'bed'])
        self.assertIn('8 م', found['message'])

    def test_only_unavoidable_narrow_corridor_is_reported_using_clear_width(self):
        self.assertFalse(notes(model(suite(width=1.40)), STEP_FREE))
        floor = suite(width=1.25, length=2)
        found = notes(model(floor), STEP_FREE)['VILLA_ELDER_CORRIDOR']
        self.assertEqual(found['room_ref'], ['g', 'pass'])
        self.assertIn('1.05 م', found['message'])
        # A second direct bathroom reached through a private dressing room.
        floor[0]['doors'].append(dict(edge='S', offset=2., width=.9))
        floor.extend([room('closet', 'dressing', 'غرفة الملابس', [0, 4, 4, 2], ('N', 2), ('E', 1)),
                      room('own', 'bathroom', 'حمام خاص', [4, 4, 2, 2], ('W', 1))])
        self.assertFalse(notes(model(floor), STEP_FREE, FAMILY))

    def test_service_or_sleeping_room_wc_cannot_stand_in_for_a_guest_toilet(self):
        from acs_ensuite_repair import _shared_baths
        for use in ('driver_room', 'maid_room', 'guest_room', 'guest_bedroom'):
            with self.subTest(use=use):
                floor = suite()
                floor[1].update(role=use, name='غرفة خاصة')
                building = model(floor)
                blocking, _ = V.check(building, 'فيلا مع دورة مياه للضيوف', [], plot={})
                self.assertIn('VILLA_GUEST_WC_MISSING', {i['code'] for i in blocking})
                self.assertFalse(_shared_baths(floor, None))
                blocking, advisory = V.check(building, 'فيلا', [], plot={})
                self.assertFalse(blocking)
                self.assertIn('VILLA_GUEST_WC_MISSING', {i['code'] for i in advisory})

    def test_bath_shared_by_two_bedrooms_does_not_serve_a_third_or_the_entrance(self):
        left = room('a', 'bedroom', 'غرفة أ', [0, 0, 4, 4], ('E', 1))
        bath = room('b', 'bathroom', 'حمام', [4, 0, 2, 4], ('W', 1), ('E', 1))
        right = room('c', 'bedroom', 'غرفة ب', [6, 0, 4, 4], ('W', 1))
        hall = room('h', 'corridor', 'ممر', [0, 4, 10, 2], ('S', 2))
        third = room('d', 'bedroom', 'غرفة ج', [0, 6, 4, 4], ('N', 2))
        floor = [left, bath, right, hall, third]
        beds = [left, right, third]
        self.assertEqual(V.unserved_bedrooms(beds, [bath], floor), [third])
        self.assertEqual(V.ensuite_bedroom_count(model(floor)), 0)
        requirements = [dict(metric='room_count', role=use, confirmed=True, expected=n)
                        for use, n in [('bedroom', 3), ('bathroom', 1)]]
        for findings in (V.check(model(floor), 'فيلا', requirements, plot={})[0],
                         V.layout_findings(model(floor), requirements)):
            codes = {i['code']: i for i in findings}
            self.assertIn('VILLA_GUEST_WC_MISSING', codes)
            self.assertEqual(codes['VILLA_FLOOR_WITHOUT_SHARED_BATHROOM']['room_ref'], ['g', 'd'])
        bath['doors'].append(dict(edge='S', offset=1., width=.9))
        hall['doors'].append(dict(edge='N', offset=5., width=.9))
        self.assertEqual(V.shared_baths([bath], floor), [bath])
        self.assertFalse(V.unserved_bedrooms(beds, [bath], floor))

    def test_private_dressing_link_and_an_unfinished_door_schedule(self):
        floor = suite()
        bed, closet, bath = floor
        closet.update(role='dressing', name='غرفة الملابس')
        other = room('other', 'bedroom', 'غرفة ثانية', [0, 4, 4, 4])
        floor.append(other)
        self.assertEqual(V.unserved_bedrooms([bed, other], [bath], floor), [other])
        self.assertFalse(V.private_bedroom(bath, floor))
        closet['doors'].append(dict(edge='S', offset=1., width=.9))
        floor.append(room('hall', 'corridor', 'ممر', [4, 1.5, 4, 2], ('N', 1)))
        self.assertEqual(V.shared_baths([bath], floor), [bath])
        for r in floor:
            r['doors'].clear()
        self.assertFalse(V.unserved_bedrooms([bed, other], [bath], floor))

    def test_guest_bed_is_separate_from_majlis_and_near_entry(self):
        floor = suite()
        floor[0].update(name='مجلس الضيوف', role='majlis')
        floor[1].update(name='بهو المدخل', role='entrance')
        floor[1]['doors'].append(dict(edge='N', offset=1., width=.9))
        self.assertIn('VILLA_OVERNIGHT_ROOM', notes(model(floor), GUEST))
        floor[0].update(name='غرفة نوم الضيوف', role='bedroom')
        self.assertFalse(notes(model(floor), GUEST))
        floor[0].update(name='غرفة نوم الأجداد والضيوف')
        self.assertIn('VILLA_OVERNIGHT_ROOM', notes(model(floor), GROUND, GUEST))
        floor[0].update(name='غرفة نوم الضيوف', rect=[0, 0, 4, 10])
        floor[0]['doors'][0]['offset'] = 8
        floor[1]['rect'][3] = 10
        floor[1]['doors'][0]['offset'] = 8
        self.assertIn('VILLA_OVERNIGHT_ENTRY', notes(model(floor), GUEST))

    def test_route_and_screen_choices_are_independent(self):
        floor = suite()
        self.assertFalse(notes(model(floor), FAMILY))
        floor[1]['name'] = 'ممر الضيوف'
        self.assertIn('VILLA_FAMILY_BATH_ROUTE', notes(model(floor), FAMILY))
        self.assertFalse(notes(model(floor), SCREEN))
        floor[1].update(name='صالة العائلة', role='living')
        self.assertIn('VILLA_FAMILY_BATH_ROUTE', notes(model(floor), FAMILY))
        self.assertIn('VILLA_BATH_PRIVACY', notes(model(floor), SCREEN))
        self.assertFalse(notes(model(floor), STEP_FREE))


if __name__ == '__main__':
    unittest.main()
