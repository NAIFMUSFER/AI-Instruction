"""Livable apartments from the quick generator (owner QA 2026-11-29, R-6), offline.

The QA found a 4 x 4 m living room beside a 4 x 7 m bedroom on the card
«صالة أوسع», 2.8 x 7 m and 8.5 x 3 m strip bedrooms, two unequal flats (about
4 m and 7 m wide) on one floor and no lift in four storeys. Here:
acs_apartment_quality measures those rules; prepare_layout repairs what a
moved wall or a swap clears for free and otherwise sends the findings with the
layout repair call inside the job's ceiling; the review states what is left
as advisory notes; the manifest and the prompt carry the lift assumption and
the card's room sizes. The model is stubbed: no provider or network is used.
"""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import acs_apartment_quality as Q
import acs_plot_layout as L
import acs_plot_rules as P
import acs_residential_generation as G
import acs_understand as U
import acs_workspace_service as S
from acs_provider_budget import consume
from acs_residential_manifest import manifest

BRIEF = ('أبغى عمارة سكنية في الرياض. عرض الأرض ٢٠ متر وعمق الأرض ٢٥ متر. عدد الأدوار ٣ شاملة الأرضي.\n'
         'أبغى شقتين في كل دور، ومدخل كل شقة من بسطة الدرج المشترك. خلّ غرف النوم بعيدة عن مدخل الضيوف.\n\n'
         'نوع المشروع: سكني / عمارة / فيلا\nإجمالي الشقق: 4\nعدد الشقق في كل دور: 2\n'
         'الخيار المختار: صالة أوسع؛ لكل شقة 2 غرف نوم وصالة ومطبخ و2 دورات مياه و0 مجلس مستقل.\n'
         'توزيع الشقق من الأرضي إلى الأعلى: 2، 2.\nالمدينة: الرياض؛ جهة الشارع: لا أعرف الآن.')
PILOTIS = {'streets': [], 'setbacks_m': {}, 'parking': {'placement': 'pilotis'}, 'landing_entries': False}


def req(rid, metric, expected, role=None):
    row = {'id': rid, 'metric': metric, 'expected': expected, 'confirmed': True, 'source': 'inferred'}
    if role:
        row['role'] = role
    return row


def rows(levels=3, units=4, per_level=2, beds=2, majlis=0):
    out = [req('w', 'site_width_m', 20), req('d', 'site_depth_m', 25), req('l', 'level_count', levels),
           req('u', 'unit_count', units), req('pl', 'unit_count_per_level', per_level)]
    for role, n in (('bedroom', beds), ('living', 1), ('kitchen', 1), ('bathroom', 2), ('majlis', majlis)):
        out += [req('t-' + role, 'room_count', n * units, role), req('u-' + role, 'room_count_per_unit', n, role)]
    return out


ROWS = rows()
RULES = P.resolve(PILOTIS, BRIEF, ROWS, 'A')


def layout():
    """The example's pilotis layout (the bounded fallback) without openings: a sound plan."""
    building = L.propose(BRIEF, ROWS, RULES)
    for floor in building['floors'].values():
        for room in floor['rooms']:
            for key in ('doors', 'windows', 'points'):
                room.pop(key, None)
    building['meta'] = {'assumptions': []}
    return building


def room(building, rid, template='residential_2'):
    return next(r for r in building['floors'][template]['rooms'] if r['id'] == rid)


def flat(prefix='residential_2_apartment_1_'):
    return lambda name: prefix + name


A1 = flat()


def codes(items):
    return sorted(i['code'] for i in items)


def plan(rooms, levels=1, brief='عمارة سكنية', template='t'):
    """A bare apartment building: one template on ``levels`` storeys."""
    return {'site': {'w': 40, 'd': 40}, 'floor_height': 3.2, 'wall_h': 3.0, 'wall_t': 0.2,
            'levels': [{'index': i, 'template': template} for i in range(levels)],
            'floors': {template: {'rooms': rooms}}, 'meta': {}}


def r(rid, role, rect, unit='apartment_1', **extra):
    out = {'id': rid, 'name': rid, 'role': role, 'rect': rect, 'walls': ['N', 'S', 'E', 'W']}
    if unit:
        out['unit_id'] = unit
    out.update(extra)
    return out


