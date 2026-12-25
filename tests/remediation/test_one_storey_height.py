#!/usr/bin/env python3
"""One height and one floor plate in every file ACS gives (audit, 25 Dec 2026).

The designer's sections and model, the approved 3D and the IFC each worked out the slab,
the wall top, the roof and the parapet for themselves: a warehouse's roof stood at +10.20
on the sheets and at +11.20 in the files, over an open band; a 5 cm slit ran under every
floor; the sections drew a slab across the stairs, the model across the lifts, the IFC
across the light wells; and a roof lay over an open terrace. The rules are taken once, in
acs_storey_geometry, and each file is read back here the way a person would measure it:
what a plumb line passes through, against heights written by hand. The page's own copy
(public/app/core/storey-geometry.mjs) is held to the same answers. Synthetic plans only;
no provider call, no network.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests" / "remediation")]

import acs_compiler  # noqa: E402
import acs_designer_draw as K  # noqa: E402
import acs_plan_ifc_elements as IE  # noqa: E402
import acs_roof  # noqa: E402
import acs_storey_geometry as SG  # noqa: E402
from acs_plan_bridge import existing_geometry_verifier  # noqa: E402
from acs_plan_lock_binding import PlanLockWorkspace  # noqa: E402
from acs_plan_projection import project  # noqa: E402
from plan_determinism import _force_approve  # noqa: E402

T = 0.2


def room(rid, role, rect, **more):
    return dict({"id": rid, "name": rid, "role": role, "rect": list(rect), "walls": ["N", "S", "E", "W"],
                 "doors": [], "windows": []}, **more)


def building(storeys, kind="villa", storey=3.2, wall=3.0, first=0, **more):
    levels = [{"id": "L%d" % i, "index": i, "template": "t%d" % n, "name": "الدور %d" % i} for n, i in
              enumerate(range(first, first + len(storeys)))]
    return dict({"meta": {"type": kind, "name": "اختبار الارتفاعات"}, "wall_t": T, "wall_h": wall, "floor_height": storey,
                 "site": {"w": 40, "d": 40}, "levels": levels,
                 "floors": {"t%d" % n: {"rooms": rooms} for n, rooms in enumerate(storeys)}}, **more)


def warehouse():
    """10.00 m clear in a storey of 11.20 m, with an office of its own height against it."""
    return building([[room("hall", "warehouse", [2, 2, 20, 16]), room("office", "office", [22, 2, 5, 6], wall_h=3.5)]],
                    kind="warehouse", storey=11.2, wall=10.0)


def villa(**more):
    """Two storeys with everything that opens a floor: a stair, a lift, a light well, a court
    with a pool in it, and a terrace on the upper one."""
    ground = [room("hall", "living", [2, 2, 8, 6]), room("stair", "stairs", [10, 2, 2.8, 6], core_id="s"),
              room("lift", "elevator", [12.8, 2, 2.2, 6]), room("well", "light_well", [2, 8, 3, 3]),
              room("store", "storage", [5, 8, 10, 3]), room("court", "courtyard", [15, 2, 6, 9])]
    upper = [room("bed", "bedroom", [2, 2, 8, 6]), room("stair", "stairs", [10, 2, 2.8, 6], core_id="s"),
             room("lift", "elevator", [12.8, 2, 2.2, 6]), room("well", "light_well", [2, 8, 3, 3]),
             room("terrace", "terrace", [5, 8, 10, 3]), room("court", "courtyard", [15, 2, 6, 9])]
    model = building([ground, upper], **more)
    model["site"]["features"] = [{"id": "pool", "kind": "pool", "name": "مسبح", "rect": [16.5, 4, 3, 5], "depth": 1.4}]
    return model


def overhang():
    """A store on the ground that the first floor leaves uncovered, under the second floor's."""
    hall, store = room("hall", "living", [2, 2, 8, 6]), room("store", "storage", [10, 2, 3, 6])
    return building([[hall, store], [dict(hall)], [dict(hall), dict(store)]])


