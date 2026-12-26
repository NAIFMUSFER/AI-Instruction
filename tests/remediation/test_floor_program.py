"""Phase 2: every floor follows its own confirmed program, close to its target sizes.

The owner's brief (fixtures/brief_reader) asks for three different flats: a
3-bedroom ground flat with four bathrooms and a majlis, a 4-bedroom first
floor and a second floor with two bedrooms, an office and a terrace, with
target sizes, a west-placed block, 2.7 x 5.2 m stalls and one stair and lift
core. Before phase 2 the planner repeated one floor template and nothing
checked sizes.

Offline throughout: the model is stubbed (no key, no network). Covered: the
per-floor manifest and core, the program reaching every stage, per-floor
requirement metrics and target sizes in the review (a passing hand-drawn
model and failing edits of it), the plot rules (stall, footprint position,
parking floor), contradicting option rows, the fallback, old revisions and
the prompt-size budget.
"""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests' / 'remediation'))
import acs_brief_reader as B
import acs_floor_program as F
import acs_plot_rules as P
import acs_residential_access as A
import acs_residential_generation as G
import acs_understand as U
import acs_workspace_service as S
from acs_plan_bridge import existing_geometry_verifier
from acs_plan_lock_binding import PlanLockWorkspace
from acs_plan_review import PlanError
from acs_plan_store import SQLitePlanStore
from acs_plan_store_port import SQLitePlanStoreAdapter
from acs_provider_budget import consume
from acs_workspace_progress import planning_system
from floor_program_fixture import owner_model, owner_variant

FIXTURES = ROOT / 'tests' / 'remediation' / 'fixtures' / 'brief_reader'
BRIEF = (FIXTURES / 'owner_brief.txt').read_text(encoding='utf-8')
PROJECT = '11111111-1111-4111-8111-111111111111'
ACTOR = '22222222-2222-4222-8222-222222222222'
PLOT = {'streets': ['N'], 'parking': {'placement': 'front_setback'}, 'landing_entries': True}


def program():
    return B.validate_program(json.loads((FIXTURES / 'owner_program.json').read_text(encoding='utf-8')))


def base_rows():
    """What step 01 confirms from the owner's card (site, block, floors, flats)."""
    return [{'id': m, 'metric': m, 'expected': v, 'confirmed': True, 'source': 'inferred', 'source_id': 'brief:form',
             'evidence': m + ': ' + str(v)}
            for m, v in (('site_width_m', 20), ('site_depth_m', 25), ('level_count', 3), ('unit_count', 3),
                         ('building_width_m', 13), ('building_depth_m', 16))]


def rows():
    return base_rows() + F.requirement_rows(program())


# Owner 2026-12-08 («If I specify a kitchen as 5.75 × 5.50 m, I expect those exact
# dimensions»): an exact stated size is kept only with both sides within ±0.05 m
# (acs_brief_check.LENGTH_TOL). The hand-drawn owner model keeps each size's AREA within
# the program tolerance but draws five of them with other sides (the majlis 4.2 × 4.3 m
# clear for 4 × 4.5 m, the kitchen 2.9 × 4.4 m for 3.4 × 4 m, …), so a saved plan offers
# each as «مقاس مقترح» and approval waits for the owner's decision.
DRAWN_OFF = ['program-size-l0-bedroom', 'program-size-l0-dining', 'program-size-l0-kitchen',
             'program-size-l0-majlis', 'program-size-l1-bedroom']


def kept_program():
    """The owner's program with each stated size as the owner model draws it (clear), so
    that model keeps every stated size exactly."""
    prog = program()
    for row in F.size_proposals(owner_model(), prog, rows()):
        level = prog['levels'][row['level']]
        for unit in level['units']:
            for r in unit['rooms']:
                if r['role'] == row['family'] and [r['width_m'], r['depth_m']] == row['sides']:
                    r['width_m'], r['depth_m'] = row['proposed']
    return B.validate_program(prog)


def rules(prog=None, plot=None):
    return P.resolve(plot or PLOT, BRIEF, rows(), 'A', program=prog or program())


def review(model, requirements=None, prog=None, plot_rules=None, brief=BRIEF):
    model = copy.deepcopy(model)
    P.stamp(model, plot_rules or rules())
    B.stamp(model, prog or program())
    ws = PlanLockWorkspace(existing_geometry_verifier)
    rev = ws.propose(model, brief=brief, requirements=rows() if requirements is None else requirements,
                     expected_head=None, note='floor program')
    return ws.review(rev.id)


# Review 2026-12-01 (#7): the hand-drawn owner model keeps its family living rooms
# and master suites inside the block, without a window; a bedroom, living room or
# majlis without one now blocks until the owner accepts it in the review.
INNER_ROOMS = {('level_0', 'level_0_living'), ('level_0', 'level_0_master'), ('level_1', 'level_1_living'),
               ('level_1', 'level_1_master'), ('level_2', 'level_2_living'), ('level_2', 'level_2_master')}


# B13 (2026-12-10): its dining room, 2.4 x 4.0 m clear (the owner asked for 3 x 3.4 m),
# is below the Saudi minimum for a dining room (11.2 m², 2.8 m wide, clause 4-1-5):
# a habitable room below its minimum waits for the owner too.
SMALL_ROOMS = {('level_0', 'level_0_dining')}
HELD = {'ROOM_NO_EXTERIOR_WINDOW', 'ROOM_TOO_NARROW'}


def windowless(result):
    return sorted(tuple(i['room_ref']) for i in result['issues'] if i['code'] == 'ROOM_NO_EXTERIOR_WINDOW')


def small(result):
    return sorted(tuple(i['room_ref']) for i in result['issues'] if i['code'] == 'ROOM_TOO_NARROW')


def accepting_windowless(model, result, requirements=None):
    """The review once the owner has accepted every room the first one found without a
    window, and every room it found below its minimum size."""
    brief, requirements = BRIEF, rows() if requirements is None else requirements
    for ref in windowless(result):
        brief, requirements, _ = A.accept(brief, requirements, model, 'ROOM_NO_EXTERIOR_WINDOW', list(ref))
    for ref in small(result):
        brief, requirements, _ = A.accept(brief, requirements, model, 'ROOM_TOO_NARROW', list(ref))
    return review(model, requirements, brief=brief)


def room(model, template, rid):
    return next(r for r in model['floors'][template]['rooms'] if r['id'] == rid)


# ── the planner's manifest ───────────────────────────────────────────────────
class Manifest(unittest.TestCase):
    def setUp(self):
        self.manifest = F.manifest(program(), BRIEF, rows(), rules())

    def test_three_distinct_templates_with_each_floors_rooms(self):
        m = self.manifest
        self.assertEqual([l['template'] for l in m['envelope']['levels']], ['level_0', 'level_1', 'level_2'])
        def counts(template):
            out = {}
            for z in m['zones']:
                if z['template'] == template and z['role'] in F.COUNTED_ROLES:
                    out[z['role']] = out.get(z['role'], 0) + 1
            return out
        self.assertEqual(counts('level_0'), {'majlis': 1, 'bathroom': 4, 'living': 1, 'dining': 1, 'kitchen': 1,
                                             'pantry': 1, 'bedroom': 3, 'laundry': 1})
        # The brief states three bathrooms on the first floor and names two: the third is planned unnamed.
        self.assertEqual(counts('level_1'), {'majlis': 1, 'bathroom': 3, 'living': 1, 'bedroom': 4, 'kitchen': 1,
                                             'pantry': 1, 'laundry': 1})
        self.assertIn('حمام إضافي', [z['name'] for z in m['zones'] if z['template'] == 'level_1'])
        self.assertEqual(counts('level_2'), {'terrace': 1, 'living': 1, 'kitchen': 1, 'bedroom': 2, 'dressing': 1,
                                             'bathroom': 2, 'office': 1})
        majlis = next(z for z in m['zones'] if z['id'] == 'level_0_majlis_1')
        # Owner 2026-12-01: the stated 4 x 4.5 m is clear; the planner draws its rectangle on the
        # wall centre lines, one 0.2 m wall wider each way (it was asked for 4 x 4.5 m before).
        self.assertEqual((majlis['name'], majlis['target_m'], majlis['unit_id']), ('مجلس الضيوف', [4.2, 4.7], 'apartment_1'))
        kids = [z for z in m['zones'] if z['template'] == 'level_0' and z['role'] == 'bedroom' and z.get('approx')]
        self.assertEqual([z['name'] for z in kids], ['غرفة نوم للأبناء 1', 'غرفة نوم للأبناء 2'])
        suite = next(z for z in m['zones'] if z['id'] == 'level_2_bedroom_1')
        self.assertTrue(suite['ensuite'])
        # The ground floor has the building lobby; upper floors a landing and the flat's own foyer.
        self.assertEqual([z['role'] for z in m['zones'] if z['template'] == 'level_0' and not z.get('unit_id')],
                         ['entrance', 'stairs', 'elevator'])
        self.assertEqual([z['name'] for z in m['zones'] if z['template'] == 'level_1' and z['role'] in ('lobby', 'entrance')],
                         ['بسطة الدرج', 'مدخل الشقة'])

    def test_the_core_is_planned_once_at_the_stated_corner_of_the_west_block(self):
        m = self.manifest
        cores = {chunk['template']: {r['role']: r['rect'] for r in rooms} for chunk, rooms, _ in m['results']}
        self.assertEqual(set(cores), {'level_0', 'level_1', 'level_2'})
        self.assertEqual(len({json.dumps(c, sort_keys=True) for c in cores.values()}), 1, 'same rectangles on every floor')
        # QA 2026-12-10 (H1): the stated corner is the block's outer face at (1.5, 5.5); the
        # rectangles are on the wall centre lines, half the 0.2 m wall inside it.
        self.assertEqual(cores['level_0'], {'stairs': [1.6, 5.6, 2.6, 5.0], 'elevator': [4.2, 8.4, 2.0, 2.2]})
        planned = {r['id'] for _, rooms, _ in m['results'] for r in rooms}
        self.assertFalse(planned & {z['id'] for z in m['pending']}, 'pre-placed zones are not asked again')
        self.assertEqual(len(m['pending']) + len(planned), len(m['zones']))

    def test_equal_floor_programs_share_a_template_and_villas_keep_their_planner(self):
        prog = program()
        prog['levels'][2] = copy.deepcopy(prog['levels'][1])
        m = F.manifest(prog, BRIEF, base_rows() + F.requirement_rows(prog), rules(prog))
        self.assertEqual([l['template'] for l in m['envelope']['levels']], ['level_0', 'level_1', 'level_1'])
        villa = program(); villa['building_type'] = 'villa'
        self.assertIsNone(F.manifest(villa, BRIEF, rows(), rules()))
        self.assertIsNone(F.manifest(program(), BRIEF, [r for r in rows() if r['metric'] != 'level_count'], rules()),
                          'no confirmed floor count: the outline stage plans it')

    def test_review_80_the_same_numbers_on_another_basis_get_their_own_template(self):
        # The second floor repeats the first floor's numbers, but the brief said
        # wall centrelines for its sized rooms: its rectangles differ, so it must
        # not share the first floor's clear-size template.
        prog = program()
        prog['levels'][2] = copy.deepcopy(prog['levels'][1])
        sized = [r for u in prog['levels'][2]['units'] for r in u['rooms'] if r['width_m'] is not None]
        self.assertTrue(sized)
        for r in sized:
            r['basis'] = 'centreline'
        self.assertNotEqual(F.signature(prog['levels'][1]), F.signature(prog['levels'][2]))
        m = F.manifest(prog, BRIEF, base_rows() + F.requirement_rows(prog), rules(prog))
        self.assertEqual([l['template'] for l in m['envelope']['levels']], ['level_0', 'level_1', 'level_2'])
        target = lambda template, name: next(z['target_m'] for z in m['zones']
                                             if z['template'] == template and z.get('name') == name)
        first = next(r for r in prog['levels'][1]['units'][0]['rooms'] if r['width_m'] is not None)
        self.assertEqual(target('level_1', first['name']), F.rect_target(first['width_m'], first['depth_m']))
        self.assertEqual(target('level_2', first['name']),
                         F.rect_target(first['width_m'], first['depth_m'], 'centreline'))
        # A basis left out reads as clear: the same floor still shares its template.
        same = program()
        same['levels'][2] = copy.deepcopy(same['levels'][1])
        for u in same['levels'][2]['units']:
            for r in u['rooms']:
                if r['width_m'] is not None:
                    r['basis'] = 'clear'
        self.assertEqual(F.signature(same['levels'][1]), F.signature(same['levels'][2]))


