"""OBJ export of the approved 3D model (owner 2026-12-11: 3ds Max and other programs).

tools/acs_plan_obj_export.py turns the approved version's glTF into one ZIP of
model.obj, model.mtl and an Arabic README. These tests read that ZIP back with a
small OBJ reader written here and with three.js's own OBJLoader and MTLLoader
(node_modules, installed by tools/vendor.sh before this suite runs in CI), and
hold it to the approved glTF it came from: the same parts by name, every vertex
at the same place, every triangle, the same colours. A draft is refused before
anything is written, and the same approved version always gives the same bytes.
"""
import base64
import hashlib
import io
import json
import math
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

from acs_plan_bridge import existing_geometry_verifier  # noqa: E402
from acs_plan_lock_binding import PlanLockWorkspace  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402
from tools.acs_plan_handoff import compile_approved_baseline  # noqa: E402
from tools.acs_plan_obj_export import FILES, SCHEMA, export_approved_obj, gltf_to_obj  # noqa: E402
from tools.generate_delivery_fixtures import fixtures  # noqa: E402

ROOT = HERE.parents[1]
READER = HERE / "obj_reader_three.mjs"


def approved_villa():
    """The delivery villa fixture, proposed and approved as the owner does."""
    base = fixtures()["villa"]
    area = sum(r["rect"][2] * r["rect"][3] for level in base["levels"]
               for r in base["floors"][level["template"]]["rooms"])
    ws = PlanLockWorkspace(existing_geometry_verifier)
    requirements = [{"id": "area", "metric": "building_target_area_m2", "expected": area,
                     "source": "requested", "evidence": str(area)}]
    rev = ws.propose(base, brief="Synthetic area %s" % area, requirements=requirements,
                     expected_head=None, note="obj export test")
    ws.approve(rev.id, expected_head=rev.id, confirmed=True, acknowledge_concept_only=True,
               actor_label="obj export test")
    draft = ws.propose(base, brief="Synthetic area %s" % area, requirements=requirements,
                       expected_head=rev.id, note="obj export draft")
    return ws, rev.id, draft.id


# --- an independent glTF reader (embedded buffers; the shapes the compiler writes) ---
_CT = {5121: ("B", 1), 5123: ("H", 2), 5125: ("I", 4), 5126: ("f", 4)}
_N = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def read_accessor(gltf, index):
    acc = gltf["accessors"][index]
    view = gltf["bufferViews"][acc["bufferView"]]
    uri = gltf["buffers"][view.get("buffer", 0)]["uri"]
    data = base64.b64decode(uri.split(",", 1)[1])
    code, size = _CT[acc["componentType"]]
    n = _N[acc["type"]]
    stride = view.get("byteStride") or size * n
    start = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
    return [struct.unpack_from("<" + code * n, data, start + k * stride) for k in range(acc["count"])]


