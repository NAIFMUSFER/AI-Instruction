"""Warehouse planning: dock layout, truck court, cited review notes and the planner policy.

Synthetic models and a mocked SDK only; no network and no paid provider call.
    PYTHONPATH=. python tests/remediation/test_warehouse_planning.py
"""
import copy
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests' / 'remediation'))
import acs_life_safety as LS
import acs_plan_chunks as PC
import acs_understand as U
import acs_workspace_service as S
import warehouse_planning as WP
from acs_brief_check import setbacks as measured_setbacks, stated_setbacks
from acs_plan_overlap_repair import POSITION_REPAIR_SYSTEM, repair_overlap
from acs_plan_review import PlanWorkspace, _geometry
from acs_plan_scorecard import measure_plan
from acs_warehouse_generation import PLANNING_SYSTEM, STAIR_ENTRY_TEXT
from test_audit_backend_provider import provider

BRIEF = ('مستودع توزيع في الرياض على أرض 80×120 م، الارتفاع الصافي 11 م. الاستلام من الجهة الشمالية '
         'فيه 4 أرصفة، ثم تخزين بالتات، ومنطقة تجهيز الشحن، و4 أرصفة صادر من الجهة الشمالية، ومكتب.')


def req(metric, expected, **extra):
    return dict({'id': metric, 'metric': metric, 'expected': expected, 'source': 'requested',
                 'evidence': 'synthetic', 'confirmed': True}, **extra)


def model(site=(80, 120), rooms=None, wall_h=11.0):
    """A U-flow warehouse: dock zones on the north wall, office on the south."""
    rows = rooms or [
        ('receiving', [0, 40, 40, 18]), ('shipping', [40, 40, 40, 18]),
        ('storage', [0, 58, 80, 40]), ('office', [0, 98, 20, 10]), ('packing', [20, 98, 60, 10])]
    return {'meta': {'type': 'warehouse'}, 'site': {'w': site[0], 'd': site[1]},
            'floor_height': wall_h + 1, 'wall_h': wall_h, 'wall_t': 0.3,
            'levels': [{'id': 'L0', 'index': 0, 'template': 'ground'}],
            'floors': {'ground': {'rooms': [
                {'id': rid, 'name': rid, 'role': rid, 'rect': list(rect), 'walls': 'full' if rid == 'office' else 'none'}
                for rid, rect in rows]}}}


def rooms(building):
    return {r.get('id'): r for r in building['floors']['ground']['rooms']}


def codes(notes):
    return [n['code'] for n in notes]


class DockLayout(unittest.TestCase):
    def test_confirmed_total_without_intents_is_split_and_measured_exactly(self):
        out, notes = WP.layout_docks(model(), [req('dock_count', 8)], [])
        r = rooms(out)
        self.assertEqual([(d['edge'], d['count']) for d in r['receiving']['docks']], [('N', 4)])
        self.assertEqual([(d['edge'], d['count']) for d in r['shipping']['docks']], [('N', 4)])
        for room in (r['receiving'], r['shipping']):
            dock = room['docks'][0]
            self.assertEqual((dock['id'], dock['width'], dock['height'], dock['pitch']), ('dock-n', 3.0, 3.0, 4.0))
            first, last = dock['offset'], dock['offset'] + dock['pitch'] * (dock['count'] - 1)
            self.assertGreaterEqual(first - dock['width'] / 2, 0)
            self.assertLessEqual(last + dock['width'] / 2, room['rect'][2])
        self.assertEqual(measure_plan(out)['metrics']['dock_count'], 8)
        self.assertEqual(len(notes), 2)
        self.assertTrue(all(n.startswith('افتراض:') for n in notes))
        self.assertEqual(out['meta']['acs_stage_diagnostics'][-1]['placed'], 8)

    def test_planner_intents_win_and_are_trimmed_or_topped_up_to_the_confirmed_total(self):
        intents = [{'template': 'ground', 'room': 'receiving', 'edge': 'N', 'count': 6},
                   {'template': 'ground', 'room': 'shipping', 'edge': 'N', 'count': 4}]
        out, _ = WP.layout_docks(model(), [req('dock_count', 8)], intents)
        self.assertEqual(measure_plan(out)['metrics']['dock_count'], 8)
        self.assertEqual(rooms(out)['receiving']['docks'][0]['count'], 4)
        out, _ = WP.layout_docks(model(), [req('dock_count', 12)], intents[:1])
        self.assertEqual(measure_plan(out)['metrics']['dock_count'], 12)
        self.assertEqual(rooms(out)['receiving']['docks'][0]['count'], 10)  # capacity of 40 m at 3.66 m
        out, _ = WP.layout_docks(model(), [req('min_dock_count', 3)], intents)
        self.assertEqual(measure_plan(out)['metrics']['dock_count'], 10)  # a minimum never trims
        out, _ = WP.layout_docks(model(), [], intents)
        self.assertEqual(measure_plan(out)['metrics']['dock_count'], 10)  # no requirement: as planned

    def test_a_long_wall_takes_more_than_twenty_four_doors_in_one_even_row(self):
        """24 is what one group holds, not what a wall holds: 40 doors were cut to 24."""
        plan = {'meta': {'type': 'warehouse'}, 'site': {'w': 170.0, 'd': 110.0}, 'wall_t': 0.3, 'wall_h': 9.0,
                'levels': [{'id': 'L0', 'index': 0, 'template': 'g'}],
                'floors': {'g': {'rooms': [{'id': 'rec', 'role': 'receiving', 'rect': [5, 40, 160, 18], 'walls': 'none'},
                                           {'id': 'sto', 'role': 'storage', 'rect': [5, 58, 160, 40], 'walls': 'none'}]}}}
        for planned in (40, 24):
            out, notes = WP.layout_docks(plan, [req('dock_count', 40)],
                                         [{'template': 'g', 'room': 'rec', 'edge': 'N', 'count': planned}])
            groups = out['floors']['g']['rooms'][0]['docks']
            self.assertEqual([(d['id'], d['count']) for d in groups], [('dock-n', 24), ('dock-n-2', 16)])
            self.assertAlmostEqual(groups[1]['offset'], groups[0]['offset'] + 24 * groups[0]['pitch'], places=3)
            self.assertEqual((WP.dock_doors(out), WP.docks_not_fitting(out)), (40, []))
            self.assertFalse([n for n in notes if n.startswith('تنبيه')], notes)

    def test_intent_on_an_interior_wall_moves_to_the_exterior_wall(self):
        intents = [{'template': 'ground', 'room': 'receiving', 'edge': 'S', 'count': 3}]
        out, _ = WP.layout_docks(model(), [], intents)
        self.assertEqual(rooms(out)['receiving']['docks'][0]['edge'], 'N')

    def test_short_frontage_is_reported_never_squeezed_below_twelve_foot_centres(self):
        out, notes = WP.layout_docks(model(), [req('dock_count', 30)], [])
        docks = [d for r in rooms(out).values() for d in r.get('docks', [])]
        self.assertEqual(sum(d['count'] for d in docks), 20)
        self.assertTrue(all(d['pitch'] >= WP.DOCK_PITCH_MIN for d in docks))
        self.assertTrue(any(n.startswith('تنبيه:') and '30' in n for n in notes))
        advice = WP.check(out, [req('dock_count', 30)])
        self.assertIn('WAREHOUSE_DOCK_FRONTAGE_SHORT', codes(advice))

    def test_a_planner_count_over_a_short_face_is_held_to_its_capacity(self):
        # Review 25 (G09): 8 docks planned on an 8 m face and 5 confirmed became 5
        # doors 1.6 m apart, each overlapping the next by 1.4 m.
        b = model(site=(40, 40), rooms=[('receiving', [0, 0, 8, 20]), ('shipping', [8, 20, 30, 20])])
        intents = [{'template': 'ground', 'room': 'receiving', 'edge': 'N', 'count': 8}]
        out, notes = WP.layout_docks(b, [req('dock_count', 5)], intents)
        docks = [(rid, d) for rid, r in rooms(out).items() for d in r.get('docks', [])]
        self.assertEqual(sum(d['count'] for _, d in docks), 5, 'the rest goes to the frontage left')
        self.assertEqual([(rid, d['count']) for rid, d in docks], [('receiving', 2), ('shipping', 3)])
        for rid, d in docks:
            self.assertGreaterEqual(d['pitch'], WP.DOCK_PITCH_MIN)
            self.assertGreaterEqual(d['offset'] - d['width'] / 2, 0)
            self.assertLessEqual(d['offset'] + d['pitch'] * (d['count'] - 1) + d['width'] / 2, rooms(out)[rid]['rect'][2])
        self.assertEqual(WP.docks_not_fitting(out), [])
        # With no other frontage the face keeps what it holds and the shortfall is said.
        alone = model(site=(40, 40), rooms=[('receiving', [0, 0, 8, 20]), ('storage', [8, 0, 30, 20])])
        out, notes = WP.layout_docks(alone, [req('dock_count', 5)], intents)
        self.assertEqual([(d['count'], d['pitch']) for d in rooms(out)['receiving']['docks']], [(2, 4.0)])
        self.assertTrue(any(n.startswith('تنبيه:') and '5' in n for n in notes), notes)
        ws = PlanWorkspace(verifier=S.existing_geometry_verifier)
        rev = ws.propose(out, brief='synthetic', requirements=[req('dock_count', 5)], expected_head=None, note='t')
        result = ws.review(rev.id)
        self.assertFalse(result['can_approve'])
        self.assertIn('REQUIREMENT_MISMATCH', codes(result['issues']))

    def test_dock_doors_a_wall_cannot_hold_block_approval(self):
        b = model(site=(40, 40), rooms=[('receiving', [0, 0, 8, 20]), ('storage', [8, 0, 30, 20])])
        rooms(b)['receiving']['docks'] = [
            {'id': 'dock-n', 'edge': 'N', 'offset': 0.8, 'width': 3.0, 'height': 3.0, 'count': 5, 'pitch': 1.6}]
        found = WP.blocking_findings(b, None, [req('dock_count', 5)])
        # QA 2026-12-08: the docks on the plot line are told too. Readiness FB-10: the
        # missing personnel door blocks (acs_life_safety.RULES); the exits are not this test's.
        self.assertEqual([(f['code'], f['severity']) for f in found if f['severity'] == 'error'],
                         [('WAREHOUSE_DOCKS_DO_NOT_FIT', 'error'), ('WAREHOUSE_NO_PERSONNEL_EXIT', 'error')])
        self.assertIn('«receiving» على الواجهة الشمالية (عددها 5) لا يتسع لها جدار طوله 8 م', found[0]['message'])
        ws = PlanWorkspace(verifier=S.existing_geometry_verifier)
        rev = ws.propose(b, brief='synthetic', requirements=[req('dock_count', 5)], expected_head=None, note='t')
        result = ws.review(rev.id)
        self.assertFalse(result['can_approve'])
        self.assertIn('WAREHOUSE_DOCKS_DO_NOT_FIT', codes(result['issues']))
        # One door past the wall's end blocks too; doors that fit say nothing.
        rooms(b)['receiving']['docks'] = [
            {'id': 'dock-n', 'edge': 'N', 'offset': 2.0, 'width': 3.0, 'height': 3.0, 'count': 2, 'pitch': 5.0}]
        def errors(found):
            return [f['code'] for f in found if f['severity'] == 'error' and f.get('topic') != 'egress']
        self.assertEqual(errors(WP.blocking_findings(b, None, [req('dock_count', 2)])), ['WAREHOUSE_DOCKS_DO_NOT_FIT'])
        rooms(b)['receiving']['docks'][0]['pitch'] = 4.0
        self.assertEqual(errors(WP.blocking_findings(b, None, [req('dock_count', 2)])), [])

    def test_a_template_shared_by_two_storeys_gets_no_docks(self):
        b = model()
        b['levels'].append({'id': 'L1', 'index': 1, 'template': 'ground'})
        out, notes = WP.layout_docks(b, [req('dock_count', 8)], [])
        self.assertFalse([r for r in rooms(out).values() if r.get('docks')])
        self.assertTrue(notes and notes[0].startswith('تنبيه:'))

    def test_authored_or_malformed_dock_data_is_never_replaced(self):
        b = model()
        authored = {'id': 'mine', 'edge': 'N', 'offset': 5, 'width': 3, 'height': 3, 'count': 2, 'pitch': 4}
        rooms(b)['receiving']['docks'] = [dict(authored)]
        rooms(b)['shipping']['docks'] = 'not a list'
        rooms(b)['storage'].pop('id')
        out, notes = WP.layout_docks(b, [req('dock_count', 8)], [])
        self.assertEqual(rooms(out)['receiving']['docks'], [authored])
        self.assertEqual(rooms(out)['shipping']['docks'], 'not a list')
        self.assertTrue(any(n.startswith('تنبيه:') for n in notes))

    def test_door_height_stays_below_a_low_wall(self):
        out, _ = WP.layout_docks(model(wall_h=3.0), [req('dock_count', 2)], [])
        self.assertTrue(all(d['height'] <= 2.7 for r in rooms(out).values() for d in r.get('docks', [])))

    def test_exterior_runs_subtract_touching_neighbours(self):
        b = model()
        r = rooms(b)
        others = b['floors']['ground']['rooms']
        self.assertEqual(WP.exterior_runs(r['receiving'], others, 'N'), [(0.0, 40.0)])
        self.assertEqual(WP.exterior_runs(r['receiving'], others, 'E'), [])
        self.assertEqual(WP.exterior_runs(r['storage'], others, 'S'), [])
        self.assertEqual(WP.exterior_runs(r['storage'], others, 'W'), [(0.0, 40.0)])

    def test_planner_dock_intents_survive_the_chunk_only_on_dock_zones(self):
        chunk = {'index': 0, 'zone_ids': ['receiving', 'storage']}
        payload = {'rooms': [
            {'id': 'receiving', 'role': 'receiving', 'rect': [0, 0, 40, 18],
             'docks': [{'edge': 'N', 'count': 4, 'offset': 2}, {'edge': 'X', 'count': 1}, {'edge': 'S', 'count': 99}]},
            {'id': 'storage', 'role': 'storage', 'rect': [0, 18, 40, 40], 'docks': [{'edge': 'N', 'count': 2}]}]}
        got, issues = PC.validate_chunk(chunk, payload)
        self.assertEqual(issues, [])
        self.assertEqual(got[0]['docks'], [{'edge': 'N', 'count': 4}])
        self.assertNotIn('docks', got[1])