# ── offline generation: the model is stubbed ────────────────────────────────
class Provider:
    """Answers from the hand-drawn owner model: plan chunks, one repair, openings.

    Its plan-chunk ids are not the owner model's ids, so its openings answers
    need the repair to put the model's rooms in place. The free size fit would
    grow the short majlis back without that repair, so it is held off here
    (free_fit); FreeSizeFit below runs the same chunks with it on."""
    free_fit = False

    def __init__(self):
        self.model, self.calls = owner_model(), []
        self.rooms = {(t, r['name']): r for t, f in self.model['floors'].items() for r in f['rooms']}

    def __call__(self, text, **kw):
        stage = kw['stage']
        self.calls.append((stage, text, kw.get('system_override') or planning_system(stage)))
        consume()
        if stage == 'plan_chunk':
            ask = json.loads(text.split('منطقة):\n', 1)[1].split('\n\n', 1)[0])
            out = []
            for z in ask:
                rect = list(self.rooms[(z['template'], z['name'])]['rect'])
                if z['id'] == 'level_0_majlis_1':
                    rect[3] = round(rect[3] * 0.7, 2)   # 30% too small: the repair corrects it
                out.append({'id': z['id'], 'rect': rect, 'role': z['role'], 'name': z['name'],
                            **{k: z[k] for k in ('unit_id', 'core_id') if k in z}})
            return json.dumps({'rooms': out}, ensure_ascii=False)
        if stage == 'repair':
            keep = ('id', 'name', 'role', 'rect', 'walls', 'unit_id', 'core_id')
            return json.dumps({'floors': {t: {'rooms': [{k: r[k] for k in keep if k in r} for r in f['rooms']]}
                                          for t, f in self.model['floors'].items()}}, ensure_ascii=False)
        if stage == 'detail':
            context = json.loads(text)
            rooms = {r['id']: r for r in self.model['floors'][context['target_template']]['rooms']}
            return json.dumps({'rooms': [{'id': i, **{k: rooms[i][k] for k in ('doors', 'windows', 'points')}}
                                         for i in context['requested_ids']]}, ensure_ascii=False)
        raise AssertionError('unexpected stage ' + stage)

    def stage(self, name):
        return [c for c in self.calls if c[0] == name]


def generate(provider, budget=12, prog=None, requirements=None, plot=PLOT):
    fit = G._size_candidates if getattr(provider, 'free_fit', True) else (lambda *a, **k: [])
    with patch.object(U, 'call_llm', side_effect=provider), patch.object(G, '_size_candidates', fit):
        return S.generate_plan_candidate(BRIEF, requirements or rows(), 'C', budget, plot=plot, program=prog or program())


def asked(text):
    return json.loads(text.split('منطقة):\n', 1)[1].split('\n\n', 1)[0])


class Generation(unittest.TestCase):
    def setUp(self):
        self.provider = Provider()
        self.out = generate(self.provider)

    def test_no_outline_call_one_plan_call_per_floor_one_repair_and_openings_per_floor(self):
        self.assertEqual([c[0] for c in self.provider.calls],
                         ['plan_chunk'] * 3 + ['repair'] + ['detail'] * 3)
        self.assertEqual(self.out['provider_calls'], 7)

    def test_three_distinct_floor_prompts_with_the_right_rooms_and_sizes(self):
        chunks = [asked(text) for _, text, _ in self.provider.stage('plan_chunk')]
        self.assertEqual([{z['template'] for z in ask} for ask in chunks], [{'level_0'}, {'level_1'}, {'level_2'}])
        names = [[z['name'] for z in ask] for ask in chunks]
        self.assertIn('مجلس الضيوف', names[0]); self.assertIn('حمام المسبح', names[0])
        self.assertIn('جناح الوالدين', names[1]); self.assertNotIn('مجلس الضيوف', names[1])
        self.assertIn('تراس شمالي', names[2]); self.assertIn('مكتب', names[2]); self.assertNotIn('مجلس أمامي', names[2])
        self.assertEqual(sum('target_m' in z for z in chunks[0]), 10)
        # The stated 3.3 x 3.8 m clear kitchen is drawn as a 3.5 x 4.0 m rectangle (owner 2026-12-01).
        self.assertEqual(next(z for z in chunks[1] if z['name'] == 'مطبخ مغلق')['target_m'], [3.5, 4.0])
        for _, text, system in self.provider.stage('plan_chunk'):
            self.assertIn('برنامج الأدوار المؤكد', text)
            self.assertNotIn('برنامج المالك المؤكد', text, 'the per-floor rooms travel with their zones only')
            self.assertNotIn('room_count_by_level', text, 'per-floor rows stay out of the prompt')
            self.assertIn('CONFIRMED FLOOR PROGRAM', system)
            # QA 2026-12-10 (H1): the 13 x 16 m block is to the walls' outer faces; the rooms'
            # centreline rectangles go half a wall inside it.
            self.assertIn('المساحة القابلة للبناء حتى الوجه الخارجي للجدران: x من 1.5 إلى 14.5 وz من 5.5 إلى 21.5', text)
            self.assertIn('داخل x من 1.6 إلى 14.4 وz من 5.6 إلى 21.4 (12.8 × 15.8 م', text)

    def test_the_core_is_fixed_and_aligned_on_every_floor(self):
        for _, text, _ in self.provider.stage('plan_chunk'):
            context = json.loads(text.split('سياق التخطيط المشترك:\n', 1)[1].split('\n\n', 1)[0])
            fixed = {r['id']: r['rect'] for r in context['planned_rooms'] if r['role'] in ('stairs', 'elevator')}
            self.assertEqual(len(fixed), 6, 'stairs and lift of all three floors are planned before any chunk')
            self.assertEqual({json.dumps(v) for k, v in fixed.items() if k.endswith('stairs')}, {'[1.6, 5.6, 2.6, 5.0]'})
        building = self.out['building']
        cores = [{r['role']: r['rect'] for r in building['floors'][t]['rooms'] if r['role'] in ('stairs', 'elevator')}
                 for t in ('level_0', 'level_1', 'level_2')]
        self.assertTrue(cores[0] == cores[1] == cores[2])

    def test_the_program_reaches_the_repair_and_every_openings_call(self):
        _, text, system = self.provider.stage('repair')[0]
        context = json.loads(text)
        self.assertEqual(set(context['program']), {'level_0', 'level_1', 'level_2'})
        self.assertEqual(context['program']['level_1']['floor'], 'الدور الأول')
        # The stubbed plan chunks leave the fixture's corridor fill out, so one
        # second-floor bedroom stands over a void of the first floor. A covered
        # porch under it, entered from a first-floor room, carries it for free
        # (a porch is no program room, so the confirmed counts are unchanged);
        # the repair only carries the majlis size.
        self.assertEqual([f['code'] for f in context['findings']], ['PROGRAM_ROOM_SIZE_OFF'])
        self.assertEqual(context['findings'][0]['room_ref'], ['level_0', 'level_0_majlis_1'])
        porches = [r for r in context['building']['floors']['level_1']['rooms'] if r['role'] == 'porch']
        self.assertEqual([(p['name'], p['walls'], p['covered']) for p in porches], [('شرفة مغطاة', 'none', True)])
        self.assertEqual(G._unsupported_findings(context['building']), [])
        self.assertNotIn('UNSUPPORTED_UPPER_ROOM: that upper room', system)
        self.assertIn('context.program holds each floor template', system)
        for _, text, system in self.provider.stage('detail'):
            context = json.loads(text)
            self.assertEqual(context['program'], F.floor_programs(program(), self.out['building'])[context['target_template']])
            self.assertIn('ensuite=true gets the only door', system)
        floors = [json.loads(t)['program']['floor'] for _, t, _ in self.provider.stage('detail')]
        self.assertEqual(floors, ['الدور الأرضي', 'الدور الأول', 'الدور الثاني'])

    def test_the_generated_building_follows_the_program_and_can_be_approved(self):
        held = review(self.out['building'])
        self.assertEqual({i['code'] for i in held['issues']}, HELD)
        self.assertTrue(windowless(held) and set(windowless(held)) <= INNER_ROOMS, windowless(held))
        self.assertEqual(set(small(held)), SMALL_ROOMS)
        result = accepting_windowless(self.out['building'], held)
        self.assertTrue(result['can_approve'], result['issues'][:3])
        self.assertEqual(result['scopes']['brief_program'], 'PASS')
        self.assertEqual(result['scopes']['program'], 'PASS')

    def test_the_program_persists_with_the_saved_revision(self):
        provider = Provider()

        class InProcess:
            def run(self, target, kwargs, **controls):
                with patch.object(U, 'call_llm', side_effect=provider), \
                        patch.object(G, '_size_candidates', lambda *a, **k: []):
                    return S.generate_plan_candidate(**kwargs)
        command = {'action': 'generate', 'job_id': '77777777-7777-4777-8777-777777777777', 'brief': BRIEF,
                   'requirements': rows(), 'expected_head': None, 'option': 'C', 'confirmed': True,
                   'max_provider_calls': 12, 'plot': PLOT,
                   'program': {k: v for k, v in program().items() if k not in ('checks', 'cannot_do')}}
        with tempfile.TemporaryDirectory() as tmp:
            db = SQLitePlanStore(Path(tmp) / 'plans.sqlite3'); db.create_project(PROJECT, owner_id=ACTOR)
            store = SQLitePlanStoreAdapter(db)
            rid = S.generate_and_save(store, PROJECT, ACTOR, command, runner=InProcess())
            view = S.view(store, PROJECT, ACTOR)
        self.assertEqual(view['revision_id'], rid)
        self.assertEqual(view['brief_program'], program())
        self.assertEqual([c[0] for c in provider.calls], ['plan_chunk'] * 3 + ['repair'] + ['detail'] * 3)
        blocking = [f for f in view['review_findings'] if f.get('severity') != 'advisory']
        windows = [f for f in blocking if f['code'] == 'ROOM_NO_EXTERIOR_WINDOW']
        narrow = [f for f in blocking if f['code'] == 'ROOM_TOO_NARROW']
        sizes = [f for f in blocking if f['code'] not in HELD]
        self.assertEqual({tuple(f['room_ref']) for f in narrow}, SMALL_ROOMS)
        self.assertTrue(all(f['accept_room'] == 'أقبل غرفة ضيقة' for f in narrow))
        # The sizes the plan does not keep exactly (DRAWN_OFF) wait for the owner as «مقاس مقترح».
        self.assertEqual(sorted(f['requirement_id'] for f in sizes), DRAWN_OFF)
        self.assertEqual({(f['code'], f['room_size'], f['accept_design_value']) for f in sizes},
                         {('REQUIREMENT_MISMATCH', 'proposed', True)})
        self.assertTrue(windows and {tuple(f['room_ref']) for f in windows} <= INNER_ROOMS, windows)
        self.assertTrue(all(f['accept_room'] == 'أقبل غرفة بلا نافذة' for f in windows))


