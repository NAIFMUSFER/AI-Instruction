# -*- coding: utf-8 -*-
# =============================================================================
# acs_arch.py — مصرِّف الهندسة المعمارية: من نموذج دلالي إلى عناصر معمارية.
#
# ينتج عناصر عامّة: جدار · باب · نافذة · فتحة · بلاطة · فراغ في البلاطة · سقف
# داخلي · سطح · درج · بئر مصعد · نواة · غلاف. النوع نفسه لكل أنواع المباني:
# جدار الفندق وجدار الفيلا من النموذج ذاته.
#
# مبادئ صارمة:
#   • لا هندسة إنشائية ولا ميكانيكا ولا حريق ولا مطابقة: كل شيء هنا معماري.
#   • قيمة العرض ليست قيمة هندسية: ما لم يذكره النموذج يبقى null ويُعرض
#     الاحتياط باسم render_fallback_* منفصلاً.
#   • لكل خاصية مصدر معلن (user/imported/ai_inference/system_default/unknown).
#   • الجدار المشترك يُعرَّف مرّة واحدة ويشير إليه الفراغان.
#   • الخارجية لا تُستنتج من صندوق الإحاطة وحده: الفناء الداخلي يبقى unresolved.
#   • لا تحويل شكل غير مدعوم إلى مستطيل بصمت — يُبلَّغ عنه.
#   • المصرِّف حتمي: نفس النموذج ⇒ نفس المعرّفات والنتائج.
# =============================================================================
import json
import math
from acs_geometry_contract import parapet_spans, wall_edges
import acs_room_shape as RS
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(_HERE, "acs_arch.json"), "r", encoding="utf-8") as _f:
    SPEC = json.load(_f)

SCHEMA = SPEC["schema"]
COMPILER_VERSION = SPEC["compiler_version"]
ELEMENT_TYPES = tuple(SPEC["element_types"])
PROVENANCE = tuple(SPEC["provenance_values"])
EXPOSURE = tuple(SPEC["exposure_values"])
EVIDENCE = tuple(SPEC["evidence_status"])
LEVEL_KINDS = tuple(SPEC["level_kinds"])
HOST_STATUS = tuple(SPEC["host_status"])
DEFAULTS = SPEC["defaults"]
ISSUE_CODES = tuple(SPEC["geometry_issue_codes"])

_EPS = 1e-6
_PROBE = 0.05


def _q(v):
    """تقريب موحّد لمفاتيح الهندسة فقط — لا يُستعمل في أي قيمة منشورة."""
    return round(float(v), 6) + 0.0


def _rect(room):
    rc = room.get("rect")
    if not rc or len(rc) < 4:
        return None
    return [float(v) for v in rc[:4]]


def _shape_supported(room):
    return not (room.get("polygon") or room.get("shape") or room.get("vertices"))


def _has_features(room):
    """Bays or chamfers (acs_room_shape.has_shape): supported. Since room shapes
    stage 3 the 3D, the drawings and the IFC draw them truly, and the space here is
    its outline (``outline``, ``boundary_basis`` "outline", the outline's area); only
    this layer's walls stay on the rectangle's edges, and it says so
    (SPACE_SHAPE_WALLS_ON_RECTANGLE)."""
    return any(room.get(key) is not None and room.get(key) != [] for key in ("bays", "chamfers"))


def _outline_of(room):
    """The space's outline [[x, z], ...] (counterclockwise, arcs as chords) and its
    area, from acs_room_shape.footprint; None when no bay or chamfer can be read
    (the outline would be the rectangle's four corners)."""
    loop = RS.footprint(room)
    if not loop or len(loop) <= 4:
        return None
    area = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(loop, loop[1:] + loop[:1]))) / 2.0
    return [[_q(x), _q(z)] for x, z in loop], area


def _space_id(bid, tmpl, room, i):
    return room.get("space_id") or "%s.%s.%s" % (bid, tmpl, room.get("id") or ("sp_%d" % i))


def _edge_segment(edge, rc):
    """حافة مستطيل كمقطع محلي: (محور، ثابت، بداية، نهاية، اتجاه الفراغ)."""
    x, z, w, d = rc
    e = str(edge or "N").upper()[:1]
    if e == "N":
        return ("x", z, x, x + w, +1)         # الفراغ إلى z الأكبر
    if e == "S":
        return ("x", z + d, x, x + w, -1)
    if e == "W":
        return ("z", x, z, z + d, +1)         # الفراغ إلى x الأكبر
    return ("z", x + w, z, z + d, -1)


def _open_u(edge, rc, off):
    x, z = rc[0], rc[1]
    e = str(edge or "N").upper()[:1]
    return (x + float(off)) if e in ("N", "S") else (z + float(off))


def _val(stated, default, source_hint=None):
    """قيمة دلالية + احتياط عرض + مصدر. الاحتياط لا يصير حقيقة هندسية أبداً."""
    if stated is None:
        return {"value": None, "render_fallback": default, "source": "unknown"}
    return {"value": float(stated), "render_fallback": default,
            "source": source_hint or "imported"}


