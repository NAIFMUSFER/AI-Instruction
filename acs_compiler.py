# -*- coding: utf-8 -*-
# =============================================================================
# acs_compiler.py  --  ACS Geometry Compiler  (Building JSON -> glTF 2.0)
# يحوّل وصفاً منظّماً للمبنى (أدوار/غرف/أبواب/نوافذ/أفياش/إنارة/كاميرات/أثاث)
# إلى نموذج ثلاثي الأبعاد هندسي دقيق (glTF) قابل للمشي داخله، بطبقات وألوان.
#
# لا يعتمد على مكتبات خارجية — مُصدّر glTF مدمج (numpy فقط).
# التشغيل:  python3 acs_compiler.py  <building.json>  <out.gltf>
#
# اصطلاح تسمية العقد للطبقات (يفصله العارض على '|'):
#   LAYER|F<level>|<room>|<detail>
#   LAYER ∈ {WALL, FLOOR, DOOR, WINDOW, ELEC, LIGHT, CAMERA, HVAC, SAFETY, FURN}
# =============================================================================

import bisect
import json
import math
import os
from acs_geometry_contract import level_elevation, open_air, open_passage, parapet_spans
import re
import sys
import struct
import base64
import numpy as np

# عقد الامتداد المشترك: امتداد لوح الدور وقصّ الفراغات يأتيان من مصدر واحد
# تشترك فيه بايثون والصفحة (acs_pbr.plate_rect / pqPlateRect) — لا حاسب ثانٍ.
import acs_pbr as PBR
import acs_room_shape as RS
import acs_site_features as SITE
import acs_storey_geometry as SG

_OBJ_ACC = None   # مجمّع تقرير تغطية العناصر أثناء التجميع (يضبطه compile_building)

# ---------------------------------------------------------------------------
# لوحة الألوان (baseColorFactor RGBA) + خصائص المادة
# ---------------------------------------------------------------------------
MAT = {
    "wall":     (0.82, 0.80, 0.76, 1.0, 0.0, 0.9),
    "floor":    (0.58, 0.58, 0.60, 1.0, 0.0, 0.85),
    "ceiling":  (0.90, 0.90, 0.92, 1.0, 0.0, 0.9),
    "door":     (0.45, 0.28, 0.13, 1.0, 0.0, 0.55),   # خشب
    "door_glass":(0.55, 0.72, 0.85, 0.35, 0.0, 0.1),
    "clear_glass": (0.43, 0.78, 0.86, 0.24, 0.0, 0.1),
    "window":   (0.55, 0.72, 0.88, 0.30, 0.0, 0.08),  # زجاج
    "outlet":   (0.88, 0.10, 0.10, 1.0, 0.2, 0.5),    # فيش أحمر
    "switch":   (0.10, 0.72, 0.24, 1.0, 0.2, 0.5),    # مفتاح أخضر
    "network":  (0.10, 0.35, 0.95, 1.0, 0.2, 0.5),    # شبكة أزرق
    "tv":       (0.05, 0.05, 0.06, 1.0, 0.3, 0.35),   # شاشة
    "usb":      (0.60, 0.30, 0.90, 1.0, 0.2, 0.5),
    "ev":       (0.95, 0.75, 0.10, 1.0, 0.3, 0.4),
    "light":    (1.00, 0.86, 0.35, 1.0, 0.0, 0.4),    # إنارة صفراء
    "camera":   (0.03, 0.03, 0.03, 1.0, 0.4, 0.3),    # كاميرا
    "ac":       (0.25, 0.82, 0.92, 1.0, 0.1, 0.4),    # تكييف
    "safety":   (1.00, 0.45, 0.00, 1.0, 0.1, 0.5),    # سلامة برتقالي
    "furn":     (0.55, 0.50, 0.45, 1.0, 0.0, 0.7),    # أثاث
    "furn_soft":(0.35, 0.42, 0.55, 1.0, 0.0, 0.85),   # كنب
    "counter":  (0.20, 0.22, 0.25, 1.0, 0.1, 0.35),
    # ---- صناعي / لوجستي ----
    "steel":    (0.18, 0.44, 0.82, 1.0, 0.55, 0.42),
    "beam":     (0.96, 0.62, 0.04, 1.0, 0.50, 0.45),
    "deck":     (0.56, 0.57, 0.60, 1.0, 0.30, 0.60),
    "goods":    (0.69, 0.54, 0.32, 1.0, 0.00, 0.85),
    "pallet":   (0.61, 0.48, 0.30, 1.0, 0.00, 0.90),
    "belt":     (0.16, 0.18, 0.20, 1.0, 0.20, 0.55),
    "frame":    (0.60, 0.63, 0.66, 1.0, 0.60, 0.35),
    "guard":    (0.98, 0.80, 0.08, 1.0, 0.30, 0.50),
    "paint_lane": (0.96, 0.62, 0.04, 1.0, 0.0, 0.95),
    "paint_ped":  (0.98, 0.80, 0.08, 1.0, 0.0, 0.95),
    "paint_amr":  (0.55, 0.36, 0.96, 1.0, 0.0, 0.95),
    "paint_zone": (0.15, 0.39, 0.92, 1.0, 0.0, 0.95),
    "paint_fire": (0.94, 0.27, 0.27, 1.0, 0.0, 0.95),
    "dockdoor": (0.32, 0.34, 0.37, 1.0, 0.50, 0.45),
    "bumper":   (0.11, 0.11, 0.13, 1.0, 0.10, 0.85),
    "screen":   (0.04, 0.24, 0.18, 1.0, 0.20, 0.30),
    "robot":    (0.07, 0.07, 0.09, 1.0, 0.50, 0.35),
    # ---- مواد النظام العام للعناصر (بشر/مركبات/نبات/خرسانة) — مطابقة للواجهة ----
    "skin":       (0.78, 0.63, 0.48, 1.0, 0.00, 0.70),
    "fabric":     (0.23, 0.36, 0.55, 1.0, 0.00, 0.85),
    "paint_car":  (0.18, 0.31, 0.48, 1.0, 0.30, 0.35),
    "leaf":       (0.22, 0.55, 0.28, 1.0, 0.00, 0.80),
    "concrete_m": (0.62, 0.62, 0.64, 1.0, 0.00, 0.85),
    "neutral":    (0.66, 0.67, 0.68, 1.0, 0.00, 0.70),   # a piece of no known kind
    "sanitary":   (0.93, 0.93, 0.92, 1.0, 0.00, 0.25),   # glazed ware
    # ---- الموقع خارج المبنى: ماء المسبح وجداره وعشب وسطح خشبي ورصف ----
    "water":      (0.06, 0.36, 0.64, 1.0, 0.00, 0.08),
    "pool_wall":  (0.88, 0.89, 0.87, 1.0, 0.00, 0.60),
    "grass":      (0.12, 0.30, 0.07, 1.0, 0.00, 0.95),
    "deck_wood":  (0.42, 0.28, 0.15, 1.0, 0.00, 0.80),
    "paving":     (0.60, 0.56, 0.49, 1.0, 0.00, 0.90),
}

ROLE_COLOR = {
    "receiving": "#14b8a6", "inbound": "#14b8a6", "crossdock": "#0ea5e9", "qc": "#f97316",
    "storage": "#2563eb", "bulk": "#1d4ed8", "bin": "#3b82f6", "shelf": "#3b82f6",
    "picking": "#22c55e", "wave": "#16a34a", "zone_pick": "#4ade80", "robot": "#8b5cf6",
    "packing": "#f59e0b", "labeling": "#fbbf24", "consolidation": "#eab308",
    "sorting": "#a855f7", "outbound": "#8b5cf6", "shipping": "#8b5cf6", "dispatch": "#a78bfa",
    "safety": "#ef4444", "office": "#94a3b8", "admin": "#94a3b8", "it": "#64748b",
    "maintenance": "#78716c", "staff": "#a8a29e", "circulation": "#facc15", "aisle": "#facc15",
    # Staff toilets (viewer.js ZONE_LIB staff_toilets): the drawings' wet-room colour
    # (acs_designer_draw FILLS["wet"]), not the default zone blue (launch round 4).
    "toilets": "#e6f0f5",
}

# أبعاد أنظمة التخزين القياسية (عمق, طول الخانة, ارتفاع, مستويات, ممر)
RACK_DEF = {
    "pallet": (1.10, 2.70, 8.0, 4, 3.40),
    "shelf":  (0.60, 1.20, 2.40, 5, 1.40),
    "bin":    (0.45, 0.90, 2.10, 6, 1.10),
    "mezz":   (1.20, 3.00, 5.00, 2, 2.50),
    "flow":   (1.20, 1.50, 2.20, 4, 1.60),
    "cage":   (1.00, 1.20, 1.80, 1, 1.20),
}
STA_DEF = {
    "pack":    (1.8, 0.9, 0.9, 2.6, True, True),
    "inspect": (1.6, 0.9, 0.9, 2.4, True, False),
    "label":   (1.2, 0.8, 0.9, 1.8, True, True),
    "qa":      (1.4, 0.9, 0.9, 2.2, True, False),
    "sort":    (2.2, 1.0, 0.85, 3.0, False, False),
    "void":    (1.2, 1.0, 1.3, 2.0, False, False),
    "desk":    (1.5, 0.75, 0.75, 2.0, True, False),
    "charger": (0.7, 0.5, 0.5, 1.2, False, False),
    "locker":  (0.9, 0.5, 1.9, 0.95, False, False),
    "wrap":    (1.6, 1.6, 2.0, 3.0, False, False),
}
LANE_MAT = {"forklift": "paint_lane", "pedestrian": "paint_ped", "amr": "paint_amr",
            "robot": "paint_amr", "one_way": "paint_lane", "zone": "paint_zone",
            "fire": "paint_fire", "safety": "paint_fire"}

def hex_rgb(h):
    """'#22c55e' -> (0.13, 0.77, 0.37) خطّي تقريبي (sRGB مباشرة كـ baseColorFactor)."""
    if not h:
        return None
    h = str(h).strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        return None
    try:
        return tuple(int(h[i:i+2], 16) / 255.0 for i in (0, 2, 4))
    except ValueError:
        return None


def tinted(mat, color):
    """اسم مادة مصبوغة: 'wall@#22c55e' — يُنتج مادة glTF مستقلة لهذه الغرفة وحدها."""
    rgb = hex_rgb(color)
    return "%s@%s" % (mat, str(color).strip().lower()) if rgb else mat


def resolve_mat(name):
    """يفكّ 'base@#hex' إلى قيم المادة الأساسية مع استبدال اللون."""
    base, _, tint = str(name).partition("@")
    r, g, b, a, metal, rough = MAT.get(base, (0.7, 0.7, 0.7, 1.0, 0.0, 0.7))
    rgb = hex_rgb(tint)
    if rgb:
        r, g, b = rgb
    return r, g, b, a, metal, rough


# نوع النقطة -> (طبقة, مادة, ارتفاع افتراضي متر, حجم العلامة)
POINT_KINDS = {
    "outlet":  ("ELEC",   "outlet",  0.40, (0.09, 0.09, 0.03)),
    "switch":  ("ELEC",   "switch",  1.20, (0.09, 0.12, 0.03)),
    "network": ("ELEC",   "network", 0.40, (0.08, 0.08, 0.03)),
    "usb":     ("ELEC",   "usb",     0.55, (0.06, 0.06, 0.03)),
    "tv":      ("ELEC",   "tv",      1.40, (0.9,  0.55, 0.05)),
    "ev":      ("ELEC",   "ev",      0.90, (0.15, 0.25, 0.10)),
    "light":   ("LIGHT",  "light",   None, (0.30, 0.30, 0.06)),  # سقف
    "spot":    ("LIGHT",  "light",   None, (0.12, 0.12, 0.05)),
    "camera":  ("CAMERA", "camera",  None, (0.12, 0.12, 0.12)),  # قرب السقف
    "ac":      ("HVAC",   "ac",      None, (0.8,  0.20, 0.20)),  # فوق النافذة/سقف
    "vent":    ("HVAC",   "ac",      None, (0.30, 0.30, 0.06)),
    "smoke":   ("SAFETY", "safety",  None, (0.14, 0.14, 0.05)),  # سقف
    "sprinkler":("SAFETY","safety",  None, (0.10, 0.10, 0.08)),
    "exit":    ("SAFETY", "safety",  2.10, (0.30, 0.14, 0.05)),
}

# ---------------------------------------------------------------------------
# هندسة صندوق (24 رأس / 6 أوجه) مع نورمال مسطّح
# ---------------------------------------------------------------------------
_UV = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]

# How export_gltf lays the parts out in the file (the parts themselves never differ):
#   compact  what the parts repeat is written once and shared (the default)
#   legacy   four buffer views and four accessors per part, as before 2026-12-05
# ACS_GLTF_LAYOUT=legacy on the server is the way back: approved 3D is compiled on
# request, so the next request of any approved version gets the legacy file (a
# building whose legacy file passes the delivery limit is refused, as it was before).
GLTF_LAYOUTS = ("compact", "legacy")


def gltf_layout():
    value = os.environ.get("ACS_GLTF_LAYOUT", "").strip().lower()
    if value and value not in GLTF_LAYOUTS:
        # A mistyped way back must not pass in silence: the operator who set it reads this.
        print("[ACS] ACS_GLTF_LAYOUT=%r is not one of %s; compact layout written"
              % (value[:40], ", ".join(GLTF_LAYOUTS)), file=sys.stderr)
    return value if value in GLTF_LAYOUTS else "compact"


def box(cx, cy, cz, ex, ey, ez):
    hx, hy, hz = ex/2.0, ey/2.0, ez/2.0
    # 6 أوجه: +X,-X,+Y,-Y,+Z,-Z
    faces = [
        ((hx,-hy,-hz),(hx,hy,-hz),(hx,hy,hz),(hx,-hy,hz),(1,0,0)),
        ((-hx,-hy,hz),(-hx,hy,hz),(-hx,hy,-hz),(-hx,-hy,-hz),(-1,0,0)),
        ((-hx,hy,-hz),(-hx,hy,hz),(hx,hy,hz),(hx,hy,-hz),(0,1,0)),
        ((-hx,-hy,hz),(-hx,-hy,-hz),(hx,-hy,-hz),(hx,-hy,hz),(0,-1,0)),
        ((-hx,-hy,hz),(hx,-hy,hz),(hx,hy,hz),(-hx,hy,hz),(0,0,1)),
        ((hx,-hy,-hz),(-hx,-hy,-hz),(-hx,hy,-hz),(hx,hy,-hz),(0,0,-1)),
    ]
    pos = []; nrm = []; uv = []; idx = []
    for f in faces:
        base = len(pos)
        n = f[4]
        for k, v in enumerate(f[:4]):
            pos.append((v[0]+cx, v[1]+cy, v[2]+cz)); nrm.append(n); uv.append(_UV[k])
        idx += [base, base+1, base+2, base, base+2, base+3]
    return (np.array(pos, np.float32), np.array(nrm, np.float32),
            np.array(uv, np.float32), np.array(idx, np.uint32))


def wedge(x0, x1, z0, z1, y0, ylow, yhigh, direction):
    """A ramp's solid: the plan rect [x0, x1] x [z0, z1] from y0 up to a top that
    climbs from ``ylow`` to ``yhigh`` towards ``direction`` (N: -z, S: +z, W: -x,
    E: +x). Flat faces, each with its own normal, like a box."""
    def top(x, z):
        t = {"E": (x - x0) / (x1 - x0), "W": (x1 - x) / (x1 - x0),
             "S": (z - z0) / (z1 - z0), "N": (z1 - z) / (z1 - z0)}[direction]
        return ylow + (yhigh - ylow) * t
    corners = [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]
    up = [(x, top(x, z), z) for x, z in corners]
    down = [(x, y0, z) for x, z in corners]
    # Wound so that each face's normal points out of the solid.
    faces = [[down[0], down[1], down[2], down[3]], [up[0], up[3], up[2], up[1]]]
    for k in range(4):
        a, b = k, (k + 1) % 4
        faces.append([down[a], up[a], up[b], down[b]])
    pos, nrm, uv, idx = [], [], [], []
    for face in faces:
        p = np.array(face, np.float64)
        n = np.cross(p[1] - p[0], p[2] - p[0])
        if np.linalg.norm(n) < 1e-12:
            n = np.cross(p[2] - p[0], p[3] - p[0])
        length = np.linalg.norm(n)
        if length < 1e-12:     # a side of zero height (the low end on the ground)
            continue
        n = n / length
        base = len(pos)
        for k, v in enumerate(face):
            pos.append(v); nrm.append(tuple(n)); uv.append(_UV[k])
        idx += [base, base + 1, base + 2, base, base + 2, base + 3]
    return (np.array(pos, np.float32), np.array(nrm, np.float32),
            np.array(uv, np.float32), np.array(idx, np.uint32))


