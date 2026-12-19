# Site boundaries in approved IFC4 files

يظهر سور الأرض في ملف IFC عند تحديده واعتماد ارتفاعه وفتحات بواباته. تُرسم الفتحات بعروضها المحددة، وتبقى الضلف والمفصلات خارج الملف. سُمك السور المفترض ٢٠ سم داخل حدود الأرض. وتمثّل خطوط المواقف المواقع المحددة بالقياس فقط. يبقى المخطط المعتمد مرجع التصميم، ويلزم التحقق الهندسي والتنظيمي قبل التنفيذ.

## Source and coordinates

`tools/acs_plan_ifc_export.py` starts with the frozen, approved handoff. The exporter reads the same `acs_site_features.access_layout` as the approved 3D. It never saves changes back to a plan. A height alone in a legacy plan cannot enable site geometry. An explicit open site can still carry measured parking markings.

All new physical products are contained in and placed relative to `IfcSite`. Metres are used throughout. Plan point `(x, z)` at elevation `h` becomes IFC `(x, -z, h)`. Storey elevations do not move site products. The top of the ground follows the 3D model, using the stated level when at or below −0.10 m, otherwise −0.10 m.

| Item | IFC representation | Receipt 1.2 field |
| --- | --- | --- |
| Perimeter | One external `IfcWall` per disjoint segment, tagged `wall_0`, `wall_1` and so on. North and south runs own the corners. | `boundary_wall_segment_count`, included in `wall_count` |
| Gate | A full-height gap between segments. The `ACS_BoundaryOpenings` property set on the site records each plan edge, centre, width, use, and available name and source ID. | `gate_gap_count`, separate from building openings and doors |
| Stall | One `IfcBuildingElementProxy` of type `PARKING_STALL_MARKING` per measured stall, tagged `stall_0` and so on. Each proxy has four swept solids. | `parking_stall_marking_count` |

The gate schedule uses plan sides before any true-north rotation. Centre offsets run from the west end on N/S sides and from the north end on E/W sides. A gap has no leaf, hinge, handle, lintel or door operation. The Arabic and English loss messages retain the gate hardware omission.

The 0.20 m wall thickness lies inside the plot and is a drawing assumption. Paint is illustrative, 0.006 m high and at most 0.075 m wide, entirely inside the stall. The shared `stall_paint` helper puts it on the highest enclosing site surface, including pavement explicitly at +0.00 m above lower ground. A bay count alone cannot locate stalls. The common layout can use a single bay's own measured rectangle.

## Limits and checks

An ambiguous or incomplete access layout, or a solid too small for the IFC context precision, suppresses the new site products as a set. The receipt reports a `site_access` geometry warning with problem codes. The three counts above are present only when perimeter or paint geometry is exported. Previous receipts without those fields still verify.

The IFC omits parking pavement, cars, canopies, planting, pool construction and decks. Paint can therefore appear unsupported when viewing the IFC alone. Some viewers hide proxy objects. ACS import staging can flag a marking proxy as unsupported. The approved model remains authoritative. The export provides no structural, municipal or parking clearance certification.

The production exporter requires only the standard library. Run the following from the repository root, with the repository's CI version of IfcOpenShell available for the independent reader.

```sh
python -S tests/remediation/test_plan_ifc_export.py
python tests/remediation/test_site_features_3d.py
python tests/remediation/test_stair_ifc_reader.py
python tests/remediation/test_shape_byte_identity.py
```