def _levels(building, bid):
    out = []
    fh = building.get("floor_height")
    for l in (building.get("levels") or []):
        idx = int(l.get("index", 0))
        tmpl = l.get("template")
        kind = l.get("kind")
        if not kind:
            t = str(tmpl or "").lower()
            kind = "roof" if "roof" in t or "سطح" in str(l.get("name") or "") else (
                "technical" if ("tech" in t or "mech" in t) else "occupied")
        elev = l.get("elevation")
        elev_src = "imported" if elev is not None else ("system_default" if fh is not None else "unknown")
        if elev is None and fh is not None:
            elev = idx * float(fh)
        out.append({"id": l.get("id") or ("%s.flr_%d" % (bid, idx)), "index": idx,
                    "template": tmpl, "name": l.get("name"), "kind": kind,
                    "elevation_m": float(elev) if elev is not None else None,
                    "elevation_source": elev_src,
                    "auto_added": l.get("auto") is True})
    out.sort(key=lambda l: (l["index"], str(l["id"])))
    return out


def _rooms_of(building, tmpl, bid):
    rooms = []
    for i, r in enumerate(((building.get("floors") or {}).get(tmpl) or {}).get("rooms") or []):
        rooms.append((_space_id(bid, tmpl, r, i), r, i))
    return rooms


# ------------------------------------------------------------- الجدران --
def _wall_segments(rooms, wall_h_default, thickness, industrial=False):
    """يبني مقاطع جدران أوّلية: كل حدّ مشترك يُقسَّم عند كل نقطة انكسار،
    فيُعرَّف الجدار المشترك مرّة واحدة ويشير إليه الفراغان."""
    groups = {}
    for sid, room, _ in rooms:
        rc = _rect(room)
        if rc is None or not _shape_supported(room):
            continue
        h = room.get("wall_h")
        spans = [(e, None, None) for e in wall_edges(room, industrial)] + list(parapet_spans(room))
        for e, s0, s1 in spans:
            axis, fixed, u0, u1, side = _edge_segment(e, rc)
            if s0 is not None:
                u0, u1 = u0 + s0, u0 + s1
            key = (axis, _q(fixed))
            groups.setdefault(key, []).append(
                {"u0": _q(u0), "u1": _q(u1), "space": sid, "edge": e, "side": side,
                 "height": h, "rect": rc})
    walls = []
    for (axis, fixed), items in groups.items():
        cuts = sorted({v for it in items for v in (it["u0"], it["u1"])})
        for a, b in zip(cuts, cuts[1:]):
            if b - a <= _EPS:
                continue
            owners = [it for it in items if it["u0"] <= a + _EPS and it["u1"] >= b - _EPS]
            if not owners:
                continue
            heights = [o["height"] for o in owners if o["height"] is not None]
            walls.append({"axis": axis, "fixed": fixed, "u0": a, "u1": b,
                          "spaces": sorted({o["space"] for o in owners}),
                          "sides": {o["space"]: o["side"] for o in owners},
                          "edges": {o["space"]: o["edge"] for o in owners},
                          "height_stated": max(heights) if heights else None})
    # ترتيب حتمي حسب هندسة الجدار نفسه، لا حسب ترتيب الغرف
    walls.sort(key=lambda w: (w["axis"], w["fixed"], w["u0"], w["u1"]))
    return walls


def _point_in_rects(px, pz, rects):
    for rc in rects:
        if rc[0] - _EPS <= px <= rc[0] + rc[2] + _EPS and rc[1] - _EPS <= pz <= rc[1] + rc[3] + _EPS:
            return True
    return False


def _classify_exposure(wall, rects, unsupported, bbox):
    """داخلي إن حدّه فراغان. وإلا نفحص الجانب الآخر:
    داخل فراغ آخر ⇒ داخلي · بجوار فراغ شكله غير مدعوم ⇒ unresolved (لا نعامل
    مستطيله المعلن كأنه حدوده) · خارج المسطح كلّه ⇒ خارجي (استنتاج) ·
    داخل صندوق الإحاطة لكن خارج كل الفراغات ⇒ unresolved (قد يكون فناءً)."""
    if len(wall["spaces"]) > 1:
        return "interior", "confirmed", "bounded_by_two_spaces"
    sid = wall["spaces"][0]
    side = wall["sides"][sid]
    mid = (wall["u0"] + wall["u1"]) / 2.0
    if wall["axis"] == "x":
        px, pz = mid, wall["fixed"] - side * _PROBE
    else:
        px, pz = wall["fixed"] - side * _PROBE, mid
    if _point_in_rects(px, pz, rects):
        return "interior", "inferred", "opposite_side_inside_another_space"
    if _point_in_rects(px, pz, unsupported):
        # الجانب الآخر يقع في المستطيل المعلن لفراغ شكله غير مدعوم: لا نجزم
        return "unresolved", "unresolved", "opposite_side_near_a_space_with_unsupported_outline"
    if bbox and (bbox[0] - _EPS <= px <= bbox[2] + _EPS
                 and bbox[1] - _EPS <= pz <= bbox[3] + _EPS):
        # داخل مسطح الدور لكن خارج كل الفراغات: قد يكون فناءً أو بهواً — لا نجزم
        return "unresolved", "unresolved", "opposite_side_is_void_inside_the_footprint"
    return "exterior", "inferred", "opposite_side_outside_the_level_footprint"


def _bbox(rects):
    if not rects:
        return None
    return [min(r[0] for r in rects), min(r[1] for r in rects),
            max(r[0] + r[2] for r in rects), max(r[1] + r[3] for r in rects)]