def tall_hall():
    """A hall with two metres of reserve under its roof, beside offices on two storeys."""
    model = building([[room("hall", "warehouse", [2, 2, 20, 16]), room("office", "office", [22, 2, 5, 6], wall_h=4.3)],
                      [room("upper", "office", [22, 2, 5, 6], wall_h=4.0)]], kind="warehouse", storey=11.2, wall=9.0)
    model["levels"][1]["elevation"] = 4.5
    return model


def basement():
    """A basement that goes on under the yard, beyond the ground floor."""
    return building([[room("cars", "parking", [2, 2, 14, 8]), room("tank", "storage", [2, 10, 4, 4])],
                     [room("living", "living", [2, 2, 8, 8])]], first=-1)


def basement_core():
    """A stair and a lift that rise from a basement, which goes on under the yard."""
    core = [room("stair", "stairs", [10, 2, 2.8, 6], core_id="s"), room("lift", "elevator", [12.8, 2, 2.2, 6])]
    return building([[room("cars", "parking", [2, 2, 8, 12]), *copy.deepcopy(core)],
                     [room("living", "living", [2, 2, 8, 6]), *copy.deepcopy(core)],
                     [room("bed", "bedroom", [2, 2, 8, 6]), *copy.deepcopy(core)]], first=-1)


def court(under, first=-1):
    """Two storeys round a court of 6 x 4 m at (5, 6), over what ``under`` holds."""
    ring = [room("a", "living", [2, 2, 12, 4]), room("w", "office", [2, 6, 3, 4]), room("court", "courtyard", [5, 6, 6, 4]),
            room("e", "office", [11, 6, 3, 4]), room("s", "living", [2, 10, 12, 4])]
    return building([under, ring, copy.deepcopy(ring)], first=first)


# ── what a plumb line passes through: [(bottom, top)] of the slabs, the roofs and the walls ──
def joined(spans):
    out = []
    for low, high in sorted(spans):
        if out and low <= out[-1][1] + 2e-3:
            out[-1][1] = max(out[-1][1], high)
        else:
            out.append([low, high])
    return [(round(a, 2) + 0.0, round(b, 2) + 0.0) for a, b in out]


def through(boxes, x, z):
    return joined((y0, y1) for x0, y0, z0, x1, y1, z1 in boxes if x0 < x < x1 and z0 < z < z1)


def kit_model(model):
    boxes = [b[2:] for b in K.build_model(K.Design(copy.deepcopy(model))).boxes
             if b[1] in ("slab", "roof", "wall_int", "wall_ext", "parapet")]
    return lambda x, z: through(boxes, x, z)


def kit_section(model):
    """The designer's section, cut through the point along x."""
    design = K.Design(copy.deepcopy(model))

    def probe(x, z):
        drawn = []

        def box(sheet, u0, v0, u1, v1, **style):
            if style.get("fill") in ("#9a9a9a", K.POCHE):
                drawn.append((u0, v0, -1, u1, v1, 1))
        with mock.patch.object(K.Sheet, "box", box):
            K.section_sheet(design, {"letter": "أ", "line": "z", "at": z, "why": ""}, "1")
        return through(drawn, x, 0)
    return probe


def approved_model(model):
    """The approved 3D file, from its own accessors: one box to each straight part."""
    with tempfile.TemporaryDirectory(prefix="acs-heights-") as folder:
        path = Path(folder) / "m.gltf"
        acs_compiler.compile_building(acs_roof.with_default_roof(copy.deepcopy(model))[0], str(path), gltf_layout="legacy")
        doc = json.loads(path.read_text(encoding="utf-8"))
    boxes = []
    for node in doc["nodes"]:
        if node["name"].startswith("WALL|") or "|slab|" in node["name"]:
            at = doc["accessors"][doc["meshes"][node["mesh"]]["primitives"][0]["attributes"]["POSITION"]]
            boxes.append(tuple(at["min"]) + tuple(at["max"]))
    return lambda x, z: through(boxes, x, z)