def prism(points, y0, y1):
    """An upright solid over a convex plan polygon ``points`` [[x, z], ...] (either
    winding), from y0 up to y1: its top and bottom as triangle fans and a side per
    edge, flat faces each with its own normal, like a box. A bay's floor, a
    chamfer's plate or its solid corner (acs_room_shape.plate_pieces, corner_infills).
    Twin of prismGeometry in public/app/core/viewer.js."""
    pts = [(float(x), float(z)) for x, z in points]
    if RS._signed_area(pts) < 0:
        pts.reverse()
    n = len(pts)
    x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
    z0, z1 = min(p[1] for p in pts), max(p[1] for p in pts)

    def plan_uv(x, z):
        return ((x - x0) / (x1 - x0) if x1 > x0 else 0.0, (z - z0) / (z1 - z0) if z1 > z0 else 0.0)
    pos, nrm, uv, idx = [], [], [], []
    for y, up in ((y1, 1.0), (y0, -1.0)):
        base = len(pos)
        for x, z in pts:
            pos.append((x, y, z)); nrm.append((0.0, up, 0.0)); uv.append(plan_uv(x, z))
        for k in range(1, n - 1):
            # Counterclockwise in (x, z) a fan (0, k, k + 1) faces down.
            idx += [base, base + k + 1, base + k] if up > 0 else [base, base + k, base + k + 1]
    for i in range(n):
        (ax, az), (bx, bz) = pts[i], pts[(i + 1) % n]
        length = math.hypot(bx - ax, bz - az)
        if length < 1e-12:
            continue
        nx, nz = (bz - az) / length, -(bx - ax) / length
        base = len(pos)
        for k, v in enumerate(((ax, y0, az), (bx, y0, bz), (bx, y1, bz), (ax, y1, az))):
            pos.append(v); nrm.append((nx, 0.0, nz)); uv.append(_UV[k])
        idx += [base, base + 2, base + 1, base, base + 3, base + 2]
    return (np.array(pos, np.float32), np.array(nrm, np.float32),
            np.array(uv, np.float32), np.array(idx, np.uint32))


