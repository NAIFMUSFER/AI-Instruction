Local presentation texture root.

Images load ONLY from this directory, same-origin, and ONLY when listed in
acs_pbr.json -> texture_policy.local_texture_sets (path, byte count, SHA-256).
No CDN. No remote host. An image placed here without being listed is never
requested, and CI refuses it (python3 tools/build_surface_textures.py --check).

What is here (since 2026-12-05): photographed surfaces for the visitor's 3D
view. The view draws its first frame with the patterns the code generates and
then, on a hardware renderer only, loads these in their place. A missing or
refused image leaves the generated pattern where it was.

  set             ambientCG asset    its page                           stands in for
  paving          PavingStones099    ambientcg.com/a/PavingStones099    the ground around the building
  plaster         PaintedPlaster017  ambientcg.com/a/PaintedPlaster017  walls
  tile            Tiles028           ambientcg.com/a/Tiles028           floors, except in a warehouse
  concrete-floor  Concrete025        ambientcg.com/a/Concrete025        a warehouse floor
  wood            Wood092            ambientcg.com/a/Wood092            doors and wooden furniture

Licence: ambientCG publishes all five under Creative Commons CC0 1.0 Universal
(public domain dedication): free to use, change and redistribute, with no
attribution required. They are credited here all the same.

How they were made from the originals (each asset's "1K-JPG" archive):
tools/build_surface_textures.py. The colour image is brought to the mean
colour of the pattern it replaces, so a surface keeps the brightness and tint
it had; the floor tile keeps the photograph's light and dark in one hue; the
plaster loses its hairline cracks (2026-12-23: every wall of a new house showed
them); the normal maps are resized. Each is saved as JPEG at 1024 px and at 512 px.

manifest.json is the list the page fetches. The same tool writes it from
acs_pbr.json (--manifest); it is not edited by hand.