def ifc_elements(model):
    model = acs_roof.with_default_roof(copy.deepcopy(model))[0]
    ws = PlanLockWorkspace(verifier=existing_geometry_verifier)
    rev = ws.propose(model, brief="مخطط", requirements=[], expected_head=None, note="heights")
    _force_approve(ws, rev.id)
    at = {level["index"]: SG.level_elevation(level, model["floor_height"]) for level in model["levels"]}
    return IE.collect(copy.deepcopy(model), {level["index"]: project(rev, level["index"]) for level in model["levels"]
                                             if level.get("kind") != "roof"}), at


def inside(loop, x, z):
    hit = False
    for (ax, az), (bx, bz) in zip(loop, loop[1:] + loop[:1]):
        if (az > z) != (bz > z) and x < ax + (z - az) * (bx - ax) / (bz - az):
            hit = not hit
    return hit


def ifc(model):
    """The elements the IFC writes: every slab profile with its openings, every wall."""
    found, at = ifc_elements(model)

    def probe(x, z):
        spans = []
        for level in found["levels"]:
            base = at[level["index"]]
            for slab in level["slabs"]:
                if any(inside(outer, x, z) and not any(inside(hole, x, z) for hole in holes) for outer, holes in slab["profiles"]):
                    spans.append((base + slab["top"] - slab["thickness"], base + slab["top"]))
            for wall in level["walls"]:
                u, v = (x, z) if wall["axis"] == "x" else (z, x)
                if wall["u0"] < u < wall["u1"] and abs(v - wall["fixed"]) < T / 2:
                    spans.append((base + wall["base"], base + wall["base"] + wall["height"]))
        return joined(spans)
    return probe


FILES = {"the designer's model": kit_model, "the designer's section": kit_section, "the approved 3D": approved_model, "the IFC": ifc}


