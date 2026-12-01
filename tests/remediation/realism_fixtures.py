"""An exact approved courtyard villa with a central pool, for the realism tests.

Deterministic synthetic input, never evidence of provider or generation quality.
It goes through the real canonical approval, geometry verifier and compiler
handoff like approved_viewer_fixtures.py: a single-storey villa of 18 x 24 m
on a 25 x 36 m plot, its rooms in a ring around a courtyard that holds a pool,
planted beds and paving, with gardens, a deck and a driveway outside, and the
canonical flat roof level.

The second record is the owner's approved villa (fixtures/geometry/owner_villa_plan.json,
the live journey's V1: room names, openings, site and stair parts, nothing personal)
with its default roof and a ceiling light in every room, as the live V1 carries them.
Its entrance door is set back 2.25 m behind the majlis, beside a tree planter.

    python tests/remediation/realism_fixtures.py OUT_DIR
"""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from acs_plan_lock_binding import PlanLockWorkspace
from acs_plan_bridge import existing_geometry_verifier
from tools.acs_plan_handoff import compile_approved_baseline, verify_compiled_artifact
from acs_roof import add_flat_roof_level, with_default_roof
from tools.acs_plan_review_packet import build_review_packet


def door(id_, edge, offset, width=1.0, material='wood'):
    return {'id': id_, 'edge': edge, 'offset': offset, 'width': width, 'height': 2.2, 'material': material}


def window(id_, edge, offset, width=1.6, sill=0.9, height=1.5):
    return {'id': id_, 'edge': edge, 'offset': offset, 'width': width, 'height': height, 'sill': sill}


def room(id_, name, role, rect, doors=(), windows=()):
    return {'id': id_, 'name': name, 'role': role, 'rect': rect, 'walls': ['N', 'S', 'W', 'E'],
            'doors': list(doors), 'windows': list(windows),
            'points': [{'id': 'ceiling_light', 'type': 'light', 'x': rect[2] / 2, 'z': rect[3] / 2}]}


def courtyard_villa():
    # Plot x 0..25 (west to east), z 0..36 (north to south); street to the north.
    # Building x 3.5..21.5, z 6..30; open courtyard x 8.5..16.5, z 14..23.
    rooms = [
        room('majlis', 'المجلس', 'majlis', [3.5, 6, 7, 8], [door('majlis_hall', 'E', 4)],
             [window('majlis_n', 'N', 3.5, 2.4), window('majlis_w', 'W', 4)]),
        room('hall', 'المدخل', 'entrance', [10.5, 6, 4, 8],
             [door('entry', 'N', 2, 1.4), door('hall_court', 'S', 2, 1.6, 'glass')], []),
        room('dining', 'الطعام', 'dining', [14.5, 6, 7, 8], [door('dining_hall', 'W', 4)],
             [window('dining_n', 'N', 3.5, 2.4), window('dining_e', 'E', 4)]),
        room('living', 'الصالة', 'living', [3.5, 14, 5, 9], [door('living_court', 'E', 4.5, 2.4, 'glass')],
             [window('living_w', 'W', 4.5, 2.4)]),
        room('kitchen', 'المطبخ', 'kitchen', [16.5, 14, 5, 9], [door('kitchen_court', 'W', 4.5, 1.2, 'glass')],
             [window('kitchen_e', 'E', 4.5, 2)]),
        room('family', 'جلسة العائلة', 'living', [3.5, 23, 9, 7], [door('family_court', 'N', 6.5, 2.4, 'glass')],
             [window('family_s', 'S', 4.5, 2.4), window('family_w', 'W', 3.5)]),
        room('master', 'غرفة النوم الرئيسية', 'bedroom', [12.5, 23, 9, 7], [door('master_court', 'N', 2.5, 1.2, 'glass')],
             [window('master_s', 'S', 4.5, 2.4), window('master_e', 'E', 3.5)]),
    ]
    features = [
        {'id': 'court', 'name': 'الفناء', 'role': 'paving', 'rect': [8.5, 14, 8, 9]},
        {'id': 'pool', 'name': 'مسبح', 'role': 'pool', 'rect': [9.5, 16, 6, 4], 'depth': 1.5},
        {'id': 'bed_w', 'name': 'حوض زرع', 'role': 'garden', 'rect': [9, 20.6, 2.2, 1.8]},
        {'id': 'bed_e', 'name': 'حوض زرع', 'role': 'garden', 'rect': [13.8, 20.6, 2.2, 1.8]},
        {'id': 'front_garden', 'name': 'الحديقة الأمامية', 'role': 'garden', 'rect': [0.5, 0.5, 9, 5]},
        {'id': 'drive', 'name': 'ممر السيارات', 'role': 'paving', 'rect': [15, 0.5, 7, 5.5]},
        {'id': 'walk', 'name': 'ممر المدخل', 'role': 'paving', 'rect': [11.5, 0.5, 2, 5.5]},
        {'id': 'side_garden', 'name': 'حديقة جانبية', 'role': 'garden', 'rect': [22, 6, 2.5, 24]},
        {'id': 'back_garden', 'name': 'الحديقة الخلفية', 'role': 'garden', 'rect': [0.5, 31, 13, 4.5]},
        {'id': 'deck', 'name': 'جلسة خارجية', 'role': 'deck', 'rect': [14, 31, 9, 4.5]},
        # As an owner's plan states them: a tree planter and a walk inside the back
        # garden (drawn under its lawn by the compiler), and a parking bay on the drive.
        {'id': 'planter_back', 'name': 'حوض أشجار', 'role': 'garden', 'rect': [1, 31.6, 5, 3.4], 'trees': 4},
        {'id': 'garden_path', 'name': 'ممشى الحديقة', 'role': 'paving', 'rect': [7.5, 31, 1.2, 4.5]},
        {'id': 'parking_1', 'name': 'موقف سيارة 1', 'kind': 'parking', 'rect': [15.5, 0.6, 3, 5.2]},
        {'id': 'gate', 'name': 'بوابة سيارات', 'role': 'gate', 'edge': 'N', 'x': 18.5, 'width': 4.5},
    ]
    return {'meta': {'type': 'residential', 'name': 'Synthetic courtyard villa with a central pool'},
            'site': {'w': 25, 'd': 36, 'features': features},
            'wall_h': 3.6, 'wall_t': 0.25, 'floor_height': 3.8,
            'levels': [{'index': 0, 'template': 'ground', 'elevation': 0}],
            'floors': {'ground': {'rooms': rooms}}}


