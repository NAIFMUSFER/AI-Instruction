"""Which storey is the ground floor: the one entered from the street, never a basement under it.

Audit of 25 December 2026: with a cellar under part of a villa every ground-floor room beside it was told
to hang in the air, the street door was told to open onto the void, the free repair took it away, the car
stalls were measured on the cellar's walls, and the shop and mosque rules looked for their entrance in
the cellar. One reading serves every check now (acs_storey_names.street_index).

The independent checker of that repair, the same day: a plan that counts its storeys from the basement
up (0, 1, 2) got all of it back, and the free repair took away the house's only street door. Which
storey is a basement is read from what the plan says of it (acs_storey_names.below_grade), a new plan is
numbered from the street, and the repair never leaves a house with no way in.

Run: PYTHONPATH=.:tests/remediation python3 tests/remediation/test_ground_storey.py
"""
import copy
import re
import unicodedata
import unittest
from pathlib import Path
from unittest import mock

import acs_agent_designer as D
import acs_brief_check as B
import acs_dwelling_zoning as Z
import acs_life_safety as L
import acs_plot_rules as P
import acs_residential_access as A
import acs_residential_generation as G
import acs_self_heal as H
import acs_stairs as S
import acs_storey_names as N
import acs_typology_common as C
import acs_typology_mosque as MOSQUE
import acs_typology_retail as RETAIL
import acs_understand as U
import acs_validate as V
import warehouse_planning as W
from review_plans import building, codes, door, flats, house, messages, review, room, rooms, with_basement

ROOT = Path(__file__).resolve().parents[2]


def cellar(model):
    """``model`` over a store 4 m deep, its stair carried down to it: the stair's door stays at its own end."""
    tag = 'stair_g' if 'stair_g' in rooms(model, 'ground') else 'g_stair'
    stair = copy.deepcopy(rooms(model, 'ground')[tag])
    x, z, w, d = stair['rect']
    side = stair['doors'][0]['edge']
    stair.update(id='stair_b', windows=[])
    return with_basement(model, stair, room('store', 'storage', [x, z - 4 if side == 'N' else z + d, w, 4],
                                            door(A.OPPOSITE[side], w / 2), name='مخزن القبو'))


def wide_cellar(plan):
    """``plan`` over a basement under more than 60 % of it, and none of its east rooms: from there on the check
    of rooms hanging in the air reads the storey below (acs_validate._unsupported)."""
    east, stair = {'house': (8, [5, 4, 3, 5]), 'flats': (11.5, [6.5, 0, 3, 6])}[plan.__name__]
    x, z, w, d = stair
    side, lobby = ('N', [x, 0, w, z]) if z else ('S', [x, d, w, (9 if east == 8 else 12) - d])
    deep = 9 if east == 8 else 12
    own = [room('stair_b', 'stairs', stair, door(side, w / 2), name='الدرج', core_id='s1'),
           room('lobby_b', 'corridor', lobby, door(A.OPPOSITE[side], w / 2), door('W', 2), name='موزع القبو'),
           room('store', 'storage', [0, 0, x, deep], door('E', lobby[1] + 2), name='مخزن القبو')]
    if x + w < east:
        own[1]['doors'].append(door('E', 2))
        own.append(room('store2', 'storage', [x + w, 0, east - x - w, deep], door('W', lobby[1] + 2), name='مخزن القبو 2'))
    return with_basement(plan(), *own)


def counted_up(model, **said):
    """``model`` with its basement as storey 0, as a plan that counts from the bottom; ``said`` is what its
    level says of itself (``None`` takes a key away)."""
    for level in model['levels']:
        level['index'] += 1
        level['id'] = 'L%d' % level['index']
    lowest = model['levels'][0]
    lowest.update(said)
    for key in [k for k, v in lowest.items() if v is None]:
        del lowest[key]
    return model


# What a basement may say of itself: its name and height; its name alone; its height alone; its kind.
BASEMENTS = {'name and height': {}, 'name': {'elevation': None}, 'height': {'name': 'مخزن'},
             'kind': {'name': None, 'elevation': None, 'kind': 'basement', 'template': 'basement'}}


def rules(plan, brief):
    site = plan['site']
    return P.resolve({'streets': ['N'], 'setbacks_m': {'N': 0, 'S': 0, 'E': 0, 'W': 0}, 'parking': {'placement': 'none'}},
                     brief, [{'metric': 'site_width_m', 'expected': site['w']},
                             {'metric': 'site_depth_m', 'expected': site['d']}])


