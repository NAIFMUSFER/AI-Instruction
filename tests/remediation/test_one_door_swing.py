#!/usr/bin/env python3
"""One decision of how each door opens, in every file ACS gives (audit, 25 Dec 2026).

The designer's PDF, DXF and model, the approved sheets, the IFC and the 3D walk each
decided for themselves: about half the doors opened the other way between the designer's
sheets and the approved ones, over a third between the designer's own PDF and DXF, and a
side the plan states (``swing_into``) was read by the PDF alone. The decision is taken
once, in acs_storey_geometry.door_swings, and every file is read back here against a
table written by hand. Synthetic plans only; no provider call, no network.
"""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path
import re
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests" / "remediation")]

import acs_compiler  # noqa: E402
import acs_designer_draw as K  # noqa: E402
import acs_plan_drafting as D  # noqa: E402
import acs_storey_geometry as SG  # noqa: E402

T = 0.2


def door(did, edge, offset, width=0.9, **more):
    return dict({"id": did, "edge": edge, "offset": offset, "width": width, "height": 2.1, "material": "wood"}, **more)


def room(rid, role, rect, doors=(), **more):
    return dict({"id": rid, "name": rid, "role": role, "rect": list(rect), "walls": ["N", "S", "E", "W"],
                 "doors": list(doors), "windows": []}, **more)


def building(rooms, kind="villa"):
    return {"meta": {"type": kind, "name": "اختبار الأبواب"}, "wall_t": T, "wall_h": 3.0, "floor_height": 3.2,
            "site": {"w": 24, "d": 24}, "levels": [{"id": "L0", "index": 0, "template": "g", "name": "الدور الأرضي"}],
            "floors": {"g": {"rooms": rooms}}}


def flat():
    """A corridor that lists the doors of the rooms along it, as many designs write them."""
    return building([
        room("corridor", "corridor", [2, 6, 10, 1.5], [
            door("to_bed", "N", 3.4), door("to_bath", "N", 5.0), door("to_lift", "N", 7.4, 1.0),
            door("way_out", "W", 0.75, 1.0, kind="emergency_exit")]),
        room("bed", "bedroom", [2, 2, 4, 4]),
        room("bath", "bathroom", [6, 2, 2.4, 4]),
        room("lift", "elevator", [8.4, 2, 2, 4]),
        room("living", "living", [2, 7.5, 6, 5], [door("wide", "N", 3.0, 1.6)]),
        room("office", "office", [8, 7.5, 4, 5], [door("stated", "N", 1.0, swing_into="corridor")]),
        room("terrace", "terrace", [2, 12.5, 6, 3], [door("garden", "N", 1.0)])])


# id: (wall line, how it opens, +1 to larger z or x / -1 to smaller, its hinges along the wall)
FLAT = {
    "to_bed": (6.0, "single", -1, [5.85]),              # into the bedroom, on the jamb by its corner
    "to_bath": (6.0, "single", -1, [6.55]),
    "to_lift": (6.0, "sliding", None, []),              # a lift's door slides
    "way_out": (2.0, "single", -1, [6.25]),             # an emergency exit opens outward
    "wide": (7.5, "double", 1, [4.2, 5.8]),
    "stated": (7.5, "single", -1, [9.45]),              # the plan says into the corridor: its corner is x = 12
    "garden": (12.5, "single", -1, [2.55]),             # into the living room, not onto the terrace
}


def expected(table):
    return {did: (style, side, [round(h, 2) for h in hinges]) for did, (_, style, side, hinges) in table.items()}


def by_opening(table, model):
    """(axis, wall line, centre) of each door of the table."""
    out = {}
    for r in model["floors"]["g"]["rooms"]:
        for d in r["doors"]:
            axis = "x" if d["edge"] in "NS" else "z"
            x, z, w, depth = r["rect"]
            fixed = {"N": z, "S": z + depth, "W": x, "E": x + w}[d["edge"]]
            out[(axis, round(fixed, 2), round((x if axis == "x" else z) + d["offset"], 2))] = d["id"]
    return out


def sides(axis, fixed, leaves):
    """(+1 or -1, hinges) of drawn leaves [(hinge, open end)], plan points."""
    k, u = (1, 0) if axis == "x" else (0, 1)
    found = {1 if tip[k] > fixed else -1 for _, tip in leaves}
    return (found.pop() if len(found) == 1 else found or None), sorted(round(hinge[u], 2) for hinge, _ in leaves)


