"""The villa prompt carries the confirmed program; the repair keeps villas livable.

Offline: the model is stubbed (no key, no network). The fixtures are the
sanitized live villa job bc82d27f and a livable villa on the same plot
(fixtures/villa_program). The outline call shows the planning prompt and policy
a villa generation sends; a resumed layout shows the repair stage receiving the
villa findings and, when it cannot fix them, the job still saving a plan whose
review states why it is not approvable.
"""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import acs_residential_generation as R
import acs_understand as U
import acs_workspace_service as S
from acs_provider_budget import consume
from acs_workspace_progress import planning_system
from test_villa_program import PLOT, codes, fixture, review


# ── offline generation: the model is stubbed ────────────────────────────────
class Stop(Exception):
    pass


def layout_of(model):
    """The pre-openings layout a generation holds before the detail stage."""
    keep = ('id', 'name', 'role', 'rect', 'walls', 'wall_h', 'unit_id', 'core_id')
    return {t: {'rooms': [{k: r[k] for k in keep if k in r} for r in model['floors'][t]['rooms']]}
            for t in ('ground', 'upper')}


def building_of(model):
    return {'site': dict(model['site']), 'floor_height': 3.2, 'wall_h': 3.0, 'wall_t': 0.2,
            'levels': [{'id': 'L0', 'index': 0, 'template': 'ground'}, {'id': 'L1', 'index': 1, 'template': 'upper'}],
            'floors': layout_of(model), 'meta': {}}


LIVE_RULES = S.plot_rules


def as_planned(command):
    """The plot rules the live job bc82d27f was planned with (before live QA
    2026-12-10, H1): the buildable envelope on the walls' centrelines. Today's rules
    keep the walls' outer faces inside the setbacks, so the live layout, drawn flush
    to that envelope, stands half a wall past today's on its outer sides."""
    planned = dict(LIVE_RULES(command))
    planned['envelope'] = planned.pop('envelope_faces')
    planned.pop('envelope_wall_t')
    return planned


class Provider:
    """Stands in for the model: repairs with ``repair`` and details from ``openings``."""
    def __init__(self, openings, repair=None):
        self.openings, self.repair, self.calls = openings, repair, []

    def __call__(self, text, **kwargs):
        stage = kwargs['stage']
        self.calls.append((stage, text, kwargs.get('system_override') or planning_system(stage)))
        consume()
        if stage == 'repair':
            return json.dumps({'floors': self.repair} if self.repair is not None else {}, ensure_ascii=False)
        if stage == 'detail':
            context = json.loads(text)
            rooms = {r['id']: r for r in self.openings['floors'][context['target_template']]['rooms']}
            return json.dumps({'rooms': [{k: rooms[i].get(k, []) for k in ('doors', 'windows', 'points')} | {'id': i}
                                         for i in context['requested_ids']]}, ensure_ascii=False)
        raise Stop(stage)