class TruckCourt(unittest.TestCase):
    def test_one_shift_keeps_the_court_and_changes_no_size(self):
        docked, _ = WP.layout_docks(model(), [req('dock_count', 8)], [])
        moved = copy.deepcopy(docked)
        for room in moved['floors']['ground']['rooms']:
            room['rect'][1] -= 40  # building pushed against the north boundary
        out, notes = WP.place_for_truck_court(moved, [])
        self.assertEqual(rooms(out)['receiving']['rect'], [0, 35.0, 40, 18])
        for a, b in zip(moved['floors']['ground']['rooms'], out['floors']['ground']['rooms']):
            self.assertEqual(a['rect'][2:], b['rect'][2:])
            self.assertEqual(b['rect'][1] - a['rect'][1], 35.0)
        self.assertEqual(_geometry(out)[0], [])
        self.assertEqual(len(notes), 1)
        self.assertNotIn('WAREHOUSE_TRUCK_COURT_SHALLOW', codes(WP.check(out, [])))

    def test_no_shift_when_the_site_is_the_building_and_the_deepest_court_when_none_fits(self):
        docked, _ = WP.layout_docks(model(), [req('dock_count', 8)], [])
        for room in docked['floors']['ground']['rooms']:
            room['rect'][1] -= 40
        out, notes = WP.place_for_truck_court(docked, [req('building_width_m', 80)])
        self.assertEqual((out['floors'], notes), (docked['floors'], []))
        tight = copy.deepcopy(docked)
        tight['site']['d'] = 80  # 68 m of building leaves 12 m
        # QA 2026-12-08 (FE-3): this building used to stay on the north boundary, its
        # dock doors on the plot line with no court at all, and the review only noted
        # it. It now takes the deepest court the plot allows (11.85 m); that is shorter
        # than one truck, so the truck stands outside the plot: on stated land that
        # blocks approval.
        out, notes = WP.place_for_truck_court(tight, [])
        self.assertAlmostEqual(rooms(out)['receiving']['rect'][1], 11.85, places=6)    # the back wall whole on the land
        self.assertIn('أعمق ما تسمح به الأرض', notes[0])
        self.assertTrue(out['meta']['acs_stage_diagnostics'][-1]['court_short'])
        land = [req('site_width_m', 80), req('site_depth_m', 80)]
        self.assertEqual([(f['code'], f['severity']) for f in WP.blocking_findings(out, None, land) if f['topic'] == 'dock'],
                         [('WAREHOUSE_TRUCKS_OUTSIDE_PLOT', 'error')])
        self.assertIn('تبقى 11.8 م فقط داخل الأرض', WP.blocking_findings(out, None, land)[0]['message'])
        self.assertNotIn('WAREHOUSE_TRUCK_COURT_SHALLOW', codes(WP.check(out, [])))
        self.assertNotIn('WAREHOUSE_TRUCKS_OUTSIDE_PLOT', codes(WP.blocking_findings(tight, None, [req('building_depth_m', 80)])))


