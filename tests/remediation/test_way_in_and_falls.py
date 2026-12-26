# -*- coding: utf-8 -*-
"""How a person comes into a building, and doors onto a fall (audit of 25 December 2026).

Until then only a plan with flats, or one read from a file, was asked for an entrance: a villa,
an office or a clinic with no outside door was approved. A court walled all round, the slit
between two rooms and a loading dock counted as the outside. A bedroom door three metres up,
onto nothing, passed on every plan that carried no plot rules. One rule now for every building:
acs_residential_access.ways_in and acs_plot_rules.fall_findings. Synthetic buildings only; no
provider call.
"""
import copy
import json
import re
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tests' / 'remediation')]

import acs_plan_integrity as PI                                                     # noqa: E402
import acs_plot_rules as P                                                          # noqa: E402
import acs_residential_access as A                                                  # noqa: E402
import acs_self_heal as SH                                                          # noqa: E402
import warehouse_planning as W                                                      # noqa: E402
from acs_geometry_contract import court                                                # noqa: E402
from review_plans import (building, codes, door, flats, house, messages,      # noqa: E402
                          review, room, rooms, window, with_basement)

WAY, FALL, GAP = 'NO_EXTERIOR_DOOR', 'PLOT_UPPER_EXTERIOR_DOOR', 'DOOR_OPENS_ONTO_GAP'


def shut(model, template='ground'):
    """The plan with no door of its street storey onto the outside."""
    out = copy.deepcopy(model)
    every = out['floors'][template]['rooms']
    for r in every:
        out_doors = A.outside_doors(r, every)
        r['doors'] = [d for d in r.get('doors') or [] if not any(d is o for o in out_doors)]
    return out


def told(model, code=WAY):
    return [i for i in review(model)['issues'] if i['code'] == code]


class AWayIn(unittest.TestCase):
    """One rule for every building type, and the note says where the door goes."""

    def test_a_building_of_any_type_with_no_outside_door_is_stopped(self):
        for kind in ('villa', 'office', 'clinic', 'school', 'retail', 'restaurant'):
            with self.subTest(kind=kind):
                model = shut(house())
                model['meta']['type'] = kind
                self.assertEqual(len(told(model)), 1)
                self.assertFalse(review(model)['can_approve'])
        self.assertEqual(codes(review(house())), [])

    def test_flats_are_held_to_the_same_rule(self):
        self.assertEqual(codes(review(flats())), [])
        report = review(shut(flats()))
        self.assertFalse(report['can_approve'])
        self.assertTrue(any('الخارج' in text or 'خارجي' in text for text in messages(report)), messages(report))

    def test_the_note_names_the_storey_the_hall_and_its_outside_wall(self):
        found = told(shut(house()))
        self.assertEqual([i['room_ref'] for i in found], [['ground', 'hall']])
        for words in ('الدور الأرضي', '«المدخل»', 'الشمالي', 'أضف باب المدخل'):
            self.assertIn(words, found[0]['message'])
        self.assertNotRegex(found[0]['message'], r'[A-Za-z]')

    def test_it_is_told_once_and_not_for_every_room_behind_it(self):
        report = review(shut(house()))
        self.assertEqual(codes(report), [WAY])

    def test_with_no_hall_it_names_a_room_visitors_enter(self):
        model = shut(house())
        for r in model['floors']['ground']['rooms']:
            if r['id'] == 'hall':
                r.update(role='storage', name='المخزن')
        found = told(model)
        self.assertEqual([i['room_ref'] for i in found], [['ground', 'living']])

    def test_a_house_whose_rooms_open_only_onto_a_closed_court_is_told_which_wall_takes_the_gate(self):
        for role in ('courtyard', 'garden', 'terrace', 'patio', 'yard'):
            for walls in (None, ['N', 'S', 'E', 'W']):
                with self.subTest(role=role, walls=walls):
                    model = shut(house())
                    court = room('out', role, [12, 0, 5, 9], dict(door('W', 2), id='c'), name='الحوش')
                    court.pop('walls', None)
                    if walls:
                        court['walls'] = list(walls)
                    model['floors']['ground']['rooms'].append(court)
                    found = told(model)
                    self.assertEqual([i['room_ref'] for i in found], [['ground', 'out']])
                    for words in ('الدور الأرضي', '«الحوش»', 'بوابة', 'جدارها'):
                        self.assertIn(words, found[0]['message'])
                    court['doors'].append(dict(door('E', 4, 1.2), id='gate'))
                    self.assertEqual(told(model), [])

    def test_a_court_with_an_open_side_is_the_outside(self):
        for walls in ('none', ['N', 'S', 'W']):
            with self.subTest(walls=walls):
                model = shut(house())
                model['floors']['ground']['rooms'].append(
                    room('out', 'courtyard', [12, 0, 5, 9], dict(door('W', 2), id='c'), name='الحوش', walls=walls))
                rooms(model, 'ground')['kitchen']['doors'].append(dict(door('E', 2), id='k'))
                self.assertEqual(told(model), [])

    def test_a_garden_nobody_can_enter_beside_a_sound_house_is_told_not_stopped(self):
        for role in ('garden', 'terrace', 'patio', 'pool'):
            with self.subTest(role=role):
                model = house()
                model['floors']['ground']['rooms'].append(room('out', role, [12, 0, 5, 9], name='الحديقة الشرقية'))
                report = review(model)
                self.assertEqual(codes(report), [])
                told = [i['message'] for i in report['advisories'] if i.get('room_ref') == ['ground', 'out']]
                self.assertEqual(len(told), 1)
                self.assertIn('بوابة', told[0])
                rooms(model, 'ground')['out']['doors'] = [dict(door('E', 4, 1.2), id='gate')]
                self.assertNotIn(['ground', 'out'], [i.get('room_ref') for i in review(model)['advisories']])

    def test_a_gate_between_two_walled_open_spaces_lets_in(self):
        """From the street through the garden's gate, on to the court, and into the house."""
        model = shut(house())
        garden = room('garden', 'garden', [12, 0, 5, 4], dict(door('E', 2, 1.2), id='street'), name='الحديقة')
        court = room('court', 'courtyard', [12, 4, 5, 5], dict(door('N', 2, 1.2), id='between'), name='الحوش')
        model['floors']['ground']['rooms'] += [garden, court]
        rooms(model, 'ground')['kitchen']['doors'].append(dict(door('E', 2), id='k'))
        court['doors'].append(dict(door('W', 2, 1.0), id='b'))
        self.assertEqual(told(model), [])
        # The street gate alone gone, both are shut, and one of them is named.
        garden['doors'] = []
        rooms(model, 'ground')['kitchen']['doors'].pop()
        self.assertEqual([i['room_ref'][1] in ('garden', 'court') for i in told(model)], [True])

    def test_the_slit_between_two_rooms_is_not_the_outside(self):
        """review1#1: a door onto a gap of 0.3 m between two rooms made its room «entered»."""
        for gap, out in ((0.3, False), (0.45, False), (0.5, True), (1.2, True)):
            with self.subTest(gap=gap):
                model = shut(house())
                model['floors']['ground']['rooms'].append(room('store', 'storage', [12 + gap, 0, 3, 9], name='المخزن'))
                kitchen = rooms(model, 'ground')['kitchen']
                kitchen['doors'].append(dict(door('E', 2), id='slit'))
                every = model['floors']['ground']['rooms']
                self.assertEqual(A.opens_outside(kitchen, every), out)
                self.assertEqual('kitchen' in A.ways_in(every), out)
                self.assertEqual(WAY in codes(review(model)), not out)

    def test_a_door_half_onto_the_outside_is_not_a_whole_way_in(self):
        """The half of it against the neighbour's wall does not open."""
        model = shut(house())
        model['floors']['ground']['rooms'].append(room('store', 'storage', [12, 0, 3, 2.2], name='المخزن'))
        kitchen = rooms(model, 'ground')['kitchen']
        kitchen['doors'].append(dict(door('E', 2.2), id='half'))
        self.assertFalse(A.opens_outside(kitchen, model['floors']['ground']['rooms']))
        kitchen['doors'][-1]['offset'] = 2.8
        self.assertTrue(A.opens_outside(kitchen, model['floors']['ground']['rooms']))

    def test_a_loading_dock_is_no_door_for_people(self):
        model = shut(house())
        rooms(model, 'ground')['living']['docks'] = [{'edge': 'W', 'offset': 4, 'width': 3}]
        self.assertEqual(len(told(model)), 1)

    def test_a_door_in_the_outline_wall_of_an_open_hall_leads_out(self):
        """The sheets draw the building's outline round a hall whose walls are «none»."""
        model = shut(house())
        hall = rooms(model, 'ground')['hall']
        hall['walls'] = 'none'
        self.assertEqual([i['room_ref'] for i in told(model)], [['ground', 'hall']])
        self.assertIn('الشمالي', told(model)[0]['message'])
        hall['doors'].append(dict(door('N', 1.5), id='street'))
        self.assertEqual(told(model), [])
        # A list naming no wall means exactly that: the hall is open to the street.
        hall['doors'].pop()
        hall['walls'] = []
        self.assertEqual(told(model), [])

    def test_a_zone_on_the_open_floor_of_a_warehouse_is_walked_into(self):
        """Once its missing sizes were completed, an approved warehouse could not be approved
        again: its changing room opens onto a strip of the hall's own floor, listed with no walls."""
        ground = [room('lobby', 'lobby', [0, 0, 6, 5], door('N', 3), name='البهو'),
                  room('store', 'storage', [0, 10, 14, 10], door('W', 5), name='المخزن'),
                  room('strip', 'corridor', [6, 7, 8, 3], name='الممر'),
                  room('changing', 'locker_room', [14, 7, 4, 5], door('W', 1.5), name='غرفة تبديل الملابس')]
        ground[2].pop('walls', None)
        for kind, cut_off in (('warehouse', []), ('office', [['ground', 'strip'], ['ground', 'changing']])):
            with self.subTest(kind=kind):
                found = A.issues_as_drawn(building([(0, 'ground', copy.deepcopy(ground))], kind=kind))
                self.assertEqual([i['room_ref'] for i in found], cut_off)
        # Rooms on every side of the strip leave no way to it.
        ground += [room('a', 'storage', [6, 0, 12, 7], door('N', 6)), room('b', 'storage', [0, 5, 6, 5], door('W', 2.5))]
        found = A.issues_as_drawn(building([(0, 'ground', ground)], kind='warehouse'))
        self.assertEqual([i['room_ref'] for i in found], [['ground', 'changing']])

    def test_the_wall_it_names_can_take_the_door(self):
        """Never a wall another room, or a slit, stands against."""
        model = shut(house())
        model['floors']['ground']['rooms'].append(room('store', 'storage', [4, -0.0, 0.001, 0.001], name='x'))
        model['floors']['ground']['rooms'].pop()
        every = model['floors']['ground']['rooms']
        for r in every:
            best = A.entrance_wall(r, every)
            if best is None:
                continue
            side, low, high = best
            start = A.edge(r, side)[1]
            r['doors'] = (r.get('doors') or []) + [dict(door(side, round((low + high) / 2 - start, 3), .9), id='new')]
            self.assertTrue(A.opens_outside(r, every), r['id'])
            r['doors'].pop()
        # The stair stands between two rooms and the south: its one free wall is named.
        self.assertEqual(A.entrance_wall(rooms(model, 'ground')['stair_g'], every)[0], 'S')

    def test_a_building_with_no_free_wall_for_its_hall_is_told_to_bring_it_to_the_front(self):
        every = [room('mid', 'lobby', [3, 3, 2, 2], name='البهو')] + [
            room(rid, 'storage', rect, name=rid) for rid, rect in
            (('n', [0, 0, 8, 3]), ('s', [0, 5, 8, 3]), ('w', [0, 3, 3, 2]), ('e', [5, 3, 3, 2]))]
        self.assertIsNone(A.entrance_wall(every[0], every))
        # Another room of the storey can take the door, so that one is named.
        self.assertNotEqual(A.no_entrance('g', 0, every)['room_ref'], ['g', 'mid'])
        # Each of these has under a metre of outside wall on every side.
        small = [room('r%d%d' % (x, z), 'lobby' if x == z == 0 else 'storage', [x * .8, z * .8, .8, .8], name='البهو')
                 for x in range(2) for z in range(2)]
        note = A.no_entrance('g', 0, small)
        self.assertEqual(note['room_ref'], ['g', 'r00'])
        for words in ('لا جدار خارجي فيه يتسع لباب', 'انقل «البهو» إلى واجهة المبنى'):
            self.assertIn(words, note['message'])

    def test_the_personnel_door_of_a_hall_opens_whole_onto_the_outside(self):
        hall = room('hall', 'storage', [0, 0, 20, 10], dict(door('E', 5, 1.0), id='p'))
        self.assertEqual(len(W.personnel_exits_of([hall])), 1)
        beside = room('b', 'storage', [20.3, 0, 5, 10])
        self.assertEqual(W.personnel_exits_of([hall, beside]), [])
        beside['rect'] = [20, 0, 5, 5]                       # half of the door against a wall
        self.assertEqual(W.personnel_exits_of([hall, beside]), [])
        beside['rect'] = [20, 0, 5, 4]
        self.assertEqual(len(W.personnel_exits_of([hall, beside])), 1)

    def test_a_street_door_too_narrow_for_a_person_is_told_its_width(self):
        """The independent checker, 26 December 2026: a street door 0.45 m wide was told there is no door."""
        for plan, hall in ((house, 'hall'), (flats, 'g_lobby')):
            for width in (.45, .49):
                model = plan()
                for d in A.outside_doors(rooms(model, 'ground')[hall], model['floors']['ground']['rooms']):
                    d['width'] = width
                with self.subTest(plan=plan.__name__, width=width):
                    report = review(model)
                    self.assertEqual(codes(report), [WAY], messages(report))
                    text, = messages(report)
                    for words in ('«%s»' % rooms(model, 'ground')[hall]['name'], 'الدور الأرضي', 'عرضه %g م' % width, '0.5 م', 'وسّع'):
                        self.assertIn(words, text)
                    self.assertNotIn('لا يوجد', text)
        model = shut(house())                               # a hatch is no street door
        rooms(model, 'ground')['bath']['doors'].append(door('E', 1, .4))
        self.assertIn('أضف باب المدخل في جدار «المدخل» الشمالي', told(model)[0]['message'])
        garden = self.walled_garden(door('N', 6, .4))
        text = told(garden)[0]['message']
        for words in ('بوابة «الحديقة» الخارجية', 'عرضها 0.4 م', 'وسّع بوابة'):
            self.assertIn(words, text)

    def walled_garden(self, *gates):
        """A house whose street door opens onto a garden walled all round, with these gates in its wall."""
        model = house()
        for template in ('ground', 'upper'):
            for r in model['floors'][template]['rooms']:
                r['rect'][1] += 6
        model['floors']['ground']['rooms'].append(
            room('yard', 'garden', [0, 0, 12, 6], door('S', 6.5), *gates, name='الحديقة', walls='full'))
        return model

    def test_a_house_entered_through_a_garage_with_no_gate_is_told_so(self):
        """The same checker: the note sent the customer to the living room's wall, not to the garage."""
        def through(garage, *gates, **more):
            model = self.walled_garden(*gates)
            model['floors']['ground']['rooms'][-1].update({'id': 'car', 'role': garage, 'name': 'الكراج'}, **more)
            return model
        for role in ('garage', 'parking'):
            with self.subTest(role=role):
                found = told(through(role))
                self.assertEqual([i['room_ref'] for i in found], [['ground', 'car']])
                for words in ('«الكراج»', 'الدور الأرضي', 'بلا بوابة', 'افتح بوابة في جداره الشمالي', 'أو أضف باب المدخل في جدار'):
                    self.assertIn(words, found[0]['message'])
                self.assertEqual(codes(review(through(role, door('N', 6, 4, kind='overhead')))), [])
        # A garden or a carport walled all round keeps its own words, and an open car space is the outside.
        self.assertIn('تفتح على «الكراج»، وهذه المساحة يحيط بها الجدار', told(through('carport'))[0]['message'])
        self.assertIn('يحيط بها الجدار من كل جهة', told(self.walled_garden())[0]['message'])
        self.assertEqual(told(through('parking', walls='none')), [])

    def test_the_outside_is_read_in_one_place(self):
        """The rule has one owner; a copy that comes back fails here."""
        for path in sorted(ROOT.glob('*.py')):
            text = path.read_text(encoding='utf-8')
            for name in ('ways_in', 'opens_outside', 'outside_doors', 'no_entrance', 'open_side', 'no_floor', '_way_out'):
                want = int(path.name == 'acs_residential_access.py' and name != '_way_out')
                self.assertEqual(len(re.findall(r'(?m)^def %s\(' % name, text)), want, (path.name, name))


