"""A door is one opening whichever of its two rooms it is written in.

Audit of 25 December 2026: a sound plan was stopped with «بلا باب» or «أكمل مسار الدخول» because a
door was written in one of its two rooms, or because the two records stood a millimetre apart; the
same building passed when its rooms carried no flat number. One reading of a door serves every check
now (acs_residential_access.as_drawn, shared).

Run: PYTHONPATH=.:tests/remediation python3 tests/remediation/test_one_door_two_rooms.py
"""
import copy
import re
import unittest
from pathlib import Path

import acs_apartment_quality as Q
import acs_life_safety as LS
import acs_plan_integrity as PI
import acs_plot_rules as P
import acs_residential_access as A
import acs_validate as V
from review_plans import building, codes, door, flats, house, messages, review, room, rooms

ROOT = Path(__file__).resolve().parents[2]


def twins(model):
    """[(template, room, door index)] of the doors written in both rooms they join."""
    out = []
    for template, floor in model['floors'].items():
        for a in floor['rooms']:
            for i, d in enumerate(a['doors']):
                line, lo, _ = A.edge(a, d['edge'])
                if any(A.edge(b, A.OPPOSITE[d['edge']])[0] == line and t['edge'] == A.OPPOSITE[d['edge']]
                       and abs(A.edge(b, t['edge'])[1] + t['offset'] - lo - d['offset']) < 1e-9
                       for b in floor['rooms'] if b is not a for t in b['doors']):
                    out.append((template, a['id'], i))
    return out


class ADoorWrittenOnce(unittest.TestCase):
    def test_every_door_may_be_written_in_either_of_its_rooms(self):
        for plan in (house, flats):
            whole, every = plan(), twins(plan())
            self.assertGreater(len(every), 15)
            self.assertEqual(messages(review(whole)), [])
            for template, rid, index in every:
                once = plan()
                del rooms(once, template)[rid]['doors'][index]
                with self.subTest(plan=plan.__name__, room=rid, door=index):
                    self.assertEqual(messages(review(once)), [])

    def test_a_plan_whose_doors_are_all_written_once_keeps_its_advice(self):
        whole, once = flats(), flats()
        for template, floor in once['floors'].items():
            for r in floor['rooms']:
                if r.get('unit_id') and not r['id'].endswith('_hall'):
                    r['doors'] = []
        told = lambda model: ([(f['code'], f['room']) for f in LS.check(model)], [f['code'] for f in LS.dead_ends(model)],
                              [f['code'] for f in Q.narrow_doors(model)])
        self.assertEqual(told(once), told(whole))
        for template, floor in whole['floors'].items():
            for r in floor['rooms']:
                for d in r['doors']:
                    if r['id'] == template[0] + '_a_bed' or r['id'] == template[0] + '_a_hall' and d['offset'] == 1.25:
                        d['width'] = 0.7
        narrow = copy.deepcopy(whole)
        for template in ('ground', 'upper'):
            rooms(narrow, template)[template[0] + '_a_bed']['doors'] = []
        self.assertTrue(Q.narrow_doors(whole))
        self.assertEqual(Q.narrow_doors(narrow), Q.narrow_doors(whole))

    def test_a_distance_to_a_door_is_the_same_whichever_room_it_is_written_in(self):
        def told(model, dwelling):
            asked = [{'id': metric, 'metric': metric, 'expected': n, 'source': 'user', 'confirmed': True}
                     for metric, n in (('site_width_m', 40), ('site_depth_m', 40), ('level_count', 2),
                                       ('unit_count', 1 if dwelling == P.VILLA else 4))]
            rules = dict(P.resolve({'streets': ['N'], 'parking': {'placement': 'none'}},
                                   'فيلا' if dwelling == P.VILLA else 'عمارة شقق', asked),
                         zoning_requested=True, landing_entries=True)
            self.assertEqual(rules['dwelling'], dwelling)
            return [(f['code'], f['message']) for part in P.check(model, rules) for f in part]

        def guests(plan, template, far, near):       # a majlis far from the way in, a bedroom beside it
            own = rooms(plan, template)
            own[far].update(role='majlis', name='المجلس')
            own[near].update(role='bedroom', name='غرفة نوم')
            return plan

        def stretched():                            # a lobby too long to be the stair's landing
            plan = flats()
            rooms(plan, 'upper')['u_lobby']['rect'][3] += 1
            return plan
        for plan, dwelling, seen in (
                (lambda: guests(house(), 'ground', 'bath', 'living'), P.VILLA,
                 {'PLOT_ZONING_MAJLIS_FAR', 'PLOT_ZONING_BEDROOM_AT_ENTRY'}),
                (lambda: guests(flats(), 'upper', 'u_a_bed', 'u_a_kitchen'), P.APARTMENTS,
                 {'PLOT_ZONING_MAJLIS_FAR', 'PLOT_ZONING_BEDROOM_AT_ENTRY'}),
                (stretched, P.APARTMENTS, {'PLOT_ENTRY_NOT_ON_LANDING'})):
            whole = told(plan(), dwelling)
            self.assertLessEqual(seen, {code for code, _ in whole})
            for template, rid, index in twins(plan()):
                once = plan()
                del rooms(once, template)[rid]['doors'][index]
                with self.subTest(dwelling=dwelling, room=rid, door=index):
                    self.assertEqual(told(once, dwelling), whole)

    def test_a_room_with_no_door_on_either_side_is_still_told(self):
        for plan, template, rid, other in ((house, 'upper', 'bed1', 'land'), (flats, 'upper', 'u_a_bed', 'u_a_hall')):
            shut = plan()
            rooms(shut, template)[rid]['doors'] = []
            rooms(shut, template)[other]['doors'] = [d for d in rooms(shut, template)[other]['doors']
                                                     if not (d['edge'] == 'W' and d['offset'] in (1.25, 2))]
            found = review(shut)
            self.assertTrue([m for m in messages(found) if 'بلا باب' in m], plan.__name__)
            self.assertIn(rid, [ref[1] for ref in (i.get('room_ref') for i in found['issues']) if ref])