class ReviewNotes(unittest.TestCase):
    def test_sound_u_flow_plan_has_no_notes(self):
        out, _ = WP.layout_docks(model(), [req('dock_count', 8)], [])
        self.assertEqual(WP.check(out, [req('dock_count', 8)]), [])

    def test_each_planning_dimension_is_measured_and_cited(self):
        # A 20 m court: one truck stands inside the plot, but not the 35 m to turn.
        b = model(rooms=[('receiving', [0, 20, 40, 12]), ('storage', [0, 32, 80, 60])], wall_h=5.0)
        out, _ = WP.layout_docks(b, [], [{'template': 'ground', 'room': 'receiving', 'edge': 'N', 'count': 4}])
        rec = rooms(out)['receiving']
        rec['docks'][0]['pitch'] = 3.2
        rooms(out)['storage']['racks'] = [
            {'kind': 'pallet', 'x': 1, 'z': 1, 'w': 20, 'd': 20, 'dir': 'x', 'aisle': 1.8, 'h': 4.8}]
        notes = WP.check(out, [])
        self.assertEqual(set(codes(notes)), {
            'WAREHOUSE_STAGING_SHALLOW', 'WAREHOUSE_TRUCK_COURT_SHALLOW', 'WAREHOUSE_DOCK_SPACING_TIGHT',
            'WAREHOUSE_CLEAR_HEIGHT_LOW', 'WAREHOUSE_RACK_AISLE_NARROW', 'WAREHOUSE_RACK_SPRINKLER_CLEARANCE'})
        for note in notes:
            self.assertEqual(note['severity'], 'advisory')
            if note['source'] is None:
                # QA 2026-12-08 (FE-3): the court is a planning value said in plain Arabic,
                # with no foreign citation (it was in part English and cited a US rule).
                self.assertEqual(note['code'], 'WAREHOUSE_TRUCK_COURT_SHALLOW')
                self.assertNotIn('المرجع', note['message'])
            else:
                self.assertIn(WP.SOURCES[note['source']], note['message'])
            # 2026-12-26: «المرجع: ... 53-57 ft to floor-drop a trailer load» ended an Arabic note.
            self.assertPlain(note['message'])
            self.assertNotRegex(note['message'], 'مطابق|compliant|معتمد')

    def assertPlain(self, text):
        """Arabic and metres, but the room's own name and a standard's or a truck's letters in brackets."""
        self.assertNotRegex(re.sub(r'«[^»]*»|\((?:[A-Z]{3,4}(?: \d+)?)\)', '', text), '[A-Za-z]|قدم|بوصة')

    def test_every_source_a_note_may_name_is_arabic_and_in_metres(self):
        for key, text in WP.SOURCES.items():
            with self.subTest(source=key):
                self.assertPlain(text)
                self.assertRegex(text, '[ء-ي]{3}')

    def test_only_a_building_for_storage_is_measured_by_its_pallets(self):
        """A joinery workshop of 4.5 m was told its wall holds three levels of pallets."""
        def told(kind, racks=None):
            plan = model(wall_h=4.5)
            plan['meta']['type'] = kind
            if racks:
                rooms(plan)['storage']['racks'] = racks
            return [n for n in WP.check(plan, []) if n['code'] == 'WAREHOUSE_CLEAR_HEIGHT_LOW']
        for kind in ('warehouse', 'مستودع', 'logistics', 'cold_store'):
            self.assertEqual(len(told(kind)), 1, kind)
        for kind in ('factory', 'ورشة نجارة', 'مصنع أثاث'):
            self.assertEqual(told(kind), [], kind)
        self.assertEqual(len(told('factory', [{'id': 'r1', 'kind': 'pallet', 'x': 2, 'z': 2, 'w': 10, 'd': 1.1, 'h': 3}])), 1)

    def test_interior_dock_zone_is_flagged(self):
        b = model(rooms=[('storage', [0, 0, 80, 20]), ('qc', [0, 20, 30, 20]), ('receiving', [30, 20, 20, 20]),
                         ('packing', [50, 20, 30, 20]), ('sorting', [0, 40, 80, 20])])
        self.assertIn('WAREHOUSE_DOCK_ZONE_INTERIOR', codes(WP.check(b, [])))
        b['floors']['ground']['rooms'].pop()  # its south wall is now an exterior wall
        self.assertNotIn('WAREHOUSE_DOCK_ZONE_INTERIOR', codes(WP.check(b, [])))

    def test_egress_lower_bound_only_for_a_deep_single_block(self):
        # Readiness FB-10: the walk is one of the exit findings ACS's review blocks on
        # (blocking_findings), no longer a planning note of check().
        big = model(site=(400, 400), rooms=[('storage', [0, 0, 200, 200])])
        self.assertNotIn('WAREHOUSE_EGRESS_DISTANCE', codes(WP.check(big, [])))
        found = [f for f in WP.blocking_findings(big, None, []) if f['code'] == 'WAREHOUSE_EGRESS_DISTANCE']
        self.assertEqual([f['severity'] for f in found], ['advisory'], 'one storey with 11 m walls: told up to 122 m')
        low = model(site=(400, 400), rooms=[('storage', [0, 0, 200, 200])], wall_h=6.0)
        found = [f for f in WP.blocking_findings(low, None, []) if f['code'] == 'WAREHOUSE_EGRESS_DISTANCE']
        self.assertEqual([f['severity'] for f in found], ['error'], 'past 76 m with 6 m walls')
        self.assertIn(LS.CITED_AR, found[0]['message'])
        self.assertGreaterEqual(WP.farthest_from_exterior(big['floors']['ground']['rooms']), 95)
        small = model(site=(400, 400), rooms=[('storage', [0, 0, 140, 300])])
        self.assertLess(WP.farthest_from_exterior(small['floors']['ground']['rooms']), 71)
        self.assertNotIn('WAREHOUSE_EGRESS_DISTANCE', codes(WP.blocking_findings(small, None, [])))

    def test_not_a_warehouse_or_not_measurable_gives_nothing(self):
        b = model()
        b['meta']['type'] = 'residential'
        self.assertEqual(WP.check(b, [req('dock_count', 8)]), [])
        self.assertEqual(WP.check({'meta': {'type': 'warehouse'}}, []), [])

    def test_review_shows_notes_as_advisories_that_never_block(self):
        requirements = [req('dock_count', 4)]
        b, _ = WP.layout_docks(model(rooms=[('receiving', [0, 20, 40, 12]), ('storage', [0, 32, 80, 60])]),
                               requirements, [])
        # FB-01: a warehouse with no personnel exit, or with a point farther than the
        # travel limit from one, is held by the interim exit gate; the planning notes
        # below never block. The storage hall gets a staff exit on each side wall.
        rooms(b)['storage']['doors'] = [{'id': 'exit_%s' % edge, 'edge': edge, 'offset': 30, 'width': 1.0,
                                          'height': 2.1} for edge in ('W', 'E')]
        ws = PlanWorkspace(verifier=S.existing_geometry_verifier)
        rev = ws.propose(b, brief='synthetic', requirements=requirements, expected_head=None, note='t')
        result = ws.review(rev.id)
        self.assertLessEqual({'WAREHOUSE_STAGING_SHALLOW', 'WAREHOUSE_TRUCK_COURT_SHALLOW'},
                             set(codes(result['advisories'])))
        self.assertFalse([i for i in result['issues'] if i['code'].startswith('WAREHOUSE_')])
        self.assertTrue(result['can_approve'], result['issues'])


# QA 2026-12-08 (FE-3, FE-4): the quick-generated warehouse of the engineer's audit,
# as its review packet drew it: a 40 x 60 m plot, the street on the west, four dock
# doors on the plot line facing the street, an office row on the south boundary and
# no door but the docks.
QA_BRIEF = ('مستودع تخزين على أرض 40 × 60 م (الواجهة على الشارع 40 م والعمق 60 م)، الشارع من جهة الغرب '
            'بعرض 30 م. المطلوب: صالة تخزين بمساحة 1500 م²، و4 أرصفة تحميل للشاحنات، ومكتب 6 × 5 م، '
            'ومصلى، ودورات مياه، وغرفة حارس.')