class VillaGeneration(unittest.TestCase):
    def setUp(self):
        self.live, self.livable = fixture('job_bc82d27f'), fixture('villa_livable')
        self.brief, self.rows = self.livable['brief'], self.livable['requirements']

    def test_the_villa_prompt_and_policy_carry_the_confirmed_program(self):
        provider = Provider(self.livable['model'])
        with patch.object(U, 'call_llm', side_effect=provider), self.assertRaises(Stop):
            S.generate_plan_candidate(self.brief, self.rows, 'B', 8, plot=PLOT)
        stage, prompt, policy = provider.calls[0]
        self.assertEqual(stage, 'outline')
        for text in ('برنامج الفيلا المؤكد', '- غرف النوم: 4 غرف مستقلة role=bedroom، منها 1 بحمام خاص',
                     '- الحمامات ودورات المياه: 5 بالضبط role=bathroom', 'دورة مياه الضيوف في الدور الأرضي',
                     '«غرف النوم»', 'المطبخ على جدار خارجي', '- غرفة خادمة: لا.'):
            self.assertIn(text, prompt)
        self.assertTrue(policy.startswith(R.PLANNING_SYSTEM + R.SINGLE_DWELLING_PLANNING))
        self.assertIn('Every bedroom is its own room', policy)
        self.assertIn('خصص لكل طفل موضع سرير', prompt)
        self.assertIn('1.20 m clear main corridors', policy)
        self.assertIn('same-floor bath outside guest traffic', policy)

    def test_apartment_prompts_are_unchanged(self):
        rows = [{'id': m, 'metric': m, 'expected': v, 'confirmed': True, 'source': 'inferred'}
                for m, v in (('site_width_m', 20), ('site_depth_m', 25), ('level_count', 3), ('unit_count', 6))]
        provider = Provider(self.livable['model'])
        with patch.object(U, 'call_llm', side_effect=provider), self.assertRaises(Stop):
            S.generate_plan_candidate('عمارة سكنية بست شقق', rows, 'A', 8)
        stage, prompt, policy = provider.calls[0]
        self.assertEqual(policy, R.PLANNING_SYSTEM)
        self.assertNotIn('برنامج الفيلا', prompt)
        self.assertNotIn(R.VILLA_ROOM_PROGRAM, prompt)

    def test_the_repair_turns_the_live_layout_into_the_livable_villa(self):
        provider = Provider(self.livable['model'], repair=layout_of(self.livable['model']))
        brief, rows = self.brief, self.rows
        with patch.object(U, 'call_llm', side_effect=provider), patch.object(S, 'plot_rules', side_effect=as_planned):
            out = S.generate_plan_candidate(brief, rows, 'B', 8, plot=PLOT,
                                            resume={'kind': 'layout', 'building': building_of(self.live['model'])})
        self.assertEqual([c[0] for c in provider.calls], ['repair', 'detail', 'detail'])
        context = json.loads(provider.calls[0][1])
        found = {f['code'] for f in context['findings']}
        self.assertTrue({'VILLA_AGGREGATE_ROOM', 'VILLA_NO_BATHROOM', 'REQUIREMENT_MISMATCH'} <= found, found)
        self.assertIn('Correct every VILLA_* finding', provider.calls[0][2])
        self.assertIn('Keep confirmed sleeping groups', provider.calls[0][2])
        self.assertIn('en-suite bathroom opens only into the master', provider.calls[1][2])
        self.assertIn('0.90 m clear passage at doors', provider.calls[1][2])
        self.assertIn('Offset WC doors', provider.calls[1][2])
        result = review(out['building'], brief, rows)
        self.assertTrue(result['can_approve'], result['issues'][:4])

    def test_villa_findings_never_fail_the_job(self):
        # A repair that answers nothing usable keeps the layout; the review says why.
        # H1: under today's rules the live layout's outer rooms stand 0.10 m past the envelope.
        import acs_plot_rules as P
        command = {'plot': PLOT, 'brief': self.brief, 'requirements': self.rows, 'option': 'B', 'program': None}
        live = building_of(self.live['model'])
        self.assertIn('PLOT_OUTSIDE_ENVELOPE', {f['code'] for f in P.envelope_findings(live, LIVE_RULES(command))})
        self.assertEqual(P.envelope_findings(live, as_planned(command)), [])
        provider = Provider(self.live['model'])
        with patch.object(U, 'call_llm', side_effect=provider), patch.object(S, 'plot_rules', side_effect=as_planned):
            out = S.generate_plan_candidate(self.brief, self.rows, 'B', 8, plot=PLOT,
                                            resume={'kind': 'layout', 'building': building_of(self.live['model'])})
        self.assertEqual([c[0] for c in provider.calls], ['repair', 'detail', 'detail'])
        result = review(out['building'], self.brief, self.rows)
        self.assertFalse(result['can_approve'])
        self.assertIn('VILLA_AGGREGATE_ROOM', codes(result['issues']))
        # Without budget for both a repair and the openings, no repair is spent.
        provider = Provider(self.live['model'])
        with patch.object(U, 'call_llm', side_effect=provider), patch.object(S, 'plot_rules', side_effect=as_planned):
            S.generate_plan_candidate(self.brief, self.rows, 'B', 2, plot=PLOT,
                                      resume={'kind': 'layout', 'building': building_of(self.live['model'])})
        self.assertEqual([c[0] for c in provider.calls], ['detail', 'detail'])


