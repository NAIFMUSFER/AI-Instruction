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
import acs_room_dimensions as RD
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


WALL = 0.2      # the read's wall_t


def reading(kind='written', clear=True):
    """The vision reply. ``written``: each room at the size written in it, placed
    where the picture shows it; ``picture``: the boxes measured on the picture.

    Owner decision 2026-12-01 (acs_room_dimensions): a size written on a plan is
    the room's clear size between the wall faces, and the read's rect is on the
    wall centrelines (READ_SYSTEM says so). A ``written`` read that follows that
    gives a room written 5.75 × 5.50 a 5.95 × 5.70 rect, half a wall outside the
    box it sees; before the decision this fixture gave it a 5.75 × 5.50 rect
    (``clear=False``: the live reads of 2026-11-30, kept as evidence)."""
    rooms = []
    for k, (name, role, written, x0, x1, z0, z1) in enumerate(PLAN):
        if kind == 'written' and written and not clear:
            w, d = written
        elif kind == 'written' and written:
            x0, z0, w, d = x0 - WALL / 2, z0 - WALL / 2, written[0] + WALL, written[1] + WALL
        else:
            w, d = x1 - x0, z1 - z0
        room = {'id': 'r%02d' % k, 'name': name, 'role': role,
                'rect': [round(x0, 2), round(z0, 2), round(w, 2), round(d, 2)], 'doors': [], 'windows': []}
        if written:
            room['dims'] = list(written)
        rooms.append(room)
    shift = WALL / 2 if kind == 'written' and clear else 0.0               # the rect starts half a wall earlier
    rooms[0]['doors'] = [{'edge': 'S', 'offset': 4.5 + shift, 'width': 0.9}]  # the kitchen's door to the hall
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
                old = SRC.read_rooms(reading(kind, clear=False), ids=False)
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
        clear = RD.clear_sizes(building)
        for name, _, written, *_ in PLAN:
            if written:
                w, d = clear[('ground', rooms[name]['id'])]
                self.assertLessEqual(abs(w - written[0]), 0.05, (name, (w, d), written))
                self.assertLessEqual(abs(d - written[1]), 0.05, (name, (w, d), written))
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
        # Since the owner's decision of 2026-12-01 a written size is clear, so a room needs
        # it plus one wall: the master suite and «حمام 3» cannot take that either inside
        # what is drawn around them (before, only the three below were listed).
        kept = {'صالة', 'طعام', 'مجلس', 'حمام الماستر', 'غرفة نوم ماستر', 'حمام 3'}
        self.assertIn('لم نأخذ المقاس المكتوب', said)
        for name in kept:
            self.assertIn('«%s» (المكتوب' % name, said)
        clear = RD.clear_sizes(building)
        for name, _, written, *_ in PLAN:
            if written and name not in kept:
                w, d = clear[('ground', rooms[name]['id'])]
                self.assertLessEqual(abs(w - written[0]), 0.05, (name, (w, d), written))
                self.assertLessEqual(abs(d - written[1]), 0.05, (name, (w, d), written))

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
                   'source_id': SOURCE, 'source_mode': 'preserve', 'building_type': 'villa',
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


def two_floor_site():
    return {'w': 20, 'd': 30, 'garden': [{'name': 'حديقة', 'kind': 'garden', 'rect': [1, 20, 8, 8]}],
            'features': [{'id': 'pool', 'name': 'مسبح', 'role': 'pool', 'rect': [11, 22, 6, 4], 'depth': 1.5},
                         {'id': 'gate1', 'name': 'بوابة', 'role': 'gate', 'edge': 'N', 'x': 10, 'width': 4}]}


def two_floor_read(level, site):
    rooms = [{'id': 'r%d_a' % level, 'name': 'صالة', 'role': 'living', 'rect': [2, 2, 8, 6], 'doors': [], 'windows': []},
             {'id': 'r%d_b' % level, 'name': 'غرفة نوم', 'role': 'bedroom', 'rect': [10, 2, 6, 6], 'doors': [], 'windows': []},
             {'id': 'r%d_s' % level, 'name': 'درج', 'role': 'stairs', 'rect': [2, 8, 3, 4], 'doors': [], 'windows': []}]
    if level == 0:   # a garden read as a room: moved to site.garden by the read repair
        rooms.append({'id': 'yard', 'name': 'حديقة خلفية', 'role': 'garden', 'rect': [10, 12, 8, 6],
                      'doors': [], 'windows': []})
    return {'site': site, 'floor_height': 3.2, 'wall_h': 3, 'wall_t': 0.2,
            'levels': [{'index': 0, 'template': 'ground'}], 'floors': {'ground': {'rooms': rooms}}, 'meta': {'added': []}}


