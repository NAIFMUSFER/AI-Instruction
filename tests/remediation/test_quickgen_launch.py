"""Quick generation of the launch test's apartment building, offline (owner launch test 2026-12-02).

The tester's brief, on «التوليد السريع وتعديل الأرقام بنفسك»:
«عمارة سكنية ثلاثة أدوار على أرض 20 × 25 م، شقتان في كل دور، كل شقة: صالة 5 × 4 م، مطبخ 3.5 × 3 م،
ثلاث غرف نوم منها رئيسية 4.5 × 4 م بدورة مياه، دورتا مياه أخريان. درج مشترك ومصعد.»
Live project «إطلاق-عمارة» 442269e3: V1 drew the card's sizes (living 3.00 × 6.20, kitchen
3.00 × 3.00, master 3.40 × 3.10 clear), four windowless bedrooms, pilotis with no column;
after four «أقبل غرفة بلا نافذة» (V6) a new generation was refused. Here, with the model
stubbed (no provider, no network):

A-1  every size the brief states is the owner's row (server-read when the page did not
     send it), the planner's zone target, a layout finding the free fit and the repair
     act on, and «مقاس مقترح» on his row when the saved plan does not keep it;
A-5  a flat's bedroom with no exterior wall is a layout finding the repair carries, and a
     windowless one beside an exterior wall gets its window for free;
A-6  the pilotis hall gets concept columns, built in the 3D and the glTF and written to the IFC;
A-7  his review decisions and the design's own counts never break a new generation;
A-9  the notes he reads give clear sizes.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import acs_brief_check as BC
import acs_plot_layout as L
import acs_plot_rules as P
import acs_residential_generation as G
import acs_room_dimensions as RD
import acs_understand as U
import acs_workspace_service as S
from acs_plan_review import PlanError
from acs_plan_store import SQLitePlanStore
from acs_plan_store_port import SQLitePlanStoreAdapter
from acs_provider_budget import consume, limited
from acs_residential_manifest import manifest

PROJECT = '11111111-1111-4111-8111-111111111111'
ACTOR = '22222222-2222-4222-8222-222222222222'
TEXT = ('عمارة سكنية ثلاثة أدوار على أرض 20 × 25 م، شقتان في كل دور، كل شقة: صالة 5 × 4 م، مطبخ 3.5 × 3 م، '
        'ثلاث غرف نوم منها رئيسية 4.5 × 4 م بدورة مياه، دورتا مياه أخريان. درج مشترك ومصعد.')
# The brief V1 saved: the owner's text, the form lines and card A (3 bedrooms and 3 bathrooms a flat).
BRIEF = (TEXT + '\n\nنوع المشروع: سكني / عمارة / فيلا\nعدد الأدوار: 3\nإجمالي الشقق: 4\nعدد الشقق في كل دور: 2\n'
         'الخيار المختار: صالة أوسع؛ لكل شقة 3 غرف نوم وصالة ومطبخ و3 دورات مياه و0 مجلس مستقل.\n'
         'توزيع الشقق من الأرضي إلى الأعلى: 2، 2.\nالمدينة: غير محددة؛ جهة الشارع: لا أعرف الآن.')
PILOTIS = {'streets': [], 'setbacks_m': {}, 'parking': {'placement': 'pilotis'}, 'landing_entries': False}
V1 = json.loads((ROOT / 'tests/remediation/fixtures/launch/apartment_v1.layout').read_text(encoding='utf-8'))
V1.pop('_source')


def row(rid, metric, expected, role=None, source_id='brief:selected-option'):
    out = {'id': rid, 'metric': metric, 'expected': expected, 'source': 'inferred', 'source_id': source_id,
           'confirmed': True}
    if role:
        out['role'] = role
    return out


def rows():
    """V1's rows: plot, floors and card A's flats and rooms (4 flats, 3 bedrooms and 3 bathrooms each)."""
    out = [row('brief-0', 'site_width_m', 20, source_id='brief:text'), row('brief-1', 'site_depth_m', 25, source_id='brief:text'),
           row('brief-2', 'level_count', 3, source_id='brief:form'),
           row('option-A-unit_count-all', 'unit_count', 4), row('option-A-unit_count_per_level-all', 'unit_count_per_level', 2)]
    for role, n in (('bedroom', 3), ('living', 1), ('kitchen', 1), ('bathroom', 3), ('majlis', 0)):
        out += [row('option-A-room_count-' + role, 'room_count', n * 4, role),
                row('option-A-room_count_per_unit-' + role, 'room_count_per_unit', n, role)]
    return out


def accepted():
    """V6's four «أقبل غرفة بلا نافذة» decisions (accepted_room_finding)."""
    return [{'id': 'accept-window-residential_2-residential_2_apartment_%d_bedroom_%d' % (u, b),
             'metric': 'accepted_room_finding', 'code': 'ROOM_NO_EXTERIOR_WINDOW',
             'room': ['residential_2', 'residential_2_apartment_%d_bedroom_%d' % (u, b)], 'expected': 1,
             'source': 'requested', 'source_id': 'review:owner', 'confirmed': True}
            for u in (1, 2) for b in (1, 2)]


