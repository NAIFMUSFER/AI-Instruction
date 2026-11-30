"""The owner's coloured villa plan is read into a saved version (live 2026-11-30).

The owner uploaded a one-storey villa plan of the kind most Saudi owners have: a
coloured drawing with furniture, trees, two parking bays, Arabic labels and the
sizes written in each room (owner-villa-plan.jpg, plot 30.10 × 28.48 m). Both
reads (jobs dc90f06e and b8c7ee18, one at the written scale, one with «عرض
المجلس = 7.6 م») failed PLAN_SOURCE_GEOMETRY_INCOMPLETE: «لم تُحفظ نسخة جديدة».
The model's reading is never stored, so the reading here is rebuilt from the
image: each room's box as measured on the picture (the QA hand read, metres from
the plot's north-west corner) and the size written in it. A vision read that
follows its instructions gives each room its written size at the place it sees
it; one that measures the picture gives the picture's boxes. Both kinds broke
the old read: the review admits no overlap at all, and a shared wall read twice,
an L-shaped room around its bathroom, or the garden drawn as a room all overlap.

No provider is called: the vision reply is the reading below, through the real
read admission (acs_plan_sources._read_floor) and the real save.
"""
import base64
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))
from PIL import Image

import acs_plan_read_repair as REPAIR
import acs_plan_sources as SRC
import acs_workspace_service as S
from acs_plan_review import PlanError, _geometry
from acs_plan_store import SQLitePlanStore
from acs_plan_store_port import SQLitePlanStoreAdapter
from acs_provider_budget import consume
from test_connected_workspace import ACTOR, PROJECT, Runner

SOURCE = '44444444-4444-4444-8444-444444444444'
JOB = '55555555-5555-4555-8555-555555555555'
SITE = (30.10, 28.48)
# name, role, written size (w along x, d along z) or None, box on the picture:
# x0, x1, z0, z1 in metres from the plot's north-west corner (QA hand read of
# owner-villa-plan.jpg, interior faces; journey-owner-plan/analysis/owner_ref.py).
PLAN = [
    ('مطبخ', 'kitchen', (5.75, 5.50), 0.53, 6.37, 2.31, 7.12),
    ('غرفة نوم 1', 'bedroom', (4.00, 5.50), 6.55, 10.71, 2.31, 7.12),
    ('حمام 1', 'bathroom', (1.50, 3.00), 10.84, 12.29, 4.21, 7.12),
    ('حمام 2', 'bathroom', (1.50, 3.00), 12.55, 14.00, 4.21, 7.12),
    ('غرفة نوم 2', 'bedroom', (4.00, 5.50), 14.39, 18.47, 2.31, 7.12),
    ('حمام الماستر', 'bathroom', (2.50, 3.00), 18.65, 20.97, 4.21, 7.12),
    ('غرفة نوم ماستر', 'bedroom', (4.12, 7.50), 21.29, 25.44, 2.31, 9.02),
    ('ملابس', 'closet', None, 25.31, 27.68, 6.23, 9.02),
    ('درج', 'stairs', None, 25.57, 27.68, 2.18, 6.23),
    ('ممر النوم', 'corridor', None, 4.79, 18.47, 7.25, 9.02),
    ('مستودع', 'storage', None, 0.53, 4.66, 7.50, 9.27),
    ('غسيل', 'laundry', None, 3.08, 6.37, 9.53, 11.17),
    ('حمام الخادمة', 'bathroom', None, 3.08, 4.66, 11.43, 12.82),
    ('غرفة خادمة', 'maid_room', None, 3.08, 6.24, 11.43, 14.85),   # an L around its bathroom
    ('صالة', 'living', (6.00, 7.20), 6.63, 14.52, 9.27, 16.12),     # the box takes in the hall beside it
    ('درج رئيسي', 'stairs', None, 3.08, 6.63, 15.10, 17.64),
    ('حمام ضيوف', 'bathroom', None, 3.47, 5.58, 18.14, 19.66),
    ('مغاسل', 'washroom', (2.60, 1.60), 5.71, 8.87, 18.14, 19.66),
    ('طعام', 'dining', (6.80, 4.00), 9.05, 15.58, 16.37, 20.17),
    ('مجلس', 'majlis', (7.60, 5.50), 1.76, 9.00, 19.92, 24.86),
    ('مدخل', 'entrance', None, 9.13, 11.23, 20.42, 23.97),
    ('مغاسل 2', 'washroom', None, 11.23, 13.21, 20.55, 22.96),
    ('حمام 3', 'bathroom', (1.70, 2.50), 13.34, 15.31, 20.55, 22.96),
    ('الحديقة', 'garden', None, 15.84, 27.94, 9.27, 23.46),
    ('موقف سيارتين', 'parking', None, 21.50, 27.68, 23.59, 28.40),
]
OUTSIDE = {'الحديقة', 'موقف سيارتين'}


