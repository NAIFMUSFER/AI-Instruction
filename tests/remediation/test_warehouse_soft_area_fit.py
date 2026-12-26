#!/usr/bin/env python3
import copy, unittest
import warehouse_planning as WP
from acs_plan_review import PlanError
from warehouse_program_feasibility import generated_indoor_area
from warehouse_soft_area_fit import fit_soft_area, fit_to_land


def model():
    return {'site':{'w':50.0,'d':100.0},'floor_height':8.0,'wall_h':7.5,'wall_t':0.2,
      'levels':[{'id':'L0','index':0,'template':'ground','elevation':0.0}],
      'floors':{'ground':{'rooms':[
        {'id':'storage','role':'storage','rect':[0,0,40,50]},
        {'id':'receiving','role':'receiving','rect':[0,0,20,20]},
        {'id':'admin','role':'admin','rect':[0,0,10,20]}]}},'meta':{'type':'warehouse'}}

class Fit(unittest.TestCase):
 def test_soft_2600_fits_2000_without_identity_loss(self):
    b=model(); out=fit_soft_area(b,[],2000)
    self.assertLessEqual(generated_indoor_area(out),2000.1)
    self.assertEqual([(r['id'],r['role']) for r in b['floors']['ground']['rooms']],[(r['id'],r['role']) for r in out['floors']['ground']['rooms']])
    self.assertEqual(out['meta']['acs_stage_diagnostics'][-1]['code'],'WAREHOUSE_SOFT_AREA_FIT')
 def test_confirmed_role_minimum_survives(self):
    q=[{'id':'req-storage','metric':'min_space_area_by_role_m2','role':'storage','expected':1500,'confirmed':True}]
    out=fit_soft_area(model(),q,2000); storage=next(r for r in out['floors']['ground']['rooms'] if r['role']=='storage')
    self.assertGreaterEqual(storage['rect'][2]*storage['rect'][3],1499.9)
    self.assertIn('req-storage',out['meta']['acs_stage_diagnostics'][-1]['requirement_ids'])
 def test_hard_minima_over_target_fail_without_mutation(self):
    b=model(); before=copy.deepcopy(b); q=[{'id':'r','metric':'min_space_area_by_role_m2','role':'storage','expected':2100,'confirmed':True}]
    with self.assertRaises(PlanError) as c: fit_soft_area(b,q,2000)
    self.assertEqual(c.exception.code,'INFEASIBLE_HARD_PROGRAM'); self.assertEqual(b,before)
 def test_no_target_is_byte_equivalent_object(self):
    b=model(); self.assertIs(fit_soft_area(b,[],None),b)

