"""Resolve IFC4 opening provenance against the exported entities and relationships."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import acs_bim
from test_plan_ifc_export import _stair, approved_workspace, open_roof_model, residential_model, warehouse_model
from tools import acs_plan_ifc_export


class IfcOpeningSource(unittest.TestCase):
    def read(self, model):
        """Read only the serialised approval, never the writer's private lookup table."""
        ws, rev = approved_workspace(model)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "links.ifc"
            acs_plan_ifc_export.export_approved_ifc(ws, rev.id, path)
            parsed = acs_bim.parse_step(path.read_text(encoding="utf-8"))
        self.assertTrue(parsed["valid"], parsed["issues"][:3])
        entities = parsed["step"]["entities"]
        psets, containers, hosts, filled = {}, {}, {}, {}
        for e in entities.values():
            args = e["args"]
            if e["type"] == "IFCRELDEFINESBYPROPERTIES":
                definition = entities[args[5].n]
                if definition["type"] != "IFCPROPERTYSET":
                    continue
                name = definition["args"][2]
                if name in ("ACS_OpeningSource", "ACS_SpaceSource"):
                    values = [entities[prop.n]["args"] for prop in definition["args"][4]]
                    for ref in args[4]:
                        self.assertNotIn(ref.n, psets)
                        psets[ref.n] = {p[0]: p[2].value for p in values}
            elif e["type"] == "IFCRELAGGREGATES":
                containers.update({part.n: args[4].n for part in args[5]})
            elif e["type"] == "IFCRELCONTAINEDINSPATIALSTRUCTURE":
                containers.update({part.n: args[5].n for part in args[4]})
            elif e["type"] == "IFCRELVOIDSELEMENT":
                hosts[args[5].n] = args[4].n
            elif e["type"] == "IFCRELFILLSELEMENT":
                filled[args[5].n] = args[4].n
        spaces = {e["args"][0]: i for i, e in entities.items() if e["type"] == "IFCSPACE"}
        rows = []
        for i, e in entities.items():
            if e["type"] == "IFCOPENINGELEMENT" and i in filled.values():
                self.assertNotIn(i, psets)  # the leaf owns the link once
                continue
            if e["type"] not in ("IFCDOOR", "IFCWINDOW", "IFCOPENINGELEMENT"):
                continue
            source = psets[i]
            host = hosts.get(filled.get(i, i))
            if host is None:
                self.assertNotIn("HostWallGlobalId", source)
            else:
                self.assertEqual(entities[host]["type"], "IFCWALL")
                self.assertEqual(source["HostWallGlobalId"], entities[host]["args"][0])
            for prefix in ("Source", "Swing"):
                if prefix + "SpaceGlobalId" in source:
                    space = spaces[source[prefix + "SpaceGlobalId"]]
                    self.assertEqual(psets[space]["RoomId"], source[prefix + "RoomId"])
                    self.assertEqual(containers[space], containers[host if e["type"] == "IFCOPENINGELEMENT" else i])
            rows.append((e["type"], e["args"][7], source))
        return rows

    def test_tag_owner_and_swing_target_are_distinct_on_each_repeated_level(self):
        model = residential_model()
        rooms = model["floors"]["ground"]["rooms"]
        rooms.append(_stair([0, 5, 2.8, 6]))
        rooms[0]["doors"] = [dict(id="link", edge="E", offset=2.5, width=1., height=2.1, swing_into="bed")]
        rooms[0]["windows"] = [dict(id="glazing", edge="N", offset=2., width=2., height=1.1, sill=.95)]
        model["levels"].append(dict(index=1, template="ground"))
        rows = self.read(model)
        self.assertEqual(len(rows), 4)
        for kind, tag, source in rows:
            self.assertIn("SourceSpaceGlobalId", source)
            self.assertEqual(source["SourceRoomId"], "living")
            if kind == "IFCDOOR":
                self.assertEqual(tag, "link")
                self.assertEqual(source["SwingBasis"], "STATED")
                self.assertEqual(source["SwingRoomId"], "bed")
                self.assertNotEqual(source["SwingSpaceGlobalId"], source["SourceSpaceGlobalId"])
            else:
                self.assertEqual((kind, tag), ("IFCWINDOW", "glazing"))
                self.assertNotIn("SwingBasis", source)
        for key in ("SourceSpaceGlobalId", "SwingSpaceGlobalId", "CanonicalLevelId"):
            self.assertEqual(len({p[key] for _, _, p in rows if key in p}), 2)

    def test_shared_passage_links_the_void_to_both_records_without_inventing_a_leaf(self):
        model = residential_model()
        for room, edge in zip(model["floors"]["ground"]["rooms"], ("E", "W")):
            room["doors"] = [dict(id=room["id"] + "_gap", edge=edge, offset=2., width=1.4, height=2.1, leaf=False)]
        (kind, tag, source), = self.read(model)
        self.assertEqual((kind, tag), ("IFCOPENINGELEMENT", "bed_gap"))
        self.assertEqual(source["CanonicalRooms"], "bed, living")
        self.assertEqual(source["SourceRoomId"], "bed")
        self.assertIn("SourceSpaceGlobalId", source)
        self.assertNotIn("SwingBasis", source)

    def test_warehouse_distinguishes_default_swing_and_rolling_dock(self):
        rows = {tag: source for _, tag, source in self.read(warehouse_model())}
        self.assertEqual(rows["staff-exit"]["SwingBasis"], "DRAFTING_DEFAULT")
        self.assertEqual(rows["dock_n1_0"]["SourceRoomId"], "storage")
        self.assertNotIn("SwingBasis", rows["dock_n1_0"])

    def test_an_unhosted_window_reports_its_source_without_inventing_a_wall(self):
        model = residential_model()
        room = model["floors"]["ground"]["rooms"][0]
        room["walls"] = ["N", "E", "S"]
        room["windows"] = [dict(id="unhosted", edge="W", offset=2., width=1., height=1.2, sill=.85)]
        (kind, tag, source), = self.read(model)
        self.assertEqual((kind, tag, source["SourceRoomId"]), ("IFCWINDOW", "unhosted", "living"))
        self.assertIn("SourceSpaceGlobalId", source)
        self.assertNotIn("HostWallGlobalId", source)

    def test_roof_stair_does_not_reference_the_ground_stair_with_the_same_id(self):
        (_, tag, source), = self.read(open_roof_model())
        self.assertEqual((tag, source["SourceRoomId"]), ("to_roof", "stair"))
        self.assertIn("HostWallGlobalId", source)
        self.assertNotIn("SourceSpaceGlobalId", source)
        self.assertNotIn("SwingSpaceGlobalId", source)


if __name__ == "__main__":
    unittest.main()
