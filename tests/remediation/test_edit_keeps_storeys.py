"""A written edit that adds or removes a storey leaves every other storey where it stood.

Audit of 25 December 2026: a villa over a basement was asked for one more storey. The saved
version had its basement above the ground: the count of the storeys refused a number below
zero and gave the basement the next free one. A removed storey left the ones above it in the
air. The storeys are counted again in one place now (acs_edit_changes.restack), whichever
way the reply was written, and a storey below the ground keeps its number everywhere.

Offline: a stand-in for the provider, temporary stores, no network.
Run: PYTHONPATH=.:tests/remediation python3 tests/remediation/test_edit_keeps_storeys.py
"""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))
import acs_edit_changes as C  # noqa: E402
import acs_plan_chunks as PC  # noqa: E402
import acs_understand as U  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter  # noqa: E402
from test_chat_edit_launch import ACTOR, JOB, PROJECT  # noqa: E402

NOTE = [{'text': 'عدّل عدد أدوار الفيلا'}]


def room(rid, role, rect, *doors, name, windows=(), **more):
    put = lambda items, kind: [{'id': '%s_%s%d' % (rid, kind, i), 'edge': e, 'offset': o, 'width': w, 'height': h, **k}
                               for i, (e, o, w, h, k) in enumerate(items)]
    return dict({'id': rid, 'role': role, 'name': name, 'rect': list(rect), 'walls': 'all', 'points': [],
                 'doors': put([(e, o, 1.0, 2.1, {'material': 'wood'}) for e, o in doors], 'd'),
                 'windows': put([(e, o, 1.4, 1.4, {'sill': .9}) for e, o in windows], 'w')}, **more)


def upstairs(tag):
    return [room(tag + '_land', 'corridor', [5, 0, 3, 4], ('W', 2), ('E', 2), ('S', 1.5), name='الموزع', windows=[('N', 1.5)]),
            room(tag + '_bed1', 'bedroom', [0, 0, 5, 9.5], ('E', 2), name='غرفة النوم', windows=[('W', 4)]),
            room(tag + '_bed2', 'bedroom', [8, 0, 4, 5.5], ('W', 2), ('S', 2), name='غرفة الأطفال', windows=[('E', 2)]),
            room(tag + '_bath', 'bathroom', [8, 5.5, 4, 4], ('N', 2), name='الحمام', windows=[('E', 2)]),
            room(tag + '_stair', 'stairs', [5, 4, 3, 5.5], ('N', 1.5), name='الدرج', core_id='s1')]


def villa(storeys=2, basement=True, heights=True):
    """A villa of ``storeys`` storeys, over a basement hall for its stores."""
    ground = [room('hall', 'entrance', [5, 0, 3, 4], ('N', 1.5), ('W', 2), ('E', 2), ('S', 1.5), name='المدخل'),
              room('living', 'living', [0, 0, 5, 9.5], ('E', 2), name='الصالة', windows=[('W', 4)]),
              room('kitchen', 'kitchen', [8, 0, 4, 5.5], ('W', 2), ('S', 2), name='المطبخ', windows=[('E', 2)]),
              room('wc', 'bathroom', [8, 5.5, 4, 4], ('N', 2), name='الحمام', windows=[('E', 2)]),
              room('stair_g', 'stairs', [5, 4, 3, 5.5], ('N', 1.5), name='الدرج', core_id='s1')]
    below = [room('store', 'storage', [0, 0, 5, 9.5], ('E', 4.7), name='مستودع القبو'),
             room('stair_b', 'stairs', [5, 4, 3, 5.5], ('W', .7), name='الدرج', core_id='s1')]
    listed = ([(-1, 'below', 'القبو', below)] if basement else []) + [(0, 'ground', 'الدور الأرضي', ground)]
    names = ('الدور الأول', 'الدور الثاني', 'الدور الثالث')
    listed += [(n, 'up%d' % n, names[n - 1], upstairs('u%d' % n)) for n in range(1, storeys)]
    levels = [dict({'id': 'L%d' % n, 'index': n, 'template': t, 'name': name}, **({'elevation': round(3.2 * n, 2)} if heights else {}))
              for n, t, name, _ in listed]
    return {'meta': {'type': 'villa', 'assumptions': []}, 'site': {'w': 20, 'd': 22, 'streets': ['N']},
            'floor_height': 3.2, 'wall_h': 3.0, 'wall_t': 0.2, 'levels': levels,
            'floors': {t: {'rooms': rooms} for _, t, _, rooms in listed}}