class VillaWithBasement(unittest.TestCase):
    """2026-12-25: a basement (-1) listed before the ground took the ground's place. On land with
    a chosen street the villa was refused, or its street doors were removed, with a note asking
    for an entrance lobby it already had."""

    def made(self, basement, first=True, told=None):
        livable = fixture('villa_livable')
        model = json.loads(json.dumps(livable['model']))
        building = building_of(model)
        if basement:
            stair = next(r for r in model['floors']['ground']['rooms'] if r['role'] == 'stairs')
            x, z, w, d = stair['rect']
            door = lambda edge, offset: {'id': edge + str(offset), 'edge': edge, 'offset': offset, 'width': 1.0, 'height': 2.1}
            rooms = [dict(json.loads(json.dumps(stair)), id='stairs_b', name='درج القبو', doors=[door('W', 1)], windows=[]),
                     {'id': 'b_hall', 'name': 'ممر القبو', 'role': 'corridor', 'rect': [5.5, z, x - 5.5, d], 'walls': 'all',
                      'doors': [door('E', 1), door('N', 2)], 'windows': [], 'points': []},
                     {'id': 'b_store', 'name': 'مستودع القبو', 'role': 'storage', 'rect': [5.5, z - 4, x - 5.5, 4], 'walls': 'all',
                      'doors': [door('S', 2)], 'windows': [], 'points': []}]
            model['floors']['basement'] = {'rooms': rooms}
            building['floors']['basement'] = {'rooms': [{k: r[k] for k in ('id', 'name', 'role', 'rect', 'walls', 'core_id') if k in r}
                                                        for r in rooms]}
            level = {'id': 'B1', 'index': -1, 'template': 'basement', 'name': 'القبو', 'kind': 'basement'}
            building['levels'].insert(0 if first else 2, level)
            if told:            # the planner counted from the basement's floor, and named it so
                for lv in building['levels']:
                    lv['index'] += 1
                    if told == 'elevation':
                        lv['elevation'] = round((lv['index'] - 1) * building['floor_height'], 2)
                if told != 'kind':
                    level.pop('kind')
                if told == 'elevation':
                    level.pop('name')
        brief = livable['brief'] + (' وقبو فيه مستودع' if basement else '')
        provider = Provider(model)
        with patch.object(U, 'call_llm', side_effect=provider), patch.object(S, 'plot_rules', side_effect=as_planned):
            out = S.generate_plan_candidate(brief, livable['requirements'], 'B', 12, plot=PLOT,
                                            resume={'kind': 'layout', 'building': building})['building']
        return out, review(out, brief, livable['requirements']), [c[0] for c in provider.calls]

    def test_its_ground_storey_keeps_its_doors_on_the_street(self):
        def street(b):
            return {r['id']: sorted((d['edge'], round(d['offset'], 2)) for d in r['doors'])
                    for r in b['floors']['ground']['rooms'] if r['role'] in ('entrance', 'lobby', 'majlis')}
        plain, _, calls = self.made(False)
        self.assertEqual(calls, ['detail'] * 2)
        for first in (True, False):
            with self.subTest(basement_listed_first=first):
                out, seen, calls = self.made(True, first)
                self.assertEqual(calls, ['detail'] * 3)                 # one a storey: no paid repair
                self.assertEqual(sorted(lv['index'] for lv in out['levels']), [-1, 0, 1])
                self.assertEqual(street(out), street(plain))
                self.assertFalse([a for a in out['meta']['assumptions'] if 'بهو مدخل' in a])
                self.assertTrue(seen['can_approve'], [(i['code'], i['message']) for i in seen['issues']][:4])

    def test_a_basement_the_reply_numbers_zero_does_not_take_the_streets_storey(self):
        """2026-12-26: numbered 0 with the ground 1, the basement was reviewed as the storey on the
        street: the villa lost a street door, paid for repairs and could not be approved."""
        plain, _, _ = self.made(True)
        for told in ('kind', 'name', 'elevation'):
            for first in (True, False):
                with self.subTest(told=told, basement_listed_first=first):
                    out, seen, calls = self.made(True, first, told)
                    self.assertEqual([(lv['index'], lv['template']) for lv in sorted(out['levels'], key=lambda lv: lv['index'])],
                                     [(-1, 'basement'), (0, 'ground'), (1, 'upper')])
                    self.assertEqual(calls, ['detail'] * 3)
                    self.assertEqual({r['id']: r['doors'] for r in out['floors']['ground']['rooms']},
                                     {r['id']: r['doors'] for r in plain['floors']['ground']['rooms']})
                    self.assertTrue(seen['can_approve'], [(i['code'], i['message']) for i in seen['issues']][:4])

    def test_the_planner_is_told_which_storey_is_zero(self):
        """The instructions said «index 0 is the lowest», so a basement took it."""
        source = Path(U.__file__).read_text(encoding='utf-8')
        self.assertNotIn('index 0 = الأسفل', source)
        self.assertNotIn('يبدأ من صفر للأسفل', source)
        self.assertEqual(source.count('والقبو تحته -1'), 2)


