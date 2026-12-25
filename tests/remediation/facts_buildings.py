"""Nine small buildings, one of each kind the product draws, for the tests that compare
its outputs (test_plain_facts.py, test_same_facts_everywhere.py).

Built in Python on purpose, as typology_fixtures.py is: test_validate_against_real_models.py
scans every tests/**/*.json for building models. Each has something two outputs once gave
differently: a basement hall with its ramp, flats over their car park, a basement whose cars are
drawn one by one, truck bays beside car stalls, a court open to the sky, a recessed porch, a mezzanine, two basements, streets
written as objects.
"""
import copy
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
for _path in (ROOT / "tools", ROOT, ROOT / "tests/remediation"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from typology_fixtures import connect, finish, mosque, office, outside_door, room  # noqa: E402

FLOOR, WALL_H, WALL_T = 3.5, 3.1, 0.2
ONE = {"y": 0, "count": 1, "pitch": 1, "dir": "x"}         # what the approved 3D asks of an item besides its size


def _rooms(*rooms):
    return {r["id"]: r for r in rooms}


def _building(kind, site, storeys, floors, **more):
    """``storeys``: [(index, name, template)]; every elevation stated."""
    out = {"meta": {"name": "مبنى تجريبي", "type": kind, "north": "-Z", "acs_item_anchor": "centre"}, "site": site, "floor_height": FLOOR,
           "wall_h": WALL_H, "wall_t": WALL_T,
           "levels": [{"index": i, "name": name, "template": t, "elevation": round(i * FLOOR, 3)}
                      for i, name, t in storeys],
           "floors": {t: {"rooms": list(rooms.values())} for t, rooms in floors.items()}}
    out.update(more)
    return copy.deepcopy(out)


def home():
    """A villa over a basement hall with its ramp: a court, a porch recessed into the front, a pool,
    a boundary wall with two gates."""
    b = _rooms(room("b_cars", "موقف القبو", "parking_hall", (2, 4, 9, 7)),
               room("b_ramp", "منحدر السيارات", "ramp", (11, 4, 4, 13)),
               room("b_hall", "صالة القبو", "hall", (2, 11, 6, 3)),
               room("b_stairs", "درج القبو", "stairs", (8, 11, 3, 6)),
               room("b_store", "مخزن", "storage", (2, 14, 6, 3)))
    connect(b, "b_cars", "b_ramp", 3.5)
    for part in ("b_cars", "b_ramp"):
        b[part]["doors"][0]["leaf"] = False           # the way the cars drive: a gap in the wall, not a door
    connect(b, "b_cars", "b_hall")
    connect(b, "b_hall", "b_stairs")
    connect(b, "b_hall", "b_store")
    finish(b, window_roles=set())
    g = _rooms(room("majlis", "مجلس", "majlis", (2, 4, 6, 5)), room("living", "معيشة", "living", (8, 4, 7, 7)),
               room("court", "فناء داخلي", "courtyard", (2, 9, 3, 3)), room("hall", "موزع", "hall", (5, 9, 3, 5)),
               room("wc", "حمام الضيوف", "guest_toilet", (2, 12, 3, 2)), room("stairs", "الدرج", "stairs", (8, 11, 3, 6)),
               room("kitchen", "مطبخ", "kitchen", (11, 11, 4, 6)), room("dining", "طعام", "dining", (2, 14, 4, 3.4)),
               room("porch", "مدخل مسقوف", "porch", (6, 14, 2, 3), walls="none"))
    for a, c in (("majlis", "hall"), ("living", "hall"), ("court", "hall"), ("wc", "hall"), ("stairs", "hall"),
                 ("living", "kitchen"), ("dining", "hall")):
        connect(g, a, c)
    connect(g, "hall", "porch", 1.2)
    finish(g, skip_windows={"court", "stairs", "porch"})
    u = _rooms(room("bed1", "غرفة نوم رئيسية", "master_bedroom", (2, 4, 6, 5)), room("bed2", "غرفة نوم ٢", "bedroom", (8, 4, 7, 4)),
               room("well", "منور", "light_well", (2, 9, 3, 3)), room("lobby", "موزع علوي", "corridor", (5, 9, 3, 8)),
               room("bath1", "حمام رئيسي", "bathroom", (2, 12, 3, 2)), room("sitting", "جلسة علوية", "family_living", (8, 8, 7, 3)),
               room("stairs_u", "الدرج", "stairs", (8, 11, 3, 6)), room("bed3", "غرفة نوم ٣", "bedroom", (11, 11, 4, 4)),
               room("balcony", "شرفة", "balcony", (11, 15, 4, 2), walls="low"), room("bath2", "حمام مشترك", "bathroom", (2, 14, 3, 3)))
    for a, c in (("bed1", "lobby"), ("sitting", "lobby"), ("sitting", "bed2"), ("bath1", "lobby"), ("bath2", "lobby"),
                 ("stairs_u", "lobby"), ("bed3", "sitting"), ("bed3", "balcony")):
        connect(u, a, c)
    finish(u, skip_windows={"well", "stairs_u", "balcony"})
    site = {"w": 20.0, "d": 24.0, "streets": ["S"], "street_width_m": 15.0, "boundary_wall": True, "boundary_wall_h": 2.5, "features": [
        {"id": "pool", "kind": "pool", "name": "مسبح", "rect": [16, 6, 3, 8]},
        {"id": "garden", "kind": "green", "name": "حديقة", "rect": [2, 19, 9, 3]},
        {"id": "gate_walk", "kind": "gate", "name": "بوابة المشاة", "edge": "S", "x": 7.0, "width": 1.5},
        {"id": "gate_car", "kind": "gate", "name": "بوابة السيارات", "edge": "S", "x": 13.5, "width": 4.0}]}
    return _building("villa", site, [(-1, "القبو", "basement"), (0, "الدور الأرضي", "ground"), (1, "الدور الأول", "first")],
                     {"basement": b, "ground": g, "first": u})


def _core(prefix):
    core = _rooms(room(prefix + "stairs", "الدرج", "stairs", (12, 4, 3, 6)), room(prefix + "power", "غرفة كهرباء", "electrical", (15, 4, 2, 4)),
                  room(prefix + "lift", "مصعد", "elevator", (15, 8, 2, 2)), room(prefix + "lobby", "موزع", "corridor", (12, 10, 5, 6)))
    for part in ("stairs", "lift"):
        connect(core, prefix + part, prefix + "lobby")
    return core


def flats():
    """Two storeys of flats over a car park at street level: the cars stand under the building."""
    g = _core("g_")
    g.update(_rooms(room("cars_w", "مواقف السكان", "parking", (2, 4, 10, 12), walls="none", stalls=4),
                    room("cars_e", "مواقف الضيوف", "parking", (17, 4, 10, 12), walls="none")))
    connect(g, "g_lobby", "cars_w", 1.0)
    connect(g, "g_lobby", "cars_e", 1.0)
    connect(g, "g_power", "cars_e")
    outside_door(g, "g_lobby", "S", 1.8)
    g["g_lobby"].update(role="lobby", name="بهو المدخل")
    finish(g, window_roles=set())
    up = _core("t_")
    for side, x, name in (("w", 2, "شقة أ"), ("e", 17, "شقة ب")):
        unit = {"unit_id": side, "unit": name}
        up.update(_rooms(room(side + "_living", "معيشة " + name, "living", (x, 10, 10, 6), **unit),
                         room(side + "_bed", "غرفة نوم " + name, "bedroom", (x, 4, 4, 6), **unit),
                         room(side + "_bath", "حمام " + name, "bathroom", (x + 4, 4, 2.5, 6), **unit),
                         room(side + "_kitchen", "مطبخ " + name, "kitchen", (x + 6.5, 4, 3.5, 6), **unit)))
        for part in ("bed", "bath", "kitchen"):
            connect(up, side + "_living", side + "_" + part)
        connect(up, side + "_living", "t_lobby", 1.0)
    up["t_power"].update(role="laundry", name="غسيل شقة ب", unit_id="e", unit="شقة ب")
    connect(up, "t_power", "e_bed")
    finish(up, skip_windows={"t_stairs", "t_lift", "t_power", "w_bath", "e_bath"})
    site = {"w": 29.0, "d": 24.0, "streets": [{"side": "S", "width": 20.0}], "features": [
        {"id": "p1", "kind": "parking", "name": "مواقف الزوار", "rect": [2, 18, 10, 5.5], "bays": 4,
         "stalls": [[2 + 2.5 * k, 18, 2.5, 5.5] for k in range(4)]}]}
    return _building("apartment", site, [(0, "الدور الأرضي", "ground"), (1, "الدور الأول", "typical"), (2, "الدور الثاني", "typical")],
                     {"ground": g, "typical": up})


def stalls_below():
    """An office over a basement car park whose stalls are drawn one by one, as a design draws them:
    a row of five told by its count, one for a disabled driver, two more along the south, two turned
    to the east. Ten in all, in a hall whose area alone would take many more."""
    b = _rooms(room("cars", "مواقف الموظفين", "parking", (6, 3, 18, 16)), room("way_down", "منحدر السيارات", "ramp", (6, 19, 18, 4)),
               room("b_stairs", "الدرج", "stairs", (3, 3, 3, 6)), room("b_hall", "موزع القبو", "hall", (3, 9, 3, 14)))
    connect(b, "cars", "way_down", 3.5)
    for part in ("cars", "way_down"):
        b[part]["doors"][0]["leaf"] = False           # the way the cars drive: a gap in the wall, not a door
    connect(b, "cars", "b_hall")
    connect(b, "b_stairs", "b_hall")
    finish(b, window_roles=set())
    stall = lambda name, x, z, w=2.5, d=5.5, **more: dict(ONE, id=name, kind="parking", name="Parking", mat="floor", bays=1,
                                                          x=x, z=z, w=w, d=d, h=0.05, **more)
    b["cars"]["objects"] = [
        dict(stall("row", 1.6, 3.0), count=5, pitch=2.5), stall("accessible", 14.9, 3.0, 3.6),
        stall("s1", 1.6, 13.0), stall("s2", 4.1, 13.0), stall("e1", 15.0, 10.0, 5.5, 2.5), stall("e2", 15.0, 12.5, 5.5, 2.5),
        dict(ONE, id="sign", kind="parking_sign", name="لوحة المواقف", mat="metal", x=9.0, z=8.0, w=0.6, d=0.1, h=2.0)]
    g = _rooms(room("stairs", "الدرج", "stairs", (3, 3, 3, 6)), room("hall", "موزع", "hall", (3, 9, 3, 14)),
               room("office_w", "مكتب الموظفين", "office", (6, 3, 9, 10)), room("office_e", "مكتب الإدارة", "office", (15, 3, 9, 10)),
               room("reception", "استقبال", "reception", (6, 13, 18, 10)))
    for a, c in (("stairs", "hall"), ("office_w", "hall"), ("reception", "hall"), ("office_e", "reception")):
        connect(g, a, c)
    outside_door(g, "reception", "S", 1.8)
    finish(g, skip_windows={"stairs"})
    site = {"w": 27.0, "d": 27.0, "streets": ["S"], "features": []}
    return _building("office", site, [(-1, "القبو", "below"), (0, "الدور الأرضي", "ground")], {"below": b, "ground": g})


def _shed(kind, hall, role):
    """One hall, its offices and two docks; car stalls, truck bays, a driveway and a turning yard outside.
    What stands in the hall stands off its middle, so that a file which mirrors it is seen."""
    g = _rooms(room("hall", hall, role, (6, 6, 24, 18), walls=["N", "S", "E", "W"], wall_h=8.0),
               room("office", "مكتب الإدارة", "office", (30, 6, 6, 5)), room("reception", "استقبال", "reception", (30, 11, 6, 4)),
               room("wc", "دورة مياه", "toilet", (30, 15, 6, 3)), room("store", "غرفة أدوات", "storage", (30, 18, 6, 6)))
    connect(g, "office", "reception")
    connect(g, "wc", "reception")
    connect(g, "reception", "hall", 1.2)
    connect(g, "store", "hall", 1.2)
    outside_door(g, "reception", "E", 1.6)
    outside_door(g, "hall", "W", 1.2, "metal")
    outside_door(g, "hall", "N", 1.2, "metal")
    finish(g, skip_windows={"hall", "wc", "store"})
    g["hall"].update(
        objects=[dict(ONE, id="c%d" % k, kind="column", x=x, z=z, w=0.4, d=0.6, h=4.0)
                 for k, (x, z) in enumerate(((4.0, 9.0), (13.0, 9.0), (13.0, 14.5)))],
        racks=[{"id": "r", "kind": "pallet", "x": 1.0, "z": 2.0, "w": 16.0, "d": 1.1, "h": 6.0, "dir": "x",
                "bays": 6, "bay": 2.6667, "rows": 1, "depth": 1.1, "levels": 4, "deep": 1, "aisle": 3.5}],
        lanes=[{"id": "l", "kind": "forklift", "x": 1.0, "z": 3.5, "w": 18.0, "d": 3.5, "dir": "x"}],
        stations=[{"id": "s", "kind": "charger", "x": 21.0, "z": 3.0, "w": 0.8, "d": 0.6, "h": 1.6, "dir": "z", "count": 3, "pitch": 1.4}])
    g["office"]["furniture"] = [dict(ONE, id="desk", kind="desk", name="مكتب", mat="wood", x=1.6, z=3.4, w=1.6, d=0.8, h=0.75, rot=0)]
    g["hall"]["docks"] = [{"id": "dock", "edge": "S", "offset": 5.0, "width": 3.5, "height": 4.0, "count": 2, "pitch": 6.0}]
    site = {"w": 44.0, "d": 46.0, "streets": ["S", "E"], "street_widths_m": {"S": 30.0, "E": 15.0}, "features": [
        {"id": "yard", "kind": "paving", "name": "ساحة الشاحنات", "rect": [4, 26, 28, 8]},
        {"id": "truck", "kind": "parking", "name": "انتظار شاحنات", "rect": [4, 35, 9, 4.5], "bays": 2, "for": "trucks"},
        {"id": "drive", "kind": "driveway", "name": "ممر دخول الشاحنات", "rect": [33, 26, 6, 18]},
        {"id": "cars", "kind": "parking", "name": "مواقف سيارات الموظفين", "rect": [6, 40, 15, 5.5], "bays": 6},
        {"id": "accessible", "kind": "parking", "name": "موقف لذوي الإعاقة", "rect": [24, 40, 3.6, 5.5]},
        {"id": "short", "kind": "parking", "name": "موقف قصير", "rect": [28, 40, 2.5, 4]}]}
    return _building(kind, site, [(0, "الدور الأرضي", "ground")], {"ground": g}, wall_h=4.0, floor_height=4.5)


def warehouse():
    return _shed("warehouse", "قاعة التخزين", "warehouse_hall")


def factory():
    return _shed("factory", "صالة الإنتاج", "production")


def l_plate():
    """An L-shaped plate over two basements; its yard lies in the angle, and a bay and a cut corner shape two rooms."""
    def cellar(prefix):
        rooms = _rooms(room(prefix + "store", "مستودع", "storage", (3, 3, 9, 6)), room(prefix + "stairs", "الدرج", "stairs", (12, 3, 3, 6)),
                       room(prefix + "hall", "موزع", "hall", (3, 9, 12, 3)))
        connect(rooms, prefix + "store", prefix + "hall")
        connect(rooms, prefix + "stairs", prefix + "hall")
        finish(rooms, window_roles=set())
        return rooms
    g = _rooms(room("salon", "صالون", "living", (3, 3, 9, 6), chamfers=[{"id": "cut", "corner": "NW", "size": 1.2, "residual": "outside"}]),
               room("stairs", "الدرج", "stairs", (12, 3, 3, 6)), room("office", "مكتب", "office", (15, 3, 8, 6)),
               room("hall", "بهو", "hall", (3, 9, 12, 3)),
               room("gym", "نادي", "gym", (3, 12, 8, 8), bays=[{"id": "bay", "edge": "W", "kind": "polygon3", "offset": 4.0, "width": 3.0, "depth": 0.8}]),
               room("wc", "دورة مياه", "toilet", (11, 12, 4, 3)), room("yard", "جلسة خارجية", "terrace", (15, 9, 8, 8), walls="low"))
    for a, c in (("salon", "hall"), ("stairs", "hall"), ("gym", "hall"), ("wc", "hall"), ("office", "yard")):
        connect(g, a, c)
    connect(g, "hall", "yard", 1.2)
    finish(g, skip_windows={"stairs", "wc", "yard"})
    g["gym"]["windows"] = [w for w in g["gym"]["windows"] if w["edge"] != "W"]      # the bay is there
    site = {"w": 27.0, "d": 24.0, "streets": ["W"], "features": [{"id": "bays", "kind": "parking", "name": "مواقف", "rect": [16, 18, 10, 5], "count": 4}]}
    return _building("office", site, [(-2, "القبو السفلي", "low"), (-1, "القبو العلوي", "high"), (0, "الدور الأرضي", "ground")],
                     {"low": cellar("s2_"), "high": cellar("s1_"), "ground": g})


def mezzanine():
    """A showroom with a mezzanine storey over two thirds of it; the storey's void is not floor."""
    g = _rooms(room("show", "صالة العرض", "showroom", (4, 4, 12, 12)), room("stairs", "الدرج", "stairs", (16, 4, 3, 6)),
               room("tools", "مخزن أدوات", "storage", (19, 4, 3, 6)), room("hall", "موزع", "hall", (16, 10, 6, 2)),
               room("back", "مخزن خلفي", "storage", (16, 12, 6, 4)))
    m = _rooms(room("void", "فراغ مفتوح على صالة العرض", "void", (4, 12, 12, 4), walls="none"),
               room("mezz", "ميزانين", "mezzanine", (4, 4, 12, 8)), room("m_stairs", "الدرج", "stairs", (16, 4, 3, 6)),
               room("m_tools", "مخزن علوي", "storage", (19, 4, 3, 6)), room("m_hall", "موزع علوي", "hall", (16, 10, 6, 2)),
               room("m_office", "مكتب", "office", (16, 12, 6, 4)))
    for rooms, hall, parts in ((g, "hall", ("show", "stairs", "tools", "back")), (m, "m_hall", ("mezz", "m_stairs", "m_tools", "m_office"))):
        for part in parts:
            connect(rooms, part, hall)
    outside_door(g, "show", "S", 2.0)
    finish(g, skip_windows={"stairs", "back", "tools"})
    finish(m, skip_windows={"void", "m_stairs", "m_tools"})
    site = {"w": 26.0, "d": 24.0, "street_side": "S", "features": []}
    return _building("commercial", site, [(0, "الدور الأرضي", "ground"), (1, "الميزانين", "mezz")], {"ground": g, "mezz": m})


KINDS = {"home": home, "flats": flats, "stalls_below": stalls_below, "warehouse": warehouse, "office": office, "factory": factory,
         "mosque": mosque, "l_plate": l_plate, "mezzanine": mezzanine}


def approved(model, brief="مخطط"):
    """(workspace, revision id) of the building approved whatever its review says: the
    files, not the review, are read by these tests."""
    from acs_plan_bridge import existing_geometry_verifier
    from acs_plan_lock_binding import PlanLockWorkspace
    from plan_determinism import _force_approve, deterministic
    with deterministic():
        ws = PlanLockWorkspace(verifier=existing_geometry_verifier)
        rev = ws.propose(copy.deepcopy(model), brief=brief, requirements=[], expected_head=None, note="t")
        _force_approve(ws, rev.id)
    return ws, rev.id