def command(requirements=None, plot=PILOTIS):
    return {'action': 'generate', 'job_id': '77777777-7777-4777-8777-777777777777', 'brief': BRIEF,
            'requirements': rows() if requirements is None else requirements, 'expected_head': None, 'option': 'A',
            'confirmed': True, 'max_provider_calls': 8, 'plot': plot}


def sized():
    return [r for r in S.stated_size_rows(command()) if r['metric'] == 'stated_room_size_m']


def rules(requirements=None):
    return P.resolve(PILOTIS, BRIEF, requirements or rows(), 'A')


def as_planned():
    """The plot rules V1 was planned with (before live QA 2026-12-10, H1): the
    buildable envelope on the walls' centrelines. Today's rules keep the outer face
    of the wall inside the setback, so V1, drawn flush to that envelope, stands
    half a wall past it on every side."""
    planned = dict(rules())
    planned['envelope'] = planned.pop('envelope_faces')
    planned.pop('envelope_wall_t')
    return planned


def room(building, rid, template='residential_2'):
    return next(r for r in building['floors'][template]['rooms'] if r['id'] == rid)


class BriefSizes(unittest.TestCase):
    """A-1: the sizes the brief states are the owner's rows."""

    def test_the_server_reads_each_stated_size_into_a_row_for_every_flat(self):
        found = sized()
        self.assertEqual([(r['role'], r['family'], r.get('master', False), r['sides'], r['basis'], r['per_unit'], r['count'])
                          for r in found],
                         [('living', 'living', False, [5.0, 4.0], 'clear', 1, 4),
                          ('kitchen', 'kitchen', False, [3.5, 3.0], 'clear', 1, 4),
                          ('master_bedroom', 'bedroom', True, [4.5, 4.0], 'clear', 1, 4)])
        for r in found:
            self.assertEqual(BRIEF[r['source_span']['start']:r['source_span']['end']], r['evidence'])
            self.assertEqual((r['source'], r['source_id'], r['confirmed']), ('requested', 'brief:text', True))
            self.assertTrue(r['shown'].endswith('، في كل شقة'), r['shown'])
        self.assertEqual(found[2]['label'], 'مقاس غرفة النوم الرئيسية')
        # The command keeps the page's own rows, adds none for a size it already sends.
        page = dict(found[0], id='brief-3', count=4, per_unit=1)
        again = [r for r in S.stated_size_rows(command(rows() + [page])) if r['metric'] == 'stated_room_size_m']
        self.assertEqual([r['id'] for r in again], ['brief-3', found[1]['id'], found[2]['id']])
        # A confirmed floor program carries its own sizes; a plan read from a file is drawn as it is.
        self.assertEqual(S.stated_size_rows(dict(command(), program={})), rows())
        self.assertEqual(S.stated_size_rows(dict(command(), source_id='x')), rows())

    def test_the_brief_reader_reads_the_master_size_once_and_no_total_of_the_other_bathrooms(self):
        read = BC.extract(TEXT)
        size = [r for r in read if r['metric'] == 'stated_room_size_m']
        self.assertEqual([(r['family'], r.get('master'), r['sides'], r['count']) for r in size],
                         [('living', None, [5.0, 4.0], 1), ('kitchen', None, [3.5, 3.0], 1), ('bedroom', True, [4.5, 4.0], 1)])
        self.assertEqual(size[2]['label'], 'مقاس غرفة النوم الرئيسية')
        self.assertFalse([r for r in read if r['metric'] == 'stated_room_count'],
                         '«دورتا مياه أخريان» are two more of a flat, not the building\'s two')
        self.assertEqual([r['expected'] for r in read if r['metric'] == 'level_count'], [3], '«ثلاثة أدوار»')

    def test_a_malformed_size_row_is_refused_before_any_call(self):
        bad = dict(sized()[0], sides=[5.0])
        with self.assertRaises(PlanError) as caught:
            S.generation_command(command(rows() + [bad]))
        self.assertEqual(caught.exception.code, 'INVALID_PROGRAM')
        self.assertIn('العرض × العمق', str(caught.exception))