class TwoRecordsOfOneDoor(unittest.TestCase):
    def moved(self, plan, by):
        model = plan()
        template, rid = ('upper', 'bed1') if plan is house else ('upper', 'u_a_bed')
        rooms(model, template)[rid]['doors'][0]['offset'] += by
        return rid, review(model)

    def test_a_few_centimetres_apart_is_one_door_in_every_building(self):
        for plan in (house, flats):
            for by in (0.001, 0.02, 0.09):
                with self.subTest(plan=plan.__name__, by=by):
                    self.assertEqual(messages(self.moved(plan, by)[1]), [])

    def test_records_partly_over_each_other_are_told_in_every_building(self):
        for plan in (house, flats):
            rid, found = self.moved(plan, -.4)
            with self.subTest(plan=plan.__name__):
                self.assertFalse(found['can_approve'])
                self.assertIn(rid, [ref[1] for ref in (i.get('room_ref') for i in found['issues']) if ref])

    def test_two_doors_clear_of_each_other_are_two_doors_in_every_building(self):
        for plan in (house, flats):
            with self.subTest(plan=plan.__name__):
                self.assertEqual(messages(self.moved(plan, -1.1)[1]), [])


class OneDoorInTwoWidths(unittest.TestCase):
    """The files draw one door (test_same_facts_everywhere), and the customer is told both widths."""
    def pair(self, width, by=0):
        model = house()
        bath = rooms(model, 'upper')['bath_u']
        bath['doors'][0].update(width=width, offset=bath['doors'][0]['offset'] + by)
        return model

    def told(self, model):
        report = review(model)
        self.assertTrue(report['can_approve'], messages(report))
        return [i['message'] for i in report['advisories'] if i['code'] == 'DOOR_TWO_WIDTHS']

    def test_both_widths_the_storey_and_the_two_rooms_are_told(self):
        whole = house()
        self.assertEqual(self.told(whole), [])
        bath = rooms(whole, 'upper')['bath_u']
        width = bath['doors'][0]['width']
        said, = self.told(self.pair(width - .2))
        for word in ('«حمام علوي»', '«غرفة نوم 2»', 'الدور الأول', A._metres(width) + ' م', A._metres(width - .2) + ' م'):
            self.assertIn(word, said)
        self.assertIn('بعرض %s م' % A._metres(width), said)
        self.assertEqual(self.told(self.pair(width, .05)), [], 'one width a few centimetres apart is drawn once, nothing to ask')

    def test_the_wider_is_drawn_only_where_the_wall_holds_it(self):
        def drawn(change):
            model = self.pair(.8)
            change(model)
            saved = copy.deepcopy(model)
            built = A.one_doorway(model)
            self.assertEqual(model, saved)
            return [round(d['width'], 3) for d in rooms(built, 'upper')['bath_u']['doors']]
        self.assertEqual(drawn(lambda m: None), [rooms(house(), 'upper')['bath_u']['doors'][0]['width']])
        def crowded(m):          # a window of the bathroom stands where the wider one would reach
            bath = rooms(m, 'upper')['bath_u']
            d = bath['doors'][0]
            bath['windows'].append(dict(id='slit', edge='N', offset=d['offset'] + .4 + .15, width=.3, height=.5, sill=1.6))
        self.assertEqual(drawn(crowded), [.8])

    def test_the_leaf_opens_as_in_one_wall_whichever_room_states_it(self):
        """The rooms' walls 5 cm apart: one leaf, that opens as it does where they share their wall."""
        import acs_plan_drafting as DR

        def leaf(change, gap):
            model = house()
            bath, bed = (rooms(model, 'upper')[r] for r in ('bath_u', 'bed2'))
            bath['rect'] = [8, 4 + gap, 4, 5 - gap]
            change(bath['doors'][0], next(d for d in bed['doors'] if d['edge'] == 'S'))
            drawn = [d for d in DR.level_drafting(model, 1, [], [])['doors'] if d['rooms'] == ['bath_u', 'bed2']]
            self.assertEqual(len(drawn), 1 + bool(gap), 'the door, and its cut in the wall behind')
            self.assertEqual(len([d for d in drawn if d.get('same_door')]), int(bool(gap)))
            one = next(d for d in drawn if not d.get('same_door'))
            return [one['kind'], one['glass'], one['swing_room'], one.get('exit_label'),
                    [(l['hinge'][0], l['closed'][0], l['open'][1] > l['hinge'][1]) for l in one['leaves']]]
        for name, change in (('as written', lambda bath, bed: None),
                             ('into the bathroom', lambda bath, bed: bath.update(swing_into='in')),
                             ('into the bedroom, said there', lambda bath, bed: bed.update(swing_into='in')),
                             ('out of the bedroom', lambda bath, bed: bed.update(swing_into='out')),
                             ('a sliding door', lambda bath, bed: bed.update(kind='sliding')),
                             ('a glass door', lambda bath, bed: bed.update(material='glass')),
                             ('named an exit, between two rooms', lambda bath, bed: bed.update(name='مخرج طوارئ'))):
            with self.subTest(name):
                self.assertEqual(leaf(change, .05), leaf(change, 0))
        opens = lambda change: leaf(change, .05)[4][0][2]
        self.assertFalse(opens(lambda bath, bed: None), 'into the smaller of two private rooms, to the north')
        self.assertTrue(opens(lambda bath, bed: bath.update(swing_into='in')))

    def test_the_parts_of_a_wide_opening_stay_its_parts(self):
        model = house()
        wide = copy.deepcopy(model)
        self.assertIs(A.one_doorway(model), model)
        for r in wide['floors']['ground']['rooms']:
            for d in r['doors']:
                d['leaf'] = False
        rooms(wide, 'ground')['kitchen']['doors'][0]['width'] = 1.6
        self.assertIs(A.one_doorway(wide), wide)