def qa_warehouse():
    def room(rid, name, role, rect, **extra):
        return dict({'id': rid, 'name': name, 'role': role, 'rect': rect}, **extra)
    return {'meta': {'type': 'warehouse'}, 'site': {'w': 40, 'd': 60}, 'wall_h': 10, 'floor_height': 11,
            'wall_t': 0.3, 'levels': [{'id': 'L0', 'index': 0, 'template': 'ground'}],
            'floors': {'ground': {'rooms': [
                room('storage_hall', 'صالة التخزين', 'storage', [0, 16, 40, 37.5], walls='none'),
                room('truck_docks', 'أرصفة الشحن', 'crossdock', [0, 0, 16, 16], walls='none',
                     docks=[{'id': 'dock-w', 'edge': 'W', 'count': 4, 'offset': 2.0, 'width': 3.0, 'height': 3.0,
                             'pitch': 4.0}]),
                room('office', 'المكتب', 'office', [0, 53.5, 6, 5]),
                room('prayer_room', 'المصلى', 'staff', [6, 53.5, 8, 6.5]),
                room('bathroom_1', 'دورة مياه 1', 'staff', [14, 53.5, 4, 6.5]),
                room('bathroom_2', 'دورة مياه 2', 'staff', [18, 53.5, 4, 6.5]),
                room('guard_room', 'غرفة الحارس', 'staff', [22, 53.5, 6, 6.5])]}}}


QA_LAND = [req('site_width_m', 40), req('site_depth_m', 60)]


def setback_row(side, value):
    return req('stated_setback_m', value, side=side)


class TrucksAndSetbacks(unittest.TestCase):
    """FE-3: the court follows the brief's trucks, stated setbacks are kept, and a
    court shorter than one truck blocks approval in plain Arabic."""

    def test_the_design_truck_is_read_from_the_brief(self):
        self.assertEqual({k: WP.trucks(None)[k] for k in ('kind', 'length', 'court')},
                         {'kind': 'articulated', 'length': 16.5, 'court': 35.0})
        self.assertEqual(WP.trucks('مستودع تخدمه شاحنات دينا ولوري')['court'], 26.0)
        self.assertEqual(WP.trucks('مستودع للدينا والتريلات')['kind'], 'articulated')
        self.assertEqual(WP.trucks(QA_BRIEF)['kind'], 'articulated')   # no kind named: the longest
        self.assertEqual(WP.street_side(QA_BRIEF), 'W')

    def test_stated_setbacks_are_read_by_side_from_the_street(self):
        rows = [setback_row('front', 6), setback_row('sides', 3), setback_row('back', 3), setback_row('N', 4)]
        # One owner for the brief's setbacks, the review's own (acs_brief_check.stated_setbacks).
        self.assertFalse(hasattr(WP, 'side_setbacks'))
        self.assertEqual(stated_setbacks({}, 'الشارع من الغرب', rows), {'W': 6.0, 'N': 4.0, 'S': 3.0, 'E': 3.0})
        self.assertEqual(stated_setbacks({}, '', rows), {'N': 4.0})     # front/back unread without a street
        self.assertEqual(stated_setbacks({}, '', [setback_row('all', 2)]), dict.fromkeys(WP.EDGES, 2.0))

    def test_the_building_keeps_the_stated_setbacks_and_the_full_court(self):
        b = model(site=(100, 120), rooms=[('receiving', [0, 0, 40, 18]), ('storage', [0, 18, 60, 50]),
                                          ('office', [0, 68, 20, 10])])
        docked, _ = WP.layout_docks(b, [], [{'template': 'ground', 'room': 'receiving', 'edge': 'N', 'count': 4}])
        setbacks = stated_setbacks({}, 'الشارع من الغرب', [setback_row('front', 6), setback_row('sides', 3), setback_row('back', 3)])
        out, notes = WP.place_for_truck_court(docked, [], setbacks, 35.0)
        # 6 m from the street to the outer face of the wall, as the review measures it; a 35 m court.
        self.assertEqual(rooms(out)['receiving']['rect'][:2], [6.15, 35.0])
        self.assertAlmostEqual(measured_setbacks(out)['W'], 6.0, places=6)
        self.assertEqual(rooms(out)['office']['rect'][1] + 10, 113.0)       # 7 m from the back boundary
        self.assertIn('تبقى الارتدادات المذكورة في الوصف', notes[0])
        self.assertIn('ساحة شاحنات بعمق 35 م', notes[0])
        diag = out['meta']['acs_stage_diagnostics'][-1]
        self.assertEqual((diag['code'], diag['shift_m'], diag['court_short']),
                         ('WAREHOUSE_TRUCK_COURT_PLACEMENT', [6.15, 35.0], False))
        land = [req('site_width_m', 100), req('site_depth_m', 120)]
        self.assertNotIn('WAREHOUSE_TRUCKS_OUTSIDE_PLOT', codes(WP.blocking_findings(out, None, land)))
        self.assertNotIn('WAREHOUSE_TRUCK_COURT_SHALLOW', codes(WP.check(out, land)))

    def test_where_the_court_cannot_fit_both_dock_walls_get_the_deepest_court(self):
        b = model(site=(80, 100), rooms=[('receiving', [0, 0, 40, 18]), ('storage', [0, 18, 80, 42]),
                                         ('shipping', [40, 60, 40, 18])])
        intents = [{'template': 'ground', 'room': 'receiving', 'edge': 'N', 'count': 4},
                   {'template': 'ground', 'room': 'shipping', 'edge': 'S', 'count': 4}]
        docked, _ = WP.layout_docks(b, [], intents)
        out, notes = WP.place_for_truck_court(docked, [])
        site = WP._site(out)
        self.assertEqual(WP.court_depth(rooms(out)['receiving'], 'N', site), 11.0)
        self.assertEqual(WP.court_depth(rooms(out)['shipping'], 'S', site), 11.0)
        self.assertTrue(out['meta']['acs_stage_diagnostics'][-1]['court_short'])
        self.assertIn('أعمق ما تسمح به الأرض، وهي أقل من 35 م المطلوبة', notes[0])
        land = [req('site_width_m', 80), req('site_depth_m', 100)]
        court = [f for f in WP.blocking_findings(out, None, land) if f['topic'] == 'dock']
        self.assertEqual([(f['code'], f['severity']) for f in court], [('WAREHOUSE_TRUCKS_OUTSIDE_PLOT', 'error')])
        for words in ('«receiving» على الواجهة الشمالية تبقى 11 م فقط داخل الأرض',
                      '«shipping» على الواجهة الجنوبية تبقى 11 م فقط داخل الأرض'):
            self.assertIn(words, court[0]['message'])

    def test_the_audit_warehouse_blocks_in_plain_arabic_with_the_saudi_requirement(self):
        b = qa_warehouse()
        out, notes = WP.place_for_truck_court(b, [], {}, WP.trucks(QA_BRIEF)['court'])
        self.assertEqual((out['floors'], notes), (b['floors'], []))          # the building fills the plot
        found = [f for f in WP.blocking_findings(b, QA_BRIEF, QA_LAND) if f['code'] == 'WAREHOUSE_TRUCKS_OUTSIDE_PLOT']
        self.assertEqual([f['severity'] for f in found], ['error'])
        message = found[0]['message']
        for words in ('«أرصفة الشحن» على الواجهة الغربية (على الشارع) لا تبقى أي مسافة داخل الأرض',
                      'شاحنة مفصلية (تريلا) بطول 16.5 م', 'تقف الشاحنة عند الرصيف خارج حدود الأرض',
                      WP.LOADING_INSIDE_PLOT_AR):
            self.assertIn(words, message)
        self.assertNotRegex(message, '[A-Za-z]')
        # Told, not blocking: the owner's own drawing, and a site no stated land bounds.
        for told in (WP.blocking_findings(b, QA_BRIEF, QA_LAND, transcription=True), WP.blocking_findings(b, QA_BRIEF, [])):
            self.assertEqual([f['severity'] for f in told if f['code'] == 'WAREHOUSE_TRUCKS_OUTSIDE_PLOT'], ['advisory'])
        self.assertNotIn('WAREHOUSE_TRUCKS_OUTSIDE_PLOT',
                         codes(WP.blocking_findings(b, QA_BRIEF, QA_LAND + [req('building_width_m', 40)])))

    def test_a_court_between_one_truck_and_the_full_court_is_told_in_plain_arabic(self):
        b = model(rooms=[('receiving', [0, 20, 40, 18]), ('storage', [0, 38, 80, 60])])
        out, _ = WP.layout_docks(b, [], [{'template': 'ground', 'room': 'receiving', 'edge': 'N', 'count': 4}])
        shallow = [n for n in WP.check(out, []) if n['code'] == 'WAREHOUSE_TRUCK_COURT_SHALLOW']
        self.assertEqual(len(shallow), 1)
        self.assertIsNone(shallow[0]['source'])
        self.assertIn('عمقها 20 م داخل الأرض', shallow[0]['message'])
        self.assertIn('نحو 35 م', shallow[0]['message'])
        self.assertNotIn('المرجع', shallow[0]['message'])
        self.assertNotRegex(re.sub('«[^»]*»', '', shallow[0]['message']), '[A-Za-z]')   # but the room's own name
        self.assertNotIn('WAREHOUSE_TRUCKS_OUTSIDE_PLOT', codes(WP.blocking_findings(out, None, [])))
        # Rigid lorries need 26 m: a 27 m court is enough for them.
        rooms(out)['receiving']['rect'][1] = 27
        rooms(out)['storage']['rect'][1] = 45
        self.assertNotIn('WAREHOUSE_TRUCK_COURT_SHALLOW', codes(WP.check(out, [], 'شاحنات دينا فقط')))
        self.assertIn('WAREHOUSE_TRUCK_COURT_SHALLOW', codes(WP.check(out, [], 'تريلات')))

    def test_a_building_on_its_plot_line_asks_for_the_setbacks_its_brief_left_out(self):
        b = qa_warehouse()
        told = [n for n in WP.check(b, [], QA_BRIEF) if n['code'] == 'WAREHOUSE_SETBACKS_NOT_STATED']
        self.assertEqual(len(told), 1)
        self.assertIn('ملاصق لحد الأرض من كل الجهات', told[0]['message'])
        self.assertNotIn('المرجع', told[0]['message'])
        self.assertNotIn('WAREHOUSE_SETBACKS_NOT_STATED', codes(WP.check(b, [], QA_BRIEF + ' الارتداد 3 م من كل الجهات')))
        self.assertNotIn('WAREHOUSE_SETBACKS_NOT_STATED', codes(WP.check(b, [setback_row('all', 3)], QA_BRIEF)))
        self.assertNotIn('WAREHOUSE_SETBACKS_NOT_STATED', codes(WP.check(b, [])))           # no brief: not known
        self.assertNotIn('WAREHOUSE_SETBACKS_NOT_STATED',
                         codes(WP.check(b, [req('building_width_m', 40)], QA_BRIEF)))    # the site is the building