def gltf_parts(gltf):
    """[(node name, material name, positions, triangles)] for each drawn node, in scene order
    (the compiler's nodes carry no transforms: their positions are world positions)."""
    out = []
    for index in gltf["scenes"][gltf.get("scene", 0)]["nodes"]:
        node = gltf["nodes"][index]
        assert not any(k in node for k in ("matrix", "translation", "rotation", "scale", "children")), node
        if "mesh" not in node:
            continue
        for prim in gltf["meshes"][node["mesh"]]["primitives"]:
            pos = read_accessor(gltf, prim["attributes"]["POSITION"])
            idx = [i[0] for i in read_accessor(gltf, prim["indices"])]
            out.append((node["name"], gltf["materials"][prim["material"]]["name"], pos, len(idx) // 3))
    return out


def unique(names):
    """A part name the glTF repeats (copies of one table) is told apart in the OBJ:
    the first keeps it, the next are «_2», «_3», … in scene order."""
    seen, out = {}, []
    for name in names:
        seen[name] = seen.get(name, 0) + 1
        out.append(name if seen[name] == 1 else "%s_%d" % (name, seen[name]))
    assert len(set(out)) == len(out)
    return out


# --- an independent OBJ / MTL reader ---
def read_obj(text):
    objects, current, v, vn, faces = [], None, [], [], 0
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        key, _, rest = line.partition(" ")
        if key == "o":
            current = {"name": rest, "material": None, "v0": len(v), "vertices": 0, "triangles": 0}
            objects.append(current)
        elif key == "usemtl":
            current["material"] = rest
        elif key == "v":
            v.append(tuple(float(c) for c in rest.split()))
            current["vertices"] += 1
        elif key == "vn":
            vn.append(tuple(float(c) for c in rest.split()))
        elif key == "f":
            corners = rest.split()
            assert len(corners) == 3, line
            for corner in corners:
                a, _, b = corner.partition("//")
                a, b = int(a), int(b)
                assert a == b and current["v0"] < a <= current["v0"] + current["vertices"], line
                assert 1 <= b <= len(vn), line
            current["triangles"] += 1
            faces += 1
        elif key != "mtllib":
            raise AssertionError("unexpected OBJ line: " + line)
    return objects, v, vn, faces


def read_mtl(text):
    out, current = {}, None
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        key, _, rest = line.partition(" ")
        if key == "newmtl":
            current = out.setdefault(rest, {})
        else:
            current[key] = [float(c) for c in rest.split()]
    return out


def srgb(c):
    c = min(max(c, 0.0), 1.0)
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


class ApprovedObjExport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.ws, cls.rev, cls.draft = approved_villa()
        cls.receipt = export_approved_obj(cls.ws, cls.rev, cls.dir / "a.zip")
        cls.data = (cls.dir / "a.zip").read_bytes()
        cls.zip = zipfile.ZipFile(io.BytesIO(cls.data))
        cls.obj = cls.zip.read("model.obj").decode("ascii")
        cls.mtl = cls.zip.read("model.mtl").decode("ascii")
        cls.gltf_receipt = compile_approved_baseline(cls.ws, cls.rev, cls.dir / "g.gltf")
        cls.gltf = json.loads((cls.dir / "g.gltf").read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls.zip.close()
        cls.tmp.cleanup()

    def test_zip_holds_the_model_its_colours_and_an_arabic_note(self):
        infos = self.zip.infolist()
        self.assertEqual([i.filename for i in infos], list(FILES))
        for info in infos:
            self.assertEqual(info.date_time, (2026, 1, 1, 0, 0, 0))
            self.assertEqual(info.compress_type, zipfile.ZIP_DEFLATED)
            self.assertEqual(info.external_attr >> 16, 0o644)
        readme = self.zip.read("README-ar.txt")
        self.assertTrue(readme.startswith(b"\xef\xbb\xbf"), "UTF-8 with its mark, for Windows editors")
        text = readme.decode("utf-8-sig")
        for words in ("بالمتر", "المحور الرأسي هو Y", "Flip ZY-axis", "IFC4", "Revit", "ليس مخططات تنفيذية"):
            self.assertIn(words, text)
        self.assertTrue(self.obj.startswith("# ACS"))
        self.assertIn("\nmtllib model.mtl\n", self.obj)

    def test_same_approved_version_gives_the_same_bytes(self):
        again = export_approved_obj(self.ws, self.rev, self.dir / "b.zip")
        self.assertEqual((self.dir / "b.zip").read_bytes(), self.data)
        self.assertEqual(again, self.receipt)

    def test_every_part_vertex_and_triangle_of_the_approved_gltf(self):
        objects, v, vn, faces = read_obj(self.obj)
        parts = gltf_parts(self.gltf)
        self.assertGreater(len(parts), 50)
        names = [p[0] for p in parts]
        self.assertLess(len(set(names)), len(names), "the villa repeats a part name (its tables)")
        self.assertEqual([o["name"] for o in objects], unique(names))
        self.assertEqual([o["material"] for o in objects], [p[1] for p in parts])
        self.assertEqual([o["vertices"] for o in objects], [len(p[2]) for p in parts])
        self.assertEqual([o["triangles"] for o in objects], [p[3] for p in parts])
        expected = [q for p in parts for q in p[2]]
        self.assertEqual(len(v), len(expected))
        worst = max(abs(a - b) for got, want in zip(v, expected) for a, b in zip(got, want))
        self.assertLessEqual(worst, 5.01e-5, "positions are the glTF's, to 0.1 mm")
        self.assertEqual(len(vn), len(v))
        for n in vn:
            self.assertAlmostEqual(math.sqrt(sum(c * c for c in n)), 1.0, delta=2e-4)
        self.assertEqual(faces, sum(p[3] for p in parts))
        counts = {k: self.receipt[k] for k in ("object_count", "vertex_count", "normal_count", "triangle_count")}
        self.assertEqual(counts, {"object_count": len(objects), "vertex_count": len(v),
                                  "normal_count": len(vn), "triangle_count": faces})

    def test_colours_are_the_gltf_base_colours_in_srgb(self):
        mtl = read_mtl(self.mtl)
        used = {o["material"] for o in read_obj(self.obj)[0]}
        self.assertEqual(set(mtl), used)
        self.assertEqual(self.receipt["material_count"], len(used))
        for material in self.gltf["materials"]:
            if material["name"] not in used:
                continue
            r, g, b, a = material["pbrMetallicRoughness"]["baseColorFactor"]
            row = mtl[material["name"]]
            for got, want in zip(row["Kd"], (srgb(r), srgb(g), srgb(b))):
                self.assertAlmostEqual(got, want, delta=6e-5)
            self.assertAlmostEqual(row["d"][0], a, delta=6e-5)
            self.assertAlmostEqual(row["Tr"][0], 1 - a, delta=6e-5)
            self.assertEqual(row["illum"], [1.0])

    def test_receipt_binds_the_file_to_the_approved_version(self):
        r = self.receipt
        self.assertEqual((r["schema"], r["format"], r["files"]), (SCHEMA, "OBJ", list(FILES)))
        self.assertEqual((r["units"], r["up_axis"], r["plan_north"]), ("m", "+Y", "-Z"))
        self.assertEqual(r["artifact_sha256"], hashlib.sha256(self.data).hexdigest())
        self.assertEqual(r["artifact_bytes"], len(self.data))
        self.assertEqual(r["source_gltf_sha256"], self.gltf_receipt["artifact_sha256"])
        for key in ("revision_id", "model_hash", "content_hash", "approval_scope", "requirements_hash",
                    "provenance_hash", "source_map_hash"):
            self.assertEqual(r[key], self.gltf_receipt[key], key)
        self.assertEqual(r["revision_id"], self.rev)
        self.assertEqual((r["provider_calls"], r["replanning_calls"]), (0, 0))
        self.assertEqual((r["canonical_model_is_source_of_truth"], r["three_d_is_source_of_truth"]), (True, False))
        self.assertEqual((r["regulatory_compliance"], r["structural_safety"]), ("NOT_VERIFIED", "NOT_VERIFIED"))
        self.assertEqual([loss["code"] for loss in r["losses"]], ["COLOURS_ONLY", "PART_DETAILS"])
        self.assertTrue(all(loss["message_ar"] for loss in r["losses"]))

    def test_a_draft_and_bad_paths_are_refused_and_write_nothing(self):
        with self.assertRaises(PlanError):
            export_approved_obj(self.ws, self.draft, self.dir / "draft.zip")
        self.assertFalse((self.dir / "draft.zip").exists())
        for bad in (self.dir / "model.obj", self.dir / "missing" / "c.zip"):
            with self.assertRaises(PlanError) as caught:
                export_approved_obj(self.ws, self.rev, bad)
            self.assertEqual(caught.exception.code, "INVALID_OUTPUT_PATH")
            self.assertFalse(bad.exists())
        kept = self.dir / "kept.zip"
        kept.write_bytes(b"keep me")
        with self.assertRaises(PlanError) as caught:
            export_approved_obj(self.ws, self.rev, kept)
        self.assertEqual(caught.exception.code, "OUTPUT_EXISTS")
        self.assertEqual(kept.read_bytes(), b"keep me")
        self.assertEqual(sorted(p.name for p in self.dir.glob(".acs-obj-*")), [])

    def test_both_gltf_layouts_give_the_same_obj(self):
        texts = []
        for layout in ("compact", "legacy"):
            path = self.dir / ("layout-%s.gltf" % layout)
            compile_approved_baseline(self.ws, self.rev, path, gltf_layout=layout)
            texts.append(gltf_to_obj(json.loads(path.read_text(encoding="utf-8")))[:2])
        self.assertEqual(texts[0], texts[1])
        self.assertEqual(texts[0][0], self.obj)

    def test_three_js_reads_the_obj_and_its_colours(self):
        """three.js's own loaders (an independent reader): the same parts, the same
        extent as the approved glTF, every material found."""
        self.assertTrue((ROOT / "node_modules" / "three" / "examples" / "jsm" / "loaders" / "OBJLoader.js").exists(),
                        "node_modules/three is needed (bash tools/vendor.sh)")
        (self.dir / "model.obj").write_text(self.obj, encoding="ascii")
        (self.dir / "model.mtl").write_text(self.mtl, encoding="ascii")
        run = subprocess.run(["node", str(READER), str(self.dir / "model.obj"), str(self.dir / "model.mtl")],
                             cwd=ROOT, capture_output=True, text=True, timeout=120)
        self.assertEqual(run.returncode, 0, run.stderr)
        seen = json.loads(run.stdout)
        parts = gltf_parts(self.gltf)
        self.assertEqual([o["name"] for o in seen["objects"]], unique([p[0] for p in parts]))
        self.assertEqual([o["materials"] for o in seen["objects"]], [[p[1]] for p in parts])
        # OBJLoader keeps three corners per triangle.
        self.assertEqual(seen["vertices"], 3 * self.receipt["triangle_count"])
        self.assertTrue(all(o["normals"] == o["vertices"] for o in seen["objects"]))
        points = [q for p in parts for q in p[2]]
        for axis in range(3):
            self.assertAlmostEqual(seen["min"][axis], min(q[axis] for q in points), delta=1e-4)
            self.assertAlmostEqual(seen["max"][axis], max(q[axis] for q in points), delta=1e-4)
        self.assertEqual(set(seen["materials"]), set(read_mtl(self.mtl)))
        for name, made in seen["made"].items():
            alpha = read_mtl(self.mtl)[name]["d"][0]
            self.assertAlmostEqual(made["opacity"], alpha, delta=1e-4)
            self.assertEqual(made["transparent"], alpha < 1)


def _gltf(nodes, scene, meshes, accessors, views, blob, materials=None):
    return {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": scene}], "nodes": nodes,
            "meshes": meshes, "accessors": accessors, "bufferViews": views, "materials": materials or [],
            "buffers": [{"byteLength": len(blob),
                         "uri": "data:application/octet-stream;base64," + base64.b64encode(blob).decode()}]}


def interleaved_triangle():
    """One triangle, positions and normals interleaved (byteStride 24), indices as uint16."""
    corners = [((0, 0, 0), (0, 0, 1)), ((1, 0, 0), (0, 0, 1)), ((0, 2, 0), (0, 0, 1))]
    blob = b"".join(struct.pack("<6f", *p, *n) for p, n in corners) + struct.pack("<3H", 0, 1, 2) + b"\0\0"
    views = [{"buffer": 0, "byteOffset": 0, "byteLength": 72, "byteStride": 24},
             {"buffer": 0, "byteOffset": 72, "byteLength": 6}]
    accessors = [{"bufferView": 0, "componentType": 5126, "type": "VEC3", "count": 3},
                 {"bufferView": 0, "byteOffset": 12, "componentType": 5126, "type": "VEC3", "count": 3},
                 {"bufferView": 1, "componentType": 5123, "type": "SCALAR", "count": 3}]
    meshes = [{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1}, "indices": 2, "material": 0}]}]
    materials = [{"name": "جدار خارجي", "pbrMetallicRoughness": {"baseColorFactor": [0.5, 0.25, 1.0, 0.4]}}]
    return meshes, accessors, views, blob, materials