def edited(plan, reply):
    """``plan`` after the written edit the provider answers with ``reply`` (changes, or a function of the whole plan)."""
    from test_chat_edit_launch import provider
    answer = provider(reply) if callable(reply) else lambda *a, **k: json.dumps(reply, ensure_ascii=False)
    with patch.object(U, 'call_llm', side_effect=answer):
        return U.apply_notes(plan, NOTE)


def stack(plan):
    return [(lv['id'], lv['index'], lv.get('elevation')) for lv in sorted(plan['levels'], key=lambda lv: lv['index'])]


def another(n, template='up1', **more):
    """A new storey drawn like ``template``: its rooms, and the level that uses them."""
    rooms = copy.deepcopy(next(f['rooms'] for t, f in villa()['floors'].items() if t == template))
    for r in rooms:
        r['id'] = 'new_' + r['id']
        for op in r['doors'] + r['windows']:
            op['id'] = 'new_' + op['id']
    return {'edit': {'levels': [dict({'id': 'LN', 'index': n, 'template': 'new', 'name': 'الدور الجديد'}, **more)],
                     'floors': {'new': {'rooms': rooms}}}}


class Counted(unittest.TestCase):
    """The numbers alone (acs_plan_chunks.normalise_levels): a storey under the ground is one."""

    def test_a_number_below_zero_is_a_basement_and_is_kept(self):
        levels = villa(3)['levels']
        out, issues = PC.normalise_levels(copy.deepcopy(levels))
        self.assertEqual([(lv['id'], lv['index']) for lv in out], [(lv['id'], lv['index']) for lv in levels])
        self.assertEqual(issues, [])

    def test_storeys_told_by_their_height_alone_put_the_basement_below(self):
        levels = [{k: v for k, v in lv.items() if k != 'index'} for lv in reversed(villa(2)['levels'])]
        out, _ = PC.normalise_levels(levels)
        self.assertEqual([(lv['id'], lv['index']) for lv in out], [('L-1', -1), ('L0', 0), ('L1', 1)])


