"""Which storey is the ground floor: the one entered from the street, never a basement under it.

Audit of 25 December 2026: with a cellar under part of a villa every ground-floor room beside it was told
to hang in the air, the street door was told to open onto the void, the free repair took it away, the car
stalls were measured on the cellar's walls, and the shop and mosque rules looked for their entrance in
the cellar. One reading serves every check now (acs_residential_access.street_index).

Run: PYTHONPATH=.:tests/remediation python3 tests/remediation/test_ground_storey.py
"""
import copy
import re
import unittest
from pathlib import Path

import acs_plot_rules as P
import acs_residential_access as A
import acs_residential_generation as G
import acs_typology_common as C
import acs_typology_mosque as MOSQUE
import acs_typology_retail as RETAIL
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
            self.assertEqual(len(re.findall(r'def street_index', text)), int(name == 'acs_storey_names.py'), name)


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
