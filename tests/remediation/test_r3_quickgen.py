"""Launch test round 3, the quick generation's server side (offline, nothing paid).

L3-1  Live job 32b72080: «… ثلاثة أدوار، شقتان في كل دور، … مواقف في القبو» with «مكان المواقف»
      «في قبو أو حل لاحق» was refused the confirmed programme's manifest by the word «قبو»
      and went to the outline stage. Its outline grouped the 60 zones in eight groups, so the
      run needed one outline call, eight chunk calls and the openings: it stopped at 8 of 8
      calls with 58 of 60 zones placed. A basement that holds the parking alone is the plot
      block's answer; the programme keeps its manifest, which 12 calls finish.
L3-6  On another device the page showed the brief with its form lines and every confirmed
      value empty: the failed attempt's rows and plot block travel with its brief.
"""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import acs_plan_chunks as PC  # noqa: E402
import acs_plot_rules as P  # noqa: E402
import acs_residential_generation as G  # noqa: E402
import acs_understand as U  # noqa: E402
import acs_workspace_http as H  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402
from acs_residential_manifest import manifest  # noqa: E402
from test_workspace_job_lifecycle import ACTOR, PROJECT, Allow, JobsTable, authorize, call  # noqa: E402

JOB = '32b72080-fe74-4717-aa6b-a01b7554a308'
OWNER = ('عمارة سكنية في الرياض على أرض 20 × 25 م، الشارع جنوب، ثلاثة أدوار، شقتان في كل دور، '
         'كل شقة 3 غرف نوم و3 دورات مياه وصالة 5 × 4 ومطبخ 3.5 × 3، مواقف في القبو')
# The brief the live job was sent: the owner's sentence and the lines the page adds.
BRIEF = (OWNER + '\n\nنوع المشروع: سكني / عمارة / فيلا\nإجمالي الشقق: 6\nعدد الشقق في كل دور: 2\n'
         'إجمالي غرف النوم: 18\nغرف النوم في كل شقة: 3\nإجمالي الصالات: 6\nالصالات في كل شقة: 1\n'
         'إجمالي المطابخ: 6\nالمطابخ في كل شقة: 1\nإجمالي دورات المياه: 18\nدورات المياه في كل شقة: 3\n'
         'إجمالي المجالس: 0\nالمجالس في كل شقة: 0\n'
         'الخيار المختار: صالة أوسع؛ لكل شقة 3 غرف نوم وصالة ومطبخ و3 دورات مياه و0 مجلس مستقل.\n'
         'توزيع الشقق من الأرضي إلى الأعلى: 2، 2، 2.\nالمدينة: الرياض؛ جهة الشارع: جنوب.')
BASEMENT = {'parking': {'placement': 'none'}, 'streets': ['S'], 'setbacks_m': {}, 'landing_entries': False}


def row(rid, metric, expected, role=None, source='inferred', source_id='brief:selected-option'):
    out = {'id': rid, 'metric': metric, 'expected': expected, 'source': source, 'source_id': source_id,
           'confirmed': True}
    if role:
        out['role'] = role
    return out


def rows():
    """The live job's rows (plot, storeys, card A's flats and rooms), without its two size rows."""
    out = [row('brief-0', 'site_width_m', 20, source_id='brief:text'),
           row('brief-1', 'site_depth_m', 25, source_id='brief:text'),
           row('brief-2', 'level_count', 3, source='requested', source_id='brief:text'),
           row('option-A-unit_count-all', 'unit_count', 6), row('option-A-unit_count_per_level-all', 'unit_count_per_level', 2)]
    for role, n in (('bedroom', 3), ('living', 1), ('kitchen', 1), ('bathroom', 3), ('majlis', 0)):
        out += [row('option-A-room_count-' + role, 'room_count', n * 6, role),
                row('option-A-room_count_per_unit-' + role, 'room_count_per_unit', n, role)]
    return out


def command(brief=BRIEF, plot=BASEMENT, calls=12):
    return {'action': 'generate', 'job_id': '77777777-7777-4777-8777-777777777777', 'brief': brief,
            'requirements': rows(), 'expected_head': None, 'option': 'A', 'confirmed': True,
            'max_provider_calls': calls, 'plot': plot}


def planned(brief=BRIEF, plot=BASEMENT):
    """The manifest generate_plan_candidate would plan from, or None (the outline stage)."""
    sent = command(brief, plot)
    requirements = S.stated_size_rows(sent)
    return manifest(brief, requirements, P.resolve(plot, brief, requirements, 'A'))