class OccupiedAreaContract(unittest.TestCase):
    @staticmethod
    def warehouse():
        candidate = model()
        room = candidate["floors"]["ground"]["rooms"][0]
        room.update(rect=[0, 0, 10, 8], walls="none",
                    points=[{"id": "L", "type": "light", "x": 2, "z": 2}],
                    # FB-01: the interim exit gate holds approval of a warehouse with no
                    # personnel exit (WAREHOUSE_NO_PERSONNEL_EXIT).
                    doors=[{"id": "staff_exit", "edge": "W", "offset": 2, "width": 1.0, "height": 2.1,
                            "material": "steel"}])
        candidate["floors"]["ground"]["rooms"] = [room]
        return candidate

    def test_fitted_dimensions_satisfy_confirmed_area_in_approval(self):
        from acs_plan_bridge import existing_geometry_verifier
        from acs_plan_review import PlanWorkspace
        for target in (63, 63.12345678, 79.9999995):
            with self.subTest(target=target):
                evidence = str(target)
                requirements = [{"id": "area", "metric": "building_target_area_m2",
                                 "expected": target, "source": "requested", "evidence": evidence}]
                fitted = fit_soft_area(self.warehouse(), requirements, target)
                workspace = PlanWorkspace(existing_geometry_verifier)
                revision = workspace.propose(fitted, brief=evidence, requirements=requirements,
                                             expected_head=None, note="synthetic fitted warehouse")
                review = workspace.review(revision.id)
                self.assertTrue(review["can_approve"], review["issues"])
                workspace.approve(revision.id, expected_head=revision.id, confirmed=True,
                                  acknowledge_concept_only=True, actor_label="synthetic reviewer")

    def test_role_minimum_uses_the_same_precision_as_the_building_target(self):
        from acs_plan_review import _program
        target = 63.12345625
        evidence = str(target)
        rows = [
            {"id": "area", "metric": "building_target_area_m2", "expected": target,
             "source": "requested", "evidence": evidence},
            {"id": "storage", "metric": "min_space_area_by_role_m2", "role": "storage",
             "expected": target, "source": "requested", "evidence": evidence},
        ]
        fitted = fit_soft_area(self.warehouse(), rows, target)
        self.assertEqual(_program(fitted, evidence, rows), [])

    def test_explicit_roof_does_not_reduce_occupied_area_budget(self):
        candidate = self.warehouse()
        candidate["levels"].extend([
            {"index": 1, "template": "ground", "elevation": 8},
            {"index": 2, "template": "deck", "kind": "roof", "elevation": 16},
        ])
        candidate["floors"]["deck"] = {"rooms": [{"id": "deck", "rect": [0, 0, 10, 8]}]}
        self.assertEqual(generated_indoor_area(candidate), 160)
        self.assertIs(fit_soft_area(candidate, [], 160), candidate)
        fitted = fit_soft_area(candidate, [], 120)
        self.assertAlmostEqual(generated_indoor_area(fitted), 120, places=8)
        self.assertEqual(fitted["floors"]["deck"], candidate["floors"]["deck"])

    def test_partial_or_invalid_levels_cannot_establish_total_area(self):
        from acs_plan_scorecard import measure_plan
        for extra in ({"index": 1, "template": "missing"}, {"index": 0, "template": "ground"}):
            with self.subTest(level=extra):
                candidate = self.warehouse()
                candidate["levels"].append(extra)
                self.assertIsNone(generated_indoor_area(candidate))
                self.assertIsNone(measure_plan(candidate)["metrics"]["space_rect_area_m2"])


def neighbours():
    """One building of six rooms, walls shared: docks before, the office block at one end."""
    rows = [('sto', 'storage', [5, 40, 40, 30], 'none'), ('rec', 'receiving', [5, 28, 24, 12], 'none'),
            ('shp', 'shipping', [29, 28, 16, 12], 'none'), ('off', 'office', [45, 28, 8, 20], 'full'),
            ('co', 'corridor', [45, 48, 8, 2], 'none'), ('wc', 'staff', [45, 50, 8, 4], 'full'),
            ('sp', 'storage', [45, 54, 8, 16], 'none')]
    return {'site': {'w': 60.0, 'd': 80.0}, 'floor_height': 8.0, 'wall_h': 7.5, 'wall_t': 0.3,
            'levels': [{'id': 'L0', 'index': 0, 'template': 'ground', 'elevation': 0.0}],
            'floors': {'ground': {'rooms': [{'id': i, 'role': role, 'name': i, 'rect': [float(v) for v in rect], 'walls': walls}
                                            for i, role, rect, walls in rows]}}, 'meta': {'type': 'warehouse'}}


def minimum(role, m2):
    return {'id': 'least-' + role, 'metric': 'min_space_area_by_role_m2', 'role': role, 'expected': m2, 'confirmed': True}


def rects(plan):
    return {r['id']: r['rect'] for r in plan['floors']['ground']['rooms']}


def intents(**doors):
    return [{'template': 'ground', 'room': room, 'edge': 'N', 'count': n} for room, n in doors.items()]