def on_a_slope(plan=house, upper='land', side='N', at=.8):
    """``plan`` with no street door below, and one upstairs."""
    model = shut(plan())
    hall = rooms(model, 'upper')[upper]
    hall['doors'].append(door(side, at, 1.2))
    hall['windows'] = []
    return model


class AHouseOnASlope(unittest.TestCase):
    """The independent checker, 26 December 2026: a villa entered from its upper storey, at the street
    above it, was told both that it has no entrance and to delete the entrance it has. ACS does not know
    which storey meets the street until the plan says so: it asks, once, and touches no door."""

    PLANS = {'house': {}, 'flats': dict(plan=flats, upper='u_lobby', side='S', at=1.5)}

    def test_the_customer_is_asked_which_storey_meets_the_street(self):
        for name, how in self.PLANS.items():
            model = on_a_slope(**how)
            hall = rooms(model, 'upper')[how.get('upper', 'land')]['name']
            with self.subTest(plan=name):
                report = review(model)
                self.assertEqual(codes(report), [WAY], messages(report))
                text, = messages(report)
                for words in ('الدور الأول', 'الدور الأرضي', '«%s»' % hall, 'أي الدورين على مستوى الشارع؟',
                              '«الدور الأرضي تحت مستوى الشارع، والمدخل من الدور الأول»', 'فأضف باب المدخل في جدار'):
                    self.assertIn(words, text)
                self.assertNotIn('احذف', text)

    def test_the_free_repair_leaves_the_door(self):
        for name, how in self.PLANS.items():
            model = on_a_slope(**how)
            with self.subTest(plan=name):
                healed = SH.heal(copy.deepcopy(model), [], 'فيلا على أرض منحدرة')[0]
                self.assertEqual({k: r['doors'] for k, r in rooms(healed, 'upper').items()},
                                 {k: r['doors'] for k, r in rooms(model, 'upper').items()})

    def test_each_way_of_answering_ends_it(self):
        def below(model, name=None, heights=False, numbers=False, own_words=None):
            lower, upper = model['levels']
            if name:
                lower['name'] = name
            if heights:
                lower['elevation'], upper['elevation'] = -3.2, 0.0
            if numbers:
                lower['index'], upper['index'] = -1, 0
            return model
        for name, how in self.PLANS.items():
            for answer in (dict(name='القبو'), dict(heights=True), dict(numbers=True), dict(heights=True, numbers=True)):
                with self.subTest(plan=name, answer=answer):
                    report = review(below(on_a_slope(**how), **answer))
                    self.assertEqual(messages(report), [])
                    self.assertTrue(report['can_approve'])
            street = on_a_slope(**how)              # or the lower storey is at the street, and gets its door
            hall = rooms(street, 'ground')['g_lobby' if name == 'flats' else 'hall']
            hall['doors'].append(door(how.get('side', 'N'), 1.5, 1.2))
            self.assertEqual(codes(review(street)), [FALL])

    def test_only_the_storey_it_is_asked_about_is_spared(self):
        model = on_a_slope()
        model['levels'].append({'id': 'L2', 'index': 2, 'template': 'upper', 'elevation': 6.4, 'height': 3.2, 'name': 'الدور الثاني'})
        falls = told(model, FALL)
        self.assertEqual(len(falls), 1)
        self.assertNotIn('answer', falls[0])
        # One layout is drawn for both: the note is headed by the storey it is about, and says the door is the first one's too.
        self.assertEqual(falls[0]['place'], 'الموزع – الدور الثاني')
        self.assertTrue(falls[0]['message'].startswith('الموزع – الدور الثاني: باب في الجدار الشمالي يفتح على الفراغ'), falls[0]['message'])
        self.assertIn('والباب نفسه مرسوم في الدور الأول لأن المخطط واحد، فاطلب التعديل في الدور الثاني فقط.', falls[0]['message'])
        healed = SH.heal(copy.deepcopy(model), [], 'فيلا')[0]
        at = {l['index']: [d['edge'] for d in rooms(healed, l['template'])['land']['doors']] for l in healed['levels'][1:]}
        self.assertEqual(at, {1: ['W', 'E', 'S', 'N'], 2: ['W', 'E', 'S']})

    def test_a_bedroom_door_onto_nothing_is_no_entrance(self):
        for room_id, side, at, width in (('bed1', 'W', 7, 1.0), ('bath_u', 'E', 1, .8), ('land', 'N', .8, .4)):
            model = shut(house())
            rooms(model, 'upper')[room_id]['doors'].append(door(side, at, width))
            rooms(model, 'upper')['land']['windows'] = []
            with self.subTest(room=room_id, width=width):
                self.assertEqual(sorted(codes(review(model))), sorted([WAY, FALL]))
                self.assertNotIn('أي الدورين', told(model)[0]['message'])

    def test_a_plan_with_no_doors_drawn_below_is_not_asked(self):
        """Its doors are missing, not on the other storey: the door upstairs is told as the fall it is."""
        model = on_a_slope()
        for r in model['floors']['ground']['rooms']:
            r['doors'] = []
        self.assertEqual(len(told(model, FALL)), 1)
        self.assertEqual(len(P.fall_findings(model)), 1)
        self.assertNotIn('أي الدورين', told(model)[0]['message'])

    def test_the_question_has_one_owner(self):
        for path in sorted(ROOT.glob('*.py')):
            text = path.read_text(encoding='utf-8')
            self.assertEqual(len(re.findall(r'(?m)^def street_door_above\(', text)), int(path.name == 'acs_residential_access.py'))
            self.assertEqual(len(re.findall(r'(?m)^def falls\(', text)), int(path.name == 'acs_plot_rules.py'))


def two_entrances(role='entrance', name='المدخل العلوي', brief='مخطط', levels=()):
    """The house with its street door below, and a hall upstairs whose door opens to the north: to the upper
    street of a slope, or onto the air. ``levels``: the storeys' own names."""
    model = house()
    hall = rooms(model, 'upper')['land']
    hall.update(role=role, name=name, windows=[])
    hall['doors'].append(dict(door('N', 1.5, 1.2), id='up'))
    for level, own in zip(model['levels'], levels):
        level['name'] = own
    return model


STREET = 'PLOT_UPPER_STREET_DOOR'