class OneHeightInEveryFile(unittest.TestCase):
    def measure(self, model, expected):
        for name, read in FILES.items():
            probe = read(model)
            for where, ((x, z), spans) in expected.items():
                with self.subTest(file=name, where=where):
                    self.assertEqual(probe(x, z), spans)

    def test_a_warehouse_with_a_reserve_above_its_clear_height(self):
        self.measure(warehouse(), {
            "in the hall: the floor, then the roof at the storey height": ((10.3, 9.3), [(-0.15, 0.0), (11.05, 11.2)]),
            "in the hall's outside wall: up to the roof, then its parapet": ((2.03, 9.3), [(-0.15, 12.1)]),
            "in the office: its roof is on its own walls": ((24.5, 5.3), [(-0.15, 0.0), (3.5, 3.65)]),
            "in the office's outside wall": ((27.03, 5.3), [(-0.15, 4.55)])})

    def test_a_villa_floor_is_open_where_something_rises_through_it(self):
        self.measure(villa(), {
            "in a room": ((6.3, 5.3), [(-0.2, 0.0), (3.0, 3.2), (6.2, 6.4)]),
            "in an outside wall: no slit under a floor": ((2.03, 5.3), [(-0.2, 7.3)]),
            "over the stair's flights: open above it, the roof closed": ((10.7, 5.3), [(-0.2, 0.0), (6.2, 6.4)]),
            "in the lift: open above it, the roof closed": ((13.9, 5.3), [(-0.2, 0.0), (6.2, 6.4)]),
            "in the light well's own outside wall: it stands on the slab's edge": ((2.03, 9.5), [(-0.2, 6.2)]),
            "on the terrace: a floor and no roof": ((10.3, 9.5), [(-0.2, 0.0), (3.0, 3.2)])})

    def test_nothing_lies_over_a_court_and_no_floor_over_its_pool(self):
        for name, read in FILES.items():
            probe = read(villa())
            for where, at in (("light well", (3.5, 9.5)), ("court", (15.7, 6.3)), ("pool", (18.0, 6.3))):
                with self.subTest(file=name, where=where):
                    self.assertEqual([span for span in probe(*at) if span[1] > 0.01], [])
            self.assertEqual(probe(18.0, 6.3), [], "%s: a floor over the pool's water" % name)

    def test_a_tall_storey_under_the_same_walls(self):
        """4.00 m from floor to floor over walls of 3.00: the walls go on up to the slab."""
        self.measure(villa(storey=4.0), {
            "in a room": ((6.3, 5.3), [(-0.15, 0.0), (3.85, 4.0), (7.85, 8.0)]),
            "in an outside wall": ((2.03, 5.3), [(-0.15, 8.9)]),
            "in the light well's own outside wall": ((2.03, 9.5), [(-0.15, 7.0)])})

    def test_a_room_does_not_climb_past_a_storey_to_the_roof(self):
        """Seen in a picture: a ground-floor bathroom drawn as a shaft 9.40 m high."""
        self.measure(overhang(), {
            "in the store's outside wall": ((12.97, 5.3), [(-0.2, 3.0), (6.2, 10.5)])})

    def test_a_hall_beside_two_storeys_of_offices_still_reaches_its_roof(self):
        self.measure(tall_hall(), {
            "in the hall's outside wall": ((2.03, 5.3), [(-0.15, 12.1)]),
            "in the offices' outside wall": ((26.97, 5.3), [(-0.15, 9.55)])})

    def test_a_stated_slab_and_parapet_are_kept(self):
        self.measure(villa(storey=3.4, slab_t=0.25, parapet_h=1.2), {
            "in a room": ((6.3, 5.3), [(-0.25, 0.0), (3.15, 3.4), (6.55, 6.8)]),
            "in an outside wall": ((2.03, 5.3), [(-0.25, 8.0)])})

    def test_a_basement_under_the_yard_is_closed_level_with_the_ground_floor(self):
        self.measure(basement(), {"under the ground floor": ((6.3, 5.3), [(-3.4, -3.2), (-0.2, 0.0), (3.0, 3.2)])})
        for name, read in FILES.items():
            probe = read(basement())
            for where, at in (("the store's outside wall", (2.03, 12.3)), ("the car park's outside wall", (15.97, 5.3))):
                with self.subTest(file=name, where=where):
                    low, high = probe(*at)[0]                # the section draws the yard's slab on it too
                    self.assertEqual(low, -3.4)
                    self.assertGreaterEqual(high, -0.2)


    def test_a_stair_and_a_lift_that_rise_from_a_basement_are_open_at_the_ground_floor(self):
        """Seen in a picture: the section closed the stair at +0.00 with the slab of the yard."""
        self.measure(basement_core(), {
            "in a room": ((6.3, 5.3), [(-3.4, -3.2), (-0.2, 0.0), (3.0, 3.2), (6.2, 6.4)]),
            "over the stair's flights": ((10.7, 5.3), [(-3.4, -3.2), (6.2, 6.4)]),
            "in the lift": ((13.9, 5.3), [(-3.4, -3.2), (6.2, 6.4)])})
        self.assertEqual(kit_section(basement_core())(6.3, 11.3), [(-3.4, -3.2), (-0.2, 0.0)],
                         "the section closes the basement under the yard")

    def test_a_court_on_the_ground_keeps_its_floor_when_there_is_a_basement(self):
        hall = room("hall", "storage", [2, 2, 12, 12])
        self.measure(court([hall]), {"over a basement room": ((8.3, 8.3), [(-3.4, -3.2), (-0.2, 0.0)]),
                                     "in a room beside it": ((3.3, 8.3), [(-3.4, -3.2), (-0.2, 0.0), (3.0, 3.2), (6.2, 6.4)])})
        for name, read in FILES.items():
            with self.subTest(file=name):
                # The designer's drawings pave a yard that stands on the ground with the site.
                self.assertEqual(read(court([room("hall", "storage", [2, 2, 12, 4])]))(8.3, 8.3),
                                 [] if "designer" in name else [(-0.2, 0.0)])

    def test_a_court_is_open_over_a_light_well_of_the_basement_and_there_alone(self):
        under = [room("hall", "storage", [2, 2, 12, 4]), room("well", "light_well", [5, 6, 3, 4]), room("st", "storage", [8, 6, 3, 4])]
        self.measure(court(under), {"over the well": ((6.3, 8.3), [(-3.4, -3.2)]),
                                    "over the store beside it": ((9.7, 8.3), [(-3.4, -3.2), (-0.2, 0.0)])})

    def test_a_court_that_begins_on_an_upper_storey(self):
        """Over a room it is that room's roof; where the storey below states nothing it is the air
        over the yard (a light well the ground floor does not name)."""
        under = [room("hall", "living", [2, 2, 12, 4]), room("st", "storage", [8, 6, 3, 4])]
        self.measure(court(under, first=0), {"over a room": ((9.7, 8.3), [(-0.2, 0.0), (3.0, 3.2)]),
                                             "over the yard": ((6.3, 8.3), [])})


