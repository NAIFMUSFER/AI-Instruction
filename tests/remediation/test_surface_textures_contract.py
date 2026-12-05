# -*- coding: utf-8 -*-
"""The photographed surfaces of the visitor's 3D view (owner 2026-12-05) and their contract.

The page may learn an image's address from one place only: acs_pbr.json →
texture_policy.local_texture_sets. This proves, by running the real checker and the real
contract module:

  a) the repository as committed passes tools/build_surface_textures.py --check;
  b) every listed image is accepted by acs_pbr.texture_path_ok, and a well-shaped path that is
     not listed, a remote address and a path that climbs out of the folder are still refused;
  c) every set is a CC0 ambientCG photogrammetry asset, has both sizes of its colour image, and
     exactly one set answers each generated pattern for each kind of building;
  d) the most any building can ask for fits the phone and desktop download budgets;
  e) the list the page fetches (manifest.json) carries addresses and sizes only, and the loader
     names no remote address;
  f) the checker fails, on a copy, for each thing it exists to catch: a missing image, a changed
     image, an image nobody listed, a stale manifest, a budget exceeded, a licence changed.

Not pytest — a plain script: python3 tests/remediation/test_surface_textures_contract.py
"""
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)

import acs_pbr as P                                               # noqa: E402

_spec = importlib.util.spec_from_file_location(
    'build_surface_textures', os.path.join(ROOT, 'tools', 'build_surface_textures.py'))
B = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(B)

p = [0]
f = [0]


def chk(name, cond, detail=''):
    if cond:
        p[0] += 1
        print('  ✓ %s' % name)
    else:
        f[0] += 1
        print('  ✗ %s%s' % (name, ('  — %s' % detail) if detail else ''))


def quiet_check():
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = B.check()
    return code, out.getvalue()


POLICY = P.SPEC['texture_policy']
SETS = POLICY['local_texture_sets']

print('== a · the committed images, contract and list agree ==')
code, text = quiet_check()
chk('tools/build_surface_textures.py --check passes on the repository', code == 0, text.strip())
chk('the contract lists photographed sets', len(SETS) >= 4, str(len(SETS)))

print('\n== b · only a listed image has an address the page may use ==')
listed = [rec['path'] for s in SETS for by_kind in s['maps'].values() for rec in by_kind.values()]
chk('every listed image is accepted by the contract module',
    listed and all(P.texture_path_ok(x)['ok'] is True for x in listed))
for bad in ('assets/materials/brick.png', 'assets/materials/tile-color-2k.jpg',
            'https://ambientcg.com/get?file=Tiles028_1K-JPG.zip', '//ambientcg.com/x.jpg',
            'assets/materials/../../.env', 'assets/materials/manifest.json', ''):
    chk('refused: %r' % bad[:44], P.texture_path_ok(bad)['ok'] is False)
chk('textures stay local-only with no remote scheme',
    POLICY['local_only'] is True and POLICY['remote_texture_allowed'] is False
    and POLICY['allowed_schemes'] == [] and POLICY['allowed_asset_root'] == 'assets/materials/')
chk('a missing image falls back to the generated pattern',
    POLICY['missing_texture_fallback'] == 'PROCEDURAL_PBR')
chk('the photographs load after the first frame, in the visitor shell on a hardware renderer',
    POLICY['load_after_first_frame'] is True
    and POLICY['applies_in'] == 'VISITOR_SHELL_ON_HARDWARE_RENDERER')

print('\n== c · what the sets are ==')
for s in SETS:
    chk('%s: CC0 ambientCG photogrammetry, both sizes of its colour image' % s['id'],
        s['license'] == 'CC0-1.0' and s['source'] == 'ambientCG' and s['asset_id']
        and s['creation_method'] == 'PBRPhotogrammetry'
        and all('base_color' in s['maps'].get(size, {}) for size in ('1024', '512'))
        and s['tile_size_source'] in ('ambientCG', 'estimate')
        and len(s['tile_size_m']) == 2 and all(v > 0 for v in s['tile_size_m']))