# ------------------------------------------------------------ الفتحات --
def _openings_of(room, sid, kind):
    out = []
    src = room.get("doors") if kind == "door" else room.get("windows")
    for i, o in enumerate(src or []):
        rc = _rect(room)
        if rc is None:
            continue
        axis, fixed, u0, u1, side = _edge_segment(o.get("edge"), rc)
        uc = _open_u(o.get("edge"), rc, o.get("offset") or 0)
        w = o.get("width")
        default_w = DEFAULTS["door_width_m"] if kind == "door" else DEFAULTS["window_width_m"]
        default_h = DEFAULTS["door_height_m"] if kind == "door" else DEFAULTS["window_height_m"]
        el = {"id": o.get("id") or "%s.%s_%d" % (sid, kind, i), "type": kind.upper(), "space_id": sid,
              "axis": axis, "fixed": fixed, "u_center": uc,
              "edge": str(o.get("edge") or "N").upper()[:1],
              "offset_stated": o.get("offset") is not None,
              "width_m": _val(w, default_w),
              "height_m": _val(o.get("height"), default_h),
              "host_wall_id": None, "host_status": "unresolved", "host_note": None}
        if kind == "door":
            # العرض الحرّ يبقى منفصلاً عن العرض الاسمي — ولا يُشتق منه
            cw = o.get("clear_width_m")
            el["clear_width_m"] = {"value": float(cw) if cw is not None else None,
                                   "render_fallback": None,
                                   "source": "imported" if cw is not None else "unknown"}
            el["hinge_side"] = o.get("hinge_side") or None
            el["swing_direction"] = o.get("swing_direction") or None
            el["swing_angle_deg"] = o.get("swing_angle_deg")
            el["swing_status"] = "specified" if (o.get("hinge_side") or o.get("swing_direction")) \
                else "not_specified"
            el["exit_flag"] = o.get("exit") is True
            el["destination"] = o.get("destination")
        else:
            sill = o.get("sill")
            el["sill_m"] = _val(sill, DEFAULTS["window_sill_m"])
        el["source"] = o.get("source") or "unknown"
        out.append(el)
    return out


def _host(opening, walls):
    w = opening["width_m"]["value"]
    if w is None:
        w = opening["width_m"]["render_fallback"]
    a, b = opening["u_center"] - w / 2.0, opening["u_center"] + w / 2.0
    cands = [x for x in walls if x["axis"] == opening["axis"]
             and abs(x["fixed"] - opening["fixed"]) <= _EPS
             and x["u1"] > a + _EPS and x["u0"] < b - _EPS]
    if not cands:
        return None, "unresolved", "no wall segment hosts this opening"
    host = None
    for c in cands:
        if c["u0"] - _EPS <= opening["u_center"] <= c["u1"] + _EPS:
            host = c
            break
    host = host or cands[0]
    if host["u0"] - _EPS <= a and b <= host["u1"] + _EPS:
        return host, "resolved", None
    if len(cands) > 1:
        return host, "partial", "opening spans %d wall segments" % len(cands)
    return host, "partial", "opening extends beyond the single wall segment that hosts it"


# ------------------------------------------------------- النوى الرأسية --
_STAIR_WORDS = ("stair", "درج", "سلم")
_LIFT_WORDS = ("elevator", "lift", "مصعد")
_LIFT_ROLES = ("elevator", "lift")


def _core_kind(obj):
    k = str(obj.get("kind") or obj.get("name") or "").lower()
    if any(w in k for w in _STAIR_WORDS):
        return "STAIR"
    if any(w in k for w in _LIFT_WORDS):
        return "ELEVATOR_SHAFT"
    return None


def _cores(building, bid, levels):
    """نواة رأسية = عنصر درج/مصعد له موضع مستقر ومستويات يخدمها."""
    by_pos = {}
    for lvl in levels:
        for sid, room, _ in _rooms_of(building, lvl["template"], bid):
            rc = _rect(room)
            if rc is None:
                continue
            for j, obj in enumerate(room.get("objects") or []):
                if obj.get('form') == 'u_return':
                    continue  # Explicit source→target openings are resolved below.
                kind = _core_kind(obj)
                if kind is None:
                    continue
                stated = obj.get("x") is not None and obj.get("z") is not None
                px = rc[0] + float(obj.get("x")) if stated else rc[0] + rc[2] / 2.0
                pz = rc[1] + float(obj.get("z")) if stated else rc[1] + rc[3] / 2.0
                fw, fd = (DEFAULTS["stair_footprint_m"] if kind == "STAIR"
                          else DEFAULTS["elevator_footprint_m"])
                w = obj.get("w")
                d = obj.get("d")
                key = (kind, _q(px), _q(pz))
                entry = by_pos.setdefault(key, {
                    "type": kind, "x": px, "z": pz,
                    "position_source": "imported" if stated else "system_default",
                    "footprint_w_m": _val(w, fw), "footprint_d_m": _val(d, fd),
                    "served_levels": [], "spaces": [], "via": []})
                entry["served_levels"].append(lvl["index"])
                entry["spaces"].append(sid)
                entry["via"].append("%s.%s_%d" % (sid, "stairs" if kind == "STAIR" else "elevator", j))
    cores = []
    for n, key in enumerate(sorted(by_pos)):
        c = by_pos[key]
        c["served_levels"] = sorted(set(c["served_levels"]))
        c["spaces"] = sorted(set(c["spaces"]))
        c["id"] = "%s.core_%d" % (bid, n)
        cores.append(c)
    return cores


def _inside(rc, half):
    """The rectangle inside the walls drawn on a room's lines; the lines themselves when
    the walls would leave nothing."""
    if rc[2] <= 2 * half or rc[3] <= 2 * half:
        return list(rc)
    return [round(rc[0] + half, 6), round(rc[1] + half, 6),
            round(rc[2] - 2 * half, 6), round(rc[3] - 2 * half, 6)]