class Measures(unittest.TestCase):
    def test_separate_sleeping_suites_are_not_flats_with_equal_programs(self):
        homes = plan([r('b1', 'bedroom', [0, 0, 4, 4]),
                      r('b2', 'bedroom', [8, 0, 6, 6], unit='suite_2')])
        self.assertIn('APT_UNITS_UNBALANCED', codes(Q.check(homes, 'عمارة شقق', [])))
        homes['meta']['type'] = 'istiraha'
        self.assertNotIn('APT_UNITS_UNBALANCED', codes(Q.check(homes, 'استراحة فيها وحدتا نوم', [])))
        homes['floors']['t']['rooms'].extend([r('l1', 'living', [0, 4, 4, 4]),
                                             r('l2', 'living', [8, 6, 6, 6], unit='suite_2')])
        self.assertIn('APT_UNITS_UNBALANCED', codes(Q.check(homes, 'استراحة فيها شقتان', [])))

    def test_the_qa_living_room_and_strip_bedrooms(self):
        # R-6: «صالة أوسع» drew a 4 x 4 m living room beside a 4 x 7 m bedroom,
        # and 2.8 x 7 m bedrooms.
        b = plan([r('liv', 'living', [0, 0, 4, 4]), r('bed1', 'bedroom', [4, 0, 4, 7]),
                  r('bed2', 'bedroom', [8, 0, 2.8, 7]), r('kit', 'kitchen', [0, 4, 2.4, 5])])
        found = Q.check(b, 'عمارة سكنية\nالخيار المختار: صالة أوسع؛ لكل شقة 2 غرف نوم', [])
        self.assertEqual(codes(found), ['APT_LIVING_SMALLER_THAN_BEDROOM', 'APT_OPTION_LIVING_SMALL', 'APT_ROOM_PROPORTION'])
        by = {f['code']: f for f in found}
        self.assertEqual(by['APT_ROOM_PROPORTION']['room_ref'], ['t', 'bed2'])
        # Owner launch test 2026-12-02 (A-9): sizes in the owner's messages are clear, between
        # the 0.2 m wall faces (the 2.8 x 7 m rectangle is 2.60 x 6.80 m clear); a centreline
        # figure is said as one.
        self.assertIn('2.60 × 6.80 م صافيًا، طولها 2.5 مرة عرضها', by['APT_ROOM_PROPORTION']['message'])
        self.assertIn('صالة الشقة 3.80 × 3.80 م صافيًا (14.4 م² صافية) أصغر من أكبر غرفة نوم فيها (25.8 م² صافية)',
                      by['APT_LIVING_SMALLER_THAN_BEDROOM']['message'])
        self.assertIn('اخترت «صالة أوسع» وصالة هذه الشقة 14.4 م² صافية فقط (16 م² على محاور الجدران)',
                      by['APT_OPTION_LIVING_SMALL']['message'])
        self.assertTrue(all(f['severity'] == 'advisory' and f['message'].startswith('[t/') for f in found))
        # The same plan on another card: no «صالة أوسع» promise to keep.
        self.assertNotIn('APT_OPTION_LIVING_SMALL', codes(Q.check(b, 'الخيار المختار: خصوصية الضيوف', [])))

    def test_the_proportion_rule_is_one_to_two_with_drawing_tolerance_and_spares_kitchens(self):
        def ratio_codes(rect, role='bedroom'):
            b = plan([r('liv', 'living', [0, 0, 6, 6]), r('bed', 'bedroom', [0, 6, 4, 4]), r('x', role, rect)])
            return [f['code'] for f in Q.check(b, 'عمارة', []) if f['code'] == 'APT_ROOM_PROPORTION']
        self.assertEqual(ratio_codes([6, 0, 3, 6]), [], '1:2 furnishes')
        self.assertEqual(ratio_codes([6, 0, 3, 6.3]), [], '1:2.1 is within the drawing tolerance')
        self.assertEqual(ratio_codes([6, 0, 3, 6.4]), ['APT_ROOM_PROPORTION'])
        self.assertEqual(ratio_codes([6, 0, 3, 8.5]), ['APT_ROOM_PROPORTION'], 'R-6: the 8.5 x 3 m bedroom')
        self.assertEqual(ratio_codes([6, 0, 2.4, 5], role='kitchen'), [], 'a galley kitchen')
        for role in ('living', 'majlis', 'dining', 'office'):
            self.assertEqual(ratio_codes([6, 0, 2.8, 7], role=role), ['APT_ROOM_PROPORTION'], role)

    def test_unequal_flats_of_one_program_are_noted_unless_the_brief_asks(self):
        def two(width2, beds2=1):
            rooms = [r('l1', 'living', [0, 0, 4, 5]), r('b1', 'bedroom', [0, 5, 4, 4]),
                     r('l2', 'living', [5, 0, width2, 5], unit='apartment_2')]
            rooms += [r('b2_%d' % i, 'bedroom', [5, 5 + 4 * i, width2, 4], unit='apartment_2') for i in range(beds2)]
            return plan(rooms + [r('land', 'lobby', [4, 0, 1, 9], unit=None)])
        self.assertEqual(codes(Q.check(two(4), 'عمارة', [])), [])
        found = Q.check(two(7), 'عمارة', [])                              # R-6: ~4 m and ~7 m wide
        self.assertEqual(codes(found), ['APT_UNITS_UNBALANCED'])
        self.assertIn('36 م² مقابل 63 م²', found[0]['message'])
        self.assertEqual(found[0]['room_ref'][0], 't')
        self.assertEqual(codes(Q.check(two(4.6), 'عمارة', [])), [], 'within 15 %')
        for brief in ('عمارة فيها شقة كبيرة وشقة صغيرة في كل دور', 'أبغى الشقتين بمساحات مختلفة'):
            self.assertEqual(codes(Q.check(two(7), brief, [])), [], brief)
        self.assertEqual(codes(Q.check(two(7, beds2=2), 'عمارة', [])), [], 'different programs are not compared')

    def test_four_storeys_need_a_lift_unless_the_brief_rules_it_out(self):
        rooms = [r('liv', 'living', [0, 0, 5, 5]), r('bed', 'bedroom', [5, 0, 4, 4]),
                 r('st', 'stairs', [0, 5, 3, 5], unit=None, core_id='s')]
        self.assertEqual(codes(Q.check(plan(rooms, levels=3), 'عمارة', [])), [])
        found = Q.check(plan(rooms, levels=4), 'عمارة', [])
        self.assertEqual(codes(found), ['APT_LIFT_MISSING'])
        self.assertTrue(found[0]['message'].startswith('المبنى 4 أدوار بلا مصعد. افتراض ACS'))
        self.assertNotIn('room_ref', found[0])
        self.assertEqual(codes(Q.check(plan(rooms, levels=4), 'عمارة بدون مصعد', [])), [])
        lifted = rooms + [r('lift', 'elevator', [3, 5, 2, 2.2], unit=None, core_id='e')]
        self.assertEqual(codes(Q.check(plan(lifted, levels=4), 'عمارة', [])), [])

    def test_a_villa_is_not_read_as_flats(self):
        house = plan([r('liv', 'living', [0, 0, 3, 3], unit='house'), r('bed', 'bedroom', [3, 0, 4, 7], unit='house')])
        self.assertEqual(Q.check(house, 'فيلا عائلية', [req('u', 'unit_count', 1)]), [])
        self.assertEqual(codes(Q.check(house, 'عمارة سكنية', [])), ['APT_LIVING_SMALLER_THAN_BEDROOM'], 'the same rooms as a flat')

    def test_the_example_layout_has_no_finding(self):
        self.assertEqual(Q.check(layout(), BRIEF, ROWS), [])


