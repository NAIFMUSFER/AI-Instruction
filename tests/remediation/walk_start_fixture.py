"""The launch round-5 villa «إطلاق2-فيلا» in both signed-in viewers, for the walk-start test.

fixtures/designer/villa_launch2.building and villa_launch2_model.glb are the designer's
building.json and model.glb of that villa, as the live page fetched them for its viewer
(no user, project or revision id in either). The building, read as an import reads it
(acs_designer_workspace.parsed_building), is approved through the canonical workspace and
compiled by the shipped approved 3D handoff, as the approved model the page shows. No
provider is called; not a construction approval.
"""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
SOURCE = ROOT / 'tests' / 'remediation' / 'fixtures' / 'designer' / 'villa_launch2.building'
MODEL = ROOT / 'tests' / 'remediation' / 'fixtures' / 'designer' / 'villa_launch2_model.glb'


def approved_villa(output):
    from acs_designer_workspace import parsed_building
    from acs_plan_lock_binding import PlanLockWorkspace
    from acs_plan_bridge import existing_geometry_verifier
    from tools.acs_plan_handoff import compile_approved_baseline, verify_compiled_artifact
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    model = parsed_building(SOURCE.read_bytes())
    # Final audit FE-1 (2026-12-08): the designer's stated stair (20 risers, 0.28 m treads,
    # 1.20 m flights) leaves 0.58 m of floor at its foot in the 4.30 m stair room, against
    # 0.85 m, and that now blocks approval (STAIR_ROOM_SHORT). The walk starts in the living
    # room, so the stair's numbers are left to ACS, which draws the code stair that fits.
    for level in model['levels']:
        for room in model['floors'][level['template']]['rooms']:
            if isinstance(room.get('stair'), dict):
                for key in ('risers', 'riser_m', 'tread_m', 'flight_w', 'landing_m'):
                    room['stair'].pop(key, None)
    area = round(sum(room['rect'][2] * room['rect'][3] for level in model['levels'] if level.get('kind') != 'roof'
                     for room in model['floors'][level['template']]['rooms']), 3)
    workspace = PlanLockWorkspace(existing_geometry_verifier)
    revision = workspace.propose(model, brief=f'Total canonical room area {area} square metres.',
                                 requirements=[{'id': 'area', 'metric': 'building_target_area_m2', 'expected': area,
                                                'source': 'requested', 'evidence': str(area)}],
                                 expected_head=None, note='Walk start fixture; no provider call')
    workspace.approve(revision.id, expected_head=revision.id, actor_label='walk-start-test',
                      confirmed=True, acknowledge_concept_only=True)
    artifact = output / 'villa-launch2.gltf'
    for stale in (artifact, Path(str(artifact) + '.receipt.json')):
        if stale.exists():
            stale.unlink()
    receipt = compile_approved_baseline(workspace, revision.id, artifact, overwrite=True)
    assert verify_compiled_artifact(artifact)['ok']
    record = {'revision': revision.id, 'model_hash': revision.model_hash, 'gltf': artifact.name, 'receipt': receipt,
              'source': str(SOURCE.relative_to(ROOT)), 'designer_glb': str(MODEL.relative_to(ROOT)),
              'building': json.loads(SOURCE.read_text(encoding='utf-8')),
              # the approved version's own model, as its «model» file carries it (the same handoff
              # the server reads), which the page hands the approved viewer for its rooms'
              # furniture (options.loadBuilding)
              'model': workspace.handoff(revision.id)['building']}
    (output / 'walk-start-fixture.json').write_text(json.dumps(record, ensure_ascii=False), encoding='utf-8')
    return record


if __name__ == '__main__':
    print('walk start fixture:', approved_villa(sys.argv[1])['revision'])
