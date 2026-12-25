"""Buildings drawn for the tests, holding what the saved fixtures do not (not a test file).

No customer's rooms, names or numbers. ``house`` has furniture, a basement parking hall, a
boundary wall with gates and a pool; ``workshop`` has racks, a lane, work stations and
columns off the middle of the room; ``office`` is the plain one.
"""
WALLS = {"walls": "full"}


def _room(rid, role, rect, *doors, name=None, windows=(), **more):
    return dict({"id": rid, "role": role, "name": name or rid, "rect": list(rect), "objects": [],
                 "doors": [{"id": "%s_%d" % (rid, i), "edge": edge, "offset": offset, "width": 1.0, "height": 2.1}
                           for i, (edge, offset) in enumerate(doors)],
                 "windows": [{"id": "%s_w%d" % (rid, i), "edge": edge, "offset": offset, "width": 1.4, "height": 1.3,
                              "sill": 0.9} for i, (edge, offset) in enumerate(windows)]}, **{**WALLS, **more})


def _building(kind, site, height, *storeys, at=(0, 0)):
    """``storeys``: (index, template, name, rooms); ``at``: the building's corner on the plot."""
    for _, _, _, rooms in storeys:
        for room in rooms:
            room["rect"] = [room["rect"][0] + at[0], room["rect"][1] + at[1], *room["rect"][2:]]
    return {"meta": {"type": kind}, "site": site, "floor_height": height, "wall_h": height, "wall_t": 0.2,
            "levels": [{"id": template, "index": index, "name": name, "template": template,
                        "elevation": round(index * height, 2), "height": height}
                       for index, template, name, _ in storeys],
            "floors": {template: {"rooms": rooms} for _, template, _, rooms in storeys}}


def office():
    """Three rooms, a meeting room and a WC on one corridor, two storeys."""
    def storey(tag, *street):
        return [_room(tag + "_hall", "corridor", [0, 3, 12, 2], ("N", 2), ("N", 6), ("N", 10), ("S", 1.5), ("S", 4),
                      ("S", 8), *street),
                _room(tag + "_office_1", "office", [0, 0, 4, 3], ("S", 2), windows=[("N", 2)]),
                _room(tag + "_office_2", "office", [4, 0, 4, 3], ("S", 2), windows=[("N", 2)]),
                _room(tag + "_office_3", "office", [8, 0, 4, 3], ("S", 2), windows=[("N", 2)]),
                _room(tag + "_stair", "stairs", [0, 5, 3, 5.5], ("N", 1.5)),
                _room(tag + "_wc", "toilet", [3, 5, 2, 2.5], ("N", 1)),
                _room(tag + "_meeting", "meeting", [5, 5, 7, 5.5], ("N", 3), windows=[("S", 3)])]
    return _building("office", {"w": 24, "d": 24}, 3.4, (0, "ground", "الدور الأرضي", storey("g", ("W", 1))),
                     (1, "upper", "الدور الأول", storey("u")))