class OneBuilding(unittest.TestCase):
    """Each room was scaled alone round its own corner, so the building came back in pieces."""

    SHARED = [('sto', 'rec', 1), ('sto', 'shp', 1), ('rec', 'shp', 0), ('shp', 'off', 0), ('off', 'co', 1),
              ('co', 'wc', 1), ('wc', 'sp', 1), ('sto', 'sp', 0)]

    def one(self, plan):
        now = rects(plan)
        for a, b, axis in self.SHARED:
            (low, high) = sorted((now[a], now[b]), key=lambda r: r[axis])
            self.assertAlmostEqual(low[axis] + low[axis + 2], high[axis], places=6, msg=(a, b))
        self.assertFalse(WP.overlaid(plan))
        return now

    def test_the_stated_area_is_met_and_walls_stay_shared(self):
        drawn = generated_indoor_area(neighbours())
        for target in (drawn * 0.7, drawn * 0.9, drawn * 1.1, drawn * 1.3):
            with self.subTest(target=round(target)):
                out = fit_soft_area(neighbours(), [], target)
                self.one(out)
                self.assertAlmostEqual(generated_indoor_area(out), target, places=6)

    def test_the_halls_take_the_change_before_the_small_rooms(self):
        before, out = rects(neighbours()), fit_soft_area(neighbours(), [], 1200)
        now = self.one(out)
        share = lambda k: now[k][2] * now[k][3] / (before[k][2] * before[k][3])
        self.assertGreaterEqual(share('off'), 1200 / generated_indoor_area(neighbours()) / 1.25 - 1e-6)
        self.assertLess(share('sto'), 0.8)

    def test_a_washroom_and_a_stair_keep_the_size_they_were_drawn_with(self):
        plan = neighbours()
        plan['floors']['ground']['rooms'][5]['role'] = 'bathroom'
        plan['floors']['ground']['rooms'][4].update(role='stairs', name='الدرج')
        now = self.one(fit_soft_area(plan, [], 1250))
        self.assertAlmostEqual(now['wc'][2], 8, places=6)
        self.assertAlmostEqual(now['wc'][3], 4, places=6)
        self.assertAlmostEqual(now['co'][3], 2, places=6)

    def test_a_confirmed_minimum_is_met_whatever_the_limits(self):
        out = fit_soft_area(neighbours(), [minimum('office', 260), minimum('staff', 60)], None)
        now = self.one(out)
        self.assertGreaterEqual(now['off'][2] * now['off'][3], 260 - 1e-6)
        self.assertGreaterEqual(now['wc'][2] * now['wc'][3], 60 - 1e-6)

    def test_a_minimum_and_the_stated_area_hold_together(self):
        out = fit_soft_area(neighbours(), [minimum('receiving', 420)], 1500)
        now = self.one(out)
        self.assertGreaterEqual(now['rec'][2] * now['rec'][3], 420 - 1e-6)
        self.assertAlmostEqual(generated_indoor_area(out), 1500, places=6)

    def test_a_plan_nothing_fits_is_not_bent(self):
        b = neighbours()
        self.assertIsNone(fit_soft_area(b, [], None, [(0, 45, 53, None, 4.0)]))        # half the office's width
        self.assertEqual(b, neighbours())

    def test_a_slot_nobody_walks_through_is_closed(self):
        plan = neighbours()
        for r in plan['floors']['ground']['rooms']:
            if r['id'] in ('off', 'co', 'wc', 'sp'):
                r['rect'][0] += 0.3          # a gap of 30 cm between the halls and the office block
        self.one(fit_soft_area(plan, [], 1500))

    def test_the_step_a_court_is_drawn_away_by_is_no_slot(self):
        """26 Dec 2026: a court drawn 0.5 m from the hall was pulled against its wall, and the docks lost it."""
        for role in ('courtyard', 'canopy', 'portico', 'ramp'):
            for target in (1500, 2300):
                with self.subTest(role=role, target=target):
                    plan = neighbours()
                    room = next(r for r in plan['floors']['ground']['rooms'] if r['id'] == 'sp')
                    room.update(role=role, rect=[45.5, 54.5, 7.5, 15.5])
                    now = rects(fit_soft_area(plan, [], target))
                    self.assertGreater(now['sp'][0] - now['sto'][0] - now['sto'][2], .2)
                    self.assertGreater(now['sp'][1] - now['wc'][1] - now['wc'][3], .2)

    def test_a_passage_left_open_stays_wide_enough_to_walk_through(self):
        plan = neighbours()
        for r in plan['floors']['ground']['rooms']:
            if r['id'] in ('off', 'co', 'wc', 'sp'):
                r['rect'][0] += 1.2
        now = rects(fit_soft_area(plan, [], 1200))
        self.assertGreaterEqual(now['off'][0] - (now['sto'][0] + now['sto'][2]), WP.SLOT_M - 1e-6)


