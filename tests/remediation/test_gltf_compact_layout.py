"""The approved glTF's compact file layout against its legacy one (acs_compiler GLTF_LAYOUTS).

Owner brief 2026-12-05 (viewer, step 1: the asset pipeline starts at export): every
part of an approved 3D file carried its own copy of the normals, texture coordinates
and triangle indices that every upright box shares, each in its own buffer view. The
compact layout writes what repeats once. This test holds it to the brief's terms:

  - equal to the legacy file part by part with tolerance 0: positions, normals,
    texture coordinates and indices read back as the same numbers, under the same
    node, name, extras, material and order, in the same scene;
  - a valid glTF 2.0 layout (alignment, strides, targets, bounds, sizes);
  - at least a quarter smaller on the repeated building, the villa and the warehouse;
  - the legacy layout is still written on request (ACS_GLTF_LAYOUT=legacy, or the
    page's one retry), byte for byte what the compiler wrote before;
  - a compact file that does not read back equal is never written: the legacy one is;
  - the service delivers either layout of the same approved version and refuses any
    other value.

Deterministic synthetic inputs; no provider call, no account.
"""
from contextlib import redirect_stderr
from pathlib import Path
import base64
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests' / 'remediation'))
import acs_compiler as C  # noqa: E402
from tools.generate_delivery_fixtures import fixtures  # noqa: E402
import realism_fixtures  # noqa: E402

DTYPE = {5126: np.dtype('<f4'), 5123: np.dtype('<u2'), 5125: np.dtype('<u4')}
WIDTH = {'VEC3': 3, 'VEC2': 2, 'SCALAR': 1}
ARRAY_BUFFER, ELEMENT_ARRAY_BUFFER = 34962, 34963


def repeated_building():
    """Three equal storeys of four rooms each, with doors, windows and a rotated
    object: the repeated case, small enough for every run."""
    door = lambda id, edge, offset: {'id': id, 'edge': edge, 'offset': offset, 'width': 1.0, 'height': 2.1, 'material': 'wood'}
    window = lambda id, edge, offset: {'id': id, 'edge': edge, 'offset': offset, 'width': 1.6, 'height': 1.2, 'sill': 0.9}
    rooms = []
    for index, (x, z) in enumerate(((0, 0), (6, 0), (0, 5), (6, 5))):
        rooms.append({'id': 'room_%d' % index, 'name': 'غرفة %d' % (index + 1), 'role': 'bedroom', 'rect': [x, z, 6, 5],
                      'walls': ['N', 'S', 'W', 'E'], 'doors': [door('d%d' % index, 'S' if z == 0 else 'N', 3)],
                      'windows': [window('w%d' % index, 'W' if x == 0 else 'E', 2.5)],
                      'objects': [{'id': 'bed_%d' % index, 'kind': 'bed', 'x': 3, 'z': 2.5, 'w': 1.8, 'd': 2.0, 'h': 0.5,
                                   'rotation': 30 * index}]})
    return {'meta': {'type': 'residential', 'name': 'Synthetic repeated storeys'}, 'site': {'w': 20, 'd': 18},
            'wall_h': 3.0, 'wall_t': 0.2, 'floor_height': 3.2,
            'levels': [{'index': n, 'template': 'typical', 'elevation': n * 3.2} for n in range(3)],
            'floors': {'typical': {'rooms': rooms}}}


def models():
    out = {'repeated': repeated_building(), 'owner_villa': realism_fixtures.owner_villa()}
    out.update(fixtures())
    return out


def compiled(model, layout, directory, name):
    path = Path(directory) / (name + '.' + layout + '.gltf')
    C.compile_building(json.loads(json.dumps(model)), str(path), gltf_layout=layout)
    raw = path.read_bytes()
    return raw, json.loads(raw)


def binary(document):
    prefix = 'data:application/octet-stream;base64,'
    uri = document['buffers'][0]['uri']
    assert uri.startswith(prefix)
    return base64.b64decode(uri[len(prefix):])


def read(document, raw, index):
    accessor = document['accessors'][index]
    view = document['bufferViews'][accessor['bufferView']]
    dtype, width = DTYPE[accessor['componentType']], WIDTH[accessor['type']]
    return np.frombuffer(raw, dtype, accessor['count'] * width, view['byteOffset'] + accessor.get('byteOffset', 0))


