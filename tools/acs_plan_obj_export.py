"""OBJ export of an approved version's 3D model (owner 2026-12-11: Revit, 3ds Max).

Revit reads the approved IFC4 (tools/acs_plan_ifc_export.py). 3ds Max, Lumion,
Blender, Rhino and most modelling and rendering programs open OBJ without an
add-on, so the approved model is also given as OBJ.

The same approval boundary as every approved file: the approved version's glTF is
compiled by :func:`tools.acs_plan_handoff.compile_approved_baseline` (drafts are
refused there, before anything is compiled) and turned into OBJ here, part by
part. Nothing is redrawn, repaired, re-planned or sent to a provider; the
vertices are the glTF's own. One ZIP holds:

* ``model.obj``  one object per glTF part, named as the part («WALL|F0|living|wN_seg0»);
* ``model.mtl``  the parts' colours (the glTF's base colours, written in sRGB);
* ``README-ar.txt``  units and axes, in Arabic.

Units are metres. The axes are the glTF's: Y up, plan north towards -Z. The ZIP is
written byte for byte the same for the same approved version.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import struct
import tempfile
import zipfile

from acs_plan_review import PlanError, canonical

SCHEMA = "acs.plan-obj-export/1.0"
MODE = "DETERMINISTIC_APPROVED_BASELINE_ONLY"
FILES = ("model.obj", "model.mtl", "README-ar.txt")
# Fixed in the ZIP so the same approved version always gives the same bytes.
_ZIP_TIME = (2026, 1, 1, 0, 0, 0)
# glTF accessor component types: (struct code, bytes, normalised divisor).
_COMPONENTS = {5120: ("b", 1, 127.0), 5121: ("B", 1, 255.0), 5122: ("h", 2, 32767.0),
               5123: ("H", 2, 65535.0), 5125: ("I", 4, None), 5126: ("f", 4, None)}
_WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
# Carried from the approved 3D file's receipt into this one.
_CARRIED = ("revision_id", "model_hash", "content_hash", "approval_scope", "provenance_schema",
            "requirements_hash", "provenance_hash", "source_map_hash", "lock_binding_schema",
            "bound_content_hash", "semantic_lock_manifest_hash", "semantic_lock_count")
LOSSES = (
    {"code": "COLOURS_ONLY",
     "message_ar": "الخامات في ملف OBJ ألوان فقط، بلا صور خامات ولا إضاءة."},
    {"code": "PART_DETAILS",
     "message_ar": "كل جزء يحمل اسمه فقط؛ بيانات الغرف والمساحات في ملف IFC4."},
)
README = """مجسّم النسخة المعتمدة بصيغة OBJ — من ACS

الملفات: model.obj (المجسّم) وmodel.mtl (الألوان). أبقِهما في مجلد واحد.

- الأرقام بالمتر. إذا سألك البرنامج عن الوحدة عند الاستيراد فاختر المتر.
- المحور الرأسي هو Y، والشمال في المخطط نحو ‎-Z. في البرامج التي محورها الرأسي Z
  (مثل 3ds Max) فعّل قلب المحورين Y وZ عند الاستيراد (Flip ZY-axis) إن ظهر المجسّم نائمًا.
- كل جزء باسمه، مثل «WALL|F0|living|wN_seg0»: نوع الجزء ثم الدور ثم الغرفة.
- الألوان فقط، بلا صور خامات.
- لبيانات الغرف والمساحات استخدم ملف IFC4 من «ملفات للمهندس»؛ يفتحه Revit وArchiCAD.