patterns = sorted({s['replaces']['pattern'] for s in SETS})
chk('the contract carries no address (it is copied whole into the page\'s quality layer)',
    '://' not in json.dumps(POLICY))
with io.open(os.path.join(ROOT, 'public', 'assets', 'materials', 'README.txt'), encoding='utf-8') as fh:
    readme = fh.read()
chk('the folder\'s README names every asset, its source and the CC0 licence',
    all(s['asset_id'] in readme for s in SETS) and 'ambientcg.com' in readme and 'CC0' in readme
    and 'EMPTY' not in readme)
chk('the sets stand in for the patterns the visitor shell shows',
    patterns == ['paving', 'plaster', 'tile', 'wood'], str(patterns))


def answers(pattern, building):
    out = []
    for s in SETS:
        rule = s['replaces']
        if rule['pattern'] != pattern:
            continue
        if 'only_building_types' in rule and building not in rule['only_building_types']:
            continue
        if building in rule.get('except_building_types', []):
            continue
        out.append(s['id'])
    return out


for building in ('villa', 'apartments', 'warehouse', ''):
    chk('one set per pattern for a %s building' % (building or 'typeless'),
        all(len(answers(pat, building)) == 1 for pat in patterns),
        str({pat: answers(pat, building) for pat in patterns}))
chk('a warehouse floor is concrete and a dwelling floor is tile',
    answers('tile', 'warehouse') == ['concrete-floor'] and answers('tile', 'villa') == ['tile'])

print('\n== d · download budgets ==')
for tier, building, total, budget in B.budget_report(POLICY):
    chk('%s tier, %s building: %d of %d bytes' % (tier, building, total, budget), 0 < total <= budget)
chk('the budgets are the ones promised: 1.5 MB on a phone, 4 MB on a desktop',
    POLICY['download_budget_bytes'] == {'phone': 1500000, 'desktop': 4000000})

print('\n== e · what the page is given ==')
with io.open(os.path.join(ROOT, 'public', 'assets', 'materials', 'manifest.json'), encoding='utf-8') as fh:
    manifest = json.load(fh)
manifest_paths = sorted(rec['path'] for s in manifest['sets'] for by_kind in s['maps'].values()
                        for rec in by_kind.values())
chk('the manifest names exactly the listed images', manifest_paths == sorted(listed))
chk('the manifest carries no hash and no source address',
    'sha256' not in json.dumps(manifest) and 'http' not in json.dumps(manifest))
with io.open(os.path.join(ROOT, 'public', 'app', 'render', 'surface-textures.mjs'), encoding='utf-8') as fh:
    loader = fh.read()
chk('the loader names no remote address and fetches only the manifest',
    'http' not in loader and loader.count('fetch(') == 1 and "'assets/materials/manifest.json'" in loader)
_literal = re.search(r'const SAFE_PATH=/(.+)/;', loader)
_loader_pattern = _literal.group(1).replace('\\/', '/') if _literal else None
PROBES = listed + ['assets/materials/brick.png', 'assets/materials/a.webp', 'assets/materials/x.svg',
                   'assets/materials/../x.jpg', 'assets/materials/sub/x.jpg', 'assets/other/x.jpg',
                   '/assets/materials/x.jpg', 'https://example.test/assets/materials/x.jpg',
                   'assets/materials/x.jpg?y=1', 'assets/materials/' + 'a' * 90 + '.jpg', 'assets/materials/.jpg']
chk('the loader accepts image paths of the contract shape only (and no .hdr)',
    _loader_pattern is not None
    and all((re.match(_loader_pattern, x) is not None) == (re.match(POLICY['safe_asset_pattern'], x) is not None)
            for x in PROBES)
    and re.match(_loader_pattern, 'assets/materials/sky.hdr') is None,
    str(_loader_pattern))