def house():
    """Two storeys over a parking hall, furnished, inside a wall with a gate for cars and one for people."""
    sofa = {"name": "sofa", "x": 1.3, "z": 0.9, "w": 2.2, "d": 0.9, "h": 0.8}
    bed = {"id": "bed", "kind": "bed", "name": "سرير", "x": 1.4, "z": 1.6, "w": 1.8, "d": 2.0, "h": 0.6}
    chest = {"name": "chest", "x": 1.0, "z": 8.6, "w": 1.6, "d": 0.6, "h": 0.9}
    car = {"id": "car", "kind": "car", "name": "سيارة", "x": 2.0, "z": 3.0, "w": 1.9, "d": 4.6, "h": 1.5}
    stair = ("stairs", [5, 4, 3, 5.5])
    ground = [_room("hall", "entrance", [5, 0, 3, 4], ("N", 1.5), ("W", 2), ("E", 2), ("S", 1.5), name="المدخل"),
              _room("living", "living", [0, 0, 5, 9.5], ("E", 2), name="الصالة", windows=[("W", 4)], furniture=[sofa]),
              _room("kitchen", "kitchen", [8, 0, 4, 4], ("W", 2), ("S", 1), name="المطبخ", windows=[("E", 2)]),
              _room("bath", "bathroom", [8, 4, 4, 5.5], ("N", 1), name="الحمام", windows=[("E", 1)]),
              _room("stair_g", *stair, ("N", 1.5), name="الدرج", core_id="s1")]
    upper = [_room("landing", "corridor", [5, 0, 3, 4], ("W", 2), ("E", 2), ("S", 1.5), name="الموزع", windows=[("N", 1.5)]),
             _room("bed1", "bedroom", [0, 0, 5, 9.5], ("E", 2), name="غرفة النوم", windows=[("W", 4)], objects=[bed],
                   furniture=[chest]),
             _room("bed2", "bedroom", [8, 0, 4, 9.5], ("W", 2), name="غرفة الأطفال", windows=[("E", 2)]),
             _room("stair_u", *stair, ("N", 1.5), name="الدرج", core_id="s1")]
    below = [_room("cars", "parking", [0, 0, 5, 9.5], ("E", 6), name="مواقف القبو", objects=[car]),
             _room("stair_b", *stair, ("W", 2), name="الدرج", core_id="s1")]
    site = {"w": 24, "d": 22, "boundary_wall": True, "boundary_wall_h": 2.4, "features": [
        {"id": "gate_car", "role": "gate", "name": "بوابة السيارات", "edge": "N", "x": 3, "width": 3.5},
        {"id": "gate_walk", "role": "gate", "name": "بوابة المدخل", "edge": "N", "x": 12, "width": 1.2},
        {"id": "pool", "kind": "pool", "name": "المسبح", "rect": [2, 17.5, 6, 3]},
        {"id": "garden", "kind": "garden", "name": "الحديقة", "rect": [10, 17.5, 9, 3]}]}
    return _building("villa", site, 3.2, (-1, "basement", "القبو", below), (0, "ground", "الدور الأرضي", ground),
                     (1, "upper", "الدور الأول", upper), at=(6, 6))


def workshop():
    """One tall hall with racks, a lane, work stations and four columns, two rooms at its side, and
    a wall around the land whose height is not stated (the drawing kit then takes its own)."""
    column = lambda i, x, z: {"id": "c%d" % i, "kind": "column", "name": "عمود", "x": x, "z": z, "w": 0.5, "d": 0.5, "h": 7}
    hall = _room("hall", "storage", [0, 0, 24, 16], ("W", 3), ("E", 3), name="صالة التخزين",
                 racks=[{"id": "r1", "kind": "pallet", "x": 2, "z": 2, "w": 12, "d": 6, "levels": 3, "dir": "x"}],
                 lanes=[{"id": "l1", "kind": "forklift", "x": 1, "z": 11, "w": 20, "d": 2.5, "dir": "x"}],
                 stations=[{"id": "s1", "kind": "pack", "x": 16, "z": 2, "w": 1.8, "d": 0.9, "count": 2, "dir": "x"}],
                 docks=[{"id": "d1", "name": "رصيف 1", "edge": "S", "offset": 5, "width": 3, "height": 3.5}],
                 objects=[column(1, 5, 9), column(2, 17, 9), column(3, 5, 14.5), column(4, 17, 14.5)])
    side = [_room("office", "office", [24, 0, 5, 6], ("W", 3), name="المكتب", windows=[("E", 3)], wall_h=3.2),
            _room("wc", "toilet", [24, 6, 5, 3], ("E", 1.5), name="دورة المياه", wall_h=3.2)]
    site = {"w": 45, "d": 38, "boundary_wall": True, "features": [
        {"id": "gate", "role": "gate", "name": "بوابة الشاحنات", "edge": "S", "x": 9, "width": 5}]}
    return _building("warehouse", site, 7.0,
                     (0, "ground", "الدور الأرضي", [hall] + side), at=(8, 6))