class FreeSizeFit(unittest.TestCase):
    """The plan chunk leaves the majlis 30% short with free floor beside it:
    the layout stage grows it back for free, so no repair call is spent."""

    class Chunks(Provider):
        free_fit = True

        def __call__(self, text, **kw):
            if kw['stage'] == 'detail':
                self.calls.append(('detail', text, None))
                self.detail = json.loads(text)
                raise StopIteration('openings are covered by Generation')
            return super().__call__(text, **kw)

    def test_the_short_majlis_is_fitted_before_any_paid_repair(self):
        provider = self.Chunks()
        with self.assertRaises(Exception):
            generate(provider)
        self.assertEqual([c[0] for c in provider.calls], ['plan_chunk'] * 3 + ['detail'])
        majlis = next(r for r in provider.detail['all_rooms'] if r['id'] == 'level_0_majlis_1')
        drawn = provider.rooms[('level_0', 'مجلس الضيوف')]['rect']
        # Owner 2026-12-01: it grows back to its stated 18 m² clear (between the wall faces),
        # in place and at its width; the hand-drawn 4.4 x 4.5 m holds 18.06 m² clear, so the
        # fitted rectangle is a few millimetres shallower than the drawing (it matched it
        # exactly when the rectangle's own area was the target).
        self.assertEqual(majlis['rect'][:3], drawn[:3])
        self.assertAlmostEqual((majlis['rect'][2] - 0.2) * (majlis['rect'][3] - 0.2), 18.0, delta=0.05)


class KeptDraft(unittest.TestCase):
    """Live job 38f36e00: every floor had its openings, one corrective call
    was spent, and the cap of 8 ran out before the next. The job failed and
    nothing was saved. A confirmed floor program has no fallback that fits it,
    so the paid plan is now kept as a draft that the review blocks."""

    class WindowOverTheDoor(Provider):
        """A finding no free step cures: a window laid over a bedroom's door. (A bedroom
        that comes back with no door is given one for free now: test_openings_free_repairs.)"""
        def __call__(self, text, **kw):
            out = super().__call__(text, **kw)
            if kw['stage'] == 'detail':
                context = json.loads(text)
                if context['target_template'] == 'level_1':
                    target = next(r['id'] for r in context['all_rooms'] if r['role'] == 'bedroom')
                    self.flawed = target
                    value = json.loads(out)
                    for row in value['rooms']:
                        if row['id'] == target:   # never corrected by this stub
                            door = row['doors'][0]
                            row['windows'] = [{'edge': door['edge'], 'offset': door['offset'], 'width': 1.0,
                                               'height': 1.2, 'sill': 0.9}]
                    out = json.dumps(value, ensure_ascii=False)
            return out

    def test_budget_out_during_correction_keeps_the_detailed_plan(self):
        provider = self.WindowOverTheDoor()
        out = generate(provider, budget=7)
        self.assertEqual([c[0] for c in provider.calls], ['plan_chunk'] * 3 + ['repair'] + ['detail'] * 3)
        rooms = {r['id']: r for f in out['building']['floors'].values() for r in f['rooms']}
        flawed = rooms[provider.flawed]
        self.assertEqual((flawed['windows'][0]['edge'], flawed['windows'][0]['offset']),
                         (flawed['doors'][0]['edge'], flawed['doors'][0]['offset']))
        self.assertTrue(all('doors' in r for r in rooms.values()), 'every room has had its openings call')
        result = review(out['building'])
        self.assertFalse(result['can_approve'], 'what remains blocks approval in the review')

    def test_corrections_still_run_while_calls_remain(self):
        provider = self.WindowOverTheDoor()
        out = generate(provider, budget=12)
        self.assertGreater([c[0] for c in provider.calls].count('detail'), 3, 'the corrective pass still runs')
        self.assertFalse(review(out['building'])['can_approve'])

    def test_other_plans_keep_their_previous_behaviour(self):
        import acs_residential_generation as G
        import inspect
        self.assertFalse(inspect.signature(G.detail).parameters['keep_unresolved'].default)