def read_sheets(model, ids):
    out = {}
    for d in D.level_drafting(model, 0, [], [])["doors"]:
        did = ids[(d["axis"], round(d["fixed"], 2), round((d["a"] + d["b"]) / 2, 2))]
        side, hinges = sides(d["axis"], d["fixed"], [(l["hinge"], l["open"]) for l in d["leaves"]])
        out[did] = (d["kind"], side, hinges)
    return out


def read_kit_pdf(model, ids):
    """The leaves the designer's PDF draws: its plan's own lines from the hinge."""
    design = K.Design(copy.deepcopy(model))
    out = {}
    for o in design.floor(design.levels[0]).openings:
        did = ids[(o["axis"], round(o["fixed"], 2), round(o["c"], 2))]
        leaves = []
        for hinge, _, radius, into in K.door_leaves(o):
            points = (hinge, o["fixed"]), (hinge, o["fixed"] + into * radius)
            leaves.append(points if o["axis"] == "x" else tuple(p[::-1] for p in points))
        side, hinges = sides(o["axis"], o["fixed"], leaves)
        out[did] = (o["style"], side, hinges)
    return out


def read_kit_dxf(model, ids):
    """{(axis, wall line, centre): (side, hinges)} from the arcs of the designer's DXF."""
    import ezdxf
    with tempfile.TemporaryDirectory(prefix="acs-swing-") as folder:
        path = str(Path(folder) / "plans.dxf")
        K.write_dxf(K.Design(copy.deepcopy(model)), path)
        arcs = [e for e in ezdxf.readfile(path).blocks["FLOOR_L0"] if e.dxftype() == "ARC" and e.dxf.layer == "A-DOOR"]
    return arcs


def read_kit_model(model, ids):
    """The open leaves of the designer's 3D model, at the opening they stand beside."""
    design = K.Design(copy.deepcopy(model))
    leaves = [b for b in K.build_model(design).boxes if b[1] == "door"]
    out = {}
    for (axis, fixed, centre), did in ids.items():
        width = next(d["width"] for r in model["floors"]["g"]["rooms"] for d in r["doors"] if d["id"] == did)
        found = []
        for _, _, x0, _, z0, x1, _, z1 in leaves:
            u0, u1, v0, v1 = (x0, x1, z0, z1) if axis == "x" else (z0, z1, x0, x1)
            if u1 - u0 < 0.06 and centre - width / 2 - 0.01 <= u0 and u1 <= centre + width / 2 + 0.01 \
                    and min(abs(v0 - fixed), abs(v1 - fixed)) < T / 2 + 0.01:
                found.append((round((u0 if (u0 + u1) / 2 < centre else u1), 2), 1 if (v0 + v1) / 2 > fixed else -1,
                              round(v1 - v0, 2)))
        out[did] = ({s for _, s, _ in found}, sorted(h for h, _, _ in found), sorted({r for _, _, r in found}))
    return out


def read_gltf(model, ids):
    """What the approved 3D tells the page's walk about each door."""
    with tempfile.TemporaryDirectory(prefix="acs-swing-") as folder:
        path = Path(folder) / "m.gltf"
        acs_compiler.compile_building(copy.deepcopy(model), str(path))
        nodes = json.loads(path.read_text(encoding="utf-8"))["nodes"]
    rooms = {r["id"]: r for r in model["floors"]["g"]["rooms"]}
    out = {}
    for node in nodes:
        if not node["name"].startswith("DOOR|"):
            continue
        _, _, rid, index = node["name"].split("|")
        d = rooms[rid]["doors"][int(index)]
        told = (node.get("extras") or {}).get("acs_door") or {}
        axis, fixed, _ = next(k for k, v in ids.items() if v == d["id"])
        side, hinges = sides(axis, fixed, [(l["hinge"], l["open"]) for l in told.get("leaves") or []])
        out[d["id"]] = (told.get("style"), side, hinges)
    return out


IFC_OPERATION = {"SINGLE_SWING_LEFT": "single", "SINGLE_SWING_RIGHT": "single", "DOUBLE_DOOR_SINGLE_SWING": "double",
                 "DOUBLE_DOOR_SLIDING": "sliding", "ROLLINGUP": "roller"}