def _lift_room_voids(building, bid, levels):
    """Final audit 524 (A-1): a lift drawn as a room (role «elevator», no lift object in
    it) is a shaft too. A storey whose lift room stands on the footprint of a lift room on
    the storey directly below gets an opening the shaft's clear size, so no floor plate caps
    the shaft; the roof still covers its top. The plate runs on under the shaft's walls: cut
    to their centre lines, it left a slot in the outside wall between two storeys of a real
    hotel (2026-12-23). A lift object keeps its own core above. The same place is the review's
    (acs_core_align.same_place): a lift it passed as one shaft is opened as one."""
    from acs_core_align import same_place
    half = float(building.get("wall_t") or DEFAULTS["wall_thickness_m"]) / 2.0
    order = sorted(levels, key=lambda l: l["index"])
    rooms = {}
    for lvl in order:
        for sid, room, i in _rooms_of(building, lvl["template"], bid):
            if str(room.get("role") or "").lower() not in _LIFT_ROLES:
                continue
            if any(_core_kind(o) == "ELEVATOR_SHAFT" for o in (room.get("objects") or []) if isinstance(o, dict)):
                continue
            rc = _rect(room)
            if rc is not None and rc[2] > 0 and rc[3] > 0:
                rooms.setdefault(lvl["index"], []).append((sid, rc))
    voids = []
    for lower, lvl in zip(order, order[1:]):
        for sid, rc in rooms.get(lvl["index"], []):
            if not any(same_place(rc, low) for _, low in rooms.get(lower["index"], [])):
                continue
            voids.append({"id": "%s.lift_void_%d" % (lvl["id"], len(voids)), "type": "FLOOR_OPENING",
                          "building_id": bid, "level_id": lvl["id"], "level_index": lvl["index"],
                          "core_id": "%s.lift_shaft" % sid,
                          "core_type": "ELEVATOR_SHAFT", "rect": _inside(rc, half),
                          "footprint_source": "lift_room",
                          "note": "architectural void only — no structural framing implied"})
    return voids


# ------------------------------------------------------------ التصريف --
_COURTYARD_SIZE_SOURCES = ("client_stated", "default_assumption", "partly_default_assumption")


def _declared_courtyards(building):
    """Open-to-sky courtyards declared by the model (``acs.courtyard/1``).

    The clear rectangle is between the courtyard wall faces; the footprint void
    is the same opening measured on the wall axes, as the rooms are. Twin of
    ``_aDeclaredCourtyards`` in public/app/core/disciplines.js.
    """
    meta = (building.get("meta") or {}).get("acs_apartment")
    court = meta.get("courtyard") if isinstance(meta, dict) else None
    if not isinstance(court, dict) or court.get("schema") != "acs.courtyard/1" or court.get("open_to_sky") is not True:
        return []
    rects = []
    for key in ("rect_m", "footprint_void_m"):
        r = court.get(key)
        if (not isinstance(r, (list, tuple)) or len(r) != 4 or
                any(type(v) not in (int, float) or not math.isfinite(v) for v in r) or r[2] <= 0 or r[3] <= 0):
            return []
        rects.append([float(v) for v in r])
    source = court.get("size_source")
    return [{"clear": rects[0], "void": rects[1],
             "size_source": source if source in _COURTYARD_SIZE_SOURCES else "not_recorded"}]


def _overlap_area(a, b):
    ox = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    oz = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return max(0.0, ox) * max(0.0, oz)


def _rect_minus(rect, holes):
    """Axis-aligned pieces of ``rect`` outside ``holes``: north and south bands
    at full width, then the west and east bands beside each hole."""
    pieces = [list(rect)]
    for h in holes:
        kept = []
        for p in pieces:
            x0, z0, x1, z1 = p[0], p[1], p[0] + p[2], p[1] + p[3]
            hx0, hz0 = max(x0, h[0]), max(z0, h[1])
            hx1, hz1 = min(x1, h[0] + h[2]), min(z1, h[1] + h[3])
            if hx1 - hx0 <= _EPS or hz1 - hz0 <= _EPS:
                kept.append(p)
                continue
            for a, b, c, d in ((x0, z0, x1, hz0), (x0, hz1, x1, z1), (x0, hz0, hx0, hz1), (hx1, hz0, x1, hz1)):
                if c - a > _EPS and d - b > _EPS:
                    kept.append([_q(a), _q(b), _q(c - a), _q(d - b)])
        pieces = kept
    return pieces


