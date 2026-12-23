# -*- coding: utf-8 -*-
"""Prepare the photographed surface images the visitor's 3D view loads after its first frame.

    python3 tools/build_surface_textures.py SOURCE_DIR     prepare the images, list them in acs_pbr.json
    python3 tools/build_surface_textures.py --manifest     write the browser's list from acs_pbr.json
    python3 tools/build_surface_textures.py --check        read-only: images, contract and list agree

SOURCE_DIR holds one folder per ambientCG asset named in RECIPES, each with the two files taken
unchanged from that asset's "1K-JPG" archive: color.jpg (<asset>_1K-JPG_Color.jpg) and normal_gl.jpg
(<asset>_1K-JPG_NormalGL.jpg). The archives are not in the repository and this tool does not download
them; nothing in CI runs it. It is kept so that anyone can see, and repeat, how the committed images
were made.

What it does to each asset:
  * colour: every pixel is multiplied by one number per channel so that the image's mean colour equals
    the mean colour of the generated pattern it replaces (TARGET below, measured from the running
    page). The surface keeps the brightness and tint the viewer already shows; only its detail becomes
    a photograph. Then it is saved at 1024 px and at 512 px on its longer side.
    A recipe marked `one_hue` keeps the photograph's light and dark only and gives every pixel the
    target's hue: the photographed floor tile carries yellow and blue patches that read as stains
    wherever the surface is drawn in mid-tones (the underside of a slab seen from the room below).
    A recipe marked `uncracked` first loses the photograph's hairline cracks (_uncracked).
  * normal map: resized, each pixel's vector brought back to unit length, saved at the same two sizes.

It writes public/assets/materials/<set>-<map>-<size>.jpg and records them (paths, byte counts,
SHA-256) in acs_pbr.json under texture_policy.local_texture_sets, the one place the page is allowed to
learn an image's address from. --manifest then writes public/assets/materials/manifest.json, the small
copy of that list the page fetches (the full contract script is not loaded for a visitor). --check
writes nothing: it fails when an image is missing, differs from its recorded hash, is not listed, has
an unsafe path or no CC0 source, when a building's sets would exceed a device tier's download budget,
or when the manifest is not the one the contract produces. CI runs --check.

A JPEG encoder's output depends on the Pillow and libjpeg versions, so the committed files and the
hashes in acs_pbr.json are the authority, not a re-run of this tool.
"""
import hashlib
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT_DIR = os.path.join(ROOT, 'public', 'assets', 'materials')
SPEC_PATH = os.path.join(ROOT, 'acs_pbr.json')
ASSET_ROOT = 'assets/materials/'
MANIFEST_PATH = os.path.join(OUT_DIR, 'manifest.json')
IMAGE_SUFFIXES = ('.jpg', '.jpeg', '.png', '.webp', '.hdr')
SIZES = (1024, 512)
LICENSE = 'CC0-1.0'

# id            the set's name and its file prefix
# asset         ambientCG asset id
# method        how ambientCG made it (its own field `creationMethod`)
# replaces      the generated pattern this set stands in for (core/viewer.js TEX_GEN, or the visitor's
#               ground paving), and for which building types
# tile_m        real size of one repeat, metres (x, y). `size_source` says whether ambientCG states it
#               or it is our estimate from what the picture shows.
# target        mean sRGB colour the colour image is brought to
# normal        False where the surface is smooth and its normal map would only cost bytes (a power-
#               floated warehouse floor: the photograph's normal map is 1 MB of aggregate noise)
RECIPES = [
    {'id': 'paving', 'asset': 'PavingStones099', 'method': 'PBRPhotogrammetry',
     'replaces': {'pattern': 'paving'},
     'tile_m': [2.0, 2.0], 'size_source': 'ambientCG',
     'target': [155.6, 149.6, 134.6], 'normal_scale': 1.0, 'priority': 1},
    {'id': 'plaster', 'asset': 'PaintedPlaster017', 'method': 'PBRPhotogrammetry',
     'replaces': {'pattern': 'plaster'},
     'tile_m': [2.0, 1.0], 'size_source': 'estimate',
     'target': [232.3, 229.3, 223.3], 'normal_scale': 1.0, 'priority': 2, 'uncracked': True},
    {'id': 'tile', 'asset': 'Tiles028', 'method': 'PBRPhotogrammetry',
     'replaces': {'pattern': 'tile', 'except_building_types': ['warehouse']},
     'tile_m': [2.4, 2.4], 'size_source': 'estimate',
     'target': [231.6, 228.4, 223.3], 'normal_scale': 1.0, 'priority': 3, 'one_hue': True},
    {'id': 'concrete-floor', 'asset': 'Concrete025', 'method': 'PBRPhotogrammetry',
     'replaces': {'pattern': 'tile', 'only_building_types': ['warehouse']},
     'tile_m': [1.5, 1.5], 'size_source': 'estimate',
     'target': [206.0, 204.0, 199.0], 'normal_scale': 0.0, 'priority': 3, 'normal': False},
    {'id': 'wood', 'asset': 'Wood092', 'method': 'PBRPhotogrammetry',
     'replaces': {'pattern': 'wood'},
     'tile_m': [0.8, 0.8], 'size_source': 'ambientCG',
     'target': [105.5, 63.0, 28.8], 'normal_scale': 1.0, 'priority': 4},
]
QUALITY = {'color': 82, 'normal': 86}
CRACK_DEPTH = 4   # _uncracked: how much darker than its surroundings a crack is