# QA 2026-12-10 (H1): the example's setbacks are measured to the walls' outer faces, so its
# flats' rectangles (on the wall centre lines) start half a wall inside them: flat 1's room
# column is x 2.1 .. 5.87 (3.77 m) and z 7.1 .. 22.9 (it was x 2.0 .. 5.83 and z 7.0 .. 23.0).
# The edits below keep the same rooms in that column.
class PrepareLayout(unittest.TestCase):
    def run_prepare(self, building, budget, provider=None):
        calls = []

        def stub(text, **kw):
            consume()
            calls.append(kw)
            if provider is None:
                raise AssertionError('no paid call expected')
            return provider(text, **kw)
        with patch.object(U, 'call_llm', side_effect=stub):
            from acs_provider_budget import limited
            with limited(budget['limit'], budget['used']) as live:
                out = G.prepare_layout(copy.deepcopy(building), BRIEF, ROWS, live, plot=RULES)
        return out, calls

    def test_a_moved_wall_gives_the_living_room_its_size_for_free(self):
        bad = layout()
        room(bad, A1('living_1'))['rect'] = [2.1, 7.1, 3.77, 4.0]      # 15.1 m2
        room(bad, A1('bedroom_1'))['rect'] = [2.1, 11.1, 3.77, 7.0]    # 26.4 m2
        # The two rooms share 11 m on the 0.05 m grid the free re-cut uses (bedroom 2 drawn
        # from 18.1 m, not the layout's 18.11 m), as the old frame's 11.15 m did.
        room(bad, A1('bedroom_2'))['rect'] = [2.1, 18.1, 3.77, 4.8]
        self.assertEqual(codes(Q.check(bad, BRIEF, ROWS)), ['APT_LIVING_SMALLER_THAN_BEDROOM', 'APT_OPTION_LIVING_SMALL'])
        out, calls = self.run_prepare(bad, {'used': 2, 'limit': 8})
        self.assertEqual(calls, [], 'no paid call')
        self.assertEqual(Q.check(out, BRIEF, ROWS), [])
        hall, bed = room(out, A1('living_1')), room(out, A1('bedroom_1'))
        self.assertGreaterEqual(hall['rect'][2] * hall['rect'][3], bed['rect'][2] * bed['rect'][3])
        self.assertEqual(hall['rect'][1] + hall['rect'][3], bed['rect'][1], 'the shared wall moved; nothing else')
        note = [a for a in out['meta']['assumptions'] if a.startswith('عُدّلت مقاسات غرف في الشقق')]
        self.assertEqual(len(note), 1)
        # Clear sizes between the wall faces (A-9), not the 3.77 x 4 m rectangle unlabelled.
        self.assertIn('«صالة 1 — الشقة 1» من 3.57 × 3.80 م صافيًا إلى 3.57 × 5.30 م صافيًا', note[0])

    def test_the_moved_wall_leaves_the_living_room_no_smaller_than_the_bedroom(self):
        # Live QA 2026-12-10: bedroom 2 from the layout's 18.11 m leaves 11.01 m to share. The
        # smallest move (5.50 / 5.51 m) cleared the finding within its 0.05 m2 slack, and the
        # note said the living room was at least the largest bedroom beside 3.57 x 5.30 and
        # 3.57 x 5.31 m. The next cut keeps the note true.
        bad = layout()
        room(bad, A1('living_1'))['rect'] = [2.1, 7.1, 3.77, 4.0]
        room(bad, A1('bedroom_1'))['rect'] = [2.1, 11.1, 3.77, 7.01]
        room(bad, A1('bedroom_2'))['rect'] = [2.1, 18.11, 3.77, 4.79]
        out, calls = self.run_prepare(bad, {'used': 2, 'limit': 8})
        self.assertEqual(calls, [], 'no paid call')
        self.assertEqual(Q.check(out, BRIEF, ROWS), [])
        hall, bed = room(out, A1('living_1')), room(out, A1('bedroom_1'))
        self.assertGreaterEqual(hall['rect'][3], bed['rect'][3])
        self.assertEqual(round(hall['rect'][1] + hall['rect'][3], 4), round(bed['rect'][1], 4), 'the shared wall moved')
        note = [a for a in out['meta']['assumptions'] if a.startswith('عُدّلت مقاسات غرف في الشقق')]
        self.assertEqual(len(note), 1)
        self.assertIn('«صالة 1 — الشقة 1» من 3.57 × 3.80 م صافيًا إلى 3.57 × 5.35 م صافيًا', note[0])

    def test_the_living_room_does_not_grow_by_taking_a_room_below_its_least_size(self):
        """The review blocks a dining room under 11.2 m2 clear. The cut that also gave the living
        room the card's size left it 3.57 x 2.95 m (10.5 m2): it was refused whole, no smaller cut
        was tried, and the living room stayed smaller than the bedroom."""
        bad = layout()
        room(bad, A1('living_1'))['rect'] = [2.1, 7.1, 3.77, 3.5]
        room(bad, A1('bedroom_1'))['rect'] = [2.1, 15.7, 3.77, 3.6]
        room(bad, A1('bedroom_2'))['rect'] = [2.1, 19.3, 3.77, 3.6]
        bad['floors']['residential_2']['rooms'].append(
            {'id': A1('dining_1'), 'name': 'غرفة طعام', 'role': 'dining', 'unit_id': 'apartment_1',
             'rect': [2.1, 10.6, 3.77, 5.1], 'walls': ['N', 'S', 'E', 'W']})
        self.assertEqual(codes(Q.check(bad, BRIEF, ROWS)), ['APT_LIVING_SMALLER_THAN_BEDROOM', 'APT_OPTION_LIVING_SMALL'])
        out, calls = self.run_prepare(bad, {'used': 6, 'limit': 8})
        self.assertEqual(calls, [], 'no paid call')
        hall, table = room(out, A1('living_1'))['rect'], room(out, A1('dining_1'))['rect']
        self.assertEqual((round(hall[3], 2), round(table[3], 2)), (3.6, 5.0), 'the cut both rooms bear is made')
        self.assertEqual(codes(Q.check(out, BRIEF, ROWS)), ['APT_OPTION_LIVING_SMALL'])
        from acs_residential_access import fits_minimum
        self.assertTrue(all(fits_minimum(r, r['rect'][2], r['rect'][3])
                            for r in out['floors']['residential_2']['rooms'] if r.get('unit_id') == 'apartment_1'))

    def test_a_strip_bedroom_is_recut_with_its_neighbour(self):
        # R-6's strip: a bedroom 3.77 x 8.08 m (1:2.14) behind a 1.5 m sliver of a bedroom.
        bad = layout()
        room(bad, A1('bedroom_1'))['rect'] = [2.1, 13.32, 3.77, 1.5]
        room(bad, A1('bedroom_2'))['rect'] = [2.1, 14.82, 3.77, 8.08]
        # The strip and the 3.77 x 1.5 m sliver (1:2.51) both break the 1:2 rule.
        self.assertEqual(codes(Q.check(bad, BRIEF, ROWS)), ['APT_LIVING_SMALLER_THAN_BEDROOM', 'APT_ROOM_PROPORTION', 'APT_ROOM_PROPORTION'])
        out, calls = self.run_prepare(bad, {'used': 2, 'limit': 8})
        self.assertEqual(calls, [])
        self.assertEqual(Q.check(out, BRIEF, ROWS), [])
        one, two = room(out, A1('bedroom_1'))['rect'], room(out, A1('bedroom_2'))['rect']
        self.assertEqual(round(one[1] + one[3], 2), two[1], 'the two bedrooms still share their wall')
        self.assertEqual(round(one[3] + two[3], 2), 9.58, 'and fill the same rectangle')
        self.assertGreaterEqual(min(one[2:]), 2.7)
        self.assertLessEqual(max(two[2:]) / min(two[2:]), 2.1)

    def test_a_swap_is_never_made_at_the_flat_door(self):
        # The living room 3 m deep at the front, a 9 m strip bedroom at the back: the
        # strip is re-cut for free; swapping the living room to the back would put a
        # bedroom 2.8 m from the flat's door, so it is left to the repair call.
        bad = layout()
        room(bad, A1('living_1'))['rect'] = [2.1, 7.1, 3.77, 3.0]
        room(bad, A1('bedroom_1'))['rect'] = [2.1, 10.1, 3.77, 4.0]
        room(bad, A1('bedroom_2'))['rect'] = [2.1, 14.1, 3.77, 8.8]
        out, calls = self.run_prepare(bad, {'used': 8, 'limit': 8})
        self.assertEqual(calls, [])
        self.assertEqual(codes(Q.check(out, BRIEF, ROWS)), ['APT_LIVING_SMALLER_THAN_BEDROOM', 'APT_OPTION_LIVING_SMALL'])
        self.assertEqual(room(out, A1('living_1'))['rect'], [2.1, 7.1, 3.77, 3.0], 'no bedroom moved to the door')
        self.assertLessEqual(max(room(out, A1('bedroom_2'))['rect'][2:]) / min(room(out, A1('bedroom_2'))['rect'][2:]), 2.1)

    def test_a_swap_away_from_the_door_is_free(self):
        # The flat's door is where its entrance meets the landing, at (1, 0).
        common = [r('land', 'lobby', [0, -2, 2, 2], unit=None)]
        far = [r('e', 'entrance', [0, 0, 2, 2]), r('c', 'corridor', [0, 2, 2, 10]), r('b2', 'bedroom', [2, 0, 4, 6]),
               r('b1', 'bedroom', [2, 6, 4, 3]), r('liv', 'living', [2, 9, 4, 3])]
        cuts = Q._recuts(far, None, common)
        self.assertIn((0, 0.0, {'liv': [2, 0, 4, 6], 'b2': [2, 9, 4, 3]}), cuts, 'the bedroom goes to the back')
        near = [r('e', 'entrance', [0, 0, 2, 2]), r('c', 'corridor', [0, 2, 2, 10]), r('liv', 'living', [2, 0, 4, 3]),
                r('b1', 'bedroom', [2, 3, 4, 3]), r('b2', 'bedroom', [2, 6, 4, 6])]
        self.assertEqual(Q._recuts(near, None, common), [], 'a bedroom never takes the place by the door')

    def test_findings_left_ride_on_the_repair_call_and_a_better_repair_is_kept(self):
        bad = layout()
        room(bad, A1('living_1'))['rect'] = [2.1, 7.1, 3.77, 3.0]
        room(bad, A1('bedroom_1'))['rect'] = [2.1, 10.1, 3.77, 4.0]
        room(bad, A1('bedroom_2'))['rect'] = [2.1, 14.1, 3.77, 8.8]
        good = layout()
        seen = []

        def provider(text, **kw):
            seen.append((json.loads(text), kw.get('system_override') or ''))
            return json.dumps({'floors': {t: {'rooms': [{k: x[k] for k in ('id', 'name', 'role', 'unit_id', 'core_id', 'rect', 'walls')
                                                         if k in x} for x in f['rooms']]} for t, f in good['floors'].items()}},
                              ensure_ascii=False)
        out, calls = self.run_prepare(bad, {'used': 2, 'limit': 8}, provider)
        self.assertEqual([c.get('stage') for c in calls], ['repair'], 'one call, inside the ceiling')
        context, system = seen[0]
        self.assertIn('APT_LIVING_SMALLER_THAN_BEDROOM', codes(context['findings']))
        self.assertIn('APARTMENT QUALITY', system)
        apt = [f for f in context['findings'] if f['code'].startswith('APT_')]
        self.assertTrue(all(f['fix'] and isinstance(f['measured'], dict) for f in apt))
        self.assertEqual(Q.check(out, BRIEF, ROWS), [], 'the repaired layout is kept')

    def test_no_repair_call_when_the_openings_would_lose_their_calls(self):
        bad = layout()
        room(bad, A1('living_1'))['rect'] = [2.1, 7.1, 3.77, 3.0]
        room(bad, A1('bedroom_1'))['rect'] = [2.1, 10.1, 3.77, 4.0]
        room(bad, A1('bedroom_2'))['rect'] = [2.1, 14.1, 3.77, 8.8]
        out, calls = self.run_prepare(bad, {'used': 6, 'limit': 8})
        self.assertEqual(calls, [])
        self.assertIn('APT_LIVING_SMALLER_THAN_BEDROOM', codes(Q.check(out, BRIEF, ROWS)), 'kept and stated, not failed')

    def test_the_finding_identity_ignores_measured_numbers(self):
        a = {'code': 'APT_ROOM_PROPORTION', 'room_ref': ['t', 'x'], 'fix': 'f', 'measured': {'ratio': 2.3}}
        self.assertEqual(G._finding_key(a), G._finding_key(dict(a, measured={'ratio': 2.2})))