class AnEntranceOnEachStreet(unittest.TestCase):
    """The last look, 26 December 2026: a house on a slope with an entrance on both of its streets was refused as
    a door onto the void, and the free repair took its upper entrance away."""

    def kept(self, model, brief='فيلا', **how):
        healed, notes, _, _ = SH.heal(copy.deepcopy(model), [], brief, **how)
        every = [d.get('id') for f in healed['floors'].values() for r in f['rooms'] for d in r['doors']]
        self.assertEqual([n for n in notes if 'الفراغ' in n], [] if 'up' in every else notes)
        return 'up' in every

    def test_a_hall_upstairs_is_asked_about_with_both_answers_and_its_door_is_never_removed(self):
        for role, name in (('entrance', 'المدخل العلوي'), ('lobby', 'بهو المدخل العلوي'), ('corridor', 'مدخل علوي'),
                           ('lobby', 'البهو'), ('corridor', 'الموزع'), ('foyer', 'الردهة'), ('hallway', 'ممر')):
            with self.subTest(role=role):
                model = two_entrances(role, name)
                report = review(model)
                self.assertEqual(codes(report), [FALL])
                text, = messages(report)
                for words in ('الدور الأول', 'الشمالي', 'هل الدور الأول على شارع؟', '«نعم، الدور الأول على شارع»', '«لا، احذف هذا الباب»', 'بلا تكلفة', 'شرفة بحاجز'):
                    self.assertIn(words, text)
                self.assertTrue(self.kept(model))
        # No other room upstairs is a way in: its door goes, as before, and so does a hall's too narrow for a person.
        for role, name in (('bedroom', 'غرفة نوم'), ('living', 'صالة علوية'), ('kitchen', 'المطبخ'), ('bathroom', 'حمام'), ('storage', 'مخزن')):
            with self.subTest(role=role):
                self.assertFalse(self.kept(two_entrances(role, name)))
        hatch = two_entrances('corridor', 'الموزع')
        rooms(hatch, 'upper')['land']['doors'][-1]['width'] = .4
        self.assertFalse(self.kept(hatch))

    def test_the_customers_words_or_the_storeys_own_name_settle_it(self):
        for brief in ('فيلا دورين على أرض منحدرة', 'فيلا، الأرض فيها ميول', 'بيت له شارع علوي وشارع سفلي',
                      'فيلا دورين. الدور الأول على مستوى الشارع الخلفي', 'فيلا على أرض مائلة', 'فيلا على أرض شديدة الانحدار',
                      'فيلا والأرض بها فرق مناسيب 3 م', 'فيلا على أرض ذات مناسيب', 'فيلا، الأرض فيها ميلان', 'أرضي ميلان',
                      'فيلا على شارعين الأمامي أعلى من الخلفي', 'فيلا على شارعين، الخلفي أعلى من الأمامي بدور',
                      'الأرض على شارعين بينهما فرق دور كامل', 'أرض على شارعين مختلفين في الارتفاع',
                      'فيلا دورين، الشارع الخلفي على مستوى الدور الأول', 'فيلا دورين، الأرض نازلة من ورا',
                      'فيلا دورين، الأرض مو مستوية والشارع الخلفي مرتفع عن الأمامي ٣ متر', *self.STATED):
            with self.subTest(brief=brief):
                model = two_entrances()
                report = review(model, brief=brief)
                self.assertNotIn(FALL, codes(report))
                told, = [i for i in report['advisories'] if i['code'] == STREET]
                self.assertEqual(told['room_ref'], ['upper', 'land'])
                for words in ('افترضنا أن الدور الأول على مستوى شارع', 'وصفك', 'الشمالي', 'مناسيب الأرض'):
                    self.assertIn(words, told['message'])
                self.assertTrue(self.kept(model, brief))
        named = two_entrances(levels=('الدور السفلي (على الشارع الخلفي)', 'الدور العلوي (على الشارع الأمامي)'))
        report = review(named)
        self.assertEqual(codes(report), [])
        self.assertIn('اسم الدور', next(i['message'] for i in report['advisories'] if i['code'] == STREET))

    # Two words for an entrance of the upper storey, and what a customer says of it on his own.
    STATED = ('فيلا دورين، أبي مدخلين: مدخل أرضي من الشارع الأمامي ومدخل علوي من الشارع الخلفي',
              'فيلا دورين، مدخل الدور الأول من الشارع الخلفي', 'فيلا دورين والدور الأول له مدخل من الشارع الخلفي')
    # The first storey looks onto the street, or a wall does: nothing is said of the land.
    FACING = ('فيلا دورين، الدور الأول على الشارع مجلس وصالة', 'فيلا دورين، الدور الأول من الشارع يبان زجاج',
              'فيلا دورين، ارتفاع السور على الشارع الخلفي أعلى', 'فيلا دورين، الشارع الأمامي أعلى حركة من الخلفي')

    # Ways of asking for an upper entrance, and of ruling it out, that a reading of words took for the other one.
    ORDINARY = ('للدور الأول مدخل من الشارع الخلفي ودرج يربطه بالأرضي', 'المدخل من الدور الأول مو من الأرضي', 'كل دور مدخله مستقل',
                'الدور اللي فوق له مدخل', 'بدون مدخل علوي', 'الدور الأول لا أريد له مدخلًا مستقلًا', 'المدخل من الشمال والدور الأول ثلاث غرف نوم')

    def test_the_question_is_the_same_whatever_the_brief_says(self):
        """26 December 2026: three checkers in a row broke the reading of the customer's words with ordinary sentences, and
        the door he had asked for was told «احذف هذا الباب» and taken away. The drawing alone decides now."""
        plain = messages(review(two_entrances('corridor', 'الموزع'), brief='فيلا دورين'))
        for brief in ('مخطط', 'فيلا دورين على أرض منحدرة', *self.FACING, *self.STATED, *self.ORDINARY):
            with self.subTest(brief=brief):
                model = two_entrances('corridor', 'الموزع')
                report = review(model, brief=brief)
                self.assertEqual((codes(report), messages(report), report['can_approve']), ([FALL], plain, False))
                self.assertTrue(self.kept(model, brief))
        # So is a second door, of the corridor beside an entrance the brief tells of; that one stays an assumption.
        both = two_entrances()
        rooms(both, 'upper')['bed1'].update(role='corridor', name='الموزع')
        rooms(both, 'upper')['bed1']['doors'].append(dict(door('W', 7), id='stray'))
        healed = SH.heal(both, [], self.STATED[0])[0]
        report = review(healed, brief=self.STATED[0])
        self.assertEqual([(i['code'], i['room_ref'], i['asks']) for i in report['issues']], [(FALL, ['upper', 'bed1'], True)])
        self.assertEqual([i['room_ref'] for i in report['advisories'] if i['code'] == STREET], [['upper', 'land']])
        # The storey's own name settles it, for the customer's answer is kept there: every hall's door is told, and stays.
        named = two_entrances('corridor', 'الموزع', levels=('الدور الأرضي', 'الدور الأول (على الشارع الخلفي)'))
        healed['levels'][1]['name'] = named['levels'][1]['name']
        for model, doors in ((named, 1), (healed, 2)):
            self.assertTrue(self.kept(model))
            self.assertEqual((codes(review(model)), codes(review(model), 'advisories').count(STREET)), ([], doors))

    def test_a_door_that_goes_for_free_may_be_the_entrance_he_wants_and_the_notes_say_how(self):
        """A door of a room people sit in, whatever the brief says; and the street's entrance drawn again upstairs, which
        goes for free from a new design alone, and only where the brief tells of no upper street (the last checkers, 26
        December 2026)."""
        import acs_residential_generation as G
        import acs_workspace_service as S
        words = 'وإن أردته مدخلًا من شارع فاطلب في تعديل مكتوب: «أضف بهو مدخل في الدور الأول بابه على الشارع».'
        for role, name, told in (('living', 'صالة علوية', True), ('family_living', 'صالة العائلة', True), ('majlis', 'المجلس', True),
                                 ('family_room', 'المعيشة', True), ('dining', 'غرفة الطعام', True),
                                 ('bedroom', 'غرفة نوم', False), ('bathroom', 'حمام', False), ('kitchen', 'المطبخ', False), ('storage', 'مخزن', False)):
            for brief in ('فيلا دورين', 'فيلا دورين، وللدور الأول مدخل من الشارع الخلفي'):
                with self.subTest(role=role, brief=brief):
                    model = two_entrances(role, name)
                    rooms(model, 'ground')['hall']['name'] = 'المدخل'
                    issue, = [i for i in review(model, brief=brief)['issues'] if i['code'] == FALL]
                    stopped = issue['message']
                    # «اطلب إصلاحها بالكتابة» and the paid correction ask for the note without that offer: it is his to take.
                    self.assertEqual('change' in issue, told)
                    if told:
                        self.assertTrue(issue['change'].startswith('باب «' + name + '» في الجدار '), issue['change'])
                        self.assertTrue(stopped.endswith(issue['change'].split('»', 1)[1] + ' ' + words), issue['change'])
                    sent, = [i['message'] for i in S.correctable(SimpleNamespace(model=model), review(model, brief=brief)) if i['code'] == FALL]
                    self.assertEqual(sent, issue['change'] if told else stopped)
                    note, = [n for n in SH.heal(copy.deepcopy(model), [], brief)[1] if 'الفراغ' in n]
                    G._void_doors(model, None, None, brief=brief)
                    for text in (stopped, note, model['meta']['assumptions'][-1]):
                        self.assertIs(text.endswith(words), told, text)
                        self.assertIs('أضف بهو مدخل' in text, told, text)
        model = two_entrances(name='المدخل')
        rooms(model, 'ground')['hall']['name'] = 'المدخل'
        note, = [n for n in SH.heal(copy.deepcopy(model), [], 'فيلا دورين')[1] if 'الفراغ' in n]
        G._void_doors(model, None, None, brief='فيلا دورين')
        for text in (note, model['meta']['assumptions'][-1]):
            self.assertTrue(text.endswith(words), text)
        # A higher storey has no street of its own.
        healed, notes, _, _ = SH.heal(self.tall(2, role='living', name='صالة'), [], 'فيلا')
        self.assertNotIn('أضف بهو مدخل', ' '.join(notes))
        self.assertIn('الفراغ', ' '.join(notes))

    def test_a_door_a_written_edit_drew_is_asked_about_and_his_yes_holds(self):
        def opened(model):
            rooms(model, 'upper')['land']['doors'].append(dict(door('N', 1.5, 1.2), id='up'))

        def another(model):
            rooms(model, 'upper')['bed1'].update(role='entrance', name='المدخل العلوي')
            rooms(model, 'upper')['bed1']['doors'].append(dict(door('W', 7), id='own'))
        plain = two_entrances('corridor', 'الموزع')
        rooms(plain, 'upper')['land']['doors'].pop()
        for text in ('أضف بابًا في الدور الأول على الشارع الخلفي', 'حسّن الموزع العلوي'):
            with self.subTest(text=text):
                saved = self.edited(plain, text, opened)
                self.assertIn('هل الدور الأول على شارع؟', messages(review(saved, brief='فيلا دورين'))[0])
                self.assertTrue(self.kept(saved, 'فيلا دورين'))
        # An entrance drawn on that storey later does not undo his yes.
        settled = self.edited(saved, 'نعم')
        self.assertEqual(codes(review(self.edited(settled, 'أضف بهو مدخل', another), brief='فيلا دورين')), [])

    def test_a_plan_saved_with_the_key_of_the_word_reading_opens_as_any_other(self):
        for role, name in (('corridor', 'الموزع'), ('living', 'صالة علوية')):
            model = two_entrances(role, name)
            old = copy.deepcopy(model)
            old['meta']['acs_upper_way_in'] = True
            self.assertEqual(messages(review(old)), messages(review(model)))
            self.assertEqual(self.kept(old), self.kept(model))

    def test_other_words_do_not(self):
        for brief in ('مخطط', 'فيلا على أرض مستوية غير منحدرة', 'فيلا بدون شارع علوي', 'فيلا بسقف منحدر', 'فيلا على شارعين',
                      'فيلا، غرف النوم في الدور الأول على الشارع', 'فيلا، ليس الدور الأول على الشارع', 'منحدر لذوي الإعاقة',
                      'فيلا دورين بدون أرض منحدرة', 'فيلا، الأرض مستوية وليست منحدرة', 'فيلا، الأرض ما فيها ميلان',
                      'فيلا على شارعين مختلفين في العرض', 'فيلا على شارعين بينهما 30 متر', 'فيلا على شارعين، الأمامي أعرض من الخلفي',
                      'فيلا، سور الشارع الخلفي أعلى من الجانبي', 'فيلا، في الموقع منحدر لذوي الإعاقة',
                      'فيلا بدون فرق منسوب بين الشارعين', 'فيلا، الدور الأرضي ميول أرضياته للصرف', *self.FACING):
            with self.subTest(brief=brief):
                self.assertIn(FALL, codes(review(two_entrances(), brief=brief)))
                self.assertTrue(self.kept(two_entrances(), brief))

    def test_the_words_of_the_note_written_in_an_edit_clear_it(self):
        """Whatever the reply does with them: here it leaves the plan as it was."""
        import acs_plan_bridge as B
        from acs_plan_lock_binding import PlanLockWorkspace
        for levels in ((), ('الدور الأرضي', 'الملحق العلوي'), ('الأرضي', 'الدور')):
            with self.subTest(levels=levels):
                model = two_entrances(levels=levels)
                words = re.search('«(نعم، [^»]* على شارع)»', messages(review(model))[0]).group(1)
                ws = PlanLockWorkspace(verifier=B.existing_geometry_verifier)
                head = ws.propose(model, brief='مخطط', requirements=[], expected_head=None, note='V1')
                self.assertIn(FALL, codes(ws.review(head.id)))
                saved = B.admit_bound_chat_edit_candidate(ws, [{'text': words}], expected_head=head.id, candidate=copy.deepcopy(model))
                self.assertEqual(saved.model['levels'][1]['name'], words[5:-len(' على شارع')] + ' (على الشارع العلوي)')
                report = ws.review(saved.id)
                self.assertNotIn(FALL, codes(report))
                self.assertIn(STREET, codes(report, 'advisories'))
                self.assertEqual(saved.model['floors'], model['floors'], 'the entrance stays')
                self.assertIn('سجّلنا جوابك في اسم الدور', ' '.join(saved.model['meta']['assumptions']))
        # Said of the street storey, or not said at all, it changes nothing.
        for text in ('الدور الأرضي على الشارع العلوي', 'الدور الأول ليس على الشارع', 'لوّن الجدران'):
            with self.assertRaises(B.ChatEditUnchanged):
                B.admit_bound_chat_edit_candidate(ws, [{'text': text}], expected_head=saved.id, candidate=copy.deepcopy(saved.model))

    def edited(self, model, text, change=None, brief='فيلا دورين'):
        """The version saved from ``text`` over ``model``, whose reply is the plan itself or that plan after ``change``;
        None when it is refused as no change."""
        import acs_plan_bridge as B
        from acs_plan_lock_binding import PlanLockWorkspace
        ws = PlanLockWorkspace(verifier=B.existing_geometry_verifier)
        head = ws.propose(model, brief=brief, requirements=[], expected_head=None, note='V1')
        reply = copy.deepcopy(model)
        if change:
            change(reply)
        try:
            return B.admit_bound_chat_edit_candidate(ws, [{'text': text}], expected_head=head.id, candidate=reply).model
        except B.ChatEditUnchanged:
            return None

    def test_an_edit_that_only_mentions_the_first_storey_and_the_street_renames_nothing(self):
        """The independent checker, 26 December 2026: «الدور الأول على الشارع أضف له بلكونة» was saved as done though the reply
        changed nothing, and the storey was renamed «(على الشارع العلوي)» without a word."""
        def wider(model):
            rooms(model, 'upper')['bed1']['windows'][0]['width'] = 2.6
        for plan in (house, two_entrances):                         # with the review's question open, and without
            for text in ('الدور الأول على الشارع أضف له بلكونة', 'الدور الأول يفتح على الشارع ببلكونة',
                         'خلي الدور الأول على الشارع غرفة نوم رئيسية', 'أضف بلكونة'):
                with self.subTest(plan=plan.__name__, text=text):
                    self.assertIsNone(self.edited(plan(), text), 'the reply changed nothing')
            for text in ('الدور الأول على الشارع خل نوافذه أكبر', 'وسّع نافذة غرفة نوم 1، والدور الأول على الشارع أبي نوافذه كبيرة'):
                with self.subTest(plan=plan.__name__, text=text):
                    saved = self.edited(plan(), text, wider)
                    self.assertEqual(saved['levels'], plan()['levels'])
                    self.assertNotIn('اسم الدور', ' '.join((saved.get('meta') or {}).get('assumptions') or []))
        # The very words of the note answer nothing where nothing was asked.
        for text in ('الدور الأول على الشارع العلوي', 'نعم'):
            self.assertIsNone(self.edited(house(), text))

    def test_a_plain_yes_answers_the_question(self):
        for text in ('نعم', 'نعم.', 'نعم الدور الأول على شارع', 'نعم، الدور الأول على شارع', 'نعم على الشارع العلوي',
                     'نعم هو على شارع', 'الدور الأول عليه شارع', '«الدور الأول على الشارع العلوي»', 'الدور الأول على الشارع الخلفي'):
            with self.subTest(text=text):
                saved = self.edited(two_entrances(), text)
                self.assertEqual(saved and saved['levels'][1]['name'], 'الدور الأول (على الشارع العلوي)')
                self.assertEqual(codes(review(saved, brief='فيلا دورين')), [])
        for text in ('لا، الدور الأول ليس على شارع', 'الدور الأول مو على الشارع العلوي', 'نعم احذف الباب'):
            with self.subTest(text=text):
                self.assertIsNone(self.edited(two_entrances(), text))

    def test_an_answer_with_another_request_is_that_request_alone(self):
        """The last checker, 26 December 2026: «الدور الأول على الشارع العلوي. أضف حمامًا…» was saved as done where the reply had
        changed nothing, and what the reply said of the bathroom was lost."""
        import acs_plan_bridge as B
        from acs_plan_lock_binding import PlanLockWorkspace

        def refused(text, reason=None):
            ws = PlanLockWorkspace(verifier=B.existing_geometry_verifier)
            head = ws.propose(two_entrances(), brief='فيلا دورين', requirements=[], expected_head=None, note='V1')
            reply = copy.deepcopy(head.model)
            if reason:
                reply.setdefault('meta', {})['chat_outcome'] = {'kind': 'no_space', 'reason': reason}
            with self.assertRaises(Exception) as caught:
                B.admit_bound_chat_edit_candidate(ws, [{'text': text}], expected_head=head.id, candidate=reply)
            return type(caught.exception), str(caught.exception)
        for request, reason, words in (('أضف حمامًا داخل غرفة نوم 1', 'لا مساحة لحمام دون تصغير الغرفة المجاورة', 'لا مساحة لحمام'),
                                       ('كبّر المطبخ إلى 9 × 9 م', None, 'أكبر ما يتسع')):
            alone = refused(request, reason)
            self.assertIn(words, alone[1])
            for answer in ('الدور الأول على الشارع العلوي. ', 'نعم. ', 'نعم الدور الأول على شارع، '):
                with self.subTest(answer=answer, request=request):
                    self.assertEqual(refused(answer + request, reason), alone)
        # Done as asked: the version is saved, the storey keeps its name and the question stays.
        def wider(model):
            rooms(model, 'upper')['bed1']['windows'][0]['width'] = 2.6
        saved = self.edited(two_entrances(), 'الدور الأول على الشارع العلوي. وسّع نافذة غرفة نوم 1', wider)
        self.assertEqual(saved['levels'][1]['name'], 'الدور الأول')
        self.assertIn('على شارع؟', ' '.join(messages(review(saved, brief='فيلا دورين'))))
        self.assertIsNone(self.edited(two_entrances(), 'الدور الأول على الشارع العلوي؟'), 'asked, not answered')

    def test_the_answer_counts_the_door_only_while_it_is_there(self):
        def without(model):
            hall = rooms(model, 'upper')['land']
            hall['doors'] = [d for d in hall['doors'] if d.get('id') != 'up']
        for change, counted in ((None, True), (without, False)):
            with self.subTest(counted=counted):
                saved = self.edited(two_entrances(), 'الدور الأول على الشارع العلوي', change)
                note, = [n for n in saved['meta']['assumptions'] if 'سجّلنا جوابك' in n]
                self.assertIn('«الدور الأول (على الشارع العلوي)»', note)
                self.assertIs('وعددنا بابه الخارجي مدخلًا من الشارع' in note, counted)

    def sent(self, text, lock=None, kept=False):
        """What the page's own command does with ``text``: through S.chat_and_save, the worker's own code included, with the
        AI's text faked (it changed nothing), and with ``kept`` through S.adopt_generated_version, where that save came
        late. (the saved version, its review) or the refusal, and how many requests were made."""
        import acs_generation_job as JOBS
        import acs_understand as U
        import acs_workspace_service as S
        from acs_plan_review import PlanError
        from acs_plan_store import SQLitePlanStore
        from acs_plan_store_port import SQLitePlanStoreAdapter
        project, actor, job = (str(uuid.UUID(int=n)) for n in (1, 2, 3))
        plan, asked = two_entrances(), []
        every = [o for f in plan['floors'].values() for r in f['rooms'] for o in r['doors'] + r['windows']]
        for n, opening in enumerate(every):
            opening.setdefault('id', 'o%d' % n)
        with tempfile.TemporaryDirectory() as directory:
            db = SQLitePlanStore(Path(directory) / 'plans.sqlite3')
            db.create_project(project, owner_id=actor)
            store = SQLitePlanStoreAdapter(db)
            ws = S.workspace(store, project, actor)
            first = ws.propose(plan, brief='فيلا دورين', requirements=[], expected_head=None, note='V1')
            store.save_revision(project, actor_id=actor, revision=first, expected_head=None)
            if lock:
                locked = ws.set_room_lock(lock, locked=True, expected_head=first.id)
                store.save_revision(project, actor_id=actor, revision=locked, expected_head=first.id)
                first = locked
            command = {'action': 'chat_edit', 'job_id': job, 'expected_head': first.id, 'notes': [{'text': text}],
                       'confirmed': True, 'max_provider_calls': 3}
            try:
                if kept:
                    late = S.GeneratedVersionConflict(plan, None).checkpoint()
                    saved = S.adopt_generated_version(store, project, actor, {
                        'id': job, 'state': 'FAILED', 'error_code': S.CONFLICT_CODE, 'expected_head': first.id,
                        'resume_command': command, 'checkpoint': late}, first.id)
                else:
                    with patch('acs_generation_job.default_runner', return_value=JOBS.JobRunner(executor='thread')), patch.object(
                            U, 'call_llm', side_effect=lambda *a, **k: asked.append(a) or json.dumps({'edit': {}})):
                        saved = S.chat_and_save(store, project, actor, command)
            except PlanError as refusal:
                return refusal, len(asked)
            ws = S.workspace(store, project, actor)
            return (ws.get(saved), ws.review(saved)), len(asked)

    def test_the_answer_sent_from_the_page_is_taken(self):
        """The last checker, 26 December 2026: the service writes its own line under the customer's words, so the answer was
        never the whole text there: each «نعم» was one more paid edit, refused as no change. A text that is only the answer
        is not sent to the AI at all; a reply paid for before that, whose save came late, is still taken with it."""
        note, = [m for m in messages(review(two_entrances(), brief='فيلا دورين')) if 'على شارع؟' in m]
        own, = re.findall('«(نعم، [^«»؟]*)»', note)
        for text, way in (('نعم', {}), (own, {}), ('نعم', {'kept': True}), (own, {'kept': True}),
                          ('نعم', {'lock': ('ground', 'kitchen')}), (own, {'lock': ('upper', 'bed1')})):
            with self.subTest(text=text, **way):
                done, asked = self.sent(text, **way)
                self.assertIsInstance(done, tuple, done)
                saved, report = done
                self.assertEqual(asked, 0)
                self.assertEqual(saved.model['levels'][1]['name'], 'الدور الأول (على الشارع العلوي)')
                self.assertNotIn(FALL, codes(report))
                self.assertIn(STREET, codes(report, 'advisories'))
                self.assertIn('سجّلنا جوابك في اسم الدور', ' '.join(saved.model['meta']['assumptions']))
                self.assertEqual({tuple(r) for r in saved.locked_rooms}, {way['lock']} if 'lock' in way else set())
        for text, way in (('لا', {}), ('لا، احذف هذا الباب', {}), ('لا', {'kept': True}), ('لا', {'lock': ('upper', 'bed1')})):
            with self.subTest(text=text, **way):
                (saved, report), asked = self.sent(text, **way)
                self.assertEqual((asked, saved.model['levels'][1]['name'], FALL in codes(report)), (0, 'الدور الأول', False))
                self.assertNotIn('up', [d.get('id') for d in rooms(saved.model, 'upper')['land']['doors']])
                self.assertIn('سجّلنا جوابك: تم حذف باب «المدخل العلوي» في الجدار الشمالي من الدور الأول', saved.model['meta']['assumptions'][-1])
        # What is more than the answer is still an edit; it changed nothing, and he is told how to answer for free.
        for text in ('لا، ليس على شارع', 'نعم احذف الباب', own + '. أضف بلكونة'):
            for kept in (False, True):
                with self.subTest(text=text, kept=kept):
                    refusal, asked = self.sent(text, kept=kept)
                    self.assertEqual((getattr(refusal, 'code', None), asked), ('CHAT_EDIT_NO_CHANGE', 0 if kept else 1))
                    self.assertIn('أجب عنه من الأزرار تحت ملاحظته، بلا تكلفة', str(refusal))

    def test_a_bedroom_or_a_living_room_upstairs_has_no_street_door(self):
        for rid, side, at in (('bed1', 'W', 7), ('bed2', 'E', 3.3), ('land', 'N', 1.5)):
            model = house()
            r = rooms(model, 'upper')[rid]
            r['doors'].append(dict(door(side, at), id='up'))
            if rid == 'land':
                r.update(role='living', name='صالة علوية', windows=[])
            with self.subTest(room=rid):
                report = review(model, brief='فيلا دورين على أرض منحدرة')
                self.assertIn(FALL, codes(report))
                self.assertNotIn('على شارع؟', ' '.join(messages(report)))
                self.assertFalse(self.kept(model, 'فيلا دورين على أرض منحدرة'))

    def test_the_street_door_of_a_layout_repeated_upstairs_is_no_second_entrance(self):
        """The storey above shares the street storey's layout, or is a copy of it, so its door is drawn on both: in a new
        design nobody meant it there, and it goes for free. Where he told of a slope, or changed or drew the plan himself,
        he is asked, and «لا» takes it."""
        ground = house()['floors']['ground']['rooms']
        for own in (None, copy.deepcopy(ground)):
            def model():
                return building([(0, 'home', copy.deepcopy(ground)), (1, 'home' if own is None else 'copy', copy.deepcopy(own))])
            with self.subTest(own=bool(own)):
                for brief, how, goes in (('فيلا', {}, True), ('فيلا على أرض منحدرة', {}, False), ('فيلا', {'edit': True}, False)):
                    report = review(model(), brief=brief)
                    asked, = [i for i in report['issues'] if i['code'] == FALL]
                    self.assertEqual(asked['answer']['no']['label'], 'لا، احذف هذا الباب')
                    healed = review(SH.heal(model(), [], brief, **how)[0], brief=brief)
                    self.assertEqual(codes(healed).count(FALL), 0 if goes else 1)
                    self.assertNotIn(STREET, codes(healed, 'advisories'))
                    no = model()
                    self.assertEqual(P.take_street_answer(no, no, 'لا', brief), 'no_upper_street')
                    self.assertNotIn(FALL, codes(review(no, brief=brief)))
                    self.assertTrue([d for d in rooms(no, 'home')['hall']['doors'] if d['edge'] == 'N'], 'the street storey keeps its own')

    def test_the_quick_generators_own_storeys_lose_the_copied_street_door_but_on_a_slope(self):
        import acs_residential_generation as G
        from acs_residential_layout import propose
        from test_residential_layout_fallback import program
        for brief, gone in (('عمارة دورين، كل دور شقتين. جهة الشارع: جنوب', 1), ('عمارة دورين على أرض منحدرة، كل دور شقتين. جهة الشارع: جنوب', 0)):
            with self.subTest(brief=brief):
                model = propose(brief, program())
                self.assertEqual(G._void_doors(model, None, None, brief=brief), gone)
                self.assertEqual([i['answer']['no']['label'] for i in P.fall_findings(model, brief)], ['لا، احذف هذا الباب'] * (1 - gone))
                self.assertEqual(P.street_door_notes(model, brief), [])

    def tall(self, *with_door, role='corridor', name='الموزع'):
        """The house with three storeys over the street's, each with its own layout, and a door of the hall on those named."""
        model = house()
        upper = model['floors'].pop('upper')
        model['levels'] = model['levels'][:1]
        for n, storey in enumerate(('الدور الأول', 'الدور الثاني', 'الدور الثالث'), 1):
            model['floors']['u%d' % n] = copy.deepcopy(upper)
            hall = rooms(model, 'u%d' % n)['land']
            hall.update(role=role, name=name)
            if n in with_door:
                hall.update(windows=[], doors=hall['doors'] + [dict(door('N', 1.5, 1.2), id='up%d' % n)])
            model['levels'].append({'id': 'L%d' % n, 'index': n, 'template': 'u%d' % n, 'elevation': round(3.2 * n, 2), 'height': 3.2, 'name': storey})
        return model

    def test_a_slope_makes_no_street_of_a_higher_storey(self):
        """The independent checker, 26 December 2026: the stray door of a third storey, 9.6 m up, passed for a slope in the brief."""
        for role, name in (('corridor', 'الموزع'), ('entrance', 'المدخل العلوي')):
            for at in ((2,), (3,), (2, 3)):
                with self.subTest(role=role, at=at):
                    healed = SH.heal(self.tall(*at, role=role, name=name), [], 'فيلا على أرض منحدرة')[0]
                    self.assertEqual([d['id'] for f in healed['floors'].values() for r in f['rooms'] for d in r['doors'] if 'up' in str(d.get('id'))], [])
                    self.assertEqual(P.fall_findings(healed, 'فيلا على أرض منحدرة'), [])

    def test_storeys_drawn_alike_in_two_layouts_lose_the_door_on_each_of_them(self):
        """The independent checker, 26 December 2026: the first of the two kept its door, the second was read under the first
        one's layout, and nothing went: the customer was blocked and the door was sent to a paid correction."""
        import acs_workspace_service as S
        for role, name, brief, left, asks in (('living', 'صالة', 'فيلا ثلاثة أدوار', [], []), ('corridor', 'الموزع', 'فيلا على أرض منحدرة', ['up1'], [True]),
                                              ('entrance', 'المدخل العلوي', 'فيلا على أرض منحدرة', ['up1'], []),
                                              ('entrance', 'المدخل العلوي', 'فيلا ثلاثة أدوار', ['up1'], [True])):
            with self.subTest(role=role, brief=brief):
                healed = SH.heal(self.tall(1, 2, role=role, name=name), [], brief)[0]
                self.assertEqual([d['id'] for f in healed['floors'].values() for r in f['rooms'] for d in r['doors'] if 'up' in str(d.get('id'))], left)
                report = review(healed, brief=brief)
                self.assertEqual([i.get('asks') for i in report['issues'] if i['code'] == FALL], asks)
                self.assertEqual([i for i in S.correctable(SimpleNamespace(model=healed), report) if i['code'] == FALL], [])

    def test_of_the_storeys_that_share_a_layout_only_the_lowest_can_be_on_the_upper_street(self):
        def three():
            model = two_entrances()
            model['levels'].append({'id': 'L2', 'index': 2, 'template': 'upper', 'elevation': 6.4, 'height': 3.2, 'name': 'دور'})
            return model
        for brief, left in (('فيلا', [FALL]), ('فيلا على أرض منحدرة', [])):
            with self.subTest(brief=brief):
                healed = SH.heal(three(), [], brief)[0]
                at = {l['index']: ['up' in [d.get('id') for d in rooms(healed, l['template'])['land']['doors']]] for l in healed['levels'][1:]}
                self.assertEqual(at, {1: [True], 2: [False]})
                self.assertEqual([c for c in codes(review(healed, brief=brief)) if c == FALL], left)

    def test_over_a_storey_under_the_street_the_first_storey_is_asked_about_too(self):
        """26 December 2026: with «التسوية (تحت مستوى الشارع)» stored as 0, the ground floor was read as the first storey
        above the street, and the corridor's door of the real first storey went for free without a word."""
        def over(name, role='corridor', own='الموزع'):
            model = two_entrances(role, own, levels=('الدور الأرضي', 'الدور الأول'))
            under = copy.deepcopy(model['floors'][model['levels'][0]['template']])
            for room in under['rooms']:
                room.update(windows=[], doors=[d for d in room['doors'] if (room['id'], d['edge']) != ('hall', 'N')])
            for level in model['levels']:
                level.update(index=level['index'] + 1, elevation=level['elevation'] + 3.2)
            model['floors']['under'] = under
            model['levels'].insert(0, {'id': 'U', 'index': 0, 'template': 'under', 'elevation': 0, 'height': 3.2, 'name': name})
            return model
        for name in ('التسوية (تحت مستوى الشارع)', 'التسوية'):
            with self.subTest(under=name):
                model = over(name)
                self.assertEqual(A.entered_index(model, model['levels']), 1)
                asked, = [i for i in review(model)['issues'] if i['code'] == FALL]
                self.assertEqual((asked['answer']['question'], asked['answer']['level_index']), ('upper_street', 2))
                self.assertIn('هل الدور الأول على شارع؟', asked['message'])
                self.assertIn('no', asked['answer'])
                self.assertTrue(self.kept(model))
                # A living room's goes for free, and its record says how to ask for an entrance there.
                sitting = over(name, 'living', 'صالة')
                fall, = [i for i in review(sitting)['issues'] if i['code'] == FALL]
                self.assertIn('«أضف بهو مدخل في الدور الأول بابه على الشارع»', fall['message'])
                self.assertFalse(self.kept(sitting))

    def test_the_quick_generator_keeps_it_too(self):
        import acs_residential_generation as G
        for brief in ('فيلا', 'فيلا على أرض منحدرة'):
            model = two_entrances()
            self.assertEqual(G._void_doors(model, None, A.SINGLE_DWELLING, brief=brief), 0)
            self.assertIn('up', [d.get('id') for d in rooms(model, 'upper')['land']['doors']])

    def test_a_stray_door_higher_up_still_goes_for_free(self):
        """The independent checker, 26 December 2026: a door in the hall of a flat on the fourth storey was held as a
        street's, the customer was asked whether that storey is on a street, and the free repair was lost."""
        def tower(at, rid, own):
            model = flats()
            upper = model['floors'].pop('upper')
            model['levels'] = model['levels'][:1]
            for n in range(1, 4):
                model['floors']['up%d' % n] = copy.deepcopy(upper)
                model['levels'].append({'id': 'L%d' % n, 'index': n, 'template': 'up%d' % n, 'elevation': round(3.2 * n, 2),
                                        'height': 3.2, 'name': ('الدور الأول', 'الدور الثاني', 'الدور الثالث')[n - 1]})
            hall = rooms(model, 'up%d' % at)[rid]
            hall.update(windows=[], doors=hall['doors'] + [dict(own, id='up')])
            return model
        flat, lobby = door('S', 1), door('S', 1.5, 1.2)
        for name, model, asked in (('a flat of the third storey', tower(3, 'u_a_hall', flat), False),
                                   ('the lobby of the second', tower(2, 'u_lobby', lobby), False),
                                   ('the ground lobby drawn again', tower(1, 'u_lobby', lobby), True)):
            with self.subTest(name):
                report = review(model, brief='عمارة شقق')
                self.assertIn(FALL, codes(report))
                self.assertIs('على شارع؟' in ' '.join(messages(report)), asked)
                self.assertFalse(self.kept(model, 'عمارة شقق'))
                self.assertIs(self.kept(model, 'عمارة شقق', edit=True), asked)
        # The first storey's own lobby with a way out of its own, or the hall of a flat there, is asked about.
        own = tower(1, 'u_lobby', lobby)
        rooms(own, 'up1')['u_lobby']['name'] = 'المدخل العلوي'
        for model, brief in ((own, 'عمارة شقق'), (tower(1, 'u_a_hall', flat), 'عمارة شقق'), (tower(1, 'u_a_hall', flat), 'عمارة شقق على أرض منحدرة')):
            self.assertIn('على شارع؟', ' '.join(messages(review(model, brief=brief))))
            self.assertTrue(self.kept(model, brief))

    def elsewhere(self, name, side, at, below='المدخل', levels=()):
        """The house whose room over the kitchen is an entrance with a door to the ``side``. The street door is the hall's,
        on the north, 6.5 m along it; this room begins 8 m along."""
        model = house()
        rooms(model, 'ground')['hall']['name'] = below
        own = rooms(model, 'upper')['bed2']
        own.update(role='entrance', name=name, windows=[], doors=own['doors'] + [dict(door(side, at, 1.2), id='up')])
        for level, given in zip(model['levels'], levels):
            level['name'] = given
        return model

    def test_only_the_same_name_in_the_same_place_is_the_street_storeys_entrance_drawn_again(self):
        """The last checkers, 26 December 2026: the entrance of the upper street was deleted without a word, slope in the brief
        or not, where it had the ground entrance's name or differed from it by the storey's word; then, drawn over the ground
        entrance, whatever he had asked for, and after a written edit that he had paid for. Only a new design loses it."""
        def held(model, brief='فيلا دورين'):
            report = review(model, brief=brief)
            self.assertTrue(self.kept(model, brief))
            return codes(report), 'على شارع؟' in ' '.join(messages(report)), STREET in codes(report, 'advisories')
        for name in ('المدخل', 'المَدخَل'):
            for at in (1.5, .8, 2.3):                       # the hall's own place, and 0.8 m along the wall from it
                with self.subTest('drawn again', name=name, at=at):
                    model = two_entrances(name=name)
                    rooms(model, 'upper')['land']['doors'][-1]['offset'] = at
                    for brief, told in (('فيلا دورين', False), ('فيلا دورين على أرض منحدرة', True), (self.STATED[0], True)):
                        asked, = review(model, brief=brief)['issues']
                        self.assertEqual((asked['code'], asked['answer']['no']['label']), (FALL, 'لا، احذف هذا الباب'))
                        self.assertIs(self.kept(model, brief), told)
                        self.assertTrue(self.kept(model, brief, edit=True))
                        self.assertTrue(self.kept(model, brief, hold=True), 'his own drawing')
        for name, below, side, at in (('المدخل', 'المدخل', 'E', 1), ('المدخل', 'المدخل', 'N', 1), ('المدخل الرئيسي', 'المدخل الرئيسي', 'E', 1),
                                      ('مدخل الدور الأول', 'مدخل الدور الأرضي', 'E', 1)):
            with self.subTest('another place', name=name, side=side):
                self.assertEqual(held(self.elsewhere(name, side, at, below)), ([FALL], True, False))
                for brief in ('فيلا دورين على أرض منحدرة', 'فيلا دورين على أرض منحدرة بين شارعين، ولكل دور مدخل من شارعه'):
                    self.assertEqual(held(self.elsewhere(name, side, at, below), brief), ([], False, True))
                streets = 'الدور السفلي (على الشارع الأمامي)', 'الدور العلوي (على الشارع الخلفي)'
                self.assertEqual(held(self.elsewhere(name, side, at, below, streets)), ([], False, True))
        for name in ('مدخل الدور الأول', 'مدخل', 'مدخل الشقة العلوية', 'المدخل العلوي', 'مدخل الشارع العلوي', 'المدخل الخلفي'):
            for rid in ('hall', 'land'):                    # and with the ground entrance's id, which decides nothing
                with self.subTest('another name', name=name, id=rid):
                    model = two_entrances(name=name)
                    rooms(model, 'ground')['hall']['name'] = 'مدخل الدور الأرضي'
                    rooms(model, 'upper')['land']['id'] = rid
                    self.assertEqual(held(model), ([FALL], True, False))

    def test_a_corridor_with_a_door_at_each_end_has_two(self):
        """The last checkers, 26 December 2026: they were read as one door written in two rooms. The question, its button and
        the version's note named one, and «لا» took both."""
        def both(role='corridor', name='الموزع'):
            model = house()
            upper = rooms(model, 'upper')
            upper['stair_u'].update(rect=[6.4, 0, 1.6, 9], doors=[])
            upper['land'].update(role=role, name=name, windows=[], rect=[5, 0, 1.4, 9], doors=[
                door('W', 2), door('E', 2), dict(door('N', .7, 1), id='end_N'), dict(door('S', .7, 1), id='end_S')])
            return model
        model = both()
        told = P.fall_findings(model, 'فيلا دورين')
        self.assertEqual([w for i in told for w in ('الشمالي', 'الجنوبي') if 'الجدار ' + w in i['message']], ['الشمالي', 'الجنوبي'])
        ends = 'باب «الموزع» في الجدار الشمالي، وباب «الموزع» في الجدار الجنوبي من الدور الأول'
        for i in told:
            self.assertEqual((i['answer']['no']['label'], i['answer']['no']['removes']), ('لا، احذف هذين البابين', 'حذف ' + ends))
        no, yes = copy.deepcopy(model), copy.deepcopy(model)
        P.take_street_answer(model, no, 'لا', 'فيلا دورين')
        self.assertEqual(no['meta']['assumptions'][-1], 'سجّلنا جوابك: تم حذف ' + ends + '، وكانا يفتحان على الفراغ.')
        P.take_street_answer(model, yes, 'نعم', 'فيلا دورين')
        self.assertTrue(yes['meta']['assumptions'][-1].endswith('، وعددنا بابيه الخارجيين مدخلين من الشارع.'), yes['meta']['assumptions'][-1])
        # A bedroom with two such doors is told of both, and the record of the free repair names both.
        bedroom = both('bedroom', 'غرفة نوم')
        self.assertEqual(len(P.fall_findings(bedroom, 'فيلا دورين')), 2)
        row, = [r for r in SH.heal(bedroom, [], 'فيلا دورين')[2] if r['step'] == 'fall_door']
        self.assertEqual(row['text'], 'أُزيل باب على الجدار الشمالي وباب على الجدار الجنوبي لـ«غرفة نوم» في الدور الأول.')

    def test_the_answer_names_the_doors_it_takes_and_no_other(self):
        """The last checkers, 26 December 2026: of two storeys drawn alike «لا» said it had removed the door of both."""
        for twin in (False, True):
            model = self.tall(1, 2)
            if twin:                            # one layout for both: the door goes from both, and both are named
                model['levels'][2]['template'] = 'u1'
            no = P.fall_findings(model, 'فيلا')[0]['answer']['no']
            storeys = 'الدور الأول والدور الثاني' if twin else 'الدور الأول'
            self.assertEqual(no['removes'], 'حذف باب «الموزع» في الجدار الشمالي من ' + storeys)
            after = copy.deepcopy(model)
            P.take_street_answer(model, after, 'لا', 'فيلا')
            self.assertEqual([d['id'] for t in ('u1', 'u2') for d in rooms(after, t)['land']['doors'] if 'up' in str(d.get('id'))], ['up2'])
            self.assertIn(' من ' + storeys + '، وكان', after['meta']['assumptions'][-1])

    def test_the_one_home_over_the_shops_keeps_its_entrance_from_the_upper_street(self):
        """The last checker, 26 December 2026: it was deleted as soon as the home's rooms carried a unit_id."""
        import acs_workspace_service as S
        for kind, own in (('commercial', 'home'), ('mixed_use', 'home'), ('villa', 'home'), ('apartments', 'home'), ('commercial', None)):
            model = two_entrances(name='مدخل السكن')
            model['meta']['type'] = kind
            for r in model['floors']['ground']['rooms']:
                if r['role'] in ('living', 'kitchen'):
                    r.update(role='shop', name='محل ' + r['name'], doors=r['doors'] + [door('N' if r['role'] == 'kitchen' else 'W', 1.2)], windows=[])
            for r in model['floors']['upper']['rooms']:
                if own and r['role'] != 'stairs':
                    r['unit_id'] = own
            for brief, asks in (('محلات وفوقها سكن المالك', [True]), ('عمارة على أرض منحدرة: محلات على الشارع السفلي وسكن من الشارع العلوي', [])):
                with self.subTest(kind=kind, unit=own, brief=brief):
                    report = review(model, brief=brief)
                    self.assertEqual([i.get('asks') for i in report['issues'] if i['code'] == FALL], asks)
                    self.assertTrue(self.kept(model, brief))
                    self.assertEqual([i for i in S.correctable(SimpleNamespace(model=model), report) if i['code'] == FALL], [])
        # Two lived-in homes, each entered from the common landing: a slope makes no entrance of the door of a flat's
        # hall, and he is asked about it.
        two = flats()
        hall = rooms(two, 'upper')['u_a_hall']
        hall.update(windows=[], doors=hall['doors'] + [dict(door('S', 1), id='up')])
        self.assertIn('على شارع؟', ' '.join(messages(review(two, brief='عمارة شقق على أرض منحدرة'))))

    def test_the_upper_hall_of_each_of_two_houses_is_a_house_entrance(self):
        model = pair()
        rooms(model, 'upper')['land'].update(role='entrance', name='المدخل العلوي', windows=[])
        rooms(model, 'upper')['land']['doors'].append(dict(door('N', 1.5, 1.2), id='up'))
        self.assertIn('على شارع؟', ' '.join(messages(review(model, brief='فيلتان متلاصقتان'))))
        self.assertTrue(self.kept(model, 'فيلتان متلاصقتان'))

    def test_the_question_is_never_bought_as_a_correction(self):
        """The independent checker, 26 December 2026: both paid paths sent it to the AI, which cannot know the land, paid for
        the answer and took the entrance away. It reaches the customer, with the entrance still drawn."""
        import acs_plan_bridge as B
        import acs_residential_generation as G
        import acs_understand as U
        import acs_workspace_service as S
        from acs_plan_review import PlanWorkspace
        brief = 'فيلا دورين'

        def drawn(entrance):
            model = two_entrances() if entrance else house()
            model['site'] = {'w': 24, 'd': 21}
            for floor in model['floors'].values():
                for r in floor['rooms']:
                    r.update(unit_id='villa', rect=[r['rect'][0] + 6, r['rect'][1] + 6, *r['rect'][2:]])
            return model

        def generated(entrance):
            model, asked = drawn(entrance), []
            source = {(t, r['id']): copy.deepcopy(r) for t, f in model['floors'].items() for r in f['rooms']}

            def provider(text, **_):
                context = json.loads(text)
                asked.append(context.get('findings_to_correct'))
                return json.dumps({'rooms': [{'id': i, **{k: source[context['target_template'], i].get(k) or [] for k in ('doors', 'windows', 'points')}}
                                             for i in context['requested_ids']]}, ensure_ascii=False)
            rules = P.resolve({'streets': ['N'], 'setbacks_m': dict.fromkeys('NSEW', 0), 'parking': {'placement': 'none'}}, brief,
                              [{'metric': 'site_width_m', 'expected': 24}, {'metric': 'site_depth_m', 'expected': 21}])
            with patch.object(U, 'call_llm', side_effect=provider):
                out = G.detail(model, brief, {'used': 0, 'limit': 12}, requirements=[], plot=rules, keep_unresolved=True)
            return out, asked
        plain, asked = generated(False)[1], generated(True)
        with self.subTest('the quick generator'):
            self.assertEqual((len(asked[1]), [a for a in asked[1] if a]), (len(plain), []))
            self.assertIn('up', [d.get('id') for d in rooms(asked[0], 'upper')['land']['doors']])
        with self.subTest('the designer'):
            ws = PlanWorkspace(B.existing_geometry_verifier)
            first = ws.propose(drawn(True), brief=brief, requirements=[], expected_head=None, note='تصميم')
            state = S.review_gate(ws, first, [], brief, 'تصميم', repair=True)
            bought = []
            out, report, left = S.correction_gate(ws, *state, [], brief, 'تصميم', lambda model, findings: bought.append(findings))
            self.assertEqual(bought, [])
            self.assertIn('up', [d.get('id') for d in rooms(out.model, 'upper')['land']['doors']])
            self.assertIn('على شارع؟', next(i['message'] for i in left if i['code'] == FALL))