# ── the review: per-floor metrics and target sizes ──────────────────────────
class Review(unittest.TestCase):
    def test_the_owner_model_passes_every_check(self):
        held = review(owner_model())
        self.assertEqual(set(windowless(held)), INNER_ROOMS)
        self.assertEqual(set(small(held)), SMALL_ROOMS)
        self.assertEqual({i['code'] for i in held['issues']}, HELD)
        result = accepting_windowless(owner_model(), held)
        self.assertTrue(result['can_approve'], result['issues'])
        self.assertEqual({k: v for k, v in result['scopes'].items() if v != 'NOT_VERIFIED'},
                         {'rectangular_geometry': 'PASS', 'program': 'PASS', 'topology': 'PASS',
                          'vertical_circulation': 'PASS', 'plot_rules': 'PASS', 'brief_program': 'PASS',
                          'type_rules': 'PASS'})
        self.assertFalse([a for a in result['advisories'] if a['code'].startswith('PROGRAM_')])

    def test_per_floor_rows_are_measured(self):
        from acs_plan_review import _program
        model = owner_model()
        self.assertEqual(F.level_role_count(model, 1, 'bedroom'), 4)
        self.assertEqual(F.level_role_count(model, 2, 'office'), 1)
        self.assertEqual([F.level_ensuite_count(model, i) for i in range(3)], [1, 1, 1])
        self.assertIsNone(F.level_role_count(model, 3, 'bedroom'))
        bare = copy.deepcopy(model)
        for f in bare['floors'].values():
            for r in f['rooms']:
                r['doors'] = []
        self.assertIsNone(F.level_ensuite_count(bare, 0), 'unknown before openings, never a guessed zero')
        P.stamp(model, rules())   # with plot rules the confirmed block size is the rooms' footprint
        self.assertEqual(_program(model, BRIEF, rows()), [])
        bad = [dict(r, expected=r['expected'] + 1) if r['id'] == 'program-l2-bedroom' else r for r in rows()]
        self.assertEqual([(i['code'], i['requirement_id']) for i in _program(model, BRIEF, bad)],
                         [('REQUIREMENT_MISMATCH', 'program-l2-bedroom')])

    def test_wrong_bedrooms_on_the_first_floor_block_approval(self):
        def drop(model):
            extra = room(model, 'level_1', 'level_1_extra_2')
            extra.update(role='living', name='صالة جلوس')
        result = review(owner_variant(drop))
        self.assertFalse(result['can_approve'])
        mismatched = [i['requirement_id'] for i in result['issues'] if i['code'] == 'REQUIREMENT_MISMATCH']
        self.assertEqual(sorted(mismatched), ['program-l1-bedroom', 'program-l1-living'])
        # Without the per-floor rows (an API caller), the program check says it in Arabic.
        result = review(owner_variant(drop), requirements=base_rows())
        floor = [i for i in result['issues'] if i['code'] == 'PROGRAM_LEVEL_ROOMS']
        self.assertEqual(len(floor), 2)
        self.assertIn('الدور الأول: غرف النوم في المخطط 3 والبرنامج المؤكد 4', ' '.join(i['message'] for i in floor))
        self.assertEqual(result['scopes']['brief_program'], 'FAIL')

    def test_a_majlis_forty_percent_too_large_blocks_with_an_arabic_message(self):
        model = owner_model()
        # The drawn 4 x 4.5 m majlis against a target 40% smaller: the review measures each room.
        prog = program()
        majlis = prog['levels'][0]['units'][0]['rooms'][0]
        self.assertEqual((majlis['name'], majlis['width_m'], majlis['depth_m']), ('مجلس الضيوف', 4, 4.5))
        majlis['width_m'], majlis['depth_m'] = 4, round(4.5 / 1.4, 4)   # the drawn 18 m² is now 40% over target
        result = review(model, prog=prog)
        off = [i for i in result['issues'] if i['code'] == 'PROGRAM_ROOM_SIZE_OFF']
        self.assertEqual(len(off), 1)
        self.assertEqual(off[0]['room_ref'], ['level_0', 'level_0_majlis'])
        # Owner 2026-12-01: the review measures the clear size between the wall faces
        # (4.2 x 4.3 m of the 4.4 x 4.5 m rectangle, 18.06 m²) against the clear target
        # 4 x 3.21 m, and says so; it measured the rectangle's 18 m² (40%) before.
        self.assertIn('«مجلس الضيوف» في الدور الأرضي: مساحته الصافية 18.06 م² (4.2 × 4.3 م صافيًا) والهدف 12.84 م² '
                      '(4 × 3.21 م صافيًا)', off[0]['message'])
        self.assertIn('أكبر بـ41٪، والمسموح ±20٪', off[0]['message'])
        self.assertFalse(result['can_approve'])

    def test_a_drawn_majlis_forty_percent_over_its_target_is_blocking(self):
        def grow(model):
            # Widen the majlis into the guest WC column: 5.86 x 4.3 = 25.2 m² clear (+40%) in a
            # 6.06 x 4.5 m rectangle (owner 2026-12-01: sizes are clear; 5.6 x 4.5 = 25.2 m² on the
            # rectangle before, the old fixture's 4.0 m majlis widened by 1.6 m).
            majlis = room(model, 'level_0', 'level_0_majlis')
            majlis['rect'][2] = 6.06
            for rid in ('level_0_guest_wc', 'level_0_pool_bath'):
                r = room(model, 'level_0', rid)
                r['rect'] = [r['rect'][0] + 1.66, r['rect'][1], round(r['rect'][2] - 1.66, 4), r['rect'][3]]
                for o in r['doors'] + r['windows']:
                    if o['edge'] in ('N', 'S'):
                        o['offset'] = round(min(o['offset'], r['rect'][2] - 0.5), 4)
        result = review(owner_variant(grow))
        off = [i for i in result['issues'] if i['code'] == 'PROGRAM_ROOM_SIZE_OFF']
        self.assertTrue(any(i['room_ref'] == ['level_0', 'level_0_majlis'] and 'أكبر بـ40٪' in i['message'] for i in off), off)

    def test_identical_floors_are_refused(self):
        def same(model):
            model['levels'][2]['template'] = 'level_1'
            del model['floors']['level_2']
        result = review(owner_variant(same))
        self.assertFalse(result['can_approve'])
        identical = [i for i in result['issues'] if i['code'] == 'PROGRAM_IDENTICAL_FLOORS']
        self.assertEqual(len(identical), 1)
        self.assertIn('الدور الأول والدور الثاني مرسومان بتوزيع واحد', identical[0]['message'])
        self.assertIn('program-l2-office', [i.get('requirement_id') for i in result['issues']])

    def test_tolerances_exact_and_approximate(self):
        prog = program()
        level = prog['levels'][0]
        level['units'][0]['rooms'] = [r for r in level['units'][0]['rooms'] if r['role'] != 'bedroom' or r['ensuite']]
        model = owner_model()
        cases = ((1.05, []), (1.15, ['PROGRAM_ROOM_SIZE_NEAR']), (1.25, ['PROGRAM_ROOM_SIZE_OFF']))
        for factor, expected in cases:
            target = room(model, 'level_0', 'level_0_master')
            want = 15.2 * factor
            # A rectangle whose clear size (0.2 m walls all round) is 3.8 m by want / 3.8 m:
            # the stated size is clear (owner 2026-12-01); the rectangle's own area was measured before.
            target_rect = [target['rect'][0], target['rect'][1], 4.0, round(want / 3.8 + 0.2, 4)]
            probe = {'role': 'bedroom', 'name': 'غرفة النوم الرئيسية', 'rect': target_rect}
            matches = F.size_matches(level, [probe])
            dev = F._deviation(*matches[0])
            soft, hard = F.TOLERANCE[False]
            got = [] if abs(dev) <= soft + 1e-9 else ['PROGRAM_ROOM_SIZE_NEAR' if abs(dev) <= hard + 1e-9 else 'PROGRAM_ROOM_SIZE_OFF']
            self.assertEqual(got, expected, factor)
        self.assertEqual(F.TOLERANCE[True], (0.15, 0.25), '«نحو/تقريبًا» states a wider tolerance')

    def test_old_revisions_review_as_before(self):
        model = owner_model()
        P.stamp(model, rules())
        ws = PlanLockWorkspace(existing_geometry_verifier)
        rev = ws.propose(model, brief=BRIEF, requirements=base_rows(), expected_head=None, note='no program')
        result = ws.review(rev.id)
        self.assertNotIn('brief_program', result['scopes'])
        self.assertFalse([i for i in result['issues'] if i['code'].startswith('PROGRAM_')])

    def test_every_finding_code_has_an_arabic_name_in_the_page(self):
        import re
        source = (ROOT / 'acs_floor_program.py').read_text(encoding='utf-8')
        page = (ROOT / 'public' / 'app' / 'core' / 'floor-program.mjs').read_text(encoding='utf-8')
        for code in sorted(set(re.findall(r"'(PROGRAM_[A-Z_]+)'", source))):
            self.assertIn(code + ':', page, code)


# ── option rows that contradict an uneven program are refused ───────────────
class Contradictions(unittest.TestCase):
    def command(self, requirements):
        return {'action': 'generate', 'job_id': '77777777-7777-4777-8777-777777777777', 'brief': BRIEF,
                'requirements': requirements, 'expected_head': None, 'option': 'B', 'confirmed': True,
                'max_provider_calls': 12, 'plot': PLOT,
                'program': {k: v for k, v in program().items() if k not in ('checks', 'cannot_do')}}

    def test_uniform_per_flat_rows_from_an_old_option_card_are_refused_before_any_call(self):
        old_card = base_rows() + [
            {'id': 'option-B-room_count-majlis', 'metric': 'room_count', 'role': 'majlis', 'expected': 0,
             'source': 'inferred', 'evidence': 'إجمالي المجالس: 0', 'confirmed': True},
            {'id': 'option-B-room_count_per_unit-bedroom', 'metric': 'room_count_per_unit', 'role': 'bedroom',
             'expected': 3, 'source': 'inferred', 'evidence': 'غرف النوم في كل شقة: 3', 'confirmed': True}]
        with self.assertRaises(PlanError) as caught:
            S.generation_command(self.command(old_card))
        self.assertEqual(caught.exception.code, 'BRIEF_PROGRAM_CONFLICT')
        self.assertIn('إجمالي المجالس في المتطلبات 0 والبرنامج المؤكد 2', str(caught.exception))

    def test_per_floor_rows_must_equal_the_program(self):
        S.generation_command(self.command(rows()))
        wrong = [dict(r, expected=3) if r['id'] == 'program-l1-bedroom' else r for r in rows()]
        with self.assertRaises(PlanError) as caught:
            S.generation_command(self.command(wrong))
        self.assertIn('غرف النوم في الدور الأول: المتطلب 3 والبرنامج المؤكد 4', str(caught.exception))


# ── a dwelling over two floors (review 95) ───────────────────────────────────
CORNER = json.loads((ROOT / 'tests' / 'remediation' / 'fixtures' / 'floor_program' / 'corner_duplex_live5.program')
                    .read_text(encoding='utf-8'))


def corner(flag=True):
    """The owner's corner brief: «الدوبلكس» on the ground and first floors, «الشقة العلوية»
    on the second. The stored program predates the flag; the reader now sets it."""
    raw = {k: v for k, v in copy.deepcopy(CORNER['program']).items() if k not in ('checks', 'cannot_do')}
    if flag:
        raw['levels'][1]['units'][0]['continues_below'] = True
    return B.validate_program(raw)


def corner_row(rid, metric, expected, **extra):
    return dict({'id': rid, 'metric': metric, 'expected': expected, 'source': 'inferred', 'source_id': 'brief:program',
                 'evidence': metric + ': ' + str(expected), 'confirmed': True}, **extra)