class Review(unittest.TestCase):
    def test_the_review_states_what_is_left_as_advisory_notes(self):
        from test_connected_workspace import WorkspaceLifecycle, Runner, PROJECT, ACTOR
        bad = L.propose(BRIEF, ROWS, RULES)
        room(bad, A1('living_1'))['rect'] = [2.1, 7.1, 3.77, 3.0]
        room(bad, A1('bedroom_1'))['rect'] = [2.1, 10.1, 3.77, 4.0]
        room(bad, A1('bedroom_2'))['rect'] = [2.1, 14.1, 3.77, 8.8]
        for item in room(bad, A1('living_1')), room(bad, A1('bedroom_1')), room(bad, A1('bedroom_2')):
            item['doors'], item['windows'] = [], []
        fixture = WorkspaceLifecycle()
        fixture.setUp()
        try:
            # FB-15: the rooms left with no door block approval, so the job ends
            # «needs repair»; the plan is still saved as a draft with its review.
            with self.assertRaises(S.PlanNeedsRepair):
                S.generate_and_save(fixture.store, PROJECT, ACTOR, {
                    'action': 'generate', 'job_id': '00000000-0000-4000-8000-000000000001', 'brief': BRIEF, 'requirements': ROWS,
                    'option': 'A', 'confirmed': True, 'max_provider_calls': 8, 'expected_head': None, 'plot': PILOTIS},
                    runner=Runner(bad))
            view = S.view(fixture.store, PROJECT, ACTOR)
        finally:
            fixture.tearDown()
        apt = [f for f in view['review_findings'] if str(f['code']).startswith('APT_')]
        # The moved bedroom's door now stands across the end of its wall (0.56 m of it opens into the room).
        self.assertEqual(sorted({f['code'] for f in apt}), ['APT_DOOR_NARROW', 'APT_LIVING_SMALLER_THAN_BEDROOM',
                                                            'APT_OPTION_LIVING_SMALL', 'APT_ROOM_PROPORTION'])
        self.assertTrue(all(f['severity'] == 'advisory' and f['message'].startswith('ملاحظة استشارية لا تمنع الاعتماد: ')
                            for f in apt))
        # One note a room: the same living room was also told as smaller than the master bedroom (26 Dec 2026).
        said = [tuple(f['room_ref']) for f in view['review_findings']
                if f['code'] in ('APT_LIVING_SMALLER_THAN_BEDROOM', 'LIVING_SMALLER_THAN_MASTER')]
        self.assertEqual(sorted(set(said)), sorted(said))

    def test_a_transcribed_plan_is_not_judged(self):
        import inspect
        import acs_plan_review as R
        text = inspect.getsource(R)
        self.assertIn('if not geometry_issues and not single and not transcription:', text)