def _jpeg(image, quality):
    buf = io.BytesIO()
    image.save(buf, 'JPEG', quality=quality, optimize=True, progressive=True, subsampling=0 if quality > 84 else 2)
    return buf.getvalue()


def _fit(image, longer):
    from PIL import Image
    w, h = image.size
    scale = float(longer) / max(w, h)
    size = (max(1, int(round(w * scale))), max(1, int(round(h * scale))))
    return image if size == (w, h) else image.resize(size, Image.LANCZOS)


def _uncracked(image):
    """The photograph without its hairline cracks: they read as damage on every new wall.

    A crack is a thin line darker than the wall on both sides. Closing the picture (the lightest
    neighbour, then the darkest) fills anything that thin; where that lifts a pixel far above the
    wall's own grain, the line and its edge take the brightness around them and the grain of
    another part of the same wall, one that has no crack. The picture still repeats without a seam."""
    from PIL import Image, ImageChops, ImageFilter, ImageStat
    rgb = image.convert('RGB')
    w, h = rgb.size
    pad = 64

    def around(picture, right=0, down=0):
        """The tile moved by (right, down), with a margin of its own repeats."""
        moved = ImageChops.offset(picture, right, down)
        wide = Image.new(picture.mode, (w + 2 * pad, h + 2 * pad))
        for dx in (-w, 0, w):
            for dy in (-h, 0, h):
                wide.paste(moved, (pad + dx, pad + dy))
        return wide

    def tile(wide):
        return wide.crop((pad, pad, pad + w, pad + h))

    grey = around(rgb.convert('L')).filter(ImageFilter.GaussianBlur(1.4))
    lifted = ImageChops.subtract(grey.filter(ImageFilter.MaxFilter(11)).filter(ImageFilter.MinFilter(11)), grey)
    # A line, not a speck: enough lifted pixels close together.
    line = lifted.point([255 if i >= CRACK_DEPTH else 0 for i in range(256)])
    line = line.filter(ImageFilter.BoxBlur(6)).point([255 if i >= 32 else 0 for i in range(256)])
    mask = tile(line.filter(ImageFilter.MaxFilter(11)))
    away = min(((ImageStat.Stat(ImageChops.multiply(mask, ImageChops.offset(mask, x, y))).sum[0], x, y)
                for x in range(40, w - 40, 24) for y in range(40, h - 40, 24)))
    calm = tile(around(rgb).filter(ImageFilter.GaussianBlur(24)))
    grain = ImageChops.offset(rgb, away[1], away[2])
    level = tile(around(rgb, away[1], away[2]).filter(ImageFilter.GaussianBlur(12)))
    patch = ImageChops.add(calm, ImageChops.subtract(grain, level, 1, 128), 1, -128)
    return Image.composite(patch, rgb, tile(around(mask).filter(ImageFilter.GaussianBlur(3))))


def _colour(image, target, one_hue=False):
    """One multiplier per channel: the image's mean becomes `target`, its detail is untouched.

    With `one_hue` the three channels are all made from the image's brightness, so the result has the
    target's hue everywhere and the photograph's light and dark."""
    from PIL import Image
    rgb = image.convert('RGB')
    bands = [rgb.convert('L')] * 3 if one_hue else rgb.split()
    out = []
    for band, want in zip(bands, target):
        hist = band.histogram()
        mean = sum(i * n for i, n in enumerate(hist)) / float(sum(hist))
        gain = want / mean
        out.append(band.point([min(255, int(round(i * gain))) for i in range(256)]))
    return Image.merge('RGB', out)