class BasementParking(unittest.TestCase):
    def test_parking_in_the_basement_keeps_the_confirmed_programme_manifest(self):
        plan = planned()
        self.assertIsNotNone(plan, '«مواقف في القبو» with «في قبو» is the plot block\'s answer')
        self.assertEqual(plan['kind'], 'outline')
        self.assertEqual([level['template'] for level in plan['envelope']['levels']],
                         ['residential_2_ground', 'residential_2', 'residential_2'])
        self.assertEqual(plan['zones'], planned(BRIEF.replace('، مواقف في القبو', ''))['zones'],
                         'the same building as the brief without the basement')

    def test_twelve_calls_finish_it_with_room_for_the_repairs(self):
        """The calls the run needs at least: no outline call (the manifest is the outline), one
        call per chunk and one openings call per room group of each storey plan; then up to two
        layout repairs and one corrective openings call per group."""
        plan = planned()
        pending, chunks = plan['pending'], 0
        while pending:
            _, pending = PC.next_chunk(pending, chunks)
            chunks += 1
        per_template = {}
        for zone in plan['zones']:
            per_template.setdefault(zone['template'], []).append(zone)
        openings = sum(len(G.detail_groups(zones)) for zones in per_template.values())
        self.assertEqual((chunks, openings), (2, 2))
        self.assertLessEqual(chunks + openings + 2 + openings, H.MAX_PROVIDER_CALLS)

    def test_the_run_starts_with_the_storey_plans_not_the_outline(self):
        asked = []

        def provider(text, **kw):
            asked.append(kw.get('stage'))
            raise RuntimeError('stop at the first call')

        class InProcess:
            def run(self, target, kwargs, **controls):
                with patch.object(U, 'call_llm', side_effect=provider):
                    return S.generate_plan_candidate(**kwargs)
        with tempfile.TemporaryDirectory() as tmp:
            db = SQLitePlanStore(Path(tmp) / 'plans.sqlite3')
            db.create_project(PROJECT, owner_id=ACTOR)
            with self.assertRaises(RuntimeError):
                S.generate_and_save(SQLitePlanStoreAdapter(db), PROJECT, ACTOR, command(), runner=InProcess())
        self.assertEqual(asked, ['plan_chunk'])

    def test_any_other_basement_still_takes_the_full_outline(self):
        self.assertIsNone(planned(BRIEF.replace('مواقف في القبو', 'قبو للمخازن')), 'a basement with rooms')
        self.assertIsNone(planned(BRIEF.replace('مواقف في القبو', 'مواقف في القبو ومخزن في القبو')))
        front = dict(BASEMENT, parking={'placement': 'front_setback', 'count': 4})
        self.assertIsNotNone(planned(BRIEF.replace('، مواقف في القبو', ''), front))
        self.assertIsNone(planned(plot=front), 'the plot block puts the parking elsewhere: the brief needs reading')
        for words in ('مواقف السيارات بالقبو', 'قبو للمواقف', 'basement parking'):
            self.assertIsNotNone(planned(BRIEF.replace('مواقف في القبو', words)), words)


class FailedAttemptValues(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.table = JobsTable()
        self.middleware = H.WorkspaceMiddleware(None)
        for p in (patch.object(H.AUTH, 'authorize_asgi', authorize),
                  patch.object(H.SESSION, 'authenticated_supabase_plan_store', lambda scope: self.table),
                  patch.object(H.SERVICE, 'view', lambda *a: {'ok': True, 'head': None, 'history': []}),
                  patch.object(H.RL, 'default_limiter', lambda: Allow())):
            p.start()
            self.addCleanup(p.stop)
        self.table.rows[JOB] = {
            'id': JOB, 'project_id': PROJECT, 'created_by': ACTOR, 'state': 'FAILED',
            'error_code': 'ACS_PROVIDER_BUDGET_EXHAUSTED', 'expected_head': None,
            'created_at': '2026-12-06T09:28:22+00:00', 'finished_at': '2026-12-06T09:31:00+00:00', 'provider_calls': 8,
            'checkpoint': None, 'resume_command': dict(command(calls=8), job_id=JOB)}

    async def test_the_failed_attempt_brings_back_its_confirmed_values(self):
        status, body = await call(self.middleware, {'action': 'state'})
        self.assertEqual(status, 200, body)
        failed = body['last_failed_job']
        self.assertEqual(failed['brief'], BRIEF)
        self.assertEqual(failed['requirements'], rows(), 'the rows the owner confirmed')
        self.assertEqual(failed['plot'], BASEMENT, 'the street and «في قبو» he chose')

    async def test_values_selected_as_text_are_read_and_a_listing_without_them_has_none(self):
        listed = {'id': JOB, 'state': 'FAILED', 'error_code': 'X', 'expected_head': None, 'action': 'generate',
                  'brief': BRIEF, 'requirements': json.dumps(rows(), ensure_ascii=False),
                  'plot': json.dumps(BASEMENT)}

        class Store:
            def __init__(self, answer):
                self.answer = answer

            def _request(self, method, path, payload=None, **kwargs):
                self.path = path
                return [self.answer]
        store = Store(listed)
        failed = H._last_failed_job(store, PROJECT, ACTOR, None)
        self.assertIn('requirements:resume_command->>requirements', store.path)
        self.assertIn('plot:resume_command->>plot', store.path)
        self.assertEqual((failed['requirements'], failed['plot']), (rows(), BASEMENT))
        bare = dict(listed, requirements=None, plot='not json')
        self.assertEqual((H._last_failed_job(Store(bare), PROJECT, ACTOR, None)['requirements'],
                          H._last_failed_job(Store(bare), PROJECT, ACTOR, None)['plot']), (None, None))


if __name__ == '__main__':
    unittest.main()