class LiftAndSizes(unittest.TestCase):
    def test_four_storeys_get_a_lift_zone_and_the_assumption(self):
        brief = 'عمارة سكنية من ٤ أدوار'
        four = rows(levels=4, units=8, per_level=2)
        cp = manifest(brief, four)
        self.assertEqual(sum(z['role'] == 'elevator' for z in cp['zones']), 1)
        self.assertIn(Q.LIFT_NOTE, cp['envelope']['meta']['assumptions'])
        self.assertEqual(sum(z['role'] == 'elevator' for z in manifest(brief, rows(units=6))['zones']), 0, 'three storeys')
        self.assertIsNone(manifest(brief + ' بدون مصعد', four), 'a negated lift is left to the planner, as before')
        lifted = manifest(brief + ' مع مصعد', four)
        self.assertEqual(sum(z['role'] == 'elevator' for z in lifted['zones']), 1)
        self.assertNotIn(Q.LIFT_NOTE, lifted['envelope']['meta']['assumptions'], 'asked for: no assumption')
        rules = P.resolve(PILOTIS, brief, rows(levels=4, units=6, per_level=2), 'A')
        plotted = manifest(brief, rows(levels=4, units=6, per_level=2), rules)
        self.assertEqual(sum(z['role'] == 'elevator' for z in plotted['zones']), 2, 'pilotis ground and the typical floor')
        self.assertIn(Q.LIFT_NOTE, plotted['envelope']['meta']['assumptions'])

    def test_the_saudi_dialect_rules_the_lift_out(self):
        """Review 51: «ما أبي مصعد» and «مو لازم مصعد» got a lift and the 4-storey lift note,
        and «فيلا مع مصعد» was read as ruling the lift out (the «لا» ending «فيلا»)."""
        brief = 'عمارة سكنية من ٤ أدوار، '
        four = rows(levels=4, units=8, per_level=2)
        rooms = [r('liv', 'living', [0, 0, 5, 5]), r('bed', 'bedroom', [5, 0, 4, 4]),
                 r('st', 'stairs', [0, 5, 3, 5], unit=None, core_id='s')]
        for said in ('ما أبي مصعد', 'ما أبغى مصعد', 'ما نبغى مصعد', 'مانبي مصعد', 'ما نحتاج مصعد', 'مو لازم مصعد',
                     'المصعد مو لازم', 'المصعد غير ضروري', 'لا أبي مصعد', 'بدون مصعد'):
            self.assertTrue(Q.lift_ruled_out(brief + said), said)
            self.assertIsNone(manifest(brief + said, four), said)
            self.assertEqual(codes(Q.check(plan(rooms, levels=4), brief + said, [])), [], said)
        for said in ('فيلا مع مصعد', 'فيلا فيها مصعد داخلي', 'عمارة مع مصعد', 'عمارة'):
            self.assertFalse(Q.lift_ruled_out(said), said)
        self.assertEqual(codes(Q.check(plan(rooms, levels=4), brief + 'والفيلا مع مصعد', [])), ['APT_LIFT_MISSING'])

    def test_the_outline_path_is_told_and_the_plan_discloses_it(self):
        seen = []

        def provider(text, **kw):
            seen.append(text)
            raise RuntimeError('stop')
        brief = 'عمارة سكنية من ٤ أدوار فيها قبو'   # «قبو»: no manifest, the full outline
        four = rows(levels=4, units=8, per_level=2)
        with patch.object(U, 'call_llm', side_effect=provider), self.assertRaises(Exception):
            S.generate_plan_candidate(brief, four, 'A', 8)
        self.assertIn(Q.LIFT_PROMPT, seen[0])
        seen.clear()
        with patch.object(U, 'call_llm', side_effect=provider), self.assertRaises(Exception):
            S.generate_plan_candidate(brief + ' بدون مصعد', four, 'A', 8)
        self.assertNotIn(Q.LIFT_PROMPT, seen[0])
        lifted = plan([r('st', 'stairs', [0, 0, 3, 5], unit=None), r('lift', 'elevator', [3, 0, 2, 2.2], unit=None)], levels=4)
        self.assertIn(Q.LIFT_NOTE, Q.disclose_lift(lifted)['meta']['assumptions'])
        self.assertEqual(Q.disclose_lift(lifted)['meta']['assumptions'].count(Q.LIFT_NOTE), 1)
        self.assertNotIn('assumptions', Q.disclose_lift(plan([r('st', 'stairs', [0, 0, 3, 5], unit=None)]))['meta'])

    def test_a_confirmed_floor_program_of_four_storeys_gets_a_lift_unless_stated(self):
        import acs_floor_program as F
        levels = [{'units': [{}]}] * 4
        self.assertTrue(F.elevator({'core': {'elevator': None}, 'levels': levels}, 'عمارة'))
        self.assertFalse(F.elevator({'core': {'elevator': False}, 'levels': levels}, 'عمارة'))
        self.assertFalse(F.elevator({'core': {'elevator': None}, 'levels': levels[:3]}, 'عمارة'))
        self.assertFalse(F.elevator({'core': {'elevator': None}, 'levels': levels}, 'عمارة بدون مصعد'))

    def test_the_card_room_sizes_reach_the_planner(self):
        zones = manifest(BRIEF, ROWS, RULES)['zones']
        target = {z['id']: z.get('target_m') for z in zones}
        self.assertEqual(target[A1('living_1')], [4.0, 6.0], 'card A: the larger living room')
        self.assertEqual(target[A1('bedroom_1')], [3.3, 3.6])
        self.assertIsNone(target['residential_2_landing'])
        other = manifest(BRIEF.replace('صالة أوسع', 'غرف أكثر للأسرة'), ROWS, RULES)['zones']
        self.assertEqual({z['id']: z.get('target_m') for z in other}[A1('living_1')], [3.6, 5.0])
        self.assertTrue(all('target_m' not in z for z in manifest('عمارة سكنية', ROWS, RULES)['zones']), 'no card, no sizes')
        for program in (G.ROOM_PROGRAM, G.ROOM_PROGRAM_PLOT):
            self.assertIn('الصالة بمساحة أكبر غرفة نوم على الأقل', program)
            self.assertIn('target_m', program)


class ParkingWords(unittest.TestCase):
    def test_the_server_refusal_is_two_short_sentences_with_the_choice(self):
        from acs_plan_review import PlanError
        six = rows(levels=3, units=6, per_level=2)
        with self.assertRaises(PlanError) as caught:
            P.resolve({'streets': [], 'parking': {'placement': 'front_setback'}}, 'عمارة سكنية', six, 'A')
        self.assertEqual(caught.exception.code, 'PLOT_PARKING_DOES_NOT_FIT')
        message = str(caught.exception.args[-1]) if caught.exception.args else ''
        text = getattr(caught.exception, 'message', message)
        self.assertIn('اختر في «مكان المواقف» «تحت المبنى» (بيلوتي) أو «في قبو».', text)
        self.assertLessEqual(len(text.split()), 30, text)
        self.assertNotIn('بدون مواقف في هذا المقترح', text)


if __name__ == '__main__':
    unittest.main()