def _normal(image, longer):
    """Resize, then make every vector unit length again (averaging shortens them)."""
    from PIL import Image
    small = _fit(image.convert('RGB'), longer)
    px = small.load()
    w, h = small.size
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            vx, vy, vz = r / 127.5 - 1.0, g / 127.5 - 1.0, b / 127.5 - 1.0
            n = (vx * vx + vy * vy + vz * vz) ** 0.5 or 1.0
            px[x, y] = (int(round((vx / n + 1.0) * 127.5)), int(round((vy / n + 1.0) * 127.5)),
                        int(round((vz / n + 1.0) * 127.5)))
    return small


def _entry(recipe, files):
    maps = {}
    for size in SIZES:
        maps[str(size)] = {kind: files[(kind, size)] for kind in ('base_color', 'normal') if (kind, size) in files}
    return {
        'id': recipe['id'],
        # The asset's page is ambientcg.com/a/<asset_id>. No address is written here: the contract is
        # copied whole into the page's quality layer, which carries no network scheme at all.
        'source': 'ambientCG', 'asset_id': recipe['asset'],
        'license': LICENSE, 'creation_method': recipe['method'],
        'replaces': recipe['replaces'],
        'tile_size_m': recipe['tile_m'], 'tile_size_source': recipe['size_source'],
        'mean_srgb': recipe['target'],
        'colour_treatment': 'BRIGHTNESS_IN_ONE_HUE' if recipe.get('one_hue') else 'MEAN_MATCHED',
        **({'retouched': 'HAIRLINE_CRACKS_REMOVED'} if recipe.get('uncracked') else {}),
        'normal_scale': recipe['normal_scale'],
        'load_priority': recipe['priority'],
        'maps': maps,
        'files': sorted(f['path'] for f in files.values()),
    }


def build(source_dir):
    from PIL import Image
    sets = []
    for recipe in RECIPES:
        folder = os.path.join(source_dir, recipe['asset'])
        colour = Image.open(os.path.join(folder, 'color.jpg'))
        if recipe.get('uncracked'):
            colour = _uncracked(colour)
        colour = _colour(colour, recipe['target'], recipe.get('one_hue', False))
        normal = Image.open(os.path.join(folder, 'normal_gl.jpg')) if recipe.get('normal', True) else None
        files = {}
        for size in SIZES:
            wanted = [('base_color', 'color', _fit(colour, size))]
            if normal is not None:
                wanted.append(('normal', 'normal', _normal(normal, size)))
            for kind, short, image in wanted:
                name = '%s-%s-%s.jpg' % (recipe['id'], short, '1k' if size == 1024 else str(size))
                blob = _jpeg(image, QUALITY[short])
                with open(os.path.join(OUT_DIR, name), 'wb') as f:
                    f.write(blob)
                files[(kind, size)] = {'path': ASSET_ROOT + name, 'bytes': len(blob),
                                       'sha256': hashlib.sha256(blob).hexdigest(),
                                       'width': image.size[0], 'height': image.size[1]}
                print('  wrote %-34s %4dx%-4d %7d bytes' % (name, image.size[0], image.size[1], len(blob)))
        sets.append(_entry(recipe, files))
    return sets


def _manifest(policy):
    """The part of the contract the page needs, and nothing else (no hashes: CI checks those)."""
    sets = []
    for entry in sorted(policy['local_texture_sets'], key=lambda e: (e['load_priority'], e['id'])):
        maps = {}
        for size, by_kind in sorted(entry['maps'].items()):
            maps[size] = {kind: {'path': rec['path'], 'bytes': rec['bytes']} for kind, rec in sorted(by_kind.items())}
        sets.append({'id': entry['id'], 'replaces': entry['replaces'], 'tile_size_m': entry['tile_size_m'],
                     'normal_scale': entry['normal_scale'], 'maps': maps})
    return {'schema': 'acs.surface-textures/1',
            'generated_from': 'acs_pbr.json texture_policy (tools/build_surface_textures.py --manifest)',
            'asset_root': policy['allowed_asset_root'],
            'download_budget_bytes': policy['download_budget_bytes'],
            'size_tiers': policy['size_tiers'],
            'sets': sets}


def _manifest_text(policy):
    return json.dumps(_manifest(policy), ensure_ascii=False, indent=1) + '\n'


def _read_spec():
    with io.open(SPEC_PATH, encoding='utf-8') as f:
        return json.load(f)


def write_contract(sets):
    spec = _read_spec()
    spec['texture_policy']['local_texture_sets'] = sets
    with io.open(SPEC_PATH, 'w', encoding='utf-8') as f:
        f.write(json.dumps(spec, indent=1, ensure_ascii=False) + '\n')