def compile_architecture(building, building_id="bld_0", position=None, rotation_deg=0.0):
    """يبني نموذج العناصر المعمارية من النموذج الدلالي. حتمي وقابل للتكرار."""
    bid = building_id
    levels = _levels(building, bid)
    wall_t = building.get("wall_t")
    wall_t_src = building.get("wall_t_source") or ("system_default" if wall_t is not None else "unknown")
    thickness = _val(wall_t, DEFAULTS["wall_thickness_m"], wall_t_src)
    wall_h_default = building.get("wall_h")

    out = {"schema": SCHEMA, "compiler_version": COMPILER_VERSION, "building_id": bid,
           "transform": {"position": position or {"x": 0.0, "z": 0.0},
                         "rotation_deg": float(rotation_deg or 0.0),
                         "applied": "local coordinates; world transform is applied on read"},
           "levels": levels, "walls": [], "openings": [], "slabs": [], "voids": [],
           "ceilings": [], "roofs": [], "cores": [], "spaces": [], "envelope": None,
           "approximations": [], "issues": []}

    courtyards, courtyard_voids = _declared_courtyards(building), []
    for lvl in levels:
        rooms = _rooms_of(building, lvl["template"], bid)
        rects, unsupported, all_rects = [], [], []
        for sid, room, i in rooms:
            rc = _rect(room)
            supported = rc is not None and _shape_supported(room)
            # هوية النسخة الفيزيائية = هوية عقدة الملاحة نفسها (space@level):
            # قالب دور واحد على مستويين هو غرفتان حقيقيتان لا غرفة واحدة.
            out["spaces"].append({
                "id": "%s@%s" % (sid, lvl["index"]), "space_id": sid,
                "level_id": lvl["id"], "level_index": lvl["index"],
                "name": room.get("id"), "rect": rc,
                "boundary_basis": "rectangle_edges" if supported else "unsupported_shape",
                "area_m2": (rc[2] * rc[3]) if rc else None,
                "wall_height_m": _val(room.get("wall_h") if room.get("wall_h") is not None
                                      else wall_h_default, DEFAULTS["wall_height_m"],
                                      "imported" if room.get("wall_h") is not None else
                                      ("imported" if wall_h_default is not None else "unknown"))})
            if rc is not None:
                all_rects.append(rc)
                if supported:
                    rects.append(rc)
                else:
                    unsupported.append(rc)
            if not supported and rc is not None:
                out["approximations"].append({"space_id": sid, "reason": "SPACE_SHAPE_UNSUPPORTED",
                                              "detail": "a non-rectangular outline is present; "
                                                        "it was NOT approximated as a rectangle"})
                out["issues"].append({"code": "SPACE_SHAPE_UNSUPPORTED", "subject": sid})
            shaped = _outline_of(room) if supported and _has_features(room) else None
            if shaped:
                out["spaces"][-1].update({"outline": shaped[0], "boundary_basis": "outline", "area_m2": shaped[1]})
                out["approximations"].append({"space_id": sid, "reason": "SPACE_SHAPE_WALLS_ON_RECTANGLE",
                                              "detail": "the space is its outline with its bays and chamfers; "
                                                        "this layer's walls stay on the rectangle's edges "
                                                        "(the 3D, the drawings and the IFC draw the features' walls)"})
            elif supported and _has_features(room):
                out["approximations"].append({"space_id": sid, "reason": "SPACE_SHAPE_APPROXIMATED",
                                              "detail": "the bays and chamfers cannot be read; "
                                                        "the space is its rectangle here"})
        bbox = _bbox(all_rects)

        segs = _wall_segments(rooms, wall_h_default, thickness, str((building.get("meta") or {}).get("type", "")).lower() in ("warehouse", "industrial", "factory", "logistics"))
        lvl_walls = []
        for n, s in enumerate(segs):
            exposure, status, basis = _classify_exposure(s, rects, unsupported, bbox)
            # إعلان الفراغ الخارجي لا يُبطل جداراً يفصل فراغين — الحقيقة الهندسية أقوى
            if len(s["spaces"]) == 1:
                room = next((r for (i2, r, _) in rooms if i2 == s["spaces"][0]), None)
                if room is not None and room.get("exterior") is True:
                    exposure, status, basis = "exterior", "confirmed", "declared_by_model"
            h = s["height_stated"] if s["height_stated"] is not None else wall_h_default
            w = {"id": "%s.wall_%d" % (lvl["id"], n), "type": "WALL", "building_id": bid,
                 "level_id": lvl["id"], "level_index": lvl["index"],
                 "axis": s["axis"], "fixed": s["fixed"], "u0": s["u0"], "u1": s["u1"],
                 "length_m": s["u1"] - s["u0"],
                 "start": ({"x": s["u0"], "z": s["fixed"]} if s["axis"] == "x"
                           else {"x": s["fixed"], "z": s["u0"]}),
                 "end": ({"x": s["u1"], "z": s["fixed"]} if s["axis"] == "x"
                         else {"x": s["fixed"], "z": s["u1"]}),
                 "height_m": _val(h, DEFAULTS["wall_height_m"],
                                  "imported" if h is not None else "unknown"),
                 "thickness_m": dict(thickness),
                 "spaces": s["spaces"], "shared": len(s["spaces"]) > 1,
                 "exposure": exposure, "exposure_status": status, "exposure_basis": basis,
                 "openings": []}
            lvl_walls.append(w)
            out["walls"].append(w)

        for sid, room, i in rooms:
            for kind in ("door", "window"):
                for op in _openings_of(room, sid, kind):
                    op["building_id"] = bid
                    op["level_id"] = lvl["id"]
                    op["level_index"] = lvl["index"]
                    # opening_ref هو المرجع الدلالي الذي تستعمله العلاقات (via)
                    op["opening_ref"] = op["id"]
                    op["id"] = "%s@%s" % (op["id"], lvl["index"])
                    host, hstatus, note = _host(op, lvl_walls)
                    op["host_wall_id"] = host["id"] if host else None
                    op["host_status"] = hstatus
                    op["host_note"] = note
                    if host:
                        host["openings"].append(op["id"])
                    out["openings"].append(op)

        # A declared open-to-sky courtyard pierces this level's slab (and the roof)
        # unless a space now occupies it, which is reported rather than hidden.
        open_courts = []
        for court in courtyards:
            if any(_overlap_area(rc, court["clear"]) > _EPS for rc in all_rects):
                out["issues"].append({"code": "COURTYARD_OCCUPIED", "subject": lvl["id"]})
                continue
            open_courts.append(court)
            x, z, w, d = court["clear"]
            courtyard_voids.append({
                "id": "%s.courtyard_void" % lvl["id"], "type": "FLOOR_OPENING", "void_type": "COURTYARD",
                "building_id": bid, "level_id": lvl["id"], "level_index": lvl["index"],
                "core_id": None, "core_type": None, "rect": [x, z, w, d],
                "footprint_void_rect": list(court["void"]), "open_to_sky": True,
                "clear_width_m": w, "clear_depth_m": d, "clear_area_m2": _q(w * d),
                "size_source": court["size_source"], "footprint_source": "declared_courtyard",
                "note": "open to the sky through every slab and the roof; not a structural design"})
        if bbox:
            outline = [bbox[0], bbox[1], bbox[2] - bbox[0], bbox[3] - bbox[1]]
            slab = {"id": "%s.slab" % lvl["id"], "type": "FLOOR_SLAB", "building_id": bid,
                    "level_id": lvl["id"], "level_index": lvl["index"],
                    "outline": outline,
                    "outline_basis": "bounding_box_of_spaces",
                    "elevation_m": lvl["elevation_m"], "elevation_source": lvl["elevation_source"],
                    "thickness_m": _val(building.get("slab_t"), DEFAULTS["slab_thickness_m"],
                                        "imported" if building.get("slab_t") is not None
                                        else "system_default"),
                    "structural": False, "note": "architectural slab only — not a structural design"}
            if open_courts:
                # ``outline`` stays the extent; the slab itself is only its pieces.
                slab["outline_basis"] = "bounding_box_minus_declared_voids"
                slab["pieces"] = _rect_minus(outline, [c["clear"] for c in open_courts])
                slab["void_ids"] = ["%s.courtyard_void" % lvl["id"]]
            out["slabs"].append(slab)
            covered = sum(r[2] * r[3] for r in rects) + sum(c["void"][2] * c["void"][3] for c in open_courts)
            if covered < (bbox[2] - bbox[0]) * (bbox[3] - bbox[1]) - 1e-6:
                out["approximations"].append(
                    {"level_id": lvl["id"], "reason": "SLAB_OUTLINE_IS_BOUNDING_BOX",
                     "detail": "spaces do not tile the level footprint; the slab outline is their "
                               "bounding box and is reported as an approximation"})

        if lvl["kind"] == "roof":
            out["roofs"].append({"id": "%s.roof" % lvl["id"], "type": "ROOF", "building_id": bid,
                                 "level_id": lvl["id"], "level_index": lvl["index"],
                                 "form": "flat", "outline": (out["slabs"][-1]["outline"]
                                                             if out["slabs"] else None),
                                 "elevation_m": lvl["elevation_m"],
                                 "source": "system_default" if lvl["auto_added"] else "imported",
                                 "occupied_floor": False,
                                 "note": "a roof level is never an occupied floor"})
            if out["slabs"] and "pieces" in out["slabs"][-1]:
                out["roofs"][-1]["outline_basis"] = "bounding_box_minus_declared_voids"
                out["roofs"][-1]["pieces"] = [list(p) for p in out["slabs"][-1]["pieces"]]
                out["roofs"][-1]["void_ids"] = list(out["slabs"][-1]["void_ids"])
        else:
            for sid, room, i in rooms:
                rc = _rect(room)
                if rc is None:
                    continue
                h = room.get("wall_h") if room.get("wall_h") is not None else wall_h_default
                out["ceilings"].append(
                    {"id": "%s.ceiling_%s" % (lvl["id"], room.get("id") or sid.split(".")[-1]),
                     "type": "CEILING", "building_id": bid, "level_id": lvl["id"],
                     "space_id": sid, "outline": rc,
                     "elevation_m": (lvl["elevation_m"] + float(h))
                                    if (lvl["elevation_m"] is not None and h is not None) else None,
                     "thickness_m": {"value": None, "render_fallback": 0.05, "source": "unknown"}})

    out["cores"] = _cores(building, bid, levels)
    from acs_stairs import has_u_stairs, stair_connections
    connections = stair_connections(building) if has_u_stairs(building) else []
    if connections:
        out['stair_connections'] = connections
    for connection in connections:
        target = next(l for l in levels if l['index'] == connection['target_level_index'])
        out['voids'].append({'id': '%s.stair_void_%s' % (target['id'], connection['source_object_id']),
            'type':'FLOOR_OPENING','building_id':bid,'level_id':target['id'],
            'level_index':target['index'],'core_id':connection['core_id'],'core_type':'STAIR',
            'rect':connection['opening'],'source_level_index':connection['source_level_index'],
            'source_object_id':connection['source_object_id'],'arrival_rect':connection['arrival'],
            'footprint_source':'canonical_stair','note':'conceptual opening; structural framing and traversal not verified'})
    # فراغ في البلاطة عند كل مستوى تخترقه نواة — الدرج لا يمرّ عبر بلاطة صمّاء
    vn = 0
    for core in out["cores"]:
        served = core["served_levels"]
        if not served:
            out["issues"].append({"code": "CORE_WITHOUT_SERVED_LEVELS", "subject": core["id"]})
            continue
        fw = core["footprint_w_m"]["value"] or core["footprint_w_m"]["render_fallback"]
        fd = core["footprint_d_m"]["value"] or core["footprint_d_m"]["render_fallback"]
        for lvl in levels:
            if lvl["index"] <= min(served) or lvl["index"] > max(served):
                continue
            out["voids"].append({"id": "%s.void_%d" % (lvl["id"], vn), "type": "FLOOR_OPENING",
                                 "building_id": bid, "level_id": lvl["id"],
                                 "level_index": lvl["index"], "core_id": core["id"],
                                 "core_type": core["type"],
                                 "rect": [core["x"] - fw / 2.0, core["z"] - fd / 2.0, fw, fd],
                                 "footprint_source": core["position_source"],
                                 "note": "architectural void only — no structural framing implied"})
            vn += 1
        if core["position_source"] != "imported":
            out["issues"].append({"code": "CORE_POSITION_NOT_STATED", "subject": core["id"]})
    out["voids"].extend(_lift_room_voids(building, bid, levels))
    out["voids"].extend(courtyard_voids)

    ext = [w for w in out["walls"] if w["exposure"] == "exterior"]
    ext_open = [o for o in out["openings"]
                if any(o["id"] in w["openings"] for w in ext)]
    out["envelope"] = {
        "id": "%s.envelope" % bid, "type": "ENVELOPE", "building_id": bid,
        "exterior_walls": [w["id"] for w in ext],
        "unresolved_walls": [w["id"] for w in out["walls"] if w["exposure"] == "unresolved"],
        "external_openings": [o["id"] for o in ext_open],
        "roof_boundary": out["roofs"][-1]["outline"] if out["roofs"] else
                         (out["slabs"][-1]["outline"] if out["slabs"] else None),
        "ground_interface": out["slabs"][0]["outline"] if out["slabs"] else None,
        "note": "derived envelope for later facade/exposure work — no analysis is performed here"}
    out["issues"].extend(validate_architecture(out))
    return out