هذا مجسّم للدراسة والعرض، وليس مخططات تنفيذية ولا نموذجًا إنشائيًا.
"""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _buffers(gltf: dict) -> list[bytes]:
    out = []
    for buffer in gltf.get("buffers") or []:
        uri = buffer.get("uri") if isinstance(buffer, dict) else None
        if not isinstance(uri, str) or not uri.startswith("data:") or ";base64," not in uri:
            raise PlanError("INVALID_3D_ARTIFACT", "Approved glTF buffers must be embedded")
        data = base64.b64decode(uri.split(";base64,", 1)[1], validate=True)
        if len(data) < int(buffer.get("byteLength", 0)):
            raise PlanError("INVALID_3D_ARTIFACT", "Approved glTF buffer is shorter than declared")
        out.append(data)
    return out


def _accessor(gltf: dict, buffers: list[bytes], index: int) -> list[tuple]:
    """The accessor's values as tuples, read through its buffer view (byteStride too)."""
    try:
        acc = gltf["accessors"][index]
        if "sparse" in acc:
            raise PlanError("INVALID_3D_ARTIFACT", "Sparse glTF accessors are not read")
        code, size, divisor = _COMPONENTS[acc["componentType"]]
        width, count = _WIDTH[acc["type"]], int(acc["count"])
        view = gltf["bufferViews"][acc["bufferView"]]
        data = buffers[view.get("buffer", 0)]
    except (KeyError, IndexError, TypeError) as exc:
        raise PlanError("INVALID_3D_ARTIFACT", "Approved glTF accessor is malformed") from exc
    start = int(view.get("byteOffset", 0)) + int(acc.get("byteOffset", 0))
    element = size * width
    stride = int(view.get("byteStride") or element)
    end = start + (stride * (count - 1) + element if count else 0)
    if count < 0 or stride < element or end > int(view.get("byteOffset", 0)) + int(view["byteLength"]) or end > len(data):
        raise PlanError("INVALID_3D_ARTIFACT", "Approved glTF accessor runs past its buffer view")
    unpack = struct.Struct("<" + code * width).unpack_from
    values = [unpack(data, start + k * stride) for k in range(count)]
    if acc.get("normalized") and divisor:
        values = [tuple(max(v / divisor, -1.0) for v in row) for row in values]
    return values


def _node_matrix(node: dict) -> list[float] | None:
    """The node's local 4×4 (column-major, as glTF writes it); None when it has none."""
    if "matrix" in node:
        m = [float(v) for v in node["matrix"]]
        if len(m) != 16:
            raise PlanError("INVALID_3D_ARTIFACT", "Approved glTF node matrix is malformed")
        return m
    if not any(k in node for k in ("translation", "rotation", "scale")):
        return None
    tx, ty, tz = (float(v) for v in node.get("translation", (0, 0, 0)))
    qx, qy, qz, qw = (float(v) for v in node.get("rotation", (0, 0, 0, 1)))
    sx, sy, sz = (float(v) for v in node.get("scale", (1, 1, 1)))
    r = [1 - 2 * (qy * qy + qz * qz), 2 * (qx * qy + qz * qw), 2 * (qx * qz - qy * qw),
         2 * (qx * qy - qz * qw), 1 - 2 * (qx * qx + qz * qz), 2 * (qy * qz + qx * qw),
         2 * (qx * qz + qy * qw), 2 * (qy * qz - qx * qw), 1 - 2 * (qx * qx + qy * qy)]
    return [r[0] * sx, r[1] * sx, r[2] * sx, 0.0, r[3] * sy, r[4] * sy, r[5] * sy, 0.0,
            r[6] * sz, r[7] * sz, r[8] * sz, 0.0, tx, ty, tz, 1.0]


def _multiply(a: list[float] | None, b: list[float] | None) -> list[float] | None:
    if a is None:
        return b
    if b is None:
        return a
    return [sum(a[k * 4 + r] * b[c * 4 + k] for k in range(4)) for c in range(4) for r in range(4)]


def _point(m, p):
    if m is None:
        return p
    x, y, z = p
    return (m[0] * x + m[4] * y + m[8] * z + m[12], m[1] * x + m[5] * y + m[9] * z + m[13],
            m[2] * x + m[6] * y + m[10] * z + m[14])


def _det(m) -> float:
    if m is None:
        return 1.0
    return (m[0] * (m[5] * m[10] - m[9] * m[6]) - m[4] * (m[1] * m[10] - m[9] * m[2])
            + m[8] * (m[1] * m[6] - m[5] * m[2]))


def _normal(m, n):
    if m is None:
        return n
    # The inverse transpose of the upper 3×3 (cofactors), then unit length.
    a = [[m[0], m[4], m[8]], [m[1], m[5], m[9]], [m[2], m[6], m[10]]]
    c = [[a[1][1] * a[2][2] - a[1][2] * a[2][1], a[1][2] * a[2][0] - a[1][0] * a[2][2], a[1][0] * a[2][1] - a[1][1] * a[2][0]],
         [a[0][2] * a[2][1] - a[0][1] * a[2][2], a[0][0] * a[2][2] - a[0][2] * a[2][0], a[0][1] * a[2][0] - a[0][0] * a[2][1]],
         [a[0][1] * a[1][2] - a[0][2] * a[1][1], a[0][2] * a[1][0] - a[0][0] * a[1][2], a[0][0] * a[1][1] - a[0][1] * a[1][0]]]
    det = a[0][0] * c[0][0] + a[0][1] * c[0][1] + a[0][2] * c[0][2]
    v = [c[r][0] * n[0] + c[r][1] * n[1] + c[r][2] * n[2] for r in range(3)]
    length = math.copysign(math.sqrt(sum(x * x for x in v)) or 1.0, det or 1.0)
    return tuple(x / length for x in v)