def pair(units=('A', 'B'), gap=0):
    """Two houses of two storeys with a party wall between them (or ``gap`` metres), each with its street door
    and its own stair; the second is the first one mirrored."""
    model = house()
    model['site']['w'] = 40
    for template, floor in model['floors'].items():
        for r in floor['rooms']:
            if r['rect'][0] == 8:                   # what faces the other house takes its light from the front or the back
                r['windows'] = [window('N', 1.2, .8) if r['rect'][1] == 0 else window('S', 2, .6)]
        other = copy.deepcopy(floor['rooms'])
        for r in other:
            x, _, w, _ = r['rect']
            r['rect'][0] = 24 + gap - x - w
            for o in r['doors'] + r['windows']:
                o.update({'edge': {'E': 'W', 'W': 'E'}[o['edge']]} if o['edge'] in 'EW' else {'offset': round(w - o['offset'], 2)})
            r.update(id='b_' + r['id'], name=r['name'] + ' ب', **({'core_id': 's2'} if r.get('core_id') else {}))
        for own, unit in ((floor['rooms'], units[0]), (other, units[1])):
            for r in own:
                if unit:
                    r['unit_id'] = unit
        floor['rooms'] += other
    return model


def beside(*own, unit=None):
    """The house with ``own`` rooms added on its street storey; every room carries ``unit``."""
    model = house()
    model['floors']['ground']['rooms'] += own
    for floor in model['floors'].values():
        for r in floor['rooms']:
            if unit:
                r['unit_id'] = unit
    return model