# ------------------------------------------------------------ التحقّق --
def validate_architecture(arch):
    """فحوص سلامة نموذج معماري — ليست فحوص كود بناء إطلاقاً."""
    issues = []
    for w in arch.get("walls") or []:
        if w["length_m"] <= _EPS:
            issues.append({"code": "WALL_ZERO_LENGTH", "subject": w["id"]})
        t = w["thickness_m"]["value"]
        if t is not None and t <= 0:
            issues.append({"code": "WALL_NEGATIVE_THICKNESS", "subject": w["id"]})
    seen = {}
    for w in arch.get("walls") or []:
        k = (w["level_id"], w["axis"], _q(w["fixed"]), _q(w["u0"]), _q(w["u1"]))
        if k in seen:
            issues.append({"code": "WALL_DUPLICATE_OVERLAP", "subject": w["id"], "other": seen[k]})
        seen[k] = w["id"]
    walls = {w["id"]: w for w in (arch.get("walls") or [])}
    for o in arch.get("openings") or []:
        if o["host_status"] == "unresolved":
            issues.append({"code": "OPENING_HOST_UNRESOLVED", "subject": o["id"]})
            continue
        host = walls.get(o["host_wall_id"])
        if host is None:
            issues.append({"code": "OPENING_HOST_UNRESOLVED", "subject": o["id"]})
            continue
        w = o["width_m"]["value"] or o["width_m"]["render_fallback"]
        a, b = o["u_center"] - w / 2.0, o["u_center"] + w / 2.0
        if a < host["u0"] - _EPS or b > host["u1"] + _EPS:
            # أعرض من مضيفه شيء، ومنزاح عن طرفه شيء آخر — لا نخلط بينهما
            wider = w > (host["u1"] - host["u0"]) + _EPS
            issues.append({"code": "OPENING_WIDER_THAN_HOST" if wider else "OPENING_OUTSIDE_HOST",
                           "subject": o["id"], "host": host["id"]})
        wh = host["height_m"]["value"] or host["height_m"]["render_fallback"]
        oh = o["height_m"]["value"] or o["height_m"]["render_fallback"]
        if o["type"] == "WINDOW":
            sill = o["sill_m"]["value"] if o["sill_m"]["value"] is not None else o["sill_m"]["render_fallback"]
            if sill < -_EPS:
                issues.append({"code": "WINDOW_BELOW_FLOOR", "subject": o["id"]})
            if sill + oh > wh + _EPS:
                issues.append({"code": "WINDOW_ABOVE_WALL_HEIGHT", "subject": o["id"]})
        elif oh > wh + _EPS:
            issues.append({"code": "DOOR_TALLER_THAN_WALL", "subject": o["id"]})
    by_level = {}
    for s in arch.get("spaces") or []:
        by_level.setdefault(s["level_id"], []).append(s)
    for lid, spaces in by_level.items():
        for i in range(len(spaces)):
            for j in range(i + 1, len(spaces)):
                a, b = spaces[i].get("rect"), spaces[j].get("rect")
                if not a or not b:
                    continue
                ox = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
                oz = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
                if ox > 1e-3 and oz > 1e-3:
                    inside = ((a[0] >= b[0] - _EPS and a[1] >= b[1] - _EPS
                               and a[0] + a[2] <= b[0] + b[2] + _EPS
                               and a[1] + a[3] <= b[1] + b[3] + _EPS)
                              or (b[0] >= a[0] - _EPS and b[1] >= a[1] - _EPS
                                  and b[0] + b[2] <= a[0] + a[2] + _EPS
                                  and b[1] + b[3] <= a[1] + a[3] + _EPS))
                    # احتواء كامل نمط تخطيط مشروع (منطقة داخل غلاف)، لا تداخل خاطئ
                    issues.append({"code": "SPACE_CONTAINED" if inside else "SPACE_OVERLAP",
                                   "subject": spaces[i]["id"], "other": spaces[j]["id"],
                                   "overlap_m2": round(ox * oz, 6)})
    lv = sorted([l for l in (arch.get("levels") or []) if l["elevation_m"] is not None],
                key=lambda l: l["index"])
    # The storeys rise with their index, and the roofs do among themselves: the roof of a
    # one-storey wing stands under the next storey's floor (acs_roof), never the highest roof.
    storeys = [l for l in lv if l.get("kind") != "roof"]
    decks = [l for l in lv if l.get("kind") == "roof"]
    for a, b in list(zip(storeys, storeys[1:])) + list(zip(decks, decks[1:])) + (
            [(storeys[-1], decks[-1])] if storeys and decks else []):
        if b["elevation_m"] <= a["elevation_m"] + _EPS:
            issues.append({"code": "LEVEL_ELEVATION_INCONSISTENT", "subject": b["id"],
                           "below": a["id"]})
    cores = {c["id"]: c for c in (arch.get("cores") or [])}
    voided = {v["core_id"] for v in (arch.get("voids") or [])}
    for cid, c in cores.items():
        if len(c["served_levels"]) > 1 and cid not in voided:
            issues.append({"code": "VOID_MISSING_FOR_CORE", "subject": cid})
    return issues