class SiteItemsSurviveTheMergeAndTheFile(unittest.TestCase):
    """Review 2026-11-30 (#6): a plan read floor by floor rebuilt the site as {w, d}
    when its floors were merged, and a DXF read replaced it with the file's frame:
    the pool, gardens and gates the ground floor's read placed were lost silently."""

    def merged(self, floors):
        import acs_understand as U
        from acs_site_features import site_features
        replies = iter([two_floor_read(level, two_floor_site() if level == 0 else {'w': 18, 'd': 30})
                        for level in range(floors)])

        def provider(*args, **kwargs):
            consume()
            return json.dumps(next(replies), ensure_ascii=False)
        source = {'mode': 'preserve', 'scale': {'kind': 'written'}, 'north': 'up'}
        image = base64.b64encode(picture()).decode()
        if floors == 1:
            source.update(image=image, media_type='image/png')
        else:
            source['floors'] = [{'image': image, 'media_type': 'image/png', 'level': level} for level in range(floors)]
        requirements = [{'id': 'b0', 'metric': 'level_count', 'source': 'requested', 'evidence': 'عدد الأدوار: %d' % floors,
                         'expected': floors, 'confirmed': True}]
        with patch.object(U, 'call_llm', side_effect=provider):
            building = SRC.candidate('فيلا. عدد الأدوار: %d' % floors, requirements, 'A', 2 * floors, source)['building']
        return building, [(f['kind'], f['name']) for f in site_features(building['site'])]

    def test_a_two_floor_read_keeps_the_ground_floors_site(self):
        one, single = self.merged(1)
        two, merged = self.merged(2)
        self.assertEqual(len(single), 4)
        self.assertEqual(merged, single, 'every site item of the ground floor is kept')
        self.assertEqual((two['site']['w'], two['site']['d']), (20, 30), 'the largest plot of any floor')
        self.assertEqual(two['site']['features'][0]['depth'], 1.5, 'each item kept as read')
        self.assertFalse([a for a in two['meta'].get('assumptions', []) if 'تعذّر الإبقاء' in a])

    def test_an_upper_floors_site_items_join_once(self):
        ground = two_floor_read(0, two_floor_site())
        upper = two_floor_read(1, dict(two_floor_site(), garden=[{'name': 'حديقة', 'kind': 'garden', 'rect': [1, 20, 8, 8]},
                                                                  {'name': 'نافورة', 'kind': 'garden', 'rect': [12, 12, 2, 2]}]))
        site = SRC.merge_floors([(0, ground), (1, upper)])['site']
        self.assertEqual([g['name'] for g in site['garden']], ['حديقة', 'نافورة'], 'the same item read twice is kept once')
        self.assertEqual(SRC.site_item_count(site), 4)
        self.assertIsNot(site['garden'], ground['site']['garden'], 'a copy, not the read itself')

    def test_a_dxf_frame_sets_the_plot_size_only(self):
        from acs_site_features import site_features
        building = two_floor_read(0, two_floor_site())
        before = site_features(building['site'])
        cad = {'unit': 'm', 'frame': [22, 31], 'rooms': [{'name': 'صالة', 'rect': [2, 2, 8, 6]},
                                                         {'name': 'غرفة نوم', 'rect': [10, 2, 6, 6]},
                                                         {'name': 'درج', 'rect': [2, 8, 3, 4]}]}
        SRC.snap_to_file(building, cad)
        self.assertEqual((building['site']['w'], building['site']['d']), (22, 31))
        self.assertEqual(site_features(building['site']), before, 'the pool, garden and gate stay')

    def test_a_step_that_loses_a_site_item_says_so(self):
        building = two_floor_read(0, {'w': 20, 'd': 30})
        SRC._check_site_kept(building, 3, 'اختبار')
        self.assertIn('تعذّر الإبقاء على 3 من عناصر الموقع', ' '.join(building['meta']['assumptions']))