def write_manifest():
    text = _manifest_text(_read_spec()['texture_policy'])
    with io.open(MANIFEST_PATH, 'w', encoding='utf-8') as f:
        f.write(text)
    print('wrote %s (%d bytes)' % (os.path.relpath(MANIFEST_PATH, ROOT), len(text.encode('utf-8'))))


def _tier_cost(entry, sizes):
    """Bytes one device tier downloads for a set: its size of each map, else the set's other size."""
    cost = 0
    for kind in ('base_color', 'normal'):
        rec = entry['maps'].get(str(sizes[kind]), {}).get(kind)
        if rec is None:
            rec = next((by_kind[kind] for by_kind in entry['maps'].values() if kind in by_kind), None)
        cost += rec['bytes'] if rec else 0
    return cost


def budget_report(policy):
    """[(tier, building types, bytes, budget)] for the most a building of each kind can ask for."""
    entries = policy['local_texture_sets']
    types = {''}
    for entry in entries:
        rule = entry['replaces']
        types.update(rule.get('only_building_types', []) + rule.get('except_building_types', []))
    rows = []
    for tier, sizes in sorted(policy['size_tiers'].items()):
        budget = policy['download_budget_bytes']['desktop' if tier == 'desktop' else 'phone']
        for kind in sorted(types):
            total = 0
            for entry in entries:
                rule = entry['replaces']
                if 'only_building_types' in rule and kind not in rule['only_building_types']:
                    continue
                if kind in rule.get('except_building_types', []):
                    continue
                total += _tier_cost(entry, sizes)
            rows.append((tier, kind or 'any other', total, budget))
        # A visitor who opens one kind of building and then another has every set in the same session.
        rows.append((tier, 'every kind of', sum(_tier_cost(entry, sizes) for entry in entries), budget))
    return rows


def check():
    import re
    policy = _read_spec()['texture_policy']
    bad = []
    listed = set()
    for entry in policy['local_texture_sets']:
        if entry.get('license') != LICENSE or entry.get('source') != 'ambientCG' or not entry.get('asset_id'):
            bad.append('set %s: licence or source is not the recorded CC0 ambientCG asset' % entry['id'])
        if '://' in json.dumps(entry):
            bad.append('set %s: the contract carries no address' % entry['id'])
        paths = set()
        for by_kind in entry['maps'].values():
            for rec in by_kind.values():
                paths.add(rec['path'])
                if re.match(policy['safe_asset_pattern'], rec['path']) is None:
                    bad.append('not a safe asset path: ' + rec['path'])
                    continue
                path = os.path.join(ROOT, 'public', rec['path'])
                if not os.path.isfile(path):
                    bad.append('missing ' + rec['path'])
                    continue
                with open(path, 'rb') as f:
                    blob = f.read()
                if len(blob) != rec['bytes'] or hashlib.sha256(blob).hexdigest() != rec['sha256']:
                    bad.append('differs from the contract: ' + rec['path'])
        if sorted(paths) != entry['files']:
            bad.append('set %s: `files` is not the list of its maps' % entry['id'])
        listed |= paths
    for name in sorted(os.listdir(OUT_DIR)):
        if name.lower().endswith(IMAGE_SUFFIXES) and ASSET_ROOT + name not in listed:
            bad.append('not listed in the contract: ' + ASSET_ROOT + name)
    for tier, kind, total, budget in budget_report(policy):
        if total > budget:
            bad.append('%s tier, %s building: %d bytes is over the %d-byte budget' % (tier, kind, total, budget))
    if not os.path.isfile(MANIFEST_PATH):
        bad.append('missing ' + os.path.relpath(MANIFEST_PATH, ROOT))
    else:
        with io.open(MANIFEST_PATH, encoding='utf-8') as f:
            if f.read() != _manifest_text(policy):
                bad.append('manifest.json is not what acs_pbr.json produces; run --manifest')
    for line in bad:
        print('  ✗ ' + line)
    print('surface textures: %d listed image(s), %d problem(s)' % (len(listed), len(bad)))
    return 1 if bad else 0


if __name__ == '__main__':
    if '--check' in sys.argv:
        sys.exit(check())
    if '--manifest' in sys.argv:
        write_manifest()
        sys.exit(0)
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    result = build(sys.argv[1])
    total = sum(rec['bytes'] for s in result for by_kind in s['maps'].values() for rec in by_kind.values())
    print('total %d bytes in %d file(s)' % (total, sum(len(s['files']) for s in result)))
    write_contract(result)
    write_manifest()