class TheSheetsSayTheSame(unittest.TestCase):
    def marks(self, model):
        """{level name: its height} beside the designer's section."""
        seen = []
        with mock.patch.object(K, "level_marks", lambda sheet, marks, *_: seen.extend(marks)):
            design = K.Design(copy.deepcopy(model))
            for cut in ({"letter": "أ", "line": "z", "at": 5.3, "why": ""}, {"letter": "ب", "line": "x", "at": 10.3, "why": ""}):
                K.section_sheet(design, cut, "1")
        return {round(at, 3) for at, _ in seen}

    def test_the_sections_mark_the_levels_the_ifc_holds(self):
        for model in (warehouse(), villa(), villa(storey=4.0)):
            _, at = ifc_elements(model)
            self.assertEqual(self.marks(model), {round(v, 3) for v in at.values()})

    def test_a_slab_the_plan_does_not_state_is_said_to_be_assumed(self):
        told = " ".join(K.height_notes(K.Design(villa())))
        self.assertIn("افتراض", told)
        stated = " ".join(K.height_notes(K.Design(villa(slab_t=0.25, parapet_h=1.2))))
        self.assertNotIn("افتراض", stated)

    def test_the_approved_file_says_where_the_ceiling_hangs_under_a_reserve(self):
        with tempfile.TemporaryDirectory(prefix="acs-heights-") as folder:
            told = {}
            for name, model in (("warehouse", warehouse()), ("villa", villa())):
                path = Path(folder) / (name + ".gltf")
                acs_compiler.compile_building(acs_roof.with_default_roof(model)[0], str(path))
                rows = json.loads(path.read_text(encoding="utf-8"))["scenes"][0]["extras"]["acs_levels"]
                told[name] = [row.get("clear_height_m") for row in rows]
        self.assertEqual(told["warehouse"][0], 10.0)
        self.assertEqual(set(told["villa"]), {None})


PAGE = """import * as G from './public/app/core/storey-geometry.mjs';
import fs from 'node:fs';
const out=JSON.parse(fs.readFileSync(0,'utf8')).map(({model,rows})=>{
  rows=rows.map(row=>({...row,rooms:model.floors[row.level.template].rooms}));
  return {slab:G.slabThickness(model),parapet:G.parapetHeight(model),storey:G.storeyHeight(model),clear:G.clearHeight(model),
    levels:rows.map(here=>{const {rects,holes}=G.plate(model,rows,here);
      return {walls:[...G.wallHeights(model,rows,here).values()],rects,holes,sky:here.rooms.map(G.openToSky)};})};
});
process.stdout.write(JSON.stringify(out));"""