class EachHomeByItsOwnWay(unittest.TestCase):
    """The last look, 26 December 2026: a unit_id is a label. Two villas side by side were refused upstairs for
    want of a corridor between flats, and a villa's detached kitchen because its rooms carried the villa's id."""

    def test_two_houses_side_by_side_are_two_homes(self):
        for brief in ('فيلتان متلاصقتان كل واحدة دورين', 'دوبلكس', 'تاون هاوس عدد 2', 'أربع شقق دوبلكس'):
            for units, gap in ((('A', 'B'), 0), (('A', 'B'), 3), (('A', None), 3)):
                with self.subTest(brief=brief, units=units, gap=gap):
                    self.assertEqual(codes(review(pair(units, gap), brief=brief)), [])

    def test_a_second_house_with_no_street_door_is_refused(self):
        for units in (('A', 'B'), (None, None)):
            with self.subTest(units=units):
                model = pair(units, 3)
                own = rooms(model, 'ground')['b_hall']
                own['doors'] = [d for d in own['doors'] if d['edge'] != 'N']
                report = review(model, brief='فيلتان')
                self.assertFalse(report['can_approve'])
                self.assertIn(['ground', 'b_living'], [i.get('room_ref') for i in report['issues']])
                self.assertNotIn('شقة', ' '.join(messages(report)), 'nobody drew flats or a corridor between them')

    def test_a_second_house_is_climbed_to_by_its_own_stair_only(self):
        def refused(model):
            report = review(model, brief='فيلتان متلاصقتان')
            return [i['message'] for i in report['issues'] if i.get('room_ref') == ['upper', 'b_bed1']]
        self.assertEqual(refused(pair()), [])
        none = pair()
        for template, rid in (('ground', 'b_stair_g'), ('upper', 'b_stair_u')):
            rows = none['floors'][template]['rooms']
            rows.remove(rooms(none, template)[rid])
            for hall in rows:
                if hall['id'] in ('b_hall', 'b_land'):
                    hall['doors'] = [d for d in hall['doors'] if d['edge'] != 'S']
        borrowed = pair()                                       # the stair under it is the first house's
        rooms(borrowed, 'ground')['b_stair_g']['unit_id'] = 'A'
        for model in (none, borrowed):
            text, = refused(model)
            for words in ('لا طريق من الدرج إلى هذا المسكن في هذا الدور', 'فوق درجه في الدور الأسفل'):
                self.assertIn(words, text)

    def test_what_stands_beside_the_house_is_entered_by_its_own_door(self):
        out = lambda role, name, width=1.0, **more: room('zz', role, [16, 2, 4, 4], door('W', 2, width), name=name,
                                                          windows=[window('E', 2, 1.2)], **more)
        for role, name, width in (('storage', 'مستودع خارجي', 1.0), ('garage', 'كراج', 2.6), ('laundry', 'غرفة غسيل', 1.0),
                                  ('kitchen', 'مطبخ خارجي', 1.0), ('gym', 'نادٍ رياضي', 1.0), ('driver_room', 'غرفة السائق', 1.0)):
            for unit in (None, 'villa'):
                with self.subTest(role=role, unit=unit):
                    self.assertEqual(codes(review(beside(out(role, name, width), unit=unit), brief='فيلا دورين')), [])
            with self.subTest(role=role, unit='its own'):
                self.assertEqual(codes(review(beside(out(role, name, width, unit_id='zz')), brief='فيلا دورين')), [])
            with self.subTest(role=role, door='none'):
                model = beside(out(role, name, width), unit='villa')
                rooms(model, 'ground')['zz']['doors'] = []
                self.assertFalse(review(model, brief='فيلا دورين')['can_approve'])

    def test_an_annex_is_entered_by_its_living_room(self):
        def annex(unit):
            return [room('an_l', 'living', [16, 1, 4, 5], door('N', 2), door('S', 2), door('E', 1, .9), name='صالة الملحق',
                         windows=[window('W', 2.5)], unit_id=unit),
                    room('an_b', 'bathroom', [20, 1, 3, 2.5], door('W', 1, .9), name='حمام الملحق', windows=[window('E', 1, .6)], unit_id=unit),
                    room('an_r', 'bedroom', [16, 6, 7, 4], door('N', 2), name='غرفة نوم الملحق', windows=[window('S', 3)], unit_id=unit)]
        for unit in (None, 'annex'):
            with self.subTest(unit=unit):
                self.assertEqual(codes(review(beside(*annex(unit)), brief='فيلا دورين وملحق أرضي')), [])
        whole = beside(*annex(None), unit='villa')
        self.assertEqual(codes(review(whole, brief='فيلا دورين وملحق أرضي')), [])
        # Its bedroom's outside door is no way through to its living room.
        lone = beside(*annex('annex'))
        own = rooms(lone, 'ground')
        own['an_l']['doors'] = [d for d in own['an_l']['doors'] if d['edge'] != 'N']
        own['an_r']['doors'].append(door('E', 2))
        self.assertFalse(review(lone, brief='فيلا دورين وملحق أرضي')['can_approve'])

    def test_a_flat_of_the_street_storey_may_have_a_street_door_alone(self):
        model = flats()
        own, lobby = rooms(model, 'ground')['g_a_hall'], rooms(model, 'ground')['g_lobby']
        own['doors'] = [d for d in own['doors'] if not (d['edge'] == 'E' and d['offset'] == 7)] + [door('S', 1)]
        lobby['doors'] = [d for d in lobby['doors'] if d['edge'] != 'W']
        self.assertEqual(codes(review(model, brief='عمارة')), [])
        upstairs = flats()
        own, lobby = rooms(upstairs, 'upper')['u_a_hall'], rooms(upstairs, 'upper')['u_lobby']
        own['doors'] = [d for d in own['doors'] if not (d['edge'] == 'E' and d['offset'] == 7)]
        lobby['doors'] = [d for d in lobby['doors'] if d['edge'] != 'W']
        self.assertFalse(review(upstairs, brief='عمارة')['can_approve'])

    def test_a_kitchen_entered_only_from_the_yard_is_told_and_never_refused(self):
        model = house()
        own = rooms(model, 'ground')
        own['kitchen']['doors'] = [d for d in own['kitchen']['doors'] if d['edge'] != 'W'] + [door('N', 3)]
        own['hall']['doors'] = [d for d in own['hall']['doors'] if d['edge'] != 'E']
        report = review(model, brief='فيلا دورين')
        self.assertEqual(codes(report), [])
        told, = [i for i in report['advisories'] if i.get('room_ref') == ['ground', 'kitchen']]
        for words in ('«المطبخ»', 'الدور الأرضي', 'إلا من خارج البيت', '«المدخل»', 'إن لم تقصد ذلك'):
            self.assertIn(words, told['message'])
        self.assertEqual([i for i in review(house(), brief='فيلا دورين')['advisories'] if 'خارج البيت' in i['message']], [])
        apart = beside(room('zz', 'kitchen', [16, 2, 4, 4], door('W', 2), name='مطبخ خارجي', windows=[window('E', 2)]))
        self.assertEqual([i for i in review(apart, brief='فيلا دورين')['advisories'] if 'خارج البيت' in i['message']], [])