class StairRoomLength(unittest.TestCase):
    """Live re-verify 2026-12-09 (N9): the villa's stair room was 3.80 m clear at a 3.6 m
    storey height, so the drafted stair left a 0.16 m floor landing and the review refused
    the paid draft. The planning prompt states the clear size, and the layout stage
    lengthens a short stair room for free."""
    def setUp(self):
        self.livable = fixture('villa_livable')
        self.brief, self.rows = self.livable['brief'], self.livable['requirements']

    def short(self):
        # The livable villa with a 1 m strip taken out across its stair room: 4.0 m deep, 3.80 m clear.
        building = R._slice_rooms(building_of(self.livable['model']), 1, 13.0, -1.0, 1)
        building['floor_height'] = 3.6
        return building

    def test_a_short_stair_room_is_lengthened_for_free(self):
        import acs_life_safety as LS
        building = self.short()
        short = [i for i in LS.stair_review(building)[0] if i['code'] == 'STAIR_ROOM_SHORT']
        self.assertEqual([(i['clear_m'], i['need_m']) for i in short], [([3.8, 2.8], [4.05, 2.8])])
        with patch.object(U, 'call_llm', side_effect=AssertionError('no paid call')):
            out = R.prepare_layout(building, self.brief, self.rows, {'limit': 0, 'used': 0})
        self.assertEqual([i for i in LS.stair_review(out)[0] if i['code'] == 'STAIR_ROOM_SHORT'], [])
        rects = {t: {r['id']: r['rect'] for r in out['floors'][t]['rooms']} for t in ('ground', 'upper')}
        self.assertEqual(rects['ground']['stairs_g'], [10.5, 8.5, 3.0, 4.25])
        self.assertEqual(rects['upper']['stairs_u'], [10.5, 8.5, 3.0, 4.25])
        # The rooms beyond move on by the same 0.25 m; the rooms beside it grow with it.
        self.assertEqual(rects['ground']['family_living'], [5.5, 12.75, 11.0, 6.5])
        self.assertEqual(rects['upper']['upper_living'], [10.5, 12.75, 6.0, 5.5])
        self.assertEqual(rects['ground']['dining'], [13.5, 7.0, 3.0, 5.75])
        self.assertEqual(rects['ground']['majlis'], [5.5, 1.5, 6.0, 5.5])
        note = ' '.join(out['meta']['assumptions'])
        self.assertIn('وُسّعت غرفة الدرج دون طلب إضافي', note)
        self.assertIn('0.25 م أخرى', note)
        self.assertIn('4.05', note)

    def test_a_stair_room_short_both_ways_grows_both_ways(self):
        import acs_life_safety as LS
        building = R._slice_rooms(self.short(), 0, 12.0, -1.0, 1)     # also 2.0 m wide: 1.80 m clear
        short = [i for i in LS.stair_review(building)[0] if i['code'] == 'STAIR_ROOM_SHORT']
        self.assertEqual([(i['clear_m'], i['need_m']) for i in short], [([3.8, 1.8], [4.05, 1.928])])
        with patch.object(U, 'call_llm', side_effect=AssertionError('no paid call')):
            out = R.prepare_layout(building, self.brief, self.rows, {'limit': 0, 'used': 0})
        self.assertEqual([i for i in LS.stair_review(out)[0] if i['code'] == 'STAIR_ROOM_SHORT'], [])
        for template, rid in (('ground', 'stairs_g'), ('upper', 'stairs_u')):
            self.assertEqual({r['id']: r['rect'] for r in out['floors'][template]['rooms']}[rid], [10.5, 8.5, 2.15, 4.25])
        self.assertIn('0.25 م أخرى في طولها و0.15 م أخرى في عرضها فصار صافيها 1.95 × 4.05 م',
                      ' '.join(out['meta']['assumptions']))

    def test_a_stair_room_that_fits_is_left_alone(self):
        building = building_of(self.livable['model'])
        with patch.object(U, 'call_llm', side_effect=AssertionError('no paid call')):
            out = R.prepare_layout(json.loads(json.dumps(building)), self.brief, self.rows, {'limit': 0, 'used': 0})
        self.assertEqual({r['id']: r['rect'] for r in out['floors']['ground']['rooms']}['stairs_g'], [10.5, 8.5, 3.0, 5.0])
        self.assertNotIn('غرفة الدرج', ' '.join((out.get('meta') or {}).get('assumptions') or []))

    def test_the_planning_prompt_states_the_stair_room_size(self):
        import acs_life_safety as LS
        text = LS.stair_room_text()
        for words in ('clear width at least 1.93 m', '3.80 m for a 3.2 m storey height',
                      '4.05 m for a 3.6 m storey height', '4.31 m for a 4.0 m storey height', '0.85 m floor landing'):
            self.assertIn(words, text)
        provider = Provider(self.livable['model'])
        with patch.object(U, 'call_llm', side_effect=provider), self.assertRaises(Stop):
            S.generate_plan_candidate(self.brief, self.rows, 'B', 8, plot=PLOT)
        # A villa's is the stair the review measures as its main one: a landing as deep as the flight.
        villa = LS.stair_room_text(served="villa")
        self.assertIn('clear length at least 3.88 m for a 3.2 m storey height', villa)
        self.assertIn(villa, provider.calls[0][1])
        # One storey: no stair room to size.
        rows = [dict(r, expected=1) if r.get('metric') == 'level_count' else r for r in self.rows]
        provider = Provider(self.livable['model'])
        with patch.object(U, 'call_llm', side_effect=provider), self.assertRaises(Stop):
            S.generate_plan_candidate(self.brief, rows, 'B', 8, plot=PLOT)
        self.assertNotIn('Stair room', provider.calls[0][1])


if __name__ == '__main__':
    unittest.main()