class Openings(unittest.TestCase):
    """FE-4: a generated warehouse gets personnel exits, room doors and windows, and a
    plan without them is a review finding, not silence."""

    def test_the_audit_warehouse_had_no_exit_and_five_rooms_without_a_door(self):
        found = WP.blocking_findings(qa_warehouse(), QA_BRIEF, QA_LAND)
        # Readiness FB-10: no personnel exit blocks (acs_life_safety.RULES, cited to the IBC 2015).
        self.assertEqual([(f['code'], f['severity']) for f in found if f['code'] != 'WAREHOUSE_TRUCKS_OUTSIDE_PLOT'],
                         [('WAREHOUSE_NO_PERSONNEL_EXIT', 'error')] + [('WAREHOUSE_ROOM_NO_DOOR', 'error')] * 5)
        self.assertEqual([f['room_ref'][1] for f in found if f['code'] == 'WAREHOUSE_ROOM_NO_DOOR'],
                         ['office', 'prayer_room', 'bathroom_1', 'bathroom_2', 'guard_room'])
        self.assertIn('أبواب الأرصفة والشاحنات لا تُعدّ مخرجًا للأفراد', found[1]['message'])
        self.assertIn('«المكتب» غرفة مغلقة الجدران من كل جهة ولا باب لها', found[2]['message'])
        transcribed = WP.blocking_findings(qa_warehouse(), QA_BRIEF, QA_LAND, transcription=True)
        # A plan read from the owner's file: its docks and doors are told; its exits are held
        # to the same rules as any plan (readiness FB-01, FB-10).
        self.assertEqual({(f['code'], f['severity']) for f in transcribed if f['severity'] == 'error'},
                         {('WAREHOUSE_NO_PERSONNEL_EXIT', 'error')})
        # The review says so: the topology alone stayed NOT_VERIFIED with no word.
        ws = PlanWorkspace(verifier=S.existing_geometry_verifier)
        rev = ws.propose(qa_warehouse(), brief=QA_BRIEF, requirements=QA_LAND, expected_head=None, note='t')
        review = ws.review(rev.id)
        self.assertFalse(review['can_approve'])
        # No personnel exit blocks approval (readiness FB-10, which replaced FB-01's interim
        # exit gate): an issue of the review, not an advisory.
        self.assertLessEqual({'WAREHOUSE_ROOM_NO_DOOR', 'WAREHOUSE_TRUCKS_OUTSIDE_PLOT', 'WAREHOUSE_NO_PERSONNEL_EXIT'},
                             set(codes(review['issues'])))
        self.assertIn('WAREHOUSE_SETBACKS_NOT_STATED', codes(review['advisories']))
        self.assertNotIn('WAREHOUSE_NO_PERSONNEL_EXIT', codes(review['advisories']))

    def test_generation_fills_exits_doors_and_windows_and_the_access_is_traced(self):
        out, notes = WP.place_openings(qa_warehouse())
        r = rooms(out)
        exits = [d for d in r['storage_hall']['doors'] if d.get('kind') == 'exit']
        self.assertEqual(len(exits), 2)
        self.assertTrue(all(d['width'] == WP.EXIT_DOOR_W and d['to'] == 'outside' for d in exits))
        self.assertNotIn('W', {d['edge'] for d in exits})                # not where the trucks stand
        for rid in ('office', 'prayer_room', 'bathroom_1', 'bathroom_2'):
            self.assertIn(('N', 'storage_hall'), [(d['edge'], d.get('to')) for d in r[rid]['doors']], rid)
        self.assertEqual([d['to'] for d in r['guard_room']['doors']], ['outside'])
        self.assertIn('outside', [d.get('to') for d in r['office']['doors']])      # the office entrance
        self.assertEqual([(w['width'], w['sill']) for w in r['bathroom_1']['windows']], [(0.6, 1.6)])
        self.assertEqual([(w['width'], w['sill']) for w in r['prayer_room']['windows']], [(1.2, 0.9)])
        self.assertTrue(all(isinstance(room['doors'], list) and isinstance(room['windows'], list) for room in r.values()))
        self.assertEqual(len(notes), 2)
        self.assertTrue(all(n.startswith('افتراض:') for n in notes))
        self.assertIn('الدفاع المدني', notes[1])
        verdict = S.existing_geometry_verifier(out)
        self.assertEqual(verdict['scopes']['topology'], 'PASS', verdict['issues'])
        self.assertEqual(verdict['issues'], [])
        self.assertEqual(codes(WP.blocking_findings(out, QA_BRIEF, QA_LAND)), ['WAREHOUSE_TRUCKS_OUTSIDE_PLOT'])
        again, more = WP.place_openings(out)
        self.assertEqual((again, more), (out, []))                        # deterministic and idempotent
        self.assertEqual(WP.place_openings(qa_warehouse())[0], out)

    def test_a_drawn_door_is_kept_and_a_room_no_room_reaches_opens_outside(self):
        b = qa_warehouse()
        rooms(b)['office']['doors'] = [{'id': 'd1', 'edge': 'S', 'offset': 3.0, 'width': 1.0, 'height': 2.2}]
        rooms(b)['office']['windows'] = []
        # A gatehouse alone at the plot's corner touches no room.
        b['floors']['ground']['rooms'].append(
            {'id': 'electric', 'name': 'غرفة الكهرباء', 'role': 'staff', 'rect': [34, 0, 6, 6]})
        out, _ = WP.place_openings(b)
        self.assertEqual(rooms(out)['office']['doors'][0], rooms(b)['office']['doors'][0])
        self.assertEqual([d['to'] for d in rooms(out)['electric']['doors']], ['outside'])
        self.assertEqual(S.existing_geometry_verifier(out)['scopes']['topology'], 'PASS')

    def test_a_hall_left_only_through_the_office_is_told(self):
        b = qa_warehouse()
        for r in b['floors']['ground']['rooms']:
            r.setdefault('doors', [])
            r.setdefault('windows', [])
        rooms(b)['office']['doors'] = [
            {'id': 'o1', 'edge': 'N', 'offset': 3.0, 'width': 0.9, 'height': 2.1},
            {'id': 'o2', 'edge': 'S', 'offset': 3.0, 'width': 1.0, 'height': 2.1}]
        found = WP.blocking_findings(b, QA_BRIEF, [])
        self.assertNotIn('WAREHOUSE_NO_PERSONNEL_EXIT', codes(found))
        self.assertNotIn('WAREHOUSE_ROOM_NO_DOOR', codes(found))         # the review traces access itself
        hall = [f for f in found if f['code'] == 'WAREHOUSE_HALL_NO_EXIT']
        self.assertEqual([(f['severity'], f['room_ref']) for f in hall], [('advisory', ['ground', 'storage_hall'])])
        self.assertIn(LS.PLANNING_AR, hall[0]['message'], 'an uncited value: ACS planning note')
        # A dock or truck door is not a personnel exit; none at all blocks (readiness FB-10).
        rooms(b)['office']['doors'] = [{'id': 'o1', 'edge': 'N', 'offset': 3.0, 'width': 0.9, 'height': 2.1}]
        rooms(b)['storage_hall']['doors'] = [{'id': 'r1', 'edge': 'E', 'offset': 10, 'width': 4.0, 'height': 4.5,
                                              'kind': 'roller'}]
        self.assertIn(('WAREHOUSE_NO_PERSONNEL_EXIT', 'error'),
                      [(f['code'], f['severity']) for f in WP.blocking_findings(b, QA_BRIEF, [])])


