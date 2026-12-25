#!/usr/bin/env python3
"""Plans without room features keep every output byte for byte (curved and angled rooms, PR0).

The owner asked for curved and angled rooms (semicircular and polygonal bays on
exterior walls, chamfered halls, later general outlines). Every new code path
branches on ``acs_room_shape.has_shape(room)``, which is false for every plan made
before that work. This suite records what ACS produces today for fourteen existing
fixtures and fails on any drift:

* the review (``PlanLockWorkspace.review`` with the server's geometry verifier)
  and the review packet the page reads (``build_review_packet``);
* the approved exports: SVG and DXF of every level, the PDF set, the IFC and the
  glTF (``acs_workspace_service.artifact`` reaches the same exporters);
* the ACS Designer's outputs from building.json: the report facts
  (``acs_report_facts.facts`` and ``facts_markdown``), the drawing kit's model.glb
  and plans.dxf, and its sheets (``acs_designer_draw``);
* each room's clear size (``acs_room_dimensions.clear_sizes``).

The page's own 3D (``viewer.js buildRoom``) is hashed by the Node twin,
tests/remediation/test_shape_byte_identity.mjs, against the same fixtures.

Beside the hashes stands a short text per building (fixtures/shape_identity/summary,
written by output_summary.py): what each output holds and where. A hash alone said only
that something changed, so the usual answer was to record again. When an output changes,
the lines that changed are printed under their output and sheet; read them before recording.
The texts also cover three invented buildings with what the saved ones do not have: a
basement, furniture, racks, work stations, columns, a boundary wall and its gates, and the
façade sheets.

What is not deterministic is fixed or normalised here, and nothing else is:

* revision ids and their dates: ``acs_plan_review`` takes ``uuid.uuid4`` and
  ``datetime.now``; the test gives it a counter and a fixed instant (2026-01-01).
  The ids and the date then reach the PDF, IFC, glTF and DXF unchanged.
* a DXF written by ezdxf stamps its header with the time it was written
  ($TDCREATE, $TDUPDATE ...) and two random GUIDs ($FINGERPRINTGUID,
  $VERSIONGUID), and its EZDXF_META dictionary with «1.4.4 @ <time>»: those
  values are blanked before hashing. ezdxf also writes its CLASSES and OBJECTS
  sections in an order that changes between processes: their entries are sorted.
  Every entity and every handle is kept.
* the drawing kit's sheets are matplotlib figures: the PDF and PNG bytes depend
  on the renderer, so each sheet is hashed as what the kit drew on it (every
  line, polygon and text with its place, size and colour, to 1e-6), not as its
  rendered bytes.
* approval: a fixture whose review blocks (some are kept for the findings they
  show) is approved by giving the review ``can_approve`` for that one call. The
  exports then read the approved plan as they always do. An export that refuses
  records its error code, which must stay the same too.

Offline: no provider call, no network. Needs ezdxf (requirements.txt); the
drawing kit's sheets need matplotlib (CI job 1 installs it and sets
ACS_REQUIRE_MATPLOTLIB, which turns its absence into a failure).

Python 3.12 made ``sum()`` of floats exact (compensated), so a few areas and
lengths differ in their last bit between 3.11 (CI) and 3.12 or later: 238.0 is
237.99999999999997 on 3.11. Each kind of interpreter has its own record
(``outputs`` for 3.12 and later, ``outputs_before_3_12`` for 3.11), and a run is
held to the record of its own kind. Both records were made on the same commit.

Record again (only for an intended change of output, never to absorb drift), with
each kind of interpreter; a recording writes its own kind's record, and the texts,
which are rounded and the same for both:
    ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_shape_byte_identity.py --record
"""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
for _path in (ROOT, ROOT / "tools"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import acs_agent_designer as AD  # noqa: E402
import acs_report_facts as RF  # noqa: E402
import acs_roof  # noqa: E402
import acs_room_dimensions as RD  # noqa: E402
from acs_plan_bridge import existing_geometry_verifier  # noqa: E402
from acs_plan_lock_binding import PlanLockWorkspace  # noqa: E402
from acs_plan_review import PlanError, canonical  # noqa: E402
# Fixed ids and dates, and the forced approval, live apart so a test that needs only
# them does not pull in matplotlib (test_room_shape_ifc.py in the delivery job).
from plan_determinism import FIXED_NOW, _force_approve, deterministic  # noqa: E402,F401
import invented_buildings  # noqa: E402
import output_summary as SUMMARY  # noqa: E402

FIXTURES = ROOT / "tests" / "remediation" / "fixtures"
GOLDEN = FIXTURES / "shape_identity" / "hashes.json"
TEXTS = FIXTURES / "shape_identity" / "summary"
# Which record this interpreter is held to (see the module docstring: sum() of floats).
OUTPUTS = "outputs" if sys.version_info >= (3, 12) else "outputs_before_3_12"
DXF_VOLATILE = ("$TDCREATE", "$TDUCREATE", "$TDUPDATE", "$TDUUPDATE", "$TDINDWG", "$TDUSRTIMER",
                "$FINGERPRINTGUID", "$VERSIONGUID")
KIT_FIXTURES = ("designer_villa_pilot", "designer_baiti_warehouse")
DRAWN = ("matplotlib", "numpy")
ABSENT = [name for name in DRAWN if importlib.util.find_spec(name) is None]
REQUIRED = os.environ.get("ACS_REQUIRE_MATPLOTLIB") == "1"


def sha(data) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def read(rel):
    return json.loads((FIXTURES / rel).read_text(encoding="utf-8"))


def _owner_villa():
    model = read("geometry/owner_villa_plan.json")
    model, _, reason = acs_roof.with_default_roof(model, 1.0)
    assert reason is None, reason
    return model, "فيلا دور أرضي", [{"id": "w", "metric": "site_width_m", "expected": float(model["site"]["w"]),
                                     "source": "requested", "evidence": "%g" % model["site"]["w"]}]


def _stripped(rel, brief):
    model = read(rel)
    for key in [k for k in model if k.startswith("_")]:
        model.pop(key)
    return model, brief, []


def _job(rel):
    data = read(rel)
    model = data.get("model") or data.get("building")
    return model, data.get("brief") or "مخطط", data.get("requirements") or []


def _designer(rel, brief):
    return AD.normalise_building(json.loads((FIXTURES / rel).read_text(encoding="utf-8"))), brief, []


CASES = {
    "owner_villa": _owner_villa,
    "villa_unequal_elevation": lambda: _stripped("geometry/villa_unequal_elevation.json", "فيلا"),
    "villa_carport": lambda: _job("launch_r1/villa_carport.json"),
    "warehouse_docks": lambda: _job("launch_r1/warehouse_docks.json"),
    "villa_v3": lambda: _stripped("launch_r3/villa_v3_model.json", "فيلا"),
    "clinic_v1": lambda: _stripped("launch_round1/clinic_v1.json", "مستوصف"),
    "warehouse_v1": lambda: _stripped("launch_round1/warehouse_v1.json", "مستودع"),
    "entrance_door_job": lambda: _stripped("launch_round2/entrance_door_job_43d8751b.json", "عمارة سكنية"),
    "villa_cut_off_bedroom": lambda: _job("villa_cut_off_bedroom.json"),
    "plate_irregular": lambda: _stripped("plate/irregular_multi_room.json", "مبنى"),
    "plate_l_shaped": lambda: _stripped("plate/l_shaped_footprint.json", "مبنى"),
    "designer_villa_pilot": lambda: _designer("designer/villa_pilot.building", "فيلا"),
    "designer_baiti_warehouse": lambda: _designer("designer/baiti_warehouse.building", "مستودع"),
    "designer_light_well_flats": lambda: _designer("designer/light_well_flats.building", "عمارة"),
}

# Held by their texts alone (TEXTS), with the kit's sheets, model and façades.
INVENTED = {"invented_house": (invented_buildings.house, "فيلا دورين وقبو"),
            "invented_office": (invented_buildings.office, "مبنى مكاتب"),
            "invented_workshop": (invented_buildings.workshop, "مستودع")}


EZDXF_STAMP = re.compile(r"^(\S+ @ )\d{4}-\d\d-\d\dT[0-9:.]+\+00:00$")


def _sections_sorted(lines: list) -> list:
    """The CLASSES and OBJECTS sections' entries in a fixed order. ezdxf writes the
    same entries, with the same handles, in an order that changes from one process
    to the next (the LAYOUT and ACDBPLACEHOLDER classes swapped places in one run
    of three)."""
    pairs = list(zip(lines[0::2], lines[1::2]))
    out, i = [], 0
    while i < len(pairs):
        if (pairs[i][0].strip() == "0" and pairs[i][1] == "SECTION" and i + 1 < len(pairs)
                and pairs[i + 1] in (("  2", "CLASSES"), ("  2", "OBJECTS"))):
            end = next(k for k in range(i + 2, len(pairs)) if pairs[k] == ("  0", "ENDSEC"))
            chunks, current = [], []
            for pair in pairs[i + 2:end]:
                if pair[0].strip() == "0" and current:
                    chunks.append(current)
                    current = []
                current.append(pair)
            if current:
                chunks.append(current)
            out += pairs[i:i + 2] + [p for chunk in sorted(chunks) for p in chunk]
            i = end
            continue
        out.append(pairs[i])
        i += 1
    return [v for pair in out for v in pair] + lines[2 * len(pairs):]


def dxf_normal(text: str) -> str:
    """The DXF with its write time and random GUIDs blanked (the header pairs above,
    and ezdxf's own «1.4.4 @ <time>» stamps of CREATED_BY_EZDXF and WRITTEN_BY_EZDXF),
    and its CLASSES and OBJECTS sections in a fixed order (:func:`_sections_sorted`)."""
    lines = text.splitlines()
    for i, line in enumerate(lines[:-2]):
        if line.strip() in DXF_VOLATILE:
            lines[i + 2] = "<volatile>"
    lines = [EZDXF_STAMP.sub(r"\1<volatile>", line) for line in lines]
    return "\n".join(_sections_sorted(lines))


def plan_outputs(model, brief, requirements, said=None) -> dict:
    """{output name: sha256} of the review and every approved export of one plan.
    ``said`` receives each output's lines (output_summary)."""
    said = {} if said is None else said
    from acs_plan_review_packet import build_review_packet
    from tools.acs_plan_cad_export import export_approved_cad
    from tools.acs_plan_handoff import compile_approved_baseline
    from tools.acs_plan_ifc_export import export_approved_ifc
    from tools.acs_plan_pdf_export import export_approved_pdf
    out = {}
    with deterministic():
        ws = PlanLockWorkspace(verifier=existing_geometry_verifier)
        rev = ws.propose(copy.deepcopy(model), brief=brief, requirements=requirements,
                         expected_head=None, note="byte identity")
        report = ws.review(rev.id)
        out["review"] = sha(canonical(report))
        said["review"] = SUMMARY.review(report)
        out["review_packet"] = sha(build_review_packet(ws, rev.id)["payload_json"])
        try:
            _force_approve(ws, rev.id)
        except PlanError as exc:
            for name in ("svg", "dxf", "pdf", "ifc", "gltf"):
                out[name] = "APPROVAL_ERROR:" + exc.code
            return out
        with tempfile.TemporaryDirectory() as tmp:
            exports = (("svg", lambda p: export_approved_cad(ws, rev.id, "all", p), "plans.svg"),
                       ("dxf", lambda p: export_approved_cad(ws, rev.id, "all", p), "plans.dxf"),
                       ("pdf", lambda p: export_approved_pdf(ws, rev.id, p), "plans.pdf"),
                       ("ifc", lambda p: export_approved_ifc(ws, rev.id, p), "model.ifc"),
                       ("gltf", lambda p: compile_approved_baseline(ws, rev.id, p), "model.gltf"))
            for name, export, filename in exports:
                path = Path(tmp) / filename
                try:
                    export(path)
                except PlanError as exc:
                    out[name] = "ERROR:" + exc.code
                    said[name] = [out[name]]
                    continue
                raw = path.read_bytes()
                out[name] = sha(dxf_normal(raw.decode("utf-8")) if name == "dxf" else raw)
                read_as = raw if name in ("pdf", "gltf") else raw.decode("utf-8")
                said[name] = getattr(SUMMARY, name)(read_as)
    return out


def measured(model, said=None) -> dict:
    """Clear sizes and the designer's report facts, from the plan alone."""
    if said is not None:
        said["report"] = [line for line in RF.facts_markdown(model).splitlines() if line.strip()]
    sizes = RD.clear_sizes(model)
    rows = sorted(["%s/%s" % key, round(w, 6), round(d, 6)] for key, (w, d) in sizes.items())
    return {"clear_sizes": sha(canonical(rows)),
            "report_facts": sha(canonical(RF.facts(model))),
            "report_markdown": sha(RF.facts_markdown(model))}


def _r(value):
    import numpy as np
    arr = np.round(np.asarray(value, dtype=float), 6) + 0.0
    return arr.tolist()


def figure_print(fig) -> list:
    """What the kit drew on a sheet: every artist's geometry, text and colour."""
    from matplotlib.colors import to_hex
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    from matplotlib.text import Text
    rows = []
    for artist in fig.findobj():
        if not artist.get_visible():
            continue
        if isinstance(artist, Text):
            if not artist.get_text():
                continue
            rows.append(["T", artist.get_text(), _r(artist.get_position()), round(float(artist.get_fontsize()), 6),
                         round(float(artist.get_rotation()), 6), artist.get_ha(), artist.get_va(),
                         to_hex(artist.get_color(), keep_alpha=True), artist.get_zorder()])
        elif isinstance(artist, Line2D):
            rows.append(["L", _r(artist.get_xydata()), round(float(artist.get_linewidth()), 6),
                         str(artist.get_linestyle()), to_hex(artist.get_color(), keep_alpha=True),
                         artist.get_zorder()])
        elif isinstance(artist, Patch):
            path = artist.get_path()
            rows.append(["P", type(artist).__name__, _r(artist.get_patch_transform().transform(path.vertices)),
                         str(artist.get_hatch()), to_hex(artist.get_facecolor(), keep_alpha=True),
                         to_hex(artist.get_edgecolor(), keep_alpha=True), round(float(artist.get_linewidth()), 6),
                         artist.get_zorder()])
    return rows


def kit_outputs(model, said=None, facades=False) -> dict:
    """The drawing kit's model.glb, plans.dxf and sheets for one building.json; with
    ``facades`` also the façade sheets and the places its outside views are taken from."""
    said = {} if said is None else said
    import acs_designer_draw as K
    out = {}
    design = K.Design(copy.deepcopy(model))
    with tempfile.TemporaryDirectory() as tmp:
        K.write_dxf(design, os.path.join(tmp, "plans.dxf"))
        out["kit_dxf"] = sha(dxf_normal(Path(tmp, "plans.dxf").read_text(encoding="utf-8")))
        glb = os.path.join(tmp, "model.glb")
        K.write_glb(design, K.build_model(design), glb)
        out["kit_glb"] = sha(Path(glb).read_bytes())
        said["kit_dxf"] = SUMMARY.dxf(Path(tmp, "plans.dxf").read_text(encoding="utf-8"))
        said["kit_glb"] = SUMMARY.gltf(Path(glb).read_bytes())
    if ABSENT:
        return out
    import matplotlib.pyplot as plt
    cuts = K.section_cuts(design, ())
    sheets = [K.site_sheet(design, "A-100")]
    sheets += [K.plan_sheet(design, level, cuts, "A-1%02d" % (i + 1)) for i, level in enumerate(design.levels)]
    sheets += [K.section_sheet(design, cut, "A-2%02d" % (i + 1)) for i, cut in enumerate(cuts)]
    if facades:
        body = K.build_model(design)
        sheets += [s for s in (K.facade_sheet(design, body, edge, "A-3") for edge in "NESW") if s]
        said["kit_views"] = []
        with mock.patch.object(K, "render_view", lambda model, eye, target, path, hide=(), title=None:
                               said["kit_views"].append(SUMMARY.view(title, eye, target)) or {}):
            K.render_views(design, body, "")
    prints = []
    for sheet in sheets:
        prints.append(figure_print(sheet.fig))
        plt.close(sheet.fig)
    said["kit_sheets"] = [line for drawn in prints for line in SUMMARY.figure(drawn)]
    out["kit_sheets"] = sha(json.dumps(prints, ensure_ascii=False, separators=(",", ":")))
    return out


def all_outputs(names=None, said=None) -> dict:
    """The hashes of every fixture; ``said`` receives each one's lines by output."""
    said, result = {} if said is None else said, {}
    for name, load in CASES.items():
        if names is not None and name not in names:
            continue
        model, brief, requirements = load()
        lines = said.setdefault(name, {})
        row = plan_outputs(model, brief, requirements, lines)
        row.update(measured(model, lines))
        if name in KIT_FIXTURES:
            row.update(kit_outputs(model, lines))
        result[name] = row
    return result


def invented_outputs(said, only=tuple(INVENTED)) -> None:
    for name in only:
        build, brief = INVENTED[name]
        lines, model = said.setdefault(name, {}), AD.normalise_building(build())
        plan_outputs(model, brief, [], lines)
        measured(model, lines)
        kit_outputs(model, lines, facades=True)


def text_of(lines) -> str:
    """One building's file: each output's name, then its lines."""
    return "".join("== %s\n%s\n" % (key, "\n".join(rows)) for key, rows in sorted(lines.items()))


def said_differently(said) -> list:
    """The lines that are not those of the recorded texts, as a reader compares them."""
    out = []
    for name, lines in sorted(said.items()):
        path = TEXTS / (name + ".txt")
        want = path.read_text(encoding="utf-8") if path.is_file() else ""
        if ABSENT and not REQUIRED:                 # without matplotlib the kit's sheets are not drawn
            want = re.sub(r"(?ms)^== kit_(sheets|views)\n.*?(?=^== |\Z)", "", want)
        out += SUMMARY.differences(name, want, text_of(lines))
    return out


class ByteIdentity(unittest.TestCase):
    """Every recorded output of every fixture, unchanged."""

    @classmethod
    def setUpClass(cls):
        cls.golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
        cls.said = {}
        cls.now = all_outputs(said=cls.said)
        invented_outputs(cls.said)

    def test_the_golden_record_covers_every_fixture_and_output(self):
        self.assertEqual(sorted(self.golden[OUTPUTS]), sorted(CASES))
        for name in CASES:
            for key in ("review", "review_packet", "svg", "dxf", "pdf", "ifc", "gltf",
                        "clear_sizes", "report_facts", "report_markdown"):
                self.assertIn(key, self.golden[OUTPUTS][name], (name, key))
        for name in KIT_FIXTURES:
            for key in ("kit_dxf", "kit_glb", "kit_sheets"):
                self.assertIn(key, self.golden[OUTPUTS][name], (name, key))

    def test_both_records_cover_the_same_outputs(self):
        """The 3.11 record and the 3.12+ record hold the same fixtures and outputs."""
        both = [self.golden.get(k, {}) for k in ("outputs", "outputs_before_3_12")]
        self.assertEqual({n: sorted(r) for n, r in both[0].items()}, {n: sorted(r) for n, r in both[1].items()})

    def test_most_fixtures_reach_every_approved_export(self):
        exported = [name for name, row in self.golden[OUTPUTS].items()
                    if not any(str(v).startswith(("ERROR:", "APPROVAL_ERROR:")) for v in row.values())]
        self.assertGreaterEqual(len(exported), 10, exported)

    def test_every_output_is_byte_identical(self):
        drift = []
        for name, row in sorted(self.golden[OUTPUTS].items()):
            for key, want in sorted(row.items()):
                if key == "kit_sheets" and ABSENT and not REQUIRED:
                    continue
                got = self.now.get(name, {}).get(key)
                if got != want:
                    drift.append("%s/%s: %s != recorded %s" % (name, key, got, want))
        self.assertEqual(drift, [], "\n".join(["Outputs changed for plans without room features:"] + drift + [
            "", "What changed in them:"] + (said_differently(self.said) or ["nothing the texts name (output_summary.py)"])))

    def test_what_each_output_holds_is_as_recorded(self):
        """Read the lines below: is each one the change you meant? Then record again."""
        self.assertEqual({p.stem for p in TEXTS.glob("*.txt")}, set(self.said))
        self.assertEqual("\n".join(said_differently(self.said)), "")

    @unittest.skipIf(ABSENT and not REQUIRED, "the sheets need matplotlib")
    def test_a_door_hung_on_the_wrong_side_is_named_with_its_sheet(self):
        """Independent check, 25 Dec 2026: a turned leaf was told only as «lines × 501 | mean
        208.42 114.60» becoming 208.38 114.65, without its sheet."""
        import acs_designer_draw as K
        real, turned = K.door_leaves, []

        def leaves(opening):
            out = real(opening)
            if out and opening["room"]["id"] == "landing" and opening["edge"] == "E":
                [(hinge, along, radius, into)] = out
                out = [(hinge + along * radius, -along, radius, into)]
                turned.append(opening)
            return out
        said = {}
        with mock.patch.object(K, "door_leaves", leaves):
            invented_outputs(said, only=("invented_house",))
        self.assertTrue(turned)
        told = said_differently(said)
        sheet = told[told.index("@@ kit_sheets · sheet «مخطط الدور الأول»"):]
        leaf = [line.split(" | ") for line in sheet if "door leaf at" in line]
        self.assertEqual([line[0][0] for line in leaf], ["-", "+"], "\n".join(told))
        self.assertEqual({line[2] for line in leaf}, {"shuts down", "shuts up"}, "\n".join(told))
        self.assertFalse([line for line in told if line.startswith("@@ kit_sheets") and "الأول" not in line], "no other sheet")

    def test_the_run_is_repeatable(self):
        """Two runs in one process give the same bytes: the normalisation is complete."""
        again = all_outputs({"owner_villa", "designer_villa_pilot"})
        for name, row in again.items():
            self.assertEqual(row, {k: v for k, v in self.now[name].items() if k in row}, name)

    @unittest.skipIf(not ABSENT or REQUIRED, "matplotlib is installed")
    def test_the_sheets_are_skipped_only_without_matplotlib(self):
        self.assertFalse(REQUIRED)


def record():
    if ABSENT:
        raise SystemExit("record needs matplotlib and numpy: " + ", ".join(ABSENT))
    GOLDEN.parent.mkdir(parents=True, exist_ok=True)
    data, said = json.loads(GOLDEN.read_text(encoding="utf-8")) if GOLDEN.exists() else {}, {}
    data.update({"schema": "acs.shape-byte-identity/1",
                 "note": "sha256 of every output of plans without room features; "
                         "tests/remediation/test_shape_byte_identity.py says how each is normalised.",
                 OUTPUTS: all_outputs(said=said)})
    invented_outputs(said)
    TEXTS.mkdir(exist_ok=True)
    for path in TEXTS.glob("*.txt"):
        if path.stem not in said:
            path.unlink()
    for name, lines in said.items():
        (TEXTS / (name + ".txt")).write_text(text_of(lines), encoding="utf-8")
    GOLDEN.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print("recorded %d fixtures in %s (%s)" % (len(data[OUTPUTS]), GOLDEN.relative_to(ROOT), OUTPUTS))


if __name__ == "__main__":
    if "--record" in sys.argv[1:]:
        record()
    else:
        unittest.main(verbosity=2)