def shared_home(kind, *own):
    """One storey where people who are no family live: a corridor, four bedrooms and their shared washroom."""
    beds = [room('w%d' % i, 'bedroom', [6 + 5 * i, 0, 5, 6], door('S', 2.5, 1.1), name='غرفة نزلاء %d' % (i + 1),
                 windows=[window('N', 2.5)]) for i in range(4)]
    return building([(0, 'g', [
        room('lob', 'lobby', [0, 6, 6, 2], door('W', 1, 1.6), door('E', 1, 1.6), name='الاستقبال'),
        room('cor', 'corridor', [6, 6, 20, 2], door('W', 1, 1.6), door('E', 1, 1.2), *[door('N', 2.5 + 5 * i, 1.1) for i in range(4)],
             *[door('S', 2.5 + 5 * i, 1.1) for i in range(3)], name='الممر'),
        *beds,
        room('wash', 'bathroom', [6, 8, 5, 6], door('N', 2.5, 1.1), name='دورات مياه', windows=[window('S', 2.5, .6)]),
        room('din', 'dining', [11, 8, 5, 6], door('N', 2.5, 1.1), name='صالة الطعام', windows=[window('S', 2.5)]),
        room('kit', 'kitchen', [16, 8, 5, 6], door('N', 2.5, 1.1), name='المطبخ', windows=[window('S', 2.5)]),
        *own])], kind=kind, site=(42, 20))


class WhoLivesInIt(unittest.TestCase):
    """26 December 2026. Three lists of words that told a family's house from a shared one by its type were each broken by an
    independent checker: a students' house was refused as a villa, a villa with a guest wing for its one stair. Only a type
    that is one plain word for a house says so now; any other is read by its rooms and its brief, as before those lists."""

    PLAIN = ('villa', 'Villa', ' house ', 'townhouse', 'duplex', 'فيلا', 'فيلة', 'فيله', 'فله', 'فلة', 'بيت', 'منزل', 'قصر', 'دوبلكس')
    SHARED = ('nursing_home', 'nurses_home', 'care home', 'guest_house', 'boarding_house', 'staff_house', 'youth_house', 'club_house',
              'community_house', 'villa hotel', 'بيت طلبة', 'بيت الحجاج', 'بيت ضيافة', 'بيت شباب', 'منزل للمسنين', 'قصر الضيافة',
              'قصر أفراح', 'فيلا ضيافة', 'فيلا فندقية', 'dormitory', 'labor_housing')
    PHRASES = ('فيلا سكنية فاخرة', 'فيلا مجلس ضيوف', 'فيلا وملحق ضيافة', 'villa with staff quarters', 'courtyard house', 'بيت العائلة')

    def marked(self, model, unit='home'):
        for floor in model['floors'].values():
            for r in floor['rooms']:
                r['unit_id'] = unit
        return model

    def test_only_a_plain_word_for_one_house_says_who_lives_in_it(self):
        for names, one in ((self.PLAIN, True), (self.SHARED + self.PHRASES + ('', None, 'سكني', 'residential', 'office'), False)):
            for kind in names:
                with self.subTest(kind=kind):
                    self.assertEqual(A.dwelling_kind(building([(0, 'g', [])], kind=kind), 'مخطط') == A.SINGLE_DWELLING, one)
        for stated, one in (('فيلا', True), ('بيت طلبة', False), ('guest_house', False)):     # the word its designer wrote
            with self.subTest(stated=stated):
                model = house()
                model['meta']['type_stated'] = stated
                self.assertEqual(A.dwelling_kind(model, 'مخطط') == A.SINGLE_DWELLING, one)

    def test_a_home_typed_a_villa_is_one_house_where_the_brief_does_not_say_it(self):
        """A balcony without the home's unit_id, or two storeys drawn alike, made it a building of flats."""
        def balcony():
            model = self.marked(house())
            rooms(model, 'upper')['bed2']['doors'].append(door('E', 3.4, .9))
            model['floors']['upper']['rooms'].append(room('bal', 'balcony', [12, 2, 2, 2], door('W', 1.4, .9), name='شرفة', walls='none'))
            return model

        def alike():
            model = self.marked(house())
            model['levels'].append(dict(model['levels'][1], id='L2', index=2, elevation=6.4, name='الدور الثاني'))
            return model
        for plan in (balcony, alike):
            for brief in ('سكن خاص', 'أرض 20 في 25، مجلس وصالة ومطبخ وأربع غرف نوم'):
                with self.subTest(plan=plan.__name__, brief=brief):
                    self.assertEqual(codes(review(plan(), brief=brief)), [])
        self.assertEqual(A.dwelling_kind(balcony(), 'عمارة شقق'), A.APARTMENTS, 'the brief comes first')

    def test_no_type_refuses_a_plan_that_its_rooms_and_its_brief_let_pass(self):
        """What only the type says is advice: a dormitory whose designer wrote «villa», an upper room named for two."""
        two = house()
        rooms(two, 'upper')['bed1']['name'] = 'غرف نوم'
        by_the_living_room = self.marked(house())       # the entrance hall has no street door, the living room has
        hall, living = (rooms(by_the_living_room, 'ground')[rid] for rid in ('hall', 'living'))
        hall['doors'] = [d for d in hall['doors'] if d['edge'] != 'N']
        living['doors'].append(door('N', 1.5, 1.1))
        rooms(by_the_living_room, 'upper')['stair_u'].pop('unit_id')
        for model, brief, advice in ((shared_home(''), 'نزل 4 غرف مع دورات مياه مشتركة', True), (two, 'مبنى سكني', True),
                                     (by_the_living_room, 'سكن خاص', False)):
            for kind in self.PLAIN:
                with self.subTest(brief=brief, kind=kind):
                    model['meta']['type'] = kind
                    report = review(model, brief=brief)
                    self.assertEqual((codes(report), report['can_approve']), ([], True))
                    self.assertIs('VILLA_AGGREGATE_ROOM' in codes(report, 'advisories'), advice)
        self.assertIn('VILLA_AGGREGATE_ROOM', codes(review(two, brief='فيلا دورين')))

    def test_a_house_of_four_storeys_keeps_its_one_stair_whatever_its_type_says_beside_the_word(self):
        """The last two checkers, 26 December 2026: «فيلا بمصعد», «فيلا مجلس ضيوف» and "courtyard house" were refused for a second
        stair. The exits read the type by their own words, as before this repair."""
        def tall(kind):
            model = AnEntranceOnEachStreet().tall()
            model['meta']['type'] = kind
            return model
        for kind in ('villa', 'فيلا', 'بيت', 'منزل', 'دوبلكس', 'فيلا مجلس ضيوف', 'فيلا بملحق ضيوف', 'فيلا وملحق ضيافة', 'فيلا بغرفة عمال',
                     'villa with staff quarters', 'villa staff annex', 'فيلا بمصعد', 'بيت العائلة', 'courtyard house', 'villa with lift'):
            with self.subTest(kind=kind):
                self.assertNotIn('EXIT_COUNT', codes(review(tall(kind), brief='فيلا أربعة أدوار')))
        for kind in ('apartments', 'residential', 'سكني'):
            with self.subTest(kind=kind):
                self.assertIn('EXIT_COUNT', codes(review(tall(kind), brief='فيلا أربعة أدوار')))

    def test_two_homes_one_over_the_other_are_two_whatever_the_type_says(self):
        """The independent checker, 26 December 2026: two families' homes, the upper one reached only through the lower, were
        approved as one house for the word «villa» in the type."""
        def stacked():
            model = house()
            for template, unit in (('ground', 'home_1'), ('upper', 'home_2')):
                for r in rooms(model, template).values():
                    r['unit_id'] = unit
            return model
        for brief in ('فيلتين فوق بعض', 'فيلتين مستقلتين، واحدة في الدور الأرضي وواحدة في الدور الأول', 'مبنى من دورين، دورين مستقلين كل دور لعائلة',
                      'دور أرضي للوالد ودور أول للولد، كل واحد بمدخل مستقل', 'مبنى سكني لأخوين، كل أخ له دور كامل مستقل', 'مخطط'):
            with self.subTest(brief=brief):
                report = review(stacked(), brief=brief)
                self.assertEqual(A.dwelling_kind(stacked(), brief), A.APARTMENTS)
                self.assertFalse(report['can_approve'])
                self.assertIn('RESIDENTIAL_ACCESS_DISCONNECTED', codes(report))
        self.assertEqual(A.dwelling_kind(stacked(), 'بيت من دورين'), A.SINGLE_DWELLING)
        self.assertEqual(codes(review(stacked(), brief='بيت من دورين')), [])

    def test_a_place_people_share_is_not_refused_as_a_villa(self):
        for kind, brief in ((kind, brief) for kind in self.SHARED for brief in ('نزل 4 غرف مع دورات مياه مشتركة', 'مبنى دور واحد')):
            with self.subTest(kind=kind):
                report = review(shared_home(kind), brief=brief)
                self.assertEqual((codes(report), report['can_approve']), ([], True))
        self.assertIn('VILLA_AGGREGATE_ROOM', codes(review(shared_home('villa'), brief='فيلا دور واحد')))

    def test_the_keepers_flat_makes_no_house_of_the_building_around_it(self):
        flat = [room('k_liv', 'living', [31, 0, 5, 6], door('E', 2), door('S', 2.5, .9), name='صالة المشرف', windows=[window('N', 2.5)]),
                room('k_bed', 'bedroom', [31, 6, 5, 4], door('N', 2.5, .9), door('S', 2.5, .9), name='غرفة نوم المشرف', windows=[window('E', 2)]),
                room('k_wc', 'bathroom', [31, 10, 5, 2.5], door('N', 2.5, .9), name='حمام المشرف', windows=[window('E', 1, .6)])]
        for r in flat:
            r['unit_id'] = 'keeper'
        for kind, brief in (('labor_housing', 'سكن عمال 4 غرف'), ('guest_house', 'نزل 4 غرف'), ('club_house', 'نادي'), ('', 'سكن عمال')):
            with self.subTest(kind=kind):
                model = shared_home(kind, *copy.deepcopy(flat))
                self.assertEqual(A.dwelling_kind(model, brief), A.APARTMENTS)
                self.assertEqual(codes(review(model, brief=brief)), [])