def outline_and_chunk(dock_intents=True):
    rows = [('receiving', [0, 40, 40, 18]), ('shipping', [40, 40, 40, 18]),
            ('storage', [0, 58, 80, 40]), ('office', [0, 98, 20, 10])]
    chunk = [{'id': rid, 'role': rid, 'name': rid, 'rect': rect, 'walls': 'none'} for rid, rect in rows]
    if dock_intents:
        chunk[0]['docks'] = [{'edge': 'N', 'count': 4}]
        chunk[1]['docks'] = [{'edge': 'N', 'count': 4}]
    outline = {'site': {'w': 80, 'd': 120}, 'floor_height': 12, 'wall_h': 11, 'wall_t': 0.3,
               'levels': [{'index': 0, 'id': 'L0', 'template': 'ground'}],
               'meta': {'assumptions': ['افتراض: الشحن والاستلام على الواجهة الشمالية (تدفق U).']},
               'zones': [{'id': rid, 'role': rid, 'template': 'ground'} for rid, _ in rows]}
    return [outline, {'rooms': chunk}]


def run_worker(replies, requirements):
    replies, requests = iter(replies), []

    class Stream:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def get_final_message(self):
            return types.SimpleNamespace(
                content=[types.SimpleNamespace(type='text', text=json.dumps(next(replies)))],
                stop_reason='end_turn', usage=types.SimpleNamespace(input_tokens=100, output_tokens=100))

    class Messages:
        def __init__(self, calls, fail): pass
        def stream(self, *, model, max_tokens, messages, system=None):
            requests.append({'system': system, 'messages': messages})
            return Stream()

    with provider(Messages):
        result = S.generate_plan_candidate(BRIEF, requirements, 'A', 6)
    return result, requests


# Review 06: the local (visitor) layout's handling route, measured on the produced plan.
FORM = {'form': {'width': '', 'depth': '', 'plotWidth': '', 'plotDepth': ''}}
SAMPLE = ('مستودع المبنى ١٦٠×١٠٠ م، فيه ٤ أبواب استلام شمالًا. وفيه ٢ باب شحن جنوبًا. فحص بعد الاستلام. '
          '٦ صفوف راكات. ممر رئيسي عرضه ٤ م. منطقة تجهيز وشحن. وموقف لرافعتين')
ROUTE_BRIEFS = [
    ('sample', SAMPLE, 160, 100, FORM),
    ('distribution', BRIEF, 80, 120, {}),
    ('dammam_w', 'نبي مستودع مبرد للخضار في الدمام على أرض ٦٠×٤٠ م بارتفاع صافي ١٠ م، الاستلام من الجهة الغربية برصيفين، '
                 'وتخزين بالتات على رفوف، ومنطقة فرز، وشحن من الجهة الشمالية بثلاث أرصفة، ومكتب صغير.', 60, 40, {}),
    ('reach', 'أبغى مستودع توزيع في الرياض، الأرض 80×50 متر والارتفاع الصافي 11 متر. نشتغل برافعات ريتش ترك وعرض الممر '
              'بين الرفوف 3 متر. الاستلام من الجهة الشمالية فيه 4 أرصفة، ثم تخزين بالتات، ومنطقة تجهيز الشحن، '
              'و4 أرصفة صادر من الجهة الجنوبية.', 80, 50, {}),
    ('one_wall', 'مستودع توزيع في الرياض على أرض 80×45 م، الاستلام والشحن من الجهة الجنوبية، فيها خمسة أرصفة استلام '
                 'وثلاثة أرصفة شحن، وتخزين بالتات وتغليف ومكتب.', 80, 45, {}),
    ('l_flow', 'مستودع على أرض 100×70 م، الاستلام من الشمال بثلاثة أرصفة، والشحن من الشرق برصيفين، فحص الجودة، '
               'تخزين بالتات، تجهيز الشحن، ومكتب.', 100, 70, {}),
    ('returns', 'مستودع على أرض 120×80 م، الاستلام من الشمال بأربعة أرصفة، مرتجعات، فحص الجودة، تخزين بالتات '
                'وأرفف متوسطة، التقاط، تغليف، فرز آلي، تجهيز الشحن، أرصفة صادر من الجنوب بثلاثة أرصفة، مكتب وصيانة.', 120, 80, {}),
    ('ecommerce', 'مستودع تجارة إلكترونية على أرض 150×100 م، الاستلام من الشمال بستة أرصفة، تفريغ سريع، فحص الجودة، '
                  'تخزين بالتات وأرفف متوسطة وصناديق، التقاط بالدفعات وروبوت، تغليف وملصقات، فرز آلي، تجميع الطلبات، '
                  'تجهيز الشحن لأرامكس، لف البالتات، الميل الأخير، أرصفة صادر من الجنوب بأربعة أرصفة، مكتب واستراحة.', 150, 100, {}),
    ('charging', 'مستودع على أرض 100×70 م، الاستلام من الشمال بثلاثة أرصفة، تخزين بالتات، أرصفة صادر من الجنوب برصيفين، '
                 'ومنطقة شحن الرافعات.', 100, 70, {}),
    ('aisle_4_5', 'مستودع على أرض 100×70 م، الاستلام من الشمال بثلاثة أرصفة، تخزين بالتات، ممر الرافعات عرضه 4.5 م، '
                  'تجهيز الشحن، أرصفة صادر من الجنوب برصيفين.', 100, 70, {}),
]


def shipped_routes(cases):
    """The shipped viewer.js: a brief's building with its measured route, or a layout's route."""
    result = subprocess.run(['node', 'tests/remediation/warehouse_route_parity.cjs'], cwd=ROOT,
                            input=json.dumps({'cases': cases}, ensure_ascii=False, allow_nan=False),
                            text=True, capture_output=True, timeout=300)
    if result.returncode:
        raise AssertionError('Shipped JS route worker failed:\n' + result.stderr[-6000:])
    return {row['id']: row for row in json.loads(result.stdout)}


def py_route(building):
    lane, _ = WP.forklift_lane(building['meta']['acs_warehouse'])
    return WP.handling_route(building['floors']['ops']['rooms'], lane, building.get('wall_t'))