class TheGroundStandsOnTheGround(unittest.TestCase):
    def test_a_cellar_under_part_of_it_leaves_no_room_hanging(self):
        for plan in (house, flats):
            report = review(cellar(plan()))
            with self.subTest(plan=plan.__name__):
                self.assertEqual(messages(report), [])
                self.assertTrue(report['can_approve'], report['scopes'])

    def test_a_basement_under_most_of_it_leaves_the_rooms_beside_it_on_the_ground(self):
        """The independent checker, 26 December 2026: the small cellar above is below the 60 % at which the check
        speaks, so nothing held the repair. Here it speaks, and every room beside the basement would hang."""
        for plan in (house, flats):
            for up in (lambda model: model, counted_up):
                model = up(wide_cellar(plan))
                area = lambda t: sum(r['rect'][2] * r['rect'][3] for r in model['floors'][t]['rooms'])
                beside = [r['id'] for r in model['floors']['ground']['rooms']
                          if not any(V._overlap(r['rect'], b['rect']) for b in model['floors']['basement']['rooms'])]
                with self.subTest(plan=plan.__name__, first=model['levels'][0]['index']):
                    self.assertGreater(area('basement') / area('ground'), .6)
                    self.assertGreater(len(beside), 1)
                    self.assertEqual(V.unsupported_rooms(model), [])
                    report = review(model)
                    self.assertEqual(messages(report), [])
                    self.assertTrue(report['can_approve'])
                    # The same storeys one higher, nothing at the street under them: those rooms do hang.
                    for level in model['levels']:
                        level.update(index=level['index'] + 5, id='L%d' % level['index'], name='دور', elevation=16 + level['elevation'],
                                     template={'basement': 'lower'}.get(level['template'], level['template']))
                    model['floors']['lower'] = model['floors'].pop('basement')
                    self.assertEqual({row[1] for row in V.unsupported_rooms(model)}, set(beside))

    def test_a_room_over_the_open_air_upstairs_is_still_told(self):
        model = cellar(house())
        rooms(model, 'ground')['bath']['rect'] = [8, 4, 4, 1.5]          # the bathroom above keeps its 5 m
        found = [m for m in messages(review(model)) if 'معلّق' in m]
        self.assertEqual(len(found), 1, messages(review(model)))
        self.assertIn('bath_u', found[0])

    def test_a_cellar_as_wide_as_the_house_changes_nothing(self):
        whole = with_basement(house(), *[dict(copy.deepcopy(r), id='b_' + r['id'], doors=[], windows=[])
                                         for r in house()['floors']['ground']['rooms']])
        self.assertEqual(V.unsupported_rooms(whole), [])
        self.assertEqual(V.unsupported_rooms(cellar(house())), [])


class OneStreetStorey(unittest.TestCase):
    def test_the_storey_entered_from_the_street(self):
        level = lambda *at: [{'index': i, 'template': 't%d' % i} for i in at]
        for at, street in (((0, 1), 0), ((-1, 0, 1), 0), ((-2, -1, 0), 0), ((1, 2), 1), ((-2, -1), -2), ((3, -1, 0), 0)):
            with self.subTest(storeys=at):
                self.assertEqual(A.street_index(level(*at)), street)
                self.assertEqual(A.street_level(level(*at))['template'], 't%d' % street)
        self.assertIsNone(A.street_level([]))

    def test_every_reader_names_the_same_storey(self):
        for plan in (house(), cellar(house())):
            self.assertEqual(P.opening_context(rules(plan, 'فيلا'), plan)['ground_template'], 'ground')
            self.assertEqual(P.opening_context(rules(plan, 'فيلا'), plan)['upper_templates'], ['upper'])
            self.assertEqual(P._groups(plan, 'ground'), [('ground', [0])])
            self.assertEqual(P._groups(plan, 'upper'), [('upper', [1])])
            self.assertEqual(C.ground_template(plan), 'ground')
            self.assertEqual(W.ground_template(plan), 'ground')
        self.assertEqual(P._groups(cellar(house())), [('basement', [-1]), ('ground', [0]), ('upper', [1])])

    def test_the_way_in_is_looked_for_at_the_street(self):
        model = cellar(house())
        hall = rooms(model, 'ground')['hall']
        hall['doors'] = [d for d in hall['doors'] if d['edge'] != 'N']
        found = [i for i in review(model)['issues'] if i['code'] == 'NO_EXTERIOR_DOOR']
        self.assertEqual([i['room_ref'][0] for i in found], ['ground'])

    def test_no_module_takes_the_lowest_storey_for_the_ground(self):
        """The rule has one owner: a copy that comes back fails here."""
        for name in ('acs_storey_names.py', 'acs_plot_rules.py', 'acs_residential_access.py', 'acs_typology_common.py', 'acs_typology_retail.py',
                     'acs_typology_mosque.py', 'warehouse_planning.py', 'acs_validate.py', 'acs_plan_bridge.py'):
            text = (ROOT / name).read_text(encoding='utf-8')
            self.assertNotRegex(text, r"_occupied\(building\)\[0\]|storeys\[0\]\[0\]|min\(levels, key", name)
        self.assertIs(A.street_index, N.street_index)
        for path in ROOT.glob('*.py'):
            text, own = path.read_text(encoding='utf-8'), path.name == 'acs_storey_names.py'
            self.assertEqual(len(re.findall(r'^def (?:street_index|below_grade)\b', text, re.M)), 2 * own, path.name)
            self.assertEqual(bool(re.search(r'BELOW_GRADE_M = |سرداب\|', text)), own, path.name)
            self.assertIsNone(re.search(r'^def _basement\b', text, re.M) if not own else None, path.name)