def _num(value: float) -> str:
    text = "%.4f" % value
    return "0.0000" if text == "-0.0000" else text


def _srgb(linear: float) -> float:
    linear = min(max(float(linear), 0.0), 1.0)
    return 12.92 * linear if linear <= 0.0031308 else 1.055 * linear ** (1 / 2.4) - 0.055


_UNSAFE = re.compile(r"[^A-Za-z0-9_|.\-]+")


def _names(raw: list[str], fallback: str) -> list[str]:
    """ASCII names with no spaces, one per item (3ds Max reads OBJ names as ASCII)."""
    seen, out = set(), []
    for k, name in enumerate(raw):
        base = _UNSAFE.sub("_", str(name or "")).strip("_") or "%s_%d" % (fallback, k)
        name, n = base, 2
        while name in seen:
            name, n = "%s_%d" % (base, n), n + 1
        seen.add(name)
        out.append(name)
    return out


def gltf_to_obj(gltf: dict) -> tuple[str, str, dict]:
    """(OBJ text, MTL text, counts) of a glTF 2.0 document with embedded buffers.

    Every triangle of every mesh the scene draws, at its world position, in the
    scene's order; one OBJ object per node, named as the node."""
    buffers = _buffers(gltf)
    nodes, meshes, materials = gltf.get("nodes") or [], gltf.get("meshes") or [], gltf.get("materials") or []
    material_names = _names([m.get("name") for m in materials], "material")
    scene = (gltf.get("scenes") or [{}])[gltf.get("scene", 0)]
    order = []                                    # (node index, world matrix)

    def walk(index, parent, depth):
        if depth > 64 or not isinstance(index, int) or not 0 <= index < len(nodes):
            raise PlanError("INVALID_3D_ARTIFACT", "Approved glTF node tree is malformed")
        world = _multiply(parent, _node_matrix(nodes[index]))
        order.append((index, world))
        for child in nodes[index].get("children") or []:
            walk(child, world, depth + 1)

    for root in scene.get("nodes") or []:
        walk(root, None, 0)
    node_names = _names([nodes[i].get("name") for i, _ in order], "part")

    obj = ["# ACS - approved model (" + SCHEMA + "); metres, Y up, plan north -Z", "mtllib model.mtl"]
    vertices = normals = triangles = objects = 0
    used = set()
    for (index, world), name in zip(order, node_names):
        mesh_index = nodes[index].get("mesh")
        if mesh_index is None:
            continue
        try:
            primitives = meshes[mesh_index]["primitives"]
        except (IndexError, KeyError, TypeError) as exc:
            raise PlanError("INVALID_3D_ARTIFACT", "Approved glTF mesh is malformed") from exc
        obj.append("o " + name)
        objects += 1
        for prim in primitives:
            if prim.get("mode", 4) != 4:
                raise PlanError("INVALID_3D_ARTIFACT", "Approved glTF parts must be triangles")
            attrs = prim.get("attributes") or {}
            if "POSITION" not in attrs:
                raise PlanError("INVALID_3D_ARTIFACT", "Approved glTF part has no positions")
            pos = _accessor(gltf, buffers, attrs["POSITION"])
            nrm = _accessor(gltf, buffers, attrs["NORMAL"]) if "NORMAL" in attrs else None
            if nrm is not None and len(nrm) != len(pos):
                raise PlanError("INVALID_3D_ARTIFACT", "Approved glTF normals do not match positions")
            idx = ([i[0] for i in _accessor(gltf, buffers, prim["indices"])] if "indices" in prim
                   else list(range(len(pos))))
            if len(idx) % 3 or any(not 0 <= i < len(pos) for i in idx):
                raise PlanError("INVALID_3D_ARTIFACT", "Approved glTF triangles are malformed")
            mat = prim.get("material")
            if isinstance(mat, int) and 0 <= mat < len(materials):
                obj.append("usemtl " + material_names[mat])
                used.add(mat)
            v0, n0 = vertices + 1, normals + 1
            obj.extend("v %s %s %s" % tuple(_num(c) for c in _point(world, p)) for p in pos)
            vertices += len(pos)
            if nrm is not None:
                obj.extend("vn %s %s %s" % tuple(_num(c) for c in _normal(world, n)) for n in nrm)
                normals += len(nrm)
                face = lambda i: "%d//%d" % (v0 + i, n0 + i)
            else:
                face = lambda i: "%d" % (v0 + i)
            # A mirrored part (negative determinant) turns its triangles clockwise
            # (glTF 2.0, 3.7.2.1); OBJ's front face is anticlockwise, so its corners swap.
            a, b = (2, 1) if _det(world) < 0 else (1, 2)
            for k in range(0, len(idx), 3):
                obj.append("f %s %s %s" % (face(idx[k]), face(idx[k + a]), face(idx[k + b])))
            triangles += len(idx) // 3

    mtl = ["# ACS - colours of the approved model's parts (sRGB)"]
    for k in sorted(used):
        pbr = materials[k].get("pbrMetallicRoughness") or {}
        r, g, b, a = (list(pbr.get("baseColorFactor") or [1, 1, 1, 1]) + [1])[:4]
        alpha = min(max(float(a), 0.0), 1.0)
        mtl += ["", "newmtl " + material_names[k], "Ka 0.0000 0.0000 0.0000",
                "Kd %s %s %s" % tuple(_num(_srgb(c)) for c in (r, g, b)), "Ks 0.0000 0.0000 0.0000",
                "d " + _num(alpha), "Tr " + _num(1.0 - alpha), "illum 1"]
    counts = {"object_count": objects, "vertex_count": vertices, "normal_count": normals,
              "triangle_count": triangles, "material_count": len(used)}
    return "\n".join(obj) + "\n", "\n".join(mtl) + "\n", counts


