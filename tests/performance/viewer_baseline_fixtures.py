"""Approved artifacts for the viewer baseline (tests/performance/viewer_baseline.cjs).

Deterministic synthetic inputs, never evidence of provider or generation quality.
Each goes through the real canonical approval, geometry verifier and compiler
handoff, like tests/remediation/realism_fixtures.py. No provider call, no account.

    python tests/performance/viewer_baseline_fixtures.py OUT_DIR APARTMENT_MODEL.json

villa        the owner's approved villa, its two stairs up to the roof
             (tests/remediation/fixtures/geometry/owner_villa_plan.json)
apartments   the visitor page's own example building, as that page exports it
             (core/local-apartment.mjs apartmentSample, with the roof the page adds):
             three equal storeys of two flats
warehouse    a synthetic racked warehouse of more than 1200 drawn parts

For each: <kind>.gltf (the approved artifact as the server compiles it),
<kind>.model.json (the approved model, the visitor engine's input) and one row in
fixtures.json with the counts of model elements and of drawn parts.
"""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests' / 'remediation'))
from acs_plan_lock_binding import PlanLockWorkspace
from acs_plan_bridge import existing_geometry_verifier
from tools.acs_plan_handoff import compile_approved_baseline, verify_compiled_artifact
from tools.acs_plan_review_packet import build_review_packet
import realism_fixtures


def rooms_of(model):
    return [room for level in model['levels'] for room in model['floors'][level['template']]['rooms']]


def element_count(model):
    """What the model states, counted once per storey it stands on: rooms, openings,
    objects, racks, docks, lanes, stations, points and the site's features."""
    count = {'rooms': 0, 'doors': 0, 'windows': 0, 'objects': 0, 'racks': 0, 'docks': 0, 'lanes': 0,
             'stations': 0, 'points': 0, 'site_features': len((model.get('site') or {}).get('features') or [])}
    for room in rooms_of(model):
        count['rooms'] += 1
        count['doors'] += len(room.get('doors') or [])
        count['windows'] += len(room.get('windows') or [])
        count['objects'] += sum(int(obj.get('count') or 1) for obj in room.get('objects') or [])
        for key in ('racks', 'docks', 'lanes', 'stations', 'points'):
            count[key] += len(room.get(key) or [])
    count['total'] = sum(count.values())
    return count


def dense_warehouse():
    """A 96 x 64 m racked hall on a 120 x 80 m plot: nine blocks of pallet racking,
    a forklift lane between them and a dispatch bay with six docks."""
    light = lambda w, d: [{'id': 'ceiling_light', 'type': 'light', 'x': w / 2, 'z': d / 2}]
    racks = []
    for row in range(3):
        for col in range(3):
            racks.append({'id': 'rack_%d_%d' % (row, col), 'kind': 'pallet', 'x': 3 + col * 26, 'z': 3 + row * 20,
                          'w': 20, 'd': 16, 'dir': 'z', 'rows': 4, 'depth': 1.1, 'bay': 2.7, 'aisle': 3.4, 'levels': 4, 'h': 9})
    lanes = [{'id': 'lane_%d' % col, 'kind': 'forklift', 'x': 23.5 + col * 26, 'z': 0, 'w': 2.5, 'd': 64, 'dir': 'z'} for col in range(2)]
    rooms = [
        {'id': 'storage', 'name': 'التخزين', 'role': 'storage', 'rect': [0, 0, 80, 64], 'walls': ['N', 'S', 'W'],
         'doors': [], 'windows': [], 'racks': racks, 'lanes': lanes, 'docks': [], 'stations': [], 'points': light(80, 64)},
        {'id': 'dispatch', 'name': 'الشحن', 'role': 'outbound', 'rect': [80, 0, 16, 64], 'walls': ['N', 'S', 'E'],
         'doors': [], 'windows': [], 'racks': [], 'lanes': [],
         'docks': [{'id': 'dock_e', 'edge': 'E', 'offset': 6, 'width': 3.6, 'height': 4.2, 'count': 6, 'pitch': 9}],
         'stations': [], 'points': light(16, 64)},
    ]
    return {'meta': {'type': 'warehouse', 'name': 'Synthetic racked warehouse 96 x 64 m'},
            'site': {'w': 120, 'd': 80}, 'wall_h': 10.5, 'wall_t': 0.25, 'floor_height': 11,
            'levels': [{'index': 0, 'template': 'ground', 'elevation': 0}], 'floors': {'ground': {'rooms': rooms}}}


def area_requirement(model):
    area = sum(room['rect'][2] * room['rect'][3] for room in rooms_of(model))
    return ('Synthetic total canonical room area %s square metres.' % area,
            [{'id': 'area', 'metric': 'building_target_area_m2', 'expected': area, 'source': 'requested', 'evidence': str(area)}])


def width_requirement(model):
    width = model['site']['w']
    return ('Plot width %g metres.' % width,
            [{'id': 'w', 'metric': 'site_width_m', 'expected': float(width), 'source': 'requested', 'evidence': '%g' % width}])


def record(out, kind, title, model, brief, requirements):
    ws, rev = realism_fixtures.approve(model, brief, requirements, 'Viewer baseline fixture; no provider call')
    file = out / (kind + '.gltf')
    receipt = compile_approved_baseline(ws, rev.id, file, overwrite=True)
    assert verify_compiled_artifact(file)['ok']
    document = json.loads(file.read_text(encoding='utf-8'))
    (out / (kind + '.model.json')).write_text(json.dumps(model, ensure_ascii=False), encoding='utf-8')
    projections = json.loads(build_review_packet(ws, rev.id)['payload_json'])['projections']
    return {'kind': kind, 'title': title, 'revision': rev.id, 'model_hash': rev.model_hash, 'receipt': receipt,
            'gltf': file.name, 'model': kind + '.model.json', 'projections': projections,
            'levels': len(model['levels']), 'elements': element_count(model),
            'drawn_parts': len(document['nodes']), 'materials': len(document['materials']),
            'claim': 'deterministic synthetic artifact; no provider call'}


def main(out, apartment_model):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    villa = realism_fixtures.owner_villa()
    brief, requirements = width_requirement(villa)
    # Review 2026-12-01 (#7): its maid's room (1.95 m) is approved with the owner's own acceptance.
    from acs_residential_access import accept
    brief, requirements, _ = accept(brief, requirements, villa, 'ROOM_TOO_NARROW', ['level_0', 'level_0_maid_1'])
    records = [record(out, 'villa', 'فيلا بدرجين إلى السطح', villa, brief, requirements)]
    apartments = json.loads(Path(apartment_model).read_text(encoding='utf-8'))
    records.append(record(out, 'apartments', 'عمارة شقق متكررة', apartments, *width_requirement(apartments)))
    warehouse = dense_warehouse()
    records.append(record(out, 'warehouse', 'مستودع كثيف', warehouse, *area_requirement(warehouse)))
    (out / 'fixtures.json').write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps([{key: row[key] for key in ('kind', 'revision', 'levels', 'drawn_parts', 'materials')}
                      | {'elements': row['elements']['total']} for row in records]))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