class CountedFromTheBasement(unittest.TestCase):
    """A basement stored as storey 0 is still a basement, and the ground floor over it the ground floor."""
    def test_what_a_storey_says_of_itself(self):
        for level, below in (({'index': -1}, True), ({'index': 0, 'kind': 'basement'}, True), ({'index': 0, 'id': 'B1'}, True),
                             ({'index': 0, 'name': 'القبو'}, True), ({'index': 0, 'name': 'سرداب الخدمات'}, True),
                             ({'index': 0, 'name': 'الدور تحت الأرضي'}, True), ({'index': 0, 'name': 'Basement'}, True),
                             ({'index': 0, 'name': 'القبو تحت الدور الأرضي'}, True), ({'index': 0, 'elevation': -3.2}, True),
                             ({'index': 0, 'name': 'قبو المواقف'}, True), ({'index': 0, 'name': 'مواقف وقبوًا للخدمات'}, True),
                             ({'index': 0, 'name': 'القبوين'}, True), ({'index': 0, 'name': 'دور القبول والتسجيل'}, False),
                             ({'index': 0, 'name': 'الاستقبال والقبول'}, False), ({'index': 0, 'name': 'قاعة المراقبون'}, False),
                             ({'index': 0, 'name': 'الدور الأرضي فوق القبو', 'id': 'L0'}, False), ({'index': 1}, False),
                             ({'index': 0, 'name': 'الدَّور الأرضي', 'template': 'over_basement'}, False),
                             ({'index': 0, 'elevation': -.6}, False), ({'index': 2, 'name': 'الدور الأول'}, False)):
            with self.subTest(level=level):
                self.assertEqual(N.below_grade(level), below)
                self.assertEqual(B.storey_kind({}, level) == 'basement', below)
                self.assertEqual(Z.level_kind({}, level) == 'basement', below)

    def test_the_street_storey_whatever_it_is_numbered(self):
        for said in BASEMENTS.values():
            for plan in (house, flats):
                self.assertEqual(N.street_index(counted_up(cellar(plan()), **said)['levels']), 1, said)
        # A floor a metre under the yard with no other at the street is entered by steps, and named by its number.
        self.assertEqual(N.street_index([{'index': 0, 'elevation': -1.2}, {'index': 1, 'elevation': 2.0}]), 0)
        self.assertEqual(N.street_index([{'index': 0, 'elevation': -1.2}, {'index': 1}]), 0)

    def test_the_house_is_approved_as_it_is_with_the_basement_under_zero(self):
        for plan in (house, flats):
            for case, said in BASEMENTS.items():
                with self.subTest(plan=plan.__name__, basement=case):
                    report = review(counted_up(cellar(plan()), **said))
                    self.assertEqual(messages(report), [])
                    self.assertTrue(report['can_approve'], report['scopes'])

    def test_the_free_repair_leaves_the_street_door(self):
        for case, said in BASEMENTS.items():
            model = counted_up(cellar(house()), **said)
            rooms(model, 'upper')['bed1']['doors'].append(door('W', 7))       # and a real fall upstairs
            healed = H.heal(model, [], 'فيلا بقبو')[0]
            with self.subTest(basement=case):
                self.assertEqual(rooms(healed, 'ground')['hall']['doors'], rooms(model, 'ground')['hall']['doors'])
                self.assertEqual([d['edge'] for d in rooms(healed, 'upper')['bed1']['doors']], ['E'])
                self.assertTrue(review(healed)['can_approve'])

    def test_the_free_repair_never_takes_the_last_way_in(self):
        """A plan that says nothing of its lowest storey: the street door over it may be the entrance, so it
        is left for the customer. A door upstairs of it leads nowhere and is taken all the same."""
        for elevation in (None, 0.0):
            model = counted_up(cellar(house()), name='الدور السفلي', template='lower', elevation=elevation, id='L0')
            model['floors']['lower'] = model['floors'].pop('basement')
            if elevation is not None:
                for level in model['levels']:
                    level['elevation'] = round(3.2 * level['index'], 2)
            rooms(model, 'upper')['bed1']['doors'].append(door('W', 7))
            healed = H.heal(copy.deepcopy(model), [], 'فيلا')[0]
            with self.subTest(elevation=elevation):
                self.assertEqual(rooms(healed, 'ground')['hall']['doors'], rooms(model, 'ground')['hall']['doors'])
                self.assertEqual([d['edge'] for d in rooms(healed, 'upper')['bed1']['doors']], ['E'])

    def test_no_storey_more_than_it_has(self):
        """The stairs a tall building needs are counted from the street, not from the basement's floor."""
        for said in BASEMENTS.values():
            self.assertEqual([(index, len(own)) for index, _, own in L._storeys(counted_up(cellar(house()), **said))],
                             [(index, len(own)) for index, _, own in L._storeys(house())], said)

    def test_a_new_plan_is_numbered_from_the_street(self):
        as_drawn = lambda model: [(l['index'], l['template'], l.get('elevation')) for l in model['levels']]
        for case, said in BASEMENTS.items():
            for bring in (D.normalise_building, U.validate):
                with self.subTest(basement=case, by=bring.__name__):
                    model = bring(counted_up(cellar(house()), **said))
                    self.assertEqual(sorted(l['index'] for l in model['levels']), [-1, 0, 1])
                    self.assertEqual(next(l['template'] for l in model['levels'] if l['index'] == 0), 'ground')
                    self.assertEqual(as_drawn(bring(copy.deepcopy(model))), as_drawn(model))
                    self.assertTrue(review(model)['can_approve'])
        for plan in (house(), cellar(house())):
            self.assertEqual(as_drawn(D.normalise_building(copy.deepcopy(plan))), as_drawn(plan))
        above = house()
        for level in above['levels']:
            level['index'] += 1                                 # a plan that counts its ground floor as one
        self.assertEqual(as_drawn(D.normalise_building(copy.deepcopy(above))), as_drawn(above))

    def test_what_stands_under_the_street_is_read_once(self):
        """The numbering, the review and a written edit ask one reader (acs_storey_names.under_street)."""
        named = lambda *names: [{'index': i, 'name': name} for i, name in enumerate(names)]
        for levels, under in ((named('القبو', 'الدور الأرضي', 'الدور الأول'), {0}),
                              (named('القبو تحت الدور الأرضي', 'الدور الأرضي فوق القبو'), {0}),
                              (named('الدور الأرضي مع القبو', 'الدور الأول'), set()),
                              (named('القبو', 'القبو الثاني'), set()),
                              ([{'index': 0, 'name': 'أ', 'elevation': -3.2}, {'index': 1, 'name': 'ب', 'elevation': 0.0}], {0}),
                              ([{'index': 0, 'name': 'أ', 'elevation': -1.2}, {'index': 1, 'name': 'ب', 'elevation': 2.0}], set())):
            with self.subTest(names=[l['name'] for l in levels]):
                self.assertEqual(N.under_street(levels), under)
                self.assertEqual(N.street_index(levels), len(under))

    def test_two_basements_and_heights_measured_from_the_lowest_floor(self):
        """The next one down is -2; the street's floor is height 0 when the plan counted it from below, the
        roof moves with it, and what a drawn stair says it joins moves too."""
        def deep(heights):
            model = cellar(house())
            model['floors']['low'] = {'rooms': [dict(r, id='low_' + r['id']) for r in copy.deepcopy(
                model['floors']['basement']['rooms'])]}
            model['levels'].insert(0, {'id': 'B2', 'index': -2, 'template': 'low', 'name': 'القبو الثاني'})
            model['levels'].append({'id': 'R', 'index': 2, 'kind': 'roof', 'template': 'upper', 'name': 'السطح'})
            for level in model['levels']:
                level['index'] += 2
                level.pop('elevation', None)
                if heights:
                    level['elevation'] = round(3.2 * level['index'], 2)
            rooms(model, 'ground')['hall']['objects'] = [{'id': 's', 'kind': 'stairs', 'stair': {
                'source_level_index': 2, 'target_level_index': 3}}]
            return model
        for heights in (True, False):
            with self.subTest(heights=heights):
                model = deep(heights)
                self.assertTrue(N.number_from_street(model))
                self.assertEqual([l['index'] for l in model['levels']], [-2, -1, 0, 1, 2])
                self.assertEqual([l.get('elevation') for l in model['levels']],
                                 [-6.4, -3.2, 0, 3.2, 6.4] if heights else [None] * 5)
                self.assertEqual(rooms(model, 'ground')['hall']['objects'][0]['stair'],
                                 {'source_level_index': 0, 'target_level_index': 1})
                self.assertFalse(N.number_from_street(model))
        half = cellar(house())                                 # a half basement under a raised ground floor stays
        for level, height in zip(half['levels'], (-1.4, 1.6, 4.8)):
            level['elevation'] = height
        self.assertFalse(N.number_from_street(half))

    def test_an_upper_floor_alone_keeps_its_number(self):
        for level in ({'index': 1, 'name': 'الدور الأول'}, {'index': 0, 'name': 'الدور الأول'}, {'index': 0, 'name': 'القبو'},
                      {'index': 1, 'elevation': 3.2}):
            model = {'levels': [dict(level, template='u')], 'floors': {'u': {'rooms': []}}}
            before = copy.deepcopy(model)
            self.assertFalse(N.number_from_street(model))
            self.assertEqual(model, before)

    def test_an_edit_keeps_the_numbers_of_the_saved_plan(self):
        model = counted_up(cellar(house()))
        self.assertEqual([l['index'] for l in U.validate(model, inherited_opening_ids={})['levels']], [0, 1, 2])

    def test_a_basement_an_edit_adds_goes_under_the_ground_floor(self):
        """«أضف قبوًا» answered with the basement as 0 and the house moved up one: the ground floor keeps 0. A saved
        plan that counts from its basement up keeps its own numbers."""
        def numbers(saved, change):
            staged, inherited, shown, _ = U.edit_request(U.validate(saved, inherited_opening_ids={}), [{'text': 'أضف قبوًا'}])
            out = U.edited(staged, inherited, shown, {'edit': change, 'copies': [], 'removed': []})
            return {l['template']: l['index'] for l in out['levels']}
        house_ids = {l['template']: l['id'] for l in U.validate(house())['levels']}
        store = dict(rooms(cellar(house()), 'basement')['store'], doors=[])
        self.assertEqual(numbers(house(), {'floors': {'basement': {'rooms': [store]}}, 'levels': [
            {'id': 'B1', 'index': 0, 'name': 'القبو', 'template': 'basement'}, {'id': house_ids['ground'], 'index': 1},
            {'id': house_ids['upper'], 'index': 2}]}), {'basement': -1, 'ground': 0, 'upper': 1})
        self.assertEqual(numbers(counted_up(cellar(house())), {'levels': [{'id': 'L0', 'name': 'قبو الخدمات'}]}),
                         {'basement': 0, 'ground': 1, 'upper': 2})

    def test_the_drawn_stairs_stay_on_their_storey_when_an_edit_adds_a_basement(self):
        """The checker, 26 Dec 2026: ACS's own drawn stairs, which the reply never touched, were moved one storey
        down with the numbers it wrote, and the edited plan could not be approved (STAIR_CONNECTION_STALE)."""
        def tall():
            model = house()
            model['levels'].append(dict(model['levels'][1], index=2, id='L2', name='الدور الثاني', elevation=6.4))
            return model
        store = [dict(r) for r in rooms(cellar(house()), 'basement').values()]
        for plan, stairs in ((house, 1), (tall, 2)):
            saved, report, _ = S.with_default_stairs(U.validate(plan()))
            self.assertEqual(report['generated_connections'], stairs)
            up = [{'id': level['id'], 'index': level['index'] + 1} for level in saved['levels']]
            higher = [dict(level, elevation=round(3.2 * level['index'], 2)) for level in up]
            for case, levels in (('as told', [{'index': -1, 'elevation': -3.2}]), ('from 0', [{'index': 0, 'elevation': -3.2}, *up]),
                                 ('from 0, heights too', [{'index': 0, 'elevation': 0}, *higher])):
                levels[0] = dict(levels[0], id='B1', name='القبو', template='basement')
                staged, inherited, shown, _ = U.edit_request(saved, [{'text': 'أضف قبوًا'}])
                out = U.edited(staged, inherited, shown, {'edit': {'floors': {'basement': {'rooms': copy.deepcopy(store)}},
                                                                   'levels': levels}, 'copies': [], 'removed': []})
                with self.subTest(storeys=len(up), reply=case):
                    self.assertEqual([l['index'] for l in out['levels']], [-1, *(l['index'] for l in saved['levels'])])
                    self.assertEqual([(c['source_level_index'], c['target_level_index']) for c in S.stair_connections(out)],
                                     [(n, n + 1) for n in range(-1, stairs)], 'and one is drawn down to the basement')
                    self.assertTrue(review(out)['can_approve'], messages(review(out)))

    def test_a_new_plan_that_counts_from_its_basement_keeps_its_drawn_stairs(self):
        """Its stairs say the numbers and the heights its storeys had, and so does the record of a floor
        copied for one storey: all of it moves with them."""
        model = cellar(house())
        model['levels'].append(dict(model['levels'][2], index=2, id='L2', name='الدور الثاني', elevation=6.4))
        model = S.with_default_stairs(U.validate(model))[0]
        for level in model['levels']:
            level['index'] += 1
            level['elevation'] = round(level['elevation'] + 3.2, 2)
            if 'stair_template_instance' in level:
                level['stair_template_instance']['level_index'] += 1
        for floor in model['floors'].values():
            for stair in (item['stair'] for r in floor['rooms'] for item in r['objects']):
                for key, by in (('source_level_index', 1), ('target_level_index', 1), ('source_elevation_m', 3.2), ('target_elevation_m', 3.2)):
                    stair[key] = round(stair[key] + by, 2)
        self.assertEqual([c['source_level_index'] for c in S.stair_connections(model)], [0, 1, 2])
        model = D.normalise_building(model)
        self.assertEqual([c['source_level_index'] for c in S.stair_connections(model)], [-1, 0, 1])
        self.assertTrue(review(model)['can_approve'], messages(review(model)))

    def test_a_ground_floor_named_for_admissions_is_not_sunk(self):
        """«القبول» holds the letters of «قبو»: an edit that gave a sound house's ground floor that name numbered it
        -1, put it 3.2 m down, and its upper floor was refused for having no door to the street."""
        saved = U.validate(house())
        staged, inherited, shown, _ = U.edit_request(saved, [{'text': 'سمّ الدور الأرضي دور القبول والتسجيل'}])
        out = U.edited(staged, inherited, shown, {'edit': {'levels': [{'id': 'L0', 'name': 'دور القبول والتسجيل'}]},
                                                  'copies': [], 'removed': []})
        self.assertEqual([(l['index'], l['elevation']) for l in out['levels']], [(0, 0.0), (1, 3.2)])
        self.assertTrue(review(out)['can_approve'], messages(review(out)))

    def test_the_report_names_the_storeys_as_the_sheets_do(self):
        """The designer writes both from one building.json: counted from its basement, with names in other letters,
        the table called the cellar «الدور الأرضي» beside sheets that call it «القبو»."""
        import json, os, subprocess, sys, tempfile
        import acs_designer_draw as KIT
        import acs_report_facts as R
        plan = counted_up(cellar(house()))
        for level, name in zip(plan['levels'], ('Basement', 'Ground', 'First')):
            level['name'] = name
        with tempfile.TemporaryDirectory() as out:
            path = os.path.join(out, 'building.json')
            Path(path).write_text(json.dumps(plan, ensure_ascii=False), encoding='utf-8')
            table = subprocess.run([sys.executable, str(ROOT / 'acs_report_facts.py'), '--markdown', path],
                                   capture_output=True, text=True, encoding='utf-8', check=True).stdout
            named = [name for name in re.findall(r'^### (.+)$', table, re.M) if name != 'ملخص المساحات']
            sheets = KIT.Design(copy.deepcopy(plan))
            self.assertEqual(sorted(named), sorted(N.storey_name(l, sheets.b['levels']) for l in sheets.b['levels']))
            self.assertIn('القبو', named)
            Path(out, 'report.md').write_text('## حقائق التصميم\n' + table, encoding='utf-8')
            self.assertEqual(R.check(out)['blocking'], [])
        self.assertEqual(R.mismatches(table, D.normalise_building(plan)), [])

    def test_one_picture_of_a_house_with_its_basement_is_numbered_from_the_street(self):
        import acs_plan_sources as S
        import acs_provider_budget as BUDGET
        from test_plan_source_upload import picture
        import base64, json
        seen = []

        def read(*_, **request):
            BUDGET.consume()
            seen.append(request['system_override'])
            return json.dumps(counted_up(cellar(house())), ensure_ascii=False)
        with mock.patch.object(U, 'call_llm', side_effect=read):
            plan = S.candidate('فيلا بقبو', [], 'A', 1, {'image': base64.b64encode(picture()).decode(),
                                                         'media_type': 'image/png', 'mode': 'preserve'})['building']
        self.assertEqual({l['template']: l['index'] for l in plan['levels']}, {'basement': -1, 'ground': 0, 'upper': 1})
        self.assertIn('والقبو تحته -1 ثم -2', seen[0])

    def test_the_designers_own_model_names_the_storeys_as_acs_keeps_them(self):
        """The viewer shows one storey by its node: L0 is the ground floor, never the basement."""
        import acs_designer_draw as KIT
        design = KIT.Design(counted_up(cellar(house())))
        self.assertEqual([(l['node'], l['template']) for l in design.levels],
                         [('B1', 'basement'), ('L0', 'ground'), ('L1', 'upper')])

    def test_who_draws_is_told_how_storeys_are_numbered(self):
        self.assertIn('a basement under it is B1, index -1, the next one down -2', D.SYSTEM)
        self.assertIn('والقبو تحته -1', U.SCHEMA_BRIEF)
        self.assertIn('والقبو تحته -1', U.OUTLINE_MSG)