class SyntheticGltf(unittest.TestCase):
    def test_node_transforms_stride_and_short_indices(self):
        meshes, accessors, views, blob, materials = interleaved_triangle()
        s = math.sqrt(0.5)
        # Parent: moved by (10, 0, 5). Child: turned 90 degrees about Y, stretched 2x along its X.
        nodes = [{"name": "group one", "translation": [10, 0, 5], "children": [1]},
                 {"name": "part", "mesh": 0, "rotation": [0, s, 0, s], "scale": [2, 1, 1]},
                 {"name": "part", "mesh": 0, "matrix": [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 3, 0, 1]}]
        obj, mtl, counts = gltf_to_obj(_gltf(nodes, [0, 2], meshes, accessors, views, blob, materials))
        objects, v, vn, faces = read_obj(obj)
        self.assertEqual([o["name"] for o in objects], ["part", "part_2"])
        self.assertEqual([o["material"] for o in objects], ["material_0"] * 2)
        # 90 degrees about Y takes local +X to world -Z; local (1,0,0) stretched to 2 -> (0,0,-2).
        want = [(10, 0, 5), (10, 0, 3), (10, 2, 5), (0, 3, 0), (1, 3, 0), (0, 5, 0)]
        for got, w in zip(v, want):
            for a, b in zip(got, w):
                self.assertAlmostEqual(a, b, places=4)
        # The normal (0,0,1) turns to +X (the stretch along local X does not tilt it).
        self.assertEqual([tuple(round(c, 4) for c in n) for n in vn], [(1.0, 0.0, 0.0)] * 3 + [(0.0, 0.0, 1.0)] * 3)
        self.assertEqual((faces, counts["triangle_count"], counts["object_count"]), (2, 2, 2))
        row = read_mtl(mtl)["material_0"]
        self.assertEqual([round(c, 4) for c in row["Kd"]], [round(srgb(0.5), 4), round(srgb(0.25), 4), 1.0])
        self.assertEqual(row["d"], [0.4])

    def test_mirrored_node_keeps_its_normals_facing_out(self):
        meshes, accessors, views, blob, materials = interleaved_triangle()
        nodes = [{"name": "mirror", "mesh": 0, "scale": [1, 1, -1]}]
        obj, _, _ = gltf_to_obj(_gltf(nodes, [0], meshes, accessors, views, blob, materials))
        _, v, vn, _ = read_obj(obj)
        self.assertEqual([tuple(round(c, 4) for c in n) for n in vn], [(0.0, 0.0, -1.0)] * 3)
        # Its triangle turns clockwise in the world (glTF): the OBJ lists its corners the other
        # way, so the face's front (anticlockwise) agrees with its normal.
        self.assertIn("\nf 1//1 3//3 2//2\n", obj)
        a, b, c = (v[0], v[2], v[1])
        cross = ((b[1] - a[1]) * (c[2] - a[2]) - (b[2] - a[2]) * (c[1] - a[1]),
                 (b[2] - a[2]) * (c[0] - a[0]) - (b[0] - a[0]) * (c[2] - a[2]),
                 (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))
        self.assertLess(cross[2], 0)

    def test_what_is_not_read_is_refused(self):
        meshes, accessors, views, blob, materials = interleaved_triangle()
        nodes = [{"name": "part", "mesh": 0}]

        def refused(change):
            doc = _gltf(json.loads(json.dumps(nodes)), [0], json.loads(json.dumps(meshes)),
                        json.loads(json.dumps(accessors)), json.loads(json.dumps(views)), blob, materials)
            change(doc)
            with self.assertRaises(PlanError) as caught:
                gltf_to_obj(doc)
            self.assertEqual(caught.exception.code, "INVALID_3D_ARTIFACT")

        refused(lambda d: d["meshes"][0]["primitives"][0].update(mode=1))
        refused(lambda d: d["accessors"][0].update(sparse={"count": 1}))
        refused(lambda d: d["buffers"][0].update(uri="model.bin"))
        refused(lambda d: d["accessors"][0].update(count=4))
        refused(lambda d: d["accessors"][2].update(count=2))
        refused(lambda d: d["meshes"][0]["primitives"][0]["attributes"].pop("POSITION"))
        refused(lambda d: d["nodes"][0].update(children=[0]))
        refused(lambda d: d["scenes"][0].update(nodes=[5]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