def read_ifc(model, ids):
    """Each IfcDoor's operation, with the side its positive y-axis points to and the hinge
    its operation names (IFC4: the panel swings towards +y; left and right looking along it)."""
    from test_shape_byte_identity import PlanLockWorkspace, _force_approve, existing_geometry_verifier
    from tools.acs_plan_ifc_export import export_approved_ifc
    ws = PlanLockWorkspace(verifier=existing_geometry_verifier)
    rev = ws.propose(copy.deepcopy(model), brief="مخطط", requirements=[], expected_head=None, note="doors")
    _force_approve(ws, rev.id)
    with tempfile.TemporaryDirectory(prefix="acs-swing-") as folder:
        path = Path(folder) / "m.ifc"
        export_approved_ifc(ws, rev.id, path)
        text = path.read_text(encoding="utf-8")
    rows = dict(re.findall(r"^(#\d+)=(.*);$", text, re.M))

    def args(ref):
        return re.match(r"\w+\((.*)\)$", rows[ref]).group(1)

    def numbers(ref):
        return [float(v) for v in re.findall(r"-?\d+\.?\d*(?:E-?\d+)?", args(ref))]
    out = {}
    for row in rows.values():
        if not row.startswith("IFCDOOR("):
            continue
        fields = re.findall(r"'(?:[^']|'')*'|[^,()]+", row[len("IFCDOOR("):-1])
        tag, operation, width = fields[7].strip("'"), fields[11].strip("."), float(fields[9])
        place = re.findall(r"#\d+", args(fields[5]))[-1]
        point, _, xdir = (re.findall(r"#\d+", args(place)) + [None, None])[:3]
        (x, y, *_), (dx, dy, *_) = numbers(point), (numbers(xdir) if xdir else (1.0, 0.0, 0.0))
        did = tag
        axis, fixed, _ = next(k for k, v in ids.items() if v == did)
        across = (-dy, dx)                                   # the local y-axis, IFC x east and y north
        side = round(-across[1]) if axis == "x" else round(across[0])
        hinges = {"SINGLE_SWING_LEFT": [0.0], "SINGLE_SWING_RIGHT": [width], "DOUBLE_DOOR_SINGLE_SWING": [0.0, width]}.get(operation, [])
        ends = [(x + dx * h, -(y + dy * h)) for h in hinges]
        style = IFC_OPERATION.get(operation, operation)
        out[did] = (style, side if hinges else None, sorted(round(p[0] if axis == "x" else p[1], 2) for p in ends))
    return out


class OneDecisionInEveryFile(unittest.TestCase):
    def setUp(self):
        self.model = flat()
        self.ids = by_opening(FLAT, self.model)
        self.want = expected(FLAT)

    def test_the_approved_sheets(self):
        self.assertEqual(read_sheets(self.model, self.ids), self.want)

    def test_the_designers_pdf(self):
        self.assertEqual(read_kit_pdf(self.model, self.ids), self.want)

    def test_the_designers_dxf(self):
        want = sorted((round(h, 2), round(w / (2 if s == "double" else 1), 2)) for did, (_, s, _, hs) in FLAT.items() for h in hs
                      for w in [next(d["width"] for r in self.model["floors"]["g"]["rooms"] for d in r["doors"] if d["id"] == did)])
        arcs = read_kit_dxf(self.model, self.ids)
        got = []
        for did, (fixed, style, side, hinges) in FLAT.items():
            axis = next(k[0] for k, v in self.ids.items() if v == did)
            for hinge in hinges:
                here = [e for e in arcs if math.hypot(e.dxf.center.x - (hinge if axis == "x" else fixed + side * T / 2),
                                                      -e.dxf.center.y - (fixed + side * T / 2 if axis == "x" else hinge)) < 0.01]
                self.assertEqual(len(here), 1, "%s: one arc about its hinge %s" % (did, hinge))
                middle = math.radians((here[0].dxf.start_angle + ((here[0].dxf.end_angle - here[0].dxf.start_angle) % 360) / 2))
                across = -math.sin(middle) if axis == "x" else math.cos(middle)
                self.assertEqual(1 if across > 0 else -1, side, did)
                got.append((round(hinge, 2), round(here[0].dxf.radius, 2)))
        self.assertEqual(sorted(got), want, "every leaf as wide as its door")
        self.assertEqual(len(arcs), len(want))

    def test_the_designers_model(self):
        found = read_kit_model(self.model, self.ids)
        for did, (_, style, side, hinges) in FLAT.items():
            if hinges:
                self.assertEqual(found[did][:2], ({side}, [round(h, 2) for h in hinges]), did)
        self.assertEqual(found["to_bed"][2], [0.9])

    def test_the_approved_model(self):
        self.assertEqual(read_gltf(self.model, self.ids), self.want)

    def test_the_ifc(self):
        self.assertEqual(read_ifc(self.model, self.ids), self.want)