def reading(kind='written'):
    """The vision reply. ``written``: each room at the size written in it, placed
    where the picture shows it; ``picture``: the boxes measured on the picture."""
    rooms = []
    for k, (name, role, written, x0, x1, z0, z1) in enumerate(PLAN):
        w, d = (written if kind == 'written' and written else (x1 - x0, z1 - z0))
        room = {'id': 'r%02d' % k, 'name': name, 'role': role,
                'rect': [round(x0, 2), round(z0, 2), round(w, 2), round(d, 2)], 'doors': [], 'windows': []}
        if written:
            room['dims'] = list(written)
        rooms.append(room)
    rooms[0]['doors'] = [{'edge': 'S', 'offset': 4.5, 'width': 0.9}]        # the kitchen's door to the hall
    return {'site': {'w': SITE[0], 'd': SITE[1]}, 'floor_height': 3.5, 'wall_h': 3.2, 'wall_t': 0.2,
            'levels': [{'index': 0, 'template': 'ground'}], 'floors': {'ground': {'rooms': rooms}},
            'meta': {'added': []}}


def picture():
    out = io.BytesIO()
    Image.new('RGB', (64, 64), 'white').save(out, format='PNG')
    return out.getvalue()


REQUIREMENTS = [
    {'id': 'brief-0', 'metric': 'site_width_m', 'source': 'requested', 'evidence': 'عرض الموقع (م): 30.1',
     'expected': 30.1, 'confirmed': True},
    {'id': 'brief-1', 'metric': 'site_depth_m', 'source': 'requested', 'evidence': 'عمق الموقع (م): 28.48',
     'expected': 28.48, 'confirmed': True},
    {'id': 'brief-2', 'metric': 'level_count', 'source': 'requested', 'evidence': 'عدد الأدوار: 1',
     'expected': 1, 'confirmed': True},
]
BRIEF = 'فيلا دور واحد على أرض ٣٠٫١٠ × ٢٨٫٤٨ م؛ حافظ على التوزيع كما هو مرسوم وبنفس المقاسات المكتوبة.'


def read(reply, limit=2):
    import acs_understand as U
    sent = []

    def provider(*args, **kwargs):
        consume()
        sent.append(kwargs)
        return json.dumps(reply, ensure_ascii=False)
    with patch.object(U, 'call_llm', side_effect=provider):
        result = SRC.candidate(BRIEF, REQUIREMENTS, 'A', limit, {
            'image': base64.b64encode(picture()).decode(), 'media_type': 'image/png', 'mode': 'preserve',
            'scale': {'kind': 'written'}, 'north': 'up'})
    return result, sent


def rooms_of(building):
    return {r['name']: r for r in building['floors']['ground']['rooms']}


class WhyTheReadFailed(unittest.TestCase):
    def test_the_old_admission_refused_both_kinds_of_reading(self):
        """The cause, kept as evidence: read as before (read_rooms, then the review's
        geometry), each kind of reading of this plan has overlaps the review refuses."""
        for kind, expected in (('written', 11), ('picture', 2)):
            with self.subTest(kind=kind):
                old = SRC.read_rooms(reading(kind), ids=False)
                issues = _geometry(old)[0]
                self.assertEqual({i['code'] for i in issues}, {'ROOM_OVERLAP'})
                self.assertEqual(len(issues), expected)
                pairs = {frozenset(i['path'][1:]) for i in issues}
                # An L-shaped maid's room around its bathroom: a box around a room, in both.
                self.assertIn(frozenset({'r12', 'r13'}), pairs)
                if kind == 'written':
                    # Shared walls read twice (the kitchen and the hall below it), and the garden
                    # read as a room over the dining room: none of them a design fault.
                    self.assertIn(frozenset({'r00', 'r09'}), pairs)
                    self.assertIn(frozenset({'r18', 'r23'}), pairs)


