"""How a flat is entered: by any of its rooms with a door to the shared walk.

Audit of 25 December 2026: a studio, or a flat whose first room was called a lobby, a hall or a family
room, was told eleven times that its rooms cannot be reached, though its doors met. The one real fault,
a flat entered only by its kitchen, bathroom or bedroom, is told once now, by name.

Run: PYTHONPATH=.:tests/remediation python3 tests/remediation/test_flat_entries.py
"""
import unittest

import acs_residential_access as A
from review_plans import building, codes, door, flats, messages, review, room, rooms, window


def studios(sleep='bedroom', kind='apartments'):
    """Two studios a storey beside one lobby and stair: a room to live in and its bathroom."""
    def studio(unit, turned):
        at = lambda x, y, w, d: [16 - x - w if turned else x, y, w, d]
        a, b = ('W', 'E') if turned else ('E', 'W')
        return [room(unit + '_room', sleep, at(0, 0, 6.5, 9), door(a, 7.5), door('S', 3, .8), name='الاستديو ' + unit,
                     windows=[window(b, 4, 2)], unit_id=unit),
                room(unit + '_bath', 'bathroom', at(0, 9, 6.5, 3), door('N', 3, .8), name='الحمام ' + unit,
                     windows=[window(b, 1.5, .6)], unit_id=unit)]

    def storey(tag, street):
        return [room(tag + '_lobby', 'lobby', [6.5, 6, 3, 6], door('W', 1.5), door('E', 1.5), door('N', 1.5),
                     *([door('S', 1.5, 1.2)] if street else []), name='بهو الدور'),
                room(tag + '_stair', 'stairs', [6.5, 0, 3, 6], door('S', 1.5), name='الدرج', core_id='s1'),
                *studio(tag + '_a', False), *studio(tag + '_b', True)]
    return building([(0, 'ground', storey('g', True)), (1, 'upper', storey('u', False))], kind=kind)


def entered_by(part):
    """flats() whose first flat upstairs opens on the lobby through ``part`` alone: the kitchen or the
    bedroom is carried to the lobby's wall, and the hall keeps every other door of the flat."""
    model = flats()
    own = rooms(model, 'upper')
    hall, lobby = own['u_a_hall'], own['u_lobby']
    # The hall gives the lobby's wall to ``part``: it shrinks to 4.5..5.5 and ``part`` takes 5.5..6.5.
    hall['rect'] = [4.5, 2, 1, 10]
    hall['doors'] = [d for d in hall['doors'] if d['edge'] == 'W'] + [door('E', 7), door('N', .5, .8)]
    own['u_a_bath']['doors'] = [door('S', .5, .8)]
    name = {'kitchen': 'المطبخ أ', 'bedroom': 'غرفة الضيوف أ', 'bathroom': 'حمام الضيوف أ', 'storage': 'المخزن أ'}[part]
    model['floors']['upper']['rooms'].append(
        room('u_a_first', part, [5.5, 2, 1, 10], door('W', 7), door('E', 7), name=name, unit_id='u_a'))
    return model


class ASoundFlat(unittest.TestCase):
    def test_a_flat_is_entered_through_its_first_room_whatever_it_is_called(self):
        self.assertEqual(messages(review(flats())), [])
        for role in ('lobby', 'hall', 'foyer', 'reception', 'vestibule', 'circulation', 'entry', 'corridor',
                     'living_room', 'family_living', 'dining', 'majlis'):
            model = flats()
            for template in ('ground', 'upper'):
                rooms(model, template)[template[0] + '_a_hall']['role'] = role
            with self.subTest(role=role):
                # (a hall 2 m wide called a majlis is still told its size and its missing window)
                self.assertEqual([c for c in codes(review(model)) if c.startswith('RESIDENTIAL')], [])

    def test_a_studio_is_entered_by_its_one_room(self):
        for sleep in ('bedroom', 'master_bedroom', 'living'):
            for kind in ('apartments', 'hotel'):
                with self.subTest(sleep=sleep, kind=kind):
                    self.assertEqual([c for c in codes(review(studios(sleep, kind))) if c.startswith('RESIDENTIAL')], [])

    def test_a_street_studio_is_entered_by_its_own_door(self):
        model = studios()
        ground = rooms(model, 'ground')
        ground['g_lobby']['doors'] = [d for d in ground['g_lobby']['doors'] if d['edge'] != 'W']
        ground['g_a_room']['doors'] = [door('N', 3), door('S', 3, .8)]
        self.assertEqual(messages(review(model)), [])


class AFlatWithNoEntry(unittest.TestCase):
    def test_a_flat_entered_by_a_kitchen_a_bathroom_a_store_or_a_bedroom_is_told_once_by_name(self):
        for part, name in (('kitchen', 'المطبخ أ'), ('bedroom', 'غرفة الضيوف أ'), ('bathroom', 'حمام الضيوف أ'),
                           ('storage', 'المخزن أ')):
            found = [i for i in A.issues(entered_by(part)) if i['room_ref'][0] == 'upper']
            with self.subTest(part=part):
                self.assertEqual([i['room_ref'][1] for i in found if 'لا تُدخل هذه الشقة' in i['message']], ['u_a_first'])
                self.assertIn('إلا عبر «' + name + '»', found[0]['message'])
                self.assertIn('«مدخل الشقة أ»', found[0]['message'])         # the room its door belongs to
                self.assertFalse(review(entered_by(part))['can_approve'])

    def test_a_flat_with_no_door_to_the_shared_walk_is_still_told(self):
        for role in ('bedroom', 'master_bedroom'):
            model = flats()
            for template in ('ground', 'upper'):
                for r in rooms(model, template).values():
                    if r['role'] == 'bedroom':
                        r['role'] = role
            upper = rooms(model, 'upper')
            upper['u_lobby']['doors'] = [d for d in upper['u_lobby']['doors'] if d['edge'] != 'W']
            upper['u_a_hall']['doors'] = [d for d in upper['u_a_hall']['doors'] if d['edge'] != 'E']
            with self.subTest(role=role):
                self.assertTrue(any('أكمل مسار الدخول من الممر المشترك إلى هذه الشقة' in m
                                    for m in messages(review(model))))

    def test_the_note_of_a_hotel_room_speaks_of_a_guest_unit(self):
        found = A.issues(dict(entered_by('bathroom'), meta={'type': 'hotel'}))
        self.assertTrue(any('لا تُدخل وحدة النزيل هذه إلا عبر «حمام الضيوف أ»' in i['message'] for i in found))

    def test_a_door_from_one_flat_into_another_is_noted(self):
        self.assertNotIn('APT_FLATS_CONNECTED', codes(review(flats()), 'advisories'))
        model = flats()
        rooms(model, 'upper')['u_a_living']['unit_id'] = 'u_c'          # the living room now belongs next door
        report = review(model)
        [note] = [i for i in report['advisories'] if i['code'] == 'APT_FLATS_CONNECTED']
        self.assertEqual(note['room_ref'], ['upper', 'u_a_hall'])
        for words in ('«الصالة أ»', 'يصل شقتين مختلفتين', 'فاحذف الباب'):
            self.assertIn(words, note['message'])


if __name__ == '__main__':
    unittest.main()