# ------------------------------------------------------------- خدمات --
def element_by_id(arch, eid):
    for key in ("walls", "openings", "slabs", "voids", "ceilings", "roofs", "cores", "spaces"):
        for el in arch.get(key) or []:
            if el.get("id") == eid:
                return el
    if (arch.get("envelope") or {}).get("id") == eid:
        return arch["envelope"]
    return None


def opening_by_ref(arch, ref, level_index=None):
    """يقبل الهوية الكاملة (ref@level) أو المرجع الدلالي (ref) كما تستعمله العلاقات.
    بلا مستوى محدّد: أوّل نسخة بترتيب المستويات — الهندسة نفسها في كل نسخ القالب."""
    if ref is None:
        return None
    for op in arch.get("openings") or []:
        if op.get("id") == ref and (level_index is None or op.get("level_index") == level_index):
            return op
    for op in arch.get("openings") or []:
        if op.get("opening_ref") == ref and (level_index is None
                                             or op.get("level_index") == level_index):
            return op
    return None


def opening_anchor(arch, opening_id, level_index=None):
    """مرساة الفتحة من هندسة الجدار المضيف — أدقّ مصدر متاح لقياس المسافة."""
    op = opening_by_ref(arch, opening_id, level_index)
    if op is None or op.get("type") not in ("DOOR", "WINDOW"):
        return None
    if op["axis"] == "x":
        return [op["u_center"], op["fixed"]]
    return [op["fixed"], op["u_center"]]