L_OUTLINE = [[0, 0], [5.5, 0], [5.5, 3], [2.75, 3], [2.75, 6], [0, 6]]   # 24.75 m², its box 5.5 × 6 = 33 m²


class AnLShapedRoomWaitsForTheOwner(unittest.TestCase):
    """Review 2026-11-30 (#2): the reader's outline of an L-shaped living room was
    dropped, so the room was saved as its 33 m² box (or, around a bathroom, cut to
    16.5 m² with only a note) and the version could be approved. The read now keeps
    a rectangle, marks the room, and the review blocks approval until the owner sets
    the room in the room editor."""
    REQUIREMENTS = [
        {'id': 'b0', 'metric': 'site_width_m', 'source': 'requested', 'evidence': 'عرض الموقع (م): 12', 'expected': 12,
         'confirmed': True},
        {'id': 'b1', 'metric': 'site_depth_m', 'source': 'requested', 'evidence': 'عمق الموقع (م): 10', 'expected': 10,
         'confirmed': True},
        {'id': 'b2', 'metric': 'level_count', 'source': 'requested', 'evidence': 'عدد الأدوار: 1', 'expected': 1,
         'confirmed': True}]
    BRIEF = 'فيلا دور واحد على أرض 12 × 10 م. عرض الموقع (م): 12 عمق الموقع (م): 10 عدد الأدوار: 1'

    def reply(self, bathroom_in_the_notch, polygon=L_OUTLINE):
        living = {'id': 'liv', 'name': 'صالة', 'role': 'living', 'rect': [0, 0, 5.5, 6],
                  'doors': [{'edge': 'E', 'offset': 1.5, 'width': 0.9}], 'windows': []}
        if polygon is not None:
            living['polygon'] = polygon
        rooms = [living,
                 {'id': 'bed', 'name': 'غرفة نوم', 'role': 'bedroom', 'rect': [5.5, 0, 4, 6], 'doors': [], 'windows': []},
                 {'id': 'kit', 'name': 'مطبخ', 'role': 'kitchen', 'rect': [0, 6, 5.5, 4], 'doors': [], 'windows': []}]
        if bathroom_in_the_notch:
            rooms.append({'id': 'wc', 'name': 'حمام', 'role': 'bathroom', 'rect': [2.75, 3, 2.75, 3], 'doors': [],
                          'windows': []})
        return {'site': {'w': 12, 'd': 10}, 'floor_height': 3.2, 'wall_h': 3, 'wall_t': 0.2,
                'levels': [{'index': 0, 'template': 'ground'}], 'floors': {'ground': {'rooms': rooms}},
                'meta': {'added': []}}

    def saved(self, reply):
        import acs_understand as U

        def provider(*args, **kwargs):
            consume()
            return json.dumps(reply, ensure_ascii=False)
        read_options = {'scale': {'kind': 'written'}, 'north': 'up'}
        with patch.object(U, 'call_llm', side_effect=provider):
            building = SRC.candidate(self.BRIEF, self.REQUIREMENTS, 'A', 2, dict(
                read_options, image=base64.b64encode(picture()).decode(), media_type='image/png',
                mode='preserve'))['building']
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        db = SQLitePlanStore(Path(temp.name) / 'p.sqlite3')
        db.create_project(PROJECT, owner_id=ACTOR)
        store = SQLitePlanStoreAdapter(db)
        row = {'id': SOURCE, 'project_id': PROJECT, 'created_by': ACTOR, 'name': 'plan.png', 'media_type': 'image/png',
               'byte_size': 10, 'sha256': 'a' * 64, 'page': 1, 'page_count': 1, 'preview_sha256': 'b' * 64,
               'preview_media_type': 'image/png'}
        command = {'action': 'generate', 'job_id': JOB, 'brief': self.BRIEF, 'requirements': self.REQUIREMENTS,
                   'expected_head': None, 'option': 'A', 'confirmed': True, 'max_provider_calls': 2,
                   'source_id': SOURCE, 'source_mode': 'preserve', 'source_read': read_options,
                   'building_type': 'villa'}
        with patch.object(SRC, 'read_source', return_value=(row, picture())):
            rid = S.generate_and_save(store, PROJECT, ACTOR, command, runner=Runner(building))
        return store, rid

    def approve(self, store, rid):
        from acs_plan_persisted_commands import execute_persisted_plan_command
        return execute_persisted_plan_command(store, PROJECT, {
            'action': 'approve', 'expected_head': rid, 'confirmed': True, 'acknowledge_concept_only': True,
            'acknowledge_transcription': True}, actor_id=ACTOR, verifier=S.existing_geometry_verifier)

    def shape_findings(self, store, rid):
        return [f for f in S.view(store, PROJECT, ACTOR, rid)['review_findings'] if f['code'] == REPAIR.SHAPE_CODE]

    def test_an_l_room_is_saved_as_a_draft_that_cannot_be_approved_as_it_is(self):
        store, rid = self.saved(self.reply(False))
        ws = S.workspace(store, PROJECT, ACTOR)
        living = rooms_of(ws.get(rid).model)['صالة']
        self.assertEqual(living['acs_read_shape']['area_m2'], 24.75)
        self.assertEqual(living['acs_read_shape']['outline'], L_OUTLINE)
        self.assertNotIn('polygon', living, 'the model stays one rectangle per room')
        self.assertFalse(ws.review(rid)['can_approve'])
        [finding] = self.shape_findings(store, rid)
        self.assertEqual(finding['room_ref'], ['ground', 'liv'])
        for words in ('24.75 م²', '33 م²', 'محرر الغرف'):
            self.assertIn(words, finding['message'])
        self.assertTrue(any('24.75' in a for a in ws.get(rid).model['meta']['assumptions']), 'said with the read too')
        with self.assertRaises(PlanError) as refused:
            self.approve(store, rid)
        self.assertEqual(refused.exception.code, 'PLAN_NOT_READY')
        # The owner sets its rectangle in the room editor: his rectangle is the room now.
        edited = S.edit_geometry(store, PROJECT, ACTOR, {'action': 'edit_geometry', 'expected_head': rid,
                                                         'room_ref': ['ground', 'liv'], 'rect': [0, 0, 5.5, 6]})
        head = edited['head']
        self.assertNotIn('acs_read_shape', rooms_of(S.workspace(store, PROJECT, ACTOR).get(head).model)['صالة'])
        self.assertEqual(self.shape_findings(store, head), [])
        self.assertIn('اعتمد المالك هذا المستطيل', S.workspace(store, PROJECT, ACTOR).history()[-1]['note'])

    def test_an_l_room_around_its_bathroom_keeps_its_largest_part_and_waits(self):
        store, rid = self.saved(self.reply(True))
        living = rooms_of(S.workspace(store, PROJECT, ACTOR).get(rid).model)['صالة']
        self.assertEqual(living['rect'][2] * living['rect'][3], 16.5)
        self.assertEqual(living['acs_read_shape']['read_rect'], [0, 0, 5.5, 6], 'the box as first read')
        [finding] = self.shape_findings(store, rid)
        self.assertIn('24.75 م²', finding['message'])
        self.assertFalse(S.workspace(store, PROJECT, ACTOR).review(rid)['can_approve'])

    def test_a_box_cut_without_an_outline_is_marked_too_never_just_a_note(self):
        store, rid = self.saved(self.reply(True, polygon=None))
        living = rooms_of(S.workspace(store, PROJECT, ACTOR).get(rid).model)['صالة']
        # The box as read, less the part kept (16.5 m²) and the bathroom (8.25 m²): the lost leg.
        self.assertEqual(living['acs_read_shape'], {'reason': 'CUT', 'read_rect': [0, 0, 5.5, 6], 'lost_m2': 8.25})
        [finding] = self.shape_findings(store, rid)
        self.assertIn('ولم يُنقل الباقي (8.25 م²)', finding['message'])
        self.assertIn('محرر الغرف', finding['message'])

    def test_an_outline_that_is_its_rectangle_changes_nothing(self):
        square = [[0, 0], [5.5, 0], [5.5, 6], [0, 6.1]]          # within 3% of 5.5 × 6
        store, rid = self.saved(self.reply(False, polygon=square))
        self.assertNotIn('acs_read_shape', rooms_of(S.workspace(store, PROJECT, ACTOR).get(rid).model)['صالة'])
        self.assertEqual(self.shape_findings(store, rid), [])
        self.assertIsNone(REPAIR.read_shape({'rect': [0, 0, 2, 2], 'polygon': [[0, 0], [1, 1]]}), 'not an outline')

    def test_the_prompt_asks_for_the_outline(self):
        self.assertIn('polygon=[[x,z],...]', SRC.READ_SYSTEM)

    def test_the_owners_villa_maids_room_waits_for_him(self):
        """PR #276's L-shaped maid's room around its bathroom: cut to its largest part
        and, now, marked, so that version is not approvable until he sets the room."""
        result, _ = read(reading('written'))
        maid = rooms_of(result['building'])['غرفة خادمة']
        self.assertEqual(maid['acs_read_shape']['reason'], 'CUT')
        self.assertIn(REPAIR.SHAPE_CODE, {f['code'] for f in REPAIR.shape_findings(result['building'])})

    def test_review_81_a_room_clear_of_the_box_holds_none_of_it(self):
        # The 7 × 4 box was cut to 7 × 2 (14 m² lost). A room beside the box, or
        # past both of its corners, holds nothing of it: two negative spans must
        # not multiply into a held area.
        for other, lost in (([0, 2, 1, 2], 12.0), ([20, 20, 1, 1], 14.0), ([9, 6, 1, 1], 14.0),
                            ([9, 1, 1, 1], 14.0), ([7, 0, 2, 4], 14.0)):
            with self.subTest(other=other):
                room = {'id': 'r', 'name': 'صالة', 'rect': [0, 0, 7, 2]}
                REPAIR.mark_cut(room, [0, 0, 7, 4], [room, {'id': 'o', 'rect': other}])
                self.assertEqual(room[REPAIR.SHAPE_KEY].get('lost_m2'), lost)
                self.assertIn('ولم يُنقل الباقي (%s م²)' % ('%g' % lost), REPAIR.shape_note(room))