class DoorsOntoAFall(unittest.TestCase):
    """An upper storey's door that opens onto no floor stops the plan, whatever carries it."""

    def upstairs(self, **more):
        """The house with a second door in the bedroom's outside wall, three metres up."""
        model = house()
        rooms(model, 'upper')['bed2']['doors'].append(dict(door('E', 2), id='fall', **more))
        return model

    def test_it_is_stopped_and_the_note_says_what_to_do(self):
        report = review(self.upstairs())
        self.assertFalse(report['can_approve'])
        found = [i for i in report['issues'] if i['code'] == FALL]
        self.assertEqual([i['room_ref'] for i in found], [['upper', 'bed2']])
        for words in ('الدور الأول', 'الشرقي', 'الفراغ', 'احذف', 'انقله'):
            self.assertIn(words, found[0]['message'])

    def test_every_building_type_is_asked_with_plot_rules_or_without(self):
        for kind in ('villa', 'office', 'clinic', 'retail', 'apartments', 'warehouse'):
            model = self.upstairs()
            model['meta']['type'] = kind
            with self.subTest(kind=kind):
                self.assertEqual(codes(review(model)).count(FALL), 1)
        model = self.upstairs()
        land = [{'id': m, 'metric': m, 'expected': v, 'source': 'explicit', 'confirmed': True}
                for m, v in (('site_width_m', 24), ('site_depth_m', 16))]
        rules = P.resolve({'streets': ['N'], 'parking': {'placement': 'none'}}, 'فيلا', land)
        P.stamp(model, rules)
        self.assertTrue(P.usable(rules))
        self.assertEqual(codes(review(model)).count(FALL), 1)

    def test_a_plan_read_from_a_file_is_asked_too(self):
        model = self.upstairs()
        model['meta']['acs_plan_source'] = {'mode': 'preserve'}
        self.assertEqual(codes(review(model)).count(FALL), 1)

    def test_the_free_repair_takes_the_door_away(self):
        model = self.upstairs()
        healed, notes, rows, _ = SH.heal(model, [], 'فيلا')
        self.assertEqual(codes(review(healed)), [])
        self.assertEqual([d.get('id') for d in rooms(healed, 'upper')['bed2']['doors']], [None, None])
        self.assertEqual(len([n for n in notes if 'غرفة نوم 2' in n]), 1)
        self.assertEqual([r['step'] for r in rows], ['fall_door'])
        self.assertEqual(len(rooms(model, 'upper')['bed2']['doors']), 3, 'the plan given is not changed')

    def test_a_locked_room_keeps_its_door(self):
        healed, notes, _, _ = SH.heal(self.upstairs(), [], 'فيلا', locked=(('upper', 'bed2'),))
        self.assertEqual([n for n in notes if 'الفراغ' in n], [])
        self.assertIn(FALL, codes(review(healed)))

    def test_one_layout_for_the_ground_and_the_storey_above_keeps_its_entrance_below(self):
        both = [r for r in house()['floors']['ground']['rooms']]
        model = building([(0, 'home', both), (1, 'home', None)], kind='villa')
        self.assertEqual(codes(review(model)).count(FALL), 1)
        healed, notes, rows, _ = SH.heal(model, [], 'فيلا')
        self.assertNotIn(FALL, codes(review(healed)))
        ground, above = (healed['floors'][lv['template']]['rooms'] for lv in healed['levels'])
        self.assertIn('N', [d['edge'] for d in ground[0]['doors']])
        self.assertNotIn('N', [d['edge'] for d in above[0]['doors']])
        self.assertEqual(ground, model['floors']['home']['rooms'])
        self.assertEqual([r['room'] for r in rows if r['step'] == 'fall_door'], ['المدخل'])
        self.assertIn('الدور الأول', next(r['text'] for r in rows if r['step'] == 'fall_door'))

    def test_storeys_drawn_alike_lose_it_together(self):
        model = self.upstairs()
        model['floors']['upper2'] = copy.deepcopy(model['floors']['upper'])
        model['levels'].append({'id': 'L2', 'index': 2, 'template': 'upper2', 'elevation': 6.4, 'height': 3.2, 'name': 'دور'})
        healed, notes, _, _ = SH.heal(model, [], 'فيلا')
        self.assertNotIn(FALL, codes(review(healed)))
        self.assertEqual(len([n for n in notes if 'الفراغ' in n]), 1)

    def beside(self, below=None, above=None, *, width=1.0, offset=2.0, on='bed2', **written):
        """The house with something at its east side on the ground (``below``) or upstairs (``above``),
        and a door upstairs in the bedroom's east wall, or in the space above when ``on`` names it."""
        model = house()
        if below:
            model['floors']['ground']['rooms'].append(room('low', *below, name='الملحق', **written))
        if above:
            model['floors']['upper']['rooms'].append(room('out', *above, name='المنور'))
        rooms(model, 'upper')[on]['doors'].append(dict(door('E' if on == 'bed2' else 'W', offset, width), id='fall'))
        return model

    def test_only_a_covered_room_of_the_storey_below_is_a_roof_under_the_door(self):
        for role in ('garden', 'yard', 'courtyard', 'light_well', 'pool', 'patio', 'terrace', 'deck'):
            for walls in (None, 'none'):
                with self.subTest(role=role, walls=walls):
                    self.assertEqual(codes(review(self.beside((role, [12, 0, 4, 9]), walls=walls))).count(FALL), 1)
        for role in ('parking', 'driveway'):
            self.assertIn(FALL, codes(review(self.beside((role, [12, 0, 6, 9]), walls='none'))), role)
        for role, more in (('storage', {}), ('garage', {}), ('parking', {}), ('porch', {'walls': 'none'})):
            self.assertNotIn(FALL, codes(review(self.beside((role, [12, 0, 6, 9]), **more))), role)

    def test_a_room_two_storeys_high_has_no_roof_at_the_first_floor(self):
        self.assertIn(FALL, codes(review(self.beside(('living', [12, 0, 6, 9]), wall_h=6.2))))
        self.assertNotIn(FALL, codes(review(self.beside(('living', [12, 0, 6, 9]), wall_h=3.2))))

    def test_a_building_default_a_little_over_its_storeys_takes_no_terrace_away(self):
        """The independent checker, 26 December 2026: with one wall height for the whole building over the
        storey height, a terrace on the ground floor's roof was a fall, and the free repair took its door."""
        def tall(walls, **written):
            model = self.beside(('living', [12, 0, 6, 9]), **written)
            storey = model['levels'][1]['elevation'] - model['levels'][0]['elevation']
            return dict(model, wall_h=round(storey + walls, 2)), storey
        for walls in (-.2, .2, .4, .8, 1.2):
            with self.subTest(walls=walls):
                model, _ = tall(walls)
                self.assertNotIn(FALL, codes(review(model)))
                healed, notes, _, _ = SH.heal(model, [], 'فيلا')
                self.assertIn('fall', [d.get('id') for d in rooms(healed, 'upper')['bed2']['doors']], notes)
        # A room's own height says so, whatever the building's, and so does the building's of a hall.
        self.assertIn(FALL, codes(review(tall(-.2, wall_h=3.9)[0])))
        self.assertNotIn(FALL, codes(review(tall(5, wall_h=3.0)[0])))
        self.assertIn(FALL, codes(review(tall(5)[0])))
        # A room mostly under the storey itself has that storey's floor over it: the rest of its roof is a terrace.
        for deep, told in ((12, False), (20, True)):
            model = dict(house(), wall_h=8.2)
            rooms(model, 'ground')['living']['rect'] = [0, 0, 5, deep]
            rooms(model, 'upper')['bed1']['doors'].append(door('S', 2.5))
            self.assertEqual([i['code'] for i in P.fall_findings(model)], [FALL] if told else [], deep)

    def test_a_court_upstairs_stands_on_the_roof_below_it(self):
        """The same check: a court drawn upstairs over a room was «a space with no floor», and the bedroom's
        door onto it was removed. Over an open court, or over nothing, it has none."""
        for role in ('courtyard', 'light_well'):
            for on in ('bed2', 'out'):
                with self.subTest(role=role, on=on):
                    model = self.beside(('living', [12, 0, 4, 9]), (role, [12, 0, 4, 4]), on=on)
                    self.assertNotIn(FALL, codes(review(model)))
                    healed, notes, _, _ = SH.heal(model, [], 'فيلا')
                    self.assertIn('fall', [d.get('id') for d in rooms(healed, 'upper')['bed2' if on == 'bed2' else 'out']['doors']], notes)
                    for below in ('courtyard', 'garden'):
                        self.assertIn(FALL, codes(review(self.beside((below, [12, 0, 4, 9]), (role, [12, 0, 4, 4]), on=on))), below)
                    self.assertIn(FALL, codes(review(self.beside(None, (role, [12, 0, 4, 4]), on=on))))
                    # Half over the roof is a fall at the other half.
                    self.assertIn(FALL, codes(review(self.beside(('living', [12, 0, 4, 2]), (role, [12, 0, 4, 4]), on=on))))

    def test_the_roof_below_has_to_hold_whoever_steps_out_across_the_whole_door(self):
        for deep, told in ((0.3, True), (0.5, True), (0.6, False), (3, False)):
            with self.subTest(deep=deep):
                report = review(self.beside(('storage', [12, 0, deep, 9])))
                self.assertEqual(FALL in codes(report), told)
        # Two rooms with their wall between them are one roof; half a door over it is not.
        model = self.beside(('storage', [12, 0, 3, 2]))
        self.assertIn(FALL, codes(review(model)))
        model['floors']['ground']['rooms'].append(room('low2', 'storage', [12, 2, 3, 3], name='مخزن'))
        self.assertNotIn(FALL, codes(review(model)))

    def test_a_space_upstairs_with_no_floor_is_a_fall_whichever_room_the_door_is_written_in(self):
        for role in ('light_well', 'courtyard', 'void', 'atrium', 'open_to_below', 'double_height'):
            for on in ('bed2', 'out'):
                with self.subTest(role=role, on=on):
                    below = 'courtyard' if court({'role': role}) else 'living'
                    model = self.beside((below, [12, 0, 4, 9]), (role, [12, 0, 4, 4]), on=on)
                    found = [i for i in review(model)['issues'] if i['code'] == FALL]
                    self.assertEqual([i['room_ref'] for i in found], [['upper', 'bed2']])
                    for words in ('الدور الأول', 'الشرقي', '«المنور»', 'احذف'):
                        self.assertIn(words, found[0]['message'])
                    healed, notes, _, _ = SH.heal(model, [], 'فيلا')
                    self.assertNotIn(FALL, codes(review(healed)))
                    self.assertEqual(len([n for n in notes if 'غرفة نوم 2' in n]), 1, notes)
        # Written in both rooms it is one door, told once.
        model = self.beside(None, ('light_well', [12, 0, 4, 4]))
        rooms(model, 'upper')['out']['doors'] = [dict(door('W', 2), id='twin')]
        self.assertEqual(codes(review(model)).count(FALL), 1)
        # So nobody is asked to open a door into it.
        for role in ('atrium', 'open_to_below', 'double_height'):
            model = self.beside(('living', [12, 0, 4, 9]), (role, [12, 0, 4, 4]))
            rooms(model, 'upper')['bed2']['doors'].pop()
            report = review(model)
            self.assertFalse([i['message'] for i in report['issues'] if 'upper/out' in i['message']], role)
        # With a floor to stand on it is none.
        for role in ('balcony', 'terrace', 'storage', 'roof_garden'):
            self.assertNotIn(FALL, codes(review(self.beside(None, (role, [12, 0, 4, 4])))), role)

    def test_a_pipe_shaft_takes_a_hatch_and_a_service_door_but_no_bedroom_door(self):
        for role in ('shaft', 'duct', 'pipe_shaft', 'riser'):
            with self.subTest(role=role):
                self.assertEqual(codes(review(self.beside(None, (role, [12, 0, 1, 4])))).count(FALL), 1)
                self.assertNotIn(FALL, codes(review(self.beside(None, (role, [12, 0, 1, 4]), width=0.6))))
                for other in ('corridor', 'bathroom', 'mechanical'):
                    model = self.beside(None, (role, [12, 0, 1, 4]))
                    rooms(model, 'upper')['bed2'].update(role=other, name='الممر')
                    self.assertNotIn(FALL, codes(review(model)), other)

    def test_the_outline_wall_of_an_open_hall_upstairs_is_held_to_it_too(self):
        model = self.beside()
        rooms(model, 'upper')['bed2'].update(role='living', name='صالة علوية', walls='none')
        self.assertEqual(codes(review(model)).count(FALL), 1)
        rooms(model, 'upper')['bed2'].update(role='terrace', name='تراس علوي')
        self.assertNotIn(FALL, codes(review(model)))

    def test_a_slit_before_the_balcony_is_told_on_an_upper_storey(self):
        for on in ('bed2', 'out'):
            for gap, code in ((0.05, None), (0.08, None), (0.099, None), (0.1, GAP), (0.2, GAP), (0.45, GAP),
                              (0.5, FALL), (0.7, FALL)):
                with self.subTest(gap=gap, on=on):
                    report = review(self.beside(None, ('balcony', [12 + gap, 0, 2, 4]), on=on))
                    self.assertEqual([c for c in codes(report) if c in (GAP, FALL)], [code] if code else [])
        # Over the roof of the storey below, or on the ground, he steps across it.
        self.assertNotIn(GAP, codes(review(self.beside(('storage', [12, 0, 4, 9]), ('balcony', [12.2, 0, 2, 4])))))
        model = house()
        model['floors']['ground']['rooms'].append(room('out', 'terrace', [12.2, 0, 3, 4], name='التراس', walls='none'))
        rooms(model, 'ground')['kitchen']['doors'].append(dict(door('E', 2), id='yard'))
        self.assertNotIn(GAP, codes(review(model)))

    def test_a_room_with_no_other_door_keeps_it_and_stays_stopped(self):
        """Without it nobody reaches the room, so what to do is his decision."""
        model = self.upstairs()
        for r in model['floors']['upper']['rooms']:
            if r['id'] == 'bed2':
                r['doors'] = [d for d in r['doors'] if d.get('id') == 'fall']
            elif r['id'] in ('land', 'bath_u'):
                r['doors'] = [d for d in r['doors'] if d['edge'] != ('E' if r['id'] == 'land' else 'N')]
        healed, notes, _, _ = SH.heal(model, [], 'فيلا')
        self.assertIn(FALL, codes(review(model)))
        self.assertIn(FALL, codes(review(healed)))

    def test_a_door_onto_the_roof_below_is_a_terrace_and_told_as_one(self):
        model = self.beside(('storage', [12, 0, 4, 9]))
        report = review(model)
        self.assertNotIn(FALL, codes(report))
        self.assertEqual([row[4] for row in P.upper_doors(model)], [[1]])
        advisory = []
        P._upper_notes(model, advisory)
        self.assertEqual([i['code'] for i in advisory], ['PLOT_UPPER_TERRACE_DOOR'])
        self.assertIn('حاجز', advisory[0]['message'])

    def test_a_roof_two_storeys_down_does_not_hold_it(self):
        model = self.upstairs()
        model['floors']['ground']['rooms'].append(room('low', 'storage', [12, 0, 4, 9], name='الملحق'))
        self.assertNotIn(FALL, codes(review(model)))
        third = copy.deepcopy(model['floors']['upper'])
        model['floors']['third'] = third
        rooms(model, 'upper')['bed2']['doors'].pop()
        model['levels'].append({'id': 'L2', 'index': 2, 'template': 'third', 'elevation': 6.4, 'height': 3.2, 'name': 'دور'})
        self.assertEqual([i['room_ref'] for i in P.fall_findings(model)], [['third', 'bed2']])

    def test_the_street_door_over_a_basement_is_no_upper_door(self):
        self.assertEqual(P.fall_findings(with_basement(house())), [])
        self.assertNotIn(FALL, codes(review(with_basement(house()))))

    def test_a_long_storey_is_corrected_in_a_few_looks(self):
        """A hotel's save read the whole plan again after every door, and took minutes for 150 of
        them. The doors of a storey go together; one a room needs is found by halves and stays."""
        def plan(shared):
            wing = [room('r%d' % n, 'guest_room', [4 * n, 0, 4, 5], door('N', 2), door('S', 2)) for n in range(32)]
            wing[21]['doors'].pop()
            hall = room('hall', 'corridor', [0, 5, 128, 2])
            template = 'typical' if shared else 'upper'
            storeys = [(0, 'typical' if shared else 'ground', wing + [hall] if shared else [room('shop', 'shop', [0, 0, 128, 7], door('S', 9))]),
                       (1, template, None if shared else wing + [hall])]
            return building(storeys, 'hotel', (140, 20))
        for shared in (False, True):
            with self.subTest(shared=shared):
                model, looks = plan(shared), []
                def others():
                    looks.append(1)
                    return {'%s بلا باب' % r['id'] for f in model['floors'].values() for r in f['rooms']
                            if r['id'] != 'hall' and not r['doors']}
                gone = P.drop_fall_doors(model, others)
                self.assertEqual(sorted(r['id'] for _, r, *_ in gone), sorted('r%d' % n for n in range(32) if n != 21))
                self.assertLessEqual(len(looks), 16)
                above = rooms(model, model['levels'][1]['template'])
                self.assertEqual({rid: [d['edge'] for d in r['doors']] for rid, r in above.items() if r['doors'][:1] and r['doors'][0]['edge'] == 'N'},
                                 {'r21': ['N']})
                street = rooms(model, model['levels'][0]['template'])
                self.assertEqual(len(street['r3']['doors']) if shared else 2, 2, 'the street storey keeps its doors')

    def test_storeys_without_numbers_do_not_hold_the_free_repairs_for_ever(self):
        """26 Dec 2026: one door over a fall in a plan whose storeys carry no number was removed from a
        copy no storey used, and found again without end: a server thread would never have come back."""
        model = building([(0, 'ground', [room('shop', 'shop', [0, 0, 8, 7], door('S', 4))]),
                          (1, 'upper', [room('store', 'office', [0, 0, 8, 7], door('N', 4))])], 'office', (30, 30))
        for level in model['levels']:
            del level['index']
        looks = []

        def others():
            looks.append(1)
            self.assertLess(len(looks), 9, 'the same door is found again')
            return set()
        P.drop_fall_doors(copy.deepcopy(model), others)
        self.assertEqual(len(SH.heal(model, [], 'مكتب')[0]['levels']), 2)

    def test_no_other_module_judges_a_fall(self):
        for path in sorted(ROOT.glob('*.py')):
            text = path.read_text(encoding='utf-8')
            for name in ('upper_doors', 'fall_findings', 'drop_fall_doors', '_stands_on', '_upper_voids'):
                self.assertEqual(len(re.findall(r'(?m)^def %s\(' % name, text)), int(path.name == 'acs_plot_rules.py'), path.name)
        self.assertEqual(A.PASSAGE_MIN_M, PI.VOID_MIN_WIDTH_M, 'a strip a person cannot pass is no way out')



