"""Two errors seen in the approved 3D (plans study, gaps G-22 and G-24).

1. A pool in a courtyard was buried. A pool is a site feature dug into the plot,
   and build_site_plane leaves the ground open over it, but a courtyard room on
   the lowest storey is part of that storey's floor plate, so the plate was built
   over the basin (court [10,10,9,7], pool [12,12,5,3]: FLOOR|F0|slab|1 covered
   x 10-19, z 4-22 at y -0.15..0.00, above the water at -0.15). The sheets draw
   the pool; the approved 3D did not show it.
2. A glass wall looked solid. A room with ``walls: "glass"`` was built at full
   height with the ordinary wall material, opaque, with no frame. The draft
   viewer in the page draws it with the window glass.

Offline: the compiler only, no provider call, no network.
"""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import acs_compiler as C  # noqa: E402

EPS = 1e-4
POOL = [12.0, 12.0, 5.0, 3.0]


def compiled(model):
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "m.gltf"
        C.compile_building(copy.deepcopy(model), str(out))
        return json.loads(out.read_text(encoding="utf-8"))


def boxes(gltf, prefix=""):
    """[(node name, min xyz, max xyz, material)] from each node's POSITION bounds."""
    out = []
    for node in gltf["nodes"]:
        if not node["name"].startswith(prefix):
            continue
        primitive = gltf["meshes"][node["mesh"]]["primitives"][0]
        accessor = gltf["accessors"][primitive["attributes"]["POSITION"]]
        out.append((node["name"], accessor["min"], accessor["max"], gltf["materials"][primitive["material"]]))
    return out


def over(rect, lo, hi):
    """True when a box's plan crosses the inside of rect [x, z, w, d]."""
    x, z, w, d = rect
    return lo[0] < x + w - EPS and hi[0] > x + EPS and lo[2] < z + d - EPS and hi[2] > z + EPS


def court_villa(pool=POOL, court_extra=None, levels=1):
    court = {"id": "court", "name": "فناء", "role": "courtyard", "rect": [10, 10, 9, 7]}
    court.update(court_extra or {})
    rooms = [court,
             {"id": "liv", "name": "صالة", "role": "living", "rect": [10, 4, 9, 6]},
             {"id": "maj", "name": "مجلس", "role": "majlis", "rect": [4, 10, 6, 7]},
             {"id": "bed", "name": "غرفة", "role": "bedroom", "rect": [19, 10, 6, 7]},
             {"id": "kit", "name": "مطبخ", "role": "kitchen", "rect": [10, 17, 9, 5]}]
    features = [{"id": "pool_1", "kind": "pool", "name": "مسبح", "rect": list(pool), "depth_m": 1.4}] if pool else []
    return {"site": {"w": 30, "d": 30, "features": features}, "wall_h": 3.0,
            "levels": [{"index": i, "template": "g"} for i in range(levels)],
            "floors": {"g": {"rooms": rooms}}, "meta": {"type": "residential"}}