def parts(document):
    """Every node as what a reader gets of it, in file order."""
    raw = binary(document)
    out = []
    for node in document['nodes']:
        primitive = document['meshes'][node['mesh']]['primitives'][0]
        attributes = primitive['attributes']
        bounds = document['accessors'][attributes['POSITION']]
        out.append({'name': node['name'], 'extras': node.get('extras'),
                    'material': document['materials'][primitive['material']],
                    'position': read(document, raw, attributes['POSITION']).tobytes(),
                    'normal': read(document, raw, attributes['NORMAL']).tobytes(),
                    'texcoord': read(document, raw, attributes['TEXCOORD_0']).tobytes(),
                    'indices': read(document, raw, primitive['indices']).astype('<u4').tobytes(),
                    'min': bounds['min'], 'max': bounds['max'],
                    'other_keys': sorted(set(node) - {'name', 'extras', 'mesh'}),
                    'primitive_keys': sorted(primitive), 'attribute_keys': sorted(attributes)})
    return out


class CompactLayout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(prefix='acs-gltf-layout-')
        cls.files = {}
        for name, model in models().items():
            cls.files[name] = {layout: compiled(model, layout, cls.directory.name, name) for layout in C.GLTF_LAYOUTS}

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def test_every_part_reads_back_equal_with_tolerance_zero(self):
        for name, both in self.files.items():
            legacy, compact = parts(both['legacy'][1]), parts(both['compact'][1])
            self.assertGreater(len(legacy), 20, name)
            self.assertEqual(len(legacy), len(compact), name)
            for old, new in zip(legacy, compact):
                self.assertEqual(old, new, (name, old['name']))

    def test_everything_but_the_layout_is_the_same_document(self):
        layout_keys = {'accessors', 'bufferViews', 'buffers', 'meshes'}
        for name, both in self.files.items():
            legacy, compact = both['legacy'][1], both['compact'][1]
            self.assertEqual(list(legacy), list(compact), name)
            for key in legacy:
                if key not in layout_keys:
                    self.assertEqual(legacy[key], compact[key], (name, key))
            self.assertEqual([[p['material'] for p in m['primitives']] for m in legacy['meshes']],
                             [[p['material'] for p in m['primitives']] for m in compact['meshes']], name)
            self.assertEqual(compact['scenes'][0]['nodes'], list(range(len(compact['nodes']))), name)
            self.assertNotIn('extensionsUsed', compact, 'no decoder, no extension: any glTF 2.0 reader reads it')
            self.assertNotIn('extensionsRequired', compact)

    def test_compact_layout_is_valid_gltf(self):
        for name, both in self.files.items():
            document = both['compact'][1]
            raw = binary(document)
            self.assertEqual(len(document['buffers']), 1)
            self.assertEqual(document['buffers'][0]['byteLength'], len(raw), name)
            self.assertLessEqual(len(document['bufferViews']), 5, name)
            users = {}
            for accessor in document['accessors']:
                users.setdefault(accessor['bufferView'], []).append(accessor)
            end = 0
            for index, view in enumerate(document['bufferViews']):
                self.assertEqual(view['buffer'], 0)
                self.assertGreaterEqual(view['byteOffset'], end, 'views do not overlap')
                self.assertEqual(view['byteOffset'] % 4, 0)
                end = view['byteOffset'] + view['byteLength']
                self.assertLessEqual(end, len(raw))
                self.assertIn(view['target'], (ARRAY_BUFFER, ELEMENT_ARRAY_BUFFER))
                self.assertTrue(users.get(index), 'no view without an accessor')
                sizes = {DTYPE[a['componentType']].itemsize * WIDTH[a['type']] for a in users[index]}
                self.assertEqual(len(sizes), 1, 'one kind of data in a view')
                if view['target'] == ARRAY_BUFFER:
                    # glTF 2.0: byteStride is required once two accessors share a vertex view.
                    self.assertEqual(view.get('byteStride'), sizes.pop(), (name, index))
                else:
                    self.assertNotIn('byteStride', view, 'index views carry no stride')
            index_accessors, vertex_counts = set(), {}
            for mesh in document['meshes']:
                self.assertEqual(len(mesh['primitives']), 1)
                primitive = mesh['primitives'][0]
                index_accessors.add(primitive['indices'])
                counts = {document['accessors'][a]['count'] for a in primitive['attributes'].values()}
                self.assertEqual(len(counts), 1, 'the attributes of a part have one vertex count')
                vertex_counts[primitive['indices']] = max(vertex_counts.get(primitive['indices'], 0), counts.pop())
                values = read(document, raw, primitive['indices'])
                self.assertEqual(len(values) % 3, 0)
                self.assertLess(int(values.max()), document['accessors'][primitive['attributes']['POSITION']]['count'])
            for at, accessor in enumerate(document['accessors']):
                view = document['bufferViews'][accessor['bufferView']]
                dtype, width = DTYPE[accessor['componentType']], WIDTH[accessor['type']]
                offset = accessor.get('byteOffset', 0)
                self.assertEqual(offset % dtype.itemsize, 0)
                self.assertEqual((view['byteOffset'] + offset) % dtype.itemsize, 0)
                self.assertLessEqual(offset + accessor['count'] * width * dtype.itemsize, view['byteLength'], (name, at))
                self.assertEqual(view['target'] == ELEMENT_ARRAY_BUFFER, at in index_accessors,
                                 'indices and vertex data never share a view')
                if at in index_accessors:
                    self.assertEqual(accessor['type'], 'SCALAR')
                    if accessor['componentType'] == 5123:
                        self.assertLessEqual(vertex_counts[at], 65535)
                else:
                    self.assertEqual(accessor['componentType'], 5126)
                if 'min' in accessor:
                    values = read(document, raw, at).reshape(-1, 3)
                    self.assertEqual(accessor['min'], values.min(0).tolist())
                    self.assertEqual(accessor['max'], values.max(0).tolist())

    def test_each_part_keeps_its_own_positions(self):
        # Two rooms draw the wall between them at the same place: each still has its
        # own POSITION accessor, so a reader builds one geometry per part as before.
        for name, both in self.files.items():
            document = both['compact'][1]
            positions = [m['primitives'][0]['attributes']['POSITION'] for m in document['meshes']]
            self.assertEqual(len(set(positions)), len(positions), name)
            self.assertTrue(all('min' in document['accessors'][a] and 'max' in document['accessors'][a] for a in positions))

    def test_compact_is_at_least_a_quarter_smaller(self):
        for name, both in self.files.items():
            legacy, compact = len(both['legacy'][0]), len(both['compact'][0])
            self.assertLessEqual(compact, 0.75 * legacy, (name, legacy, compact))
            self.assertLess(len(both['compact'][1]['accessors']), len(both['legacy'][1]['accessors']) / 2, name)

    def test_legacy_layout_is_what_the_compiler_wrote_before(self):
        for name, both in self.files.items():
            document = both['legacy'][1]
            count = len(document['nodes'])
            self.assertEqual((len(document['bufferViews']), len(document['accessors'])), (4 * count, 4 * count), name)
            self.assertTrue(all('byteStride' not in view for view in document['bufferViews']))
            self.assertTrue(all('byteOffset' not in accessor for accessor in document['accessors']))
            self.assertEqual({a['componentType'] for a in document['accessors']}, {5126, 5125})
        # The committed 2026-11-10 delivery file was compiled before this layout existed:
        # the legacy layout still writes its buffer, views, accessors and meshes exactly.
        # (If the compiler's own parts for this warehouse change on purpose one day, this
        # comparison goes with the committed file; the layout checks above stay.)
        committed = json.loads((ROOT / 'docs/delivery/2026-11-10/fixtures/warehouse.gltf').read_text(encoding='utf-8'))
        # FB-01 gave the fixture's storage a staff exit (the interim exit gate); the
        # committed file is the warehouse as delivered on 2026-11-10, without it.
        delivered = fixtures()['warehouse']
        for room in delivered['floors']['ground']['rooms']:
            room['doors'] = [d for d in room['doors'] if d['id'] != 'staff_exit']
        fresh = compiled(delivered, 'legacy', self.directory.name, 'warehouse-as-delivered')[1]
        self.assertEqual([node['name'] for node in committed['nodes']], [node['name'] for node in fresh['nodes']])
        # 2026-12-23: a warehouse's outside walls are drawn in one finish, no longer tinted by the
        # use of the room behind them: the walls' colours changed on purpose, their geometry did not.
        for document in (committed, fresh):
            for mesh in document['meshes']:
                for primitive in mesh['primitives']:
                    primitive.pop('material')
        for key in ('meshes', 'accessors', 'bufferViews', 'buffers'):
            self.assertEqual(committed[key], fresh[key], key)

    def test_environment_switch_and_default(self):
        model = repeated_building()
        saved = os.environ.get('ACS_GLTF_LAYOUT')
        try:
            results, said = {}, {}
            for value in (None, 'legacy', 'compact', ' LEGACY ', 'draco'):
                if value is None:
                    os.environ.pop('ACS_GLTF_LAYOUT', None)
                else:
                    os.environ['ACS_GLTF_LAYOUT'] = value
                path = Path(self.directory.name) / 'switch.gltf'
                with redirect_stderr(io.StringIO()) as stderr:
                    C.compile_building(json.loads(json.dumps(model)), str(path))
                results[value], said[value] = path.read_bytes(), stderr.getvalue()
        finally:
            if saved is None:
                os.environ.pop('ACS_GLTF_LAYOUT', None)
            else:
                os.environ['ACS_GLTF_LAYOUT'] = saved
        self.assertEqual(results[None], self.files['repeated']['compact'][0], 'compact is the default')
        self.assertEqual(results['compact'], results[None])
        self.assertEqual(results['legacy'], self.files['repeated']['legacy'][0])
        self.assertEqual(results[' LEGACY '], results['legacy'])
        self.assertEqual(results['draco'], results[None], 'an unknown value changes nothing')
        # A mistyped way back is said aloud to the operator; a known value says nothing.
        self.assertIn("ACS_GLTF_LAYOUT='draco' is not one of compact, legacy", said['draco'])
        for value in (None, 'legacy', 'compact', ' LEGACY '):
            self.assertNotIn('ACS_GLTF_LAYOUT', said[value], value)
        with self.assertRaises(ValueError):
            C.compile_building(json.loads(json.dumps(model)), str(Path(self.directory.name) / 'bad.gltf'), gltf_layout='draco')

    def test_a_compact_file_that_does_not_read_back_is_not_written(self):
        model = repeated_building()
        legacy = self.files['repeated']['legacy'][0]
        original = C.Builder._gltf_compact

        def off_by_one_float(self, mat_index):
            buf, views, accessors, meshes = original(self, mat_index)
            changed = bytearray(buf)
            changed[views[0]['byteOffset']] ^= 1          # one bit of one position
            return bytes(changed), views, accessors, meshes

        def wrong_shared_accessor(self, mat_index):
            buf, views, accessors, meshes = original(self, mat_index)
            meshes[-1]['primitives'][0]['attributes']['POSITION'] = meshes[0]['primitives'][0]['attributes']['POSITION']
            return buf, views, accessors, meshes

        def raises(self, mat_index):
            raise ValueError('compact layout failed')

        parts = len(self.files['repeated']['legacy'][1]['nodes'])
        for broken, cause in ((off_by_one_float, 'its arrays did not read back equal to the parts'),
                              (wrong_shared_accessor, 'its arrays did not read back equal to the parts'),
                              (raises, 'ValueError: compact layout failed')):
            C.Builder._gltf_compact = broken
            try:
                path = Path(self.directory.name) / ('broken-%s.gltf' % broken.__name__)
                with redirect_stderr(io.StringIO()) as stderr:
                    C.compile_building(json.loads(json.dumps(model)), str(path), gltf_layout='compact')
            finally:
                C.Builder._gltf_compact = original
            self.assertEqual(path.read_bytes(), legacy, broken.__name__)
            # The operator's one sign of it: the cause and the size of the model.
            self.assertIn('[ACS] glTF compact layout not written (%s; %d parts); legacy layout written' % (cause, parts),
                          stderr.getvalue(), broken.__name__)
        with redirect_stderr(io.StringIO()) as stderr:
            C.compile_building(json.loads(json.dumps(model)), str(Path(self.directory.name) / 'sound.gltf'), gltf_layout='compact')
        self.assertNotIn('compact layout not written', stderr.getvalue(), 'a sound compact file says nothing')

    def test_a_part_of_more_than_65535_vertices_keeps_32_bit_indices(self):
        builder = C.Builder()
        builder.add_box(0, 0.5, 0, 1, 1, 1, 'wall', 'WALL|F0|a|small')
        count = 70000
        positions = np.random.default_rng(7).random((count, 3), np.float32)
        normals = np.tile(np.array([[0, 1, 0]], np.float32), (count, 1))
        uvs = np.zeros((count, 2), np.float32)
        indices = np.array([0, 1, 2, count - 3, count - 2, count - 1], np.uint32)
        builder.parts.append((positions, normals, uvs, indices, 'wall', 'WALL|F0|a|large'))
        path = Path(self.directory.name) / 'large.gltf'
        builder.export_gltf(str(path), layout='compact')
        self.assertEqual(builder.gltf_layout, 'compact')
        document = json.loads(path.read_text(encoding='utf-8'))
        raw = binary(document)
        small, large = (document['meshes'][n]['primitives'][0] for n in (0, 1))
        self.assertEqual(document['accessors'][small['indices']]['componentType'], 5123)
        self.assertEqual(document['accessors'][large['indices']]['componentType'], 5125)
        self.assertEqual(read(document, raw, large['indices']).tolist(), indices.tolist())
        self.assertEqual(read(document, raw, large['attributes']['POSITION']).tobytes(), positions.tobytes())

    def test_approved_handoff_and_service_deliver_either_layout(self):
        from tools.acs_plan_handoff import compile_approved_baseline, verify_compiled_artifact
        from acs_plan_review import PlanError
        model = fixtures()['villa']
        area = sum(r['rect'][2] * r['rect'][3] for l in model['levels'] for r in model['floors'][l['template']]['rooms'])
        ws, rev = realism_fixtures.approve(
            model, 'Synthetic total canonical room area %s square metres.' % area,
            [{'id': 'area', 'metric': 'building_target_area_m2', 'expected': area, 'source': 'requested', 'evidence': str(area)}],
            'Layout fixture; no provider call')
        out = Path(self.directory.name)
        receipts, documents = {}, {}
        for layout in (None, 'compact', 'legacy'):
            path = out / ('approved-%s.gltf' % layout)
            receipts[layout] = compile_approved_baseline(ws, rev.id, path, overwrite=True, gltf_layout=layout)
            self.assertTrue(verify_compiled_artifact(path, receipts[layout])['ok'])
            raw = path.read_bytes()
            self.assertEqual((receipts[layout]['artifact_bytes'], receipts[layout]['artifact_sha256']),
                             (len(raw), hashlib.sha256(raw).hexdigest()))
            documents[layout] = json.loads(raw)
        self.assertEqual(documents[None], documents['compact'])
        self.assertEqual(parts(documents['compact']), parts(documents['legacy']))
        self.assertEqual(documents['compact']['extras'], documents['legacy']['extras'], 'the same approval marker')
        same = lambda receipt: {k: v for k, v in receipt.items() if k not in ('artifact_bytes', 'artifact_sha256', 'compiler_buffer_bytes')}
        self.assertEqual(same(receipts['compact']), same(receipts['legacy']), 'one approved version, one receipt but the file')
        self.assertLess(receipts['compact']['artifact_bytes'], 0.75 * receipts['legacy']['artifact_bytes'])
        with self.assertRaises(PlanError):
            compile_approved_baseline(ws, rev.id, out / 'approved-bad.gltf', overwrite=True, gltf_layout='draco')
        with self.assertRaises(PlanError):
            compile_approved_baseline(ws, rev.id, out / 'approved-own.gltf', overwrite=True, gltf_layout='legacy',
                                      compiler=C.compile_building)

    def test_a_building_past_the_legacy_files_delivery_limit_is_delivered_compact(self):
        # The service delivers an approved 3D file of up to 12 MiB. A racked warehouse of
        # 56 rack blocks (7,236 parts) is 14.6 MB in the legacy layout and was refused;
        # the same parts are 5.3 MB compact. The refusal itself is unchanged.
        from unittest.mock import patch
        import acs_workspace_service as S
        from acs_plan_review import PlanError
        from tools.acs_plan_handoff import compile_approved_baseline
        rows, cols = 7, 8
        width, depth = cols * 26 + 2, rows * 20 + 4
        light = lambda w, d: [{'id': 'ceiling_light', 'type': 'light', 'x': w / 2, 'z': d / 2}]
        racks = [{'id': 'rack_%d_%d' % (row, col), 'kind': 'pallet', 'x': 3 + col * 26, 'z': 3 + row * 20, 'w': 20, 'd': 16,
                  'dir': 'z', 'rows': 4, 'depth': 1.1, 'bay': 2.7, 'aisle': 3.4, 'levels': 4, 'h': 9}
                 for row in range(rows) for col in range(cols)]
        lanes = [{'id': 'lane_%d' % col, 'kind': 'forklift', 'x': 23.5 + col * 26, 'z': 0, 'w': 2.5, 'd': depth, 'dir': 'z'}
                 for col in range(cols - 1)]
        # FB-01: the interim exit gate holds approval of a warehouse with no personnel
        # exit or with a point farther than the travel limit from one: staff exits
        # every 30 m along the long walls.
        exit_door = lambda edge, offset: {'id': 'exit_%s_%d' % (edge, offset), 'edge': edge, 'offset': offset,
                                          'width': 1.0, 'height': 2.1, 'material': 'steel'}
        rooms = [
            {'id': 'storage', 'name': 'التخزين', 'role': 'storage', 'rect': [0, 0, width, depth], 'walls': ['N', 'S', 'W'],
             'doors': [exit_door(edge, x) for edge in 'NS' for x in range(15, width, 30)], 'windows': [],
             'racks': racks, 'lanes': lanes, 'docks': [], 'stations': [], 'points': light(width, depth)},
            {'id': 'dispatch', 'name': 'الشحن', 'role': 'outbound', 'rect': [width, 0, 16, depth], 'walls': ['N', 'S', 'E'],
             'doors': [exit_door(edge, 8) for edge in 'NS'], 'windows': [], 'racks': [], 'lanes': [],
             'docks': [{'id': 'dock_e', 'edge': 'E', 'offset': 6, 'width': 3.6, 'height': 4.2, 'count': 6, 'pitch': 9}],
             'stations': [], 'points': light(16, depth)},
        ]
        model = {'meta': {'type': 'warehouse', 'name': 'Synthetic racked warehouse of 56 rack blocks'},
                 'site': {'w': width + 16 + 24, 'd': depth + 16}, 'wall_h': 10.5, 'wall_t': 0.25, 'floor_height': 11,
                 'levels': [{'index': 0, 'template': 'ground', 'elevation': 0}], 'floors': {'ground': {'rooms': rooms}}}
        area = sum(room['rect'][2] * room['rect'][3] for room in rooms)
        ws, rev = realism_fixtures.approve(
            model, 'Synthetic total canonical room area %s square metres.' % area,
            [{'id': 'area', 'metric': 'building_target_area_m2', 'expected': area, 'source': 'requested', 'evidence': str(area)}],
            'Delivery limit fixture; no provider call')
        limit = 12 * 1024 * 1024
        ask = lambda layout: S.artifact(None, 'limit-fixture', 'limit-fixture',
                                        {'action': 'artifact', 'revision_id': rev.id, 'format': 'gltf', 'layout': layout})
        with patch.object(S, 'workspace', return_value=ws):
            with self.assertRaises(PlanError) as refused:
                ask('legacy')
            self.assertEqual(refused.exception.code, 'INPUT_LIMIT')
            delivered = ask('compact')
            self.assertEqual(ask(None)['receipt']['artifact_sha256'], delivered['receipt']['artifact_sha256'], 'compact is what is delivered unasked')
        raw = base64.b64decode(delivered['data_base64'])
        self.assertLess(len(raw), limit // 2, 'under half the limit')
        self.assertEqual(delivered['receipt']['artifact_bytes'], len(raw))
        legacy = Path(self.directory.name) / 'limit-legacy.gltf'
        compile_approved_baseline(ws, rev.id, legacy, overwrite=True, gltf_layout='legacy')
        self.assertGreater(legacy.stat().st_size, limit, 'the legacy file of the same version is past the limit')
        document = json.loads(raw)
        self.assertGreater(len(document['nodes']), 7000)
        self.assertEqual(parts(document), parts(json.loads(legacy.read_bytes())), 'and holds the same parts')


if __name__ == '__main__':
    unittest.main(verbosity=2)