class Manifest(unittest.TestCase):
    def test_the_planner_gets_the_owner_sizes_as_clear_size_plus_the_wall(self):
        zones = {z['id']: z for z in manifest(BRIEF, rows() + sized(), rules())['zones']}
        flat = lambda name: zones['residential_2_apartment_1_' + name]
        self.assertEqual(flat('living_1')['target_m'], [5.2, 4.2], 'the card said 4 × 6')
        self.assertEqual(flat('kitchen_1')['target_m'], [3.7, 3.2])
        self.assertEqual((flat('bedroom_1')['target_m'], flat('bedroom_1')['name']), ([4.7, 4.2], 'غرفة نوم رئيسية'))
        self.assertEqual(flat('bedroom_2')['target_m'], [3.3, 3.6], 'a size not stated keeps the card\'s')
        self.assertEqual(zones['residential_2_apartment_2_living_1']['target_m'], [5.2, 4.2], 'every flat')

    def test_review_decisions_and_the_brief_rows_never_refuse_the_manifest(self):
        """A-7: V6's four accepted rows shared one key; the manifest refused the program."""
        plan = manifest(BRIEF, rows() + accepted() + sized(), rules())
        self.assertIsNotNone(plan)
        self.assertEqual(plan['zones'], manifest(BRIEF, rows() + sized(), rules())['zones'])

    def test_a_new_generation_with_v6_rows_reaches_the_planner(self):
        asked = []

        def provider(text, **kw):
            asked.append((kw.get('stage'), text))
            raise RuntimeError('stop at the first call')

        class InProcess:
            def run(self, target, kwargs, **controls):
                with patch.object(U, 'call_llm', side_effect=provider):
                    return S.generate_plan_candidate(**kwargs)
        with tempfile.TemporaryDirectory() as tmp:
            db = SQLitePlanStore(Path(tmp) / 'plans.sqlite3')
            db.create_project(PROJECT, owner_id=ACTOR)
            with self.assertRaises(RuntimeError):
                S.generate_and_save(SQLitePlanStoreAdapter(db), PROJECT, ACTOR, command(rows() + accepted()),
                                    runner=InProcess())
        stage, text = asked[0]
        self.assertEqual(stage, 'plan_chunk', 'the manifest\'s zones, not the outline stage a refused manifest falls back to')
        zones = json.loads(text.split('منطقة):\n', 1)[1].split('\n\n', 1)[0])
        self.assertTrue(zones and all(z['template'] in ('parking_ground', 'residential_2') for z in zones), zones[:2])


def prepare(building, provider, used=2, limit=8, requirements=None, plot=None):
    calls = []

    def stub(text, **kw):
        consume()
        calls.append((json.loads(text), kw['system_override']))
        return provider(text, **kw)
    with patch.object(U, 'call_llm', side_effect=stub), limited(limit, used) as budget:
        out = G.prepare_layout(copy.deepcopy(building), BRIEF, requirements or rows() + sized(), budget,
                               plot=plot or rules())
    return out, calls