class ANarrowDoor(unittest.TestCase):
    def narrowed(self, plan, width, by=0):
        """The review of ``plan`` with one bedroom's door ``width`` wide in both of its records, ``by`` apart."""
        own, other, at = ('bed1', 'land', 2) if plan is house else ('u_a_bed', 'u_a_hall', 1.25)
        model = plan()
        mine = rooms(model, 'upper')[own]['doors'][0]
        twin = next(d for d in rooms(model, 'upper')[other]['doors'] if (d['edge'], d['offset']) == ('W', at))
        mine.update(width=width, offset=mine['offset'] + by)
        twin['width'] = width
        return own, review(model)

    def test_half_a_metre_is_a_door_in_every_building_and_a_hatch_is_none(self):
        for plan in (house, flats):
            for width, by, told in ((0.5, 0, True), (0.6, 0.02, True), (0.9, 0, False)):  # its two records may stand 2 cm apart
                with self.subTest(plan=plan.__name__, width=width):
                    own, found = self.narrowed(plan, width, by)
                    self.assertEqual(messages(found), [])
                    notes = [i for i in found['advisories'] if i['code'] == Q.DOOR_CODE]
                    self.assertEqual([i['room_ref'] for i in notes], [['upper', own]] * told)
                    for i in notes:             # what is wrong and the width it takes
                        for words in ('عرضه %s م' % width, 'غرفة نوم 0.9 م', 'وسّعه'):
                            self.assertIn(words, i['message'])
            with self.subTest(plan=plan.__name__, width=0.45):
                own, found = self.narrowed(plan, 0.45)
                self.assertFalse(found['can_approve'])
                told = [i['message'] for i in found['issues'] if (i.get('room_ref') or ['', ''])[1] == own]
                self.assertTrue(any('عرضه 0.45 م' in text and 'أقل من 0.5 م' in text and 'وسّعه' in text for text in told), found['issues'])

    def test_a_narrow_door_is_told_wherever_it_stands_and_a_shafts_hatch_is_not(self):
        def told(change, width=0.55):
            model = house()
            change(rooms(model, 'ground'), rooms(model, 'upper'), width)
            return [i['message'] for i in review(model)['advisories'] if i['code'] == Q.DOOR_CODE]
        street = told(lambda g, u, w: g['hall']['doors'][0].update(width=w))
        self.assertEqual(len(street), 1)
        for words in ('المدخل', 'الخارج', 'عرضه 0.55 م', '1 م', 'وسّعه'):
            self.assertIn(words, street[0])

        def store(g, u, w):             # a room the standard gives no leaf of its own
            u['bath_u'].update(role='storage', name='المخزن')
            for r, edge in ((u['bed2'], 'S'), (u['bath_u'], 'N')):
                next(d for d in r['doors'] if d['edge'] == edge)['width'] = w
        self.assertTrue([m for m in told(store) if 'المخزن' in m and '0.7 م' in m], told(store))
        self.assertEqual(told(store, 0.7), [])

        def hatch(g, u, w):
            store(g, u, w)
            u['bath_u'].update(role='shaft', name='منور خدمات')
        self.assertEqual(told(hatch), [])

    def test_a_door_across_a_walls_end_is_to_be_moved_not_widened(self):
        model = flats()
        hall, bed = (rooms(model, 'upper')[rid] for rid in ('u_a_hall', 'u_a_bed'))
        hall['doors'][0].update(offset=2.4)     # 1 m wide: 0.6 m of it on the bedroom, the rest on the living room's wall
        bed['doors'] = []
        note, = [i for i in review(model)['advisories'] if i['code'] == Q.DOOR_CODE]
        self.assertEqual(note['room_ref'], ['upper', 'u_a_bed'])
        self.assertIn('إلا 0.6 م؛ أزحه', note['message'])
        self.assertNotIn('وسّعه', note['message'])

    def test_a_slit_in_the_street_wall_is_no_way_in(self):
        for width, inside in ((0.5, True), (0.45, False)):
            room = {'id': 'r', 'role': 'office', 'rect': [0, 0, 4, 4], 'walls': ['N', 'S', 'E', 'W'],
                    'doors': [{'id': 'd', 'edge': 'S', 'offset': 2, 'width': width, 'height': 2.1}]}
            self.assertEqual(A.ways_in([room]) == {'r'}, inside, width)
            self.assertEqual(A.opens_outside(room, [room]), inside, width)
        # The strip a door is told to open onto ends where the outside begins.
        self.assertEqual(A.PASSAGE_MIN_M, PI.VOID_MIN_WIDTH_M)