class TheOwnersNorthReachesTheSheetsAndTheIfc(unittest.TestCase):
    """Review 2026-11-30 (#13): the owner answered «north is to the right of the
    page»; the answer was saved with the read, but the sheets' arrow pointed up and
    the IFC's TrueNorth was (0, 1) whatever he said."""
    REPLY = {'site': {'w': 12, 'd': 10}, 'floor_height': 3.2, 'wall_h': 3, 'wall_t': 0.2,
             'levels': [{'index': 0, 'template': 'ground'}],
             'floors': {'ground': {'rooms': [
                 {'id': 'liv', 'name': 'صالة', 'role': 'living', 'rect': [0, 0, 6, 10],
                  'doors': [{'edge': 'N', 'offset': 3, 'width': 0.9}], 'windows': []},
                 {'id': 'bed', 'name': 'غرفة نوم', 'role': 'bedroom', 'rect': [6, 0, 6, 10],
                  'doors': [{'edge': 'W', 'offset': 5, 'width': 0.9}], 'windows': []}]}},
             'meta': {'added': []}}

    def exported(self, north, north_read=None):
        import re
        import acs_understand as U
        from acs_plan_persisted_commands import execute_persisted_plan_command
        requirements = [{'id': 'b2', 'metric': 'level_count', 'source': 'requested', 'evidence': 'عدد الأدوار: 1',
                         'expected': 1, 'confirmed': True}]
        brief = 'فيلا دور واحد. عدد الأدوار: 1'
        reply = copy.deepcopy(self.REPLY)
        if north_read:
            reply['meta']['north_read'] = north_read

        def provider(*args, **kwargs):
            consume()
            return json.dumps(reply, ensure_ascii=False)
        read_options = {'scale': {'kind': 'written'}, 'north': north}
        with patch.object(U, 'call_llm', side_effect=provider):
            result = SRC.candidate(brief, requirements, 'A', 2, dict(read_options, image=base64.b64encode(picture()).decode(),
                                                                     media_type='image/png', mode='preserve'))
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        db = SQLitePlanStore(Path(temp.name) / 'p.sqlite3')
        db.create_project(PROJECT, owner_id=ACTOR)
        store = SQLitePlanStoreAdapter(db)
        row = {'id': SOURCE, 'project_id': PROJECT, 'created_by': ACTOR, 'name': 'plan.png', 'media_type': 'image/png',
               'byte_size': 10, 'sha256': 'a' * 64, 'page': 1, 'page_count': 1, 'preview_sha256': 'b' * 64,
               'preview_media_type': 'image/png'}
        command = {'action': 'generate', 'job_id': JOB, 'brief': brief, 'requirements': requirements, 'expected_head': None,
                   'option': 'A', 'confirmed': True, 'max_provider_calls': 2, 'source_id': SOURCE,
                   'source_mode': 'preserve', 'source_read': read_options, 'building_type': 'villa'}
        with patch.object(SRC, 'read_source', return_value=(row, picture())):
            rid = S.generate_and_save(store, PROJECT, ACTOR, command, runner=Runner(result['building']))
        execute_persisted_plan_command(store, PROJECT, {'action': 'approve', 'expected_head': rid, 'confirmed': True,
                                                        'acknowledge_concept_only': True, 'acknowledge_transcription': True},
                                       actor_id=ACTOR, verifier=S.existing_geometry_verifier)
        svg = base64.b64decode(S.artifact(store, PROJECT, ACTOR, {'action': 'artifact', 'revision_id': rid, 'format': 'svg',
                                                                  'level_index': 0})['data_base64']).decode('utf-8')
        ifc = base64.b64decode(S.artifact(store, PROJECT, ACTOR, {'action': 'artifact', 'revision_id': rid,
                                                                  'format': 'ifc'})['data_base64']).decode('utf-8', 'replace')
        context = re.search(r"IFCGEOMETRICREPRESENTATIONCONTEXT\(\$,'Model',3,1\.E-05,#\d+,#(\d+)\);", ifc)
        true_north = re.search(r"#%s=IFCDIRECTION\(\(([^)]*)\)\);" % context.group(1), ifc).group(1)
        letter = re.search(r'<text x="([\d.]+)" y="([\d.]+)"[^>]*data-layer="A-ANNO-SYMB"[^>]*>ش</text>', svg)
        return svg, true_north, (float(letter.group(1)), float(letter.group(2)))

    def test_the_arrow_and_true_north_turn_with_the_owners_answer(self):
        import acs_plan_drafting as DR
        svg_up, north_up, n_up = self.exported('up')
        self.assertEqual(north_up, '0.,1.')
        self.assertIn(DR.PLAN_NORTH_NOTE_AR, svg_up, 'a stated north is plan north as drawn')
        for north, expected, moved in (('right', '1.,0.', 'right'), ('down', '0.,-1.', 'down'), ('left', '-1.,0.', 'left')):
            with self.subTest(north=north):
                svg, true_north, letter = self.exported(north)
                self.assertEqual(true_north, expected)
                self.assertIn(DR.PLAN_NORTH_NOTE_AR, svg)
                self.assertNotIn('Arrow: plan north', svg, 'round 5: the note is Arabic only')
                dx, dy = letter[0] - n_up[0], letter[1] - n_up[1]
                if moved == 'right':
                    self.assertGreater(dx, 8)
                elif moved == 'left':
                    self.assertLess(dx, -8)
                else:
                    self.assertGreater(dy, 15)
        # The drawing's own arrow, read as pointing right, is the same answer.
        _, true_north, _ = self.exported('arrow', north_read='right')
        self.assertEqual(true_north, '1.,0.')

    def test_no_stated_north_keeps_the_canonical_arrow_and_claims_nothing_more(self):
        import acs_plan_drafting as DR
        from acs_geometry_contract import plan_north_deg
        svg, true_north, _ = self.exported('arrow', north_read='unknown')
        self.assertEqual(true_north, '0.,1.')
        self.assertNotIn(DR.PLAN_NORTH_NOTE_AR, svg)
        self.assertIsNone(plan_north_deg({'meta': {}}))
        self.assertEqual(DR._north_arrow(10.0, 20.0), DR._north_arrow(10.0, 20.0, 0), 'the up arrow is unchanged')
        right = DR._north_arrow(10.0, 20.0, 90)
        self.assertEqual(right[1]['pts'][0], [17.5, 20.0], 'the tip points right of the centre')


if __name__ == '__main__':
    unittest.main()