class Restack(unittest.TestCase):
    def test_a_storey_added_on_top_leaves_the_basement_below(self):
        out = edited(villa(2), another(2, elevation=6.4))
        self.assertEqual(stack(out), [('L-1', -1, -3.2), ('L0', 0, 0), ('L1', 1, 3.2), ('LN', 2, 6.4)])
        self.assertEqual(out['floors']['below'], U.validate(villa(2))['floors']['below'])

    def test_a_storey_put_between_two_lifts_the_ones_above(self):
        for told in ({'elevation': 3.2}, {}):
            out = edited(villa(3), another(1, **told))
            self.assertEqual(stack(out), [('L-1', -1, -3.2), ('L0', 0, 0), ('LN', 1, 3.2), ('L1', 2, 6.4), ('L2', 3, 9.6)], told)

    def test_a_storey_removed_brings_down_the_ones_above(self):
        out = edited(villa(4), {'removed': [{'level': 'L1'}]})
        self.assertEqual(stack(out), [('L-1', -1, -3.2), ('L0', 0, 0), ('L2', 1, 3.2), ('L3', 2, 6.4)])
        self.assertNotIn('up1', out['floors'])

    def test_a_basement_added_or_removed_leaves_the_ground_storey_on_the_ground(self):
        out = edited(villa(2, basement=False), another(-1, 'below', elevation=-3.2))
        self.assertEqual(stack(out), [('LN', -1, -3.2), ('L0', 0, 0), ('L1', 1, 3.2)])
        out = edited(villa(2), {'removed': [{'level': 'L-1'}]})
        self.assertEqual(stack(out), [('L0', 0, 0), ('L1', 1, 3.2)])

    def test_a_basement_the_reply_numbers_zero_goes_under_the_ground(self):
        """2026-12-26: by its name alone, or by its height, it took the ground's number and lifted the
        villa 3.2 m; the edit then ended in an English error."""
        for n in (0, 1, 2, 3):
            for told in ({'name': 'القبو'}, {'kind': 'basement'}, {'name': 'بدروم', 'elevation': -3.2}):
                out = edited(villa(2, basement=False), another(n, 'below', **told))
                self.assertEqual(stack(out), [('LN', -1, -3.2), ('L0', 0, 0), ('L1', 1, 3.2)], (n, told))

    def test_a_second_basement_goes_under_the_first(self):
        for n in (-1, -2):
            out = edited(villa(2), another(n, 'below', elevation=-6.4))
            self.assertEqual(stack(out), [('LN', -2, -6.4), ('L-1', -1, -3.2), ('L0', 0, 0), ('L1', 1, 3.2)], n)

    def test_storeys_of_other_heights_keep_them(self):
        plan = villa(3)
        for lv, z in zip(plan['levels'], (-4, 0, 4.5, 7.7)):
            lv['elevation'] = z
        self.assertEqual(stack(edited(plan, {'removed': [{'level': 'L1'}]})), [('L-1', -1, -4), ('L0', 0, 0), ('L2', 1, 4.5)])
        self.assertEqual(stack(edited(plan, another(3, elevation=10.9)))[-2:], [('L2', 2, 7.7), ('LN', 3, 10.9)])

    def test_storeys_without_heights_are_counted_and_given_none(self):
        out = edited(villa(3, heights=False), {'removed': [{'level': 'L1'}]})
        self.assertEqual(stack(out), [('L-1', -1, None), ('L0', 0, None), ('L2', 1, None)])

    def test_a_reply_that_writes_the_whole_plan_is_counted_the_same(self):
        def without_the_first(building):
            building['levels'] = [lv for lv in building['levels'] if lv['id'] != 'L1']
            building['floors'].pop('up1')
        self.assertEqual(stack(edited(villa(3), without_the_first)), [('L-1', -1, -3.2), ('L0', 0, 0), ('L2', 1, 3.2)])

    def test_the_roof_stays_on_top(self):
        import acs_roof
        plan = acs_roof.with_default_roof(villa(2))[0]
        out = edited(plan, another(2, elevation=6.4))
        self.assertEqual([lv.get('kind') for lv in sorted(out['levels'], key=lambda lv: lv['index'])], [None] * 4 + ['roof'])
        self.assertEqual([lv['index'] for lv in out['levels']], sorted(lv['index'] for lv in out['levels']))

    def test_a_name_that_counts_its_storey_counts_it_anew(self):
        """«احذف الدور الأول» left a house of «الدور الأرضي» and «الدور الثاني» (26 Dec 2026)."""
        for names, left in ((("الدور الأول", "الدور الثاني"), "الدور الأول"), (("الأول", "الثاني"), "الأول"),
                            (("الطابق الأول", "الطابق الثاني (إداري)"), "الطابق الأول (إداري)"), (("دور أول", "دور ثاني"), "دور أول"),
                            (("دور 1", "دور 2"), "دور 1"), (("الدور ١", "الدور ٢ (إداري)"), "الدور ١ (إداري)"), (("الدور الأول", "الملحق العلوي"), "الملحق العلوي"),
                            (("الميزانين", "الدور الأول"), "الدور الأول")):
            for written in (False, True):
                with self.subTest(names=names, the_reply_counted_them_itself=written):
                    plan = villa(3)
                    for level in plan['levels']:
                        level['name'] = {1: names[0], 2: names[1]}.get(level['index'], level['name'])
                    reply = {'removed': [{'level': 'L1'}]}
                    if written:
                        reply['edit'] = {'levels': [{'id': 'L2', 'index': 1, 'elevation': 3.2}]}
                    self.assertEqual([(l['index'], l['name']) for l in edited(plan, reply)['levels']],
                                     [(-1, 'القبو'), (0, 'الدور الأرضي'), (1, left)])
        from acs_storey_names import recount
        self.assertEqual(recount([('الدور ١١', 11, 10), ('الدور ١٠', 10, 9), ('طابق ۲', 2, 3), ('الدور ٢١', 2, 1)]),
                         ['الدور ١٠', 'الدور ٩', 'طابق ۳', 'الدور ٢٠'])
        for names in (('الدور الجديد', 'الدور الثاني'), ('الميزانين', 'الدور الأول')):
            with self.subTest(added=names[0]):
                self.assertEqual([l['name'] for l in edited(villa(2), another(1, name=names[0]))['levels']], ['القبو', 'الدور الأرضي', *names])
        self.assertEqual(edited(villa(3), {'removed': [{'level': 'L1'}], 'edit': {'levels': [{'id': 'L2', 'name': 'جناح الضيوف'}]}})['levels'][-1]['name'], 'جناح الضيوف')
        # No number counts the ground floor: a short name stays as it was written.
        self.assertEqual(recount([('الدور الأول', 1, 0), ('الأول', 1, 0), ('الدور ١', 1, 0), ('الدور الثاني', 2, 1)]),
                         ['الدور الأرضي', 'الأول', 'الدور ١', 'الدور الأول'])

    def test_an_edit_that_leaves_the_storeys_changes_no_number(self):
        plan = villa(2)
        plan['levels'] = [lv for lv in plan['levels'] if lv['index'] != 0]     # numbers the owner's file came with
        plan['floors'].pop('ground')
        out = edited(plan, {'edit': {'levels': [{'id': 'L1', 'name': 'دور النوم'}]}})
        self.assertEqual(stack(out), [('L-1', -1, -3.2), ('L1', 1, 3.2)])
        self.assertIs(C.restack(plan, plan), plan)