OPEN = 'PLOT_UPPER_OPEN_EDGE'


def opened(rid, side, template='upper', **more):
    """The house with no wall on one side of a room."""
    model = house()
    r = rooms(model, template)[rid]
    r.update(walls=[s for s in 'NSEW' if s != side], **more)
    r['windows'] = [w for w in r['windows'] if w['edge'] != side]
    return model


class SidesOntoAFall(unittest.TestCase):
    """The last look, 26 December 2026: a landing with its whole north side open onto the air passed without a
    word, while a door in the same place was refused. Told, never stopped for: saved plans may hold one."""

    def told(self, model, brief='مخطط'):
        return [i for i in review(model, brief=brief)['advisories'] if i['code'] == OPEN]

    def test_a_side_onto_the_air_is_told_with_its_storey_room_and_side(self):
        for rid, side, name, metres in (('land', 'N', 'الشمالي', '3 م'), ('bed1', 'W', 'الغربي', '9 م'), ('bath_u', 'E', 'الشرقي', '5 م')):
            with self.subTest(room=rid):
                note, = self.told(opened(rid, side))
                self.assertEqual(note['room_ref'], ['upper', rid])
                for words in (name, metres, 'الدور الأول', 'على الفراغ', 'أغلقه بجدار، ولو بنافذة فيه', 'حاجزًا'):
                    self.assertIn(words, note['message'])
        self.assertTrue(review(opened('land', 'N'))['can_approve'])
        for sound in (house(), flats(), opened('hall', 'N', 'ground')):
            self.assertEqual(self.told(sound), [])

    def test_what_the_note_offers_clears_it(self):
        """A window alone leaves the side open, so it is offered in a wall; a rail is one by any of its names."""
        glazed = opened('land', 'N')
        own = rooms(glazed, 'upper')['land']
        own['windows'] = [window('N', 1.5, 1.2)]
        self.assertEqual(len(self.told(glazed)), 1)
        own['walls'] = [*own['walls'], 'N']
        self.assertEqual(self.told(glazed), [])
        for kind, name in (('guardrail', None), ('parapet', None), ('custom', 'دربزين زجاج'), ('fence', 'سياج')):
            with self.subTest(kind=kind):
                railed = opened('land', 'N')
                rooms(railed, 'upper')['land']['objects'] = [{'id': 'r', 'kind': kind, 'name': name, 'x': 1.5, 'z': .2, 'w': 2.8, 'd': .06, 'h': 1.1}]
                self.assertEqual(self.told(railed), [])

    def test_a_floor_a_terrace_or_a_rail_behind_it_is_no_fall(self):
        self.assertEqual(self.told(opened('bed1', 'E')), [], 'the landing')
        self.assertEqual(self.told(opened('land', 'S')), [], 'the stair well')
        railed = opened('land', 'N')
        rooms(railed, 'upper')['land']['objects'] = [{'id': 'rail', 'kind': 'railing', 'x': 1.5, 'z': .2, 'w': 2.8, 'd': .06, 'h': 1.1}]
        self.assertEqual(P.open_edge_notes(railed), [])
        for template, own in (('upper', room('bal', 'balcony', [5, -1.5, 3, 1.5], name='شرفة', walls=[])),
                              ('ground', room('store', 'storage', [5, -2, 3, 2], name='مخزن'))):
            model = opened('land', 'N')
            model['floors'][template]['rooms'].append(own)
            self.assertEqual(P.open_edge_notes(model), [], own['id'])
        half = opened('land', 'N')                      # a room stands behind one half of the side
        half['floors']['upper']['rooms'].append(room('bed3', 'bedroom', [5, -3, 1.5, 3], name='غرفة نوم 3'))
        self.assertIn('بطول 1.5 م', P.open_edge_notes(half)[0]['message'])

    def test_a_slope_in_the_brief_takes_the_note_away_from_no_side(self):
        """The independent checker, 26 December 2026: the open side of an upper landing lost its note for a slope in the brief.
        Only the storey's own name, the street said of that very storey, takes it."""
        for brief in ('فيلا على أرض منحدرة', 'فيلا دورين، الدور الأول على الشارع العلوي'):
            for role in ('entrance', 'corridor'):
                with self.subTest(brief=brief, role=role):
                    self.assertEqual(len(self.told(opened('land', 'N', role=role), brief)), 1)
        named = opened('land', 'N')
        named['levels'][1]['name'] = 'الدور الأول (على الشارع العلوي)'
        self.assertEqual(self.told(named), [])

    def test_a_mezzanine_over_its_own_hall_is_asked_for_a_rail(self):
        def shop(walls, void=True, own=None):
            """A tall shop, 10 x 10 m; the mezzanine covers its south part."""
            tall = room('shop', 'shop', [0, 0, 10, 10], door('N', 5, 1.6), name='المعرض', windows=[window('N', 8, 1.4)], wall_h=6.2)
            mezz = room('mz', 'office', [0, 6, 10, 4], name='الميزانين', walls=walls, objects=own or [])
            hall = [room('mv', 'void', [0, 0, 10, 6], name='فراغ المعرض', walls='none')] if void else []
            return building([(0, 'ground', [tall]), (1, 'mezz', [mezz] + hall)], kind='retail')
        for walls, void, name in ((['S', 'E', 'W'], True, '«فراغ المعرض»'), ('none', True, '«فراغ المعرض»'), (['S', 'E', 'W'], False, '«المعرض»')):
            with self.subTest(walls=walls, void=void):
                note, = P.open_edge_notes(shop(walls, void))
                for words in ('الجانب الشمالي مفتوح بطول 10 م على ' + name + ' بلا حاجز', 'ضع على حافته حاجزًا'):
                    self.assertIn(words, note['message'])
        self.assertEqual(P.open_edge_notes(shop('full')), [])
        rail = [{'id': 'rail', 'kind': 'درابزين', 'x': 5, 'z': .2, 'w': 9.8, 'd': .06, 'h': 1.1}]
        self.assertEqual(P.open_edge_notes(shop(['S', 'E', 'W'], own=rail)), [])


if __name__ == '__main__':
    unittest.main()