class AStairsDoorWrittenInTheHall(unittest.TestCase):
    def side_door(self, written_in, beside):
        """house() with a passage along one side of the upper stair and a door at the middle of the flights."""
        model = house()
        upper = rooms(model, 'upper')
        if beside == 'W':
            upper['bed1']['rect'] = [0, 0, 3.5, 9]
            upper['bed1']['doors'][0]['offset'] = 5
            passage, own = room('side', 'corridor', [3.5, 4, 1.5, 5], door('W', 1), name='ممر جانبي'), 'W'
            passage['doors'].append(door('N', .75))
            model['floors']['upper']['rooms'].append(room('hall_w', 'corridor', [3.5, 0, 1.5, 4], door('E', 2), door('S', .75), name='ممر'))
        else:
            upper['bath_u']['rect'] = [9.5, 4, 2.5, 5]
            upper['bath_u']['doors'] = [door('W', 1, .8)]
            upper['bed2']['doors'] = [door('W', 2), door('S', .75)]
            passage, own = room('side', 'corridor', [8, 4, 1.5, 5], door('N', .75), door('E', 1, .8), name='ممر جانبي'), 'E'
        model['floors']['upper']['rooms'].append(passage)
        (passage if written_in == 'passage' else upper['stair_u'])['doors'].append(
            door({'W': 'E', 'E': 'W'}[own] if written_in == 'passage' else own, 2.5, .9))
        return [i['message'] for i in review(model)['issues'] if i['code'] == 'STAIR_DOOR_ON_FLIGHT']

    def test_a_door_onto_the_steps_or_the_open_well_is_told_whichever_room_it_is_written_in(self):
        for beside, onto in (('E', 'درجات القلبة'), ('W', 'فراغ الدرج فوق الدور الذي تحته')):
            for written_in in ('stair', 'passage'):
                with self.subTest(beside=beside, written_in=written_in):
                    found = self.side_door(written_in, beside)
                    self.assertEqual(len(found), 1)
                    self.assertIn('يفتح على ' + onto, found[0])