class Duplex(unittest.TestCase):
    """Review 95: a duplex is one dwelling, not two. «الدوبلكس» over the ground and first
    floors and the flat above made 3 flats, so the owner's «وحدتان» contradicted the
    program and the plan; it is 2 now, and every floor still counts each flat on it."""

    def test_two_dwellings_agree_and_three_contradict(self):
        prog = corner()
        self.assertEqual(F.dwellings(prog), [[(0, 0), (1, 0)], [(2, 0)]])
        self.assertEqual(F.contradictions(prog, [corner_row('u', 'unit_count', 2)]), [])
        self.assertEqual(F.contradictions(prog, [corner_row('u', 'unit_count', 3)]),
                         ['إجمالي الشقق في المتطلبات 3 والبرنامج المؤكد 2.'])
        # every floor still has its one flat; the floors' own rooms are unchanged
        self.assertEqual(F.contradictions(prog, [corner_row('p', 'unit_count_per_level', 1)]), [])
        self.assertEqual(F.contradictions(prog, F.requirement_rows(prog)), [])
        self.assertEqual(F.requirement_rows(prog), F.requirement_rows(corner(flag=False)))
        # per dwelling, its parts on both floors are one flat: a majlis each
        majlis = [corner_row('m', 'room_count_per_unit', 1, role='majlis')]
        self.assertEqual(F.contradictions(prog, majlis), [])
        self.assertEqual(len(F.contradictions(corner(flag=False), majlis)), 1, 'three flats: 1, 0 and 1 majlis')

    def test_without_the_flag_or_with_a_dangling_one_every_flat_counts_as_before(self):
        self.assertEqual(F.contradictions(corner(flag=False), [corner_row('u', 'unit_count', 3)]), [])
        dangling = corner(flag=False)
        dangling['levels'][2]['units'][0]['continues_below'] = True     # no «الشقة العلوية» below
        dangling['levels'][0]['units'][0]['continues_below'] = True     # nothing below the ground floor
        self.assertEqual(len(F.dwellings(dangling)), 3)
        self.assertEqual(F.contradictions(dangling, [corner_row('u', 'unit_count', 3)]), [])
        renamed = corner()
        renamed['levels'][1]['units'][0]['name'] = 'الدوبلكس العلوي'      # not exactly the name below
        self.assertEqual(len(F.dwellings(renamed)), 3)

    def test_the_reader_keeps_the_flag_only_when_true(self):
        self.assertIs(corner()['levels'][1]['units'][0]['continues_below'], True)
        raw = {k: v for k, v in copy.deepcopy(CORNER['program']).items() if k not in ('checks', 'cannot_do')}
        raw['levels'][1]['units'][0]['continues_below'] = False
        self.assertNotIn('continues_below', B.validate_program(copy.deepcopy(raw))['levels'][1]['units'][0])
        self.assertEqual(B.validate_program(copy.deepcopy(raw)), corner(flag=False), 'false: the program as before')
        raw['levels'][1]['units'][0]['continues_below'] = 'yes'
        with self.assertRaises(PlanError) as caught:
            B.validate_program(raw)
        self.assertEqual(caught.exception.code, 'BRIEF_PROGRAM_INVALID')
        reply = {k: v for k, v in copy.deepcopy(CORNER['program']).items() if k not in ('checks', 'cannot_do')}
        reply['levels'][1]['units'][0]['continues_below'] = True
        reply['levels'][2]['units'][0]['continues_below'] = 'true'
        out, _ = B.normalize_reply(reply)
        self.assertIs(out['levels'][1]['units'][0]['continues_below'], True)
        self.assertNotIn('continues_below', out['levels'][2]['units'][0])
        self.assertNotIn('continues_below', out['levels'][0]['units'][0])
        for words in ('"continues_below":true', 'دوبلكس', 'يمتد على دورين', 'شقة على دورين', 'فيلا دوبلكس'):
            self.assertIn(words, B.SYSTEM)

    def test_a_plan_of_the_program_passes_the_unit_count(self):
        from acs_plan_review import PlanWorkspace
        from test_room_size_fit import layout
        def review_of(prog, n):
            model = layout()
            if prog is not None:
                B.stamp(model, prog)
            ws = PlanWorkspace(existing_geometry_verifier)
            rev = ws.propose(model, brief=CORNER['brief'], expected_head=None, note='duplex',
                             requirements=[corner_row('u', 'unit_count', n), corner_row('p', 'unit_count_per_level', 1),
                                           corner_row('m', 'room_count_per_unit', 1, role='majlis')])
            return sorted((i['requirement_id'], i['code']) for i in ws.review(rev.id)['issues']
                          if i.get('requirement_id') in ('u', 'p', 'm'))
        self.assertEqual(review_of(corner(), 2), [])
        self.assertEqual(review_of(corner(), 3), [('u', 'REQUIREMENT_MISMATCH')])
        # without the program's continuation a plan cannot tell a duplex from two flats: as before
        for prog in (None, corner(flag=False)):
            self.assertEqual(review_of(prog, 3), [('m', 'REQUIREMENT_NOT_MEASURABLE')])
            self.assertEqual(review_of(prog, 2), [('m', 'REQUIREMENT_NOT_MEASURABLE'), ('u', 'REQUIREMENT_MISMATCH')])
        # the parking advice counts the flats the same way
        model = layout()
        self.assertEqual(P._flats_drawn(model), 3)
        B.stamp(model, corner())
        self.assertEqual(P._flats_drawn(model), 2)

    def test_a_duplex_without_its_own_stair_is_told_never_blocked(self):
        from test_room_size_fit import layout
        def notes(prog, model):
            blocking, advice = F.check(model, prog, [])
            self.assertNotIn('PROGRAM_DUPLEX_NO_STAIR', [b['code'] for b in blocking])
            return [a for a in advice if a['code'] == 'PROGRAM_DUPLEX_NO_STAIR']
        # The owner's corner plan: each part entered from the building's landing, no stair between them.
        found = notes(corner(), layout())
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]['severity'], 'advisory')
        self.assertEqual(found[0]['room_ref'], ['level_1', 'level_1_entrance'])
        self.assertEqual(found[0]['message'],
                         'الدور الأول: «الدوبلكس» تكمل «الدوبلكس» في الدور الأرضي (دوبلكس)، ولا يربط جزأيها درج داخلي '
                         'في هذه النسخة؛ يُدخل كل جزء من بسطة درج العمارة.')
        # Without the continuation the two parts are two flats: nothing to tell.
        self.assertEqual(notes(corner(flag=False), layout()), [])
        # A stair of the dwelling's own, drawn stacked in both parts, joins them.
        joined = layout()
        for template in ('level_0', 'level_1'):
            joined['floors'][template]['rooms'].append({'id': template + '_inner_stair', 'name': 'درج داخلي',
                                                        'role': 'stairs', 'unit_id': 'apartment_1',
                                                        'rect': [14.0, 13.0, 2.4, 3.0], 'walls': ['N', 'S', 'E', 'W']})
        self.assertEqual(notes(corner(), joined), [])
        # One drawn elsewhere on the floor above is not one flight.
        apart = copy.deepcopy(joined)
        next(r for r in apart['floors']['level_1']['rooms'] if r['id'] == 'level_1_inner_stair')['rect'] = [3.0, 13.0, 2.4, 3.0]
        self.assertEqual(len(notes(corner(), apart)), 1)
        # The building's own stair (no unit id) is not the dwelling's stair.
        common = layout()
        self.assertTrue(any(r['role'] == 'stairs' and not r.get('unit_id') for r in common['floors']['level_1']['rooms']))
        self.assertEqual(len(notes(corner(), common)), 1)

    def test_a_confirmed_duplex_with_two_dwellings_is_admitted_and_three_refused(self):
        cmd = {'action': 'generate', 'job_id': '77777777-7777-4777-8777-777777777777', 'brief': CORNER['brief'],
               'expected_head': None, 'option': 'A', 'confirmed': True, 'max_provider_calls': 12, 'plot': PLOT,
               'program': {k: v for k, v in corner().items() if k not in ('checks', 'cannot_do')}}
        rows = [r for r in CORNER['requirements'] if r['metric'] != 'unit_count']
        S.generation_command(dict(cmd, requirements=rows + [corner_row('program-unit_count', 'unit_count', 2)]))
        with self.assertRaises(PlanError) as caught:
            S.generation_command(dict(cmd, requirements=rows + [corner_row('program-unit_count', 'unit_count', 3)]))
        self.assertEqual(caught.exception.code, 'BRIEF_PROGRAM_CONFLICT')
        self.assertIn('إجمالي الشقق في المتطلبات 3 والبرنامج المؤكد 2', str(caught.exception))


# ── plot rules from the program ──────────────────────────────────────────────
class PlotRules(unittest.TestCase):
    def test_stall_size_from_the_program_and_the_default_without_it(self):
        r = rules()
        self.assertEqual(r['parking']['stall_m'], [2.7, 5.2])
        self.assertEqual(r['parking']['depth_m'], 5.2)
        self.assertEqual((r['parking']['required'], r['parking']['required_source']), (2, 'user'))
        self.assertIn('موقف 2.7 × 5.2 م من وصفك', ' '.join(r['assumptions']))
        stalls = P.stalls(owner_model(), r)
        self.assertTrue(stalls and all(s[2:] == [2.7, 5.2] for s in stalls))
        plain = P.resolve(PLOT, BRIEF, rows(), 'A')
        self.assertEqual(plain['parking']['stall_m'], [2.5, 5.5])
        legacy = dict(r, parking={k: v for k, v in r['parking'].items() if k != 'stall_m'})
        self.assertTrue(all(s[2:] == [2.5, 5.5] for s in P.stalls(owner_model(), legacy)), 'old revisions: the default')

    def test_two_requested_stalls_are_drawn_as_two_not_the_capacity(self):
        # Live review: «المواقف المطلوبة 2؛ السعة التقديرية 6» drew six stall rectangles.
        r, model = rules(), owner_model()
        self.assertGreater(len(P.stalls(model, r)), 2, 'more stalls fit than were asked for')
        parking = P.summary(model, r)['parking']
        self.assertEqual(parking['required'], 2)
        self.assertEqual(len(parking['stalls']), 2)
        self.assertTrue(all(s[2:] == [2.7, 5.2] for s in parking['stalls']), 'the stated stall size')
        self.assertEqual(parking['stall_m'], [2.7, 5.2])
        self.assertEqual(parking['capacity'], len(P.stalls(model, r)))
        self.assertNotIn('PLOT_PARKING_SHORTFALL', {f['code'] for f in P.check(model, r)[0]})
        # Inside the front setback, beside the path to the building door, never on the building.
        front = r['building_footprint'][1]
        self.assertTrue(all(s[1] == 0.0 and s[1] + s[3] <= front + 1e-9 for s in parking['stalls']))

    def test_the_block_sits_west_with_the_stated_lane(self):
        r = rules()
        self.assertEqual(r['building_footprint'], [1.5, 5.5, 13.0, 16.0])
        self.assertEqual(r['setback_sources'], {'N': 'user', 'E': 'user', 'S': 'user', 'W': 'user'})
        # Only the west lane stated: the default east setback would centre the block; the position keeps it west.
        prog = program()
        prog['site']['setbacks_m'] = {'N': None, 'E': None, 'S': None, 'W': 1.5}
        west = P.resolve(PLOT, BRIEF, base_rows(), 'A', program=prog)
        self.assertEqual(west['building_footprint'][0], 1.5)
        self.assertIn('في غرب الأرض كما في وصفك؛ المسافة إلى حد الأرض: الغرب 1.5 م', ' '.join(west['assumptions']))
        prog['site']['footprint']['position'] = None
        centred = P.resolve(PLOT, BRIEF, base_rows(), 'A', program=prog)
        self.assertGreater(centred['building_footprint'][0], 1.5)
        # The owner's own plot inputs win over the program.
        user = P.resolve(dict(PLOT, setbacks_m={'W': 1.0}), BRIEF, base_rows(), 'A', program=program())
        self.assertEqual((user['setbacks_m']['W'], user['building_footprint'][0]), (1.0, 1.0))

    def test_a_parking_only_ground_floor_becomes_pilotis(self):
        prog = program()
        prog['levels'][0] = {'name': 'الدور الأرضي', 'use': 'parking', 'units': [], 'note': None}
        prog = B.validate_program(prog)
        r = P.resolve(PLOT, BRIEF, base_rows(), 'A', program=prog)
        self.assertEqual(r['parking']['placement'], 'pilotis')
        self.assertIn('الدور الأرضي مواقف تحت المبنى', ' '.join(r['assumptions']))
        none = P.resolve(dict(PLOT, parking={'placement': 'none'}), BRIEF, base_rows(), 'A', program=prog)
        self.assertEqual(none['parking']['placement'], 'none', 'an explicit «no parking» choice stays')