class UnderTheNamedGroundFloor(unittest.TestCase):
    """The last look, 26 December 2026: a half basement or a service floor stored as storey 0 under a storey called
    «الدور الأرضي» was asked which of the two is at the street, though the plan's own names say it."""
    LOW = ('دور نصف أرضي', 'الدور النصفي', 'التسوية', 'دور الخدمات', 'الدور السفلي', 'بيسمنت', 'الأرضي السفلي',
           'Lower ground floor', 'الدور تحت مستوى الشارع')
    HEIGHTS = ((-1.5, 1.5, 4.7), (0, 3.2, 6.4), (None,) * 3)

    def over(self, name, heights=HEIGHTS[0], plan=house):
        """The house over a store called ``name``, counted from the store up."""
        model = counted_up(cellar(plan()), name=name, template='low')
        model['floors']['low'] = model['floors'].pop('basement')
        for level, height in zip(model['levels'], heights):
            level.pop('elevation', None)
            if height is not None:
                level['elevation'] = height
        return model

    def named(self, *names):
        return [{'index': i, 'name': name} for i, name in enumerate(names)]

    def test_its_name_answers_which_storey_is_at_the_street(self):
        for name in self.LOW:
            for heights in self.HEIGHTS:
                with self.subTest(name=name, heights=heights):
                    report = review(self.over(name, heights))
                    self.assertEqual(messages(report), [])
                    self.assertTrue(report['can_approve'], report['scopes'])
        self.assertEqual(messages(review(self.over('التسوية', plan=flats))), [])

    def test_a_new_plan_is_numbered_from_its_ground_floor(self):
        for bring in (D.normalise_building, U.validate):
            for heights, asked in zip(self.HEIGHTS, ([-1.5, 1.5, 4.7], [-3.2, 0, 3.2], None)):
                with self.subTest(by=bring.__name__, heights=heights):
                    levels = bring(self.over('دور نصف أرضي', heights))['levels']
                    self.assertEqual([(l['index'], l['name']) for l in levels],
                                     [(-1, 'دور نصف أرضي'), (0, 'الدور الأرضي'), (1, 'الدور الأول')])
                    if asked:
                        self.assertEqual([l['elevation'] for l in levels], asked)

    def test_one_reader_says_so(self):
        for names, under in ((('دور الخدمات', 'الدور الأرضي', 'الدور الأول'), {0}),
                             (('Service floor', 'Ground floor', 'First floor'), {0}),
                             (('التسوية', 'دور المواقف', 'الدور الأرضي'), {0, 1}),
                             (('دور نصف أرضي', 'الدور الأول'), set()),               # no storey named the ground floor
                             (('التسوية', 'دور المدخل', 'الدور العلوي'), set()),
                             (('المعرض', 'ميزانين الدور الأرضي'), set()),            # no ground floor: a storey over it
                             (('المخزن', 'المكاتب فوق الدور الأرضي'), set()),
                             (('دور المدخل', 'الدور الأرضي'), set()),                # both say they are at the street
                             (('الدور السفلي (على الشارع الخلفي)', 'الدور الأرضي'), set()),
                             (('الدور الأرضي', 'دور الخدمات'), set())):
            with self.subTest(names=names):
                levels = self.named(*names)
                self.assertEqual(N.under_street(levels), under)
                self.assertEqual([N.below_grade(l, levels) for l in levels], [at in under for at in range(len(names))])
                self.assertEqual([B.storey_kind({'levels': levels}, l) == 'basement' for l in levels],
                                 [at in under for at in range(len(names))])
        tied = [{'index': 0, 'name': 'التسوية', 'elevation': 0.0}, {'index': 1, 'name': 'الدور الأرضي', 'elevation': 0.0}]
        self.assertEqual(N.under_street(tied), set(), 'its height says it is no lower')

    def test_the_words_the_question_asks_for_answer_it(self):
        """«الدور الأرضي تحت مستوى الشارع، والمدخل من الدور الأول», in whatever the edit writes them."""
        from test_way_in_and_falls import on_a_slope
        asked, = messages(review(on_a_slope()))
        self.assertIn('تحت مستوى الشارع', asked)
        for name in ('الدور الأرضي (تحت مستوى الشارع)', 'الدور السفلي تحت مستوى الشارع', 'دور تحت الشارع'):
            model = on_a_slope()
            model['levels'][0]['name'] = name
            with self.subTest(name=name):
                self.assertEqual(messages(review(model)), [])

    def entered_low(self, name, role='entrance', width=1.2, heights=HEIGHTS[0]):
        """The house whose only street door is in the storey under its ground floor."""
        model = self.over(name, heights)
        at = model['floors']['low']['rooms']
        store = next(r for r in at if r['id'] == 'store')
        street = next(s for s in 'NSEW' if A.entrance_wall(store, at) and A.entrance_wall(store, at)[0] == s)
        store.update(role=role, name='بهو المدخل')
        store['doors'].append(door(street, 1.0, width))
        for r in model['floors']['ground']['rooms']:
            r['doors'] = [d for d in r['doors'] if not any(d is o for o in A.outside_doors(r, model['floors']['ground']['rooms']))]
        return model

    def test_a_house_entered_from_the_storey_under_it_has_its_entrance(self):
        """The only street door is in «التسوية», on the lower street: no door is asked of the ground floor. A door
        into a storey called «قبو» opens onto the ground, and a bathroom's or a garage's lets nobody in."""
        for down in (0, 1):
            def lower(*said):
                model = self.entered_low(*said)
                for level in model['levels']:
                    level['index'] -= down
                return model
            with self.subTest(numbered_from_the_ground_floor=bool(down)):
                report = review(lower('التسوية'))
                self.assertEqual(messages(report), [])
                self.assertTrue(report['can_approve'], report['scopes'])
                for model in (lower('قبو الخدمات'), lower('التسوية', 'bathroom', 1.0), lower('التسوية', 'garage', 1.2)):
                    self.assertIn('NO_EXTERIOR_DOOR', codes(review(model)))

    def test_its_sheets_show_the_entrance_the_review_names(self):
        """Its storeys were counted from «الدور الأرضي» and «التسوية» put 3.2 m under the yard: no arrow on the site
        plan, no door on the façade, while the review said that the house is entered from there."""
        import acs_designer_draw as KIT
        for heights in self.HEIGHTS:
            for down in (0, 1):
                model = self.entered_low('التسوية', heights=heights)
                for level in model['levels']:
                    level['index'] -= down
                stated = [(l['index'], l.get('elevation')) for l in model['levels']]
                with self.subTest(heights=heights, numbered_from_the_ground_floor=bool(down)):
                    for bring in (D.normalise_building, U.validate):
                        self.assertEqual([(l['index'], l.get('elevation')) for l in bring(copy.deepcopy(model))['levels']], stated)
                    kit = KIT.Design(copy.deepcopy(model))
                    level, opening, outward = kit.main_entrance()
                    self.assertEqual((level['template'], outward), ('low', KIT.OUTWARD[opening['edge']]))
                    self.assertAlmostEqual(kit.ground, min(0.0, level['elev']) - 0.15, msg='the yard is at its door')
                    drawn = [unicodedata.normalize('NFKC', t.get_text())[::-1] for t in KIT.site_sheet(kit, 'A-100').ax.texts]
                    self.assertIn('المدخل', drawn)              # the word beside the arrow, as shaped for the page
                    door_at = {'x': opening['c'], 'z': opening['fixed']} if opening['axis'] == 'x' else {
                        'x': opening['fixed'], 'z': opening['c']}
                    camera = next(c for c in KIT.build_model(kit).cameras if c[0] == 'CAM_02_المدخل')
                    self.assertAlmostEqual(camera[2][0], door_at['x'], msg='the entrance camera looks at the door')
                    self.assertAlmostEqual(camera[2][2], door_at['z'])
        for name, role, width in (('التسوية', 'garage', 1.2), ('قبو الخدمات', 'entrance', 1.2)):
            levels = D.normalise_building(self.entered_low(name, role, width, self.HEIGHTS[1]))['levels']
            self.assertEqual([(l['index'], l['elevation']) for l in levels], [(-1, -3.2), (0, 0), (1, 3.2)], name)

    def test_a_written_edit_moves_none_of_its_storeys(self):
        """A street door added to the ground floor of the house entered from «التسوية» changes no storey's number or
        height, and a basement added under it is -1 with the entered storey still 0."""
        saved = U.validate(self.entered_low('التسوية', heights=self.HEIGHTS[1]))
        numbers = lambda plan: {l['name']: (l['index'], l['elevation']) for l in plan['levels']}
        def edit(asked, change):
            staged, inherited, shown, _ = U.edit_request(copy.deepcopy(saved), [{'text': asked}])
            return U.edited(staged, inherited, shown, {'edit': change, 'copies': [], 'removed': []})
        hall = rooms(house(), 'ground')['hall']
        out = edit('أضف بابًا للدور الأرضي من الشارع', {'floors': {'ground': {'rooms': [{'id': 'hall', 'doors': hall['doors']}]}}})
        self.assertTrue(A.exit_doors(out['floors']['ground']['rooms']))
        self.assertEqual(numbers(out), numbers(saved))
        store = dict(rooms(cellar(house()), 'basement')['store'], id='pump', name='مستودع', doors=[])
        out = edit('أضف قبوًا', {'floors': {'under': {'rooms': [store]}}, 'levels': [
            {'id': 'B1', 'index': 0, 'name': 'القبو', 'template': 'under'},
            *({'id': l['id'], 'index': l['index'] + 1} for l in saved['levels'])]})
        self.assertEqual({name: index for name, (index, _) in numbers(out).items()},
                         {'القبو': -1, 'التسوية': 0, 'الدور الأرضي': 1, 'الدور الأول': 2})

    def test_he_is_not_told_that_the_storey_he_named_was_not_asked_for(self):
        told = lambda name, brief: [f['ar'] for f in Z.storey_findings(self.over(name), brief) if f['code'] == 'UNASKED_BASEMENT']
        self.assertEqual(told('التسوية', 'فيلا دورين وتسوية'), [])
        self.assertEqual(told('دور الخدمات', 'فيلا من دورين مع دور خدمات تحتهما'), [])
        self.assertIn('(التسوية)', told('التسوية', 'فيلا دورين')[0])
        self.assertTrue(told('التسوية', 'فيلا دورين بدون تسوية'))
        self.assertTrue(told('دور الخدمات', 'فيلا دورين وفيها غرفة خدمات'))
        self.assertNotIn('الأرضي', told('Service floor', 'فيلا دورين')[0])