class OnePlace(unittest.TestCase):
    def test_every_written_change_passes_the_one_count(self):
        """An edit and the correction of a new design apply a reply in one function, which counts the storeys."""
        root = HERE.parents[1]
        source = {p.name: p.read_text(encoding='utf-8') for p in root.glob('acs_*.py')}
        self.assertEqual([name for name, text in sorted(source.items()) if 'CHANGES.apply(' in text], ['acs_understand.py'])
        self.assertEqual([name for name, text in sorted(source.items()) if '.restack(' in text], ['acs_understand.py'])
        self.assertIn('U.edited(', source['acs_design_correct.py'])


class Saved(unittest.TestCase):
    """The whole path: the plan is saved, edited in writing, saved again and reviewed."""

    def journey(self, plan, reply):
        import acs_generation_job as JOBS
        from test_connected_workspace import Runner, command
        with tempfile.TemporaryDirectory() as directory:
            db = SQLitePlanStore(Path(directory) / 'plans.sqlite3')
            db.create_project(PROJECT, owner_id=ACTOR)
            store = SQLitePlanStoreAdapter(db)
            head = S.generate_and_save(store, PROJECT, ACTOR, command(), runner=Runner(plan))
            ws = S.workspace(store, PROJECT, ACTOR)
            self.assertTrue(ws.review(head)['can_approve'], ws.review(head)['issues'])
            with patch('acs_generation_job.default_runner', return_value=JOBS.JobRunner(executor='thread')), \
                    patch.object(U, 'call_llm', side_effect=lambda *a, **k: json.dumps(reply, ensure_ascii=False)):
                saved = S.chat_and_save(store, PROJECT, ACTOR, {
                    'action': 'chat_edit', 'job_id': JOB, 'expected_head': head, 'confirmed': True,
                    'max_provider_calls': 3, 'notes': NOTE})
            ws = S.workspace(store, PROJECT, ACTOR)
            return ws.get(saved).model, ws.review(saved)

    def test_three_edits_of_the_storeys_end_in_a_plan_that_can_be_approved(self):
        for name, plan, reply, storeys in (
                ('one more on top', villa(2), another(2, elevation=6.4), ['below', 'ground', 'up1', 'new']),
                ('the first one removed', villa(3), {'removed': [{'level': 'L1'}]}, ['below', 'ground', 'up2']),
                ('a basement added', villa(2, basement=False), another(-1, 'below', elevation=-3.2), ['new', 'ground', 'up1']),
                ('a basement numbered 0', villa(2, basement=False), another(0, 'below', name='القبو'), ['new', 'ground', 'up1'])):
            with self.subTest(name):
                model, review = self.journey(plan, reply)
                occupied = [lv for lv in sorted(model['levels'], key=lambda lv: lv['index']) if lv.get('kind') != 'roof']
                self.assertEqual([lv['template'] for lv in occupied], storeys)
                self.assertEqual([lv['index'] for lv in occupied], list(range(-1, 3))[:len(storeys)])
                self.assertEqual([round(lv['elevation'] / 3.2, 3) for lv in occupied], [lv['index'] for lv in occupied])
                self.assertTrue(review['can_approve'], [i.get('message') for i in review['issues']])


if __name__ == '__main__':
    unittest.main()