class WallsALittleApart(unittest.TestCase):
    def test_a_gap_no_one_can_see_does_not_cut_a_door_nor_open_it_to_the_outside(self):
        for gap in (2e-15, 0.001, 0.02):
            for plan, template, rid in ((house, 'upper', 'bed1'), (flats, 'upper', 'u_a_bed')):
                model = plan()
                target = rooms(model, template)[rid]
                target['rect'][2] -= gap
                with self.subTest(plan=plan.__name__, gap=gap):
                    self.assertEqual(messages(review(model)), [])
                    self.assertFalse(A.opens_outside(target, model['floors'][template]['rooms']))
                    self.assertNotIn(rid, A.ways_in(model['floors'][template]['rooms']))

    def test_the_strip_a_door_opens_onto_begins_where_one_wall_ends(self):
        for gap, told in ((0.09, False), (0.11, True), (0.3, True)):
            model = house()
            rooms(model, 'upper')['bed1']['rect'][2] -= gap
            self.assertEqual('DOOR_OPENS_ONTO_GAP' in codes(review(model)), told, gap)


class OneReading(unittest.TestCase):
    """The rule has one owner: a copy that comes back fails here."""
    def test_the_import_and_the_review_pair_doors_by_one_rule(self):
        source = {p.name: p.read_text(encoding='utf-8') for p in ROOT.glob('*.py')}
        for name, text in source.items():
            if name != 'acs_residential_access.py':
                self.assertNotIn('TWIN_SLACK_M =', text, name)
                self.assertNotRegex(text, r'mirror_shared_doors\([^)]*exact\s*=\s*False', name)
                self.assertNotRegex(text, r'(?m)^(DOOR_GAP_MIN_M|WALL_GAP_M)\s*=', name)
        self.assertEqual(len(re.findall(r'def mirror_shared_doors|def as_drawn|def drawn_passage', source['acs_residential_access.py'])), 3)

    def test_the_twin_does_not_say_it_leads_into_its_own_room(self):
        hall = room('hall', 'entrance', [0, 0, 4, 4], door('N', 2), door('E', 2, to='bed'))
        bed = room('bed', 'bedroom', [4, 0, 4, 4])
        drawn = A.as_drawn(building([(0, 'g', [hall, bed])]))
        self.assertEqual([(d['edge'], d.get('to')) for d in rooms(drawn, 'g')['bed']['doors']], [('W', None)])

    def test_the_validator_reads_the_drawn_door(self):
        hall = room('hall', 'entrance', [0, 0, 4, 4], door('N', 2), door('E', 2))
        plan = building([(0, 'g', [hall, room('bed', 'bedroom', [4, 0, 4, 4])])], site=(8, 4))
        self.assertEqual(V.validate_building(plan)[0], [])
        self.assertEqual(rooms(plan, 'g')['bed']['doors'], [], 'the plan itself is not changed')

    def test_the_drawn_plan_copies_the_doors_and_not_the_furniture(self):
        """Every check asks for the drawn plan: a hotel's 4,000 beds were copied for each of them,
        and its review took twice as long."""
        beds = [{'id': 'bed_1', 'kind': 'bed', 'x': 1, 'z': 1, 'w': 1.6, 'd': 2}]
        hall = room('hall', 'entrance', [0, 0, 4, 4], door('N', 2), door('E', 2))
        plan = building([(0, 'g', [hall, dict(room('bed', 'bedroom', [4, 0, 4, 4]), furniture=beds)])], site=(8, 4))
        before = copy.deepcopy(plan)
        drawn = A.as_drawn(plan)
        self.assertEqual(plan, before)
        self.assertIs(rooms(drawn, 'g')['bed']['furniture'], beds)
        self.assertEqual(len(rooms(drawn, 'g')['bed']['doors']), 1)
        store = dict(plan, meta={'type': 'warehouse'})
        before = copy.deepcopy(store)
        A.as_drawn(store)
        self.assertEqual(store, before, 'nor a warehouse, whose open zones are written open in the drawn plan')


if __name__ == '__main__':
    unittest.main()