class PlotRulesOverACellar(unittest.TestCase):
    def told(self, plan, brief):
        found = P.check(plan, rules(plan, brief))
        return sorted({i['code'] for part in found for i in part})

    def test_the_same_notes_with_and_without_it(self):
        for plan, brief in ((house, 'فيلا'), (flats, 'عمارة شقق')):
            with self.subTest(plan=plan.__name__):
                self.assertEqual(self.told(cellar(plan()), brief), self.told(plan(), brief))
                self.assertNotIn('PLOT_UPPER_EXTERIOR_DOOR', self.told(cellar(plan()), brief))

    def test_the_free_repair_keeps_the_street_door(self):
        for plan, brief in ((house, 'فيلا'), (flats, 'عمارة شقق')):
            model = cellar(plan())
            before = copy.deepcopy(model)
            self.assertEqual(G._void_doors(model, rules(model, brief), None), 0)
            self.assertEqual(model['floors'], before['floors'], plan.__name__)

    def test_the_cars_stand_before_the_ground_floor(self):
        yard = lambda plan: [r['rect'].__setitem__(1, r['rect'][1] + 6) for f in plan['floors'].values() for r in f['rooms']]
        plain, over = house(), cellar(house())
        for plan in (plain, over):
            plan['site'] = {'w': 24, 'd': 22}
            yard(plan)
        rows = [{'metric': 'site_width_m', 'expected': 24}, {'metric': 'site_depth_m', 'expected': 22}]
        front = P.resolve({'streets': ['N'], 'setbacks_m': {'N': 6, 'S': 0, 'E': 0, 'W': 0}}, 'فيلا', rows)
        self.assertGreater(P.parking_capacity(plain, front), 0)
        self.assertEqual(P.parking_capacity(over, front), P.parking_capacity(plain, front))