class ThePageHoldsTheSameRules(unittest.TestCase):
    maxDiff = None

    def rounded(self, value):
        return [self.rounded(v) for v in value] if isinstance(value, (list, tuple)) else round(float(value), 5)

    def test_the_drafts_3d_answers_as_the_files_do(self):
        # The page's draft draws the pool with the site: its court's opening is not in its plate.
        dry = villa()
        dry["site"].pop("features")
        models = [acs_roof.with_default_roof(m)[0] for m in
                  (warehouse(), dry, dict(dry, floor_height=4.0), dict(dry, floor_height=3.4, slab_t=0.25, parapet_h=1.2),
                   dict(dry, floor_height=3.1), basement(), overhang(), tall_hall(), basement_core(),
                   court([room("hall", "storage", [2, 2, 12, 12])]), court([room("hall", "storage", [2, 2, 12, 4])]),
                   court([room("well", "light_well", [5, 6, 3, 4]), room("cars", "parking", [8, 2, 6, 12])]),
                   court([room("st", "storage", [8, 6, 3, 4])], first=0))]
        asked = [{"model": m, "rows": [{"level": level, "index": level["index"], "at": SG.level_elevation(level, m["floor_height"])}
                                       for level in m["levels"]]} for m in models]
        ran = subprocess.run(["node", "--input-type=module", "-e", PAGE], cwd=ROOT, input=json.dumps(asked, ensure_ascii=False),
                             text=True, capture_output=True, timeout=120)
        self.assertEqual(ran.returncode, 0, ran.stderr[-3000:])
        for model, page in zip(models, json.loads(ran.stdout)):
            self.assertEqual([page[k] for k in ("slab", "parapet", "storey", "clear")],
                             [SG.slab_thickness(model)[0], SG.parapet_height(model), SG.storey_height(model), SG.clear_height(model)])
            for level, seen in zip(model["levels"], page["levels"]):
                rooms = model["floors"][level["template"]]["rooms"]
                rects, holes = SG.plate(model, level)
                self.assertEqual(self.rounded(seen["walls"]), self.rounded(list(SG.wall_heights(model, level).values())))
                self.assertEqual(self.rounded(seen["rects"]), self.rounded([rect for _, rect in rects]))
                self.assertEqual(sorted(self.rounded(seen["holes"])), sorted(self.rounded(holes)))
                self.assertEqual(seen["sky"], [SG.open_to_sky(r) for r in rooms])


class NoSecondRule(unittest.TestCase):
    def test_only_one_module_decides_a_slab_a_parapet_or_a_plate(self):
        """The copies are how the files came apart: a module that needs one of these asks
        acs_storey_geometry (or its one twin on the page)."""
        for word, readers in {
                # The kit's note says that a parapet is assumed; acs_arch keeps what a plan states.
                r'\.get\("(?:slab_t|parapet_h)"\)': {"acs_designer_draw.py", "acs_arch.py"},
                r"\b(?:SLAB|PARAPET|DECK)(?:_T|_H|_M|_MAX_M)\s*=\s*\d": set(),
                r"def (?:_?plated|_?plate_rects|_?court_pools|_?lift_shafts|_?wall_heights|_?slab_thickness)\b": set()}.items():
            owners = {p.name for p in ROOT.glob("acs_*.py") if re.search(word, p.read_text(encoding="utf-8"))}
            self.assertEqual(owners - readers, {"acs_storey_geometry.py"}, word)
        for word in (r"function (?:plated|plateOutset|slabThickness|wallHeights|deckRise)\b", r"COURT_ROLES\s*=\s*"):
            owners = {p.name for p in (ROOT / "public/app").rglob("*.*js") if re.search(word, p.read_text(encoding="utf-8"))}
            self.assertLessEqual(owners, {"storey-geometry.mjs"}, word)


if __name__ == "__main__":
    unittest.main()