# ── the deterministic fallback ───────────────────────────────────────────────
def room_(role, name, count=1, ensuite=False):
    return {'role': role, 'name': name, 'count': count, 'width_m': None, 'depth_m': None, 'approx': False,
            'ensuite': ensuite, 'note': None}


def simple_program():
    """Two different floors without sizes: what the fallback can always fit."""
    prog = program()
    prog['site']['setbacks_m'] = {'N': 5.5, 'E': 3.0, 'S': 3.0, 'W': 1.5}
    prog['site']['footprint'] = {'width_m': 15.5, 'depth_m': 16.5, 'position': 'W'}
    prog['levels'] = [
        {'name': 'الدور الأرضي', 'use': 'residential', 'note': None, 'units': [{'name': None, 'bedrooms': 2, 'bathrooms': 2, 'rooms': [
            room_('majlis', 'مجلس'), room_('living', 'صالة'), room_('kitchen', 'مطبخ'), room_('bedroom', 'غرفة نوم', 2),
            room_('bathroom', 'حمام', 2)]}]},
        {'name': 'الدور الأول', 'use': 'residential', 'note': None, 'units': [{'name': None, 'bedrooms': 3, 'bathrooms': 2, 'rooms': [
            room_('living', 'صالة'), room_('kitchen', 'مطبخ'), room_('bedroom', 'جناح', 1, True), room_('bathroom', 'حمام الجناح'),
            room_('bedroom', 'غرفة نوم', 2), room_('bathroom', 'حمام')]}]}]
    return B.validate_program(prog)


def crowded_program():
    """The owner's program with five more bedrooms on the ground floor: no arrangement holds it."""
    prog = program()
    rooms = prog['levels'][0]['units'][0]['rooms']
    kid = next(r for r in rooms if r['role'] == 'bedroom')
    rooms += [dict(kid, name='غرفة نوم زائدة ' + str(i), count=1, width_m=None, depth_m=None, ensuite=False) for i in range(5)]
    return prog


def flat(beds, suites, guests, extra):
    """A flat's rooms: ``beds`` bedrooms, the first ``suites`` with their own bath; ``guests``
    0 none, 1 a majlis and its WC, 2 a dining room too; ``extra`` more service rooms."""
    rooms = [room_('living', 'صالة'), room_('kitchen', 'مطبخ')]
    for i in range(beds):
        suite = i < suites
        rooms.append(room_('bedroom', 'جناح ' + str(i + 1) if suite else 'غرفة نوم ' + str(i + 1), 1, suite))
        rooms += [room_('bathroom', 'حمام الجناح ' + str(i + 1))] if suite else []
    rooms += [room_('bathroom', 'حمام مشترك')] if suites < beds else []
    rooms += [room_('majlis', 'مجلس'), room_('bathroom', 'دورة مياه الضيوف')] if guests else []
    rooms += [room_('dining', 'غرفة الطعام')] if guests > 1 else []
    rooms += [room_('laundry', 'غسيل'), room_('storage', 'مخزن')][:extra]
    return {'name': None, 'bedrooms': beds, 'bathrooms': sum(r['role'] == 'bathroom' for r in rooms), 'rooms': rooms}


def flats_program(levels, *spec):
    """(program, requirement rows) of ``levels`` storeys with one such flat each."""
    prog = simple_program()
    prog['levels'] = [{'name': F.floor_name(i), 'use': 'residential', 'note': None, 'units': [flat(*spec)]}
                      for i in range(levels)]
    prog = B.validate_program(prog)
    requirements = [r for r in base_rows() if r['metric'] not in ('building_width_m', 'building_depth_m', 'unit_count')]
    requirements = [dict(r, expected=levels) if r['metric'] == 'level_count' else r for r in requirements]
    requirements += [{'id': 'units', 'metric': 'unit_count', 'expected': levels, 'confirmed': True, 'source': 'inferred'}]
    return prog, requirements + F.requirement_rows(prog)