class TypeRulesOverACellar(unittest.TestCase):
    def shop(self):
        ground = [room('lobby', 'residential_lobby', [0, 0, 4, 4], door('N', 2), door('S', 2), name='مدخل المكاتب'),
                  room('stair_g', 'stairs', [0, 4, 4, 5], door('N', 2), name='الدرج', core_id='s1'),
                  room('shop', 'shop', [4, 0, 8, 9], door('N', 4), name='المحل')]
        upper = [room('stair_u', 'stairs', [0, 4, 4, 5], door('N', 2), name='الدرج', core_id='s1'),
                 room('land', 'corridor', [0, 0, 4, 4], door('S', 2), door('E', 2), name='الموزع'),
                 room('office', 'office', [4, 0, 8, 9], door('W', 2), name='المكاتب')]
        return building([(0, 'ground', ground), (1, 'upper', upper)], kind='retail')

    def test_the_shop_rules_find_the_entrance_of_the_storeys_above(self):
        told = lambda plan: sorted(f['code'] for part in RETAIL.check(plan) for f in part if f['code'].startswith('RETAIL'))
        self.assertNotIn('RETAIL_NO_SEPARATE_ENTRANCE', told(self.shop()))
        self.assertEqual(told(cellar(self.shop())), told(self.shop()))
        shut = cellar(self.shop())
        rooms(shut, 'ground')['lobby']['role'] = 'storage'
        self.assertIn('RETAIL_NO_SEPARATE_ENTRANCE', told(shut))

    def test_the_mosque_rules_find_the_womens_own_way_up(self):
        ground = [room('hall', 'prayer_hall', [4, 0, 8, 9], door('S', 4), name='المصلى'),
                  room('w_in', 'women_entrance', [0, 0, 4, 4], door('N', 2), door('S', 2), name='مدخل النساء'),
                  room('stair_g', 'stairs', [0, 4, 4, 5], door('N', 2), name='درج النساء', core_id='s1')]
        upper = [room('women', 'women_prayer_hall', [4, 0, 8, 9], door('W', 2), name='مصلى النساء'),
                 room('land', 'corridor', [0, 0, 4, 4], door('S', 2), door('E', 2), name='الموزع'),
                 room('stair_u', 'stairs', [0, 4, 4, 5], door('N', 2), name='درج النساء', core_id='s1')]
        plan = building([(0, 'ground', ground), (1, 'upper', upper)], kind='mosque')
        told = lambda model: [f['code'] for part in MOSQUE.check(model, {'qibla_edge': 'N'}) for f in part
                              if f['code'] == 'MOSQUE_WOMEN_ROUTE']
        self.assertEqual(told(plan), [])
        self.assertEqual(told(cellar(plan)), [])

    def test_a_cellar_is_named_by_the_owners_word(self):
        """A type note calls it «القبو», not «الدور -1»."""
        plan = with_basement(self.shop(), room('store', 'storage', [4, 0, 8, 9], door('W', 2), name='مخزن'),
                             room('b_land', 'corridor', [0, 0, 4, 4], door('E', 2), name='ممر'))
        said = [f['message'] for f in C.core_findings(plan)]
        self.assertTrue([m for m in said if 'القبو' in m], said)
        self.assertFalse([m for m in said if '-1' in m], said)


if __name__ == '__main__':
    unittest.main()
