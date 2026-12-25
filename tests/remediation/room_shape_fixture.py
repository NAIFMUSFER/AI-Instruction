"""The plan the room-shape 3D suites share (room shapes, stage 3).

Standard library only: CI job 2 (no numpy) reads it through
test_room_shape_3d_parity.mjs, as job 1 does through test_room_shape_3d.py and the
delivery job through test_room_shape_ifc.py and test_room_shape_3d_exports.mjs.

    python3 tests/remediation/room_shape_fixture.py   # prints the plan as JSON
"""
from __future__ import annotations

import copy
import json
import math

T = 0.2            # the plan's walls
H = 3.0            # their height
FH = 3.2           # a storey


def shaped_building() -> dict:
    """Two storeys. The ground floor's hall has a curved bay on its north wall (a window
    across its chords) and a solid chamfer at its south-west corner; the bedroom a
    three-sided bay on its east wall (a door on its front) and an open chamfer at its
    south-east corner (a window on it). The upper floor covers both rooms."""
    return {
        "meta": {"type": "residential", "name": "shapes"}, "site": {"w": 22.0, "d": 16.0},
        "wall_t": T, "wall_h": H, "floor_height": FH,
        "levels": [{"index": 0, "template": "g", "name": "ground"}, {"index": 1, "template": "u", "name": "upper"}],
        "floors": {
            "g": {"rooms": [
                {"id": "hall", "name": "hall", "role": "living", "rect": [3.0, 4.0, 8.0, 6.0],
                 "doors": [{"id": "hall_d", "edge": "S", "offset": 4.0, "width": 1.0, "height": 2.1}],
                 "bays": [{"id": "hall_bay", "edge": "N", "kind": "semicircle", "offset": 4.0, "width": 3.0,
                           "depth": 1.2, "windows": [{"id": "hall_bay_w", "facet": 0, "offset": 1.9, "width": 1.6,
                                                      "height": 1.4, "sill": 0.9}]}],
                 "chamfers": [{"id": "hall_ch", "corner": "SW", "size": 1.2, "residual": "solid"}]},
                {"id": "bed", "name": "bed", "role": "bedroom", "rect": [11.0, 4.0, 5.0, 6.0],
                 "doors": [{"id": "bed_d", "edge": "W", "offset": 4.5, "width": 0.9, "height": 2.1}],
                 "bays": [{"id": "bed_bay", "edge": "E", "kind": "polygon3", "offset": 3.0, "width": 2.6, "depth": 0.8,
                           "angle_deg": 60, "doors": [{"id": "bed_bay_d", "facet": 1, "offset": 0.8, "width": 0.8,
                                                       "height": 2.1}]}],
                 "chamfers": [{"id": "bed_ch", "corner": "SE", "size": 1.0, "residual": "outside",
                               "windows": [{"id": "bed_ch_w", "offset": 0.707, "width": 0.6, "height": 1.2,
                                            "sill": 1.0}]}]}]},
            "u": {"rooms": [{"id": "upper", "name": "upper", "role": "living", "rect": [3.0, 4.0, 13.0, 6.0],
                             "doors": [{"id": "up_d", "edge": "S", "offset": 6.0, "width": 0.9, "height": 2.1}]}]}}}


def ground_plate_area() -> float:
    """The ground plate, m²: the two rooms' outlines (the solid corner filled) grown to their
    walls' outer faces with mitred corners, A + g·P + g²·Σtan(turn / 2), read once where the
    two rooms meet (their shared 6 m edge and its four square corners)."""
    import acs_room_shape as RS
    hall, bed = copy.deepcopy(shaped_building()["floors"]["g"]["rooms"])
    del hall["chamfers"]
    g, total = T / 2, -2 * 6.0 * T / 2 - 4 * (T / 2) ** 2
    for room in (hall, bed):
        pts = RS.footprint(room)
        if RS._signed_area(pts) < 0:
            pts = pts[::-1]
        sides = [(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:] + pts[:1])]
        turns = [math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1]) for u, v in zip(sides, sides[1:] + sides[:1])]
        total += abs(RS._signed_area(pts)) + g * sum(math.hypot(*u) for u in sides) + g * g * sum(math.tan(v / 2) for v in turns)
    return total


def plain(model: dict) -> dict:
    """The same plan with every bay and chamfer taken away."""
    out = copy.deepcopy(model)
    for floor in out["floors"].values():
        for room in floor["rooms"]:
            room.pop("bays", None)
            room.pop("chamfers", None)
    return out


if __name__ == "__main__":
    print(json.dumps({"model": shaped_building(), "T": T, "H": H, "FH": FH}, ensure_ascii=False))