class HandlingRoute(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = shipped_routes([{'id': i, 'brief': [t, w, d, o]} for i, t, w, d, o in ROUTE_BRIEFS])
        sample = copy.deepcopy(cls.js['sample']['building'])
        named = {r['id']: r for r in sample['floors']['ops']['rooms']}
        # Deliberately broken: inspection pulled back from storage, a 7 m gap no lane crosses.
        broken = copy.deepcopy(sample)
        qc = next(r for r in broken['floors']['ops']['rooms'] if r['id'] == 'qc_inspection')
        qc['rect'][3] = round(qc['rect'][3] - 7, 3)
        # Narrowed: a rack block standing in the receiving docks' forklift lane.
        narrow = copy.deepcopy(sample)
        docks = next(r for r in narrow['floors']['ops']['rooms'] if r['id'] == 'inbound_docks')
        lane = next(l for l in docks['lanes'] if l['kind'] == 'forklift')
        docks.setdefault('racks', []).append({'kind': 'pallet', 'x': 40, 'z': lane['z'], 'w': 6, 'd': 1.1, 'dir': 'x'})
        # Off the route: a shelf zone in the truck yard, touching nothing.
        island = copy.deepcopy(sample)
        island['floors']['ops']['rooms'].append({'id': 'island', 'name': 'أرفف معزولة', 'role': 'shelf',
                                                 'rect': [0, 0, 10, 5], 'walls': 'none'})
        cls.layouts = {'broken': broken, 'narrow': narrow, 'island': island}
        lane_m = named['inbound_docks']['lanes'][0]['d']
        cls.js_layouts = shipped_routes([{'id': k, 'rooms': b['floors']['ops']['rooms'], 'lane_m': lane_m,
                                          'wall_t': b['wall_t']} for k, b in cls.layouts.items()])

    def test_python_measures_the_route_the_shipped_generator_measured(self):
        for cid, *_ in ROUTE_BRIEFS:
            building = self.js[cid]['building']
            self.assertEqual(py_route(building), self.js[cid]['route'], cid)
        for key, building in self.layouts.items():
            self.assertEqual(py_route(building), self.js_layouts[key]['route'], key)

    def test_every_generated_route_is_connected_and_as_wide_as_stated(self):
        for cid, *_ in ROUTE_BRIEFS:
            building = self.js[cid]['building']
            route, wh = self.js[cid]['route'], building['meta']['acs_warehouse']
            self.assertTrue(route['connected'], (cid, route))
            if wh['forklift_lane_source'] == 'brief':
                self.assertGreaterEqual(route['min_clear_m'], wh['forklift_lane_m'], cid)
            self.assertNotIn('WAREHOUSE_HANDLING_ROUTE_BROKEN', codes(WP.check(building)), cid)
            self.assertNotIn('WAREHOUSE_HANDLING_ROUTE_NARROW', codes(WP.check(building)), cid)
        sample = self.js['sample']['building']['meta']['acs_warehouse']
        self.assertEqual((sample['forklift_lane_m'], sample['forklift_lane_source']), (4, 'brief'))
        self.assertEqual(sample['forklift_parking'], {'zone': 'forklift_parking', 'count': 2, 'count_source': 'brief'})
        self.assertEqual(self.js['sample']['route']['stages'],
                         [['inbound_docks'], ['qc_inspection'], ['pallet_storage'], ['dispatch'], ['outbound_docks']])

    def test_a_broken_route_is_a_review_finding(self):
        route = py_route(self.layouts['broken'])
        self.assertFalse(route['connected'])
        self.assertEqual(route['breaks'], [{'from': ['qc_inspection'], 'to': ['pallet_storage']}])
        notes = [n for n in WP.check(self.layouts['broken']) if n['code'] == 'WAREHOUSE_HANDLING_ROUTE_BROKEN']
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0]['severity'], 'advisory')
        self.assertIn('مسار الرافعات منقطع بين «فحص الجودة» و«تخزين بالتات»', notes[0]['message'])
        self.assertIn('بعرض الممر (4 م)', notes[0]['message'])
        self.assertEqual(notes[0]['room_ref'], ['ops', 'pallet_storage'])
        island = [n for n in WP.check(self.layouts['island']) if n['code'] == 'WAREHOUSE_HANDLING_ROUTE_BROKEN']
        self.assertEqual(len(island), 1)
        self.assertIn('«أرفف معزولة» خارج مسار الرافعات', island[0]['message'])

    def test_a_route_narrower_than_the_stated_aisle_is_told(self):
        route = py_route(self.layouts['narrow'])
        self.assertTrue(route['connected'])
        self.assertLess(route['min_clear_m'], 4)
        notes = [n for n in WP.check(self.layouts['narrow']) if n['code'] == 'WAREHOUSE_HANDLING_ROUTE_NARROW']
        self.assertEqual(len(notes), 1)
        self.assertIn('أقل من الممر المطلوب 4 م', notes[0]['message'])
        # With no stated aisle the 3.4 m lanes are an assumption: a narrower stretch is not told.
        unstated = copy.deepcopy(self.layouts['narrow'])
        unstated['meta']['acs_warehouse'].update(forklift_lane_source='assumption', rack_aisle_source='assumption')
        self.assertNotIn('WAREHOUSE_HANDLING_ROUTE_NARROW', codes(WP.check(unstated)))

    def test_a_route_finding_survives_a_full_list_of_notes(self):
        broken = copy.deepcopy(self.layouts['broken'])
        broken['wall_h'] = 4.0          # a low hall: notes on clear height and every rack block
        self.assertGreater(len(WP.check(broken)), 3)
        with patch.object(WP, 'MAX_ADVISORIES', 2):
            notes = WP.check(broken)
        # QA 2026-12-08: this layout's court is shorter than one truck, which is now
        # blocking_findings' (WAREHOUSE_TRUCKS_OUTSIDE_PLOT), not a note here.
        self.assertEqual(codes(notes), ['WAREHOUSE_CLEAR_HEIGHT_LOW', 'WAREHOUSE_HANDLING_ROUTE_BROKEN'])

    def test_only_a_layout_made_from_a_brief_is_measured(self):
        broken = copy.deepcopy(self.layouts['broken'])
        broken['meta'].pop('acs_warehouse')
        self.assertNotIn('WAREHOUSE_HANDLING_ROUTE_BROKEN', codes(WP.check(broken)))
        broken = copy.deepcopy(self.layouts['broken'])
        broken['meta']['acs_warehouse']['sample'] = True
        self.assertNotIn('WAREHOUSE_HANDLING_ROUTE_BROKEN', codes(WP.check(broken)))
        self.assertEqual([n for n in WP.check(model()) if n['code'].startswith('WAREHOUSE_HANDLING')], [])

    def test_station_footprints_follow_the_compiler(self):
        import acs_compiler as C
        self.assertEqual(WP._STATION_DIMS, {k: (v[0], v[1], v[3]) for k, v in C.STA_DEF.items()})


class Pipeline(unittest.TestCase):
    def test_one_request_gives_typed_docked_disclosed_plan_for_two_paid_calls(self):
        result, requests = run_worker(outline_and_chunk(), [req('dock_count', 8)])
        b = result['building']
        self.assertEqual(result['provider_calls'], 2)
        self.assertEqual([r['system'] for r in requests], [PLANNING_SYSTEM, PLANNING_SYSTEM])
        self.assertEqual(b['meta']['type'], 'warehouse')
        self.assertEqual(measure_plan(b)['metrics']['dock_count'], 8)
        self.assertEqual(_geometry(b)[0], [])
        notes = b['meta']['assumptions']
        self.assertEqual(notes[0], 'افتراض: الشحن والاستلام على الواجهة الشمالية (تدفق U).')
        self.assertEqual(sum('أبواب أرصفة' in n for n in notes), 2)
        ws = PlanWorkspace()
        rev = ws.propose(b, brief=BRIEF, requirements=[req('dock_count', 8)], expected_head=None, note='t')
        review = ws.review(rev.id)
        self.assertNotIn('REQUIREMENT_MISMATCH', codes(review['issues']))
        self.assertNotIn('REQUIREMENT_METRIC_NOT_APPLICABLE', codes(review['issues']))

    def test_laid_out_docks_save_review_approve_and_export(self):
        import base64
        import tempfile
        from acs_plan_persisted_commands import execute_persisted_plan_command
        from acs_plan_store import SQLitePlanStore
        from acs_plan_store_port import SQLitePlanStoreAdapter
        project, actor = '11111111-1111-4111-8111-111111111111', '22222222-2222-4222-8222-222222222222'
        requirements = [dict(req('dock_count', 8), evidence='4 أرصفة')]
        result, _ = run_worker(outline_and_chunk(), requirements)

        class Runner:
            def run(self, target, kwargs, **controls):
                return {'building': copy.deepcopy(result['building']), 'provider_calls': 2}

        with tempfile.TemporaryDirectory() as directory:
            db = SQLitePlanStore(Path(directory) / 'plans.sqlite3')
            db.create_project(project, owner_id=actor)
            store = SQLitePlanStoreAdapter(db)
            rid = S.generate_and_save(store, project, actor, {
                'action': 'generate', 'job_id': '33333333-3333-4333-8333-333333333333', 'brief': BRIEF,
                'requirements': requirements, 'expected_head': None, 'option': 'A', 'confirmed': True,
                'max_provider_calls': 3}, runner=Runner())
            view = S.view(store, project, actor)
            self.assertTrue(view['authority']['can_approve_concept'])
            self.assertEqual(sum('أبواب أرصفة' in n for n in view['planning_assumptions']), 2)
            approved = execute_persisted_plan_command(
                store, project, {'action': 'approve', 'expected_head': rid, 'confirmed': True,
                                 'acknowledge_concept_only': True},
                actor_id=actor, verifier=S.existing_geometry_verifier)
            self.assertEqual(approved['baseline'], rid)
            for fmt in ('svg', 'gltf', 'ifc'):
                artifact = S.artifact(store, project, actor, {'action': 'artifact', 'revision_id': rid,
                                                              'format': fmt, 'level_index': 0})
                self.assertTrue(base64.b64decode(artifact['data_base64']))

    def test_a_generated_warehouse_gets_its_exits_doors_and_truck_court_brief(self):
        # QA 2026-12-08 (FE-3, FE-4): the planner is told the court the brief's trucks
        # need, and the server places the personnel exits and the office's doors.
        replies = outline_and_chunk()
        replies[1]['rooms'][3]['walls'] = 'full'          # the office is a walled room
        result, requests = run_worker(replies, [req('dock_count', 8)])
        b = result['building']
        self.assertEqual(result['provider_calls'], 2)
        sent = json.dumps([r['messages'] for r in requests], ensure_ascii=False)
        self.assertIn('الشاحنة التصميمية شاحنة مفصلية (تريلا) بطول 16.5 م', sent)
        self.assertIn('ساحة داخل الأرض بعمق 35 م', sent)
        r = rooms(b)
        exits = [d for d in r['storage']['doors'] if d.get('kind') == 'exit']
        self.assertEqual(len(exits), 2)
        self.assertNotIn('N', {d['edge'] for d in exits})        # the dock wall
        self.assertEqual({d.get('to') for d in r['office']['doors']}, {'storage', 'outside'})
        self.assertEqual(S.existing_geometry_verifier(b)['scopes']['topology'], 'PASS')
        self.assertTrue(any('مخرجان للأفراد' in n for n in b['meta']['assumptions']))
        self.assertEqual(b['meta']['acs_stage_diagnostics'][-1]['code'], 'WAREHOUSE_OPENINGS_PLACED')
        ws = PlanWorkspace(verifier=S.existing_geometry_verifier)
        rev = ws.propose(b, brief=BRIEF, requirements=[dict(req('dock_count', 8), evidence='4 أرصفة')],
                         expected_head=None, note='t')
        review = ws.review(rev.id)
        self.assertTrue(review['can_approve'], review['issues'])
        self.assertNotIn('WAREHOUSE_NO_PERSONNEL_EXIT', codes(review['advisories']))

    def test_a_warehouse_of_two_storeys_is_told_the_size_its_stair_needs(self):
        """The planner drew a house's stair in it, and the review refused the paid plan."""
        import acs_life_safety as LS
        size = LS.stair_room_text((4.0, 6.0, 8.0), 'general')
        self.assertIn('8.11 m for a 8.0 m storey height', size)
        for storeys in (1, 2):
            _, requests = run_worker(outline_and_chunk(), [req('dock_count', 8), req('level_count', storeys)])
            sent = json.dumps(requests, ensure_ascii=False)
            self.assertEqual((size in sent, STAIR_ENTRY_TEXT in sent), (storeys == 2,) * 2)

    def test_missing_intents_are_completed_free_from_the_confirmed_total(self):
        result, _ = run_worker(outline_and_chunk(dock_intents=False), [req('dock_count', 6)])
        self.assertEqual(result['provider_calls'], 2)
        self.assertEqual(measure_plan(result['building'])['metrics']['dock_count'], 6)

    def test_position_repair_sends_its_own_compact_policy(self):
        b = model()
        b['floors']['ground']['rooms'][1]['rect'][:2] = [30, 40]
        seen = {}

        def reply(*args, **kwargs):
            seen.update(kwargs)
            rs = rooms(model())
            return json.dumps({'positions': [{'template': 'ground', 'id': k, 'x': v['rect'][0], 'z': v['rect'][1]}
                                             for k, v in rs.items()]})

        with patch('acs_plan_overlap_repair.place_nonoverlapping', return_value=None), \
                patch.object(U, 'call_llm', side_effect=reply):
            fixed = repair_overlap(b, BRIEF, {'used': 2, 'limit': 6})
        self.assertEqual(_geometry(fixed)[0], [])
        self.assertEqual(seen['system_override'], POSITION_REPAIR_SYSTEM)
        self.assertLess(len(POSITION_REPAIR_SYSTEM) * 20, len(U.system_prompt('warehouse')))