class OnItsLand(unittest.TestCase):
    """fit_to_land: the area, the docks, the truck court and the setbacks together."""

    def laid(self, plan, requirements, target=None, setbacks=None, truck=16.5, **doors):
        out = fit_to_land(plan, requirements, target, intents=intents(**doors), setbacks=setbacks, court=35.0, truck=truck)
        self.assertIsNotNone(out)
        plan, notes = out if isinstance(out, tuple) else (out, [])
        placed, more = WP.layout_docks(plan, requirements, intents(**doors))
        return placed, plan['meta'].get('assumptions', []) + list(notes) + list(more)

    def test_the_dock_wall_grows_for_the_doors_it_was_meant_for(self):
        rows = [{'id': 'd', 'metric': 'dock_count', 'expected': 13, 'confirmed': True, 'source': 'requested', 'evidence': '13'}]
        plan, _ = self.laid(neighbours(), rows, rec=9, shp=4)
        self.assertEqual((WP.dock_doors(plan), WP.docks_not_fitting(plan)), (13, []))
        self.assertGreaterEqual(rects(plan)['rec'][2], 9 * WP.DOCK_PITCH_MIN)

    def test_the_building_leaves_the_stated_setbacks_and_a_trucks_length(self):
        from acs_brief_check import setbacks as measured
        plan = neighbours()
        plan['site'] = {'w': 56.0, 'd': 66.0}
        for r in plan['floors']['ground']['rooms']:
            r['rect'][1] -= 6
        stated = {'E': 3.0, 'W': 3.0, 'S': 3.0}
        out, _ = self.laid(plan, [], setbacks=stated, rec=3, shp=2)
        out, _ = WP.place_for_truck_court(out, [], court=35.0, setbacks=stated)
        for edge, least in stated.items():
            self.assertGreaterEqual(measured(out)[edge], least - 1e-6, edge)
        for room in out['floors']['ground']['rooms']:
            for dock in room.get('docks') or []:
                self.assertGreaterEqual(WP.court_depth(room, dock['edge'], out['site']), 16.5 - 1e-6)

    def test_an_area_its_land_cannot_hold_is_said_and_the_truck_kept(self):
        plan, notes = self.laid(neighbours(), [], target=3900, rec=3, shp=2)
        self.assertLess(generated_indoor_area(plan), 3900)
        said = [n for n in notes if 'مساحة المبنى المطلوبة' in n]
        self.assertEqual(len(said), 1, notes)
        self.assertIn('3900 م²', said[0])

    def test_the_canopies_outside_are_part_of_the_stated_area(self):
        """The halls are fitted to what the canopies outside leave of the stated area, and the note names the stated one."""
        for target, said in ((2000, 'تبلغ مساحة المبنى 2000 م² المطلوبة'), (4200, 'مساحة المبنى المطلوبة 4200 م²')):
            with self.subTest(target=target):
                plan, why = fit_to_land(neighbours(), [], target, intents=intents(rec=3, shp=2), court=35.0, truck=16.5, outside=300.0)
                area = generated_indoor_area(plan)
                self.assertTrue(abs(area - 1700) < .1 if target == 2000 else area < 3900, area)
                notes = plan['meta'].get('assumptions', []) + why
                self.assertTrue([n for n in notes if said in n], notes)
                if target == 4200:
                    self.assertIn('والمرسوم %s م²' % WP._fmt(area + 300), ' '.join(notes))

    def test_docks_no_wall_of_the_land_holds_are_said(self):
        rows = [{'id': 'd', 'metric': 'dock_count', 'expected': 30, 'confirmed': True, 'source': 'requested', 'evidence': '30'}]
        plan, notes = self.laid(neighbours(), rows, rec=20, shp=10)
        self.assertLess(WP.dock_doors(plan), 30)
        self.assertEqual(WP.docks_not_fitting(plan), [])
        self.assertEqual(len([n for n in notes if n.startswith('تنبيه: عدد الأرصفة المؤكد 30، ووضع النظام منها %d'
                                                               % WP.dock_doors(plan))]), 1, notes)

    def test_a_plan_that_holds_everything_already_is_left_as_drawn(self):
        plan, _ = self.laid(neighbours(), [], rec=3, shp=2)
        self.assertEqual(rects(plan), rects(neighbours()))


if __name__=='__main__': unittest.main()
