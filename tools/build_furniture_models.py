# -*- coding: utf-8 -*-
"""The real furniture pieces the furnished show may draw (render/furniture-models.mjs).

    python3 tools/build_furniture_models.py --manifest    write public/assets/furniture/manifest.json
    python3 tools/build_furniture_models.py --check       read-only: files, list and limits agree

Eight pieces are Poly Haven models (https://polyhaven.com, every asset CC0-1.0), each taken as its
"1k" glTF from Poly Haven's public API once, by hand. Four are ACS's own (the rows with `made`): a
picture of the piece was generated from ACS's own description, then turned into a 3D file, once,
with open tools; no one else's picture or model was used. All are prepared with glTF-Transform 4.1.1
(tools/prepare_furniture_models.mjs; its header says what to install in a scratch folder; it
is not run in CI). public/assets/furniture/README.txt credits each source. The preparation, per piece, as RECIPES below says:
  * animations removed; the ambient-occlusion texture removed (three.js r160 reads it from a
    second UV set the files do not have); the normal map removed where `normal` is False;
  * nodes flattened and meshes joined, vertices welded, then simplified with meshoptimizer to
    `ratio` of the vertices (1 = not simplified) within `error`;
  * textures resized to at most `texture` px and stored as WebP (EXT_texture_webp);
  * vertex attributes quantized to 16 bits (KHR_mesh_quantization).
No Draco or meshopt compression: their decoders compile WebAssembly, which the page's
Content-Security-Policy does not allow, and the files are small without them.

--manifest records each file's path, byte count, SHA-256, triangle count and source in the list
the page reads. --check writes nothing: it fails when a file is missing, differs from the list,
is not a self-contained binary glTF 2.0, uses an extension the page cannot read, has no CC0
source, or when a piece or the set exceeds its byte or triangle budget.
"""
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT_DIR = os.path.join(ROOT, 'public', 'assets', 'furniture')
MANIFEST_PATH = os.path.join(OUT_DIR, 'manifest.json')
ASSET_ROOT = 'assets/furniture/'
VERSION = 'acs-furniture/1'
LICENSE = 'CC0-1.0'
# extensions three.js r160's GLTFLoader reads without a decoder
ALLOWED_EXTENSIONS = {'KHR_mesh_quantization', 'EXT_texture_webp', 'KHR_materials_emissive_strength',
                      'KHR_texture_transform'}
PIECE_BYTES = 350_000
SET_BYTES = 1_800_000
PIECE_TRIANGLES = 10_000

MADE_LICENSE = 'ACS-own'