OWNER_VILLA = ROOT / 'tests' / 'remediation' / 'fixtures' / 'geometry' / 'owner_villa_plan.json'


def owner_villa():
    model = json.loads(OWNER_VILLA.read_text(encoding='utf-8'))
    for level in model['levels']:
        for r in model['floors'][level['template']]['rooms']:
            r.setdefault('points', []).append({'id': 'ceiling_light', 'type': 'light', 'x': r['rect'][2] / 2, 'z': r['rect'][3] / 2})
    model, _, reason = with_default_roof(model, 1.0)   # «دروة السطح 1.00 م» as approved
    assert reason is None, reason
    return model


def approve(model, brief, requirements, note):
    ws = PlanLockWorkspace(existing_geometry_verifier)
    rev = ws.propose(model, brief=brief, requirements=requirements, expected_head=None, note=note)
    review = ws.review(rev.id)
    if not review['can_approve']:
        raise SystemExit(json.dumps(review, ensure_ascii=False)[:2000])
    ws.approve(rev.id, expected_head=rev.id, actor_label='synthetic-render-test', confirmed=True,
               acknowledge_concept_only=True)
    return ws, rev


def record(ws, rev, out, kind, roof):
    file = out / (kind + '.gltf')
    receipt = compile_approved_baseline(ws, rev.id, file, overwrite=True)
    assert verify_compiled_artifact(file)['ok']
    # The review packet's level projections, as the workspace hands them to the viewer
    # (room names, and the site as the approved model states it).
    projections = json.loads(build_review_packet(ws, rev.id)['payload_json'])['projections']
    return {'kind': kind, 'revision': rev.id, 'model_hash': rev.model_hash, 'receipt': receipt,
            'gltf': file.name, 'canonical_roof': roof, 'projections': projections,
            'claim': 'deterministic synthetic artifact; no provider call'}


def main(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    model = courtyard_villa()
    # The requirement is the occupied room area, counted before the roof level is added.
    area = sum(r['rect'][2] * r['rect'][3] for level in model['levels'] for r in model['floors'][level['template']]['rooms'])
    model, roof = add_flat_roof_level(model)
    ws, rev = approve(model, 'Synthetic total canonical room area %s square metres.' % area,
                      [{'id': 'area', 'metric': 'building_target_area_m2', 'expected': area,
                        'source': 'requested', 'evidence': str(area)}], 'Deterministic presentation fixture; no provider call')
    records = [record(ws, rev, out, 'courtyard-villa', roof)]
    villa = owner_villa()
    width = villa['site']['w']
    brief, requirements = 'Plot width %g metres.' % width, [
        {'id': 'w', 'metric': 'site_width_m', 'expected': float(width), 'source': 'requested', 'evidence': '%g' % width}]
    # Review 2026-12-01 (#7): its maid's room (1.95 m) is approved with the owner's own acceptance.
    from acs_residential_access import accept
    brief, requirements, _ = accept(brief, requirements, villa, 'ROOM_TOO_NARROW', ['level_0', 'level_0_maid_1'])
    ws, rev = approve(villa, brief, requirements, 'The owner villa fixture as approved; no provider call')
    records.append(record(ws, rev, out, 'owner-villa', True))
    (out / 'realism-fixtures.json').write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps([{'kind': row['kind'], 'revision': row['revision'], 'hash': row['model_hash']} for row in records]))


if __name__ == '__main__':
    main(sys.argv[1])