class Layout(unittest.TestCase):
    def test_v1_sizes_and_windowless_bedrooms_ride_on_the_repair_call(self):
        # H1: under today's rules V1's outer rooms stand 0.10 m past the buildable envelope.
        self.assertEqual({i['code'] for i in P.check(V1, rules())[0]}, {'PLOT_OUTSIDE_ENVELOPE'})
        self.assertEqual(P.check(V1, as_planned())[0], [])
        out, calls = prepare(V1, lambda text, **kw: '{}', plot=as_planned())
        self.assertEqual(len(calls), 1, 'one repair call within the job\'s ceiling')
        context, system = calls[0]
        offs = {tuple(f['room_ref']): f for f in context['findings'] if f['code'] == 'PROGRAM_ROOM_SIZE_OFF'}
        self.assertEqual(offs[('residential_2', 'residential_2_apartment_1_living_1')]['target_m'], [5.2, 4.2])
        self.assertEqual(offs[('residential_2', 'residential_2_apartment_1_kitchen_1')]['target_m'], [3.7, 3.2])
        self.assertEqual(offs[('residential_2', 'residential_2_apartment_1_bedroom_1')]['target_m'], [4.7, 4.2])
        windowless = sorted(f['room_ref'][1] for f in context['findings'] if f['code'] == 'LAYOUT_ROOM_NO_EXTERIOR_WALL')
        self.assertEqual(windowless, ['residential_2_apartment_1_bedroom_1', 'residential_2_apartment_2_bedroom_1'])
        self.assertIn('PROGRAM_ROOM_SIZE_OFF: the owner stated', system)
        self.assertIn('LAYOUT_ROOM_NO_EXTERIOR_WALL', system)

    def test_a_repair_that_puts_every_bedroom_on_an_exterior_wall_is_kept(self):
        fixed = L.propose(BRIEF.replace(TEXT, 'عمارة سكنية'), rows(), rules())
        answer = json.dumps({'floors': {t: {'rooms': [{k: r[k] for k in ('id', 'name', 'role', 'rect', 'walls', 'unit_id', 'core_id')
                                                        if k in r} for r in f['rooms']]} for t, f in fixed['floors'].items()}},
                            ensure_ascii=False)
        out, calls = prepare(V1, lambda text, **kw: answer, requirements=rows())
        self.assertEqual(len(calls), 1)
        self.assertEqual(G._window_wall_findings(out), [])
        self.assertEqual(G._window_wall_findings(V1), [
            {'code': 'LAYOUT_ROOM_NO_EXTERIOR_WALL', 'room_ref': ['residential_2', 'residential_2_apartment_%d_bedroom_1' % u],
             'fix': G._window_wall_findings(V1)[0]['fix']} for u in (1, 2)])

    def test_the_free_fit_brings_a_room_to_its_stated_size_and_says_it_clear(self):
        # A flat's kitchen 0.2 m short of its 3.5 x 3 m with free floor beside it: no call.
        building = copy.deepcopy(V1)
        building['floors']['residential_2']['rooms'] = [r for r in building['floors']['residential_2']['rooms']
                                                       if not r['id'].startswith('residential_2_apartment_2')]
        kitchen = room(building, 'residential_2_apartment_1_kitchen_1')
        kitchen['rect'] = [2, 16.9, 3.2, 3.2]
        lone = [r for r in sized() if r['family'] == 'kitchen']
        offs = RD.size_findings(building, rows() + lone, BRIEF)
        self.assertEqual([(f['room_ref'][1], f['target_m']) for f in offs], [('residential_2_apartment_1_kitchen_1', [3.7, 3.2])])
        notes = []
        value = copy.deepcopy(building)
        rect = G._size_candidates(kitchen['rect'], 3.7 * 3.2, [3.7, 3.2])
        self.assertIn([2, 16.9, 3.7, 3.2], rect)
        moved = copy.deepcopy(kitchen)
        moved['rect'] = [2, 16.9, 3.7, 3.2]
        self.assertEqual(G._clear_text(moved, value, True), '3.50 × 3.00 م (10.5 م²)', 'the note speaks clear')