# name          the piece's name in furniture-models.mjs
# asset         Poly Haven asset id; authors as Poly Haven lists them
# stands_for    the staging item it is drawn for
# made          instead of asset and authors: the day an ACS piece was made; it is then prepared with
#               its own roughness (`rough`), turned to face +z (`turn`), and its
#               colour corrected (`hue`), faded (`saturation`) and warmed (`tint`)
RECIPES = [
    dict(name='armchair', asset='modern_arm_chair_01', authors=['Vibrant Nordic'],
         stands_for='armchair (and a sofa under 1.3 m)', ratio=0.5, texture=256, normal=True, error=0.01),
    dict(name='dining_chair', asset='dining_chair_02', authors=['James Ray Cock'],
         stands_for='chair', ratio=0.2, texture=256, normal=True, error=0.01),
    dict(name='coffee_long', asset='modern_coffee_table_01', authors=['Amin'],
         stands_for='coffee table, oblong', ratio=1, texture=512, normal=True, error=0.01),
    dict(name='coffee_round', asset='coffee_table_round_01', authors=['Ulan Cabanilla'],
         stands_for='coffee table, near square', ratio=0.8, texture=512, normal=True, error=0.01),
    dict(name='side_table', asset='side_table_01', authors=['James Ray Cock'],
         stands_for='nightstand', ratio=1, texture=256, normal=False, error=0.01),
    dict(name='pendant', asset='modern_ceiling_lamp_01', authors=['James Ray Cock'],
         stands_for='pendant over a dining table', ratio=0.5, texture=256, normal=False, error=0.01),
    dict(name='plant_tall', asset='potted_plant_02', authors=['Rico Cilliers'],
         stands_for='plant, floor standing', ratio=0.12, texture=512, normal=False, error=0.02),
    dict(name='plant_small', asset='potted_plant_04', authors=['James Ray Cock'],
         stands_for='plant, small', ratio=0.4, texture=256, normal=False, error=0.01),
    dict(name='sofa', made='2026-12-24', stands_for='sofa of 1.3 m and more',
         ratio=0.4, texture=512, normal=False, error=0.01, rough=0.92, turn=0, hue=0, tint=[0.72, 0.64, 0.53]),
    dict(name='bed', made='2026-12-24', stands_for='double bed',
         ratio=0.35, texture=512, normal=False, error=0.01, rough=0.9, turn=0, hue=14, saturation=0.25, tint=[0.9, 0.86, 0.8]),
    dict(name='wc', made='2026-12-24', stands_for='WC',
         ratio=0.3, texture=256, normal=False, error=0.01, rough=0.22, turn=0, hue=0),
    dict(name='forklift', made='2026-12-24', stands_for='forklift',
         ratio=0.35, texture=512, normal=False, error=0.01, rough=0.55, turn=-90, hue=0),
]


def read_glb(path):
    """The JSON chunk of a binary glTF 2.0 file, and its total length; raises ValueError."""
    with open(path, 'rb') as f:
        data = f.read()
    if len(data) < 20:
        raise ValueError('too short')
    magic, version, length = struct.unpack_from('<III', data, 0)
    if magic != 0x46546C67 or version != 2 or length != len(data):
        raise ValueError('not a binary glTF 2.0 file')
    chunk_len, chunk_type = struct.unpack_from('<II', data, 12)
    if chunk_type != 0x4E4F534A:
        raise ValueError('first chunk is not JSON')
    return json.loads(data[20:20 + chunk_len].decode('utf-8')), data


def triangles(gltf):
    total = 0
    for mesh in gltf.get('meshes', []):
        for prim in mesh.get('primitives', []):
            if prim.get('mode', 4) != 4:
                continue
            acc = prim.get('indices')
            if acc is None:
                acc = prim['attributes']['POSITION']
            total += gltf['accessors'][acc]['count'] // 3
    return total


def problems_of(gltf):
    out = []
    used = set(gltf.get('extensionsUsed', [])) | set(gltf.get('extensionsRequired', []))
    if used - ALLOWED_EXTENSIONS:
        out.append('extensions the page cannot read: ' + ', '.join(sorted(used - ALLOWED_EXTENSIONS)))
    for kind in ('buffers', 'images'):
        for row in gltf.get(kind, []):
            if 'uri' in row:
                out.append(f'{kind} refer to a file outside the glb')
    if gltf.get('animations'):
        out.append('animations left in')
    return out


def source_of(recipe):
    if 'made' in recipe:
        return {'site': 'ACS', 'made': recipe['made'], 'license': MADE_LICENSE,
                'taken': 'a picture made for ACS, turned into a 3D file'}
    return {
        'site': 'Poly Haven',
        'asset': recipe['asset'],
        'url': 'https://polyhaven.com/a/' + recipe['asset'],
        'authors': recipe['authors'],
        'license': LICENSE,
        'taken': '1k glTF',
    }


