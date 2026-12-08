Real furniture for the furnished show (render/furniture-models.mjs).

Presentation only. A piece stands in for an item the staging plan already
placed (render/staging.mjs), in that item's place, turn and box. The plan, the
colliders and the design are the same with or without the pieces. The page
draws its own shapes first and loads these afterwards; a piece that does not
come leaves the drawn shape where it was. Not loaded on a slow link
(Save-Data or 2G) or in a large set.

The page fetches manifest.json and then only the files it lists here, from
this folder, same origin. No CDN. No remote host.

What is here (since 2026-12-08): eight Poly Haven models.

  file              Poly Haven asset         authors           stands in for
  armchair          modern_arm_chair_01      Vibrant Nordic    armchair (and a sofa under 1.3 m)
  dining_chair      dining_chair_02          James Ray Cock    chair
  coffee_long       modern_coffee_table_01   Amin              coffee table, oblong
  coffee_round      coffee_table_round_01    Ulan Cabanilla    coffee table, near square
  side_table        side_table_01            James Ray Cock    nightstand
  pendant           modern_ceiling_lamp_01   James Ray Cock    pendant over a dining table
  plant_tall        potted_plant_02          Rico Cilliers     plant, floor standing
  plant_small       potted_plant_04          James Ray Cock    plant, small

Each asset's page is https://polyhaven.com/a/<asset>.

Licence: Poly Haven publishes every asset under Creative Commons CC0 1.0
Universal (public domain dedication; https://polyhaven.com/license): free to
use, change and redistribute, with no attribution required. They are credited
here all the same.

How they were made from the originals (each asset's "1k" glTF):
tools/prepare_furniture_models.mjs, with the settings in RECIPES of
tools/build_furniture_models.py: animations and ambient-occlusion maps
removed, parts joined and simplified, textures resized and stored as WebP,
vertex data quantized to 16 bits. No Draco or meshopt compression: their
decoders need WebAssembly, which the page's Content-Security-Policy does not
allow.

manifest.json is the list the page fetches. tools/build_furniture_models.py
--manifest writes it from the files and RECIPES; it is not edited by hand.
--check (run in CI) refuses a file that is not listed, differs from the list,
is over its byte or triangle budget, or has no CC0 source.