class TheOwnersPlanIsRead(unittest.TestCase):
    def test_a_reading_at_the_written_sizes_is_saved_in_one_read_with_those_sizes(self):
        result, sent = read(reading('written'))
        self.assertEqual((len(sent), result['provider_calls']), (1, 1), 'no paid re-read was needed')
        building = result['building']
        self.assertEqual(_geometry(building)[0], [])
        rooms = rooms_of(building)
        self.assertEqual(set(rooms), {p[0] for p in PLAN} - OUTSIDE, 'every room of the plan is kept')
        for name, _, written, *_ in PLAN:
            if written:
                r = rooms[name]['rect']
                self.assertLessEqual(abs(r[2] - written[0]), 0.05, (name, r, written))
                self.assertLessEqual(abs(r[3] - written[1]), 0.05, (name, r, written))
        # No room left its place on the drawing by more than the stated limit.
        for name, _, written, x0, x1, z0, z1 in PLAN:
            if name in rooms and name != 'غرفة خادمة':
                r = rooms[name]['rect']
                self.assertLessEqual(abs(r[0] - x0), REPAIR.SHIFT_MAX, name)
                self.assertLessEqual(abs(r[1] - z0), REPAIR.SHIFT_MAX, name)
        # The garden and the parking are the site's, not rooms.
        garden = {g['name']: g for g in building['site']['garden']}
        self.assertEqual(garden['الحديقة']['kind'], 'garden')
        self.assertEqual(garden['موقف سيارتين']['kind'], 'parking')
        self.assertEqual(garden['موقف سيارتين']['rect'], [21.5, 23.59, 6.18, 4.81])
        import acs_site_features as SITE_FEATURES
        self.assertEqual(sorted(f['kind'] for f in SITE_FEATURES.site_plan(building['site'])), ['green', 'paving'])
        # The L-shaped maid's room keeps its largest rectangle beside its bathroom, said.
        maid, bath = rooms['غرفة خادمة']['rect'], rooms['حمام الخادمة']['rect']
        self.assertGreaterEqual(round(maid[1], 3), round(bath[1] + bath[3], 3))
        notes = building['meta']['assumptions']
        self.assertTrue(all(n.startswith('الدور الأرضي: ') for n in notes if 'محرر الغرف' in n or 'جدار' in n))
        said = ' '.join(notes)
        for words in ('«الحديقة» (مسطح أخضر)', '«موقف سيارتين» (مواقف)', 'جدارًا واحدًا', 'الأبعاد المكتوبة',
                      '«غرفة خادمة» تداخلت قراءتها مع «حمام الخادمة»', 'محرر الغرف'):
            self.assertIn(words, said)
        self.assertNotIn('مسودة تحتاج تصحيحك', said, 'nothing was left that needed a draft')
        # The kitchen's door stayed on the kitchen's own wall where it was drawn.
        door = rooms['مطبخ']['doors'][0]
        self.assertEqual(door['edge'], 'S')
        kitchen = rooms['مطبخ']['rect']
        self.assertAlmostEqual(kitchen[0] + door['offset'], 0.53 + 4.5, delta=0.01)

    def test_a_reading_of_the_picture_boxes_is_saved_with_the_written_sizes_that_fit(self):
        result, sent = read(reading('picture'))
        self.assertEqual(len(sent), 1)
        building = result['building']
        self.assertEqual(_geometry(building)[0], [])
        rooms = rooms_of(building)
        self.assertEqual(set(rooms), {p[0] for p in PLAN} - OUTSIDE)
        said = ' '.join(building['meta']['assumptions'])
        # A written size the drawn box cannot take without moving walls past the
        # limit or into a neighbour is not forced: the read is kept and named.
        kept = {'صالة', 'طعام', 'مجلس'}
        self.assertIn('لم نأخذ المقاس المكتوب', said)
        for name in kept:
            self.assertIn('«%s» (المكتوب' % name, said)
        for name, _, written, *_ in PLAN:
            if written and name not in kept:
                r = rooms[name]['rect']
                self.assertLessEqual(abs(r[2] - written[0]), 0.05, (name, r, written))
                self.assertLessEqual(abs(r[3] - written[1]), 0.05, (name, r, written))

    def test_the_read_is_saved_as_a_version_the_owner_reviews(self):
        """Through the real save: a draft version, not «لم تُحفظ نسخة جديدة»."""
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        db = SQLitePlanStore(Path(temp.name) / 'plans.sqlite3')
        db.create_project(PROJECT, owner_id=ACTOR)
        store = SQLitePlanStoreAdapter(db)
        result, _ = read(reading('written'))
        row = {'id': SOURCE, 'project_id': PROJECT, 'created_by': ACTOR, 'name': 'owner-villa-plan.jpg',
               'media_type': 'image/png', 'byte_size': 10, 'sha256': 'a' * 64, 'page': 1, 'page_count': 1,
               'preview_sha256': 'b' * 64, 'preview_media_type': 'image/png'}
        command = {'action': 'generate', 'job_id': JOB, 'brief': BRIEF, 'requirements': REQUIREMENTS,
                   'expected_head': None, 'option': 'A', 'confirmed': True, 'max_provider_calls': 2,
                   'source_id': SOURCE, 'source_mode': 'preserve',
                   'source_read': {'scale': {'kind': 'written'}, 'north': 'up'}}
        with patch.object(SRC, 'read_source', return_value=(row, picture())):
            rid = S.generate_and_save(store, PROJECT, ACTOR, command, runner=Runner(result['building']))
        saved = S.workspace(store, PROJECT, ACTOR).get(rid).model
        self.assertEqual(set(rooms_of(saved)), {p[0] for p in PLAN} - OUTSIDE)
        self.assertEqual({g['name'] for g in saved['site']['garden']}, OUTSIDE)
        view = S.view(store, PROJECT, ACTOR)
        self.assertEqual(view['head'], rid)
        self.assertFalse([f for f in view['review_findings'] if f.get('code') in ('ROOM_OVERLAP', 'OUTSIDE_SITE')])
        self.assertTrue(any('جدارًا واحدًا' in a for a in saved['meta']['assumptions']))