def piece_row(recipe):
    path = os.path.join(OUT_DIR, recipe['name'] + '.glb')
    gltf, data = read_glb(path)
    return {
        'name': recipe['name'],
        'path': ASSET_ROOT + recipe['name'] + '.glb',
        'bytes': len(data),
        'sha256': hashlib.sha256(data).hexdigest(),
        'triangles': triangles(gltf),
        'stands_for': recipe['stands_for'],
        'source': source_of(recipe),
        'recipe': {k: recipe[k] for k in ('ratio', 'error', 'texture', 'normal', 'rough', 'turn', 'hue', 'saturation', 'tint') if k in recipe},
    }


def manifest():
    return {
        'version': VERSION,
        'note': 'Presentation only. Poly Haven models, CC0-1.0 (https://polyhaven.com/license), '
                "and ACS's own pieces; prepared by tools/build_furniture_models.py. Not part of any design or its files.",
        'pieces': [piece_row(r) for r in RECIPES],
    }


def check():
    errors = []
    try:
        with open(MANIFEST_PATH, encoding='utf-8') as f:
            listed = json.load(f)
    except (OSError, ValueError) as e:
        return [f'manifest unreadable: {e}']
    names = [r['name'] for r in RECIPES]
    on_disk = sorted(n for n in os.listdir(OUT_DIR) if n.endswith('.glb'))
    if on_disk != sorted(n + '.glb' for n in names):
        errors.append(f'files on disk {on_disk} are not the recipes {sorted(names)}')
    total = 0
    for recipe in RECIPES:
        path = os.path.join(OUT_DIR, recipe['name'] + '.glb')
        try:
            gltf, data = read_glb(path)
        except (OSError, ValueError) as e:
            errors.append(f'{recipe["name"]}: {e}')
            continue
        total += len(data)
        errors += [f'{recipe["name"]}: {p}' for p in problems_of(gltf)]
        if len(data) > PIECE_BYTES:
            errors.append(f'{recipe["name"]}: {len(data)} bytes, over {PIECE_BYTES}')
        if triangles(gltf) > PIECE_TRIANGLES:
            errors.append(f'{recipe["name"]}: {triangles(gltf)} triangles, over {PIECE_TRIANGLES}')
    if total > SET_BYTES:
        errors.append(f'the set is {total} bytes, over {SET_BYTES}')
    if not errors:
        want = manifest()
        if listed != want:
            errors.append('manifest.json is not the one these files make: run --manifest')
    for row in listed.get('pieces', []):
        src = row.get('source') or {}
        own = src.get('license') == MADE_LICENSE and src.get('site') == 'ACS' and src.get('made')
        if not own and (src.get('license') != LICENSE or not str(src.get('url', '')).startswith('https://polyhaven.com/a/')):
            errors.append(f'{row.get("name")}: neither a CC0 Poly Haven source nor a piece of ACS\'s own')
        if not str(row.get('path', '')).startswith(ASSET_ROOT) or '..' in str(row.get('path', '')):
            errors.append(f'{row.get("name")}: unsafe path')
    try:
        with open(os.path.join(OUT_DIR, 'README.txt'), encoding='utf-8') as f:
            readme = f.read()
    except OSError:
        readme = ''
    for recipe in RECIPES:
        if 'made' in recipe:
            if recipe['name'] not in readme or recipe['made'] not in readme:
                errors.append(f'{recipe["name"]}: README.txt does not say how it was made')
        elif recipe['asset'] not in readme or any(a not in readme for a in recipe['authors']):
            errors.append(f'{recipe["name"]}: README.txt does not credit {recipe["asset"]} and its authors')
    return errors


def main(argv):
    if argv == ['--manifest']:
        with open(MANIFEST_PATH, 'w', encoding='utf-8') as f:
            json.dump(manifest(), f, ensure_ascii=False, indent=1)
            f.write('\n')
        print('wrote', os.path.relpath(MANIFEST_PATH, ROOT))
        return 0
    if argv == ['--check']:
        errors = check()
        for e in errors:
            print('✗', e)
        if not errors:
            print(f'✓ {len(RECIPES)} furniture pieces: files, manifest and limits agree')
        return 1 if errors else 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