class TheDecision(unittest.TestCase):
    def swings(self, rooms, industrial=False):
        found = SG.door_swings(rooms, industrial, T)
        return {s["records"][0][2]["id"]: s for s in found}

    def test_a_stated_side_wins_over_an_exit_and_is_never_turned(self):
        rooms = [room("dining", "dining", [2, 2, 5, 4]),
                 room("pantry", "pantry", [2, 6, 3, 1.8], [door("p1", "N", 2.0, swing_into="pantry"),
                                                           door("p2", "S", 2.0, swing_into="pantry"),
                                                           door("x", "W", 0.9, 0.8, kind="exit", swing_into="in")]),
                 room("kitchen", "kitchen", [2, 7.8, 5, 4])]
        found = self.swings(rooms)
        self.assertEqual({k: (s["side"], s["into"], s["basis"]) for k, s in found.items()},
                         {"p1": (1, "pantry", "STATED"), "p2": (-1, "pantry", "STATED"), "x": (1, "pantry", "STATED")})
        self.assertNotEqual(found["p1"]["leaves"][0][0], found["p2"]["leaves"][0][0],
                            "the two stated leaves would cross on one jamb: one takes its other jamb")

    def test_the_side_is_stated_by_either_room_and_by_out(self):
        for said, side in (("a", -1), ("b", 1), ("out", 1), ("inside", -1)):
            rooms = [room("a", "bedroom", [0, 0, 4, 4], [door("d", "S", 1.0, swing_into=said)]), room("b", "living", [0, 4, 4, 4])]
            self.assertEqual(self.swings(rooms)["d"]["side"], side, said)

    def test_no_door_opens_into_a_corridor_a_stair_or_the_open_air(self):
        for role in ("corridor", "stairs", "balcony", "terrace", "courtyard"):
            # The way through is the smaller space, so its area alone would take the door.
            rooms = [room("way", role, [0, 4, 4, 1.4], [door("d", "N", 1.0)]), room("office", "office", [0, 0, 4, 4])]
            self.assertEqual(self.swings(rooms)["d"]["into"], "office", role)

    def test_an_exit_onto_a_yard_the_plan_draws_opens_outward(self):
        rooms = [room("hall", "warehouse", [0, 0, 12, 8], [door("d", "S", 3.0, 1.0, kind="exit")]),
                 room("yard", "yard", [0, 8, 12, 6], walls="none")]
        found = self.swings(rooms, True)["d"]
        self.assertEqual((found["side"], found["into"], found["basis"]), (1, None, "EXIT_OUTWARD"))

    def test_a_basement_car_park_is_a_room_and_not_the_open_air(self):
        """Its door to the stair or the lobby opened into the stair, as if the hall were a yard."""
        for role in ("stairs", "corridor"):
            rooms = [room("cars", "parking", [0, 0, 12, 12], [door("d", "S", 3.0, 1.2)]), room("way", role, [2, 12, 3, 6])]
            [below], [yard] = SG.door_swings(rooms, False, T, -1), SG.door_swings(rooms, False, T, 0)
            self.assertEqual((below["into"], below["side"]), ("cars", -1), role)
            self.assertEqual(yard["into"], "way", role)
        stored = [room("cars", "parking", [0, 0, 12, 12], [door("d", "S", 3.0)]), room("tank", "storage", [2, 12, 3, 6])]
        self.assertEqual(SG.door_swings(stored, False, T, -1)[0]["into"], "tank", "a store's door still opens into the store")

    def test_every_file_knows_that_the_car_park_is_below_ground(self):
        model = building([room("cars", "parking", [2, 2, 12, 12], [door("d", "S", 3.0, 1.2)]), room("way", "stairs", [4, 14, 3, 6])])
        model["levels"][0]["index"] = -1
        table = {"d": (14.0, "single", -1, [4.4])}
        ids = by_opening(table, model)
        self.assertEqual({d["swing_room"] for d in D.level_drafting(model, -1, [], [])["doors"]}, {"cars"})
        self.assertEqual(read_kit_pdf(model, ids), expected(table))
        self.assertEqual(read_gltf(model, ids), expected(table))

    def test_the_car_parks_way_out_opens_outward_on_the_page_and_the_sheets(self):
        """An emergency exit from the hall to its ramp was not marked at all."""
        from acs_workspace_service import plan_openings
        rooms = [room("cars", "parking", [2, 2, 12, 12], [door("out", "E", 3.0, 1.0, kind="emergency_exit")]),
                 room("way", "ramp", [14, 2, 4, 12])]
        model = building(rooms)
        model["levels"][0]["index"] = -1
        [row] = [r for r in plan_openings(model) if r["kind"] == "doors"]
        self.assertEqual((row.get("exit"), row.get("outward")), (True, 1))
        self.assertEqual(SG.door_swings(rooms, False, T, -1)[0]["side"], 1)

    def test_a_leaf_the_plan_states_is_kept_on_a_wide_industrial_door(self):
        """A cold store's sliding door of 3.5 m was drawn and exported as a roller shutter."""
        for said, style in (({"kind": "sliding"}, "sliding"), ({"name": "باب منزلق معزول"}, "sliding"), ({"kind": "double"}, "double"),
                            ({"kind": "hinged"}, "double"), ({"leaves": 2}, "double"), ({"kind": "emergency_exit"}, "double"),
                            ({"kind": "roller"}, "roller"), ({"kind": "dock_door"}, "roller"), ({}, "roller"),
                            ({"material": "glass"}, "double")):
            self.assertEqual(SG.leaf_style(dict(door("d", "S", 5.0, 3.5), **said), industrial=True), style, said)
        for said, style in (({}, "sliding"), ({"kind": "hinged"}, "single")):
            self.assertEqual(SG.leaf_style(dict(door("d", "S", 1.0, 1.1), **said), rooms=[{"role": "elevator"}]), style, said)

    def test_in_and_out_are_said_of_the_room_that_lists_the_door(self):
        """The import writes a door on both of its rooms: «in» turned round on the second."""
        from acs_residential_access import mirror_shared_doors
        for said, into in (("in", "majlis"), ("out", "aliving"), ("majlis", "majlis"), ("aliving", "aliving")):
            for rid in ("majlis", "zmajlis"):                 # listed first, then last, by its id
                rooms = [room(rid, "majlis", [0, 0, 4, 4], [door("d", "S", 1.0, swing_into=said.replace("majlis", rid))]),
                         room("aliving", "living", [0, 4, 4, 4])]
                before = SG.door_swings(rooms, False, T)[0]
                mirror_shared_doors(building(rooms))
                [after] = SG.door_swings(rooms, False, T)
                self.assertEqual(len(after["records"]), 2)
                for found in (before, after):
                    self.assertEqual((found["into"], found["basis"]), (into.replace("majlis", rid), "STATED"), (said, rid))

    def test_a_door_listed_by_both_rooms_is_one_decision(self):
        rooms = [room("a", "bedroom", [0, 0, 4, 4], [door("d1", "S", 1.0)]),
                 room("b", "corridor", [0, 4, 4, 1.4], [door("d2", "N", 1.0)])]
        [swing] = SG.door_swings(rooms, False, T)
        told = SG.swing_of([swing])
        self.assertEqual(len(told), 2)
        self.assertEqual({s["into"] for s in told.values()}, {"a"})


class NoSecondRule(unittest.TestCase):
    def test_only_one_module_reads_a_stated_side_or_decides_a_leaf(self):
        """A second reader is how the outputs came apart: what a plan says of a door's
        opening is read in acs_storey_geometry alone."""
        for word in ("swing_into", r"EXIT_KINDS\s*=", r"(?:ROLLER|SLIDING)_\w+\s*=\s*re\.", "def open_passage", r"PRIVATE_ROLES\s*="):
            readers = {p.name for p in ROOT.glob("acs_*.py") if re.search(word, p.read_text(encoding="utf-8"))}
            self.assertEqual(readers - ALLOWED.get(word, set()), {"acs_geometry_contract.py" if word.startswith("def") else "acs_storey_geometry.py"}, word)


ALLOWED = {}


if __name__ == "__main__":
    unittest.main()