def _zip(files: dict[str, bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name in FILES:
            info = zipfile.ZipInfo(name, date_time=_ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, files[name])
    return out.getvalue()


def export_approved_obj(workspace, revision_id: str, out_path: str | os.PathLike[str]) -> dict:
    """Write the approved version's model as a ZIP of OBJ + MTL at ``out_path`` (.zip)
    and return its receipt. Drafts are refused by the approved 3D handoff."""
    out = Path(out_path)
    if out.suffix.lower() != ".zip" or not out.parent.is_dir():
        raise PlanError("INVALID_OUTPUT_PATH", "Approved OBJ export writes a .zip into an existing folder")
    if out.exists() or out.is_symlink():
        raise PlanError("OUTPUT_EXISTS", "Refusing to overwrite an existing OBJ artifact")
    from tools.acs_plan_handoff import compile_approved_baseline
    with tempfile.TemporaryDirectory(prefix="acs-obj-") as directory:
        gltf_path = Path(directory) / "approved.gltf"
        source = compile_approved_baseline(workspace, revision_id, gltf_path)
        raw = gltf_path.read_bytes()
    if _sha(raw) != source.get("artifact_sha256"):
        raise PlanError("INVALID_3D_ARTIFACT", "Approved glTF changed after its receipt")
    obj, mtl, counts = gltf_to_obj(json.loads(raw.decode("utf-8")))
    if not counts["triangle_count"]:
        raise PlanError("INVALID_3D_ARTIFACT", "Approved model has no triangles to export")
    data = _zip({"model.obj": obj.encode("ascii"), "model.mtl": mtl.encode("ascii"),
                 "README-ar.txt": README.encode("utf-8-sig")})
    receipt = {key: source[key] for key in _CARRIED if key in source}
    receipt.update({
        "schema": SCHEMA, "format": "OBJ", "mode": MODE,
        "files": list(FILES), "units": "m", "up_axis": "+Y", "plan_north": "-Z",
        **counts,
        "source_gltf_sha256": source["artifact_sha256"],
        "source_gltf_schema": source.get("schema"),
        "artifact_sha256": _sha(data), "artifact_bytes": len(data),
        "losses": [dict(loss) for loss in LOSSES],
        "canonical_model_is_source_of_truth": True, "three_d_is_source_of_truth": False,
        "provider_calls": 0, "replanning_calls": 0,
        "regulatory_compliance": "NOT_VERIFIED", "structural_safety": "NOT_VERIFIED",
    })
    canonical(receipt)
    fd, temp = tempfile.mkstemp(prefix=".acs-obj-", suffix=".zip", dir=str(out.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.replace(temp, out)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
    return json.loads(canonical(receipt))