class Admission(unittest.TestCase):
    """A-1: a size the saved plan does not keep is the owner's row with «مقاس مقترح»."""

    class Runner:
        def __init__(self, building):
            self.building = building

        def run(self, target, kwargs, **controls):
            self.kwargs = kwargs
            return {'building': copy.deepcopy(self.building), 'provider_calls': 1}

    def test_saved_with_the_proposals_and_approvable_once_the_owner_accepts_them(self):
        # The plan the job saved (the plot fallback's flats, the planner's master bedroom names).
        # H1: the fallback fills the envelope that keeps the walls' outer faces inside the
        # setbacks, 0.2 m narrower and shallower than the land less its setbacks.
        building = L.propose(BRIEF.replace(TEXT, 'عمارة سكنية'), rows(), rules())
        for r in building['floors']['residential_2']['rooms']:
            if r['id'].endswith('_bedroom_1'):
                r['name'] = 'غرفة نوم رئيسية — ' + r['name'].split('— ')[-1]
        runner = self.Runner(building)
        with tempfile.TemporaryDirectory() as tmp:
            db = SQLitePlanStore(Path(tmp) / 'plans.sqlite3')
            db.create_project(PROJECT, owner_id=ACTOR)
            store = SQLitePlanStoreAdapter(db)
            # FB-15: the proposed sizes await his decision, so the review blocks the draft:
            # the job ends «needs repair», saved, each proposal listed as his to accept.
            with self.assertRaises(S.PlanNeedsRepair) as needs:
                S.generate_and_save(store, PROJECT, ACTOR, command(), runner=runner)
            proposals = [b for b in needs.exception.blocking if b['message'].startswith('مقاس مقترح — ')]
            self.assertEqual([(b['code'], b.get('decision')) for b in proposals], [('REQUIREMENT_MISMATCH', True)] * 3)
            self.assertEqual(S.view(store, PROJECT, ACTOR)['revision_id'], needs.exception.revision_id)
            self.assertEqual([r['metric'] for r in runner.kwargs['requirements']
                              if r['metric'] == 'stated_room_size_m'], ['stated_room_size_m'] * 3,
                             'the worker plans with the stated sizes')
            view = S.view(store, PROJECT, ACTOR)
            stated = {r['family']: r for r in view['requirements'] if r.get('metric') == 'stated_room_size_m'}
            self.assertEqual(sorted(stated), ['bedroom', 'kitchen', 'living'])
            self.assertEqual({k: (r['sides'], r['proposed'], r['proposed_reason']) for k, r in stated.items()},
                             {'living': ([5.0, 4.0], [4.58, 3.57], RD.SMALLER),
                              'kitchen': ([3.5, 3.0], [5.9, 2.53], RD.LARGER),
                              'bedroom': ([4.5, 4.0], [3.57, 3.47], RD.SMALLER)})
            sized_ = [f for f in view['review_findings'] if f.get('requirement_id') in {r['id'] for r in stated.values()}]
            self.assertEqual([(f['code'], f['room_size'], f['accept_design_value']) for f in sized_],
                             [('REQUIREMENT_MISMATCH', 'proposed', True)] * 3)
            living = next(f['message'] for f in sized_ if f['requirement_id'] == stated['living']['id'])
            self.assertIn('مقاس مقترح — مقاس الصالة: طلبتَ 5 × 4 م صافٍ بين الوجوه الداخلية للجدران، في كل شقة', living)
            self.assertIn('المقترح 4.58 × 3.57 م صافٍ بين الوجوه الداخلية للجدران. السبب: ' + RD.SMALLER, living)
            for r in stated.values():
                S.accept_design_value(store, PROJECT, ACTOR, {'action': 'accept_design_value', 'confirmed': True,
                                                             'expected_head': S.view(store, PROJECT, ACTOR)['revision_id'],
                                                             'requirement_id': r['id']})
            after = S.view(store, PROJECT, ACTOR)
        self.assertFalse([f for f in after['review_findings'] if f.get('requirement_id') in {r['id'] for r in stated.values()}
                          and f.get('severity') != 'advisory'], 'his decisions hold')