class OnlyWhatCannotBeMadeConsistentFails(unittest.TestCase):
    def test_a_reading_still_inconsistent_after_its_re_read_is_kept_as_a_draft(self):
        # Two solid rooms read over each other (no shared wall explains it): the
        # re-read is spent, then the best reading is kept, cut and named.
        bad = reading('written')
        rooms = bad['floors']['ground']['rooms']
        rooms[19]['rect'] = [3.0, 17.5, 7.6, 5.5]           # the majlis read 2.4 m into the dining room
        rooms[19].pop('dims')
        result, sent = read(bad)
        self.assertEqual(len(sent), 2, 'the re-read is tried once')
        building = result['building']
        self.assertEqual(_geometry(building)[0], [])
        said = ' '.join(building['meta']['assumptions'])
        self.assertIn('مسودة تحتاج تصحيحك', said)
        self.assertIn('محرر الغرف', said)
        self.assertEqual(set(rooms_of(building)), {p[0] for p in PLAN} - OUTSIDE, 'no room is dropped')

    def test_the_same_room_read_twice_still_fails_honestly(self):
        bad = reading('written')
        rooms = bad['floors']['ground']['rooms']
        rooms.append(dict(copy.deepcopy(rooms[1]), id='dup'))
        with self.assertRaises(PlanError) as caught:
            read(bad)
        self.assertEqual(caught.exception.code, 'PLAN_SOURCE_GEOMETRY_INCOMPLETE')


class SiteItems(unittest.TestCase):
    def test_what_is_outside_the_building_and_what_is_not(self):
        def kind(**room):
            return REPAIR._outdoor_kind(room)
        self.assertEqual(kind(name='الحديقة', role='garden'), 'garden')
        self.assertEqual(kind(name='أشجار', role=''), 'garden')
        self.assertEqual(kind(name='موقف سيارتين', role='parking'), 'parking')
        self.assertEqual(kind(name='ممشى خارجي', role='walkway'), 'path')
        self.assertEqual(kind(name='ارتداد ٢ م', role='setback'), 'setback')
        self.assertIsNone(kind(name='غرفة نوم مطلة على الحديقة', role='bedroom'), 'a room named after its view')
        self.assertIsNone(kind(name='فناء داخلي', role='courtyard'), 'an inner courtyard stays a room')
        self.assertIsNone(kind(name='ممر', role='corridor'), 'a corridor is a room')
        self.assertIsNone(kind(name='مجلس', role='majlis'))

    def test_the_prompt_asks_for_site_items_and_written_sizes(self):
        self.assertIn('site.garden', SRC.READ_SYSTEM)
        self.assertIn('dims=[العرض,العمق]', SRC.READ_SYSTEM)
        self.assertIn('ولا تُخرج في rooms', SRC.READ_SYSTEM)

    def test_a_reading_the_review_admits_is_kept_exactly_as_read(self):
        clean = {'site': {'w': 20, 'd': 20}, 'floor_height': 3.2, 'wall_h': 3, 'wall_t': 0.2,
                 'levels': [{'index': 0, 'template': 'ground'}], 'floors': {'ground': {'rooms': [
                     {'id': 'a', 'name': 'صالة', 'role': 'living', 'rect': [0, 0, 5, 5]},
                     {'id': 'b', 'name': 'غرفة', 'role': 'bedroom', 'rect': [5.2, 0, 4, 5]}]}}}
        before = copy.deepcopy(clean)
        REPAIR.consistent(clean, 0)
        self.assertEqual(clean, before, 'a 0.2 m gap the review admits is not closed')


if __name__ == '__main__':
    unittest.main()
