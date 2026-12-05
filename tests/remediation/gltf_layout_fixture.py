"""Both file layouts of the same models, for tests/remediation/test_gltf_layout_loader.mjs.

    python tests/remediation/gltf_layout_fixture.py OUT_DIR

approved   the delivery villa, approved through the canonical workspace and compiled by
           the approved 3D handoff once per layout: one approved version, two files
repeated   three equal storeys (test_gltf_compact_layout.repeated_building), compiled raw
owner      the owner's villa plan with its site and two stair rooms, compiled raw

Writes OUT_DIR/<name>.<layout>.gltf and OUT_DIR/layouts.json, one row per model:
{name, revision, receipts: {layout: receipt}, files: {layout: file name}}.
Deterministic synthetic inputs; no provider call, no account.
"""
from contextlib import redirect_stdout
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests' / 'remediation'))

LAYOUTS = ('legacy', 'compact')


def main(out):
    import acs_compiler as C
    from tools.acs_plan_handoff import compile_approved_baseline, verify_compiled_artifact
    from tools.generate_delivery_fixtures import fixtures
    import realism_fixtures
    from test_gltf_compact_layout import repeated_building
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    # The compiler reports its object counts on stdout; this script's own output is the file.
    with redirect_stdout(sys.stderr):
        model = fixtures()['villa']
        area = sum(room['rect'][2] * room['rect'][3] for level in model['levels']
                   for room in model['floors'][level['template']]['rooms'])
        ws, rev = realism_fixtures.approve(
            model, 'Synthetic total canonical room area %s square metres.' % area,
            [{'id': 'area', 'metric': 'building_target_area_m2', 'expected': area, 'source': 'requested', 'evidence': str(area)}],
            'File layout fixture; no provider call')
        row = {'name': 'approved', 'revision': rev.id, 'receipts': {}, 'files': {}}
        for layout in LAYOUTS:
            file = out / ('approved.%s.gltf' % layout)
            row['receipts'][layout] = compile_approved_baseline(ws, rev.id, file, overwrite=True, gltf_layout=layout)
            assert verify_compiled_artifact(file, row['receipts'][layout])['ok']
            row['files'][layout] = file.name
        rows.append(row)
        for name, raw in (('repeated', repeated_building()), ('owner', realism_fixtures.owner_villa())):
            row = {'name': name, 'revision': None, 'receipts': {}, 'files': {}}
            for layout in LAYOUTS:
                file = out / ('%s.%s.gltf' % (name, layout))
                C.compile_building(json.loads(json.dumps(raw)), str(file), gltf_layout=layout)
                row['files'][layout] = file.name
            rows.append(row)
    (out / 'layouts.json').write_text(json.dumps(rows, ensure_ascii=False), encoding='utf-8')


if __name__ == '__main__':
    main(sys.argv[1])