class Fallback(unittest.TestCase):
    def test_a_paid_layout_with_a_finding_is_kept_when_no_fallback_fits_the_floor(self):
        """Audit 25 Dec 2026 (generator1#1): the family bathroom drawn as a store, a repair that
        changes nothing, and a program the free fallback cannot fit: the paid layout was thrown
        away with «لم تُحفظ نسخة». It is a draft whose review names the finding."""
        def store_for_bathroom():
            building = owner_model()
            [r for r in building['floors']['level_0']['rooms'] if r['role'] in ('bathroom', 'bath')][-1].update(
                role='storage', name='مخزن')
            return building

        def unchanged(text, **kw):
            consume()
            return (json.dumps({'floors': json.loads(text)['building']['floors']}) if kw.get('stage') == 'repair'
                    else json.dumps({'rooms': []}))
        for used in (3, 12):
            with self.subTest(used=used), patch.object(U, 'call_llm', side_effect=unchanged):
                out = S.generate_plan_candidate(BRIEF, rows(), 'A', 12, plot=PLOT, program=crowded_program(), used_calls=used,
                                                resume={'kind': 'layout', 'building': store_for_bathroom()})
                building = out['building']
                self.assertNotIn('acs_layout_method', building['meta'])      # the paid layout, not a substitute
                findings = [f['message'] for f in building['meta']['acs_layout_unmet']['findings']]
                self.assertTrue(any('الدور الأرضي' in m and 'المتطلب المؤكد' in m for m in findings), findings)
                ws = PlanLockWorkspace(existing_geometry_verifier)
                review = ws.review(ws.propose(copy.deepcopy(building), brief=BRIEF, requirements=rows(),
                                              expected_head=None, note='draft').id)
                self.assertFalse(review['can_approve'])
                self.assertIn('LAYOUT_UNMET', {i['code'] for i in review['issues']})

    def test_flats_over_a_car_park_stand_on_it_all(self):
        """26 December 2026: with the cars under the building more than half of the programs were refused:
        the car park stopped beside the stair and the lift, and the kitchens above that strip stood on nothing."""
        from acs_floor_layout import propose
        plot = {'streets': ['N'], 'parking': {'placement': 'pilotis'}}
        for spec in ((2, 1, 0, 0), (3, 1, 1, 1), (4, 1, 0, 2), (3, 2, 2, 0)):
            with self.subTest(spec=spec):
                prog, _ = flats_program(3, *spec)
                prog = copy.deepcopy(prog)
                prog['site'].update(setbacks_m=None, footprint=None)
                prog['levels'][0].update(use='parking', units=[])
                prog = B.validate_program(prog)
                asked = [r for r in base_rows() if r['metric'] not in ('building_width_m', 'building_depth_m')]
                asked = [dict(r, expected=2) if r['metric'] == 'unit_count' else r for r in asked] + F.requirement_rows(prog)
                resolved = P.resolve(plot, 'عمارة سكنية', asked, 'A', program=prog)
                building = P.with_pilotis_columns(propose(prog, 'عمارة سكنية', asked, resolved))
                ground = building['floors']['level_0']['rooms']
                x, z, w, d = resolved['envelope']
                self.assertAlmostEqual(sum(r['rect'][2] * r['rect'][3] for r in ground), w * d, 3, 'no ground without a room')
                columns = [(r['rect'][0] + o['x'], r['rect'][1] + o['z']) for r in ground for o in r.get('objects') or []]
                self.assertTrue(columns)
                self.assertGreater(min(math.dist(a, b) for i, a in enumerate(columns) for b in columns[:i]), 1.0,
                                   'the two halves of the car park share a line of columns')
                ws = PlanLockWorkspace(existing_geometry_verifier)
                said = ws.review(ws.propose(building, brief='عمارة سكنية', requirements=asked, expected_head=None, note='x').id)
                self.assertTrue(said['can_approve'], said['issues'])

    def test_a_crowded_program_fails_naming_the_floor_it_cannot_fit(self):
        from acs_floor_layout import propose
        with self.assertRaises(PlanError) as caught:
            propose(crowded_program(), BRIEF, rows(), rules())
        self.assertTrue(caught.exception.code.startswith(F.FLOOR_NOT_FITTED), caught.exception.code)
        index = int(caught.exception.code[len(F.FLOOR_NOT_FITTED):])
        self.assertIn(F.floor_name(index), str(caught.exception))
        message = S.geometry_failure_message(caught.exception.code)
        self.assertIn('تعذّر على التوزيع البديل الحتمي ترتيب غرف ' + F.floor_name(index), message)
        self.assertIn('لم تُحفظ نسخة بأدوار متطابقة', message)

    def test_a_failed_provider_layout_uses_the_floor_fallback_never_identical_floors(self):
        prog = simple_program()
        requirements = [r for r in base_rows() if r['metric'] not in ('building_width_m', 'building_depth_m', 'unit_count')]
        requirements = [dict(r, expected=2) if r['metric'] == 'level_count' else r for r in requirements]
        requirements += [{'id': 'units', 'metric': 'unit_count', 'expected': 2, 'confirmed': True, 'source': 'inferred'}]
        requirements += F.requirement_rows(prog)

        def broken(text, **kw):
            consume()
            if kw['stage'] == 'plan_chunk':
                return json.dumps({'rooms': [{'id': z['id'], 'rect': [1.5, 5.5, 1, 1], 'role': z['role']} for z in asked(text)]})
            return '{}'   # a repair or openings reply without the requested data
        with patch.object(U, 'call_llm', side_effect=broken):
            out = S.generate_plan_candidate(BRIEF, requirements, 'A', 6, plot=PLOT, program=prog)
        building = out['building']
        self.assertEqual(building['meta']['acs_layout_method'], 'floor_program_fallback_v1')
        self.assertEqual([l['template'] for l in building['levels']], ['level_0', 'level_1'])
        model = copy.deepcopy(building)
        B.stamp(model, prog)
        ws = PlanLockWorkspace(existing_geometry_verifier)
        rev = ws.propose(model, brief=BRIEF, requirements=requirements, expected_head=None, note='fallback')
        result = ws.review(rev.id)
        # The suite of the first floor stood behind its own bathroom, with no wall to the
        # outside for its window, and the review held the plan back (2026-12-25).
        self.assertEqual([i['code'] for i in result['issues']], [], result['issues'][:3])
        self.assertEqual(result['scopes']['brief_program'], 'PASS')
        self.assertEqual(F.level_role_count(building, 0, 'majlis'), 1)
        self.assertEqual(F.level_role_count(building, 1, 'majlis'), 0)
        self.assertEqual(F.level_ensuite_count(building, 1), 1)

    def test_the_uniform_fallback_is_never_used_for_a_floor_program(self):
        def broken(text, **kw):
            consume()
            if kw['stage'] == 'plan_chunk':
                return json.dumps({'rooms': [{'id': z['id'], 'rect': [1.5, 5.5, 1, 1], 'role': z['role']} for z in asked(text)]})
            return '{}'   # a repair or openings reply without the requested data
        with patch('acs_plot_layout.propose', side_effect=AssertionError('uniform fallback')), \
                patch('acs_residential_layout.propose', side_effect=AssertionError('uniform fallback')), \
                patch.object(U, 'call_llm', side_effect=broken):
            building = S.generate_plan_candidate(BRIEF, rows(), 'A', 6, plot=PLOT, program=crowded_program())['building']
        # Where no free fallback fits, the layout that was paid for is the draft, with what it lacks.
        self.assertTrue(building['meta']['acs_layout_unmet']['findings'])
        self.assertEqual(len({l['template'] for l in building['levels']}), len(program()['levels']))

    def test_without_a_kept_layout_the_floor_that_cannot_be_fitted_is_named(self):
        import acs_residential_generation as G
        lost = PlanError('PLAN_LAYOUT_INCOMPLETE', 'x')            # nothing readable came back: no layout with it
        with patch.object(U, 'call_llm', side_effect=lambda text, **kw: consume() or '{}'), \
                patch.object(G, 'prepare_layout', side_effect=lost), self.assertRaises(PlanError) as caught:
            S.generate_plan_candidate(BRIEF, rows(), 'A', 6, plot=PLOT, program=crowded_program(),
                                      resume={'kind': 'layout', 'building': owner_model()})
        self.assertTrue(caught.exception.code.startswith(F.FLOOR_NOT_FITTED), caught.exception.code)

    def test_the_computed_layout_passes_the_review_whatever_its_suites_and_guest_rooms(self):
        """2026-12-25: 113 of 160 flat programs on a 13 x 14 m block came back held by our own
        review or not at all: a suite behind its bathroom and a living room behind its dining
        room had no window, guests reached the dining room only through the family's living
        room, a majlis fell under its least width."""
        from acs_floor_layout import propose
        for spec in ((1, 1, 0, 0), (2, 1, 1, 0), (2, 2, 0, 1), (2, 1, 2, 1), (3, 1, 0, 2), (3, 2, 1, 1), (3, 1, 2, 0), (3, 2, 2, 2)):
            with self.subTest(beds=spec[0], suites=spec[1], guests=spec[2], extra=spec[3]):
                prog, requirements = flats_program(2, *spec)
                building = propose(prog, BRIEF, requirements, P.resolve(PLOT, BRIEF, requirements, 'A', program=prog))
                model = copy.deepcopy(building)
                B.stamp(model, prog)
                ws = PlanLockWorkspace(existing_geometry_verifier)
                rev = ws.propose(model, brief=BRIEF, requirements=requirements, expected_head=None, note='fallback')
                self.assertEqual([(i['code'], i.get('room_ref')) for i in ws.review(rev.id)['issues']], [])
                self.assertEqual(F.level_role_count(building, 0, 'bedroom'), spec[0])
                self.assertEqual(F.level_ensuite_count(building, 0), spec[1])

    def test_four_storeys_are_left_to_the_paid_layout(self):
        """The computed layout draws one stair; four storeys of flats and more need two
        (acs_life_safety.second_stair_needed), so its plan would only come back refused."""
        from acs_floor_layout import propose
        for levels in (3, 4):
            prog, requirements = flats_program(levels, 2, 0, 0, 0)
            made = propose(prog, BRIEF, requirements, P.resolve(PLOT, BRIEF, requirements, 'A', program=prog))
            self.assertEqual(made is None, levels == 4, levels)


# ── owner 2026-12-01: a stated clear size the plan does not keep waits for him ──
def undersized(model):
    """The owner model with its majlis 1.3 m short (4.4 x 3.2 m: 4.2 x 3.0 m clear, 30 %
    under 4 x 4.5 m) and the family living room grown into the floor it left (4.4 x
    6.3 m: 4.2 x 6.1 m clear, 27 % over 4.2 x 4.8 m), its doors kept where they were."""
    majlis, living = room(model, 'level_0', 'level_0_majlis'), room(model, 'level_0', 'level_0_living')
    majlis['rect'][3] = 3.2
    living['rect'] = [living['rect'][0], round(living['rect'][1] - 1.3, 4), living['rect'][2], 6.3]
    for o in living['doors'] + living['windows']:
        if o['edge'] in ('E', 'W'):
            o['offset'] = round(o['offset'] + 1.3, 4)