class TheBuildingIsCalledWhatItIs(unittest.TestCase):
    """25 Dec 2026, second check: a factory was told of «المستودع», and a note that lets the plan be approved
    said «لا يُعتمد مستودع بلا أبواب تحميل»."""

    def said(self, kind):
        """{code: {severity: message}} of one hall drawn seven ways, under ``kind``."""
        door = {'id': 'd', 'edge': 'S', 'offset': 5, 'width': 1.2, 'height': 2.1}
        dock = {'id': 'k', 'edge': 'N', 'offset': 4, 'width': 3.0, 'height': 3.0, 'count': 9, 'pitch': 4.0}
        out = {}
        for w, d, high, role, more, brief in (
                (50, 30, 8, 'production', {'doors': [door]}, None), (50, 30, 8, 'production', {'doors': []}, None),
                (50, 30, 8, 'shipping', {'doors': [door]}, None), (50, 30, 8, 'production', {'doors': [door]}, 'فيه 4 أرصفة شحن'),
                (20, 20, 8, 'shipping', {'doors': [door], 'docks': [dock]}, None),
                (100, 40, 8, 'production', {'doors': [door]}, None), (100, 40, 6, 'production', {'doors': [door]}, None),
                (200, 170, 8, 'storage', {'doors': []}, None), (200, 200, 6, 'storage', {'doors': []}, None)):
            hall = dict({'id': 'h', 'name': 'صالة', 'role': role, 'rect': [0, 0, w, d], 'walls': 'full', 'windows': []}, **more)
            plan = model((w, d), [], high)
            plan['meta']['type'], plan['floors']['ground']['rooms'] = kind, [hall]
            for found in WP.blocking_findings(plan, brief, []) + WP.check(plan, [], brief or 'صالة'):
                out.setdefault((found['code'], found['severity']), set()).add(found['message'])
        return out

    def test_a_factory_is_never_told_of_a_store(self):
        store = self.said('warehouse')
        for wanted in ('WAREHOUSE_NO_LOADING_DOORS', 'WAREHOUSE_EXITS_SHORT', 'WAREHOUSE_NO_PERSONNEL_EXIT',
                       'WAREHOUSE_EGRESS_DISTANCE', 'WAREHOUSE_DOCKS_DO_NOT_FIT', 'WAREHOUSE_SETBACKS_NOT_STATED'):
            self.assertIn(wanted, {code for code, _ in store})
        self.assertIn(('WAREHOUSE_EGRESS_DISTANCE', 'advisory'), store)
        for kind, one, the in (('factory', 'مصنع', 'المصنع'), ('مصنع بلاستيك', 'مصنع', 'المصنع'),
                               ('industrial', 'مبنى صناعي', 'المبنى الصناعي')):
            told = self.said(kind)
            self.assertEqual(set(told), set(store), "the same rules")
            for key, words in store.items():
                with self.subTest(kind=kind, code=key):
                    self.assertEqual({m.replace(the, 'المستودع').replace(the[1:], 'لمستودع').replace(one, 'مستودع') for m in told[key]},
                                     words)
                    self.assertFalse([m for m in told[key] if 'مستودع' in m.replace(WP.LOADING_INSIDE_PLOT_AR, '')])
        self.assertEqual(self.said('logistics'), store)

    def test_a_note_that_lets_the_plan_be_approved_does_not_say_it_is_refused(self):
        for kind in ('warehouse', 'factory'):
            told = self.said(kind)
            for (code, severity), messages in told.items():
                for message in messages:
                    with self.subTest(kind=kind, code=code, severity=severity):
                        if severity != 'error':
                            self.assertNotRegex(message, 'لا يُعتمد|قبل الاعتماد|(?<!لا )[يت]منع الاعتماد')
            self.assertIn('هذه ملاحظة لا تمنع الاعتماد', ' '.join(told['WAREHOUSE_NO_LOADING_DOORS', 'advisory']))
            self.assertIn('بلا أبواب تحميل: أضفها', ' '.join(told['WAREHOUSE_NO_LOADING_DOORS', 'error']))


class Policy(unittest.TestCase):
    def test_policy_keeps_the_measured_contract_and_a_token_budget(self):
        for phrase in ('non-overlapping', 'Do not add an envelope', '"docks":[{"edge":"N|S|E|W","count":n}]',
                       '35 m', '3.66 m', '16-20 m', 'meta.assumptions', 'clear height'):
            self.assertIn(phrase, PLANNING_SYSTEM)
        # Every character is paid on each outline and plan_chunk call.
        self.assertLessEqual(len(PLANNING_SYSTEM), 2600)

    def test_legacy_warehouse_defaults_follow_the_research(self):
        legacy = U.system_prompt('warehouse')
        for wrong in ('عرض 3.5–3.7 م', 'ارتفاع باب 4.0–4.5 م', 'مساحة مناورة أمامه ≥ 12 م',
                      '"width":3.6,"height":4.2', '≥ 4 مخارج طوارئ', 'التزم بها حرفياً', 'أبعاد قياسية إلزامية',
                      'سلامة وأمن (إلزامي)', 'لا تقل عن 6'):
            self.assertNotIn(wrong, legacy)
        for right in ('2.7–3.0 م عرضًا', '≥ 35 م داخل الأرض', '0.46 م'):
            self.assertIn(right, legacy)

    def test_the_image_ships_the_module(self):
        sources = [w for line in (ROOT / 'Dockerfile').read_text().splitlines()
                   for w in (shlex.split(line, comments=True) or [''])[1:-1]
                   if line.startswith('COPY')]
        self.assertIn('warehouse_planning.py', sources)


if __name__ == '__main__':
    unittest.main()