class PoolInCourtIsSeen(unittest.TestCase):
    def test_the_study_probe_leaves_no_plate_over_the_pool(self):
        gltf = compiled(court_villa())
        water = [b for b in boxes(gltf, "SITE|pool|pool_1|water")]
        self.assertEqual(len(water), 1, "the pool is built")
        covering = [name for name, lo, hi, _ in boxes(gltf, "FLOOR|") if over(POOL, lo, hi)]
        self.assertEqual(covering, [], "no floor plate covers the pool")
        above = [name for name, lo, hi, _ in boxes(gltf)
                 if not name.startswith("SITE|") and over(POOL, lo, hi) and hi[1] > water[0][2][1]]
        self.assertEqual(above, [], "nothing is built over the water")
        # The court's floor stays around the pool, and the rooms keep theirs.
        solid = lambda x, z: [n for n, lo, hi, _ in boxes(gltf, "FLOOR|F0|slab|")
                              if lo[0] - EPS <= x <= hi[0] + EPS and lo[2] - EPS <= z <= hi[2] + EPS]
        for x, z in ((11.0, 11.0), (18.0, 16.0), (14.5, 11.5), (14.5, 15.5), (14.5, 7.0), (7.0, 13.0)):
            self.assertTrue(solid(x, z), "the plate is still there at (%s, %s)" % (x, z))
        self.assertFalse(solid(14.5, 13.5))

    def test_a_coloured_court_floor_opens_over_the_pool_too(self):
        gltf = compiled(court_villa(court_extra={"floor_color": "#c8b89a"}))
        plates = boxes(gltf, "FLOOR|F0|court|plate_")
        self.assertTrue(plates, "the court's own floor finish is built")
        self.assertEqual([n for n, lo, hi, _ in plates if over(POOL, lo, hi)], [])

    def test_only_the_part_inside_the_court_opens(self):
        # A pool across the court's east wall: the bedroom's floor is not opened.
        pool = [17.0, 12.0, 4.0, 3.0]
        gltf = compiled(court_villa(pool=pool))
        in_court, in_bedroom = [17.0, 12.0, 2.0, 3.0], [19.0, 12.0, 2.0, 3.0]
        slabs = boxes(gltf, "FLOOR|F0|slab|")
        self.assertEqual([n for n, lo, hi, _ in slabs if over(in_court, lo, hi)], [])
        self.assertTrue([n for n, lo, hi, _ in slabs if over(in_bedroom, lo, hi)])

    def test_plates_are_unchanged_where_no_pool_is_in_a_court(self):
        plates = lambda gltf: [(n, lo, hi) for n, lo, hi, _ in boxes(gltf, "FLOOR|")]
        without = plates(compiled(court_villa(pool=None)))
        # A pool in the garden, outside the building: the floor plates are as before.
        self.assertEqual(plates(compiled(court_villa(pool=[2.0, 24.0, 5.0, 3.0]))), without)
        # A pool under a room that is not a court is not cut out of that room's floor.
        self.assertEqual(plates(compiled(court_villa(pool=[11.0, 5.0, 4.0, 3.0]))), without)

    def test_the_upper_storey_does_not_cover_the_court_pool(self):
        gltf = compiled(court_villa(levels=2))
        self.assertEqual([n for n, lo, hi, _ in boxes(gltf, "FLOOR|") if over(POOL, lo, hi)], [])


def glass_office(**meeting):
    room = {"id": "meet", "name": "قاعة اجتماعات", "role": "meeting", "rect": [2, 2, 6, 4], "walls": "glass",
            "doors": [{"id": "meet_d", "edge": "S", "offset": 1.0, "width": 0.9, "height": 2.1, "material": "glass"}]}
    room.update(meeting)
    return {"site": {"w": 20, "d": 20}, "wall_h": 3.0,
            "levels": [{"index": 0, "template": "g"}],
            "floors": {"g": {"rooms": [room, {"id": "off", "name": "مكتب", "role": "office", "rect": [10, 2, 4, 4]}]}},
            "meta": {"type": "office"}}


def base(material):
    return material["name"].split("@")[0]


class GlassWallLooksLikeGlass(unittest.TestCase):
    def setUp(self):
        self.gltf = compiled(glass_office())
        self.meet = boxes(self.gltf, "WALL|F0|meet|")
        self.panes = [b for b in self.meet if base(b[3]) == "window"]
        self.frames = [b for b in self.meet if base(b[3]) == "frame"]

    def test_the_panes_are_the_window_glass(self):
        self.assertTrue(self.panes)
        self.assertEqual([b[0] for b in self.meet if base(b[3]) not in ("window", "frame")], [],
                         "a glass wall has panes and frames only")
        window = next(m for m in self.gltf["materials"] if m["name"] == "window")
        for _, _, _, material in self.panes:
            self.assertIs(material, window, "the same glass as the windows")
        self.assertLess(window["pbrMetallicRoughness"]["baseColorFactor"][3], 1.0)
        self.assertEqual(window.get("alphaMode"), "BLEND")

    def test_the_panes_stand_where_the_wall_stood(self):
        full = compiled(glass_office(walls="full"))
        before = [(n, lo, hi) for n, lo, hi, _ in boxes(full, "WALL|F0|meet|")]
        self.assertEqual([(n, lo, hi) for n, lo, hi, _ in self.panes], before)
        self.assertTrue(all(base(m) == "wall" for *_, m in boxes(full, "WALL|F0|meet|")))

    def test_frames_are_thin_and_at_most_1_2_m_apart(self):
        self.assertTrue(self.frames)
        for _, _, _, material in self.frames:
            self.assertEqual(material["pbrMetallicRoughness"]["baseColorFactor"][3], 1.0)
        # Edge N runs along x from 2 to 8 at z = 2, with no opening: posts along it.
        posts = sorted(((lo[0] + hi[0]) / 2, hi[0] - lo[0], hi[1] - lo[1]) for n, lo, hi, _ in self.frames
                       if "|wN_" in n and hi[1] - lo[1] > 1.0)
        self.assertGreaterEqual(len(posts), 6)
        self.assertTrue(all(width <= 0.06 for _, width, _ in posts), posts)
        self.assertTrue(all(abs(h - 3.0) < EPS for _, _, h in posts), "posts run full height")
        self.assertLess(posts[0][0], 2.0 + 0.05)
        self.assertGreater(posts[-1][0], 8.0 - 0.05)
        gaps = [b[0] - a[0] for a, b in zip(posts, posts[1:])]
        self.assertLessEqual(max(gaps), 1.2 + EPS)
        # A head and a sill rail along it.
        rails = [(lo, hi) for n, lo, hi, _ in self.frames if "|wN_" in n and hi[0] - lo[0] > 1.0]
        self.assertEqual(sorted(round(lo[1], 3) for lo, _ in rails), [0.0, 2.95])
        # Every glass stretch, the one over the door too, has a post at each end.
        for n, lo, hi, _ in self.panes:
            axis = 0 if hi[0] - lo[0] > hi[2] - lo[2] else 2
            own = [(flo, fhi) for fn, flo, fhi, _ in self.frames if fn.startswith(n + "_frame")]
            self.assertTrue([1 for flo, _ in own if abs(flo[axis] - lo[axis]) < EPS], n)
            self.assertTrue([1 for _, fhi in own if abs(fhi[axis] - hi[axis]) < EPS], n)

    def test_full_walls_are_unchanged(self):
        office = boxes(self.gltf, "WALL|F0|off|")
        self.assertTrue(office)
        self.assertTrue(all(base(m) == "wall" for *_, m in office))
        self.assertFalse([n for n, *_ in office if "frame" in n])

    def test_a_wall_colour_goes_to_the_frames_not_the_glass(self):
        gltf = compiled(glass_office(wall_color="#2f4f4f"))
        meet = boxes(gltf, "WALL|F0|meet|")
        self.assertEqual({m["name"] for *_, m in meet}, {"window", "frame@#2f4f4f"})