class Windows(unittest.TestCase):
    def test_a_windowless_bedroom_beside_an_exterior_wall_gets_its_window_for_free(self):
        building = copy.deepcopy(V1)
        for floor in building['floors'].values():
            for r in floor['rooms']:
                r.setdefault('doors', [])
                r.setdefault('windows', [])
        bed = room(building, 'residential_2_apartment_1_bedroom_2')
        named = G._free_windows(building, rules())
        self.assertIn('غرفة نوم 2', named)
        (window,) = bed['windows']
        self.assertEqual((window['edge'], window['width'], window['sill']), ('S', 1.2, 0.9))
        from acs_residential_access import _looks_out
        rooms = building['floors']['residential_2']['rooms']
        self.assertTrue(_looks_out(bed, 'S', window, rooms), 'it looks out, as the review measures it')
        self.assertFalse(room(building, 'residential_2_apartment_1_bedroom_1')['windows'], 'no exterior wall: no window')
        self.assertTrue(any('أُضيفت نافذة 1.2 × 1.2 م' in a for a in building['meta']['assumptions']))
        self.assertEqual(G._free_windows(building, rules()), [], 'never twice')


class PilotisColumns(unittest.TestCase):
    def test_the_pilotis_hall_gets_columns_in_the_model_3d_gltf_and_ifc(self):
        building = P.with_pilotis_columns(copy.deepcopy(V1))
        hall = room(building, 'parking_ground_parking', 'parking_ground')
        columns = [o for o in hall['objects'] if o['kind'] == 'column']
        # A 16 x 16 m hall: column lines 5.2 m apart each way, where the flats above stand
        # (two grid points under V1's open south notches carry nothing).
        self.assertEqual(len(columns), 14)
        self.assertEqual(sorted({o['x'] for o in columns}), [0.2, 5.4, 10.6, 15.8])
        self.assertEqual(sorted({o['z'] for o in columns}), [0.2, 5.4, 10.6, 15.8])
        self.assertTrue(all((o['w'], o['d'], o['h']) == (0.4, 0.4, 3.2) for o in columns))
        self.assertTrue(any(a.startswith('أعمدة المواقف تحت المبنى (بيلوتي): 14 عمود') for a in building['meta']['assumptions']))
        self.assertEqual(P.with_pilotis_columns(copy.deepcopy(building))['floors'], building['floors'], 'never twice')
        self.assertEqual(P.with_pilotis_columns(copy.deepcopy(V1 | {'levels': V1['levels'][:1]}))['floors'],
                         V1['floors'], 'one storey: nothing stands on the hall')
        # The approved 3D and its glTF (acs_compiler) build each column.
        import os
        import acs_compiler as C
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, 'model.gltf')
            C.compile_building(copy.deepcopy(building), out)
            nodes = json.loads(Path(out).read_text())['nodes']
        built = [n['name'] for n in nodes if n.get('name', '').startswith('OBJ|') and '|parking_ground_parking|' in n['name']]
        self.assertEqual(len(built), 14, built[:3])
        # The IFC writes them as IfcColumn and no longer says columns are not exported.
        import acs_plan_ifc_elements as E
        from acs_plan_review import Revision, canonical
        from acs_plan_projection import project
        rev = Revision(id='r1', number=1, parent_id=None, model_json=canonical(building), requirements_json='[]',
                       brief='عمارة سكنية', note='', locked_rooms=(), created_at='2026-12-02T00:00:00Z')
        elements = E.collect(building, {lv['index']: project(rev, lv['index']) for lv in building['levels']})
        self.assertEqual(elements['counts']['columns'], 14)
        self.assertEqual([len(lv['columns']) for lv in elements['levels']], [14, 0, 0])
        messages = [l['message'] for l in elements['losses']]
        self.assertFalse([m for m in messages if 'room objects other than stairs' in m or 'grid, columns,' in m], messages)
        self.assertTrue([m for m in messages if m.startswith('14 column(s) are exported as IfcColumn')])
        before = E.collect(V1, {lv['index']: project(Revision(id='r0', number=1, parent_id=None, model_json=canonical(V1),
                                                               requirements_json='[]', brief='عمارة سكنية', note='',
                                                               locked_rooms=(), created_at='x'), lv['index'])
                                for lv in V1['levels']})
        self.assertEqual(before['counts']['columns'], 0)


if __name__ == '__main__':
    unittest.main()
