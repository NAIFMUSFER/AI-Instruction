"""The approved artifact of a real designer villa with its stair, for the walk test.

The ACS Designer's pilot villa (tests/remediation/fixtures/designer/villa_pilot.building,
three storeys, one stair room stacked on each) read exactly as an import reads it
(acs_designer_workspace.parsed_building), approved through the canonical workspace and
compiled by the approved 3D handoff. No provider call; not a construction approval.
"""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def approved_villa(output):
    from acs_designer_workspace import parsed_building
    from acs_plan_lock_binding import PlanLockWorkspace
    from acs_plan_bridge import existing_geometry_verifier
    from tools.acs_plan_handoff import compile_approved_baseline, verify_compiled_artifact
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    raw = (ROOT / 'tests' / 'remediation' / 'fixtures' / 'designer' / 'villa_pilot.building').read_bytes()
    model = parsed_building(raw)
    area = round(sum(room['rect'][2] * room['rect'][3] for level in model['levels']
                     for room in model['floors'][level['template']]['rooms']), 3)
    workspace = PlanLockWorkspace(existing_geometry_verifier)
    revision = workspace.propose(model, brief=f'Total canonical room area {area} square metres.',
                                 requirements=[{'id': 'area', 'metric': 'building_target_area_m2', 'expected': area,
                                                'source': 'requested', 'evidence': str(area)}],
                                 expected_head=None, note='Walk stairs fixture; no provider call')
    review = workspace.review(revision.id)
    assert review['can_approve'], review
    workspace.approve(revision.id, expected_head=revision.id, actor_label='walk-stairs-test',
                      confirmed=True, acknowledge_concept_only=True)
    artifact = output / 'villa-stairs.gltf'
    for stale in (artifact, Path(str(artifact) + '.receipt.json')):
        if stale.exists():
            stale.unlink()
    receipt = compile_approved_baseline(workspace, revision.id, artifact, overwrite=True)
    assert verify_compiled_artifact(artifact)['ok']
    record = {'revision': revision.id, 'model_hash': revision.model_hash, 'gltf': artifact.name,
              'source': 'tests/remediation/fixtures/designer/villa_pilot.building'}
    (output / 'walk-stairs-fixture.json').write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')
    return record


if __name__ == '__main__':
    print(json.dumps(approved_villa(sys.argv[1]), ensure_ascii=False))