def between(neighbour_walls=None):
    """A glass office between two rooms with walls (the page's warehouse puts its
    glass inventory office between the maintenance and server rooms)."""
    south = {"id": "it", "name": "خوادم", "role": "it", "rect": [4, 11.5, 8, 3]}
    if neighbour_walls:
        south["walls"] = neighbour_walls
    rooms = [{"id": "maint", "name": "صيانة", "role": "maintenance", "rect": [4, 4, 8, 3.5]},
             {"id": "office", "name": "مكتب", "role": "office", "rect": [4, 7.5, 8, 4], "walls": "glass",
              "doors": [{"id": "d", "edge": "W", "offset": 2, "width": 1.0, "height": 2.1, "material": "glass"}]},
             south]
    return {"site": {"w": 16, "d": 18}, "wall_h": 3.0, "levels": [{"index": 0, "template": "g"}],
            "floors": {"g": {"rooms": rooms}}, "meta": {"type": "office"}}


class GlassGivesWayToAWall(unittest.TestCase):
    """The sheets draw a stretch where a glazed wall and another room's wall share
    the line as that wall (acs_plan_drafting: glazed cells give way to cut and low
    ones). The 3D draws it so too, not glass and posts over a solid wall."""

    def test_no_glass_on_a_line_another_room_walls(self):
        gltf = compiled(between())
        office = boxes(gltf, "WALL|F0|office|")
        self.assertFalse([n for n, *_ in office if "|wN_" in n],
                         "nothing of the office on its north line (z 7.5), the maintenance room's wall")
        self.assertFalse([n for n, *_ in office if "|wS_" in n],
                         "nothing of the office on its south line (z 11.5), the server room's wall")
        self.assertTrue([n for n, lo, hi, m in office if base(m) == "window" and "|wE_" in n], "the free sides are glass")
        self.assertTrue([n for n, lo, hi, m in office if base(m) == "frame" and "|wE_" in n])
        # The neighbours' own walls are as they were.
        alone = compiled(between())
        for room in ("maint", "it"):
            self.assertEqual(boxes(gltf, "WALL|F0|%s|" % room), boxes(alone, "WALL|F0|%s|" % room))
            self.assertTrue(all(base(m) == "wall" for *_, m in boxes(gltf, "WALL|F0|%s|" % room)))

    def test_above_a_lower_wall_the_glass_goes_on(self):
        gltf = compiled(between("half"))
        south = [(lo, hi, m) for n, lo, hi, m in boxes(gltf, "WALL|F0|office|wS_")]
        panes = [(lo, hi) for lo, hi, m in south if base(m) == "window"]
        self.assertEqual([(round(lo[1], 3), round(hi[1], 3)) for lo, hi in panes], [(1.8, 3.0)],
                         "glass from the top of the 1.80 m wall to the ceiling")
        self.assertTrue([1 for lo, hi, m in south if base(m) == "frame"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