class Builder:
    """يجمّع أجزاء (صناديق) بمواد وأسماء، ثم يصدّرها glTF."""
    def __init__(self):
        self.parts = []   # (pos, nrm, idx, mat_name, node_name)
        self._door_pairs = {}
        self._opening_sources = {}
        self._declared_pair_ids = {}
        self._stair_sources = {}
        self._object_sources = {}
        self._presentation_wall_finishes = {}
        self._object_context = None
        self._site_sources = {}
        self.site_report = None        # build_site_features: gate markers and site items not drawn
        self._stair_room_sources = {}
        self._door_swings = {}
        self.level_metadata = []
        # What was built beyond each room's own walls, as the drawings draw it.
        self.plan_parity = {"envelope_walls": [], "raised_floors": [], "stair_rooms": [], "not_built": []}

    def add_box(self, cx, cy, cz, ex, ey, ez, mat, name, rotation=0.0):
        if ex <= 0 or ey <= 0 or ez <= 0:
            return
        p, n, u, i = box(cx, cy, cz, ex, ey, ez)
        if rotation:
            # Canonical positive degrees rotate X toward +Z, matching the viewer.
            c, sn = math.cos(rotation), math.sin(rotation)
            for vectors, origin in ((p, (cx, cz)), (n, (0.0, 0.0))):
                x = vectors[:, 0].copy() - origin[0]
                z = vectors[:, 2].copy() - origin[1]
                vectors[:, 0] = x*c - z*sn + origin[0]
                vectors[:, 2] = x*sn + z*c + origin[1]
        self.parts.append((p, n, u, i, mat, name))
        return len(self.parts) - 1

    def add_prism(self, points, y0, y1, mat, name):
        """An upright solid over a convex plan polygon (prism()); None when empty."""
        if not points or len(points) < 3 or y1 <= y0 or abs(RS._signed_area(points)) < 1e-9:
            return None
        self.parts.append(prism(points, y0, y1) + (mat, name))
        return len(self.parts) - 1

    def add_wedge(self, rect, y0, ylow, yhigh, direction, mat, name):
        x, z, w, d = rect
        if w <= 0 or d <= 0 or max(ylow, yhigh) <= y0:
            return None
        self.parts.append(wedge(x, x + w, z, z + d, y0, ylow, yhigh, direction) + (mat, name))
        return len(self.parts) - 1

    def add_door_box(self, cx, cy, cz, ex, ey, ez, mat, name,
                     fkey, room_id, edge, opening, opening_index):
        """وجهان متقابلان لباب واحد؛ لا نحذف سجلاً من النموذج الأصلي.

        التطابق هنا في المركز والأبعاد والدلالة الأصلية. الإحداثيات تُقارن بالميكرون: باب واحد
        محسوب من غرفتيه يختلف في الخانة السادسة عشرة، فكان يُرسم مرتين في نماذج محفوظة.
        و«to» في كل وجه يسمّي الغرفة الأخرى، فليس فرقًا بين البابين.
        لا نجمع ألواناً أو مواد أو اتجاهات فتح مختلفة، ولا سجلات الحافة نفسها.
        تبقى هويتا المصدر في extras للجزء المشترك.
        """
        if ex <= 0 or ey <= 0 or ez <= 0:
            return
        p, n, u, i = box(cx, cy, cz, ex, ey, ez)
        semantics = json.dumps({k: v for k, v in opening.items()
                                if k not in ('id', 'edge', 'offset', 'width', 'height', 'to')},
                               sort_keys=True, ensure_ascii=False)
        centre, size = (tuple(round(float(v), 6) for v in row) for row in ((cx, cy, cz), (ex, ey, ez)))
        key = (fkey, centre, size, mat, semantics)
        source = {'node_name': name, 'room_id': room_id,
                  'opening_index': opening_index, 'edge': edge}
        if 'id' in opening:
            source['opening_id'] = opening['id']
        opposite = {'N': 'S', 'S': 'N', 'E': 'W', 'W': 'E'}
        candidates = self._door_pairs.setdefault(key, [])
        for part_index in candidates:
            sources = self._opening_sources[part_index]
            first = sources[0]
            if (len(sources) == 1 and first['room_id'] != room_id
                    and first['edge'] == opposite.get(edge)):
                sources.append(source)
                return
        part_index = len(self.parts)
        self.parts.append((p, n, u, i, mat, name))
        candidates.append(part_index)
        self._opening_sources[part_index] = [source]

    def plan_parity_extras(self):
        """The scene's acs_plan_parity, with its notes in Arabic; None when the
        building needed nothing beyond its rooms' own walls (its glTF is unchanged)."""
        report = getattr(self, "plan_parity", None) or {}
        if not any(report.values()):
            return None
        notes = []
        if report["envelope_walls"]:
            notes.append(PARITY_NOTES_AR["envelope"])
        if report["raised_floors"]:
            notes.append(PARITY_NOTES_AR["raised"])
        if any(s["drafting_defaults"] or s["fitted"] for s in report["stair_rooms"]):
            notes.append(PARITY_NOTES_AR["stair_defaults"])
        if report["not_built"]:
            notes.append(PARITY_NOTES_AR["not_built"])
        return dict(report, schema=PLAN_PARITY_SCHEMA, notes_ar=notes)

    # ---- تصدير glTF 2.0 (buffer مضمّن base64) ----
    def _gltf_legacy(self, mat_index):
        """One buffer view and one accessor per attribute of every part: the layout
        every artifact had before 2026-12-05, kept as the way back."""
        buf = bytearray()
        bufferViews = []; accessors = []; meshes = []

        def align():
            while len(buf) % 4 != 0:
                buf.append(0)

        for pos, nrm, uv, idx, mat, _name in self.parts:
            # POSITION
            align(); off = len(buf); data = pos.tobytes(); buf += data
            bufferViews.append({"buffer": 0, "byteOffset": off, "byteLength": len(data), "target": 34962})
            acc_pos = len(accessors)
            accessors.append({"bufferView": len(bufferViews)-1, "componentType": 5126,
                              "count": int(len(pos)), "type": "VEC3",
                              "min": pos.min(0).tolist(), "max": pos.max(0).tolist()})
            # NORMAL
            align(); off = len(buf); data = nrm.tobytes(); buf += data
            bufferViews.append({"buffer": 0, "byteOffset": off, "byteLength": len(data), "target": 34962})
            acc_nrm = len(accessors)
            accessors.append({"bufferView": len(bufferViews)-1, "componentType": 5126,
                              "count": int(len(nrm)), "type": "VEC3"})
            # TEXCOORD_0
            align(); off = len(buf); data = uv.tobytes(); buf += data
            bufferViews.append({"buffer": 0, "byteOffset": off, "byteLength": len(data), "target": 34962})
            acc_uv = len(accessors)
            accessors.append({"bufferView": len(bufferViews)-1, "componentType": 5126,
                              "count": int(len(uv)), "type": "VEC2"})
            # INDICES
            align(); off = len(buf); data = idx.tobytes(); buf += data
            bufferViews.append({"buffer": 0, "byteOffset": off, "byteLength": len(data), "target": 34963})
            acc_idx = len(accessors)
            accessors.append({"bufferView": len(bufferViews)-1, "componentType": 5125,
                              "count": int(len(idx)), "type": "SCALAR"})
            meshes.append({"primitives": [{"attributes": {"POSITION": acc_pos, "NORMAL": acc_nrm,
                                                          "TEXCOORD_0": acc_uv},
                                           "indices": acc_idx, "material": mat_index[mat]}]})
        return bytes(buf), bufferViews, accessors, meshes

    def _gltf_compact(self, mat_index):
        """The same parts with what they repeat written once.

        Every upright box has the same normals, texture coordinates and triangle
        indices as every other; only its positions are its own. Equal normals,
        texture coordinates and indices are written once and their accessor is
        shared, indices are 16-bit wherever the part's vertex count allows, and each
        kind of data lies in one buffer view (byteStride on the vertex views, as
        glTF asks of a shared view). Positions are always the part's own, even when
        two rooms draw the same wall, so a reader still gets one geometry per part.
        No value is rounded, moved or merged: every part reads back the exact
        numbers of the legacy layout, under the same node, name, extras, material
        and order.
        """
        kinds = ("position", "normal", "texcoord", "index16", "index32")
        spec = {"position": (np.dtype("<f4"), "VEC3", 3, 5126),
                "normal": (np.dtype("<f4"), "VEC3", 3, 5126),
                "texcoord": (np.dtype("<f4"), "VEC2", 2, 5126),
                "index16": (np.dtype("<u2"), "SCALAR", 1, 5123),
                "index32": (np.dtype("<u4"), "SCALAR", 1, 5125)}
        chunks = {kind: bytearray() for kind in kinds}
        accessors = []; meshes = []; shared = {}

        def accessor(kind, array, own=False):
            dtype, type_name, width, component = spec[kind]
            values = np.ascontiguousarray(array, dtype)
            data = values.tobytes()
            key = (kind, data)
            if own or key not in shared:
                entry = {"bufferView": kind, "byteOffset": len(chunks[kind]), "componentType": component,
                         "count": int(values.size // width), "type": type_name}
                if kind == "position":
                    entry["min"] = array.min(0).tolist(); entry["max"] = array.max(0).tolist()
                chunks[kind] += data
                accessors.append(entry)
                if own:
                    return len(accessors) - 1
                shared[key] = len(accessors) - 1
            return shared[key]

        for pos, nrm, uv, idx, mat, _name in self.parts:
            index_kind = "index16" if len(pos) <= 65535 else "index32"   # 0xFFFF is the restart value
            meshes.append({"primitives": [{"attributes": {"POSITION": accessor("position", pos, own=True),
                                                          "NORMAL": accessor("normal", nrm),
                                                          "TEXCOORD_0": accessor("texcoord", uv)},
                                           "indices": accessor(index_kind, idx), "material": mat_index[mat]}]})

        buf = bytearray(); bufferViews = []; view_of = {}
        for kind in kinds:
            if not chunks[kind]:
                continue
            while len(buf) % 4 != 0:
                buf.append(0)
            view = {"buffer": 0, "byteOffset": len(buf), "byteLength": len(chunks[kind]),
                    "target": 34963 if kind.startswith("index") else 34962}
            if not kind.startswith("index"):
                view["byteStride"] = spec[kind][0].itemsize * spec[kind][2]
            view_of[kind] = len(bufferViews)
            bufferViews.append(view)
            buf += chunks[kind]
        for entry in accessors:
            entry["bufferView"] = view_of[entry["bufferView"]]
        return bytes(buf), bufferViews, accessors, meshes

    def _gltf_reads_back(self, geometry):
        """True when every part reads back out of ``geometry`` (buffer, views,
        accessors, meshes) as the exact arrays the builder holds."""
        buf, bufferViews, accessors, meshes = geometry
        types = {5126: np.dtype("<f4"), 5123: np.dtype("<u2"), 5125: np.dtype("<u4")}
        widths = {"VEC3": 3, "VEC2": 2, "SCALAR": 1}

        def read(index):
            entry = accessors[index]
            view = bufferViews[entry["bufferView"]]
            dtype, width = types[entry["componentType"]], widths[entry["type"]]
            start = view["byteOffset"] + entry.get("byteOffset", 0)
            size = entry["count"] * width * dtype.itemsize
            if view.get("byteStride", dtype.itemsize * width) != dtype.itemsize * width:
                raise ValueError("interleaved view")
            if entry.get("byteOffset", 0) + size > view["byteLength"] or start + size > len(buf) or start % dtype.itemsize:
                raise ValueError("accessor outside its view")
            return np.frombuffer(buf, dtype, entry["count"] * width, start)

        try:
            if len(meshes) != len(self.parts):
                return False
            for (pos, nrm, uv, idx, _mat, _name), mesh in zip(self.parts, meshes):
                primitive = mesh["primitives"][0]
                attributes = primitive["attributes"]
                for array, at in ((pos, attributes["POSITION"]), (nrm, attributes["NORMAL"]),
                                  (uv, attributes["TEXCOORD_0"])):
                    if read(at).tobytes() != np.ascontiguousarray(array, "<f4").tobytes():
                        return False
                if not np.array_equal(read(primitive["indices"]), idx.reshape(-1)):
                    return False
                bounds = accessors[attributes["POSITION"]]
                if bounds["min"] != pos.min(0).tolist() or bounds["max"] != pos.max(0).tolist():
                    return False
            return True
        except (KeyError, IndexError, TypeError, ValueError):
            return False

    def export_gltf(self, path, layout=None):
        """Write the parts as one glTF 2.0 file and return (nodes, buffer bytes).

        ``layout`` is "compact" or "legacy"; None reads ACS_GLTF_LAYOUT (compact when
        unset). The compact layout is written only when it reads back equal to the
        parts; otherwise the legacy one is written, and ``gltf_layout`` says which."""
        layout = layout or gltf_layout()
        if layout not in GLTF_LAYOUTS:
            raise ValueError("unknown glTF layout: %r" % (layout,))
        # مواد فريدة
        mat_names = []
        for part in self.parts:
            m = part[4]
            if m not in mat_names:
                mat_names.append(m)
        materials = []
        for m in mat_names:
            r, g, b, a, metal, rough = resolve_mat(m)
            mat = {
                "name": m,
                "pbrMetallicRoughness": {
                    "baseColorFactor": [r, g, b, a],
                    "metallicFactor": metal, "roughnessFactor": rough,
                },
                "doubleSided": True,
            }
            if a < 1.0:
                mat["alphaMode"] = "BLEND"
            materials.append(mat)
        mat_index = {m: k for k, m in enumerate(mat_names)}

        geometry = None
        if layout == "compact":
            reason = None
            try:
                geometry = self._gltf_compact(mat_index)
            except (ValueError, TypeError, KeyError, OverflowError) as error:
                geometry, reason = None, "%s: %s" % (type(error).__name__, str(error)[:160])
            if geometry is not None and not self._gltf_reads_back(geometry):
                geometry, reason = None, "its arrays did not read back equal to the parts"
            if geometry is None:
                # The one line that tells an operator the compact layout failed: with its
                # cause and the size of the model, since the file itself only gets larger.
                print("[ACS] glTF compact layout not written (%s; %d parts); legacy layout written"
                      % (reason, len(self.parts)), file=sys.stderr)
        if geometry is None:
            layout = "legacy"
            geometry = self._gltf_legacy(mat_index)
        self.gltf_layout = layout
        buf, bufferViews, accessors, meshes = geometry

        nodes = []
        for part_index, (pos, nrm, uv, idx, mat, name) in enumerate(self.parts):
            nodes.append({"mesh": part_index, "name": name})
            sources = self._opening_sources.get(part_index, [])
            if len(sources) > 1:
                nodes[-1]['extras'] = {'acs_opening_sources': sources}
            if part_index in self._declared_pair_ids:
                nodes[-1]['extras']['acs_door_pair_id'] = self._declared_pair_ids[part_index]
            if part_index in self._presentation_wall_finishes:
                nodes[-1].setdefault('extras', {})['acs_optional_wall_finish'] = self._presentation_wall_finishes[part_index]
            if part_index in self._stair_sources:
                nodes[-1].setdefault('extras', {})['acs_stair'] = self._stair_sources[part_index]
            if part_index in self._object_sources:
                source, repeat_index = self._object_sources[part_index]
                nodes[-1].setdefault('extras', {})['acs_object_source'] = source
                nodes[-1]['extras']['acs_object_repeat_index'] = repeat_index
            if part_index in self._site_sources:
                nodes[-1].setdefault('extras', {})['acs_site_feature'] = self._site_sources[part_index]
            if part_index in self._stair_room_sources:
                nodes[-1].setdefault('extras', {})['acs_stair_room'] = self._stair_room_sources[part_index]
            if part_index in self._door_swings:
                # The closed leaf is built; how it opens is told, for the page's walk.
                nodes[-1].setdefault('extras', {})['acs_door'] = self._door_swings[part_index]

        b64 = base64.b64encode(buf).decode("ascii")
        scene_extras = {"acs_levels": self.level_metadata}
        parity = self.plan_parity_extras()
        if parity:
            scene_extras["acs_plan_parity"] = parity
        if getattr(self, "ground_openings", None):
            scene_extras["acs_ground_openings"] = self.ground_openings
        site = site_report_extras(self.site_report)
        if site:
            scene_extras["acs_site"] = site
        gltf = {
            "asset": {"version": "2.0", "generator": "ACS Geometry Compiler 1.0"},
            "scene": 0,
            "scenes": [{"nodes": list(range(len(nodes))), "extras": scene_extras}],
            "nodes": nodes,
            "meshes": meshes,
            "materials": materials,
            "accessors": accessors,
            "bufferViews": bufferViews,
            "buffers": [{"byteLength": len(buf), "uri": "data:application/octet-stream;base64," + b64}],
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(gltf, f)
        return len(nodes), len(buf)


# ---------------------------------------------------------------------------
# بناء الجدران مع فتحات الأبواب/النوافذ
# ---------------------------------------------------------------------------
_STACK_EPS = 1e-6


def wall_solids(u0, u1, H, openings):
    """The solid pieces (a, b, bottom, top) of a wall from u0 to u1, H high, around
    its openings (u centre, width, bottom, top), heights above the wall's foot.

    Each opening is cut by its own sill and head. Openings that share a stretch of
    the wall (a window over another, a fanlight over a door: review 90) are cut
    together, so the piece under one never fills the other. Apart, each opening
    gives exactly its own sill and head pieces, as before. Twin of wallOpenings
    in public/app/core/viewer.js."""
    segs = []
    for uc, w, bottom, top in openings:
        if w > 0:
            segs.append((max(u0, uc - w / 2.0), min(u1, uc + w / 2.0), bottom, top))
    segs.sort(key=lambda s: s[0])
    groups = []                                   # openings that overlap along the wall
    reach = u0
    for s in segs:
        if groups and s[0] < reach - _STACK_EPS:
            groups[-1].append(s)
        else:
            groups.append([s])
        reach = max(reach, s[1])
    cursor, solids = u0, []
    for group in groups:
        if len(group) == 1:
            a, b, bottom, top = group[0]
            if a > cursor:
                solids.append((cursor, a, 0.0, H))
            if bottom > 0:                        # أسفل الفتحة (جلسة نافذة)
                solids.append((a, b, 0.0, bottom))
            if top < H:                           # أعلى الفتحة (عتب)
                solids.append((a, b, top, H))
            cursor = max(cursor, b)
            continue
        start, end = group[0][0], max(s[1] for s in group)
        if start > cursor:
            solids.append((cursor, start, 0.0, H))
        stops = sorted({min(max(v, start), end) for s in group for v in s[:2]})
        runs = []                                 # [p, q, pieces]: one stretch cut alike
        for p, q in zip(stops, stops[1:]):
            if q - p <= _STACK_EPS:
                continue
            spans = sorted((min(H, max(0.0, s[2])), min(H, s[3])) for s in group
                           if s[0] <= p + _STACK_EPS and s[1] >= q - _STACK_EPS)
            pieces, y = [], 0.0
            for lo, hi in spans:
                if lo > y:
                    pieces.append((y, lo))
                y = max(y, hi)
            if y < H:
                pieces.append((y, H))
            if runs and runs[-1][2] == pieces and abs(runs[-1][1] - p) <= _STACK_EPS:
                runs[-1][1] = q
            else:
                runs.append([p, q, pieces])
        for p, q, pieces in runs:
            solids.extend((p, q, lo, hi) for lo, hi in pieces)
        cursor = max(cursor, end)
    if cursor < u1:
        solids.append((cursor, u1, 0.0, H))
    return solids


def wall_with_openings(bld, axis, fixed, u0, u1, y0, H, t, openings, layer, fkey, room, tag,
                       wall_mat="wall", frame_mat=None):
    """
    axis='x' جدار يمتد على X عند z=fixed ؛ axis='z' عند x=fixed.
    openings: قائمة (u_center, width, bottom, top)  (u على طول الجدار)
    frame_mat: a glass wall (its panes in wall_mat) gets each pane's frame in it.
    """
    solids = [(a, b, y0 + yb, y0 + yt) for a, b, yb, yt in wall_solids(u0, u1, H, openings)]
    for k, (a, b, yb, yt) in enumerate(solids):
        w = b - a; h = yt - yb
        if w <= 0.001 or h <= 0.001:
            continue
        cu = (a+b)/2.0; cy = (yb+yt)/2.0
        name = "%s|%s|%s|%s_seg%d" % (layer, fkey, room, tag, k)
        if axis == 'x':
            bld.add_box(cu, cy, fixed, w, h, t, wall_mat, name)
        else:
            bld.add_box(fixed, cy, cu, t, h, w, wall_mat, name)
        if frame_mat:
            glass_frame(bld, axis, fixed, a, b, yb, yt, t, frame_mat, name)


# A glass wall's frame (plans study G-24): thin members, posts at most 1.2 m apart.
GLASS_FRAME_M = 0.05          # a member's face width
GLASS_FRAME_PROUD_M = 0.01    # it stands this far proud of each face of the glass
GLASS_FRAME_SPACING_M = 1.2   # posts, centre to centre, at most this far apart


def glass_frame(bld, axis, fixed, a, b, yb, yt, t, mat, name, on_run=None):
    """The frame of one glass pane from u=a to u=b, yb to yt: a sill and a head rail
    along it, and posts at its two ends and between them, GLASS_FRAME_SPACING_M or
    less apart. Each member is <pane name>_frame<k>, inside the pane's own extent.
    ``on_run`` (acs_room_shape.wall_runs): a pane on a bay's or chamfer's wall, u along it."""
    pw, ph, depth = min(GLASS_FRAME_M, b - a), min(GLASS_FRAME_M, yt - yb), t + 2 * GLASS_FRAME_PROUD_M
    members = [((a + b) / 2.0, b - a, yb + ph / 2.0, ph)]
    if yt - yb > 2 * ph:
        members.append(((a + b) / 2.0, b - a, yt - ph / 2.0, ph))
    run = b - a - pw
    bays = int(math.ceil(run / GLASS_FRAME_SPACING_M - 1e-9)) if run > 1e-6 else 0
    for k in range(bays + 1):
        members.append((a + pw / 2.0 + (run * k / bays if bays else 0.0), pw, (yb + yt) / 2.0, yt - yb))
    for k, (cu, w, cy, h) in enumerate(members):
        if on_run is not None:
            _run_box(bld, on_run, cu - w / 2.0, cu + w / 2.0, cy - h / 2.0, cy + h / 2.0, depth, mat,
                     "%s_frame%d" % (name, k))
        elif axis == 'x':
            bld.add_box(cu, cy, fixed, w, h, depth, mat, "%s_frame%d" % (name, k))
        else:
            bld.add_box(fixed, cy, cu, depth, h, w, mat, "%s_frame%d" % (name, k))


def edge_geom(edge, rect):
    """يعيد (axis, fixed, u0, u1) لحافة غرفة. rect=[x,z,w,d]."""
    x, z, w, d = rect
    if edge == 'N':  return ('x', z,     x, x+w)
    if edge == 'S':  return ('x', z+d,   x, x+w)
    if edge == 'W':  return ('z', x,     z, z+d)
    if edge == 'E':  return ('z', x+w,   z, z+d)
    return None


def opening_u(edge, rect, offset):
    """يحوّل offset (من الركن) إلى إحداثي u على الحافة."""
    x, z, w, d = rect
    if edge in ('N', 'S'):  return x + offset
    return z + offset


# ---------------------------------------------------------------------------
# عناصر صناعية مضغوطة: سطر JSON واحد -> مئات القطع (مطابق لعارض الويب)
# ---------------------------------------------------------------------------
def build_racks(bld, room, fkey, base_y):
    rx, rz, rw, rd = [float(v) for v in room["rect"]]
    nm = room.get("id", "room")
    for ri, R in enumerate(room.get("racks") or []):
        depth, bay, H, lv, aisle = RACK_DEF.get(R.get("kind"), RACK_DEF["pallet"])
        depth = float(R.get("depth", depth)); bay = float(R.get("bay", bay))
        H = float(R.get("h", H)); lv = max(1, min(int(R.get("levels", lv)), 10))
        aisle = float(R.get("aisle", aisle))
        d_ = "z" if R.get("dir") == "z" else "x"
        bx, bz = rx + float(R.get("x", 0)), rz + float(R.get("z", 0))
        bw = min(float(R.get("w", rw)), rw); bd = min(float(R.get("d", rd)), rd)
        run = bw if d_ == "x" else bd
        across = bd if d_ == "x" else bw
        pitch = depth + aisle
        rows = int(R.get("rows") or max(1, int((across + aisle) / pitch)))
        rows = max(1, min(rows, 40))
        bays = max(1, min(int(run / bay), 60))
        segs = max(1, min(bays, 8)); posts = max(2, min(bays + 1, 6))
        for r in range(rows):
            off = r * pitch + depth / 2.0
            if off - depth / 2.0 > across - 0.05:
                break
            cA = (bz + off) if d_ == "x" else (bx + off)
            c0 = bx if d_ == "x" else bz
            for L in range(lv):
                y = base_y + 0.12 + (H - 0.2) * (L / float(lv))
                if d_ == "x":
                    bld.add_box(c0 + run / 2, y, cA, run, 0.07, depth, "deck",
                                "FURN|%s|%s|rack%dr%dL%d" % (fkey, nm, ri, r, L))
                else:
                    bld.add_box(cA, y, c0 + run / 2, depth, 0.07, run, "deck",
                                "FURN|%s|%s|rack%dr%dL%d" % (fkey, nm, ri, r, L))
                segL = run / segs
                gh = min((H - 0.2) / lv - 0.25, 1.15)
                if gh < 0.2:
                    continue
                for s in range(segs):
                    if (s + r + L) % 4 == 3:
                        continue
                    cu = c0 + segL * (s + 0.5)
                    if d_ == "x":
                        bld.add_box(cu, y + 0.05 + gh / 2, cA, segL * 0.86, gh, depth * 0.86,
                                    "goods", "FURN|%s|%s|goods%dr%dL%ds%d" % (fkey, nm, ri, r, L, s))
                    else:
                        bld.add_box(cA, y + 0.05 + gh / 2, cu, depth * 0.86, gh, segL * 0.86,
                                    "goods", "FURN|%s|%s|goods%dr%dL%ds%d" % (fkey, nm, ri, r, L, s))
            for p in range(posts):
                cu = c0 + run * (p / float(posts - 1 or 1))
                for sgn in (-1, 1):
                    ca = cA + sgn * (depth / 2 - 0.05)
                    if d_ == "x":
                        bld.add_box(cu, base_y + H / 2, ca, 0.10, H, 0.10, "steel",
                                    "FURN|%s|%s|post%dr%dp%d" % (fkey, nm, ri, r, p))
                    else:
                        bld.add_box(ca, base_y + H / 2, cu, 0.10, H, 0.10, "steel",
                                    "FURN|%s|%s|post%dr%dp%d" % (fkey, nm, ri, r, p))
            if d_ == "x":
                bld.add_box(c0 + run / 2, base_y + 0.32, cA, run, 0.10, depth * 1.02, "beam",
                            "FURN|%s|%s|beam%dr%d" % (fkey, nm, ri, r))
            else:
                bld.add_box(cA, base_y + 0.32, c0 + run / 2, depth * 1.02, 0.10, run, "beam",
                            "FURN|%s|%s|beam%dr%d" % (fkey, nm, ri, r))


def build_lanes(bld, room, fkey, base_y):
    rx, rz = float(room["rect"][0]), float(room["rect"][1])
    nm = room.get("id", "room")
    for li, L in enumerate(room.get("lanes") or []):
        kind = L.get("kind", "forklift")
        x = rx + float(L.get("x", 0)); z = rz + float(L.get("z", 0))
        w = float(L.get("w", 2.5)); d = float(L.get("d", 2.5))
        d_ = "z" if L.get("dir") == "z" else "x"
        if kind == "conveyor":
            h = float(L.get("h", 0.85)); run = w if d_ == "x" else d
            bld.add_box(x + w / 2, base_y + h, z + d / 2, w, 0.10, d, "belt",
                        "FURN|%s|%s|conv%d" % (fkey, nm, li))
            for sgn in (-1, 1):
                if d_ == "x":
                    bld.add_box(x + w / 2, base_y + h + 0.16, z + d / 2 + sgn * (d / 2 - 0.03),
                                w, 0.22, 0.06, "guard", "SAFETY|%s|%s|convrail%d" % (fkey, nm, li))
                else:
                    bld.add_box(x + w / 2 + sgn * (w / 2 - 0.03), base_y + h + 0.16, z + d / 2,
                                0.06, 0.22, d, "guard", "SAFETY|%s|%s|convrail%d" % (fkey, nm, li))
            legs = max(2, min(int(run / 2.5), 24))
            for i in range(legs):
                u = run * (i / float(legs - 1 or 1))
                lx = (x + u) if d_ == "x" else (x + w / 2)
                lz = (z + d / 2) if d_ == "x" else (z + u)
                bld.add_box(lx, base_y + h / 2, lz, 0.09, h, 0.09, "frame",
                            "FURN|%s|%s|convleg%d_%d" % (fkey, nm, li, i))
            continue
        bld.add_box(x + w / 2, base_y + 0.008, z + d / 2, w, 0.016, d,
                    tinted(LANE_MAT.get(kind, "paint_lane"), L.get("color")),
                    "SAFETY|%s|%s|lane%d" % (fkey, nm, li))
        if kind in ("pedestrian", "forklift", "one_way"):
            for sgn in (-1, 1):
                if d_ == "x":
                    bld.add_box(x + w / 2, base_y + 0.018, z + d / 2 + sgn * (d / 2 - 0.06),
                                w, 0.012, 0.12, "paint_ped", "SAFETY|%s|%s|lane%dedge" % (fkey, nm, li))
                else:
                    bld.add_box(x + w / 2 + sgn * (w / 2 - 0.06), base_y + 0.018, z + d / 2,
                                0.12, 0.012, d, "paint_ped", "SAFETY|%s|%s|lane%dedge" % (fkey, nm, li))


def build_stations(bld, room, fkey, base_y):
    rx, rz, rw, rd = [float(v) for v in room["rect"]]
    nm = room.get("id", "room")
    for si, S in enumerate(room.get("stations") or []):
        w, d, h, pitch, screen, printer = STA_DEF.get(S.get("kind"), STA_DEF["pack"])
        w = float(S.get("w", w)); d = float(S.get("d", d)); h = float(S.get("h", h))
        pitch = float(S.get("pitch", pitch))
        d_ = "z" if S.get("dir") == "z" else "x"
        n = max(1, min(int(S.get("count", 1)), 60))
        x0 = rx + float(S.get("x", 0.6)); z0 = rz + float(S.get("z", 0.6))
        for i in range(n):
            cx = (x0 + pitch * i + w / 2) if d_ == "x" else (x0 + w / 2)
            cz = (z0 + d / 2) if d_ == "x" else (z0 + pitch * i + d / 2)
            if cx > rx + rw + 0.2 or cz > rz + rd + 0.2:
                break
            bld.add_box(cx, base_y + h - 0.04, cz, w, 0.08, d, "counter",
                        "FURN|%s|%s|st%d_%d" % (fkey, nm, si, i))
            for sx in (-1, 1):
                for sz in (-1, 1):
                    bld.add_box(cx + sx * (w / 2 - 0.08), base_y + h / 2, cz + sz * (d / 2 - 0.08),
                                0.07, h, 0.07, "frame", "FURN|%s|%s|stleg%d_%d" % (fkey, nm, si, i))
            if screen:
                bld.add_box(cx, base_y + h + 0.28, cz - d / 2 + 0.1, 0.52, 0.34, 0.04, "screen",
                            "ELEC|%s|%s|stscr%d_%d" % (fkey, nm, si, i))
            if printer:
                bld.add_box(cx + w / 2 - 0.22, base_y + h + 0.11, cz, 0.3, 0.18, 0.28, "frame",
                            "ELEC|%s|%s|stprn%d_%d" % (fkey, nm, si, i))
            if S.get("kind") == "charger":
                bld.add_box(cx, base_y + 0.1, cz + d / 2 + 0.35, 0.55, 0.2, 0.55, "robot",
                            "FURN|%s|%s|strobot%d_%d" % (fkey, nm, si, i))


def dock_openings(room):
    out = {"N": [], "S": [], "E": [], "W": []}
    for D in (room.get("docks") or []):
        n = max(1, min(int(D.get("count", 1)), 24))
        wd = float(D.get("width", 3.0)); dh = float(D.get("height", 4.0))
        pitch = float(D.get("pitch", wd + 1.8)); e = D.get("edge", "N")
        for i in range(n):
            out[e].append((opening_u(e, room["rect"], float(D.get("offset", 3)) + pitch * i),
                           wd, 0.0, dh))
    return out


def build_docks(bld, room, fkey, base_y):
    rect = room["rect"]; nm = room.get("id", "room")
    for di, D in enumerate(room.get("docks") or []):
        n = max(1, min(int(D.get("count", 1)), 24))
        wd = float(D.get("width", 3.0)); dh = float(D.get("height", 4.0))
        pitch = float(D.get("pitch", wd + 1.8)); e = D.get("edge", "N")
        axis, fixed, _, _ = edge_geom(e, rect)
        outw = -1 if e in ("N", "W") else 1
        for i in range(n):
            uc = opening_u(e, rect, float(D.get("offset", 3)) + pitch * i)
            if axis == "x":
                bld.add_box(uc, base_y + dh / 2, fixed, wd, dh, 0.10, "dockdoor",
                            "DOOR|%s|%s|dock%d_%d" % (fkey, nm, di, i))
                bld.add_box(uc, base_y + 0.06, fixed + outw * 0.9, wd, 0.12, 1.7, "frame",
                            "FLOOR|%s|%s|leveler%d_%d" % (fkey, nm, di, i))
                for s in (-1, 1):
                    bld.add_box(uc + s * (wd / 2 + 0.12), base_y + 0.55, fixed + outw * 0.12,
                                0.22, 0.5, 0.3, "bumper", "SAFETY|%s|%s|bump%d_%d" % (fkey, nm, di, i))
            else:
                bld.add_box(fixed, base_y + dh / 2, uc, 0.10, dh, wd, "dockdoor",
                            "DOOR|%s|%s|dock%d_%d" % (fkey, nm, di, i))
                bld.add_box(fixed + outw * 0.9, base_y + 0.06, uc, 1.7, 0.12, wd, "frame",
                            "FLOOR|%s|%s|leveler%d_%d" % (fkey, nm, di, i))
                for s in (-1, 1):
                    bld.add_box(fixed + outw * 0.12, base_y + 0.55, uc + s * (wd / 2 + 0.12),
                                0.3, 0.5, 0.22, "bumper", "SAFETY|%s|%s|bump%d_%d" % (fkey, nm, di, i))


# ---------------------------------------------------------------------------
# النظام العام للعناصر (room.objects) — منقول من الواجهة buildObjects/buildObject.
# عامّ لكل أنواع المباني (سكني/فندقي/عيادة/مكتب/مستودع) وغير مشروط بالصناعي.
# أي kind غير معروف يُبنى بصندوق بأبعاده واسمه (لا يُسقَط)، ويُسجَّل في تقرير التغطية.
# ---------------------------------------------------------------------------
from acs_object_library import (  # noqa: E402  one table for the API, the compiler and the page
    OBJ_LIB, STALL_PAINT, obj_kind, obj_material, ramp_climb, stall_lines)


def build_object(bld, o, kind, cx, cz, base_y, fkey, room, idx):
    """يبني عنصراً واحداً في موضعه (إحداثيات عالمية) — منقول من frontend buildObject.
    دوران موجب في مخطط X/Z مطابق للعارض؛ تُدار الأجزاء وناظماتها حول مركز العنصر."""
    dfl = OBJ_LIB.get(kind, (0.6, 0.6, 0.9, "box"))
    w = float(o.get("w") or dfl[0]); d = float(o.get("d") or dfl[1])
    h = float(o.get("h") or dfl[2]); shape = dfl[3]
    col = o.get("color")
    tag = "OBJ|%s|%s|%s%d" % (fkey, room, (o.get("name") or kind or "box"), idx)
    material = obj_material(o, kind)

    rot = math.radians(float(o.get("rot") or 0.0))
    def B(dx, dy, dz, ex, ey, ez, mat, c=None):
        co, sn = math.cos(rot), math.sin(rot)
        return bld.add_box(cx + dx*co - dz*sn, base_y + dy, cz + dx*sn + dz*co,
                           ex, ey, ez, tinted(mat, c or col), tag, rotation=rot)

    if shape == "person":
        B(0, h*0.22, 0, w*0.28, h*0.44, d*0.7, "skin", col or "#c8a07a")
        B(0, h*0.62, 0, w, h*0.34, d, "fabric", col or "#3b5b8c")
        B(0, h*0.90, 0, w*0.42, h*0.15, d*0.62, "skin", col or "#c8a07a")
    elif shape == "robot":
        B(0, h*0.5, 0, w, h, d, "robot")
        B(0, h+0.16, 0, w*0.5, 0.30, d*0.5, "frame")
        B(0, h+0.34, 0, 0.10, 0.14, 0.10, "safety", "#22c55e")
    elif shape == "forklift":
        B(0, 0.55, -d*0.15, w, 1.05, d*0.6, "guard")
        B(0, 1.55, -d*0.15, w*0.8, 0.9, d*0.45, "frame")
        B(0, h*0.5, d*0.42, w*0.75, h, 0.12, "frame")
        B(0, 0.12, d*0.5, w*0.7, 0.10, 0.9, "frame")
    elif shape in ("car", "truck"):
        body = col or ("#e8e8ea" if shape == "truck" else "#2f4f7a")
        B(0, h*0.33, 0, w, h*0.46, d, "paint_car", body)
        B(0, h*0.70, (-d*0.34 if shape == "truck" else 0), w*0.9, h*0.36,
          (d*0.24 if shape == "truck" else d*0.55), "window")
        for sx in (-1, 1):
            for sz in (-1, 1):
                B(sx*w*0.46, 0.33, sz*d*0.34, 0.22, 0.62, 0.62, "bumper")
    elif shape == "stairs":
        if 'form' in o and o['form']!='u_return':
            raise ValueError('STAIR_FORM_UNSUPPORTED')
        if o.get('form') == 'u_return':
            from acs_stairs import resolve_stair_geometry
            geometry = resolve_stair_geometry(o)
            for part in geometry['components']:
                tag = 'OBJ|%s|%s|%s|%s' % (fkey,room,o['id'],part['id'])
                part_index = B(*part['center'], *part['size'], 'concrete_m')
                sources = getattr(bld, '_stair_sources', None)
                if sources is not None and part_index is not None:
                    sources[part_index] = {
                        'source_level_index':o['stair']['source_level_index'],
                        'target_level_index':o['stair']['target_level_index'],
                        'room_id':room,'object_id':o['id'],'component_id':part['id'],'role':part['role']}
        else:
            # Rounded up (round 5, 2026-12-07), as every stair ACS draws: no step taller than 0.17 m.
            n = max(4, math.ceil(h/0.17 - 1e-9)); rise = h/n; run = d/n
            for i in range(int(n)):
                B(0, rise*(i+0.5), -d/2+run*(i+0.5), w, rise, run, "concrete_m")
            for sx in (-1, 1):
                B(sx*(w/2+0.03), h*0.55, 0, 0.06, 0.06, d, "frame")
    elif shape == "elevator":
        B(0, h*0.5, 0, w, h, d, "frame")
        B(0, h*0.45, -d/2, w*0.62, h*0.85, 0.06, "window")
    elif shape == "column":
        B(0, h*0.5, 0, w, h, d, "concrete_m")
    elif shape == "railing":
        B(0, h, 0, w, 0.06, 0.06, "frame")
        n = max(2, round(w/1.1))
        for i in range(int(n)+1):
            B(-w/2+w*i/n, h*0.5, 0, 0.05, h, 0.05, "frame")
    elif shape in ("tree", "palm"):
        th = h*0.72 if shape == "palm" else h*0.42
        B(0, th*0.5, 0, w*0.16, th, d*0.16, "pallet", "#6b4a2a")
        if shape == "palm":
            import math as _m
            for i in range(6):
                a = i*_m.pi/3
                B(_m.cos(a)*w*0.32, th+0.18, _m.sin(a)*d*0.32, w*0.7, 0.10, d*0.2, "leaf")
        else:
            B(0, th+(h-th)*0.45, 0, w, (h-th)*0.9, d, "leaf")
    elif shape == "plant":
        B(0, 0.18, 0, w*0.55, 0.36, d*0.55, "furn", "#8a5a3a")
        B(0, h*0.62, 0, w, h*0.7, d, "leaf")
    elif shape == "sofa":
        B(0, 0.22, 0, w, 0.44, d, "fabric", col or "#5a6b8c")
        B(0, 0.55, -d*0.36, w, 0.62, d*0.28, "fabric", col or "#5a6b8c")
        for sx in (-1, 1):
            B(sx*(w/2-0.09), 0.52, 0, 0.18, 0.5, d, "fabric", col or "#5a6b8c")
    elif shape == "bed":
        B(0, 0.18, 0, w, 0.36, d, "furn", "#7a6a54")
        B(0, 0.44, 0, w*0.98, 0.20, d*0.94, "fabric", col or "#e8e4dc")
        B(0, 0.72, -d*0.44, w, 0.85, 0.10, "furn", "#6a5a44")
    elif shape == "table":
        B(0, h-0.04, 0, w, 0.08, d, "furn")
        for sx in (-1, 1):
            for sz in (-1, 1):
                B(sx*(w/2-0.08), h*0.5, sz*(d/2-0.08), 0.07, h, 0.07, "frame")
    elif shape == "chair":
        B(0, 0.44, 0, w, 0.07, d, "furn")
        B(0, 0.68, -d*0.42, w, 0.46, 0.06, "furn")
        for sx in (-1, 1):
            for sz in (-1, 1):
                B(sx*(w/2-0.05), 0.22, sz*(d/2-0.05), 0.05, 0.44, 0.05, "frame")
    elif shape == "shelfobj":
        for i in range(4):
            B(0, 0.15+i*(h-0.2)/4, 0, w, 0.05, d, "deck")
        for sx in (-1, 1):
            B(sx*(w/2-0.03), h*0.5, 0, 0.05, h, d, "frame")
    elif shape == "pallet":
        B(0, h*0.5, 0, w, h, d, "pallet")
    elif shape == "panel":
        hy = float(o["height"]) if o.get("height") is not None else 1.35
        B(0, hy, 0, w, h, max(d, 0.04), material)
    elif shape == "mat":                              # a carpet or a prayer row lies on its floor
        B(0, float(o["height"]) if o.get("height") is not None else h*0.5, 0, w, h, d, material)
    elif shape == "stall":                            # paint on the floor, never a block a car would stand on
        for x, z, ex, ez in stall_lines(w, d, o.get("bays")):
            B(x, 0.01, z, ex, 0.02, ez, "paint_zone", col or STALL_PAINT)
    elif shape == "ramp":                             # its top climbs the way the design says, else a mark on the floor
        foot, rise, way = ramp_climb(o, h, base_y)
        if way:
            bld.add_wedge([cx - w/2, cz - d/2, w, d], foot, foot, foot + rise, way, tinted(material, col), tag)
        else:
            bld.add_box(cx, foot + rise/2, cz, w, rise, d, tinted(material, col), tag)
    else:  # مجهول → صندوق محايد بأبعاده
        B(0, h*0.5, 0, w, h, d, material)

def build_objects(bld, room, fkey, base_y, acc=None):
    """يبني كل عناصر الغرفة مع التكرار (count/pitch/dir). لا يُسقَط أي عنصر:
    المجهول يُبنى صندوقاً ويُسجَّل. acc يجمّع تقرير التغطية (requested/generated/…)."""
    rx, rz, rw, rd = [float(v) for v in room["rect"]]
    nm = room.get("id", "room")
    for i, o in enumerate(room.get("objects") or []):
        kind = obj_kind(o)
        n = max(1, min(int(o.get("count") or 1), 200))
        pitch = float(o.get("pitch") or 1.2)
        dirn = "z" if o.get("dir") == "z" else "x"
        label = o.get("name") or o.get("kind") or kind or "?"
        if acc is not None:
            acc["requested"] += n
            acc["by_kind"][kind or ("generic:" + str(label))] = \
                acc["by_kind"].get(kind or ("generic:" + str(label)), 0) + n
            if kind is None:
                acc["generic_box"].append(str(label))
        for k in range(n):
            ox = float(o.get("x") if o.get("x") is not None else rw/2) + (pitch*k if dirn == "x" else 0)
            oz = float(o.get("z") if o.get("z") is not None else rd/2) + (pitch*k if dirn == "z" else 0)
            if ox > rw+2 or oz > rd+2:
                break
            context = getattr(bld, '_object_context', None)
            track_source = context is not None and isinstance(o.get('id'), str) and o['id'].strip()
            before = len(bld.parts) if track_source else None
            build_object(bld, o, kind, rx+ox, rz+oz,
                         base_y+float(o.get("y") or 0), fkey, nm, i*1000+k)
            # Assign from the canonical call context, never infer from a mesh
            # name or position. All emitted components share one source tuple.
            if before is not None:
                source = dict(context, kind='element', room_id=nm,
                              collection='objects', element_id=o['id'])
                for part_index in range(before, len(bld.parts)):
                    bld._object_sources[part_index] = (source, k)
            if acc is not None:
                acc["generated"] += 1


# ---------------------------------------------------------------------------
# بناء غرفة
# ---------------------------------------------------------------------------
_PAIR_KEYS = {'id', 'edge', 'offset', 'width', 'height', 'material', 'color', 'acs_door_pair'}
_OPPOSITE_EDGE = {'N': 'S', 'E': 'W', 'S': 'N', 'W': 'E'}


def _paired_door_point(room, door):
    def number(value):
        return type(value) in (int, float) and math.isfinite(value)

    rect, edge = room.get('rect'), door.get('edge')
    if (not isinstance(rect, list) or len(rect) != 4 or not all(map(number, rect))
            or not isinstance(edge, str) or edge not in _OPPOSITE_EDGE
            or not all(number(door.get(k)) for k in ('width', 'height', 'offset'))
            or door['width'] <= 0 or door['height'] <= 0 or not _PAIR_KEYS.issuperset(door)):
        return None
    x, z, w, d = rect
    half, offset = door['width'] / 2, door['offset']
    side = edge in ('E', 'W')
    if min(w, d) <= 0 or offset < half or offset + half > (d if side else w):
        return None
    if side:
        return (x + (w if edge == 'E' else 0), z + offset)
    return (x + offset, z + (d if edge == 'S' else 0))


def _declared_door_pairs(rooms, floor_key):
    """Validate an explicit two-host claim against the geometry of this floor."""
    groups, seen, duplicates, result = {}, set(), set(), {}
    for room in rooms:
        if not isinstance(room, dict) or not isinstance(room.get('id'), str):
            continue
        rid = room['id']
        if rid in seen:
            duplicates.add(rid)
        seen.add(rid)
        for index, door in enumerate(room.get('doors') or []):
            claim = door.get('acs_door_pair') if isinstance(door, dict) else None
            pair_id = claim.get('id') if isinstance(claim, dict) else None
            if isinstance(pair_id, str) and 0 < len(pair_id) <= 160:
                groups.setdefault(pair_id, []).append((room, door, index))
    for pair_id, claims in groups.items():
        if len(claims) != 2:
            continue
        claims.sort(key=lambda c: c[0]['id'].encode('utf-16-be', 'surrogatepass'))
        (ra, a, _), (rb, b, _) = claims
        if (ra['id'] == rb['id'] or ra['id'] in duplicates or rb['id'] in duplicates
                or a['acs_door_pair'].get('peer_room_id') != rb['id']
                or b['acs_door_pair'].get('peer_room_id') != ra['id']
                or not all(isinstance(dr.get('id'), str) and dr['id'] for dr in (a, b))
                or a['id'] == b['id'] or not isinstance(a.get('edge'), str)
                or _OPPOSITE_EDGE.get(a['edge']) != b.get('edge')
                or any((k in a) != (k in b) or a.get(k) != b.get(k)
                       for k in ('width', 'height', 'material', 'color'))):
            continue
        p, q = _paired_door_point(ra, a), _paired_door_point(rb, b)
        # The local author rounds independent offsets to a millimetre.
        if p is None or q is None or any(abs(u-v) > 0.00101 for u, v in zip(p, q)):
            continue
        sources = [{'node_name': f"DOOR|{floor_key}|{r['id']}|{i}", 'room_id': r['id'],
                    'opening_id': dr['id'], 'opening_index': i, 'edge': dr['edge']}
                   for r, dr, i in claims]
        for position, (r, _, i) in enumerate(claims):
            result[(r['id'], i)] = (position == 0, pair_id, sources)
    return result


# The height a wall of each mode is built to ("glass" and "full": the room's wall_h).
WALL_MODE_HEIGHTS = {"none": 0.0, "line": 0.0, "low": 1.10, "rail": 1.10, "half": 1.80}


# ---------------------------------------------------------------------------
# Bays and chamfers (room shapes, stage 3): their walls, doors, windows, solid
# corners and plates, from acs_room_shape (the drawings' and the page's geometry).
# A room without them never reaches this code: its glTF does not change by a byte
# (tests/remediation/test_shape_byte_identity.py).
# ---------------------------------------------------------------------------
def _run_box(bld, run, a, b, y0, y1, depth, mat, name):
    """A box along a straight run (acs_room_shape.wall_runs) from ``a`` to ``b``
    along it (from its p0), y0 to y1, ``depth`` across, turned to the run."""
    (x0, z0), (x1, z1), length = run["p0"], run["p1"], run["length"]
    dx, dz = (x1 - x0) / length, (z1 - z0) / length
    c = (a + b) / 2.0
    turn = math.atan2(dz, dx)
    return bld.add_box(x0 + dx * c, (y0 + y1) / 2.0, z0 + dz * c, b - a, y1 - y0, depth, mat, name,
                       rotation=turn if abs(dz) > 1e-12 or dx < 0 else 0.0)


def _run_tag(run):
    return ("b%df%dp%d" % (run["feature"], run["facet"], run["piece"]) if run["kind"] == "bay"
            else "c%d" % run["feature"])


def _run_item(room, run, cut):
    feature = RS._items(room, "bays" if run["kind"] == "bay" else "chamfers")[run["feature"]]
    return RS._items(feature, cut["key"])[cut["index"]]


def _cut_heights(key, item):
    """(bottom, top) of a feature's door or window above the floor, as a room's."""
    if key == "doors":
        return 0.0, item.get("height", 2.1)
    sill = item.get("sill", 0.9)
    return sill, sill + item.get("height", 1.6)


def build_shaped_walls(bld, room, runs, fkey, name, base_y, H, t, wall_edges, per_edge, neighbours,
                       wall_mat, frame_mat):
    """A room's walls with its bays and chamfers: each host edge in its walled
    pieces (a gap at each bay's mouth and between a chamfer's legs), each facet and
    each chord of an arc a box turned to it, ``t`` thick, each going on past its
    joints to close the corner (acs_room_shape.wall_runs). Doors and windows on a
    facet are cut in its box; the room's own on its host edges in their pieces."""
    rect = room["rect"]
    for run in runs:
        if run["kind"] == "edge":
            e = run["edge"]
            if e not in wall_edges:
                continue
            axis, fixed, base, _ = edge_geom(e, rect)
            u0, u1 = base + run["u0"] - run["ext0"], base + run["u1"] + run["ext1"]
            cuts = [o for o in per_edge[e] + neighbours.get(e, [])
                    if o[0] - o[1] / 2.0 < u1 - 1e-9 and o[0] + o[1] / 2.0 > u0 + 1e-9]
            wall_with_openings(bld, axis, fixed, u0, u1, base_y, H, t, cuts, "WALL", fkey, name,
                               "w%sp%d" % (e, run["piece"]), wall_mat, frame_mat)
            continue
        cuts = []
        for cut in run["cuts"]:
            bottom, top = _cut_heights(cut["key"], _run_item(room, run, cut))
            cuts.append(((cut["u0"] + cut["u1"]) / 2.0, cut["u1"] - cut["u0"], bottom, top))
        tag = _run_tag(run)
        solids = wall_solids(-run["ext0"], run["length"] + run["ext1"], H, cuts)
        for k, (a, b, yb, yt) in enumerate(solids):
            if b - a <= 0.001 or yt - yb <= 0.001:
                continue
            piece = "WALL|%s|%s|%s_seg%d" % (fkey, name, tag, k)
            _run_box(bld, run, a, b, base_y + yb, base_y + yt, t, wall_mat, piece)
            if frame_mat:
                glass_frame(bld, None, None, a, b, base_y + yb, base_y + yt, t, frame_mat, piece, on_run=run)


def build_shaped_openings(bld, room, runs, fkey, name, base_y, industrial):
    """The leaf of each door and the glass of each window on a bay's or chamfer's
    facets, along their runs (an arc's on each chord it crosses); an opening
    without a leaf (open_passage) is only its cut."""
    for run in runs:
        if run["kind"] == "edge":
            continue
        tag = _run_tag(run)
        for cut in run["cuts"]:
            item = _run_item(room, run, cut)
            bottom, top = _cut_heights(cut["key"], item)
            if cut["key"] == "doors":
                if open_passage(item, industrial):
                    continue
                mat = tinted("door_glass" if item.get("material") == "glass" else "door", item.get("color"))
                _run_box(bld, run, cut["u0"], cut["u1"], base_y + bottom, base_y + top, 0.05, mat,
                         "DOOR|%s|%s|%sd%d" % (fkey, name, tag, cut["index"]))
            else:
                _run_box(bld, run, cut["u0"], cut["u1"], base_y + bottom, base_y + top, 0.04, "window",
                         "WINDOW|%s|%s|%sw%d" % (fkey, name, tag, cut["index"]))


def _shape_cut(room, others):
    """The chamfered corners a level's plate leaves open: those not solid."""
    return set(RS.CORNERS) - RS.solid_corners(room, [o for o in others if o is not room])


def room_openings(room):
    """Each edge's openings as (u centre, width, bottom, top), metres above the
    room's own floor: its doors, windows and dock doors."""
    rect = room["rect"]
    per_edge = {'N': [], 'S': [], 'E': [], 'W': []}
    for dr in room.get("doors", []):
        e = dr["edge"]; uc = opening_u(e, rect, dr["offset"])
        per_edge[e].append((uc, dr.get("width", 0.9), 0.0, dr.get("height", 2.1)))
    for wn in room.get("windows", []):
        e = wn["edge"]; uc = opening_u(e, rect, wn["offset"])
        sill = wn.get("sill", 0.9); wh = wn.get("height", 1.6)
        per_edge[e].append((uc, wn.get("width", 1.2), sill, sill+wh))

    # فتحات أرصفة التحميل تُحسب ضمن فتحات الجدار
    for e, lst in dock_openings(room).items():
        per_edge[e].extend(lst)
    return per_edge


def _door_told(swing):
    """How a door opens (acs_storey_geometry.door_swings), for its glTF node: its style and
    each leaf's hinge, closed end and open end in plan metres [x, z], from the middle of the
    wall, where the closed leaf is built."""
    told = {"style": swing["style"], "leaves": [{k: leaf[k] for k in ("hinge", "closed", "open")}
                                                for leaf in SG.leaf_lines(swing, 0.0)]}
    if swing["outward"] is not None:
        told["opens"] = "outward"
    return told


def build_room(bld, room, fkey, base_y, defaults):
    rect = room["rect"]; x, z, w, d = rect
    H = room.get("wall_h", defaults["wall_h"])
    t = defaults["wall_t"]
    name = room.get("id", "room")
    # Bays and chamfers: drawn as they are (acs_room_shape); None for a rectangle room.
    shaped = RS.has_shape(room)
    runs = RS.wall_runs(room, t) if shaped else None

    # تجميع الفتحات لكل حافة
    per_edge = room_openings(room)
    doors = room.get("doors", [])
    windows = room.get("windows", [])
    # A door another room lists on this wall's line opens this wall too, as the
    # drawings cut it (build_level computes them; none when called alone).
    neighbours = (defaults.get('neighbour_openings') or {}).get(id(room)) or {}

    # نمط الجدار: مناطق المستودع مفتوحة (دهان أرضي) لا جدران كاملة
    ADMIN_ROLES = ("office", "admin", "it", "staff", "maintenance", "meeting")
    _ind = bool(defaults.get("industrial"))

    # تشطيبات خاصة بالغرفة (لون جدار/أرضية/سقف مطلوب من المستخدم). Owner journey
    # 2026-11-30 (J3-5): ROLE_COLOR is the warehouse zone code; a villa's «مستودع»
    # (role storage) exported its walls in the zone blue while the viewer shows them
    # as plaster, and a factory's stores showed it on its street front (2026-12-23). The
    # code is the paint round an open zone's floor; a wall takes only a requested colour.
    zone_col = room.get("wall_color") or ROLE_COLOR.get(str(room.get("role", "")).lower())
    wall_mat = tinted("wall", room.get("wall_color"))
    declared_walls = room.get("walls")
    wall_edges = tuple(declared_walls) if isinstance(declared_walls, list) else ('N','S','E','W')
    if any(e not in ('N','S','E','W') for e in wall_edges) or len(set(wall_edges)) != len(wall_edges):
        raise ValueError('Invalid explicit room wall edges')
    walls_mode = "full" if isinstance(declared_walls,list) else declared_walls or (
        "none" if (_ind and room.get("role") and room["role"] not in ADMIN_ROLES) else "full")
    # Its walls go on up to the slab over them; H stays the room's clear height (its ceiling).
    hW = WALL_MODE_HEIGHTS.get(walls_mode, (defaults.get("wall_heights") or {}).get(id(room), H))
    # Plans study G-24: a glass wall was built in the plain wall material and looked
    # solid. Its panes are the windows' glass, each in a thin frame that takes the
    # colour a wall would (the page's draft viewer draws the same panes in glass).
    # Where another room's opaque wall shares the line, the glass gives way to it.
    pane_mat, frame_mat = wall_mat, None
    if walls_mode == "glass":
        pane_mat, frame_mat = "window", tinted("frame", room.get("wall_color"))
        for e, cuts in ((defaults.get('glass_give_way') or {}).get(id(room)) or {}).items():
            neighbours = dict(neighbours, **{e: neighbours.get(e, []) + cuts})

    if walls_mode in ("none", "line"):
        # The same rule for an open room's floor band (owner, project k V3, 2026-12-08):
        # a villa's porch or covered walk (walls "none") was painted the zone blue.
        # Outside industrial buildings the band takes only a requested colour, else
        # the floor's own finish. Twin of viewer.js buildRoom.
        zc = (zone_col or "#2563eb") if _ind else room.get("wall_color")
        band = tinted("paint_zone", zc) if (_ind or hex_rgb(zc)) else "floor"
        for e in wall_edges:
            axis, fixed, u0, u1 = edge_geom(e, rect)
            if axis == 'x':
                bld.add_box((u0 + u1) / 2, base_y + 0.006, fixed, u1 - u0, 0.012, 0.15,
                            band, "FLOOR|%s|%s|zone%s" % (fkey, name, e))
            else:
                bld.add_box(fixed, base_y + 0.006, (u0 + u1) / 2, 0.15, 0.012, u1 - u0,
                            band, "FLOOR|%s|%s|zone%s" % (fkey, name, e))
        bld.add_box(x + w / 2, base_y + 0.01, z + d / 2, min(w * 0.5, 6), 0.014, min(d * 0.22, 2.2),
                    band, "FLOOR|%s|%s|label" % (fkey, name))
    else:
        finish_hints = getattr(bld, '_presentation_wall_finishes', None)
        wall_start = len(bld.parts) if finish_hints is not None else None
        if shaped:
            build_shaped_walls(bld, room, runs, fkey, name, base_y, hW, t, wall_edges, per_edge, neighbours,
                               pane_mat, frame_mat)
            solid = RS.solid_corners(room, [o for o in defaults.get("shape_others") or [] if o is not room])
            for fill in RS.corner_infills(room, t, solid):
                bld.add_prism(fill["points"], base_y, base_y + hW, wall_mat,
                              "WALL|%s|%s|solid_%s" % (fkey, name, fill["corner"]))
        else:
            for e in wall_edges:
                axis, fixed, u0, u1 = edge_geom(e, rect)
                wall_with_openings(bld, axis, fixed, u0, u1, base_y, hW, t,
                                   per_edge[e] + neighbours.get(e, []), "WALL", fkey, name, "w"+e, pane_mat, frame_mat)
        # A roof parapet over the open stretch of a partly shared edge.
        for k, (e, s0, s1) in enumerate(parapet_spans(room)):
            axis, fixed, u0, _ = edge_geom(e, rect)
            wall_with_openings(bld, axis, fixed, u0 + s0, u0 + s1, base_y, hW, t,
                               [], "WALL", fkey, name, "w%s%d" % (e, k), pane_mat, frame_mat)

        # Source role tints and explicit wall colors can share one glTF material.
        # Only mark default opaque walls. This hint authorizes a viewer assumption,
        # and never overrides a specified color, finish or canonical wall material.
        if (wall_start is not None and walls_mode == 'full' and
                not any(room.get(key) for key in ('wall_color', 'wall_material', 'wall_finish', 'material', 'finish'))):
            style = 'industrial_cladding' if _ind else 'plaster'
            for index in range(wall_start, len(bld.parts)):
                finish_hints[index] = style

    # لوح أرضية/سقف ملوّن للغرفة (يُبنى فقط عند طلب لون)
    # A bay's floor is the room's, and a chamfered corner is not in it (inside faces).
    finish = RS.plate_pieces(room, -t / 2.0) if shaped else {"holes": [], "bays": [], "corners": []}
    if hex_rgb(room.get("floor_color")):
        for k,strip in enumerate(PBR.slab_strips(x+t/2,z+t/2,max(w-t,.1),max(d-t,.1),(defaults.get('holes') or [])+finish["holes"])):
            bld.add_box(strip[0]+strip[2]/2,base_y+.012,strip[1]+strip[3]/2,strip[2],.024,strip[3],
                        tinted('floor',room['floor_color']), 'FLOOR|%s|%s|plate_%d'%(fkey,name,k))
        for k, piece in enumerate(finish["bays"] + finish["corners"]):
            bld.add_prism(piece["points"], base_y, base_y + .024, tinted('floor', room['floor_color']),
                          'FLOOR|%s|%s|plate_shape_%d' % (fkey, name, k))
    if hex_rgb(room.get("ceiling_color")):
        for k,strip in enumerate(PBR.slab_strips(x+t/2,z+t/2,max(w-t,.1),max(d-t,.1),(defaults.get('ceiling_holes') or [])+finish["holes"])):
            bld.add_box(strip[0]+strip[2]/2,base_y+H-.03,strip[1]+strip[3]/2,strip[2],.05,strip[3],
                        tinted('ceiling',room['ceiling_color']), 'FLOOR|%s|%s|ceil_%d'%(fkey,name,k))
        for k, piece in enumerate(finish["bays"] + finish["corners"]):
            bld.add_prism(piece["points"], base_y + H - .055, base_y + H - .005, tinted('ceiling', room['ceiling_color']),
                          'FLOOR|%s|%s|ceil_shape_%d' % (fkey, name, k))

    # لوح باب/زجاج في كل فتحة باب؛ الفتحة بلا باب (open_passage) تقصّ الجدار فقط
    for i, dr in enumerate(doors):
        if open_passage(dr, _ind):
            continue
        e = dr["edge"]; uc = opening_u(e, rect, dr["offset"])
        wdt = dr.get("width", 0.9); dh = dr.get("height", 2.1)
        mat = "door_glass" if dr.get("material") == "glass" else "door"
        mat = tinted(mat, dr.get("color"))
        axis, fixed, _, _ = edge_geom(e, rect)
        cy = base_y + dh/2.0
        leaf = (uc, cy, fixed, wdt, dh, 0.05) if axis == 'x' else (fixed, cy, uc, 0.05, dh, wdt)
        leaf_name = f"DOOR|{fkey}|{name}|{i}"
        claim = defaults.get('declared_door_pairs', {}).get((name, i))
        part_index = None
        if claim is None:
            # Legacy exact-match consolidation remains independent of declared pairs.
            before = len(bld.parts)
            bld.add_door_box(*leaf, mat, leaf_name, fkey, name, e, dr, i)
            part_index = before if len(bld.parts) > before else None
            across = dr.get(SG.SAME_DOOR)      # one leaf for two walls a few centimetres apart (one_doorway)
            if part_index is not None and across:
                bld._opening_sources[part_index].append(
                    dict(across, node_name="DOOR|%s|%s|%d" % (fkey, across['room_id'], across['opening_index'])))
        elif claim[0]:
            part_index = bld.add_box(*leaf, mat, leaf_name)
            bld._opening_sources[part_index] = claim[2]
            bld._declared_pair_ids[part_index] = claim[1]
        swing = (defaults.get('door_swings') or {}).get((id(room), i))
        if part_index is not None and swing is not None:
            bld._door_swings[part_index] = _door_told(swing)

    # زجاج النوافذ
    for i, wn in enumerate(windows):
        e = wn["edge"]; uc = opening_u(e, rect, wn["offset"])
        wdt = wn.get("width", 1.2); sill = wn.get("sill", 0.9); wh = wn.get("height", 1.6)
        axis, fixed, _, _ = edge_geom(e, rect)
        cy = base_y + sill + wh/2.0
        if axis == 'x':
            bld.add_box(uc, cy, fixed, wdt, wh, 0.04, "window", "WINDOW|%s|%s|%d" % (fkey, name, i))
        else:
            bld.add_box(fixed, cy, uc, 0.04, wh, wdt, "window", "WINDOW|%s|%s|%d" % (fkey, name, i))

    # The doors and windows on its bays' and chamfers' facets.
    if shaped and walls_mode not in ("none", "line"):
        build_shaped_openings(bld, room, runs, fkey, name, base_y, _ind)

    # نقاط MEP (أفياش/مفاتيح/إنارة/كاميرات/تكييف/سلامة)
    for j, pt in enumerate(room.get("points", [])):
        kind = pt.get("type", "outlet")
        layer, mat, def_h, size = POINT_KINDS.get(kind, POINT_KINDS["outlet"])
        px = x + pt.get("x", w/2.0); pz = z + pt.get("z", d/2.0)
        if def_h is None:  # سقف/قرب السقف
            if layer in ("LIGHT", "SAFETY", "HVAC") and kind not in ("ac", "exit"):
                py = base_y + H - size[1]/2.0 - 0.02
            elif kind == "camera":
                py = base_y + H - 0.15
            elif kind == "ac":
                py = base_y + H - 0.35
            else:
                py = base_y + H - 0.1
        else:
            py = base_y + pt.get("height", def_h)
        bld.add_box(px, py, pz, size[0], size[1], size[2], mat,
                    "%s|%s|%s|%s%d" % (layer, fkey, name, kind, j))

    # أثاث
    for k, fu in enumerate(room.get("furniture", [])):
        fx = x + fu["x"]; fz = z + fu["z"]
        fw = fu.get("w", 0.8); fd = fu.get("d", 0.8); fh = fu.get("h", 0.8)
        mat = obj_material(fu, obj_kind(fu))
        bld.add_box(fx, base_y + fh/2.0, fz, fw, fh, fd, mat,
                    "FURN|%s|%s|%s%d" % (fkey, name, fu.get("name", "obj"), k))

    # العناصر الصناعية المضغوطة (رفوف · ممرات وسيور · محطات · أرصفة)
    if room.get("racks"):
        build_racks(bld, room, fkey, base_y)
    if room.get("lanes"):
        build_lanes(bld, room, fkey, base_y)
    if room.get("stations"):
        build_stations(bld, room, fkey, base_y)
    if room.get("docks"):
        build_docks(bld, room, fkey, base_y)

    # النظام العام للعناصر (room.objects) — لكل أنواع المباني، غير مشروط بالصناعي.
    # يرسم بشراً/مركبات/أثاثاً/مجهولاً؛ لا يُسقَط أي عنصر (مطابقة الواجهة).
    if room.get("objects"):
        build_objects(bld, room, fkey, base_y, _OBJ_ACC)


# ---------------------------------------------------------------------------
# مستوى الموقع العرضي — PHASE10_FOOTPRINT_PLATE §site_plane
# ---------------------------------------------------------------------------
GROUND_OPENING_CLEAR_M = 0.02   # the plot stops this far behind the edge of the floor's own opening


def ground_openings(data, arch, industrial):
    """[(x, z, w, d)]: what a basement's stairs and lifts open in the plot, as they open the floor of
    the storey over them. The plot was one sheet 0.1 m under that floor, so a stair up from a basement
    was covered: from the ground floor nobody saw it, and nobody could walk down it (29 Dec 2026)."""
    levels = [l for l in data.get("levels") or [] if l.get("kind") != "roof"]
    street = SG.street_index(levels)
    if not any(l.get("index", 0) < street for l in levels):
        return []
    out = []
    for level in levels:
        if level.get("index", 0) != street:
            continue
        out += [v["rect"] for v in (arch or {}).get("voids") or []
                if v.get("level_index") == street and v.get("core_type")]
        out += (level_plan_parity(data, level, industrial) or {}).get("voids") or []
    c = GROUND_OPENING_CLEAR_M
    return [(x - c, z - c, w + 2 * c, d + 2 * c) for x, z, w, d in out]


def build_site_plane(bld, defaults, openings=()):
    """مستوى الموقع/الأرض: هذا وحده ما يمثّل قطعة الأرض، ومنفصل عن ألواح الأدوار.

    توأم GROUND_PLANE في الصفحة: يحمل وسم طبقة SITE لا FLOOR، فلا يُخلط أبداً
    بلوح دور ولا يدخل في حساب بصمة أيّ دور.
    """
    site = defaults["site"]
    w = float(site.get("w") or 0.0)
    d = float(site.get("d") or 0.0)
    if not (w > 0 and d > 0):
        return False
    ground = site_ground_top(site)
    holes = [f["rect"] for f in site_plan(site) if f["kind"] == "pool"] + list(openings)
    # Said in the file too, [x0, z0, x1, z1]: a viewer that shows one storey alone closes them again.
    # One that lies past the edge of the plot opens nothing of it.
    said = [[round(v, 4) for v in (max(0.0, x), max(0.0, z), min(w, x + ow), min(d, z + od))] for x, z, ow, od in openings]
    bld.ground_openings = [r for r in said if r[2] > r[0] and r[3] > r[1]]
    if not holes:
        bld.add_box(w / 2.0, ground - 0.025, d / 2.0, w, 0.05, d,
                    "floor", "SITE|GROUND|plane|0")
        return True
    # A pool is dug into the plot, so the ground stays open over each basin, and over what comes up
    # from a basement (the same axis-aligned strips that open a slab over a stair void).
    for k, s in enumerate(PBR.slab_strips(0.0, 0.0, w, d, holes)):
        bld.add_box(s[0] + s[2] / 2.0, ground - 0.025, s[1] + s[3] / 2.0, s[2], 0.05, s[3],
                    "floor", "SITE|GROUND|plane|%d" % k)
    return True


# ---------------------------------------------------------------------------
# ما في الموقع خارج المبنى: مسابح وحدائق وأسطح وممرات
# ---------------------------------------------------------------------------
# Owner 2026-11-29: «أضف مسبح» saved a pool in the site and the approved 3D drew
# only the plot, so the pool never appeared. The site is read once, by
# acs_site_features (the twin of siteFeatures() in the page's ground-floor plan),
# so the plan, the sheets and the 3D agree on what the site holds.
SITE_GROUND_TOP = SITE.DEFAULT_GROUND_TOP   # top face of SITE|GROUND|plane (centre -0.125, 0.05 thick)
# The top of SITE|GROUND|plane: the natural ground the site states (``ground_level_m``,
# e.g. the clinic's −0.45 under its +0.00 floor) when it lies at or below
# SITE_GROUND_TOP, else SITE_GROUND_TOP as before (launch test C-2: the approved 3D
# showed no plinth for the ramp and steps to climb).
site_ground_top = SITE.ground_top
# kind -> (material, thickness above the ground top). Distinct heights keep an
# overlap readable in the plan's order: paving, then deck, then green on top.
SITE_SURFACES = SITE.SITE_SURFACES
POOL_DEPTH_DEFAULT_M = SITE.POOL_DEPTH_DEFAULT_M   # when the site gives no usable depth_m / depth
POOL_WALL_M = 0.2               # basin wall, inside the pool rect
POOL_FLOOR_M = 0.15             # basin floor slab, under the stated depth
POOL_COPING_M = 0.05            # the wall top stands this far above the ground
# The water surface sits this far below the ground. It stays above the bottom of
# the site plane (0.05 below the ground top), so the approved viewer's context
# ground, laid 0.035 under that plane, never covers the water.
POOL_WATER_DROP_M = 0.05
site_features = SITE.site_features
site_plan = SITE.site_plan


def _site_box(bld, cx, cy, cz, ex, ey, ez, mat, name, source):
    index = bld.add_box(cx, cy, cz, ex, ey, ez, mat, name)
    sources = getattr(bld, "_site_sources", None)
    if index is not None and isinstance(sources, dict):
        sources[index] = source


# Review 2026-11-30 (#12): the sheets and the page draw each gate on the plot
# line; the 3D drew none and said nothing. A gate is a low strip on the ground at
# its stated position and width, just inside the plot line: a presentation marker,
# not a gate (no leaf, post or height is stated, so none is assumed).
GATE_MARKER_H_M = 0.05          # above the ground top
GATE_MARKER_T_M = 0.2           # across the plot line, inside the plot
GATE_MARKER_MAT = "concrete_m"
SITE_REPORT_SCHEMA = "acs.site-3d/1"
SITE_NOTES_AR = {
    "gates": "البوابات مرسومة علامةً منخفضة على حد الأرض في موضعها وبعرضها، لا بوابةً بارتفاعها: "
             "ارتفاعها وشكلها غير محددين في المخطط.",
    "not_drawn": "عناصر الموقع %s لم تُرسم في المجسّم.",
}
SITE_OMISSION_AR = {
    "NOT_DRAWN_YET": "عناصر الموقع %s لم تُرسم في المجسّم لأن عرضها غير مدعوم حاليًا.",
    "OUTSIDE_PLOT": "عناصر الموقع %s لم تُرسم في المجسّم لأنها تتجاوز حدود الأرض.",
    "GATE_NOT_PLACED": "البوابات %s لم تُرسم في المجسّم لتعذّر تحديد موضعها أو عرضها.",
    "NO_PLOT_SIZE": "عناصر الموقع %s لم تُرسم في المجسّم لعدم توفّر أبعاد صالحة للأرض.",
}
SITE_KIND_AR = {"pool": "مسبح", "green": "مساحة خضراء", "deck": "سطح خارجي", "paving": "ممر أو رصف",
                "gate": "بوابة", "ramp": "منحدر", "steps": "درج", "area": "منطقة في الموقع"}
SITE_ACCESS_MAT = "concrete_m"   # a ramp's and steps' solid (the gate markers' concrete)


AREA_LINE_T_M, AREA_LINE_H_M = 0.12, 0.05   # the line round a named place drawn as its outline only


def site_report_extras(report):
    """The scene's acs_site, with its notes in Arabic; None when every site item
    was drawn as itself (no gate, nothing left out: the glTF is unchanged)."""
    if not report or not (report.get("gates") or report.get("not_drawn") or report.get("access")):
        return None
    notes = []
    access = report.get("access") or {}
    if access.get("walls"):
        notes.append("ارتفاع السور %g م وسُمكه المفترض ٢٠ سم داخل حدود الأرض." % access["height_m"])
    if access.get("stalls"):
        notes.append("رُسمت حدود المواقف وفق مستطيلاتها بالمتر.")
    if report["gates"]:
        notes.append(SITE_NOTES_AR["gates"])
    # Keep the full machine-readable list in order. Group the Arabic summary
    # by reason so an unsupported canopy never inherits an off-plot diagnosis.
    omissions = {}
    for row in report["not_drawn"]:
        labels = omissions.setdefault(row.get("reason"), [])
        if len(labels) < 12:
            labels.append("«%s»" % (row["name"] or SITE_KIND_AR.get(row["kind"], "عنصر غير مسمّى")))
    for reason, labels in omissions.items():
        notes.append(SITE_OMISSION_AR.get(reason, SITE_NOTES_AR["not_drawn"]) % "، ".join(labels))
    if access.get("problems"):
        notes.append("بعض قياسات السور أو الفتحات أو المواقف غير مكتملة. راجع تفاصيل الموقع قبل الاعتماد.")
    return dict(report, schema=SITE_REPORT_SCHEMA, notes_ar=notes)


def build_site_gates(bld, gates, ground=SITE_GROUND_TOP):
    """A low marker per gate on the plot line, inside the plot; returns them as reported."""
    inward = {"N": (0.0, 1.0), "S": (0.0, -1.0), "W": (1.0, 0.0), "E": (-1.0, 0.0)}
    out = []
    for k, gate in enumerate(gates):
        (ax, az), (bx, bz) = gate["a"], gate["b"]
        nx, nz = inward[gate["edge"]]
        t = GATE_MARKER_T_M
        cx, cz = (ax + bx) / 2.0 + nx * t / 2.0, (az + bz) / 2.0 + nz * t / 2.0
        ex, ez = (abs(bx - ax), t) if gate["edge"] in ("N", "S") else (t, abs(bz - az))
        gid = re.sub(r"[^\w.-]", "_", gate.get("source_id") or "")[:60] or "gate_%d" % k
        source = {"kind": "gate", "id": gate.get("source_id") or "", "name": gate["name"], "edge": gate["edge"],
                  "width_m": gate["width"], "drawn_as": "low_marker", "height_m": GATE_MARKER_H_M}
        _site_box(bld, cx, ground + GATE_MARKER_H_M / 2.0, cz, ex, GATE_MARKER_H_M, ez, GATE_MARKER_MAT,
                  "SITE|gate|%s|%d" % (gid, k), source)
        out.append({"id": gate.get("source_id") or "", "name": gate["name"], "edge": gate["edge"],
                    "a": [ax, az], "b": [bx, bz], "width_m": gate["width"], "drawn_as": "low_marker",
                    "height_m": GATE_MARKER_H_M})
    return out


def build_site_features(bld, defaults):
    """Pools, gardens, decks, paving and gate markers on the plot; returns how many
    surfaces were drawn.

    A pool is a basin dug into the ground (build_site_plane leaves the ground open
    over it): a floor slab under the stated depth, four walls inside the pool rect
    whose tops stand POOL_COPING_M proud of the ground as the coping, and water
    whose surface is POOL_WATER_DROP_M below the ground. A garden, deck or path is
    a thin slab on the ground; a pool opens every surface it crosses. A gate is a
    low marker on the plot line (build_site_gates). What is drawn only as a marker,
    and what could not be placed at all, is listed in the scene's acs_site extras.
    """
    plan, gates, not_drawn = SITE.survey(defaults["site"], ids=True, industrial=bool(defaults.get("industrial")))
    report = {"gates": [], "not_drawn": [dict(row) for row in not_drawn]}
    if hasattr(bld, "site_report"):
        bld.site_report = report
    pools = [f["rect"] for f in plan if f["kind"] == "pool"]
    ground = site_ground_top(defaults["site"])
    for f in plan:
        if f["kind"] in SITE.ACCESS_KINDS:
            build_site_access(bld, f, ground)
            continue
        x, z, w, d = f["rect"]
        name = "SITE|%s|%s" % (f["kind"], f["id"])
        source = {"kind": f["kind"], "id": f["source_id"], "name": f["name"]}
        if f["kind"] == "pool":
            bottom, top = ground - f["depth"], ground + POOL_COPING_M
            t = min(POOL_WALL_M, w / 4.0, d / 4.0)
            wall_y, wall_h = (bottom + top) / 2.0, top - bottom
            _site_box(bld, x + w / 2.0, bottom - POOL_FLOOR_M / 2.0, z + d / 2.0, w, POOL_FLOOR_M, d,
                      "pool_wall", name + "|floor", source)
            _site_box(bld, x + w / 2.0, wall_y, z + t / 2.0, w, wall_h, t, "pool_wall", name + "|wall_N", source)
            _site_box(bld, x + w / 2.0, wall_y, z + d - t / 2.0, w, wall_h, t, "pool_wall", name + "|wall_S", source)
            _site_box(bld, x + t / 2.0, wall_y, z + d / 2.0, t, wall_h, d - 2 * t, "pool_wall", name + "|wall_W", source)
            _site_box(bld, x + w - t / 2.0, wall_y, z + d / 2.0, t, wall_h, d - 2 * t, "pool_wall", name + "|wall_E", source)
            water = ground - POOL_WATER_DROP_M
            _site_box(bld, x + w / 2.0, (bottom + water) / 2.0, z + d / 2.0, w - 2 * t, water - bottom, d - 2 * t,
                      "water", name + "|water", source)
            continue
        if f.get("site_form"):
            h = f["height_m"]
            part = f["site_form"]
            source.update(kind=part, height_m=h, drawn_as="closed_leaf" if part == "leaf" else "envelope")
            thickness = min(.15, h) if part == "canopy" else h
            material = {"leaf": "door", "canopy": "deck"}.get(part, "concrete_m")
            if f.get("clear_glass"):
                material = "clear_glass"
                source["clear_glass"] = True
            _site_box(bld, x+w/2, ground+h-thickness/2, z+d/2, w, thickness, d,
                      material, "SITE|%s|%s" % (part, f["id"]), source)
            continue
        if f["kind"] == SITE.OUTLINE:
            # A place whose form ACS does not know: a line on the ground round it, over whatever lies there.
            t, h = min(AREA_LINE_T_M, w / 2.0, d / 2.0), AREA_LINE_H_M
            for k, (u, v, a, b) in enumerate(((x, z, w, t), (x, z + d - t, w, t), (x, z + t, t, d - 2 * t), (x + w - t, z + t, t, d - 2 * t))):
                if b > 1e-6:
                    _site_box(bld, u + a / 2.0, ground + h / 2.0, v + b / 2.0, a, h, b, SITE_ACCESS_MAT, "%s|%d" % (name, k), source)
            continue
        mat, height = SITE_SURFACES[f["kind"]]
        # A landing or path stated at a level above the ground (the clinic's landings
        # at +0.00 on its −0.45 ground) is solid from the ground up to that level.
        level = f.get("level_m")
        if level is not None and level > ground + height:
            height = level - ground
        for k, s in enumerate(PBR.slab_strips(x, z, w, d, pools)):
            _site_box(bld, s[0] + s[2] / 2.0, ground + height / 2.0, s[1] + s[3] / 2.0, s[2], height, s[3],
                      mat, "%s|%d" % (name, k), source)
    report["gates"] = build_site_gates(bld, gates, ground)
    access = SITE.access_layout(defaults["site"])
    if access and (access["walls"] or access["stalls"] or access["problems"] or
                   defaults["site"].get("boundary_wall") is False):
        report["access"] = access
        build_site_boundary(bld, access, ground, plan)
    elif not access:        # its wall was never decided: the stalls it measures are drawn all the same
        build_site_boundary(bld, {"walls": [], "height_m": None, "stalls": SITE.drawn_stalls(defaults["site"])}, ground, plan)
    return len(plan)


def build_site_boundary(bld, access, ground, plan):
    """Independent perimeter solids with real gaps. Parking paint stays inside each stall."""
    h = access["height_m"]
    for i, wall in enumerate(access["walls"]):
        x, z, w, d = wall["rect"]
        feature = {"kind": "boundary_wall", "id": "wall_%d" % i, "name": "سور الأرض",
                   "edge": wall["edge"], "height_m": h}
        _site_box(bld, x+w/2, ground+h/2, z+d/2, w, h, d, "concrete_m",
                  "SITE|boundary_wall|%s|%d" % (wall["edge"], i), feature)
    for i, stall in enumerate(access["stalls"]):
        feature = {"kind": "parking_stall", "id": "stall_%d" % i, "name": "موقف %d" % (i+1),
                   "rect": list(stall)}
        base, strips = SITE.stall_paint(stall, ground, plan)
        h = SITE.STALL_PAINT_H_M
        for j, (u, v, a, b) in enumerate(strips):
            _site_box(bld, u+a/2, base+h/2, v+b/2, a, h, b, "concrete_m",
                      "SITE|parking_stall|%d|%d" % (i, j), feature)


def build_site_access(bld, f, ground):
    """A ramp or steps on the plot, solid from the ground: a ramp's top climbs from
    its low end (from_m) to its high end (to_m) the way its direction says; steps are
    one block per riser, each the next riser higher. Without a stated direction a
    ramp is drawn level at its high end (the way up is not invented); a low end below
    the ground starts at the ground."""
    x, z, w, d = f["rect"]
    name = "SITE|%s|%s" % (f["kind"], f["id"])
    high = f["to_m"] if f.get("to_m") is not None else 0.0
    low = f["from_m"] if f.get("from_m") is not None else ground
    low, high = max(low, ground), max(high, ground)
    direction = f.get("direction")
    source = {"kind": f["kind"], "id": f["source_id"], "name": f["name"], "from_m": f.get("from_m"),
              "to_m": f.get("to_m"), "direction": direction}
    if high - ground < 0.02:
        high = ground + 0.02            # a ramp or steps on the ground still shows
    if f["kind"] == "ramp" or direction is None or not f.get("risers"):
        source["slope"] = f.get("slope") if f["kind"] == "ramp" else None
        if direction is None or high - low < 1e-6:
            _site_box(bld, x + w / 2.0, (ground + high) / 2.0, z + d / 2.0, w, high - ground, d,
                      SITE_ACCESS_MAT, name + "|0", source)
            return
        index = bld.add_wedge([x, z, w, d], ground, low, high, direction, SITE_ACCESS_MAT, name + "|0")
        sources = getattr(bld, "_site_sources", None)
        if index is not None and isinstance(sources, dict):
            sources[index] = source
        return
    n = f["risers"]
    source["risers"] = n
    along_z = direction in ("N", "S")
    length = d if along_z else w
    step = length / n
    for k in range(n):
        top = low + (high - low) * (k + 1) / n
        # Block k covers the k-th tread from the low end, up to its riser's top.
        start = k * step if direction in ("S", "E") else length - (k + 1) * step
        if along_z:
            cx, cz, ex, ez = x + w / 2.0, z + start + step / 2.0, w, step
        else:
            cx, cz, ex, ez = x + start + step / 2.0, z + d / 2.0, step, d
        _site_box(bld, cx, (ground + top) / 2.0, cz, ex, top - ground, ez, SITE_ACCESS_MAT,
                  "%s|%d" % (name, k), source)


# ---------------------------------------------------------------------------
# بناء دور كامل (لوح أرضية + غرف)
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# What the approved drawings show beyond each room's own walls (QA E-4 follow-up)
# ---------------------------------------------------------------------------
# Live QA 2026-11-29/30: on an AI-designer warehouse the approved sheets and IFC
# drew the building envelope around its wall-less rooms, the cold store and
# staging on their +1.20 dock level and a stair in each stair room, while the
# approved 3D showed none of them. The 3D now builds the same things from the
# same definitions: the envelope wall pieces and the stair rooms' U stairs of
# acs_plan_drafting.level_drafting (the boxes and slab openings of
# acs_plan_ifc_elements), and each room's finished floor from
# acs_geometry_contract.room_floor_offset. A building whose rooms all state
# their walls, with no split level and no stair room, compiles as before.
LINE_TOL = 0.0025                 # acs_plan_drafting.TOL: one wall line
PLAN_PARITY_SCHEMA = "acs.compiler-plan-parity/1"
PARITY_NOTES_AR = {
    "envelope": "محيط المبنى جدار كما في المخططات؛ الفراغات المفتوحة بلا جدران داخلية",
    "raised": "أرضية كل فراغ على منسوبه المذكور في النموذج (مثل منسوب رصيف التحميل)",
    "stair_defaults": "الدرج مبني داخل غرفته كما في المخططات، وما لم يذكره النموذج من قيمه من قيم الرسم القياسية",
    "not_built": "بعض ما في المخططات لم يُبنَ في المجسّم، وسببه مذكور في بيانات النموذج",
}


def _drawn_beyond_rooms(room, industrial):
    """True when the drawings may show more for this room than its own walls:
    an envelope around a wall-less room, a split level, or a stair room."""
    from acs_geometry_contract import SPLIT_LEVEL_KEY, open_air, stair_room, wall_edges
    if stair_room(room) or SPLIT_LEVEL_KEY in room:
        return True
    try:
        return not isinstance(room.get("walls"), list) and not wall_edges(room, industrial) and not open_air(room)
    except ValueError:
        return False


def level_plan_parity(data, level, industrial):
    """The level's envelope wall pieces, stair-room stairs and the slab openings
    they need, as the approved drawings derive them; None when nothing applies.

    A level the drawing layer cannot derive is built as before and disclosed.
    """
    floor = (data.get("floors") or {}).get(level.get("template"))
    rooms = [r for r in ((floor or {}).get("rooms") or []) if isinstance(r, dict)]
    if not rooms or not any(_drawn_beyond_rooms(r, industrial) for r in rooms):
        return None
    import acs_plan_drafting as DR
    import acs_plan_ifc_elements as IFCE
    try:
        draft = DR.level_drafting(data, level["index"], [], [])
    except (ValueError, KeyError, TypeError, IndexError):
        return {"envelope": [], "stairs": [], "voids": [],
                "not_built": [{"room_id": None, "reason": "PLAN_DRAWING_NOT_DERIVABLE"}]}
    stairs = [s for s in draft["stairs"] if s.get("basis") == "STAIR_ROOM"]
    voids = [[x0, z0, x1 - x0, z1 - z0] for x0, z0, x1, z1 in
             (IFCE.stair_void(s["frame"]) for s in IFCE.opening_stairs(rooms, stairs, industrial))]
    not_built = [{"room_id": row.get("room_id"), "reason": row["reason"]} for row in draft["skipped"]
                 if str(row.get("reason", "")).startswith("STAIR_ROOM")]
    not_built += [{"room_id": s["room_id"], "reason": "STAIR_ROOM_CONNECTS_NO_FLOOR"}
                  for s in stairs if s["role"] == "none"]
    return {"envelope": [p for p in draft["elements"]["wall_pieces"] if p["basis"] == "ENVELOPE_OF_OPEN_PLAN"],
            "upper": draft["elements"]["upper_walls"],
            "stairs": stairs, "voids": voids, "not_built": not_built}


def _room_offsets(rooms, base_y, defaults):
    """Each room's finished floor above its level (split levels; 0.0 otherwise)."""
    from acs_geometry_contract import room_floor_offset
    fh = defaults.get("floor_height")
    return [room_floor_offset(room, base_y, fh)[0] if isinstance(room, dict) else 0.0 for room in rooms]


def _overlaps(opening, others):
    """True when one of others already cuts this opening: they overlap along the
    wall and in height. One above another (review 90) is two openings."""
    return any(abs(opening[0] - o[0]) < (opening[1] + o[1]) / 2.0 - LINE_TOL
               and min(opening[3], o[3]) - max(opening[2], o[2]) > LINE_TOL for o in others)


def _line_openings(rooms, offsets):
    """Every opening of the level by wall line: {axis: [(fixed, room index, u
    centre, width, bottom, top)]} sorted by line, heights above the level."""
    out = {'x': [], 'z': []}
    for k, (room, off) in enumerate(zip(rooms, offsets)):
        for e, lst in room_openings(room).items():
            axis, fixed, _, _ = edge_geom(e, room["rect"])
            for uc, w, bottom, top in lst:
                out[axis].append((fixed, k, uc, w, off + bottom, off + top))
    for rows in out.values():
        rows.sort(key=lambda row: row[0])
    return out


def _openings_on(line, axis, fixed, u0, u1, base, H, skip=None, inside=True):
    """Openings on a wall line within [u0, u1], as (u, width, bottom, top) above
    ``base``; an opening wholly below or above the wall is left out."""
    rows = line[axis]
    start = bisect.bisect_left(rows, fixed - LINE_TOL, key=lambda row: row[0])
    found = []
    for f, k, uc, w, bottom, top in rows[start:]:
        if f > fixed + LINE_TOL:
            break
        if k == skip:
            continue
        if inside and not (u0 + LINE_TOL < uc < u1 - LINE_TOL):
            continue
        if not inside and not (uc - w / 2.0 < u1 - LINE_TOL and uc + w / 2.0 > u0 + LINE_TOL):
            continue
        rel = (uc, w, max(0.0, bottom - base), top - base)
        if rel[3] <= LINE_TOL or rel[2] >= H - LINE_TOL or _overlaps(rel, found):
            continue
        found.append(rel)
    return found


def _wall_height(room, defaults):
    """How high the room's walls stand: up to the slab over them (acs_storey_geometry)."""
    H = (defaults.get("wall_heights") or {}).get(id(room), room.get("wall_h", defaults["wall_h"]))
    mode = room.get("walls")
    return WALL_MODE_HEIGHTS.get(mode, H) if isinstance(mode, str) else H


def _neighbour_openings(rooms, offsets, line, defaults):
    """{id(room): {edge: openings}}: doors, windows and docks another room lists
    on this room's wall line (and this room does not), so its wall opens there."""
    from acs_geometry_contract import wall_edges
    out = {}
    for k, (room, off) in enumerate(zip(rooms, offsets)):
        try:
            edges = wall_edges(room, bool(defaults.get("industrial")))
        except ValueError:
            continue  # build_room refuses malformed wall edges itself
        if not edges:
            continue
        own = room_openings(room)
        H = _wall_height(room, defaults)
        for e in edges:
            axis, fixed, u0, u1 = edge_geom(e, room["rect"])
            extra = [o for o in _openings_on(line, axis, fixed, u0, u1, off, H, skip=k)
                     if not _overlaps(o, own[e])]
            if extra:
                out.setdefault(id(room), {})[e] = extra
    return out


def _glass_give_way(rooms, offsets, defaults):
    """{id(glass room): {edge: [(u centre, width, bottom, top)]}}: where another
    room's opaque wall stands on a glass room's wall line, up to that wall's top.
    The sheets draw that stretch as the opaque wall (a glazed wall gives way to a
    cut or low one, acs_plan_drafting), so the glass is not built there; the other
    room builds its wall. {} when no room is glass."""
    from acs_geometry_contract import wall_edges
    glass = [k for k, room in enumerate(rooms) if isinstance(room, dict) and room.get("walls") == "glass"]
    if not glass:
        return {}
    opaque = []                                   # (axis, fixed, u0, u1, bottom, top) above the level
    for k, (room, off) in enumerate(zip(rooms, offsets)):
        if k in glass or not isinstance(room, dict):
            continue
        try:
            edges = wall_edges(room, bool(defaults.get("industrial")))
            spans = parapet_spans(room)
        except ValueError:
            continue
        H = _wall_height(room, defaults)
        for e in edges:
            axis, fixed, u0, u1 = edge_geom(e, room["rect"])
            opaque.append((axis, fixed, u0, u1, off, off + H))
        for e, s0, s1 in spans:
            axis, fixed, u0, _ = edge_geom(e, room["rect"])
            opaque.append((axis, fixed, u0 + s0, u0 + s1, off, off + H))
    out = {}
    for k in glass:
        room, off = rooms[k], offsets[k]
        for e in ('N', 'S', 'E', 'W'):
            axis, fixed, u0, u1 = edge_geom(e, room["rect"])
            cuts = []
            for a, f, v0, v1, bottom, top in opaque:
                lo, hi = max(u0, v0), min(u1, v1)
                if a == axis and abs(f - fixed) <= LINE_TOL and hi - lo > LINE_TOL and top - off > LINE_TOL:
                    cuts.append(((lo + hi) / 2.0, hi - lo, max(0.0, bottom - off), top - off))
            if cuts:
                out.setdefault(id(room), {})[e] = cuts
    return out


def _wall_finish(bld, start, defaults):
    hints = getattr(bld, '_presentation_wall_finishes', None)
    if hints is not None:
        for index in range(start, len(bld.parts)):
            hints[index] = 'industrial_cladding' if defaults.get("industrial") else 'plaster'


def _build_envelope(bld, pieces, line, base_y, defaults, fkey):
    """The envelope wall pieces the drawings draw around wall-less rooms."""
    t = defaults["wall_t"]
    for k, p in enumerate(pieces):
        H = p["top"] - p["base"]
        if H <= 0 or p["u1"] - p["u0"] <= LINE_TOL:
            continue
        start = len(bld.parts)
        wall_with_openings(bld, p["axis"], p["fixed"], p["u0"], p["u1"], base_y + p["base"], H, t,
                           _openings_on(line, p["axis"], p["fixed"], p["u0"], p["u1"], p["base"], H, inside=False),
                           "WALL", fkey, p.get("room") or "envelope", "env%s%d" % (p.get("edge") or "", k), "wall")
        _wall_finish(bld, start, defaults)


def _build_stair_rooms(bld, stairs, rooms, offsets, base_y, fkey, level_index):
    """Each stair room's U stair on the floor it rises from (the IFC's boxes)."""
    import acs_plan_ifc_elements as IFCE
    by_id = {room.get("id"): off for room, off in zip(rooms, offsets)}
    built = []
    for s in stairs:
        if s["role"] not in ("up", "both"):
            continue
        boxes = IFCE.room_stair_boxes(s, by_id.get(s["room_id"], 0.0))
        t1 = s["frame"]["t1"]
        for j, b in enumerate(boxes):
            part = ("flight_a_%02d" % (j + 1) if j < t1 else "half_landing" if j == t1
                    else "flight_b_%02d" % (j - t1))
            index = bld.add_box(b["cx"], base_y + b["y0"] + b["h"] / 2.0, b["cz"], b["sx"], b["h"], b["sz"],
                                "concrete_m", "OBJ|%s|%s|stair_room|%s" % (fkey, s["room_id"], part))
            sources = getattr(bld, '_stair_room_sources', None)
            if index is not None and sources is not None:
                sources[index] = {
                    "room_id": s["room_id"], "core_id": s.get("core_id"), "component_id": part,
                    "source_level_index": level_index, "target_level_index": s["connects"].get("above")}
        built.append(s)
    return built


def _report_parity(bld, level_index, floor_def, base_y, defaults, parity):
    """What this level built beyond each room's own walls, for the glTF's scene
    extras (acs_plan_parity): stated values, drafting defaults and what was not built."""
    rooms = [r for r in (floor_def.get("rooms") or []) if isinstance(r, dict)]
    report = bld.plan_parity
    for room, off in zip(rooms, _room_offsets(rooms, base_y, defaults)):
        if off:
            report["raised_floors"].append({"level_index": level_index, "room_id": room.get("id"),
                                            "floor_level_m": round(base_y + off, 6), "offset_m": round(off, 6)})
    if not parity:
        return
    pieces = parity.get("envelope") or []
    if pieces:
        report["envelope_walls"].append({
            "level_index": level_index, "pieces": len(pieces),
            "length_m": round(sum(p["u1"] - p["u0"] for p in pieces), 6), "basis": "ENVELOPE_OF_OPEN_PLAN"})
    for s in parity.get("stairs") or []:
        if s["role"] not in ("up", "both"):
            continue
        report["stair_rooms"].append({
            "level_index": level_index, "room_id": s["room_id"], "core_id": s.get("core_id"),
            "target_level_index": s["connects"].get("above"), "risers": s["risers_total"],
            "riser_m": s["riser_m"], "tread_m": s["tread_m"], "flight_width_m": s["flight_width_m"],
            "rise_m": s["rise_m"], "stated": s["stated"], "drafting_defaults": s["drafting_defaults"],
            "fitted": s["fitted"]})
    for row in parity.get("not_built") or []:
        report["not_built"].append(dict(row, level_index=level_index))


def _shape_plates(rooms, plated, offsets, g):
    """(holes, [(points, room index)]) the level plate takes from its rooms' bays
    and chamfers (acs_room_shape.plate_pieces, edge ``g`` outside the centrelines):
    a bay's floor added, a chamfer's cut-off corner out of the plate unless it is
    solid. A sunken room is not in the plate; a raised one stands on it."""
    holes, polygons = [], []
    inside = [r for r in rooms if isinstance(r, dict) and not open_air(r)]
    for k, (room, off) in enumerate(zip(rooms, offsets)):
        if off < 0 or not RS.has_shape(room) or not any(room is r for r in plated):
            continue
        pieces = RS.plate_pieces(room, g, _shape_cut(room, inside))
        holes += pieces["holes"]
        polygons += [(p["points"], k) for p in pieces["bays"] + pieces["corners"]]
    return holes, polygons


def _bay_caps(below, rooms, g):
    """The bays of the storey below whose room this level covers just behind the
    mouth while no room of this level covers the bay: each gets this level's plate
    over it, so a bay is roofed as its room is ([points])."""
    caps = []
    for room in below:
        if not RS.has_shape(room):
            continue
        for bay in RS.plate_pieces(room, g)["bays"]:
            if any(RS.covers(r, *bay["inside"]) for r in rooms) and \
                    not any(RS.covers(r, *bay["outside"]) for r in rooms):
                caps.append(bay["points"])
    return caps


def build_level(bld, level, floor_def, base_y, defaults, fkey, holes=None, ceiling_holes=None, parity=None,
                below=None):
    """PHASE10_FOOTPRINT_PLATE (KI-3 / F-07) — كان لوح الدور يمتدّ على الموقع كلّه:

        bld.add_box(site["w"]/2.0, base_y - 0.075, site["d"]/2.0,
                    site["w"], 0.15, site["d"], "floor", "FLOOR|%s|slab|0")

    فوق مبنًى أصغر من قطعة الأرض تبدو ألواح الأدوار صفائح طائرة. صار الامتداد
    اتحاد بصمات غرف الدور نفسه عبر عقد الامتداد الوحيد acs_pbr.plate_rect
    (توأمه في المتصفّح pqPlateRect)، والموقع بديلٌ أخير معلَن حين لا يصرّح الدور
    بغرفة، وفراغات النوى تُقصّ من اللوح بشرائح محاذية للمحاور تماماً كما في
    الصفحة. التغيير عرضيّ بحت: لا مستطيل غرفة ولا مساحة ولا كمية تتغيّر به.
    """
    site = defaults["site"]
    rooms = floor_def.get("rooms", []) or []
    parity = parity or {}
    # What the plate lies under and where it is open: acs_storey_geometry's, as in the IFC,
    # the designer's drawings and the page's draft. A stair room's flights open the plate of
    # the floor they arrive at.
    model = defaults.get("model") or {**defaults, "levels": [level], "floors": {level.get("template"): floor_def}}
    rects, holes = SG.plate(model, level, list(holes or []) + list(parity.get("voids") or []))
    holes = [list(h) for h in holes]
    # Split levels: each room's finished floor above the level (+1.05 for a
    # dock-level cold store on a +0.15 ground floor). A sunken room opens the plate.
    offsets = _room_offsets(rooms, base_y, defaults)
    plate_holes = holes + [list(r["rect"]) for r, off in zip(rooms, offsets) if off < 0]
    site_rect = [0.0, 0.0, float(site.get("w") or 0.0),
                 float(site.get("d") or 0.0)]
    pp = PBR.plate_rect([list(r) for _, r in rects], site_rect)
    pr = pp["rect"] if (pp.get("valid") and pp.get("rect")) else site_rect
    # Bays and chamfers: the plate follows the rooms' outlines (none: no change).
    g = SG.plate_outset(model)
    plated = [r for r, _ in SG.plated(model, level)]
    shape_holes, shape_plates = _shape_plates(rooms, plated, offsets, g)
    caps = _bay_caps([r for r in below or [] if isinstance(r, dict)], plated, g) if below else []
    strips = [s for rect in (pp.get("rectangles") or [pr])
              for s in PBR.slab_strips(*rect, plate_holes + shape_holes)]
    slab_t = SG.slab_thickness(model)[0]
    for k, s in enumerate(strips):
        bld.add_box(s[0] + s[2] / 2.0, base_y - slab_t / 2.0, s[1] + s[3] / 2.0,
                    s[2], slab_t, s[3], "floor", "FLOOR|%s|slab|%d" % (fkey, k))
    for k, points in enumerate([p for p, _ in shape_plates] + caps):
        bld.add_prism(points, base_y - slab_t, base_y, "floor", "FLOOR|%s|slab|shape_%d" % (fkey, k))
    # The plinth: a ground floor at +0.00 over natural ground the site states lower
    # (the clinic's −0.45) stands on a solid base down to that ground, which its
    # ramp and steps climb (launch test C-2). None where the ground is not stated.
    plinth = defaults.get("site_ground")
    if (plinth is not None and abs(base_y) < 1e-9 and level.get("kind") != "roof"
            and plinth < base_y - slab_t - 1e-6):
        height = base_y - slab_t - plinth
        for k, s in enumerate(strips):
            bld.add_box(s[0] + s[2] / 2.0, plinth + height / 2.0, s[1] + s[3] / 2.0,
                        s[2], height, s[3], "floor", "FLOOR|%s|slab|plinth_%d" % (fkey, k))
        for k, (points, _) in enumerate(shape_plates):
            bld.add_prism(points, plinth, base_y - slab_t, "floor", "FLOOR|%s|slab|plinth_shape_%d" % (fkey, k))
    for room, off in zip(rooms, offsets):
        if not off:
            continue
        # A raised floor is solid down to the level plate; its sides are the
        # step at its edge. A sunken floor is a plate at its own level.
        top, depth, kind = (off, off, "raised") if off > 0 else (off, slab_t, "sunken")
        own = (RS.plate_pieces(room, 0.0, _shape_cut(room, [r for r in rooms if isinstance(r, dict) and not open_air(r)]))
               if RS.has_shape(room) else {"holes": [], "bays": [], "corners": []})
        for k, s in enumerate(PBR.slab_strips(*room["rect"], holes + own["holes"])):
            bld.add_box(s[0] + s[2] / 2.0, base_y + top - depth / 2.0, s[1] + s[3] / 2.0,
                        s[2], depth, s[3], "floor", "FLOOR|%s|%s|%s_%d" % (fkey, room.get("id", "room"), kind, k))
        for k, piece in enumerate(own["bays"] + own["corners"]):
            bld.add_prism(piece["points"], base_y + top - depth, base_y + top, "floor",
                          "FLOOR|%s|%s|%s_shape_%d" % (fkey, room.get("id", "room"), kind, k))
    line = _line_openings(rooms, offsets)
    defaults = {**defaults, 'wall_heights': SG.wall_heights(model, level)}
    room_defaults = {**defaults, 'holes': holes, 'ceiling_holes': ceiling_holes,
                     'declared_door_pairs': (_declared_door_pairs(rooms, fkey)
                                             if defaults.get('apartment_pair_schema') else {}),
                     'neighbour_openings': _neighbour_openings(rooms, offsets, line, defaults),
                     'glass_give_way': _glass_give_way(rooms, offsets, defaults),
                     'shape_others': [r for r in rooms if isinstance(r, dict) and not open_air(r)],
                     'door_swings': SG.swing_of(SG.door_swings([r for r in rooms if isinstance(r, dict)],
                                                               defaults.get('industrial'), float(defaults['wall_t']),
                                                               level.get('index')))}
    for room, off in zip(rooms, offsets):
        build_room(bld, room, fkey, base_y + off, room_defaults)
    if parity.get("envelope") or parity.get("upper"):
        _build_envelope(bld, parity["envelope"] + (parity.get("upper") or []), line, base_y, defaults, fkey)
    if parity.get("stairs"):
        _build_stair_rooms(bld, parity["stairs"], rooms, offsets, base_y, fkey, level.get("index"))


# تقرير تغطية العناصر لآخر عملية تجميع (يقرأه المُختبِر) — دلالات:
# requested/generated + generic_box (مُثِّل كصندوق عام) + excluded/added (من meta).
OBJECT_REPORT = {}

def compile_building(data, out_path, gltf_layout=None):
    global _OBJ_ACC, OBJECT_REPORT
    from acs_residential_access import one_doorway
    from acs_stairs import has_stair_forms, stair_connections
    data = one_doorway(data)            # a door stated by both its rooms is one door, one leaf
    if has_stair_forms(data):
        stair_connections(data)  # Fail closed before rendering declared stair forms.
    _OBJ_ACC = {"requested": 0, "generated": 0, "generic_box": [], "unsupported": [], "by_kind": {}}
    bld = Builder()
    meta = data.get("meta") or {}
    _bt = str(meta.get("type", "residential")).lower()
    apartment = meta.get("acs_apartment")
    defaults = {
        "site": data.get("site", {"w": 30.0, "d": 25.0}),
        "wall_h": data.get("wall_h", 3.0),
        "wall_t": data.get("wall_t", 0.15),
        "industrial": _bt in ("warehouse", "industrial", "factory", "logistics"),
        "apartment_pair_schema": isinstance(apartment, dict) and apartment.get("schema") == "acs.local-apartment/1",
        "model": data,
    }
    floors = data.get("floors", {})
    fh = data.get("floor_height", defaults["wall_h"] + 0.2)
    defaults["floor_height"] = fh      # a split-level floor stands within one storey
    # The natural ground the site states, when it lies below the default ground
    # top: the ground floor then stands on a plinth (build_level).
    if isinstance(defaults["site"], dict) and SITE.ground_level(defaults["site"]) is not None \
            and site_ground_top(defaults["site"]) < SITE_GROUND_TOP:
        defaults["site_ground"] = site_ground_top(defaults["site"])
    # فراغات النوى من المصرِّف المعماري — نفس مصدر الحقيقة الذي تقرأه الصفحة
    try:
        import acs_arch
        _arch = acs_arch.compile_architecture(data, "bld_0", None, 0)
    except Exception as exc:
        if isinstance(exc, ValueError) and str(exc).startswith('STAIR_'):
            raise
        raise ValueError("ARCHITECTURE_COMPILE_FAILED") from exc
    # مستوى الموقع العرضي أولاً، ثم ألواح الأدوار ببصمة غرف كل دور فوقه
    build_site_plane(bld, defaults, ground_openings(data, _arch, defaults["industrial"]))
    # ثم ما في الموقع خارج المبنى (مسابح وحدائق وأسطح وممرات)، إن وُجد
    build_site_features(bld, defaults)
    # The storey directly below each level (by elevation; a lower roof is no storey): its
    # bays take this level's plate over them where it covers their rooms (_bay_caps).
    below_of = {}
    if any(RS.has_shape(r) for f in floors.values() if isinstance(f, dict)
           for r in (f.get("rooms") or []) if isinstance(r, dict)):
        low = None
        for _, k in sorted((level_elevation(l, fh), k) for k, l in enumerate(data.get("levels", []))):
            if low is not None:
                below_of[k] = list({id(r): r for r, _ in SG.plated(data, low)}.values())
            if data["levels"][k].get("kind") != "roof":
                low = data["levels"][k]
    for li, lvl in enumerate(data.get("levels", [])):
        idx = lvl["index"]
        tmpl = lvl["template"]
        fdef = floors.get(tmpl, {})
        base_y = level_elevation(lvl, fh)
        ceiling = SG.reserve_ceiling(data, lvl)
        bld.level_metadata.append({"index": idx, "kind": lvl.get("kind"),
                                   "template": tmpl, "elevation_m": base_y,
                                   **({} if ceiling is None else {"clear_height_m": ceiling})})
        bld._object_context = {"template": tmpl, "level_index": idx}
        fkey = "F%d" % idx
        holes = [v["rect"] for v in ((_arch or {}).get("voids") or [])
                 if v.get("level_index") == idx] if _arch else []
        ceiling_holes = [c['opening'] for c in _arch.get('stair_connections',[]) if c['source_level_index']==idx]
        parity = level_plan_parity(data, lvl, defaults["industrial"])
        build_level(bld, lvl, fdef, base_y, defaults, fkey, holes, ceiling_holes, parity, below_of.get(li))
        _report_parity(bld, idx, fdef, base_y, defaults, parity)
    n, size = bld.export_gltf(out_path, layout=gltf_layout)
    # دلالات التغطية: مرِّر excluded/added من meta كما هي (لا تُدمَج مع requested)
    meta = data.get("meta") or {}
    OBJECT_REPORT = {
        "requested": _OBJ_ACC["requested"],
        "generated": _OBJ_ACC["generated"],
        "generic_box": _OBJ_ACC["generic_box"],   # مُثِّل كصندوق عام (غير مُسقَط)
        "unsupported": _OBJ_ACC["unsupported"],    # لا شيء يُسقَط → عادةً فارغة
        "by_kind": _OBJ_ACC["by_kind"],
        "excluded": meta.get("excluded") or [],
        "auto_added": meta.get("added") or [],
    }
    if _OBJ_ACC["requested"]:
        print("[ACS] objects: requested=%d generated=%d generic_box=%d unsupported=%d"
              % (OBJECT_REPORT["requested"], OBJECT_REPORT["generated"],
                 len(OBJECT_REPORT["generic_box"]), len(OBJECT_REPORT["unsupported"])))
    return n, size


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else "acs_building_example.json"
    out = sys.argv[2] if len(sys.argv) > 2 else "ACS-building.gltf"
    with open(src, "r", encoding="utf-8") as f:
        data = json.load(f)
    n, size = compile_building(data, out)
    print("[ACS] compiled %d nodes, buffer %.1f KB -> %s" % (n, size/1024.0, out))


if __name__ == "__main__":
    main()