print('\n== f · the checker catches what it exists to catch (on a copy) ==')
REAL = (B.ROOT, B.OUT_DIR, B.SPEC_PATH, B.MANIFEST_PATH)


def on_copy(change):
    """Run check() against a temporary copy of the contract and the image folder after `change`."""
    tmp = tempfile.mkdtemp(prefix='acs-surface-')
    try:
        out_dir = os.path.join(tmp, 'public', 'assets', 'materials')
        shutil.copytree(REAL[1], out_dir)
        shutil.copy(REAL[2], os.path.join(tmp, 'acs_pbr.json'))
        B.ROOT, B.OUT_DIR = tmp, out_dir
        B.SPEC_PATH, B.MANIFEST_PATH = os.path.join(tmp, 'acs_pbr.json'), os.path.join(out_dir, 'manifest.json')
        change(tmp, out_dir)
        return quiet_check()
    finally:
        B.ROOT, B.OUT_DIR, B.SPEC_PATH, B.MANIFEST_PATH = REAL
        shutil.rmtree(tmp, ignore_errors=True)


def edit_spec(tmp, mutate):
    path = os.path.join(tmp, 'acs_pbr.json')
    with io.open(path, encoding='utf-8') as fh:
        spec = json.load(fh)
    mutate(spec['texture_policy'])
    with io.open(path, 'w', encoding='utf-8') as fh:
        fh.write(json.dumps(spec, indent=1, ensure_ascii=False) + '\n')


def flip_byte(tmp, out_dir):
    path = os.path.join(out_dir, 'wood-color-512.jpg')
    with open(path, 'rb') as fh:
        blob = bytearray(fh.read())
    blob[len(blob) // 2] ^= 0xFF
    with open(path, 'wb') as fh:
        fh.write(bytes(blob))


def unlisted(tmp, out_dir):
    shutil.copy(os.path.join(out_dir, 'wood-color-512.jpg'), os.path.join(out_dir, 'brick-color-512.jpg'))


def stale_manifest(tmp, out_dir):
    with io.open(os.path.join(out_dir, 'manifest.json'), 'a', encoding='utf-8') as fh:
        fh.write(' ')


code, text = on_copy(lambda tmp, out_dir: None)
chk('an untouched copy passes', code == 0, text.strip())
CASES = [
    ('a missing image', lambda tmp, out_dir: os.remove(os.path.join(out_dir, 'tile-normal-512.jpg')), 'missing '),
    ('one changed byte in an image', flip_byte, 'differs from the contract'),
    ('an image nobody listed', unlisted, 'not listed in the contract'),
    ('a manifest the contract does not produce', stale_manifest, 'manifest.json is not what'),
    ('a manifest that is gone', lambda tmp, out_dir: os.remove(os.path.join(out_dir, 'manifest.json')), 'missing '),
    ('a phone budget the sets exceed',
     lambda tmp, out_dir: edit_spec(tmp, lambda pol: pol['download_budget_bytes'].update(phone=500000)),
     'over the 500000-byte budget'),
    ('a set whose licence is not CC0',
     lambda tmp, out_dir: edit_spec(tmp, lambda pol: pol['local_texture_sets'][0].update(license='CC-BY-4.0')),
     'licence or source'),
    ('a path outside the folder',
     lambda tmp, out_dir: edit_spec(tmp, lambda pol: pol['local_texture_sets'][0]['maps']['512']['base_color']
                                    .update(path='assets/materials/../../index.html')),
     'not a safe asset path'),
]
for name, change, needle in CASES:
    code, text = on_copy(change)
    chk('fails for ' + name, code == 1 and needle in text, text.strip()[-160:])
code, text = quiet_check()
chk('the repository itself is untouched by those copies', code == 0, text.strip())

print('\n' + '─' * 62)
print('SURFACE TEXTURES CONTRACT: %d passed, %d failed' % (p[0], f[0]))
sys.exit(1 if f[0] else 0)