def shared_wall_between(arch, space_a, space_b):
    for w in arch.get("walls") or []:
        if w["shared"] and space_a in w["spaces"] and space_b in w["spaces"]:
            return w
    return None


def door_connects_confirmed(arch, opening_id, level_index=None):
    """باب مستضاف على جدار يفصل فراغين بالضبط = دليل اتصال مؤكَّد.
    يبقى None لأي حالة أقلّ من ذلك — الاستنتاج الهندسي القديم لا يُستبدل به."""
    op = opening_by_ref(arch, opening_id, level_index)
    if op is None or op.get("type") != "DOOR" or op.get("host_status") != "resolved":
        return None
    host = element_by_id(arch, op.get("host_wall_id"))
    if host is None or not host.get("shared") or len(host["spaces"]) != 2:
        return None
    return {"wall_id": host["id"], "spaces": list(host["spaces"]),
            "opening_id": op["id"], "opening_ref": op.get("opening_ref"),
            "level_id": op.get("level_id"), "level_index": op.get("level_index"),
            "basis": "door_hosted_on_a_wall_shared_by_exactly_two_spaces"}


def to_world(arch, x, z):
    """تحويل محلي→عالمي: إزاحة المبنى ودورانه داخل إحداثيات الموقع."""
    import math
    t = arch.get("transform") or {}
    rot = math.radians(float(t.get("rotation_deg") or 0.0))
    px = float((t.get("position") or {}).get("x") or 0.0)
    pz = float((t.get("position") or {}).get("z") or 0.0)
    ca, sa = math.cos(rot), math.sin(rot)
    return [px + x * ca - z * sa, pz + x * sa + z * ca]


def summary(arch):
    return {"building_id": arch.get("building_id"), "compiler_version": arch.get("compiler_version"),
            "levels": len(arch.get("levels") or []), "spaces": len(arch.get("spaces") or []),
            "walls": len(arch.get("walls") or []),
            "shared_walls": sum(1 for w in (arch.get("walls") or []) if w["shared"]),
            "exterior_walls": sum(1 for w in (arch.get("walls") or []) if w["exposure"] == "exterior"),
            "unresolved_walls": sum(1 for w in (arch.get("walls") or []) if w["exposure"] == "unresolved"),
            "openings": len(arch.get("openings") or []),
            "unresolved_openings": sum(1 for o in (arch.get("openings") or [])
                                       if o["host_status"] == "unresolved"),
            "slabs": len(arch.get("slabs") or []), "voids": len(arch.get("voids") or []),
            "ceilings": len(arch.get("ceilings") or []), "roofs": len(arch.get("roofs") or []),
            "cores": len(arch.get("cores") or []),
            "approximations": len(arch.get("approximations") or []),
            "issues": len(arch.get("issues") or []),
            "note": "architectural geometry only — no structural, MEP, fire or code content"}
