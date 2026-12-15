"""IfcSpace sits in its storey by aggregation, and open-air spaces are external.

Two defects in the IFC4 export (AE-7, AE-2):

* every IfcSpace was listed in the storey's IfcRelContainedInSpatialStructure.
  IfcSpace is a spatial structure element, and IFC4 rule WR31 of that relation
  forbids one in RelatedElements: the storey-to-space hierarchy is an
  IfcRelAggregates. The containment relation keeps the physical elements only.
* every IfcSpace was written ``.INTERNAL.`` (IFC4 IfcSpace.PredefinedType), so a
  pool, its deck, a terrace or a parking bay reached a BIM tool as an internal
  room. ``acs_geometry_contract.exterior_space`` (its one open-air rule, less the
  railing-edged voids inside the building: void, atrium, mezzanine) now decides
  ``.EXTERNAL.``.

The STEP text is read with plain regular expressions here, and again with the
independent IfcOpenShell reader (CI installs ifcopenshell==0.9.0.post1; a missing
reader is an import failure, never a skip). Offline: no provider, no network.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import ifcopenshell  # noqa: E402

import acs_bim as bim  # noqa: E402
from acs_geometry_contract import exterior_space, open_air  # noqa: E402
from acs_plan_lock_binding import PlanLockWorkspace  # noqa: E402
from tools import acs_plan_ifc_export as X  # noqa: E402
from test_stair_ifc_reader import physical_ifc_id  # noqa: E402

BRIEF = "فيلا بمسبح وسطح للمسبح وغرفة نوم، أرض بعرض 30 متر"


def door(i, edge, offset):
    return {"id": i, "edge": edge, "offset": offset, "width": 0.9, "height": 2.1}


def villa():
    """Two occupied floors with indoor rooms and open-air spaces, and a third
    level whose floor holds nothing (it must get no relation at all)."""
    return {
        "meta": {"type": "residential", "name": "villa-with-pool"},
        "site": {"w": 30.0, "d": 30.0},
        "floor_height": 3.4, "wall_h": 3.0, "wall_t": 0.2,
        "levels": [{"index": 0, "template": "ground"}, {"index": 1, "template": "first"},
                   {"index": 2, "template": "empty"}],
        "floors": {
            "ground": {"rooms": [
                {"id": "bedroom", "name": "غرفة نوم", "role": "bedroom", "rect": [0.0, 0.0, 4.0, 4.0],
                 "doors": [door("d_bed", "S", 1.0)], "windows": []},
                {"id": "bath", "name": "حمام", "role": "bathroom", "rect": [4.0, 0.0, 2.0, 3.0],
                 "doors": [door("d_bath", "S", 0.5)], "windows": []},
                {"id": "living", "name": "صالة", "role": "living", "rect": [0.0, 4.0, 6.0, 5.0],
                 "doors": [door("d_living", "E", 1.0)], "windows": []},
                {"id": "pool", "name": "مسبح", "role": "pool", "walls": "none",
                 "rect": [8.0, 0.0, 8.0, 4.0], "doors": [], "windows": []},
                {"id": "pool_deck", "name": "سطح المسبح", "role": "pool_deck", "walls": "none",
                 "rect": [8.0, 4.0, 8.0, 3.0], "doors": [], "windows": []},
            ]},
            "first": {"rooms": [
                {"id": "majlis", "name": "مجلس", "role": "majlis", "rect": [0.0, 0.0, 5.0, 4.0],
                 "doors": [door("d_majlis", "S", 1.5)], "windows": []},
                {"id": "terrace", "name": "تراس", "role": "terrace", "walls": "none",
                 "rect": [5.0, 0.0, 4.0, 4.0], "doors": [], "windows": []},
            ]},
            "empty": {"rooms": []},
        },
    }


def project(model):
    digest = hashlib.sha256(json.dumps(model, sort_keys=True).encode()).hexdigest()
    return {"model": model, "model_hash": digest, "current_revision": "r1", "building_id": "bld_0"}


ENTITY = re.compile(r"^#(\d+)=([A-Z0-9]+)\((.*)\);$")


def step(text):
    """{#id: (TYPE, raw argument text)} for every DATA line of a STEP file."""
    out = {}
    for line in text.splitlines():
        m = ENTITY.match(line)
        if m:
            out[int(m.group(1))] = (m.group(2), m.group(3))
    return out


def refs(text):
    return [int(n) for n in re.findall(r"#(\d+)", text)]


def relations(ents):
    """(aggregates [(relating, [related])], contained [(structure, [elements])])."""
    aggregates, contained = [], []
    for kind, args in ents.values():
        if kind == "IFCRELAGGREGATES":
            # 'GlobalId',#owner,$,$,#relating,(#a,#b)
            m = re.search(r",(#\d+),\(([^)]*)\)$", args)
            aggregates.append((refs(m.group(1))[0], refs(m.group(2))))
        elif kind == "IFCRELCONTAINEDINSPATIALSTRUCTURE":
            # 'GlobalId',#owner,$,$,(#a,#b),#structure
            m = re.search(r",\(([^)]*)\),(#\d+)$", args)
            contained.append((refs(m.group(2))[0], refs(m.group(1))))
    return aggregates, contained


def global_id(args):
    return re.match(r"'([^']*)'", args).group(1)


def check_spaces(case, text, model, model_hash, physical_expected=True):
    """The three rules for one exported file. Returns {space GlobalId: enum}."""
    ents = step(text)
    aggregates, contained = relations(ents)
    spaces = {n: global_id(a) for n, (t, a) in ents.items() if t == "IFCSPACE"}
    storeys = {n: global_id(a) for n, (t, a) in ents.items() if t == "IFCBUILDINGSTOREY"}
    case.assertTrue(spaces)
    # (a) no spatial structure element is ever contained, a space least of all.
    structure = {"IFCSITE", "IFCBUILDING", "IFCBUILDINGSTOREY", "IFCSPACE"}
    for host, items in contained:
        case.assertIn(host, storeys, "elements are contained in a storey")
        for n in items:
            case.assertNotIn(ents[n][0], structure, "IFC4 WR31: #%d %s is contained" % (n, ents[n][0]))
    # (b) every space is in exactly one aggregation, and its relating object is its storey.
    parents = {}
    for relating, related in aggregates:
        for n in related:
            if n in spaces:
                case.assertNotIn(n, parents, "a space is aggregated once")
                parents[n] = relating
    case.assertEqual(set(parents), set(spaces), "every space is aggregated")
    expected_storey, kinds = {}, {}
    for level in model["levels"]:
        if level.get("kind") == "roof":
            continue
        storey_gid = physical_ifc_id(model_hash, "bld_0.flr_%s" % level["index"])
        for room in model["floors"][level["template"]]["rooms"]:
            gid = physical_ifc_id(model_hash, "bld_0.flr_%s.%s.%s" % (level["index"], level["template"], room["id"]))
            expected_storey[gid] = storey_gid
            kinds[gid] = "EXTERNAL" if exterior_space(room) else "INTERNAL"
    for n, relating in parents.items():
        case.assertEqual(storeys.get(relating), expected_storey[spaces[n]], "a space aggregates into its own storey")
    # One aggregation per storey that has spaces, none for a storey without any;
    # a storey with no element gets no containment.
    by_storey = [relating for relating, related in aggregates if any(n in spaces for n in related)]
    case.assertEqual(len(by_storey), len(set(by_storey)))
    case.assertEqual({storeys[n] for n in by_storey}, set(expected_storey.values()))
    for relating, related in aggregates:
        if relating in storeys:
            case.assertTrue(all(n in spaces for n in related), "a storey aggregates spaces only")
    held = {storeys[host] for host, items in contained if items}
    if physical_expected:
        case.assertTrue(held, "the physical elements stay contained in their storeys")
    else:
        case.assertEqual(held, set(), "a storey with spaces but no element has no containment")
    # (c) open-air spaces are external, everything else internal.
    found = {}
    for n, gid in spaces.items():
        m = re.search(r",\.ELEMENT\.,\.([A-Z_]+)\.,", ents[n][1])
        found[gid] = m.group(1)
    case.assertEqual(found, kinds)
    return found


class SpaceAggregationAndExteriorTests(unittest.TestCase):
    def test_exterior_rule_reads_the_fixture_as_intended(self):
        rooms = {r["id"]: r for f in villa()["floors"].values() for r in f["rooms"]}
        self.assertEqual({k for k, r in rooms.items() if exterior_space(r)}, {"pool", "pool_deck", "terrace"})
        # A railing-edged void is open to the air of the building, not outside it.
        for role in ("void", "atrium", "double_height_void", "mezzanine"):
            self.assertTrue(open_air({"role": role}), role)
            self.assertFalse(exterior_space({"role": role}), role)

    def test_full_export_aggregates_spaces_and_contains_only_elements(self):
        model = villa()
        p = project(model)
        before = copy.deepcopy(p)
        result = bim.export_ifc(p, {})
        self.assertTrue(result["valid"], result["issues"])
        self.assertEqual(p, before)
        found = check_spaces(self, result["file"], model, p["model_hash"])
        self.assertEqual(found[physical_ifc_id(p["model_hash"], "bld_0.flr_0.ground.pool")], "EXTERNAL")
        self.assertEqual(found[physical_ifc_id(p["model_hash"], "bld_0.flr_0.ground.pool_deck")], "EXTERNAL")
        self.assertEqual(found[physical_ifc_id(p["model_hash"], "bld_0.flr_0.ground.bedroom")], "INTERNAL")
        # The empty third storey is in the file and takes part in no relation but its building's.
        ents = step(result["file"])
        empty = next(n for n, (t, a) in ents.items() if t == "IFCBUILDINGSTOREY"
                     and global_id(a) == physical_ifc_id(p["model_hash"], "bld_0.flr_2"))
        aggregates, contained = relations(ents)
        self.assertFalse([r for r, _ in aggregates if r == empty])
        self.assertFalse([h for h, _ in contained if h == empty])
        # Every wall, slab and door is contained exactly once.
        held = [n for _, items in contained for n in items]
        self.assertEqual(len(held), len(set(held)))
        physical = {n for n, (t, _) in ents.items() if t in ("IFCWALLSTANDARDCASE", "IFCSLAB", "IFCDOOR")}
        self.assertTrue(physical)
        self.assertEqual(set(held), physical)
        # The exchange carries the decision, nothing else about the space moved.
        spaces = {s["number"]: s for s in result["exchange"]["spaces"]}
        self.assertEqual({k for k, s in spaces.items() if s["exterior"]}, {"pool", "pool_deck", "terrace"})
        self.assertEqual(spaces["pool"]["footprint"], [8.0, 0.0, 8.0, 4.0])
        self.assertEqual(spaces["pool"]["height"], 3.0)

    def test_spaces_only_storeys_get_aggregation_without_containment(self):
        model = villa()
        p = project(model)
        result = bim.export_ifc(p, {"scope": "SPACES_ONLY"})
        self.assertTrue(result["valid"], result["issues"])
        self.assertNotIn("IFCRELCONTAINEDINSPATIALSTRUCTURE", result["file"])
        check_spaces(self, result["file"], model, p["model_hash"], physical_expected=False)

    def test_independent_reader_sees_storey_decomposed_into_its_spaces(self):
        model = villa()
        p = project(model)
        result = bim.export_ifc(p, {})
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "villa.ifc"
            path.write_text(result["file"], encoding="utf-8")
            f = ifcopenshell.open(str(path))
        self.assertEqual(f.schema, "IFC4")
        for space in f.by_type("IfcSpace"):
            self.assertEqual(len(space.Decomposes), 1)
            storey = space.Decomposes[0].RelatingObject
            self.assertTrue(storey.is_a("IfcBuildingStorey"))
            self.assertIn(space, [o for rel in storey.IsDecomposedBy for o in rel.RelatedObjects])
        reached = {o.GlobalId for storey in f.by_type("IfcBuildingStorey")
                   for rel in storey.IsDecomposedBy for o in rel.RelatedObjects}
        self.assertEqual(reached, {s.GlobalId for s in f.by_type("IfcSpace")})
        for rel in f.by_type("IfcRelContainedInSpatialStructure"):
            self.assertFalse([e for e in rel.RelatedElements if e.is_a("IfcSpatialStructureElement")])
        kinds = {s.Name: s.PredefinedType for s in f.by_type("IfcSpace")}
        self.assertEqual(kinds, {"غرفة نوم": "INTERNAL", "حمام": "INTERNAL", "صالة": "INTERNAL", "مسبح": "EXTERNAL",
                                 "سطح المسبح": "EXTERNAL", "مجلس": "INTERNAL", "تراس": "EXTERNAL"})

    def test_import_reads_each_space_storey_from_the_aggregation(self):
        model = villa()
        p = project(model)
        result = bim.export_ifc(p, {})
        staged = bim.stage_import(result["file"], "villa.ifc", {}, None, "2026-01-01T00:00:00Z")
        self.assertTrue(staged["valid"], staged["issues"])
        staging = staged["staging"]
        levels = {e["source_entity_id"]: e["external_global_id"] for e in staging["entities"]
                  if e["canonical_kind"] == "level"}
        spaces = [e for e in staging["entities"] if e["canonical_kind"] == "space"]
        self.assertEqual(len(spaces), 7)
        for space in spaces:
            self.assertEqual(space["containment_basis"], "IFC_RELATIONSHIP", space["name"])
            level = next(l for l in model["levels"] if any(
                physical_ifc_id(p["model_hash"], "bld_0.flr_%s.%s.%s" % (l["index"], l["template"], r["id"]))
                == space["external_global_id"] for r in model["floors"][l["template"]]["rooms"]))
            self.assertEqual(levels[space["level_source_id"]],
                             physical_ifc_id(p["model_hash"], "bld_0.flr_%s" % level["index"]))
        report = bim.roundtrip_report(p, staging, {})["report"]
        self.assertEqual(report["status"], "PASS", report["losses"])
        # Each space is matched on its own storey: the file reads back as the model.
        diff = bim.import_diff(p, staging, {})
        self.assertTrue(diff["valid"], diff["issues"])
        self.assertEqual(diff["diff"]["count"], 0, diff["diff"]["entries"])
        self.assertEqual(diff["diff"]["conflicts"], [])

    def test_approved_plan_ifc_aggregates_spaces_and_marks_open_air_external(self):
        model = villa()
        model["levels"] = model["levels"][:2]
        del model["floors"]["empty"]
        # FB-01: the interim exit gate holds approval of an upper floor no stair
        # reaches (EXIT_COUNT): the approved villa gets its stair.
        for tmpl in ("ground", "first"):
            model["floors"][tmpl]["rooms"].append({"id": "stair", "name": "درج", "role": "stairs",
                                                   "core_id": "core_stair", "rect": [20.0, 0.0, 2.8, 6.0],
                                                   "doors": [], "windows": []})
        ws = PlanLockWorkspace(lambda _m: {"scopes": {"topology": "PASS", "vertical_circulation": "PASS"},
                                           "issues": []})
        start = BRIEF.index("30")
        requirements = [{"id": "width", "metric": "site_width_m", "expected": 30.0, "source": "requested",
                         "evidence": "30", "source_id": "brief:user:site-width",
                         "source_span": {"start": start, "end": start + 2}}]
        model["floors"]["ground"]["rooms"][0]["requirement_ids"] = ["width"]
        rev = ws.propose(copy.deepcopy(model), brief=BRIEF, requirements=requirements,
                         expected_head=None, note="pool villa IFC")
        ws.approve(rev.id, expected_head=rev.id, actor_label="test-engineer", confirmed=True,
                   acknowledge_concept_only=True)
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "villa.ifc"
            receipt = X.export_approved_ifc(ws, rev.id, out)
            text = out.read_text(encoding="utf-8")
            self.assertTrue(X.verify_ifc_export(out)["ok"])
            f = ifcopenshell.open(str(out))
        approved = ws.get(rev.id).model
        found = check_spaces(self, text, approved, receipt["model_hash"])
        self.assertEqual(sorted(found.values()).count("EXTERNAL"), 3)
        self.assertGreater(receipt["ifc_manifest"]["wall_count"], 0)
        for storey in f.by_type("IfcBuildingStorey"):
            spaces = [o for rel in storey.IsDecomposedBy for o in rel.RelatedObjects]
            self.assertTrue(spaces and all(o.is_a("IfcSpace") for o in spaces))
            held = [e for rel in storey.ContainsElements for e in rel.RelatedElements]
            self.assertTrue(held and not [e for e in held if e.is_a("IfcSpatialStructureElement")])

    def test_shipped_javascript_exchange_decides_exterior_the_same_way(self):
        roles = ["pool", "pool_deck", "terrace", "Outdoor-Seating", "parking", "truck_court",
                 "food_court", "bedroom", "majlis", "", None, "court", "atrium", "mezzanine_office",
                 "Double Height Void"]
        rooms = [{"id": "r%d" % i, "role": role, "rect": [i * 4.0, 0.0, 3.0, 3.0], "wall_h": 3.0,
                  "walls": "none", "doors": [], "windows": []} for i, role in enumerate(roles)]
        model = {"site": {"w": 60, "d": 20}, "wall_t": 0.2, "wall_h": 3.0, "floor_height": 3.4,
                 "levels": [{"index": 0, "template": "f", "elevation": 0.0}], "floors": {"f": {"rooms": rooms}}}
        p = project(model)
        exchange = bim.build_exchange(p, {"scope": "SPACES_ONLY"})["exchange"]
        decided = {s["number"]: s["exterior"] for s in exchange["spaces"]}
        self.assertEqual(decided, {r["id"]: exterior_space(r) for r in rooms})
        self.assertEqual({k for k, v in decided.items() if v}, {"r0", "r1", "r2", "r3", "r4", "r5", "r11"})
        result = subprocess.run(["node", str(ROOT / "tests/lib/run.js"),
                                 str(ROOT / "tests/remediation/bim_space_precision_parity.js")],
                                input=json.dumps(p), capture_output=True, text=True,
                                cwd=ROOT, timeout=60, check=True)
        self.assertEqual(json.loads(result.stdout), exchange)


if __name__ == "__main__":
    unittest.main()