class ProposedSizes(unittest.TestCase):
    """A quick plan that does not keep a stated clear size within the blocking
    tolerance is saved with the size it has as «مقاس مقترح» on the owner's stated
    room-size row (acs_brief_check, the gate of #290/#292); approval waits until he
    accepts it. No provider call is added for it."""

    class Provider(Provider):
        def __init__(self):
            super().__init__()
            self.model = owner_variant(undersized)
            self.rooms = {(t, r['name']): r for t, f in self.model['floors'].items() for r in f['rooms']}

        def __call__(self, text, **kw):
            if kw['stage'] == 'plan_chunk':   # the variant as drawn, nothing shortened on top
                self.calls.append(('plan_chunk', text, None))
                consume()
                return json.dumps({'rooms': [{'id': z['id'], 'rect': self.rooms[(z['template'], z['name'])]['rect'],
                                              'role': z['role'], 'name': z['name'],
                                              **{k: z[k] for k in ('unit_id', 'core_id') if k in z}}
                                             for z in asked(text)]}, ensure_ascii=False)
            return super().__call__(text, **kw)

    def test_the_rows_name_each_size_and_the_program_check_leaves_them_to_the_rows(self):
        model = owner_variant(undersized)
        rows_ = F.size_proposals(model, program(), rows())
        self.assertEqual(sorted(r['id'] for r in rows_), sorted(DRAWN_OFF + ['program-size-l0-living']))
        mine = [r for r in rows_ if r['id'] in ('program-size-l0-majlis', 'program-size-l0-living')]
        self.assertEqual([(r['id'], r['label'], r['sides'], r['basis'], r['proposed'], r['level'], r['count'])
                          for r in mine],
                         [('program-size-l0-majlis', 'مقاس «مجلس الضيوف»', [4, 4.5], 'clear', [3.0, 4.2], 0, 1),
                          ('program-size-l0-living', 'مقاس «الصالة العائلية»', [4.2, 4.8], 'clear', [4.2, 6.1], 0, 1)])
        self.assertEqual([r['proposed_reason'] for r in mine], [F.SMALLER, F.LARGER])
        self.assertTrue(all(r['metric'] == 'stated_room_size_m' and r['source_id'] == F.SOURCE_ID for r in rows_))
        self.assertEqual(F.size_proposals(owner_model(), kept_program(), rows()), [], 'every size kept: nothing proposed')
        blocking, _ = F.check(model, program(), rows())
        self.assertEqual(sorted(i['room_ref'][1] for i in blocking if i['code'] == 'PROGRAM_ROOM_SIZE_OFF'),
                         ['level_0_living', 'level_0_majlis'])
        blocking, _ = F.check(model, program(), rows() + rows_)
        self.assertFalse([i for i in blocking if i['code'].startswith('PROGRAM_ROOM_SIZE')], 'the rows hold them now')
        self.assertEqual(F.size_proposals(model, program(), rows() + rows_), [], 'never proposed twice')

    def test_an_exact_size_is_kept_only_within_five_centimetres_a_side(self):
        """Owner 2026-12-08: «If I specify a kitchen as 5.75 × 5.50 m, I expect those exact
        dimensions between the finished inside faces of the walls.» A kitchen drawn 5.55 × 5.30 m
        clear is 7 % smaller (inside the old area tolerance, so it passed without a word); it is
        now proposed. «نحو 5.75 × 5.50» keeps the area tolerance."""
        kitchen = {'role': 'kitchen', 'name': 'مطبخ', 'w': 5.75, 'd': 5.5, 'approx': False, 'basis': 'clear'}
        off = lambda w, d: (w * d - 5.75 * 5.5) / (5.75 * 5.5)
        for built, kept in (((5.75, 5.5), True), ((5.5, 5.75), True), ((5.79, 5.46), True),
                            ((5.55, 5.3), False), ((5.75, 5.4), False), ((6.4, 4.94), False)):
            self.assertEqual(F._kept(kitchen, off(*built), built), kept, built)
        about = dict(kitchen, approx=True)
        self.assertTrue(F._kept(about, off(5.55, 5.3), (5.55, 5.3)), '«نحو»: within the area tolerance')
        self.assertFalse(F._kept(about, off(4.5, 4.5), (4.5, 4.5)), '«نحو»: beyond it')

    def test_rooms_of_one_stated_size_drawn_at_two_sizes_are_proposed_together(self):
        """Launch test round 2 (A-102): the two «غرفة نوم للأبناء» (3.2 × 3.5 each) drawn 3.3 × 2.2
        and 3.1 × 2.2 clear named only the further one as «مقاس مقترح», and the row could not be
        accepted (its rooms share no one size). Both sizes are proposed; he accepts them together."""
        model = owner_model()
        kids = {r['id']: r for r in model['floors']['level_0']['rooms'] if r['id'].startswith('level_0_kid')}
        kids['level_0_kid_1']['rect'][2:], kids['level_0_kid_2']['rect'][2:] = [3.5, 2.4], [3.3, 2.4]
        row = next(r for r in F.size_proposals(model, program(), rows()) if r['sides'] == [3.2, 3.5])
        self.assertEqual((row['sides'], row['count'], row['proposed'], row['proposed_also'], row['proposed_reason']),
                         ([3.2, 3.5], 2, [3.1, 2.2], [[3.3, 2.2]], F.SMALLER))
        import acs_brief_check as BC
        said = next(i['message'] for i in BC.check(model, rows() + [row], '')[0] if i['requirement_id'] == row['id'])
        self.assertIn('المقترح 3.1 × 2.2 م و3.3 × 2.2 م صافٍ بين الوجوه الداخلية للجدران.', said)
        self.assertEqual(BC.design_value(model, row, ''), [[3.1, 2.2], [3.3, 2.2]])
        accepted = dict(row, sides=[3.1, 2.2], accepted=[[3.3, 2.2]])
        self.assertFalse([i for i in BC.check(model, rows() + [accepted], '')[0] if i['requirement_id'] == row['id']])

    def test_saved_with_the_proposals_and_approved_once_the_owner_accepts_them(self):
        provider = self.Provider()

        class InProcess:
            def run(self, target, kwargs, **controls):
                with patch.object(U, 'call_llm', side_effect=provider), \
                        patch.object(G, '_size_candidates', lambda *a, **k: []):
                    return S.generate_plan_candidate(**kwargs)
        command = {'action': 'generate', 'job_id': '77777777-7777-4777-8777-777777777777', 'brief': BRIEF,
                   'requirements': rows(), 'expected_head': None, 'option': 'C', 'confirmed': True,
                   'max_provider_calls': 12, 'plot': PLOT,
                   'program': {k: v for k, v in program().items() if k not in ('checks', 'cannot_do')}}
        with tempfile.TemporaryDirectory() as tmp:
            db = SQLitePlanStore(Path(tmp) / 'plans.sqlite3'); db.create_project(PROJECT, owner_id=ACTOR)
            store = SQLitePlanStoreAdapter(db)
            S.generate_and_save(store, PROJECT, ACTOR, command, runner=InProcess())
            view = S.view(store, PROJECT, ACTOR)
            # The same paid calls as a plan that keeps its sizes: one repair carried the two sizes.
            self.assertEqual([c[0] for c in provider.calls], ['plan_chunk'] * 3 + ['repair'] + ['detail'] * 3)
            proposed = {r['id']: r for r in view['requirements'] if r.get('metric') == 'stated_room_size_m'}
            self.assertEqual(sorted(proposed), sorted(DRAWN_OFF + ['program-size-l0-living']))
            sized = [f for f in view['review_findings'] if f['requirement_id'] in proposed]
            self.assertEqual([(f['code'], f['room_size'], f['accept_design_value']) for f in sized],
                             [('REQUIREMENT_MISMATCH', 'proposed', True)] * len(proposed))
            majlis = next(f['message'] for f in sized if f['requirement_id'] == 'program-size-l0-majlis')
            self.assertIn('مقاس مقترح — مقاس «مجلس الضيوف»: طلبتَ 4 × 4.5 م صافٍ بين الوجوه الداخلية للجدران في الدور '
                          'الأرضي، وفي التصميم «مجلس الضيوف» 4.2 × 3 م صافيًا (4.4 × 3.2 م على المحاور).', majlis)
            self.assertIn('المقترح 3 × 4.2 م صافٍ بين الوجوه الداخلية للجدران. السبب: ' + F.SMALLER, majlis)
            self.assertFalse([f for f in view['review_findings'] if f['code'].startswith('PROGRAM_ROOM_SIZE')])
            for rid in sorted(proposed):
                S.accept_design_value(store, PROJECT, ACTOR, {'action': 'accept_design_value', 'confirmed': True,
                                                             'expected_head': S.view(store, PROJECT, ACTOR)['revision_id'],
                                                             'requirement_id': rid})
            after = S.view(store, PROJECT, ACTOR)
        accepted = {r['id']: r for r in after['requirements'] if r.get('metric') == 'stated_room_size_m'
                    and r['id'] in ('program-size-l0-majlis', 'program-size-l0-living')}
        self.assertEqual({k: (r['sides'], 'proposed' in r, r['source_id']) for k, r in accepted.items()},
                         {'program-size-l0-majlis': ([3.0, 4.2], False, 'review:owner'),
                          'program-size-l0-living': ([4.2, 6.1], False, 'review:owner')})
        blocking = [f for f in after['review_findings'] if f.get('severity') != 'advisory']
        self.assertEqual({f['code'] for f in blocking}, HELD)
        self.assertEqual({tuple(f['room_ref']) for f in blocking if f['code'] == 'ROOM_TOO_NARROW'}, SMALL_ROOMS)
        self.assertFalse([f for f in after['review_findings'] if f['code'].startswith('PROGRAM_ROOM_SIZE')])


class FallbackProposes(unittest.TestCase):
    """The deterministic fallback plans each sized room as its clear size plus the
    wall. Stated sizes its block cannot hold with their walls are laid out at the
    largest that fit and proposed to the owner, instead of failing the job."""

    def test_sizes_too_large_for_the_block_are_reduced_only_as_proposals(self):
        from acs_floor_layout import propose
        prog = simple_program()
        for r in prog['levels'][1]['units'][0]['rooms']:
            if r['role'] in ('living', 'bedroom'):
                r['width_m'], r['depth_m'] = (8, 9) if r['role'] == 'living' else (6, 6)
        prog = B.validate_program(prog)
        requirements = [r for r in base_rows() if r['metric'] not in ('building_width_m', 'building_depth_m', 'unit_count')]
        requirements = [dict(r, expected=2) if r['metric'] == 'level_count' else r for r in requirements]
        requirements += [{'id': 'units', 'metric': 'unit_count', 'expected': 2, 'confirmed': True, 'source': 'inferred'}]
        requirements += F.requirement_rows(prog)
        building = propose(prog, BRIEF, requirements, P.resolve(PLOT, BRIEF, requirements, 'A', program=prog))
        proposed = F.size_proposals(building, prog, requirements)
        # The 6 x 6 m bedrooms are laid out 7.7 x 3.77 m and 9.5 x 3.25 m clear: within the area
        # tolerance, not the size he gave (owner 2026-12-08), so they are proposed too.
        self.assertEqual([(r['label'], r['sides'], r['proposed_reason']) for r in proposed],
                         [('مقاس «صالة»', [8, 9], F.SMALLER), ('مقاس «جناح»', [6, 6], F.SMALLER),
                          ('مقاس «غرفة نوم»', [6, 6], F.SMALLER)])
        living = next(r for r in building['floors']['level_1']['rooms'] if r['role'] == 'living')
        clear = (living['rect'][2] - 0.2) * (living['rect'][3] - 0.2)
        self.assertLess(clear, 72 * 0.8, 'reduced beyond the tolerance, so it waits for the owner')
        self.assertAlmostEqual(clear, proposed[0]['proposed'][0] * proposed[0]['proposed'][1], delta=0.05)
        # Every sized room is planned with its walls: a 6 x 6 m bedroom is never a 6 x 6 m rectangle.
        for r in building['floors']['level_1']['rooms']:
            if r['role'] == 'bedroom':
                self.assertLessEqual((r['rect'][2] - 0.2) * (r['rect'][3] - 0.2), 36 + 1e-6)


# ── prompt size: only the floor a call works on ─────────────────────────────
class PromptBudget(unittest.TestCase):
    def test_extra_program_text_per_call_stays_small(self):
        provider = Provider()
        generate(provider)
        building = owner_model()
        summary = len(B.prompt_summary(program()))
        building_block = len(F.prompt_text(program()))
        self.assertLess(building_block, summary / 2, 'the plan prompt keeps a short building summary')
        for template, floor in F.floor_programs(program(), building).items():
            size = len(json.dumps(floor, ensure_ascii=False, separators=(',', ':')))
            self.assertLess(size, 1500, template)
        repair = len(json.dumps(F.floor_programs(program(), building), ensure_ascii=False, separators=(',', ':')))
        self.assertLess(repair, 3500)


if __name__ == '__main__':
    unittest.main(verbosity=2)
